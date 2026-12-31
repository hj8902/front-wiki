"""Claude Code hook: refuse a `git push` of changes that `code-reviewer` has not seen.

Why: persona 7.10 and the projects' work skills say "review before every push", but only in
writing. Sessions that had read it still pushed first (2026-12-07) or answered that
no review is due (2026-12-17). The user asked for a review before every push on 2026-12-07.

Whether a push is reviewed is told by file content, never by what the session says.

1. When `code-reviewer` hands back its report (`SubagentHandback`, or its last message on
   SubagentStop) with a conclusion line, the content of every file that differs from the
   remote is fingerprinted: files of unpushed commits plus uncommitted and untracked files, as
   they are in the worktree at that moment, the reviewer's own fixes included. One line per
   review goes to `reviews.jsonl` in `_local/` (in a project's copy: `.git/fw/`). The worktree is the path on the brief's
   "워크트리"/"레포 루트" line, else another path in the brief, else the session's directory; this repository only when
   the first such line with a colon names it (`place_of`).
2. On `git push` from a Claude session, every file changed by commits that no `origin` branch
   has must match the fingerprint of the newest review that saw that same content. A merge
   commit counts only where it differs from all its parents (conflict resolution).

Refused: this app's files on a branch that is no ticket's (the session asks the user; `FW_ALLOW_BRANCH=1`
after the answer); a file no review saw in this form; a file whose newest such review ended in "푸시 보류";
merge, rebase, pull and the like (`_REWRITES`) and push in one command (the result cannot be read beforehand); a directory
this hook cannot work out. `git commit … && git push` is judged by the worktree's content.

Guarded: a repository with a project whose `.claude/fw-project.json` sets `review_before_push`
(`fwlib/projects.py`), and the wiki repository itself (this checkout and its worktrees, never by a
project's copy of this hook), as what is pushed there reaches every project without another review
(2026-12-31). Its `wiki/` is let through: pages are approved one by one before they are written, which
this hook does not check. This file names no repository. In a repository with several apps, only that
project's work: a branch of its `work_branch` form, or files in its folder. Let through: every other
repository; another app's work; commits already on the remote; the wiki repository's deployed pages and persona (still asked about on a branch that is no ticket's), not the scripts copied with them (`_PAGES`); dry runs, deletions, tags.
Whitespace is ignored, so a formatter in the commit hook does not ask for another review; in Python
files the indentation counts, as it is code there.
A change of comments alone in a script file (`_SCRIPT`) a review has seen passes too (2026-12-21:
a wrong comment is acceptable when the code is right, and such a review took 10 to 45 minutes).
Only whole-line `//` comments and `/* */` blocks that stand on their own lines count as comments,
outside template literals, and never one that holds a directive (`@ts-ignore`, `eslint-disable`
…): anything else is code, so a doubt asks for a review. A file the reviews never saw, because it
was unchanged then, passes on the same terms: only its comments differ from the remote, and a
review saw the rest of the push (2026-12-31).
A push of nothing but the wiki's copy in a project (`fwlib/release.py`) passes when every file is byte for
byte what the pushed version of this repository puts there: this hook asks for its review here
before the push, and reviewing the same files again in each project took longer than making them (2026-12-31). One other file, one changed byte, an unpushed version here
or a commit in the same command (a commit hook may still change the files), and the push is judged like any other. Files of `_PAGES` are not compared, as they are never judged; a review
that ended in "푸시 보류" on this content still holds it.
`FW_ALLOW_PUSH=1` in the command lets a push through when the user said so in this turn.

Two more checks keep a review from being repeated in full (2026-12-21: one session ran the whole
review eight times in a day; three narrow reviews left no record because their reports had no
conclusion line, so it fell back to full ones):

3. A `code-reviewer` report (300 characters or more) with no conclusion line is sent back to the
   reviewer; so is one whose "실측 필요" or "화면 미확인" lines are left open (`unfinished`).
4. A call to `code-reviewer` for a worktree where most unpushed or uncommitted files were already seen by a
   review is refused unless the brief says "재리뷰" and names every file changed since (the
   refusal lists them), plus "보류" when the last review of a file ended in "푸시 보류". So the
   re-review scope is what this hook computed, not what the session chose. A brief line
   `전체 리뷰: 사용자 지시` lets a full review through.

Limits: what the reviewer actually reads is not seen, only what the brief names; edits another session makes while the reviewer runs are taken as reviewed; pushes made
inside a script are not seen; pushes the user types in a terminal are not judged.
`FW_REVIEW_HOOK=off` turns the hook off. When the hook itself breaks the call goes
through and the user sees a warning. Standard library only.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from typing import Dict, Iterable, List, NamedTuple, Optional, Set, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fwlib import copied, projects  # noqa: E402
from hook_guard import _ALLOW_BRANCH, _GIT, _args, strip_texts  # noqa: E402
from hook_push import _CD, _TRUNKS, _VALUE_FLAGS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECTS_DIR = os.path.join(ROOT, "projects")  # the projects this checkout deploys to; absent on a reader's machine
REVIEWER = "code-reviewer"
_HEADS = re.compile(r"^refs/heads/")
_MAIN = ("refs/remotes/origin/HEAD", "refs/remotes/origin/main", "refs/remotes/origin/master")
STORE = str(copied.state_dir(ROOT) / "reviews.jsonl")

_ALLOW = re.compile(r"\bFW_ALLOW_PUSH=1\b")
_ASSIGN = re.compile(r"(?:^|[;&|\n\s])(?:export\s+)?([A-Za-z_]\w*)=(\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|]+)")
_VAR = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
_NO_PUSH = {"--dry-run", "-n", "--delete", "-d", "--tags", "--prune"}
_REWRITES = {"merge", "rebase", "pull", "cherry-pick", "revert", "am", "apply", "reset"}
_PLACE = re.compile(r"워크트리|레포 루트")
_PATH = re.compile(r"(?:~|/)[^\s`'\"<>()*,]*")
# The path a "워크트리: <path>" or "레포 루트(워크트리 경로): <path>" line gives, not one its words mention.
_GIVEN = re.compile(r"(?:워크트리|레포 루트)(?: 절대)?(?: 경로)?[`*_ ]*(?:\([^()\n]*\))?[`*_ ]*:[ \t`*_\"'<(]*(%s)" % _PATH.pattern)
_SAME = re.compile(r"같은 사본[*_`]*\s*:")
_HOLD = re.compile(r"푸시\s*보류")
_GO = re.compile(r"푸시\s*(?:가능|할 수 있|해도 (?:된|됩|좋|괜찮))")
_SPACE = re.compile(rb"\s+")
_INDENT = re.compile(rb"[ \t]*")
_FULL = re.compile(r"전체 리뷰\s*:\s*사용자 지시")
_NOTHING = "검토할 변경 없음"
_REPORT = 300
_PAGES = re.compile(r"/docs/ai-context/|/\.claude/rules/fw-[^/]+\.md$|/\.claude/wiki/|"
                    r"/\.claude/docs/fw/(?:(?:wiki|persona)/|COPY\.json$)")
_SCRIPT = re.compile(r"\.[cm]?[jt]sx?$")
_DIRECTIVE = re.compile(rb"@ts-|eslint|biome|prettier-ignore|@vite-ignore|webpack|istanbul|(?:v8|c8) ignore|@jsx|"
                        rb"@refresh|__PURE__|sourceMappingURL|<reference|@flow|@generated|@jest-environment|@vitest")

ALLOW_NOTE = ("사용자가 이 턴에 리뷰 없이 푸시하라고(또는 보류를 알고도 푸시하라고) 지시했다면 명령 앞에 "
              "`FW_ALLOW_PUSH=1`을 붙인다. 스스로 판단해 붙이지 않고, 리뷰 없이 푸시하는 것을 선택지로 내놓지도 않는다. "
              "리뷰를 끝내지 못했으면 무엇이 막았는지와 이어 가는 방법을 알린다.")
RE_REVIEW = ("앞 리뷰가 이미 있으면 전체를 다시 돌리지 않는다. 재리뷰 범위는 앞 리뷰 뒤에 바뀐 부분 전부이고, 그 밖은 넣지 "
             "않는다. 브리프에 \"재리뷰\"라고 적고 앞 리뷰의 보류 표와 사용자의 답을 그대로 넣는다. "
             "바뀐 부분마다 어느 지적을 고친 것인지, 아니면 무엇이 왜 바뀌었는지 한 줄씩 적는다. ")
R_UNSEEN = ("푸시 전 리뷰를 거치지 않은 변경이 있다 (%s). 이 레포는 푸시 전마다 `code-reviewer` 서브에이전트를 돌린다"
            "(persona 7.10). 브리프에 `워크트리: <절대 경로>` 줄을 넣어 띄우고, 리포트를 받은 뒤 리뷰어가 고친 것까지 "
            "커밋하고 다시 푸시한다. " + RE_REVIEW + ALLOW_NOTE)
R_HOLD = ("이 변경을 본 마지막 리뷰의 결론이 \"푸시 보류\"다 (%s). 보류 항목을 사용자에게 올리고 답을 받는다. "
          "답 없이 리뷰를 다시 돌려도 보류는 풀리지 않는다. 답을 받고 고칠 것이 있으면 고친 뒤 재리뷰한다. " + RE_REVIEW + ALLOW_NOTE)
R_AGAIN = ("이 작업 폴더는 이미 리뷰를 받았다(앞 리뷰가 본 파일 %d개, 그 뒤 바뀐 파일 %d개). 전체를 다시 돌리지 않는다. "
           "브리프를 고쳐 다시 부른다: \"재리뷰\"라고 적고, 범위를 아래 파일로만 잡고, 앞 리뷰의 보류 표와 "
           "사용자의 답을 그대로 넣는다. 바뀐 부분마다 어느 지적을 고친 것인지, 아니면 무엇이 왜 바뀌었는지 한 줄씩 적는다.%s\n재리뷰 대상 파일(훅이 계산함, 경로를 그대로 브리프에 넣는다):\n%s\n"
           "사용자가 이 턴에 전체 리뷰를 지시했다면 브리프에 `전체 리뷰: 사용자 지시` 줄을 넣는다. 스스로 판단해 넣지 않는다.")
R_AGAIN_HOLD = (" 마지막 리뷰가 \"푸시 보류\"로 끝난 파일이 있다. 보류 항목을 사용자에게 올려 답을 받은 뒤에 부른다"
                "(고치면 끝나는 항목은 고친 뒤). 답 없이 다시 돌려도 보류는 풀리지 않는다.")
R_NO_VERDICT = ("리포트에 결론 줄이 없어 푸시 훅이 이 리뷰를 기록하지 못한다. 리포트 첫 줄을 \"결론: 푸시 가능 …\" 또는 "
                "\"결론: 푸시 보류 …\"로 시작해 다시 낸다. 호출자가 \"발견만 보고\"라고 했어도 결론 줄은 적는다.")
R_MEASURE = ("리포트의 「실측 필요」 줄에 쟀는지가 없다 (%s). 줄마다 \"쟀다: <값>\" 또는 \"못 쟀다: <이유>\"를 "
             "적어 다시 낸다. 잴 수 있는 것은 지금 잰다. 해당 사항이 없으면 \"없음\"이라고 적는다.")
R_UNMEASURED = ("「실측 필요」에 \"못 쟀다\"가 있는데 결론이 \"푸시 가능\"이다 (%s). 재지 못한 추정은 확인이 덜 된 "
                "것이다. 결론을 \"푸시 보류\"로 내고 사람이 정할 것에 넣거나, 근거가 약하면 기각으로 옮겨 다시 낸다.")
R_SCREEN = ("「화면 미확인」 줄의 표시가 없거나 결론과 맞지 않다 (%s). 줄마다 \"로그인 요청함\", \"요청 못 함: <이유>\", "
            "\"표시 없음\" 중 하나를 적는다. \"표시 없음\"이 있으면 결론은 \"푸시 보류\"다.")
R_SPLIT = ("커밋을 바꾸는 명령(병합·리베이스·되돌리기 등)과 푸시를 한 명령에 묶으면 무엇이 푸시될지 미리 확인할 수 없다 (git %s). "
           "명령을 나눠 실행한다: 푸시는 따로 한다.")
R_NAME = ("`%s`는 티켓 브랜치가 아닌데 `%s`의 파일이 바뀌었다 (%s). 이 앱의 작업은 티켓에서 시작한다. 스스로 정하지 "
          "말고 사용자에게 묻는다: 티켓을 만들거나 있는 티켓에 이어 브랜치 이름을 바꿀지(`git branch -m <티켓 키>`), 다른 앱 "
          "작업에 딸린 변경이라 이대로 푸시할지. 사용자가 이대로 푸시하라고 답했다면 명령 앞에 `FW_ALLOW_BRANCH=1`을 붙인다.")
R_WHERE = ("푸시할 폴더를 알 수 없다 (%s). 경로를 글자 그대로 적어 다시 실행한다: "
           "`git -C /절대/경로 push …`.")


def git(directory: str, *args: str, data: Optional[bytes] = None) -> Optional[bytes]:
    done = subprocess.run(["git", "-c", "core.quotePath=false"] + list(args), cwd=directory, input=data,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60)
    return done.stdout if done.returncode == 0 else None


def line(directory: str, *args: str) -> str:
    return (git(directory, *args) or b"").decode("utf-8", "surrogateescape").strip()


def names(out: Optional[bytes]) -> Set[str]:
    parts = (p.strip(b"\n").decode("utf-8", "surrogateescape") for p in (out or b"").split(b"\0"))
    return {p for p in parts if p}


class Scope(NamedTuple):
    """What of a repository a project's review covers."""
    prefix: str       # its app folder, "" for the whole repository
    work_branch: str
    branch_name: str


