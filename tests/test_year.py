# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the school year of the data, with made-up accounts, pages and responses.
# The real code runs. Home Assistant and aiohttp are replaced by small stubs.
# Run: python -m unittest discover -s tests
import asyncio
import datetime
import importlib.util
import itertools
import math
import pathlib
import sys
import types
import unittest
from unittest import mock

import test_access_flows as flussi

_DIR = pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "cvv_dashboard"
_PKG = "cvvyear"
NOW = "web.spaggiari.eu"
OLD = "web25.spaggiari.eu"


class _Coordinator:
    """Stands for DataUpdateCoordinator."""

    def __init__(self, hass, logger, **kwargs):
        self.hass = hass
        self.data = None
        self.config_entry = None
        self.last_update_success = True

    async def async_request_refresh(self):
        """As the real class: the first request runs immediately."""
        await self.async_refresh()

    async def async_refresh(self):
        """As the real class: a failed refresh keeps the previous data."""
        try:
            self.data = await self._async_update_data()
        except Exception:
            self.last_update_success = False
        else:
            self.last_update_success = True


class _CoordinatorEntity:
    def __init__(self, coordinator):
        self.coordinator = coordinator


def _modulo(nome, **attributi):
    modulo = types.ModuleType(nome)
    modulo.__dict__.update(attributi)
    return modulo


def _carica():
    dt = _modulo("homeassistant.util.dt", now=lambda: datetime.datetime(2026, 12, 11))
    stub = {
        "aiohttp": _modulo("aiohttp", ClientError=OSError, ClientSession=object),
        "homeassistant": _modulo("homeassistant"),
        "homeassistant.components": _modulo("homeassistant.components"),
        "homeassistant.components.sensor": _modulo(
            "homeassistant.components.sensor", SensorEntity=type("SensorEntity", (), {})
        ),
        "homeassistant.components.http": mock.MagicMock(),
        "homeassistant.components.http.auth": mock.MagicMock(),
        "homeassistant.core": _modulo("homeassistant.core", HomeAssistant=object),
        "homeassistant.exceptions": _modulo(
            "homeassistant.exceptions", ConfigEntryAuthFailed=type("Auth", (Exception,), {})
        ),
        "homeassistant.helpers": _modulo("homeassistant.helpers"),
        "homeassistant.helpers.aiohttp_client": _modulo(
            "homeassistant.helpers.aiohttp_client",
            async_create_clientsession=lambda hass: None,
            async_get_clientsession=lambda hass: None,
        ),
        "homeassistant.helpers.storage": _modulo(
            "homeassistant.helpers.storage", Store=lambda *a, **k: mock.AsyncMock()
        ),
        "homeassistant.helpers.update_coordinator": _modulo(
            "homeassistant.helpers.update_coordinator",
            DataUpdateCoordinator=_Coordinator,
            CoordinatorEntity=_CoordinatorEntity,
            UpdateFailed=type("UpdateFailed", (Exception,), {}),
        ),
        "homeassistant.util": _modulo("homeassistant.util", dt=dt),
        "homeassistant.util.dt": dt,
        _PKG: _modulo(_PKG),
        f"{_PKG}.download": _modulo(f"{_PKG}.download", DOWNLOAD_URL="/download"),
    }
    stub[_PKG].__path__ = [str(_DIR)]
    moduli = {}
    with mock.patch.dict(sys.modules, stub):
        for nome in ("const", "absences", "lessons", "talks", "homeworks", "notes",
                     "api", "web", "first_read", "coordinator", "sensor"):
            spec = importlib.util.spec_from_file_location(f"{_PKG}.{nome}", _DIR / f"{nome}.py")
            modulo = importlib.util.module_from_spec(spec)
            sys.modules[f"{_PKG}.{nome}"] = modulo
            spec.loader.exec_module(modulo)
            moduli[nome] = modulo
    return moduli


_MODULI = _carica()
sensor = _MODULI["sensor"]


def _pagina_voti(voto):
    return (
        '<tr class="riga_materia_componente" sessione="S1" materia_id="1">'
        '<div class="materia_desc">Materia</div>'
        '<td class="registro cella_voto" componente="1" evento_codice="X" evento_id="1">'
        '<span class="voto_data cella_data">23/10</span>'
        f'<div class="cella_div" title="Prova"><p>{voto}</p></div></td></tr>'
    )


def _note(testo):
    return (
        '<table id="sort_table"><tbody><tr><td>Docente</td><td>10-11-2025</td>'
        f"<td>{testo}</td><td>Annotazione</td></tr></tbody></table>"
    )


def _assenze(giorno):
    return {"events": [{"evtCode": "ABA0", "evtDate": giorno, "isJustified": False}]}


def _voto_rest(giorno, voto):
    return {"evtDate": giorno, "subjectDesc": "Materia", "periodDesc": "Primo periodo",
            "decimalValue": voto}


def _risposte():
    """Both servers answer. The current year has no grade. The previous year has data."""
    return {
        (NOW, "grades"): (200, {"grades": []}),
        (NOW, "didactics"): (200, {"didacticts": []}),
        (NOW, "notes/all"): (200, {}),
        (NOW, "absences/details"): (200, _assenze("2026-10-05")),
        (NOW, "noticeboard"): (200, {"items": [{
            "pubDT": "2026-10-05T08:00:00", "cntTitle": "Avviso", "pubId": 1,
            "readStatus": False,
        }]}),
        (NOW, "agenda"): (200, {"agenda": [{"evtDatetimeBegin": "2026-10-06T08:00:00"}]}),
        (OLD, "grades"): (200, {"grades": []}),
        (OLD, "didactics"): (200, {"didacticts": [{"teacherName": "Old", "folders": []}]}),
        (OLD, "notes/all"): (200, {"NTTE": [{"evtDate": "2025-10-05"}]}),
        (OLD, "absences/details"): (200, _assenze("2025-10-05")),
    }


def _pagine():
    return {
        (NOW, "voti"): "<html></html>",
        (OLD, "voti"): _pagina_voti("7"),
        (OLD, "note"): _note("old note"),
        (OLD, "homework"): [{"id": 1}],
    }


class _Account:
    """Real coordinator and clients. Only the two network methods are fakes."""

    def __init__(self):
        self.risposte = _risposte()
        self.pagine = _pagine()
        self.rest = []
        self.portale = []
        c = _MODULI["coordinator"].CvvDashboardCoordinator(
            types.SimpleNamespace(data={}), "user", "password"
        )
        c.api.token, c.api.token_ap = "t", "ap"
        c.api.student_id, c.api.ident_prefisso = "1", "S"
        c.api.newest_yy, c.api.prev_host = 2026, OLD

        async def get(host, path, token):
            for risorsa in ("grades", "didactics", "notes/all", "absences/details",
                            "noticeboard", "agenda", "lessons"):
                if f"/{risorsa}" in path:
                    self.rest.append((host, risorsa))
                    return self.risposte.get((host, risorsa), (404, {}))
            return 404, {}

        async def sessione(host, storico, azione, label="pagina", *, segna=True):
            self.portale.append((host, label))
            return self.pagine.get((host, label))

        c.api._get = get
        c.web._con_sessione = sessione
        self.coordinator = c

    def aggiorna(self):
        self.rest.clear()
        self.portale.clear()
        self.coordinator.data = asyncio.run(self.coordinator._scarica_dati())
        return self.coordinator.data

    def card(self):
        return sensor.card_data(self.coordinator, "entry")

    def server_chiamati(self):
        return {host for host, _ in self.rest + self.portale}


class AgendaDateTests(unittest.TestCase):
    """The sensor and the card get only the REST events with a real date."""

    def test_mixed_rest_answer(self):
        account = _Account()
        account.risposte[(NOW, "agenda")] = (200, {"agenda": [
            {"evtDatetimeBegin": "2026-10-06T08:00:00"},
            {"evtDatetimeBegin": "2026-11-31T08:00:00"},
            {"evtDatetimeBegin": "abc"},
        ]})
        account.aggiorna()
        attributi = sensor.AgendaSensor(account.coordinator, "entry").extra_state_attributes
        scheda = account.card()["entita"]["agenda"]["attributes"]
        for voci in (attributi["items"], scheda["items"]):
            self.assertEqual([v["inizio"] for v in voci], ["2026-10-06T08:00:00"])


class AgendaRevisionTests(unittest.TestCase):
    """The Agenda revision covers all the Agenda data that the card receives."""

    def setUp(self):
        self.account = _Account()
        # 60 events: the sensor shows the 50 newest, so the first 10 are outside.
        inizio = datetime.datetime(2026, 10, 1, 8)
        self.eventi = [
            {
                "evtDatetimeBegin": (inizio + datetime.timedelta(days=n)).isoformat(),
                "notes": "x" * 200,
            }
            for n in range(60)
        ]

    def _leggi(self):
        self.account.risposte[(NOW, "agenda")] = (200, {"agenda": self.eventi})
        self.account.aggiorna()
        return sensor.AgendaSensor(self.account.coordinator, "entry").extra_state_attributes

    def _cambia(self, modifica):
        """Return the sensor attributes before and after a change of the register."""
        prima = self._leggi()
        modifica()
        dopo = self._leggi()
        return prima, dopo

    def _solo_revisione_agenda(self, prima, dopo):
        self.assertNotEqual(dopo["agenda_revisione"], prima["agenda_revisione"])
        senza = [
            {k: v for k, v in attributi.items() if k != "agenda_revisione"}
            for attributi in (prima, dopo)
        ]
        self.assertEqual(senza[0], senza[1])

    def test_change_outside_the_sensor_items(self):
        self._solo_revisione_agenda(
            *self._cambia(lambda: self.eventi[0].update(authorName="Docente"))
        )

    def test_change_after_the_note_limit(self):
        self._solo_revisione_agenda(
            *self._cambia(lambda: self.eventi[-1].update(notes="x" * 199 + "y"))
        )

    def test_unchanged_data_keeps_the_revision(self):
        prima, dopo = self._cambia(lambda: None)
        self.assertEqual(dopo["agenda_revisione"], prima["agenda_revisione"])
        self.assertRegex(prima["agenda_revisione"], "^[0-9a-f]{64}$")

    def test_new_order_of_events_with_the_same_start(self):
        for evento, materia in zip(self.eventi, ("Prima", "Seconda")):
            evento.update(evtDatetimeBegin="2026-10-01T08:00:00", subjectDesc=materia)

        def scambia():
            self.eventi[0], self.eventi[1] = self.eventi[1], self.eventi[0]

        self._solo_revisione_agenda(*self._cambia(scambia))

    def test_portal_homework_changes_both_revisions(self):
        prima, dopo = self._cambia(lambda: self.eventi[0].update(notes="Verifica"))
        self.assertEqual(dopo["compiti_revisione"], prima["compiti_revisione"])
        self.assertNotEqual(dopo["agenda_revisione"], prima["agenda_revisione"])

        async def leggi_compiti(piani, student_id):
            return {"stato": "ok", "anno": "2026/2027", "compiti": [
                {"evtId": 5, "expiryDate": "2026-10-07", "homeworkDesc": "Test"}
            ]}

        prima = dopo
        self.account.coordinator.web.async_fetch_compiti = leggi_compiti
        dopo = self._leggi()
        self.assertNotEqual(dopo["compiti_revisione"], prima["compiti_revisione"])
        # the Agenda also shows the homework
        self.assertNotEqual(dopo["agenda_revisione"], prima["agenda_revisione"])


