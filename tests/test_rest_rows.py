# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of malformed REST rows in Grades and Agenda, with made-up responses.
# The real code runs. The stubs come from the tests of the school year and of the calendar.
# Run: python -m unittest discover -s tests
import unittest
from datetime import date, datetime
from unittest import mock

from test_calendar import _carica_compiti, calendario
from test_year import NOW, _Account, sensor

VOTO = {"evtDate": "2026-10-05", "subjectDesc": "Materia", "decimalValue": 7}
EVENTO = {
    "evtDatetimeBegin": "2026-10-06T08:00:00", "evtDatetimeEnd": "2026-10-06T09:00:00",
    "evtCode": "AGNT", "notes": "Nota", "isFullDay": False,
}
RIGHE_ERRATE = (None, "riga", 5, [])


class _Base(unittest.TestCase):
    def _aggiorna(self, voti=None, agenda=None):
        account = _Account()
        if voti is not None:
            account.risposte[(NOW, "grades")] = (200, voti)
        if agenda is not None:
            account.risposte[(NOW, "agenda")] = (200, agenda)
        return account, account.aggiorna()

    def _calendario(self, data):
        entita = calendario.CvvDashboardCalendar.__new__(calendario.CvvDashboardCalendar)
        entita._tipi = None
        entita.coordinator = type("C", (), {"data": data})()
        return entita._all_events()

    def _altre_sezioni(self, data):
        self.assertEqual(len(data["noticeboard"]), 1)
        self.assertEqual(len(data["assenze"]), 1)


class AllDayFlagTests(_Base):
    """The same REST homework row gives the same result in each view."""

    ORARIO = "2099-10-08T08:00:00"
    GIORNO = "2099-10-08"

    def _viste(self, inizio, extra):
        riga = {"evtId": 1, "evtCode": "AGHW", "evtDatetimeBegin": inizio, **extra}
        account, data = self._aggiorna(agenda={"agenda": [riga]})
        compiti = _carica_compiti()
        entita = calendario.CvvDashboardCalendar.__new__(calendario.CvvDashboardCalendar)
        entita.coordinator = type("C", (), {"data": data})()
        eventi = []
        with mock.patch.object(calendario, "normalizza_compiti", compiti.normalizza):
            for tipi in (None, {"compiti"}):
                entita._tipi = tipi
                eventi += [e.start for e in entita._all_events()]
        agenda = sensor.AgendaSensor(account.coordinator, "entry")._attributes()["items"]
        per_card = compiti.per_card(compiti.normalizza([], data["agenda"]))
        return [v["inizio"] for v in agenda + per_card], eventi

    def _verifica(self, inizio, extra, intera):
        schede, eventi = self._viste(inizio, extra)
        atteso = self.GIORNO if intera else self.ORARIO
        self.assertEqual(schede, [atteso] * 2)
        tipo = date if intera else datetime
        self.assertEqual(eventi, [tipo.fromisoformat(atteso)] * 2)

    def test_true_values_give_an_all_day_event(self):
        for valore in (True, 1, "true", " TrUe ", "1"):
            with self.subTest(valore=valore):
                self._verifica(self.ORARIO, {"isFullDay": valore}, True)

    def test_false_missing_and_bad_values_keep_the_time(self):
        for valore in (False, 0, "false", "FALSE", "0", None, "", "si", 2, [], {}):
            with self.subTest(valore=valore):
                self._verifica(self.ORARIO, {"isFullDay": valore}, False)
        self._verifica(self.ORARIO, {}, False)

    def test_a_date_only_row_is_always_all_day(self):
        for extra in ({}, {"isFullDay": False}, {"isFullDay": "false"}):
            with self.subTest(extra=extra):
                self._verifica(self.GIORNO, extra, True)

    def test_a_bad_flag_keeps_the_other_rows(self):
        cattiva = {**EVENTO, "isFullDay": {"x": 1}}
        _, data = self._aggiorna(agenda={"agenda": [cattiva, EVENTO]})
        self.assertEqual([e["isFullDay"] for e in data["agenda"]], [False, False])


