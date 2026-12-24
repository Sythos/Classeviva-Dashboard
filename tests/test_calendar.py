# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the range limits and the order of calendar events. Run: python -m unittest discover -s tests
import asyncio
import importlib.util
import pathlib
import sys
import types
import unittest
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from unittest import mock
from zoneinfo import ZoneInfo

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"
UTC = timezone.utc


@dataclass
class _Evento:
    start: object
    end: object
    summary: str = ""
    description: object = None
    location: object = None


def _modulo(nome, **attributi):
    modulo = types.ModuleType(nome)
    modulo.__dict__.update(attributi)
    sys.modules[nome] = modulo
    return modulo


def _carica_calendario():
    """Load calendar.py as part of a small package, with stubs of Home Assistant."""
    _modulo("homeassistant")
    _modulo("homeassistant.components")
    _modulo(
        "homeassistant.components.calendar",
        CalendarEntity=type("CalendarEntity", (), {}), CalendarEvent=_Evento,
    )
    _modulo("homeassistant.helpers")
    _modulo(
        "homeassistant.helpers.update_coordinator",
        CoordinatorEntity=type("CoordinatorEntity", (), {}),
    )
    _modulo("homeassistant.util")
    dt_util = _modulo("homeassistant.util.dt", as_local=lambda v: v, now=lambda: datetime.now(UTC))
    sys.modules["homeassistant.util"].dt = dt_util
    pacchetto = types.ModuleType("cvv_cal_pkg")
    pacchetto.__path__ = [str(_DIR)]
    sys.modules["cvv_cal_pkg"] = pacchetto
    _modulo("cvv_cal_pkg.const", DOMAIN="cvv_dashboard")
    _modulo("cvv_cal_pkg.coordinator", CvvDashboardCoordinator=object)
    _modulo("cvv_cal_pkg.homeworks", normalizza=lambda *a: [], con_compiti=None)
    _modulo(
        "cvv_cal_pkg.web",
        TIPI_RUMOROSI=set(), TIPO_AULA_VIRTUALE="aula", TIPO_COMPITI="compiti",
        TIPO_NOTA="nota", TIPO_PRENOTAZIONE="prenotazione",
    )
    spec = importlib.util.spec_from_file_location("cvv_cal_pkg.calendar", _DIR / "calendar.py")
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["cvv_cal_pkg.calendar"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


calendario = _carica_calendario()


def _con_compiti_reale(*argomenti):
    return _carica_compiti().con_compiti(*argomenti)


calendario.con_compiti = _con_compiti_reale

INIZIO = datetime(2026, 12, 10, 0, 0, tzinfo=UTC)
FINE = datetime(2026, 12, 20, 0, 0, tzinfo=UTC)


def _ora(giorno, ore):
    return datetime(2026, 12, giorno, ore, 0, tzinfo=UTC)


def _eventi(*eventi):
    entita = calendario.CvvDashboardCalendar.__new__(calendario.CvvDashboardCalendar)
    entita._all_events = lambda: list(eventi)
    return asyncio.run(entita.async_get_events(None, INIZIO, FINE))


class CalendarRangeTest(unittest.TestCase):
    def test_event_ending_at_start_is_excluded(self):
        evento = _Evento(_ora(9, 23), INIZIO, "a")
        self.assertEqual(_eventi(evento), [])

    def test_event_starting_at_end_is_excluded(self):
        evento = _Evento(FINE, _ora(20, 1), "b")
        self.assertEqual(_eventi(evento), [])

    def test_crossing_events_are_included(self):
        dentro_inizio = _Evento(_ora(9, 23), _ora(10, 1), "a")
        dentro_fine = _Evento(_ora(19, 23), _ora(20, 1), "b")
        self.assertEqual(_eventi(dentro_inizio, dentro_fine), [dentro_inizio, dentro_fine])

    def test_events_are_sorted_by_start(self):
        tardi = _Evento(_ora(15, 10), _ora(15, 11), "tardi")
        giorno = _Evento(date(2026, 12, 15), date(2026, 12, 16), "giorno")
        presto = _Evento(_ora(14, 8), _ora(14, 9), "presto")
        self.assertEqual(_eventi(tardi, giorno, presto), [presto, giorno, tardi])

    def test_adjacent_all_day_events_do_not_overlap_the_range(self):
        prima = _Evento(date(2026, 12, 9), date(2026, 12, 10), "prima")
        dopo = _Evento(date(2026, 12, 20), date(2026, 12, 21), "dopo")
        centro = _Evento(date(2026, 12, 10), date(2026, 12, 11), "centro")
        self.assertEqual(_eventi(dopo, centro, prima), [centro])

    def test_values_stay_unchanged(self):
        evento = _Evento(date(2026, 12, 12), date(2026, 12, 13), "x")
        risultato = _eventi(evento)
        self.assertIs(risultato[0], evento)
        self.assertEqual(risultato[0].start, date(2026, 12, 12))
        self.assertEqual(risultato[0].end - risultato[0].start, timedelta(days=1))

    def test_all_day_events_use_the_home_assistant_time_zone(self):
        fuso = timezone(timedelta(hours=1))
        evento = _Evento(date(2026, 12, 20), date(2026, 12, 21), "x")
        with mock.patch.object(
            calendario.dt_util, "now", return_value=datetime(2026, 12, 15, tzinfo=fuso)
        ):
            # Midnight of 20 December in this zone is 23:00 UTC on 19 December.
            self.assertEqual(_eventi(evento), [evento])


def _corrente(adesso, *eventi):
    entita = calendario.CvvDashboardCalendar.__new__(calendario.CvvDashboardCalendar)
    entita._all_events = lambda: list(eventi)
    with mock.patch.object(calendario.dt_util, "now", return_value=adesso):
        return entita.event


def _carica_date():
    spec = importlib.util.spec_from_file_location("cvv_cal_pkg.dates_reale", _DIR / "dates.py")
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class LocalDateRuleTest(unittest.TestCase):
    """The calendar day is the day of the text that the card reads."""

    def setUp(self):
        fuso = ZoneInfo("Europe/Rome")

        def as_local(valore):
            # the rule of Home Assistant: a value without offset is local time
            return valore.astimezone(fuso) if valore.tzinfo else valore.replace(tzinfo=fuso)

        dt = types.SimpleNamespace(as_local=as_local)
        for sostituzione in (
            mock.patch.object(calendario, "dt_util", dt),
            mock.patch.dict(sys.modules, {"homeassistant.util": types.SimpleNamespace(dt=dt)}),
        ):
            sostituzione.start()
            self.addCleanup(sostituzione.stop)

    def _eventi(self, *valori, **campi):
        righe = [dict(campi, evtDatetimeBegin=v, evtDatetimeEnd=v) for v in valori]
        righe = _carica_date().eventi_rest(righe)
        return [(r["evtDatetimeBegin"], calendario._to_event(r).start) for r in righe]

    def test_timed_events_have_the_same_day_and_time(self):
        for testo, inizio in self._eventi(
            "2026-10-07T23:30:00Z", "2026-10-08T00:30:00+05:00",
            "2026-08-31T22:30:00Z", "2026-10-07T23:30:00",
        ):
            with self.subTest(testo=testo):
                self.assertEqual(inizio.isoformat()[:16], testo[:16])

    def test_all_day_and_date_only_events_keep_the_written_day(self):
        for campi, valore in (
            ({"isFullDay": True}, "2026-09-01T00:00:00+05:00"),
            ({}, "2026-09-01"),
        ):
            with self.subTest(valore=valore):
                self.assertEqual(self._eventi(valore, **campi), [("2026-09-01", date(2026, 9, 1))])


class CurrentEventTest(unittest.TestCase):
    SECONDO = timedelta(seconds=1)

    def test_event_end_is_exclusive(self):
        adesso = _ora(15, 10)
        for scarto, corrente in ((-self.SECONDO, False), (timedelta(0), False), (self.SECONDO, True)):
            with self.subTest(scarto=scarto):
                evento = _Evento(_ora(15, 9), adesso + scarto, "a")
                self.assertIs(_corrente(adesso, evento), evento if corrente else None)

    def test_event_starting_now_is_current(self):
        evento = _Evento(_ora(15, 10), _ora(15, 11), "a")
        self.assertIs(_corrente(_ora(15, 10), evento), evento)

    def test_adjacent_event_replaces_the_finished_one(self):
        prima = _Evento(_ora(15, 9), _ora(15, 10), "prima")
        dopo = _Evento(_ora(15, 10), _ora(15, 11), "dopo")
        self.assertIs(_corrente(_ora(15, 10) - self.SECONDO, dopo, prima), prima)
        self.assertIs(_corrente(_ora(15, 10), dopo, prima), dopo)

    def test_all_day_event_ends_at_local_midnight(self):
        fuso = timezone(timedelta(hours=1))
        mezzanotte = datetime(2026, 12, 16, tzinfo=fuso)
        prima = _Evento(date(2026, 12, 15), date(2026, 12, 16), "prima")
        dopo = _Evento(date(2026, 12, 16), date(2026, 12, 17), "dopo")
        self.assertIs(_corrente(mezzanotte - self.SECONDO, prima, dopo), prima)
        self.assertIs(_corrente(mezzanotte, prima, dopo), dopo)
        self.assertIsNone(_corrente(mezzanotte, prima))

    def test_timed_event_end_compares_across_time_zones(self):
        fuso = timezone(timedelta(hours=1))
        # 10:00 UTC is 11:00 in this zone.
        evento = _Evento(_ora(15, 9), _ora(15, 10), "a")
        adesso = datetime(2026, 12, 15, 11, 0, tzinfo=fuso)
        self.assertIs(_corrente(adesso - self.SECONDO, evento), evento)
        self.assertIsNone(_corrente(adesso, evento))


class LessonsCalendarTest(unittest.TestCase):
    def test_year_status_and_kept_lessons_are_shown(self):
        entita = calendario.CvvDashboardLessonsCalendar.__new__(
            calendario.CvvDashboardLessonsCalendar
        )
        entita.coordinator = types.SimpleNamespace(data={
            "lezioni": [{"data": "2026-12-11", "materia": "Materia"}],
            "lezioni_anno": 2026,
            "lezioni_stato": "errore",
        })
        self.assertEqual(entita.extra_state_attributes, {"anno": 2026, "stato": "errore"})
        self.assertEqual([e.summary for e in entita._all_events()], ["Materia"])

    def test_calendar_shows_each_usable_row(self):
        spec = importlib.util.spec_from_file_location(
            "cvv_cal_pkg.lessons_reale", _DIR / "lessons.py"
        )
        lessons = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lessons)
        righe = lessons.normalizza([
            {"evtDate": "2026-02-31"}, {"evtDate": "20261211"}, {},
            {"evtDate": "2026-12-10"},
        ])
        entita = calendario.CvvDashboardLessonsCalendar.__new__(
            calendario.CvvDashboardLessonsCalendar
        )
        entita.coordinator = types.SimpleNamespace(data={"lezioni": righe})
        self.assertEqual(
            [e.start for e in entita._all_events()], [date(2026, 12, 11), date(2026, 12, 10)]
        )


