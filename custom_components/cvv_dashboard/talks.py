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

"""Colloqui con i docenti: intervallo di date, unione e ordinamento degli slot.

Solo funzioni pure, senza Home Assistant, cosi' si provano da sole.

ATTENZIONE: i nomi dei campi della risposta del registro NON sono confermati su
una risposta reale. `normalizza` accetta piu' nomi possibili per ogni campo e
lascia vuoto cio' che non trova. I nomi si confrontano senza distinguere
maiuscole e minuscole. La risposta degli slot puo' essere annidata
(docente -> frames -> orari liberi): `unisci` la espande. Se la risposta ha dati
che il parser non riconosce, `unisci` solleva `RispostaNonRiconosciuta`.
Da verificare con una sessione reale.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import urlsplit

# oggi piu' 27 giorni: 28 giorni di calendario in tutto
GIORNI_AVANTI = 27

STATO_DISPONIBILE = "disponibile"
STATO_PRENOTATO = "prenotato"


class RispostaNonRiconosciuta(ValueError):
    """La risposta ha dati, ma il parser non ne ricava nessun colloquio."""


# Nomi candidati dei campi (non confermati)
_CHIAVI_DATA = (
    "data", "date", "day", "start", "begin", "dateTime", "datetime", "frameDate", "talkDate",
)
_CHIAVI_INIZIO = (
    "ora_inizio", "startTime", "timeStart", "from", "start", "begin", "hourStart",
    "frameTimeFrom", "timeFrom", "startHour",
)
_CHIAVI_FINE = (
    "ora_fine", "endTime", "timeEnd", "to", "end", "hourEnd", "frameTimeTo", "timeTo", "endHour",
)
# A booked row has the times of the slot (`startHour`, `endHour`) and the times of the
# frame. Only the slot times are the times of the talk: the frame keys are not listed here.
_CHIAVI_INIZIO_PRENOTATO = (
    "startHour", "ora_inizio", "startTime", "timeStart", "from", "start", "begin", "hourStart",
    "timeFrom",
)
_CHIAVI_FINE_PRENOTATO = (
    "endHour", "ora_fine", "endTime", "timeEnd", "to", "end", "hourEnd", "timeTo",
)
_CHIAVI_DOCENTE = ("docente", "teacherName", "teacher", "teacherDesc", "name")
_CHIAVI_MATERIA = ("materia", "subjects", "subject", "subjectDesc")
_CHIAVI_AULA = ("aula", "room", "place", "location", "framePlace")
_CHIAVI_ORARI_LIBERI = ("freeSlotTimeRange", "freeSlots")
_CHIAVI_LINK = ("link", "url", "meetingUrl", "meetingLink", "remoteUrl", "live_link")
# "message" non si legge mai: puo' contenere testo privato.
# Solo i due campi di `mytalks` legati alla prenotazione si leggono, in ordine della fonte.
_CAMPI_MESSAGGIO = (("teacherMsg", "docente"), ("myMsg", "genitore"))
_MAX_MESSAGGIO = 2000
_CHIAVI_NOTE = ("note", "notes", "description", "desc")
# Ordine di precedenza: prima il flag specifico, per ultimo il campo generico.
# La struttura confermata di `mytalks` ha solo `flagByDist`, un booleano
# (vero = a distanza). Gli altri campi sono forme non confermate: valgono solo
# se il flag manca. Per il flag si accettano anche le stringhe "true" e "false",
# per prudenza. I numeri non si accettano finche' la risposta reale non li usa.
# Il tipo di ogni campo si vede nel log di debug (`descrivi`), mai i valori.
_CHIAVI_MODO = ("flagByDist", "modalita", "mode", "talkType", "remote", "type")
_CHIAVI_ID = ("id", "frameId", "talkId", "slotId")
# A booked talk is identified by `talkId`. Several talks can share one `frameId`,
# so the frame ID is kept in a separate field and never used as the talk ID.
_CHIAVI_ID_PRENOTATO = ("talkId", "id", "slotId")
_CHIAVI_FRAME_ID = ("frameId",)
_CHIAVI_POSIZIONE = ("pos", "slotPos", "position")
_CHIAVI_DOCENTE_ID = ("teacherId", "docente_id", "idTeacher")
_CHIAVI_PRENOTATO = ("prenotato", "booked", "isBooked", "reserved", "taken")
# No real response confirms the booking flags: only these values are read, the
# booleans, the integers 1 and 0, and the same values as text.
_TESTI_PRENOTATO = {"true": True, "1": True, "false": False, "0": False}
_LISTE_SLOT = ("teacher", "teachers", "frames", "slots", "items")
_LISTE_PRENOTATI = ("talks", "mytalks", "items", "bookings")
# a clock time, with optional seconds and time zone
_ORARIO = re.compile(r"(\d{1,2})[:.](\d{2})(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?")
# the dashes of a date do not separate two times
_SEPARATORE_ORARI = re.compile(r"\s+-\s+|\s*[–—]\s*|(?<=[:.]\d\d)-\s*")


def intervallo(oggi: date) -> tuple[date, date]:
    """Primo e ultimo giorno mostrati: oggi e i 27 giorni dopo."""
    return oggi, oggi + timedelta(days=GIORNI_AVANTI)


def formato_richiesta(giorno: date) -> str:
    """Data nel formato AAAAMMGG usato nel percorso della richiesta."""
    return giorno.strftime("%Y%m%d")


def _prima(voce: dict, chiavi: tuple[str, ...]):
    minuscole = {str(k).lower(): v for k, v in voce.items()}
    for chiave in chiavi:
        valore = minuscole.get(chiave.lower())
        if valore not in (None, "", [], {}):
            return valore
    return None


_MODO_DISTANZA = ("remote", "remoto", "distance", "distanza", "a distanza")
_MODO_PRESENZA = ("presence", "presenza", "in presenza", "local")


def _modo(voce: dict) -> str:
    """Modalita' del colloquio: "distanza", "presenza" o "" se non nota.

    I campi si leggono in ordine di precedenza: il primo con un valore
    riconosciuto vince. Un valore non riconosciuto non ferma la ricerca e
    non diventa mai "presenza".
    """
    minuscole = {str(k).lower(): v for k, v in voce.items()}
    for chiave in _CHIAVI_MODO:
        valore = minuscole.get(chiave.lower())
        if valore is True:
            return "distanza"
        if valore is False:
            return "presenza"
        if isinstance(valore, str):
            testo = " ".join(valore.split()).casefold()
            if chiave == "flagByDist" and testo in ("true", "false"):
                return "distanza" if testo == "true" else "presenza"
            if testo in _MODO_DISTANZA:
                return "distanza"
            if testo in _MODO_PRESENZA:
                return "presenza"
    return ""


def _flag_prenotato(voce: dict) -> bool | None:
    """Flag di prenotazione di una voce: vero, falso o `None` se non noto.

    I campi si leggono in ordine di precedenza: il primo con un valore
    riconosciuto vince. Un valore non riconosciuto non diventa mai "prenotato".
    """
    minuscole = {str(k).lower(): v for k, v in voce.items()}
    for chiave in _CHIAVI_PRENOTATO:
        valore = minuscole.get(chiave.lower())
        if isinstance(valore, bool):
            return valore
        if isinstance(valore, int) and valore in (0, 1):
            return valore == 1
        if isinstance(valore, str):
            flag = _TESTI_PRENOTATO.get(valore.strip().casefold())
            if flag is not None:
                return flag
    return None


def _testo(valore) -> str:
    if valore is None or isinstance(valore, (dict, list, bool)):
        return ""
    return str(valore).strip()


def _orario(testo: str) -> str:
    """Da un testo che e' solo un orario ricava HH:MM; vuoto se non e' un orario valido."""
    m = _ORARIO.fullmatch(testo)
    if not m:
        return ""
    ore, minuti = int(m.group(1)), int(m.group(2))
    return f"{ore:02d}:{minuti:02d}" if ore <= 23 and minuti <= 59 else ""


def _data_ora(valore) -> tuple[str, str]:
    """Da un testo data/ora ricava (AAAA-MM-GG, HH:MM); vuoto se non riconosce.

    L'orario si legge solo dopo la data e il separatore ("T" o spazio).
    """
    testo = _testo(valore)
    g = re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", testo)
    if g:
        parti, trovata = (g.group(3), g.group(2), g.group(1)), g
    else:
        m = re.match(r"^(\d{4})-?(\d{2})-?(\d{2})", testo)
        if not m:
            return "", ""
        parti, trovata = m.groups(), m
    try:
        iso = date(*(int(p) for p in parti)).isoformat()
    except ValueError:
        return "", ""
    resto = testo[trovata.end():]
    return iso, _orario(resto[1:].strip()) if resto[:1] in ("T", " ") else ""


def _ora(valore) -> str:
    """Orario HH:MM di un orario o di una data con orario; vuoto se non riconosce."""
    testo = _testo(valore)
    iso, ora_data = _data_ora(testo)
    return ora_data if iso else _orario(testo)


def _inizio_fine(testo: str) -> tuple[str, str]:
    """Inizio e fine di un intervallo "HH:MM - HH:MM"; vuoto l'estremo non riconosciuto."""
    inizio, *fine = _SEPARATORE_ORARI.split(testo, maxsplit=1)
    return _ora(inizio), _ora(fine[0]) if fine else ""


