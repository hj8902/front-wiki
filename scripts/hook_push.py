"""Claude Code `PostToolUse` hook: after `git push`, say so when the branch has no open PR.

Register in `~/.claude/settings.json` (`scripts/setup_machine.sh` does it):

    {"hooks": {"PostToolUse": [{"matcher": "Bash", "hooks": [{"type": "command",
      "command": "python3 -I ~/Documents/repositories/front-wiki/scripts/hook_push.py"}]}]}}

Why: a session pushed a follow-up commit to a branch whose PR had been merged half an hour
earlier, and reported "PR에 반영했습니다" from what it remembered (2026-12-04).
A push to a branch only reaches a PR that is still open.

Reads the hook JSON on stdin (`tool_name`, `tool_input.command`, `cwd`). For each `git push`
in the command it finds the directory (`git -C <dir>`, else the last `cd <dir>` before the
call, else `cwd`), the pushed branch (the refspec's destination, else the current branch) and
asks `gh pr list --head <branch> --state all` on the host of the `origin` remote.

- an open PR exists: silent, unless it has review comments nobody replied to or failed checks.
  Then one line with both counts (`gh api …/pulls/<n>/comments`, `gh pr view --json
  statusCheckRollup`): sessions pushed and reported "done" while comments sat unanswered and
  CI was red, and came back only when the user said so
- no PR at all (first push): silent
- only merged / closed PRs: prints `additionalContext` with their numbers and states, so the
  session cannot report the push as reflected in a PR

Skipped: `--dry-run`/`-n`, `--delete`/`-d`, `--tags`, `--mirror`, `--all`, pushes to
main/master/develop. The text of heredocs and message arguments is not looked at.
`FRONT_WIKI_PUSH_HOOK=off` turns the hook off. `gh` gets 10 seconds; when it fails or anything
unexpected happens the hook exits 0 without output. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from typing import Callable, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hook_guard import _GIT, _args, strip_texts  # noqa: E402

_CD = re.compile(r"(?:^|[;&|\n(]\s*)cd\s+(\"[^\"]+\"|'[^']+'|[^\s;&|]+)")
_SKIP_FLAGS = {"--dry-run", "-n", "--delete", "-d", "--tags", "--mirror", "--all", "--prune"}
_VALUE_FLAGS = {"-o", "--push-option", "--repo", "--receive-pack", "--exec"}
_TRUNKS = {"main", "master", "develop"}
_REMOTE = re.compile(r"^(?:https?://(?:[^@/]+@)?|ssh://(?:[^@/]+@)?|[^@/:]+@)([^/:]+)[:/](?:\d+/)?(.+?)(?:\.git)?/?$")

Runner = Callable[[List[str], str], Optional[str]]

MESSAGE = ("방금 푸시한 브랜치 `%(branch)s`에는 열린 PR이 없다. 이 브랜치의 PR은 %(prs)s. "
           "머지되거나 닫힌 PR에는 뒤에 푸시한 커밋이 들어가지 않는다. 그러므로 방금 푸시를 "
           "\"PR에 반영했다\"고 보고하지 않는다. 보고에는 \"브랜치 `%(branch)s`에만 푸시됨, 열린 PR 없음\"이라고 "
           "사실대로 적는다. 이 커밋이 대상 브랜치에 들어가야 하면 새 PR이 필요하고, 보고에는 새 PR 번호를 쓴다.")


def pushes(command: str, cwd: str) -> List[Tuple[str, Optional[str]]]:
    """(directory, pushed branch or None for the current one) for each `git push` in `command`."""
    cmd = strip_texts(command)
    found = []
    for call in _GIT.finditer(cmd):
        words = _args(call.group(1))
        at, directory = 0, None
        while at < len(words) and words[at].startswith("-"):
            if words[at] == "-C" and at + 1 < len(words):
                directory = words[at + 1]
            at += 2 if words[at] in ("-C", "-c", "--git-dir", "--work-tree") else 1
        if at >= len(words) or words[at] != "push":
            continue
        rest = words[at + 1:]
        if any(w in _SKIP_FLAGS for w in rest):
            continue
        plain, skip = [], False
        for word in rest:
            if skip:
                skip = False
            elif word in _VALUE_FLAGS:
                skip = True
            elif not word.startswith("-"):
                plain.append(word)
        if directory is None:
            moves = _CD.findall(cmd[:call.start()])
            directory = moves[-1].strip("\"'") if moves else cwd
        directory = os.path.expanduser(directory)
        if not os.path.isabs(directory):
            directory = os.path.join(cwd, directory)
        refs = plain[1:] or [None]
        for ref in refs:
            branch = None
            if ref:
                branch = ref.lstrip("+").split(":")[-1]
                branch = re.sub(r"^refs/heads/", "", branch)
                if branch in ("HEAD", ""):
                    branch = None
            found.append((directory, branch))
    return found


OPEN_NOTE = ("방금 푸시한 브랜치 `%(branch)s`의 열린 PR #%(number)s에 남은 것: %(left)s. "
             "이것을 보기 전에는 \"반영했다\", \"끝났다\"고 보고하지 않는다. 답글 없는 코멘트는 타당한지 따져 "
             "고치거나 답하고, 실패한 검사는 로그를 읽는다. 방금 푸시로 검사가 다시 돌면 그 결과를 본 뒤 보고한다.")
_FAILED = {"FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE"}


def unanswered(listed: Optional[str]) -> int:
    """Review comments that start a thread nobody replied to. `listed`: "<id>\\t<in_reply_to_id>" lines."""
    roots, replied = set(), set()
    for row in (listed or "").splitlines():
        cells = row.split("\t")
        if len(cells) != 2 or not cells[0].strip().isdigit():
            continue
        if cells[1].strip().isdigit():
            replied.add(cells[1].strip())
        else:
            roots.add(cells[0].strip())
    return len(roots - replied)


def failed(viewed: Optional[str]) -> int:
    try:
        checks = json.loads(viewed or "").get("statusCheckRollup") or []
    except (ValueError, AttributeError):
        return 0
    return sum(1 for c in checks if isinstance(c, dict)
               and str(c.get("conclusion") or c.get("state") or "").upper() in _FAILED)


def open_note(branch: str, prs: list, remote: Tuple[str, str], directory: str, run: Runner) -> Optional[str]:
    """What is left on the open PR of the pushed branch, or None when nothing is."""
    number = next((p.get("number") for p in prs if str(p.get("state", "")).upper() == "OPEN"), None)
    if number is None:
        return None
    host, repo = remote
    comments = unanswered(run(["gh", "api", "--hostname", host, "--paginate",
                               "repos/%s/pulls/%s/comments" % (repo, number),
                               "--jq", ".[] | [.id, .in_reply_to_id] | @tsv"], directory))
    red = failed(run(["gh", "pr", "view", str(number), "--repo", "%s/%s" % remote,
                      "--json", "statusCheckRollup"], directory))
    left = (["답글 없는 리뷰 코멘트 %d개" % comments] if comments else []) + (["실패한 검사 %d개" % red] if red else [])
    return OPEN_NOTE % {"branch": branch, "number": number, "left": ", ".join(left)} if left else None


def parse_remote(url: str) -> Optional[Tuple[str, str]]:
    """(host, owner/name) of a git remote URL."""
    match = _REMOTE.match(url.strip())
    if not match or "/" not in match.group(2):
        return None
    return match.group(1), match.group(2)


def verdict(branch: str, prs: list) -> Optional[str]:
    """The text for the session, or None when there is nothing to say."""
    if not prs or any(str(p.get("state", "")).upper() == "OPEN" for p in prs):
        return None
    parts = []
    for pr in prs[:3]:
        when = pr.get("mergedAt") or pr.get("closedAt") or ""
        parts.append("#%s(→ %s) %s%s" % (pr.get("number"), pr.get("baseRefName"), str(pr.get("state", "")).upper(),
                                         " %s" % when if when else ""))
    return MESSAGE % {"branch": branch, "prs": ", ".join(parts)}


def _run(argv: List[str], directory: str) -> Optional[str]:
    try:
        done = subprocess.run(argv, cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              universal_newlines=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def check(command: str, cwd: str, run: Runner = _run) -> Optional[str]:
    messages = []
    for directory, branch in pushes(command, cwd):
        if branch is None:
            branch = (run(["git", "rev-parse", "--abbrev-ref", "HEAD"], directory) or "").strip()
        if not branch or branch == "HEAD" or branch in _TRUNKS:
            continue
        remote = parse_remote(run(["git", "remote", "get-url", "origin"], directory) or "")
        if remote is None:
            continue
        listed = run(["gh", "pr", "list", "--repo", "%s/%s" % remote, "--head", branch, "--state", "all",
                      "--limit", "20", "--json", "number,state,baseRefName,mergedAt,closedAt"], directory)
        try:
            prs = json.loads(listed or "")
        except ValueError:
            continue
        prs = [p for p in prs if isinstance(p, dict)] if isinstance(prs, list) else []
        text = verdict(branch, prs) or open_note(branch, prs, remote, directory, run)
        if text and text not in messages:
            messages.append(text)
    return "\n".join(messages) or None


def decide(event: dict, run: Runner = _run) -> Optional[dict]:
    if event.get("hook_event_name") != "PostToolUse" or event.get("tool_name") != "Bash":
        return None
    tool_input = event.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or "push" not in command:
        return None
    text = check(command, str(event.get("cwd") or os.getcwd()), run)
    if not text:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}


QUEUE_ADD = re.compile(r"\bpipeline\.py[\"']?\s+add\s+[\"']?([\w.-]+)")


def stamp(event: dict, local_dir: Optional[str] = None) -> bool:
    """After `pipeline.py add` (the last step of a work skill's `done`), write this session's id
    and transcript path into the entry it just queued: a session cannot name itself, the hook
    can. The tally reads that transcript. True when an entry was stamped."""
    tool_input = event.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if event.get("tool_name") != "Bash" or not isinstance(command, str):
        return False
    added = QUEUE_ADD.search(command)
    if not added or not event.get("transcript_path"):
        return False
    scripts = os.path.dirname(os.path.abspath(__file__))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from fwlib import copied, pipeline
    local = local_dir or str(copied.state_dir(os.path.dirname(scripts)))
    return pipeline.attach(local, str(event.get("session_id") or ""),
                           str(event["transcript_path"]), added.group(1)) is not None


def main() -> int:
    try:
        event = json.load(sys.stdin)
        if isinstance(event, dict):
            stamp(event)
    except Exception:  # noqa: BLE001
        return 0
    if os.environ.get("FRONT_WIKI_PUSH_HOOK", "").lower() == "off":
        return 0
    try:
        out = decide(event) if isinstance(event, dict) else None
        if out:
            print(json.dumps(out, ensure_ascii=False))
    except Exception:  # noqa: BLE001 - never disturb a session because the hook broke
        pass
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fwlib import copied
    sys.exit(0 if copied.superseded(__file__) else main())
