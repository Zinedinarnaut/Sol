# SPDX-License-Identifier: GPL-2.0-only
# Adapted for Sol on 2026-12-11.
# Adapted from AnyPS5's tools/progress_prs.py by boykopovar and contributors.
"""Summarize proposed milestone changes using only already-local Git data."""

import argparse
import sys

from progress import MANIFEST, ROOT, git, load_manifest, read_manifest
from progress_diff import compare, read_revision, render


def read_staged_manifest(*, root=ROOT):
    # Read the index blob without diff drivers, worktree filters, or lazy fetches.
    # A missing (including conflicted) index entry must not become an empty report.
    result = git("-c", "core.fsmonitor=false", "cat-file", "blob", f":{MANIFEST}", root=root)
    if result.returncode:
        raise ValueError(f"No readable staged manifest at {MANIFEST}; check that it is staged and conflict-free")
    return load_manifest(result.stdout)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="This command does not fetch, check out, merge, or run anything from the compared refs.",
    )
    parser.add_argument("baseline", help="local branch, tag, or commit to compare against")
    candidate = parser.add_mutually_exclusive_group(required=True)
    candidate.add_argument("head", nargs="?", help="already-local PR head, branch, or commit")
    candidate.add_argument("--staged", action="store_true", help="read the index version of the manifest")
    candidate.add_argument("--worktree", action="store_true", help="read the current working copy of the manifest")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args(argv)
    try:
        base = read_revision(args.baseline, allow_missing=True)
        if args.staged:
            head = read_staged_manifest()
        elif args.worktree:
            head = read_manifest()
        else:
            head = read_revision(args.head)
        print(render(compare(base, head), args.format))
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