def _materia(valore) -> str:
    """Materie come testo unico: accetta un testo o un elenco di testi e oggetti."""
    if not isinstance(valore, list):
        valore = [valore]
    nomi = []
    for v in valore:
        if isinstance(v, dict):
            v = _prima(v, ("subjectDesc", "description", "desc", "name", "materia"))
        nome = _testo(v)
        if nome and nome not in nomi:
            nomi.append(nome)
    return ", ".join(nomi)


def _orari_slot(voce: dict) -> tuple[str, str]:
    """Inizio e fine dello slot prenotato. Gli orari del frame non si leggono."""
    return (
        _ora(_prima(voce, _CHIAVI_INIZIO_PRENOTATO)),
        _ora(_prima(voce, _CHIAVI_FINE_PRENOTATO)),
    )


def normalizza(voce, stato: str | None = None) -> dict | None:
    """Porta una voce del registro nello schema dell'integrazione."""
    if not isinstance(voce, dict):
        return None
    iso, ora_data = _data_ora(_prima(voce, _CHIAVI_DATA))
    inizio = _ora(_prima(voce, _CHIAVI_INIZIO)) or ora_data
    if not iso:
        return None
    modo = _modo(voce)
    prenotato = _flag_prenotato(voce) is True
    stato = stato or (STATO_PRENOTATO if prenotato else STATO_DISPONIBILE)
    chiavi_id = _CHIAVI_ID
    fine = _ora(_prima(voce, _CHIAVI_FINE))
    if stato == STATO_PRENOTATO:
        # same rules as `mytalks`: talk ID, never frame ID, and slot times first
        chiavi_id = _CHIAVI_ID_PRENOTATO
        slot_inizio, slot_fine = _orari_slot(voce)
        if slot_inizio or slot_fine:
            inizio, fine = slot_inizio or ora_data, slot_fine
    return {
        "id": _testo(_prima(voce, chiavi_id)),
        "docente_id": _testo(_prima(voce, _CHIAVI_DOCENTE_ID)),
        "data": iso,
        "ora_inizio": inizio,
        "ora_fine": fine,
        "docente": _testo(_prima(voce, _CHIAVI_DOCENTE)),
        "materia": _materia(_prima(voce, _CHIAVI_MATERIA)),
        "stato": stato,
        "modalita": modo,
        "aula": _testo(_prima(voce, _CHIAVI_AULA)),
        "link": _testo(_prima(voce, _CHIAVI_LINK)),
        "note": _testo(_prima(voce, _CHIAVI_NOTE)),
    }


