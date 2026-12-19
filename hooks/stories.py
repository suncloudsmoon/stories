#!/usr/bin/env python3
"""The stories gate — points the model at the story that covers a file.

One script, three hook events (hooks/hooks.json), Claude Code and Codex alike:
  PostToolUse reads — a covered file was read, by Read or by a shell command: name its story, once per session.
  PreToolUse edits  — an edit to a covered file arrived unannounced: block it once.
  Stop              — covered files changed but their story wasn't touched: remind once.
Dormant in a repo without docs/stories/. Fails open: an internal error never blocks work.

Self-test:  python3 hooks/stories.py --self-test
"""
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from collections import namedtuple
from pathlib import Path

try:
    import fcntl
except ImportError:  # shortcut: Windows has no flock; parallel events there may repeat a pointer — use msvcrt.locking if asked.
    fcntl = None

Story = namedtuple("Story", "path globs")  # path: root-relative posix; globs: compiled patterns

CANON = "docs/stories/"
QUIET = (0, "", "")
COVERS = re.compile(r"^covers:(.*)$", re.M)
FRONT = re.compile(r"---\n(.*?)\n---(?:\n|$)", re.S)
PATCH_PATH = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+)$", re.M)


def glob_regex(pattern):
    """Translate a covers: glob to a regex: ** spans directories, * and ? never cross '/'."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out)


def find_root(cwd):
    """The project root: the nearest directory holding docs/stories/, else None (dormant)."""
    for start in filter(None, [os.environ.get("CLAUDE_PROJECT_DIR"), cwd]):
        here = Path(start).resolve()
        for directory in (here, *here.parents):
            if (directory / "docs" / "stories").is_dir():
                return directory
    return None


def parse_covers(front):
    """Globs from a one-line covers: — ["a", 'b', c], optional # comment. None when absent; [] when unusable."""
    line = COVERS.search(front)
    if not line:
        return None
    listed = re.match(r"\s*\[([^\]]*)\]\s*(?:#.*)?$", line.group(1))
    items = (g.strip().strip("\"'").strip() for g in listed.group(1).split(",")) if listed else ()
    return [g for g in items if g]


def split_page(text):
    """(frontmatter, body) of a page — tolerant of CRLF and a missing final newline."""
    text = text.replace("\r\n", "\n")
    m = FRONT.match(text)
    return (m.group(1), text[m.end():]) if m else ("", text)


def load_stories(root):
    # shortcut: re-reads the canon on every event (~30 ms here); cache on docs/stories mtimes if canons reach hundreds of pages.
    stories = []
    for page in sorted((root / "docs" / "stories").rglob("*.md")):
        front, _ = split_page(page.read_text(encoding="utf-8", errors="replace"))
        globs = parse_covers(front)
        if globs:
            stories.append(Story(page.relative_to(root).as_posix(), [glob_regex(g) for g in globs]))
    return stories


