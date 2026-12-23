# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the changelog and of the release notes script.
# Run: python -m unittest discover -s tests
import collections
import json
import pathlib
import re
import subprocess
import tempfile
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_SCRIPT = _ROOT / ".github" / "scripts" / "release-notes.sh"
_CHANGELOG = _ROOT / "CHANGELOG.md"
_MANIFEST = _ROOT / "custom_components" / "cvv_dashboard" / "manifest.json"


def _run(version, changelog=_CHANGELOG):
    return subprocess.run(
        ["bash", str(_SCRIPT), version, str(changelog)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _section(version):
    """Return the lines below the first heading of one version."""
    text = _CHANGELOG.read_text(encoding="utf-8")
    body = re.split(rf"^## {re.escape(version)} .*$", text, flags=re.M)[1]
    return re.split(r"^## ", body, flags=re.M)[0].strip("\n")


class ChangelogTests(unittest.TestCase):
    def test_each_version_heading_appears_once(self):
        text = _CHANGELOG.read_text(encoding="utf-8")
        counts = collections.Counter(re.findall(r"^## (\S+)", text, flags=re.M))
        self.assertEqual([v for v, n in counts.items() if n > 1], [])

    def test_current_and_historical_versions_give_one_section(self):
        current = json.loads(_MANIFEST.read_text(encoding="utf-8"))["version"]
        for version in (current, "0.4.15", "0.1.0"):
            with self.subTest(version=version):
                result = _run(version)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip("\n"), _section(version))
                self.assertRegex(result.stdout, r"(?m)^### ")


class ReleaseNotesScriptTests(unittest.TestCase):
    def _run_text(self, version, text):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "CHANGELOG.md"
            path.write_text(text, encoding="utf-8")
            return _run(version, path)

    def _assert_fails(self, version, text, message):
        result = self._run_text(version, text)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn(message, result.stderr)

    def test_valid_section_keeps_the_headings(self):
        text = (
            "## 2.0.0 - 2026-01-02\n\n### Fixed\n\n- New.\n\n"
            "## 1.0.0 - 2026-01-01\n\n- Old.\n"
        )
        result = self._run_text("2.0.0", text)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip("\n"), "### Fixed\n\n- New.")

    def test_absent_section(self):
        self._assert_fails(
            "2.0.0", "## 1.0.0 - 2026-01-01\n\n- Old.\n", "No changelog section"
        )

    def test_empty_section(self):
        self._assert_fails(
            "2.0.0",
            "## 2.0.0 - 2026-01-02\n\n## 1.0.0 - 2026-01-01\n\n- Old.\n",
            "No changelog section",
        )

    def test_duplicate_requested_section(self):
        self._assert_fails(
            "1.0.0",
            "## 1.0.0 - 2026-01-01\n\n- Old.\n\n"
            "## 1.0.0 - 2026-01-01\n\n- Old.\n",
            "Duplicate version headings",
        )

    def test_duplicate_historical_heading(self):
        self._assert_fails(
            "2.0.0",
            "## 2.0.0 - 2026-01-03\n\n- New.\n\n"
            "## 1.0.0 - 2026-01-01\n\n- Old.\n\n"
            "## 1.0.0 - 2026-01-02\n\n- Old.\n",
            "Duplicate version headings",
        )

    def test_duplicate_subsection_in_requested_section(self):
        self._assert_fails(
            "2.0.0",
            "## 2.0.0 - 2026-01-02\n\n### Fixed\n\n- New.\n\n"
            "### Fixed\n\n- More.\n",
            "Duplicate subsection headings",
        )

    def test_duplicate_subsection_in_other_section(self):
        self._assert_fails(
            "2.0.0",
            "## Unreleased\n\n### Fixed\n\n- Next.\n\n### Fixed \n\n- More.\n\n"
            "## 2.0.0 - 2026-01-02\n\n- New.\n",
            "Duplicate subsection headings",
        )

    def test_same_subsection_in_different_versions(self):
        text = (
            "## 2.0.0 - 2026-01-02\n\n### Changed\n\n- New.\n\n"
            "### Fixed\n\n- More.\n\n"
            "## 1.0.0 - 2026-01-01\n\n### Changed\n\n- Old.\n\n"
            "### Fixed\n\n- Older.\n"
        )
        result = self._run_text("2.0.0", text)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.strip("\n"),
            "### Changed\n\n- New.\n\n### Fixed\n\n- More.",
        )


if __name__ == "__main__":
    unittest.main()
