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
        fuori.append({**evento, "evtDatetimeBegin": inizio, "evtDatetimeEnd": fine or inizio})
    if len(fuori) < len(eventi):
        _LOGGER.warning("Agenda: ignored %s invalid REST events", len(eventi) - len(fuori))
    return fuori
