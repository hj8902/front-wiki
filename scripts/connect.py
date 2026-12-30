#!/usr/bin/env python3
"""Connect this machine to the projects whose repositories are checked out here.

    python3 -I scripts/connect.py --repos DIR [--apply]
    python3 -I scripts/connect.py [--apply]                # in a project's copy: its own repository

A project is an app folder with `.claude/fw-project.json` on its repository's main branch. For each
one that this machine does not know yet:

1. a worktree of its repository at `<repo>/.claude/worktrees/ai-context`, on a local branch
   `ai-context` taken from main (the pages are written there, never in the person's own checkout)
2. `projects/<key>/index.md` with the `deploy_root` inside that worktree
3. the records of the pages that are already on main (`sync.py --key <key> --pull --apply`)

A project whose `deploy_root` is there is left as it is; a deleted `ai-context` worktree is made again. Nothing is pushed. Without --apply nothing is
written. Exit 0 ok, 2 when a project could not be connected.
"""
from __future__ import annotations

import argparse
import io
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sync as sync_cli  # noqa: E402
from fwlib import copied, frontmatter, incoming, projects, sync  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BRANCH = incoming.BRANCH
WORKTREE = Path(".claude") / "worktrees" / BRANCH


def ensure_worktree(repo: Path) -> Path:
    """The repository's `ai-context` worktree, made from its main when it is not there."""
    place = repo / WORKTREE
    force = []
    if (place / ".git").exists():
        return place
    if place.exists():
        raise ValueError("%s is there but is not a worktree" % place)
    incoming.fetch(repo)
    if "worktree %s\n" % place in (incoming._try(repo, "worktree", "list", "--porcelain") or ""):
        force = ["-f"]  # somebody deleted the folder and git still lists it; its branch keeps the commits
    if incoming._try(repo, "check-ignore", "-q", str(WORKTREE) + "/x") is None:
        # Kept out of the person's `git status` without touching the repository's own files.
        exclude = Path(incoming.git(repo, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude").strip())
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with open(str(exclude), "a", encoding="utf-8") as f:
            f.write("\n/.claude/worktrees/\n")
    if incoming._try(repo, "rev-parse", "--verify", "-q", "refs/heads/" + BRANCH) is not None:
        incoming.git(repo, "worktree", "add", "-q", *force, str(place), BRANCH)
    else:
        incoming.git(repo, "worktree", "add", "-q", *force, "--no-track", "-b", BRANCH, str(place), incoming.default_ref(repo))
    return place


def connect(repo: Path, project: projects.Project, projects_dir: Path, local_dir: Path, apply: bool) -> str:
    index = projects_dir / project.key / sync.INDEX_FILE
    meta, body = frontmatter.parse(index.read_text(encoding="utf-8")) if index.exists() else ({}, "")
    rel = Path(projects.prefix_of(project.folder) or ".")
    if meta.get("deploy_root"):
        there = Path(str(meta["deploy_root"])).expanduser()
        if there.is_dir():
            return "ok       %s -> %s" % (project.key, meta["deploy_root"])
        if there != Path(os.path.normpath(str(repo / WORKTREE / rel))) or (repo / WORKTREE).exists():
            raise ValueError("deploy_root is gone: %s" % meta["deploy_root"])
    if not apply:
        return "connect  %s -> %s" % (project.key, repo / WORKTREE / rel)
    root = Path(os.path.normpath(str(ensure_worktree(repo) / rel)))
    if not (root / projects.CONFIG).is_file():
        raise ValueError("%s is not on the main branch yet" % (rel / projects.CONFIG))
    meta = dict(meta, key=project.key, deploy_root=str(root))
    if rel == Path("."):
        meta["single_app"] = True
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text(frontmatter.dump(meta, body or "# %s\n" % project.key), encoding="utf-8")
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = sync_cli.main(["--key", project.key, "--pull", "--apply", "--projects-dir", str(projects_dir),
                              "--local-dir", str(local_dir)])
    taken = sum(line.startswith("taken ") for line in out.getvalue().splitlines())
    if code != 0:
        raise ValueError("connected, but `sync.py --key %s --pull` needs a look: %s"
                         % (project.key, (err.getvalue().strip().splitlines() or ["exit 2"])[-1]))
    return "connect  %s -> %s (pages=%d)" % (project.key, root, taken)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repos", type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--projects-dir", type=Path, default=copied.projects_dir(ROOT))
    parser.add_argument("--local-dir", type=Path, default=copied.state_dir(ROOT))
    args = parser.parse_args(argv)
    code, seen = 0, False
    app = copied.app_of(ROOT)
    if args.repos is None and app is None:
        parser.error("--repos is required")
    if args.repos is None:  # the project file of the copy: the main checkout may be on an older branch
        listed = [(copied.checkout_of(ROOT), [projects.load(app / projects.CONFIG)])]
    else:
        listed = [(repo, projects.inside(repo)) for repo in projects.repositories(args.repos.expanduser().resolve())]
    for repo, found in listed:
        for project in found:
            seen = True
            try:
                print(connect(repo, project, args.projects_dir, args.local_dir, args.apply))
            except (OSError, ValueError) as error:
                print("kept     %s (%s)" % (project.key, error))
                code = 2
    if not seen:
        print("none     no project file (%s) under %s" % (projects.CONFIG, args.repos))
    return code


if __name__ == "__main__":
    copied.hand_over(__file__)
    sys.exit(main())