def _elenco(corpo, chiavi: tuple[str, ...]) -> list:
    """Voci di una risposta: l'elenco principale o gli elenchi sotto le chiavi note.

    Solleva `RispostaNonRiconosciuta` se la risposta ha contenuto ma nessuna chiave nota.
    """
    if corpo in (None, "", [], {}):
        return []
    if isinstance(corpo, list):
        return corpo
    if isinstance(corpo, dict):
        minuscole = {str(k).lower(): v for k, v in corpo.items()}
        trovate = [minuscole[c.lower()] for c in chiavi if isinstance(minuscole.get(c.lower()), list)]
        if trovate:
            return [voce for elenco in trovate for voce in elenco]
    raise RispostaNonRiconosciuta("nessun elenco noto nella risposta")


def _orari(voce: dict) -> list[dict]:
    """Un frame con orari liberi diventa una voce per ogni orario libero.

    Uno slot libero ha solo i propri orari: quelli del frame non passano allo slot.

    Uno slot libero non eredita il flag di prenotazione del frame: e' prenotato
    solo se lo dice un flag dello slot stesso.
    """
    minuscole = {str(k).lower(): v for k, v in voce.items()}
    liberi = None
    for chiave in _CHIAVI_ORARI_LIBERI:
        if minuscole.get(chiave.lower()) is not None:
            liberi = minuscole[chiave.lower()]
            break
    if liberi is None:
        # no free-slot list at all: the frame is the only known time
        return [voce]
    if not isinstance(liberi, list):
        liberi = [liberi] if liberi else []
    # the ID and the booking flags of the frame are not values of a single slot
    del_frame = {"id", "frameid", "talkid", *(c.lower() for c in _CHIAVI_PRENOTATO)}
    # the times of the frame too; a key that can also give the date stays
    del_frame |= {c.lower() for c in _CHIAVI_INIZIO + _CHIAVI_FINE} - {
        c.lower() for c in _CHIAVI_DATA
    }
    risultato = []
    for libero in liberi:
        testo_orario = _testo(_prima(libero, ("time",))) if isinstance(libero, dict) else ""
        if isinstance(libero, dict) and not testo_orario:
            ora_inizio = _ora(_prima(libero, _CHIAVI_INIZIO_PRENOTATO))
            ora_fine = _ora(_prima(libero, _CHIAVI_FINE_PRENOTATO))
        else:
            ora_inizio, ora_fine = _inizio_fine(testo_orario or _testo(libero))
        if ora_inizio:
            copia = {k: v for k, v in voce.items() if str(k).lower() not in del_frame}
            copia["ora_inizio"] = ora_inizio
            copia["ora_fine"] = ora_fine
            if isinstance(libero, dict):
                copia["prenotato"] = _flag_prenotato(libero)
                copia["talkId"] = _prima(libero, ("talkId",))
            risultato.append(copia)
    # an empty list means that the frame has no free slot: no row
    return risultato


