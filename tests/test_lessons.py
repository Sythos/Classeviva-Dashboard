# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the lessons helpers with made-up data. Run: python -m unittest discover -s tests
import importlib.util
import pathlib
import unittest
from datetime import date

_FILE = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components" / "cvv_dashboard" / "lessons.py"
)
_SPEC = importlib.util.spec_from_file_location("cvv_lessons", _FILE)
lessons = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(lessons)


class NormalizeTests(unittest.TestCase):
    def test_fields_are_mapped(self):
        body = {"lessons": [{
            "evtDate": "2026-10-30", "evtHPos": 2, "evtDuration": 1,
            "subjectDesc": "ITALIANO", "lessonType": "Lezione",
            "authorName": "ROSSI MARIA", "lessonArg": "  Accoglienza   e gioco libero ",
        }]}
        voce = lessons.normalizza(body)[0]
        self.assertEqual(voce["data"], "2026-10-30")
        self.assertEqual(voce["ora"], 2)
        self.assertEqual(voce["materia"], "ITALIANO")
        self.assertEqual(voce["docente"], "ROSSI MARIA")
        self.assertEqual(voce["argomento"], "Accoglienza e gioco libero")

    def test_compact_date_and_missing_fields(self):
        voce = lessons.normalizza([{"evtDate": "20261030"}])[0]
        self.assertEqual(voce["data"], "2026-10-30")
        self.assertEqual(voce["argomento"], "")

    def test_bad_shapes_give_empty_list(self):
        for body in (None, "x", {}, {"lessons": "x"}, [1, "a"]):
            self.assertEqual(lessons.normalizza(body), [])

    def test_only_real_iso_or_compact_dates_are_kept(self):
        for data in ("2028-02-29", "20280229"):
            self.assertEqual(lessons.normalizza([{"evtDate": data}])[0]["data"], "2028-02-29")
        for data in (
            None, "", "2026-02-31", "20260231", "2027-02-29", "2026-13-01", "202610-30",
            "2026-1030", "2026-10-30x", "2026-10-30T08:00:00", "2026-W05-1", "30/10/2026",
        ):
            self.assertEqual(lessons.normalizza([{"evtDate": data}]), [], data)
        self.assertEqual(lessons.normalizza([{}]), [])

    def test_mixed_list_keeps_the_usable_rows(self):
        body = {"lessons": [
            {"evtDate": "2026-02-31"}, {"evtDate": "2026-10-30"}, {}, "a",
            {"evtDate": "2026-10-29", "lessonArg": {}}, {"evtDate": "20261028"},
        ]}
        self.assertTrue(lessons.valido(body))
        self.assertEqual(
            [v["data"] for v in lessons.normalizza(body)], ["2026-10-30", "2026-10-28"]
        )


class ValidationTests(unittest.TestCase):
    def test_supported_shapes_and_empty_lists_are_valid(self):
        riga = {"evtDate": "2026-10-30", "evtHPos": 2, "evtDuration": "1", "lessonArg": None}
        for body in ([], {"lessons": []}, [riga], {"lessons": [riga, {}]}):
            self.assertTrue(lessons.valido(body), body)

    def test_error_objects_and_wrong_types_are_not_valid(self):
        for body in (
            None, "x", 1, {}, {"error": "x"}, {"lessons": None}, {"lessons": "x"},
            {"lessons": {}}, [1], {"lessons": [{}, "a"]}, [{"evtDate": 20261030}],
            [{"evtDate": "2026-10-30", "lessonArg": {}}],
            [{"evtDate": "2026-10-30", "evtHPos": []}],
            [{"evtDate": "2026-10-30", "evtDuration": {}}],
            [{}], [{"evtDate": None}], {"lessons": [{"evtDate": "2026-02-31"}, {}]},
        ):
            self.assertFalse(lessons.valido(body), body)


class OrderTests(unittest.TestCase):
    def test_newest_first(self):
        voci = [
            {"data": "2026-10-29", "ora": 5},
            {"data": "2026-10-30", "ora": 1},
            {"data": "2026-10-30", "ora": 3},
        ]
        ordinate = lessons.ordina(voci)
        self.assertEqual(
            [(v["data"], v["ora"]) for v in ordinate],
            [("2026-10-30", 3), ("2026-10-30", 1), ("2026-10-29", 5)],
        )

    def test_minutes_change_the_order_in_both_input_orders(self):
        voci = [{"data": "2026-10-30", "ora": o} for o in ("11:05", "11:45")]
        for ingresso in (voci, voci[::-1]):
            self.assertEqual([v["ora"] for v in lessons.ordina(ingresso)], ["11:45", "11:05"])

    def test_numeric_periods_are_sorted_as_numbers(self):
        voci = [{"data": "2026-10-30", "ora": o} for o in (2, 10)]
        for ingresso in (voci, voci[::-1]):
            self.assertEqual([v["ora"] for v in lessons.ordina(ingresso)], [10, 2])

    def test_equal_keys_keep_the_input_order(self):
        voci = [{"data": "2026-10-30", "ora": 3, "materia": m} for m in ("A", "B")]
        for ingresso in (voci, voci[::-1]):
            self.assertEqual(lessons.ordina(ingresso), ingresso)

    def test_range_is_last_week(self):
        inizio, fine = lessons.intervallo(date(2026, 10, 30))
        self.assertEqual(inizio, date(2026, 10, 24))
        self.assertEqual(fine, date(2026, 10, 30))


if __name__ == "__main__":
    unittest.main()
