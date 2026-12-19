---
covers: ["skills/stories/SKILL.md"]
refreshed: 2026-12-19
---

# One Job — The Why, and Only the Why

**The hook.** A wiki that can hold anything ends up holding everything. This one took on three jobs before it learned it could keep its promise on only one.

**The world before.** The project began with stories about code, then grew at the maker's asking: a library for deep-research results, and an index, the Atlas, listing every page. v1 told the kinds of page apart with an eight-row `kind:` table. 2.0 replaced the table with one rule — a page with `covers:` is a story, and only a story gates — and the rule exposed a split. The hook names a story when its code is read and asks about it when its code changes. Nothing ever named a library page or asked whether it was still true, and the Atlas was a second copy of the folder that a lint check had to police. The proof arrived in this repo's own canon: six months on, its single library page still argued for decisions 2.0 had reversed, under a banner admitting it.

**The decision.** One job: the why of the code. With the maker's approval, 3.0 cut the library and the Atlas. A page with `covers:` is a story about code, and only such a page gates changes (`skills/stories/SKILL.md#only such a page gates changes`); `origin.md` is the one page without it. Research that shaped a decision needs no page of its own: it rides in that story's frontmatter (`skills/stories/SKILL.md#sources:`), beside the decision it justified. And finding a story needs no index, because the hook routes by file and a `grep` lists every `covers:` when no hook runs.

**What it means.** The test for any new kind of page is whether something will prompt a reader to check it. If nothing will, it rots, and stale canon is worse than none ([[origin]]). The discipline left is honesty about `covers:` — it is the only fact that decides whether a page gates, so a page that claims code it doesn't explain, or explains code it doesn't claim, misleads the gate. One artifact still rests on the model's memory alone: the map ([[the-map]]), kept because the maker asked for it by name. Watch it for the same rot.

See [[the-gate]] for what `covers:` arms, [[the-craft]] for how a page is written.
