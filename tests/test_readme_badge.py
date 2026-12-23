# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the Validation badge in the README.
# Run: python -m unittest discover -s tests
import os
import pathlib
import unittest
import urllib.request

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_WORKFLOW = "https://github.com/Sythos/Classeviva-Dashboard/actions/workflows/validate.yml"
_BADGE_URL = f"{_WORKFLOW}/badge.svg?branch=main&event=schedule"
# A scheduled run always uses the default branch. A push to it starts no run.
_BADGE = f"[![Validation]({_BADGE_URL})]({_WORKFLOW})"


def _read(path):
    return (_ROOT / path).read_text(encoding="utf-8")


class ValidationBadgeTests(unittest.TestCase):
    def test_badge_selects_the_scheduled_run_and_links_to_the_workflow(self):
        self.assertIn(_BADGE, _read("README.md"))

    def test_workflow_has_a_schedule_trigger(self):
        self.assertIn("\n  schedule:\n", _read(".github/workflows/validate.yml"))

    # Only the pull request checks use the network. Other runs skip this test.
    @unittest.skipUnless(
        os.environ.get("GITHUB_EVENT_NAME") == "pull_request",
        "the live badge is read only in the pull request checks",
    )
    def test_live_badge_shows_a_validation_state(self):
        with urllib.request.urlopen(_BADGE_URL, timeout=30) as response:
            image = response.read().decode("utf-8")
        # "no status" means that the query does not match a run.
        self.assertRegex(image, r"<title>Validation - (passing|failing)</title>")


if __name__ == "__main__":
    unittest.main()
