# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the grade snapshot (rows and averages of one read), with made-up data.
# The real code runs. The stubs come from the tests of the school year.
# Run: python -m unittest discover -s tests
import unittest
from unittest import mock

from test_year import _MODULI, NOW, OLD, _Account, _pagina_voti, sensor

SCHEDE = '<ul><li><a href="#S1">Primo periodo</a></li></ul>'
CAMPI = ("voti", "grades", "medie_materia", "medie_periodo", "periodi", "media",
         "grades_year", "voti_fonte")
RIGA_REST = {"evtDate": "2026-10-05", "subjectDesc": "Materia", "decimalValue": 4}


def _pagina(voto):
    return SCHEDE + _pagina_voti(voto)


class _Store:
    """Stands for the Home Assistant store. The content survives a restart."""

    contenuti: dict = {}
    errore_lettura = False

    def __init__(self, hass, version, key):
        self.key = key

    async def async_load(self):
        if self.errore_lettura:
            raise OSError("lost")
        return self.contenuti.get(self.key)

    async def async_save(self, data):
        self.contenuti[self.key] = data


class EmptyBaselineTests(unittest.TestCase):
    """A confirmed empty web page is the baseline of its school year."""

    OGGI = "2026-12-11"

    def setUp(self):
        _Store.contenuti = {}
        patch = mock.patch.object(_MODULI["coordinator"], "Store", _Store)
        patch.start()
        self.addCleanup(patch.stop)

    def _account(self, pagina):
        account = _Account()
        del account.pagine[(OLD, "voti")]
        if pagina is None:
            del account.pagine[(NOW, "voti")]
        else:
            account.pagine[(NOW, "voti")] = pagina
        return account

    def _date(self, account, voto="8"):
        account.pagine[(NOW, "voti")] = _pagina(voto)
        return [v.get("ricevuto_il") for v in account.aggiorna()["voti"]]

    def test_grade_after_an_empty_page_gets_the_date(self):
        account = self._account(SCHEDE)
        data = account.aggiorna()
        self.assertNotIn("voti_anni_vuoti", data)
        self.assertEqual(self._date(account), [self.OGGI])

    def test_empty_baseline_survives_a_restart(self):
        self._account(SCHEDE).aggiorna()
        self.assertEqual(self._date(self._account(None)), [self.OGGI])

    def test_empty_current_year_with_grades_of_the_previous_year(self):
        account = self._account(SCHEDE)
        account.pagine[(OLD, "voti")] = _pagina("7")
        # the server of the current year refuses the grades: both years are read
        account.risposte[(NOW, "grades")] = (404, {})
        # the current year has no other data: the card shows the previous year
        del account.risposte[(NOW, "agenda")]
        del account.risposte[(NOW, "absences/details")]
        self.assertEqual(account.aggiorna()["grades_year"], "2025/2026")
        self.assertEqual(self._date(account), [self.OGGI])

    def test_failed_or_malformed_read_saves_no_baseline(self):
        for pagina in (None, "<html>manutenzione</html>",
                       SCHEDE + '<td class="nuova" evento_id="9"></td>'):
            for rest in ((200, {"grades": []}), (200, {"grades": [RIGA_REST]})):
                with self.subTest(pagina=pagina, rest=rest):
                    _Store.contenuti = {}
                    account = self._account(pagina)
                    account.risposte[(NOW, "grades")] = rest
                    account.aggiorna()
                    self.assertEqual(_Store.contenuti, {})
                    self.assertEqual(self._date(account), [None])

    def test_saved_date_survives_a_failed_store_read(self):
        account = self._account(SCHEDE)
        account.aggiorna()
        self._date(account)
        (chiave, salvato), = _Store.contenuti.items()
        salvato["visti"] = dict.fromkeys(salvato["visti"], "2026-09-30")
        prima = {chiave: dict(salvato)}
        riavviato = self._account(None)
        with mock.patch.object(_Store, "errore_lettura", True):
            self.assertEqual(self._date(riavviato), [None])
        self.assertEqual(_Store.contenuti, prima)
        self.assertEqual(self._date(riavviato), ["2026-09-30"])

    def test_first_read_with_grades_is_a_baseline(self):
        self.assertEqual(self._date(self._account(None)), [None])

    def test_later_empty_page_keeps_the_baseline(self):
        account = self._account(_pagina("8"))
        account.aggiorna()
        salvati = dict(_Store.contenuti)
        account.pagine[(NOW, "voti")] = SCHEDE
        account.aggiorna()
        self.assertEqual(_Store.contenuti, salvati)
        self.assertEqual(self._date(account), [None])


