# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the Validation badge in the README.
# Run: python -m unittest discover -s tests
import pathlib
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_WORKFLOW = "https://github.com/Sythos/Classeviva-Dashboard/actions/workflows/validate.yml"
# A scheduled run always uses the default branch. A push to it starts no run.
_BADGE = f"[![Validation]({_WORKFLOW}/badge.svg?branch=main&event=schedule)]({_WORKFLOW})"


def _read(path):
    return (_ROOT / path).read_text(encoding="utf-8")


class ValidationBadgeTests(unittest.TestCase):
    def test_badge_selects_the_scheduled_run_and_links_to_the_workflow(self):
        self.assertIn(_BADGE, _read("README.md"))

    def test_workflow_has_a_schedule_trigger(self):
        self.assertIn("\n  schedule:\n", _read(".github/workflows/validate.yml"))


if __name__ == "__main__":
    unittest.main()
