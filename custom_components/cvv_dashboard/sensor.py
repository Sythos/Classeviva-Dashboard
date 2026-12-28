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

"""Sensori ClasseViva.

Ogni sensore espone un valore "riassuntivo" come stato e i dati utili (lista) negli
attributi (`items`), pensati per le schede Markdown. Gli allegati includono già una
`download_url` firmata che passa dalla vista /api/cvv_dashboard/download.
Nota: lo stato di un sensore in HA è max 255 caratteri: le liste stanno negli attributi.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import timedelta
from urllib.parse import urlencode

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .absences import ordina as ordina_assenze
from .api import numero_voto, parse_anno, righe_rest_anno, stato_lettura
from .const import DOMAIN
from .coordinator import CvvDashboardCoordinator, anno_effettivo, testi_da_aggiornare
from .dates import in_school_year as _in_school_year
from .download import DOWNLOAD_URL
from .freshness import aggiornato, stato_sezione
from .homeworks import (
    con_compiti,
    normalizza as normalizza_compiti,
    per_card as compiti_per_card,
)
from .lessons import ordina as ordina_lezioni
from .notes import chiave_nota
from .talks import STATO_PRENOTATO, conta_prenotati, filtra_ordina, intervallo
from .web import (
    CATEGORIA_ANNOTAZIONE,
    CATEGORIA_DISCIPLINARE,
    TIPI_RUMOROSI,
    calcola_medie,
    impronta_scrutinio,
)

_LOGGER = logging.getLogger(__name__)

# async_sign_path firma gli URL della vista di download: senza firma il browser,
# che in una normale navigazione non manda il token di Home Assistant, riceve 401.
# La funzione vive in http.auth; in alcune versioni è ri-esportata da http.
async_sign_path = None
for _modulo in ("homeassistant.components.http.auth", "homeassistant.components.http"):
    try:
        async_sign_path = __import__(_modulo, fromlist=["async_sign_path"]).async_sign_path
        break
    except (ImportError, AttributeError):
        continue
if async_sign_path is None:  # pragma: no cover
    _LOGGER.error(
        "async_sign_path non trovato: i link agli allegati non saranno firmati "
        "e daranno 401. Segnala la versione di Home Assistant in uso."
    )

# Quante comunicazioni lette esportare, oltre a quelle non lette prioritarie.
# HA tronca gli attributi troppo grandi nel recorder: ~16 KB è il tetto pratico.
NOTICEBOARD_LIMIT = 20
# Lascia 1 KiB per gli attributi aggiunti da Home Assistant sotto il limite Recorder.
NOTICEBOARD_ATTRIBUTE_BUDGET = 15 * 1024
VOTI_LIMIT = 100
AGENDA_LIMIT = 50
# Le annotazioni dei docenti sono spesso lunghissime (link + istruzioni):
# negli attributi si tronca, il calendario invece le tiene per intero.
NOTE_MAX = 150
# Il testo intero di 20 comunicazioni sfiora il tetto degli attributi: negli
# attributi si tronca, il testo completo resta nel servizio di lettura.
TESTO_MAX = 500
NOTE_LIMIT = 40
NOTE_TESTO_MAX = 300
SCRUTINI_LIMIT = 20
TALKS_LIMIT = 40
ABSENCES_LIMIT = 60
LESSONS_LIMIT = 60


def _rest_grade(row: dict) -> dict:
    """One REST grade with the fields of a web grade, for rows and summaries."""
    value = numero_voto(row.get("decimalValue"))
    period = row.get("periodDesc")
    return {
        "data": row.get("evtDate"),
        "materia": row.get("subjectDesc") or "",
        # the API check does not cover this field: only a text is a period
        "periodo": period if isinstance(period, str) else "",
        "valore": value,
        # REST has no flag for a low grade: the pass mark is 6
        "negativo": value is not None and value < 6,
    }


def _grade_rows(coordinator) -> tuple[list[dict], list[dict]]:
    """Web and REST grade rows of the school year, for the sensors and the card.

    Web rows replace REST rows, also if no web row is in the school year.
    """
    data = coordinator.data or {}
    web = data.get("voti") or []
    rest = [] if web else data.get("grades") or []
    year_start = anno_effettivo(coordinator)
    if year_start is not None:
        web = [v for v in web if _in_school_year(v.get("data"), year_start)]
    return web, righe_rest_anno(rest, year_start)


def _grades(coordinator) -> list[dict]:
    """The grade rows of the school year in one format, for all totals."""
    web, rest = _grade_rows(coordinator)
    return web or [_rest_grade(g) for g in rest]


def _summaries(grades: list[dict]) -> dict:
    """Averages of the grades. A REST grade can have no subject or no period."""
    summaries = calcola_medie(grades)
    summaries["medie_materia"] = [m for m in summaries["medie_materia"] if m["materia"]]
    summaries["medie_periodo"].pop("", None)
    return summaries


def _stato_voti(coordinator) -> str | None:
    """Status of the grade rows, for the sensors and the card."""
    stato = (coordinator.data or {}).get("voti_stato")
    if aggiornato(coordinator):
        return stato
    return "conservato" if stato in ("ok", "conservato") else "errore"


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator: CvvDashboardCoordinator = hass.data[DOMAIN][entry.entry_id]
    eid = entry.entry_id
    async_add_entities(
        [
            MediaSensor(coordinator, eid),
            GradesSensor(coordinator, eid),
            DidacticsSensor(coordinator, eid),
            NoticeboardSensor(coordinator, eid),
            NotesSensor(coordinator, eid),
            ScrutiniSensor(coordinator, eid),
            AgendaSensor(coordinator, eid),
            TalksSensor(coordinator, eid),
            AbsencesSensor(coordinator, eid),
            LessonsSensor(coordinator, eid),
        ]
    )


class _Base(CoordinatorEntity, SensorEntity):
    # has_entity_name: il nome dello studente sta nel DISPOSITIVO, l'entità porta
    # solo la sua etichetta ("Voti"). Senza, Home Assistant lo ripete due volte
    # e genera id come sensor.cvv_dashboard_nome_voti_nome.
    _attr_has_entity_name = True

    _key = ""
    _label = ""
    _icon = "mdi:school"

    def __init__(self, coordinator: CvvDashboardCoordinator, entry_id: str) -> None:
        super().__init__(coordinator)
        self._entry_id = entry_id
        self._attr_name = self._label
        self._attr_unique_id = f"cvv_{self._key}_{coordinator.id_unico}"
        self._attr_icon = self._icon
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.id_unico)},
            "name": coordinator.nome_dispositivo,
            "manufacturer": "Spaggiari",
            "model": "Registro Elettronico",
        }

    @property
    def _data(self) -> dict:
        return self.coordinator.data or {}

    def _download_path(self, **params) -> str:
        """Unsigned download path: the same data always gives the same text."""
        params["entry_id"] = self._entry_id
        return f"{DOWNLOAD_URL}?{urlencode(params)}"

    def _download_url(self, **params) -> str:
        """URL firmata (valida ~12h) verso la vista di download degli allegati."""
        path = self._download_path(**params)
        if async_sign_path is not None:
            try:
                return async_sign_path(self.coordinator.hass, path, timedelta(hours=12))
            except Exception as err:  # noqa: BLE001
                # Meglio saperlo: un URL non firmato dà 401 al momento del click.
                _LOGGER.warning("Firma dell'URL di download non riuscita: %s", err)
                return path
        return path


class MediaSensor(_Base):
    """Media generale.

    Nessuna unità di misura: "/10" non è un'unità che HA conosce e un sensore
    numerico con un'unità non standard può finire in `unknown` se nel registro
    delle entità ne è rimasta memorizzata una diversa da un avvio precedente.
    """

    _key = "media"
    _label = "Media"
    _icon = "mdi:calculator-variant"
    _attr_suggested_display_precision = 2

    @property
    def native_value(self):
        # The stored average has the rows of all years: calculate it again.
        return _summaries(_grades(self.coordinator))["media"]

    @property
    def extra_state_attributes(self):
        summaries = _summaries(_grades(self.coordinator))
        return {
            "anno": self._data.get("grades_year") or self.coordinator.etichetta_anno or None,
            "per_materia": summaries["medie_materia"],
            "per_periodo": summaries["medie_periodo"],
            "stato_dati": _stato_voti(self.coordinator),
        }


class GradesSensor(_Base):
    """Voti dal portale web; se non arrivano, ripiega su quelli dell'API REST."""

    _key = "grades"
    _label = "Voti"
    _icon = "mdi:numeric"

    def _items(self, limit: int | None = VOTI_LIMIT) -> list[dict]:
        voti, rest = _grade_rows(self.coordinator)
        if voti:
            # "periodo" per esteso si ripete su ogni voto: negli attributi tengo
            # la sigla (S1/S2/...) e la legenda una volta sola in "periodi".
            return [
                {
                    "data": v.get("data") or v.get("data_breve"),
                    "ricevuto_il": v.get("ricevuto_il"),
                    "materia": v.get("materia"),
                    "voto": v.get("voto"),
                    "valore": v.get("valore"),
                    "tipo": v.get("tipo"),
                    "periodo": v.get("sessione"),
                    "negativo": v.get("negativo"),
                    "in_media": not v.get("escluso_media"),
                }
                for v in (voti if limit is None else voti[:limit])
            ]
        return [
            {
                "data": g.get("evtDate"),
                "materia": g.get("subjectDesc"),
                "voto": g.get("displayValue") or g.get("decimalValue"),
                "valore": _rest_grade(g)["valore"],
                "tipo": g.get("componentDesc") or g.get("evtCode"),
                "note": g.get("notesForFamily"),
                "periodo": _rest_grade(g)["periodo"],
                "negativo": _rest_grade(g)["negativo"],
            }
            for g in (rest if limit is None else rest[:limit])
        ]

    @property
    def native_value(self):
        return len(_grades(self.coordinator))

    @property
    def extra_state_attributes(self):
        attributes = self._attributes()
        # The card watches sensor timestamps: this hash covers the rows over the limit.
        attributes["voti_revisione"] = _revisione(self.card_attributes())
        return attributes

    def _attributes(self, limit: int | None = VOTI_LIMIT) -> dict:
        voti = _grades(self.coordinator)
        return {
            "anno": self._data.get("grades_year") or self.coordinator.etichetta_anno or None,
            "fonte": self._data.get("voti_fonte"),
            "insufficienze": sum(1 for v in voti if v.get("negativo")),
            "periodi": self._data.get("periodi", {}),
            "stato_dati": _stato_voti(self.coordinator),
            "items": self._items(limit=limit),
        }

    def card_attributes(self) -> dict:
        """Attributi completi per la risposta WebSocket della card."""
        return self._attributes(limit=None)