def shared(directory: str) -> str:
    """The .git directory that the worktrees of a repository share, "" outside of one."""
    common = line(directory, "rev-parse", "--git-common-dir")
    return os.path.realpath(os.path.join(directory, common)) if common else ""


def own(root: str) -> bool:
    """Whether `root` is a checkout of the repository this hook belongs to, not of a project holding its copy."""
    return not copied.app_of(ROOT) and shared(ROOT) == shared(root) != ""


def judged(root: str, files: Iterable[str]) -> List[str]:
    """The files of a push a review must have seen: approved and deployed pages are not among them."""
    ours = own(root)
    return sorted(f for f in files if not _PAGES.search("/" + f) and not (ours and f.startswith("wiki/")))


def scopes(root: str) -> List[Scope]:
    """What asks for a review before a push in the repository checked out at `root`: its projects, or all of
    it when it is this repository."""
    if own(root):
        return [Scope("", "", "")]
    found = [Scope(p.prefix, p.work_branch, p.branch_name)
             for p in projects.for_folder(root, PROJECTS_DIR) if p.review_before_push]
    # What is being pushed may have switched it off: the file on the remote's main counts too.
    config = projects.CONFIG.as_posix()
    for ref in _MAIN:
        listed = names(git(root, "grep", "-l", "-z", "-E", r'"review_before_push"[[:space:]]*:[[:space:]]*true', ref,
                           "--", config, ":(glob)apps/*/" + config))
        for name in listed:  # "<ref>:<path>"
            try:
                data = json.loads(git(root, "show", name) or b"")
                patterns = [str(data.get(field) or "") for field in ("work_branch", "branch_name")]
                for pattern in patterns:
                    re.compile(pattern)
            except (ValueError, AttributeError, re.error):
                patterns = ["", ""]
            found.append(Scope(name.split(":", 1)[1][:-len(config)], *patterns))
    return list(dict.fromkeys(found))


