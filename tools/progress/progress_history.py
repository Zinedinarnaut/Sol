#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
# Adapted for Sol on 2026-12-11.
# Chart code adapted from AnyPS5's tools/progress_history.py by boykopovar and
# contributors, revision 05bf36ff4c9afa763e9fac33a547dad72edc2986.
"""Render milestone counts from local Sol releases, without fetching tags."""

import argparse
from html import escape

import progress

WIDTH, LEFT, RIGHT, TITLE, PANEL, AXIS = 1000, 48, 150, 45, 148, 48
MAX_DOTS = 45
BACKGROUND, GRID, TEXT, MUTED = '#0d1117', '#30363d', '#e6edf3', '#9da7b3'
VERIFIED = '#58bb65'
THEME = (
    'svg[role="img"]{color-scheme:light dark;--background:#fff;--grid:#d0d7de;'
    '--text:#1f2328;--muted:#59636e;--verified:#17642a;--hit:#000}'
    '@media(prefers-color-scheme:dark){svg[role="img"]{--background:#0d1117;--grid:#30363d;'
    '--text:#e6edf3;--muted:#9da7b3;--verified:#58bb65;--hit:#fff}}'
)
SVG_STYLE = (
    '<style>' + THEME + 'svg[role="img"]{fill:var(--text)}'
    + ''.join(f'svg[role="img"] [fill="{color}"]{{fill:var(--{name})}}'
              for name, color in (('background', BACKGROUND), ('text', TEXT), ('muted', MUTED), ('verified', VERIFIED)))
    + ''.join(f'svg[role="img"] [stroke="{color}"]{{stroke:var(--{name})}}'
              for name, color in (('grid', GRID), ('muted', MUTED), ('verified', VERIFIED)))
    + 'svg[role="img"] .hit{fill:var(--hit);fill-opacity:0}.hit:hover{fill-opacity:0.06}</style>'
)


def version_key(version):
    number, separator, suffix = version.partition('-')
    parts = tuple((0, int(part)) if part.isascii() and part.isdigit() else (1, part)
                  for part in suffix.split('.')) if separator else ()
    return tuple(map(int, number.split('.'))), not separator, parts


def release_manifests(refs=(), include_worktree=False, *, root=progress.ROOT):
    explicit = bool(refs)
    if not explicit:
        tags = progress.git('tag', '--list', '--merged', 'HEAD', 'v[0-9]*', root=root)
        if tags.returncode:
            raise ValueError('could not read local release tags')
        refs = [tag for tag in tags.stdout.decode('utf-8').splitlines() if progress.VERSION.fullmatch(tag[1:])]
    versions = {}
    for ref in refs:
        try:
            manifest = progress.read_manifest(ref, root=root)
        except progress.ManifestNotFound:
            if explicit:
                raise
            continue
        version = manifest['version']
        expected = ref.removeprefix('refs/tags/')
        if expected.startswith('v') and progress.VERSION.fullmatch(expected[1:]) and expected[1:] != version:
            raise ValueError(f'{ref} points to a manifest with version {version}')
        if version in versions:
            raise ValueError(f'release history has more than one snapshot for {version}')
        versions[version] = manifest
    if not explicit or include_worktree:
        working = progress.read_manifest(root=root)
        # Do not overwrite a release snapshot when the live checklist changes.
        versions.setdefault(working['version'], working)
    return [versions[version] for version in sorted(versions, key=version_key)]


