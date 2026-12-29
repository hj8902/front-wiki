#!/usr/bin/env python3
"""Install the Claude Code plugins a project names, when this machine does not have them.

    python3 -I scripts/plugins.py [folder]        default: the current folder

The project names them in its `.claude/fw-project.json` (`plugins`, see `fwlib/projects.py`). The
work skills run this when a new feature starts. A plugin that is installed is left as it is: not
updated, and not switched on again when the person switched it off.

Prints one line per plugin:

    ready      <plugin>
    installed  <plugin>           a session already open sees it after /reload-plugins
    off        <plugin>           installed, switched off on this machine
    skipped    <plugin>  <why>    (no access to its marketplace, no network, no `claude` command, …)

Always exits 0: a project's work goes on without the plugin, and the work skill names what is used
in its place.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fwlib import projects  # noqa: E402

PROJECTS_DIR = Path(__file__).resolve().parent.parent / "projects"
BUDGET_SECONDS = 100  # every command of one run: inside the two minutes a tool call gets


class Claude:
    """The `claude plugin` command, within one time budget."""

    def __init__(self) -> None:
        self.until = time.monotonic() + BUDGET_SECONDS

    def run(self, *args: str) -> str:
        done = subprocess.run(["claude", "plugin"] + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=max(1, self.until - time.monotonic()),
                              env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        out = done.stdout.decode("utf-8", "replace")
        if done.returncode != 0:
            lines = (out + "\n" + done.stderr.decode("utf-8", "replace")).strip().splitlines()
            raise OSError("%s: %s" % (args[0], lines[-1].strip() if lines else "failed"))  # git says why last
        return out

    def listed(self, *args: str) -> list:
        rows = json.loads(self.run(*args, "list", "--json"))
        return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def install(claude: Claude, plugin: str, source: str) -> str:
    here = [row for row in claude.listed() if row.get("id") == plugin and row.get("scope") == "user"]
    if here:
        return "%-10s %s" % ("ready" if here[0].get("enabled", True) else "off", plugin)
    market = plugin.split("@")[1]
    if any(row.get("name") == market for row in claude.listed("marketplace")):
        claude.run("marketplace", "update", market)  # the copy here may be older than the plugin
    else:
        claude.run("marketplace", "add", source)
    claude.run("install", plugin, "--scope", "user")
    return "installed  %s" % plugin


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", nargs="?", default=".")
    folder = Path(parser.parse_args(argv).folder).resolve()
    wanted = dict(pair for project in projects.for_folder(folder, PROJECTS_DIR) for pair in project.plugins)
    claude = Claude()
    for plugin, source in wanted.items():
        try:
            print(install(claude, plugin, source))
        except subprocess.TimeoutExpired:
            print("skipped    %s  took too long" % plugin)
        except (OSError, ValueError) as error:
            print("skipped    %s  %s" % (plugin, error))
    return 0


if __name__ == "__main__":
    sys.exit(main())