def _appiattisci(voci: list) -> list:
    """Espande docente -> frames -> orari liberi in voci piatte, con docente e materia."""
    piatte = []
    for voce in voci:
        if not isinstance(voce, dict):
            piatte.append(voce)
            continue
        frames = {str(k).lower(): v for k, v in voce.items()}.get("frames")
        if not isinstance(frames, list):
            piatte.extend(_orari(voce))
            continue
        for frame in frames:
            if not isinstance(frame, dict):
                piatte.append(frame)
                continue
            unita = dict(frame)
            for chiave in _CHIAVI_DOCENTE + _CHIAVI_MATERIA + _CHIAVI_DOCENTE_ID:
                valore = _prima(voce, (chiave,))
                if valore is not None and _prima(frame, (chiave,)) is None:
                    unita[chiave] = valore
            piatte.extend(_orari(unita))
    return piatte


def _leggi(voci: list) -> list[tuple[dict, dict]]:
    """Coppie (voce espansa del registro, riga normalizzata)."""
    candidate = _appiattisci(voci)
    lette = [(c, v) for c, v in ((c, normalizza(c)) for c in candidate) if v]
    if candidate and not lette:
        raise RispostaNonRiconosciuta("voci senza data riconosciuta")
    return lette


def link_valido(valore) -> str:
    """Il link se e' un indirizzo http o https con un nome host, altrimenti vuoto."""
    testo = _testo(valore)
    if not testo or re.search(r"\s", testo):
        return ""
    try:
        url = urlsplit(testo)
        host = url.hostname
    except ValueError:
        return ""
    return testo if url.scheme.lower() in ("http", "https") and host else ""