def covered(root: str, branches: Iterable[str], files: Iterable[str]) -> bool:
    """Whether work on `branches` that changed `files` is a guarded project's, not another app's:
    a branch of its form (every branch when it names none), or a file in its folder."""
    files, branches = list(files), [b for b in branches if b]
    return any(not s.prefix or not s.work_branch or any(f.startswith(s.prefix) for f in files)
               or any(projects.search(s.work_branch, b, re.I) is not False for b in branches)
               for s in scopes(root))


def misnamed(root: str, branch: str, files: Iterable[str]) -> Optional[str]:
    """The question to put to the user: this app's files on a branch that is no ticket's."""
    if not branch or branch in _TRUNKS:
        return None
    for s in scopes(root):
        inside = sorted(f for f in files if s.prefix and f.startswith(s.prefix))
        if inside and s.branch_name and not projects.search(s.branch_name, branch, re.I):
            return R_NAME % (branch, s.prefix, listed(inside))
    return None


def target(directory: str) -> Optional[Tuple[str, str]]:
    """(worktree root, shared .git directory) when `directory` is in a guarded repository."""
    if not os.path.isdir(directory):
        return None
    root = line(directory, "rev-parse", "--show-toplevel")
    if not root or not scopes(root):
        return None
    return root, shared(directory)