class LessonReadTests(unittest.TestCase):
    """A malformed lesson answer is a failed read, not an empty list."""

    BUONA = {"lessons": [{"evtDate": "2026-12-11", "subjectDesc": "Materia"}]}

    def _leggi(self, account, body):
        account.risposte[(NOW, "lessons")] = (200, body)
        return account.aggiorna()

    def _sensore(self, account):
        return sensor.LessonsSensor(account.coordinator, "entry").extra_state_attributes

    def test_malformed_answer_keeps_the_last_good_list(self):
        account = _Account()
        buone = self._leggi(account, self.BUONA)["lezioni"]
        self.assertEqual(len(buone), 1)
        for body in ({"error": "x"}, {"lessons": "x"}, [1], "x"):
            data = self._leggi(account, body)
            self.assertEqual(data["lezioni"], buone, body)
            self.assertEqual(data["lezioni_stato"], "conservato", body)
            attributi = self._sensore(account)
            self.assertEqual((attributi["anno"], attributi["stato"]), (2026, "conservato"))

    def test_answer_without_usable_dates_keeps_the_last_good_list(self):
        account = _Account()
        buone = self._leggi(account, self.BUONA)["lezioni"]
        data = self._leggi(account, {"lessons": [{"evtDate": "2026-02-31"}, {}]})
        self.assertEqual(data["lezioni"], buone)
        self.assertEqual(data["lezioni_stato"], "conservato")
        self.assertEqual(self._sensore(account)["items"], buone)

    def test_mixed_answer_keeps_the_usable_rows(self):
        account = _Account()
        data = self._leggi(account, {"lessons": [
            {"evtDate": "2026-02-31"}, {"evtDate": "20261211"}, {},
        ]})
        self.assertEqual(data["lezioni_stato"], "ok")
        attributi = self._sensore(account)
        self.assertEqual(attributi["totale"], 1)
        self.assertEqual([v["data"] for v in attributi["items"]], ["2026-12-11"])

    def test_valid_empty_list_replaces_the_old_list(self):
        for body in ([], {"lessons": []}):
            account = _Account()
            self._leggi(account, self.BUONA)
            data = self._leggi(account, body)
            self.assertEqual(data["lezioni"], [])
            self.assertEqual(data["lezioni_stato"], "ok")

    def test_change_of_the_data_year_keeps_the_lessons(self):
        account = _Account()
        buone = self._leggi(account, self.BUONA)["lezioni"]
        account.coordinator.data["anno_dati"] = 2025
        self.assertEqual(self._leggi(account, {"error": "x"})["lezioni"], buone)

    def test_lessons_of_another_year_are_not_kept(self):
        account = _Account()
        self._leggi(account, self.BUONA)
        account.coordinator.api.newest_yy = 2027
        self.assertEqual(self._leggi(account, {"error": "x"})["lezioni"], [])


class SavedAgendaTests(unittest.TestCase):
    """A failed web read keeps the last valid agenda."""

    EVENTO = {"id": 1, "start": "2026-10-06T08:00:00", "tipo": "nota"}

    def _account(self):
        account = _Account()
        account.risposte[(NOW, "agenda")] = (200, {"agenda": []})
        account.pagine[(NOW, "agenda")] = [self.EVENTO]
        return account

    def test_failed_web_read_keeps_the_saved_agenda(self):
        account = self._account()
        prima = account.aggiorna()
        del account.pagine[(NOW, "agenda")]
        for _ in range(2):
            dati = account.aggiorna()
            self.assertEqual(dati["agenda_stato"], "conservato")
            for campo in ("agenda", "agenda_anno", "agenda_fonte"):
                self.assertEqual(dati[campo], prima[campo])

    def test_valid_empty_web_read_clears_the_saved_agenda(self):
        account = self._account()
        account.aggiorna()
        account.pagine[(NOW, "agenda")] = []
        account.pagine[(OLD, "agenda")] = []
        dati = account.aggiorna()
        self.assertEqual(dati["agenda_stato"], "ok")
        self.assertEqual(dati["agenda"], [])


class StaleStatusTests(unittest.TestCase):
    """The card data marks Agenda and homework rows that are not current."""

    EVENTO = {"id": 1, "start": "2026-10-06T08:00:00", "tipo": "nota"}
    COMPITO = {"evtId": 5, "expiryDate": "2026-10-07", "homeworkDesc": "Test"}

    def _account(self):
        account = _Account()
        account.risposte[(NOW, "agenda")] = (200, {"agenda": []})
        account.pagine[(NOW, "agenda")] = [self.EVENTO]
        self.compiti = {"stato": "ok", "compiti": [self.COMPITO], "anno": "2026/2027",
                        "fonte": NOW}

        async def leggi_compiti(piani, student_id):
            return self.compiti

        account.coordinator.web.async_fetch_compiti = leggi_compiti
        return account

    def _stati(self, account):
        entita = account.card()["entita"]
        return {chiave: entita[chiave]["attributes"] for chiave in ("agenda", "compiti")}

    def _sensore(self, account):
        return sensor.AgendaSensor(account.coordinator, "entry").extra_state_attributes

    def test_failed_reads_keep_the_rows_and_mark_them(self):
        account = self._account()
        account.aggiorna()
        prima, prima_sensore = self._stati(account), self._sensore(account)
        del account.pagine[(NOW, "agenda")]
        self.compiti = None
        account.aggiorna()
        dopo = self._stati(account)
        for chiave in ("agenda", "compiti"):
            self.assertEqual(prima[chiave]["stato_dati"], "ok", chiave)
            self.assertEqual(dopo[chiave]["stato_dati"], "conservato", chiave)
            for campo in ("items", "anno", "fonte"):
                self.assertEqual(dopo[chiave][campo], prima[chiave][campo], (chiave, campo))
        # only the status changes in the sensor: this change redraws the card
        sensore = self._sensore(account)
        self.assertEqual(
            (prima_sensore["stato_dati"], sensore["stato_dati"]), ("ok", "conservato")
        )
        self.assertEqual(sensore["items"], prima_sensore["items"])

        account.pagine[(NOW, "agenda")] = [self.EVENTO]
        self.compiti = {"stato": "ok", "compiti": [self.COMPITO], "anno": "2026/2027"}
        account.aggiorna()
        self.assertEqual({v["stato_dati"] for v in self._stati(account).values()}, {"ok"})
        self.assertEqual(self._sensore(account)["stato_dati"], "ok")

    def _verifica_stati(self, account, agenda, compiti):
        stati = self._stati(account)
        self.assertEqual(
            (stati["agenda"]["stato_dati"], stati["compiti"]["stato_dati"]), (agenda, compiti)
        )
        self.assertEqual(self._sensore(account)["stato_dati"], agenda)

    def test_partial_homework_keeps_the_valid_rows_and_recovers(self):
        account = self._account()
        account.aggiorna()
        nuovo = dict(self.COMPITO, evtId=6, homeworkDesc="Nuovo")
        self.compiti = dict(self.compiti, stato="errore", compiti=[nuovo])
        # old Agenda rows do not hide the incomplete homework read
        for agenda in ("ok", "conservato"):
            if agenda == "conservato":
                del account.pagine[(NOW, "agenda")]
            account.aggiorna()
            self.assertEqual(account.coordinator.data["agenda_stato"], agenda)
            self._verifica_stati(account, "errore", "errore")
            self.assertEqual(
                [v["note"] for v in self._stati(account)["compiti"]["items"]], ["Nuovo"]
            )
        account.pagine[(NOW, "agenda")] = [self.EVENTO]
        self.compiti = dict(self.compiti, stato="ok")
        account.aggiorna()
        self._verifica_stati(account, "ok", "ok")

    def test_partial_agenda_keeps_the_valid_rows_and_recovers(self):
        account = self._account()
        account.pagine[(NOW, "agenda")] = [self.EVENTO, dict(self.EVENTO, id=2, start="abc")]
        with self.assertLogs(level="WARNING"):
            account.aggiorna()
        self._verifica_stati(account, "errore", "ok")
        self.assertEqual(len(account.coordinator.data["agenda"]), 1)
        account.pagine[(NOW, "agenda")] = [self.EVENTO]
        account.aggiorna()
        self._verifica_stati(account, "ok", "ok")

    def test_removed_agenda_homework_marks_the_homework(self):
        account = self._account()
        compito = dict(self.EVENTO, id=2, start="abc", tipo="compiti")
        account.pagine[(NOW, "agenda")] = [self.EVENTO, compito]
        with self.assertLogs(level="WARNING"):
            account.aggiorna()
        self._verifica_stati(account, "errore", "errore")
        account.pagine[(NOW, "agenda")] = [self.EVENTO]
        account.aggiorna()
        self._verifica_stati(account, "ok", "ok")

    def test_failed_agenda_read_keeps_the_homework_warning(self):
        account = self._account()
        compito = dict(self.EVENTO, id=2, start="abc", tipo="compiti")
        account.pagine[(NOW, "agenda")] = [self.EVENTO, compito]
        with self.assertLogs(level="WARNING"):
            account.aggiorna()
        del account.pagine[(NOW, "agenda")]
        for _ in range(2):
            account.aggiorna()
            self.assertEqual(len(account.coordinator.data["agenda"]), 1)
            self._verifica_stati(account, "conservato", "errore")
        account.pagine[(NOW, "agenda")] = [self.EVENTO]
        account.aggiorna()
        self._verifica_stati(account, "ok", "ok")

    def test_failed_read_keeps_the_homework_warning_without_rows(self):
        account = self._account()
        account.risposte[(NOW, "agenda")] = (200, {"agenda": [None]})
        account.pagine[(NOW, "agenda")] = []
        account.pagine[(OLD, "agenda")] = []
        with self.assertLogs(level="WARNING"):
            account.aggiorna()
        account.risposte[(NOW, "agenda")] = (500, {})
        del account.pagine[(NOW, "agenda")]
        account.aggiorna()
        self._verifica_stati(account, "errore", "errore")

    def test_partial_rest_rows_with_an_empty_web_read(self):
        buona = {"evtCode": "AGNT", "evtDatetimeBegin": "2026-10-09T08:00:00"}
        for righe in ([buona, None], [None]):
            account = self._account()
            account.risposte[(NOW, "agenda")] = (200, {"agenda": righe})
            account.pagine[(NOW, "agenda")] = []
            account.pagine[(OLD, "agenda")] = []
            with self.assertLogs(level="WARNING"):
                account.aggiorna()
            # a removed row of unknown type can be homework
            self._verifica_stati(account, "errore", "errore")
            self.assertEqual(len(account.coordinator.data["agenda"]), len(righe) - 1)
            account.risposte[(NOW, "agenda")] = (200, {"agenda": [buona]})
            account.aggiorna()
            self._verifica_stati(account, "ok", "ok")

    def test_failed_reads_without_saved_rows(self):
        account = self._account()
        del account.pagine[(NOW, "agenda")]
        self.compiti = None
        account.aggiorna()
        for chiave, attributi in self._stati(account).items():
            self.assertEqual((attributi["stato_dati"], attributi["items"]), ("errore", []), chiave)

    def _parziale(self, account):
        """Check current REST rows after a failed web read."""
        for chiave, attributi in self._stati(account).items():
            self.assertEqual(attributi["stato_dati"], "errore", chiave)
        self.assertEqual(
            [item["inizio"] for item in self._stati(account)["agenda"]["items"]],
            ["2026-10-09T08:00:00"],
        )
        self.assertEqual(self._sensore(account)["stato_dati"], "errore")

    def _account_parziale(self):
        account = self._account()
        account.risposte[(NOW, "agenda")] = (200, {"agenda": [
            {"evtCode": "AGHW", "evtDatetimeBegin": "2026-10-09T08:00:00"}
        ]})
        del account.pagine[(NOW, "agenda")]
        self.compiti = None
        return account

    def test_current_rest_rows_with_a_web_failure_are_partial(self):
        account = self._account_parziale()
        account.aggiorna()
        self._parziale(account)
        # after a failed full refresh the same rows are old data
        account.coordinator.last_update_success = False
        for chiave, attributi in self._stati(account).items():
            self.assertEqual(attributi["stato_dati"], "conservato", chiave)

    def test_rows_of_the_previous_year_do_not_complete_the_current_read(self):
        account = self._account_parziale()
        # the portal reads the previous year only when the new year did not start
        account.risposte[(NOW, "grades")] = (422, {})
        account.pagine[(OLD, "agenda")] = [self.EVENTO]
        account.aggiorna()
        self.assertIn((OLD, "agenda"), account.portale)
        self._parziale(account)

    def test_agenda_shows_the_homework_in_date_order(self):
        account = self._account()
        account.aggiorna()
        attributi = self._stati(account)["agenda"]
        self.assertEqual(attributi["stato_dati"], "ok")
        self.assertEqual(
            sorted((v["inizio"][:10], v["tipo"]) for v in attributi["items"]),
            [("2026-10-06", "Verifica"), ("2026-10-07", "Compiti")],
        )
        self.assertEqual(self._sensore(account)["totale"], 2)

    def test_failed_homework_read_marks_the_agenda(self):
        account = self._account()
        self.compiti = None
        account.aggiorna()
        self.assertEqual(account.coordinator.data["agenda_stato"], "ok")
        self.assertEqual(self._stati(account)["agenda"]["stato_dati"], "errore")
        self.assertEqual(self._sensore(account)["stato_dati"], "errore")

    def test_failed_full_refresh_marks_the_saved_rows(self):
        account = self._account()
        account.aggiorna()
        account.coordinator.last_update_success = False
        for chiave, attributi in self._stati(account).items():
            self.assertEqual(attributi["stato_dati"], "conservato", chiave)
            self.assertTrue(attributi["items"], chiave)

    def test_invalid_portal_row_keeps_the_agenda_copy_in_the_card(self):
        account = self._account()
        account.pagine[(NOW, "agenda")] = [
            {"id": 5, "start": "2026-10-08T08:00:00", "tipo": "compiti"}
        ]
        self.compiti["compiti"] = [dict(self.COMPITO, expiryDate="2026-02-31")]
        account.aggiorna()
        self.assertEqual(
            [item["inizio"][:10] for item in self._stati(account)["compiti"]["items"]],
            ["2026-10-08"],
        )

    def test_card_shows_one_copy_of_a_task_from_two_sources(self):
        account = self._account()
        account.pagine[(NOW, "agenda")] = [
            {"id": "90", "start": "2026-10-07T08:00:00", "tipo": "compiti", "title": "Test"}
        ]
        riga = {"expiryDate": "2026-10-07", "homeworkDesc": "Test"}
        self.compiti["compiti"] = [
            dict(riga, evtId=5, homeworkId=90), dict(riga, evtId=6), dict(riga, evtId=7),
        ]
        account.aggiorna()
        self.assertEqual(
            [item["note"] for item in self._stati(account)["compiti"]["items"]],
            ["Test", "Test", "Test"],
        )

    def test_card_shows_one_copy_of_linked_ids(self):
        account = self._account()
        riga = {"expiryDate": "2026-10-07", "homeworkDesc": "Test"}
        self.compiti["compiti"] = [
            dict(riga, evtId=5), dict(riga, homeworkId=90),
            dict(riga, evtId=5, homeworkId=90),
            dict(riga, evtId=True), dict(riga, evtId=True),
        ]
        account.aggiorna()
        self.assertEqual(len(self._stati(account)["compiti"]["items"]), 3)

    def test_failed_agenda_read_keeps_the_homework_that_it_does_not_change(self):
        account = self._account()
        account.pagine[(NOW, "agenda")] = [
            {"id": 5, "start": "2026-10-07T08:00:00", "tipo": "compiti"}
        ]
        account.aggiorna()
        del account.pagine[(NOW, "agenda")]
        account.aggiorna()
        self.assertEqual(self._stati(account)["compiti"]["stato_dati"], "ok")

    def test_failed_agenda_read_marks_the_homework_from_the_agenda(self):
        account = self._account()
        account.pagine[(NOW, "agenda")] = [
            {"id": 2, "start": "2026-10-08T08:00:00", "tipo": "compiti"}
        ]
        account.aggiorna()
        del account.pagine[(NOW, "agenda")]
        account.aggiorna()
        self.assertEqual(self._stati(account)["compiti"]["stato_dati"], "conservato")


