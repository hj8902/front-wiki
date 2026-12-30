"""Deploy approved pages: user-global layer by default, one project with --key (a project's copy: --key only).

    python3 -I scripts/sync.py [--key KEY [--pull]] [--apply] [--accept PATH] [--rebuild-index]
                               [--claude-dir ~/.claude]

Default is a dry run that prints `<status> <path>` and the diff of each target; with --key
it ends with `pages=<n> (fact=… rule=… incident=…)` and the `cleanup candidates:` list
(pages without new evidence for 180 days, or the 10 oldest above 40 pages; report only).
--apply writes; --accept PATH records the current content of PATH as ours.
--key KEY --pull fetches the project's repository and brings this machine's records in line with
its main: `taken` / `retired` pages follow main, `conflict` pages were changed on both sides and
go back to review, `overlap` names an open bundle about a page main changed (`fwlib/incoming.py`).
Dry-run unless --apply.
--rebuild-index regenerates `wiki/index.md` and `projects/*/index.md` from the page files
(topic sections; run it after editing `topic:` by hand), dry-run unless --apply.
Common options: --local-dir (state.json lives there) --wiki-dir --projects-dir.
With --key, `dangling-link: <slug>: [[target]]` (stderr) names a link in a deployed page whose
target is not a deployed page of that key.
With --key, `stale-path: <slug>: <glob>` (stderr) names a rule glob that matches nothing under
the deploy root, so the rule never loads; fix it with `candidates.py amend <id> --paths`.
Exit codes: 0 ok, 2 limit exceeded, blocked, missing or conflicting page, stale path, dangling link, or any other error.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fwlib import copied, incoming, sync, verify  # noqa: E402
from fwlib.deploy import LimitError  # noqa: E402
from fwlib.state import State  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = "state.json"
FAILING = ("blocked", "missing", "conflict")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--key")
    parser.add_argument("--pull", action="store_true",
                        help="with --key: bring the local records in line with the project's main")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--accept", type=Path, metavar="PATH")
    parser.add_argument("--rebuild-index", action="store_true")
    parser.add_argument("--local-dir", type=Path, default=copied.state_dir(REPO_DIR))
    parser.add_argument("--wiki-dir", type=Path, default=REPO_DIR / "wiki")
    parser.add_argument("--projects-dir", type=Path, default=copied.projects_dir(REPO_DIR))
    parser.add_argument("--claude-dir", type=Path, default=Path.home() / ".claude")
    return parser


def _run(args) -> int:
    if copied.app_of(REPO_DIR) and not args.key:
        raise ValueError("a project's copy has no wiki of its own to deploy: give --key")
    state_path = args.local_dir / STATE_FILE
    state = State.load(state_path)
    if args.accept is not None:
        sync.accept(state, args.accept, projects_dir=args.projects_dir)
        state.save(state_path)
        print("accepted %s" % args.accept)
        return 0
    dry_run = not args.apply
    if args.pull:
        if not args.key:
            raise ValueError("--pull needs --key")
        results = incoming.pull(args.key, args.projects_dir, state, dry_run, args.local_dir)
        if results and not dry_run:  # new metas: list them in projects/<key>/index.md
            listed = sync.rebuild_project_index(args.projects_dir / args.key, state, dry_run)
            results += [listed] if listed.status != "unchanged" else []
        problems = []
    elif args.rebuild_index:
        results = sync.rebuild_indexes(args.wiki_dir, args.projects_dir, state, dry_run)
        problems = []
    elif args.key:
        results = sync.run_project(args.key, args.wiki_dir, args.projects_dir, state, dry_run,
                                   claude_dir=args.claude_dir)
        problems = sync.project_limits(args.key, args.projects_dir)
    else:
        results = sync.run_global(args.wiki_dir, args.projects_dir, args.claude_dir, state, dry_run)
        problems = []
    for r in results:
        print("%s %s" % (r.status, r.path))
        if r.diff and (dry_run or r.status == "blocked"):
            print(r.diff, end="" if r.diff.endswith("\n") else "\n")
    if not results:
        print("nothing to do")
    if args.key:
        for line in sync.project_summary(args.key, args.projects_dir):
            print(line)
        # verify.py and its skill are the owner's
        due = [] if copied.app_of(REPO_DIR) else verify.recheck(args.key, args.projects_dir, args.local_dir)
        if due:  # advisory: pages naming files that changed on main since their last check
            print("recheck: %d page(s) (python3 -I scripts/verify.py --key %s)" % (len(due), args.key))
    for message in problems:
        print("limit: %s" % message, file=sys.stderr)
    stale = sync.stale_paths(args.key, args.projects_dir) if args.key else []
    for message in stale:  # fix with: candidates.py amend <id> --paths ..., then approve again
        print("stale-path: %s" % message, file=sys.stderr)
    dangling = sync.dangling_links(args.key, args.projects_dir) if args.key else []
    for message in dangling:  # drop the link or deploy its target, then approve again
        print("dangling-link: %s" % message, file=sys.stderr)
    if not dry_run:
        state.save(state_path)
    return 2 if problems or stale or dangling or any(r.status in FAILING for r in results) else 0


def main(argv: Optional[List[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except (LimitError, ValueError, OSError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    copied.hand_over(__file__)
    sys.exit(main())
