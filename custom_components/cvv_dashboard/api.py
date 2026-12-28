# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# MIT License
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

"""Client API per ClasseViva Spaggiari.

Scoperte chiave dal reverse engineering (mitmproxy sull'app ufficiale, ago 2026):

* Il login restituisce DUE token:
    - "token"    -> valido solo sul server dell'anno corrente (web.spaggiari.eu)
    - "tokenAP"  -> valido sui server degli ANNI PRECEDENTI (web25.spaggiari.eu, ...)

* Gli anni passati NON si leggono aggiungendo un suffisso all'URL
  (es. /grades2526): quello resta sul server dell'anno corrente e dà 422/404.
  Si leggono cambiando SOTTODOMINIO: web{YY}.spaggiari.eu, dove YY sono le
  ultime due cifre dell'anno di inizio scolastico (2025 -> web25), usando tokenAP.

* Usare il token "sbagliato" sul dominio "sbagliato" dà 409 "incompatible domain".

* Il server si sceglie nella configurazione (vedi SERVERS in const.py): per San
  Marino e' web.spaggiari.sm e gli storici sono web{YY}.spaggiari.sm. Il server
  .sm non e' ancora stato provato con un account reale.

* A fine estate il server corrente risponde 422 "school year not started yet":
  in quel caso si ripiega automaticamente sull'anno concluso.

Nessun TLS-fingerprint particolare: aiohttp/requests standard funzionano.
"""
from __future__ import annotations

import asyncio
import logging
import re

import aiohttp

from .const import (
    ANNO_ULTIMO,
    API_KEY,
    BASE_HOST,
    TESTO_LOGIN_IN_PAUSA,
    USER_AGENT,
    voto_in_scala,
)
from .absences import normalizza as normalizza_assenze
from .absences import valido as assenze_valide
from .dates import eventi_rest, evento_valido, in_school_year
from .homeworks import compiti_scartati
from .lessons import normalizza as normalizza_lezioni
from .lessons import valido as lezioni_valide
from .talks import RispostaNonRiconosciuta, descrivi, formato_richiesta, unisci

_LOGGER = logging.getLogger(__name__)

LOGIN_URL = "/rest/v1/auth/login"

# Quante comunicazioni recenti tenere "aperte" (testo scaricato) e quanti testi
# nuovi scaricare per ciclo, per non fare raffiche di richieste a ogni update.
TESTI_COMUNICAZIONI = 30
TESTI_PER_CICLO = 25
# Seconds for the noticeboard list. It is shorter than the limit of the whole
# update, so a slow noticeboard does not stop the other data.
TIMEOUT_BACHECA = 10
# Seconds for one notice text and for all notice texts of one update.
TIMEOUT_TESTO = 5
TIMEOUT_TESTI = 10
# Seconds for the login answer and, separately, for the year portfolio. The
# config flow has no other limit.
TIMEOUT_LOGIN = 30

# Stati sotto 500 che indicano un problema temporaneo, non un rifiuto del registro.
STATI_TEMPORANEI = (408, 420, 429)

# Scritture che valgono "segui l'anno più recente disponibile", confrontate in
# minuscolo: ANNO_ULTIMO è incluso comunque sia scritto in const.py.
SENZA_ANNO = {"", "ultimo", "auto", "last", "recente", str(ANNO_ULTIMO).strip().lower()}


class CvvDashboardAuthError(Exception):
    """Credenziali errate o account bloccato."""


class CvvDashboardLoginRifiutato(CvvDashboardAuthError):
    """Il login ha risposto 422.

    Puo' essere una password da cambiare dal portale, ma il registro risponde
    cosi' anche a tratti con credenziali buone: per questo il coordinatore
    riprova per un po' prima di chiedere la password.
    """


class CvvDashboardLoginInPausa(CvvDashboardAuthError):
    """No login now: the pause after a 422 is active. The text is safe to show."""

    in_pausa = True

    def __init__(self) -> None:
        super().__init__(TESTO_LOGIN_IN_PAUSA)


class CvvDashboardApiError(Exception):
    """Errore generico di comunicazione."""


class CvvDashboardTokenScaduto(CvvDashboardApiError):
    """Il token non e' piu' valido: basta rifare il login, le credenziali sono buone.

    Volutamente diverso da CvvDashboardAuthError: quello fa scattare in Home
    Assistant la riautenticazione, che SOSPENDE l'integrazione finche' l'utente
    non interviene. I token ClasseViva scadono dopo circa 90 minuti, quindi
    trattarli come credenziali errate bloccherebbe l'integrazione da sola.
    """


def host_storico(server: str, anno: int) -> str:
    """Server di un anno concluso: web.spaggiari.eu, 2025 -> web25.spaggiari.eu."""
    nome, dominio = server.split(".", 1)
    return f"{nome}{anno % 100:02d}.{dominio}"


_CODICI_422_CONSENTITI = {
    # Risposta di ClasseViva già vista. Il testo restituito è costante:
    # nessun carattere del valore remoto entra nel messaggio.
    "120:<b>WsAuth</b>": "120: WsAuth",
}


def _codice_errore(data) -> str:
    """Restituisce solo un codice 422 noto, mai testo remoto libero."""
    errore = data.get("error") if isinstance(data, dict) else None
    codice = _CODICI_422_CONSENTITI.get(errore) if isinstance(errore, str) else None
    return f": {codice}" if codice else ""