class SharedFirstReadTests(unittest.TestCase):
    """Every coordinator of one student and year uses the same tracker."""

    def _coordinator(self, hass, studente="1"):
        c = _MODULI["coordinator"].CvvDashboardCoordinator(hass, "user", "password")
        c.api.student_id = studente
        return c

    def _tracker(self, c, anno):
        data = {"voti": [{"evento_id": "1"}], "voti_fonte": "web", "grades_year": anno}
        asyncio.run(c._segna_prima_lettura(data))
        registro = c.hass.data["cvv_dashboard_prima_lettura"]
        return registro[_MODULI["first_read"].chiave_ambito(c.api.student_id, anno)]

    def test_two_coordinators_share_one_tracker(self):
        hass = types.SimpleNamespace(data={})
        a = self._tracker(self._coordinator(hass), 2026)
        b = self._tracker(self._coordinator(hass), 2026)
        self.assertIs(a, b)

    def test_students_and_years_use_separate_trackers(self):
        hass = types.SimpleNamespace(data={})
        base = self._tracker(self._coordinator(hass), 2026)
        self.assertIsNot(base, self._tracker(self._coordinator(hass), 2025))
        self.assertIsNot(base, self._tracker(self._coordinator(hass, "2"), 2026))

    def test_equal_student_numbers_on_two_servers_use_separate_stores(self):
        hass = types.SimpleNamespace(data={})
        nomi = []

        def archivio(hass, versione, nome):
            nomi.append(nome)
            return mock.AsyncMock()

        identita = []
        with mock.patch.object(_MODULI["coordinator"], "Store", archivio):
            for server in ("web.spaggiari.eu", "web.spaggiari.sm"):
                c = self._coordinator(hass)
                c.api.server = server
                identita.append(c.id_unico)
                asyncio.run(c._segna_prima_lettura(
                    {"voti": [{"evento_id": "1"}], "voti_fonte": "web", "grades_year": 2026}
                ))
        ambito = _MODULI["first_read"].chiave_ambito("1", 2026)
        self.assertEqual(identita, ["1", "1_sm"])
        self.assertEqual(
            nomi,
            [f"cvv_dashboard.first_read_{ambito}", f"cvv_dashboard.first_read_{ambito}_sm"],
        )


