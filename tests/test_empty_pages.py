# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the notes and report rows after an empty, unknown, or failed page.
# The real code runs, with the made-up account of test_year.py.
# Run: python -m unittest discover -s tests
import asyncio
import unittest

import test_year as anno

NOW, OLD = anno.NOW, anno.OLD
sensor = anno.sensor
web = anno._MODULI["web"]

NOTE_VUOTA = '<table id="sort_table"><thead><tr><th>Nota</th></tr></thead><tbody>\n</tbody></table>'
SCRUTINI = 'var documenti = [{"desc": "Pagella"}];'
SCRUTINI_VUOTI = 'var documenti = []; <span xhref=":params:" class="x"></span>'

# section: (portal page, card entity, populated page, empty page, unknown pages)
SEZIONI = {
    "note_web": ("note", "note", anno._note("nota"), NOTE_VUOTA, (
        "<html>manutenzione</html>",
        '<table id="sort_table"><tbody><tr><td>Nessuna</td></tr></tbody></table>',
        '<table id="sort_table"><tbody>',
    )),
    "scrutini": ("scrutini", "scrutini", SCRUTINI, SCRUTINI_VUOTI, (
        "<html>manutenzione</html>",
        "var documenti = [rotto];",
        "var documenti = [7];",
        'var documenti = []; <span class="x" xhref="/doc"></span>',
        "var documenti = {};",
    )),
}


class EmptyPageTests(unittest.TestCase):
    def _account(self, pagina, piena):
        account = anno._Account()
        account.pagine[(NOW, "voti")] = anno._pagina_voti("8")
        account.pagine[(NOW, pagina)] = piena
        return account

    def _stato(self, account, entita):
        return account.card()["entita"][entita]["attributes"]["stato_dati"]

    def test_a_valid_empty_page_removes_the_old_rows(self):
        for sezione, (pagina, entita, piena, vuota, _) in SEZIONI.items():
            with self.subTest(sezione):
                account = self._account(pagina, piena)
                self.assertTrue(account.aggiorna()[sezione])
                account.pagine[(NOW, pagina)] = vuota
                for _giro in range(2):
                    data = account.aggiorna()
                    self.assertFalse(data.get(sezione))
                    self.assertEqual(data[f"{sezione}_stato"], "vuoto")
                    self.assertEqual(self._stato(account, entita), "ok")
                    self.assertEqual(account.card()["entita"][entita]["state"], 0)

    def test_an_unknown_page_or_a_failed_request_keeps_the_old_rows(self):
        for sezione, (pagina, entita, piena, _, ignote) in SEZIONI.items():
            for nuova in (None, *ignote):
                with self.subTest(sezione, pagina=nuova):
                    account = self._account(pagina, piena)
                    prima = account.aggiorna()
                    self.assertEqual(self._stato(account, entita), "ok")
                    account.pagine[(NOW, pagina)] = nuova
                    for _giro in range(2):
                        data = account.aggiorna()
                        self.assertEqual(data[sezione], prima[sezione])
                        campo = "note_anno" if sezione == "note_web" else "scrutini_anno"
                        self.assertEqual(data[campo], "2026/2027")
                        self.assertEqual(self._stato(account, entita), "conservato")

    def test_a_failed_first_read_is_not_an_empty_list(self):
        for sezione, (pagina, entita, _, _vuota, _ignote) in SEZIONI.items():
            with self.subTest(sezione):
                account = self._account(pagina, None)
                account.aggiorna()
                self.assertEqual(self._stato(account, entita), "errore")

    def test_a_failed_refresh_marks_the_card_rows(self):
        for _, (pagina, entita, piena, _vuota, _ignote) in SEZIONI.items():
            with self.subTest(entita):
                account = self._account(pagina, piena)
                account.aggiorna()
                account.coordinator.last_update_success = False
                self.assertEqual(self._stato(account, entita), "conservato")

    def test_an_empty_current_year_needs_the_previous_year_too(self):
        # the current year has no data: both years are read
        for metodo, pagina, piena, vuota in (
            ("async_fetch_note", "note", SEZIONI["note_web"][2], NOTE_VUOTA),
            ("async_fetch_scrutini", "scrutini", SCRUTINI, SCRUTINI_VUOTI),
        ):
            for correnti, precedenti, atteso in (
                (vuota, vuota, "vuoto"),
                (vuota, None, "errore"),
                (None, vuota, "errore"),
                (vuota, "<html></html>", "errore_dati"),
                (vuota, piena, "ok"),
                (None, piena, "errore"),
            ):
                with self.subTest(pagina, correnti=correnti, precedenti=precedenti):
                    account = anno._Account()
                    account.pagine = {(NOW, pagina): correnti, (OLD, pagina): precedenti}
                    client = account.coordinator.web
                    piani = [(NOW, 2026, False), (OLD, 2025, True)]
                    esito = asyncio.run(getattr(client, metodo)(piani))
                    self.assertEqual(esito["stato"], atteso)


class NotesTableTests(unittest.TestCase):
    """Only a closed notes table with an empty body proves an empty list."""

    def _stato(self, corpo, coda="</tbody></table>"):
        return web.stato_pagina_note(f'<table id="sort_table"><tbody>{corpo}{coda}', [])

    def test_spaces_and_comments_are_an_empty_body(self):
        for corpo in ("", " \n", "<!-- a -->", "\n<!-- a -->\n<!---->\n"):
            with self.subTest(corpo):
                self.assertEqual(self._stato(corpo), "vuoto")

    def test_any_other_body_is_an_unknown_page(self):
        for corpo in ("testo", "<tr></tr>", "<!-- a --><tr></tr>", "<tr></tr><!-- a -->",
                      "<!-- a", "a -->", "</tbody><tbody><tr></tr>"):
            with self.subTest(corpo):
                self.assertEqual(self._stato(corpo), "errore_dati")
        for coda in ("", "</tbody>", "</table>"):
            with self.subTest(coda=coda):
                self.assertEqual(self._stato("", coda), "errore_dati")

    def test_many_comments_do_not_block_the_check(self):
        self.assertEqual(self._stato("<!--" + "--><!--" * 100000), "errore_dati")
        self.assertEqual(self._stato("<!---->" * 100000), "vuoto")


class _Pagina:
    def __init__(self, status):
        self.status = status
        self.url = f"https://{NOW}/pagina"

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def text(self):
        return SCRUTINI_VUOTI


class HttpStatusTests(unittest.TestCase):
    def test_an_error_status_is_a_failed_read(self):
        for stato, atteso in ((200, SCRUTINI_VUOTI), (403, None), (500, None)):
            sessione = type("S", (), {"get": lambda self, url, **k: _Pagina(stato)})()
            client = web.CvvDashboardWebApi(sessione, "user", "password")
            self.assertEqual(asyncio.run(client._scarica_pagina(NOW, "/pagina")), atteso)


if __name__ == "__main__":
    unittest.main()
