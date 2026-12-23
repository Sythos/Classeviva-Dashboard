# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the noticeboard read with made-up hosts, tokens and responses.
# Run: python -m unittest discover -s tests
import asyncio
import importlib.util
import pathlib
import sys
import types
import unittest
from unittest import mock

_DIR = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components" / "cvv_dashboard"
)


class _ClientError(Exception):
    pass


def _carica_api():
    """Load api.py as a package module, with a stub of aiohttp if it is missing."""
    try:
        import aiohttp  # noqa: F401
    except ImportError:
        stub = types.ModuleType("aiohttp")
        stub.ClientError = _ClientError
        stub.ClientSession = object
        sys.modules["aiohttp"] = stub
    pacchetto = types.ModuleType("cvv_pkg")
    pacchetto.__path__ = [str(_DIR)]
    sys.modules["cvv_pkg"] = pacchetto
    spec = importlib.util.spec_from_file_location("cvv_pkg.api", _DIR / "api.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["cvv_pkg.api"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


api = _carica_api()
BASE_HOST = api.BASE_HOST


class _Risposta:
    def __init__(self, status, corpo):
        self.status = status
        self._corpo = corpo

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        return self._corpo


class _Sessione:
    """Fake session: answers by host and records every POST."""

    def __init__(self, risposte):
        self._risposte = risposte
        self.chiamate = []

    def post(self, url, headers=None):
        host = url.split("/")[2]
        self.chiamate.append((host, headers))
        return self._risposte[host]


def _client(sessione, anno):
    c = api.CvvDashboardApi(sessione, "utente", "password", anno)
    c.token = "token-corrente"
    c.token_ap = "token-storico"
    c.student_id = "1"
    c.newest_yy = 2026
    return c


def _esegui(coro):
    return asyncio.run(coro)


DATA = "2026-10-01T08:00:00"


def _voce(**campi):
    return {"pubId": 7, "evtCode": "CF", "pubDT": DATA, "cntTitle": "T", **campi}


CHIAVE = ("CF", "7", DATA, "T")


class NoticeboardReadTests(unittest.TestCase):
    def test_fixed_past_year_falls_back_to_current_server(self):
        sessione = _Sessione({
            "web25.spaggiari.eu": _Risposta(404, None),
            BASE_HOST: _Risposta(200, {"item": {"text": "testo"}}),
        })
        c = _client(sessione, 2025)
        self.assertEqual(_esegui(c.leggi_comunicazione("CF", 7)), "testo")
        self.assertEqual(
            [h for h, _ in sessione.chiamate], ["web25.spaggiari.eu", BASE_HOST]
        )

    def test_failure_on_every_server_gives_none_and_no_cache(self):
        sessione = _Sessione({
            "web25.spaggiari.eu": _Risposta(404, None),
            BASE_HOST: _Risposta(404, None),
        })
        c = _client(sessione, 2025)
        self.assertIsNone(_esegui(c.leggi_comunicazione("CF", 7)))
        self.assertEqual(c._testi, {})

    def test_current_year_does_not_repeat_current_server(self):
        sessione = _Sessione({BASE_HOST: _Risposta(404, None)})
        c = _client(sessione, None)
        self.assertIsNone(_esegui(c.leggi_comunicazione("CF", 7)))
        self.assertEqual([h for h, _ in sessione.chiamate], [BASE_HOST])

    def test_explicit_read_sends_the_request_with_a_cached_text(self):
        sessione = _Sessione({BASE_HOST: _Risposta(200, {"item": {"text": "nuovo"}})})
        c = _client(sessione, None)
        c.ricorda_testo(_voce(), "in cache")
        self.assertEqual(_esegui(c.leggi_comunicazione("CF", 7)), "nuovo")
        self.assertEqual(len(sessione.chiamate), 1)

    def test_cached_text_does_not_hide_a_failed_read(self):
        sessione = _Sessione({BASE_HOST: _Risposta(500, None)})
        c = _client(sessione, None)
        c.ricorda_testo(_voce(), "in cache")
        self.assertIsNone(_esegui(c.leggi_comunicazione("CF", 7)))
        self.assertEqual(c._testi, {CHIAVE: "in cache"})

    def test_preview_uses_the_cache_without_a_request(self):
        for stato in (True, False, None):
            with self.subTest(stato=stato):
                sessione = _Sessione({})
                c = _client(sessione, None)
                c.ricorda_testo(_voce(), "in cache")
                voce = _voce(readStatus=stato)
                _esegui(c._aggiungi_testi([voce]))
                self.assertEqual(voce["text"], "in cache")
                self.assertIs(voce["readStatus"], stato)
                self.assertEqual(sessione.chiamate, [])

    def test_year_plan_keeps_only_the_historical_server(self):
        c = _client(_Sessione({}), 2025)
        self.assertEqual(
            [h for h, _a, _s in c.piani_anno()], ["web25.spaggiari.eu"]
        )



class PreviewTextTests(unittest.TestCase):
    """The current text has priority. The cache needs a safe match."""

    def _prova(self, voci, in_cache="vecchio"):
        sessione = _Sessione({})
        c = _client(sessione, None)
        c.ricorda_testo(_voce(), in_cache)
        _esegui(c._aggiungi_testi(voci))
        self.assertEqual(sessione.chiamate, [])
        return c

    def test_current_text_replaces_the_cached_text(self):
        voce = _voce(text="nuovo", readStatus=False)
        c = self._prova([voce])
        self.assertEqual(voce["text"], "nuovo")
        self.assertNotIn("testo_da_cache", voce)
        self.assertIs(voce["readStatus"], False)
        # a later answer without a text gets the newest text
        dopo = _voce(readStatus=False)
        _esegui(c._aggiungi_testi([dopo]))
        self.assertEqual(dopo["text"], "nuovo")

    def test_an_answer_without_a_usable_text_gets_the_safe_cache_entry(self):
        for testo in (None, "", "  "):
            with self.subTest(testo=testo):
                voce = _voce(text=testo, readStatus=False)
                self._prova([voce])
                self.assertEqual(voce["text"], "vecchio")
                self.assertTrue(voce["testo_da_cache"])

    def test_the_same_ids_of_another_notice_do_not_match(self):
        for campi in (
            {"pubDT": "2025-10-01T08:00:00"}, {"pubDT": "2026-10-02T08:00:00"},
            {"pubDT": None}, {"cntTitle": "Altro"}, {"evtCode": "AL"},
        ):
            with self.subTest(campi=campi):
                voce = _voce(readStatus=False, **campi)
                self._prova([voce])
                self.assertNotIn("text", voce)

    def test_repeated_ids_in_one_answer_are_ambiguous(self):
        voci = [_voce(readStatus=True), _voce(readStatus=True, pubDT="2025-10-01")]
        c = self._prova(voci)
        self.assertFalse(any("text" in v for v in voci))
        self.assertEqual(c._testi, {})


class NoticeDetailShapeTests(unittest.TestCase):
    """HTTP 200 does not prove that the detail has the expected shape."""

    def _leggi(self, corpo):
        c = _client(_Sessione({BASE_HOST: _Risposta(200, corpo)}), None)
        return c, _esegui(c.leggi_comunicazione("CF", 7))

    def test_valid_text_is_returned(self):
        for testo in ("testo", ""):
            c, letto = self._leggi({"item": {"text": testo}})
            self.assertEqual(letto, testo)
            # without the row, the client cannot identify the notice
            self.assertEqual(c._testi, {})

    def test_malformed_detail_gives_none_and_no_cache(self):
        corpi = (
            None, [], ["private"], "private", 5,
            {}, {"item": None}, {"item": "private"}, {"item": ["private"]},
            {"item": {}}, {"item": {"text": None}}, {"item": {"text": 5}},
            {"item": {"text": {"a": "private"}}}, {"item": {"text": ["private"]}},
        )
        for corpo in corpi:
            with self.subTest(corpo=corpo), self.assertLogs(api._LOGGER, "WARNING") as log:
                c, letto = self._leggi(corpo)
                self.assertIsNone(letto)
                self.assertEqual(c._testi, {})
                self.assertNotIn("private", "\n".join(log.output))

    def test_one_failed_detail_does_not_stop_the_next_one(self):
        c = _client(_Sessione({}), None)
        comunicazioni = [
            {"pubId": 1, "cntTitle": "Uno", "readStatus": True},
            {"pubId": 2, "cntTitle": "Due", "readStatus": True},
        ]

        async def leggi(evt, pub):
            if pub == 1:
                raise RuntimeError("private")
            return "testo"

        c.leggi_comunicazione = leggi
        with self.assertLogs(api._LOGGER, "WARNING") as log:
            _esegui(c._aggiungi_testi(comunicazioni))
        self.assertNotIn("text", comunicazioni[0])
        self.assertEqual(comunicazioni[0]["cntTitle"], "Uno")
        self.assertEqual(comunicazioni[1]["text"], "testo")
        self.assertNotIn("private", "\n".join(log.output))

    def test_slow_detail_stops_at_its_time_limit(self):
        c = _client(_Sessione({}), None)
        comunicazioni = [{"pubId": 1, "readStatus": True}, {"pubId": 2, "readStatus": True}]

        async def leggi(evt, pub):
            if pub == 1:
                await asyncio.sleep(60)
            return "testo"

        c.leggi_comunicazione = leggi
        with mock.patch.object(api, "TIMEOUT_TESTO", 0.01), self.assertLogs(api._LOGGER, "WARNING"):
            _esegui(c._aggiungi_testi(comunicazioni))
        self.assertEqual([x.get("text") for x in comunicazioni], [None, "testo"])


class ReadStatusTests(unittest.TestCase):
    """Only a certain read status allows the automatic POST."""

    LETTE = (True, 1, "true", "TRUE", " 1 ")
    NON_LETTE = (False, 0, "false", "False", "0")
    SCONOSCIUTE = (None, "", "yes", "read", 2, -1, 1.0, [], [True], {})

    def test_recognized_and_unknown_values(self):
        for valori, atteso in (
            (self.LETTE, True), (self.NON_LETTE, False), (self.SCONOSCIUTE, None),
        ):
            for valore in valori:
                with self.subTest(valore=valore):
                    self.assertIs(api.stato_lettura({"readStatus": valore}), atteso)
        self.assertIsNone(api.stato_lettura({}))

    def _post(self, voce):
        """URLs of the POST requests that the automatic text read sends."""
        url_chiamati = []

        def post(url, headers=None):
            url_chiamati.append(url)
            return _Risposta(200, {"item": {"text": "testo"}})

        c = _client(types.SimpleNamespace(post=post), None)
        _esegui(c._aggiungi_testi([{"pubId": 7, "evtCode": "CF", **voce}]))
        return url_chiamati

    def test_a_certain_read_notice_gets_one_post_for_that_notice(self):
        url = f"https://{BASE_HOST}/rest/v1/students/1/noticeboard/read/CF/7/101"
        for valore in self.LETTE:
            with self.subTest(valore=valore):
                self.assertEqual(self._post({"readStatus": valore}), [url])

    def test_unread_unknown_or_absent_status_gets_no_post(self):
        for valore in self.NON_LETTE + self.SCONOSCIUTE:
            with self.subTest(valore=valore):
                self.assertEqual(self._post({"readStatus": valore}), [])
        self.assertEqual(self._post({}), [])


if __name__ == "__main__":
    unittest.main()
