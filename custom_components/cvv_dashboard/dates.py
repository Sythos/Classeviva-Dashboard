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


def data_agenda(valore, giornata_intera: bool = False) -> str | None:
    """Return "YYYY-MM-DD" or "YYYY-MM-DDTHH:MM..." for a real date, else None.

    This is the one local date rule of the Agenda for all views:
    a timestamp with an offset changes to the Home Assistant time zone.
    A date, a timestamp without an offset (it is already local time) and a value
    of an all-day event keep the written day and time.
    """
    if not isinstance(valore, str):
        return None
    testo = valore.strip().replace(" ", "T")
    if not _RE_AGENDA.fullmatch(testo):
        return None
    try:
        data = datetime.fromisoformat(testo)
        if data.tzinfo is None or giornata_intera:
            return testo
        # only this conversion needs Home Assistant
        from homeassistant.util import dt as dt_util

        return dt_util.as_local(data).isoformat()
    except (ValueError, OverflowError):
        return None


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
        intera = bool(evento.get("isFullDay"))
        inizio = data_agenda(
            evento.get("evtDatetimeBegin") or evento.get("evtDateBegin") or evento.get("evtDate"),
            intera,
        )
        if not inizio:
            continue
        fine = data_agenda(evento.get("evtDatetimeEnd") or evento.get("evtDateEnd"), intera)
        fuori.append({**evento, "evtDatetimeBegin": inizio, "evtDatetimeEnd": fine or inizio})
    if len(fuori) < len(eventi):
        _LOGGER.warning("Agenda: ignored %s invalid REST events", len(eventi) - len(fuori))
    return fuori
