# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the language rules of the README, the guides, and the service help.
# Run: python -m unittest discover -s tests
import json
import pathlib
import re
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_PAGES = _ROOT / "pages"
_COMPONENT = _ROOT / "custom_components" / "cvv_dashboard"
# STE limit for a descriptive sentence.
_MAX_WORDS = 25
_ITALIAN = re.compile(
    r"\b(il|della|delle|degli|che|sono|nella|viene|anche|gli|per|non)\b", re.I
)
_ENGLISH = re.compile(r"\b(the|your|and|is|with|not|only|if)\b", re.I)


def _docs(language):
    return _PAGES / language / "docs"


def _names(language, pattern):
    root = _docs(language)
    return sorted(str(path.relative_to(root)) for path in root.rglob(pattern))


def _read(language, name):
    return (_docs(language) / name).read_text(encoding="utf-8")


def _nav(language):
    text = (_PAGES / language / "mkdocs.yml").read_text(encoding="utf-8")
    block = re.search(r"^nav:\n(.*?)^\S", text, re.M | re.S).group(1)
    return [
        (len(indent), target)
        for indent, target in re.findall(r"^( *)- [^:\n]+: *(\S*)$", block, re.M)
    ]


def _code_blocks(text):
    blocks = re.findall(r"^ *(~~~|```)(\w*)\n(.*?)^ *\1$", text, re.M | re.S)
    # The titles and the example names are different in each language.
    return [
        (language, re.sub(r"\b(title|nome): .*", r"\1:", body))
        for _, language, body in blocks
    ]


def _prose(text):
    """Return the text without code, labels, and link targets."""
    text = re.sub(r"^ *(~~~|```).*?^ *\1$", "", text, flags=re.M | re.S)
    text = re.sub(r"`[^`\n]*`|\*\*[^*\n]*\*\*|<[^>\n]*>", "X", text)
    return re.sub(r"\]\([^)\n]*\)", "]", text)


def _structure(text):
    return {
        "headings": re.findall(r"^(#+) ", text, re.M),
        "bullets": len(re.findall(r"^ *- ", text, re.M)),
        "steps": re.findall(r"^ *(\d+)\. ", text, re.M),
        "table rows": len(re.findall(r"^\|", text, re.M)),
        "warnings": re.findall(r"^!!! (\w+)", text, re.M),
        "figures": len(re.findall(r"<figure", text)),
        "links": [
            target.split("#")[0]
            for target in re.findall(r"\]\(([^)]+)\)", text)
        ],
        "code blocks": _code_blocks(text),
    }


class GuideParityTests(unittest.TestCase):
    def test_both_languages_have_the_same_pages_and_images(self):
        for pattern in ("*.md", "*.jpeg"):
            with self.subTest(pattern=pattern):
                self.assertTrue(_names("en", pattern))
                self.assertEqual(_names("en", pattern), _names("it", pattern))
        for name in _names("en", "*.jpeg"):
            with self.subTest(image=name):
                self.assertEqual(
                    (_docs("en") / name).read_bytes(),
                    (_docs("it") / name).read_bytes(),
                )

    def test_navigation_is_the_same_and_has_every_page(self):
        self.assertEqual(_nav("en"), _nav("it"))
        targets = sorted(target for _, target in _nav("en") if target)
        self.assertEqual(targets, _names("en", "*.md"))

    def test_page_pairs_have_the_same_structure(self):
        for name in _names("en", "*.md"):
            english = _structure(_read("en", name))
            italian = _structure(_read("it", name))
            for part, value in english.items():
                with self.subTest(page=name, part=part):
                    self.assertEqual(value, italian[part])

    def test_italian_pages_have_no_untranslated_line(self):
        for name in _names("en", "*.md"):
            english = set(_prose(_read("en", name)).splitlines())
            for line in _prose(_read("it", name)).splitlines():
                if len(re.findall(r"[A-Za-z]{3,}", line)) > 5:
                    with self.subTest(page=name, line=line):
                        self.assertNotIn(line, english)

    def test_english_pages_have_no_italian_text(self):
        for name in _names("en", "*.md"):
            with self.subTest(page=name):
                self.assertEqual(_ITALIAN.findall(_prose(_read("en", name))), [])

    def test_english_sentences_are_short(self):
        for name in _names("en", "*.md"):
            for line in _prose(_read("en", name)).splitlines():
                for cell in line.split("|"):
                    for sentence in re.split(r"(?<=[.!?:])\s+", cell):
                        with self.subTest(page=name, sentence=sentence):
                            words = re.findall(r"[\w'’-]+", sentence)
                            self.assertLessEqual(len(words), _MAX_WORDS)


