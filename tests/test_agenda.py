# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the Agenda state with a fake portal. Run: python -m unittest discover -s tests
import asyncio
import importlib.util
import itertools
import json
import os
import pathlib
import sys
import time
import types
import unittest
from datetime import datetime
from unittest import mock
from zoneinfo import ZoneInfo

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"


def _carica_web():
    """Load web.py as part of a small package, with a stub of aiohttp."""
    if "aiohttp" not in sys.modules:
        stub = types.ModuleType("aiohttp")
        stub.ClientError = Exception
        sys.modules["aiohttp"] = stub
    pacchetto = types.ModuleType("cvv_agenda_pkg")
    pacchetto.__path__ = [str(_DIR)]
    sys.modules["cvv_agenda_pkg"] = pacchetto
    for nome in ("const", "dates", "web", "homeworks"):
        spec = importlib.util.spec_from_file_location(f"cvv_agenda_pkg.{nome}", _DIR / f"{nome}.py")
        modulo = importlib.util.module_from_spec(spec)
        sys.modules[f"cvv_agenda_pkg.{nome}"] = modulo
        spec.loader.exec_module(modulo)
    return sys.modules["cvv_agenda_pkg.web"]


web = _carica_web()
dates = sys.modules["cvv_agenda_pkg.dates"]
homeworks = sys.modules["cvv_agenda_pkg.homeworks"]

def _fuso_locale(adesso=datetime(2026, 12, 11, 12, 0)):
    """Stub of `homeassistant.util.dt` with Europe/Rome as the Home Assistant time zone.

    `adesso` is the current local time of Home Assistant.
    """
    fuso = ZoneInfo("Europe/Rome")
    dt = types.ModuleType("homeassistant.util.dt")
    # the same result as Home Assistant for a timestamp with an offset
    dt.as_local = lambda valore: valore.astimezone(fuso)
    dt.now = lambda: adesso.replace(tzinfo=fuso)
    util = types.ModuleType("homeassistant.util")
    util.dt = dt
    return mock.patch.dict(sys.modules, {
        "homeassistant": types.ModuleType("homeassistant"),
        "homeassistant.util": util,
        "homeassistant.util.dt": dt,
    })


PIANI = [("web.example", 2026, False), ("web25.example", 2025, True)]
EVENTO = {
    "id": 1, "start": "2025-10-05T00:00:00", "end": "2025-10-05T00:00:00",
    "allDay": True, "title": "Test", "tipo": "nota", "nota_2": "Test",
}


def _api(risposte):
    """Web API with a fake `_con_sessione`: one answer for each host."""
    api = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)

    async def sessione(host, storico, azione, label="pagina", *, segna=True):
        return risposte[host]

    api._con_sessione = sessione
    api._scarica_eventi = lambda host, anno, student_id: None
    return api


def _esegui(api):
    return asyncio.run(api.async_fetch_agenda(PIANI, "1"))


class AgendaStateTests(unittest.TestCase):
    def test_all_requests_failed_gives_error(self):
        risultato = _esegui(_api({"web.example": None, "web25.example": None}))
        self.assertEqual(risultato["stato"], "errore")
        self.assertEqual(risultato["agenda"], [])

    def test_empty_answer_is_valid(self):
        risultato = _esegui(_api({"web.example": [], "web25.example": []}))
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual(risultato["agenda"], [])

    def test_failed_current_year_and_events_of_previous_year(self):
        api = _api({"web.example": None, "web25.example": [EVENTO]})
        risultato = _esegui(api)
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual(risultato["anno_inizio"], 2025)

    def test_events_of_current_year_keep_the_year(self):
        risultato = _esegui(_api({"web.example": [EVENTO], "web25.example": None}))
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual(risultato["anno_inizio"], 2026)


PAGINA = "<script>var classe_id_page = '1'; var gruppo_id_page = '2';</script>"


