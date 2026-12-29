#!/usr/bin/env python3
"""Bring this machine's front-wiki up to date. The work skills run it when a new feature starts.

    python3 -I scripts/update.py

Takes the new commits of the tracked branch (fast-forward only) and, when the checkout is not the
one the last setup ran from, runs `scripts/setup_machine.sh --apply` again with the same --repos.
That brings new rules, hooks and pages into ~/.claude; hooks run from this checkout, so they follow
at once, and new lines of ~/.claude/CLAUDE.md are read from the next session on.

The wiki owner's machine is where front-wiki is edited: nothing is taken there.

Prints one line, and what setup wants a person to look at:

    owner     nothing done
    current   already up to date
    updated   <old>..<new>
    skipped   <why>   (no network, own commits, a file changed here, …)

Always exits 0: work goes on with the version that is there.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fwlib import candidates  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SETUP_FILE = "setup.json"  # written by setup_machine.sh: {"repos": …, "commit": …}
FETCH_SECONDS = 20  # with SETUP_SECONDS inside the two minutes a tool call gets
SETUP_SECONDS = 80
LOOK = ("kept ", "missing ", "not copied")


def git(top: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(top)] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          timeout=FETCH_SECONDS, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    if done.returncode != 0:
        lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise OSError("git %s: %s" % (args[0], lines[0] if lines else "failed"))
    return done.stdout.decode("utf-8", "replace").strip()


def last_setup(local_dir: Path) -> dict:
    try:
        saved = json.loads((local_dir / SETUP_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def update(top: Path, local_dir: Path) -> list:
    if candidates.is_owner(local_dir):
        return ["owner     nothing done"]
    git(top, "fetch", "-q")
    git(top, "merge", "-q", "--ff-only", "@{u}")
    head, saved = git(top, "rev-parse", "HEAD"), last_setup(local_dir)
    if saved.get("commit") == head:
        return ["current   %s" % head[:7]]
    command = ["bash", str(top / "scripts" / "setup_machine.sh"), "--apply"]
    if saved.get("repos"):
        command += ["--repos", str(saved["repos"])]
    done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=SETUP_SECONDS)
    lines = done.stdout.decode("utf-8", "replace").splitlines()
    if last_setup(local_dir).get("commit") != head:  # it stopped half way: tried again next time
        return ["skipped   setup stopped: %s" % (lines[-1] if lines else "no output")]
    return (["updated   %s..%s" % (str(saved.get("commit") or "none")[:7], head[:7])]
            + [line for line in lines if line.startswith(LOOK)])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    try:
        print("\n".join(update(ROOT, ROOT / "_local")))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("skipped   %s" % error)
    return 0


if __name__ == "__main__":
    sys.exit(main())