class DidacticsSensor(_Base):
    _key = "didactics"
    _label = "File Docenti"
    _icon = "mdi:folder-account"

    @property
    def native_value(self):
        total = 0
        for teacher in self._data.get("didactics", []):
            for folder in teacher.get("folders", []):
                total += len(folder.get("contents", []))
        return total

    @property
    def extra_state_attributes(self):
        teachers = []
        for t in self._data.get("didactics", []):
            files = []
            for folder in t.get("folders", []):
                for c in folder.get("contents", []):
                    entry = {
                        "nome": c.get("contentName"),
                        "cartella": folder.get("folderName"),
                        "data": c.get("shareDT"),
                    }
                    if c.get("objectType") == "file" and c.get("contentId"):
                        entry["download_url"] = self._download_url(
                            kind="didactics", cid=c["contentId"]
                        )
                    elif c.get("link"):
                        entry["link"] = c.get("link")
                    files.append(entry)
            teachers.append({"docente": (t.get("teacherName") or "").strip(), "file": files})
        stato = stato_sezione(
            self.coordinator, self._data.get("didactics_stato"), self._data.get("didactics")
        )
        return {"stato_dati": stato, "items": teachers}


class NoticeboardSensor(_Base):
    _key = "noticeboard"
    _label = "Bacheca"
    _icon = "mdi:bulletin-board"

    @property
    def native_value(self):
        return sum(1 for i in self._data.get("noticeboard", []) if stato_lettura(i) is False)

    @property
    def extra_state_attributes(self):
        # The hash covers the full text and all notices. It does not use signed URLs.
        card = self._card_attributes(
            anno_effettivo(self.coordinator), link=self._download_path
        )
        return self._attributes(revision=_revisione(card))

    def _card_attributes(self, year_start: int | None, link=None) -> dict:
        """All notices of the school year for the card, with the full text."""
        attributes = self._attributes(
            item_limit=None,
            text_limit=None,
            school_year=year_start,
            byte_budget=None,
            link=link,
        )
        # the read action of the card sends this year with the publication ID
        attributes["anno_inizio"] = year_start
        return attributes

    def _attributes(
        self,
        item_limit: int | None = NOTICEBOARD_LIMIT,
        text_limit: int | None = TESTO_MAX,
        school_year: int | None = None,
        byte_budget: int | None = NOTICEBOARD_ATTRIBUTE_BUDGET,
        link=None,
        revision: str | None = None,
    ) -> dict:
        link = link or self._download_url
        # Le non lette hanno priorità. Fra le lette, tieni le più recenti.
        tutte_le_com = self._data.get("noticeboard", [])
        if school_year is not None:
            tutte_le_com = [
                c for c in tutte_le_com
                if _in_school_year(c.get("pubDT"), school_year)
            ]
        if item_limit is None:
            priorita = list(enumerate(tutte_le_com))
        else:
            non_lette = [
                (indice, c)
                for indice, c in enumerate(tutte_le_com)
                if stato_lettura(c) is False
            ]
            lette_recenti = [
                (indice, c)
                for indice, c in enumerate(tutte_le_com)
                if stato_lettura(c) is not False
            ][:item_limit]
            priorita = non_lette + lette_recenti

        stato = stato_sezione(
            self.coordinator,
            self._data.get("noticeboard_stato"),
            self._data.get("noticeboard"),
        )
        attributi = {
            "entry_id": self._entry_id,
            # la card risolve i link relativi dei testi su questo server
            "server": self.coordinator.api.server,
            "stato_dati": stato,
            "obsoleto": stato in ("conservato", "errore"),
            "totale": len(tutte_le_com),
            "attive": sum(1 for c in tutte_le_com if c.get("cntValidInRange")),
            # the notices of the text action, also those that are not in items
            "testi_da_caricare": len(testi_da_aggiornare(
                self._data.get("noticeboard", []), anno_effettivo(self.coordinator)
            )),
            "mostrate": 0,
            "omesse": len(tutte_le_com),
            "items": [],
        }
        # Add the hash before the size checks: it is part of the byte budget.
        if revision is not None:
            attributi["bacheca_revisione"] = revision

        def aggiorna_conteggi() -> None:
            attributi["mostrate"] = len(attributi["items"])
            attributi["omesse"] = len(tutte_le_com) - attributi["mostrate"]

        def misura() -> int:
            # ensure_ascii=True sovrastima il testo UTF-8 e conta la forma JSON
            # con i caratteri non ASCII convertiti in escape.
            return len(json.dumps(attributi, ensure_ascii=True).encode("utf-8"))

        candidati = []
        for indice, c in priorita:
            attachments = []
            for a in c.get("attachments", []):
                attachments.append(
                    {
                        "nome": a.get("fileName"),
                        "download_url": link(
                            kind="noticeboard",
                            evt=c.get("evtCode"),
                            pub=c.get("pubId"),
                            num=a.get("attachNum"),
                        ),
                    }
                )
            testo_originale = c.get("text")
            if not isinstance(testo_originale, str):
                testo_originale = ""
            limite_testo = (
                len(testo_originale)
                if text_limit is None
                else min(len(testo_originale), text_limit)
            )
            item = {
                "data": (c.get("pubDT") or "")[:10],
                "titolo": c.get("cntTitle"),
                # None: stato sconosciuto, ne' letta ne' da leggere
                "letto": stato_lettura(c),
                # cntValidInRange: la comunicazione è ancora nel suo periodo
                # di validità. Le scadute restano in bacheca, come sul sito.
                "attiva": bool(c.get("cntValidInRange")),
                "valida_fino": c.get("cntValidTo"),
                "testo": testo_originale[:limite_testo] if byte_budget is None else "",
                "troncato": (
                    len(testo_originale) > limite_testo
                    if byte_budget is None
                    else bool(testo_originale)
                ),
                "pub_id": c.get("pubId"),
                "allegati": attachments,
            }
            candidati.append((indice, item, testo_originale, limite_testo))

        if byte_budget is None:
            attributi["items"] = [item for _, item, _, _ in candidati]
            aggiorna_conteggi()
            return attributi

        # Riserva prima lo spazio per i dati e tutti i link agli allegati.
        # Le comunicazioni non lette precedono quelle lette.
        inclusi = []
        for indice, item, testo_originale, limite_testo in candidati:
            attributi["items"].append(item)
            aggiorna_conteggi()
            if misura() <= byte_budget:
                inclusi.append((indice, item, testo_originale, limite_testo))
            else:
                attributi["items"].pop()
                aggiorna_conteggi()

        # Usa i byte rimasti per il testo, seguendo le priorità. Accorcia il
        # testo prima di omettere una comunicazione e segnala ogni taglio.
        for _, item, testo_originale, limite_testo in inclusi:
            basso = 0
            alto = limite_testo
            while basso < alto:
                medio = (basso + alto + 1) // 2
                item["testo"] = testo_originale[:medio]
                item["troncato"] = medio < len(testo_originale)
                if misura() <= byte_budget:
                    basso = medio
                else:
                    alto = medio - 1
            item["testo"] = testo_originale[:basso]
            item["troncato"] = basso < len(testo_originale)

        # Mantieni l'ordine della sorgente nell'interfaccia dopo aver usato la
        # priorità delle comunicazioni non lette per assegnare lo spazio.
        per_indice = {indice: item for indice, item, _, _ in inclusi}
        attributi["items"] = [per_indice[i] for i in sorted(per_indice)]
        aggiorna_conteggi()
        return attributi


