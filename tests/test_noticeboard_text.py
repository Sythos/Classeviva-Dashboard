# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the match between portal notice text and REST notices.
# All titles, texts and responses are made up.
# Run: python -m unittest discover -s tests
import asyncio
import unittest
from unittest import mock

from test_year import _MODULI, sensor

web =_MODULI["web"]
coordinator_mod = _MODULI["coordinator"]


def _riga(titolo, testo):
    return {"titolo": titolo, "testo": testo}


def _portale(righe):
    return _leggi_portale(righe)[0]


def _leggi_portale(righe):
    """Run the real portal reader on a made-up answer."""
    client = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)
    client._server = "web.example.test"

    async def sessione(host, storico, azione, label="pagina", *, segna=True):
        return {"gruppo": righe}

    client._con_sessione = sessione
    return asyncio.run(
        client.async_fetch_testi_bacheca([("web.example.test", None, False)])
    )


def _coordinatore(comunicazioni, testi):
    c = coordinator_mod.CvvDashboardCoordinator(None, "user", "password")
    c.data = {"noticeboard": comunicazioni}
    c.web.async_fetch_testi_bacheca = mock.AsyncMock(return_value=(testi, 0))
    c.async_set_updated_data = mock.Mock()
    return c


def _rest(titolo, testo=""):
    return {"cntTitle": titolo, "text": testo, "readStatus": False}


class PortalReaderTests(unittest.TestCase):
    def test_every_row_is_kept_for_a_repeated_title(self):
        testi = _portale([_riga("Gita", "uno"), _riga("Gita", "due")])
        self.assertEqual(testi, {"gita": ["uno", "due"]})

    def test_row_order_does_not_change_the_rows(self):
        a = _portale([_riga("Gita", "uno"), _riga("Gita", "due")])
        b = _portale([_riga("Gita", "due"), _riga("Gita", "uno")])
        self.assertEqual(sorted(a["gita"]), sorted(b["gita"]))


class MatchTests(unittest.TestCase):
    def _esegui(self, c):
        return asyncio.run(c.async_testi_bacheca())

    def test_a_unique_title_adds_the_text(self):
        c = _coordinatore([_rest("Gita")], {"gita": ["testo"]})
        self.assertEqual(self._esegui(c), {"completate": 1})
        self.assertEqual(c.data["noticeboard"][0]["text"], "testo")

    def test_a_repeated_title_gets_no_text(self):
        c = _coordinatore([_rest("Gita"), _rest("Gita")], {"gita": ["uno", "due"]})
        self.assertEqual(self._esegui(c), {"completate": 0})
        self.assertFalse(any(n["text"] for n in c.data["noticeboard"]))

    def test_a_repeated_portal_title_gets_no_text(self):
        c = _coordinatore([_rest("Gita")], {"gita": ["uno", "due"]})
        self.assertEqual(self._esegui(c), {"completate": 0})
        self.assertEqual(c.data["noticeboard"][0]["text"], "")

    def test_a_repeated_rest_title_with_one_text_is_still_ambiguous(self):
        c = _coordinatore([_rest("Gita", "gia"), _rest("Gita")], {"gita": ["uno"]})
        self.assertEqual(self._esegui(c), {"completate": 0})
        self.assertEqual(c.data["noticeboard"][1]["text"], "")

    def test_titles_equal_after_punctuation_removal_are_ambiguous(self):
        c = _coordinatore([_rest("Gita, Roma"), _rest("Gita Roma!")],
                          {"gita roma": ["uno"]})
        self.assertEqual(self._esegui(c), {"completate": 0})

    def test_titles_equal_after_the_60_character_cut_are_ambiguous(self):
        base = "a" * 60
        c = _coordinatore([_rest(base + " uno"), _rest(base + " due")],
                          {base: ["uno"]})
        self.assertEqual(self._esegui(c), {"completate": 0})

    def test_portal_row_order_does_not_change_the_result(self):
        for righe in (["uno", "due"], ["due", "uno"]):
            c = _coordinatore([_rest("Gita")], {"gita": righe})
            self.assertEqual(self._esegui(c), {"completate": 0})

    def test_the_portal_text_replaces_a_cached_text(self):
        voce = {**_rest("Gita", "vecchio"), "pubId": 1, "pubDT": "2026-10-01",
                "testo_da_cache": True}
        c = _coordinatore([voce], {"gita": ["nuovo"]})
        self.assertEqual(self._esegui(c), {"completate": 1})
        self.assertEqual(voce["text"], "nuovo")
        self.assertFalse(voce["readStatus"])
        # the next refresh does not bring the old text back
        self.assertEqual(list(c.api._testi.values()), ["nuovo"])

    def test_the_same_portal_text_keeps_the_cached_format(self):
        voce = {**_rest("Gita", "uno\ndue"), "testo_da_cache": True}
        c = _coordinatore([voce], {"gita": ["uno due"]})
        self.assertEqual(self._esegui(c), {"completate": 0})
        self.assertEqual(voce["text"], "uno\ndue")

    def test_the_read_state_does_not_change(self):
        c = _coordinatore([_rest("Gita")], {"gita": ["testo"]})
        self._esegui(c)
        self.assertFalse(c.data["noticeboard"][0]["readStatus"])