class GradeRowTests(_Base):
    def _voti(self, account):
        sensore = sensor.GradesSensor(account.coordinator, "entry")
        return sensore.native_value, sensore._items(limit=None)

    def test_bad_rows_are_skipped_and_valid_rows_stay(self):
        errate = RIGHE_ERRATE + (
            {"evtDate": 20261005}, {"subjectDesc": []}, {"decimalValue": {}},
        )
        for riga in errate:
            with self.subTest(riga=riga), self.assertLogs(level="WARNING"):
                account, data = self._aggiorna(
                    voti={"grades": [riga, VOTO]},
                    agenda={"agenda": [EVENTO]},
                )
                self.assertEqual(data["grades"], [VOTO])
                self.assertEqual(data["media"], 7)
                self.assertEqual(self._voti(account)[0], 1)
                self.assertEqual(data["agenda"], [EVENTO])
                self._altre_sezioni(data)

    def test_invalid_numbers_are_not_grades(self):
        errati = (True, False, "NaN", "Infinity", "-Infinity", float("nan"), float("inf"),
                  float("-inf"), 10 ** 400, "1e999", 1e308, "sette", "7,5")
        righe = [{**VOTO, "decimalValue": v} for v in errati]
        righe += [{**VOTO, "displayValue": v} for v in (True, float("nan"), 10 ** 400)]
        for riga in righe:
            with self.subTest(riga=riga), self.assertLogs(level="WARNING"):
                account, data = self._aggiorna(voti={"grades": [riga, VOTO]})
                self.assertEqual(data["grades"], [VOTO])
                self.assertEqual(data["media"], 7)
                numero, voci = self._voti(account)
                self.assertEqual((numero, [v["valore"] for v in voci]), (1, [7]))
                entita = account.card()["entita"]
                self.assertEqual((entita["voti"]["state"], entita["media"]["state"]), (1, 7))

    def test_numbers_outside_the_scale_stay_without_a_value(self):
        fuori = [{**VOTO, "decimalValue": v} for v in (-0.25, 10.25, "99")]
        zero = {**VOTO, "decimalValue": 0}
        account, data = self._aggiorna(voti={"grades": [*fuori, zero, VOTO]})
        self.assertEqual(data["grades"], [*fuori, zero, VOTO])
        self.assertEqual(data["media"], 3.5)
        numero, voci = self._voti(account)
        self.assertEqual(numero, 5)
        self.assertEqual([v["valore"] for v in voci], [None, None, None, 0, 7])
        self.assertEqual(account.card()["entita"]["media"]["state"], 3.5)

    def test_numeric_text_and_judgment_stay(self):
        testo = {**VOTO, "decimalValue": "6.5", "displayValue": "6½"}
        giudizio = {**VOTO, "decimalValue": None, "displayValue": "Buono"}
        vuoto = {**VOTO, "decimalValue": "", "displayValue": "Ottimo"}
        account, data = self._aggiorna(voti={"grades": [testo, giudizio, vuoto]})
        self.assertEqual(data["grades"], [testo, giudizio, vuoto])
        self.assertEqual(data["media"], 6.5)
        numero, voci = self._voti(account)
        self.assertEqual(numero, 3)
        self.assertEqual([v["valore"] for v in voci], [6.5, None, None])
        self.assertEqual([v["voto"] for v in voci], ["6½", "Buono", "Ottimo"])
        self.assertEqual(account.card()["entita"]["media"]["state"], 6.5)

    def test_row_with_missing_fields_is_safe(self):
        account, data = self._aggiorna(voti={"grades": [{}]})
        self.assertEqual(data["grades"], [{}])
        # the row has no date: it is not in the school year, as in the card
        self.assertEqual(self._voti(account), (0, []))
        account.card()

    def test_unusable_response_is_reported(self):
        for body in ([VOTO], "testo", None, {}, {"grades": None}, {"grades": "x"},
                     {"grades": {"a": VOTO}}):
            with self.subTest(body=body):
                account = _Account()
                account.risposte[(NOW, "grades")] = (200, body)
                with self.assertLogs(level="WARNING") as log:
                    data = account.aggiorna()
                self.assertIn("grades: risposta REST non utilizzabile", "\n".join(log.output))
                self.assertEqual(data["grades"], [])
                self.assertEqual(self._voti(account), (0, []))
                self._altre_sezioni(data)

    def test_web_grades_stay_usable(self):
        account = _Account()
        account.risposte[(NOW, "grades")] = (200, {"grades": [None]})
        account.pagine[(NOW, "voti")] = account.pagine[("web25.spaggiari.eu", "voti")]
        with self.assertLogs(level="WARNING"):
            data = account.aggiorna()
        self.assertEqual(len(data["voti"]), 1)
        self.assertEqual(self._voti(account)[0], 1)


