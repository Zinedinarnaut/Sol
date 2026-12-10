#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# Adapted for Sol on 2026-12-11.
# SVG layout and badge code adapted from AnyPS5's tools/progress.py by
# boykopovar and contributors, revision 05bf36ff4c9afa763e9fac33a547dad72edc2986.
"""Validate Sol's milestone checklist and render its status assets offline."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from html import escape
from pathlib import Path
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "Docs/Progress/milestones.json"
STATUS_DIR = ROOT / Path(MANIFEST).parent
STATUSES = {"verified": "Verified", "in-progress": "In progress", "todo": "To do"}
COLORS = {"verified": "#238636", "in-progress": "#85550a", "todo": "#495463"}
BORDER, TEXT = "#0d1117", "#ffffff"
IDENTIFIER = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*\Z")
VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
                     r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?\Z")
ANCHOR = re.compile(r"[A-Za-z0-9_.-]+\Z")


class ManifestNotFound(ValueError):
    """The checkout or requested revision predates the progress manifest."""


def unique_json_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate manifest key: {key}")
        result[key] = value
    return result


def record(value, fields, context, optional=()):
    if not isinstance(value, dict) or not set(fields) <= value.keys() or value.keys() - set(fields) - set(optional):
        raise ValueError(f"{context}: expected {', '.join(fields)}" +
                         (f" (optional: {', '.join(optional)})" if optional else ""))


def check_text(value, context):
    if (not isinstance(value, str) or not value.strip() or
            any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in value)):
        raise ValueError(f"{context}: expected a single nonempty line of text")


def check_id(value, seen, context):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError(f"{context}: invalid id {value!r}")
    if value in seen:
        raise ValueError(f"{context}: duplicate id {value}")
    seen.add(value)


def load_manifest(data: bytes | str) -> dict:
    value = json.loads(data, object_pairs_hook=unique_json_keys)
    record(value, ("schema", "version", "components"), "manifest")
    version, components = value["version"], value["components"]
    if type(value["schema"]) is not int or value["schema"] != 1:
        raise ValueError("manifest: unsupported schema (expected 1)")
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError("manifest: expected an unprefixed release version")
    if not isinstance(components, list) or not components:
        raise ValueError("manifest: components must be a nonempty list")

    component_ids, milestone_ids = set(), set()
    for component in components:
        record(component, ("id", "label", "milestones"), "component")
        check_id(component["id"], component_ids, "component")
        check_text(component["label"], component["id"])
        entries = component["milestones"]
        if not isinstance(entries, list) or not entries:
            raise ValueError(f'{component["id"]}: milestones must be a nonempty list')
        for item in entries:
            record(item, ("id", "label", "status", "note"), "milestone", ("evidence",))
            check_id(item["id"], milestone_ids, "milestone")
            check_text(item["label"], item["id"])
            check_text(item["note"], item["id"])
            if not isinstance(item["status"], str) or item["status"] not in STATUSES:
                raise ValueError(f'{item["id"]}: unknown status {item["status"]!r}')
            if "evidence" in item:
                check_text(item["evidence"], f'{item["id"]} evidence')
                path, delimiter, anchor = item["evidence"].partition("#")
                if not all(re.fullmatch(r"[A-Za-z0-9_. -]+", part) and part not in (".", "..")
                           for part in path.split("/")) or (delimiter and not ANCHOR.fullmatch(anchor)):
                    raise ValueError(f'{item["id"]}: evidence must be a repository-relative path')
    return value


def git(*args, root=ROOT):
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_TERMINAL_PROMPT": "0"}
    return subprocess.run(["git", *args], cwd=root, env=env, capture_output=True, check=False)


def read_manifest(ref: str | None = None, *, root=ROOT) -> dict:
    if ref is None:
        try:
            data = (root / MANIFEST).read_bytes()
        except FileNotFoundError as error:
            raise ManifestNotFound(MANIFEST) from error
    else:
        revision = git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}", root=root)
        if revision.returncode:
            raise ValueError(f"unknown Git ref: {ref}")
        sha = revision.stdout.decode("ascii").strip()
        entry = git("ls-tree", "--full-tree", sha, "--", MANIFEST, root=root)
        if entry.returncode:
            raise ValueError(f"cannot inspect Git tree: {ref}")
        if not entry.stdout:
            raise ManifestNotFound(f"{ref} has no {MANIFEST}")
        content = git("show", f"{sha}:{MANIFEST}", root=root)
        if content.returncode:
            raise ValueError(f"cannot read {MANIFEST} at {ref}")
        data = content.stdout
    return load_manifest(data)


def milestones(manifest):
    return {item["id"]: {**item, "component": component["id"], "component_label": component["label"]}
            for component in manifest["components"] for item in component["milestones"]}


def totals(entries):
    entries = list(entries)
    done = sum(item["status"] == "verified" for item in entries)
    total = len(entries)
    return {"done": done, "total": total, "percent": round(100 * done / total) if total else 0}


def worst_ratio(row, side):
    area = sum(row)
    return max(max(side * side * r / area ** 2, area ** 2 / (side * side * r)) for r in row)


def place(row, x, y, w, h, rects):
    thickness = sum(row) / min(w, h)
    offset = 0
    for area in row:
        length = area / thickness
        if w >= h:
            rects.append((x, y + offset, thickness, length))
        else:
            rects.append((x + offset, y, length, thickness))
        offset += length
    return (x + thickness, y, w - thickness, h) if w >= h else (x, y + thickness, w, h - thickness)


def squarify(values, x, y, w, h):
    total = sum(values)
    areas = [v * w * h / total for v in values]
    rects, row = [], []
    while areas:
        side = min(w, h)
        if not row or worst_ratio(row + [areas[0]], side) <= worst_ratio(row, side):
            row.append(areas.pop(0))
            continue
        x, y, w, h = place(row, x, y, w, h, rects)
        row = []
    if row:
        place(row, x, y, w, h, rects)
    return rects


def cells(count, x, y, w, h):
    if not count or w <= 0 or h <= 0:
        return []
    rows = max(1, min(count, round((count * h / w) ** 0.5)))
    result = []
    for r in range(rows):
        in_row = count // rows + (r < count % rows)
        cw = w / in_row
        result += [(x + c * cw, y + r * h / rows, cw, h / rows) for c in range(in_row)]
    return result


def rect(x, y, w, h, color, stroke=0.5):
    return (f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
            f'fill="{color}" stroke="{BORDER}" stroke-width="{stroke}"/>')


def text(x, y, value, size):
    return (f'<text x="{x:.2f}" y="{y:.2f}" font-family="sans-serif" font-size="{size}" fill="{TEXT}">'
            f'{escape(value)}</text>')


def badge(label, data, value=None, color=None):
    percent = data["percent"]
    color = color or ("#17642a" if percent >= 90 else "#356029" if percent >= 60 else
                      "#755315" if percent >= 30 else "#873e19")
    value = value or f"{percent}%"
    left, right = 10 + 7 * len(label), 10 + 7 * len(value)
    width = left + right
    label, value = escape(label), escape(value)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="20" role="img" aria-label="{label}: {value}">'
            f'<rect width="{left}" height="20" fill="#555"/><rect x="{left}" width="{right}" height="20" fill="{color}"/>'
            f'<g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" text-anchor="middle">'
            f'<text x="{left / 2}" y="14">{label}</text><text x="{left + right / 2}" y="14">{value}</text></g></svg>')


def render(manifest):
    width, height = 1000, 520
    components = sorted(manifest["components"], key=lambda group: -len(group["milestones"]))
    overall = totals(milestones(manifest).values())
    headline = f'Sol progress · {overall["done"]}/{overall["total"]} tracked milestones verified'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
             f'aria-label="{escape(headline)}">', f'<title>{escape(headline)}</title>',
             rect(0, 0, width, height, BORDER, 0), text(16, 29, headline, 18)]
    boxes = squarify([len(group["milestones"]) for group in components], 12, 44, width - 24, height - 88)
    for group, (x, y, w, h) in zip(components, boxes):
        counts = totals(group["milestones"])
        count_label = f'{counts["done"]}/{counts["total"]} verified'
        label = f'{group["label"]} · {count_label}'
        parts += [f'<g><title>{escape(label)}</title>', rect(x + 2, y + 2, w - 4, h - 4, "#1c2330")]
        heading_size = max(0, min(17, int((w - 18) / (0.62 * len(group["label"])))))
        header = 8
        if heading_size >= 11 and h > 68:
            parts.append(text(x + 10, y + 24, group["label"], heading_size))
            parts.append(text(x + 10, y + 42, count_label, 12))
            header = 51
        for item, (cx, cy, cw, ch) in zip(group["milestones"], cells(counts["total"], x + 5, y + header, w - 10, h - header - 5)):
            title = f'{item["label"]} — {STATUSES[item["status"]]}: {item["note"]}'
            parts += [f'<g><title>{escape(title)}</title>', rect(cx, cy, cw, ch, COLORS[item["status"]], 2), '</g>']
        parts.append('</g>')
    for index, (status, title) in enumerate(STATUSES.items()):
        x = 16 + index * 125
        parts += [rect(x, height - 26, 13, 13, COLORS[status], 0), text(x + 20, height - 15, title, 13)]
    return '\n'.join([*parts, '</svg>'])


def markdown(value):
    return re.sub(r"([\\`*_\[\]<>])", r"\\\1", value)


def render_status(manifest):
    rows = ['# Milestone checklist', '', '<!-- Generated by tools/progress/progress.py; edit milestones.json. -->',
            '', f'Release baseline: `{manifest["version"]}`.', '',
            'Counts reflect this checklist, not emulator completion or game compatibility.']
    for group in manifest["components"]:
        count = totals(group["milestones"])
        rows += ['', f'## {markdown(group["label"])} ({count["done"]}/{count["total"]} verified)', '']
        for item in group["milestones"]:
            line = f'- **{STATUSES[item["status"]]}:** {markdown(item["label"])} — {markdown(item["note"])}'
            if "evidence" in item:
                path, delimiter, anchor = item["evidence"].partition("#")
                relative = os.path.relpath(ROOT / path, STATUS_DIR)
                line += f' [Evidence]({quote(relative)}{delimiter}{anchor})'
            rows.append(line)
    return '\n'.join(rows)


def outputs(manifest):
    metal = next((item["milestones"] for item in manifest["components"] if item["id"] == "solmetal"), [])
    metal_counts = totals(metal)
    all_counts = totals(milestones(manifest).values())
    count_badge = lambda label, counts: badge(label, counts, f'{counts["done"]}/{counts["total"]} verified')
    return {"progress.svg": render(manifest), "badge-solmetal.svg": count_badge("SolMetal", metal_counts),
            "badge-milestones.svg": count_badge("milestones", all_counts), "STATUS.md": render_status(manifest)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if generated assets need updating")
    args = parser.parse_args(argv)
    try:
        stale = []
        for name, content in outputs(read_manifest()).items():
            path = STATUS_DIR / name
            expected = (content + "\n").encode("utf-8")
            if args.check:
                if not path.is_file() or path.read_bytes() != expected:
                    stale.append(name)
            else:
                path.write_bytes(expected)
        if stale:
            parser.error("stale progress assets: " + ", ".join(stale) + "; run tools/progress/progress.py")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