# The rules of the year selector: page, English text, Italian text, README text.
_SELECTOR_RULES = (
    (
        "guide/school-year.md",
        "`anno_scolastico` sets a different year, and the browser has no saved selection",
        "`anno_scolastico` imposta un anno diverso e il browser non ha una scelta salvata",
        "`anno_scolastico` imposta un anno diverso e il browser non ha una scelta salvata",
    ),
    (
        "guide/features.md",
        "`anno_scolastico` sets a different year and the browser has no saved selection",
        "`anno_scolastico` imposta un anno diverso e il browser non ha una scelta salvata",
        "`anno_scolastico` imposta un anno diverso e il browser non ha una scelta salvata",
    ),
    (
        "guide/school-year.md",
        "the card uses **Automatico**, also when you set `anno_scolastico`",
        "la card usa **Automatico**, anche quando hai impostato `anno_scolastico`",
        "la card usa **Automatico**, anche quando è impostato `anno_scolastico`",
    ),
    (
        "guide/school-year.md",
        "The browser keeps the saved value",
        "Il browser conserva il valore salvato",
        "Il browser conserva il valore salvato",
    ),
    (
        "guide/school-year.md",
        "Home Assistant WebSocket connection",
        "connessione WebSocket di Home Assistant",
        "connessione WebSocket di Home Assistant",
    ),
    (
        "guide/school-year.md",
        "the card uses the latest year of the Voti sensors",
        "la card usa l'ultimo anno dei sensori Voti",
        "la card usa l'ultimo anno dei sensori Voti",
    ),
)


def _flat(text):
    return " ".join(text.split())


class SelectorRuleTests(unittest.TestCase):
    def test_readme_and_guides_have_the_same_selector_rules(self):
        readme = _flat((_ROOT / "README.md").read_text(encoding="utf-8"))
        for page, english, italian, in_readme in _SELECTOR_RULES:
            with self.subTest(page=page, rule=english):
                self.assertIn(english, _flat(_read("en", page)))
                self.assertIn(italian, _flat(_read("it", page)))
                self.assertIn(in_readme, readme)


class RefreshRuleTests(unittest.TestCase):
    def test_guides_name_the_refresh_control_of_each_view(self):
        rules = {
            "en": (
                "In the Bacheca view, select **Aggiorna**",
                "run the `cvv_dashboard.aggiorna` action",
                "Without `entry_id`, the action refreshes all the entries",
                "give `entry_id` and `anno`",
                "This button is only in the Bacheca view",
            ),
            "it": (
                "Nella vista Bacheca, seleziona **Aggiorna**",
                "esegui l'azione `cvv_dashboard.aggiorna`",
                "Senza `entry_id`, l'azione aggiorna tutte le voci",
                "indica `entry_id` e `anno`",
                "Questo pulsante è solo nella vista Bacheca",
            ),
        }
        for language, texts in rules.items():
            guides = _flat(
                _read(language, "guide/troubleshooting.md")
                + _read(language, "guide/features.md")
            )
            for text in texts:
                with self.subTest(language=language, rule=text):
                    self.assertIn(text, guides)

    def test_only_the_bacheca_view_has_the_refresh_button(self):
        card = (_COMPONENT / "www" / "cvv-dashboard-card.js").read_text(
            encoding="utf-8"
        )
        self.assertEqual(card.count('data-azione="aggiorna"'), 1)
        bacheca = card.split("\n  _vistaBacheca(ent) {")[1]
        bacheca = bacheca.split("\n  _vistaNote(ent) {")[0]
        self.assertIn('data-azione="aggiorna"', bacheca)


class ReadmeLanguageTests(unittest.TestCase):
    def test_readme_has_no_english_sentence(self):
        text = (_ROOT / "README.md").read_text(encoding="utf-8")
        for line in _prose(text).splitlines():
            with self.subTest(line=line):
                self.assertLess(len(_ENGLISH.findall(line)), 2)


class ServiceHelpTests(unittest.TestCase):
    def _services(self, name):
        text = (_COMPONENT / name).read_text(encoding="utf-8")
        return json.loads(text)["services"]

    def test_translations_cover_the_same_services_and_fields(self):
        # plain text read: the test run has no YAML package
        text = (_COMPONENT / "services.yaml").read_text(encoding="utf-8")
        expected = {
            block.split(":")[0]: re.findall(r"^    (\w+):$", block, re.M)
            for block in re.split(r"\n\n(?=\w)", text)
        }
        for name in ("strings.json", "translations/en.json", "translations/it.json"):
            with self.subTest(file=name):
                found = {
                    service: list(data["fields"])
                    for service, data in self._services(name).items()
                }
                self.assertEqual(found, expected)

    def test_service_help_is_the_english_translation(self):
        text = (_COMPONENT / "services.yaml").read_text(encoding="utf-8")
        flat = " ".join(text.split())
        for service in self._services("translations/en.json").values():
            for item in (service, *service["fields"].values()):
                for key in ("name", "description"):
                    with self.subTest(text=item[key]):
                        self.assertIn(item[key], flat)


if __name__ == "__main__":
    unittest.main()