def _avviso(titolo, **campi):
    return {**_rest(titolo), "pubDT": "2026-10-01", "pubId": titolo,
            "cntValidInRange": True, **campi}


class TextCountTests(unittest.TestCase):
    """The sensor counts the notices that the text action can update."""

    def _conta(self, c):
        entity = sensor.NoticeboardSensor(c, "entry")
        return entity._card_attributes(2026)["testi_da_caricare"]

    def _coordinatore(self, voci, testi=None):
        c = _coordinatore(voci, testi or {})
        c.anno = 2026
        return c

    def test_current_cached_missing_and_archived_texts(self):
        for campi, atteso in (
            ({"text": "nuovo"}, 0),
            ({"text": "vecchio", "testo_da_cache": True}, 1),
            ({"text": ""}, 1),
            ({"text": "", "cntValidInRange": False}, 0),
            ({"text": "vecchio", "testo_da_cache": True, "cntValidInRange": False}, 0),
        ):
            with self.subTest(campi=campi):
                c = self._coordinatore([_avviso("Gita", **campi)])
                self.assertEqual(self._conta(c), atteso)
                asyncio.run(c.async_testi_bacheca())
                self.assertEqual(c.web.async_fetch_testi_bacheca.await_count, atteso)

    def test_a_repeated_title_and_another_year_do_not_count(self):
        c = self._coordinatore([
            _avviso("Gita"), _avviso("Gita", pubId=2),
            _avviso("Mensa", pubDT="2025-10-01"),
        ])
        self.assertEqual(self._conta(c), 0)

    def test_a_confirmed_cached_text_leaves_the_count(self):
        voce = _avviso("Gita", text="uno\ndue", testo_da_cache=True)
        c = self._coordinatore([voce], {"gita": ["uno due"]})
        self.assertEqual(asyncio.run(c.async_testi_bacheca()), {"completate": 0})
        self.assertEqual(self._conta(c), 0)
        self.assertEqual(voce["text"], "uno\ndue")
        self.assertFalse(voce["readStatus"])
        c.async_set_updated_data.assert_called_once()


_MISTE = [
    _riga("Gita", "uno"),
    _riga({"it": "Sciopero"}, "due"),
    _riga("Mensa", ["tre"]),
    _riga("Orario", 4),
    _riga(5, "cinque"),
    "riga",
    _riga("Uscita", "sei"),
    _riga("Uscita", {"t": "sette"}),
]


class MalformedRowTests(unittest.TestCase):
    def test_valid_rows_stay_and_a_bad_text_becomes_empty(self):
        testi, non_valide = _leggi_portale(_MISTE)
        self.assertEqual(testi, {
            "gita": ["uno"], "mensa": [""], "orario": [""], "uscita": ["sei", ""],
        })
        self.assertEqual(non_valide, 6)

    def test_the_coordinator_reports_a_partial_result(self):
        c = _coordinatore([_rest("Gita"), _rest("Mensa"), _rest("Uscita")], {})
        client = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)

        async def sessione(host, storico, azione, label="pagina", *, segna=True):
            return {"gruppo": _MISTE}

        client._con_sessione = sessione
        c.web.async_fetch_testi_bacheca = client.async_fetch_testi_bacheca
        c.api.piani_di = lambda anno: [("web.example.test", None, False)]
        self.assertEqual(asyncio.run(c.async_testi_bacheca()),
                         {"completate": 1, "scartate": 6})
        self.assertEqual([n["text"] for n in c.data["noticeboard"]], ["uno", "", ""])
        self.assertFalse(any(n["readStatus"] for n in c.data["noticeboard"]))

    def test_a_portal_without_an_answer_is_an_error(self):
        c = _coordinatore([_rest("Gita")], None)
        self.assertEqual(asyncio.run(c.async_testi_bacheca()),
                         {"completate": 0, "errori": 1})


if __name__ == "__main__":
    unittest.main()