def relative(root, file_path):
    """Root-relative posix path, or None when the file lies outside the project."""
    try:
        return Path(file_path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return None


def edit_targets(tool_name, tool_input):
    if tool_name == "apply_patch":  # Codex: paths live in the patch text
        command = tool_input.get("command", "")
        if isinstance(command, list):
            command = "\n".join(command)
        return [p.strip() for p in PATCH_PATH.findall(command)]
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    return [path] if path else []


def read_targets(tool_name, tool_input, base):
    """The files a read names: Read's own path, or each word of a shell command that is a file."""
    if tool_name != "Bash":
        return [tool_input["file_path"]] if tool_input.get("file_path") else []
    command = tool_input.get("command", "")
    if isinstance(command, list):
        command = " ".join(command)
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:  # an open quote, as in a heredoc body: plain words will do
        words = command.split()
    # shortcut: a file reached through a directory or a glob (`rg x src`, `cat src/*.py`) is not seen; its first edit is held back instead.
    return [w for w in dict.fromkeys(words) if os.path.isfile(os.path.join(base, w))]


def covering(stories, rel):
    return [s for s in stories if any(g.fullmatch(rel) for g in s.globs)]


def pointers(stories):
    return ", ".join(dict.fromkeys(s.path for s in stories))  # the path alone: every other word costs tokens in each session


def handle(event, root, state):
    """One hook event -> (exit code, stdout, stderr). Mutates the session state."""
    name = event.get("hook_event_name")
    base = event.get("cwd") or str(root)
    tool_input = event.get("tool_input") or {}
    stories = load_stories(root)

    def resolve(path):
        return relative(root, os.path.join(base, path))

    tool = event.get("tool_name", "")

    if name == "PostToolUse" and tool not in ("Read", "Bash"):  # an edit tool (hooks.json lists them) landed — only now does it count
        for rel in filter(None, map(resolve, edit_targets(tool, tool_input))):
            if rel.startswith(CANON):
                if rel not in state["touched"]:
                    state["touched"].append(rel)
                continue
            for s in covering(stories, rel):
                if s.path not in state["edited"]:
                    state["edited"].append(s.path)
                if s.path in state["touched"]:  # the story predates this change: ask again at Stop
                    state["touched"].remove(s.path)
        return QUIET

    if name == "PostToolUse":  # a read — Codex has no Read tool and reads through the shell
        rels = [r for r in dict.fromkeys(map(resolve, read_targets(tool, tool_input, base))) if r]
        pages = {s.path for s in stories}
        state["announced"] += [r for r in rels if r in pages and r not in state["announced"]]  # reading the story itself is the point
        lines = []
        for rel in rels:
            new = [s for s in covering(stories, rel) if s.path not in state["announced"]]
            if not new or rel.startswith(CANON):
                continue
            state["announced"] += [s.path for s in new]
            them = "it" if len(new) == 1 else "them"
            lines.append(f"`{rel}` is covered by {pointers(new)}. Read {them} before you change this file.")
        if not lines:
            return QUIET
        return 0, json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                     "additionalContext": "\n".join(lines)}}), ""

    if name == "PreToolUse":  # the gate only; edits are recorded when they land (PostToolUse)
        targets = [r for r in map(resolve, edit_targets(tool, tool_input)) if r]
        blocked = [(rel, s) for rel in targets if not rel.startswith(CANON)
                   for s in covering(stories, rel) if s.path not in state["announced"]]
        if blocked:
            # Known limit: parallel edits under one story pass once the first is blocked; the
            # pointer reaches the model in that same turn, and Codex emits no Read to wait for.
            for _, s in blocked:
                if s.path not in state["announced"]:
                    state["announced"].append(s.path)
            files = ", ".join(f"`{f}`" for f in dict.fromkeys(rel for rel, _ in blocked))
            return 2, "", f"Before editing {files}, read {pointers([s for _, s in blocked])}. Then retry."
        return QUIET

    if name == "Stop":
        if event.get("stop_hook_active"):
            return QUIET
        due = [p for p in state["edited"] if p not in state["touched"] and p not in state["reminded"]]
        if not due:
            return QUIET
        state["reminded"] += due
        # Stories only, not files: the model made those edits this turn, and a file list grows without bound.
        reason = (f"You changed code covered by {', '.join(due)}. If the why changed, rewrite it and set "
                  "refreshed: to today; if not, you're done.")
        return 0, json.dumps({"decision": "block", "reason": reason}), ""

    return QUIET


def load_state(path):
    state = {"announced": [], "edited": [], "touched": [], "reminded": []}
    try:
        saved = json.loads(Path(path).read_text())
        if isinstance(saved, dict):
            state.update({k: saved[k] for k in state if isinstance(saved.get(k), type(state[k]))})
    except (OSError, ValueError):
        pass  # missing or corrupt: start the session fresh
    return state


def run(stdin_text, data_dir):
    try:
        event = json.loads(stdin_text)
        root = find_root(event.get("cwd") or os.getcwd())
        if root is None:
            return QUIET
        session = re.sub(r"[^\w-]", "", str(event.get("session_id") or "session"))  # no path tricks
        Path(data_dir).mkdir(parents=True, exist_ok=True)
        path = Path(data_dir) / f"stories-{session}.json"
        with open(path.with_suffix(".lock"), "a") as lock:  # hosts run hooks in parallel; one session, one writer
            if fcntl:
                fcntl.flock(lock, fcntl.LOCK_EX)
            state = load_state(path)
            result = handle(event, root, state)
            scratch = path.with_suffix(f".{os.getpid()}.tmp")
            scratch.write_text(json.dumps(state))
            os.replace(scratch, path)
        return result
    except Exception:
        return QUIET  # fail open: a bug in this hook must never block the user's work


def main():
    # shortcut: hooks.json invokes `python3`; Windows without python3 on PATH gets no gate — add commandWindows if asked.
    code, out, err = run(sys.stdin.read(), os.environ.get("CLAUDE_PLUGIN_DATA") or tempfile.gettempdir())
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    return code