class _Risposta:
    """Stub of an HTTP response."""

    def __init__(self, status, testo, url):
        self.status = status
        self.url = url
        self.headers = {"Content-Type": "application/json"}
        self._testo = testo

    async def text(self):
        return self._testo

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class _Sessione:
    """Stub of the HTTP session: one page status and one events answer."""

    def __init__(self, stato, corpo, stato_pagina=200):
        self.stato = stato
        self.testo = corpo if isinstance(corpo, str) else json.dumps(corpo)
        self.stato_pagina = stato_pagina

    def get(self, url, **kwargs):
        return _Risposta(self.stato_pagina, PAGINA, url)

    def post(self, url, **kwargs):
        return _Risposta(self.stato, self.testo, url)


def _leggi_http(stato, corpo, stato_pagina=200):
    """Run the real read and parse code on stub HTTP responses."""
    api = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)
    api._session = _Sessione(stato, corpo, stato_pagina)
    api._logged_in = True
    api._prev_host_attivo = None
    api._non_disponibili = {}
    api._headers = lambda **extra: extra

    async def login():
        api._logged_in = True

    api.login = login
    with _fuso_locale():
        return asyncio.run(api.async_fetch_agenda(PIANI[:1], "1"))


class AgendaResponseTests(unittest.TestCase):
    def assert_failed(self, risultato):
        self.assertEqual(risultato["stato"], "errore")
        self.assertEqual(risultato["agenda"], [])

    def test_valid_events_are_loaded_in_order(self):
        dopo = dict(EVENTO, id=2, start="2025-10-07T00:00:00")
        risultato = _leggi_http(200, [dopo, dict(EVENTO, id=1)])
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual([e["evtId"] for e in risultato["agenda"]], [1, 2])

    def test_valid_empty_list_is_an_empty_agenda(self):
        risultato = _leggi_http(200, [])
        self.assertEqual(risultato["stato"], "ok")
        self.assertEqual(risultato["agenda"], [])

    def test_503_with_a_json_body_is_a_failed_read(self):
        for corpo in ({"error": "unavailable"}, [], [EVENTO]):
            with self.subTest(corpo=corpo):
                self.assert_failed(_leggi_http(503, corpo))

    def test_503_of_the_agenda_page_is_a_failed_read(self):
        self.assert_failed(_leggi_http(200, [], stato_pagina=503))

    def test_unexpected_200_answer_is_invalid(self):
        for corpo in (
            {}, {"error": "x"}, None, "not JSON", [1], [{}],
            [dict(EVENTO, start=5)], [dict(EVENTO, title=["x"])],
        ):
            with self.subTest(corpo=corpo):
                self.assert_failed(_leggi_http(200, corpo))

    def test_failed_request_and_empty_previous_year_give_error(self):
        self.assert_failed(_esegui(_api({"web.example": None, "web25.example": []})))


PAGINA_NUOVA = '<script type="module" src="/fe/fam/_nuxt/entry.js"></script>'
ANNOTAZIONE = {
    "evtId": 7, "evtCode": "AGNT", "evtDatetimeBegin": "2026-10-06T08:00:00",
    "evtDatetimeEnd": "2026-10-06T09:00:00", "isFullDay": False,
    "notes": "Test", "authorName": "Docente", "subjectDesc": None,
}


def _leggi_nuova(corpo, stato=200, redirect=None, piani=PIANI[:1]):
    """Run the real read with the new portal page. Return the result and the addresses."""
    api = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)
    richieste = []

    def get(url, **kwargs):
        richieste.append(url)
        if url.endswith(web.AGENDA_PATH):
            return _Risposta(200, PAGINA_NUOVA, url)
        testo = corpo if isinstance(corpo, str) else json.dumps(corpo)
        return _Risposta(stato, testo, redirect or url)

    api._session = types.SimpleNamespace(get=get)
    api._logged_in = True
    api._prev_host_attivo = None
    api._non_disponibili = {}
    api._headers = lambda **extra: extra

    async def login():
        api._logged_in = True

    api.login = login
    with _fuso_locale():
        return asyncio.run(api.async_fetch_agenda(piani, "123456")), richieste


