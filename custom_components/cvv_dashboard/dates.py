# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>

"""The date contract of the Agenda events."""
from __future__ import annotations

import logging
import re
from datetime import datetime

_LOGGER = logging.getLogger(__name__)

# The card reads the day and the time by position, so only this layout is valid.
_RE_AGENDA = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
    r"(T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]+)?)?(Z|[+-][0-9]{2}:?[0-9]{2})?)?"
)


def data_agenda(valore) -> str | None:
    """Return "YYYY-MM-DD" or "YYYY-MM-DDTHH:MM..." for a real date, else None."""
    if not isinstance(valore, str):
        return None
    testo = valore.strip().replace(" ", "T")
    if not _RE_AGENDA.fullmatch(testo):
        return None
    try:
        datetime.fromisoformat(testo)
    except ValueError:
        return None
    return testo


_FLAG_GIORNATA = {"true": True, "1": True, "false": False, "0": False}


def flag_giornata(valore) -> bool | None:
    """Parse an all-day flag. A missing or unsupported value gives None.

    Supported: booleans, 1, 0, and the texts "true", "false", "1", "0" in any case.
    """
    if isinstance(valore, (bool, int, float)):
        return bool(valore) if valore in (0, 1) else None
    if isinstance(valore, str):
        return _FLAG_GIORNATA.get(valore.strip().lower())
    return None


def orario_evento(flag, inizio: str, fine: str) -> dict:
    """Return the time fields of an event, from dates that `data_agenda` accepts.

    An event is all-day if the start has no time or the flag is true. A missing or
    unsupported flag does not make a timed event all-day. An all-day event keeps
    only the dates, so no view shows a midnight time.
    """
    intera = "T" not in inizio or flag_giornata(flag) is True
    if intera:
        inizio, fine = inizio[:10], fine[:10]
    return {"evtDatetimeBegin": inizio, "evtDatetimeEnd": fine, "isFullDay": intera}


def eventi_rest(eventi) -> list[dict]:
    """Keep the REST Agenda events with a valid start date.

    An invalid end date becomes the start date.
    """
    if not isinstance(eventi, list):
        return []
    fuori: list[dict] = []
    for evento in eventi:
        if not isinstance(evento, dict):
            continue
        inizio = data_agenda(
            evento.get("evtDatetimeBegin") or evento.get("evtDateBegin") or evento.get("evtDate")
        )
        if not inizio:
            continue
        fine = data_agenda(evento.get("evtDatetimeEnd") or evento.get("evtDateEnd"))
        fuori.append({**evento, **orario_evento(evento.get("isFullDay"), inizio, fine or inizio)})
    if len(fuori) < len(eventi):
        _LOGGER.warning("Agenda: ignored %s invalid REST events", len(eventi) - len(fuori))
    return fuori
