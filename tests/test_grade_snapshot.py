# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the grade snapshot (rows and averages of one read), with made-up data.
# The real code runs. The stubs come from the tests of the school year.
# Run: python -m unittest discover -s tests
import unittest

from test_year import NOW, _Account, _pagina_voti, sensor

SCHEDE = '<ul><li><a href="#S1">Primo periodo</a></li></ul>'
CAMPI = ("voti", "grades", "medie_materia", "medie_periodo", "periodi", "media",
         "grades_year", "voti_fonte")
RIGA_REST = {"evtDate": "2026-10-05", "subjectDesc": "Materia", "decimalValue": 4}


def _pagina(voto):
    return SCHEDE + _pagina_voti(voto)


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
