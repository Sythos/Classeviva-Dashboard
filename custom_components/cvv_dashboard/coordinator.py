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

"""DataUpdateCoordinator per ClasseViva."""
from __future__ import annotations

import asyncio
import copy
import logging
import math
import time
import weakref
from contextlib import contextmanager
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import (
    async_create_clientsession,
    async_get_clientsession,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    CvvDashboardApi,
    CvvDashboardApiError,
    CvvDashboardAuthError,
    CvvDashboardLoginInPausa,
    CvvDashboardLoginRifiutato,
    anno_dei_dati,
    parse_anno,
    righe_rest_anno,
    voto_prova_anno,
)
from .const import (
    ATTESA_DOPO_ERRORE,
    BASE_HOST,
    DOMAIN,
    PAUSA_422,
    TOLLERANZA_422,
    UPDATE_MINUTES,
    radice_unica,
    suffisso_server,
)
from .dates import in_school_year
from .first_read import STORE_VERSION, PrimaLettura, chiave_ambito
from .freshness import RIUSCITE
from .lessons import intervallo as intervallo_lezioni
from .notes import righe_della_nota, stato_nota, trova
from .talks import intervallo
from .web import CvvDashboardWebApi, CvvDashboardWebError, chiave_titolo

_LOGGER = logging.getLogger(__name__)


def _rimuovi_timer_422(hass: HomeAssistant, retry_scope: str) -> None:
    """Rimuove il timer 422 di una voce e i contenitori quando sono vuoti."""
    for chiave in (f"{DOMAIN}_primo_422", f"{DOMAIN}_ultimo_422"):
        timer = hass.data.get(chiave)
        if not isinstance(timer, dict):
            continue
        timer.pop(retry_scope, None)
        if not timer:
            hass.data.pop(chiave, None)


def anno_effettivo(coordinator: CvvDashboardCoordinator) -> int | None:
    """Anno di inizio dei dati del coordinatore: quello scelto, o quello letto dai dati."""
    return anno_dei_dati(coordinator.anno, coordinator.data or {})


def testi_da_aggiornare(comunicazioni: list[dict], anno: int | None) -> list[dict]:
    """Notices for which the portal can give a missing or a newer text.

    The card shows the number of these notices and async_testi_bacheca updates
    them. The portal lists only the notices that are still valid. The only link
    is the title, thus a repeated title in the school year gets no text.
    """
    if anno is not None:
        # L'elenco REST contiene tutti gli anni e l'aggancio e' solo il titolo:
        # il testo di un anno non deve finire su una comunicazione di un altro.
        # Anche il conteggio dei titoli usa solo le comunicazioni dell'anno.
        comunicazioni = [c for c in comunicazioni if in_school_year(c.get("pubDT"), anno)]
    # si contano anche le comunicazioni che hanno gia' il testo
    conteggio: dict[str, int] = {}
    for c in comunicazioni:
        chiave = chiave_titolo(c.get("cntTitle"))
        conteggio[chiave] = conteggio.get(chiave, 0) + 1
    # anche un testo preso dalla cache puo' essere vecchio
    return [
        c for c in comunicazioni
        if c.get("cntValidInRange") is not False
        and (not c.get("text") or c.get("testo_da_cache"))
        and conteggio[chiave_titolo(c.get("cntTitle"))] == 1
    ]


class _Accesso:
    """Login state that all the coordinators of one entry share."""

    def __init__(self) -> None:
        # one login at a time
        self.lock = asyncio.Lock()
        # a caller that waits for the lock gets the failure of the login before it
        self.falliti = 0
        self.errore: Exception | None = None
        # the REST clients of the account, also those of the year coordinators
        self.client: weakref.WeakSet[CvvDashboardApi] = weakref.WeakSet()
        # number of the 422 answers, to see a new one during a request
        self.rifiuti = 0


