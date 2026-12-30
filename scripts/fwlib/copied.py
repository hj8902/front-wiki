"""Whether these scripts run from a project's copy of front-wiki, and what differs there.

`scripts/release.py` puts a copy of what a work session needs into a project's app folder,
`<app>/.claude/docs/fw/`, laid out like this repository (`wiki/`, `persona/`, `scripts/`). People who
work on the project use that copy and never need this repository. The copy is told by its MARK file.

What differs in a copy:
- the project's pages are the documents of the app the copy sits in (`docs/ai-context/`)
- what a hook writes goes under the repository's `.git`, shared by its worktrees and never committed
- the hooks step aside (`superseded`) on a machine whose `~/.claude/settings.json` already runs the
  same hook from a front-wiki checkout, so nothing is said or checked twice
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Optional

PLACE = Path(".claude") / "docs" / "fw"
MARK = "COPY.json"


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


def superseded(script) -> bool:
    """True in a copy when the person's own settings run the same hook from another folder."""
    script = Path(os.path.realpath(script))
    if app_of(script.parent.parent) is None:
        return False
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    try:
        hooks = json.loads((home / "settings.json").read_text(encoding="utf-8")).get("hooks") or {}
        commands = [str(hook.get("command") or "") for groups in hooks.values() for group in groups
                    for hook in group.get("hooks") or []]
    except (OSError, ValueError, AttributeError, TypeError):
        return False
    other = re.compile(r"(/[^\"']*/scripts/%s)(?=[\"'\s]|$)" % re.escape(script.name))
    return any(os.path.isfile(found.group(1)) for command in commands for found in [other.search(command)] if found)
