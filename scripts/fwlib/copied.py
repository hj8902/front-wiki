"""Whether these scripts run from a project's copy of front-wiki, and what differs there.

`scripts/release.py` puts a copy of what a work session needs into a project's app folder,
`<app>/.claude/docs/fw/`, laid out like this repository (`wiki/`, `persona/`, `scripts/`). People who
work on the project use that copy and never need this repository. The copy is told by its MARK file.

What differs in a copy:
- the project's pages are the documents of the app the copy sits in (`docs/ai-context/`)
- only that project's knowledge is gathered and approved, never a wiki page, and only what was said
  after the copy was first used here (`started`)
- what a hook writes goes under the repository's `.git`, shared by its worktrees and never committed
- the hooks step aside (`superseded`) on a machine whose `~/.claude/settings.json` already runs the
  same hook from a front-wiki checkout, so nothing is said or checked twice; the commands go on in
  that checkout (`hand_over`), so one machine keeps one set of records

Where a text in these scripts says `_local/`, a copy uses `state_dir`: `.git/front-wiki/`.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

PLACE = Path(".claude") / "docs" / "fw"
MARK = "COPY.json"
STARTED_FILE = "started"
BEFORE_FILE = "memory-before.json"
REGISTERED = "hook_prompt.py"  # the hook that tells a front-wiki checkout is in use on this machine


def app_of(root) -> Optional[Path]:
    """The app folder that holds the copy at `root`; None when `root` is front-wiki itself."""
    root = Path(root)
    return root.parents[len(PLACE.parts) - 1] if (root / MARK).is_file() else None


def _git_dir(folder: Path) -> Optional[Path]:
    """The repository's shared `.git` directory, read from the files alone."""
    for place in (folder, *folder.parents):
        entry = place / ".git"
        if entry.is_dir():
            return entry
        if entry.is_file():  # a linked worktree: "gitdir: <path>", which names the shared one in `commondir`
            try:
                own = Path(os.path.join(place, entry.read_text(encoding="utf-8").partition(":")[2].strip()))
                return Path(os.path.normpath(own / (own / "commondir").read_text(encoding="utf-8").strip()))
            except OSError:
                return None
    return None


def state_dir(root) -> Path:
    """Where the scripts at `root` keep what they write."""
    app = app_of(root)
    shared = _git_dir(app) if app else None
    return shared / "front-wiki" if shared else Path(root) / "_local"


def projects_dir(root) -> Path:
    """Where the scripts at `root` keep their records of the projects' pages."""
    return (state_dir(root) if app_of(root) else Path(root)) / "projects"


def checkout_of(root) -> Optional[Path]:
    """The person's main checkout of the repository the copy at `root` sits in."""
    app = app_of(root)
    shared = _git_dir(app) if app else None
    return shared.parent if shared else None


def started(root) -> str:
    """When the copy at `root` was first used on this machine, written down by the first call.

    UTC in the form transcripts use, so the two compare as text. What was said before is not read."""
    path = state_dir(root) / STARTED_FILE
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        path.parent.mkdir(parents=True, exist_ok=True)
        memory_before(root)
        path.write_text(now + "\n", encoding="utf-8")
        return now


def memory_before(root) -> frozenset:
    """The memory files that were there on that day. A later edit does not show which lines are new,
    so none of their text is read. Without a readable list, today's files are taken for that day's."""
    path = state_dir(root) / BEFORE_FILE
    try:
        return frozenset(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        there = sorted(str(p) for p in Path.home().glob(".claude/projects/*/memory/*.md"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(there, ensure_ascii=False), encoding="utf-8")
        return frozenset(there)


def _registered(name: str) -> str:
    """The script `name` that the person's own settings run from another folder; "" when none does."""
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    try:
        hooks = json.loads((home / "settings.json").read_text(encoding="utf-8")).get("hooks") or {}
        commands = [str(hook.get("command") or "") for groups in hooks.values() for group in groups
                    for hook in group.get("hooks") or []]
    except (OSError, ValueError, AttributeError, TypeError):
        return ""
    other = re.compile(r"(/[^\"']*/scripts/%s)(?=[\"'\s]|$)" % re.escape(name))
    return next((found.group(1) for command in commands for found in [other.search(command)]
                 if found and os.path.isfile(found.group(1))), "")


def superseded(script) -> bool:
    """True in a copy when the person's own settings run the same hook from another folder."""
    script = Path(os.path.realpath(script))
    return app_of(script.parent.parent) is not None and bool(_registered(script.name))


def hand_over(script) -> None:
    """In a copy, on a machine that uses a front-wiki checkout: go on as that checkout's same command."""
    script = Path(os.path.realpath(script))
    if app_of(script.parent.parent) is None:
        return
    there = _registered(REGISTERED)
    other = Path(there).parent / script.name if there else None
    if other is not None and other.is_file() and app_of(other.parent.parent) is None:
        os.execv(sys.executable, [sys.executable, "-I", str(other)] + sys.argv[1:])