class Login422Tests(unittest.TestCase):
    def setUp(self):
        self.hass = types.SimpleNamespace(data={})
        self.modulo = _MODULI["coordinator"]
        self.api = _MODULI["api"]

    def _aggiorna_coord(self, c, ora, errore):
        c.api.async_fetch = mock.AsyncMock(side_effect=errore)
        with mock.patch.object(self.modulo.time, "monotonic", return_value=ora):
            try:
                asyncio.run(c._scarica_dati())
            except self.modulo.ConfigEntryAuthFailed:
                return "password"
            except self.modulo.UpdateFailed:
                return "riprova"
        return "ok"

    def _aggiorna(self, ora, errore, retry_scope="entry-a"):
        """Un aggiornamento con un coordinatore nuovo, come nei tentativi di avvio."""
        c = self.modulo.CvvDashboardCoordinator(
            self.hass, "user", "password", retry_scope=retry_scope
        )
        return self._aggiorna_coord(c, ora, errore)

    def _rifiuto(self, ora, retry_scope="entry-a"):
        return self._aggiorna(
            ora, self.api.CvvDashboardLoginRifiutato("422"), retry_scope
        )

    def test_the_password_is_asked_only_after_a_long_run_of_422(self):
        ore = 3 * 3600
        self.assertEqual(self._rifiuto(100), "riprova")
        self.assertEqual(self._rifiuto(100 + ore - 1), "riprova")
        self.assertEqual(self._rifiuto(100 + ore), "password")
        # After the new password the count starts again.
        self.assertEqual(self._rifiuto(101 + ore), "riprova")

    def test_no_new_login_soon_after_a_422(self):
        c = self.modulo.CvvDashboardCoordinator(
            self.hass, "user", "password", retry_scope="entry-a"
        )
        errore = self.api.CvvDashboardLoginRifiutato("422")
        self.assertEqual(self._aggiorna_coord(c, 100, errore), "riprova")
        # Setup retries come seconds apart, each with a new coordinator.
        for ora in (105, 115, 100 + 25 * 60 - 1):
            with self.subTest(ora=ora):
                self.assertEqual(self._aggiorna(ora, errore), "riprova")
        c = self.modulo.CvvDashboardCoordinator(
            self.hass, "user", "password", retry_scope="entry-a"
        )
        self.assertEqual(self._aggiorna_coord(c, 100 + 25 * 60, errore), "riprova")
        c.api.async_fetch.assert_awaited_once()

    def test_the_pause_does_not_call_the_server(self):
        self.assertEqual(self._rifiuto(100), "riprova")
        c = self.modulo.CvvDashboardCoordinator(
            self.hass, "user", "password", retry_scope="entry-a"
        )
        self.assertEqual(self._aggiorna_coord(c, 110, None), "riprova")
        c.api.async_fetch.assert_not_awaited()

    def test_the_pause_is_per_entry_and_ends_with_the_timer(self):
        self.assertEqual(self._rifiuto(100), "riprova")
        errore = self.api.CvvDashboardAuthError("401")
        self.assertEqual(self._aggiorna(101, errore, "entry-b"), "password")
        self.modulo._rimuovi_timer_422(self.hass, "entry-a")
        self.assertNotIn("cvv_dashboard_ultimo_422", self.hass.data)
        self.assertEqual(self._aggiorna(102, errore), "password")

    def test_another_communication_error_restarts_the_count(self):
        self.assertEqual(self._rifiuto(0), "riprova")
        errore = self.api.CvvDashboardApiError("offline")
        self.assertEqual(self._aggiorna(30 * 60, errore), "riprova")
        self.assertEqual(self._rifiuto(4 * 3600), "riprova")

    def test_temporary_year_coordinator_shares_its_entry_timer(self):
        base = self.modulo.CvvDashboardCoordinator(
            self.hass, "user", "password", retry_scope="entry-a"
        )
        year = self.modulo.CvvDashboardCoordinator(
            self.hass,
            "user",
            "password",
            2025,
            condiviso=base,
            retry_scope="entry-a",
        )
        ore = 3 * 3600
        errore = self.api.CvvDashboardLoginRifiutato("422")
        self.assertEqual(self._aggiorna_coord(base, 100, errore), "riprova")
        self.assertEqual(self._aggiorna_coord(year, 100 + ore, errore), "password")

    def _voce(self, retry_scope):
        """A main coordinator with its entry, and one on-demand year of it."""
        base = self.modulo.CvvDashboardCoordinator(
            self.hass, "user", "password", retry_scope=retry_scope
        )
        base.config_entry = mock.Mock()
        year = self.modulo.CvvDashboardCoordinator(
            self.hass, "user", "password", 2025, condiviso=base,
            retry_scope=retry_scope,
        )
        return base, year

    def _richiesta(self, c, ora, errore):
        """The path of async_refresh: _async_update_data."""
        c.api.async_fetch = mock.AsyncMock(side_effect=errore)
        with mock.patch.object(self.modulo.time, "monotonic", return_value=ora):
            try:
                asyncio.run(c._async_update_data())
            except self.modulo.ConfigEntryAuthFailed:
                return "password"
            except self.modulo.UpdateFailed:
                return "riprova"
        return "ok"

    def test_an_on_demand_year_starts_reauth_for_its_entry_only(self):
        ore = 3 * 3600
        errore = self.api.CvvDashboardLoginRifiutato("422")
        base_a, year_a = self._voce("entry-a")
        base_b, _ = self._voce("entry-b")
        self.assertEqual(self._richiesta(base_a, 100, errore), "riprova")
        self.assertEqual(self._richiesta(base_b, 200, errore), "riprova")
        base_a.config_entry.async_start_reauth.assert_not_called()

        self.assertEqual(self._richiesta(year_a, 100 + ore, errore), "password")

        base_a.config_entry.async_start_reauth.assert_called_once_with(self.hass)
        base_b.config_entry.async_start_reauth.assert_not_called()
        self.assertEqual(
            self.hass.data["cvv_dashboard_primo_422"],
            {"entry-a": 100, "entry-b": 200},
        )
        # The main coordinator sees the same expired deadline. It does not wait again.
        self.assertEqual(self._richiesta(base_a, 101 + ore, errore), "password")

    def test_an_error_of_an_on_demand_year_keeps_the_deadline(self):
        ore = 3 * 3600
        rifiuto = self.api.CvvDashboardLoginRifiutato("422")
        for errore in (self.api.CvvDashboardApiError("offline"), TimeoutError()):
            with self.subTest(errore=type(errore).__name__):
                self.hass.data = {}
                base, year = self._voce("entry-a")
                self.assertEqual(self._richiesta(base, 100, rifiuto), "riprova")
                self.assertEqual(self._richiesta(year, 100 + ore, errore), "riprova")
                self.assertEqual(self._richiesta(base, 101 + ore, rifiuto), "password")
                base.config_entry.async_start_reauth.assert_not_called()

    def test_401_and_403_of_an_on_demand_year_start_reauth(self):
        for status in ("401", "403"):
            with self.subTest(status=status):
                base, year = self._voce("entry-a")
                errore = self.api.CvvDashboardAuthError(status)
                self.assertEqual(self._richiesta(year, 0, errore), "password")
                base.config_entry.async_start_reauth.assert_called_once_with(self.hass)

    def test_entries_with_the_same_credentials_keep_separate_timers(self):
        ore = 3 * 3600
        self.assertEqual(self._rifiuto(100, "entry-a"), "riprova")
        self.assertEqual(self._rifiuto(200, "entry-b"), "riprova")

        errore = self.api.CvvDashboardApiError("offline")
        self.assertEqual(self._aggiorna(30 * 60, errore, "entry-a"), "riprova")
        self.assertEqual(self._rifiuto(100 + ore, "entry-a"), "riprova")
        self.assertEqual(self._rifiuto(200 + ore, "entry-b"), "password")

        timer = self.hass.data["cvv_dashboard_primo_422"]
        self.assertEqual(set(timer), {"entry-a"})
        self.assertNotIn("user", repr(timer))
        self.assertNotIn("password", repr(timer))

    def test_401_and_403_reset_the_timer_for_the_entry(self):
        for status in ("401", "403"):
            with self.subTest(status=status):
                self.hass.data = {}
                self.assertEqual(self._rifiuto(100), "riprova")
                errore = self.api.CvvDashboardAuthError(status)
                self.assertEqual(self._aggiorna(30 * 60, errore), "password")
                self.assertEqual(self._rifiuto(4 * 3600), "riprova")

    def test_removing_an_entry_clears_only_its_timer(self):
        self.assertEqual(self._rifiuto(100, "entry-a"), "riprova")
        self.assertEqual(self._rifiuto(200, "entry-b"), "riprova")

        self.modulo._rimuovi_timer_422(self.hass, "entry-a")
        self.assertEqual(self.hass.data["cvv_dashboard_primo_422"], {"entry-b": 200})
        self.modulo._rimuovi_timer_422(self.hass, "entry-b")
        self.assertNotIn("cvv_dashboard_primo_422", self.hass.data)

    def test_wrong_credentials_ask_the_password_at_once(self):
        errore = self.api.CvvDashboardAuthError("401")
        self.assertEqual(self._aggiorna(0, errore), "password")


class NoGradeTests(unittest.TestCase):
    def test_a_started_year_without_grades_keeps_the_current_year(self):
        account = _Account()
        data = account.aggiorna()
        card = account.card()
        self.assertEqual(card["anno"], 2026)
        self.assertEqual(account.server_chiamati(), {NOW})
        self.assertEqual(card["entita"]["voti"]["state"], 0)
        self.assertIsNone(card["entita"]["media"]["state"])
        for nome in ("bacheca", "assenze", "agenda"):
            self.assertEqual(len(card["entita"][nome]["attributes"]["items"]), 1, nome)
        self.assertEqual(data["grades_year"], 2026)


class FailedRequestTests(unittest.TestCase):
    RISORSE = ("grades", "didactics", "notes/all", "absences/details")

    def test_a_failed_request_never_reads_the_previous_year(self):
        for stato in (None, 408, 429, 500, 503):
            with self.subTest(stato=stato):
                account = _Account()
                for risorsa in self.RISORSE:
                    account.risposte[(NOW, risorsa)] = (stato, "")
                account.aggiorna()
                self.assertEqual(account.server_chiamati(), {NOW})
                self.assertEqual(account.card()["anno"], 2026)

    def test_a_failed_request_keeps_the_last_good_data(self):
        account = _Account()
        account.pagine[(NOW, "voti")] = _pagina_voti("8")
        prima = account.aggiorna()
        for risorsa in self.RISORSE:
            account.risposte[(NOW, risorsa)] = (503, "")
        account.pagine = {}
        dopo = account.aggiorna()
        for chiave in ("voti", "grades_year", "assenze", "noticeboard"):
            self.assertEqual(dopo[chiave], prima[chiave], chiave)

    def test_a_failed_portal_page_does_not_read_the_previous_year(self):
        account = _Account()
        account.pagine.pop((NOW, "voti"))
        data = account.aggiorna()
        self.assertNotIn(OLD, account.server_chiamati())
        self.assertFalse(data.get("voti"))
        self.assertFalse(data.get("note_web"))
        self.assertFalse(data.get("compiti"))


