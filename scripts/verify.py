#!/usr/bin/env python3
"""List project pages that need a re-check against main, or record that pages were checked.

    python3 -I scripts/verify.py --key <key>                 # which pages to look at again
    python3 -I scripts/verify.py --key <key> --fetch         # `git fetch origin` first
    python3 -I scripts/verify.py --key <key> --mark a b      # a, b were checked against origin/main now
    python3 -I scripts/verify.py --key <key> --mark-all      # every approved page was
    python3 -I scripts/verify.py --key <key> --mark a --commit <sha>   # ...against that commit

Without --mark it prints `recheck <slug>: <reason>` per page and a summary line. The reason is
`never checked` or `changed: <files the page names that changed on main since its check>`.
It never edits a page. Exit codes: 0 ok (also when pages need a re-check), 2 on an error.
"""
import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fwlib import copied, sync, verify  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--key", required=True)
    parser.add_argument("--projects-dir", type=Path, default=copied.projects_dir(ROOT))
    parser.add_argument("--local-dir", type=Path, default=copied.state_dir(ROOT))
    parser.add_argument("--ref", default=verify.DEFAULT_REF)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--mark", nargs="+", metavar="SLUG")
    parser.add_argument("--mark-all", action="store_true")
    parser.add_argument("--commit")
    args = parser.parse_args(argv)
    try:
        if args.fetch:
            root = sync._deploy_root(args.projects_dir / args.key)
            subprocess.run(["git", "-C", str(root), "fetch", "-q", "origin"], check=True)
        if args.mark or args.mark_all:
            done = verify.mark(args.key, args.projects_dir, args.local_dir,
                               None if args.mark_all else args.mark, args.commit, args.ref)
            print("marked %d page(s)" % len(done))
            return 0
        rows = verify.recheck(args.key, args.projects_dir, args.local_dir, args.ref)
        if rows is None:
            print("nothing marked yet for %s (run with --mark-all after a full check)" % args.key)
            return 0
        for slug, reason in rows:
            print("recheck %s: %s" % (slug, reason))
        never = sum(1 for _, reason in rows if reason == verify.NEVER)
        print("recheck=%d (never=%d changed=%d) against %s"
              % (len(rows), never, len(rows) - never, verify.head(args.key, args.projects_dir, args.ref)[:9]))
        return 0
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    copied.hand_over(__file__)
    sys.exit(main())
