# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the server choice, with made-up accounts and responses.
# The real code runs. Home Assistant, voluptuous and aiohttp are replaced by small stubs.
# Run: python -m unittest discover -s tests
import asyncio
import datetime
import importlib.util
import json
import pathlib
import sys
import types
import unittest
from unittest import mock

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"
_PKG = "cvvserver"
EU = "web.spaggiari.eu"
SM = "web.spaggiari.sm"


def _modulo(nome, **attributi):
    modulo = types.ModuleType(nome)
    modulo.__dict__.update(attributi)
    return modulo


class _ConfigFlow:
    """Stands for config_entries.ConfigFlow."""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()

    async def async_set_unique_id(self, unico):
        self.unico = unico

    def _abort_if_unique_id_configured(self):
        pass

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_update_reload_and_abort(self, entry, **kwargs):
        return {"type": "abort", **kwargs}


class _OptionsFlow(_ConfigFlow):
    pass


class _Selettore:
    def __init__(self, config=None):
        self.config = config


def _carica():
    selettori = _modulo(
        "homeassistant.helpers.selector",
        SelectSelector=_Selettore,
        SelectSelectorConfig=dict,
        BooleanSelector=_Selettore,
        SelectSelectorMode=types.SimpleNamespace(DROPDOWN="dropdown"),
        TextSelector=_Selettore,
        TextSelectorConfig=dict,
        TextSelectorType=types.SimpleNamespace(PASSWORD="password"),
    )
    config_entries = _modulo(
        "homeassistant.config_entries", ConfigFlow=_ConfigFlow, OptionsFlow=_OptionsFlow
    )
    dt = _modulo("homeassistant.util.dt", now=lambda: datetime.datetime(2026, 12, 11))
    stub = {
        "homeassistant.util": _modulo("homeassistant.util", dt=dt),
        "homeassistant.util.dt": dt,
        "aiohttp": _modulo("aiohttp", ClientError=OSError, ClientSession=object),
        "voluptuous": _modulo(
            "voluptuous",
            Schema=lambda campi: campi,
            Required=lambda chiave, default=None: (chiave, default),
            Optional=lambda chiave, default=None: (chiave, default),
        ),
        "homeassistant": _modulo("homeassistant", config_entries=config_entries),
        "homeassistant.config_entries": config_entries,
        "homeassistant.core": _modulo(
            "homeassistant.core", HomeAssistant=object, callback=lambda funzione: funzione
        ),
        "homeassistant.helpers": _modulo(
            "homeassistant.helpers",
            device_registry=mock.MagicMock(),
            entity_registry=mock.MagicMock(),
        ),
        "homeassistant.helpers.aiohttp_client": _modulo(
            "homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: None
        ),
        "homeassistant.helpers.selector": selettori,
        _PKG: _modulo(_PKG),
    }
    stub[_PKG].__path__ = [str(_DIR)]
    moduli = {}
    with mock.patch.dict(sys.modules, stub):
        for nome in ("const", "absences", "lessons", "talks", "api", "web", "config_flow"):
            spec = importlib.util.spec_from_file_location(f"{_PKG}.{nome}", _DIR / f"{nome}.py")
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[f"{_PKG}.{nome}"] = modulo
            spec.loader.exec_module(modulo)
            moduli[nome] = modulo
    return moduli


_MODULI = _carica()
const = _MODULI["const"]
api = _MODULI["api"]
web = _MODULI["web"]
flusso = _MODULI["config_flow"]


class _Risposta:
    def __init__(self, url, corpo):
        self.status = 200
        self.url = url
        self._corpo = corpo

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        return self._corpo

    async def read(self):
        return b""


class _Sessione:
    """Fake session: records every URL and gives a successful answer."""

    def __init__(self):
        self.indirizzi = []
        self.anni = [2026]

    def _risposta(self, url):
        self.indirizzi.append(url)
        if "myportfolio" in url:
            voci = [{"personalInfo": {"schoolYY": a}} for a in self.anni]
            corpo = {"portfolio": {"items": voci}}
        elif "AuthApi4" in url:
            corpo = {"data": {"auth": {"loggedIn": True}}}
        else:
            corpo = {"token": "t", "tokenAP": "ap", "ident": "G1", "firstName": "anna"}
        return _Risposta(url, corpo)

    def get(self, url, **kwargs):
        return self._risposta(url)

    def post(self, url, **kwargs):
        return self._risposta(url)


