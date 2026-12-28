# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the portal server in the identity keys, with made-up equal student numbers.
# The real code runs. Home Assistant, voluptuous and aiohttp are replaced by small stubs.
# Run: python -m unittest discover -s tests
import asyncio
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest import mock

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"
_PKG = "cvvidentity"
EU = "web.spaggiari.eu"
SM = "web.spaggiari.sm"
DOMINIO = "cvv_dashboard"

_ARCHIVI = {}  # store name -> saved data


class _Store:
    def __init__(self, hass, versione, nome):
        self.nome = nome

    async def async_load(self):
        return _ARCHIVI.get(self.nome)

    async def async_save(self, data):
        _ARCHIVI[self.nome] = data


class _Flusso:
    """Stands for ConfigFlow and OptionsFlow: it keeps the configured unique ids."""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()

    async def async_set_unique_id(self, unico):
        self.unico = unico

    def _abort_if_unique_id_configured(self):
        if any(e.unique_id == self.unico for e in self.hass.config_entries.async_entries(DOMINIO)):
            raise _GiaConfigurato

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}


class _GiaConfigurato(Exception):
    pass


class _Registro:
    """Entity registry and device registry of one Home Assistant."""

    def __init__(self):
        self.entita = []
        self.dispositivi = []

    def aggiungi(self, entry_id, radice):
        for chiave in ("grades", "notes", "calendar"):
            self.entita.append(types.SimpleNamespace(
                entity_id=f"sensor.{entry_id}_{chiave}_{len(self.entita)}", domain="sensor",
                unique_id=f"cvv_{chiave}_{radice}", config_entry_id=entry_id,
            ))
        self.dispositivi.append(types.SimpleNamespace(
            id=f"d{len(self.dispositivi)}", identifiers={(DOMINIO, radice)},
            config_entry_id=entry_id,
        ))

    def async_get_entity_id(self, dominio, piattaforma, unico):
        return next((e.entity_id for e in self.entita if e.unique_id == unico), None)

    def async_update_entity(self, entity_id, new_unique_id):
        assert self.async_get_entity_id("sensor", DOMINIO, new_unique_id) is None
        next(e for e in self.entita if e.entity_id == entity_id).unique_id = new_unique_id

    def async_get_device(self, identifiers):
        return next((d for d in self.dispositivi if d.identifiers & identifiers), None)

    def async_update_device(self, device_id, new_identifiers):
        next(d for d in self.dispositivi if d.id == device_id).identifiers = new_identifiers

    def foto(self):
        return (
            [(e.entity_id, e.unique_id) for e in self.entita],
            [(d.id, d.identifiers) for d in self.dispositivi],
        )


def _modulo(nome, **attributi):
    modulo = types.ModuleType(nome)
    modulo.__dict__.update(attributi)
    return modulo


def _carica():
    def delle_entry(voci):
        return lambda registro, entry_id: [v for v in voci(registro) if v.config_entry_id == entry_id]

    er = _modulo(
        "homeassistant.helpers.entity_registry",
        async_get=lambda hass: hass.registro,
        async_entries_for_config_entry=delle_entry(lambda r: r.entita),
    )
    dr = _modulo(
        "homeassistant.helpers.device_registry",
        async_get=lambda hass: hass.registro,
        async_entries_for_config_entry=delle_entry(lambda r: r.dispositivi),
    )
    config_entries = _modulo(
        "homeassistant.config_entries", ConfigFlow=_Flusso, OptionsFlow=_Flusso,
        ConfigEntry=object,
    )
    stub = {
        "aiohttp": _modulo("aiohttp", ClientError=OSError, ClientSession=object),
        "voluptuous": mock.MagicMock(),
        "homeassistant": _modulo("homeassistant", config_entries=config_entries),
        "homeassistant.config_entries": config_entries,
        "homeassistant.core": _modulo(
            "homeassistant.core", HomeAssistant=object, callback=lambda funzione: funzione
        ),
        "homeassistant.helpers": _modulo(
            "homeassistant.helpers", device_registry=dr, entity_registry=er
        ),
        "homeassistant.helpers.aiohttp_client": _modulo(
            "homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: None
        ),
        "homeassistant.helpers.selector": mock.MagicMock(),
        "homeassistant.helpers.storage": _modulo("homeassistant.helpers.storage", Store=_Store),
        _PKG: _modulo(_PKG),
    }
    stub[_PKG].__path__ = [str(_DIR)]
    moduli = {}
    with mock.patch.dict(sys.modules, stub):
        for nome in ("const", "absences", "lessons", "talks", "api", "first_read",
                     "config_flow", "migration"):
            spec = importlib.util.spec_from_file_location(f"{_PKG}.{nome}", _DIR / f"{nome}.py")
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[f"{_PKG}.{nome}"] = modulo
            spec.loader.exec_module(modulo)
            moduli[nome] = modulo
    return moduli


