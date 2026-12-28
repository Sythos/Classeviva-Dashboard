# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
"""Add the server marker to the saved identity of an existing configuration.

Only a configuration of a non-default server changes. Each step can run again:
a failed migration starts again at the next start of Home Assistant.
"""
from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .config_flow import _sposta_registri, _studente_della_entry
from .const import BASE_HOST, CONF_SERVER, DOMAIN, suffisso_server
from .first_read import STORE_VERSION, chiave_ambito

_LOGGER = logging.getLogger(__name__)

# start years that the integration accepts
_ANNI = range(2000, 2100)


async def _async_copia_storico(hass: HomeAssistant, studente: str, suffisso: str) -> None:
    """Copy the first-read stores of one student to the stores of the server.

    The old store stays: a configuration of the default server can use it.
    A store of the server that exists does not change.
    """
    for anno in _ANNI:
        ambito = chiave_ambito(studente, anno)
        dati = await Store(hass, STORE_VERSION, f"{DOMAIN}.first_read_{ambito}").async_load()
        if dati is None:
            continue
        nuovo = Store(hass, STORE_VERSION, f"{DOMAIN}.first_read_{ambito}{suffisso}")
        if await nuovo.async_load() is None:
            await nuovo.async_save(dati)


async def async_migra_server(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Migrate a configuration to minor version 2. Return False on a failure."""
    suffisso = suffisso_server(entry.data.get(CONF_SERVER, BASE_HOST))
    vecchia = entry.unique_id
    nuovi = {}
    if suffisso and vecchia and not vecchia.endswith(suffisso):
        nuova = vecchia + suffisso
        try:
            await _async_copia_storico(hass, _studente_della_entry(entry), suffisso)
            _sposta_registri(hass, entry, vecchia, nuova)
        except Exception:  # noqa: BLE001 - keep the old version and try again
            _LOGGER.exception("Config entry %s: migration failed", entry.entry_id)
            return False
        nuovi["unique_id"] = nuova
    hass.config_entries.async_update_entry(entry, minor_version=2, **nuovi)
    return True