def _comunicazione_valida(voce) -> bool:
    """True se la voce della bacheca ha una forma che il codice sa leggere.

    I campi assenti o null sono ammessi.
    """
    if not isinstance(voce, dict):
        return False
    testi = ("pubDT", "cntTitle", "text")
    if any(not isinstance(voce.get(k), (str, type(None))) for k in testi):
        return False
    allegati = voce.get("attachments")
    return allegati is None or (
        isinstance(allegati, list) and all(isinstance(a, dict) for a in allegati)
    )


def _chiave_testo(voce: dict) -> tuple[str, ...] | None:
    """Chiave della cache dei testi: None se la voce non si identifica.

    Il pubId da solo puo' ripetersi. La data distingue anche l'anno scolastico,
    il titolo una comunicazione che il registro ha cambiato.
    """
    if voce.get("pubId") is None or not voce.get("pubDT"):
        return None
    return tuple(str(voce.get(k)) for k in ("evtCode", "pubId", "pubDT", "cntTitle"))


def _ha_testo(voce: dict) -> bool:
    """True se la voce della bacheca porta un testo utilizzabile."""
    testo = voce.get("text")
    return isinstance(testo, str) and bool(testo.strip())


_STATI_LETTURA = {"true": True, "1": True, "false": False, "0": False}


def stato_lettura(voce: dict) -> bool | None:
    """Stato di lettura di una comunicazione: True letta, False non letta.

    Valgono i booleani, i numeri interi 0 e 1 e le stringhe in _STATI_LETTURA.
    Ogni altro valore, o il campo assente, vale None: stato sconosciuto.
    """
    valore = voce.get("readStatus")
    if isinstance(valore, int) and valore in (0, 1):
        return bool(valore)
    if isinstance(valore, str):
        return _STATI_LETTURA.get(valore.strip().lower())
    return None


_TESTI_VOTO = ("evtDate", "subjectDesc", "componentDesc", "evtCode", "notesForFamily")
# Much higher than each grade scale. The sum of the grades cannot become infinite.
_LIMITE_VOTO = 1000
_TESTI_NOTA = ("evtDate", "evtText", "evtValue", "authorName")
def _numero_sicuro(valore) -> float | None:
    """Number of a REST value, or None if the value is not a safe number.

    A boolean, a non-finite number, and a very large number are not safe.
    """
    if isinstance(valore, bool):
        return None
    try:
        numero = float(valore)
    except (TypeError, ValueError, OverflowError):
        return None
    # NaN and infinity also fail this comparison
    return numero if abs(numero) <= _LIMITE_VOTO else None


def numero_voto(valore) -> float | None:
    """Number of a REST grade for values and averages, or None.

    A safe number outside the school scale keeps its row, but it has no value.
    """
    numero = _numero_sicuro(valore)
    return None if numero is None else voto_in_scala(numero)


def _valori_validi(voce: dict) -> bool:
    """True if the values of a REST grade are safe. Absent or null values are permitted.

    A text in `displayValue` is a label. A non-blank `decimalValue` must be a number.
    """
    mostrato = voce.get("displayValue")
    decimale = voce.get("decimalValue")
    if not (mostrato is None or isinstance(mostrato, str) or _numero_sicuro(mostrato) is not None):
        return False
    if decimale is None or (isinstance(decimale, str) and not decimale.strip()):
        return True
    return _numero_sicuro(decimale) is not None


def _voto_valido(voce) -> bool:
    """True se la riga REST di un voto ha una forma leggibile. Assenti o null ammessi."""
    return (
        isinstance(voce, dict)
        and all(isinstance(voce.get(k), (str, type(None))) for k in _TESTI_VOTO)
        and _valori_validi(voce)
    )


def voto_prova_anno(voce, anno: int) -> bool:
    """True if a REST grade proves that the school year has data.

    The row needs a date in that school year and a grade: a number or a label.
    A readable row without one of them is not a proof.
    """
    if not (_voto_valido(voce) and in_school_year(voce.get("evtDate"), anno)):
        return False
    mostrato = voce.get("displayValue")
    return (
        _numero_sicuro(voce.get("decimalValue")) is not None
        or _numero_sicuro(mostrato) is not None
        or (isinstance(mostrato, str) and bool(mostrato.strip()))
    )


def _voti_leggibili(body) -> bool:
    """True se la risposta dei voti e' un elenco vuoto o ha almeno una riga leggibile."""
    righe = body.get("grades") if isinstance(body, dict) else None
    return isinstance(righe, list) and (not righe or any(map(_voto_valido, righe)))


def _nota_valida(voce) -> bool:
    """True se la riga REST di una nota ha una forma leggibile. Assenti o null ammessi."""
    return isinstance(voce, dict) and all(
        isinstance(voce.get(k), (str, type(None))) for k in _TESTI_NOTA
    )


def _righe_valide(body, chiave: str, valida) -> list:
    """Righe leggibili di una risposta REST; una riga errata non scarta le altre.

    I messaggi non contengono mai valori della risposta.
    """
    righe = body.get(chiave) if isinstance(body, dict) else None
    if not isinstance(righe, list):
        _LOGGER.warning("%s: risposta REST non utilizzabile", chiave)
        return []
    buone = [riga for riga in righe if valida(riga)]
    if len(buone) < len(righe):
        _LOGGER.warning("%s: scartate %d righe REST non valide", chiave, len(righe) - len(buone))
    return buone


# il JSON scrive "didacticts" (refuso lato Spaggiari): la forma corretta resta ammessa
_CHIAVI_MATERIALE = ("didacticts", "didactics")


def _campi(voce: dict, **tipi) -> dict:
    """Copia della voce in cui un campo di tipo errato diventa None."""
    pulita = dict(voce)
    for chiave, ammessi in tipi.items():
        if not isinstance(pulita.get(chiave), ammessi):
            pulita[chiave] = None
    return pulita


