# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the teaching material answer, with made-up data.
# Run: python -m unittest discover -s tests
import unittest

from test_year import NOW, _Account, sensor

_FILE = {"contentId": 5, "contentName": "Scheda", "objectType": "file"}


def _docente(contenuti=None, **altro):
    cartella = {"folderName": "Cartella", "contents": [_FILE] if contenuti is None else contenuti}
    return {"teacherName": " Docente ", "folders": [cartella], **altro}


class DidacticsTests(unittest.TestCase):
    def _leggi(self, account, body, stato_http=200):
        account.risposte[(NOW, "didactics")] = (stato_http, body)
        data = account.aggiorna()
        entita = sensor.DidacticsSensor(account.coordinator, "entry")
        return data, entita.native_value, entita.extra_state_attributes

    def _nomi(self, attributi):
        return [[f["nome"] for f in d["file"]] for d in attributi["items"]]

    def test_both_keys_give_the_same_list(self):
        for chiave in ("didacticts", "didactics"):
            with self.subTest(chiave=chiave):
                _, totale, attributi = self._leggi(_Account(), {chiave: [_docente()]})
                self.assertEqual((totale, attributi["stato_dati"]), (1, "ok"))
                self.assertEqual(attributi["items"][0]["docente"], "Docente")
                self.assertIn("download_url", attributi["items"][0]["file"][0])

    def test_an_invalid_branch_keeps_the_valid_ones(self):
        cartella = _docente()["folders"][0]
        for ramo in (
            None, "testo", {"folders": None}, {"folders": "x"},
            {"folders": [None]}, {"folders": ["x"]},
            {"folders": [{"contents": None}]}, {"folders": [{"contents": "abc"}]},
            {"folders": [{"contents": {"a": 1}}]}, {"folders": [{"contents": [None, "x"]}]},
        ):
            with self.subTest(ramo=ramo):
                _, totale, attributi = self._leggi(
                    _Account(), {"didacticts": [ramo, _docente()]}
                )
                self.assertEqual((totale, attributi["stato_dati"]), (1, "ok"))
                self.assertEqual(sum(map(len, self._nomi(attributi))), totale)
        # also inside one teacher and one folder
        _, totale, attributi = self._leggi(_Account(), {"didacticts": [{
            "folders": [None, {"contents": "x"}, {**cartella, "contents": [7, _FILE]}],
        }]})
        self.assertEqual((totale, self._nomi(attributi)), (1, [["Scheda"]]))

    def test_a_value_of_the_wrong_type_is_removed(self):
        voce = {"contentName": 7, "shareDT": [], "objectType": "file", "contentId": {}, "link": 3}
        docente = {"teacherName": 7, "folders": [{"folderName": {}, "contents": [voce]}]}
        _, totale, attributi = self._leggi(_Account(), {"didacticts": [docente]})
        self.assertEqual(totale, 1)
        self.assertEqual(attributi["items"], [
            {"docente": "", "file": [{"nome": None, "cartella": None, "data": None}]},
        ])

    def test_a_valid_empty_answer_removes_the_old_list(self):
        for vuota in ([], [{"teacherName": "Docente", "folders": []}]):
            with self.subTest(vuota=vuota):
                account = _Account()
                self._leggi(account, {"didacticts": [_docente()]})
                _, totale, attributi = self._leggi(account, {"didacticts": vuota})
                self.assertEqual((totale, attributi["stato_dati"]), (0, "ok"))

    def test_an_unusable_answer_is_an_error_and_keeps_the_old_list(self):
        for risposta in (
            (503, ""), (200, "testo"), (200, []), (200, {}),
            (200, {"didacticts": None}), (200, {"didactics": "x"}),
            (200, {"didacticts": [None]}), (200, {"didacticts": [{"folders": None}]}),
            (200, {"didacticts": [_docente("abc")]}),
        ):
            with self.subTest(risposta=risposta):
                stato, body = risposta
                data, totale, attributi = self._leggi(_Account(), body, stato)
                self.assertEqual((totale, attributi["stato_dati"]), (0, "errore"))
                account = _Account()
                self._leggi(account, {"didacticts": [_docente()]})
                data, totale, attributi = self._leggi(account, body, stato)
                self.assertEqual((totale, attributi["stato_dati"]), (1, "conservato"))
                self.assertEqual(data["didactics_anno"], 2026)


if __name__ == "__main__":
    unittest.main()
