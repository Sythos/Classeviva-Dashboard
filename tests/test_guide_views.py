# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the view values in the Lovelace guides.
# Run: python -m unittest discover -s tests
import pathlib
import re
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_CARD = _ROOT / "custom_components" / "cvv_dashboard" / "www" / "cvv-dashboard-card.js"
_GUIDES = {"en": "Valid values are ", "it": "I valori validi sono "}
# Heading of the received-date section and the facts that it must state.
_RECEIVED = {
    "en": ("Received date of a grade", (
        "first successful read", "not the day when the teacher", "baseline",
        "with certainty", "REST fallback", "by grade date",
    )),
    "it": ("Data di ricezione di un voto", (
        "prima lettura riuscita", "Non è il giorno in cui il docente",
        "riferimento iniziale", "con certezza", "ripiego REST",
        "per data del voto",
    )),
}


def _card_views():
    text = _CARD.read_text(encoding="utf-8")
    block = re.search(r"^const VISTE = \[(.*?)^\];", text, re.M | re.S).group(1)
    return re.findall(r'id: "([^"]+)"', block) + ["combo"]


class GuideViewTests(unittest.TestCase):
    def test_guides_list_the_views_of_the_card(self):
        for language, start in _GUIDES.items():
            with self.subTest(language=language):
                guide = _ROOT / "pages" / language / "docs" / "install" / "lovelace.md"
                text = guide.read_text(encoding="utf-8")
                line = next(x for x in text.splitlines() if x.startswith(start))
                self.assertEqual(re.findall(r"`([^`]+)`", line), _card_views())

    def test_guide_examples_use_views_of_the_card(self):
        for language in _GUIDES:
            with self.subTest(language=language):
                guide = _ROOT / "pages" / language / "docs" / "install" / "lovelace.md"
                text = guide.read_text(encoding="utf-8")
                used = re.findall(r"^\s*vista: (\S+)$", text, re.M)
                self.assertTrue(used)
                self.assertLessEqual(set(used), set(_card_views()))

    def test_guides_explain_the_received_date(self):
        card = _CARD.read_text(encoding="utf-8")
        limit = re.search(r"const recenti = .*?\.slice\(0, (\d+)\)", card, re.S).group(1)
        suffix = re.search(r"\[Voto ricevuto il: ", card).group(0)
        for language, (heading, facts) in _RECEIVED.items():
            with self.subTest(language=language):
                guide = _ROOT / "pages" / language / "docs" / "guide" / "features.md"
                text = guide.read_text(encoding="utf-8")
                section = text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
                for fact in (*facts, suffix, f" {limit} "):
                    with self.subTest(fact=fact):
                        self.assertIn(fact, section)


if __name__ == "__main__":
    unittest.main()