class NotesSensor(_Base):
    """Note disciplinari e annotazioni dei docenti (dal portale web).

    Il REST le riporta sempre a zero: se il portale non risponde restano quelle
    REST, così il sensore non perde comunque i dati che ha.
    """

    _key = "notes"
    _label = "Note"
    _icon = "mdi:alert-circle"

    def _note_rest(self) -> list[dict]:
        """Note REST: solo le righe che sono oggetti."""
        return [n for n in self._data.get("notes") or [] if isinstance(n, dict)]

    def _note(
        self,
        limit: int | None = NOTE_LIMIT,
        text_limit: int | None = NOTE_TESTO_MAX,
    ) -> list[dict]:
        web = self._data.get("note_web")
        def testo(value):
            # un valore che non e' testo non si taglia e non va nella card
            value = value if isinstance(value, str) else ""
            return value if text_limit is None else value[:text_limit]

        def azione(nota):
            # chiave opaca per il pulsante della card: solo per le note da leggere
            # o lette ora su richiesta, e solo se si possono identificare
            if nota.get("letta", True) and not nota.get("letta_ora"):
                return {}
            chiave = chiave_nota(self.coordinator.api.student_id, nota)
            return {"chiave": chiave} if chiave else {}

        if web:
            return [
                {
                    "data": n.get("data"),
                    "tipo": n.get("tipo"),
                    "categoria": n.get("categoria"),
                    "richiamo": bool(n.get("richiamo")),
                    "letta": n.get("letta", True),
                    "autore": n.get("autore"),
                    "testo": testo(n.get("testo")),
                    **azione(n),
                }
                for n in (web if limit is None else web[:limit])
            ]
        rest = self._note_rest()
        return [
            {
                "data": n.get("evtDate"),
                "tipo": n.get("_type"),
                "categoria": CATEGORIA_DISCIPLINARE,
                "autore": n.get("authorName"),
                "testo": testo(n.get("evtText") or n.get("evtValue")),
            }
            for n in (rest if limit is None else rest[:limit])
        ]

    @property
    def native_value(self):
        return len(self._data.get("note_web") or self._note_rest())

    @property
    def extra_state_attributes(self):
        attributes = self._attributes()
        attributes["note_revisione"] = _revisione(
            self._card_attributes(anno_effettivo(self.coordinator))
        )
        return attributes

    def _card_attributes(self, year_start: int | None) -> dict:
        """All notes of the school year for the card, with the full text."""
        attributes = self._attributes(limit=None, text_limit=None)
        if year_start is not None:
            attributes["items"] = [
                item for item in attributes["items"]
                if _in_school_year(item.get("data"), year_start)
            ]
        items = attributes["items"]
        attributes["disciplinari"] = sum(
            1 for item in items if item.get("categoria") == CATEGORIA_DISCIPLINARE
        )
        attributes["annotazioni"] = sum(
            1 for item in items if item.get("categoria") == CATEGORIA_ANNOTAZIONE
        )
        attributes["richiami"] = sum(1 for item in items if item.get("richiamo"))
        attributes["da_leggere"] = sum(1 for item in items if not item.get("letta", True))
        return attributes

    def _attributes(
        self,
        limit: int | None = NOTE_LIMIT,
        text_limit: int | None = NOTE_TESTO_MAX,
    ) -> dict:
        note = self._note(limit=limit, text_limit=text_limit)
        web_stato = self._data.get("note_web_stato")
        web_righe = self._data.get("note_web")
        rest_stato = self._data.get("notes_stato")
        if not web_righe and self._note_rest() and rest_stato == "conservato":
            # le righe mostrate sono quelle REST di una lettura precedente
            stato = "conservato"
        elif web_stato in ("errore", "errore_dati"):
            stato = "errore"
        elif web_stato == "conservato":
            stato = "conservato"
        elif web_stato == "vuoto" or web_righe:
            stato = "ok"
        else:
            stato = rest_stato
        stato = stato_sezione(self.coordinator, stato, web_righe or self._note_rest())
        return {
            "anno": self._data.get("note_anno"),
            "fonte": self._data.get("note_fonte"),
            "stato_dati": stato,
            "disciplinari": sum(1 for n in note if n["categoria"] == CATEGORIA_DISCIPLINARE),
            "annotazioni": sum(1 for n in note if n["categoria"] == CATEGORIA_ANNOTAZIONE),
            "richiami": sum(1 for n in note if n.get("richiamo")),
            "da_leggere": sum(1 for n in note if not n.get("letta", True)),
            "items": note,
        }


