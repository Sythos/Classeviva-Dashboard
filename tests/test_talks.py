# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the talks helpers with made-up data. Run: python -m unittest discover -s tests
import importlib.util
import pathlib
import unittest
from datetime import date, timedelta

_FILE = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components" / "cvv_dashboard" / "talks.py"
)
_SPEC = importlib.util.spec_from_file_location("cvv_talks", _FILE)
talks = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(talks)

OGGI = date(2026, 10, 21)


def _voce(giorni, ora="09:00", docente="Docente A", stato="disponibile"):
    return {
        "data": (OGGI + timedelta(days=giorni)).isoformat(),
        "ora_inizio": ora, "docente": docente, "stato": stato,
    }


class RangeTests(unittest.TestCase):
    def test_range_is_28_days(self):
        primo, ultimo = talks.intervallo(OGGI)
        self.assertEqual(primo, OGGI)
        self.assertEqual((ultimo - primo).days, 27)

    def test_filter_edges(self):
        voci = [_voce(-1), _voce(0), _voce(27), _voce(28)]
        giorni = [v["data"] for v in talks.filtra_ordina(voci, OGGI)]
        self.assertEqual(giorni, [_voce(0)["data"], _voce(27)["data"]])

    def test_range_moves_after_midnight(self):
        voci = [_voce(0), _voce(28)]
        domani = OGGI + timedelta(days=1)
        giorni = [v["data"] for v in talks.filtra_ordina(voci, domani)]
        self.assertEqual(giorni, [_voce(28)["data"]])

    def test_request_date_format(self):
        self.assertEqual(talks.formato_richiesta(OGGI), "20261021")

    def test_sort_by_date_then_time(self):
        voci = [_voce(2, "10:00"), _voce(1, "11:00"), _voce(1, "09:00")]
        ordinate = talks.filtra_ordina(voci, OGGI)
        self.assertEqual(
            [(v["data"], v["ora_inizio"]) for v in ordinate],
            [(_voce(1)["data"], "09:00"), (_voce(1)["data"], "11:00"), (_voce(2)["data"], "10:00")],
        )

    def test_empty_list(self):
        self.assertEqual(talks.filtra_ordina([], OGGI), [])
        self.assertEqual(talks.unisci(None, None), [])


class MergeTests(unittest.TestCase):
    SLOT = {"frames": [
        {"id": 1, "teacherName": "Docente A", "date": "2026-10-22", "startTime": "09:00"},
        {"id": 2, "teacherName": "Docente B", "date": "2026-10-23", "startTime": "10:00"},
    ]}

    def test_valid_booked_row_has_safe_details(self):
        prenotati = {"talks": [
            {"id": 1, "teacherName": "Docente A", "date": "2026-10-22", "startTime": "09:00",
             "endTime": "09:10", "room": "Aula 3", "url": "https://example.org/m"},
        ]}
        voci = talks.unisci(self.SLOT, prenotati)
        self.assertEqual(len(voci), 3)
        self.assertEqual([v["stato"] for v in voci], ["disponibile", "disponibile", "prenotato"])
        booked = voci[2]
        self.assertEqual(booked["data"], "2026-10-22")
        self.assertEqual(booked["docente"], "Docente A")
        self.assertEqual(booked["dati"], "")

    def test_unknown_booked_row_stays_booked(self):
        voci = talks.unisci(self.SLOT, [{"talkDate": "2026-10-24", "altro": 1}])
        self.assertEqual(len(voci), 3)
        self.assertEqual(voci[2]["stato"], "prenotato")

    def test_mixed_booked_rows_all_count(self):
        prenotati = [{"date": "2026-10-22"}, {"talkDate": "x"}, "testo", None, {}]
        voci = talks.unisci(self.SLOT, prenotati)
        self.assertEqual([v["stato"] for v in voci].count("prenotato"), 5)
        self.assertEqual([v["stato"] for v in voci].count("disponibile"), 2)

    def test_empty_booked_response_means_no_booked_rows(self):
        for vuoto in (None, [], {}, {"talks": []}):
            voci = talks.unisci(self.SLOT, vuoto)
            self.assertEqual([v["stato"] for v in voci], ["disponibile", "disponibile"])

    def test_malformed_slot_row_is_not_a_booked_flag(self):
        with self.assertRaises(talks.RispostaNonRiconosciuta):
            talks.unisci({"frames": [{"teacherName": "X"}]}, [{"a": 1}])

    def test_booked_rows_without_date_are_kept_and_last(self):
        voci = talks.unisci(self.SLOT, [{"x": 1}])
        ordinate = talks.filtra_ordina(voci, date(2026, 10, 21))
        self.assertEqual(len(ordinate), 3)
        self.assertEqual(ordinate[-1]["stato"], "prenotato")

    def test_describe_has_no_values(self):
        testo = talks.descrivi([{"talkDate": "2026-10-24", "nome": "Segreto"}, {"id": 3}])
        self.assertIn("righe=2", testo)
        self.assertIn("talkDate:str", testo)
        self.assertIn("id:int", testo)
        self.assertNotIn("2026", testo)
        self.assertNotIn("Segreto", testo)

    def test_missing_fields_stay_empty(self):
        voci = talks.unisci({"frames": [{"date": "2026-10-22"}]}, None)
        self.assertEqual(voci[0]["docente"], "")
        self.assertEqual(voci[0]["link"], "")

    def test_entry_without_date_raises(self):
        with self.assertRaises(talks.RispostaNonRiconosciuta):
            talks.unisci({"frames": [{"teacherName": "X"}]}, None)

    def test_unknown_body_raises(self):
        with self.assertRaises(talks.RispostaNonRiconosciuta):
            talks.unisci({"Qualcosa": "altro"}, None)

    def test_empty_valid_body_is_empty(self):
        self.assertEqual(talks.unisci({"Teacher": [], "Talks": []}, []), [])


class NestedTests(unittest.TestCase):
    CORPO = {
        "Teacher": [
            {
                "TeacherName": "Docente A",
                "Subjects": ["Materia X", {"SubjectDesc": "Materia Y"}],
                "Frames": [
                    {
                        "FrameDate": "2026-10-22", "FrameTimeFrom": "09:00", "FrameTimeTo": "09:30",
                        "FramePlace": "Aula 2",
                        "FreeSlotTimeRange": ["09:00 - 09:10", "09:10 - 09:20", "09:20 - 09:30"],
                    },
                ],
            },
            {
                "TeacherName": "Docente B",
                "Subjects": [],
                "Frames": [{"FrameDate": "2026-10-23", "FrameTimeFrom": "15:00", "FrameTimeTo": "15:10"}],
            },
        ],
        "Talks": [],
    }

    def test_free_slots_without_bookings(self):
        voci = talks.unisci(self.CORPO, [])
        self.assertEqual(len(voci), 4)
        self.assertTrue(all(v["stato"] == "disponibile" for v in voci))
        self.assertEqual([v["ora_inizio"] for v in voci], ["09:00", "09:10", "09:20", "15:00"])
        self.assertEqual(voci[0]["ora_fine"], "09:10")
        self.assertEqual(voci[0]["docente"], "Docente A")
        self.assertEqual(voci[0]["materia"], "Materia X, Materia Y")
        self.assertEqual(voci[0]["aula"], "Aula 2")
        self.assertEqual(voci[3]["materia"], "")

    def test_booked_rows_do_not_change_the_slots(self):
        voci = talks.unisci(self.CORPO, [{"teacherName": "Docente A", "date": "2026-10-22"}])
        self.assertEqual(len(voci), 5)
        self.assertEqual([v["stato"] for v in voci][:4], ["disponibile"] * 4)
        self.assertEqual(voci[4]["stato"], "prenotato")

    def test_nested_items_sort_by_date_and_time(self):
        voci = talks.filtra_ordina(talks.unisci(self.CORPO, None), date(2026, 10, 21))
        self.assertEqual([v["data"] for v in voci][-1], "2026-10-23")
        self.assertEqual(voci[0]["ora_inizio"], "09:00")

    def test_teacher_without_known_fields_raises(self):
        with self.assertRaises(talks.RispostaNonRiconosciuta):
            talks.unisci({"Teacher": [{"TeacherName": "X", "Frames": [{"Altro": 1}]}]}, None)


