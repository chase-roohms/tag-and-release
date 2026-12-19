import io
import os
import subprocess
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import release_notes as notes


class ReleaseNotesTests(unittest.TestCase):
    def test_overview(self):
        self.assertEqual(notes.overview(r"one\ntwo\n\nthree"), "one\ntwo\n\nthree")
        self.assertEqual(notes.overview("line\nbreak"), "line\nbreak")
        self.assertEqual(notes.overview(r"\\n \t \x20 $HOME %s"), r"\n \t \x20 $HOME %s")

    def test_groups(self):
        result = notes.changes([
            ("abc", "fix(ui): align buttons (#3)", ""),
            ("def", "FEAT: add search", ""),
            ("123", "chore(deps): upgrade", ""),
            ("456", "fix: avoid a crash", ""),
            ("789", "security: tighten permissions", ""),
            ("aaa", "Update readme", ""),
        ])
        self.assertEqual(result, """### Features

- add search (def)

### Bug Fixes

- **ui** — align buttons (#3) (abc)
- avoid a crash (456)

### Chores

- **deps** — upgrade (123)

### Security

- tighten permissions (789)

### Other Changes

- Update readme (aaa)""")

    def test_breaking_changes(self):
        result = notes.changes([
            ("abc", "feat(api)!: rename field", ""),
            ("def", "fix: remove flag", "Details\n\nBREAKING CHANGE: use --new"),
        ])
        self.assertEqual(result.count("**Breaking change**"), 2)
        self.assertIn("**api**", result)

    def test_contributors(self):
        body = """## What's Changed
* @other made their first contribution in https://github.com/org/repo/pull/1
## New Contributors
* @Alice made their first contribution in https://github.com/org/repo/pull/2
* @alice made their first contribution in https://github.com/org/repo/pull/3
* @github-actions[bot] made their first contribution in https://github.com/org/repo/pull/4
- @b-ob made their first contribution in https://github.example.org/org/repo/pull/5
## Another section
* @other made their first contribution in https://github.com/org/repo/pull/6"""
        self.assertEqual(list(notes.new_contributors(body)), ["- @Alice in #2", "- @b-ob in #5"])

    @patch("subprocess.check_output")
    def test_no_contributors(self, run):
        run.side_effect = ["abc\n", "## What's Changed\n* fix by @someone"]
        self.assertEqual(notes.welcome("v1.0.0", "v1.0.1"), "")
        args = run.call_args.args[0]
        self.assertIn("target_commitish=abc", args)
        self.assertIn("previous_tag_name=v1.0.0", args)

    @patch("subprocess.check_output")
    def test_initial_release(self, run):
        run.side_effect = ["abc\0feat: launch\0\0def\0fix: typo\0body\n\0", "abc", ""]
        output = io.StringIO()
        with patch.dict(os.environ, PREVIOUS_VERSION="none", NEW_VERSION="v0.0.1",
                        INPUT_OVERVIEW_NOTE=r"Hello\nworld"), redirect_stdout(output):
            notes.main()
        self.assertIn("Hello\nworld\n\n## Changes\n\nInitial release", output.getvalue())
        self.assertIn("- launch (abc)", output.getvalue())
        self.assertIn("- typo (def)", output.getvalue())
        self.assertNotIn("previous_tag_name", str(run.call_args))

    @patch("subprocess.check_output")
    def test_api_failure(self, run):
        run.side_effect = ["abc", subprocess.CalledProcessError(1, "gh")]
        with redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(notes.welcome("v1.0.0", "v1.0.1"), "")
        self.assertIn("::warning::", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