class ScrutiniSensor(_Base):
    """Pagelle ed esiti di scrutinio pubblicati.

    Lo stato è il numero di documenti: quando la scuola ne pubblica uno nuovo
    il valore cambia, ed è su quello che si aggancia un'automazione di avviso.
    """

    _key = "scrutini"
    _label = "Scrutini"
    _icon = "mdi:file-certificate"

    @property
    def native_value(self):
        return len(self._data.get("scrutini", []))

    @property
    def extra_state_attributes(self):
        attributes = self._attributes()
        card = self._card_attributes(
            anno_effettivo(self.coordinator), link=self._download_path
        )
        attributes["scrutini_revisione"] = _revisione(card)
        return attributes

    def _card_attributes(self, year_start: int | None, link=None) -> dict:
        """All documents of the school year for the card."""
        attributes = self._attributes(limit=None, link=link)
        if year_start is not None:
            items = []
            for item in attributes["items"]:
                if not item.get("anno"):
                    items.append(item)
                    continue
                try:
                    item_year = parse_anno(item["anno"])
                except ValueError:
                    continue
                if item_year in (None, year_start):
                    items.append(item)
            attributes["items"] = items
        attributes["ultimo"] = (
            attributes["items"][0]["descrizione"] if attributes["items"] else None
        )
        return attributes

    def _attributes(self, limit: int | None = SCRUTINI_LIMIT, link=None) -> dict:
        link = link or self._download_url
        items = []
        documenti = self._data.get("scrutini", [])
        if limit is not None:
            documenti = documenti[:limit]
        for d in documenti:
            items.append(
                {
                    "descrizione": d.get("descrizione"),
                    "periodo": d.get("sessione"),
                    "anno": d.get("anno"),
                    "presa_visione_richiesta": d.get("richiede_presa_visione"),
                    "tipo": d.get("tipo"),
                    # il PDF vive dietro la sessione del portale: passa dal proxy
                    "download_url": link(
                        kind="scrutinio",
                        ref=impronta_scrutinio(self._entry_id, d),
                    ),
                }
            )
        stato = self._data.get("scrutini_stato")
        if stato in ("errore", "errore_dati"):
            stato = "errore"
        elif stato != "conservato":
            stato = "ok"
        return {
            "anno": self._data.get("scrutini_anno"),
            "stato_dati": stato_sezione(self.coordinator, stato, self._data.get("scrutini")),
            "ultimo": items[0]["descrizione"] if items else None,
            "items": items,
        }