def digest(content: Optional[bytes], indented: bool = False) -> Optional[str]:
    """Fingerprint without whitespace; with `indented`, line breaks and the space that starts a line count."""
    if content is None:
        return None
    if indented:
        rows = [row for row in content.splitlines() if row.strip()]
        text = b"\n".join(_INDENT.match(row).group(0) + _SPACE.sub(b"", row) for row in rows)
    else:
        text = _SPACE.sub(b"", content)
    return hashlib.sha256(text).hexdigest()[:32]


def bare(content: bytes) -> bytes:
    """Script source without the comments that stand on their own lines."""
    rows, out, at, ticks = content.split(b"\n"), [], 0, 0
    while at < len(rows):
        text = rows[at].strip()
        end = at + 1
        if ticks % 2 == 0 and text.startswith(b"/*"):
            while b"*/" not in rows[end - 1][2 if end - 1 == at else 0:] and end < len(rows):
                end += 1
        block = b"\n".join(rows[at:end])
        whole = text.startswith(b"//") or (end > at + 1 or text.startswith(b"/*")) and block.rstrip().endswith(b"*/")
        if ticks % 2 or not whole or _DIRECTIVE.search(block):
            out.append(block)
            ticks += block.count(b"`") - block.count(b"\\`")
        at = end
    return b"\n".join(out)