class AgendaRowTests(_Base):
    def _controlla(self, account, data, attesi):
        self.assertEqual(data["agenda"], attesi)
        sensore = sensor.AgendaSensor(account.coordinator, "entry")
        self.assertEqual(sensore.native_value, len(attesi))
        self.assertEqual(sensore.extra_state_attributes["totale"], len(attesi))
        self.assertEqual(len(self._calendario(data)), sum("evtDatetimeBegin" in e for e in attesi))
        account.card()

    def test_bad_rows_are_skipped_and_valid_rows_stay(self):
        errate = RIGHE_ERRATE + tuple(
            {**EVENTO, **campo} for campo in (
                {"evtDatetimeBegin": 20261006}, {"subjectDesc": 1}, {"notes": {}}, {"tipo": 2},
            )
        )
        for riga in errate:
            with self.subTest(riga=riga), self.assertLogs(level="WARNING"):
                account, data = self._aggiorna(
                    voti={"grades": [VOTO]},
                    agenda={"agenda": [riga, EVENTO]},
                )
                self._controlla(account, data, [EVENTO])
                self.assertEqual(data["grades"], [VOTO])
                self._altre_sezioni(data)

    def test_row_with_missing_fields_is_safe(self):
        # una riga senza data e' sicura, ma l'agenda non la accetta
        account, data = self._aggiorna(agenda={"agenda": [{}, EVENTO]})
        self._controlla(account, data, [EVENTO])

    def test_unusable_response_is_reported(self):
        for body in ([EVENTO], "testo", None, {}, {"agenda": None}, {"agenda": "x"}):
            with self.subTest(body=body):
                account = _Account()
                account.risposte[(NOW, "agenda")] = (200, body)
                with self.assertLogs(level="WARNING") as log:
                    data = account.aggiorna()
                self.assertIn("agenda: risposta REST non utilizzabile", "\n".join(log.output))
                self._controlla(account, data, [])
                self.assertEqual(data["agenda_stato"], "errore")
                self._altre_sezioni(data)

    def test_web_agenda_stays_usable(self):
        account = _Account()
        account.risposte[(NOW, "agenda")] = (200, "testo")
        account.pagine[(NOW, "agenda")] = [
            {"id": 1, "start": "2026-10-06T08:00:00", "tipo": "nota"}
        ]
        with self.assertLogs(level="WARNING"):
            data = account.aggiorna()
        self.assertEqual(data["agenda_stato"], "ok")
        self.assertEqual(len(data["agenda"]), 1)


COMPITO = {"evtDatetimeBegin": "2999-10-06T08:00:00", "evtCode": "AGHW"}
DATE_ERRATE = (None, "", "abc", "2026-02-30", "2026-10-01 junk", 5, True, {"x": 1}, ["2026-10-01"])


class HomeworkDateTests(_Base):
    def _compiti(self, righe):
        account, data = self._aggiorna(agenda={"agenda": righe})
        compiti = sensor.compiti_per_card(
            sensor.normalizza_compiti(data.get("compiti"), data.get("agenda"))
        )
        return account, compiti

    def test_invalid_publication_date_is_absent(self):
        valida = {**COMPITO, "evtId": 2, "assignmentDate": "2026-10-01T09:00:00"}
        for valore in DATE_ERRATE:
            with self.subTest(valore=valore):
                _, compiti = self._compiti([{**COMPITO, "evtId": 1, "assignmentDate": valore}, valida])
                self.assertEqual([c["pubblicato"] for c in compiti], [None, "2026-10-01"])
                self.assertEqual({c["inizio"] for c in compiti}, {COMPITO["evtDatetimeBegin"]})

    def test_missing_publication_date_is_absent(self):
        _, compiti = self._compiti([COMPITO])
        self.assertEqual([c["pubblicato"] for c in compiti], [None])

    def test_invalid_end_date_keeps_the_row(self):
        for chiave in ("evtDatetimeEnd", "evtDateEnd"):
            for valore in DATE_ERRATE:
                with self.subTest(chiave=chiave, valore=valore):
                    _, compiti = self._compiti([{**COMPITO, chiave: valore}])
                    atteso = valore if valore == "2026-10-01" else COMPITO["evtDatetimeBegin"]
                    self.assertEqual([c["fine"] for c in compiti], [atteso])