class NoticeboardStateTests(unittest.TestCase):
    def _bacheca(self, account):
        return account.card()["entita"]["bacheca"]

    def test_a_malformed_item_keeps_the_last_good_list_and_other_data(self):
        buona = {"pubDT": "2026-10-07T08:00:00", "cntTitle": "Nuovo", "pubId": 2}
        for voci in (
            [None], ["testo"], [7], [[]], [buona, None],
            # also after the notices that get a text
            [dict(buona) for _ in range(31)] + [None],
            [{**buona, "pubDT": 20261007}], [{**buona, "cntTitle": 7}],
            [{**buona, "attachments": "x"}], [{**buona, "attachments": {}}],
            [{**buona, "attachments": [None]}],
        ):
            with self.subTest(voci=voci[-2:]):
                account = _Account()
                account.aggiorna()
                account.pagine[(NOW, "voti")] = _pagina_voti("8")
                account.risposte[(NOW, "noticeboard")] = (200, {"items": voci})
                data = account.aggiorna()
                bacheca = self._bacheca(account)
                self.assertTrue(data["voti"])
                self.assertEqual(data["noticeboard_stato"], "conservato")
                self.assertEqual([c["pubId"] for c in data["noticeboard"]], [1])
                self.assertEqual(bacheca["state"], 1)
                self.assertTrue(bacheca["attributes"]["obsoleto"])

    def test_a_malformed_first_answer_is_marked_and_a_valid_one_replaces_it(self):
        account = _Account()
        account.risposte[(NOW, "noticeboard")] = (200, {"items": [None]})
        account.aggiorna()
        self.assertEqual(self._bacheca(account)["attributes"]["stato_dati"], "errore")
        account.risposte[(NOW, "noticeboard")] = (200, {"items": [{
            "pubId": 2, "pubDT": "2026-10-07T08:00:00",
        }]})
        account.aggiorna()
        bacheca = self._bacheca(account)
        self.assertEqual([i["pub_id"] for i in bacheca["attributes"]["items"]], [2])
        self.assertFalse(bacheca["attributes"]["obsoleto"])

    def test_null_fields_of_a_notice_are_valid(self):
        account = _Account()
        account.risposte[(NOW, "noticeboard")] = (200, {"items": [
            {"pubId": 2, "pubDT": "2026-10-07T08:00:00", "cntTitle": None, "attachments": None},
            {"pubId": 3, "pubDT": None},
        ]})
        data = account.aggiorna()
        bacheca = self._bacheca(account)
        self.assertEqual(data["noticeboard_stato"], "ok")
        self.assertEqual(len(data["noticeboard"]), 2)
        self.assertEqual(bacheca["attributes"]["items"][0]["allegati"], [])

    def test_a_noticeboard_without_answer_does_not_stop_the_other_data(self):
        account = _Account()
        account.pagine[(NOW, "voti")] = _pagina_voti("8")
        get = account.coordinator.api._get

        async def lento(host, path, token):
            if path.endswith("/noticeboard"):
                await asyncio.sleep(60)
            return await get(host, path, token)

        account.coordinator.api._get = lento
        with mock.patch.object(_MODULI["api"], "TIMEOUT_BACHECA", 0.01):
            data = account.aggiorna()
        self.assertTrue(data["voti"])
        self.assertTrue(data["assenze"])
        self.assertEqual(data["noticeboard_stato"], "errore")

    def test_a_valid_answer_shows_the_notices_and_the_unread_count(self):
        account = _Account()
        account.aggiorna()
        bacheca = self._bacheca(account)
        self.assertEqual(len(bacheca["attributes"]["items"]), 1)
        self.assertEqual(bacheca["state"], 1)
        self.assertEqual(bacheca["attributes"]["stato_dati"], "ok")
        self.assertFalse(bacheca["attributes"]["obsoleto"])

    def test_the_read_status_is_the_same_for_the_counter_the_list_and_the_post(self):
        stati = {1: {}, 2: {"readStatus": None}, 3: {"readStatus": "false"},
                 4: {"readStatus": False}, 5: {"readStatus": "boh"}, 6: {"readStatus": True}}
        account = _Account()
        account.risposte[(NOW, "noticeboard")] = (200, {"items": [
            {"pubId": numero, "evtCode": "CF", "pubDT": "2026-10-07T08:00:00", **stato}
            for numero, stato in stati.items()
        ]})
        url_chiamati = []

        def post(url, headers=None):
            url_chiamati.append(url)
            return _RispostaDettaglio()

        account.coordinator.api._session = types.SimpleNamespace(post=post)
        account.aggiorna()
        attesi = {1: None, 2: None, 3: False, 4: False, 5: None, 6: True}
        scheda = account.card()["entita"]["bacheca"]
        for bacheca in (self._bacheca(account), scheda):
            self.assertEqual(
                {i["pub_id"]: i["letto"] for i in bacheca["attributes"]["items"]}, attesi
            )
            self.assertEqual(int(bacheca["state"]), 2)
        self.assertEqual(len(url_chiamati), 1)
        self.assertTrue(url_chiamati[0].endswith("/noticeboard/read/CF/6/101"))

    def test_a_notice_text_that_is_not_a_string_does_not_stop_the_card(self):
        for testo in (5, True, ["x"], {"a": "x"}):
            with self.subTest(testo=testo):
                account = _Account()
                account.aggiorna()
                account.risposte[(NOW, "noticeboard")] = (200, {"items": [
                    {"pubId": 2, "pubDT": "2026-10-07T08:00:00", "text": testo},
                ]})
                data = account.aggiorna()
                self.assertEqual(data["noticeboard_stato"], "conservato")
                bacheca = account.card()["entita"]["bacheca"]
                self.assertEqual([i["pub_id"] for i in bacheca["attributes"]["items"]], [1])
                # a value already in memory does not reach len() or the slice
                data["noticeboard"][0]["text"] = testo
                bacheca = account.card()["entita"]["bacheca"]
                self.assertEqual(bacheca["attributes"]["items"][0]["testo"], "")

    def test_a_valid_empty_answer_clears_the_old_notices(self):
        account = _Account()
        account.aggiorna()
        account.risposte[(NOW, "noticeboard")] = (200, {"items": []})
        data = account.aggiorna()
        bacheca = self._bacheca(account)
        self.assertEqual(data["noticeboard"], [])
        self.assertEqual(bacheca["attributes"]["items"], [])
        self.assertEqual(bacheca["state"], 0)
        self.assertFalse(bacheca["attributes"]["obsoleto"])

    def test_a_failed_or_invalid_answer_keeps_the_last_good_list_as_stale(self):
        for risposta in (
            (503, ""), (None, ""), (200, "testo"), (200, {"items": "x"}),
            (200, {"items": None}), (200, {}), (200, {"error": "x"}),
        ):
            with self.subTest(risposta=risposta):
                account = _Account()
                account.aggiorna()
                account.risposte[(NOW, "noticeboard")] = risposta
                data = account.aggiorna()
                bacheca = self._bacheca(account)
                self.assertEqual(data["noticeboard_stato"], "conservato")
                self.assertEqual(len(bacheca["attributes"]["items"]), 1)
                self.assertEqual(bacheca["state"], 1)
                self.assertTrue(bacheca["attributes"]["obsoleto"])
                self.assertEqual(bacheca["attributes"]["stato_dati"], "conservato")

    def test_a_later_valid_answer_replaces_the_retained_list(self):
        account = _Account()
        account.aggiorna()
        account.risposte[(NOW, "noticeboard")] = (503, "")
        account.aggiorna()
        account.risposte[(NOW, "noticeboard")] = (200, {"items": [{
            "pubDT": "2026-10-07T08:00:00", "cntTitle": "Nuovo", "pubId": 2,
            "readStatus": False,
        }, {
            "pubDT": "2026-10-08T08:00:00", "cntTitle": "Altro", "pubId": 3,
            "readStatus": False,
        }]})
        account.aggiorna()
        bacheca = self._bacheca(account)
        self.assertEqual(
            sorted(i["pub_id"] for i in bacheca["attributes"]["items"]), [2, 3]
        )
        self.assertEqual(bacheca["state"], 2)
        self.assertFalse(bacheca["attributes"]["obsoleto"])

    def test_an_answer_of_one_student_does_not_change_another_student(self):
        a, b = _Account(), _Account()
        a.aggiorna()
        b.aggiorna()
        a.risposte[(NOW, "noticeboard")] = (200, {"items": []})
        a.aggiorna()
        self.assertEqual(self._bacheca(a)["attributes"]["items"], [])
        self.assertEqual(len(self._bacheca(b)["attributes"]["items"]), 1)
        b.risposte[(NOW, "noticeboard")] = (503, "")
        b.aggiorna()
        self.assertEqual(self._bacheca(a)["attributes"]["items"], [])
        self.assertFalse(self._bacheca(a)["attributes"]["obsoleto"])


class _RispostaDettaglio:
    """Answer of the REST notice detail."""

    status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *errore):
        return False

    async def json(self, content_type=None):
        return {"item": {"text": "testo"}}


class YearNotStartedTests(unittest.TestCase):
    def _account(self):
        account = _Account()
        for risorsa in FailedRequestTests.RISORSE:
            account.risposte[(NOW, risorsa)] = (422, {})
        account.risposte[(NOW, "agenda")] = (422, {})
        return account

    def test_the_previous_year_is_the_fallback(self):
        account = self._account()
        data = account.aggiorna()
        card = account.card()
        self.assertEqual(card["anno"], 2025)
        self.assertEqual(data["grades_year"], "2025/2026")
        self.assertEqual(card["entita"]["voti"]["state"], 1)
        self.assertEqual(card["entita"]["voti"]["attributes"]["anno"], "2025/2026")

    def test_data_of_the_previous_year_does_not_stay_after_the_start(self):
        account = self._account()
        account.aggiorna()
        account.risposte = _risposte()
        data = account.aggiorna()
        for chiave in ("voti", "media", "note_web", "compiti"):
            self.assertFalse(data.get(chiave), chiave)
        self.assertEqual(account.card()["anno"], 2026)

    def test_a_later_failure_keeps_the_previous_year(self):
        account = self._account()
        prima = account.aggiorna()
        for risorsa in FailedRequestTests.RISORSE:
            account.risposte[(NOW, risorsa)] = (503, "")
        dopo = account.aggiorna()
        self.assertEqual(dopo["voti"], prima["voti"])
        self.assertEqual(account.card()["anno"], 2025)

    def test_an_invalid_current_answer_keeps_the_previous_year(self):
        for body in ({"grades": [None]}, "<html></html>", {}):
            for portale in (True, False):
                with self.subTest(body=body, portale=portale):
                    account = self._account()
                    vecchio = _voto_rest("2025-10-23", 7)
                    account.risposte[(OLD, "grades")] = (200, {"grades": [vecchio]})
                    if not portale:
                        del account.pagine[(OLD, "voti")]
                    prima = account.aggiorna()
                    self.assertEqual(prima["grades"], [vecchio])
                    account.risposte[(NOW, "grades")] = (200, body)
                    with self.assertLogs(level="WARNING"):
                        dopo = account.aggiorna()
                    self.assertTrue(account.coordinator.api.anno_non_iniziato)
                    self.assertEqual(dopo["grades"], prima["grades"])
                    self.assertEqual(dopo.get("voti"), prima.get("voti"))
                    self.assertEqual(dopo["grades_year"], prima["grades_year"])
                    self.assertEqual(account.card()["anno"], 2025)
                    for risorsa in ("grades", "didactics", "notes/all", "absences/details"):
                        self.assertIn((OLD, risorsa), account.rest)

    def test_an_invalid_current_answer_and_a_failed_fallback_keep_the_data(self):
        account = self._account()
        del account.pagine[(OLD, "voti")]
        vecchio = _voto_rest("2025-10-23", 7)
        account.risposte[(OLD, "grades")] = (200, {"grades": [vecchio]})
        prima = account.aggiorna()
        self.assertEqual(prima["grades"], [vecchio])
        account.risposte[(NOW, "grades")] = (200, {"grades": [None]})
        account.risposte[(OLD, "grades")] = (503, "")
        with self.assertLogs(level="WARNING"):
            dopo = account.aggiorna()
        self.assertEqual(dopo["grades"], prima["grades"])
        self.assertEqual(dopo["grades_year"], prima["grades_year"])
        self.assertEqual(account.card()["anno"], 2025)

    def test_a_valid_current_answer_starts_the_year(self):
        vecchio = _voto_rest("2025-10-23", 7)
        corrente = _voto_rest("2026-10-05", 8)
        # a row of the previous year in the current answer is not on the card
        estraneo = _voto_rest("2025-11-10", 4)
        for righe, date_scheda in (([], []), ([corrente, estraneo], ["2026-10-05"])):
            with self.subTest(righe=righe):
                account = self._account()
                # only the REST answer gives the grades of the previous year
                del account.pagine[(OLD, "voti")]
                account.risposte[(OLD, "grades")] = (200, {"grades": [vecchio]})
                prima = account.aggiorna()
                self.assertEqual(prima["grades"], [vecchio])
                self.assertEqual([h for h, r in account.rest if r == "grades"], [NOW, OLD])
                account.risposte[(NOW, "grades")] = (200, {"grades": righe})
                data = account.aggiorna()
                self.assertFalse(account.coordinator.api.anno_non_iniziato)
                self.assertEqual(data["grades"], righe)
                self.assertEqual(data["grades_stato"], "ok")
                self.assertEqual(data["grades_year"], 2026)
                card = account.card()
                self.assertEqual(card["anno"], 2026)
                voti = card["entita"]["voti"]["attributes"]["items"]
                self.assertEqual([v["data"] for v in voti], date_scheda)
                self.assertEqual([h for h, r in account.rest if r == "grades"], [NOW])
                self.assertNotIn((OLD, "didactics"), account.rest)

    def test_current_portal_grades_set_the_current_year(self):
        account = self._account()
        account.pagine[(NOW, "voti")] = _pagina_voti("8")
        data = account.aggiorna()
        card = account.card()
        self.assertEqual(data["anno_dati"], 2026)
        self.assertEqual(card["anno"], 2026)
        self.assertEqual(card["entita"]["voti"]["state"], 1)

    def test_current_rest_data_sets_the_current_year(self):
        for risorsa, nome in (("absences/details", "assenze"), ("agenda", "agenda")):
            with self.subTest(risorsa=risorsa):
                account = self._account()
                account.risposte[(NOW, risorsa)] = _risposte()[(NOW, risorsa)]
                account.aggiorna()
                card = account.card()
                self.assertEqual(card["anno"], 2026)
                self.assertEqual(len(card["entita"][nome]["attributes"]["items"]), 1)

    def test_an_empty_current_answer_keeps_the_previous_year(self):
        account = self._account()
        account.pagine[(NOW, "homework")] = []
        account.aggiorna()
        self.assertEqual(account.card()["anno"], 2025)

    def test_a_later_failure_keeps_the_current_data(self):
        account = self._account()
        account.pagine[(NOW, "voti")] = _pagina_voti("8")
        prima = account.aggiorna()
        account.pagine.pop((NOW, "voti"))
        dopo = account.aggiorna()
        self.assertNotIn((OLD, "voti"), account.portale)
        self.assertNotIn((OLD, "grades"), account.rest)
        self.assertEqual(dopo["voti"], prima["voti"])
        self.assertEqual(dopo["grades_year"], "2026/2027")
        self.assertEqual(account.card()["anno"], 2026)

    def test_a_started_year_stays_after_a_later_rejection(self):
        account = _Account()
        account.pagine[(NOW, "voti")] = _pagina_voti("8")
        prima = account.aggiorna()
        self.assertEqual(prima["anno_dati"], 2026)
        for risorsa in FailedRequestTests.RISORSE + ("agenda",):
            account.risposte[(NOW, risorsa)] = (422, {})
        account.pagine.pop((NOW, "voti"))
        dopo = account.aggiorna()
        self.assertEqual(dopo["anno_dati"], 2026)
        self.assertEqual(dopo["voti"], prima["voti"])
        self.assertEqual(account.card()["anno"], 2026)


