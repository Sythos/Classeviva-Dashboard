# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
"""Date of the first read of each grade.

The integration records the day when a grade first appears in a complete
update from the web portal. The date is not a date of ClasseViva.
The first complete read of a scope (student and school year) is a baseline:
the grades that are already present get no date.
A confirmed empty web page is also a complete read: its baseline is empty.
The store keeps only opaque keys and dates. It keeps no copy of a grade.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from collections import Counter
from typing import Any, Protocol

_LOGGER = logging.getLogger(__name__)

STORE_VERSION = 1
_RE_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class _Archivio(Protocol):
    async def async_load(self) -> Any: ...
    async def async_save(self, data: Any) -> None: ...


def chiave_ambito(studente: str, anno: int) -> str:
    """Opaque name of a scope (student and school year)."""
    return hashlib.sha256(f"{studente}|{anno}".encode()).hexdigest()[:16]


def chiave_voto(ambito: str, evento_id: str) -> str:
    """Opaque key of one grade inside a scope."""
    return hashlib.sha256(f"{ambito}|{evento_id}".encode()).hexdigest()[:16]


def _leggi(grezzo: Any) -> dict[str, str | None] | None:
    """Return the saved map, or None when the store is missing or not valid."""
    if not isinstance(grezzo, dict) or grezzo.get("v") != STORE_VERSION:
        return None
    visti = grezzo.get("visti")
    if not isinstance(visti, dict):
        return None
    pulito: dict[str, str | None] = {}
    for chiave, data in visti.items():
        if not isinstance(chiave, str):
            return None
        if data is not None and not (isinstance(data, str) and _RE_DATA.match(data)):
            return None
        pulito[chiave] = data
    return pulito


class PrimaLettura:
    """Keeps the first-read dates of one scope."""

    def __init__(self, archivio: _Archivio, ambito: str) -> None:
        self._archivio = archivio
        self._ambito = ambito
        self._visti: dict[str, str | None] | None = None
        self._caricato = False
        # changes that the store does not confirm yet
        self._da_salvare = False
        self._blocco = asyncio.Lock()

    async def async_aggiorna(self, voti: list[dict], oggi: str) -> None:
        """Set "ricevuto_il" on each grade. Call it only after a complete web read.

        One tracker serves every coordinator of the scope. The lock makes
        load, update and save run one at a time.
        """
        async with self._blocco:
            await self._aggiorna(voti, oggi)

    async def async_baseline_vuota(self) -> None:
        """Save an empty baseline. Call it only after a confirmed empty web page.

        It never replaces a baseline. If the store does not load, it saves
        nothing, because the store can contain a baseline.
        It also saves again the changes of a failed save.
        """
        async with self._blocco:
            if not await self._carica():
                return
            if self._visti is None:
                self._visti = {}
                self._da_salvare = True
            await self._salva()

    async def _carica(self) -> bool:
        """Load the store one time. Return False when the store read fails.

        A failed read is not a missing store: the store can contain dates.
        The tracker stays not loaded and reads the store again at the next call.
        """
        if not self._caricato:
            try:
                grezzo = await self._archivio.async_load()
            except Exception:  # noqa: BLE001 - try again at the next read
                _LOGGER.debug("The first-read dates are not loaded")
                return False
            self._visti = _leggi(grezzo)
            self._caricato = True
        return True

    async def _salva(self) -> None:
        """Save the pending changes. Keep them pending when the save fails."""
        if not self._da_salvare:
            return
        try:
            await self._archivio.async_save({"v": STORE_VERSION, "visti": dict(self._visti)})
        except Exception:  # noqa: BLE001 - try again at the next read
            _LOGGER.debug("The first-read dates are not saved")
            return
        self._da_salvare = False

    async def _aggiorna(self, voti: list[dict], oggi: str) -> None:
        if not voti:
            return  # an empty answer proves nothing: no identity is deleted
        if not await self._carica():
            return  # no date and no save until the store loads

        conteggio = Counter(str(v.get("evento_id") or "") for v in voti)
        chiavi: dict[int, str | None] = {}
        for i, v in enumerate(voti):
            eid = str(v.get("evento_id") or "")
            # an empty or repeated identity is not safe: no date for this item
            chiavi[i] = chiave_voto(self._ambito, eid) if eid and conteggio[eid] == 1 else None

        baseline = self._visti is None
        visti = {} if baseline else self._visti
        nuovi = 0
        for i, v in enumerate(voti):
            chiave = chiavi[i]
            if chiave is None:
                v.pop("ricevuto_il", None)
                continue
            if chiave not in visti:
                if baseline:
                    visti[chiave] = None
                else:
                    visti[chiave] = oggi
                    nuovi += 1
                    _LOGGER.info("New grade first read: key=%s date=%s", chiave, oggi)
            v["ricevuto_il"] = visti[chiave]

        if baseline or nuovi:
            self._visti = visti
            self._da_salvare = True
        await self._salva()