class CvvDashboardCoordinator(DataUpdateCoordinator):
    """Coordina il download periodico dei dati da ClasseViva."""

    def __init__(
        self,
        hass: HomeAssistant,
        username: str,
        password: str,
        anno: int | None = None,
        condiviso: CvvDashboardCoordinator | None = None,
        server: str = BASE_HOST,
        retry_scope: str | None = None,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=UPDATE_MINUTES),
        )
        self.anno = anno
        self._condiviso = condiviso
        # Esito degli aggiornamenti. Non usa last_update_success, che torna vero
        # anche con async_set_updated_data (lettura di una nota o comunicazione).
        self.successo_a: float | None = None
        self.errore_a: float | None = None
        self.aggiornato_il: str | None = None
        # l'ultimo errore e' un accesso rifiutato: riprovare da soli non serve
        self.accesso_rifiutato = False
        # Identifica una voce Home Assistant senza usare credenziali nella chiave.
        self._retry_scope = retry_scope or f"coordinator:{id(self)}"
        if condiviso is not None:
            server = condiviso.api.server
        self.api = CvvDashboardApi(
            async_get_clientsession(hass), username, password, anno, server
        )
        if condiviso is None:
            # Il portale web va su una sessione DEDICATA: usa i cookie di sessione PHP
            # e non vanno mescolati con quelli condivisi del resto di Home Assistant.
            self.web = CvvDashboardWebApi(
                async_create_clientsession(hass), username, password, server
            )
            self._lock = asyncio.Lock()
            self._accesso = _Accesso()
            # the web portal login obeys the same pause
            self.web.in_pausa = lambda: self._login_in_pausa(con_tolleranza=False)
            self.web.su_422 = self._avvia_pausa_422
        else:
            # Coordinatore per un anno scelto al volo: riusa login, token, sessione
            # del portale e blocco dell'istanza principale, cosi' non fa login in
            # piu' e non lavora mai in parallelo con lei sullo stesso account.
            self.api.copia_sessione_da(condiviso.api)
            self.web = condiviso.web
            self._lock = condiviso._lock
            self._accesso = condiviso._accesso
        self._accesso.client.add(self.api)
        # only an update can log in after the hours of tolerance
        self._in_aggiornamento = False
        self._rifiuti_visti = 0
        self.api.in_pausa = lambda: self._login_in_pausa(
            con_tolleranza=self._in_aggiornamento
        )

    @property
    def blocco_dati(self) -> asyncio.Lock:
        """Lock that an update holds. Take it before the login lock."""
        return self._lock

    @property
    def first_name(self) -> str:
        return self.api.first_name

    @property
    def etichetta_anno(self) -> str:
        """Anno scolastico scelto, come "25/26"; vuoto se si segue il piu' recente."""
        if self.anno is None:
            return ""
        return f"{self.anno % 100:02d}/{(self.anno + 1) % 100:02d}"

    @property
    def nome_dispositivo(self) -> str:
        """Nome del dispositivo: include l'anno solo se e' stato fissato."""
        etichetta = self.etichetta_anno
        return f"CVV Dashboard {self.first_name}" + (f" {etichetta}" if etichetta else "")

    @property
    def id_unico(self) -> str:
        """Radice degli unique_id: distingue le istanze con anni diversi."""
        return radice_unica(self.api.student_id or "unknown", self.anno, self.api.server)

    def attesa_riprova(self) -> int:
        """Secondi di pausa che restano dopo un aggiornamento fallito."""
        if self.errore_a is None:
            return 0
        return max(0, math.ceil(self.errore_a + ATTESA_DOPO_ERRORE - time.monotonic()))

    async def _async_update_data(self) -> dict:
        try:
            data = await self._aggiorna_con_sessione()
        except Exception as err:
            self.errore_a = time.monotonic()
            self.accesso_rifiutato = isinstance(err, ConfigEntryAuthFailed)
            raise
        self.errore_a = None
        self.accesso_rifiutato = False
        self.successo_a = time.monotonic()
        self.aggiornato_il = dt_util.now().isoformat(timespec="seconds")
        return data

    async def _aggiorna_con_sessione(self) -> dict:
        async with self._lock:
            if self._condiviso is not None:
                self.api.copia_sessione_da(self._condiviso.api)
            try:
                return await self._scarica_dati()
            except ConfigEntryAuthFailed:
                # Il coordinatore di un anno al volo non ha una voce: Home
                # Assistant non avvia la riautenticazione da solo. La avvia la
                # voce dell'istanza principale, che ignora le richieste doppie.
                if self._condiviso is not None and self._condiviso.config_entry:
                    self._condiviso.config_entry.async_start_reauth(self.hass)
                raise
            finally:
                if self._condiviso is not None and self.api.token:
                    self._condiviso.api.copia_sessione_da(self.api)

    def _primi_422(self) -> dict:
        """Ora del primo 422 per la voce Home Assistant.

        Sta in hass.data: se il primo aggiornamento fallisce, Home Assistant
        ricrea il coordinatore a ogni nuovo tentativo.
        """
        return self.hass.data.setdefault(f"{DOMAIN}_primo_422", {})

    def _azzera_422(self, rifiuti_visti: int | None = None) -> None:
        """End the pause. Keep it if a new 422 arrived during the request."""
        if rifiuti_visti is not None and rifiuti_visti != self._accesso.rifiuti:
            return
        _rimuovi_timer_422(self.hass, self._retry_scope)

    def _rifiuto_persistente(self) -> bool:
        """True se il login risponde 422 da troppo tempo: va chiesta la password."""
        adesso = time.monotonic()
        primo_422 = self._primi_422().setdefault(self._retry_scope, adesso)
        if adesso - primo_422 < TOLLERANZA_422:
            return False
        # Dopo la riautenticazione si riparte da zero. Un anno al volo lascia la
        # scadenza: la consuma l'istanza principale, o la ricarica della voce.
        if self._condiviso is None:
            self._azzera_422()
        return True

    def _login_in_pausa(self, con_tolleranza: bool = True) -> bool:
        """True se dopo un 422 e' presto per tentare un altro login.

        ClasseViva blocca l'indirizzo IP se i login si susseguono, e i primi
        tentativi di avvio di Home Assistant sono a pochi secondi l'uno dall'altro.
        Scadute le ore di tolleranza la pausa non vale: il login successivo
        decide se chiedere la password.

        Without `con_tolleranza` (services and downloads) the pause also applies
        after the hours of tolerance: only an update can ask for the password.
        """
        ultimo = self.hass.data.get(f"{DOMAIN}_ultimo_422", {}).get(self._retry_scope)
        if ultimo is None:
            return False
        adesso = time.monotonic()
        primo = self._primi_422().get(self._retry_scope, ultimo)
        if adesso - ultimo >= PAUSA_422:
            return False
        return not con_tolleranza or adesso - primo < TOLLERANZA_422

    def _avvia_pausa_422(self) -> None:
        """Dopo un login con risposta 422 toglie il token e avvia la pausa."""
        # every client of the account: an old token would skip the pause,
        # and a year coordinator could copy it back
        for client in self._accesso.client:
            client.token = None
            client.token_ap = None
        self._accesso.rifiuti += 1
        ultimi = self.hass.data.setdefault(f"{DOMAIN}_ultimo_422", {})
        adesso = time.monotonic()
        ultimi[self._retry_scope] = adesso
        # the tolerance starts at the first 422 of any path
        self._primi_422().setdefault(self._retry_scope, adesso)

    @contextmanager
    def _registra_accesso(self):
        """Record the failure of a call that can log in, for the next callers."""
        try:
            yield
        except Exception as err:
            self._accesso.falliti += 1
            self._accesso.errore = err
            if isinstance(err, CvvDashboardLoginRifiutato):
                self._avvia_pausa_422()
            raise

    async def async_con_accesso(self, chiamata):
        """Run `chiamata`, a call of self.api from a service or a download.

        The call can log in when there is no token. This method does that login
        first, with the pause and the lock of the entry.
        """
        await self._assicura_accesso()
        # no await between this point and the token check of the api method
        return await chiamata()

    async def _assicura_accesso(self) -> None:
        """Make sure that there is a token. Log in only outside the pause."""
        origine = self.api if self._condiviso is None else self._condiviso.api
        if not origine.token:
            falliti = self._accesso.falliti
            async with self._accesso.lock:
                if not origine.token:
                    if self._login_in_pausa(con_tolleranza=False):
                        raise CvvDashboardLoginInPausa()
                    if self._accesso.falliti != falliti:
                        raise self._accesso.errore
                    rifiuti = self._accesso.rifiuti
                    try:
                        with self._registra_accesso():
                            async with asyncio.timeout(30):
                                await origine.login()
                    except CvvDashboardLoginRifiutato:
                        raise
                    except Exception:
                        # a result other than 422 ends the run of the 422 answers
                        self._azzera_422(rifiuti)
                        raise
                    self._azzera_422(rifiuti)
        # a year update that holds the lock keeps its own token
        if self._condiviso is not None and not (
            self.api.token and self._accesso.lock.locked()
        ):
            self.api.copia_sessione_da(origine)

    async def _scarica_rest(self) -> dict:
        """REST download of one update. It can log in, so it holds the login lock."""
        async with self._accesso.lock:
            # a service or a download can have logged in during the wait
            if self._condiviso is not None and self._condiviso.api.token:
                self.api.copia_sessione_da(self._condiviso.api)
            if not self.api.token and self._login_in_pausa():
                raise UpdateFailed("Login in pausa dopo un 422: riprovo piu' tardi.")
            self._rifiuti_visti = self._accesso.rifiuti
            self._in_aggiornamento = True
            try:
                with self._registra_accesso():
                    async with asyncio.timeout(30):
                        data = await self.api.async_fetch()
            finally:
                self._in_aggiornamento = False
            # the callers that wait for the lock find the new token
            if self._condiviso is not None and self.api.token:
                self._condiviso.api.copia_sessione_da(self.api)
            return data

    async def _scarica_dati(self) -> dict:
        try:
            data = await self._scarica_rest()
        except UpdateFailed:
            raise
        except CvvDashboardLoginRifiutato as err:
            if self._rifiuto_persistente():
                raise ConfigEntryAuthFailed(str(err)) from err
            raise UpdateFailed(f"{err} Riprovo piu' tardi.") from err
        except CvvDashboardLoginInPausa as err:
            # an internal retry met the pause: keep it, and do not ask for the password
            raise UpdateFailed(str(err)) from err
        except CvvDashboardAuthError as err:
            # Un risultato diverso da 422 interrompe la sequenza dei rifiuti 422.
            self._azzera_422(self._rifiuti_visti)
            # Solo credenziali rifiutate: qui la riautenticazione ci sta, perche'
            # senza intervento dell'utente non si va avanti. Il token scaduto
            # NON passa di qui: lo gestisce api.py rifacendo il login da solo.
            self.api.token = None
            raise ConfigEntryAuthFailed(str(err)) from err
        except CvvDashboardApiError as err:
            # L'errore di un anno al volo non tocca il conteggio della voce.
            if self._condiviso is None:
                self._azzera_422(self._rifiuti_visti)
            raise UpdateFailed(str(err)) from err
        except Exception as err:  # noqa: BLE001
            # anche il timeout: il conteggio dei 422 riparte
            if self._condiviso is None:
                self._azzera_422(self._rifiuti_visti)
            raise UpdateFailed(f"Errore imprevisto ClasseViva: {err}") from err

        self._azzera_422(self._rifiuti_visti)

        await self._aggiungi_voti_web(data)
        anni_vuoti = data.get("voti_anni_vuoti", [])
        await self._segna_prima_lettura(data)
        await self._aggiungi_agenda_web(data)
        await self._aggiungi_compiti(data)
        await self._aggiungi_note_web(data)
        await self._aggiungi_scrutini_web(data)
        await self._aggiungi_colloqui(data)
        await self._aggiungi_lezioni(data)
        # NB: i testi delle comunicazioni non lette NON si scaricano qui.
        # Vedi async_testi_bacheca: si prendono solo su richiesta esplicita.
        data["anno_dati"] = self._anno_dati(data) or (self.data or {}).get("anno_dati")
        righe_web = bool(data.get("voti"))
        self._togli_altri_anni(data)
        # Conta l'anno della scheda: se il portale conferma che non ha voti, la
        # lettura e' riuscita anche se un altro anno e' fallito. Se invece le righe
        # erano di un altro anno e sono state tolte, la lettura e' fallita.
        if data["anno_dati"] in anni_vuoti:
            data["voti_web_stato"] = "ok"
        elif righe_web and not data.get("voti"):
            data["voti_web_stato"] = "errore"
        self._conserva_voti(data)
        self._conserva_precedenti(data)
        # il sensore Voti senza voti deve dire comunque l'anno: la card lo usa per il menu
        anno = data["anno_dati"]
        if anno and not data.get("grades_year"):
            data["grades_year"] = f"{anno}/{anno + 1}"
        return data

    # sezioni legate a un anno, con il campo che dice quale server ha risposto
    _SEZIONI_ANNO = (
        ("voti", "grades_year"), ("agenda", "agenda_anno"), ("compiti", "compiti_anno"),
        ("note_web", "note_anno"), ("scrutini", "scrutini_anno"), ("assenze", "assenze_anno"),
    )

    def _anno_dati(self, data: dict) -> int | None:
        """Anno di inizio dei dati della scheda, in base a chi ha risposto davvero.

        Il rifiuto dei voti non basta per dire che i dati sono dell'anno concluso:
        se l'anno in corso ha dato dati, anche in un giro precedente, vale quello.
        """
        if self.api.anno is not None:
            return self.api.anno
        piani = self.api.piani_anno()
        corrente = piani[0][1]
        if corrente is None or len(piani) < 2:
            return corrente
        # una risposta vuota non prova niente: contano solo le sezioni con dati
        anni = {
            parse_anno(data[campo])
            for sezione, campo in self._SEZIONI_ANNO
            if data.get(sezione) and data.get(campo)
        }
        # l'agenda REST viene chiesta solo al server dell'anno in corso
        if data.get("agenda") and data.get("agenda_fonte") == "rest":
            anni.add(corrente)
        # dei voti REST contano solo quelli con data e voto dell'anno in corso
        if any(voto_prova_anno(v, corrente) for v in data.get("grades") or []):
            anni.add(corrente)
        if corrente in anni:
            # si registra anche quando l'anno e' gia' partito: un rifiuto
            # successivo dei voti non deve riportare la scheda all'anno concluso
            self.api.anno_con_dati = corrente
        if not self.api.anno_non_iniziato:
            return corrente
        return corrente if self.api.anno_con_dati == corrente else corrente - 1

    # per ogni campo dell'anno, i valori di una sezione senza dati (il primo e' l'elenco)
    _SEZIONI_VUOTE = (
        ("grades_year", {
            "voti": [], "grades": [], "medie_materia": [], "medie_periodo": {},
            "periodi": {}, "media": None, "grades_year": None, "voti_fonte": "rest",
        }),
        ("agenda_anno", {
            "agenda": [], "agenda_anno": None, "agenda_fonte": "rest", "agenda_stato": "errore",
            "agenda_compiti_incompleti": False,
        }),
        ("compiti_anno", {
            "compiti": [], "compiti_anno": None, "compiti_fonte": None,
            "compiti_stato": "errore",
        }),
        ("note_anno", {"note_web": [], "note_anno": None, "note_fonte": "rest"}),
        ("scrutini_anno", {"scrutini": [], "scrutini_anno": None}),
        ("assenze_anno", {"assenze": [], "assenze_anno": None, "assenze_stato": "errore"}),
        ("didactics_anno", {
            "didactics": [], "didactics_anno": None, "didactics_stato": "errore",
        }),
        ("notes_anno", {"notes": [], "notes_anno": None, "notes_stato": "errore"}),
    )

    def _togli_altri_anni(self, data: dict) -> None:
        """Toglie le sezioni che non sono dell'anno della scheda.

        L'anno concluso resta disponibile nella card, scegliendolo dal menu. Un
        elenco vuoto di un anno successivo resta: non porta dati di un altro anno.
        """
        anno_scheda = data.get("anno_dati")
        if anno_scheda is None:
            return
        for campo, vuota in self._SEZIONI_VUOTE:
            anno = parse_anno(data[campo]) if data.get(campo) else None
            if anno is None or anno == anno_scheda:
                continue
            if anno < anno_scheda or data.get(next(iter(vuota))):
                data.update(copy.deepcopy(vuota))

    # i campi dei voti descrivono una sola lettura: si tengono o si cambiano insieme
    _CAMPI_VOTI = tuple(_SEZIONI_VUOTE[0][1])

    def _conserva_voti(self, data: dict) -> None:
        """Dopo una lettura fallita tiene tutti i voti della lettura precedente.

        Vale la lettura precedente del portale anche se il REST ha risposto. Senza
        voti del portale, una risposta REST valida sostituisce i dati precedenti.
        Un elenco vuoto ma valido del portale non fa tenere niente.

        A partial read ("parziale") has a grade with an invalid date. It does
        not replace a good previous read that has rows. Without such a read, the
        valid rows are shown with the state "errore". A fresh REST read replaces
        a previous read that has only REST rows.

        Scrive anche "voti_stato", lo stato dei voti mostrati: "ok" (lettura
        attuale), "conservato" (lettura fallita, resta quella di una lettura
        riuscita) o "errore" (lettura fallita, nessun dato valido). Un elenco
        REST senza righe dell'anno scolastico, senza il portale, non prova che non
        ci siano voti.
        """
        vecchi = self.data or {}
        # the same projection as the sensors: a row of another year proves nothing
        righe_rest = righe_rest_anno(data.get("grades"), anno_dei_dati(self.anno, data))
        letti = data.get("voti_web_stato") == "ok" or bool(righe_rest)
        data["voti_stato"] = "ok" if letti else "errore"
        parziale = data.get("voti_web_stato") == "parziale"
        if parziale and data.get("voti"):
            data["voti_stato"] = "errore"
        if not vecchi or data.get("voti_web_stato") == "ok":
            return
        # i voti di un altro anno scolastico non si portano in quello nuovo
        if vecchi.get("anno_dati") not in (None, data.get("anno_dati")):
            return
        if parziale:
            righe = vecchi.get("voti") or righe_rest_anno(
                vecchi.get("grades"), anno_dei_dati(self.anno, vecchi)
            )
            if not righe or vecchi.get("voti_stato") not in ("ok", "conservato"):
                return
        if not vecchi.get("voti") and data.get("grades_stato") == "ok":
            if parziale:
                # the fresh REST rows stay: remove the partial web rows
                data.update(voti=[], medie_materia=[], medie_periodo={},
                            periodi={}, voti_fonte="rest")
                data["voti_stato"] = "ok" if righe_rest else "errore"
            return
        for campo in self._CAMPI_VOTI:
            if campo in vecchi:
                data[campo] = vecchi[campo]
            else:
                data.pop(campo, None)
        riuscita = vecchi.get("voti_stato") in ("ok", "conservato")
        data["voti_stato"] = "conservato" if riuscita else "errore"
        _LOGGER.debug("Voti non aggiornati: tengo la lettura precedente")

    # sezioni che possono restare vuote se una delle due fonti non risponde
    _SEZIONI = (
        "agenda", "compiti", "note_web", "scrutini", "noticeboard", "didactics", "notes",
        "colloqui", "assenze", "lezioni",
    )
    # sezioni che non dipendono dall'anno scolastico
    _SEZIONI_SENZA_ANNO = ("noticeboard", "colloqui")

    def _conserva_precedenti(self, data: dict) -> None:
        """Tiene i dati dell'ultimo aggiornamento riuscito per le sezioni vuote.

        Ogni ciclo ricostruisce tutto da zero: se il portale (o il REST) non
        risponde, quella sezione resterebbe vuota e in dashboard i dati
        sparirebbero, per poi ricomparire solo al giro dopo. Meglio mostrare
        il dato precedente, che e' comunque quello vero.

        Una sezione che tiene il dato precedente ha lo stato "conservato". Vale
        anche per un elenco vuoto confermato da una lettura riuscita.
        """
        vecchi = self.data or {}
        errori = ("errore", "errore_dati")
        # i dati di un altro anno scolastico non si portano in quello nuovo
        altro_anno = vecchi.get("anno_dati") not in (None, data.get("anno_dati"))
        # A removed homework row stays a problem until a complete Agenda read.
        if not altro_anno and data.get("agenda_stato") == "errore":
            data["agenda_compiti_incompleti"] = bool(
                data.get("agenda_compiti_incompleti")
                or vecchi.get("agenda_compiti_incompleti")
            )
        for chiave in self._SEZIONI:
            if chiave == "lezioni":
                # le lezioni hanno un anno proprio, che puo' differire da anno_dati
                if vecchi.get("lezioni_anno") != data.get("lezioni_anno"):
                    continue
            elif altro_anno and chiave not in self._SEZIONI_SENZA_ANNO:
                continue
            # i colloqui si tengono solo dopo una richiesta fallita: un elenco
            # vuoto ma valido significa che non ci sono piu' slot
            if chiave == "colloqui" and data.get("colloqui_stato") not in ("errore", "errore_dati"):
                continue
            # le assenze si tengono solo dopo una richiesta fallita, non per un elenco vuoto valido
            if chiave == "assenze" and data.get("assenze_stato") != "errore":
                continue
            # la bacheca si tiene solo dopo una richiesta fallita o non valida
            if chiave == "noticeboard" and data.get("noticeboard_stato") != "errore":
                continue
            if chiave == "lezioni" and data.get("lezioni_stato") != "errore":
                continue
            if chiave == "didactics" and data.get("didactics_stato") != "errore":
                continue
            if chiave == "compiti" and data.get("compiti_stato") != "errore":
                continue
            if chiave == "agenda" and data.get("agenda_stato") != "errore":
                continue
            # le note REST si tengono solo dopo una risposta non utilizzabile
            if chiave == "notes" and data.get("notes_stato") != "errore":
                continue
            # note e scrutini del portale: un vuoto confermato toglie le righe; dopo
            # un errore la lettura buona precedente vale piu' di una parziale
            portale = chiave in ("note_web", "scrutini")
            if portale and data.get(f"{chiave}_stato") not in errori:
                continue
            stato = f"{chiave}_stato"
            # un elenco vuoto confermato e' un dato buono: si tiene anche lui
            vuoto_buono = not data.get(chiave) and vecchi.get(stato) in RIUSCITE
            if vuoto_buono or ((portale or not data.get(chiave)) and vecchi.get(chiave)):
                # la card dice ancora perche' i colloqui non sono aggiornati
                if chiave == "colloqui" and data.get(stato) == "errore_dati":
                    data["colloqui_causa"] = "errore_dati"
                data[chiave] = vecchi.get(chiave) or []
                data[stato] = "conservato"
                if chiave == "assenze":
                    # l'anno dell'elenco tenuto resta quello della lettura buona
                    data["assenze_anno"] = vecchi.get("assenze_anno")
                elif chiave == "didactics":
                    data["didactics_anno"] = vecchi.get("didactics_anno")
                elif chiave == "agenda":
                    data["agenda_anno"] = vecchi.get("agenda_anno")
                    data["agenda_fonte"] = vecchi.get("agenda_fonte")
                elif chiave == "notes":
                    data["notes_anno"] = vecchi.get("notes_anno")
                elif chiave == "note_web":
                    data["note_anno"] = vecchi.get("note_anno")
                    data["note_fonte"] = vecchi.get("note_fonte")
                elif chiave == "scrutini":
                    data["scrutini_anno"] = vecchi.get("scrutini_anno")
                elif chiave == "compiti":
                    data["compiti_anno"] = vecchi.get("compiti_anno")
                    data["compiti_fonte"] = vecchi.get("compiti_fonte")
                _LOGGER.debug("Sezione '%s' non aggiornata: tengo il dato precedente", chiave)

    async def _aggiungi_note_web(self, data: dict) -> None:
        """Note disciplinari e annotazioni: il REST le espone sempre vuote."""
        data.setdefault("note_fonte", "rest")
        web = await self._chiedi_al_portale("note", self.web.async_fetch_note)
        data["note_web_stato"] = (web or {}).get("stato", "errore")
        if not web or not web.get("note"):
            return
        data["note_web"] = web["note"]
        data["note_anno"] = web.get("anno")
        data["note_fonte"] = web.get("fonte") or "web"

    async def async_leggi_nota(self, chiave: str) -> dict:
        """Legge una sola nota su richiesta dell'utente: registra la presa visione.

        Ritorna {"esito", "testo"}. Esito: "letta" (confermata dal portale),
        "errore" (lettura non registrata), "incerta" (stato della nota non
        confermato) oppure "non_trovata". Prima della richiesta l'elenco viene
        riletto senza effetti: cosi' dopo un esito incerto non si invia di nuovo
        una lettura che il portale ha gia' registrato.
        """
        async with self._lock:
            if self._condiviso is not None:
                self.api.copia_sessione_da(self._condiviso.api)
            student_id = self.api.student_id
            nota = trova((self.data or {}).get("note_web"), student_id, chiave)
            if nota is None:
                return {"esito": "non_trovata", "testo": ""}
            if nota.get("letta", True):
                return {"esito": "letta", "testo": nota.get("testo") or ""}

            nuove = await self._rileggi_note(nota)
            if nuove is None:
                return {"esito": "errore", "testo": ""}
            stato = stato_nota(nuove, nota)
            if stato == "letta":
                return self._pubblica_note(nuove, nota)
            if stato != "non_letta":
                return {"esito": "incerta", "testo": ""}

            esito, testo = await self.web.async_segna_nota_letta(
                nota["host"], student_id, nota["evento_codice"], nota["nota_id"]
            )
            if esito == "rifiutata":
                return {"esito": "errore", "testo": ""}
            if esito == "ok" and testo:
                return self._segna_letta(nota, testo)

            # Manca il testo o la conferma: si controlla con una richiesta passiva.
            nuove = await self._rileggi_note(nota)
            stato = stato_nota(nuove, nota)
            if stato == "letta":
                return self._pubblica_note(nuove, nota)
            # un elenco che la mostra ancora da leggere smentisce la conferma
            if esito == "ok" and stato != "non_letta":
                return self._segna_letta(nota, "")
            return {"esito": "incerta", "testo": ""}

    async def _rileggi_note(self, nota: dict) -> list[dict] | None:
        """Elenco delle note dallo stesso server e anno di `nota`, senza effetti."""
        host = nota["host"]
        piano = (host, nota.get("anno_inizio"), host != self.api.server)
        try:
            async with asyncio.timeout(60):
                web = await self.web.async_fetch_note([piano])
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Controllo delle note non riuscito (%s)", type(err).__name__)
            return None
        return web.get("note") or None

    def _segna_letta(self, nota: dict, testo: str) -> dict:
        """Segna in memoria una lettura confermata e aggiorna i sensori."""
        nota["letta"] = True
        nota["letta_ora"] = True
        nota["testo"] = testo
        self.async_set_updated_data(self.data)
        return {"esito": "letta", "testo": testo}

    def _pubblica_note(self, nuove: list[dict], nota: dict) -> dict:
        """Sostituisce l'elenco con quello riletto, che conferma la lettura."""
        # stato_nota "letta" garantisce una sola riga con quegli identificatori
        riga = righe_della_nota(nuove, nota)[0]
        riga["letta_ora"] = True
        self.data["note_web"] = nuove
        self.data["note_web_stato"] = "ok"
        self.async_set_updated_data(self.data)
        return {"esito": "letta", "testo": riga.get("testo") or ""}

    async def _aggiungi_colloqui(self, data: dict) -> None:
        """Colloqui con i docenti, in sola lettura, per oggi e i 27 giorni dopo.

        Un anno concluso non ha colloqui. Una richiesta fallita non fa fallire
        l'aggiornamento: si registra l'esito e restano gli altri dati.
        """
        data["colloqui"] = []
        if self.api.piani_anno()[0][2]:
            data["colloqui_stato"] = "ok"
            return
        inizio, fine = intervallo(dt_util.now().date())
        try:
            # il login rifatto per i colloqui usa lo stesso blocco e la stessa pausa
            async with self._accesso.lock:
                if not self.api.token and self._login_in_pausa():
                    raise CvvDashboardLoginInPausa()
                with self._registra_accesso():
                    async with asyncio.timeout(30):
                        esito, voci = await self.api.async_fetch_colloqui(inizio, fine)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Colloqui non disponibili: %s", err)
            esito, voci = "errore", []
        data["colloqui_stato"] = esito
        data["colloqui"] = voci

    async def _aggiungi_lezioni(self, data: dict) -> None:
        """Lezioni dell'ultima settimana, in sola lettura.

        Una richiesta fallita non fa fallire l'aggiornamento: si registra
        l'esito e si tiene l'elenco precedente.
        """
        inizio, fine = intervallo_lezioni(dt_util.now().date())
        try:
            async with asyncio.timeout(30):
                esito, voci = await self.api.async_fetch_lezioni(inizio, fine)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Lezioni non disponibili: %s", err)
            esito, voci = "errore", []
        data["lezioni_stato"] = esito
        # le lezioni sono sempre del primo piano, anche quando anno_dati e' quello concluso
        data["lezioni_anno"] = self.api.piani_anno()[0][1]
        data["lezioni"] = voci

    async def _aggiungi_scrutini_web(self, data: dict) -> None:
        """Pagelle ed esiti di scrutinio pubblicati per lo studente."""
        data.setdefault("scrutini", [])
        web = await self._chiedi_al_portale("scrutini", self.web.async_fetch_scrutini)
        data["scrutini_stato"] = (web or {}).get("stato", "errore")
        if not web or not web.get("scrutini"):
            return
        data["scrutini"] = web["scrutini"]
        data["scrutini_anno"] = web.get("anno")

    async def async_testi_bacheca(self) -> dict[str, int]:
        """Completa la bacheca con i testi presi dal portale, su richiesta.

        Il portale restituisce il testo insieme all'elenco, senza passare
        dall'endpoint REST che segnerebbe la comunicazione come letta. NON viene
        chiamato a ogni aggiornamento: durante le prove una comunicazione non
        letta è comunque passata a letta, e finché non è chiaro se dipenda da
        questa chiamata conviene che sia l'utente a decidere quando farla.

        Ritorna "completate": quante comunicazioni sono state completate. Aggiunge
        "scartate" (righe del portale non valide) o "errori" solo se ce ne sono.
        """
        # stessa sessione del portale e stessi dati di un aggiornamento in corso
        async with self._lock:
            comunicazioni = (self.data or {}).get("noticeboard") or []
            # lo stesso anno delle righe mostrate dalla card, anche in Automatico
            anno = anno_effettivo(self)
            mancanti = testi_da_aggiornare(comunicazioni, anno)
            if not mancanti:
                return {"completate": 0}
            try:
                async with asyncio.timeout(30):
                    testi, scartate = await self.web.async_fetch_testi_bacheca(
                        self.api.piani_di(anno)
                    )
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Testi bacheca dal portale non disponibili: %s", err)
                return {"completate": 0, "errori": 1}
            if testi is None:
                return {"completate": 0, "errori": 1}
            if scartate:
                _LOGGER.warning("Testi bacheca: %d righe del portale non valide", scartate)

            # Il testo si aggancia solo se la chiave indica una sola comunicazione
            # per parte: per le comunicazioni REST lo garantisce testi_da_aggiornare.
            completate = 0
            confermate = 0
            for c in mancanti:
                righe = testi.get(chiave_titolo(c.get("cntTitle"))) or []
                if len(righe) != 1 or not righe[0]:
                    continue
                testo = righe[0]
                # il portale da' il testo su una riga: se e' lo stesso, resta il
                # formato, e il testo della cache non e' piu' da controllare
                if testo == " ".join((c.get("text") or "").split()):
                    if c.pop("testo_da_cache", False):
                        confermate += 1
                    continue
                c["text"] = testo
                c["testo_da_portale"] = True
                if c.pop("testo_da_cache", False):
                    self.api.ricorda_testo(c, testo)
                completate += 1
            if completate or confermate:
                self.async_set_updated_data(self.data)
            if scartate:
                return {"completate": completate, "scartate": scartate}
            return {"completate": completate}

    async def _aggiungi_voti_web(self, data: dict) -> None:
        """Integra i voti presi dal portale web (l'API REST non li espone).

        Se lo scraping fallisce l'aggiornamento NON deve saltare: bacheca, file dei
        docenti e agenda restano validi, i voti semplicemente restano quelli REST.
        """
        data.setdefault("voti_fonte", "rest")
        web = await self._chiedi_al_portale("voti", self.web.async_fetch_voti)
        data["voti_web_stato"] = (web or {}).get("stato", "errore")
        data["voti_anni_vuoti"] = (web or {}).get("anni_vuoti", [])
        if not web or not web.get("voti"):
            return

        data["voti"] = web["voti"]
        data["medie_materia"] = web["medie_materia"]
        data["medie_periodo"] = web["medie_periodo"]
        data["periodi"] = web["periodi"]
        data["media"] = web["media"]
        data["grades_year"] = web.get("anno") or data.get("grades_year")
        data["voti_fonte"] = web.get("fonte") or "web"

    async def _segna_prima_lettura(self, data: dict) -> None:
        """Add the date of the first read to each grade of a complete web read.

        A confirmed empty web page saves an empty baseline for its school year.
        The REST grades have no safe identity: they get no date.
        A partial web read saves nothing for its grades and gives no date.
        """
        for anno_vuoto in data.pop("voti_anni_vuoti", []):
            prima = self._prima_lettura(anno_vuoto)
            if prima is not None:
                await prima.async_baseline_vuota()
        if data.get("voti_web_stato") == "parziale":
            return
        if data.get("voti_fonte") == "rest" or not data.get("voti"):
            return
        try:
            anno = parse_anno(data.get("grades_year"))
        except ValueError:
            return
        prima = self._prima_lettura(anno)
        if prima is not None:
            await prima.async_aggiorna(data["voti"], dt_util.now().date().isoformat())

    def _prima_lettura(self, anno: int | None) -> PrimaLettura | None:
        """Return the first-read tracker of the server, student and school year."""
        studente = self.api.student_id
        if anno is None or not studente:
            return None
        ambito = chiave_ambito(str(studente), anno)
        # The server marker is only in the name of the store: the grade keys
        # inside the store do not change.
        nome = ambito + suffisso_server(self.api.server)
        # One tracker for each scope in hass.data: every coordinator of the
        # scope shares it, so no coordinator keeps a stale copy of the store.
        registro: dict[str, PrimaLettura] = self.hass.data.setdefault(
            f"{DOMAIN}_prima_lettura", {}
        )
        prima = registro.get(nome)
        if prima is None:
            archivio = Store(self.hass, STORE_VERSION, f"{DOMAIN}.first_read_{nome}")
            prima = registro[nome] = PrimaLettura(archivio, ambito)
        return prima

    async def _aggiungi_agenda_web(self, data: dict) -> None:
        """Integra compiti, annotazioni e prenotazioni d'aula presi dal portale web.

        Il portale e' la fonte preferita anche ad anno iniziato: e' l'unica che
        distingue i tipi di evento (serve ai calendari separati per colore) e
        l'unica raggiungibile per l'anno concluso, visto che sul server storico
        gli endpoint REST a intervallo di date rifiutano le date di quell'anno.
        Se non risponde restano i dati REST, gia' nello stesso schema.
        """
        data.setdefault("agenda_fonte", "rest")
        web = await self._chiedi_al_portale(
            "agenda",
            lambda piani: self.web.async_fetch_agenda(piani, self.api.student_id),
        )
        # "errore": a portal read failed and no events came. A valid empty list is "ok".
        # The REST rows stay in the data. With "errore" they can be incomplete.
        # A removed REST row also makes them incomplete.
        rest_incompleta = data.get("agenda_incompleta")
        data["agenda_stato"] = (
            "errore" if rest_incompleta else (web or {}).get("stato", "errore")
        )
        if not web or not web.get("agenda"):
            return

        # The previous year is only a fallback for a year that has not started.
        # It must not replace the REST events of the current year.
        anno_piano = self.api.piani_anno()[0][1]
        anno_web = web.get("anno_inizio")
        if (
            data.get("agenda") and anno_piano is not None
            and anno_web is not None and anno_web != anno_piano
        ):
            # a failed read of the current year leaves the REST rows incomplete
            data["agenda_stato"] = (
                "errore" if web.get("incompleta") or rest_incompleta else "ok"
            )
            return

        # the portal rows replace the REST rows, and their state replaces the REST state
        data["agenda_stato"] = web.get("stato", "errore")
        data["agenda_compiti_incompleti"] = web.get("compiti_scartati", False)
        data["agenda"] = web["agenda"]
        data["agenda_anno"] = web.get("anno")
        data["agenda_fonte"] = web.get("fonte") or "web"

    async def _aggiungi_compiti(self, data: dict) -> None:
        """Read homework from the family portal, without changing Agenda."""
        data.setdefault("compiti", [])
        data["compiti_stato"] = "errore"
        web = await self._chiedi_al_portale(
            "homework",
            lambda piani: self.web.async_fetch_compiti(piani, self.api.student_id),
        )
        # a partial read has the state "errore" and valid rows: keep them
        if not web or (web.get("stato") != "ok" and not web.get("compiti")):
            return
        data["compiti"] = web.get("compiti") or []
        data["compiti_anno"] = web.get("anno")
        data["compiti_fonte"] = web.get("fonte")
        data["compiti_stato"] = web["stato"]

    async def _chiedi_al_portale(self, cosa: str, metodo):
        """Chiama il portale web senza far fallire l'intero aggiornamento."""
        try:
            async with asyncio.timeout(60):
                return await metodo(self.api.piani_dati())
        except CvvDashboardWebError as err:
            _LOGGER.warning("%s dal portale web non disponibili: %s", cosa.capitalize(), err)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Errore imprevisto sul portale web (%s): %s", cosa, err)
        return None