def prints(name: str, content: Optional[bytes]) -> Tuple[Optional[str], Optional[str]]:
    """(fingerprint, fingerprint without comments); the second is None where comments are not told apart."""
    return digest(content, name.endswith(".py")), digest(bare(content)) if content is not None and _SCRIPT.search(name) else None


def same(review: dict, name: str, now: Tuple[Optional[str], Optional[str]]) -> bool:
    """Whether the review saw this file as it is now, comments aside."""
    if name not in review["files"]:
        return False
    return review["files"][name] == now[0] or now[1] is not None and (review.get("code") or {}).get(name) == now[1]


def unpushed(root: str, rev: str) -> Set[str]:
    """Files changed by the commits of `rev` that no origin branch has."""
    return names(git(root, "log", "-z", "-c", "--no-renames", "--name-only", "--format=", rev,
                     "--not", "--remotes=origin"))


def comments_only(root: str, rev: str, now: Dict[str, Tuple[Optional[str], Optional[str]]]) -> Set[str]:
    """The files of `now` whose code is what the remote already has: only their comments changed."""
    listed = line(root, "rev-list", "--boundary", rev, "--not", "--remotes=origin").split()
    bases = [commit[1:] for commit in listed if commit.startswith("-")]
    if listed and not bases:
        return set()  # nothing on the remote to compare with
    bases = bases or [rev]
    scripts = [name for name, both in now.items() if both[1]]
    old = [in_commit(root, base, scripts) for base in bases]
    return {name for name in scripts if all(was[name][1] == now[name][1] for was in old)}


def dirty(root: str) -> Set[str]:
    return (names(git(root, "diff", "--no-renames", "--name-only", "-z", "HEAD"))
            | names(git(root, "ls-files", "--others", "--exclude-standard", "-z")))


def in_worktree(root: str, files: Iterable[str]) -> Dict[str, Tuple[Optional[str], Optional[str]]]:
    found = {}
    for name in files:
        path = os.path.join(root, name)
        content = None
        if os.path.islink(path):
            content = os.fsencode(os.readlink(path))
        elif os.path.isfile(path):
            with open(path, "rb") as f:
                content = f.read()
        found[name] = prints(name, content)
    return found


def in_commit(root: str, rev: str, files: Iterable[str]) -> Dict[str, Tuple[Optional[str], Optional[str]]]:
    files = list(files)
    ask = "".join("%s:%s\n" % (rev, name) for name in files).encode("utf-8", "surrogateescape")
    out = git(root, "cat-file", "--batch", data=ask) or b""
    found, at = {}, 0
    for name in files:
        end = out.index(b"\n", at)
        head = out[at:end].split(b" ")
        at = end + 1
        if head[-1] == b"missing":
            found[name] = (None, None)
            continue
        size = int(head[-1])
        found[name] = prints(name, out[at:at + size])
        at += size + 1
    return found


# -- recording a review ------------------------------------------------------------------------

def verdict(report: str) -> Optional[str]:
    """"ok" / "hold" from the report's conclusion line, None when it has no usable one."""
    first = next((l for l in report.strip().split("\n")[:5] if "결론" in l), "")
    if _HOLD.search(first):
        return "hold"
    return "ok" if _GO.search(first) else None


_SECTION = r"^##\s*%s[ \t]*[:：]?[ \t]*([^\n]*)\n?(.*?)(?=^##\s|^```|\Z)"
# "없음" may be followed by why ("없음. 화면은 …"), but not by words, outside quotes, that say something is left open.
_NONE = re.compile(r"^(?:[-*]\s*)?(?:(?:없음|해당 없음|0건)[.。]?$|(?:없음|해당 없음)(?=\s*[.。,:;(—–-]))")
_LEFT = re.compile(r"(?<!잘)못|다만|(?<![가-힣])단[ ,]|미확인|안 돼|안 됨|표시 없음")
_QUOTED = re.compile(r"\"[^\"]*\"|「[^」]*」|“[^”]*”")
_RULE = re.compile(r"^\|?[\s:|-]+\|?$")


