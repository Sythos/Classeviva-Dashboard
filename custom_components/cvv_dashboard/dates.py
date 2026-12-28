# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>

"""The date rules of the Agenda events and of the school year."""
from __future__ import annotations

import logging
import re
from datetime import date, datetime

_LOGGER = logging.getLogger(__name__)

# The card reads the day and the time by position, so only this layout is valid.
_RE_AGENDA = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
    r"(T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]+)?)?(Z|[+-][0-9]{2}:?[0-9]{2})?)?"
)


def ora_locale() -> datetime:
    """Return the current time in the Home Assistant time zone."""
    # the import is here so that the other date rules do not need Home Assistant
    from homeassistant.util import dt as dt_util

    return dt_util.now()


def anno_scolastico(giorno: date) -> int:
    """Return the start year of the school year of a day. It starts on September 1."""
    return giorno.year if giorno.month >= 9 else giorno.year - 1


def in_school_year(value, year_start: int) -> bool:
    """True when an ISO date belongs to September 1 through August 31."""
    if not value:
        return False
    try:
        event_date = date.fromisoformat(str(value)[:10])
    except ValueError:
        return False
    return date(year_start, 9, 1) <= event_date < date(year_start + 1, 9, 1)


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


# The end dates are optional: `eventi_rest` replaces an invalid end date.
_TESTI_AGENDA = (
    "evtDatetimeBegin", "evtDateBegin", "evtDate",
    "subjectDesc", "notes", "authorName", "evtCode", "tipo",
)


def evento_valido(voce) -> bool:
    """True se la riga REST dell'agenda ha una forma leggibile. Assenti o null ammessi."""
    return isinstance(voce, dict) and all(
        isinstance(voce.get(k), (str, type(None))) for k in _TESTI_AGENDA
    )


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
        intera = flag_giornata(evento.get("isFullDay")) is True
        inizio = data_agenda(
            evento.get("evtDatetimeBegin") or evento.get("evtDateBegin") or evento.get("evtDate"),
            intera,
        )
        if not inizio:
            continue
        # A start without a time also makes an all-day event: keep the written end day.
        fine = data_agenda(
            evento.get("evtDatetimeEnd") or evento.get("evtDateEnd"), intera or "T" not in inizio
        )
        fuori.append({**evento, **orario_evento(evento.get("isFullDay"), inizio, fine or inizio)})
    if len(fuori) < len(eventi):
        _LOGGER.warning("Agenda: ignored %s invalid REST events", len(eventi) - len(fuori))
    return fuori
