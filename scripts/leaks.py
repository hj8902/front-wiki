#!/usr/bin/env python3
"""Refuse a commit that would publish a secret, personal data or a private name.

    python3 -I scripts/leaks.py                    # what is staged, and the author's address
    python3 -I scripts/leaks.py --all              # every tracked file, as staged (before publishing)
    python3 -I scripts/leaks.py --message FILE     # a commit message

Exit 0 nothing found, 1 something found (or this is not the wiki owner's machine), 2 the check could not run (it then also stops the commit).
`scripts/setup_machine.sh` links `githooks/` into this repository's git hooks, so every commit runs
it, whoever makes it. The rules are in `fwlib/leaks.py`.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fwlib import candidates, leaks  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MAX_SHOWN = 40


def git(top: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(top)] + list(args), capture_output=True, timeout=60)
    if done.returncode != 0:
        raise OSError("git %s: %s" % (args[0], done.stderr.decode("utf-8", "replace").strip()))
    return done.stdout.decode("utf-8", "replace")


def staged(top: Path, everything: bool) -> list:
    args = ["ls-files", "-z"] if everything else ["diff", "--cached", "--name-only", "-z", "--diff-filter=d"]
    return [path for path in git(top, *args).split("\0") if path]


def check_files(top: Path, words, everything: bool) -> list:
    out = []
    for path in staged(top, everything):
        if leaks.private_path(path):
            out.append((path, 0, "올리지 않는 폴더", path.split("/", 1)[0]))
            continue
        out += [(path, 0, kind + " (파일 이름)", shown) for _n, kind, shown in leaks.find(path, words)]
        out += [(path,) + found for found in leaks.find(git(top, "show", ":" + path), words)]
    return out


SCISSORS = re.compile(r"^# -+ >8 -+$", re.M)


def check_message(text: str, words) -> list:
    """Lines with `#` too: `git commit -m` keeps them. What `commit -v` adds below its line is cut by git."""
    return [("커밋 메시지",) + found for found in leaks.find(SCISSORS.split(text, 1)[0], words)]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--message", type=Path)
    parser.add_argument("--repo-dir", type=Path, default=Path.cwd())
    parser.add_argument("--local-dir", type=Path, default=ROOT / "_local")
    args = parser.parse_args(argv)
    try:
        owner = args.all or candidates.is_owner(args.local_dir)
    except ValueError as error:
        print("공개 검사를 못 했다: %s" % error, file=sys.stderr)
        return 2
    if not owner:
        print("이 컴퓨터에서는 front-wiki에 커밋하지 않는다. 위키는 주인 컴퓨터에서만 쌓는다. 프로젝트 "
              "지식은 그 프로젝트 레포에 올린다(`/wiki-publish`). 주인 컴퓨터라면 `%s`에 "
              '`{"emails": ["<주소>"]}`를 적는다.' % (args.local_dir / candidates.OWNER_FILE), file=sys.stderr)
        return 1
    try:
        words = leaks.load_words(args.local_dir)
        if words is None:
            print("공개 검사를 못 했다: %s 가 없다. 올리면 안 되는 이름을 한 줄에 정규식 하나씩 적는다"
                  "(없으면 빈 파일)." % (args.local_dir / leaks.WORDS_FILE), file=sys.stderr)
            return 2
        if args.message:
            found = check_message(args.message.read_text(encoding="utf-8", errors="replace"), words)
        else:
            top = Path(git(args.repo_dir, "rev-parse", "--show-toplevel").strip())
            found = check_files(top, words, args.all)
            for name in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
                # The committer's own name is theirs to publish; a work address names the company.
                domain = git(top, "var", name).rpartition("@")[2].partition(">")[0]
                found += [(name, 0, "회사 이메일", m.group(0)) for w in words for m in w.finditer(domain)]
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("공개 검사를 못 했다: %s" % error, file=sys.stderr)
        return 2
    if not found:
        return 0
    print("공개하면 안 되는 것 %d건. 커밋을 멈춘다." % len(found), file=sys.stderr)
    for path, line, kind, shown in found[:MAX_SHOWN]:
        print("  %s%s  %s: %s" % (path, ":%d" % line if line else "", kind, shown), file=sys.stderr)
    if len(found) > MAX_SHOWN:
        print("  … 그 밖에 %d건" % (len(found) - MAX_SHOWN), file=sys.stderr)
    print("가짜 이름(acme, shop)이나 일반 낱말로 바꾼 뒤 다시 커밋한다. `--no-verify`로 넘기지 않는다. "
          "잘못 걸린 낱말이면 사용자에게 묻고 `_local/%s`를 고친다." % leaks.WORDS_FILE, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
