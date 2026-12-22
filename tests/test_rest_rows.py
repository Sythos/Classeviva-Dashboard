# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of malformed REST rows in Grades and Agenda, with made-up responses.
# The real code runs. The stubs come from the tests of the school year and of the calendar.
# Run: python -m unittest discover -s tests
import unittest

from test_calendar import calendario
from test_year import NOW, _Account, sensor

VOTO = {"evtDate": "2026-10-05", "subjectDesc": "Materia", "decimalValue": 7}
EVENTO = {
    "evtDatetimeBegin": "2026-10-06T08:00:00", "evtDatetimeEnd": "2026-10-06T09:00:00",
    "evtCode": "AGNT", "notes": "Nota",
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

    def test_row_with_missing_fields_is_safe(self):
        account, data = self._aggiorna(voti={"grades": [{}]})
        self.assertEqual(data["grades"], [{}])
        self.assertEqual(len(self._voti(account)[1]), 1)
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
            {"evento_id": 1, "start": "2026-10-06T08:00:00", "tipo": "nota"}
        ]
        with self.assertLogs(level="WARNING"):
            data = account.aggiorna()
        self.assertEqual(data["agenda_stato"], "ok")
        self.assertEqual(len(data["agenda"]), 1)


if __name__ == "__main__":
    unittest.main()
