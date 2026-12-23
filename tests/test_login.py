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


class _ClientError(Exception):
    """Like aiohttp: a TimeoutError is not a ClientError. The stub uses OSError."""


class _TimeoutAiohttp(_ClientError, TimeoutError):
    """Like the socket timeouts of aiohttp: both a ClientError and a TimeoutError."""


class _RispostaGuasta(_Risposta):
    """One step of a request fails or never ends."""

    def __init__(self, testo, fase, guasto):
        super().__init__(200, testo)
        self._fase = fase
        self._guasto = guasto

    async def _passo(self, fase):
        if fase != self._fase:
            return
        if self._guasto is None:
            await asyncio.Event().wait()
        raise self._guasto

    async def __aenter__(self):
        await self._passo("request")
        return self

    async def json(self, content_type=None):
        await self._passo("body")
        return await super().json()


class _SessioneGuasta:
    def __init__(self, punto=None, guasto=None):
        self._punto, _, self._fase = (punto or "").partition(" ")
        self._guasto = guasto

    def _risposta(self, punto, testo):
        fase = self._fase if punto == self._punto else None
        return _RispostaGuasta(testo, fase, self._guasto)

    def post(self, url, **kwargs):
        return self._risposta("login", _corpo())

    def get(self, url, **kwargs):
        return self._risposta("portfolio", json.dumps(_portfolio(2026)))


PUNTI = ("login request", "login body", "portfolio request", "portfolio body")
FLUSSI = ("setup", "options", "reauth")