_MODULI = _carica()
const = _MODULI["const"]
first_read = _MODULI["first_read"]
flusso = _MODULI["config_flow"]
migrazione = _MODULI["migration"]


def _entry(entry_id, unico, anno=None, server=None, minor=1):
    dati = {const.CONF_USERNAME: "u", const.CONF_PASSWORD: "p", const.CONF_ANNO: anno}
    if server:
        dati[const.CONF_SERVER] = server
    return types.SimpleNamespace(
        entry_id=entry_id, unique_id=unico, options={}, data=dati, version=2, minor_version=minor,
    )


def _hass(*entries):
    def aggiorna(entry, **campi):
        entry.__dict__.update(campi)

    hass = mock.Mock()
    hass.registro = _Registro()
    hass.config_entries.async_entries.return_value = list(entries)
    hass.config_entries.async_get_entry = lambda entry_id: next(
        e for e in entries if e.entry_id == entry_id
    )
    hass.config_entries.async_update_entry = aggiorna
    return hass


async def _login(api):
    api.student_id, api.first_name, api.newest_yy = "1", "Anna", 2026


class _Base(unittest.TestCase):
    def setUp(self):
        _ARCHIVI.clear()
        for patch in (
            mock.patch.object(flusso.CvvDashboardApi, "login", _login),
            mock.patch.object(flusso.CvvDashboardApi, "anno_supportato", lambda api, anno: True),
        ):
            patch.start()
            self.addCleanup(patch.stop)


class SetupTests(_Base):
    def _setup(self, hass, server, anno=None):
        passo = flusso.CvvDashboardConfigFlow()
        passo.hass = hass
        dati = {const.CONF_USERNAME: "u", const.CONF_PASSWORD: "p", const.CONF_SERVER: server}
        if anno:
            dati[const.CONF_ANNO] = anno
        asyncio.run(passo.async_step_user(dati))
        return passo.unico

    def test_equal_numbers_on_two_servers_do_not_collide(self):
        hass = _hass(_entry("eu", "1"), _entry("eu25", "1_2025", 2025))
        self.assertEqual(self._setup(hass, SM), "1_sm")
        self.assertEqual(self._setup(hass, SM, "2025"), "1_2025_sm")

    def test_the_same_account_on_the_same_server_is_refused(self):
        for server, unico in ((EU, "1"), (SM, "1_sm")):
            with self.subTest(server=server), self.assertRaises(_GiaConfigurato):
                self._setup(_hass(_entry("a", unico, server=server)), server)


class OptionsTests(_Base):
    def _cambia(self, hass, entry_id, anno, server):
        passo = flusso.CvvDashboardOptionsFlow(entry_id)
        passo.hass = hass
        return asyncio.run(passo.async_step_init(
            {const.CONF_ANNO: anno, const.CONF_SERVER: server}
        ))

    def test_a_server_change_does_not_move_the_old_entities(self):
        for anno in ("Ultimo", "2025"):
            with self.subTest(anno=anno):
                entry = _entry("a", "1", server=EU, minor=2)
                hass = _hass(entry)
                hass.registro.aggiungi("a", "1")
                prima = hass.registro.foto()
                self._cambia(hass, "a", anno, SM)
                self.assertEqual(hass.registro.foto(), prima)
                self.assertTrue(entry.unique_id.endswith("_sm"))

    def test_a_year_change_moves_only_the_entities_of_the_server(self):
        entry = _entry("a", "1_sm", server=SM, minor=2)
        hass = _hass(entry)
        hass.registro.aggiungi("a", "1")  # stays from an earlier server
        hass.registro.aggiungi("a", "1_sm")
        self._cambia(hass, "a", "2025", SM)
        self.assertEqual(entry.unique_id, "1_2025_sm")
        self.assertEqual(
            [e.unique_id for e in hass.registro.entita if e.unique_id.startswith("cvv_grades_")],
            ["cvv_grades_1", "cvv_grades_1_2025_sm"],
        )

    def test_a_year_change_does_not_overwrite_an_old_entity(self):
        hass = _hass(_entry("a", "1", server=EU, minor=2))
        hass.registro.aggiungi("a", "1_2025")
        hass.registro.aggiungi("a", "1")
        prima = hass.registro.foto()
        self._cambia(hass, "a", "2025", EU)
        self.assertEqual(hass.registro.foto(), prima)

    def test_the_server_of_another_entry_is_not_a_duplicate(self):
        hass = _hass(_entry("a", "1", server=EU, minor=2), _entry("b", "1_2025", 2025, minor=2))
        risultato = self._cambia(hass, "a", "2025", SM)
        self.assertEqual(risultato["type"], "create_entry")