def _host(indirizzi):
    return {u.split("/")[2] for u in indirizzi}


class ClientTests(unittest.TestCase):
    def test_default_server_is_the_eu_server(self):
        self.assertEqual(const.SERVERS, (EU, SM))
        self.assertEqual(const.BASE_HOST, EU)
        self.assertEqual(api.CvvDashboardApi(None, "u", "p").server, EU)

    def test_rest_client_uses_the_selected_server(self):
        for server, storico in ((EU, "web25.spaggiari.eu"), (SM, "web25.spaggiari.sm")):
            with self.subTest(server=server):
                sessione = _Sessione()
                client = api.CvvDashboardApi(sessione, "u", "p", None, server)
                asyncio.run(client.login())
                self.assertEqual(_host(sessione.indirizzi), {server})
                self.assertEqual(client.prev_host, storico)
                self.assertEqual(
                    [(h, s) for h, _a, s in client.piani_anno()],
                    [(server, False), (storico, True)],
                )
                self.assertEqual(client._token_per(server), "t")
                self.assertEqual(client._token_per(storico), "ap")
                self.assertEqual(client.host_anno(2025, 2026, server), storico)
                self.assertEqual(client.host_anno(2026, 2026, server), server)

    def test_portal_client_uses_the_selected_server(self):
        sessione = _Sessione()
        client = web.CvvDashboardWebApi(sessione, "u", "p", SM)
        asyncio.run(client.login())
        asyncio.run(client._abilita_anno_precedente("web.spaggiari.sm"))
        self.assertEqual(_host(sessione.indirizzi), {SM})


def _entry(**dati):
    return types.SimpleNamespace(
        entry_id="e1", unique_id="1", options={},
        data={const.CONF_USERNAME: "u", const.CONF_PASSWORD: "p", const.CONF_ANNO: None, **dati},
    )