def _materiale(body) -> tuple[list[dict], str]:
    """Albero docenti, cartelle e contenuti di una risposta, con l'esito.

    Un ramo di forma errata viene scartato senza toccare gli altri. L'esito e'
    "errore" se la risposta non e' utilizzabile, oppure se gli scarti non
    lasciano nessun contenuto: non e' un elenco vuoto valido.
    """
    elenchi = [
        body[k] for k in _CHIAVI_MATERIALE if isinstance(body, dict) and isinstance(body.get(k), list)
    ]
    if not elenchi:
        _LOGGER.warning("didactics: risposta REST non utilizzabile")
        return [], "errore"

    scartati = contati = 0
    docenti = []
    for docente in next(filter(None, elenchi), []):
        # una chiave assente vale un elenco vuoto; null o un altro tipo no
        cartelle = docente.get("folders", []) if isinstance(docente, dict) else None
        if not isinstance(cartelle, list):
            scartati += 1
            continue
        buone = []
        for cartella in cartelle:
            contenuti = cartella.get("contents", []) if isinstance(cartella, dict) else None
            if not isinstance(contenuti, list):
                scartati += 1
                continue
            voci = [
                _campi(
                    c, contentName=str, shareDT=str, objectType=str, link=str,
                    contentId=(str, int),
                )
                for c in contenuti if isinstance(c, dict)
            ]
            scartati += len(contenuti) - len(voci)
            contati += len(voci)
            buone.append({**_campi(cartella, folderName=str), "contents": voci})
        docenti.append({**_campi(docente, teacherName=str), "folders": buone})

    if scartati:
        _LOGGER.warning("didactics: scartati %d rami non validi", scartati)
        if not contati:
            return [], "errore"
    return docenti, "ok"


