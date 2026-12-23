# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>

"""Normalize read-only homework data from ClasseViva."""
from __future__ import annotations

from datetime import time

from .dates import data_agenda

TIPO_COMPITI = "compiti"
# The ID fields of a homework row, in priority order. Both sources use this order.
CAMPI_ID = ("evtId", "homeworkId")


def _identity(voce: dict) -> tuple[object, set[str]]:
    """Return the canonical ID of a row and all its IDs as text.

    The canonical ID is the first usable field of CAMPI_ID. Two rows are the same
    task when they share one ID, in any field. An empty ID or zero is not an ID.
    """
    valori = [
        voce[campo] for campo in CAMPI_ID
        if str(voce.get(campo) or "").strip() not in ("", "0")
    ]
    return (valori[0] if valori else None), {str(v).strip() for v in valori}


def _text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _author(voce: dict) -> str:
    """Return the first teacher field that is a non-empty text."""
    return _text(voce.get("teacherName")) or _text(voce.get("authorName"))


def _date(value) -> str | None:
    """Return "YYYY-MM-DD" when the full value is a real date, else None.

    This is the format of the publication date ("assignmentDate") in each homework row.
    """
    data = data_agenda(value)
    return data[:10] if data else None


def scadenza_valida(voce) -> str | None:
    """Return the due date of a portal row that can be shown, else None."""
    if not isinstance(voce, dict):
        return None
    if not any(_text(voce.get(k)) for k in ("subjectDesc", "homeworkDesc", "notes")):
        return None
    return _date(
        voce.get("expiryDate")
        or voce.get("evtDatetimeBegin")
        or voce.get("assignmentDate")
    )


def _time(value) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return time.fromisoformat(value.strip()).isoformat(timespec="seconds")
    except ValueError:
        return None


def normalizza(
    compiti: list[dict] | None,
    agenda: list[dict] | None = None,
) -> list[dict]:
    """Return homework events and keep agenda homework that has no match."""
    eventi: list[dict] = []
    identificativi: set[str] = set()

    for voce in compiti or []:
        # An invalid row must not reserve its id: the Agenda copy can be valid.
        scadenza = scadenza_valida(voce)
        if not scadenza:
            continue
        identificativo, chiavi = _identity(voce)
        doppione = not identificativi.isdisjoint(chiavi)
        # A duplicate can add an ID that a later row of the same task uses.
        identificativi.update(chiavi)
        if doppione:
            continue

        ora = _time(voce.get("expiryTime"))
        if not ora and isinstance(voce.get("evtDatetimeBegin"), str):
            inizio = voce["evtDatetimeBegin"]
            ora = _time(inizio.split("T", 1)[1]) if "T" in inizio else None
        inizio_compito = f"{scadenza}T{ora}" if ora else scadenza
        eventi.append(
            {
                "evtId": identificativo,
                "homeworkId": identificativo,
                "evtCode": "AGHW",
                "evtDatetimeBegin": inizio_compito,
                "evtDatetimeEnd": inizio_compito,
                "isFullDay": not bool(ora),
                "subjectDesc": _text(voce.get("subjectDesc")),
                "notes": _text(voce.get("homeworkDesc")) or _text(voce.get("notes")),
                "authorName": _author(voce),
                "tipo": TIPO_COMPITI,
                "assignmentDate": _date(voce.get("assignmentDate")),
                "homeworkDone": voce.get("homeworkDone"),
            }
        )

    for voce in agenda or []:
        if not isinstance(voce, dict):
            continue
        tipo = str(voce.get("tipo") or "").lower()
        if tipo != TIPO_COMPITI and voce.get("evtCode") != "AGHW":
            continue

        inizio = data_agenda(voce.get("evtDatetimeBegin") or voce.get("evtDate"))
        if not inizio:
            continue
        identificativo, chiavi = _identity(voce)
        doppione = not identificativi.isdisjoint(chiavi)
        identificativi.update(chiavi)
        if doppione:
            continue

        evento = dict(voce)
        evento.update(
            {
                "evtDatetimeBegin": inizio,
                "evtDatetimeEnd": data_agenda(voce.get("evtDatetimeEnd")) or inizio,
                "isFullDay": bool(voce.get("isFullDay", True)),
                "evtCode": "AGHW",
                "evtId": identificativo,
                "homeworkId": identificativo,
                "tipo": TIPO_COMPITI,
                "authorName": _author(voce),
                "assignmentDate": _date(voce.get("assignmentDate")),
            }
        )
        eventi.append(evento)

    return sorted(
        eventi,
        key=lambda item: item.get("evtDatetimeBegin") or "",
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