def _prenotato(giorni=1, **extra):
    riga = {
        "talkDate": (OGGI + timedelta(days=giorni)).isoformat(), "startHour": "09:00",
        "endHour": "09:10", "teacherId": 11, "teacherName": "Docente A", "place": "Aula 4",
        "flagByDist": False, "talkId": 100 + giorni, "live_link": None,
    }
    riga.update(extra)
    return riga


# nested shape of teachersframes2 is not confirmed: made-up rows with the reported field names
SLOT_ID = {"teachers": [
    {"teacherId": 11, "teacherName": "Docente A", "subjects": ["Materia X", {"subjectDesc": "Materia Y"}],
     "frames": []},
    {"teacherId": 11, "teacherName": "Docente A", "subjects": ["Materia X", "Materia Z"], "frames": []},
    {"teacherId": 12, "teacherName": "Docente B", "subjects": [], "frames": []},
]}

PRIVATI = {
    "cellNumber": "SEGRETO-1", "emailAddr": "SEGRETO-2", "otherContact": "SEGRETO-3",
    "bookedBy": "SEGRETO-4", "live_pw": "SEGRETO-5", "message": "SEGRETO-6",
    "myMsg": "SEGRETO-7", "teacherMsg": "SEGRETO-8",
}


class ModeTests(unittest.TestCase):
    def test_boolean_flag(self):
        self.assertEqual(talks._modo({"flagByDist": True}), "distanza")
        self.assertEqual(talks._modo({"flagByDist": False}), "presenza")

    def test_missing_null_and_unknown_are_unknown(self):
        for voce in ({}, {"flagByDist": None}, {"flagByDist": "boh"}, {"mode": 7},
                     {"mode": "false"}, {"flagByDist": 1}, {"flagByDist": 0}):
            self.assertEqual(talks._modo(voce), "", voce)

    def test_flag_as_text_is_a_boolean_without_truth_conversion(self):
        for testo in ("true", " TRUE ", "True"):
            self.assertEqual(talks._modo({"flagByDist": testo}), "distanza", testo)
        for testo in ("false", " False ", "FALSE"):
            self.assertEqual(talks._modo({"flagByDist": testo}), "presenza", testo)
        self.assertEqual(talks._modo({"flagByDist": "false", "type": "distanza"}), "presenza")

    def test_text_whitespace_and_case(self):
        for testo in ("distanza", " A Distanza ", "REMOTE", "Remoto", "distance"):
            self.assertEqual(talks._modo({"mode": testo}), "distanza", testo)
        for testo in ("presenza", " In  Presenza ", "PRESENCE", "Local"):
            self.assertEqual(talks._modo({"mode": testo}), "presenza", testo)

    def test_flag_wins_over_generic_fields(self):
        self.assertEqual(talks._modo({"type": "presenza", "flagByDist": True}), "distanza")
        self.assertEqual(talks._modo({"mode": "distanza", "flagByDist": False}), "presenza")

    def test_unrelated_type_does_not_set_mode(self):
        self.assertEqual(talks._modo({"type": "colloquio", "flagByDist": True}), "distanza")
        self.assertEqual(talks._modo({"type": "colloquio"}), "")

    def test_booked_rows_keep_own_mode(self):
        corpo = {"talks": [_prenotato(1, flagByDist=True), _prenotato(2, flagByDist=False),
                           _prenotato(3, flagByDist=None)]}
        voci = talks.prenotati(corpo, SLOT_ID)
        self.assertEqual([v["modalita"] for v in voci], ["distanza", "presenza", ""])

    def test_slot_mode_does_not_change_booked_mode(self):
        slot = {"teachers": [{"teacherId": 11, "teacherName": "Docente A", "flagByDist": True,
                              "frames": []}]}
        voci = talks.prenotati({"talks": [_prenotato(1, flagByDist=False)]}, slot)
        self.assertEqual(voci[0]["modalita"], "presenza")

    def test_debug_report_shows_mode_field_type_without_value(self):
        for valore, tipo in ((True, "bool"), ("SEGRETO-MODO", "str"), (1, "int")):
            testo = talks.descrivi({"talks": [_prenotato(1, flagByDist=valore)]})
            self.assertIn(f"flagByDist:{tipo}", testo)
            self.assertNotIn("SEGRETO-MODO", testo)

    def test_available_slot_uses_same_rules(self):
        voce = {"date": "2026-10-22", "type": "presenza", "flagByDist": True}
        self.assertEqual(talks.normalizza(voce)["modalita"], "distanza")