class RestGradeEvidenceTests(unittest.TestCase):
    """A valid REST grade of the current year keeps that year after a 422."""

    def _account(self):
        account = YearNotStartedTests._account(self)
        # the portal gives no grade page for the current year
        account.pagine.pop((NOW, "voti"), None)
        self.assertEqual(account.aggiorna()["anno_dati"], 2025)
        return account

    def _rifiuto_dopo(self, riga):
        account = self._account()
        account.risposte[(NOW, "grades")] = (200, {"grades": [riga]})
        account.aggiorna()
        account.risposte[(NOW, "grades")] = (422, {})
        return account, account.aggiorna()

    def test_a_valid_current_grade_prevents_the_fallback(self):
        etichetta = {"evtDate": "2026-10-05", "displayValue": "ottimo"}
        for riga in (
            _voto_rest("2026-09-01", 8), _voto_rest("2027-08-31", 8), etichetta,
        ):
            with self.subTest(riga=riga):
                account, data = self._rifiuto_dopo(riga)
                self.assertEqual(data["anno_dati"], 2026)
                self.assertEqual(data["grades"], [riga])
                self.assertEqual(data["grades_year"], 2026)
                self.assertEqual(data["voti_stato"], "conservato")
                card = account.card()
                self.assertEqual(card["anno"], 2026)
                voti = card["entita"]["voti"]["attributes"]["items"]
                self.assertEqual([v["data"] for v in voti], [riga["evtDate"]])
                for risorsa in FailedRequestTests.RISORSE:
                    self.assertNotIn((OLD, risorsa), account.rest)

    def test_a_row_without_a_current_date_and_grade_is_no_proof(self):
        for riga in (
            _voto_rest("2025-10-23", 7),
            _voto_rest("2026-08-31", 7),
            _voto_rest("2027-09-01", 7),
            _voto_rest(None, 7),
            _voto_rest("", 7),
            _voto_rest("2026-13-01", 7),
            _voto_rest("2026-10-05", None),
            _voto_rest("2026-10-05", "abc"),
            _voto_rest("2026-10-05", True),
            {"evtDate": "2026-10-05", "displayValue": "  "},
        ):
            with self.subTest(riga=riga):
                account, data = self._rifiuto_dopo(riga)
                self.assertIsNone(account.coordinator.api.anno_con_dati)
                self.assertEqual(data["anno_dati"], 2025)
                self.assertEqual(account.card()["anno"], 2025)
                self.assertIn((OLD, "grades"), account.rest)


class SectionYearTests(unittest.TestCase):
    """A section of the previous year does not stay under the current year."""

    def _fallback(self):
        account = YearNotStartedTests._account(self)
        account.risposte[(OLD, "grades")] = (
            200, {"grades": [_voto_rest("2025-10-23", 7)]}
        )
        self.assertTrue(account.aggiorna()["grades"])
        self.assertEqual(account.card()["anno"], 2025)
        return account

    def _voti_del_sensore(self, account):
        return sensor.GradesSensor(account.coordinator, "entry").extra_state_attributes

    def test_current_data_removes_the_grades_of_the_previous_year(self):
        for risorsa, errore in (
            ("agenda", 422), ("agenda", 503), ("absences/details", 422),
        ):
            with self.subTest(risorsa=risorsa, errore=errore):
                account = self._fallback()
                account.risposte[(NOW, "grades")] = (errore, {})
                account.risposte[(NOW, risorsa)] = _risposte()[(NOW, risorsa)]
                # the second update must not bring back the retained data
                for _ in range(2):
                    data = account.aggiorna()
                    self.assertEqual(data["anno_dati"], 2026)
                    for chiave in ("voti", "grades", "media", "note_web", "compiti",
                                   "didactics"):
                        self.assertFalse(data.get(chiave), chiave)
                    attributi = self._voti_del_sensore(account)
                    self.assertEqual(attributi["anno"], "2026/2027")
                    self.assertEqual(attributi["items"], [])
                    card = account.card()
                    self.assertEqual(card["anno"], 2026)
                    self.assertEqual(card["entita"]["voti"]["state"], 0)

    def test_the_selected_previous_year_has_only_its_data(self):
        account = self._fallback()
        account.risposte[(NOW, "agenda")] = _risposte()[(NOW, "agenda")]
        account.aggiorna()
        base = account.coordinator
        passato = _MODULI["coordinator"].CvvDashboardCoordinator(
            base.hass, "user", "password", 2025, condiviso=base
        )
        passato.api._get = base.api._get
        account.rest.clear()
        account.portale.clear()
        passato.data = asyncio.run(passato._scarica_dati())
        # the noticeboard is global: it is always on the current server
        self.assertEqual(
            {host for host, risorsa in account.rest if risorsa != "noticeboard"}, {OLD}
        )
        self.assertEqual({host for host, _ in account.portale}, {OLD})
        card = sensor.card_data(passato, "entry:2025")
        self.assertEqual(card["anno"], 2025)
        self.assertEqual(card["entita"]["bacheca"]["attributes"]["anno_inizio"], 2025)
        voti = card["entita"]["voti"]["attributes"]["items"]
        self.assertEqual([v["data"] for v in voti], ["2025-10-23"])
        self.assertEqual(card["entita"]["agenda"]["attributes"]["items"], [])
        corrente = account.card()
        self.assertEqual(corrente["anno"], 2026)
        self.assertEqual(corrente["entita"]["bacheca"]["attributes"]["anno_inizio"], 2026)
        self.assertEqual(corrente["entita"]["voti"]["attributes"]["items"], [])
        self.assertEqual(len(corrente["entita"]["agenda"]["attributes"]["items"]), 1)


class NoticeDetailUpdateTests(unittest.TestCase):
    """A malformed notice detail does not stop the update."""

    def test_other_notice_and_other_sections_still_update(self):
        account = _Account()
        account.risposte[(NOW, "noticeboard")] = (200, {"items": [
            {"pubDT": "2026-10-05T08:00:00", "cntTitle": titolo, "pubId": numero,
             "readStatus": True}
            for numero, titolo in enumerate(("Uno", "Due"), 1)
        ]})
        corpi = {"1": {"item": "private"}, "2": {"item": {"text": "testo"}}}

        def post(url, headers=None):
            risposta = _RispostaPortale("")
            risposta.json = mock.AsyncMock(return_value=corpi[url.split("/")[-2]])
            return risposta

        account.coordinator.api._session = types.SimpleNamespace(post=post)
        data = account.aggiorna()
        self.assertEqual(
            [(c["cntTitle"], c.get("text")) for c in data["noticeboard"]],
            [("Uno", None), ("Due", "testo")],
        )
        self.assertEqual(data["noticeboard_stato"], "ok")
        self.assertEqual(data["assenze_stato"], "ok")
        self.assertEqual(len(data["assenze"]), 1)