NOTA = {"evtDate": "2026-10-07", "evtText": "Testo", "authorName": "Docente"}


class NoteRowTests(_Base):
    def _note(self, body, account=None):
        account = account or _Account()
        account.risposte[(NOW, "notes/all")] = (200, body)
        return account, account.aggiorna()

    def _sensore(self, account):
        sensore = sensor.NotesSensor(account.coordinator, "entry")
        return sensore.native_value, sensore.extra_state_attributes

    def test_bad_rows_are_skipped_and_valid_rows_stay(self):
        errate = RIGHE_ERRATE + tuple(
            {**NOTA, **campo} for campo in (
                {"evtDate": 20261007}, {"evtText": 5}, {"evtText": {"a": 1}},
                {"evtValue": []}, {"authorName": 1},
            )
        )
        for riga in errate:
            with self.subTest(riga=riga), self.assertLogs(level="WARNING"):
                account, data = self._note({"NTTE": [riga, NOTA], "NTCL": []})
                self.assertEqual(data["notes"], [{**NOTA, "_type": "NTTE"}])
                self.assertEqual(data["notes_stato"], "ok")
                numero, attributi = self._sensore(account)
                self.assertEqual(numero, 1)
                self.assertEqual([n["testo"] for n in attributi["items"]], ["Testo"])
                self.assertEqual(account.card()["entita"]["note"]["state"], 1)
                self._altre_sezioni(data)

    def test_row_with_missing_text_is_safe(self):
        account, data = self._note({"NTTE": [{"evtDate": "2026-10-07"}]})
        self.assertEqual(data["notes_stato"], "ok")
        self.assertEqual(self._sensore(account)[1]["items"][0]["testo"], "")
        self.assertEqual(account.card()["entita"]["note"]["state"], 1)

    def test_the_sensor_ignores_bad_values(self):
        account, data = self._note({})
        data["notes"] = [None, "riga", {**NOTA, "evtText": 5}]
        numero, attributi = self._sensore(account)
        self.assertEqual(numero, 1)
        self.assertEqual(attributi["items"][0]["testo"], "")
        account.card()

    def test_real_empty_answer_replaces_the_old_notes(self):
        for body in ({}, {"NTTE": [], "NTCL": []}):
            with self.subTest(body=body):
                account = _Account()
                # the portal confirms that it has no note: a failed read is an error
                account.pagine[(NOW, "note")] = '<table id="sort_table"><tbody></tbody></table>'
                self._note({"NTTE": [NOTA]}, account)
                _, data = self._note(body, account)
                self.assertEqual(data["notes"], [])
                self.assertEqual(data["notes_stato"], "ok")
                numero, attributi = self._sensore(account)
                self.assertEqual((numero, attributi["stato_dati"]), (0, "ok"))

    def test_unusable_answer_is_an_error(self):
        for body in ({"NTTE": [None, "riga"]}, {"NTTE": [], "NTCL": [5]},
                     {"error": "x"}, [NOTA], "testo", None):
            with self.subTest(body=body), self.assertLogs(level="DEBUG"):
                account, data = self._note(body)
                self.assertEqual(data["notes"], [])
                self.assertEqual(data["notes_stato"], "errore")
                numero, attributi = self._sensore(account)
                self.assertEqual((numero, attributi["stato_dati"]), (0, "errore"))
                scheda = account.card()["entita"]["note"]["attributes"]
                self.assertEqual(scheda["stato_dati"], "errore")
                self._altre_sezioni(data)

    def test_unusable_answer_keeps_the_old_notes(self):
        account, data = self._note({"NTTE": [NOTA]})
        vecchie = data["notes"]
        with self.assertLogs(level="WARNING"):
            _, data = self._note({"NTTE": [None]}, account)
        self.assertEqual(data["notes"], vecchie)
        self.assertEqual(data["notes_stato"], "conservato")
        self.assertEqual(data["notes_anno"], 2026)


if __name__ == "__main__":
    unittest.main()
