# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the Validation badge in the README. They do not use the network.
# Run: python -m unittest discover -s tests
import contextlib
import importlib.util
import io
import pathlib
import re
import unittest
import urllib.error
import urllib.parse

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_WORKFLOW = "https://github.com/Sythos/Classeviva-Dashboard/actions/workflows/validate.yml"
_BADGE_URL = f"{_WORKFLOW}/badge.svg?branch=main&event=schedule"
# A scheduled run always uses the default branch. A push to it starts no run.
_BADGE = f"[![Validation]({_BADGE_URL})]({_WORKFLOW})"
_SVG = '<svg xmlns="http://www.w3.org/2000/svg"><title>{}</title></svg>'


def _load_check():
    path = _ROOT / ".github" / "scripts" / "check_badge.py"
    spec = importlib.util.spec_from_file_location("check_badge", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_CHECK = _load_check()


def _read(path):
    return (_ROOT / path).read_text(encoding="utf-8")


def _triggers(path):
    """Return the event names of one workflow."""
    block = re.search(r"^on:\n((?:[ \t].*\n|\n)+)", _read(path), flags=re.M)[1]
    return re.findall(r"^  (\w+):", block, flags=re.M)


def _run_check(body=None, error=None):
    """Run the live check with a fixed response. Return the code and the output."""

    def opener(url, timeout):
        if error is not None:
            raise error
        return io.BytesIO(body)

    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = _CHECK.main(opener)
    return code, output.getvalue()


class ValidationBadgeTests(unittest.TestCase):
    def test_badge_selects_the_scheduled_run_and_links_to_the_workflow(self):
        self.assertIn(_BADGE, _read("README.md"))

    def test_live_check_reads_the_readme_badge(self):
        self.assertEqual(_CHECK.WORKFLOW_URL, _WORKFLOW)
        self.assertEqual(_CHECK.BADGE_URL, _BADGE_URL)
        query = urllib.parse.urlsplit(_CHECK.BADGE_URL).query
        self.assertEqual(
            urllib.parse.parse_qs(query), {"branch": ["main"], "event": ["schedule"]}
        )

    def test_workflow_has_a_schedule_trigger(self):
        self.assertIn("schedule", _triggers(".github/workflows/validate.yml"))

    def test_live_check_cannot_block_a_pull_request(self):
        self.assertEqual(
            _triggers(".github/workflows/badge.yml"),
            ["schedule", "workflow_dispatch"],
        )


class BadgeResponseTests(unittest.TestCase):
    def test_valid_image(self):
        for state in ("passing", "failing"):
            with self.subTest(state=state):
                code, output = _run_check(_SVG.format(f"Validation - {state}").encode())
                self.assertEqual(code, 0)
                self.assertIn(state, output)

    def test_invalid_response(self):
        for body in (
            _SVG.format("Validation - no status").encode(),
            b"<html>Too many requests</html>",
            b"\xff",
        ):
            with self.subTest(body=body):
                code, output = _run_check(body)
                self.assertEqual(code, 1)
                self.assertIn("::error::Invalid badge response", output)

    def test_network_failure(self):
        for error in (
            urllib.error.URLError("no route to host"),
            urllib.error.HTTPError(_BADGE_URL, 429, "rate limit", None, None),
            TimeoutError("timed out"),
        ):
            with self.subTest(error=error):
                code, output = _run_check(error=error)
                self.assertEqual(code, 1)
                self.assertIn("::error::Network failure", output)


if __name__ == "__main__":
    unittest.main()
