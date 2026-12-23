# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the 422 login pause for all runtime paths, with made-up accounts.
# The real code runs. The stubs come from test_year.py.
# Run: python -m unittest discover -s tests
import asyncio
import types
import unittest
from unittest import mock

import test_year

coordinator = test_year._MODULI["coordinator"]
api = test_year._MODULI["api"]
web = test_year._MODULI["web"]
PAUSA = coordinator.PAUSA_422
ORE = coordinator.TOLLERANZA_422


class _Base(unittest.TestCase):
    def setUp(self):
        self.hass = types.SimpleNamespace(data={})
        self.ora = 100
        orologio = mock.patch.object(coordinator.time, "monotonic", lambda: self.ora)
        orologio.start()
        self.addCleanup(orologio.stop)
        self.login = 0
        self.esito = None

    def _coordinator(self, voce="entry-a"):
        c = coordinator.CvvDashboardCoordinator(
            self.hass, "user", "password", retry_scope=voce
        )

        async def login():
            self.login += 1
            await asyncio.sleep(0)
            if self.esito is not None:
                raise self.esito
            c.api.token, c.api.student_id = "t", "1"

        c.api.login = login
        return c

    def _chiama(self, c):
        """A service or download call. It returns the token that the call sees."""

        async def chiamata():
            return c.api.token

        return c.async_con_accesso(chiamata)

    def _errore(self, c, classe):
        with self.assertRaises(classe):
            asyncio.run(self._chiama(c))

    def _rifiuto(self, c):
        self.esito = api.CvvDashboardLoginRifiutato("422")
        self._errore(c, api.CvvDashboardLoginRifiutato)


class RuntimePauseTests(_Base):
    def test_a_422_of_a_service_pauses_all_the_paths(self):
        c = self._coordinator()
        self._rifiuto(c)
        self.ora += PAUSA - 1
        self._errore(c, api.CvvDashboardLoginInPausa)
        c.api.async_fetch = mock.AsyncMock()
        with self.assertRaises(coordinator.UpdateFailed):
            asyncio.run(c._scarica_dati())
        c.api.async_fetch.assert_not_awaited()
        self.assertEqual(self.login, 1)

    def test_a_422_of_an_update_pauses_services(self):
        c = self._coordinator()
        c.api.async_fetch = mock.AsyncMock(
            side_effect=api.CvvDashboardLoginRifiutato("422")
        )
        with self.assertRaises(coordinator.UpdateFailed):
            asyncio.run(c._scarica_dati())
        self._errore(c, api.CvvDashboardLoginInPausa)
        self.assertEqual(self.login, 0)

    def test_entries_are_independent(self):
        self._rifiuto(self._coordinator("entry-a"))
        self.esito = None
        self.assertEqual(asyncio.run(self._chiama(self._coordinator("entry-b"))), "t")

    def test_concurrent_calls_make_one_login(self):
        for esito in (
            None,
            api.CvvDashboardLoginRifiutato("422"),
            api.CvvDashboardAuthError("401"),
            api.CvvDashboardApiError("500"),
        ):
            with self.subTest(esito=esito):
                self.hass.data.clear()
                self.login, self.esito = 0, esito
                c = self._coordinator()

                async def tre():
                    return await asyncio.gather(
                        *(self._chiama(c) for _ in range(3)), return_exceptions=True
                    )

                risultati = asyncio.run(tre())
                self.assertEqual(self.login, 1)
                if esito is None:
                    self.assertEqual(risultati, ["t"] * 3)
                else:
                    self.assertTrue(all(isinstance(r, Exception) for r in risultati))

    def test_the_pause_ends_and_a_login_clears_the_state(self):
        c = self._coordinator()
        self._rifiuto(c)
        self.ora += PAUSA
        self.esito = None
        self.assertEqual(asyncio.run(self._chiama(c)), "t")
        self.assertNotIn("cvv_dashboard_primo_422", self.hass.data)
        self.assertNotIn("cvv_dashboard_ultimo_422", self.hass.data)

    def test_services_also_pause_after_the_tolerance(self):
        c = self._coordinator()
        self._rifiuto(c)
        self.ora += ORE
        self._rifiuto(c)
        self._errore(c, api.CvvDashboardLoginInPausa)
        self.assertEqual(self.login, 2)

    def test_401_or_403_clears_the_422_state(self):
        c = self._coordinator()
        self._rifiuto(c)
        self.ora += PAUSA
        self.esito = api.CvvDashboardAuthError("401")
        self._errore(c, api.CvvDashboardAuthError)
        self.assertNotIn("cvv_dashboard_ultimo_422", self.hass.data)

    def test_a_year_coordinator_shares_the_pause_and_the_token(self):
        base = self._coordinator()
        anno = coordinator.CvvDashboardCoordinator(
            self.hass, "user", "password", 2025, condiviso=base, retry_scope="entry-a"
        )
        self.assertEqual(asyncio.run(self._chiama(anno)), "t")
        self.assertEqual((self.login, base.api.token), (1, "t"))
        base.api.token = None
        self._rifiuto(base)
        self._errore(anno, api.CvvDashboardLoginInPausa)
        self.assertEqual(self.login, 2)


class _Rest:
    """Fake REST session. It counts the logins."""

    def __init__(self):
        self.login = 0
        self.su_get = lambda: None

    def post(self, url, **kwargs):
        self.login += 1
        return _Risposta(200, {"token": "new", "ident": "G1"})

    def get(self, url, **kwargs):
        self.su_get()
        return _Risposta(401 if "talks" in url else 404)


