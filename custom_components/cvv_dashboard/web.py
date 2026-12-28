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

"""Client per il registro WEB "classico" di ClasseViva (backend PHP legacy).

Perche' serve, visto che c'e' gia' l'API REST (api.py)?
    Perche' voti e agenda dell'anno concluso NON passano dall'API REST:
      * /rest/v1/students/{id}/grades torna sempre {"grades": []} (ed e'
        esattamente il motivo per cui anche l'app ufficiale non mostra nulla
        in "anno precedente");
      * gli endpoint a intervallo di date (agenda, lessons, absences) sul
        server storico accettano solo date dell'anno NUOVO ("invalid date
        range: dates must be between 20260901 and 20271231"), quindi l'agenda
        dell'anno concluso e' irraggiungibile via REST.
    Entrambe le cose vivono solo nel portale web, un'applicazione PHP separata.

Catena di autenticazione (ricostruita dall'HAR del browser, ago 2026):

 1. POST https://web.spaggiari.eu/auth-p7/app/default/AuthApi4.php?a=aLoginPwd
    form-urlencoded: cid, uid, pwd, pin, target
    -> JSON con data.auth.loggedIn=true e cookie PHPSESSID sul dominio
       ".spaggiari.eu" (wildcard: vale quindi anche per web25.spaggiari.eu).

 2. Per l'ANNO PRECEDENTE non basta il cookie: la sessione va "estesa" al
    server storico con un giro di SSO interno
        GET /home/app/default/xasapi.php?a=lap&bu=https://web25.spaggiari.eu
            &ru=/home/&fu=xasapi-ERROR.php
    (a=lap = "login anno precedente"). Senza questo passaggio web25 rimbalza
    su login.php?msasr=on anche con il PHPSESSID valido.

 3. Voti:  GET /cvv/app/default/genitori_voti.php  -> HTML da cui fare scraping.
    Agenda: POST /fml/app/default/agenda_studenti.php?ope=get_events
            (start/end come timestamp unix, piu' classe_id preso dalla pagina)
            -> JSON, la stessa sorgente che alimenta il fullCalendar del sito.
            With the new portal interface (/_nuxt/):
            GET /rest/w1/students/{id}/agendav2/all/{YYYYMMDD}/{YYYYMMDD}
            -> JSON {"agenda": [...]} with the fields of the REST API.

Il portale rifiuta lo User-Agent dell'app (403): serve quello di un browser.

Struttura della pagina voti:
    <tr class="riga_materia_componente" sessione="S1" materia_id="...">
        <div class="materia_desc">nome materia</div>
        <td class="registro cella_voto" componente="1" evento_id="12345">
            <span class="voto_data cella_data">23/10</span>
            <div class="cella_div f_reg_voto_positivo" title="Scritto/Grafico">
                <p class="...">7 1/2</p>
Le righe "riga_competenza_default" sono nascoste (display:none) e vanno saltate,
cosi' come le celle con evento_id vuoto (segnaposto della griglia).
"""
from __future__ import annotations

import asyncio
import hashlib
import html as htmllib
import json
import logging
import re
from datetime import date, datetime
from html import unescape
from urllib.parse import urlsplit

import aiohttp

from .const import BASE_HOST, WEB_USER_AGENT, voto_in_scala
from .dates import (
    anno_scolastico,
    data_agenda,
    evento_valido,
    eventi_rest,
    flag_giornata,
    ora_locale,
    orario_evento,
)
from .homeworks import compiti_scartati, scadenza_valida

_LOGGER = logging.getLogger(__name__)

LOGIN_PATH = "/auth-p7/app/default/AuthApi4.php?a=aLoginPwd"
LOGIN_PAGE = "/home/app/default/login.php"
MENU_PATH = "/home/app/default/menu_webinfoschool_studenti.php?custcode="
VOTI_PATH = "/cvv/app/default/genitori_voti.php"
AGENDA_PATH = "/fml/app/default/agenda_studenti.php"
# The Agenda of the new portal interface.
AGENDA_V2_PATH = "/rest/w1/students/{student_id}/agendav2/all/{inizio}/{fine}"
HOMEWORKS_PATH = "/rest/w1/students/{student_id}/homeworks/index"
NOTE_PATH = "/fml/app/default/gioprof_note_studente.php"
# Lettura di una nota: registra la presa visione. La rotta viene da descrizioni
# della comunita' e non e' confermata su un account famiglia reale.
NOTA_LETTA_PATH = "/rest/w1/students/{student_id}/notes/{tipo}/read/{nota_id}"
TIMEOUT_LETTURA_NOTA = 30
# Risposte con cui il server rifiuta la richiesta senza eseguirla.
STATI_RIFIUTO = (400, 401, 403, 404, 405, 409, 422)
BACHECA_PATH = "/sif/app/default/bacheca_personale.php"
SCRUTINI_PATH = "/sol/app/default/documenti_sol.php"
PUBBLICAZIONI_PATH = "/sol/app/default/pubblicazioni.php"
SSO_PREV_PATH = "/home/app/default/xasapi.php?a=lap&bu=https://{host}&ru=/home/&fu=xasapi-ERROR.php"

# Il portale usa "componente" per indicare il tipo di prova.
COMPONENTI = {"1": "Scritto/Grafico", "2": "Orale", "3": "Pratico"}

# Voti espressi a lettere (dalla legenda della pagina): non entrano nella media.
VOTI_LETTERA = {
    "b": "Buono", "dc": "Discreto", "ds": "Distinto", "i": "Insufficiente",
    "m": "Molto", "ms": "Moltissimo", "nav": "Non avvalentesi",
    "nc": "Non classificato", "nv": "Non valutato", "o": "Ottimo",
    "s": "Sufficiente",
}

# Simboli che modificano il voto base: mezzo punto e i quarti.
MODIFICATORI = {"½": 0.5, "+": 0.25, "-": -0.25}

# Tipi di evento dell'agenda, come li marca il fullCalendar del portale.
# Vengono scaricati tutti: e' calendar.py a dividerli in calendari distinti,
# perche' in Home Assistant il colore si assegna per calendario, non per evento.
TIPO_COMPITI = "compiti"
TIPO_NOTA = "nota"
TIPO_PRENOTAZIONE = "prenotazione"
TIPO_AULA_VIRTUALE = "aule_virtuali"

# Le prenotazioni d'aula ("3 AULA 3") sono due terzi degli eventi e ripetono
# sempre lo stesso titolo: restano fuori dal calendario riepilogativo e dal
# sensore, ma hanno un calendario tutto loro.
TIPI_RUMOROSI = {TIPO_PRENOTAZIONE}

_RE_SESSIONI = re.compile(r'<li><a href="#(S\d+)">(.*?)</a></li>')
_RE_RIGA = re.compile(
    r'<tr class="riga_materia_componente"[^>]*sessione="(?P<sess>[^"]*)"'
    r'[^>]*materia_id="(?P<mid>[^"]*)"(?P<body>.*?)</tr>', re.S)
_RE_MATERIA = re.compile(r'class="materia_desc"[^>]*>(?P<name>.*?)</div>', re.S)
_RE_CELLA = re.compile(
    r'<td class="registro cella_voto[^"]*"[^>]*componente="(?P<comp>\d+)"'
    r'[^>]*evento_codice="(?P<code>[^"]*)"[^>]*evento_id="(?P<eid>[^"]*)"[^>]*>'
    r'(?P<cell>.*?)</td>', re.S)
_RE_DATA = re.compile(r'class="voto_data cella_data">(?P<d>[^<]*)</span>')
_RE_VALORE = re.compile(
    r'class="(?P<cls>[^"]*cella_div[^"]*)"[^>]*title="(?P<title>[^"]*)"[^>]*>\s*'
    r'<p[^>]*>(?P<val>.*?)</p>', re.S)
