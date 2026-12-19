---
covers: [".codex-plugin/**", ".claude-plugin/**", "AGENTS.md", "CLAUDE.md"]
refreshed: 2026-12-19
sources: ["https://developers.openai.com/codex/skills", "https://developers.openai.com/codex/plugins/build", "https://developers.openai.com/codex/hooks"]
---

# The Codex Port — Two Manifests, One Plugin

**The hook.** Shipping to a second tool usually means maintaining a second product. It took three releases to learn that the second product was never needed — only a second label on the same box.

**The world before.** Research showed Codex speaks the same Agent-Skills standard as Claude Code, so v1 gave Codex its own bundle in `codex/`: the two core skills symlinked, the commands rewritten by hand as Codex skills, a sync rule, and a lint check comparing the copies. The copies drifted anyway, because a sync rule is a fact kept in two places. 2.0 made everything a skill and symlinked all of it, which left `codex/` holding nothing of its own but a manifest. The folder outlived its reason *(inferred)* and kept its costs: a symlink for every new skill, a lint check for the symlinks, a second README.

**The decision.** Delete the folder. Codex loads a plugin from a repository root, reading `skills/` and `hooks/hooks.json` beside its manifest, and it sets `CLAUDE_PLUGIN_ROOT` for compatibility. So the Codex manifest moved to the root (`.codex-plugin/plugin.json#"skills"`), next to Claude Code's, and both hosts now read the very same files; superpowers and ponytail already shipped this way. The two manifests are the only pair kept by hand, and the linter compares their shared fields (`scripts/lint-canon.py#MANIFEST_FIELDS = [`). The repo guide follows the same rule: `AGENTS.md` holds it, and `CLAUDE.md` is a single import (`CLAUDE.md#@AGENTS.md`).

The move changed the Codex install path, so it shipped as a major version, 3.0.0: a marketplace entry that pointed at `./codex` must now point at the repository root.

**What it means.** A new skill needs nothing per host. If you ever find yourself writing Codex-specific prose, or adding a file that exists once per host, stop — name both invocation forms in the shared file instead. And treat the install path as a promise: moving it again costs every Codex user a broken update.

See [[the-gate]] for the hooks both hosts share, [[the-lint]] for the manifest check.