class BookedDetailsTests(unittest.TestCase):
    def test_confirmed_structure_with_many_rows(self):
        corpo = {"talks": [_prenotato(1), _prenotato(2, flagByDist=True), _prenotato(3)]}
        voci = talks.prenotati(corpo, SLOT_ID)
        self.assertEqual(len(voci), 3)
        primo = voci[0]
        self.assertEqual(primo["id"], "101")
        self.assertEqual(primo["data"], (OGGI + timedelta(days=1)).isoformat())
        self.assertEqual((primo["ora_inizio"], primo["ora_fine"]), ("09:00", "09:10"))
        self.assertEqual(primo["aula"], "Aula 4")
        self.assertEqual(primo["modalita"], "presenza")
        self.assertEqual(voci[1]["modalita"], "distanza")
        self.assertEqual(primo["dati"], "")

    def test_date_formats(self):
        casi = {
            "2026-10-22": "2026-10-22", "20261022": "2026-10-22", "2026-10-22T10:30:00": "2026-10-22",
            "22/10/2026": "2026-10-22", "22-10-2026": "2026-10-22",
            "31/02/2026": "", "domani": "", "": "", None: "", 5: "",
        }
        for testo, atteso in casi.items():
            riga = talks.prenotati([_prenotato(talkDate=testo)])[0]
            self.assertEqual(riga["data"], atteso, testo)
            self.assertEqual(riga["stato"], "prenotato")
            self.assertEqual(riga["dati"], "" if atteso else "parziali")

    def test_time_in_date_and_unknown_time(self):
        riga = talks.prenotati([_prenotato(talkDate="2026-10-22T10:30:00", startHour=None)])[0]
        self.assertEqual(riga["ora_inizio"], "10:30")
        riga = talks.prenotati([_prenotato(startHour="mattina", endHour="boh")])[0]
        self.assertEqual((riga["ora_inizio"], riga["ora_fine"]), ("", ""))
        self.assertNotEqual(riga["data"], "")

    def test_malformed_row_does_not_hide_valid_rows(self):
        corpo = {"talks": [_prenotato(1), "testo", None, 7, {"talkDate": "x"}, _prenotato(2)]}
        voci = talks.prenotati(corpo, SLOT_ID)
        self.assertEqual(len(voci), 6)
        self.assertEqual([v["dati"] for v in voci], ["", "parziali", "parziali", "parziali", "parziali", ""])
        ordinate = talks.filtra_ordina(voci, OGGI)
        self.assertEqual(len(ordinate), 6)
        self.assertEqual([v["data"] for v in ordinate][:2], [_voce(1)["data"], _voce(2)["data"]])
        self.assertEqual(talks.conta_prenotati(ordinate), 2)

    def test_subject_by_teacher_id(self):
        voci = talks.prenotati([_prenotato(1), _prenotato(2, teacherId=12), _prenotato(3, teacherId=99),
                                _prenotato(4, teacherId=None)], SLOT_ID)
        # duplicate subjects are joined once, in the order found
        self.assertEqual(voci[0]["materia"], "Materia X, Materia Y, Materia Z")
        self.assertEqual(voci[1]["materia"], "")
        self.assertEqual(voci[2]["materia"], "")
        self.assertEqual(voci[3]["materia"], "")

    def test_subject_join_without_usable_slots(self):
        for slot in (None, [], {"Altro": 1}, "testo"):
            self.assertEqual(talks.prenotati([_prenotato(1)], slot)[0]["materia"], "")

    def test_unisci_joins_subject_from_slots(self):
        slot = {"teachers": [{"teacherId": 11, "subjects": ["Materia X"], "frames": [
            {"date": "2026-10-22", "startTime": "09:00"}]}]}
        voci = talks.unisci(slot, {"talks": [_prenotato(1)]})
        self.assertEqual(voci[-1]["materia"], "Materia X")

    def test_unknown_date_keeps_other_known_fields(self):
        riga = talks.prenotati([_prenotato(talkDate="domani")], SLOT_ID)[0]
        self.assertEqual(riga["data"], "")
        self.assertEqual(riga["docente"], "Docente A")
        self.assertEqual(riga["materia"], "Materia X, Materia Y, Materia Z")
        self.assertEqual((riga["ora_inizio"], riga["ora_fine"]), ("09:00", "09:10"))
        self.assertEqual(riga["dati"], "parziali")
        self.assertEqual(riga["stato"], "prenotato")

    def test_missing_time_or_teacher_is_partial(self):
        for extra in ({"startHour": "mattina"}, {"teacherName": None}):
            riga = talks.prenotati([_prenotato(**extra)], SLOT_ID)[0]
            self.assertEqual(riga["dati"], "parziali")
            self.assertNotEqual(riga["data"], "")

    def test_booked_time_is_not_a_free_slot_time(self):
        slot = {"teachers": [{"teacherId": 11, "subjects": ["Materia X"], "frames": [
            {"date": (OGGI + timedelta(days=1)).isoformat(), "startTime": "15:00"}]}]}
        voci = talks.unisci(slot, {"talks": [_prenotato(1, startHour="09:00", endHour="09:10")]})
        prenotato = [v for v in voci if v["stato"] == "prenotato"][0]
        self.assertEqual((prenotato["ora_inizio"], prenotato["ora_fine"]), ("09:00", "09:10"))

    def test_booked_time_is_the_slot_time_not_the_frame_time(self):
        frame = {"frameTimeFrom": "08:55", "frameTimeTo": "09:45", "frameTimeRange": "08:55 - 09:45"}
        casi = (
            ({"startHour": "09:35", "endHour": "09:45"}, ("09:35", "09:45")),
            ({"startHour": "08:55", "endHour": "09:05"}, ("08:55", "09:05")),
            ({"startHour": "09:15", "endHour": "09:25"}, ("09:15", "09:25")),
        )
        for orari, atteso in casi:
            riga = talks.prenotati([_prenotato(1, **orari, **frame)], SLOT_ID)[0]
            self.assertEqual((riga["ora_inizio"], riga["ora_fine"]), atteso)

    def test_booked_row_without_slot_time_does_not_use_the_frame_time(self):
        for extra in ({"startHour": None, "endHour": None}, {"startHour": "mattina", "endHour": "x"}):
            riga = talks.prenotati([_prenotato(
                1, frameTimeFrom="08:55", frameTimeTo="09:45", **extra)], SLOT_ID)[0]
            self.assertEqual((riga["ora_inizio"], riga["ora_fine"]), ("", ""))
            self.assertEqual(riga["dati"], "parziali")
            self.assertEqual(riga["stato"], "prenotato")

    def _frame(self, **extra):
        frame = {"frameDate": (OGGI + timedelta(days=1)).isoformat(), "frameTimeFrom": "08:55",
                 "frameTimeTo": "09:45", "overallSlots": 5}
        frame.update(extra)
        return {"teachers": [{"teacherId": 11, "teacherName": "Docente A", "subjects": [],
                              "frames": [frame]}]}

    def test_free_slot_objects_with_pos_and_time(self):
        libere = [{"pos": 4, "time": "09:15 - 09:25"}, {"pos": 3, "time": "09:05 - 09:15"},
                  {"pos": 2, "time": "08:55 - 09:05"}]
        voci = talks.unisci(self._frame(freeSlotTimeRange=libere, busySlotMask=17), [])
        self.assertEqual([(v["ora_inizio"], v["ora_fine"]) for v in voci],
                         [("09:15", "09:25"), ("09:05", "09:15"), ("08:55", "09:05")])
        self.assertTrue(all(v["stato"] == "disponibile" for v in voci))

    def test_empty_free_list_gives_no_row(self):
        voci = talks.unisci(self._frame(freeSlotTimeRange=[], busySlotMask=31), [])
        self.assertEqual(voci, [])

    def test_missing_free_list_keeps_the_frame_row(self):
        voci = talks.unisci(self._frame(), [])
        self.assertEqual([(v["ora_inizio"], v["ora_fine"]) for v in voci], [("08:55", "09:45")])

    def test_free_slot_with_unknown_time_format_gives_no_row(self):
        voci = talks.unisci(self._frame(freeSlotTimeRange=[{"pos": 1, "time": "mattina"}]), [])
        self.assertEqual(voci, [])

    def test_free_slot_objects_with_start_and_end_keys(self):
        libere = [{"startTime": "09:00", "endTime": "09:10"}]
        voci = talks.unisci(self._frame(freeSlotTimeRange=libere), [])
        self.assertEqual([(v["ora_inizio"], v["ora_fine"]) for v in voci], [("09:00", "09:10")])

    def test_full_flow_free_rows_and_booked_row(self):
        libere = [{"pos": n, "time": t} for n, t in (
            (1, "08:55 - 09:05"), (2, "09:05 - 09:15"), (3, "09:15 - 09:25"), (4, "09:25 - 09:35"))]
        corpo = self._frame(freeSlotTimeRange=libere, busySlotMask=16)
        prenotato = _prenotato(1, startHour="09:35", endHour="09:45", frameTimeFrom="08:55",
                               frameTimeTo="09:45", frameTimeRange="08:55 - 09:45")
        voci = talks.filtra_ordina(talks.unisci(corpo, {"talks": [prenotato]}), OGGI)
        self.assertEqual([(v["ora_inizio"], v["ora_fine"], v["stato"]) for v in voci], [
            ("08:55", "09:05", "disponibile"), ("09:05", "09:15", "disponibile"),
            ("09:15", "09:25", "disponibile"), ("09:25", "09:35", "disponibile"),
            ("09:35", "09:45", "prenotato")])

    def test_sensor_limit_never_cuts_a_booked_row(self):
        sensore = (_BASE / "sensor.py").read_text(encoding="utf-8")
        classe = sensore[sensore.index("class TalksSensor"):sensore.index("class AbsencesSensor")]
        self.assertNotIn("voci[:limit]", classe)
        self.assertIn("liberi_ammessi", classe)

    def test_card_row_layout(self):
        scheda = (_BASE / "www" / "cvv-dashboard-card.js").read_text(encoding="utf-8")
        inizio = scheda.index("_vistaColloqui(ent) {")
        vista = scheda[inizio:scheda.index("_vistaAgenda(ent, soloCompiti", inizio)]
        # same column order as an available row, subject in the main row, no status-only row
        self.assertIn("[c.docente, c.materia]", vista)
        self.assertNotIn("<div class=\"riga-colloquio\">", vista)
        self.assertIn(".riga-colloquio .stato-colloquio { margin-left: auto;", scheda)
        self.assertIn(".colloquio.prenotato .stato-colloquio { color: var(--success-color", scheda)
        self.assertIn("font-weight: 700", scheda[scheda.index(".colloquio.prenotato .stato-colloquio"):][:140])

    def test_range_and_order(self):
        corpo = [_prenotato(28), _prenotato(-1), _prenotato(27), _prenotato(0, startHour="11:00", talkId=201),
                 _prenotato(0, startHour="08:30", talkId=202), _prenotato(2)]
        voci = talks.filtra_ordina(talks.prenotati(corpo), OGGI)
        self.assertEqual(
            [(v["data"], v["ora_inizio"]) for v in voci],
            [(_voce(0)["data"], "08:30"), (_voce(0)["data"], "11:00"),
             (_voce(2)["data"], "09:00"), (_voce(27)["data"], "09:00")],
        )
        self.assertEqual(talks.conta_prenotati(voci), 4)

    def test_undated_rows_are_not_counted(self):
        voci = talks.prenotati([_prenotato(1), "x"])
        self.assertEqual(talks.conta_prenotati(talks.filtra_ordina(voci, OGGI)), 1)

    def test_meeting_link_validation(self):
        valido = "https://example.org/meet/abc"
        casi = {
            valido: valido, "http://example.org/m": "http://example.org/m",
            "javascript:alert(1)": "", "ftp://example.org/m": "", "https://": "",
            "example.org/m": "", "https://exa mple.org": "", "": "", None: "", 5: "",
            "https://[bad": "",
        }
        for testo, atteso in casi.items():
            self.assertEqual(talks.link_valido(testo), atteso, testo)
        riga = talks.prenotati([_prenotato(1, live_link=valido)])[0]
        self.assertEqual(riga["link"], valido)
        self.assertTrue(riga["ha_link"])
        for assente in (None, "", "javascript:x"):
            riga = talks.prenotati([_prenotato(1, live_link=assente)])[0]
            self.assertEqual(riga["link"], "")
            self.assertFalse(riga["ha_link"])

    def test_link_lookup_by_id(self):
        voci = talks.prenotati([_prenotato(1, live_link="https://example.org/a"), _prenotato(2)])
        self.assertEqual(talks.link_prenotato(voci, 101), "https://example.org/a")
        self.assertEqual(talks.link_prenotato(voci, "101"), "https://example.org/a")
        self.assertEqual(talks.link_prenotato(voci, 102), "")
        self.assertEqual(talks.link_prenotato(voci, 999), "")
        self.assertEqual(talks.link_prenotato(voci, ""), "")
        self.assertEqual(talks.link_prenotato(None, 101), "")

    def test_messages_are_read_with_the_sender(self):
        voci = talks.prenotati([_prenotato(1, teacherMsg=" Testo A ", myMsg="Testo B")])
        self.assertEqual(voci[0]["messaggi"], [
            {"da": "docente", "testo": "Testo A"}, {"da": "genitore", "testo": "Testo B"},
        ])
        self.assertTrue(voci[0]["ha_messaggi"])
        # the generic field `message` is never read
        riga = talks.prenotati([_prenotato(1, message="Testo C")])[0]
        self.assertEqual(riga["messaggi"], [])
        self.assertFalse(riga["ha_messaggi"])

    def test_missing_or_malformed_messages_are_skipped(self):
        for assente in (None, "", "   ", 5, True, ["x"], {"a": 1}):
            riga = talks.prenotati([_prenotato(1, teacherMsg=assente, myMsg=assente)])[0]
            self.assertEqual(riga["messaggi"], [], repr(assente))
            self.assertFalse(riga["ha_messaggi"])
        self.assertEqual(talks.prenotati([_prenotato(1)])[0]["messaggi"], [])

    def test_message_lookup_by_id_is_exact(self):
        voci = talks.prenotati([_prenotato(1, teacherMsg="Testo A"), _prenotato(2)])
        self.assertEqual(talks.messaggi_prenotato(voci, 101), [{"da": "docente", "testo": "Testo A"}])
        self.assertEqual(talks.messaggi_prenotato(voci, "101"), [{"da": "docente", "testo": "Testo A"}])
        for altro in (102, 999, "", None):
            self.assertEqual(talks.messaggi_prenotato(voci, altro), [])
        self.assertEqual(talks.messaggi_prenotato(None, 101), [])
        # a free slot never has messages
        libero = [{"stato": "disponibile", "id": "101", "messaggi": [{"da": "docente", "testo": "x"}]}]
        self.assertEqual(talks.messaggi_prenotato(libero, 101), [])

    def test_private_fields_never_reach_the_rows(self):
        voci = talks.prenotati([_prenotato(1, **PRIVATI)], SLOT_ID)
        self.assertEqual(set(voci[0]), {
            "id", "frame_id", "docente_id", "data", "ora_inizio", "ora_fine", "docente", "materia",
            "stato", "modalita", "aula", "link", "ha_link", "messaggi", "ha_messaggi", "dati",
        })
        # only the two message fields of a booked talk are read
        self.assertEqual(
            [m["testo"] for m in voci[0]["messaggi"]], ["SEGRETO-8", "SEGRETO-7"]
        )
        self.assertNotIn("SEGRETO-6", repr(voci))
        for n in (1, 2, 3, 4, 5):
            self.assertNotIn(f"SEGRETO-{n}", repr(voci))
        # the free slot rows must not read a message field either
        slot = {"frames": [{"date": "2026-10-22", "startTime": "09:00", **PRIVATI}]}
        self.assertNotIn("SEGRETO", repr(talks.unisci(slot, None)))
        # the log helper shows names and types only
        self.assertNotIn("SEGRETO", talks.descrivi([_prenotato(1, **PRIVATI)]))

    def test_empty_responses(self):
        for vuoto in (None, [], {}, {"talks": []}):
            self.assertEqual(talks.prenotati(vuoto, SLOT_ID), [])

    def test_unknown_top_level_raises(self):
        with self.assertRaises(talks.RispostaNonRiconosciuta):
            talks.prenotati({"altro": [1]})