# cella con un voto: i segnaposto della griglia hanno l'evento_id vuoto
_RE_EVENTO_VOTO = re.compile(r'evento_id="[^"]+"')
_RE_VAR_JS = r'var\s+{nome}\s*=\s*"([^"]*)"'

# Pagina Note: tabella con Autore | Data | Nota | Tipo di nota.
_RE_TABELLA_NOTE = re.compile(r'<table[^>]+id="sort_table".*?<tbody>(?P<corpo>.*?)</tbody>', re.S)
_RE_RIGA_NOTE = re.compile(r"<tr[^>]*>(?P<riga>.*?)</tr>", re.S)
_RE_CELLA_NOTE = re.compile(r"<td[^>]*>(?P<cella>.*?)</td>", re.S)
# Una nota non ancora letta mostra un pulsante al posto del testo. La lettura
# avviene solo su richiesta dell'utente: vedi async_segna_nota_letta.
_RE_NOTA_DA_LEGGERE = re.compile(r'class="[^"]*leggi_nota', re.S)
_RE_NOTA_ID = re.compile(r'nota_id="([^"]*)"')
_RE_NOTA_EVENTO = re.compile(r'evento_codice="([^"]*)"')
_RE_APERTURA_NOTE = re.compile(r'<table[^>]+id="sort_table"[^>]*>')

# Pagina Scrutini: i documenti stanno in DUE posti. Quelli generati su richiesta
# (pagelle) in una variabile JavaScript; quelli gia' pronti (pagellini, recuperi)
# come righe HTML con l'indirizzo in "xhref".
_RE_DOCUMENTI = re.compile(r"var\s+documenti\s*=\s*(?P<json>\[.*?\])\s*;", re.S)
_RE_DOC_DIRETTO = re.compile(
    r'<span\s+xhref="(?P<url>[^"]+)"\s+class="(?P<cls>[^"]*)"\s+desc="(?P<desc>[^"]*)"'
    r'\s+sess="(?P<sess>[^"]*)"', re.S)
_RE_VAR_DOCUMENTI = re.compile(r"var\s+documenti\b")
_RE_XHREF = re.compile(r"""xhref\s*=\s*["']([^"']*)""")

# Il portale distingue tre cose: le "Annotazioni del docente" (comunicazioni),
# i "Richiami" (materiale, compiti, comportamento: avvisi, non sanzioni) e le
# "Note disciplinari" vere e proprie. Le prime due stanno insieme fra le
# annotazioni - i richiami evidenziati - e solo le note restano disciplinari.
CATEGORIA_ANNOTAZIONE = "annotazione"
CATEGORIA_DISCIPLINARE = "disciplinare"


class CvvDashboardWebError(Exception):
    """Errore nel portale web legacy."""


def _testo(frammento: str) -> str:
    """Toglie i tag e normalizza le entita' HTML."""
    return htmllib.unescape(re.sub(r"<[^>]+>", "", frammento)).replace("\xa0", " ").strip()


def _riga_singola(testo: str) -> str:
    """Compatta gli a capo: i titoli dell'agenda sono spesso multiriga."""
    return " ".join((testo or "").split())


def voto_a_numero(voto: str) -> float | None:
    """Converte il voto testuale del registro in un numero.

    Convenzioni ClasseViva: mezzo = 0.5, "+" = un quarto in piu',
    "-" = un quarto in meno. I voti a lettera non sono convertibili.
    The base grade and the result must be on the school scale.
    """
    v = (voto or "").strip().replace(" ", "")
    if not v:
        return None
    delta = 0.0
    while v and v[-1] in MODIFICATORI:
        delta += MODIFICATORI[v[-1]]
        v = v[:-1]
    if not v:
        return None
    try:
        base = float(v.replace(",", "."))
    except ValueError:
        return None
    if voto_in_scala(base) is None:
        return None
    return voto_in_scala(round(base + delta, 2))


def _data_completa(data: str, anno_inizio: int | None) -> str | None:
    """Da "23/10" a "2025-10-23": l'anno si deduce dall'anno scolastico.

    Settembre-dicembre stanno nell'anno di inizio, gennaio-agosto in quello dopo.
    None means that the date does not exist in the calendar. With a school year,
    a date that is missing or not readable also gives None. Without a school
    year, such a text does not change.
    """
    try:
        giorno, mese = (int(x) for x in data.split("/")[:2])
    except ValueError:
        return None if anno_inizio else data
    if anno_inizio:
        anno = anno_inizio if mese >= 9 else anno_inizio + 1
    else:
        anno = 2000  # a leap year: 29/02 can be correct
    try:
        completa = date(anno, mese, giorno)
    except (ValueError, OverflowError):
        return None
    return completa.isoformat() if anno_inizio else data


def parse_voti(pagina: str, anno_inizio: int | None = None) -> dict:
    """Estrae voti e periodi dall'HTML di genitori_voti.php.

    A grade with an invalid date is not in "voti". "date_non_valide" counts them.
    """
    periodi = {k: _testo(v) for k, v in _RE_SESSIONI.findall(pagina)}
    voti: list[dict] = []
    date_non_valide = 0

    for riga in _RE_RIGA.finditer(pagina):
        sessione, corpo = riga.group("sess"), riga.group("body")
        m = _RE_MATERIA.search(corpo)
        materia = _testo(m.group("name")) if m else ""

        for cella in _RE_CELLA.finditer(corpo):
            if not cella.group("eid"):
                continue  # segnaposto vuoto della griglia
            contenuto = cella.group("cell")
            mv = _RE_VALORE.search(contenuto)
            if not mv:
                continue
            valore = _testo(mv.group("val"))
            if not valore:
                continue

            md = _RE_DATA.search(contenuto)
            data_breve = _testo(md.group("d")) if md else ""
            classi = mv.group("cls")
            data_completa = _data_completa(data_breve, anno_inizio)
            if data_completa is None:
                date_non_valide += 1
                continue

            voti.append({
                "sessione": sessione,
                "periodo": periodi.get(sessione, sessione),
                "materia": materia,
                "data": data_completa,
                "data_breve": data_breve,
                "voto": valore,
                "valore": voto_a_numero(valore),
                "tipo": COMPONENTI.get(cella.group("comp"), cella.group("comp")),
                "prova": _testo(mv.group("title")),
                "descrizione": VOTI_LETTERA.get(valore.lower()),
                "negativo": "f_reg_voto_negativo" in classi,
                "escluso_media": "f_reg_voto_dettaglio" in classi,
                "evento_id": cella.group("eid"),
            })

    voti.sort(key=lambda v: (v["data"] or "", v["materia"]), reverse=True)
    return {"periodi": periodi, "voti": voti, "date_non_valide": date_non_valide}


def pagina_voti_vuota(pagina: str) -> bool:
    """True se la pagina dei voti e' riconosciuta e non ha nessun voto.

    Servono le schede dei periodi: una pagina diversa (errore, manutenzione) non
    e' un elenco vuoto. Lo stesso vale se ci sono voti che il parser non legge.
    """
    return bool(_RE_SESSIONI.search(pagina)) and not _RE_EVENTO_VOTO.search(pagina)


def _media(voti: list[dict]) -> float | None:
    vals = [v["valore"] for v in voti
            if v.get("valore") is not None and not v.get("escluso_media")]
    return round(sum(vals) / len(vals), 2) if vals else None


def calcola_medie(voti: list[dict]) -> dict:
    """Media generale, per materia e per periodo (solo voti numerici in media)."""
    per_materia: dict[str, list] = {}
    per_periodo: dict[str, list] = {}
    for v in voti:
        per_materia.setdefault(v["materia"], []).append(v)
        per_periodo.setdefault(v["periodo"], []).append(v)

    medie_materia = []
    for materia, elenco in sorted(per_materia.items()):
        media = _media(elenco)
        if media is not None:
            medie_materia.append({
                "materia": materia,
                "media": media,
                "voti": len(elenco),
                "insufficienze": sum(1 for v in elenco if v.get("negativo")),
            })

    return {
        "media": _media(voti),
        "medie_materia": medie_materia,
        "medie_periodo": {
            p: _media(e) for p, e in sorted(per_periodo.items())
            if _media(e) is not None
        },
    }


