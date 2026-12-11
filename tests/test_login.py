# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of unexpected login answers, with made-up accounts and responses.
# The real code runs. The stubs come from test_server.py.
# Run: python -m unittest discover -s tests
import asyncio
import json
import unittest
from unittest import mock

import test_server

api = test_server.api
const = test_server.const
flusso = test_server.flusso

HTML = "<html><body>segreto</body></html>"


def _corpo(**campi):
    return json.dumps({"token": "t", "tokenAP": "ap", "ident": "G1", "firstName": "anna", **campi})


class _Risposta:
    def __init__(self, status, testo):
        self.status = status
        self._testo = testo

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def json(self, content_type=None):
        # Like aiohttp: an empty body gives None, a bad body raises ValueError.
        return json.loads(self._testo) if self._testo else None


class _Sessione:
    def __init__(self, status, testo):
        self._risposta = _Risposta(status, testo)

    def post(self, url, **kwargs):
        return self._risposta


class LoginTests(unittest.TestCase):
    def _errore(self, status, testo, classe):
        client = api.CvvDashboardApi(_Sessione(status, testo), "u", "p")
        with self.assertRaises(classe) as preso:
            asyncio.run(client.login())
        self.assertNotIn("segreto", str(preso.exception))
        # A rejected answer must not leave a partial session.
        self.assertIsNone(client.token)
        self.assertIsNone(client.token_ap)
        self.assertIsNone(client.student_id)

    def test_body_that_is_not_json(self):
        for status in (200, 500):
            with self.subTest(status=status):
                self._errore(status, HTML, api.CvvDashboardApiError)

    def test_rejected_credentials_with_any_body(self):
        for status in (401, 403):
            for testo in (HTML, "", "[]", "null", '"segreto"', '{"message": "segreto"}'):
                with self.subTest(status=status, testo=testo):
                    self._errore(status, testo, api.CvvDashboardAuthError)

    def test_json_that_is_not_an_object(self):
        for testo in ("", "null", "[]", '["segreto"]', '"segreto"', "5"):
            with self.subTest(testo=testo):
                self._errore(200, testo, api.CvvDashboardApiError)

    def test_missing_null_or_incorrect_ident(self):
        senza = json.dumps({"token": "segreto"})
        for testo in (senza, *(_corpo(ident=v) for v in (None, 5, [], {}, "", "segreto"))):
            with self.subTest(testo=testo):
                self._errore(200, testo, api.CvvDashboardApiError)

    def test_other_incorrect_fields(self):
        for campi in ({"token": None}, {"token": 5}, {"tokenAP": 5}, {"firstName": 5}):
            with self.subTest(campi=campi):
                self._errore(200, _corpo(**campi), api.CvvDashboardApiError)

    def test_error_status_does_not_show_the_body(self):
        for status, classe in (
            (420, api.CvvDashboardApiError),
            (422, api.CvvDashboardAuthError),
            (500, api.CvvDashboardApiError),
        ):
            for testo in (HTML, "[]", '{"message": "segreto"}'):
                with self.subTest(status=status, testo=testo):
                    self._errore(status, testo, classe)


class FlowTests(unittest.TestCase):
    def test_setup_shows_a_known_error(self):
        for status, testo, errore in (
            (200, HTML, "cannot_connect"),
            (200, "[]", "cannot_connect"),
            (200, _corpo(ident=None), "cannot_connect"),
            (401, HTML, "invalid_auth"),
        ):
            with self.subTest(status=status, testo=testo):
                sessione = _Sessione(status, testo)
                passo = flusso.CvvDashboardConfigFlow()
                passo.hass = mock.Mock()
                dati = {const.CONF_USERNAME: "u", const.CONF_PASSWORD: "p"}
                with mock.patch.object(flusso, "async_get_clientsession", lambda hass: sessione):
                    risultato = asyncio.run(passo.async_step_user(dati))
                self.assertEqual(risultato["errors"], {"base": errore})


if __name__ == "__main__":
    unittest.main()