class GradeSnapshotTests(unittest.TestCase):
    def _account(self, voto="8"):
        account = _Account()
        account.pagine[(NOW, "voti")] = _pagina(voto)
        return account

    def _verifica(self, account, media, righe):
        """The sensors and the card data show the same rows and averages."""
        sensore = sensor.MediaSensor(account.coordinator, "entry")
        voti = sensor.GradesSensor(account.coordinator, "entry")
        card = account.card()["entita"]
        self.assertEqual(sensore.native_value, media)
        self.assertEqual(card["media"]["state"], media)
        for chiave in ("per_materia", "per_periodo"):
            self.assertEqual(card["media"]["attributes"][chiave],
                             sensore.extra_state_attributes[chiave], chiave)
            self.assertEqual(bool(sensore.extra_state_attributes[chiave]),
                             media is not None and voti._data.get("voti_fonte") != "rest", chiave)
        self.assertEqual(voti.native_value, righe)
        self.assertEqual(card["voti"]["state"], righe)

    def test_normal_read(self):
        account = self._account()
        account.aggiorna()
        self._verifica(account, 8, 1)

    def test_rows_without_an_average_remove_the_old_average(self):
        account = self._account()
        account.aggiorna()
        account.pagine[(NOW, "voti")] = _pagina("s")
        for _ in range(2):
            data = account.aggiorna()
            self.assertEqual([v["voto"] for v in data["voti"]], ["s"])
            self._verifica(account, None, 1)

    def test_valid_empty_read_removes_the_old_snapshot(self):
        account = self._account()
        account.aggiorna()
        account.pagine[(NOW, "voti")] = SCHEDE
        data = account.aggiorna()
        self.assertFalse(data.get("voti"))
        self._verifica(account, None, 0)

    def test_failed_read_keeps_the_full_snapshot(self):
        for pagina in (None, "<html>manutenzione</html>",
                       SCHEDE + '<td class="nuova" evento_id="9"></td>'):
            for rest in ((200, {"grades": []}), (200, {"grades": [RIGA_REST]}), (503, "")):
                with self.subTest(pagina=pagina, rest=rest):
                    account = self._account()
                    prima = account.aggiorna()
                    account.pagine[(NOW, "voti")] = pagina
                    account.risposte[(NOW, "grades")] = rest
                    for _ in range(2):
                        dopo = account.aggiorna()
                        for campo in CAMPI:
                            self.assertEqual(dopo.get(campo), prima.get(campo), campo)
                        self._verifica(account, 8, 1)

    def test_failed_read_keeps_a_snapshot_without_an_average(self):
        account = self._account("s")
        account.aggiorna()
        del account.pagine[(NOW, "voti")]
        account.risposte[(NOW, "grades")] = (200, {"grades": [RIGA_REST]})
        account.aggiorna()
        self._verifica(account, None, 1)

    def test_failed_rest_read_keeps_the_rest_snapshot(self):
        for risposta in ((503, ""), (200, "text"), (200, {"grades": [None]})):
            with self.subTest(risposta=risposta):
                account = _Account()
                account.risposte[(NOW, "grades")] = (200, {"grades": [RIGA_REST]})
                account.aggiorna()
                self._verifica(account, 4, 1)
                account.risposte[(NOW, "grades")] = risposta
                data = account.aggiorna()
                self.assertEqual(data["grades"], [RIGA_REST])
                self._verifica(account, 4, 1)

    def test_valid_empty_rest_read_replaces_the_rest_snapshot(self):
        account = _Account()
        account.risposte[(NOW, "grades")] = (200, {"grades": [RIGA_REST]})
        account.aggiorna()
        account.risposte[(NOW, "grades")] = (200, {"grades": []})
        account.aggiorna()
        self._verifica(account, None, 0)


if __name__ == "__main__":
    unittest.main()