class NewPortalAgendaTests(unittest.TestCase):
    """The Agenda of the new portal interface."""

    def test_reads_the_new_address_with_the_school_year(self):
        risultato, richieste = _leggi_nuova({"agenda": [ANNOTAZIONE]})
        self.assertEqual(
            richieste[-1],
            "https://web.example/rest/w1/students/123456/agendav2/all/20260901/20270831",
        )
        self.assertEqual((risultato["stato"], risultato["anno_inizio"]), ("ok", 2026))
        # the rows keep the REST schema
        self.assertEqual(risultato["agenda"], [ANNOTAZIONE])

    def test_rows_are_in_date_order(self):
        dopo = dict(ANNOTAZIONE, evtId=8, evtDatetimeBegin="2026-10-07T08:00:00")
        risultato, _ = _leggi_nuova({"agenda": [dopo, ANNOTAZIONE]})
        self.assertEqual([e["evtId"] for e in risultato["agenda"]], [7, 8])

    def test_valid_empty_list_is_a_good_read(self):
        risultato, _ = _leggi_nuova({"agenda": []})
        self.assertEqual((risultato["stato"], risultato["agenda"]), ("ok", []))

    def test_incorrect_answers_are_failed_reads(self):
        casi = (
            {"corpo": "not JSON"}, {"corpo": []}, {"corpo": {}}, {"corpo": {"agenda": None}},
            {"corpo": {"agenda": [{}]}}, {"corpo": {"agenda": [1]}},
            {"corpo": {"agenda": []}, "stato": 503},
            {"corpo": {"agenda": []}, "stato": 401},
            {"corpo": {"agenda": []}, "redirect": "https://web.example/fe/login"},
        )
        for caso in casi:
            with self.subTest(caso=caso), self.assertLogs(web._LOGGER, "WARNING") as log:
                risultato, _ = _leggi_nuova(**caso)
                self.assertEqual((risultato["stato"], risultato["agenda"]), ("errore", []))
                self.assertNotIn("123456", "\n".join(log.output))

    def test_invalid_rows_are_skipped(self):
        with self.assertLogs(web._LOGGER, "WARNING"):
            risultato, _ = _leggi_nuova({"agenda": [dict(ANNOTAZIONE, notes=5), ANNOTAZIONE]})
        self.assertEqual(risultato["agenda"], [ANNOTAZIONE])
        self.assertEqual(risultato["stato"], "errore")
        self.assertFalse(risultato["compiti_scartati"])

    def test_invalid_homework_row_is_reported(self):
        compito = dict(ANNOTAZIONE, evtCode="AGHW", evtDatetimeBegin="abc", evtDate=None)
        with self.assertLogs(web._LOGGER, "WARNING"):
            risultato, _ = _leggi_nuova({"agenda": [compito, ANNOTAZIONE]})
        self.assertTrue(risultato["compiti_scartati"])


DATE_NON_VALIDE = (
    "", "   ", "abc", "07/10/2026", "20261007", "2026-10-7", "2026-02-30",
    "2026-04-31", "2027-02-29", "2026-13-01", "2026-10-07T25:00:00",
    "2026-10-07Tabc", "2026-10-07 junk",
)