def scale(peak):
    magnitude = 1
    while peak > 20 * magnitude:
        magnitude *= 10
    step = next(s * magnitude for s in (1, 2, 5) if peak <= s * magnitude * 4) if magnitude > 1 else 5
    return step, max(step, -(-peak // step) * step)


def spread(ys, gap=15):
    out = list(ys)
    order = sorted(range(len(ys)), key=ys.__getitem__)
    for above, below in zip(order, order[1:]):
        out[below] = max(out[below], out[above] + gap)
    return out


def chart(manifests):
    if not manifests:
        raise ValueError('no release snapshots to show')
    points = [(item['version'], progress.totals(progress.milestones(item).values())) for item in manifests]
    height = TITLE + PANEL + AXIS
    base = TITLE + PANEL
    span = WIDTH - LEFT - RIGHT
    if len(points) == 1:
        xs = [LEFT + span / 2]
    else:
        xs = [LEFT + 42 + index * (span - 84) / (len(points) - 1) for index in range(len(points))]
    edges = [LEFT] + [(a + b) / 2 for a, b in zip(xs, xs[1:])] + [WIDTH - RIGHT]
    step, peak = scale(max(item['total'] for _, item in points))
    py = lambda value: base - value / peak * PANEL
    headline = 'Sol milestone history · verified and tracked by version'
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" role="img" '
           f'aria-label="{headline}" font-family="sans-serif" font-size="12" fill="{TEXT}">',
           f'<title>{headline}</title>', SVG_STYLE,
           f'<rect width="{WIDTH}" height="{height}" rx="6" fill="{BACKGROUND}"/>',
           f'<text x="{LEFT}" y="28" font-size="16" font-weight="bold">{headline}</text>']
    for tick in range(0, peak + 1, step):
        out.append(f'<line x1="{LEFT}" x2="{WIDTH - RIGHT}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" stroke="{GRID}"/>'
                   f'<text x="{LEFT - 6}" y="{py(tick) + 4:.1f}" text-anchor="end" fill="{MUTED}">{tick:,}</text>')
    done = [(x, py(item['done'])) for x, (_, item) in zip(xs, points)]
    total = [(x, py(item['total'])) for x, (_, item) in zip(xs, points)]
    line = lambda coords: ' '.join(f'{x:.1f},{y:.1f}' for x, y in coords)
    if len(points) > 1:
        out.append(f'<polygon points="{xs[0]:.1f},{base} {line(done)} {xs[-1]:.1f},{base}" fill="{VERIFIED}" opacity="0.15"/>')
        out.append(f'<polyline points="{line(total)}" fill="none" stroke="{MUTED}" stroke-width="2" stroke-dasharray="6 4"/>')
        out.append(f'<polyline points="{line(done)}" fill="none" stroke="{VERIFIED}" stroke-width="2"/>')
    if len(points) <= MAX_DOTS:
        out += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{MUTED}"/>' for x, y in total]
        out += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{VERIFIED}"/>' for x, y in done]
    _, last = points[-1]
    tracked_y, verified_y = spread([total[-1][1], done[-1][1]])
    out.append(f'<text x="{WIDTH - RIGHT + 8}" y="{tracked_y + 4:.1f}" fill="{MUTED}">Tracked {last["total"]:,}</text>'
               f'<text x="{WIDTH - RIGHT + 8}" y="{verified_y + 4:.1f}" fill="{TEXT}" font-weight="bold">'
               f'<tspan fill="{VERIFIED}">●</tspan> Verified {last["done"]:,}</text>')
    label_step = max(1, -(-len(points) // 6))
    for index, (x, (version, counts)) in enumerate(zip(xs, points)):
        left, right = edges[index:index + 2]
        label = escape('v' + version)
        out.append(f'<rect class="hit" x="{left:.1f}" y="{TITLE}" width="{right - left:.1f}" height="{PANEL}">'
                   f'<title>{label}: {counts["done"]:,} verified of {counts["total"]:,} tracked</title></rect>')
        # Keep labels readable as the number of release snapshots grows.
        if (len(points) - 1 - index) % label_step == 0:
            out.append(f'<text x="{x:.1f}" y="{base + 24}" text-anchor="middle" fill="{MUTED}">{label}</text>')
    return '\n'.join([*out, '</svg>'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('refs', metavar='REF', nargs='*', help='explicit snapshots instead of local release tags')
    parser.add_argument('--include-worktree', action='store_true', help='add the working manifest when using explicit refs')
    parser.add_argument('--check', action='store_true', help='fail if the generated chart needs updating')
    args = parser.parse_intermixed_args(argv)
    try:
        output = progress.STATUS_DIR / 'history.svg'
        content = (chart(release_manifests(args.refs, args.include_worktree)) + '\n').encode('utf-8')
        if args.check:
            if not output.is_file() or content != output.read_bytes():
                parser.error('stale history chart; run tools/progress/progress_history.py with the full set of local release tags')
        else:
            output.write_bytes(content)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
