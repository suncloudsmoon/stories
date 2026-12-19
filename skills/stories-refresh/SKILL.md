---
name: stories-refresh
description: Use when the user asks to refresh, clean up, or health-check the stories wiki (Claude Code /stories:stories-refresh, Codex $stories:stories-refresh) — reconciles stale stories with the code, prunes dead pages, and updates ARCHITECTURE.md.
---

# Refresh the stories wiki

Read the `stories` skill and its `writing.md` first. Be thorough and unafraid to delete: stale canon is worse than none.

1. **Find what moved.** A story is stale when a file it covers was committed after its `refreshed:` date — `git log -1 --format=%cs -- <covered paths>`. Without git, every story is stale.
2. **Reconcile only the stale stories.** Re-read their code. Rewrite what drifted, confirm what still holds, delete a story whose code is gone — and set `refreshed:` to today on each one you checked.
3. **Check every page mechanically** — by grep, never by re-reading code: `covers:` globs match files, anchors resolve, `[[links]]` point at pages. Turn any line-number citation into an anchor and any multi-line `covers:` into one line.
4. **Prune.** Merge duplicate stories. Resolve clear contradictions between pages and bring the rest to the user. A page without `covers:`, other than `origin.md`, is not a story: leave it alone and say it is there.
5. **Report.** Update `ARCHITECTURE.md` if the shape moved, and report what you rewrote, deleted, and added — in plain words.