def _revisione(data: dict) -> str:
    """Return a stable hash of data. The attributes do not copy the private text."""
    text = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class AgendaSensor(_Base):
    _key = "agenda"
    _label = "Agenda"
    _icon = "mdi:calendar"

    def _agenda(self) -> list[dict]:
        """Agenda senza le prenotazioni d'aula, che hanno un calendario dedicato.

        It also has the homework of the family portal.
        """
        return [
            e for e in con_compiti(self._data.get("agenda"), self._data.get("compiti"))
            if (e.get("tipo") or "").lower() not in TIPI_RUMOROSI
        ]

    def _stato_eventi(self) -> str | None:
        """State of the Agenda read, without the homework read."""
        eventi = [
            e for e in self._data.get("agenda", [])
            if (e.get("tipo") or "").lower() not in TIPI_RUMOROSI
        ]
        return stato_sezione(self.coordinator, self._data.get("agenda_stato"), eventi)

    def _stato(self) -> str | None:
        """State of the rows that the Agenda shows: events and homework."""
        stati = (self._data.get("agenda_stato"), self._data.get("compiti_stato"))
        # A failed read of one source makes the Agenda incomplete.
        stato = next((s for s in ("errore", "conservato") if s in stati), stati[0])
        return stato_sezione(self.coordinator, stato, self._agenda())

    def _compiti(self) -> tuple[list[dict], str | None]:
        """Homework rows with their state, for the card and the revision."""
        portale = self._data.get("compiti")
        compiti = normalizza_compiti(portale, self._data.get("agenda"))
        letto = self._data.get("compiti_stato")
        # The Agenda reader removed a row that can be homework.
        scartati = self._data.get("agenda_compiti_incompleti")
        if scartati and letto == "ok":
            letto = "errore"
        stato = stato_sezione(self.coordinator, letto, portale)
        # A failed Agenda read also affects the rows that the Agenda adds or joins.
        agenda_stato = self._stato_eventi()
        if (
            agenda_stato in ("errore", "conservato")
            # old Agenda rows do not hide an incomplete current read
            and (stato == "ok" or (
                agenda_stato == "conservato" and not portale and not scartati
            ))
            and compiti != normalizza_compiti(portale)
        ):
            stato = agenda_stato
        return compiti, stato

    @property
    def native_value(self):
        return len(self._agenda())

    @property
    def extra_state_attributes(self):
        attributes = self._attributes()
        compiti, compiti_stato = self._compiti()
        revision_data = {
            "anno": self._data.get("compiti_anno") or self._data.get("agenda_anno"),
            "stato": compiti_stato,
            "items": compiti,
        }
        # The card watches sensor timestamps. These hashes change when its data changes.
        attributes["compiti_revisione"] = _revisione(revision_data)
        # The items above are limited and short: hash all the data that the card receives.
        attributes["agenda_revisione"] = _revisione(
            self._card_attributes(anno_effettivo(self.coordinator))
        )
        return attributes

    def _card_attributes(self, year_start: int | None) -> dict:
        """Full Agenda of the school year for the card: no item or note limit."""
        attributes = self._attributes(item_limit=None, note_limit=None)
        if year_start is not None:
            attributes["items"] = [
                item for item in attributes["items"]
                if _in_school_year(item.get("inizio"), year_start)
            ]
        attributes["totale"] = len(attributes["items"])
        return attributes

    def _attributes(
        self,
        item_limit: int | None = AGENDA_LIMIT,
        note_limit: int | None = NOTE_MAX,
    ) -> dict:
        agenda = self._agenda()
        items = []
        # i piu' recenti per primi: sono quelli che interessa vedere in dashboard
        for e in sorted(
            agenda,
            key=lambda x: x.get("evtDatetimeBegin") or x.get("evtDate") or "",
            reverse=True,
        ):
            if item_limit is not None and len(items) >= item_limit:
                break
            note = e.get("notes") or ""
            if note_limit is not None:
                note = note[:note_limit]
            items.append(
                {
                    "inizio": e.get("evtDatetimeBegin") or e.get("evtDate"),
                    "fine": e.get("evtDatetimeEnd"),
                    "materia": e.get("subjectDesc"),
                    "note": note,
                    "autore": e.get("authorName"),
                    "tipo": "Compiti" if e.get("evtCode") == "AGHW" else "Verifica",
                }
            )
        return {
            "anno": self._data.get("agenda_anno"),
            "fonte": self._data.get("agenda_fonte"),
            # The change of this value redraws the card.
            "stato_dati": self._stato(),
            "totale": len(agenda),
            "items": items,
        }