_BASE = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"


def _slots(*orari):
    return [{"pos": n, "time": t} for n, t in enumerate(orari, start=1)]


# One line for each frame range: (start, end, slot count, slot strings). Made-up data.
# The slot strings follow the register: whole minutes, contiguous, not always filling the frame.
FRAME_TABLE = (
    ("07:55", "08:50", 5, ["07:55 - 08:06", "08:06 - 08:17", "08:17 - 08:28", "08:28 - 08:39", "08:39 - 08:50"]),
    ("08:50", "09:45", 5, ["08:50 - 09:01", "09:01 - 09:12", "09:12 - 09:23", "09:23 - 09:34", "09:34 - 09:45"]),
    ("08:55", "09:45", 5, ["08:55 - 09:05", "09:05 - 09:15", "09:15 - 09:25", "09:25 - 09:35", "09:35 - 09:45"]),
    ("08:55", "09:50", 4, ["08:55 - 09:09", "09:09 - 09:23", "09:23 - 09:36", "09:36 - 09:50"]),
    ("09:45", "10:40", 4, ["09:45 - 09:58", "09:58 - 10:11", "10:11 - 10:24", "10:24 - 10:37"]),
    ("09:45", "10:40", 5, ["09:45 - 09:56", "09:56 - 10:07", "10:07 - 10:18", "10:18 - 10:29", "10:29 - 10:40"]),
    ("09:50", "10:30", 4, ["09:50 - 10:00", "10:00 - 10:10", "10:10 - 10:20", "10:20 - 10:30"]),
    ("09:50", "10:40", 5, ["09:50 - 10:00", "10:00 - 10:10", "10:10 - 10:20", "10:20 - 10:30", "10:30 - 10:40"]),
    ("10:00", "10:55", 4, ["10:39 - 10:52"]),
    ("10:00", "10:55", 5, ["10:22 - 10:33", "10:33 - 10:44", "10:44 - 10:55"]),
    ("10:40", "11:35", 5, ["10:40 - 10:51", "10:51 - 11:02", "11:02 - 11:13", "11:13 - 11:24", "11:24 - 11:35"]),
    ("10:55", "11:50", 4, ["10:55 - 11:09", "11:09 - 11:23", "11:23 - 11:36", "11:36 - 11:50"]),
    ("10:55", "11:50", 5, ["10:55 - 11:06", "11:06 - 11:17", "11:17 - 11:28", "11:28 - 11:39", "11:39 - 11:50"]),
    ("11:35", "12:30", 5, ["11:35 - 11:46", "11:46 - 11:57", "11:57 - 12:08", "12:08 - 12:19", "12:19 - 12:30"]),
    ("12:00", "12:55", 4, ["12:26 - 12:39"]),
    ("12:00", "12:55", 5, ["12:00 - 12:11", "12:33 - 12:44", "12:44 - 12:55"]),
    ("12:55", "13:45", 5, ["12:55 - 13:05", "13:05 - 13:15", "13:15 - 13:25", "13:25 - 13:35", "13:35 - 13:45"]),
)


def _corpo_frame(inizio, fine, numero, orari, giorno=1, mask=0):
    frame = {
        "frameDate": (OGGI + timedelta(days=giorno)).isoformat(), "frameTimeFrom": inizio,
        "frameTimeTo": fine, "frameTimeRange": f"{inizio} - {fine}", "overallSlots": numero,
        "busySlotMask": mask, "freeSlotTimeRange": orari,
    }
    return {"teachers": [{"teacherId": 11, "teacherName": "Docente A", "subjects": ["Materia X"],
                          "frames": [frame]}]}


