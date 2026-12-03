# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the integration manifest. Run: python -m unittest discover -s tests
import json
import pathlib
import unittest

_FILE = (
    pathlib.Path(__file__).resolve().parent.parent
    / "custom_components" / "cvv_dashboard" / "manifest.json"
)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(_FILE.read_text(encoding="utf-8"))

    def test_category_is_productivity_information(self):
        self.assertEqual(self.manifest["categories"], ["productivity_information"])

    def test_key_order_is_the_hassfest_order(self):
        keys = list(self.manifest)
        self.assertEqual(keys[:2], ["domain", "name"])
        self.assertEqual(keys[2:], sorted(keys[2:]))


if __name__ == "__main__":
    unittest.main()
