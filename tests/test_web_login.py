# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the errors of the web login and of the previous-year sign-on.
# All accounts, secrets and responses are made up.
# The real code runs. The stubs come from test_server.py.
# Run: python -m unittest discover -s tests
import asyncio
import json
import unittest

import test_server

web = test_server.web

SEGRETO = "segreto-inventato"
HOST = "web25.spaggiari.eu"
URL_FINALE = f"https://altro.example/{SEGRETO}?token={SEGRETO}#{SEGRETO}"
ACCESSO = {"data": {"auth": {"loggedIn": True}}}


class _Risposta:
    def __init__(self, corpo="", url="", status=200, errore=None):
        self.status = status
        self.url = url
        self._corpo = corpo
        self._errore = errore

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def read(self):
        if self._errore:
            raise self._errore
        return b""

    async def json(self, content_type=None):
        return json.loads(self._corpo)


class _Sessione:
    """The login uses `post`. The login page and the sign-on use `get`."""

    def __init__(self, post=None, get=None):
        self._post = post or _Risposta(json.dumps(ACCESSO))
        self._get = get or _Risposta()

    def get(self, url, **kwargs):
        return self._get

    def post(self, url, **kwargs):
        return self._post


def _client(sessione):
    return web.CvvDashboardWebApi(sessione, "u", "p")


class WebErrorTests(unittest.TestCase):
    def _controlla(self, sessione, storico, *attesi):
        """The error and the log have the safe facts and no secret."""
        client = _client(sessione)
        with self.assertRaises(web.CvvDashboardWebError) as preso:
            if storico:
                asyncio.run(client._abilita_anno_precedente(HOST))
            else:
                asyncio.run(client.login())
        errore = preso.exception
        # A traceback must not show the original exception.
        self.assertIsNone(errore.__cause__)
        self.assertTrue(errore.__suppress_context__ or errore.__context__ is None)

        async def _azione():
            self.fail("the session is not ready")

        client = _client(sessione)
        with self.assertLogs(web._LOGGER, "DEBUG") as log:
            self.assertIsNone(asyncio.run(client._con_sessione(HOST, storico, _azione)))
        for testo in (str(errore), "\n".join(log.output)):
            self.assertNotIn(SEGRETO, testo)
            for atteso in attesi:
                self.assertIn(atteso, testo)

    def test_remote_login_error_text(self):
        for corpo in (
            {"data": {"auth": {"loggedIn": False, "errors": [SEGRETO]}}},
            {"data": {"auth": {"loggedIn": False}}, "error": SEGRETO},
            {"data": None, "error": SEGRETO},
            {"data": {"auth": SEGRETO}},
            [SEGRETO],
            SEGRETO,
        ):
            with self.subTest(corpo=corpo):
                sessione = _Sessione(post=_Risposta(json.dumps(corpo), status=403))
                self._controlla(sessione, False, "accesso rifiutato", "stato HTTP 403")

    def test_login_answer_that_is_not_json(self):
        sessione = _Sessione(post=_Risposta(f"<html>{SEGRETO}</html>", status=500))
        self._controlla(sessione, False, "JSONDecodeError", "stato HTTP 500")

    def test_login_network_error(self):
        errore = web.aiohttp.ClientError(URL_FINALE)
        sessione = _Sessione(get=_Risposta(errore=errore))
        self._controlla(sessione, False, "non raggiungibile", type(errore).__name__)

    def test_sso_that_ends_on_another_address(self):
        sessione = _Sessione(get=_Risposta(url=URL_FINALE, status=404))
        self._controlla(sessione, True, "non ha raggiunto", "stato HTTP 404")

    def test_sso_network_error(self):
        errore = web.aiohttp.ClientError(URL_FINALE)
        client_get = _Risposta(errore=errore, status=502)

        class _SoloSso(_Sessione):
            def get(self, url, **kwargs):
                return client_get if "xasapi" in url else _Risposta()

        self._controlla(
            _SoloSso(), True, "SSO anno precedente fallito",
            type(errore).__name__, "stato HTTP 502")

    def test_successful_login_and_sso(self):
        finale = f"https://{HOST}/home/"
        client = _client(_Sessione(get=_Risposta(url=finale)))
        asyncio.run(client.login())
        asyncio.run(client._abilita_anno_precedente(HOST))
        self.assertTrue(client._logged_in)
        self.assertEqual(client._prev_host_attivo, HOST)


if __name__ == "__main__":
    unittest.main()