class CvvDashboardApi:
    """Gestisce login, scelta del server/anno e download dei dati."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        username: str,
        password: str,
        anno: int | None = None,
        server: str = BASE_HOST,
    ) -> None:
        # Server dell'anno in corso, scelto nella configurazione.
        self.server = server
        self._session = session
        self._username = username
        self._password = password
        # Anno di INIZIO scolastico richiesto (2025 = a.s. 2025/26); None = il piu' recente.
        self.anno = anno

        # Testi delle comunicazioni gia' visti, per _chiave_testo: leggerli costa
        # una richiesta ciascuno. Il testo della risposta corrente vale di piu'.
        self._testi: dict[tuple[str, ...], str] = {}

        self.token: str | None = None
        self.token_ap: str | None = None
        self.student_id: str | None = None
        # Lettere iniziali dell'ident ("G" genitore, "S" studente: da confermare
        # con un login reale). Servono a non chiedere i colloqui a chi non puo'.
        self.ident_prefisso: str = ""
        self.first_name: str = "Studente"
        self.newest_yy: int | None = None
        self.prev_host: str | None = None
        # Anni di inizio elencati nel portfolio, dal piu' recente (vuoto se non letti).
        self.anni_portfolio: list[int] = []
        # True se il server dell'anno in corso rifiuta i voti: l'anno non e' ancora
        # partito. Una richiesta fallita o una risposta non valida non cambia
        # questo stato.
        self.anno_non_iniziato = False
        # Anno in corso che ha gia' dato dati, anche se il server rifiuta i voti.
        self.anno_con_dati: int | None = None
        # the coordinator of the entry sets the pause after a 422
        self.in_pausa = lambda: False

    @property
    def credenziali(self) -> tuple[str, str]:
        """Utente e password dell'account, per creare un client gemello."""
        return self._username, self._password

    def copia_sessione_da(self, altro: CvvDashboardApi) -> None:
        """Prende lo stato di login di un altro client dello stesso account.

        Serve ai client per un anno scelto al volo: riusano i token gia' validi
        invece di fare un nuovo login sul registro.
        """
        self.token = altro.token
        self.token_ap = altro.token_ap
        self.student_id = altro.student_id
        self.ident_prefisso = altro.ident_prefisso
        self.first_name = altro.first_name
        self.newest_yy = altro.newest_yy
        self.prev_host = altro.prev_host
        self.anni_portfolio = list(altro.anni_portfolio)

    def anni_disponibili(self) -> list[int]:
        """Anni di inizio che si possono chiedere, dal piu' recente.

        E' l'unica regola per il menu della card, le richieste al volo, la
        configurazione e le opzioni: gli anni del portfolio, piu' quello appena
        concluso, che serve da ripiego quando il nuovo anno non e' partito.
        """
        if not self.newest_yy:
            return []
        return sorted(
            {self.newest_yy, self.newest_yy - 1, *self.anni_portfolio}, reverse=True
        )

    def anno_supportato(self, anno: int | None) -> bool:
        """True se si puo' scegliere l'anno; None segue il piu' recente."""
        return anno is None or anno in self.anni_disponibili()

    def _headers(self, token: str | None = None) -> dict[str, str]:
        h = {
            "User-Agent": USER_AGENT,
            "Z-Dev-Apikey": API_KEY,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if token:
            h["Z-Auth-Token"] = token
        return h

    async def login(self) -> None:
        """Autentica e riempie token, tokenAP, student_id, anno più recente."""
        # checked here, so that an internal retry obeys the pause too
        if self.in_pausa():
            raise CvvDashboardLoginInPausa()
        payload = {
            "uid": self._username,
            "pass": self._password,
            "ident": None,
            "otp": None,
        }
        try:
            async with asyncio.timeout(TIMEOUT_LOGIN):
                async with self._session.post(
                    f"https://{self.server}{LOGIN_URL}",
                    headers=self._headers(),
                    json=payload,
                ) as resp:
                    status = resp.status
                    try:
                        data = await resp.json(content_type=None)
                    except ValueError:  # per esempio una pagina HTML di manutenzione
                        data = None
        except TimeoutError as err:
            raise CvvDashboardApiError("Connessione fallita: tempo scaduto.") from err
        except aiohttp.ClientError as err:
            raise CvvDashboardApiError(f"Connessione fallita: {err}") from err

        # Il corpo della risposta non va nei messaggi: finirebbero nei log.
        if status == 422:
            # Password scaduta / va cambiata dal portale, oppure un rifiuto passeggero
            codice = _codice_errore(data)
            raise CvvDashboardLoginRifiutato(f"Login non processabile (422{codice}).")
        if status == 420:
            # temporaneo: riprovare piu' tardi, non chiedere di riautenticarsi
            raise CvvDashboardApiError(
                "Account bloccato temporaneamente (troppi tentativi). Riprovo piu' tardi."
            )
        if status in (401, 403):
            raise CvvDashboardAuthError("Credenziali errate.")
        if status != 200 or not isinstance(data, dict):
            raise CvvDashboardApiError(f"Login fallito ({status}).")

        token = data.get("token")
        token_ap = data.get("tokenAP")
        first_name = data.get("firstName") or "Studente"
        if (
            not isinstance(token, str)
            or not token
            or not isinstance(token_ap, str | None)
            or not isinstance(first_name, str)
        ):
            raise CvvDashboardApiError("Risposta di login non valida.")

        ident = data.get("ident")
        m = re.search(r"\d+", ident) if isinstance(ident, str) else None
        if not m:
            raise CvvDashboardApiError("Impossibile estrarre lo student_id dall'ident.")

        # Lo stato si salva solo a risposta valida: niente sessioni a meta'.
        self.token = token
        self.token_ap = token_ap
        self.first_name = first_name.capitalize()
        self.student_id = m.group()
        self.ident_prefisso = re.sub(r"[^A-Za-z]", "", ident[: m.start()]).upper()

        try:
            await self._resolve_years()
        except TimeoutError as err:
            raise CvvDashboardApiError("Lettura del portfolio: tempo scaduto.") from err

    async def _resolve_years(self) -> None:
        """Legge da myportfolio l'anno scolastico più recente e calcola il server storico."""
        async with asyncio.timeout(TIMEOUT_LOGIN):
            status, data = await self._get(
                self.server, "/rest/v1/xauth/myportfolio", self.token, solleva_timeout=True
            )
        anni: set[int] = set()
        riuscita = status == 200 and isinstance(data, dict)
        if riuscita:
            portfolio = data.get("portfolio")
            voci = portfolio.get("items") if isinstance(portfolio, dict) else None
            for item in voci if isinstance(voci, list) else []:
                info = item.get("personalInfo") if isinstance(item, dict) else None
                grezzo = info.get("schoolYY") if isinstance(info, dict) else None
                if not grezzo:
                    continue
                try:
                    valore = int(grezzo)
                except (TypeError, ValueError):
                    continue
                if 2000 <= valore <= 2099:
                    anni.add(valore)
        # Un solo stato coerente: anno piu' recente tra i validi, elenco e server storico.
        yy = max(anni) if anni else None
        self.newest_yy = yy
        self.anni_portfolio = sorted(anni, reverse=True)
        # 2026 -> web25 (anno concluso 2025/2026). Sottodominio = (anno inizio - 1) % 100.
        self.prev_host = host_storico(self.server, yy - 1) if yy else None
        _LOGGER.debug(
            "Anno più recente=%s, server storico=%s (portfolio %s)",
            yy,
            self.prev_host,
            "letto" if riuscita else "non disponibile",
        )

    @staticmethod
    def host_anno(anno: int, newest: int | None, server: str = BASE_HOST) -> str | None:
        """Server che ospita un dato anno scolastico.

        L'anno in corso sta sul server scelto, quelli conclusi su web{YY}
        (2025/26 -> web25 sullo stesso dominio). Senza l'anno piu' recente del
        portfolio, o per un anno successivo, non c'e' un server: ritorna None.
        """
        if newest is None or anno > newest:
            return None
        return server if anno == newest else host_storico(server, anno)

    def piani_anno(self) -> list[tuple[str, int | None, bool]]:
        """Server/anno da interrogare, in ordine di preferenza.

        Ogni elemento e' (host, anno_di_inizio, e_anno_concluso). Se l'utente ha
        scelto un anno preciso c'e' un solo piano; altrimenti si prova l'anno in
        corso e, se non e' ancora partito, si ripiega su quello appena concluso.
        L'elenco e' vuoto se il portfolio non conferma l'anno scelto.
        """
        if self.anno is not None:
            host = self.host_anno(self.anno, self.newest_yy, self.server)
            return [(host, self.anno, host != self.server)] if host else []

        piani: list[tuple[str, int | None, bool]] = [(self.server, self.newest_yy, False)]
        if self.prev_host:
            piani.append((
                self.prev_host,
                self.newest_yy - 1 if self.newest_yy else None,
                True,
            ))
        return piani

    def piani_di(self, anno: int | None) -> list[tuple[str, int | None, bool]]:
        """Piano dell'anno indicato; senza anno vale il primo di `piani_anno`.

        L'elenco e' vuoto se il portfolio non conferma l'anno.
        """
        if anno is None:
            return self.piani_anno()[:1]
        host = self.host_anno(anno, self.newest_yy, self.server)
        return [(host, anno, host != self.server)] if host else []

    def piani_dati(self) -> list[tuple[str, int | None, bool]]:
        """Piani per i dati della scheda: l'anno concluso solo se il nuovo non e' partito."""
        piani = self.piani_anno()
        return piani if self.anno_non_iniziato and not self._anno_provato() else piani[:1]

    def _anno_provato(self) -> bool:
        """True se l'anno in corso ha gia' dato dati: l'anno concluso non serve piu'."""
        return self.anno_con_dati is not None and self.anno_con_dati == self.newest_yy

    def _token_per(self, host: str) -> str | None:
        """Sul server dell'anno in corso vale `token`, sugli storici `tokenAP`."""
        return self.token if host == self.server else self.token_ap

    async def _get(
        self, host: str, path: str, token: str | None, solleva_timeout: bool = False
    ):
        """GET che ritorna (status, json|text). Non solleva su status != 200.

        Con `solleva_timeout` un tempo scaduto di aiohttp solleva TimeoutError
        invece di valere come un errore di rete.
        """
        url = f"https://{host}{path}"
        try:
            async with self._session.get(url, headers=self._headers(token)) as resp:
                status = resp.status
                try:
                    body = await resp.json(content_type=None)
                except TimeoutError:
                    raise
                except Exception:  # noqa: BLE001 - a volte tornano testo/redirect
                    body = await resp.text()
                return status, body
        except aiohttp.ClientError as err:
            # alcuni timeout di aiohttp sono sia ClientError sia TimeoutError
            if solleva_timeout and isinstance(err, TimeoutError):
                raise
            _LOGGER.debug("Errore rete su %s: %s", url, err)
            return None, str(err)

    async def _get_year_bound(self, resource: str, tollera_negato: bool = False):
        """Scarica una risorsa legata all'anno seguendo i piani di `piani_dati`.

        La richiesta dei voti segue `piani_anno` e decide se l'anno e' partito,
        finche' l'anno in corso non ha dato dati.
        Una richiesta fallita (rete, 5xx) non passa mai all'anno concluso.
        Una risposta dei voti non valida non dice che l'anno e' partito: se non
        lo era, resta il ripiego sull'anno concluso.

        Ritorna (body, host_usato, anno_inizio) oppure (None, None, None).
        Con `tollera_negato` un 401/403 non azzera il token e non solleva errori.
        """
        base = f"/rest/v1/students/{self.student_id}"
        voti = resource == "grades"

        piani = self.piani_anno() if voti and not self._anno_provato() else self.piani_dati()
        for host, anno, storico in piani:
            token = self._token_per(host)
            if not token:
                continue
            status, body = await self._get(host, f"{base}/{resource}", token)
            fallita = status is None or status >= 500 or status in STATI_TEMPORANEI
            if voti and not storico and self.anno is None and not fallita and status not in (401, 403):
                if status != 200:
                    self.anno_non_iniziato = True
                elif _voti_leggibili(body):
                    self.anno_non_iniziato = False
            if status == 200:
                if not (voti and not storico and self.anno_non_iniziato):
                    return body, host, anno
                _LOGGER.warning("grades: risposta REST non utilizzabile su %s", host)
                continue

            if status in (401, 403) and tollera_negato:
                _LOGGER.debug("%s su %s: accesso negato (%s)", resource, host, status)
                return None, None, None

            if status in (401, 403):
                # Token scaduto: azzeralo e chiedi un nuovo login al ciclo dopo.
                if host == self.server:
                    self.token = None
                else:
                    self.token_ap = None
                raise CvvDashboardTokenScaduto(f"Token scaduto su {host}.")

            if fallita:
                _LOGGER.warning("%s su %s: richiesta fallita (%s)", resource, host, status)
                break

            # L'anno in corso non è ancora partito: si passa al piano successivo.
            _LOGGER.debug("%s su %s: %s", resource, host, status)

        return None, None, None

    async def async_fetch(self) -> dict:
        """Scarica tutti i dati, rifacendo il login se il token e' scaduto."""
        # Senza un piano l'anno scelto non e' confermato: il login rilegge il portfolio.
        if not self.token or not self.piani_anno():
            await self.login()
        try:
            return await self._scarica()
        except CvvDashboardTokenScaduto:
            _LOGGER.debug("Token scaduto: rifaccio il login e riprovo")
            self.token = None
            self.token_ap = None
            await self.login()
            return await self._scarica()

    async def _scarica(self) -> dict:
        """Un giro completo di download, con degrado morbido se qualcosa non c'è."""
        if not self.piani_anno():
            # Nessuna richiesta: i dati di un altro anno non vanno sotto quello scelto.
            raise CvvDashboardApiError(
                f"Anno scolastico {self.anno}/{self.anno + 1} non disponibile: "
                "il portfolio non lo conferma."
            )
        result: dict = {
            "first_name": self.first_name,
            "student_id": self.student_id,
        }

        # --- Voti (+ media) --- risorsa legata all'anno ---------------------
        grades_body, gr_host, gr_year = await self._get_year_bound("grades")
        # senza host la richiesta e' fallita ed e' gia' nel log
        grades = _righe_valide(grades_body, "grades", _voto_valido) if gr_host else []
        result["grades"] = grades
        result["grades_year"] = gr_year
        # una risposta senza nessuna riga leggibile non e' un elenco vuoto valido
        valida = bool(gr_host) and _voti_leggibili(grades_body)
        result["grades_stato"] = "ok" if valida else "errore"
        result["media"] = _average(grades)

        # --- File / materiale dei docenti (didattica) ----------------------
        did_body, did_host, did_anno = await self._get_year_bound("didactics")
        # senza host la richiesta e' fallita ed e' gia' nel log
        result["didactics"], result["didactics_stato"] = (
            _materiale(did_body) if did_host else ([], "errore")
        )
        result["didactics_anno"] = did_anno if result["didactics_stato"] == "ok" else None

        # --- Note disciplinari ---------------------------------------------
        notes_body, _, result["notes_anno"] = await self._get_year_bound("notes/all")
        result["notes"], note_valide = _flatten_notes(notes_body)
        result["notes_stato"] = "ok" if note_valide else "errore"

        # --- Assenze, ritardi e uscite (solo lettura) ----------------------
        # Una richiesta fallita non deve far fallire l'aggiornamento.
        # Un 401 o 403 su questa risorsa facoltativa non azzera il token e non
        # ripete il login: se il token e' scaduto davvero, lo vedono le altre.
        try:
            abs_body, _, abs_anno = await self._get_year_bound(
                "absences/details", tollera_negato=True
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Assenze non disponibili: %s", err)
            abs_body = abs_anno = None
        # elenco vuoto ma valido (ok) o risposta fallita o non valida (errore):
        # vedi il coordinatore
        valide = assenze_valide(abs_body)
        result["assenze"] = normalizza_assenze(abs_body) if valide else []
        result["assenze_anno"] = abs_anno if valide else None
        result["assenze_stato"] = "ok" if valide else "errore"

        # --- Bacheca (globale: sta sempre sul server corrente) -------------
        try:
            async with asyncio.timeout(TIMEOUT_BACHECA):
                nb_status, nb_body = await self._get(
                    self.server,
                    f"/rest/v1/students/{self.student_id}/noticeboard",
                    self.token,
                )
        except TimeoutError:
            nb_status = nb_body = None
        nb_items = nb_body.get("items") if (nb_status == 200 and isinstance(nb_body, dict)) else None
        # una sola voce malformata rende non valida tutta la risposta
        nb_valida = isinstance(nb_items, list) and all(map(_comunicazione_valida, nb_items))
        result["noticeboard"] = nb_items if nb_valida else []
        for voce in result["noticeboard"]:
            voce["attachments"] = voce.get("attachments") or []
        # elenco vuoto ma valido (ok) o risposta fallita o non valida (errore):
        # vedi il coordinatore
        result["noticeboard_stato"] = "ok" if nb_valida else "errore"
        await self._aggiungi_testi(result["noticeboard"])

        # --- Agenda: gli endpoint a intervallo di date accettano solo le date
        # dell'anno attivo sul server interrogato, quindi vale solo per l'anno in
        # corso. Per gli anni conclusi ci pensa il portale web (vedi web.py).
        result["agenda"] = []
        # True when the reader removes rows: the Agenda is then not complete
        result["agenda_incompleta"] = False
        result["agenda_compiti_incompleti"] = False
        host, anno, _storico = self.piani_anno()[0]
        if anno:
            ag_status, ag_body = await self._get(
                host,
                f"/rest/v1/students/{self.student_id}/agenda/all/{anno}0901/{anno + 1}0831",
                self._token_per(host),
            )
            if ag_status == 200:
                result["agenda"] = eventi_rest(
                    _righe_valide(ag_body, "agenda", evento_valido)
                )
                righe = ag_body.get("agenda") if isinstance(ag_body, dict) else None
                if isinstance(righe, list):
                    result["agenda_incompleta"] = len(result["agenda"]) < len(righe)
                    result["agenda_compiti_incompleti"] = compiti_scartati(
                        righe, result["agenda"]
                    )

        return result


    @property
    def colloqui_possibili(self) -> bool:
        """False per un account studente: i colloqui sono per i genitori."""
        return self.ident_prefisso != "S"

    async def async_fetch_lezioni(self, inizio, fine) -> tuple[str, list[dict]]:
        """Lezioni (argomenti svolti) dell'anno in corso, in sola lettura.

        Ritorna (esito, voci). Esito: "ok", "non_disponibile" (accesso negato o
        funzione assente) oppure "errore". La rotta e i campi non sono confermati
        su un registro reale. Un 401 o 403 non azzera il token.
        """
        host, anno, storico = self.piani_anno()[0]
        token = self._token_per(host)
        if storico or not anno:
            return "ok", []
        if not token:
            # no token (login pause): this is not a valid empty list
            return "errore", []
        periodo = f"{formato_richiesta(inizio)}/{formato_richiesta(fine)}"
        status, body = await self._get(
            host, f"/rest/v1/students/{self.student_id}/lessons/{periodo}", token
        )
        if status in (401, 403, 404):
            return "non_disponibile", []
        if status != 200 or not lezioni_valide(body):
            _LOGGER.debug("Lezioni: richiesta fallita (%s)", status)
            return "errore", []
        return "ok", normalizza_lezioni(body)

    async def async_fetch_colloqui(self, inizio, fine) -> tuple[str, list[dict]]:
        """Slot dei colloqui e colloqui prenotati, in sola lettura (solo GET).

        Ritorna (esito, voci). Esito: "ok", "non_disponibile" (funzione assente
        per l'account o la scuola) oppure "errore". Le rotte e i campi non sono
        confermati su un registro reale. I colloqui non dipendono dall'anno:
        si usano il server corrente e il token normale.
        """
        if not self.colloqui_possibili:
            return "non_disponibile", []
        if not self.token:
            await self.login()
            if not self.colloqui_possibili:
                return "non_disponibile", []

        periodo = f"{formato_richiesta(inizio)}/{formato_richiesta(fine)}"
        for tentativo in (1, 2):
            base = f"/rest/v1/parents/{self.student_id}/talks"
            status, slot = await self._get(
                self.server, f"{base}/teachersframes2/{periodo}", self.token
            )
            if status in (401, 403) and tentativo == 1:
                # Puo' essere il token scaduto: rifai il login e riprova una volta.
                self.token = None
                self.token_ap = None
                await self.login()
                continue
            break
        if status in (401, 403, 404):
            return "non_disponibile", []
        if status != 200:
            _LOGGER.debug("Colloqui: richiesta degli slot fallita (%s)", status)
            return "errore", []

        # Senza i colloqui prenotati uno slot prenotato sembrerebbe libero: in quel
        # caso l'esito e' un errore e l'aggiornamento tiene l'elenco precedente.
        status, prenotati = await self._get(self.server, f"{base}/mytalks/{periodo}", self.token)
        if status != 200:
            _LOGGER.debug("Colloqui: richiesta dei prenotati fallita (%s)", status)
            return "errore", []
        _LOGGER.debug("Colloqui teachersframes2: %s", descrivi(slot))
        _LOGGER.debug("Colloqui mytalks: %s", descrivi(prenotati))
        try:
            return "ok", unisci(slot, prenotati)
        except RispostaNonRiconosciuta as err:
            # una risposta con dati sconosciuti non e' un elenco vuoto valido
            _LOGGER.warning(
                "Colloqui: risposta non riconosciuta (%s); teachersframes2 %s; mytalks %s",
                err, descrivi(slot), descrivi(prenotati),
            )
            return "errore_dati", []

    async def leggi_comunicazione(self, evt: str, pub: str | int) -> str | None:
        """Testo di una comunicazione della bacheca.

        ATTENZIONE: l'endpoint che restituisce il testo la marca anche come LETTA
        sul registro, esattamente come aprirla nell'app. Va quindi chiamato solo
        su comunicazioni gia' lette, oppure su richiesta esplicita dell'utente.

        Invia sempre la richiesta, anche con il testo in cache: un testo vuol dire
        che il portale ha confermato ora la lettura, None che non l'ha fatto.
        La cache serve solo alle anteprime, vedi _aggiungi_testi.

        Il server successivo si prova solo dopo un rifiuto (4xx). Dopo un esito
        incerto il registro puo' aver gia' ricevuto la lettura: non si ripete.
        """
        if not self.token:
            await self.login()

        path = f"/rest/v1/students/{self.student_id}/noticeboard/read/{evt}/{pub}/101"
        # La bacheca e' globale e vive sul server corrente: con un anno fissato nel
        # passato i piani hanno solo il server storico, quindi quello corrente va
        # aggiunto in coda (come per gli allegati).
        hosts = [host for host, _a, _s in self.piani_anno()]
        if self.server not in hosts:
            hosts.append(self.server)
        for host in hosts:
            token = self._token_per(host)
            if not token:
                continue
            try:
                async with self._session.post(
                    f"https://{host}{path}", headers=self._headers(token)
                ) as resp:
                    if 400 <= resp.status < 500:
                        continue
                    if resp.status != 200:
                        return None
                    body = await resp.json(content_type=None)
            except aiohttp.ClientError as err:
                _LOGGER.debug("Lettura comunicazione %s fallita su %s: %s", pub, host, err)
                return None
            except ValueError:
                _LOGGER.warning("Comunicazione %s: la risposta non e' JSON", pub)
                return None

            # HTTP 200 non garantisce la forma: si controlla ogni livello.
            item = body.get("item") if isinstance(body, dict) else None
            testo = item.get("text") if isinstance(item, dict) else None
            if isinstance(testo, str):
                return testo
            # nel log niente della risposta: puo' contenere testo privato
            _LOGGER.warning("Comunicazione %s: risposta senza un testo valido", pub)
            return None
        return None

    def ricorda_testo(self, voce: dict, testo: str) -> None:
        """Tiene in cache il testo di una comunicazione, per le anteprime."""
        chiave = _chiave_testo(voce)
        if chiave:
            self._testi[chiave] = testo

    async def _aggiungi_testi(self, comunicazioni: list) -> None:
        """Allega il testo alle comunicazioni della bacheca gia' lette.

        Si scarica solo se lo stato e' con certezza "letta". Le non lette e quelle
        di stato sconosciuto vengono saltate di proposito: scaricarne il testo le
        marcherebbe come lette, e quella dev'essere una scelta dell'utente
        (servizio `cvv_dashboard.leggi_comunicazione`), non un effetto collaterale
        dell'aggiornamento automatico.

        Il testo gia' presente nella risposta corrente non si sostituisce. La
        cache serve solo se manca, e solo per la stessa comunicazione. Con lo
        stesso evtCode e pubId su piu' voci il testo non si attribuisce.
        """
        ids = [(str(c.get("evtCode")), str(c.get("pubId"))) for c in comunicazioni]
        ripetute = {i for i in ids if ids.count(i) > 1}
        for c, i in zip(comunicazioni, ids):
            if i in ripetute:
                self._testi.pop(_chiave_testo(c), None)
            elif _ha_testo(c):
                self.ricorda_testo(c, c["text"])

        scaricati = 0
        orologio = asyncio.get_running_loop()
        scadenza = orologio.time() + TIMEOUT_TESTI
        for c, i in zip(comunicazioni[:TESTI_COMUNICAZIONI], ids):
            if _ha_testo(c) or i in ripetute:
                continue
            chiave = _chiave_testo(c)
            if chiave in self._testi:
                c["text"] = self._testi[chiave]
                c["testo_da_cache"] = True
                continue
            if stato_lettura(c) is not True or scaricati >= TESTI_PER_CICLO:
                continue
            adesso = orologio.time()
            if adesso >= scadenza:
                continue
            # l'errore di un testo resta su quella comunicazione
            try:
                async with asyncio.timeout_at(min(adesso + TIMEOUT_TESTO, scadenza)):
                    testo = await self.leggi_comunicazione(c.get("evtCode"), c.get("pubId"))
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning(
                    "Testo della comunicazione %s non disponibile (%s)",
                    "/".join(i), type(err).__name__,
                )
                continue
            if testo is not None:
                c["text"] = testo
                self.ricorda_testo(c, testo)
                scaricati += 1

    async def get_download_url(
        self,
        kind: str,
        *,
        evt: str | None = None,
        pub: str | None = None,
        num: str | int | None = None,
        content_id: str | int | None = None,
    ) -> str | None:
        """Ritorna l'URL diretto (cdndoc) di un allegato, seguendo il redirect 302.

        - kind="noticeboard": serve evt (evtCode), pub (pubId), num (attachNum)
        - kind="didactics":   serve content_id (contentId)

        L'endpoint REST risponde con un 302 verso cdndoc.spaggiari.eu con un token
        AUTH in query string: quell'URL è scaricabile direttamente dal browser.
        """
        if not self.token:
            await self.login()
        sid = self.student_id

        if kind == "noticeboard":
            path = f"/rest/v1/students/{sid}/noticeboard/attach/{evt}/{pub}/{num}"
        elif kind == "didactics":
            path = f"/rest/v1/students/{sid}/didactics/item/{content_id}"
        else:
            return None

        # Stessi server/token dei dati: se l'utente ha scelto un anno preciso,
        # l'allegato va cercato sul server di quell'anno. Il server corrente resta
        # pero' sempre in coda: la bacheca e' globale e vive li', quindi con un anno
        # fissato i suoi allegati si troverebbero altrimenti solo sul server storico.
        hosts = [host for host, _a, _s in self.piani_anno()]
        if self.server not in hosts:
            hosts.append(self.server)
        candidates = [(host, self._token_per(host)) for host in hosts]

        for host, tok in candidates:
            if not tok:
                continue
            try:
                async with self._session.get(
                    f"https://{host}{path}",
                    headers=self._headers(tok),
                    allow_redirects=False,
                ) as resp:
                    if resp.status in (301, 302, 303, 307, 308):
                        loc = resp.headers.get("Location")
                        if loc:
                            return loc
            except aiohttp.ClientError as err:
                _LOGGER.debug("Download %s fallito su %s: %s", kind, host, err)
        return None


def parse_anno(valore) -> int | None:
    """Interpreta l'anno scolastico scritto dall'utente.

    Accetta "25/26", "2025/2026", "25-26", "2025", "25" e restituisce sempre
    l'anno di INIZIO (2025). "ultimo", vuoto o None significano "il piu' recente
    disponibile" e restituiscono None.

    Il confronto ignora maiuscole e spazi, cosi' ANNO_ULTIMO puo' essere scritto
    come si preferisce ("ultimo", "Ultimo", ...) senza rompere il riconoscimento.

    Solleva ValueError se la stringa non contiene un anno riconoscibile.
    """
    if valore is None:
        return None
    if isinstance(valore, int):
        return valore if valore >= 100 else 2000 + valore

    testo = str(valore).strip().lower()
    if testo in SENZA_ANNO:
        return None

    numeri = re.findall(r"\d+", testo)
    if not numeri:
        raise ValueError(f"Anno scolastico non riconosciuto: {valore!r}")

    primo = int(numeri[0])
    if len(numeri[0]) <= 2:
        primo += 2000
    elif not 2000 <= primo <= 2099:
        raise ValueError(f"Anno scolastico fuori intervallo: {valore!r}")
    return primo


def anno_dei_dati(anno_scelto: int | None, data: dict) -> int | None:
    """Anno di inizio dei dati: quello scelto, o quello letto dai dati."""
    if anno_scelto is not None:
        return anno_scelto
    for source in (
        data.get("anno_dati"),
        data.get("grades_year"),
        data.get("compiti_anno"),
        data.get("agenda_anno"),
        data.get("note_anno"),
        data.get("scrutini_anno"),
    ):
        if source:
            try:
                year_start = parse_anno(source)
            except ValueError:
                continue
            if year_start is not None:
                return year_start
    return None


def righe_rest_anno(righe: list | None, year_start: int | None) -> list[dict]:
    """REST grades of the school year. Without a school year, all rows stay."""
    righe = righe or []
    if year_start is None:
        return righe
    return [g for g in righe if in_school_year(g.get("evtDate"), year_start)]


def _average(grades: list) -> float | None:
    numeri = (numero_voto(g.get("decimalValue")) for g in grades or [])
    vals = [n for n in numeri if n is not None]
    if not vals:
        return None
    return round(sum(vals) / len(vals), 2)


def _flatten_notes(body) -> tuple[list, bool]:
    """Note REST leggibili di tutti i tipi, e se la risposta e' utilizzabile.

    La risposta ha un elenco per tipo. Non e' utilizzabile se non e' un oggetto,
    o se non ha righe leggibili ma ha righe o elenchi errati: non e' un elenco
    vuoto valido. I messaggi non contengono mai valori della risposta.
    """
    if not isinstance(body, dict):
        return [], False
    out = []
    errate = 0
    for key, arr in body.items():
        if not isinstance(arr, list):
            errate += 1
            continue
        buone = [{**n, "_type": key} for n in arr if _nota_valida(n)]
        errate += len(arr) - len(buone)
        out.extend(buone)
    if errate:
        _LOGGER.warning("notes: scartati %d elementi REST non validi", errate)
    return out, bool(out) or not errate
