#!/usr/bin/env python3
"""Copy the current front-wiki version into the projects' repositories (dry run by default).

    python3 -I scripts/release.py <app folder> ... [--apply]

A folder is the app folder of a work branch's worktree; it must hold
`.claude/fw-project.json`. What is copied, and where to: `fwlib/release.py`.
Only files are written; commits and PRs follow the project's own rules (`/wiki-release`).

`--apply` is refused while a source file has changes that are not committed, so the version in
the copy names exactly what was copied, and while HEAD is not on the remote's default branch.
Exit 0; 2 when refused or a folder cannot be used.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fwlib import projects, publish, release  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO_DIR)] + list(args), check=True, stdout=subprocess.PIPE,
                          timeout=30).stdout.decode("utf-8", "replace").strip()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    dirty = git("status", "--porcelain", "--", *release.SOURCES)
    if dirty:
        print("%s: 커밋하지 않은 변경이 있다\n%s" % ("refused" if args.apply else "note", dirty))
        if args.apply:
            return 2
    pushed = publish._default_ref(REPO_DIR)
    if not pushed or git("rev-list", "-1", "HEAD", "--not", pushed):
        print("%s: 원격 기본 브랜치에 없는 커밋이 있다" % ("refused" if args.apply else "note"))
        if args.apply:
            return 2
    commit, date = git("log", "-1", "--format=%H %cs").split()
    code = 0
    for folder in args.folders:
        app = folder.expanduser().resolve()
        try:
            key = projects.load(app / projects.CONFIG).key
            before = release.version_at(app)
            changes = release.release(REPO_DIR, app, {"commit": commit, "date": date}, args.apply)
        except (OSError, ValueError) as error:
            print("skipped  %s  %s" % (app, error))
            code = 2
            continue
        print("%s  %s\n  %s -> %s (%s)" % (key, app, before[:7] or "없음", commit[:7], date))
        for status in ("created", "updated", "deleted", "unchanged"):
            named = [change.path for change in changes if change.status == status]
            if named:
                print("  %-9s %d" % (status, len(named)))
                if status in ("updated", "deleted"):
                    print("\n".join("    " + name for name in named))
    if not args.apply:
        print("미리보기다. 쓰려면 --apply를 붙인다.")
    return code


if __name__ == "__main__":
    sys.exit(main())
