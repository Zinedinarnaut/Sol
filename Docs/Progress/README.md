# Sol progress

Start with the [milestone checklist](STATUS.md). Each item names what we want
to finish, where it stands, and the relevant test or developer notes. A boot,
a screenshot, or a fast scene can be good evidence for a narrow milestone;
none of those on its own means a game is playable.

- **Verified:** The named check has evidence in the public repository.
- **In progress:** There's an implementation or a test path, but it hasn't
  cleared the full check.
- **To do:** The work or promotion gate is still open.

The counts are based on the items in this tracker. The total can grow as we
find gaps. Neither the map nor the badges measure game compatibility or the
percentage of an emulator that is “done.”

## History

![Verified and total Sol milestones by release](history.svg)

The history starts at `v0.3.0-preview.2`, the first source preview with
this tracker. Earlier releases don't get a retroactive score. A tagged
snapshot stays fixed even if the live checklist changes.

## Update a milestone

Edit [`milestones.json`](milestones.json). Keep its IDs stable so diffs can
follow changes, and link to public evidence when marking an item verified.
Keep local paths, game files, and private captures out of the tracker.

From the repo root, run these with Python 3:

```sh
python3 tools/progress/progress.py
python3 tools/progress/progress_history.py
python3 tools/progress/progress_diff.py BASE_REF HEAD_REF
python3 tools/progress/progress_prs.py main --worktree
```

Commit the generated files alongside the manifest. CI checks that they're up
to date. The comparison commands only read local data; they don't check out
another branch, run code from a proposed change, or need a GitHub login.

For a release, update the manifest's `version` to match the tag without its
leading `v`, and regenerate both the status assets and the history chart.
Generate the chart from a full checkout with the previous release tags
available locally. The working manifest supplies the new point until you tag
it; the released point then comes from the tag.

The tracker adapts [AnyPS5's original scripts](../../tools/progress/README.md)
and is separate from the app.