def parse_eventi(eventi: list[dict]) -> list[dict]:
    """Normalizza gli eventi del fullCalendar nello schema dell'API REST.

    Cosi' calendar.py e il sensore Agenda continuano a leggere gli stessi campi
    (evtDatetimeBegin/evtDatetimeEnd/subjectDesc/notes/authorName/evtCode) sia
    che i dati arrivino dal REST sia che arrivino dal portale. Il campo "tipo"
    e' in piu' rispetto al REST e serve a smistare gli eventi per calendario.
    An event without a valid start date is not used.
    """
    fuori: list[dict] = []
    for e in eventi or []:
        tipo = (e.get("tipo") or "").lower()
        intera = flag_giornata(e.get("allDay")) is True
        inizio = data_agenda(e.get("start"), intera)
        if not inizio:
            continue
        fine = data_agenda(e.get("end"), intera or "T" not in inizio)
        materia = _riga_singola(e.get("materia_desc") or "")
        autore = _riga_singola(e.get("autore_desc") or "")

        fuori.append({
            **orario_evento(e.get("allDay"), inizio, fine or inizio),
            "subjectDesc": materia or autore,
            "notes": _riga_singola(e.get("title") or ""),
            "authorName": autore,
            "evtCode": "AGHW" if tipo == TIPO_COMPITI else "AGNT",
            "evtId": e.get("id"),
            "tipo": tipo,
        })

    scartati = len(eventi or []) - len(fuori)
    if scartati:
        _LOGGER.warning("Agenda: ignored %s events with an invalid date", scartati)
    fuori.sort(key=lambda x: x["evtDatetimeBegin"])
    return fuori


def _eventi_validi(eventi) -> bool:
    """True for a list of events that `parse_eventi` can read.

    An empty list is valid. A list with items needs at least one valid start date.
    """
    if not isinstance(eventi, list):
        return False
    campi = ("tipo", "materia_desc", "autore_desc", "title")
    if not all(
        isinstance(e, dict) and all(isinstance(e.get(c) or "", str) for c in campi)
        for e in eventi
    ):
        return False
    return not eventi or any(data_agenda(e.get("start")) for e in eventi)


class _EventiRest(list):
    """Events that already have the REST schema: `parse_eventi` must not read them."""

    parziale = False  # the reader removed rows
    compiti_scartati = False  # a removed row can be homework


class _RigheParziali(list):
    """Valid rows of a response that also had invalid rows."""


def chiave_titolo(titolo: str | None) -> str:
    """Titolo ridotto a forma confrontabile fra portale e API REST.

    Le due fonti scrivono lo stesso titolo con spaziature e apostrofi diversi,
    e il portale a volte lo tronca: si tiene solo l'inizio, in minuscolo e senza
    punteggiatura.
    """
    testo = re.sub(r"[^\w\s]", " ", (titolo or "").lower())
    return " ".join(testo.split())[:60]


def _data_iso(valore: str) -> str:
    """Da "10-11-2025" a "2025-11-10", per poter ordinare le date."""
    pezzi = (valore or "").strip().split("-")
    if len(pezzi) == 3 and len(pezzi[2]) == 4:
        return f"{pezzi[2]}-{pezzi[1]}-{pezzi[0]}"
    return valore


def parse_note(pagina: str) -> list[dict]:
    """Estrae note disciplinari e annotazioni da gioprof_note_studente.php."""
    tabella = _RE_TABELLA_NOTE.search(pagina)
    if not tabella:
        return []

    note: list[dict] = []
    for riga in _RE_RIGA_NOTE.finditer(tabella.group("corpo")):
        grezze = [c.group("cella") for c in _RE_CELLA_NOTE.finditer(riga.group("riga"))]
        if len(grezze) < 4:
            continue
        celle = [_testo(c) for c in grezze]
        autore, data, testo, tipo = celle[0], celle[1], celle[2], celle[3]

        # nella cella del testo c'e' il pulsante finche' la nota non e' stata letta
        da_leggere = bool(_RE_NOTA_DA_LEGGERE.search(grezze[2]))
        if da_leggere:
            testo = ""
        elif not testo and not tipo:
            continue
        minuscolo = tipo.lower()
        richiamo = "richiamo" in minuscolo
        # disciplinari = solo note e sanzioni; i richiami restano fra le annotazioni
        disciplinare = not richiamo and (
            "nota disciplinare" in minuscolo or "sanzione" in minuscolo
        )
        note.append({
            "autore": autore,
            "data": _data_iso(data),
            "testo": testo,
            "tipo": tipo,
            "categoria": CATEGORIA_DISCIPLINARE if disciplinare else CATEGORIA_ANNOTAZIONE,
            "richiamo": richiamo,
            "letta": not da_leggere,
            "nota_id": (_RE_NOTA_ID.search(grezze[2]) or [None, ""])[1],
            "evento_codice": (_RE_NOTA_EVENTO.search(grezze[2]) or [None, ""])[1],
        })

    note.sort(key=lambda n: n["data"], reverse=True)
    return note


def parse_scrutini(pagina: str) -> list[dict]:
    """Estrae i documenti di scrutinio dalla variabile JS della pagina."""
    fuori = []

    # 1) documenti generati su richiesta (pagelle): serviranno doctype e params
    m = _RE_DOCUMENTI.search(pagina)
    if m:
        try:
            documenti = json.loads(m.group("json"))
        except ValueError:
            documenti = []
            _LOGGER.debug("Elenco documenti scrutinio non leggibile")
        for d in documenti:
            if not isinstance(d, dict):
                continue
            fuori.append({
                "descrizione": d.get("desc") or "Documento",
                "sessione": d.get("sessione") or d.get("sess") or "",
                "doctype": d.get("doctype"),
                "params": d.get("params"),
                "anno": d.get("anno_scol"),
                "tipo": d.get("tipo_documento") or "",
                "url": None,
                # "conferma" = il portale chiede la presa visione prima di aprirlo
                "richiede_presa_visione": "conferma" in str(d.get("css_class") or ""),
            })

    # 2) documenti gia' pronti (pagellini, recuperi): hanno l'indirizzo pronto
    for d in _RE_DOC_DIRETTO.finditer(pagina):
        indirizzo = d.group("url")
        # i segnaposto ":params:" appartengono al modello di riga, non a un documento
        if not indirizzo or indirizzo.startswith(":"):
            continue
        sessione = d.group("sess")
        fuori.append({
            "descrizione": _testo(d.group("desc")) or "Documento",
            "sessione": "" if sessione.startswith(":") else sessione,
            "doctype": None,
            "params": None,
            "anno": None,
            "tipo": "pagina",
            "url": indirizzo,
            "richiede_presa_visione": "conferma" in d.group("cls"),
        })

    return fuori


def _tabella_note_vuota(pagina: str) -> bool:
    """True se la tabella delle note c'e', e' chiusa e il suo corpo non ha niente.

    Nel corpo sono ammessi solo spazi e commenti HTML. Qualsiasi altra forma non
    dimostra che le note siano sparite. Niente espressione regolare sul corpo:
    il tempo resta lineare anche con una pagina anomala.
    """
    apertura = _RE_APERTURA_NOTE.search(pagina)
    if not apertura:
        return False
    tabella, chiusura, _ = pagina[apertura.end():].partition("</table>")
    testa, _, resto = tabella.partition("<tbody>")
    corpo, fine_corpo, coda = resto.partition("</tbody>")
    if not chiusura or not fine_corpo or "<table" in testa or coda.strip():
        return False
    *commenti, ultimo = corpo.split("-->")
    return not ultimo.strip() and all(c.lstrip().startswith("<!--") for c in commenti)


