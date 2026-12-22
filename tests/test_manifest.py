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


class CatalogMetadataTests(unittest.TestCase):
    def test_minimum_version_and_release_archive(self):
        path = _FILE.parents[2] / "hacs.json"
        catalog = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(catalog["homeassistant"], "2026.11.0")
        self.assertIs(catalog["zip_release"], True)
        self.assertEqual(catalog["filename"], "cvv_dashboard.zip")
        self.assertEqual(catalog["country"], "IT")


if __name__ == "__main__":
    unittest.main()
