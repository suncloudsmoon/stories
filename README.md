# stories

[![CI](https://github.com/suncloudsmoon/stories/actions/workflows/lint.yml/badge.svg)](https://github.com/suncloudsmoon/stories/actions/workflows/lint.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

![stories — capture the why, not the what. Read the covering stories, change the code, rewrite them — all in the same session.](docs/assets/hero.svg)

A plugin for Claude Code and Codex that maintains a **soul-bearing wiki** of your codebase under `docs/stories/`.

Most docs describe *what* the code does. Stories capture the *why* — the tension a decision resolved, the road not taken, what the maker cares about. The model reads the story that covers a file before changing it and rewrites the story after, so the canon stays true as the code moves.

It's a storytelling take on the LLM-wiki pattern: the same LLM-maintained, compounding knowledge base, repointed from "a knowledge base of sources" to "the soul of a codebase."

## Install (Claude Code)

```bash
claude plugin marketplace add suncloudsmoon/plugins   # registers marketplace "suncloudsmoon"
claude plugin install stories@suncloudsmoon

# or from a local clone, before it's published:
#   claude plugin marketplace add /path/to/stories
```

Restart Claude Code to load it. The plugin stays **dormant** until a repo has `docs/stories/` — run `/stories:stories-init` there to start one.

## How it works

- **A hook points; the model reads.** When the model reads or edits a file a story covers, the plugin's hook names that story — once per session. An edit that arrives before its story was named is held back once, so the story is always read first. At the end of a turn, if covered code changed and its story didn't, the hook asks once whether the why changed.
- **The model keeps the canon true.** After a change it rewrites the stories whose why shifted and updates `ARCHITECTURE.md` when the shape moved — in the same session.
- **Low friction.** It stops to ask only when your request contradicts a story.
- **Anchors, not line numbers.** Stories cite code as `path#anchor` — a name that appears in the file — so citations survive edits and break only when the thing they name does.

The exact rules live in one place: [`skills/stories/SKILL.md`](skills/stories/SKILL.md).

## Layout

```
ARCHITECTURE.md     # the shape — summary, diagram, block table, invariants
docs/stories/
  origin.md         # why the project exists, your preferences as lore
  sagas/            # stories about code — each has covers: globs
```

## Skills

- `/stories:stories-init` — start a wiki: interview you, write the origin story and `ARCHITECTURE.md`.
- `/stories:stories-refresh` — reconcile stale stories with the code, prune dead pages, update the map.

The hook needs `python3` on your `PATH`. Without it the skill still works; the model finds covering stories itself.

## Coexistence

`stories` lives in its own namespace and its own `docs/` subdir. It works **with or without** superpowers and never replaces it.

## Codex

The same plugin, from the same files: the Codex manifest, `.codex-plugin/plugin.json`, sits at the repo root beside the Claude Code one. Add this entry to the `plugins` list of a Codex marketplace file (`.agents/plugins/marketplace.json`), then enable the plugin from `/plugins`:

```json
{
  "name": "stories",
  "source": { "source": "url", "url": "https://github.com/suncloudsmoon/stories.git", "ref": "main" },
  "policy": { "installation": "AVAILABLE", "authentication": "ON_INSTALL" },
  "category": "Productivity"
}
```

Invoke the skills as `$stories:stories-init` and `$stories:stories-refresh`. Codex asks once to trust the plugin's hooks.

## Design

[`docs/specs/2026-10-29-stories-2-simplify-design.md`](docs/specs/2026-10-29-stories-2-simplify-design.md) — the 2.0 design and the evidence behind it.

## License

MIT — see [`LICENSE`](LICENSE). Copyright © 2026 suncloudsmoon.