def _materie_per_docente(corpo_slot) -> dict[str, str]:
    """Materie di ogni docente di `teachersframes2`, unite per `teacherId`."""
    try:
        righe = _elenco(corpo_slot, _LISTE_SLOT)
    except RispostaNonRiconosciuta:
        return {}
    nomi: dict[str, list[str]] = {}
    for riga in righe:
        if not isinstance(riga, dict):
            continue
        chiave = _testo(_prima(riga, _CHIAVI_DOCENTE_ID))
        if not chiave:
            continue
        for nome in _materia(_prima(riga, _CHIAVI_MATERIA)).split(", "):
            if nome and nome not in nomi.setdefault(chiave, []):
                nomi[chiave].append(nome)
    return {k: ", ".join(v) for k, v in nomi.items()}


def _messaggi(voce: dict) -> list[dict]:
    """Messaggi di una riga prenotata, con il mittente. Valori vuoti o non testo si saltano."""
    minuscole = {str(k).lower(): v for k, v in voce.items()}
    messaggi = []
    for campo, mittente in _CAMPI_MESSAGGIO:
        valore = minuscole.get(campo.lower())
        testo = valore.strip() if isinstance(valore, str) else ""
        if testo:
            messaggi.append({"da": mittente, "testo": testo[:_MAX_MESSAGGIO]})
    return messaggi


def _prenotato(voce, materie: dict[str, str]) -> dict:
    """Un colloquio prenotato. Si copiano solo i campi sicuri noti.

    Contatti e password non si leggono mai. I messaggi restano in `messaggi`, che
    non esce mai dagli attributi: la card li chiede al comando websocket.
    Senza una data riconosciuta la riga resta "prenotato" con `dati` "parziali".
    """
    riga = {
        "id": "", "frame_id": "", "docente_id": "", "data": "", "ora_inizio": "", "ora_fine": "",
        "docente": "", "materia": "", "stato": STATO_PRENOTATO, "modalita": "",
        "aula": "", "link": "", "ha_link": False, "messaggi": [],
        "ha_messaggi": False, "dati": "parziali",
    }
    if not isinstance(voce, dict):
        return riga
    try:
        iso, ora_data = _data_ora(_prima(voce, _CHIAVI_DATA))
        modo_testo = _modo(voce)
        docente_id = _testo(_prima(voce, _CHIAVI_DOCENTE_ID))
        link = link_valido(_prima(voce, _CHIAVI_LINK))
        inizio = _ora(_prima(voce, _CHIAVI_INIZIO_PRENOTATO)) or ora_data
        fine = _ora(_prima(voce, _CHIAVI_FINE_PRENOTATO))
        docente = _testo(_prima(voce, _CHIAVI_DOCENTE))
        materia = materie.get(docente_id, "")
        messaggi = _messaggi(voce)
        # known fields stay even when the date is not recognized
        riga.update({
            "id": _testo(_prima(voce, _CHIAVI_ID_PRENOTATO)),
            "frame_id": _testo(_prima(voce, _CHIAVI_FRAME_ID)),
            "docente_id": docente_id,
            "data": iso,
            "ora_inizio": inizio,
            "ora_fine": fine,
            "docente": docente,
            "materia": materia,
            "modalita": modo_testo,
            "aula": _testo(_prima(voce, _CHIAVI_AULA)),
            "link": link,
            "ha_link": bool(link),
            "messaggi": messaggi,
            "ha_messaggi": bool(messaggi),
            "dati": "" if (iso and inizio and fine and docente) else "parziali",
        })
    except Exception:  # noqa: BLE001 - una riga strana non deve far fallire l'elenco
        return {**riga, "data": "", "ora_inizio": "", "ora_fine": "", "dati": "parziali"}
    return riga


