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

- an open PR exists: silent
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
        text = verdict(branch, prs if isinstance(prs, list) else [])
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


QUEUE_ADD = re.compile(r"\bpipeline\.py\s+add\b")


def stamp(event: dict, local_dir: Optional[str] = None) -> bool:
    """After `pipeline.py add` (the last step of a work skill's `done`), write this session's id
    and transcript path into the entry it just queued: a session cannot name itself, the hook
    can. The tally reads that transcript. True when an entry was stamped."""
    tool_input = event.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if event.get("tool_name") != "Bash" or not isinstance(command, str):
        return False
    if not QUEUE_ADD.search(command) or not event.get("transcript_path"):
        return False
    scripts = os.path.dirname(os.path.abspath(__file__))
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from fwlib import pipeline
    local = local_dir or os.path.join(os.path.dirname(scripts), "_local")
    return pipeline.attach(local, str(event.get("session_id") or ""),
                           str(event["transcript_path"])) is not None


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
    sys.exit(main())