class TimeoutFlowTests(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(api.aiohttp, "ClientError", _ClientError)
        patch.start()
        self.addCleanup(patch.stop)

    async def _passo(self, nome, sessione):
        """Run one flow; return its result and the mock of Home Assistant."""
        entry = test_server._entry()
        hass = test_server._hass(entry)
        if nome == "setup":
            passo = flusso.CvvDashboardConfigFlow()
            avvio = passo.async_step_user
            dati = {const.CONF_USERNAME: "u", const.CONF_PASSWORD: "p"}
        elif nome == "options":
            passo = flusso.CvvDashboardOptionsFlow("e1")
            avvio = passo.async_step_init
            dati = {const.CONF_ANNO: "Ultimo", const.CONF_PASSWORD: "n"}
        else:
            passo = flusso.CvvDashboardConfigFlow()
            passo.context = {"entry_id": "e1"}
            avvio = passo.async_step_reauth_confirm
            dati = {const.CONF_PASSWORD: "n"}
        passo.hass = hass
        with mock.patch.object(flusso, "async_get_clientsession", lambda hass: sessione):
            return await avvio(dati), hass

    def _controlla(self, nome, sessione, errore):
        risultato, hass = asyncio.run(self._passo(nome, sessione))
        self.assertEqual(risultato["errors"], {"base": errore})
        hass.config_entries.async_update_entry.assert_not_called()
        hass.config_entries.async_reload.assert_not_called()

    def test_a_timeout_is_a_connection_error(self):
        for nome in FLUSSI:
            for punto in PUNTI:
                for guasto in (TimeoutError(), _TimeoutAiohttp()):
                    with self.subTest(flusso=nome, punto=punto, guasto=type(guasto).__name__):
                        sessione = _SessioneGuasta(punto, guasto)
                        self._controlla(nome, sessione, "cannot_connect")

    def test_a_silent_server_is_a_connection_error(self):
        with mock.patch.object(api, "TIMEOUT_LOGIN", 0.01):
            for nome in FLUSSI:
                for punto in PUNTI:
                    with self.subTest(flusso=nome, punto=punto):
                        self._controlla(nome, _SessioneGuasta(punto), "cannot_connect")

    def test_rejected_credentials_and_422_stay_authentication_errors(self):
        for nome in FLUSSI:
            for status in (401, 422):
                with self.subTest(flusso=nome, status=status):
                    self._controlla(nome, _Sessione(status, HTML), "invalid_auth")

    def test_cancellation_stops_the_flow(self):
        async def annulla(nome, punto):
            compito = asyncio.create_task(self._passo(nome, _SessioneGuasta(punto)))
            await asyncio.sleep(0.01)
            compito.cancel()
            await compito

        for nome in FLUSSI:
            for punto in PUNTI:
                with self.subTest(flusso=nome, punto=punto):
                    with self.assertRaises(asyncio.CancelledError):
                        asyncio.run(annulla(nome, punto))


def _portfolio(*anni):
    return {"portfolio": {"items": [{"personalInfo": {"schoolYY": a}} for a in anni]}}


class PortfolioYearTests(unittest.TestCase):
    def _risolvi(self, risposta, client=None):
        client = client or api.CvvDashboardApi(None, "u", "p")
        with mock.patch.object(client, "_get", mock.AsyncMock(return_value=risposta)):
            asyncio.run(client._resolve_years())
        return client

    def test_order_does_not_change_the_newest_year(self):
        for anni in ((2024, 2025, 2026), (2026, 2025, 2024), (2025, 2026, 2024)):
            with self.subTest(anni=anni):
                client = self._risolvi((200, _portfolio(*anni)))
                self.assertEqual(client.newest_yy, 2026)
                self.assertEqual(client.anni_portfolio, [2026, 2025, 2024])
                self.assertEqual(client.prev_host, api.host_storico(client.server, 2025))

    def test_invalid_years_do_not_set_the_newest_year(self):
        for valore in (1999, 2100, 99999, "abc", None, 0, "", [], {}, True):
            with self.subTest(valore=valore):
                client = self._risolvi((200, _portfolio(valore)))
                self.assertIsNone(client.newest_yy)
                self.assertEqual(client.anni_portfolio, [])
                self.assertIsNone(client.prev_host)

    def test_invalid_rows_are_ignored(self):
        voci = [None, "x", {}, {"personalInfo": None}, {"personalInfo": {"schoolYY": 2100}}]
        voci.append({"personalInfo": {"schoolYY": "2025"}})
        client = self._risolvi((200, {"portfolio": {"items": voci}}))
        self.assertEqual(client.newest_yy, 2025)
        self.assertEqual(client.anni_portfolio, [2025])
        for forma in ({"portfolio": None}, {"portfolio": {"items": None}}, {"portfolio": []}):
            with self.subTest(forma=forma):
                self.assertIsNone(self._risolvi((200, forma)).newest_yy)

    def test_out_of_range_year_does_not_hide_a_valid_one(self):
        client = self._risolvi((200, _portfolio(2150, 2025)))
        self.assertEqual(client.newest_yy, 2025)

    def test_later_empty_or_failed_answer_clears_the_whole_state(self):
        for risposta in ((200, _portfolio()), (500, None), (200, []), (200, _portfolio(1999))):
            with self.subTest(risposta=risposta):
                client = self._risolvi((200, _portfolio(2025, 2026)))
                self.assertIsNotNone(client.prev_host)
                self._risolvi(risposta, client)
                self.assertIsNone(client.newest_yy)
                self.assertEqual(client.anni_portfolio, [])
                self.assertIsNone(client.prev_host)

    def test_the_supported_years_are_the_portfolio_and_the_previous_year(self):
        for anni, attesi in (
            ((2026, 2025, 2024), [2026, 2025, 2024]),
            ((2026, 2023), [2026, 2025, 2023]),
            ((2026,), [2026, 2025]),
            ((), []),
        ):
            with self.subTest(anni=anni):
                client = self._risolvi((200, _portfolio(*anni)))
                self.assertEqual(client.anni_disponibili(), attesi)
                self.assertTrue(client.anno_supportato(None))
                for anno in (2019, 2023, 2024, 2025, 2026, 2027):
                    self.assertEqual(client.anno_supportato(anno), anno in attesi, anno)

    def test_plans_use_the_same_validated_year(self):
        client = self._risolvi((200, _portfolio(2025, 2150, 2026)))
        piani = client.piani_anno()
        self.assertEqual(piani[0], (client.server, 2026, False))
        self.assertEqual(piani[1], (api.host_storico(client.server, 2025), 2025, True))
        vuoto = self._risolvi((500, None), client)
        self.assertEqual(vuoto.piani_anno(), [(client.server, None, False)])

    def _fisso(self, anno, risposta):
        client = api.CvvDashboardApi(None, "u", "p", anno)
        return self._risolvi(risposta, client).piani_anno()

    def test_fixed_year_uses_only_a_confirmed_server(self):
        risposta = (200, _portfolio(2025, 2026))
        server = const.BASE_HOST
        self.assertEqual(self._fisso(2026, risposta), [(server, 2026, False)])
        self.assertEqual(
            self._fisso(2025, risposta), [(api.host_storico(server, 2025), 2025, True)]
        )
        self.assertEqual(self._fisso(2027, risposta), [])

    def test_fixed_year_without_portfolio_has_no_server(self):
        for risposta in ((500, None), (None, ""), (200, _portfolio())):
            for anno in (2025, 2026, 2027):
                with self.subTest(risposta=risposta, anno=anno):
                    self.assertEqual(self._fisso(anno, risposta), [])


class ErrorCodeTests(unittest.TestCase):
    def _messaggio(self, corpo):
        sessione = _Sessione(422, json.dumps(corpo))
        client = api.CvvDashboardApi(sessione, "G1234567X", "hunter2")
        with self.assertRaises(api.CvvDashboardLoginRifiutato) as preso:
            asyncio.run(client.login())
        return str(preso.exception)

    def test_422_shows_only_a_known_safe_error_code(self):
        messaggio = self._messaggio({"error": "120:<b>WsAuth</b>", "message": "segreto"})
        self.assertEqual(messaggio, "Login non processabile (422: 120: WsAuth).")
        self.assertNotIn("segreto", messaggio)

    def test_422_drops_unknown_or_private_remote_text(self):
        for errore in (
            "user g1234567x unknown",
            "bad password hunter2",
            "hunter\n2",
            "OTP 482901",
            "codice fiscale RSSMRA80A01H501U",
            5,
            None,
        ):
            with self.subTest(errore=errore):
                self.assertEqual(
                    self._messaggio({"error": errore}),
                    "Login non processabile (422).",
                )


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