def prenotati(corpo, corpo_slot=None) -> list[dict]:
    """Un colloquio prenotato per ogni riga di `mytalks`.

    Ogni riga, anche non riconosciuta, diventa un colloquio "prenotato". Le
    materie vengono da `teachersframes2`, unite per `teacherId`. Solleva
    `RispostaNonRiconosciuta` solo se la risposta non ha un elenco noto.
    """
    materie = _materie_per_docente(corpo_slot)
    righe = []
    viste = {}
    for voce in _elenco(corpo, _LISTE_PRENOTATI):
        riga = _prenotato(voce, materie)
        chiave = _chiave_prenotato(riga, voce)
        if chiave is not None:
            if chiave in viste:
                _completa(viste[chiave], riga)
                continue
            viste[chiave] = riga
        righe.append(riga)
    return righe


_CAMPI_UNIONE = (
    "frame_id", "docente_id", "data", "ora_inizio", "ora_fine",
    "docente", "materia", "modalita", "aula", "link", "messaggi",
)


def _completa(base: dict, altra: dict) -> None:
    """Riempie i campi vuoti di `base` con quelli di `altra`, stessa prenotazione.

    Se un campo ha valori diversi in tutte e due le righe, non si unisce nulla:
    `base` resta com'e'. `ha_link`, `ha_messaggi` e `dati` si ricalcolano.
    """
    for campo in _CAMPI_UNIONE:
        a, b = base.get(campo), altra.get(campo)
        if a and b and a != b:
            return
    _riempi(base, altra)


def _riempi(base: dict, altra: dict) -> None:
    """Copia in `base` i campi che le mancano. I campi pieni di `base` restano."""
    for campo in _CAMPI_UNIONE:
        if not base.get(campo) and altra.get(campo):
            base[campo] = altra[campo]
    base["ha_link"] = bool(base["link"])
    base["ha_messaggi"] = bool(base["messaggi"])
    if all(base[c] for c in ("data", "ora_inizio", "ora_fine", "docente")):
        base["dati"] = ""


def _chiave_prenotato(riga: dict, voce) -> tuple | None:
    """Chiave di identita' di un colloquio prenotato; `None` se non e' sicura.

    Con `talkId` (o un `id`) la chiave e' solo l'ID del colloquio. Senza ID la chiave
    e' composta: docente (ID, o nome se manca l'ID), data, inizio, fine e posizione
    dello slot. Il frame non conta. Una riga senza ID e senza data e ora, o senza
    ID e nome del docente, non si unisce mai a un'altra.
    """
    if riga.get("id"):
        return ("id", riga["id"])
    if not (riga.get("data") and riga.get("ora_inizio")):
        return None
    if riga.get("docente_id"):
        docente = ("id", riga["docente_id"])
    elif riga.get("docente"):
        docente = ("nome", riga["docente"])
    else:
        return None
    pos = _testo(_prima(voce, _CHIAVI_POSIZIONE)) if isinstance(voce, dict) else ""
    return ("slot", docente, riga["data"], riga["ora_inizio"], riga["ora_fine"], pos)


def descrivi(corpo) -> str:
    """Numero di righe, nomi e tipi dei campi di una risposta. Mai i valori."""
    if isinstance(corpo, dict):
        righe = [r for v in corpo.values() if isinstance(v, list) for r in v]
    elif isinstance(corpo, list):
        righe = corpo
    else:
        righe = []
    campi = {}
    for riga in righe:
        if isinstance(riga, dict):
            for chiave, valore in riga.items():
                campi.setdefault(str(chiave), type(valore).__name__)
    elenco = ", ".join(f"{k}:{t}" for k, t in sorted(campi.items())) or "-"
    return f"righe={len(righe)} campi={elenco}"


