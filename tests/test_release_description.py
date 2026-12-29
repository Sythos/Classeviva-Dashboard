# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the update of a published release description. They publish nothing.
# They run the shell step with a false tool.
# Run: python -m unittest discover -s tests
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_WORKFLOW = (_ROOT / ".github" / "workflows" / "release-description.yml").read_text(
    encoding="utf-8"
)
_SCRIPT = _ROOT / ".github" / "scripts" / "add_release_entry.py"
_ENTRY = re.search(r'^          ENTRY: "(.+)"$', _WORKFLOW, re.M)[1]
_TAG = re.search(r"^          TAG: (\S+)$", _WORKFLOW, re.M)[1]
_NEW = (
    f"{_ENTRY}\n"
    "  The site records this SHA in `source.txt`.\n"
    "  The workflow does not let an older source replace a newer site.\n"
)
_END = "\n## What's Changed\n* A change\n\n<!-- marker -->\n"
# The false tool gives the release of the test and keeps the new description.
_GH = """#!/usr/bin/env bash
if [ "$1" = "api" ]; then cat "$RELEASE"; exit; fi
printf '%s\\n' "$@" > "$GH_ARGS"
while [ "$#" -gt 0 ]; do
  if [ "$1" = "--notes-file" ]; then cp "$2" "$NEW_BODY"; fi
  shift
done
"""


def _notes():
    return subprocess.run(
        ["bash", ".github/scripts/release-notes.sh", _TAG.removeprefix("v")],
        cwd=_ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")


class ReleaseDescriptionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        notes = _notes()
        self.assertIn(_NEW, notes)
        self.new = notes + _END
        self.old = self.new.replace(_NEW, "")

    def release(self, body):
        # The step writes release.json, so the test data has a different name.
        path = self.folder / "published.json"
        path.write_text(json.dumps({"body": body}), encoding="utf-8")
        return path

    def add(self, body):
        notes = self.folder / "notes.md"
        notes.write_text(_notes(), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(_SCRIPT), str(self.release(body)), str(notes), _ENTRY],
            capture_output=True,
            check=False,
        )
        return result.returncode, result.stdout.decode("utf-8")

    def test_adds_the_entry_and_keeps_all_the_text(self):
        self.assertEqual(self.add(self.old), (0, self.new))

    def test_keeps_the_line_ends_of_the_web_editor(self):
        old, new = (text.replace("\n", "\r\n") for text in (self.old, self.new))
        self.assertEqual(self.add(old), (0, new))

    def test_second_run_changes_nothing(self):
        self.assertEqual(self.add(self.new), (0, ""))

    def test_unexpected_description_stops_the_run(self):
        anchor = "- The release workflow now publishes the archive"
        self.assertIn(anchor, self.old)
        for body in (
            None,
            "Other text.\n",
            self.old.replace(anchor, "- Other text"),
            self.old + f"\n{_ENTRY}\n",
        ):
            with self.subTest(body=body and body[-60:]):
                code, output = self.add(body)
                self.assertNotEqual(code, 0)
                self.assertEqual(output, "")

    def step(self, body):
        tool = self.folder / "gh"
        tool.write_text(_GH, encoding="utf-8")
        tool.chmod(0o755)
        script = textwrap.dedent(
            re.search(r"^        run: \|\n((?:          .*\n|\n)+)", _WORKFLOW, re.M)[1]
        )
        result = subprocess.run(
            ["bash", "-c", script],
            cwd=_ROOT,
            env=dict(
                os.environ,
                PATH=f"{self.folder}{os.pathsep}{os.environ['PATH']}",
                RUNNER_TEMP=str(self.folder),
                GITHUB_STEP_SUMMARY=str(self.folder / "summary"),
                GITHUB_REPOSITORY="owner/repository",
                TAG=_TAG,
                ENTRY=_ENTRY,
                RELEASE=str(self.release(body)),
                GH_ARGS=str(self.folder / "arguments"),
                NEW_BODY=str(self.folder / "new.md"),
            ),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.folder / "arguments"

    def test_step_changes_only_the_description(self):
        arguments = self.step(self.old).read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            arguments[:-1],
            ["release", "edit", _TAG, "--repo", "owner/repository", "--notes-file"],
        )
        self.assertEqual((self.folder / "new.md").read_bytes(), self.new.encode("utf-8"))

    def test_step_does_not_edit_a_complete_description(self):
        self.assertFalse(self.step(self.new).exists())

    def test_only_the_job_on_main_can_write(self):
        self.assertIn("\npermissions:\n  contents: read\n", _WORKFLOW)
        self.assertIn("    if: github.ref == 'refs/heads/main'\n", _WORKFLOW)
        self.assertNotIn("pull_request", _WORKFLOW)


if __name__ == "__main__":
    unittest.main()
