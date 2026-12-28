# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Sythos <sythos@gmail.com>
# Author: Sythos <sythos@gmail.com>
#
# Tests of the release gate. They read the workflow files and publish nothing.
# Run: python -m unittest discover -s tests
import pathlib
import re
import unittest

_WORKFLOWS = pathlib.Path(__file__).resolve().parent.parent / ".github" / "workflows"
_RELEASE = (_WORKFLOWS / "release.yml").read_text(encoding="utf-8")
_VALIDATE = (_WORKFLOWS / "validate.yml").read_text(encoding="utf-8")

_LOCAL = "./.github/workflows/validate.yml"
_TAG_ONLY = "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
_STATUS = re.compile(r"\b(always|cancelled|failure)\s*\(")
_REQUIRED = {
    "hassfest": ["home-assistant/actions/hassfest@"],
    "hacs": ["hacs/action@"],
    "changelog": [".github/scripts/release-notes.sh"],
    "pages": [
        "mkdocs build --strict --config-file pages/en/mkdocs.yml",
        "mkdocs build --strict --config-file pages/it/mkdocs.yml",
    ],
    "syntax": [
        "python -m compileall",
        "python -m unittest discover -s tests",
        "node --check custom_components/cvv_dashboard/www/cvv-dashboard-card.js",
        "node --test tests/*.test.mjs",
    ],
}


def _jobs(text):
    """Return the text of each job of one workflow, without the comments."""
    text = re.sub(r"^[ \t]*#.*\n", "", text, flags=re.M)
    parts = re.split(r"^  ([\w-]+):\n", text.split("\njobs:\n", 1)[1], flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def _value(job, key):
    found = re.search(rf"^    {key}: (.+)$", job, flags=re.M)
    return found[1].strip() if found else ""


def _needs(job):
    return re.findall(r"[\w-]+", _value(job, "needs"))


def _release_runs(release, results):
    """Apply the GitHub rule for "needs" to the release job.

    Without a status function, a job starts only if each needed job succeeds.
    """
    job = _jobs(release)["release"]
    if _STATUS.search(_value(job, "if")):
        return True
    return all(results.get(name) == "success" for name in _needs(job))


def _errors(release, validate):
    """Return the reasons why the two workflows do not protect a release."""
    errors = []
    jobs = _jobs(release)
    gate = jobs.get("validate", "")
    if _value(gate, "uses") != _LOCAL:
        errors.append("the release does not call the validation of its own commit")
    if _value(gate, "if") != _TAG_ONLY:
        errors.append("the validation does not run for each release tag")
    if not {"build-pages", "validate"} <= set(_needs(jobs["release"])):
        errors.append("the release does not wait for all checks")
    if _value(jobs["release"], "if") != _TAG_ONLY:
        errors.append("the release condition is not the tag condition")
    if not re.search(r"^  workflow_call:$", validate, flags=re.M):
        errors.append("the validation is not reusable")
    checks = _jobs(validate)
    for name, commands in _REQUIRED.items():
        for command in commands:
            if command not in checks.get(name, ""):
                errors.append(f"the check {name} does not run {command}")
    for name, job in checks.items():
        if re.search(r"^[ \t-]*(if|continue-on-error):", job, flags=re.M):
            errors.append(f"the check {name} can be skipped or ignored")
        if re.search(r"^[ \t-]*ref:", job, flags=re.M):
            errors.append(f"the check {name} reads a different commit")
    return errors


class ReleaseGateTests(unittest.TestCase):
    def test_workflows_protect_the_release(self):
        self.assertEqual(_errors(_RELEASE, _VALIDATE), [])

    def test_success_of_all_checks_starts_the_release(self):
        results = {"build-pages": "success", "validate": "success"}
        self.assertTrue(_release_runs(_RELEASE, results))

    def test_a_check_without_success_blocks_the_release(self):
        for name in ("build-pages", "validate"):
            for result in ("failure", "cancelled", "skipped", None):
                with self.subTest(job=name, result=result):
                    results = {"build-pages": "success", "validate": "success"}
                    results[name] = result
                    self.assertFalse(_release_runs(_RELEASE, results))

    def test_the_live_badge_check_is_not_in_the_gate(self):
        for text in (_RELEASE, _VALIDATE):
            self.assertNotIn("badge.yml", text)
            self.assertNotIn("check_badge", text)

    def test_the_archive_comes_after_the_gate(self):
        jobs = _jobs(_RELEASE)
        for command in ("zip -r", "actions/attest@", "gh release create"):
            with self.subTest(command=command):
                self.assertEqual(
                    [name for name, job in jobs.items() if command in job],
                    ["release"],
                )


class UnsafeWorkflowTests(unittest.TestCase):
    def _assert_rejected(self, text, old, new, other=None):
        self.assertIn(old, text)
        changed = text.replace(old, new, 1)
        if other is None:
            self.assertNotEqual(_errors(changed, _VALIDATE), [])
        else:
            self.assertNotEqual(_errors(other, changed), [])

    def test_validation_of_a_different_commit(self):
        for ref in (
            "Sythos/Classeviva-Dashboard/.github/workflows/validate.yml@main",
            "Sythos/Classeviva-Dashboard/.github/workflows/validate.yml@0123abc",
        ):
            with self.subTest(ref=ref):
                self._assert_rejected(_RELEASE, _LOCAL, ref)
        self._assert_rejected(
            _VALIDATE,
            "      - uses: actions/checkout@v5\n",
            "      - uses: actions/checkout@v5\n        with:\n          ref: main\n",
            _RELEASE,
        )

    def test_release_without_the_dependency(self):
        self._assert_rejected(
            _RELEASE, "needs: [build-pages, validate]", "needs: build-pages"
        )

    def test_release_that_ignores_a_result(self):
        for function in ("always()", "!cancelled()"):
            with self.subTest(function=function):
                condition = f"    if: {function} && {_TAG_ONLY}\n    # Do not"
                old = f"    if: {_TAG_ONLY}\n    # Do not"
                self._assert_rejected(_RELEASE, old, condition)
                changed = _RELEASE.replace(old, condition)
                self.assertTrue(_release_runs(changed, {"validate": "failure"}))

    def test_check_that_can_be_skipped_or_ignored(self):
        for line in ("if: false", "continue-on-error: true"):
            with self.subTest(line=line):
                self._assert_rejected(
                    _VALIDATE,
                    "    name: Syntax\n",
                    f"    name: Syntax\n    {line}\n",
                    _RELEASE,
                )

    def test_missing_check(self):
        self._assert_rejected(_VALIDATE, "  hassfest:\n", "  other:\n", _RELEASE)


if __name__ == "__main__":
    unittest.main()