def _senza_ripetizioni(
    lette: list[tuple[dict, dict]], corpo_prenotati, righe: list[dict]
) -> list[dict]:
    """Righe degli slot, senza quelle che ripetono un colloquio di `mytalks`.

    L'identita' e' sicura solo con lo stesso `talkId`, la stessa data e gli stessi
    orari dello slot, tutti presenti. `mytalks` ha la priorita': il frame riempie
    solo i campi vuoti. I messaggi non si leggono mai dal frame.
    """
    con_talk_id = {
        _testo(_prima(v, ("talkId",)))
        for v in _elenco(corpo_prenotati, _LISTE_PRENOTATI) if isinstance(v, dict)
    } - {""}
    registro = {
        (r["id"], r["data"], r["ora_inizio"], r["ora_fine"]): r
        for r in righe
        if r["id"] in con_talk_id and r["data"] and r["ora_inizio"] and r["ora_fine"]
    }
    restanti = []
    for voce, riga in lette:
        base = None
        if riga["stato"] == STATO_PRENOTATO:
            talk_id = _testo(_prima(voce, ("talkId",)))
            base = registro.get((talk_id, riga["data"], *_orari_slot(voce)))
        if base is None:
            restanti.append(riga)
            continue
        _riempi(base, {
            **riga,
            "frame_id": _testo(_prima(voce, _CHIAVI_FRAME_ID)),
            "link": link_valido(riga["link"]),
        })
    return restanti


def unisci(corpo_slot, corpo_prenotati) -> list[dict]:
    """Un solo elenco con gli slot liberi e i colloqui prenotati.

    Gli slot vengono da `teachersframes2`, i prenotati da `mytalks`. Uno slot
    prenotato che ripete un colloquio di `mytalks` non diventa una seconda riga.
    Solleva `RispostaNonRiconosciuta` se la risposta degli slot ha dati che non
    si leggono.
    """
    lette = _leggi(_elenco(corpo_slot, _LISTE_SLOT))
    righe = prenotati(corpo_prenotati, corpo_slot)
    return _senza_ripetizioni(lette, corpo_prenotati, righe) + righe


def link_prenotato(voci: list[dict], id_colloquio) -> str:
    """Link di riunione di un colloquio prenotato, per id; vuoto se manca o non e' valido."""
    chiave = _testo(id_colloquio)
    if not chiave:
        return ""
    for v in voci or []:
        # a slot row that was not merged can have the same ID and no details
        if v.get("stato") == STATO_PRENOTATO and v.get("id") == chiave and v.get("ha_link"):
            return link_valido(v.get("link"))
    return ""


def messaggi_prenotato(voci: list[dict], id_colloquio) -> list[dict]:
    """Messaggi di un colloquio prenotato, per id; vuoto se manca l'id o la riga."""
    chiave = _testo(id_colloquio)
    if not chiave:
        return []
    for v in voci or []:
        if v.get("stato") == STATO_PRENOTATO and v.get("id") == chiave and v.get("messaggi"):
            return [dict(m) for m in v["messaggi"]]
    return []


def conta_prenotati(voci: list[dict]) -> int:
    """Colloqui prenotati con una data valida. Le righe senza data non si contano."""
    return sum(1 for v in voci if v.get("stato") == STATO_PRENOTATO and v.get("data"))


def filtra_ordina(voci: list[dict], oggi: date) -> list[dict]:
    """Tiene solo gli slot dell'intervallo e li ordina per data e ora, crescenti.
    I prenotati senza data restano in fondo."""
    primo, ultimo = intervallo(oggi)
    prima, dopo = primo.isoformat(), ultimo.isoformat()
    # un prenotato senza data resta sempre in elenco, in fondo
    dentro = [
        v for v in voci or []
        if prima <= (v.get("data") or "") <= dopo
        or (not v.get("data") and v.get("stato") == STATO_PRENOTATO)
    ]
    return sorted(
        dentro,
        key=lambda v: (not v.get("data"), v.get("data") or "", v.get("ora_inizio") or ""),
    )
