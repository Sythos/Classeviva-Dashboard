# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the source and the order of the Pages deploy. They publish nothing.
# They run the shell steps with a temporary repository and with false tools.
# Run: python -m unittest discover -s tests
import os
import pathlib
import re
import subprocess
import tempfile
import textwrap
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_WORKFLOW = (_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
_SCRIPT = _ROOT / ".github" / "scripts" / "pages-order.sh"
_URL = "https://pages.invalid/source.txt"
# The false tool gives the response that the test puts in the environment.
_CURL = """#!/usr/bin/env bash
while [ "$#" -gt 0 ]; do
  if [ "$1" = "--output" ]; then printf '%s' "$LIVE_BODY" > "$2"; fi
  shift
done
printf '%s' "$LIVE_STATUS"
"""
_GH = """#!/usr/bin/env bash
printf '%s\\n' "$@" > "$GH_ARGS"
"""


def _job(name):
    return re.search(
        rf"^  {name}:\n(.*?)(?=^  [\w-]+:$|\Z)", _WORKFLOW, re.M | re.S
    ).group(1)


def _step(job, name):
    block = re.search(
        rf"^      - name: {name}\n(.*?)(?=^      - |\Z)", _job(job), re.M | re.S
    )
    return block.group(1)


def _script(job, name):
    """Return the shell text of one step."""
    step = _step(job, name)
    block = re.search(r"^        run: \|\n((?:          .*\n|\n)+)", step, re.M)
    if block:
        return textwrap.dedent(block.group(1))
    return re.search(r"^        run: (.+)$", step, re.M).group(1)


class _Repository(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        self.repository = self.folder / "repository"
        self.repository.mkdir()
        tools = self.folder / "tools"
        tools.mkdir()
        for name, text in (("curl", _CURL), ("gh", _GH)):
            (tools / name).write_text(text, encoding="utf-8")
            (tools / name).chmod(0o755)
        self.environment = dict(
            os.environ,
            PATH=f"{tools}{os.pathsep}{os.environ['PATH']}",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_AUTHOR_NAME="Test",
            GIT_AUTHOR_EMAIL="test@example.invalid",
            GIT_COMMITTER_NAME="Test",
            GIT_COMMITTER_EMAIL="test@example.invalid",
        )
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *arguments):
        return subprocess.run(
            ["git", *arguments],
            cwd=self.repository,
            env=self.environment,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit(self, message):
        self.git("commit", "--quiet", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def bash(self, *arguments, **environment):
        return subprocess.run(
            ["bash", *arguments],
            cwd=self.repository,
            env=dict(self.environment, **environment),
            capture_output=True,
            text=True,
        )


class DeployOrderTests(_Repository):
    def order(self, source, live="", status="200"):
        result = self.bash(
            str(_SCRIPT), source, _URL, "main", LIVE_BODY=live, LIVE_STATUS=status
        )
        return result.returncode, result.stdout.strip()

    def test_deploys_that_finish_out_of_order(self):
        older = self.commit("older")
        newer = self.commit("newer")
        self.assertEqual(self.order(newer, older + "\n"), (0, "deploy"))
        self.assertEqual(self.order(older, newer + "\n"), (0, "stale"))

    def test_same_source_can_deploy_again(self):
        source = self.commit("source")
        self.assertEqual(self.order(source, source), (0, "deploy"))

    def test_side_commit_cannot_replace_the_merge_that_has_it(self):
        self.commit("base")
        self.git("checkout", "--quiet", "-b", "side")
        side = self.commit("side")
        self.git("checkout", "--quiet", "main")
        self.commit("other")
        self.git("merge", "--quiet", "--no-ff", "-m", "merge", "side")
        merge = self.git("rev-parse", "HEAD")
        self.assertEqual(self.order(side, merge), (0, "stale"))

    def test_live_site_without_a_source_file(self):
        source = self.commit("source")
        self.assertEqual(self.order(source, "Not found", "404"), (0, "deploy"))

    def test_live_source_that_is_not_in_the_history(self):
        source = self.commit("source")
        self.assertEqual(self.order(source, "0" * 40), (0, "deploy"))

    def test_unreadable_live_source_stops_the_deploy(self):
        source = self.commit("source")
        for live, status in ((source, "503"), ("<html></html>", "200")):
            with self.subTest(status=status):
                code, output = self.order(source, live, status)
                self.assertNotEqual(code, 0)
                self.assertEqual(output, "")

    def test_source_must_be_a_commit_of_main(self):
        self.commit("base")
        self.git("checkout", "--quiet", "-b", "side")
        side = self.commit("side")
        for source in (side, "main", "0" * 40):
            with self.subTest(source=source):
                code, output = self.order(source, "", "404")
                self.assertNotEqual(code, 0)
                self.assertEqual(output, "")


class WorkflowSourceTests(_Repository):
    def test_tag_source_stays_the_same_when_main_advances(self):
        tag = self.commit("release")
        output = self.folder / "output"
        summary = self.folder / "summary"
        self.git("checkout", "--quiet", "--detach", tag)
        result = self.bash(
            "-c",
            _script("build-pages", "Record the source SHA"),
            GITHUB_OUTPUT=str(output),
            GITHUB_STEP_SUMMARY=str(summary),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(output.read_text(encoding="utf-8"), f"sha={tag}\n")
        self.assertIn(tag, summary.read_text(encoding="utf-8"))

        self.git("checkout", "--quiet", "main")
        self.commit("later work")
        arguments = self.folder / "arguments"
        result = self.bash(
            "-c",
            _script("start-pages-deploy", "Run this workflow on main"),
            SOURCE_SHA=tag,
            GITHUB_REPOSITORY="owner/repository",
            GH_ARGS=str(arguments),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"source_sha={tag}", arguments.read_text(encoding="utf-8"))

    def test_build_uses_the_input_and_a_manual_run_uses_main(self):
        self.assertIn(
            "ref: ${{ inputs.source_sha || github.sha }}",
            _step("build-pages", "Check out the source"),
        )
        self.assertIn(
            "SOURCE_SHA: ${{ needs.build-pages.outputs.source_sha }}",
            _step("start-pages-deploy", "Run this workflow on main"),
        )

    def test_build_refuses_a_name_that_can_move(self):
        script = _script("build-pages", "Check the requested source SHA")
        self.assertEqual(self.bash("-c", script, SOURCE_SHA="a" * 40).returncode, 0)
        for source in ("main", "v1.0.0", "a" * 7):
            with self.subTest(source=source):
                result = self.bash("-c", script, SOURCE_SHA=source)
                self.assertNotEqual(result.returncode, 0)

    def test_order_check_reads_the_current_tip_of_main(self):
        step = _step("deploy-pages", "Check out main with the full history")
        self.assertRegex(step, r"(?m)^          ref: main$")

    def test_order_check_guards_the_deploy_in_one_group(self):
        job = _job("deploy-pages")
        self.assertIn("group: github-pages", job)
        self.assertIn("fetch-depth: 0", job)
        self.assertLess(job.index("pages-order.sh"), job.index("actions/deploy-pages@"))
        self.assertIn(
            "if: steps.order.outputs.result == 'deploy'",
            _step("deploy-pages", "Deploy to GitHub Pages"),
        )


if __name__ == "__main__":
    unittest.main()
