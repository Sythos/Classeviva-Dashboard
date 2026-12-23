# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the card revision of each section, with made-up data.
# Run: python -m unittest discover -s tests
import copy
import itertools
import json
import unittest
from unittest import mock

from test_year import _Account, sensor

SENSORS = {
    "voti": sensor.GradesSensor,
    "bacheca": sensor.NoticeboardSensor,
    "note": sensor.NotesSensor,
    "scrutini": sensor.ScrutiniSensor,
    "colloqui": sensor.TalksSensor,
    "assenze": sensor.AbsencesSensor,
}


def _data():
    """More rows than each sensor limit, in the school year 2026/2027."""
    return {
        "voti": [
            {"data": "2026-10-05", "materia": "Materia", "voto": "7", "valore": 7.0}
            for _ in range(sensor.VOTI_LIMIT + 1)
        ],
        "noticeboard": [
            {
                "pubDT": "2026-10-05T08:00:00", "cntTitle": "Avviso", "pubId": n,
                "evtCode": "CF", "readStatus": True, "text": "privato " * 100,
                "attachments": [{"fileName": "a.pdf", "attachNum": 1}],
            }
            for n in range(sensor.NOTICEBOARD_LIMIT + 1)
        ],
        "note_web": [
            {"data": "2026-10-05", "testo": "privato " * 100, "letta": True}
            for _ in range(sensor.NOTE_LIMIT + 1)
        ],
        "scrutini": [
            {"descrizione": f"Documento {n}", "sessione": "S1", "anno": "2026/2027"}
            for n in range(sensor.SCRUTINI_LIMIT + 1)
        ],
        "colloqui": [
            {"data": "2026-12-14", "ora_inizio": "10:00", "stato": "disponibile",
             "docente": f"Docente {n}", "note": "privato", "link": "https://example.org/a"}
            for n in range(sensor.TALKS_LIMIT + 1)
        ],
        "assenze": [
            {"data": "2026-10-05", "giustificata": True}
            for _ in range(sensor.ABSENCES_LIMIT + 1)
        ],
    }


class CardRevisionTests(unittest.TestCase):
    """Each revision covers all the data of its section that the card receives."""

    def setUp(self):
        self.account = _Account()
        self.account.aggiorna()
        self.account.coordinator.data = {**self.account.coordinator.data, **_data()}
        # Each signature is new, as with the real signed URL. The length stays
        # the same, so that the byte budget gives the same text.
        numbers = itertools.count()
        patcher = mock.patch.object(
            sensor, "async_sign_path",
            lambda hass, path, expiry: f"{path}&authSig={next(numbers):08d}",
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def _attributes(self, section):
        entity = SENSORS[section](self.account.coordinator, "entry")
        return entity.extra_state_attributes

    def _revision(self, section):
        return self._attributes(section)[f"{section}_revisione"]

    def _assert_change(self, section, change):
        before = self._revision(section)
        data = copy.deepcopy(self.account.coordinator.data)
        change(data)
        self.account.coordinator.data = data
        self.assertNotEqual(self._revision(section), before)

    def test_change_outside_the_sensor_limit(self):
        changes = {
            "voti": lambda d: d["voti"][-1].update(tipo="Orale"),
            "bacheca": lambda d: d["noticeboard"][-1].update(cntTitle="Nuovo"),
            "note": lambda d: d["note_web"][-1].update(autore="Docente"),
            "scrutini": lambda d: d["scrutini"][-1].update(tipo="Pagella"),
            "colloqui": lambda d: d["colloqui"][-1].update(docente="Altro"),
            "assenze": lambda d: d["assenze"][-1].update(motivo="Motivo"),
        }
        for section, change in changes.items():
            with self.subTest(section):
                before = self._attributes(section)
                self._assert_change(section, change)
                after = self._attributes(section)
                key = f"{section}_revisione"
                for attributes in (before, after):
                    attributes.pop(key)
                    for item in attributes["items"]:
                        item.pop("download_url", None)
                        for attachment in item.get("allegati", []):
                            attachment.pop("download_url")
                # Only the revision shows the change.
                self.assertEqual(after, before)

    def test_change_after_the_text_limit(self):
        changes = {
            "bacheca": lambda d: d["noticeboard"][0].update(text="privato " * 100 + "x"),
            "note": lambda d: d["note_web"][0].update(testo="privato " * 100 + "x"),
            "colloqui": lambda d: d["colloqui"][0].update(note="altro"),
        }
        for section, change in changes.items():
            with self.subTest(section):
                self._assert_change(section, change)

    def test_unchanged_data_and_new_signature_keep_the_revision(self):
        for section in SENSORS:
            with self.subTest(section):
                first = self._revision(section)
                self.assertRegex(first, "^[0-9a-f]{64}$")
                self.assertEqual(self._revision(section), first)

    def test_new_attachment_number_changes_the_revision(self):
        self._assert_change(
            "bacheca", lambda d: d["noticeboard"][-1]["attachments"][0].update(attachNum=2)
        )

    def test_attributes_do_not_gain_private_data(self):
        self.assertNotIn("privato " * 70, json.dumps(self._attributes("bacheca")))
        self.assertNotIn("privato " * 40, json.dumps(self._attributes("note")))
        talks = json.dumps(self._attributes("colloqui"))
        self.assertNotIn("privato", talks)
        self.assertNotIn("example.org", talks)

    def test_noticeboard_revision_is_in_the_byte_budget(self):
        data = self.account.coordinator.data
        for notice in data["noticeboard"]:
            notice.update(readStatus=False, text="x" * 5000)
        attributes = self._attributes("bacheca")
        self.assertIn("bacheca_revisione", attributes)
        size = len(json.dumps(attributes, ensure_ascii=True).encode("utf-8"))
        self.assertLessEqual(size, sensor.NOTICEBOARD_ATTRIBUTE_BUDGET)


if __name__ == "__main__":
    unittest.main()