class AbsenceStateTests(unittest.TestCase):
    CHIAVE = (NOW, "absences/details")

    def _attributi(self, account):
        return account.card()["entita"]["assenze"]["attributes"]

    def test_a_valid_list_and_a_valid_empty_list_are_ok(self):
        account = _Account()
        data = account.aggiorna()
        self.assertEqual(data["assenze_stato"], "ok")
        attributi = self._attributi(account)
        self.assertEqual(attributi["stato_dati"], "ok")
        self.assertEqual(attributi["anno"], 2026)
        self.assertEqual(len(attributi["items"]), 1)
        account.risposte[self.CHIAVE] = (200, {"events": []})
        data = account.aggiorna()
        self.assertEqual(data["assenze_stato"], "ok")
        self.assertEqual(data["assenze"], [])

    def test_an_invalid_answer_is_an_error_and_not_an_empty_list(self):
        for corpo in (
            "<html>login</html>", {}, {"error": "x"}, {"events": "x"}, 5,
            {"events": [None]}, {"events": [{}]},
        ):
            with self.subTest(corpo=corpo):
                account = _Account()
                account.risposte[self.CHIAVE] = (200, corpo)
                data = account.aggiorna()
                self.assertEqual(data["assenze_stato"], "errore")
                self.assertEqual(self._attributi(account)["stato_dati"], "errore")

    def test_a_failed_request_is_an_error(self):
        for stato in (None, 500, 401):
            with self.subTest(stato=stato):
                account = _Account()
                account.risposte[self.CHIAVE] = (stato, "")
                self.assertEqual(account.aggiorna()["assenze_stato"], "errore")

    def test_an_invalid_answer_keeps_the_last_good_list_of_the_same_year(self):
        account = _Account()
        prima = account.aggiorna()
        account.risposte[self.CHIAVE] = (200, "<html></html>")
        dopo = account.aggiorna()
        self.assertEqual(dopo["assenze"], prima["assenze"])
        self.assertEqual(dopo["assenze_anno"], 2026)
        attributi = self._attributi(account)
        self.assertEqual(attributi["stato_dati"], "conservato")
        self.assertEqual(len(attributi["items"]), 1)
        # a later valid answer replaces the stale list
        account.risposte[self.CHIAVE] = (200, {"events": []})
        ripreso = account.aggiorna()
        self.assertEqual(ripreso["assenze"], [])
        self.assertEqual(self._attributi(account)["stato_dati"], "ok")

    def test_a_list_of_only_invalid_rows_keeps_the_last_good_list(self):
        account = _Account()
        prima = account.aggiorna()
        account.risposte[self.CHIAVE] = (200, {"events": [None]})
        dopo = account.aggiorna()
        self.assertEqual(dopo["assenze"], prima["assenze"])
        self.assertEqual(self._attributi(account)["stato_dati"], "conservato")

    def test_an_unknown_state_is_counted_apart(self):
        account = _Account()
        account.risposte[self.CHIAVE] = (200, {"events": [
            {"evtDate": "2026-10-05", "isJustified": False},
            {"evtDate": "2026-10-06", "isJustified": "false"},
            {"evtDate": "2026-10-07"},
            {"evtDate": "2026-10-08", "isJustified": True},
        ]})
        account.aggiorna()
        attributi = self._attributi(account)
        self.assertEqual(attributi["totale"], 4)
        self.assertEqual(attributi["da_giustificare"], 1)
        self.assertEqual(attributi["non_confermate"], 2)

    def test_a_list_of_another_year_is_not_kept(self):
        account = _Account()
        account.aggiorna()
        account.coordinator.data["anno_dati"] = 2025
        account.risposte[self.CHIAVE] = (200, "<html></html>")
        dopo = account.aggiorna()
        self.assertEqual(dopo["assenze"], [])


class SelectedYearTests(unittest.TestCase):
    def test_a_selected_year_uses_only_its_server(self):
        account = _Account()
        account.coordinator.anno = account.coordinator.api.anno = 2025
        account.aggiorna()
        self.assertEqual(account.card()["anno"], 2025)
        self.assertIn((OLD, "voti"), account.portale)
        self.assertNotIn((NOW, "voti"), account.portale)

    def _fisso(self, anno):
        account = _Account()
        account.coordinator.anno = account.coordinator.api.anno = anno
        account.coordinator.api.login = mock.AsyncMock()
        return account

    def test_a_confirmed_current_year_uses_the_current_server(self):
        account = self._fisso(2026)
        account.aggiorna()
        self.assertEqual(account.server_chiamati(), {NOW})
        account.coordinator.api.login.assert_not_awaited()

    def test_an_unconfirmed_year_sends_no_data_request(self):
        fallito = _MODULI["coordinator"].UpdateFailed
        for anno, newest in ((2025, None), (2026, None), (2027, 2026)):
            with self.subTest(anno=anno, newest=newest):
                account = self._fisso(anno)
                account.coordinator.api.newest_yy = newest
                with self.assertRaises(fallito):
                    account.aggiorna()
                self.assertEqual(account.server_chiamati(), set())
                # The login reads the portfolio again.
                account.coordinator.api.login.assert_awaited_once()

    def test_a_failed_year_check_keeps_the_data_and_the_first_read_records(self):
        account = self._fisso(2025)
        account.pagine[(OLD, "voti")] = _pagina_voti("7")
        prima = account.aggiorna()
        registro = account.coordinator.hass.data["cvv_dashboard_prima_lettura"]
        tracker = dict(registro)
        data_voto = prima["voti"][0]["data"]
        account.coordinator.api.newest_yy = None
        with mock.patch.object(
            _MODULI["first_read"].PrimaLettura, "async_aggiorna"
        ) as aggiorna:
            with self.assertRaises(_MODULI["coordinator"].UpdateFailed):
                account.aggiorna()
        aggiorna.assert_not_called()
        self.assertEqual(registro, tracker)
        self.assertIs(account.coordinator.data, prima)
        self.assertEqual(account.coordinator.data["voti"][0]["data"], data_voto)

    def test_a_later_portfolio_answer_makes_the_year_available(self):
        account = self._fisso(2025)
        api = account.coordinator.api
        api.newest_yy = None

        async def login():
            api.newest_yy = 2026

        api.login = login
        account.aggiorna()
        self.assertEqual(account.server_chiamati(), {OLD, NOW})
        self.assertNotIn((NOW, "voti"), account.portale)


class HistoricalYearCacheTests(unittest.TestCase):
    """Cache and retry of a school year that the card loads on demand."""

    def setUp(self):
        self.modulo = _MODULI["coordinator"]
        sorgente = (_DIR / "__init__.py").read_text(encoding="utf-8")
        inizio = sorgente.index("class _ErroreAnnoTemporaneo(")
        fine = sorgente.index("@websocket_api.websocket_command(", inizio)
        spazio = {
            "asyncio": asyncio,
            "math": math,
            "time": self.modulo.time,
            "DOMAIN": "cvv_dashboard",
            "CACHE_ANNO_SECONDI": 1800,
            "ATTESA_DOPO_ERRORE": _MODULI["const"].ATTESA_DOPO_ERRORE,
            "HomeAssistant": object,
            "HomeAssistantError": RuntimeError,
            "CvvDashboardCoordinator": self.modulo.CvvDashboardCoordinator,
        }
        exec(sorgente[inizio:fine], spazio)
        self.carica = spazio["_coordinatore_anno"]
        self.temporaneo = spazio["_ErroreAnnoTemporaneo"]
        self.scadenza = spazio["_scadenza_cache"]
        self.hass = types.SimpleNamespace(data={"cvv_dashboard": {}})
        self.base = self.modulo.CvvDashboardCoordinator(self.hass, "user", "password")
        self.base.api.anni_disponibili = lambda: [2025]
        self.scarica = mock.AsyncMock(return_value={"noticeboard": []})
        patch = mock.patch.object(
            self.modulo.CvvDashboardCoordinator, "_scarica_dati", self.scarica
        )
        patch.start()
        self.addCleanup(patch.stop)

    def _richiesta(self, ora):
        with mock.patch.object(self.modulo.time, "monotonic", return_value=ora):
            _, coordinatore = asyncio.run(self.carica(self.hass, "entry", self.base, 2025))
            return sensor.card_data(coordinatore, "entry:2025")["aggiornamento"]

    def _guasto(self):
        self.scarica.side_effect = self.modulo.UpdateFailed("offline")

    def _recupero(self):
        self.scarica.side_effect = None

    def test_first_load_failure_waits_and_then_retries(self):
        self._guasto()
        for ora in (1000, 1001, 1299):
            with self.assertRaises(RuntimeError):
                self._richiesta(ora)
        self.assertEqual(self.scarica.await_count, 1)
        self._recupero()
        self.assertEqual(self._richiesta(1300)["stato"], "ok")
        self.assertEqual(self.scarica.await_count, 2)

    def test_temporary_failure_gives_the_remaining_pause(self):
        self._guasto()
        for ora, resto in ((1000, 300), (1100, 200), (1299, 1)):
            with self.assertRaises(self.temporaneo) as errore:
                self._richiesta(ora)
            self.assertEqual(errore.exception.riprova_tra, resto)
        self.assertEqual(self.scarica.await_count, 1)

    def test_unsupported_year_is_not_a_temporary_failure(self):
        self.base.api.anni_disponibili = lambda: [2024]
        with self.assertRaises(RuntimeError) as errore:
            self._richiesta(1000)
        self.assertNotIsInstance(errore.exception, self.temporaneo)
        self.scarica.assert_not_awaited()

    def test_unknown_list_of_years_is_a_temporary_failure(self):
        self.base.api.anni_disponibili = lambda: []
        with self.assertRaises(self.temporaneo) as errore:
            self._richiesta(1000)
        self.assertEqual(errore.exception.riprova_tra, 300)
        self.scarica.assert_not_awaited()

    def test_refused_password_is_not_a_temporary_failure(self):
        self.scarica.side_effect = self.modulo.ConfigEntryAuthFailed("password")
        for ora in (1000, 1001):
            with self.assertRaises(RuntimeError) as errore:
                self._richiesta(ora)
            self.assertNotIsInstance(errore.exception, self.temporaneo)
        self.assertEqual(self.scarica.await_count, 1)

    def test_failed_refresh_marks_the_cache_and_uses_the_backoff(self):
        ok = self._richiesta(1000)
        self.assertEqual((ok["stato"], ok["riprova_tra"]), ("ok", 0))
        self._richiesta(2799)
        self.assertEqual(self.scarica.await_count, 1)
        self._guasto()
        stato = self._richiesta(2800)
        self.assertEqual((stato["stato"], stato["riprova_tra"]), ("errore", 300))
        self.assertEqual(stato["ultimo"], ok["ultimo"])
        stato = self._richiesta(2900)
        self.assertEqual((stato["stato"], stato["riprova_tra"]), ("errore", 200))
        self.assertEqual(self.scarica.await_count, 2)
        self.assertEqual(self._richiesta(3100)["riprova_tra"], 300)
        self.assertEqual(self.scarica.await_count, 3)

    def test_later_success_clears_the_error_and_renews_the_cache(self):
        self._richiesta(1000)
        self._guasto()
        self._richiesta(2800)
        self._recupero()
        stato = self._richiesta(3100)
        self.assertEqual((stato["stato"], stato["riprova_tra"]), ("ok", 0))
        self._richiesta(3200)
        self.assertEqual(self.scarica.await_count, 3)

    def test_failed_manual_refresh_is_not_shown_as_current(self):
        """The service refreshes the coordinator without the cache function."""
        self._richiesta(1000)
        self._guasto()
        coordinatore = self.hass.data["cvv_dashboard"]["_anni"]["entry:2025"]["coord"]
        with mock.patch.object(self.modulo.time, "monotonic", return_value=1100):
            asyncio.run(coordinatore.async_refresh())
        # a note or a notice that the user reads sets this flag again
        coordinatore.last_update_success = True
        self.assertEqual(self._richiesta(1200)["stato"], "errore")
        self.assertEqual(self.scarica.await_count, 2)

    def _scadenza(self, ora):
        coordinatore = self.hass.data["cvv_dashboard"]["_anni"]["entry:2025"]["coord"]
        with mock.patch.object(self.modulo.time, "monotonic", return_value=ora):
            return self.scadenza(coordinatore)

    def test_cache_expiry_counts_down_from_the_successful_read(self):
        self._richiesta(1000)
        for ora, resto in ((1000, 1800), (2799, 1), (2799.5, 1), (2800, 0), (3000, 0)):
            with self.subTest(ora=ora):
                self.assertEqual(self._scadenza(ora), resto)
        self._richiesta(2800)
        self.assertEqual(self.scarica.await_count, 2)
        self.assertEqual(self._scadenza(2800), 1800)

    def test_failed_refresh_has_no_cache_expiry(self):
        self._richiesta(1000)
        self._guasto()
        self._richiesta(2800)
        self.assertIsNone(self._scadenza(2800))

    def test_cards_that_ask_together_at_expiry_read_the_register_once(self):
        self._richiesta(1000)

        async def insieme():
            await asyncio.gather(
                *(self.carica(self.hass, "entry", self.base, 2025) for _ in range(3))
            )

        with mock.patch.object(self.modulo.time, "monotonic", return_value=2800):
            asyncio.run(insieme())
        self.assertEqual(self.scarica.await_count, 2)


