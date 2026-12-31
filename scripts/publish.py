#!/usr/bin/env python3
"""Show what waits after the digest: bundles to ask the user about, approved pages not pushed.

    python3 -I scripts/publish.py status   # review bundles not asked yet + every target's state
    python3 -I scripts/publish.py asked    # record that the review list was shown to the user
    python3 -I scripts/publish.py check    # exit 2 while anything approved is not pushed, or a project's copy is behind

`status` is the first step of `/wiki-publish`, `check` its last. `asked` is the last step of
the review report in `/wiki-digest`. In a project's copy all three belong to `/context-digest`. See `fwlib/publish.py` for why.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fwlib import candidates, copied, publish  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo-dir", type=Path, default=ROOT)
    common.add_argument("--local-dir", type=Path)
    common.add_argument("--projects-dir", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "asked", "check"):
        sub.add_parser(name, parents=[common])
    args = parser.parse_args(argv)
    local_dir = args.local_dir or copied.state_dir(args.repo_dir)
    if args.command == "asked":
        print("asked %d review bundle(s)" % len(publish.mark_asked(local_dir)))
        return 0
    found = publish.targets(args.repo_dir, args.projects_dir, local_dir=local_dir)
    left = [t for t in found if t["dirty"] or t["unpushed"] or t.get("copy")]
    if args.command == "check":
        for target in left:
            print("left %s: dirty=%d unpushed=%d%s" % (target["name"], target["dirty"], target["unpushed"],
                  "".join(" | " + issue for issue in target["issues"])))
        for target in found:
            if target.get("waiting"):
                print("waiting %s: %s" % (target["name"], target["waiting"]))
        print("published" if not left else "not published: %d target(s)" % len(left))
        return 2 if left else 0
    print("machine=%s" % ("owner" if candidates.is_owner(local_dir) else "project"))
    print("review=%d unasked=%d" % (len(publish.review_ids(local_dir)), len(publish.unasked(local_dir))))
    print("records=%s" % local_dir)
    for target in found:
        print("%s | dirty=%d unpushed=%d | branch=%s | ticket=%s | base=%s | head=%s | remote=%s | top=%s | paths=%s" % (
            target["name"], target["dirty"], target["unpushed"], target["branch"] or "-",
            target.get("ticket") or "-", target.get("base") or "-", target.get("head") or "-",
            target["remote"] or "-", target["top"], ",".join(target["paths"])))
        for issue in target["issues"]:
            print("  ! %s" % issue)
        if target.get("waiting"):
            print("  ~ %s" % target["waiting"])
    return 0


if __name__ == "__main__":
    copied.hand_over(__file__)
    sys.exit(main())