class MigrationTests(_Base):
    def _migra(self, hass, entry):
        return asyncio.run(migrazione.async_migra_server(hass, entry))

    def _storico(self, anno, suffisso=""):
        return f"{DOMINIO}.first_read_{first_read.chiave_ambito('1', anno)}{suffisso}"

    def test_the_default_server_does_not_change(self):
        for server in (None, EU):
            with self.subTest(server=server):
                entry = _entry("a", "1", server=server)
                hass = _hass(entry)
                hass.registro.aggiungi("a", "1")
                prima = hass.registro.foto()
                _ARCHIVI[self._storico(2026)] = {"v": 1, "visti": {}}
                self.assertTrue(self._migra(hass, entry))
                self.assertEqual((entry.unique_id, entry.minor_version), ("1", 2))
                self.assertEqual(hass.registro.foto(), prima)
                self.assertEqual(list(_ARCHIVI), [self._storico(2026)])

    def test_an_existing_configuration_keeps_its_entities_and_dates(self):
        for anno, vecchia, nuova in ((None, "1", "1_sm"), (2025, "1_2025", "1_2025_sm")):
            with self.subTest(anno=anno):
                _ARCHIVI.clear()
                entry = _entry("a", vecchia, anno, SM)
                hass = _hass(entry)
                hass.registro.aggiungi("a", vecchia)
                ids = [e.entity_id for e in hass.registro.entita]
                dati = {"v": 1, "visti": {"chiave": "2026-10-01"}}
                _ARCHIVI[self._storico(2025)] = dati

                self.assertTrue(self._migra(hass, entry))
                self.assertEqual((entry.unique_id, entry.minor_version), (nuova, 2))
                self.assertEqual([e.entity_id for e in hass.registro.entita], ids)
                self.assertEqual(
                    [e.unique_id for e in hass.registro.entita],
                    [f"cvv_{k}_{nuova}" for k in ("grades", "notes", "calendar")],
                )
                self.assertEqual(hass.registro.dispositivi[0].identifiers, {(DOMINIO, nuova)})
                self.assertEqual(_ARCHIVI[self._storico(2025, "_sm")], dati)
                self.assertEqual(_ARCHIVI[self._storico(2025)], dati)

    def test_a_second_migration_changes_nothing(self):
        entry = _entry("a", "1", server=SM)
        hass = _hass(entry)
        hass.registro.aggiungi("a", "1")
        _ARCHIVI[self._storico(2026)] = {"v": 1, "visti": {}}
        self.assertTrue(self._migra(hass, entry))
        nuovo = {"v": 1, "visti": {"chiave": "2026-11-01"}}
        _ARCHIVI[self._storico(2026, "_sm")] = nuovo
        prima = (entry.unique_id, hass.registro.foto(), dict(_ARCHIVI))
        self.assertTrue(self._migra(hass, entry))
        self.assertEqual((entry.unique_id, hass.registro.foto(), dict(_ARCHIVI)), prima)

    def test_a_failed_store_copy_keeps_the_old_version(self):
        entry = _entry("a", "1", server=SM)
        hass = _hass(entry)
        hass.registro.aggiungi("a", "1")
        prima = hass.registro.foto()
        with mock.patch.object(_Store, "async_load", side_effect=OSError), \
             self.assertLogs(migrazione.__name__, "ERROR"):
            self.assertFalse(self._migra(hass, entry))
        self.assertEqual((entry.unique_id, entry.minor_version), ("1", 1))
        self.assertEqual(hass.registro.foto(), prima)


if __name__ == "__main__":
    unittest.main()