class HistoricalYearServiceTests(unittest.TestCase):
    """The update action for a school year on demand, with the real selection."""

    def setUp(self):
        coordinator = _MODULI["coordinator"]
        self.modulo = flussi._MODULI["__init__"]
        self.hass, _ = flussi._prepara()
        self.hass.data = {"cvv_dashboard": {}}
        base = coordinator.CvvDashboardCoordinator(self.hass, "user", "password")
        base.api.anni_disponibili = lambda: [2025]
        self.hass.data["cvv_dashboard"]["entry"] = base
        self.scarica = mock.AsyncMock(return_value={"noticeboard": []})
        for patch in (
            mock.patch.object(coordinator.CvvDashboardCoordinator, "_scarica_dati", self.scarica),
            mock.patch.object(
                self.modulo, "CvvDashboardCoordinator", coordinator.CvvDashboardCoordinator
            ),
            mock.patch.object(self.modulo, "anno_effettivo", return_value=2026),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.modulo._registra_servizi(self.hass)
        self.chiamata = flussi._Chiamata({"entry_id": "entry", "anno": 2025}, None)

    def _aggiorna(self, ora):
        """Run one action and return the number of downloads that it started."""
        prima = self.scarica.await_count
        with mock.patch.object(_MODULI["coordinator"].time, "monotonic", return_value=ora):
            asyncio.run(self.hass.servizi["aggiorna"](self.chiamata))
        return self.scarica.await_count - prima

    def _guasto(self):
        self.scarica.side_effect = _MODULI["coordinator"].UpdateFailed("offline")

    def test_empty_cache_downloads_once(self):
        self.assertEqual(self._aggiorna(1000), 1)

    def test_zero_or_two_matches_load_the_year_but_confirm_no_read(self):
        riga = {"pubId": "100", "evtCode": "CF", "pubDT": "2025-10-01", "readStatus": False}
        lettura = mock.AsyncMock()
        classe = type(self.hass.data["cvv_dashboard"]["entry"].api)
        chiamata = flussi._Chiamata({"entry_id": "entry", "anno": 2025, "pub_id": "100"}, None)
        for righe in ([], [riga, dict(riga, evtCode="AL")]):
            with self.subTest(righe=len(righe)):
                self.hass.data["cvv_dashboard"].pop("_anni", None)
                self.scarica.reset_mock()
                self.scarica.return_value = {"noticeboard": righe}
                with mock.patch.object(classe, "leggi_comunicazione", lettura):
                    with self.assertRaises(flussi._HAError):
                        asyncio.run(self.hass.servizi["leggi_comunicazione"](chiamata))
                self.scarica.assert_awaited_once()
                lettura.assert_not_awaited()
                self.assertFalse(any(v["readStatus"] for v in righe))

    def test_fresh_and_expired_cache_download_once_for_each_action(self):
        self._aggiorna(1000)
        self.assertEqual(self._aggiorna(1100), 1)
        self.assertEqual(self._aggiorna(5000), 1)

    def test_failed_first_load_waits_for_the_backoff(self):
        self._guasto()
        for ora, scaricati in ((1000, 1), (1001, 0), (1299, 0), (1300, 1)):
            with self.subTest(ora=ora):
                prima = self.scarica.await_count
                with self.assertRaises(flussi._HAError):
                    self._aggiorna(ora)
                self.assertEqual(self.scarica.await_count - prima, scaricati)

    def test_failed_refresh_of_cached_data_waits_for_the_backoff(self):
        for ora in (1100, 5000):  # fresh cache, expired cache
            with self.subTest(ora=ora):
                self.hass.data["cvv_dashboard"].pop("_anni", None)
                self.scarica.side_effect = None
                self._aggiorna(1000)
                self._guasto()
                self.assertEqual(self._aggiorna(ora), 1)
                self.assertEqual(self._aggiorna(ora + 1), 0)
                self.assertEqual(self._aggiorna(ora + 299), 0)
                self.assertEqual(self._aggiorna(ora + 300), 1)

    def test_actions_at_the_same_time_share_one_download(self):
        self._aggiorna(1000)

        async def lenta():
            await asyncio.sleep(0)
            return {"noticeboard": []}

        async def due():
            servizio = self.hass.servizi["aggiorna"]
            await asyncio.gather(servizio(self.chiamata), servizio(self.chiamata))

        self.scarica.side_effect = lenta
        orologio = itertools.count(2000)
        with mock.patch.object(
            _MODULI["coordinator"].time, "monotonic", lambda: next(orologio)
        ):
            asyncio.run(due())
        self.assertEqual(self.scarica.await_count, 2)


class _RispostaPortale:
    """One noticeboard answer of the portal."""

    status = 200

    def __init__(self, testo):
        self.testo = testo

    async def __aenter__(self):
        return self

    async def __aexit__(self, *errore):
        return False

    async def json(self, content_type=None):
        return {"msg_new": [{"titolo": "Avviso", "testo": self.testo}]}


class NoticeTextYearTests(unittest.TestCase):
    """Two years have a notice with the same title. Each server has its own text."""

    def _carica_testi(self, anno, server_attivi=(NOW, OLD), date=("2025-10-05", "2026-10-05"),
                      anno_dati=None, titoli=("Avviso", "Avviso")):
        coordinator = _Account().coordinator
        coordinator.anno = coordinator.api.anno = anno
        coordinator.data = {"noticeboard": [
            {"pubId": numero, "cntTitle": titolo, "pubDT": f"{data}T08:00:00", "readStatus": False}
            for numero, (titolo, data) in enumerate(zip(titoli, date), 1)
        ]}
        if anno_dati is not None:
            coordinator.data["anno_dati"] = anno_dati
        coordinator.async_set_updated_data = mock.Mock()
        richieste = []

        def post(url, data, headers):
            richieste.append((url, data["action"], headers["Referer"]))
            return _RispostaPortale(f"text of {url.split('/')[2]}")

        async def sessione(host, storico, azione, label="pagina", *, segna=True):
            self.assertEqual(storico, host == OLD)
            self.assertTrue(coordinator._lock.locked())
            return await azione() if host in server_attivi else None

        coordinator.web._session = types.SimpleNamespace(post=post)
        coordinator.web._con_sessione = sessione
        completate = asyncio.run(coordinator.async_testi_bacheca())["completate"]
        comunicazioni = coordinator.data["noticeboard"]
        self.assertEqual([c["readStatus"] for c in comunicazioni], [False, False])
        return completate, [c.get("text") for c in comunicazioni], richieste

    def _richiesta(self, host):
        url = f"https://{host}/sif/app/default/bacheca_personale.php"
        return (url, "get_comunicazioni", url)

    def test_a_past_year_gets_only_its_own_texts(self):
        completate, testi, richieste = self._carica_testi(2025)
        self.assertEqual(completate, 1)
        self.assertEqual(testi, [f"text of {OLD}", None])
        self.assertEqual(richieste, [self._richiesta(OLD)])

    def test_a_past_year_without_answer_does_not_use_the_current_server(self):
        completate, testi, richieste = self._carica_testi(2025, server_attivi=(NOW,))
        self.assertEqual((completate, testi, richieste), (0, [None, None], []))

    def test_no_selected_year_uses_only_the_current_server(self):
        completate, testi, richieste = self._carica_testi(None, titoli=("Avviso", "Altro"))
        self.assertEqual(completate, 1)
        self.assertEqual(testi, [f"text of {NOW}", None])
        self.assertEqual(richieste, [self._richiesta(NOW)])

    def test_a_repeated_title_in_the_selected_year_gets_no_text(self):
        completate, testi, richieste = self._carica_testi(
            2025, date=("2025-10-05", "2025-11-05")
        )
        # No notice can get a text, so there is no portal request.
        self.assertEqual((completate, testi, richieste), (0, [None, None], []))

    def test_automatic_uses_the_shown_current_year(self):
        completate, testi, richieste = self._carica_testi(None, anno_dati=2026)
        self.assertEqual((completate, testi), (1, [None, f"text of {NOW}"]))
        self.assertEqual(richieste, [self._richiesta(NOW)])

    def test_automatic_uses_the_server_of_the_shown_past_year(self):
        completate, testi, richieste = self._carica_testi(None, anno_dati=2025)
        self.assertEqual((completate, testi), (1, [f"text of {OLD}", None]))
        self.assertEqual(richieste, [self._richiesta(OLD)])

    def test_automatic_past_year_without_answer_does_not_use_the_current_server(self):
        completate, testi, richieste = self._carica_testi(
            None, server_attivi=(NOW,), anno_dati=2025
        )
        self.assertEqual((completate, testi, richieste), (0, [None, None], []))

    def test_automatic_repeated_title_in_the_shown_year_gets_no_text(self):
        completate, testi, _ = self._carica_testi(
            None, date=("2025-10-05", "2025-11-05"), anno_dati=2025
        )
        self.assertEqual((completate, testi), (0, [None, None]))


if __name__ == "__main__":
    unittest.main()