class TalksSensor(_Base):
    """Colloqui con i docenti: solo lettura, oggi e i 27 giorni dopo.

    Lo stato e' il numero di colloqui prenotati nell'intervallo. L'intervallo
    si ricalcola a ogni lettura, con il fuso orario di Home Assistant.
    """

    _key = "talks"
    _label = "Colloqui"
    _icon = "mdi:account-voice"

    def _voci(self) -> list[dict]:
        oggi = dt_util.now().date()
        return filtra_ordina(self._data.get("colloqui") or [], oggi)

    @property
    def native_value(self):
        return conta_prenotati(self._voci())

    @property
    def extra_state_attributes(self):
        attributes = self._attributes(limit=TALKS_LIMIT, completo=False)
        attributes["colloqui_revisione"] = _revisione(self._card_attributes())
        return attributes

    def _card_attributes(self) -> dict:
        """All talks for the card. Links and messages of booked talks stay out."""
        return self._attributes(limit=None, completo=True)

    def _attributes(self, limit: int | None = TALKS_LIMIT, completo: bool = False) -> dict:
        voci = self._voci()
        primo, ultimo = intervallo(dt_util.now().date())
        prenotati = conta_prenotati(voci)
        prenotati_tutti = sum(1 for v in voci if v.get("stato") == STATO_PRENOTATO)
        disponibili = sum(1 for v in voci if v.get("stato") != STATO_PRENOTATO)
        if limit is not None:
            # the limit applies to the free rows only: a booked row is never cut
            liberi_ammessi = max(limit - prenotati_tutti, 0)
            tenuti = []
            for v in voci:
                if v.get("stato") != STATO_PRENOTATO:
                    if liberi_ammessi <= 0:
                        continue
                    liberi_ammessi -= 1
                tenuti.append(v)
            voci = tenuti
        # link e messaggi di un colloquio prenotato non escono mai da qui: la card li chiede
        # al comando websocket `talk_link` solo quando l'utente apre la riga
        voci = [
            {k: v for k, v in x.items() if k not in ("link", "messaggi")}
            if x.get("stato") == STATO_PRENOTATO else x
            for x in voci
        ]
        if not completo:
            # note e link restano fuori dagli attributi, che vanno nel Recorder
            voci = [{k: v for k, v in x.items() if k not in ("note", "link")} for x in voci]
        letto = self._data.get("colloqui_stato")
        causa = self._data.get("colloqui_causa") or letto
        stato = stato_sezione(self.coordinator, letto, self._data.get("colloqui"))
        return {
            "stato_dati": stato,
            **({"causa": causa} if stato == "conservato" and causa == "errore_dati" else {}),
            # la card apre la pagina ufficiale su questo server
            "server": self.coordinator.api.server,
            "prenotati": prenotati,
            "disponibili": disponibili,
            "dal": primo.isoformat(),
            "al": ultimo.isoformat(),
            "items": voci,
        }