def items(report: str, title: str) -> List[str]:
    """The item lines of a report section ("## <title>"), without blank lines, table rules and "없음"."""
    found = re.search(_SECTION % re.escape(title), report, re.M | re.S)
    if not found:
        return []
    lines = [found.group(1)] + found.group(2).split("\n")
    return [l.strip() for l in lines if l.strip() and not _RULE.match(l.strip())
            and not (_NONE.match(l.strip()) and not _LEFT.search(_QUOTED.sub("", l)))]


def unfinished(report: str, result: str) -> Optional[str]:
    """Why a report with a conclusion still goes back: a "실측 필요" line that does not say whether it
    was measured, an unmeasured one under "푸시 가능", a "화면 미확인" line that does not say
    whether a login was asked for, or one marked "표시 없음" under "푸시 가능". These were skipped in practice: the caller pushed and never came back."""
    measure = items(report, "실측 필요")
    bare_lines = [l for l in measure if "쟀다" not in l]
    if bare_lines:
        return R_MEASURE % bare_lines[0][:80]
    missed = [l for l in measure if "못 쟀다" in l]
    if missed and result == "ok":
        return R_UNMEASURED % missed[0][:80]
    screen = items(report, "화면 미확인")
    unmarked = [l for l in screen if not re.search(r"요청함|요청 못 함|표시 없음", l)]
    if unmarked:
        return R_SCREEN % unmarked[0][:80]
    silent = [l for l in screen if "표시 없음" in l]
    if silent and result == "ok":
        return R_SCREEN % silent[0][:80]
    return None


def places(brief: str, cwd: str) -> List[str]:
    """Directories the brief may mean, best guess first."""
    labelled, others = [], []
    for text in brief.split("\n"):
        text = _SAME.split(text)[0]  # after it: the other repository, whose review looks at the copy
        mark = _PLACE.search(text)
        for found in _PATH.finditer(text):
            near = mark is not None and found.start() > mark.start()
            (labelled if near else others).append(os.path.expanduser(found.group(0)))
    return labelled + others + [cwd]


def brief_of(event: dict) -> str:
    """The first user message of the subagent's transcript."""
    main, agent = str(event.get("transcript_path") or ""), str(event.get("agent_id") or "")
    folder = os.path.join(re.sub(r"\.jsonl$", "", main), "subagents")
    for path in (str(event.get("agent_transcript_path") or ""), os.path.join(folder, "agent-%s.jsonl" % agent), main):
        if "agent-" not in os.path.basename(path) or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            for text in f:
                message = json.loads(text).get("message") or {}
                if message.get("role") == "user":
                    content = message.get("content")
                    if isinstance(content, str):
                        return content
                    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict))
    return ""


def place_of(brief: str, cwd: str) -> Optional[Tuple[str, str]]:
    """The guarded worktree a brief means, None when it means none. This repository only when it is
    the worktree the brief gives (`_GIVEN`): briefs for other work point at its pages, and sessions sit in it."""
    given = _GIVEN.search(brief)
    where = target(os.path.expanduser(given.group(1))) if given else None
    if where and own(where[0]):
        return where
    return next((where for where in map(target, places(brief, cwd)) if where and not own(where[0])), None)


def record(event: dict, report: str, store: str) -> Optional[str]:
    """Why the report must go back to the reviewer (a guarded worktree: no conclusion line, or an
    unfinished "실측 필요"/"화면 미확인" section), else None after recording the review."""
    result = verdict(report)
    where = place_of(brief_of(event), str(event.get("cwd") or ""))
    if where is None:
        return None
    if result is None:
        # a short note is not a report
        return R_NO_VERDICT if len(report) >= _REPORT and _NOTHING not in report else None
    why = unfinished(report, result)
    if why:
        return why
    root, common = where
    now = in_worktree(root, sorted(unpushed(root, "HEAD") | dirty(root)))
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "repo": common, "root": root, "verdict": result,
             "session": event.get("session_id"), "agent": event.get("agent_id"),
             "files": {name: both[0] for name, both in now.items()},
             "code": {name: both[1] for name, both in now.items() if both[1]}}
    os.makedirs(os.path.dirname(store), exist_ok=True)
    with open(store, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=True) + "\n")
    return None