class AgendaDateTests(unittest.TestCase):
    def setUp(self):
        fuso = _fuso_locale()
        fuso.start()
        self.addCleanup(fuso.stop)

    def test_offset_timestamps_use_the_local_day(self):
        for valore, atteso in (
            # after and before midnight in the local zone
            ("2026-10-07T23:30:00Z", "2026-10-08T01:30:00+02:00"),
            ("2026-10-08T00:30:00+05:00", "2026-10-07T21:30:00+02:00"),
            ("2026-12-10 23:30:00+0000", "2026-12-11T00:30:00+01:00"),
            # the limit of the school year
            ("2026-08-31T22:30:00Z", "2026-09-01T00:30:00+02:00"),
        ):
            with self.subTest(valore=valore):
                self.assertEqual(dates.data_agenda(valore), atteso)

    def test_dates_local_times_and_all_day_values_do_not_change(self):
        for valore in ("2026-10-07", "2026-10-07T23:30:00", "2026-08-31T23:30"):
            with self.subTest(valore=valore):
                self.assertEqual(dates.data_agenda(valore), valore)
        valore = "2026-10-07T00:00:00+05:00"
        self.assertEqual(dates.data_agenda(valore, True), valore)
        riga = {"isFullDay": True, "evtDatetimeBegin": valore, "evtDatetimeEnd": valore}
        # an all-day event keeps only the written date
        giorno = "2026-10-07"
        self.assertEqual(
            dates.eventi_rest([riga]),
            [{"isFullDay": True, "evtDatetimeBegin": giorno, "evtDatetimeEnd": giorno}],
        )
        evento = web.parse_eventi([dict(EVENTO, start=valore, end=valore)])[0]
        self.assertEqual(evento["evtDatetimeBegin"], giorno)

    def test_portal_events_are_ordered_by_local_time(self):
        righe = [
            dict(EVENTO, id=n, allDay=False, start=v, end=v)
            for n, v in enumerate(("2026-10-08T02:00:00+02:00", "2026-10-07T23:30:00Z"))
        ]
        self.assertEqual(
            [(e["evtId"], e["evtDatetimeBegin"]) for e in web.parse_eventi(righe)],
            [(1, "2026-10-08T01:30:00+02:00"), (0, "2026-10-08T02:00:00+02:00")],
        )

    def test_homework_takes_date_and_time_from_the_same_value(self):
        inizio = "2026-10-07T23:30:00Z"
        for riga, atteso in (
            ({"evtDatetimeBegin": inizio}, "2026-10-08T01:30:00+02:00"),
            ({"evtDatetimeBegin": inizio, "expiryDate": "2026-10-07"},
             "2026-10-08T01:30:00+02:00"),
            # a different due date stays, without the time of another day
            ({"evtDatetimeBegin": inizio, "expiryDate": "2026-10-12"}, "2026-10-12"),
            ({"expiryDate": "2026-10-07T00:00:00+05:00"}, "2026-10-07"),
            # an all-day row keeps the written day, without a time
            ({"evtDatetimeBegin": inizio, "isFullDay": True}, "2026-10-07"),
            ({"evtDatetimeBegin": inizio, "isFullDay": True, "expiryTime": "23:30:00+00:00"},
             "2026-10-07"),
            # a text flag "false" does not make the row all-day
            ({"evtDatetimeBegin": inizio, "isFullDay": "false"}, "2026-10-08T01:30:00+02:00"),
            # a due time with an offset changes together with its day
            ({"evtDatetimeBegin": inizio, "expiryTime": "23:30:00+00:00"},
             "2026-10-08T01:30:00+02:00"),
            ({"expiryDate": "2026-10-07", "expiryTime": "23:30:00+00:00"},
             "2026-10-08T01:30:00+02:00"),
            # a due time without an offset is already local time
            ({"evtDatetimeBegin": inizio, "expiryTime": "12:00"}, "2026-10-08T12:00:00"),
            ({"expiryDate": "2026-10-07", "expiryTime": "23:30"}, "2026-10-07T23:30:00"),
        ):
            with self.subTest(riga=riga):
                evento = homeworks.normalizza([dict(riga, homeworkDesc="x")])[0]
                self.assertEqual(evento["evtDatetimeBegin"], atteso)

    def test_valid_dates_are_accepted(self):
        for valore, atteso in (
            ("2026-10-07", "2026-10-07"),
            ("2028-02-29", "2028-02-29"),
            ("2026-10-07 08:00:00", "2026-10-07T08:00:00"),
            ("2026-10-07T08:00", "2026-10-07T08:00"),
            ("2026-10-07T08:00:00+02:00", "2026-10-07T08:00:00+02:00"),
            ("2026-10-07T08:00:00Z", "2026-10-07T10:00:00+02:00"),
        ):
            with self.subTest(valore=valore):
                self.assertEqual(dates.data_agenda(valore), atteso)

    def test_invalid_dates_are_rejected(self):
        for valore in DATE_NON_VALIDE + (None, 5):
            with self.subTest(valore=valore):
                self.assertIsNone(dates.data_agenda(valore))

    def test_response_without_a_valid_date_is_a_failed_read(self):
        for valore in DATE_NON_VALIDE:
            with self.subTest(valore=valore):
                risultato = _leggi_http(200, [dict(EVENTO, start=valore)])
                self.assertEqual(risultato["stato"], "errore")
                self.assertEqual(risultato["agenda"], [])

    def test_mixed_response_keeps_the_valid_rows(self):
        righe = [dict(EVENTO, id=n, start=v) for n, v in enumerate(DATE_NON_VALIDE)]
        righe += [dict(EVENTO, id="a", start=5), dict(EVENTO, id="b", end="2026-02-30")]
        with self.assertLogs(web._LOGGER, "WARNING"):
            risultato = _leggi_http(200, righe)
        self.assertEqual(risultato["stato"], "errore")
        self.assertFalse(risultato["compiti_scartati"])
        self.assertEqual([e["evtId"] for e in risultato["agenda"]], ["b"])
        self.assertEqual(risultato["agenda"][0]["evtDatetimeEnd"], EVENTO["start"][:10])

    def test_rest_events_use_the_same_dates(self):
        righe = [
            {"evtId": 1, "evtDatetimeBegin": "2026-02-30T08:00:00"},
            {"evtId": 2, "evtDatetimeBegin": "2026-10-07T08:00:00+02:00",
             "evtDatetimeEnd": "abc"},
            {"evtId": 3, "evtDate": "2026-10-08"},
            {"evtId": 4},
            "row",
        ]
        with self.assertLogs(dates._LOGGER, "WARNING"):
            eventi = dates.eventi_rest(righe)
        self.assertEqual(
            [(e["evtId"], e["evtDatetimeBegin"], e["evtDatetimeEnd"]) for e in eventi],
            [
                (2, "2026-10-07T08:00:00+02:00", "2026-10-07T08:00:00+02:00"),
                (3, "2026-10-08", "2026-10-08"),
            ],
        )
        self.assertEqual(dates.eventi_rest(None), [])

    def test_portal_events_use_the_shared_all_day_rule(self):
        orario = "2025-10-05T00:00:00"
        for valore, intera in ((True, True), ("TRUE", True), ("false", False), (None, False)):
            with self.subTest(valore=valore):
                evento = web.parse_eventi([{**EVENTO, "allDay": valore}])[0]
                atteso = "2025-10-05" if intera else orario
                self.assertEqual(
                    (evento["isFullDay"], evento["evtDatetimeBegin"], evento["evtDatetimeEnd"]),
                    (intera, atteso, atteso),
                )

    def test_agenda_homework_uses_the_same_dates(self):
        voci = [
            {"evtId": 1, "tipo": "compiti", "evtDatetimeBegin": "2026-02-30"},
            {"evtId": 2, "tipo": "compiti", "evtDatetimeBegin": "2026-10-07"},
        ]
        self.assertEqual([e["evtId"] for e in homeworks.normalizza([], voci)], [2])