class AbsencesSensor(_Base):
    """Assenze, ritardi e uscite: solo lettura. Lo stato conta quelle da giustificare."""

    _key = "absences"
    _label = "Assenze e ritardi"
    _icon = "mdi:calendar-remove"

    def _voci(self, year_start: int | None = None) -> list[dict]:
        voci = [v for v in self._data.get("assenze") or [] if isinstance(v, dict)]
        if year_start is not None:
            voci = [v for v in voci if _in_school_year(v.get("data"), year_start)]
        return ordina_assenze(voci)

    @property
    def native_value(self):
        return sum(1 for v in self._voci() if v.get("giustificata") is False)

    @property
    def extra_state_attributes(self):
        attributes = self._attributes(limit=ABSENCES_LIMIT)
        attributes["assenze_revisione"] = _revisione(
            self._card_attributes(anno_effettivo(self.coordinator))
        )
        return attributes

    def _card_attributes(self, year_start: int | None) -> dict:
        """All absences of the school year for the card."""
        return self._attributes(limit=None, year_start=year_start)

    def _attributes(self, limit: int | None = ABSENCES_LIMIT, year_start: int | None = None) -> dict:
        voci = self._voci(year_start)
        return {
            "anno": self._data.get("assenze_anno"),
            "stato_dati": stato_sezione(
                self.coordinator, self._data.get("assenze_stato"), self._data.get("assenze")
            ),
            "totale": len(voci),
            "da_giustificare": sum(1 for v in voci if v.get("giustificata") is False),
            "non_confermate": sum(1 for v in voci if v.get("giustificata") is None),
            "items": voci if limit is None else voci[:limit],
        }