def stato_pagina_note(pagina: str, note: list[dict]) -> str:
    """Stato di una pagina Note letta: "ok", "vuoto" o "errore_dati"."""
    if note:
        return "ok"
    return "vuoto" if _tabella_note_vuota(pagina) else "errore_dati"


def stato_pagina_scrutini(pagina: str, documenti: list[dict]) -> str:
    """Stato di una pagina Scrutini letta: "ok", "vuoto" o "errore_dati".

    E' vuota solo con la variabile `documenti` valida e senza indirizzi veri:
    un indirizzo che il parser non legge vuol dire formato cambiato.
    """
    variabile = _RE_DOCUMENTI.search(pagina)
    if _RE_VAR_DOCUMENTI.search(pagina):
        try:
            voci = json.loads(variabile.group("json")) if variabile else None
        except ValueError:
            voci = None
        if not isinstance(voci, list) or not all(isinstance(v, dict) for v in voci):
            return "errore_dati"
    if documenti:
        return "ok"
    altri = any(u and not u.startswith(":") for u in _RE_XHREF.findall(pagina))
    return "vuoto" if variabile and not altri else "errore_dati"


def _stato_senza_righe(esiti: list[str]) -> str:
    """Stato di una lettura senza righe: "vuoto" solo se ogni piano lo conferma."""
    errori = [e for e in esiti if e != "vuoto"]
    if errori:
        return "errore" if "errore" in errori else errori[0]
    return "vuoto" if esiti else "errore"


def impronta_scrutinio(entry_id: str, documento: dict) -> str:
    """Return an opaque stable reference for one report of one entry.

    The portal gives no document ID, so the reference is a hash of the
    stable metadata. The list position is not part of it.
    """
    campi = [
        str(entry_id),
        *(
            json.dumps(documento.get(c), sort_keys=True, default=str)
            for c in ("descrizione", "sessione", "doctype", "params", "anno", "tipo", "url")
        ),
    ]
    return hashlib.sha256("\x1f".join(campi).encode()).hexdigest()[:32]


def _maschera(testo: str) -> str:
    """Toglie da un testo da loggare gli indirizzi email e i numeri lunghi."""
    testo = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "[email]", testo)
    return re.sub(r"\d{5,}", "#", testo)


_RE_REDIRECT_JS = re.compile(
    r"""(?:location(?:\.href)?\s*=(?!=)|location\.(?:replace|assign)\s*\()\s*['"]([^'"]+)['"]""",
    re.I)
_RE_REDIRECT_META = re.compile(
    r"""<meta[^>]+http-equiv\s*=\s*["']?refresh[^>]*content\s*=\s*["'][^"']*?url\s*=\s*([^"'>\s;]+)""",
    re.I)
_RE_RISORSE = re.compile(
    r"""<(?:script[^>]+src|link[^>]+href)\s*=\s*["']([^"']+)["']""", re.I)


def _senza_query(indirizzo: str) -> str:
    """Host e percorso di un indirizzo per il log: niente query, frammento, id di sessione, email."""
    parti = urlsplit(unescape(indirizzo).strip())
    return _maschera(f"{parti.netloc}{parti.path.split(';')[0]}")[:80]


def _elenco_indirizzi(indirizzi: list[str], massimo: int = 3) -> list[str]:
    visti: list[str] = []
    for indirizzo in indirizzi:
        voce = _senza_query(indirizzo)
        if voce and voce not in visti:
            visti.append(voce)
    return visti[:massimo]


def _riassunto_html(testo: str, massimo: int = 120, *, con_testo: bool = False) -> str:
    """Titolo, redirect e risorse di una risposta, per il log.

    Niente tag, script, email, numeri lunghi o query: dei redirect e delle
    risorse si tiene solo host e percorso. Il testo visibile (che potrebbe
    contenere nomi) si aggiunge solo con `con_testo`, per il log di debug.
    """
    titolo = re.search(r"<title[^>]*>(.*?)</title>", testo, re.I | re.S)
    visibile = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", testo)
    visibile = re.sub(r"(?s)<[^>]+>", " ", visibile)
    visibile = " ".join(unescape(visibile).split())
    titolo = " ".join(unescape(titolo.group(1)).split()) if titolo else ""
    redirect = _elenco_indirizzi(
        _RE_REDIRECT_JS.findall(testo) + _RE_REDIRECT_META.findall(testo))
    risorse = _elenco_indirizzi(_RE_RISORSE.findall(testo), 4)
    testo_log = (f", testo {_maschera(visibile[:massimo * 2])[:massimo]!r}"
                 if con_testo else "")
    return (f"titolo {_maschera(titolo)[:80]!r}{testo_log}, "
            f"redirect {redirect}, risorse {risorse}")


def _percorso(url) -> str:
    """Solo il percorso di un indirizzo, per i log: senza host, query o id di sessione."""
    return urlsplit(str(url)).path.split(";")[0] or "/"


def _categoria(err: Exception, stato: int | None) -> str:
    """Tipo di eccezione e stato HTTP, per i log. Mai il testo dell'eccezione."""
    nome = type(err).__name__
    return f"{nome}, stato HTTP {stato}" if stato is not None else nome


def _campi(voce: dict) -> str:
    """Nomi e tipi dei campi, per il log. Mai i valori."""
    return ", ".join(sorted(
        f"{_maschera(str(k))[:40]}:{type(v).__name__}" for k, v in voce.items()
    )) or "-"


def _forma_lettura(corpo, nota_id: str) -> str:
    """Forma della risposta alla lettura di una nota, senza testi o identificatori.

    Serve a confrontare la risposta di un account reale con quella attesa. Del
    campo "error" si tiene solo il codice numerico iniziale.
    """
    if not isinstance(corpo, dict):
        return "non JSON" if corpo is None else type(corpo).__name__
    parti = [f"campi {_campi(corpo)}"]
    evento = corpo.get("event")
    if isinstance(evento, dict):
        if "evtId" not in evento:
            confronto = "assente"
        else:
            confronto = "uguale" if str(evento["evtId"]) == nota_id else "diverso"
        parti.append(f"campi di event {_campi(evento)}")
        parti.append(f"evtId {confronto}")
    codice = re.match(r"\d{1,4}(?=:)", str(corpo.get("error") or ""))
    if codice:
        parti.append(f"codice di errore {codice.group()}")
    return "; ".join(parti)