def _hass(entry):
    hass = mock.Mock()
    hass.config_entries.async_get_entry.return_value = entry
    hass.config_entries.async_entries.return_value = [entry]
    return hass


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.sessione = _Sessione()
        patch = mock.patch.object(flusso, "async_get_clientsession", lambda hass: self.sessione)
        patch.start()
        self.addCleanup(patch.stop)

    def _setup(self, **extra):
        passo = flusso.CvvDashboardConfigFlow()
        passo.hass = mock.Mock()
        dati = {const.CONF_USERNAME: "u", const.CONF_PASSWORD: "p", **extra}
        return asyncio.run(passo.async_step_user(dati))

    def test_setup_offers_only_the_known_servers_with_the_eu_default(self):
        passo = flusso.CvvDashboardConfigFlow()
        schema = asyncio.run(passo.async_step_user())["data_schema"]
        selettore = schema[(const.CONF_SERVER, EU)]
        self.assertEqual(selettore.config["options"], [EU, SM])
        self.assertNotIn("custom_value", selettore.config)

    def test_year_list_follows_the_home_assistant_date(self):
        for adesso, primo in (
            (datetime.datetime(2026, 9, 1, 0, 30), "26/27"),
            (datetime.datetime(2026, 8, 31, 23, 30), "25/26"),
        ):
            orologio = types.SimpleNamespace(now=lambda adesso=adesso: adesso)
            with self.subTest(adesso=adesso), mock.patch.object(flusso, "dt_util", orologio):
                self.assertEqual(flusso._anni_disponibili()[1], primo)

    def test_setup_stores_the_selected_server(self):
        self.assertEqual(self._setup()["data"][const.CONF_SERVER], EU)
        self.sessione.indirizzi.clear()
        risultato = self._setup(**{const.CONF_SERVER: SM})
        self.assertEqual(risultato["data"][const.CONF_SERVER], SM)
        self.assertEqual(_host(self.sessione.indirizzi), {SM})

    def test_reauthentication_uses_the_stored_server(self):
        for dati, server in (({const.CONF_SERVER: SM}, SM), ({}, EU)):
            with self.subTest(server=server):
                self.sessione.indirizzi.clear()
                passo = flusso.CvvDashboardConfigFlow()
                passo.hass = _hass(_entry(**dati))
                passo.context = {"entry_id": "e1"}
                asyncio.run(passo.async_step_reauth_confirm({const.CONF_PASSWORD: "n"}))
                self.assertEqual(_host(self.sessione.indirizzi), {server})

    def test_options_change_the_server_after_a_login(self):
        entry = _entry()
        passo = flusso.CvvDashboardOptionsFlow("e1")
        passo.hass = _hass(entry)
        asyncio.run(passo.async_step_init({const.CONF_ANNO: "Ultimo", const.CONF_SERVER: SM}))
        self.assertEqual(_host(self.sessione.indirizzi), {SM})
        nuovi = passo.hass.config_entries.async_update_entry.call_args.kwargs["data"]
        self.assertEqual(nuovi[const.CONF_SERVER], SM)

    def test_setup_and_options_reject_a_future_year(self):
        passo = flusso.CvvDashboardConfigFlow()
        passo.hass = mock.Mock()
        dati = {const.CONF_USERNAME: "u", const.CONF_PASSWORD: "p", const.CONF_ANNO: "2030"}
        risultato = asyncio.run(passo.async_step_user(dati))
        self.assertEqual(risultato["errors"], {const.CONF_ANNO: "anno_non_disponibile"})

        passo = flusso.CvvDashboardOptionsFlow("e1")
        passo.hass = _hass(_entry())
        risultato = asyncio.run(passo.async_step_init({const.CONF_ANNO: "2030"}))
        self.assertEqual(risultato["errors"], {const.CONF_ANNO: "anno_non_disponibile"})
        passo.hass.config_entries.async_update_entry.assert_not_called()

    def _scelta(self, anno):
        """Error of setup and of options for one year; None if the year is accepted."""
        setup = self._setup(**{const.CONF_ANNO: anno})
        passo = flusso.CvvDashboardOptionsFlow("e1")
        passo.hass = _hass(_entry())
        with mock.patch.object(flusso, "_sposta_registri"):
            opzioni = asyncio.run(passo.async_step_init({const.CONF_ANNO: anno}))
        errori = [r.get("errors", {}).get(const.CONF_ANNO) for r in (setup, opzioni)]
        self.assertEqual(errori[0], errori[1], anno)
        return errori[0]

    def test_setup_and_options_accept_only_the_portfolio_years(self):
        self.sessione.anni = [2026, 2025, 2023]
        for anno, errore in (
            ("2026", None),
            ("2023", None),
            ("2024", "anno_non_disponibile"),
            ("2019", "anno_non_disponibile"),
            ("2027", "anno_non_disponibile"),
            ("abc", "anno_non_valido"),
        ):
            with self.subTest(anno=anno):
                self.assertEqual(self._scelta(anno), errore)

    def test_a_portfolio_with_one_year_also_accepts_the_previous_year(self):
        for anno, errore in (("2026", None), ("2025", None), ("2024", "anno_non_disponibile")):
            with self.subTest(anno=anno):
                self.assertEqual(self._scelta(anno), errore)

    def test_options_keep_a_stored_year_outside_the_portfolio(self):
        entry = _entry(**{const.CONF_ANNO: 2019})
        passo = flusso.CvvDashboardOptionsFlow("e1")
        passo.hass = _hass(entry)
        asyncio.run(passo.async_step_init({const.CONF_ANNO: "2019", const.CONF_PASSWORD: "n"}))
        nuovi = passo.hass.config_entries.async_update_entry.call_args.kwargs["data"]
        self.assertEqual(nuovi[const.CONF_ANNO], 2019)

    def test_options_without_changes_send_no_request(self):
        passo = flusso.CvvDashboardOptionsFlow("e1")
        passo.hass = _hass(_entry(**{const.CONF_SERVER: SM}))
        asyncio.run(passo.async_step_init({const.CONF_ANNO: "Ultimo", const.CONF_SERVER: SM}))
        self.assertEqual(self.sessione.indirizzi, [])

    def test_every_language_file_names_the_server_field(self):
        for nome in ("strings.json", "translations/it.json", "translations/en.json"):
            testi = json.loads((_DIR / nome).read_text(encoding="utf-8"))
            for passo in (testi["config"]["step"]["user"], testi["options"]["step"]["init"]):
                self.assertIn(const.CONF_SERVER, passo["data"], nome)
                self.assertIn(const.CONF_SERVER, passo["data_description"], nome)


if __name__ == "__main__":
    unittest.main()
