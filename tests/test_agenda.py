# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the Agenda state with a fake portal. Run: python -m unittest discover -s tests
import asyncio
import importlib.util
import json
import pathlib
import sys
import types
import unittest

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"


def _carica_web():
    """Load web.py as part of a small package, with a stub of aiohttp."""
    if "aiohttp" not in sys.modules:
        stub = types.ModuleType("aiohttp")
        stub.ClientError = Exception
        sys.modules["aiohttp"] = stub
    pacchetto = types.ModuleType("cvv_agenda_pkg")
    pacchetto.__path__ = [str(_DIR)]
    sys.modules["cvv_agenda_pkg"] = pacchetto
    for nome in ("const", "web"):
        spec = importlib.util.spec_from_file_location(f"cvv_agenda_pkg.{nome}", _DIR / f"{nome}.py")
        modulo = importlib.util.module_from_spec(spec)
        sys.modules[f"cvv_agenda_pkg.{nome}"] = modulo
        spec.loader.exec_module(modulo)
    return sys.modules["cvv_agenda_pkg.web"]


web = _carica_web()

PIANI = [("web.example", 2026, False), ("web25.example", 2025, True)]
EVENTO = {
    "evento_id": 1, "start": "2025-10-05T00:00:00", "end": "2025-10-05T00:00:00",
    "allDay": True, "title": "Test", "tipo": "nota", "nota_2": "Test",
}


def _api(risposte):
    """Web API with a fake `_con_sessione`: one answer for each host."""
    api = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)

    async def sessione(host, storico, azione, label="pagina", *, segna=True):
        return risposte[host]

    api._con_sessione = sessione
    api._scarica_eventi = lambda host, anno: None
    return api


def _esegui(api):
    return asyncio.run(api.async_fetch_agenda(PIANI))


class AgendaStateTests(unittest.TestCase):
    def test_all_requests_failed_gives_error(self):
        risultato = _esegui(_api({"web.example": None, "web25.example": None}))
        self.assertEqual(risultato["stato"], "errore")
        self.assertEqual(risultato["agenda"], [])

    def test_empty_answer_is_valid(self):
        risultato = _esegui(_api({"web.example": [], "web25.example": []}))
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual(risultato["agenda"], [])

    def test_failed_current_year_and_events_of_previous_year(self):
        api = _api({"web.example": None, "web25.example": [EVENTO]})
        risultato = _esegui(api)
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual(risultato["anno_inizio"], 2025)

    def test_events_of_current_year_keep_the_year(self):
        risultato = _esegui(_api({"web.example": [EVENTO], "web25.example": None}))
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual(risultato["anno_inizio"], 2026)


PAGINA = "<script>var classe_id_page = '1'; var gruppo_id_page = '2';</script>"


class _Risposta:
    """Stub of an HTTP response."""

    def __init__(self, status, testo, url):
        self.status = status
        self.url = url
        self.headers = {"Content-Type": "application/json"}
        self._testo = testo

    async def text(self):
        return self._testo

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _Sessione:
    """Stub of the HTTP session: one page status and one events answer."""

    def __init__(self, stato, corpo, stato_pagina=200):
        self.stato = stato
        self.testo = corpo if isinstance(corpo, str) else json.dumps(corpo)
        self.stato_pagina = stato_pagina

    def get(self, url, **kwargs):
        return _Risposta(self.stato_pagina, PAGINA, url)

    def post(self, url, **kwargs):
        return _Risposta(self.stato, self.testo, url)


def _leggi_http(stato, corpo, stato_pagina=200):
    """Run the real read and parse code on stub HTTP responses."""
    api = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)
    api._session = _Sessione(stato, corpo, stato_pagina)
    api._logged_in = True
    api._prev_host_attivo = None
    api._non_disponibili = {}
    api._headers = lambda **extra: extra

    async def login():
        api._logged_in = True

    api.login = login
    return asyncio.run(api.async_fetch_agenda(PIANI[:1]))


class AgendaResponseTests(unittest.TestCase):
    def assert_failed(self, risultato):
        self.assertEqual(risultato["stato"], "errore")
        self.assertEqual(risultato["agenda"], [])

    def test_valid_events_are_loaded_in_order(self):
        dopo = dict(EVENTO, id=2, start="2025-10-07T00:00:00")
        risultato = _leggi_http(200, [dopo, dict(EVENTO, id=1)])
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual([e["evtId"] for e in risultato["agenda"]], [1, 2])

    def test_valid_empty_list_is_an_empty_agenda(self):
        risultato = _leggi_http(200, [])
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual(risultato["agenda"], [])

    def test_503_with_a_json_body_is_a_failed_read(self):
        for corpo in ({"error": "unavailable"}, [], [EVENTO]):
            with self.subTest(corpo=corpo):
                self.assert_failed(_leggi_http(503, corpo))

    def test_503_of_the_agenda_page_is_a_failed_read(self):
        self.assert_failed(_leggi_http(200, [], stato_pagina=503))

    def test_unexpected_200_answer_is_invalid(self):
        for corpo in (
            {}, {"error": "x"}, None, "not JSON", [1], [{}],
            [dict(EVENTO, start=5)], [dict(EVENTO, title=["x"])],
        ):
            with self.subTest(corpo=corpo):
                self.assert_failed(_leggi_http(200, corpo))

    def test_failed_request_and_empty_previous_year_give_error(self):
        self.assert_failed(_esegui(_api({"web.example": None, "web25.example": []})))


if __name__ == "__main__":
    unittest.main()