class CvvDashboardWebApi:
    """Sessione autenticata sul portale web legacy (voti e agenda)."""

    # one login at a time; the counters tell what happened during a wait
    _blocco_login: asyncio.Lock | None = None
    _login_riusciti = 0
    _login_falliti = 0

    def __init__(
        self,
        session: aiohttp.ClientSession,
        username: str,
        password: str,
        server: str = BASE_HOST,
    ) -> None:
        self._server = server
        self._session = session
        self._username = username
        self._password = password
        self._logged_in = False
        self._prev_host_attivo: str | None = None
        # the coordinator of the entry sets the pause after a 422
        self.in_pausa = lambda: False
        self.su_422 = lambda: None
        # (host, label) -> motivo, per le pagine che falliscono anche con login nuovo
        self._non_disponibili: dict[tuple[str, str], str] = {}
        self._motivo_fallimento: str | None = None
        self._fallimento_definitivo = False

    def _headers(self, **extra: str) -> dict[str, str]:
        h = {
            "User-Agent": WEB_USER_AGENT,
            "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
        }
        h.update(extra)
        return h

    # ------------------------------------------------------------------ auth

    async def login(self) -> None:
        """Autentica sul portale PHP e ottiene il cookie PHPSESSID."""
        self._logged_in = False
        self._prev_host_attivo = None
        # Negli errori solo categoria, stato HTTP e tipo di eccezione: testo
        # remoto e indirizzi finirebbero nei log.
        stato = None
        if self.in_pausa():
            raise CvvDashboardWebError("Login in pausa dopo un errore 422")
        try:
            # Il portale si aspetta che la sessione esista gia': apri prima il login.
            async with self._session.get(
                f"https://{self._server}{LOGIN_PAGE}",
                headers=self._headers(Accept="text/html"),
            ) as resp:
                await resp.read()

            # a 422 of another request can arrive during the GET
            if self.in_pausa():
                raise CvvDashboardWebError("Login in pausa dopo un errore 422")

            async with self._session.post(
                f"https://{self._server}{LOGIN_PATH}",
                data={"cid": "", "uid": self._username, "pwd": self._password,
                      "pin": "", "target": ""},
                headers=self._headers(
                    Accept="application/json, text/javascript, */*; q=0.01",
                    **{"X-Requested-With": "XMLHttpRequest",
                       "Origin": f"https://{self._server}",
                       "Referer": f"https://{self._server}{LOGIN_PAGE}"},
                ),
            ) as resp:
                stato = resp.status
                if stato == 422:
                    self.su_422()
                    raise CvvDashboardWebError(
                        "Login al portale web rifiutato (stato HTTP 422)")
                data = await resp.json(content_type=None)
        except aiohttp.ClientError as err:
            raise CvvDashboardWebError(
                f"Portale web non raggiungibile ({_categoria(err, stato)})") from None
        except ValueError as err:
            raise CvvDashboardWebError(
                f"Risposta di login non valida ({_categoria(err, stato)})") from None

        corpo = data.get("data") if isinstance(data, dict) else None
        auth = corpo.get("auth") if isinstance(corpo, dict) else None
        if not isinstance(auth, dict):
            auth = {}
        # Solo uno stato 2xx con il booleano true: "false" o 1 non bastano.
        if not 200 <= stato < 300 or auth.get("loggedIn") is not True:
            raise CvvDashboardWebError(
                f"Login al portale web fallito: accesso rifiutato (stato HTTP {stato})")
        # accountInfo e' facoltativo: se non e' valido vale come assente.
        info = auth.get("accountInfo")
        tipo = info.get("type") if isinstance(info, dict) else None
        self._logged_in = True
        _LOGGER.debug("Login portale web ok (account %s)",
                      tipo if isinstance(tipo, str) else None)

    async def _login_se_serve(self) -> None:
        """Log in one time, also when more requests find no session."""
        if self._logged_in:
            return
        falliti = self._login_falliti
        if self._blocco_login is None:
            self._blocco_login = asyncio.Lock()
        async with self._blocco_login:
            if self._logged_in:
                return
            if self._login_falliti != falliti:
                raise CvvDashboardWebError("Login al portale web non riuscito")
            try:
                await self.login()
            except Exception:
                self._login_falliti += 1
                raise
            self._login_riusciti += 1

    async def _abilita_anno_precedente(self, host: str) -> None:
        """Estende la sessione al server storico (giro SSO 'lap')."""
        if self._prev_host_attivo == host:
            return
        url = f"https://{self._server}{SSO_PREV_PATH.format(host=host)}"
        stato = None
        try:
            async with self._session.get(
                url,
                headers=self._headers(Accept="text/html",
                                      Referer=f"https://{self._server}{MENU_PATH}"),
            ) as resp:
                stato = resp.status
                await resp.read()
                finale = str(resp.url)
        except aiohttp.ClientError as err:
            raise CvvDashboardWebError(
                f"SSO anno precedente fallito ({_categoria(err, stato)})") from None
        if host not in finale:
            raise CvvDashboardWebError(
                f"SSO anno precedente non ha raggiunto {host} (stato HTTP {stato})")
        self._prev_host_attivo = host

    def _fallita(self, motivo: str, url=None, *, definitiva: bool = False) -> None:
        """Annota perche' `azione()` sta per ritornare None (solo per il log).

        Dell'indirizzo si tiene il percorso: niente host, query, id o token.
        `definitiva` dice che la pagina risponde ma non e' piu' quella attesa:
        un nuovo login non serve.
        """
        self._motivo_fallimento = f"{motivo} ({_percorso(url)})" if url else motivo
        self._fallimento_definitivo = definitiva
        return None

    async def _con_sessione(self, host: str, storico: bool, azione,
                            label: str = "pagina", *, segna: bool = True):
        """Esegue `azione()` con una sessione valida su `host`.

        Se la richiesta viene rimbalzata al login (azione ritorna None) rifa'
        l'autenticazione una volta sola e riprova; poi si arrende.

        Con `segna` una pagina che fallisce anche dopo un login nuovo viene
        segnata come non disponibile (avviso una sola volta): da li' si prova
        una volta per giro, senza nuovi login, finche' non torna a funzionare.
        """
        chiave = (host, label)
        segnata = segna and chiave in self._non_disponibili
        definitiva = False
        for tentativo in range(1 if segnata else 2):
            try:
                await self._login_se_serve()
                sessione = self._login_riusciti
                if storico:
                    await self._abilita_anno_precedente(host)
            except CvvDashboardWebError as err:
                _LOGGER.debug("Sessione non pronta su %s: %s", host, err)
                return None

            self._motivo_fallimento = None
            self._fallimento_definitivo = False
            risultato = await azione()
            if risultato is not None:
                if segnata:
                    del self._non_disponibili[chiave]
                    _LOGGER.info("Pagina %s di nuovo disponibile su %s", label, host)
                return risultato

            motivo = self._motivo_fallimento or "motivo non indicato"
            if segnata:
                # La sessione e' buona: e' la pagina a non esserci, niente re-login.
                _LOGGER.debug("Pagina %s ancora non disponibile su %s: %s",
                              label, host, motivo)
                return None
            _LOGGER.debug("Pagina %s su %s non riuscita (tentativo %d): %s",
                          label, host, tentativo + 1, motivo)
            if segna and self._fallimento_definitivo:
                # La pagina risponde ma non e' piu' quella attesa: niente nuovo login.
                definitiva = True
                self._non_disponibili[chiave] = motivo
                break
            if segna and tentativo == 1:
                # Fallita anche dopo un login nuovo: la sessione non c'entra.
                self._non_disponibili[chiave] = motivo
                break

            # Rimbalzati al login: le credenziali di sessione sono scadute.
            # A login of another request during this one gives a new session.
            if sessione == self._login_riusciti:
                self._logged_in = False
                self._prev_host_attivo = None
        if definitiva:
            _LOGGER.warning("Pagina %s del portale web non disponibile su %s: %s. "
                            "Viene ritentata a ogni aggiornamento, senza altri avvisi "
                            "finche' non risponde di nuovo.", label, host, motivo)
        else:
            _LOGGER.warning("Sessione al portale web non utilizzabile su %s (%s): %s",
                            host, label, motivo)
        return None

    # ------------------------------------------------------------------ voti

    async def _scarica_voti(self, host: str) -> str | None:
        """Scarica la pagina dei voti; None se la sessione e' stata rifiutata."""
        try:
            async with self._session.get(
                f"https://{host}{VOTI_PATH}",
                headers=self._headers(Accept="text/html,application/xhtml+xml"),
            ) as resp:
                pagina = await resp.text()
                if "login.php" in str(resp.url):
                    return self._fallita("redirect al login", resp.url)
                # una pagina di errore non e' un elenco vuoto
                if resp.status >= 400:
                    return self._fallita(f"stato HTTP {resp.status}", resp.url)
                return pagina
        except aiohttp.ClientError as err:
            _LOGGER.debug("Pagina voti non scaricata da %s: %s", host, err)
            return self._fallita(f"errore di rete ({type(err).__name__})")

    async def async_fetch_voti(self, piani: list[tuple[str, int | None, bool]]) -> dict:
        """Scarica i voti seguendo i piani server/anno decisi dall'API REST.

        Ogni piano e' (host, anno_di_inizio, e_anno_concluso): si prende il primo
        che restituisce almeno un voto.

        "stato" e' "ok" se ci sono voti o se ogni pagina letta e' un elenco vuoto
        valido; altrimenti e' "errore". It is "parziale" when a page has a grade
        with an invalid date. Then "voti" has only the valid rows of that page,
        and no other plan is read.

        "anni_vuoti" elenca gli anni con un elenco vuoto confermato, anche quando
        i voti arrivano da un altro piano.
        """
        risultato: dict = {"voti": [], "periodi": {}, "media": None,
                           "medie_materia": [], "medie_periodo": {},
                           "anno": None, "fonte": None, "anni_vuoti": []}
        letture_valide = []

        for host, anno, storico in piani:
            pagina = await self._con_sessione(
                host, storico, lambda: self._scarica_voti(host), "voti"
            )
            if pagina is None:
                letture_valide.append(False)
                continue

            dati = parse_voti(pagina, anno)
            scartati = dati.pop("date_non_valide")
            if scartati:
                _LOGGER.warning("Grades: %s rows have an invalid date", scartati)
            elif not dati["voti"]:
                _LOGGER.debug("Nessun voto su %s (anno %s)", host, anno)
                vuota = pagina_voti_vuota(pagina)
                letture_valide.append(vuota)
                if vuota and anno:
                    risultato["anni_vuoti"].append(anno)
                continue

            risultato.update(dati)
            risultato.update(calcola_medie(dati["voti"]))
            risultato["anno"] = f"{anno}/{anno + 1}" if anno else None
            risultato["fonte"] = host
            risultato["stato"] = "parziale" if scartati else "ok"
            return risultato

        valido = bool(letture_valide) and all(letture_valide)
        risultato["stato"] = "ok" if valido else "errore"
        return risultato

    # ---------------------------------------------------------------- agenda

    async def _scarica_compiti(self, host: str, student_id: str) -> list[dict] | None:
        """Read the homework list from the authenticated family portal session."""
        url = f"https://{host}{HOMEWORKS_PATH.format(student_id=student_id)}"
        try:
            async with self._session.get(
                url,
                headers=self._headers(
                    Accept="application/json, text/plain, */*",
                    Referer=f"https://{host}/fe/fam/didattica",
                ),
            ) as resp:
                if "login" in str(resp.url).lower():
                    return self._fallita("redirect to login")
                if resp.status != 200:
                    return self._fallita(
                        f"HTTP status {resp.status}",
                        definitiva=resp.status not in (401, 403),
                    )
                try:
                    corpo = await resp.json(content_type=None)
                except (ValueError, aiohttp.ClientError):
                    return self._fallita("homework response is not JSON", definitiva=True)
        except aiohttp.ClientError as err:
            _LOGGER.debug("Homework request failed (%s)", type(err).__name__)
            return self._fallita(f"network error ({type(err).__name__})")

        voci = corpo.get("items") if isinstance(corpo, dict) else None
        if not isinstance(voci, list):
            return self._fallita("homework response has an invalid format", definitiva=True)
        valide = [voce for voce in voci if scadenza_valida(voce)]
        if voci and not valide:
            return self._fallita("homework response has no valid rows", definitiva=True)
        if len(valide) < len(voci):
            _LOGGER.warning("Homework: ignored %s invalid rows", len(voci) - len(valide))
            return _RigheParziali(valide)
        return valide

    async def async_fetch_compiti(
        self,
        piani: list[tuple[str, int | None, bool]],
        student_id: str,
    ) -> dict:
        """Read homework for the selected school year without changing portal data."""
        risultato: dict = {
            "compiti": [],
            "anno": None,
            "fonte": None,
            "stato": "errore",
        }
        for host, anno, storico in piani:
            voci = await self._con_sessione(
                host,
                storico,
                lambda: self._scarica_compiti(host, student_id),
                "homework",
            )
            if voci is None:
                continue
            risultato["compiti"] = list(voci)
            risultato["anno"] = f"{anno}/{anno + 1}" if anno else None
            risultato["fonte"] = host
            # "errore" with rows: the read is not complete
            risultato["stato"] = "errore" if isinstance(voci, _RigheParziali) else "ok"
            return risultato
        return risultato

    async def _scarica_eventi_v2(
        self, host: str, anno: int | None, student_id: str,
    ) -> list[dict] | None:
        """Read the Agenda of the new portal interface for one school year.

        The log messages must not contain the address: it has the student ID.
        """
        primo = anno or _anno_in_corso()
        url = f"https://{host}" + AGENDA_V2_PATH.format(
            student_id=student_id, inizio=f"{primo}0901", fine=f"{primo + 1}0831",
        )
        try:
            async with self._session.get(
                url,
                headers=self._headers(
                    Accept="application/json, text/plain, */*",
                    Referer=f"https://{host}/fe/fam/agenda",
                ),
            ) as resp:
                if "login" in str(resp.url).lower():
                    return self._fallita("redirect to login")
                if resp.status != 200:
                    return self._fallita(
                        f"HTTP status {resp.status}",
                        definitiva=resp.status not in (401, 403),
                    )
                testo = await resp.text()
        except aiohttp.ClientError as err:
            _LOGGER.debug("Agenda request failed (%s)", type(err).__name__)
            return self._fallita(f"network error ({type(err).__name__})")

        try:
            corpo = json.loads(testo)
        except ValueError:
            return self._fallita("agenda response is not JSON")
        righe = corpo.get("agenda") if isinstance(corpo, dict) else None
        if not isinstance(righe, list):
            return self._fallita("agenda response has an invalid format")
        eventi = eventi_rest([riga for riga in righe if evento_valido(riga)])
        if righe and not eventi:
            return self._fallita("agenda response has no valid rows")
        if len(eventi) < len(righe):
            _LOGGER.warning("Agenda: ignored %s invalid rows", len(righe) - len(eventi))
        eventi.sort(key=lambda x: x["evtDatetimeBegin"])
        letti = _EventiRest(eventi)
        letti.parziale = len(eventi) < len(righe)
        letti.compiti_scartati = compiti_scartati(righe, eventi)
        return letti

    async def _scarica_eventi(
        self, host: str, anno: int | None, student_id: str,
    ) -> list[dict] | None:
        """Interroga la stessa sorgente JSON che alimenta il calendario del sito."""
        url = f"https://{host}{AGENDA_PATH}"
        try:
            # La pagina serve solo per leggere classe_id/gruppo_id dal JS.
            async with self._session.get(
                url, headers=self._headers(Accept="text/html"),
            ) as resp:
                pagina = await resp.text()
                if "login.php" in str(resp.url):
                    return self._fallita("redirect al login", resp.url)
                if resp.status != 200:
                    return self._fallita(
                        f"stato HTTP {resp.status}", resp.url,
                        definitiva=resp.status not in (401, 403),
                    )

            def _var(nome: str) -> str:
                m = re.search(_RE_VAR_JS.format(nome=nome), pagina)
                return m.group(1) if m else ""

            inizio, fine = _intervallo_anno(anno)
            classe_id = _var("classe_id_page")
            gruppo_id = _var("gruppo_id_page")
            if (not classe_id or not gruppo_id) and "/_nuxt/" in pagina:
                # Nuova interfaccia del portale: la pagina non ha piu' questi valori.
                # Sulle pagine del vecchio portale (es. web25) la richiesta si fa
                # come prima.
                return await self._scarica_eventi_v2(host, anno, student_id)
            async with self._session.post(
                f"{url}?ope=get_events",
                data={
                    "classe_id": classe_id,
                    "gruppo_id": gruppo_id,
                    "nascondi_av": "0",
                    "start": inizio,
                    "end": fine,
                },
                headers=self._headers(
                    Accept="application/json, text/javascript, */*; q=0.01",
                    **{"X-Requested-With": "XMLHttpRequest", "Referer": url},
                ),
            ) as resp:
                stato = resp.status
                tipo = resp.headers.get("Content-Type", "")
                testo = await resp.text()
                if "login.php" in str(resp.url):
                    return self._fallita("redirect al login", resp.url)
                if stato != 200:
                    return self._fallita(
                        f"stato HTTP {stato}", resp.url,
                        definitiva=stato not in (401, 403),
                    )
        except aiohttp.ClientError as err:
            _LOGGER.debug("Agenda non scaricata da %s: %s", host, err)
            return self._fallita(f"errore di rete ({type(err).__name__})")

        try:
            eventi = json.loads(testo)
        except ValueError:
            _LOGGER.debug("Risposta agenda non JSON da %s: %s", host,
                          _riassunto_html(testo, con_testo=True))
            return self._fallita(
                "risposta non JSON "
                f"(stato {stato}, {tipo or 'tipo assente'}, {len(testo)} caratteri, "
                f"classe_id {'trovato' if classe_id else 'assente'}, "
                f"gruppo_id {'trovato' if gruppo_id else 'assente'}, "
                f"risposta: {_riassunto_html(testo)}; "
                f"pagina agenda: {len(pagina)} caratteri, {_riassunto_html(pagina)})",
                url,
            )
        if not _eventi_validi(eventi):
            return self._fallita("risposta agenda in un formato non valido", url)
        return eventi

    # ------------------------------------------------------------------ note

    async def _scarica_pagina(self, host: str, path: str) -> str | None:
        """GET di una pagina del portale; None se rimbalza al login."""
        try:
            async with self._session.get(
                f"https://{host}{path}",
                headers=self._headers(Accept="text/html,application/xhtml+xml"),
            ) as resp:
                pagina = await resp.text()
                if "login.php" in str(resp.url):
                    return self._fallita("redirect al login", resp.url)
                if resp.status != 200:
                    return self._fallita(
                        f"stato HTTP {resp.status}", resp.url,
                        definitiva=resp.status not in (401, 403),
                    )
                return pagina
        except aiohttp.ClientError as err:
            _LOGGER.debug("Pagina %s non scaricata da %s: %s", path, host, err)
            return self._fallita(f"errore di rete ({type(err).__name__})")

    async def async_fetch_note(self, piani: list[tuple[str, int | None, bool]]) -> dict:
        """Note disciplinari e annotazioni dei docenti.

        "stato": "ok" (righe lette), "vuoto" (elenco vuoto confermato), "errore"
        (richiesta fallita) oppure "errore_dati" (pagina non riconosciuta). Con
        righe di un piano successivo, l'errore di un piano precedente resta.
        """
        risultato: dict = {"note": [], "anno": None, "fonte": None}
        esiti: list[str] = []

        for host, anno, storico in piani:
            pagina = await self._con_sessione(
                host, storico, lambda: self._scarica_pagina(host, NOTE_PATH), "note"
            )
            if pagina is None:
                esiti.append("errore")
                continue
            note = parse_note(pagina)
            esito = stato_pagina_note(pagina, note)
            if not note:
                _LOGGER.debug("Nessuna nota su %s (anno %s): %s", host, anno, esito)
                esiti.append(esito)
                continue
            # server e anno servono per chiedere in seguito la singola nota
            for nota in note:
                nota["host"] = host
                nota["anno_inizio"] = anno
            risultato["note"] = note
            risultato["anno"] = f"{anno}/{anno + 1}" if anno else None
            risultato["fonte"] = host
            risultato["stato"] = next((e for e in esiti if e != "vuoto"), esito)
            return risultato

        risultato["stato"] = _stato_senza_righe(esiti)
        return risultato

    async def async_segna_nota_letta(
        self, host: str, student_id: str, tipo: str, nota_id: str
    ) -> tuple[str, str]:
        """Apre una nota e ne registra la presa visione. Solo su richiesta.

        Invia UNA sola POST, senza nuovi tentativi e senza nuovo login: la
        sessione va verificata prima con una richiesta passiva. Ritorna
        (esito, testo). Esito: "ok" (confermata dal server: solo stato HTTP 200
        con l'evento che ha lo stesso evtId), "rifiutata" (non eseguita) oppure "incerta"
        (non si sa se la lettura e' registrata).
        """
        url = f"https://{host}" + NOTA_LETTA_PATH.format(
            student_id=student_id, tipo=tipo, nota_id=nota_id
        )
        try:
            async with asyncio.timeout(TIMEOUT_LETTURA_NOTA):
                async with self._session.post(
                    url,
                    headers=self._headers(
                        Accept="application/json, text/plain, */*",
                        Origin=f"https://{host}",
                        Referer=f"https://{host}/fe/fam/didattica",
                    ),
                    allow_redirects=False,
                ) as resp:
                    stato = resp.status
                    try:
                        corpo = await resp.json(content_type=None)
                    except ValueError:
                        corpo = None
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.warning("Lettura della nota con esito incerto (%s)", type(err).__name__)
            return "incerta", ""

        _LOGGER.debug("Lettura nota: server %s, tipo %s, stato HTTP %s, risposta %s",
                      host, tipo, stato, _forma_lettura(corpo, nota_id))
        if stato in STATI_RIFIUTO:
            if stato == 401:
                self._logged_in = False
                self._prev_host_attivo = None
            _LOGGER.warning("Lettura della nota rifiutata (stato HTTP %s)", stato)
            return "rifiutata", ""
        evento = corpo.get("event") if isinstance(corpo, dict) else None
        if (
            stato != 200
            or not isinstance(evento, dict)
            or str(evento.get("evtId")) != nota_id
        ):
            _LOGGER.warning("Lettura della nota senza conferma (stato HTTP %s)", stato)
            return "incerta", ""
        testo = evento.get("evtText")
        return "ok", testo.strip() if isinstance(testo, str) else ""

    # --------------------------------------------------------- testi bacheca

    async def _scarica_bacheca(self, host: str):
        """Elenco delle comunicazioni con il testo; None se la richiesta fallisce."""
        try:
            async with self._session.post(
                f"https://{host}{BACHECA_PATH}",
                data={"action": "get_comunicazioni", "cerca": "",
                      "ncna": "1", "tipo_com": ""},
                headers=self._headers(
                    Accept="application/json, text/javascript, */*; q=0.01",
                    **{"X-Requested-With": "XMLHttpRequest",
                       "Referer": f"https://{host}{BACHECA_PATH}"},
                ),
            ) as resp:
                if resp.status != 200:
                    return self._fallita(f"stato HTTP {resp.status}")
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, ValueError) as err:
            _LOGGER.debug("Testi bacheca non scaricati da %s: %s", host, err)
            return self._fallita(f"errore ({type(err).__name__})")

    async def async_fetch_testi_bacheca(
        self, piani: list[tuple[str, int | None, bool]]
    ) -> tuple[dict[str, list[str]] | None, int]:
        """Testo delle comunicazioni in bacheca, SENZA segnarle come lette.

        L'API REST espone il testo solo con `noticeboard/read/...`, che però
        registra la lettura sul registro. Il portale invece lo restituisce
        insieme all'elenco: segnare come letto è un'azione separata (`read_all`)
        che qui non viene mai chiamata. Vale per le comunicazioni ancora in
        corso di validità, non lette comprese.

        Usa il primo piano (host, anno_di_inizio, e_anno_concluso) che risponde.
        Ritorna (testi, righe_non_valide); testi è None se nessun piano risponde.
        testi è {titolo normalizzato: [testo, ...]}, con una voce per ogni riga
        del portale (anche senza testo): gli id del portale non coincidono con i
        `pubId` del REST, il titolo è l'unico aggancio comune. Con più voci per la
        stessa chiave l'aggancio è ambiguo e chi usa il risultato non sceglie.

        Una riga con un titolo che non è un testo si scarta. Un testo di tipo
        errato diventa vuoto: la riga resta, per i titoli ripetuti. Entrambe
        contano fra le righe non valide.
        """
        for host, _anno, storico in piani:
            dati = await self._con_sessione(
                host, storico, lambda: self._scarica_bacheca(host), "bacheca"
            )
            if not isinstance(dati, dict):
                continue

            testi: dict[str, list[str]] = {}
            non_valide = 0
            for gruppo in dati.values():
                if not isinstance(gruppo, list):
                    continue
                for com in gruppo:
                    if not isinstance(com, dict) or not isinstance(com.get("titolo"), str):
                        non_valide += 1
                        continue
                    testo = com.get("testo")
                    if testo is not None and not isinstance(testo, str):
                        non_valide += 1
                        testo = ""
                    titolo = chiave_titolo(com["titolo"])
                    if titolo:
                        testi.setdefault(titolo, []).append(_riga_singola(testo))
            return testi, non_valide

        return None, 0

    # -------------------------------------------------------------- scrutini

    async def async_fetch_scrutini(self, piani: list[tuple[str, int | None, bool]]) -> dict:
        """Documenti di scrutinio (pagelle ed esiti) pubblicati per lo studente.

        Legge solo l'elenco: NON conferma la presa visione, che sul portale è un
        passaggio a parte (`pubblicazioni.php?a=RA-LETTURA`) e resta una scelta
        di chi guarda, non un effetto dell'aggiornamento automatico.

        "stato" come in `async_fetch_note`.
        """
        risultato: dict = {"scrutini": [], "anno": None, "fonte": None}
        esiti: list[str] = []

        for host, anno, storico in piani:
            pagina = await self._con_sessione(
                host, storico, lambda: self._scarica_pagina(host, SCRUTINI_PATH), "scrutini"
            )
            if pagina is None:
                esiti.append("errore")
                continue
            documenti = parse_scrutini(pagina)
            esito = stato_pagina_scrutini(pagina, documenti)
            if not documenti:
                _LOGGER.debug("Nessun documento di scrutinio su %s (anno %s): %s",
                              host, anno, esito)
                esiti.append(esito)
                continue
            for d in documenti:
                d["host"] = host
            risultato["scrutini"] = documenti
            risultato["anno"] = f"{anno}/{anno + 1}" if anno else None
            risultato["fonte"] = host
            risultato["stato"] = next((e for e in esiti if e != "vuoto"), esito)
            return risultato

        risultato["stato"] = _stato_senza_righe(esiti)
        return risultato

    async def async_scarica_scrutinio(self, documento: dict):
        """Scarica il PDF di un documento di scrutinio.

        Il portale lo genera su richiesta (`RA-RICAVA`) e lo serve da un URL che
        vale solo con il cookie di sessione: va quindi scaricato qui e
        ritrasmesso, non passato al browser come link.
        Ritorna (contenuto, content_type) oppure (None, None).
        """
        host = documento.get("host") or self._server
        storico = host != self._server

        # documento gia' pronto: si scarica direttamente dal suo indirizzo
        diretto = documento.get("url")
        if diretto:
            indirizzo = diretto if diretto.startswith("http") else (
                f"https://{host}" + ("" if diretto.startswith("/") else "/") + diretto
            )

            async def _prendi():
                try:
                    async with self._session.get(
                        indirizzo, headers=self._headers(Accept="text/html,application/pdf,*/*")
                    ) as resp:
                        if resp.status != 200:
                            return self._fallita(f"stato HTTP {resp.status}")
                        if "login.php" in str(resp.url):
                            return self._fallita("redirect al login", resp.url)
                        return (
                            await resp.read(),
                            resp.headers.get("Content-Type", "text/html"),
                        )
                except aiohttp.ClientError as err:
                    _LOGGER.debug("Documento %s non scaricato: %s", _percorso(indirizzo), err)
                    return self._fallita(f"errore di rete ({type(err).__name__})")

            # Richiesta su comando, non di ogni giro: niente marcatura "non disponibile".
            esito = await self._con_sessione(
                host, storico, _prendi, "documento", segna=False
            )
            return esito if esito else (None, None)

        async def _ricava():
            url = (
                f"https://{host}{PUBBLICAZIONI_PATH}?a=RA-RICAVA"
                f"&doctype={documento.get('doctype')}"
                f"&sessione={documento.get('sessione')}"
                f"&params={documento.get('params')}"
            )
            try:
                async with self._session.post(
                    url,
                    headers=self._headers(
                        Accept="application/json, text/javascript, */*; q=0.01",
                        **{"X-Requested-With": "XMLHttpRequest",
                           "Referer": f"https://{host}{SCRUTINI_PATH}"},
                    ),
                ) as resp:
                    if resp.status != 200:
                        return self._fallita(f"stato HTTP {resp.status}")
                    dati = await resp.json(content_type=None)
            except (aiohttp.ClientError, ValueError) as err:
                _LOGGER.debug("Generazione documento fallita: %s", err)
                return self._fallita(f"errore ({type(err).__name__})")
            if not dati or not dati.get("visualizzabile"):
                _LOGGER.debug("Documento non visualizzabile: %s", (dati or {}).get("error"))
                return self._fallita("documento non visualizzabile")
            return dati.get("url_documento")

        indirizzo = await self._con_sessione(
            host, storico, _ricava, "documento", segna=False
        )
        if not indirizzo:
            return None, None
        if not indirizzo.startswith("http"):
            indirizzo = f"https://{host}" + ("" if indirizzo.startswith("/") else "/") + indirizzo

        try:
            async with self._session.get(
                indirizzo, headers=self._headers(Accept="application/pdf,*/*")
            ) as resp:
                if resp.status != 200:
                    return None, None
                return await resp.read(), resp.headers.get("Content-Type", "application/pdf")
        except aiohttp.ClientError as err:
            _LOGGER.debug("Download documento fallito: %s", err)
            return None, None

    async def async_fetch_agenda(
        self,
        piani: list[tuple[str, int | None, bool]],
        student_id: str,
    ) -> dict:
        """Scarica l'agenda (compiti, annotazioni, prenotazioni) con gli stessi piani."""
        # "stato" is "ok" when a request gives events and no row is invalid, or
        # when all requests give a valid empty list. "incompleta" is True when a
        # request failed before the request that gives the events.
        risultato: dict = {
            "agenda": [], "anno": None, "anno_inizio": None, "fonte": None, "stato": "errore",
            "incompleta": False, "compiti_scartati": False,
        }
        fallita = False

        for host, anno, storico in piani:
            eventi = await self._con_sessione(
                host,
                storico,
                lambda: self._scarica_eventi(host, anno, student_id),
                "agenda",
            )
            if eventi is None:
                fallita = True
                continue
            if not eventi:
                _LOGGER.debug("Nessun evento in agenda su %s (anno %s)", host, anno)
                continue

            if isinstance(eventi, _EventiRest):
                righe = list(eventi)
                parziale = eventi.parziale
                risultato["compiti_scartati"] = eventi.compiti_scartati
            else:
                righe = parse_eventi(eventi)
                parziale = len(righe) < len(eventi)
                risultato["compiti_scartati"] = compiti_scartati(eventi, righe)
            # "errore" with rows: the read is not complete
            risultato["stato"] = "errore" if parziale else "ok"
            risultato["agenda"] = righe
            risultato["anno"] = f"{anno}/{anno + 1}" if anno else None
            risultato["anno_inizio"] = anno
            risultato["fonte"] = host
            risultato["incompleta"] = fallita
            return risultato

        if not fallita:
            risultato["stato"] = "ok"
        return risultato


def _anno_in_corso() -> int:
    """Return the start year of the school year of today in Home Assistant."""
    return anno_scolastico(ora_locale().date())


def _intervallo_anno(anno: int | None) -> tuple[int, int]:
    """Intervallo semichiuso: 1 settembre incluso, 1 settembre escluso."""
    anno = anno or _anno_in_corso()
    fuso = ora_locale().tzinfo
    return (
        int(datetime(anno, 9, 1, tzinfo=fuso).timestamp()),
        int(datetime(anno + 1, 9, 1, tzinfo=fuso).timestamp()),
    )