RIGA = {"evtId": 1, "expiryDate": "2026-10-07", "homeworkDesc": "Portal"}
RIGA_AGENDA = {
    "evtId": 1, "tipo": "compiti", "evtDatetimeBegin": "2026-10-08", "notes": "Agenda",
}
RIGHE_NON_VALIDE = (
    None,
    "row",
    ["row"],
    {"evtId": 1, "homeworkDesc": "Portal"},
    dict(RIGA, expiryDate="2026-02-31"),
    dict(RIGA, expiryDate="2026-10-07 junk"),
    {"evtId": 1, "expiryDate": "2026-10-07"},
    dict(RIGA, homeworkDesc="   ", subjectDesc=5),
)


def _leggi_compiti(corpo):
    """Run the real homework read on a stub HTTP response."""
    api = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)
    risposta = _Risposta(200, "", "https://web.example/homeworks")

    async def leggi_json(content_type=None):
        return corpo

    risposta.json = leggi_json
    api._session = types.SimpleNamespace(get=lambda url, **kwargs: risposta)
    api._headers = lambda **extra: extra

    async def sessione(host, storico, azione, label="pagina", *, segna=True):
        return await azione()

    api._con_sessione = sessione
    return asyncio.run(api.async_fetch_compiti(PIANI[:1], "1"))


