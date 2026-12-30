#!/usr/bin/env python3
"""Carry finished work to its tally and then to the wiki digest (queue in `_local/pipeline.json`).

    python3 -I scripts/pipeline.py add <id> --title T [--key K] [--pr URL] [--main yes|no]
    python3 -I scripts/pipeline.py tallied <id> --gap _local/profile/gap/<file>.md
    python3 -I scripts/pipeline.py digested      # runs extraction, refuses while sections are unjudged
    python3 -I scripts/pipeline.py status

In a project's copy the queue is in the repository's `.git/front-wiki/`; on a machine that uses a
front-wiki checkout the copy hands the command over to it. A copy has no tally: `digested` is the
last step of `/context-digest`, and sessions of that repository are shown what waits.

`add` is the last step of a work skill's `done` (the ticket key is the id). `tallied` is the last
step of `/gap-tally`, `digested` the last step of `/wiki-digest`; it refuses while a raw section is
not judged. `hook_prompt.py` shows what is waiting on every prompt of a session whose folder is
front-wiki, and of a project's session on a machine that is not the wiki owner's. See `fwlib/pipeline.py` for why.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fwlib import copied, pipeline  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _extract(local_dir: Path) -> None:
    for script in ("extract.py", "import_memory.py"):
        subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / script),
                        "--local-dir", str(local_dir)], check=True, stdout=subprocess.DEVNULL)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--local-dir", type=Path, default=copied.state_dir(ROOT))
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("add", parents=[common])
    p.add_argument("id")
    p.add_argument("--title", required=True)
    p.add_argument("--key")
    p.add_argument("--pr")
    p.add_argument("--main", choices=("yes", "no"))
    p.add_argument("--transcript")
    p = sub.add_parser("tallied", parents=[common])
    p.add_argument("id")
    p.add_argument("--gap", type=Path, required=True)
    sub.add_parser("digested", parents=[common])
    sub.add_parser("status", parents=[common])
    args = parser.parse_args(argv)
    try:
        if args.command == "add":
            entry = pipeline.add(args.local_dir, args.id, args.title, key=args.key, pr=args.pr,
                                 on_main=None if args.main is None else args.main == "yes",
                                 transcript=args.transcript)
            print("queued %s (%s)" % (entry["id"], pipeline.stage(entry)))
        elif args.command == "tallied":
            entry = pipeline.tallied(args.local_dir, args.id, args.gap)
            print("tallied %s -> %s; next: /wiki-digest, then `pipeline.py digested`"
                  % (entry["id"], entry["tallied"]["gap"]))
        elif args.command == "digested":
            closed = pipeline.digested(args.local_dir, lambda: _extract(args.local_dir))
            print("digested %d: %s" % (len(closed), ", ".join(closed) or "-"))
        else:
            out = pipeline.lines(args.local_dir, "/context-digest" if copied.app_of(ROOT) else "/wiki-digest")
            print("\n".join(out) if out else "nothing waiting")
        return 0
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    copied.hand_over(__file__)
    sys.exit(main())