class LessonsSensor(_Base):
    """Lezioni dell'ultima settimana: solo lettura. Lo stato conta quelle di oggi."""

    _key = "lessons"
    _label = "Lezioni"
    _icon = "mdi:book-open-page-variant"

    def _voci(self) -> list[dict]:
        voci = [v for v in self._data.get("lezioni") or [] if isinstance(v, dict)]
        return ordina_lezioni(voci)

    @property
    def native_value(self):
        oggi = dt_util.now().date().isoformat()
        return sum(1 for v in self._voci() if v.get("data") == oggi)

    @property
    def extra_state_attributes(self):
        voci = self._voci()
        return {
            "totale": len(voci),
            "anno": self._data.get("lezioni_anno"),
            "stato": stato_sezione(
                self.coordinator, self._data.get("lezioni_stato"), self._data.get("lezioni")
            ),
            "items": voci[:LESSONS_LIMIT],
        }


def card_data(coordinator: CvvDashboardCoordinator, entry_id: str) -> dict:
    """Build the complete, school-year-scoped payload for the Lovelace card.

    This response is sent over Home Assistant's authenticated WebSocket API.
    It is not written to sensor state attributes or the recorder.
    """
    data = coordinator.data or {}
    year_start = anno_effettivo(coordinator)

    media_sensor = MediaSensor(coordinator, entry_id)
    grades_sensor = GradesSensor(coordinator, entry_id)
    noticeboard_sensor = NoticeboardSensor(coordinator, entry_id)
    notes_sensor = NotesSensor(coordinator, entry_id)
    scrutini_sensor = ScrutiniSensor(coordinator, entry_id)
    agenda_sensor = AgendaSensor(coordinator, entry_id)
    talks_sensor = TalksSensor(coordinator, entry_id)

    # The grade sensors already use only the rows of the school year.
    grade_attributes = grades_sensor.card_attributes()
    grade_items = grade_attributes["items"]
    media_value = media_sensor.native_value
    media_attributes = media_sensor.extra_state_attributes

    board_attributes = noticeboard_sensor._card_attributes(year_start)
    board_items = board_attributes["items"]
    board_value = sum(1 for item in board_items if item.get("letto") is False)

    note_attributes = notes_sensor._card_attributes(year_start)
    note_items = note_attributes["items"]

    agenda_attributes = agenda_sensor._card_attributes(year_start)
    compiti, compiti_stato = agenda_sensor._compiti()
    compiti_items = compiti_per_card(compiti)
    if year_start is not None:
        compiti_items = [
            item for item in compiti_items
            if _in_school_year(item.get("inizio"), year_start)
        ]
    compiti_attributes = {
        "anno": data.get("compiti_anno") or data.get("agenda_anno"),
        "fonte": data.get("compiti_fonte"),
        "stato_dati": compiti_stato,
        "totale": len(compiti_items),
        "items": compiti_items,
    }

    scrutini_attributes = scrutini_sensor._card_attributes(year_start)
    talks_attributes = talks_sensor._card_attributes()
    absences_attributes = AbsencesSensor(coordinator, entry_id)._card_attributes(year_start)

    # un aggiornamento fallito lascia i dati dell'ultima lettura buona: va detto
    errore = getattr(coordinator, "errore_a", None) is not None

    return {
        "nome": coordinator.first_name,
        "aggiornamento": {
            "stato": "errore" if errore else "ok",
            "ultimo": getattr(coordinator, "aggiornato_il", None),
            "riprova_tra": coordinator.attesa_riprova() if errore else 0,
        },
        "anno": year_start,
        "anni": coordinator.api.anni_disponibili(),
        "entita": {
            "media": {"state": media_value, "attributes": media_attributes},
            "voti": {"state": len(grade_items), "attributes": grade_attributes},
            "bacheca": {"state": board_value, "attributes": board_attributes},
            "note": {"state": len(note_items), "attributes": note_attributes},
            "scrutini": {
                "state": len(scrutini_attributes["items"]),
                "attributes": scrutini_attributes,
            },
            "agenda": {
                "state": len(agenda_attributes["items"]),
                "attributes": agenda_attributes,
            },
            "compiti": {
                "state": len(compiti_items),
                "attributes": compiti_attributes,
            },
            "colloqui": {
                "state": talks_attributes["prenotati"],
                "attributes": talks_attributes,
            },
            "assenze": {
                "state": absences_attributes["da_giustificare"],
                "attributes": absences_attributes,
            },
        },
    }