class HomeworkRowTests(unittest.TestCase):
    def test_invalid_portal_row_keeps_the_agenda_copy(self):
        for riga in RIGHE_NON_VALIDE:
            with self.subTest(riga=riga):
                eventi = homeworks.normalizza([riga], [RIGA_AGENDA])
                self.assertEqual([e["notes"] for e in eventi], ["Agenda"])

    def test_valid_portal_row_replaces_the_agenda_copy(self):
        non_valida = dict(RIGA, expiryDate="2026-02-31")
        eventi = homeworks.normalizza([non_valida, RIGA], [RIGA_AGENDA])
        self.assertEqual(
            [(e["notes"], e["evtDatetimeBegin"]) for e in eventi],
            [("Portal", "2026-10-07")],
        )

    def test_one_task_with_two_id_fields_gives_one_row(self):
        portale = dict(RIGA, evtId=5, homeworkId=90)
        agenda = {k: v for k, v in RIGA_AGENDA.items() if k != "evtId"}
        casi = (
            (portale, dict(agenda, evtId=5)),
            (portale, dict(agenda, evtId="90")),
            (portale, dict(agenda, homeworkId=90)),
            (dict(RIGA, evtId=5), dict(agenda, evtId=5, homeworkId=90)),
            (dict(RIGA, evtId=None, homeworkId=90), dict(agenda, evtId=5, homeworkId=90)),
        )
        for riga, copia in casi:
            with self.subTest(riga=riga, copia=copia):
                eventi = homeworks.normalizza([riga], [copia])
                self.assertEqual([e["notes"] for e in eventi], ["Portal"])

    def test_both_sources_use_the_same_id_priority(self):
        ids = {"evtId": 5, "homeworkId": 90}
        for eventi in (
            homeworks.normalizza([dict(RIGA, **ids)]),
            homeworks.normalizza([], [dict(RIGA_AGENDA, **ids)]),
        ):
            self.assertEqual((eventi[0]["evtId"], eventi[0]["homeworkId"]), (5, 5))

    def test_tasks_with_different_ids_stay_separate(self):
        eventi = homeworks.normalizza(
            [dict(RIGA, evtId=1), dict(RIGA, evtId=2)],
            [dict(RIGA_AGENDA, evtId=3, evtDatetimeBegin="2026-10-07", notes="Portal")],
        )
        self.assertEqual([e["evtId"] for e in eventi], [1, 2, 3])

    def test_a_late_row_links_two_ids_in_every_order(self):
        righe = (
            dict(RIGA, evtId=5, homeworkDesc="First"),
            {"homeworkId": 90, "expiryDate": "2026-10-07", "homeworkDesc": "Second"},
            dict(RIGA, evtId=5, homeworkId=90, homeworkDesc="Both"),
        )
        for ordine in itertools.permutations(righe):
            with self.subTest(ordine=ordine):
                eventi = homeworks.normalizza(list(ordine))
                self.assertEqual([(e["evtId"], e["notes"]) for e in eventi], [(5, "Both")])

    def test_an_agenda_row_links_two_portal_rows(self):
        portale = [
            dict(RIGA, evtId=5, homeworkDesc="First"),
            dict(RIGA, evtId=90, homeworkDesc="Second"),
        ]
        agenda = [dict(RIGA_AGENDA, evtId=5, homeworkId=90)]
        attesi = homeworks.normalizza(portale, agenda)
        self.assertEqual([(e["evtId"], e["notes"]) for e in attesi], [(5, "First")])
        self.assertEqual(homeworks.normalizza(portale[::-1], agenda), attesi)

    def test_order_of_separate_rows_does_not_change_the_result(self):
        righe = (
            dict(RIGA, evtId=10), dict(RIGA, evtId=9),
            dict(RIGA, evtId=None, homeworkDesc="B"), dict(RIGA, evtId=None, homeworkDesc="A"),
        )
        attesi = homeworks.normalizza(list(righe))
        self.assertEqual(len(attesi), 4)
        for ordine in itertools.permutations(righe):
            self.assertEqual(homeworks.normalizza(list(ordine)), attesi)

    def test_invalid_id_does_not_join_rows(self):
        non_validi = (
            True, False, 5.0, -5, {"id": 5}, [5], {}, [], "", "-5", "5 6", "5.0",
            "null", "True", "00",
        )
        for valore in non_validi:
            with self.subTest(valore=valore):
                riga = dict(RIGA, evtId=valore, homeworkId=valore)
                agenda = dict(RIGA_AGENDA, evtId=valore)
                eventi = homeworks.normalizza([riga, riga], [agenda])
                self.assertEqual([e["evtId"] for e in eventi], [None] * 3)

    def test_missing_id_keeps_equal_tasks_separate(self):
        riga = {"expiryDate": "2026-10-07", "homeworkDesc": "Portal"}
        self.assertEqual(len(homeworks.normalizza([riga, riga])), 2)

    def test_empty_or_zero_id_does_not_join_rows(self):
        for valore in (None, "", "  ", 0, "0"):
            with self.subTest(valore=valore):
                riga = dict(RIGA, evtId=valore, homeworkId=valore)
                self.assertEqual(len(homeworks.normalizza([riga, riga])), 2)

    def test_first_text_author_is_used(self):
        non_validi = ({"name": "x"}, ["x"], 5, True, "", "   ", None)
        for valore in non_validi:
            for altro, atteso in ((" Docente ", "Docente"), (valore, "")):
                with self.subTest(teacherName=valore, authorName=altro):
                    riga = dict(RIGA, teacherName=valore, authorName=altro)
                    eventi = homeworks.normalizza([riga])
                    self.assertEqual(
                        [(e["authorName"], e["notes"]) for e in eventi],
                        [(atteso, "Portal")],
                    )
        riga = dict(RIGA, teacherName="Prima", authorName="Seconda")
        self.assertEqual(homeworks.normalizza([riga])[0]["authorName"], "Prima")

    def test_agenda_copy_has_a_text_author(self):
        riga = dict(RIGA_AGENDA, authorName=["x"])
        self.assertEqual(homeworks.normalizza([], [riga])[0]["authorName"], "")

    def test_bad_author_does_not_reject_the_portal_row(self):
        riga = dict(RIGA, teacherName={"name": "x"}, authorName=5)
        risultato = _leggi_compiti({"items": [riga]})
        self.assertEqual((risultato["stato"], risultato["compiti"]), ("ok", [riga]))

    def test_empty_list_is_a_valid_response(self):
        risultato = _leggi_compiti({"items": []})
        self.assertEqual((risultato["stato"], risultato["compiti"]), ("ok", []))

    def test_only_invalid_rows_are_a_failed_read(self):
        for riga in RIGHE_NON_VALIDE:
            with self.subTest(riga=riga):
                self.assertEqual(_leggi_compiti({"items": [riga]})["stato"], "errore")

    def test_invalid_top_level_is_a_failed_read(self):
        for corpo in (None, [], {}, {"items": None}, {"items": {}}):
            with self.subTest(corpo=corpo):
                self.assertEqual(_leggi_compiti(corpo)["stato"], "errore")

    def test_mixed_response_keeps_the_valid_rows(self):
        with self.assertLogs(web._LOGGER, "WARNING"):
            risultato = _leggi_compiti({"items": [*RIGHE_NON_VALIDE, RIGA]})
        self.assertEqual((risultato["stato"], risultato["compiti"]), ("errore", [RIGA]))

    def test_complete_response_is_ok(self):
        risultato = _leggi_compiti({"items": [RIGA]})
        self.assertEqual((risultato["stato"], risultato["compiti"]), ("ok", [RIGA]))



