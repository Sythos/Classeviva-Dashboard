# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the Marketplace setup flow in the README and the guides.
# Run: python -m unittest discover -s tests
import pathlib
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_MINIMUM = "2026.11.0"
_MENU = {
    "en": ("**Settings > Marketplace**", "**Settings > Updates**"),
    "it": ("**Impostazioni > Marketplace**", "**Impostazioni > Aggiornamenti**"),
}
_MARKETPLACE_PAGES = (
    "index.md",
    "install/home-assistant.md",
    "install/hacs.md",
    "install/cvv-dashboard.md",
    "guide/features.md",
    "guide/multiple-students.md",
    "guide/troubleshooting.md",
)
_MINIMUM_PAGES = (
    "index.md",
    "install/home-assistant.md",
    "install/hacs.md",
    "guide/troubleshooting.md",
)
_UPDATE_PAGES = (
    "install/cvv-dashboard.md",
    "guide/features.md",
    "guide/multiple-students.md",
)
# Text of the old flow with the separate HACS integration.
_OLD_FLOW = (
    "2024.7",
    "hacs.xyz",
    "hacs.dev",
    "Open **HACS**",
    "Apri **HACS**",
    "[Install HACS]",
    "[Installa HACS]",
)


def _read(path):
    return (_ROOT / path).read_text(encoding="utf-8")


def _page(language, name):
    return _read(f"pages/{language}/docs/{name}")


class MarketplaceGuideTests(unittest.TestCase):
    def test_setup_and_guide_pages_describe_the_marketplace(self):
        for language in _MENU:
            for name in _MARKETPLACE_PAGES:
                with self.subTest(language=language, page=name):
                    self.assertIn("Marketplace", _page(language, name))
            for name in _MINIMUM_PAGES:
                with self.subTest(language=language, page=name):
                    self.assertIn(_MINIMUM, _page(language, name))

    def test_install_and_update_steps_use_the_home_assistant_menus(self):
        for language, (marketplace, updates) in _MENU.items():
            with self.subTest(language=language):
                self.assertIn(marketplace, _page(language, "install/cvv-dashboard.md"))
                for name in _UPDATE_PAGES:
                    self.assertIn(updates, _page(language, name), name)

    def test_no_page_has_the_old_hacs_setup(self):
        pages = sorted(_ROOT.glob("pages/*/docs/**/*.md"))
        self.assertTrue(pages)
        for path in [_ROOT / "README.md", *pages]:
            text = path.read_text(encoding="utf-8")
            for old in _OLD_FLOW:
                with self.subTest(page=str(path.relative_to(_ROOT)), text=old):
                    self.assertNotIn(old, text)

    def test_readme_describes_the_marketplace(self):
        text = _read("README.md")
        self.assertIn(f"Home Assistant {_MINIMUM}", text)
        self.assertIn("**Impostazioni → Marketplace**", text)


if __name__ == "__main__":
    unittest.main()
