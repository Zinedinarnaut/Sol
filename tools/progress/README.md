# Sol progress tools

These are Sol adaptations of the original [AnyPS5 progress tools][upstream],
pinned to revision `05bf36ff4c9afa763e9fac33a547dad72edc2986`. The scripts in
this directory are licensed under GPL-2.0-only; see [COPYING](COPYING). The macOS
app and engine do not import or run them. This tooling is for source checkouts,
not the downloadable app.

| Original | What it does in Sol |
| --- | --- |
| [`progress.py`][progress] | Turns reviewed component milestones into the README map, badges, and a text checklist instead of scanning console-specific source. |
| [`progress_diff.py`][diff] | Compares local snapshots by milestone ID, including additions, removals, and status changes. |
| [`progress_history.py`][history] | Charts milestones at source release snapshots, starting with the first version with a roadmap. |
| [`progress_prs.py`][prs] | Previews changes from an existing local ref, the index, or the working copy. It neither downloads nor integrates pull requests. |

See [the contributor guide](../../Docs/Progress/) for commands and status
definitions.

[upstream]: https://github.com/boykopovar/AnyPS5/tree/05bf36ff4c9afa763e9fac33a547dad72edc2986/tools
[progress]: https://github.com/boykopovar/AnyPS5/blob/05bf36ff4c9afa763e9fac33a547dad72edc2986/tools/progress.py
[diff]: https://github.com/boykopovar/AnyPS5/blob/05bf36ff4c9afa763e9fac33a547dad72edc2986/tools/progress_diff.py
[history]: https://github.com/boykopovar/AnyPS5/blob/05bf36ff4c9afa763e9fac33a547dad72edc2986/tools/progress_history.py
[prs]: https://github.com/boykopovar/AnyPS5/blob/05bf36ff4c9afa763e9fac33a547dad72edc2986/tools/progress_prs.py