def _indirizzo_v2(anno=None):
    """Run the real read of the new portal interface and return the address."""
    api = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)
    indirizzi = []

    def get(url, **kwargs):
        indirizzi.append(url)
        return _Risposta(200, json.dumps({"agenda": []}), url)

    api._session = types.SimpleNamespace(get=get)
    api._headers = lambda **extra: extra
    asyncio.run(api._scarica_eventi_v2("web.example", anno, "1"))
    return indirizzi[0]


def _dati_get_events(anno):
    """Run the real read of the old portal interface and return the sent data."""
    api = web.CvvDashboardWebApi.__new__(web.CvvDashboardWebApi)
    inviati = []
    pagina = "var classe_id_page = '1'; var gruppo_id_page = '2';"
    url = "https://web.example/agenda"

    def post(indirizzo, **kwargs):
        inviati.append(kwargs["data"])
        risposta = _Risposta(200, "[]", url)
        risposta.headers = {}
        return risposta

    api._session = types.SimpleNamespace(
        get=lambda indirizzo, **kwargs: _Risposta(200, pagina, url), post=post,
    )
    api._headers = lambda **extra: extra
    asyncio.run(api._scarica_eventi("web.example", anno, "1"))
    return inviati[0]


@unittest.skipUnless(hasattr(time, "tzset"), "the host time zone cannot change")
class SchoolYearTimeZoneTests(unittest.TestCase):
    """The host process uses UTC and Home Assistant uses Europe/Rome."""

    # 00:30 in Rome on 1 September is 22:30 UTC on 31 August, and so on
    CASI = (
        (datetime(2026, 9, 1, 0, 30), 2026),
        (datetime(2026, 8, 31, 23, 30), 2025),
    )

    def setUp(self):
        self.addCleanup(time.tzset)
        ambiente = mock.patch.dict(os.environ, {"TZ": "UTC"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        time.tzset()

    def test_current_year_follows_the_home_assistant_date(self):
        for adesso, anno in self.CASI:
            with self.subTest(adesso=adesso), _fuso_locale(adesso):
                self.assertEqual(web._anno_in_corso(), anno)
                self.assertEqual(web._intervallo_anno(None), web._intervallo_anno(anno))

    def test_new_portal_dates_follow_the_home_assistant_date(self):
        for adesso, anno in self.CASI:
            with self.subTest(adesso=adesso), _fuso_locale(adesso):
                self.assertTrue(
                    _indirizzo_v2().endswith(f"/all/{anno}0901/{anno + 1}0831")
                )

    def test_historical_interval_uses_local_midnights(self):
        # 2024-09-01 00:00 and 2025-09-01 00:00 in Rome, both with offset +02:00
        inizio = int(datetime.fromisoformat("2024-08-31T22:00:00+00:00").timestamp())
        fine = int(datetime.fromisoformat("2025-08-31T22:00:00+00:00").timestamp())
        with _fuso_locale():
            self.assertEqual(web._intervallo_anno(2024), (inizio, fine))
            dati = _dati_get_events(2024)
        self.assertEqual((dati["start"], dati["end"]), (inizio, fine))

if __name__ == "__main__":
    unittest.main()
