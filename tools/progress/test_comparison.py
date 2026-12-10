# SPDX-License-Identifier: GPL-2.0-only
"""Regression tests for the checked-out status comparison tools."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from progress import MANIFEST, ManifestNotFound, load_manifest, read_manifest
from progress_diff import compare, markdown_report, read_revision
from progress_history import chart, release_manifests
from progress_prs import read_staged_manifest


TOOL_DIR = Path(__file__).resolve().parent


def fixture(status, *, milestone_id="fixture", label="Fixture"):
    return {
        "schema": 1,
        "version": "0.3.0-preview.2",
        "components": [{
            "id": "test-component",
            "label": "Test component",
            "milestones": [{
                "id": milestone_id,
                "label": label,
                "status": status,
                "note": "One local example.",
            }],
        }],
    }


class CompareTests(unittest.TestCase):
    def test_tracks_status_and_snapshot_counts(self):
        result = compare(fixture("in-progress"), fixture("verified"))
        self.assertEqual(result["baseline"]["verified"], 0)
        self.assertEqual(result["candidate"]["verified"], 1)
        self.assertEqual(result["changes"][0]["fields"], ["status"])
        self.assertIn("in-progress → verified", markdown_report(result))

    def test_removed_and_added_milestones_are_deterministic(self):
        result = compare(fixture("verified", milestone_id="alpha"), fixture("todo", milestone_id="beta"))
        self.assertEqual([(item["id"], item["action"]) for item in result["changes"]],
                         [("alpha", "removed"), ("beta", "added")])

    def test_sanitizes_proposed_labels_in_markdown(self):
        head = fixture("todo", label="[link](https://example.com) @user <span> **bold**")
        head = load_manifest(json.dumps(head))
        report = markdown_report(compare(fixture("in-progress"), head))
        for dangerous in ("[link](https://example.com)", "@user", "<span>", " **bold**"):
            self.assertNotIn(dangerous, report)
        self.assertIn("label updated", report)

    def test_cli_rejects_conflicting_candidate_options(self):
        result = subprocess.run(
            [sys.executable, str(TOOL_DIR / "progress_prs.py"), "HEAD", "HEAD", "--staged"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("not allowed", result.stderr)


class LocalGitTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.git("commit", "-qm", "Before tracker", "--allow-empty")
        self.old = self.git("rev-parse", "HEAD").strip()
        self.path = self.root / MANIFEST
        self.path.parent.mkdir(parents=True)

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=Sol Tests", "-c", "user.email=tests@example.invalid",
             "-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null", *args],
            cwd=self.root, capture_output=True, text=True, check=True,
        ).stdout

    def write_fixture(self, status):
        self.path.write_text(json.dumps(fixture(status)), encoding="utf-8")

    def test_before_tracker_is_an_empty_baseline_but_bad_ref_is_not(self):
        self.assertEqual(read_revision(self.old, root=self.root, allow_missing=True)["components"], [])
        with self.assertRaises(ManifestNotFound):
            read_revision(self.old, root=self.root)
        for invalid in ("--help", "no-such-branch"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                read_revision(invalid, root=self.root, allow_missing=True)

    def test_reads_commit_index_and_worktree_without_writing(self):
        self.write_fixture("todo")
        self.git("add", "--", MANIFEST)
        # A changed script at the candidate ref must never be loaded by the trusted tool.
        changed_tool = self.root / "tools" / "progress" / "progress.py"
        changed_tool.parent.mkdir(parents=True)
        changed_tool.write_text("raise RuntimeError('PR code must never run')\n", encoding="utf-8")
        self.git("add", "--", str(changed_tool))
        self.git("commit", "-qm", "Candidate")
        candidate = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "--detach", self.old)
        refs_before = self.git("show-ref", "--head")

        result = subprocess.run([
            sys.executable, str(TOOL_DIR / "progress_prs.py"), self.old, candidate, "--format", "json",
        ], env={**os.environ, "GIT_DIR": str(self.root / ".git"), "GIT_WORK_TREE": str(self.root)},
            capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["candidate"]["total"], 1)
        self.assertEqual(self.git("show-ref", "--head"), refs_before)
        self.assertFalse(changed_tool.exists())

        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.write_fixture("in-progress")
        self.git("add", "--", MANIFEST)
        self.write_fixture("verified")
        staged = compare(read_manifest(candidate, root=self.root), read_staged_manifest(root=self.root))
        unstaged = compare(read_staged_manifest(root=self.root), read_manifest(root=self.root))
        self.assertEqual(staged["changes"][0]["after"]["status"], "in-progress")
        self.assertEqual(unstaged["changes"][0]["after"]["status"], "verified")

    def test_missing_index_entry_does_not_become_empty_snapshot(self):
        with self.assertRaisesRegex(ValueError, "No readable staged manifest"):
            read_staged_manifest(root=self.root)

    def test_history_uses_tagged_snapshots_and_skips_pre_tracker_releases(self):
        self.git("tag", "v0.3.0-preview.1")
        self.write_fixture("todo")
        self.git("add", "--", MANIFEST)
        self.git("commit", "-qm", "First milestone snapshot")
        self.git("tag", "v0.3.0-preview.2")
        self.write_fixture("verified")
        points = release_manifests(root=self.root)
        self.assertEqual([item["version"] for item in points], ["0.3.0-preview.2"])
        self.assertIn("0 verified of 1 tracked", chart(points))

        next_snapshot = fixture("verified")
        next_snapshot["version"] = "0.3.0-preview.3"
        self.path.write_text(json.dumps(next_snapshot), encoding="utf-8")
        points = release_manifests(root=self.root)
        self.assertEqual([item["version"] for item in points], ["0.3.0-preview.2", "0.3.0-preview.3"])
        self.assertIsNotNone(re.search(r"v0\.3\.0-preview\.3: 1 verified of 1 tracked", chart(points)))


if __name__ == "__main__":
    unittest.main()