class YearPauseTests(_Base):
    def setUp(self):
        super().setUp()
        self.rest = _Rest()
        self.base = self._coordinator()
        self.base.api._session = self.rest
        # the real login of the API, not the stub of _coordinator
        del self.base.api.login
        self.base.api.token = self.base.api.token_ap = "old"
        self.base.api.student_id = "1"

    def _anno(self, anno):
        c = coordinator.CvvDashboardCoordinator(
            self.hass, "user", "password", anno, condiviso=self.base,
            retry_scope="entry-a",
        )
        c.api._session = self.rest
        return c

    def _scarica(self):
        return asyncio.run(self.base.async_con_accesso(
            lambda: self.base.api.get_download_url("didactics", content_id="1")
        ))

    def test_a_web_422_of_a_past_year_does_not_restore_the_token(self):
        anno, altro = self._anno(2025), self._anno(2024)
        self.base.web._session = _Portale(422)

        async def scarica_dati():
            with self.assertRaises(web.CvvDashboardWebError):
                await anno.web.login()
            return {}

        anno._scarica_dati = scarica_dati
        asyncio.run(anno._aggiorna_con_sessione())
        for c in (self.base, anno, altro):
            self.assertEqual((c.api.token, c.api.token_ap), (None, None))
        with self.assertRaises(api.CvvDashboardLoginInPausa):
            self._scarica()
        for c in (self.base, anno, altro):
            with self.assertRaises(api.CvvDashboardLoginInPausa):
                asyncio.run(c.api.login())
        self.assertEqual(self.rest.login, 0)
        self.ora += PAUSA
        self._scarica()
        self.assertEqual((self.rest.login, self.base.api.token), (1, "new"))

    def test_the_retry_of_the_talks_obeys_the_pause(self):
        self.rest.su_get = self.base.web.su_422
        oggi = coordinator.dt_util.now().date()
        with self.assertRaises(api.CvvDashboardLoginInPausa):
            asyncio.run(self.base.api.async_fetch_colloqui(oggi, oggi))
        self.assertEqual(self.rest.login, 0)

    def test_the_retry_of_an_update_keeps_the_pause(self):
        async def scarica():
            self.base.web.su_422()
            raise api.CvvDashboardTokenScaduto("expired")

        self.base.api.piani_anno = lambda: [("host", 2026, False)]
        self.base.api._scarica = scarica
        # not ConfigEntryAuthFailed: the password is not the problem
        with self.assertRaises(coordinator.UpdateFailed):
            asyncio.run(self.base._scarica_dati())
        self.assertTrue(self.base._login_in_pausa(con_tolleranza=False))
        self.assertEqual(self.rest.login, 0)

    def test_an_error_after_a_new_422_keeps_the_pause(self):
        async def fetch():
            self.base.web.su_422()
            raise api.CvvDashboardApiError("500")

        self.base.api.async_fetch = fetch
        with self.assertRaises(coordinator.UpdateFailed):
            asyncio.run(self.base._scarica_dati())
        self.assertTrue(self.base._login_in_pausa(con_tolleranza=False))

    def test_only_an_update_logs_in_after_the_tolerance(self):
        self.base.web.su_422()
        self.ora += ORE
        self.base.web.su_422()
        with self.assertRaises(api.CvvDashboardLoginInPausa):
            asyncio.run(self.base.api.login())
        self.base.api.async_fetch = self.base.api.login
        asyncio.run(self.base._scarica_rest())
        self.assertEqual(self.rest.login, 1)

    def test_a_second_account_can_log_in(self):
        altro = self._coordinator("entry-b")
        altro.api.token = "other"
        self.base.web.su_422()
        self.assertEqual(altro.api.token, "other")
        self.assertFalse(altro.api.in_pausa())


class _Risposta:
    def __init__(self, status, corpo=None):
        self.status = status
        self.corpo = corpo
        self.headers = {}

    async def json(self, **kwargs):
        return self.corpo

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def read(self):
        return b""


class _Portale:
    def __init__(self, status):
        self.status = status
        self.post_fatti = 0

    def get(self, url, **kwargs):
        return _Risposta(200)

    def post(self, url, **kwargs):
        self.post_fatti += 1
        return _Risposta(self.status)


class WebPauseTests(_Base):
    def test_a_web_422_pauses_web_and_rest_logins(self):
        c = self._coordinator()
        c.web._session = _Portale(422)
        with self.assertRaises(web.CvvDashboardWebError):
            asyncio.run(c.web.login())
        with self.assertRaises(web.CvvDashboardWebError):
            asyncio.run(c.web.login())
        self._errore(c, api.CvvDashboardLoginInPausa)
        self.assertEqual((c.web._session.post_fatti, self.login), (1, 0))

    def test_a_rest_422_pauses_the_web_login(self):
        c = self._coordinator()
        c.web._session = _Portale(200)
        self._rifiuto(c)
        with self.assertRaises(web.CvvDashboardWebError):
            asyncio.run(c.web.login())
        self.assertEqual(c.web._session.post_fatti, 0)

    def test_concurrent_web_requests_make_one_login(self):
        c = self._coordinator()

        async def login():
            self.login += 1
            await asyncio.sleep(0)
            c.web._logged_in = True

        c.web.login = login

        async def azione():
            return "page"

        async def tre():
            return await asyncio.gather(
                *(c.web._con_sessione("host", False, azione) for _ in range(3))
            )

        self.assertEqual(asyncio.run(tre()), ["page"] * 3)
        self.assertEqual(self.login, 1)


if __name__ == "__main__":
    unittest.main()