def recall(brief: str, cwd: str, store: str) -> Optional[str]:
    """Why this call to the reviewer is refused: a full review where a re-review is due."""
    where = None if _FULL.search(brief) else place_of(brief, cwd)
    if where is None:
        return None
    root, common = where
    changed = unpushed(root, "HEAD") | dirty(root)
    if not covered(root, [line(root, "branch", "--show-current")], changed):
        return None  # another app's work
    files = judged(root, changed)
    now, past = in_worktree(root, files), reviews(store, common)
    seen, unseen, held = 0, [], False
    for name in files:
        last = next((r for r in past if same(r, name, now[name])), None)
        if last is None:
            unseen.append(name)
        else:
            seen += 1
            held = held or last["verdict"] != "ok"
    if seen and unseen:
        same_code = comments_only(root, "HEAD", {name: now[name] for name in unseen})
        unseen = [name for name in unseen if name not in same_code]
    if seen <= len(unseen):
        return None  # mostly new work: a full review is due
    if "재리뷰" in brief and all(name in brief for name in unseen) and (not held or "보류" in brief):
        return None
    return R_AGAIN % (seen, len(unseen), R_AGAIN_HOLD if held else "", "\n".join(unseen) or "(바뀐 파일 없음)")


# -- judging a push ----------------------------------------------------------------------------

def reviews(store: str, common: str) -> List[dict]:
    """This repository's reviews, newest first."""
    try:
        with open(store, encoding="utf-8") as f:
            rows = [json.loads(text) for text in f if text.strip()]
    except FileNotFoundError:
        return []
    return [r for r in reversed(rows) if r.get("repo") == common]


def expand(text: str, command: str) -> str:
    values = {"HOME": os.path.expanduser("~")}
    for name, value in _ASSIGN.findall(command):
        values[name] = value.strip("\"'")
    for _ in range(3):
        text = _VAR.sub(lambda m: values.get(m.group(1) or m.group(2), m.group(0)), text)
    return os.path.expanduser(text)


def calls(command: str, cwd: str) -> List[Tuple[str, str, List[str]]]:
    """(directory, subcommand, its words) for each git call, in order."""
    found = []
    for call in _GIT.finditer(command):
        words, at, directory = _args(call.group(1)), 0, None
        while at < len(words) and words[at].startswith("-"):
            if words[at] == "-C" and at + 1 < len(words):
                directory = words[at + 1]
            at += 2 if words[at] in ("-C", "-c", "--git-dir", "--work-tree") else 1
        if at >= len(words):
            continue
        if directory is None:
            moves = _CD.findall(command[:call.start()])
            directory = moves[-1].strip("\"'") if moves else cwd
        directory = os.path.join(cwd, expand(directory, command))
        found.append((directory, words[at], words[at + 1:]))
    return found


def pushed_revs(words: List[str]) -> List[Tuple[str, str]]:
    """(local side, branch on the remote) of every refspec, ("HEAD", "") when there is none."""
    plain, skip = [], False
    for word in words:
        if skip:
            skip = False
        elif word in _VALUE_FLAGS:
            skip = True
        elif not word.startswith("-"):
            plain.append(word)
    revs = [ref.lstrip("+").partition(":") for ref in plain[1:]]
    return [(local, _HEADS.sub("", there)) for local, _, there in revs if local] if revs else [("HEAD", "")]


def listed(files: List[str]) -> str:
    return ", ".join(files[:8]) + (" 외 %d개" % (len(files) - 8) if len(files) > 8 else "")


def released(root: str, rev: str, files: List[str]) -> bool:
    """Whether `files` of the commit `rev` are only the wiki's copy, as released from here."""
    if copied.app_of(ROOT):
        return False  # a project's copy cannot tell: the original is not on this machine
    prefix = next((s.prefix for s in scopes(root) if all(f.startswith(s.prefix) for f in files)), None)
    if prefix is None:
        return False
    try:
        from pathlib import Path
        from fwlib import release
        if not all(release.holds(name[len(prefix):]) for name in files):
            return False  # told by the names alone, so other work does not wait for the comparison
        now = {}
        for name in files:
            content = git(root, "cat-file", "blob", "%s:%s" % (rev, name))
            if content is None and git(root, "ls-tree", rev, "--", name) != b"":
                return False  # there, but no file: a nested repository
            now[name[len(prefix):]] = content
        return release.untouched(Path(ROOT), Path(root) / prefix, now)
    except Exception:  # noqa: BLE001 - this repository in the middle of an edit, a settings file that does not parse:
        return False  # an error that reached `main` would let the push through