def _carica_compiti():
    """Load the real homeworks.py, next to the stub of the other tests."""
    spec = importlib.util.spec_from_file_location(
        "cvv_cal_pkg.homeworks_reale", _DIR / "homeworks.py"
    )
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


class HomeworkCalendarTest(unittest.TestCase):
    def test_events_and_homework_are_in_date_order_and_one_time(self):
        nota = {"evtId": 7, "evtCode": "AGNT", "evtDatetimeBegin": "2099-10-06"}
        compito = {"evtId": 1, "evtCode": "AGHW", "evtDatetimeBegin": "2099-10-08"}
        riga = {"expiryDate": "2099-10-07", "homeworkDesc": "Portal"}
        eventi = _carica_compiti().con_compiti(
            [nota, compito], [dict(riga, evtId=1), dict(riga, evtId=2, expiryDate="2099-10-05")]
        )
        self.assertEqual(
            [(e["evtId"], e["evtCode"]) for e in eventi],
            [(2, "AGHW"), (7, "AGNT"), (1, "AGHW")],
        )

    def test_invalid_portal_date_keeps_the_agenda_event(self):
        entita = calendario.CvvDashboardCalendar.__new__(calendario.CvvDashboardCalendar)
        entita._tipi = {"compiti"}
        entita.coordinator = types.SimpleNamespace(data={
            "compiti": [{"evtId": 1, "expiryDate": "2026-02-31", "homeworkDesc": "Portal"}],
            "agenda": [{
                "evtId": 1, "tipo": "compiti", "evtCode": "AGHW",
                "evtDatetimeBegin": "2099-10-08", "notes": "Agenda",
            }],
        })
        with mock.patch.object(
            calendario, "normalizza_compiti", _carica_compiti().normalizza
        ):
            eventi = entita._all_events()
        self.assertEqual(
            [(e.start, e.description) for e in eventi], [(date(2099, 10, 8), "Agenda")]
        )

    def test_one_event_for_a_task_from_two_sources(self):
        entita = calendario.CvvDashboardCalendar.__new__(calendario.CvvDashboardCalendar)
        entita._tipi = {"compiti"}
        riga = {"expiryDate": "2099-10-08", "homeworkDesc": "Test"}
        entita.coordinator = types.SimpleNamespace(data={
            "compiti": [dict(riga, evtId=5, homeworkId=90), dict(riga, evtId=6)],
            "agenda": [{
                "evtId": "90", "tipo": "compiti", "evtCode": "AGHW",
                "evtDatetimeBegin": "2099-10-08", "notes": "Test",
            }],
        })
        with mock.patch.object(
            calendario, "normalizza_compiti", _carica_compiti().normalizza
        ):
            eventi = entita._all_events()
        self.assertEqual([e.start for e in eventi], [date(2099, 10, 8)] * 2)

    def test_linked_ids_give_one_event_and_invalid_ids_stay_separate(self):
        entita = calendario.CvvDashboardCalendar.__new__(calendario.CvvDashboardCalendar)
        entita._tipi = {"compiti"}
        riga = {"expiryDate": "2099-10-08", "homeworkDesc": "Test"}
        entita.coordinator = types.SimpleNamespace(data={"compiti": [
            dict(riga, evtId=5), dict(riga, homeworkId=90),
            dict(riga, evtId=5, homeworkId=90),
            dict(riga, evtId=True), dict(riga, evtId=True),
        ]})
        with mock.patch.object(
            calendario, "normalizza_compiti", _carica_compiti().normalizza
        ):
            eventi = entita._all_events()
        self.assertEqual([e.start for e in eventi], [date(2099, 10, 8)] * 3)

    def test_bad_author_does_not_stop_the_homework_events(self):
        entita = calendario.CvvDashboardCalendar.__new__(calendario.CvvDashboardCalendar)
        entita._tipi = {"compiti"}
        riga = {"expiryDate": "2099-10-08", "subjectDesc": "Materia"}
        entita.coordinator = types.SimpleNamespace(data={"compiti": [
            dict(riga, evtId=1, homeworkDesc="Uno", teacherName={"name": "x"}),
            dict(riga, evtId=2, homeworkDesc="Due", teacherName=5, authorName="Docente"),
            dict(riga, evtId=3, homeworkDesc="Tre", teacherName="Altro"),
        ]})
        with mock.patch.object(
            calendario, "normalizza_compiti", _carica_compiti().normalizza
        ):
            eventi = entita._all_events()
        self.assertEqual(
            [(e.start, e.summary, e.location) for e in eventi],
            [
                (date(2099, 10, 8), "Materia: Uno", None),
                (date(2099, 10, 8), "Materia: Due", "Docente"),
                (date(2099, 10, 8), "Materia: Tre", "Altro"),
            ],
        )

    def test_invalid_optional_fields_do_not_stop_the_conversion(self):
        for valore in ({"name": "x"}, ["x"], 5, True, "", None):
            with self.subTest(valore=valore):
                evento = calendario._to_event({
                    "evtDatetimeBegin": "2099-10-08", "evtCode": "AGHW",
                    "subjectDesc": valore, "notes": valore, "authorName": valore,
                })
                self.assertEqual(
                    (evento.summary, evento.description, evento.location),
                    ("Compiti", None, None),
                )


if __name__ == "__main__":
    unittest.main()
