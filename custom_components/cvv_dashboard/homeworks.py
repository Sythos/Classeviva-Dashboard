# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>

"""Normalize read-only homework data from ClasseViva."""
from __future__ import annotations

import json
import re
from datetime import time

from .dates import data_agenda, flag_giornata, orario_evento

TIPO_COMPITI = "compiti"
# The ID fields of a homework row, in priority order. Both sources use this order.
CAMPI_ID = ("evtId", "homeworkId")
# A text ID is one word with a digit other than zero. "0" and "null" are not IDs.
_ID_TESTO = re.compile(r"(?=[^1-9]*[1-9])[A-Za-z0-9][A-Za-z0-9_-]*")


def _id_text(value) -> str | None:
    """Return a valid ID as text, else None. A valid ID is an integer or a text."""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    testo = str(value).strip()
    return testo if _ID_TESTO.fullmatch(testo) else None


def _identity(voce: dict) -> tuple[object, set[str]]:
    """Return the canonical ID of a row and all its IDs as text.

    The canonical ID is the first valid field of CAMPI_ID. Two rows are the same
    task when they share one ID, in any field.
    """
    validi = [
        (voce[campo], testo) for campo in CAMPI_ID
        if (testo := _id_text(voce.get(campo))) is not None
    ]
    return (validi[0][0] if validi else None), {testo for _, testo in validi}


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _author(voce: dict) -> str:
    """Return the first teacher field that is a non-empty text."""
    return _text(voce.get("teacherName")) or _text(voce.get("authorName"))


def _date(value, giornata_intera: bool = True) -> str | None:
    """Return "YYYY-MM-DD" when the full value is a real date, else None.

    A due date or a publication date ("assignmentDate") is a day: it keeps the written day.
    Each homework row has its publication date in this format.
    """
    data = data_agenda(value, giornata_intera)
    return data[:10] if data else None


def scadenza_valida(voce) -> str | None:
    """Return the due date of a portal row that can be shown, else None."""
    if not isinstance(voce, dict):
        return None
    if not any(_text(voce.get(k)) for k in ("subjectDesc", "homeworkDesc", "notes")):
        return None
    if not voce.get("expiryDate") and voce.get("evtDatetimeBegin"):
        return _date(voce["evtDatetimeBegin"], flag_giornata(voce.get("isFullDay")) is True)
    return _date(voce.get("expiryDate") or voce.get("assignmentDate"))


def _time(value) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return time.fromisoformat(value.strip()).isoformat(timespec="seconds")
    except ValueError:
        return None


def _riga(fonte: int, voce: dict, evento: dict) -> tuple[tuple, set[str], dict]:
    """Prepare one row for _unisci. Source 0 is the portal and has priority.

    In one source, the row with more IDs wins. The content decides the other cases.
    """
    identificativo, chiavi = _identity(voce)
    evento.update({"evtId": identificativo, "homeworkId": identificativo})
    ident = str(identificativo).strip() if chiavi else ""
    contenuto = json.dumps(evento, sort_keys=True, default=repr)
    return (fonte, -len(chiavi), len(ident), ident, contenuto), chiavi, evento


def _unisci(righe: list[tuple[tuple, set[str], dict]]) -> list[dict]:
    """Return one event for each group of rows that have linked IDs.

    A row is (preference, IDs, event). The lowest preference wins in its group.
    A row can link two groups. A row without an ID stays alone.
    """
    gruppi: list[tuple[set[str], list]] = []
    for riga in righe:
        chiavi, membri, altri = set(riga[1]), [riga], []
        for gruppo in gruppi:
            if gruppo[0].isdisjoint(riga[1]):
                altri.append(gruppo)
            else:
                chiavi |= gruppo[0]
                membri += gruppo[1]
        gruppi = [*altri, (chiavi, membri)]

    scelte = [min(membri, key=lambda riga: riga[0]) for _, membri in gruppi]
    # The start time gives the order. The preference orders rows with the same start.
    scelte.sort(key=lambda riga: (riga[2].get("evtDatetimeBegin") or "", riga[0]))
    return [riga[2] for riga in scelte]


def _compito_agenda(voce: dict) -> bool:
    """True for an Agenda row that is homework."""
    return str(voce.get("tipo") or "").lower() == TIPO_COMPITI or voce.get("evtCode") == "AGHW"