def judge(root: str, common: str, rev: str, there: str, with_commit: bool, name_ok: bool, store: str) -> Optional[str]:
    """`rev` goes to the branch `there` ("": the branch of the same name)."""
    current = with_commit and line(root, "rev-parse", rev) == line(root, "rev-parse", "HEAD")
    files = unpushed(root, rev) | (dirty(root) if current else set())
    here = line(root, "branch", "--show-current") if rev in ("HEAD", "@") else _HEADS.sub("", rev)
    if not covered(root, (here, there), files):
        return None  # another app's work
    why = None if name_ok else misnamed(root, there or here, files)
    if why:
        return why
    files = judged(root, files)
    if not files:
        return None
    now = in_worktree(root, files) if current else in_commit(root, rev, files)
    past = reviews(store, common)
    unseen, held = [], []
    for name in files:
        seen = next((r for r in past if same(r, name, now[name])), None)
        if seen is None:
            unseen.append(name)
        elif seen["verdict"] != "ok":
            held.append(name)
    if unseen and len(unseen) < len(files):
        same_code = comments_only(root, rev, {name: now[name] for name in unseen})
        unseen = [name for name in unseen if name not in same_code]
    if unseen and (current or not released(root, rev, files)):
        return R_UNSEEN % listed(unseen)
    return R_HOLD % listed(held) if held else None


def check(command: str, cwd: str, store: str) -> Optional[str]:
    cmd = strip_texts(command)
    if _ALLOW.search(cmd):
        return None
    committed, rewritten = set(), {}
    for directory, sub, words in calls(cmd, cwd):
        if sub == "commit":
            committed.add(directory)
        elif sub in _REWRITES:
            rewritten[directory] = sub
        if sub != "push" or any(w in _NO_PUSH for w in words):
            continue
        if re.search(r"[$`]", directory):
            return R_WHERE % directory
        where = target(directory)
        if where is None:
            continue
        if directory in rewritten:
            return R_SPLIT % rewritten[directory]
        revs = pushed_revs(words)
        if "--all" in words or "--mirror" in words:
            revs = [(ref, "") for ref in line(directory, "for-each-ref", "--format=%(refname)", "refs/heads").split()]
        for rev, there in revs:
            rev, there = expand(rev, cmd), expand(there, cmd)
            there = "" if "$" in there or "`" in there else there
            if "$" in rev or "`" in rev:
                return R_WHERE % rev
            if not line(directory, "rev-parse", "--verify", "--quiet", rev + "^{commit}"):
                continue  # git itself refuses a ref that does not exist
            why = judge(where[0], where[1], rev, there, directory in committed,
                        _ALLOW_BRANCH.search(cmd) is not None, store)
            if why:
                return why
    return None


def deny(why: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": why}}


def decide(event: dict, store: str = STORE) -> Optional[dict]:
    name, tool = event.get("hook_event_name"), event.get("tool_name")
    given = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    if event.get("agent_type") == REVIEWER:
        if name == "SubagentStop":
            again = record(event, str(event.get("last_assistant_message") or ""), store)
            return {"decision": "block", "reason": again} if again and not event.get("stop_hook_active") else None
        if name == "PreToolUse" and tool == "SubagentHandback":
            again = record(event, str(given.get("message") or ""), store)
            return deny(again) if again else None
    if name == "PreToolUse" and tool in ("Agent", "Task") and given.get("subagent_type") == REVIEWER:
        why = recall(str(given.get("prompt") or ""), str(event.get("cwd") or os.getcwd()), store)
        return deny(why) if why else None
    command = given.get("command")
    if name != "PreToolUse" or tool != "Bash" or not isinstance(command, str) or "push" not in command:
        return None
    why = check(command, str(event.get("cwd") or os.getcwd()), store)
    return deny(why) if why else None


def main() -> int:
    if os.environ.get("FW_REVIEW_HOOK", "").lower() == "off":
        return 0
    try:
        event = json.load(sys.stdin)
        out = decide(event) if isinstance(event, dict) else None
    except Exception as e:  # noqa: BLE001 - never block a session because the hook broke
        out = {"systemMessage": "푸시 전 리뷰 훅이 오류로 건너뛰었습니다: %s: %s" % (type(e).__name__, e)}
    if out:
        print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fwlib import copied
    sys.exit(0 if copied.superseded(__file__) else main())
