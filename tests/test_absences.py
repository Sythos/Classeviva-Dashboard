# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the absences helpers with made-up data. Run: python -m unittest discover -s tests
import importlib.util
import pathlib
import unittest

_FILE = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components" / "cvv_dashboard" / "absences.py"
)
_SPEC = importlib.util.spec_from_file_location("cvv_absences", _FILE)
absences = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(absences)

_INIT = _FILE.parent / "__init__.py"


def _evento(codice, data, **extra):
    return {"evtCode": codice, "evtDate": data, "isJustified": False, **extra}


class NormalizeTests(unittest.TestCase):
    def test_three_types_and_unknown_code(self):
        body = {"events": [
            _evento("ABA0", "2026-10-01"),
            _evento("ABR0", "2026-10-02"),
            _evento("ABU0", "2026-10-03"),
            _evento("XYZ9", "2026-10-04"),
        ]}
        voci = absences.normalizza(body)
        self.assertEqual([v["tipo"] for v in voci], ["assenza", "ritardo", "uscita", "altro"])
        self.assertEqual(voci[3]["codice"], "XYZ9")

    def test_justified_reason_and_hour(self):
        body = {"events": [
            _evento("ABR0", "2026-10-02", isJustified=True, justifReasonDesc="Visita", evtHPos=2),
            _evento("ABU0", "2026-10-03", evtValue="11:30"),
        ]}
        primo, secondo = absences.normalizza(body)
        self.assertTrue(primo["giustificata"])
        self.assertEqual(primo["motivo"], "Visita")
        self.assertEqual(primo["ora"], 2)
        self.assertFalse(secondo["giustificata"])
        self.assertEqual(secondo["ora"], "11:30")

    def test_missing_fields_and_bad_bodies(self):
        self.assertEqual(absences.normalizza([{"evtDate": "2026-10-01"}])[0]["tipo"], "altro")
        for body in (None, "x", {}, {"events": "x"}, [1, None], {"events": [{}]}):
            self.assertEqual(absences.normalizza(body), [])

    def test_only_booleans_are_a_confirmed_state(self):
        for valore, atteso in (
            (True, True), (False, False), (None, None), ("false", None), ("true", None),
            (0, None), (1, None), ("", None), ("N", None), ([], None), ({}, None),
        ):
            with self.subTest(valore=valore):
                evento = _evento("ABA0", "2026-10-01", isJustified=valore)
                self.assertIs(absences.normalizza([evento])[0]["giustificata"], atteso)

    def test_missing_state_is_not_confirmed(self):
        evento = {"evtCode": "ABA0", "evtDate": "2026-10-01"}
        self.assertIsNone(absences.normalizza([evento])[0]["giustificata"])

    def test_accepted_dates(self):
        for valore in ("2026-10-01", "20261001", "2026-10-01T08:00:00+02:00", "2026-10-01 08:00"):
            with self.subTest(valore=valore):
                voci = absences.normalizza([_evento("ABA0", valore)])
                self.assertEqual(voci[0]["data"], "2026-10-01")

    def test_malformed_dates_are_dropped(self):
        for valore in (None, "", "garbage", "2026-13-01", "2026-02-30", "20261301",
                       "01/10/2026", "2026-10-01xyz", 20261001, {}):
            with self.subTest(valore=valore):
                body = {"events": [_evento("ABA0", valore)]}
                self.assertEqual(absences.normalizza(body), [])
                self.assertFalse(absences.valido(body))

    def test_mixed_list_keeps_the_valid_rows(self):
        body = {"events": [None, {}, _evento("ABA0", "bad"), _evento("ABR0", "2026-10-02")]}
        self.assertTrue(absences.valido(body))
        self.assertEqual([v["tipo"] for v in absences.normalizza(body)], ["ritardo"])

    def test_valid_shapes(self):
        for body in ([], {"events": []}, {"absences": []}, [_evento("ABA0", "2026-10-01")]):
            self.assertTrue(absences.valido(body), body)
        for body in (None, "x", {}, {"events": "x"}, {"other": []}, 5,
                     [None], {"events": [None]}, {"events": [{}]}, {"absences": [1]}):
            self.assertFalse(absences.valido(body), body)

    def test_empty_list(self):
        self.assertEqual(absences.normalizza({"events": []}), [])


class SortTests(unittest.TestCase):
    def test_newest_first_then_highest_hour(self):
        voci = [
            {"data": "2026-10-01", "ora": 1},
            {"data": "2026-10-05", "ora": ""},
            {"data": "2026-10-01", "ora": 3},
        ]
        ordinate = absences.ordina(voci)
        self.assertEqual(
            [(v["data"], v["ora"]) for v in ordinate],
            [("2026-10-05", ""), ("2026-10-01", 3), ("2026-10-01", 1)],
        )

    def test_minutes_change_the_order_in_both_input_orders(self):
        voci = [{"data": "2026-10-01", "ora": o} for o in ("11:05", "11:45")]
        for ingresso in (voci, voci[::-1]):
            self.assertEqual([v["ora"] for v in absences.ordina(ingresso)], ["11:45", "11:05"])

    def test_periods_times_and_unknown_values(self):
        # tests/assenze.test.mjs uses the same values and the same result
        ore = ["", 2, "11:05", "x", 10, "11:45", "2a", "9:30"]
        voci = [{"data": "2026-10-01", "ora": o} for o in ore]
        self.assertEqual(
            [v["ora"] for v in absences.ordina(voci)],
            ["11:45", "11:05", 10, "9:30", 2, "", "x", "2a"],
        )

    def test_equal_keys_keep_the_input_order(self):
        voci = [
            {"data": "2026-10-01", "ora": "11:05", "id": 1},
            {"data": "2026-10-01", "ora": "11:05:00", "id": 2},
            {"data": "2026-10-01", "ora": 3, "id": 3},
            {"data": "2026-10-01", "ora": "3", "id": 4},
        ]
        self.assertEqual([v["id"] for v in absences.ordina(voci)], [1, 2, 3, 4])


class WiringTests(unittest.TestCase):
    def test_permission_key_and_kept_section(self):
        self.assertIn('"absences"', _INIT.read_text(encoding="utf-8"))
        coord = (_FILE.parent / "coordinator.py").read_text(encoding="utf-8")
        self.assertIn('"assenze"', coord)


if __name__ == "__main__":
    unittest.main()