def compiti_scartati(lette: list, usate: list) -> bool:
    """True if a reader removed an Agenda row that can be homework.

    The type of a row that is not an object is not known: it can be homework.
    """
    def conta(righe):
        return sum(not isinstance(v, dict) or _compito_agenda(v) for v in righe)

    return conta(lette) > conta(usate)


def normalizza(
    compiti: list[dict] | None,
    agenda: list[dict] | None = None,
) -> list[dict]:
    """Return homework events and keep agenda homework that has no match.

    The order of the input rows does not change the result.
    """
    righe: list[tuple[tuple, set[str], dict]] = []

    for voce in compiti or []:
        # An invalid row must not link IDs: the Agenda copy can be valid.
        scadenza = scadenza_valida(voce)
        if not scadenza:
            continue

        intera = flag_giornata(voce.get("isFullDay")) is True
        ora = _time(voce.get("expiryTime"))
        if ora:
            giorno = scadenza
            # A time with an offset belongs to the written day, not to the local day.
            if (
                time.fromisoformat(ora).tzinfo
                and not voce.get("expiryDate")
                and voce.get("evtDatetimeBegin")
            ):
                giorno = voce["evtDatetimeBegin"].strip()[:10]
            # The date and the time change to local values together.
            unito = data_agenda(f"{giorno}T{ora}")
            # An all-day row keeps the written day.
            if unito and not intera:
                scadenza, ora = unito.split("T", 1)
        elif not intera:
            scritto = voce.get("evtDatetimeBegin")
            inizio = data_agenda(scritto)
            # The local day can differ from the written day: take both from one value.
            if inizio and "T" in inizio and scadenza in (inizio[:10], scritto.strip()[:10]):
                scadenza = inizio[:10]
                ora = _time(inizio.split("T", 1)[1])
        inizio_compito = f"{scadenza}T{ora}" if ora else scadenza
        evento = {
            "evtCode": "AGHW",
            **orario_evento(voce.get("isFullDay"), inizio_compito, inizio_compito),
            "subjectDesc": _text(voce.get("subjectDesc")),
            "notes": _text(voce.get("homeworkDesc")) or _text(voce.get("notes")),
            "authorName": _author(voce),
            "tipo": TIPO_COMPITI,
            "assignmentDate": _date(voce.get("assignmentDate")),
            "homeworkDone": voce.get("homeworkDone"),
        }
        righe.append(_riga(0, voce, evento))

    for voce in agenda or []:
        if not isinstance(voce, dict) or not _compito_agenda(voce):
            continue

        intera = flag_giornata(voce.get("isFullDay")) is True
        inizio = data_agenda(voce.get("evtDatetimeBegin") or voce.get("evtDate"), intera)
        if not inizio:
            continue
        evento = dict(voce)
        fine = data_agenda(voce.get("evtDatetimeEnd"), intera or "T" not in inizio) or inizio
        evento.update(
            {
                **orario_evento(voce.get("isFullDay"), inizio, fine),
                "evtCode": "AGHW",
                "tipo": TIPO_COMPITI,
                "authorName": _author(voce),
                "assignmentDate": _date(voce.get("assignmentDate")),
            }
        )
        righe.append(_riga(1, voce, evento))

    return _unisci(righe)


def con_compiti(agenda: list[dict] | None, compiti: list[dict] | None) -> list[dict]:
    """Return all Agenda events and the homework, each homework one time, by start."""
    altri = [voce for voce in agenda or [] if not _compito_agenda(voce)]
    return sorted(
        altri + normalizza(compiti, agenda),
        key=lambda e: e.get("evtDatetimeBegin") or e.get("evtDate") or "",
    )


def per_card(eventi: list[dict]) -> list[dict]:
    """Build the compact fields used by the Lovelace homework view."""
    return [
        {
            "inizio": evento.get("evtDatetimeBegin"),
            "fine": evento.get("evtDatetimeEnd"),
            "materia": evento.get("subjectDesc"),
            "note": evento.get("notes") or "",
            "autore": evento.get("authorName") or "",
            "tipo": "Compiti",
            "pubblicato": evento.get("assignmentDate"),
            "completato": evento.get("homeworkDone"),
        }
        for evento in eventi
    ]