class FullDayTests(unittest.TestCase):
    """Frames of the whole school day, in the shapes that the register returns."""

    def test_every_frame_range_gives_one_row_for_each_free_slot(self):
        for inizio, fine, numero, stringhe in FRAME_TABLE:
            with self.subTest(frame=f"{inizio}-{fine}", slots=numero):
                corpo = _corpo_frame(inizio, fine, numero, _slots(*stringhe))
                voci = talks.unisci(corpo, [])
                atteso = [tuple(s.split(" - ")) for s in stringhe]
                self.assertEqual([(v["ora_inizio"], v["ora_fine"]) for v in voci], atteso)
                self.assertTrue(all(v["stato"] == "disponibile" for v in voci))

    def test_no_time_is_computed_or_rounded(self):
        for inizio, fine, numero, stringhe in FRAME_TABLE:
            with self.subTest(frame=f"{inizio}-{fine}", slots=numero):
                corpo = _corpo_frame(inizio, fine, numero, _slots(*stringhe))
                for v in talks.unisci(corpo, []):
                    self.assertIn(v["ora_inizio"], {s.split(" - ")[0] for s in stringhe})
                    self.assertIn(v["ora_fine"], {s.split(" - ")[1] for s in stringhe})
                    # the row has the start and the end of one and the same entry
                    self.assertIn(f"{v['ora_inizio']} - {v['ora_fine']}", stringhe)

    def test_four_slots_of_13_minutes_end_before_the_frame(self):
        stringhe = ["09:45 - 09:58", "09:58 - 10:11", "10:11 - 10:24", "10:24 - 10:37"]
        voci = talks.unisci(_corpo_frame("09:45", "10:40", 4, _slots(*stringhe)), [])
        self.assertEqual(voci[-1]["ora_fine"], "10:37")
        self.assertNotIn("10:40", [v["ora_fine"] for v in voci])
        self.assertEqual(len(voci), 4)

    def test_five_slots_of_11_minutes(self):
        stringhe = ["07:55 - 08:06", "08:06 - 08:17", "08:17 - 08:28", "08:28 - 08:39", "08:39 - 08:50"]
        voci = talks.unisci(_corpo_frame("07:55", "08:50", 5, _slots(*stringhe)), [])
        self.assertEqual([v["ora_fine"] for v in voci], ["08:06", "08:17", "08:28", "08:39", "08:50"])

    def test_five_slots_of_10_minutes(self):
        stringhe = ["08:55 - 09:05", "09:05 - 09:15", "09:15 - 09:25", "09:25 - 09:35", "09:35 - 09:45"]
        voci = talks.unisci(_corpo_frame("08:55", "09:45", 5, _slots(*stringhe)), [])
        self.assertEqual([v["ora_inizio"] for v in voci], ["08:55", "09:05", "09:15", "09:25", "09:35"])

    def test_four_slots_of_10_minutes(self):
        stringhe = ["09:50 - 10:00", "10:00 - 10:10", "10:10 - 10:20", "10:20 - 10:30"]
        voci = talks.unisci(_corpo_frame("09:50", "10:30", 4, _slots(*stringhe)), [])
        self.assertEqual([(v["ora_inizio"], v["ora_fine"]) for v in voci],
                         [("09:50", "10:00"), ("10:00", "10:10"), ("10:10", "10:20"), ("10:20", "10:30")])

    def test_booked_rows_show_the_slot_time_for_the_six_web_examples(self):
        casi = (
            ("08:55", "09:45", "09:35", "09:45"),
            ("09:45", "10:40", "10:07", "10:18"),
            ("07:55", "08:50", "08:28", "08:39"),
            ("08:50", "09:45", "08:50", "09:01"),
            ("09:45", "10:40", "10:29", "10:40"),
            ("10:40", "11:35", "10:40", "10:51"),
        )
        for f_inizio, f_fine, inizio, fine in casi:
            with self.subTest(slot=f"{inizio}-{fine}"):
                riga = talks.prenotati([_prenotato(
                    1, startHour=inizio, endHour=fine, frameTimeFrom=f_inizio, frameTimeTo=f_fine,
                    frameTimeRange=f"{f_inizio} - {f_fine}")], SLOT_ID)[0]
                self.assertEqual((riga["ora_inizio"], riga["ora_fine"]), (inizio, fine))
                self.assertEqual(riga["stato"], "prenotato")
                self.assertNotEqual((riga["ora_inizio"], riga["ora_fine"]), (f_inizio, f_fine))

    def test_booked_first_middle_and_last_slot_for_4_and_5_slots(self):
        casi = (
            ("09:45", "10:40", ["09:45 - 09:58", "09:58 - 10:11", "10:11 - 10:24", "10:24 - 10:37"]),
            ("07:55", "08:50", ["07:55 - 08:06", "08:06 - 08:17", "08:17 - 08:28",
                                "08:28 - 08:39", "08:39 - 08:50"]),
        )
        for f_inizio, f_fine, stringhe in casi:
            for indice in (0, len(stringhe) // 2, len(stringhe) - 1):
                inizio, fine = stringhe[indice].split(" - ")
                with self.subTest(frame=f_inizio, pos=indice + 1):
                    riga = talks.prenotati([_prenotato(
                        1, startHour=inizio, endHour=fine, frameTimeFrom=f_inizio,
                        frameTimeTo=f_fine, frameTimeRange=f"{f_inizio} - {f_fine}")], SLOT_ID)[0]
                    self.assertEqual((riga["ora_inizio"], riga["ora_fine"]), (inizio, fine))

    def test_rows_sort_from_the_first_to_the_last_hour(self):
        corpo = {"teachers": []}
        for i, (inizio, fine, numero, stringhe) in enumerate(reversed(FRAME_TABLE)):
            frame = _corpo_frame(inizio, fine, numero, _slots(*stringhe))["teachers"][0]
            corpo["teachers"].append(frame)
        voci = talks.filtra_ordina(talks.unisci(corpo, []), OGGI)
        chiavi = [(v["data"], v["ora_inizio"]) for v in voci]
        self.assertEqual(chiavi, sorted(chiavi))
        self.assertEqual(voci[0]["ora_inizio"], "07:55")
        self.assertEqual(voci[-1]["ora_fine"], "13:45")

    def test_time_input_forms_give_hh_mm(self):
        for testo in ("7:55", "07:55", "7.55"):
            with self.subTest(testo=testo):
                voci = talks.unisci(_corpo_frame("07:55", "08:50", 5, [{"pos": 1, "time": f"{testo} - 8.06"}]), [])
                self.assertEqual((voci[0]["ora_inizio"], voci[0]["ora_fine"]), ("07:55", "08:06"))
                riga = talks.prenotati([_prenotato(1, startHour=testo, endHour="8.06")], SLOT_ID)[0]
                self.assertEqual((riga["ora_inizio"], riga["ora_fine"]), ("07:55", "08:06"))

    def test_frame_without_free_slot_gives_no_row(self):
        for numero, mask in ((4, 15), (5, 31)):
            with self.subTest(slots=numero):
                corpo = _corpo_frame("09:45", "10:40", numero, [], mask=mask)
                self.assertEqual(talks.unisci(corpo, []), [])

    def test_card_shows_the_times_of_the_row_without_computing(self):
        scheda = (_BASE / "www" / "cvv-dashboard-card.js").read_text(encoding="utf-8")
        inizio = scheda.index("_vistaColloqui(ent) {")
        vista = scheda[inizio:scheda.index("_vistaAgenda(ent, soloCompiti", inizio)]
        self.assertIn("`${c.ora_inizio}–${c.ora_fine}`", vista)
        self.assertNotIn("new Date", vista[vista.index("c.ora_inizio"):][:200])


class TimeParsingTests(unittest.TestCase):
    """Made-up values only."""

    def _slot(self, *liberi, **frame):
        frame = {"frameDate": "2026-10-22", "frameTimeFrom": "08:00", "frameTimeTo": "09:00",
                 "freeSlotTimeRange": list(liberi), **frame}
        return [(v["ora_inizio"], v["ora_fine"]) for v in talks.unisci({"frames": [frame]}, [])]

    def test_impossible_times_are_rejected(self):
        for testo in ("29:70", "24:00", "23:60", "99.99", "123:45", "12:345"):
            with self.subTest(testo=testo):
                self.assertEqual(talks._ora(testo), "")
                self.assertEqual(talks._data_ora(f"2026-10-22T{testo}"), ("2026-10-22", ""))
                self.assertEqual(self._slot({"time": f"{testo} - 09:10"}), [])
                self.assertEqual(self._slot({"startHour": testo, "endHour": "09:10"}), [])
                self.assertEqual(self._slot({"time": f"09:00 - {testo}"}), [("09:00", "")])

    def test_supported_forms(self):
        casi = {
            "00:00": "00:00", "23:59": "23:59", "7:55": "07:55", "7.55": "07:55",
            "07:55:00": "07:55", "2026-10-22T09:30:00+01:00": "09:30",
            "2026-10-22 09:30": "09:30", "22.10.2026 09:30": "09:30", "22/10/2026 9.30": "09:30",
        }
        for testo, atteso in casi.items():
            with self.subTest(testo=testo):
                self.assertEqual(talks._ora(testo), atteso)

    def test_date_digits_are_never_a_time(self):
        for testo in ("22.10.2026", "22-10-2026", "2026-10-22"):
            self.assertEqual(talks._ora(testo), "", testo)
        for chiave in ("start", "begin"):
            with self.subTest(chiave=chiave):
                voce = {chiave: "22.10.2026 09:30"}
                self.assertEqual(talks.normalizza(voce)["ora_inizio"], "09:30")
                riga = talks.prenotati([voce])[0]
                self.assertEqual((riga["data"], riga["ora_inizio"]), ("2026-10-22", "09:30"))
                self.assertEqual(talks.normalizza({chiave: "22.10.2026"})["ora_inizio"], "")

    def test_range_after_a_date(self):
        for testo in ("22.10.2026 09:10 - 09:20", "22-10-2026 09:10-09:20",
                      "2026-10-22T09:10 \u2013 09:20"):
            with self.subTest(testo=testo):
                self.assertEqual(self._slot(testo), [("09:10", "09:20")])

    def test_slot_with_only_a_start_has_no_end(self):
        for libero in ("08:10", {"time": "08:10"}, {"startHour": "08:10"}, {"startTime": "08:10"}):
            with self.subTest(libero=libero):
                self.assertEqual(self._slot(libero), [("08:10", "")])
                self.assertEqual(
                    self._slot(libero, endTime="09:00", endHour="09:00", to="09:00"),
                    [("08:10", "")])

    def test_slot_with_only_an_end_does_not_take_the_frame_start(self):
        self.assertEqual(self._slot({"endHour": "08:20"}), [])
        self.assertEqual(self._slot("- 08:20"), [])

    def test_slot_with_both_endpoints_keeps_its_own_range(self):
        self.assertEqual(
            self._slot({"time": "08:10 - 08:20"}, {"startHour": "08.20", "endHour": "8:30"}),
            [("08:10", "08:20"), ("08:20", "08:30")])

    def test_frame_date_in_a_time_key_is_kept(self):
        voci = talks.unisci({"frames": [{
            "start": "2026-10-22T08:00", "freeSlotTimeRange": ["08:10"]}]}, [])
        self.assertEqual(
            [(v["data"], v["ora_inizio"], v["ora_fine"]) for v in voci],
            [("2026-10-22", "08:10", "")])

    def test_booked_row_with_one_unknown_time_is_partial(self):
        for extra, orari in (({"endHour": None}, ("09:00", "")),
                             ({"endHour": "29:70"}, ("09:00", "")),
                             ({"startHour": "29:70"}, ("", "09:10"))):
            with self.subTest(extra=extra):
                riga = talks.prenotati([_prenotato(**extra)], SLOT_ID)[0]
                self.assertEqual((riga["ora_inizio"], riga["ora_fine"]), orari)
                self.assertEqual(riga["dati"], "parziali")
                self.assertEqual(
                    (riga["stato"], riga["docente"], riga["aula"]),
                    ("prenotato", "Docente A", "Aula 4"))

    def test_duplicate_completes_the_missing_end(self):
        voci = talks.prenotati([_prenotato(endHour=None), _prenotato()])
        self.assertEqual([(v["ora_fine"], v["dati"]) for v in voci], [("09:10", "")])


class BookingFlagTests(unittest.TestCase):
    """Parser behavior with made-up data.

    The tests do not claim that the live portal returns these flags or values.
    """

    FALSI = (False, 0, "false", "0", " False ")
    VERI = (True, 1, "true", "1", " TRUE ")
    IGNOTI = (None, "", "no", "yes", "boh", 2, -1, 1.0, [], {}, [1], {"a": 1})

    def _stato(self, **campi):
        return talks.normalizza({"date": "2026-10-22", **campi})["stato"]

    def _slot(self, frame_extra, *liberi):
        frame = {"frameDate": "2026-10-22", "freeSlotTimeRange": list(liberi), **frame_extra}
        return talks.unisci({"frames": [frame]}, [])

    def test_false_values_are_not_booked(self):
        for chiave in talks._CHIAVI_PRENOTATO:
            for valore in self.FALSI:
                with self.subTest(chiave=chiave, valore=valore):
                    self.assertEqual(self._stato(**{chiave: valore}), "disponibile")

    def test_true_values_are_booked(self):
        for chiave in talks._CHIAVI_PRENOTATO:
            for valore in self.VERI:
                with self.subTest(chiave=chiave, valore=valore):
                    self.assertEqual(self._stato(**{chiave: valore}), "prenotato")

    def test_unknown_values_do_not_infer_a_booking(self):
        for valore in self.IGNOTI:
            with self.subTest(valore=valore):
                self.assertEqual(self._stato(booked=valore), "disponibile")

    def test_first_recognized_flag_wins(self):
        self.assertEqual(self._stato(prenotato=False, booked=True), "disponibile")
        self.assertEqual(self._stato(prenotato="boh", booked=True), "prenotato")

    def test_free_slot_stays_free_in_a_frame_with_a_booked_flag(self):
        for chiave in talks._CHIAVI_PRENOTATO:
            with self.subTest(chiave=chiave):
                voci = self._slot(
                    {chiave.upper(): True},
                    "09:00 - 09:10",
                    {"time": "09:10 - 09:20"},
                    {"time": "09:20 - 09:30", "booked": False},
                )
                self.assertEqual([v["stato"] for v in voci], ["disponibile"] * 3)

    def test_booking_applies_only_to_the_exact_slot(self):
        voci = self._slot(
            {"booked": False},
            {"time": "09:00 - 09:10"},
            {"time": "09:10 - 09:20", "booked": "1"},
            {"time": "09:20 - 09:30", "booked": "0"},
        )
        self.assertEqual(
            [v["stato"] for v in voci], ["disponibile", "prenotato", "disponibile"])

    def test_frame_without_free_slot_list_keeps_its_own_flag(self):
        voci = talks.unisci({"frames": [{"date": "2026-10-22", "booked": True}]}, [])
        self.assertEqual([v["stato"] for v in voci], ["prenotato"])

    def test_real_booking_stays_booked_next_to_free_slots(self):
        corpo = {"frames": [{
            "frameDate": _prenotato(1)["talkDate"], "booked": True,
            "freeSlotTimeRange": [{"time": "09:10 - 09:20"}],
        }]}
        voci = talks.unisci(corpo, {"talks": [_prenotato(1, booked="false")]})
        self.assertEqual(
            [(v["ora_inizio"], v["stato"]) for v in voci],
            [("09:10", "disponibile"), ("09:00", "prenotato")])
        self.assertEqual(talks.conta_prenotati(voci), 1)


class CrossSourceTests(unittest.TestCase):
    """Made-up rows only. No real response confirms a booking flag in a frame."""

    DATA = _prenotato(1)["talkDate"]
    DETTAGLI = {"teacherMsg": "Testo", "live_link": "https://meet.example.org/x"}

    def _frame(self, **extra):
        return {
            "frameDate": self.DATA, "frameId": 7, "talkId": 101, "booked": True,
            "startHour": "09:00", "endHour": "09:10",
            "frameTimeFrom": "08:55", "frameTimeTo": "09:45", **extra,
        }

    def _slot_frame(self, *liberi):
        return {
            "frameDate": self.DATA, "frameId": 7, "frameTimeFrom": "08:55",
            "frameTimeTo": "09:45", "framePlace": "Aula 9", "freeSlotTimeRange": list(liberi),
        }

    def _unisci(self, frame, *righe):
        return talks.unisci({"frames": [frame]}, {"talks": list(righe)})

    def _controlla_una(self, voci):
        self.assertEqual(talks.conta_prenotati(voci), 1)
        riga = [v for v in voci if v["stato"] == "prenotato"]
        self.assertEqual(len(riga), 1)
        self.assertTrue(riga[0]["ha_link"])
        self.assertTrue(riga[0]["ha_messaggi"])
        self.assertEqual(talks.link_prenotato(voci, 101), "https://meet.example.org/x")
        self.assertEqual(talks.messaggi_prenotato(voci, 101)[0]["testo"], "Testo")
        return riga[0]

    def test_frame_and_booking_give_one_row_with_the_booking_details(self):
        riga = self._controlla_una(self._unisci(
            self._frame(framePlace="Aula 9"), _prenotato(1, **self.DETTAGLI)))
        self.assertEqual(
            (riga["ora_inizio"], riga["ora_fine"], riga["aula"]), ("09:00", "09:10", "Aula 4"))
        self.assertEqual(riga["frame_id"], "7")

    def test_frame_fills_only_the_missing_fields(self):
        riga = self._controlla_una(self._unisci(
            self._frame(framePlace="Aula 9", teacherName="Docente Z", subjects=["Materia X"]),
            _prenotato(1, place=None, teacherName=None, **self.DETTAGLI)))
        self.assertEqual(
            (riga["aula"], riga["docente"], riga["materia"], riga["dati"]),
            ("Aula 9", "Docente Z", "Materia X", ""))

    def test_booked_free_slot_object_merges_and_free_slots_stay(self):
        frame = self._slot_frame(
            {"time": "09:00 - 09:10", "booked": True, "talkId": 101},
            {"time": "09:10 - 09:20"},
        )
        voci = self._unisci(frame, _prenotato(1, **self.DETTAGLI))
        self._controlla_una(voci)
        self.assertEqual(
            [(v["ora_inizio"], v["stato"]) for v in voci],
            [("09:10", "disponibile"), ("09:00", "prenotato")])

    def test_two_talk_ids_in_one_frame_and_time_stay_separate(self):
        voci = self._unisci(self._frame(talkId=102), _prenotato(1, frameId=7, **self.DETTAGLI))
        self.assertEqual(talks.conta_prenotati(voci), 2)
        self.assertEqual(talks.link_prenotato(voci, 102), "")
        self.assertEqual(talks.messaggi_prenotato(voci, 102), [])

    def test_an_unconfirmed_identity_keeps_both_rows_and_the_details(self):
        casi = {
            "no talk ID": {"talkId": None},
            "other day": {"frameDate": _prenotato(2)["talkDate"]},
            "other start": {"startHour": "09:05"},
            "other end": {"endHour": "09:15"},
            "frame times only": {
                "startHour": None, "endHour": None,
                "frameTimeFrom": "09:00", "frameTimeTo": "09:10",
            },
        }
        for nome, extra in casi.items():
            with self.subTest(nome):
                voci = self._unisci(self._frame(**extra), _prenotato(1, frameId=7, **self.DETTAGLI))
                self.assertEqual(talks.conta_prenotati(voci), 2)
                self.assertEqual(talks.link_prenotato(voci, 101), "https://meet.example.org/x")
                self.assertEqual(talks.messaggi_prenotato(voci, 101)[0]["testo"], "Testo")

    def test_conflicting_rows_with_one_talk_id_keep_their_own_date_and_times(self):
        altro_giorno = _prenotato(2)["talkDate"]
        booked = (self.DATA, "09:00", "09:10")
        casi = {
            "other day": ({"frameDate": altro_giorno}, (altro_giorno, "09:00", "09:10")),
            "other start": ({"startHour": "09:05"}, (self.DATA, "09:05", "09:10")),
            "other end": ({"endHour": "09:15"}, (self.DATA, "09:00", "09:15")),
        }
        for nome, (extra, frame) in casi.items():
            with self.subTest(nome):
                voci = self._unisci(self._frame(**extra), _prenotato(1, **self.DETTAGLI))
                self.assertEqual([v["id"] for v in voci], ["101", "101"])
                self.assertCountEqual(
                    [(v["data"], v["ora_inizio"], v["ora_fine"]) for v in voci], [frame, booked])
                ordinate = talks.filtra_ordina(voci, OGGI)
                self.assertEqual(len(ordinate), 2)

    def test_booked_frame_row_never_uses_the_frame_id_as_talk_id(self):
        voci = self._unisci(self._frame(talkId=None))
        self.assertEqual(voci[0]["id"], "")

    def test_frame_talk_id_does_not_pass_to_a_booked_slot_object(self):
        frame = self._slot_frame({"time": "09:00 - 09:10", "booked": True})
        frame["talkId"] = 101
        voci = self._unisci(frame, _prenotato(1))
        self.assertEqual(talks.conta_prenotati(voci), 2)


class SourceBoundaryTests(unittest.TestCase):
    """Checks on the source text: HA cannot be imported in these tests."""

    def _funzione(self, nome_file, inizio, fine):
        testo = (_BASE / nome_file).read_text(encoding="utf-8")
        return testo[testo.index(inizio):testo.index(fine, testo.index(inizio))]

    def test_talks_requests_use_only_get(self):
        corpo = self._funzione("api.py", "async def async_fetch_colloqui", "async def leggi_comunicazione")
        self.assertEqual(corpo.count("self._get("), 2)
        for vietato in ("_post", "_put", "_delete", "_patch", "POST", "DELETE"):
            self.assertNotIn(vietato, corpo)

    # the definitions, not the calls in the dispatch code
    INIZIO_VISTA = "_vistaColloqui(ent) {"
    FINE_VISTA = "_vistaAgenda(ent, soloCompiti = false) {"
    # the ways to send a request from the card; the view only returns HTML
    SCRITTURE = (
        "_hass", "callService", "callWS", "callApi", "sendMessage", "fetch(",
        "XMLHttpRequest", "sendBeacon", "WebSocket", "method:", "<form",
    )

    def _controlla_vista(self, scheda):
        self.assertEqual(scheda.count(self.INIZIO_VISTA), 1)
        self.assertEqual(scheda.count(self.FINE_VISTA), 1)
        vista = scheda[scheda.index(self.INIZIO_VISTA):scheda.index(self.FINE_VISTA)]
        self.assertTrue(vista)
        self.assertIn("data-colloquio=", vista)
        self.assertIn("data-apri-colloquio=", vista)
        for vietato in self.SCRITTURE:
            self.assertNotIn(vietato, vista)

    def test_the_view_check_fails_on_a_write_call_or_a_missing_boundary(self):
        scheda = (_BASE / "www" / "cvv-dashboard-card.js").read_text(encoding="utf-8")
        for scrittura in self.SCRITTURE:
            with self.subTest(scrittura=scrittura), self.assertRaises(AssertionError):
                self._controlla_vista(
                    scheda.replace(self.INIZIO_VISTA, f"{self.INIZIO_VISTA}\n{scrittura}")
                )
        for confine in (self.INIZIO_VISTA, self.FINE_VISTA):
            with self.subTest(confine=confine), self.assertRaises(AssertionError):
                self._controlla_vista(scheda.replace(confine, ""))

    def test_no_write_command_in_the_card_or_the_websocket(self):
        self._controlla_vista((_BASE / "www" / "cvv-dashboard-card.js").read_text(encoding="utf-8"))
        init = (_BASE / "__init__.py").read_text(encoding="utf-8")
        ws = init[init.index("async def _ws_link_colloquio"):init.index("async def _coordinatore_anno")]
        self.assertIn('vol.Optional("anno")', init)
        self.assertIn('"_anni"', ws)
        self.assertNotIn("_coordinatore_anno(", ws)
        self.assertNotIn("async_refresh", ws)
        self.assertIn("messaggi_prenotato(voci, msg[\"talk_id\"])", ws)
        self.assertNotIn("coordinator.api", ws)
        self.assertNotIn("async_fetch", ws)

    def test_sensor_removes_the_booked_link_from_every_attribute_path(self):
        sensore = (_BASE / "sensor.py").read_text(encoding="utf-8")
        classe = sensore[sensore.index("class TalksSensor"):sensore.index("class AbsencesSensor")]
        # the removal of the booked link does not depend on the `completo` flag
        prima = classe.index('if k not in ("link", "messaggi")')
        self.assertLess(prima, classe.index("if not completo:"))
        self.assertIn("conta_prenotati", classe)

    def test_card_renders_messages_as_text_with_safe_links(self):
        scheda = (_BASE / "www" / "cvv-dashboard-card.js").read_text(encoding="utf-8")
        nodi = scheda[scheda.index("_nodiMessaggio(testo) {"):scheda.index("_caricaLinkAperti(ent) {")]
        self.assertNotIn("innerHTML", nodi)
        self.assertIn("createTextNode", nodi)
        self.assertIn("this._linkRiunione(grezzo)", nodi)
        self.assertIn('a.target = "_blank"', nodi)
        self.assertIn('a.rel = "noopener noreferrer"', nodi)
        self.assertIn("stopPropagation", nodi)
        carica = scheda[scheda.index("_caricaLinkColloquio(box, ent) {"):scheda.index("_vistaColloqui(ent) {")]
        self.assertNotIn("innerHTML", carica)
        self.assertIn("Messaggio del docente:", carica)
        self.assertIn("Messaggio del genitore:", carica)

    def test_logs_never_print_row_values(self):
        for nome in ("api.py", "talks.py", "coordinator.py"):
            testo = (_BASE / nome).read_text(encoding="utf-8")
            for riga in testo.splitlines():
                if "_LOGGER" in riga and ("colloqui" in riga.lower()):
                    for campo in ("live_link", "live_pw", "message", "cellNumber", "emailAddr"):
                        self.assertNotIn(campo, riga)


class DuplicateBookedTests(unittest.TestCase):
    """Made-up rows only. A frame can hold several booked talks."""

    def _lista(self, *righe):
        return talks.prenotati({"talks": list(righe)})

    def test_repeated_talk_id_gives_one_row(self):
        riga = _prenotato(1, frameId=7)
        voci = self._lista(riga, dict(riga), dict(riga), dict(riga))
        self.assertEqual(len(voci), 1)
        self.assertEqual(talks.conta_prenotati(voci), 1)

    def test_talk_id_wins_over_frame_id(self):
        voce = self._lista(_prenotato(1, frameId=7, talkId=55))[0]
        self.assertEqual(voce["id"], "55")
        self.assertEqual(voce["frame_id"], "7")

    def test_two_talks_in_one_frame_stay_separate(self):
        a = _prenotato(1, frameId=7, talkId=1)
        b = _prenotato(1, frameId=7, talkId=2, startHour="09:10", endHour="09:20")
        voci = self._lista(a, b)
        self.assertEqual([v["id"] for v in voci], ["1", "2"])
        self.assertEqual(talks.conta_prenotati(voci), 2)

    def test_same_talk_id_with_other_data_is_still_one_talk(self):
        voci = self._lista(_prenotato(1, talkId=9), _prenotato(2, talkId=9))
        self.assertEqual(len(voci), 1)

    def test_rows_without_id_use_the_composite_key(self):
        base = {k: v for k, v in _prenotato(1).items() if k != "talkId"}
        doppio = self._lista(base, dict(base))
        self.assertEqual(len(doppio), 1)
        varianti = [
            {**base, "teacherId": 12}, {**base, "talkDate": (OGGI + timedelta(days=2)).isoformat()},
            {**base, "startHour": "09:10"}, {**base, "endHour": "09:20"}, {**base, "pos": 2},
        ]
        voci = self._lista(base, *varianti)
        self.assertEqual(len(voci), 1 + len(varianti))

    def test_rows_without_id_and_without_date_are_all_kept(self):
        voci = self._lista({"teacherName": "Docente A"}, {"teacherName": "Docente A"})
        self.assertEqual(len(voci), 2)

    def test_teachers_with_other_names_stay_separate_without_teacher_id(self):
        base = {k: v for k, v in _prenotato(1).items() if k not in ("talkId", "teacherId")}
        voci = self._lista(base, {**base, "teacherName": "Docente B"})
        self.assertEqual(len(voci), 2)
        self.assertEqual(talks.conta_prenotati(voci), 2)

    def test_same_teacher_name_without_teacher_id_is_one_talk(self):
        base = {k: v for k, v in _prenotato(1).items() if k not in ("talkId", "teacherId")}
        self.assertEqual(len(self._lista(base, dict(base))), 1)

    def test_rows_without_talk_id_and_teacher_are_all_kept(self):
        base = {k: v for k, v in _prenotato(1).items()
                if k not in ("talkId", "teacherId", "teacherName")}
        self.assertEqual(len(self._lista(base, dict(base))), 2)

    def test_frame_id_alone_does_not_merge_rows_without_talk_id(self):
        a = {k: v for k, v in _prenotato(1, frameId=7).items() if k != "talkId"}
        b = {**a, "startHour": "09:10", "endHour": "09:20"}
        self.assertEqual(len(self._lista(a, b)), 2)

    def test_unisci_keeps_free_rows_and_dedupes_booked_rows(self):
        riga = _prenotato(1)
        voci = talks.unisci(SLOT_ID, {"talks": [riga, dict(riga)]})
        self.assertEqual(talks.conta_prenotati(voci), 1)

    def test_later_duplicate_fills_missing_message_and_link(self):
        a = _prenotato(1, talkId=5)
        b = _prenotato(1, talkId=5, teacherMsg="Testo", live_link="https://meet.example.org/x")
        for righe in ((a, b), (b, a)):
            voci = self._lista(*righe)
            self.assertEqual(len(voci), 1)
            self.assertTrue(voci[0]["ha_messaggi"])
            self.assertTrue(voci[0]["ha_link"])
            self.assertEqual(talks.messaggi_prenotato(voci, 5)[0]["testo"], "Testo")
            self.assertEqual(talks.link_prenotato(voci, 5), "https://meet.example.org/x")

    def test_conflicting_duplicate_does_not_merge(self):
        a = _prenotato(1, talkId=5, teacherMsg="Uno")
        b = _prenotato(1, talkId=5, teacherMsg="Due", live_link="https://meet.example.org/x")
        voci = self._lista(a, b)
        self.assertEqual(len(voci), 1)
        self.assertEqual(talks.messaggi_prenotato(voci, 5)[0]["testo"], "Uno")
        self.assertFalse(voci[0]["ha_link"])

    def test_other_talk_ids_do_not_share_details(self):
        a = _prenotato(1, talkId=5)
        b = _prenotato(1, talkId=6, teacherMsg="Testo")
        voci = self._lista(a, b)
        self.assertEqual(len(voci), 2)
        self.assertEqual(talks.messaggi_prenotato(voci, 5), [])

    def test_lookup_by_talk_id_in_a_shared_frame(self):
        a = _prenotato(1, frameId=7, talkId=1, teacherMsg="uno")
        b = _prenotato(1, frameId=7, talkId=2, teacherMsg="due")
        voci = self._lista(a, b)
        self.assertEqual(talks.messaggi_prenotato(voci, 2)[0]["testo"], "due")


class RetentionTests(unittest.TestCase):
    def test_coordinator_keeps_last_list_after_a_failure(self):
        testo = (_BASE / "coordinator.py").read_text(encoding="utf-8")
        self.assertIn('data.get("colloqui_stato") not in ("errore", "errore_dati")', testo)
        self.assertIn('data[chiave] = vecchi.get(chiave) or []', testo)


if __name__ == "__main__":
    unittest.main()