# ---------------------------------------------------------------- self-test

def self_test():
    passed = 0

    def check(name, condition):
        nonlocal passed
        if not condition:
            raise AssertionError(name)
        passed += 1

    story = '---\ncovers: ["src/auth/**", "src/session.py"]\nrefreshed: 2026-10-29\n---\n# Why tokens rotate\n'

    def repo(tmp, text=story):
        root = Path(tmp)
        (root / "docs/stories/sagas").mkdir(parents=True)
        (root / "docs/stories/sagas/auth.md").write_text(text)
        (root / "src/auth").mkdir(parents=True)
        return root

    def event(root, name, tool=None, **tool_input):
        e = {"session_id": "t", "cwd": str(root), "hook_event_name": name}
        if tool:
            e.update(tool_name=tool, tool_input=tool_input)
        return e

    def fresh():
        return {"announced": [], "edited": [], "touched": [], "reminded": []}

    check("globs", glob_regex("src/**").fullmatch("src/a/b.py")
          and glob_regex("src/**/x.py").fullmatch("src/x.py")
          and not glob_regex("src/*.py").fullmatch("src/a/b.py")
          and glob_regex(".github/**").fullmatch(".github/workflows/lint.yml"))

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        code, out, _ = handle(event(root, "PostToolUse", "Read", file_path="src/auth/t.py"), root, state)
        check("read_announces_once", code == 0 and "docs/stories/sagas/auth.md" in out)
        check("read_announces_once (repeat)",
              handle(event(root, "PostToolUse", "Read", file_path="src/auth/t.py"), root, state)[1] == "")

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        handle(event(root, "PostToolUse", "Read", file_path="docs/stories/sagas/auth.md"), root, state)
        check("reading_story_counts",
              handle(event(root, "PreToolUse", "Edit", file_path="src/session.py"), root, state)[0] == 0)

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        code, _, err = handle(event(root, "PreToolUse", "Edit", file_path="src/session.py"), root, state)
        check("edit_blocks_once", code == 2 and "docs/stories/sagas/auth.md" in err
              and handle(event(root, "PreToolUse", "Edit", file_path="src/session.py"), root, state)[0] == 0)

    check("apply_patch", edit_targets("apply_patch", {
        "command": "*** Begin Patch\n*** Update File: src/auth/t.py\n@@\n*** End Patch"}) == ["src/auth/t.py"])

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        (root / "src/session.py").write_text("")
        quiet = [handle(event(root, "PostToolUse", "Bash", command=c), root, state) for c in (
            "rg -n token src", "touch src/auth/new.py", "echo 'it's open && cat src/missing.py")]
        _, out, _ = handle(event(root, "PostToolUse", "Bash", command="git status; sed -n '1,9p' src/session.py|cat"),
                           root, state)
        check("shell_read_announces_once", quiet == [QUIET] * 3 and "docs/stories/sagas/auth.md" in out
              and handle(event(root, "PostToolUse", "Bash", command="cat src/session.py"), root, state) == QUIET
              and handle(event(root, "PreToolUse", "apply_patch", command="*** Update File: src/session.py"),
                         root, state)[0] == 0
              and handle(event(root, "Stop"), root, state) == QUIET)  # a shell command is a read, never an edit

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        handle(event(root, "PostToolUse", "Bash", command="cat docs/stories/sagas/auth.md"), root, state)
        check("shell_read_of_story_counts",
              handle(event(root, "PreToolUse", "Edit", file_path="src/session.py"), root, state)[0] == 0)

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        handle(event(root, "PreToolUse", "Edit", file_path="src/session.py"), root, state)  # blocked: never happened
        check("blocked_edit_not_recorded", handle(event(root, "Stop"), root, dict(state))[1] == "")
        handle(event(root, "PreToolUse", "Edit", file_path="src/session.py"), root, state)  # the retry passes the gate
        handle(event(root, "PostToolUse", "Edit", file_path="src/session.py"), root, state)  # ...and lands
        _, out, _ = handle(event(root, "Stop"), root, state)
        check("stop_reminds_once", json.loads(out)["decision"] == "block"
              and "docs/stories/sagas/auth.md" in json.loads(out)["reason"]
              and handle(event(root, "Stop"), root, state)[1] == ""
              and handle(dict(event(root, "Stop"), stop_hook_active=True), root, fresh())[1] == "")

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        handle(event(root, "PostToolUse", "Edit", file_path="src/session.py"), root, state)
        handle(event(root, "PostToolUse", "Edit", file_path="docs/stories/sagas/auth.md"), root, state)
        check("touched_story_silences_stop", handle(event(root, "Stop"), root, state)[1] == "")

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        handle(event(root, "PostToolUse", "Edit", file_path="docs/stories/sagas/auth.md"), root, state)
        handle(event(root, "PostToolUse", "Edit", file_path="src/session.py"), root, state)
        check("story_touched_before_code_still_reminds", handle(event(root, "Stop"), root, state)[1] != "")

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        handle(event(root, "PostToolUse", "Read", file_path="docs/stories/sagas/auth.md"), root, state)
        handle(event(root, "PreToolUse", "Edit", file_path="src/session.py"), root, state)  # allowed, then fails
        check("failed_edit_not_recorded", handle(event(root, "Stop"), root, state)[1] == "")

    with tempfile.TemporaryDirectory() as tmp:
        root = repo(tmp, '---\ncovers: ["src/session.py"]  # see [x]\nrefreshed: 2026-10-29\n---\n# T\n')
        check("covers_comment_with_brackets", covering(load_stories(root), "src/session.py") != [])

    with tempfile.TemporaryDirectory() as tmp:
        root = repo(tmp, story.replace("\n", "\r\n"))
        check("crlf_frontmatter", covering(load_stories(root), "src/session.py") != [])

    with tempfile.TemporaryDirectory() as tmp:
        root, state = repo(tmp), fresh()
        check("paths", relative(root, str(root / "src/session.py")) == "src/session.py"
              and relative(root, "/etc/hosts") is None
              and handle(event(root, "PreToolUse", "Edit", file_path="/etc/hosts"), root, state) == (0, "", ""))

    with tempfile.TemporaryDirectory() as tmp:
        root = repo(tmp).resolve()
        saved = os.environ.pop("CLAUDE_PROJECT_DIR", None)
        try:
            check("subdirectory_cwd", find_root(str(root / "src")) == root)
        finally:
            if saved is not None:
                os.environ["CLAUDE_PROJECT_DIR"] = saved

    with tempfile.TemporaryDirectory() as tmp:
        saved = os.environ.pop("CLAUDE_PROJECT_DIR", None)
        try:
            check("dormant", find_root(tmp) is None)
        finally:
            if saved is not None:
                os.environ["CLAUDE_PROJECT_DIR"] = saved

    with tempfile.TemporaryDirectory() as tmp:
        root = repo(tmp)
        (Path(tmp) / "stories-t.json").write_text("{broken")
        check("fails_open", run("not json", tmp) == (0, "", "")
              and load_state(Path(tmp) / "stories-t.json") == fresh())
        (Path(tmp) / "stories-t.json").write_text('{"edited": {"docs/stories/sagas/auth.md": ["src/session.py"]}}')
        check("old_state_format_starts_fresh", load_state(Path(tmp) / "stories-t.json") == fresh())

    with tempfile.TemporaryDirectory() as tmp:
        root = repo(tmp, "---\ncovers: ['src/auth/**', src/session.py]   # a comment\nrefreshed: 2026-10-29\n---\n# T\n")
        check("covers_spellings", [s.path for s in covering(load_stories(root), "src/session.py")]
              == ["docs/stories/sagas/auth.md"] and covering(load_stories(root), "src/auth/x.py") != [])

    with tempfile.TemporaryDirectory() as tmp:
        root = repo(tmp)
        for i in range(12):
            (root / f"docs/stories/sagas/s{i}.md").write_text(f'---\ncovers: ["src/f{i}.py"]\nrefreshed: 2026-10-29\n---\n# S{i}\n')
        data = Path(tmp) / "data"
        script = str(Path(__file__).resolve())
        env = dict(os.environ, CLAUDE_PLUGIN_DATA=str(data))
        env.pop("CLAUDE_PROJECT_DIR", None)
        procs = [subprocess.Popen([sys.executable, script], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, env=env)
                 for _ in range(12)]
        for i, p in enumerate(procs):
            p.stdin.write(json.dumps(event(root, "PostToolUse", "Read", file_path=f"src/f{i}.py")).encode())
            p.stdin.close()
        for p in procs:
            p.wait()
        check("parallel_events_keep_state", len(load_state(data / "stories-t.json")["announced"]) == 12)

    print(f"self-test: {passed} passed")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    sys.exit(main())
