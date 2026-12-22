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


if __name__ == "__main__":
    unittest.main()
