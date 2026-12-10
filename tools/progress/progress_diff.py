# SPDX-License-Identifier: GPL-2.0-only
# Adapted for Sol on 2026-12-11.
# Adapted from AnyPS5's tools/progress_diff.py by boykopovar and contributors.
"""Compare two Sol milestone snapshots. Counts are not game-compatibility figures."""

import argparse
import json
import sys
from html import escape
from pathlib import Path

from progress import ROOT, ManifestNotFound, load_manifest, milestones, read_manifest


def snapshot_summary(manifest, items):
    return {
        "version": manifest["version"],
        "verified": sum(item["status"] == "verified" for item in items.values()),
        "total": len(items),
    }


def compare(base, head):
    before, after = milestones(base), milestones(head)
    changes = []
    fields = ("component", "component_label", "label", "status", "note", "evidence")
    for item_id in sorted(before.keys() | after.keys()):
        old, new = before.get(item_id), after.get(item_id)
        if old == new:
            continue
        action = "added" if old is None else "removed" if new is None else "changed"
        changes.append({
            "id": item_id,
            "action": action,
            "before": old,
            "after": new,
            "fields": [field for field in fields if old.get(field) != new.get(field)]
            if old is not None and new is not None else [],
        })
    return {
        "baseline": snapshot_summary(base, before),
        "candidate": snapshot_summary(head, after),
        "changes": changes,
    }


def read_revision(revision, *, allow_missing=False, root=ROOT):
    try:
        return read_manifest(revision, root=root)
    except ManifestNotFound:
        if not allow_missing:
            raise
        # A real commit from before the tracker was introduced is a valid baseline.
        return {"schema": 1, "version": None, "components": []}


def read_snapshot(path):
    try:
        return load_manifest(Path(path).read_bytes())
    except (OSError, ValueError, RecursionError) as error:
        raise ValueError(f"{path}: {error}") from error


def markdown_text(text):
    # A reviewed Git ref can still contain arbitrary prose in the manifest.
    # Render it as text, not as Markdown links, HTML, or mentions.
    text = escape(" ".join(text.split()), quote=False).replace("@", "&#64;")
    return "".join("\\" + char if char in "\\`*_{}[]()#+-|!~:" else char for char in text)


def markdown_report(result):
    def describe(summary):
        version = summary["version"]
        heading = markdown_text(version) if version else "no manifest"
        return f"{heading}: {summary['verified']}/{summary['total']} milestones verified"

    lines = [
        "## Milestone changes",
        "",
        f"- Baseline: {describe(result['baseline'])}",
        f"- Candidate: {describe(result['candidate'])}",
        "",
    ]
    if not result["changes"]:
        lines.append("No milestone changes.")
    for change in result["changes"]:
        old, new = change["before"], change["after"]
        label = markdown_text((new or old)["label"])
        if change["action"] == "added":
            detail = f"added ({new['status']})"
        elif change["action"] == "removed":
            detail = f"removed (was {old['status']})"
        else:
            details = []
            if "status" in change["fields"]:
                details.append(f"{old['status']} → {new['status']}")
            details.extend(f"{field.replace('_', ' ')} updated" for field in change["fields"] if field != "status")
            detail = "; ".join(details)
        lines.append(f"- {label}: {detail}")
    lines.extend(("", "These are tracker changes, not a game-compatibility or performance result."))
    return "\n".join(lines)


def render(result, output_format):
    if output_format == "json":
        return json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
    return markdown_report(result)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", help="local Git ref, or a JSON path with --files")
    parser.add_argument("candidate", help="local Git ref, or a JSON path with --files")
    parser.add_argument("--files", action="store_true", help="read two manifest files instead of Git refs")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args(argv)
    try:
        if args.files:
            base, head = (read_snapshot(path) for path in (args.baseline, args.candidate))
        else:
            base = read_revision(args.baseline, allow_missing=True)
            head = read_revision(args.candidate)
        print(render(compare(base, head), args.format))
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
