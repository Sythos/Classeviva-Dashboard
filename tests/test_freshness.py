# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the state of retained data in every section, with made-up data.
# The real code runs. The stubs come from the tests of the school year.
# Run: python -m unittest discover -s tests
import asyncio
import copy
import unittest
from unittest import mock

from test_year import NOW, OLD, _Account, sensor

# card section -> (sensor class, key of the rows in the coordinator data)
SEZIONI = {
    "bacheca": ("NoticeboardSensor", "noticeboard"),
    "note": ("NotesSensor", "note_web"),
    "scrutini": ("ScrutiniSensor", "scrutini"),
    "agenda": ("AgendaSensor", "agenda"),
    "colloqui": ("TalksSensor", "colloqui"),
    "assenze": ("AbsencesSensor", "assenze"),
}
# sections without a card view
SOLO_SENSORI = {
    "DidacticsSensor": ("didactics", "stato_dati"),
    "LessonsSensor": ("lezioni", "stato"),
}
RIGHE = {
    "noticeboard": [{"pubId": 1, "pubDT": "2026-10-07T08:00:00", "cntTitle": "Avviso"}],
    "note_web": [{"data": "2026-10-07", "categoria": "annotazione", "testo": "x"}],
    "scrutini": [{"descrizione": "Pagella", "anno": "2026/2027"}],
    "agenda": [{"evtDatetimeBegin": "2026-10-07T08:00:00"}],
    "compiti": [],
    "colloqui": [],
    "assenze": [{"data": "2026-10-07", "tipo": "assenza"}],
    "didactics": [{"teacherName": "Docente", "folders": []}],
    "lezioni": [{"data": "2026-10-07"}],
    "notes": [],
}


class SectionStateTests(unittest.TestCase):
    def _account(self, stato="ok", righe=True):
        account = _Account()
        account.aggiorna()
        data = account.coordinator.data
        for chiave, valori in RIGHE.items():
            data[chiave] = copy.deepcopy(valori) if righe else []
            data[f"{chiave}_stato"] = stato
        return account

    def _stati(self, account):
        """State of each section in the sensor and in the card."""
        card = account.card()["entita"]
        stati = {}
        for sezione, (classe, _) in SEZIONI.items():
            entita = getattr(sensor, classe)(account.coordinator, "entry")
            stato = entita.extra_state_attributes["stato_dati"]
            self.assertEqual(card[sezione]["attributes"]["stato_dati"], stato, sezione)
            stati[sezione] = stato
        for classe, (chiave, attributo) in SOLO_SENSORI.items():
            entita = getattr(sensor, classe)(account.coordinator, "entry")
            stati[chiave] = entita.extra_state_attributes[attributo]
        return stati

    def _fallisci(self, account):
        """A failed refresh, then the data update of a note or notice read."""
        c = account.coordinator
        with mock.patch.object(c, "_aggiorna_con_sessione", side_effect=OSError):
            asyncio.run(c.async_refresh())
        c.last_update_success = True

    def _tutti(self, account, atteso):
        for sezione, stato in self._stati(account).items():
            self.assertEqual(stato, atteso, sezione)

    def test_failed_refresh_keeps_rows_as_old_data_also_after_a_point_read(self):
        account = self._account()
        self._tutti(account, "ok")
        self._fallisci(account)
        self._tutti(account, "conservato")

    def test_an_empty_list_of_a_good_read_is_old_data(self):
        account = self._account(righe=False)
        self._fallisci(account)
        self._tutti(account, "conservato")

    def test_no_good_data_stays_an_error(self):
        account = self._account("errore", righe=False)
        self._fallisci(account)
        self._tutti(account, "errore")

    def test_successful_refresh_removes_the_old_state(self):
        account = self._account()
        c = account.coordinator
        buoni = c.data
        self._fallisci(account)
        with mock.patch.object(c, "_aggiorna_con_sessione", return_value=buoni):
            asyncio.run(c.async_refresh())
        self._tutti(account, "ok")

    def test_failed_section_read_after_a_good_empty_read(self):
        account = _Account()
        account.risposte[(NOW, "noticeboard")] = (200, {"items": []})
        account.aggiorna()
        account.risposte[(NOW, "noticeboard")] = (503, "")
        for _giro in range(2):
            self.assertEqual(account.aggiorna()["noticeboard_stato"], "conservato")

    def test_failed_first_read_of_a_section_is_an_error(self):
        account = _Account()
        account.risposte[(NOW, "noticeboard")] = (503, "")
        account.risposte[(OLD, "noticeboard")] = (503, "")
        self.assertEqual(account.aggiorna()["noticeboard_stato"], "errore")


if __name__ == "__main__":
    unittest.main()
