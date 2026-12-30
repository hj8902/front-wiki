"""Claude Code `PreToolUse` hook: refuse the calls that break a rule a command or a path can tell.

Reads the hook JSON on stdin (`tool_name`, `tool_input`, `cwd`). This file holds the checks; the
values a check compares against come from the project's own `.claude/fw-project.json`
(`fwlib/projects.py`), so no repository, branch form or channel is named here. A field the
project leaves out switches its check off (`generated` falls back to a common pattern). In a
repository with several apps the PR checks judge the branches of the app's own work
(`work_branch`) and a PR whose branch the command does not tell, and generated files only in its folder.

The projects a call is about (`targets`): the project of `cwd`, of every folder the command
names (`cd <dir>`, `git -C <dir>`, a path that starts with `/` or `~`), and every project whose
remote (`owner/name`) the command spells out, as in `gh pr create -R owner/name`. A command that
starts with its one `cd` into another repository is about that repository, not about `cwd`; a PR
command with `--repo` is about that repository only.

Refused, each with a reason the session reads:

Bash
- skipping commit hooks: `--no-verify`, `git commit -n`, setting `core.hooksPath`, `HUSKY=0`
- `gh pr create` for a project with `pr_base` whose `--base` is missing or does not match it
- `gh pr create` / `gh pr edit --title` for a project with `pr_title` whose title does not match
  it; `gh pr create` with no `--title` is refused too, because `--fill` takes the commit subject.
  A title held in a shell variable is not judged. `FW_ALLOW_TITLE=1` in the command lets another
  title through when the user asked for it in this turn (release and sync PRs)
- merging a PR (`gh pr merge`, the pulls/<n>/merge API) unless the command carries
  `FW_ALLOW_MERGE=1`, which a session adds only when the user told it to merge in this turn
- creating a branch for a project with `branch_name` whose name does not match it:
  `git worktree add` (`-b`, or the path's last part when no commit is given), `git checkout -b`,
  `git switch -c`, `git branch <name>`. `--detach` worktrees pass; `FW_ALLOW_BRANCH=1` in the
  command lets another name through: another app's work, or a name the user asked for in this turn

Edit / Write / NotebookEdit
- generated files: the project's `generated` patterns, or `src/api-generated/<server>/types/` when
  it names none. They come from the generator
- copies front-wiki deploys (`docs/ai-context/`, `.claude/rules/fw-*.md`, `.claude/docs/fw/` and beside it
  `.claude/agents/code-reviewer.md` and `.claude/skills/context-*/SKILL.md`, `~/.claude/wiki/`). A page is changed through `scripts/candidates.py`; `.claude/docs/fw/` and the files
  beside it are front-wiki's own files, copied again by its `scripts/release.py`

Starting a session (`mcp__ccd_session__start_session` with a brief)
- a brief that names a project's `work_skill` (`/<skill>`) but whose `cwd` is not in that
  project's repository, or that does not ask for its own worktree: a session reads the
  instruction files of the folder it starts in, so project work starts in the project's repository
- a brief for this checkout or a project's repository whose first three lines do not point at
  `persona/persona.md` (sessions without the line skipped the ticket, the skill and the
  repository's rules). Forks, offers, proposal starts, and cloud, ssh or `cwd`-less starts pass

Slack (`…slack_send_message`, `…slack_schedule_message`)
- a channel a project lists under `slack_no_post` (channels with people from outside): only a
  draft is written there, and the user posts it. The lists of the project of `cwd` and of every
  project this checkout deploys to count

The text of a commit message / PR body and heredoc bodies are not looked at, so writing
"--no-verify" in a message is fine. A PR title is read only for its form. Shell edits of the guarded paths (`sed -i`, `>`)
are not caught. `FRONT_WIKI_GUARD_HOOK=off` turns the hook off. Anything unexpected exits 0
without output: a broken hook must never block a session. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
from typing import List, Optional

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPTS)
sys.path.insert(0, SCRIPTS)

from fwlib import copied, projects  # noqa: E402

PROJECTS_DIR = os.path.join(ROOT, "projects")  # the projects this checkout deploys to; absent on a reader's machine

_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1.*?^\s*\2\s*$", re.S | re.M)
_QUOTED = r"(?:\"(?:[^\"\\]|\\.)*\"|'[^']*')"
_TEXT_ARG = re.compile(r"(\s-[a-zA-Z]*[mF]|\s--(?:message|title|body|notes|subject)(?:-file)?)[=\s]*" + _QUOTED)
_NO_VERIFY = re.compile(r"\bgit\b[^|;&\n]*--no-verify\b")
_COMMIT_N = re.compile(r"\bgit\b[^|;&\n]*?\bcommit\b[^|;&\n]*?[ \t]-[a-zA-Z]*n[a-zA-Z]*(?=\s|$)")
_HOOKS_PATH = re.compile(r"core\.hooksPath(?:\s*=|[\"']?\s+[\"']?[^\s\-\"'|;&])", re.I)
_HUSKY_OFF = re.compile(r"\bHUSKY(?:_SKIP_HOOKS)?=(?:0|1|false|true)\b")
_PR_CREATE = re.compile(r"\bgh\s+pr\s+create\b([^|;&]*)")
_BASE = re.compile(r"(?:--base|-B)[=\s]+[\"']?([^\s\"']+)")
_HEAD = re.compile(r"\s(?:--head|-H)[=\s]+[\"']?([^\s\"';&|]+)")
_PR_NAMED = re.compile(r"\bpr\s+edit\b(?:\s+[^\s-]|.*?(?:\s\d+(?=\s|$)|/pull/\d+))")  # `gh pr edit 12`, `… edit <branch>`
_PR_URL = re.compile(r"[\"']https?://[^\s\"']+/pull/\d+[^\s\"']*[\"']")  # a quoted text that is only a PR's address
_TRUNKS = {"main", "master", "develop"}
_PR_TITLED = re.compile(r"\bgh\s+pr\s+(create|edit)\b")
_TITLE = re.compile(r"(?:\s--title|\s-t)[=\s]+(\"(?:[^\"\\]|\\.)*\"|'[^']*'|[^\s;&|]+)")
_ALLOW_TITLE = re.compile(r"\bFW_ALLOW_TITLE=1\b")
_PR_MERGE = re.compile(r"\bgh\s+pr\s+merge\b|/pulls/\d+/merge\b")
_ALLOW_MERGE = re.compile(r"\bFW_ALLOW_MERGE=1\b")
_ALLOW_BRANCH = re.compile(r"\bFW_ALLOW_BRANCH=1\b")
_GIT = re.compile(r"\bgit\b([^|;&\n]*)")
_SHELL_C = re.compile(r"\b(?:ba|z)?sh\s+(?:-\w+\s+)*-\w*c\s+(" + _QUOTED + ")")
_INERT = re.compile(r"(?<!\S)#[^\n]*|\\.|" + _QUOTED, re.S)  # a comment, an escape, a quoted text
# git where a command starts, so `grep "git branch" docs` is not a call
_GIT_CALL = re.compile(r"(?:^|[;&|({`!\n]|\b(?:if|elif|while|until|then|do|else|time|command|exec|env|sudo|nohup|"
                       r"timeout\s+(?:-\S+\s+)*\d\S*)\s)\s*"
                       r"(?:\w+=(?:" + _QUOTED + r"|[^\s;&|]*)\s+)*(?:/\S*/)?git\b([^|;&\n]*)")
_BRANCH_FLAGS = {"worktree": ("-b", "-B"), "checkout": ("-b", "-B"),
                 "switch": ("-c", "-C", "--create", "--force-create")}
_BRANCH_READS = re.compile(r"^(?:-[a-zA-Z]*[dDmMcCarluv][a-zA-Z]*|--(?:list|delete|move|copy|all|remotes|"
                           r"show-current|contains|no-contains|merged|no-merged|points-at|format|sort|"
                           r"set-upstream-to|unset-upstream|edit-description|verbose|column).*)$")
_GENERATED = r"/src/api-generated/[^/]+/types/"  # for a project that names no `generated`
_DEPLOYED = re.compile(r"/docs/ai-context/|/\.claude/rules/fw-[^/]+\.md$|/\.claude/wiki/|/\.claude/docs/fw/")
# of those, the pages of the app itself: a copy writes them on approval (`fw-common.md` is front-wiki's)
_PAGE = re.compile(r"/docs/ai-context/|/\.claude/rules/fw-(?!common\.md$)[^/]+\.md$")
# copied next to `.claude/docs/fw/` by scripts/release.py; the same names without that folder are not copies
_COPIED = re.compile(r"^(.*/\.claude)/(?:agents/code-reviewer\.md|skills/context-(?:review|digest)/SKILL\.md)$")

R_HOOKS = ("커밋 훅을 건너뛰지 않는다 (%s). 훅이 실패하면 원인을 고친다. "
           "훅이 Node 버전 때문에 안 돌면 PATH에 맞는 Node를 넣어 다시 실행한다.")
R_BASE = ("이 프로젝트(%s)의 PR 대상 브랜치는 `%s` 형식이어야 한다 (%s). "
          "대상 브랜치는 사용자가 정한다. 모르면 묻고, 알면 `--base <브랜치>`를 붙인다.")
R_TITLE = ("이 프로젝트(%s)의 PR 제목은 `%s` 형식이어야 한다 (%s). 커밋 메시지 형식"
           "(`fix(scope): …`)을 제목에 쓰지 않는다. `--title`을 형식에 맞춰 다시 실행한다. "
           "릴리즈·동기화 PR처럼 다른 제목을 사용자가 이 턴에 지시했다면 명령 앞에 `FW_ALLOW_TITLE=1`을 붙인다.")
R_MERGE = ("머지는 사용자가 지시했을 때만 한다. 이 턴에 사용자가 머지를 지시했다면 명령 앞에 "
           "`FW_ALLOW_MERGE=1`을 붙여 다시 실행한다. 아니면 머지하지 않고 PR 상태만 보고한다.")
R_BRANCH = ("이 프로젝트(%s)의 새 브랜치 이름은 `%s` 형식이어야 한다 (`%s`는 맞지 않는다). 코드를 고치기 전에 "
            "티켓을 먼저 만들고 그 키로 브랜치·워크트리를 만든다%s. "
            "이 순서는 `%s`에 있다. 아직 읽지 않았다면 지금 읽는다. "
            "코드를 읽기만 할 임시 워크트리는 `--detach`로 만든다. 레포의 다른 앱 작업이거나 사용자가 이 턴에 다른 "
            "이름을 지시했다면 명령 앞에 `FW_ALLOW_BRANCH=1`을 붙여 다시 실행한다. 이 프로젝트의 작업인지 "
            "분명하지 않으면 짐작하지 말고 사용자에게 묻는다.")
R_BRANCH_SKILL = ": `/%s` 스킬의 절차를 따른다(티켓 제목은 사용자에게 확인받는다)"
R_SESSION_CWD = ("프로젝트 작업 세션은 그 프로젝트의 레포에서 시작한다 (브리프가 `/%s`를 쓰는데 `cwd`가 %s). "
                 "세션은 시작 폴더의 지침 파일과 규칙만 자동으로 읽는다. `cwd`를 `%s`로 두고 "
                 "`use_worktree: true`로 다시 호출한다.")
R_SESSION_WORKTREE = ("프로젝트 작업 세션은 새 워크트리에서 시작한다. `use_worktree: true`로 다시 호출한다.")
R_SESSION_PERSONA = ("브리프 첫 세 줄 안에 persona 읽기 줄이 없다. 첫 줄에 "
                     "\"먼저 `%s`를 읽는다\"를 넣어 "
                     "다시 호출한다. 이 줄이 없으면 세션이 티켓·스킬·레포 지침을 건너뛴다.")
R_SLACK = ("이 채널(%s)에는 외부 사람이 있어 올리지 않는다. 사용자가 문구를 확인한 뒤 "
           "`slack_send_message_draft`로 초안만 저장하고, 게시는 사용자가 한다.")
_PERSONA = "persona/persona.md"
R_GENERATED = ("생성된 파일(`%s`)은 손으로 고치지 않는다. "
               "생성기를 다시 돌린다. 스펙에 없는 값이면 BE에 확인한다.")
R_DEPLOYED = ("front-wiki 배포본은 손으로 고치지 않는다 (해시로 추적해 다음 sync가 막힌다). "
              "front-wiki에서 본문(_local/bodies/<id>.md)을 고쳐 scripts/candidates.py approve로 다시 내보낸다. "
              "`.claude/docs/fw/`는 front-wiki의 파일을 고친 뒤 scripts/release.py로 다시 복사한다.")
R_DEPLOYED_COPY = ("이 파일은 위키 관리자가 한곳에서 고쳐 내려보내는 사본이라 여기서 고치지 않는다. 여기서 고치면 "
                   "다음 배포 때 되돌아간다. 바꿀 내용이 있으면 고치지 말고 사용자에게 알려 관리자에게 전하게 한다.")
R_PAGE_COPY = ("이 앱의 지식 문서는 손으로 고치지 않는다 (해시로 추적해 다음 승인이 막힌다). `/context-digest`로 본문을 "
               "고쳐 사용자의 승인을 받으면 그때 이 파일이 다시 쓰인다.")


def _existing(path: str) -> str:
    """The nearest folder that exists at or above `path`, "" when there is none."""
    if not path:
        return ""
    path = os.path.abspath(os.path.expanduser(path))
    while not os.path.isdir(path):
        parent = os.path.dirname(path)
        if parent == path:
            return ""
        path = parent
    return path


def projects_at(path: str) -> list:
    """The projects of a folder; a folder that is not there yet counts as its nearest parent."""
    place = _existing(path)
    if not place:
        return []
    try:
        return projects.for_folder(place, PROJECTS_DIR)
    except Exception:  # noqa: BLE001 - an unreadable project never blocks a call
        return []


def holds(project, path: str) -> bool:
    """Whether `path`, in the project's repository, is in its app folder (in any worktree, also one not there yet)."""
    return "/" + project.prefix in path


def known_projects() -> list:
    try:
        return projects.known(PROJECTS_DIR)
    except Exception:  # noqa: BLE001
        return []


def _unique(found: list) -> list:
    seen, out = set(), []
    for project in found:
        if project.key not in seen:
            seen.add(project.key)
            out.append(project)
    return out


def _named_folders(cmd: str, cwd: str) -> List[str]:
    """Folders a command names: after `cd` / `-C`, and words that start with `/` or `~`."""
    words = [w.strip("\"'") for w in re.split(r"[\s;&|]+", cmd) if w]
    found = []
    for at, word in enumerate(words):
        if not word or "$" in word or "`" in word:
            continue
        if word.startswith(("/", "~")) or (at and words[at - 1] in ("cd", "-C")):
            found.append(os.path.normpath(os.path.join(cwd or "/", os.path.expanduser(word))))
    return list(dict.fromkeys(found))[:8]


def _spelled(cmd: str, project) -> bool:
    """Whether the command spells out the project's remote as `owner/name`."""
    name = project.remote.split("/", 1)[-1] if "/" in project.remote else ""
    return bool(name) and re.search(r"(?<![\w.-])%s(?![\w-])" % re.escape(name), cmd, re.I) is not None


_CD = re.compile(r"(?:^|[;&|(\n])\s*cd\s+(" + _QUOTED + r"|[^\s;&|]+)")
_PR_CALL = re.compile(r"\bgh\s+pr\s+(?:create|edit)\b[^|;&\n]*")
_GH_REPO = re.compile(r"\s(?:--repo|-R)[=\s]+[\"']?(?:[\w.-]+/)?([\w.-]+/[\w.-]+)")


def _works_in(cmd: str, cwd: str) -> str:
    """The folder a command runs in: where its one leading `cd` goes when that is a repository, else `cwd`.

    A session of one project may do its share in another repository; the first project's rules are
    not about that."""
    first = re.match(r"\s*cd\s+(" + _QUOTED + r"|[^\s;&|]+)\s*(?:&&|;|\n)", cmd)
    if first is None or len(_CD.findall(cmd)) != 1:
        return cwd
    place = first.group(1).strip("\"'")
    if "$" in place or "`" in place:
        return cwd
    place = os.path.normpath(os.path.join(cwd or "/", os.path.expanduser(place)))
    return place if os.path.isdir(place) and projects.prefix_of(place) is not None else cwd


def _pr_projects(cmd: str, about: list) -> list:
    """`about` without the projects of other repositories, when every PR command here names its `--repo`."""
    named = [_GH_REPO.search(call) for call in _PR_CALL.findall(cmd)]
    if not named or None in named:
        return about
    repos = {re.sub(r"\.git$", "", found.group(1).lower()) for found in named}
    return [p for p in about if not p.remote or p.remote.split("/", 1)[-1].lower() in repos]


def targets(cmd: str, cwd: str) -> list:
    """The projects a command is about (see the module text)."""
    cwd = _works_in(cmd, cwd)
    found = list(projects_at(cwd))
    for folder in _named_folders(cmd, cwd):
        found += projects_at(folder)
    found += [p for p in known_projects() + found if _spelled(cmd, p)]
    return _unique(found)


def strip_texts(command: str) -> str:
    """The command without heredoc bodies and message/title/body arguments."""
    command = _HEREDOC.sub(" ", command).replace("\\\n", " ")  # a continued line is one line
    return _TEXT_ARG.sub(r"\1 ", command)


def _args(text: str) -> list:
    """Words of one git call: quotes dropped, redirections (`2>&1`, `> f`) left out."""
    try:
        parts = shlex.split(text)  # keeps a quoted path with spaces whole
    except ValueError:  # a quote left open: the text was cut at a `;` or `|` inside it
        parts = text.split()
    words, skip = [], False
    for word in parts:
        if skip:
            skip = False
        elif re.match(r"^\d*[<>]", word):
            skip = bool(re.match(r"^\d*[<>]+$", word))
        else:
            words.append(word.strip("\"'"))
    return words


def _blank(text) -> str:
    """The quoted text or comment as filler of the same length; one that runs a command inside stays."""
    found = text.group(0)
    return found if found[0] == '"' and ("$(" in found or "`" in found) else "_" * len(found)


def new_branches(cmd: str) -> list:
    """Names of the branches the git calls in `cmd` would create."""
    cmd = _SHELL_C.sub(lambda m: "\n%s\n" % m.group(1)[1:-1], cmd)
    names = []
    for call in _GIT_CALL.finditer(_INERT.sub(_blank, cmd)):
        words = _args(cmd[call.start(1):call.end(1)])
        at = 0  # git's own options come before the subcommand: -C <dir>, -c <k=v>, --no-pager
        while at < len(words) and words[at].startswith("-"):
            at += 2 if words[at] in ("-C", "-c", "--git-dir", "--work-tree") else 1
        sub = words[at] if at < len(words) else ""
        if sub not in ("worktree", "checkout", "switch", "branch"):
            continue
        rest = words[at + 1:]
        if sub == "worktree":
            if not rest or rest[0] != "add":
                continue
            rest = rest[1:]
        if sub == "branch":
            if any(_BRANCH_READS.match(w) for w in rest):
                continue
            plain = [w for w in rest if not w.startswith("-")]
            names += plain[:1]
            continue
        flagged = [rest[i + 1] for i, w in enumerate(rest[:-1]) if w in _BRANCH_FLAGS[sub]]
        flagged += [w.split("=", 1)[1] for w in rest if w.startswith(("--create=", "--force-create="))]
        if flagged:
            names += flagged
        elif sub == "worktree" and not any(w in ("--detach", "-d") for w in rest):
            plain = [w for i, w in enumerate(rest)
                     if not w.startswith("-") and (i == 0 or rest[i - 1] != "--reason")]
            if len(plain) == 1:  # no commit given: git names the branch after the path
                names.append(os.path.basename(plain[0].rstrip("/")))
    return names


def bad_title(command: str, project) -> Optional[str]:
    """Why the title of a `gh pr create|edit` in `command` is refused for `project`, or None."""
    text = _HEREDOC.sub(" ", command)
    call = _PR_TITLED.search(text)
    if call is None or not project.pr_title or _ALLOW_TITLE.search(text):
        return None
    title = _TITLE.search(text, call.end())
    if title is None:
        return "--title 없음, --fill은 커밋 제목을 쓴다" if call.group(1) == "create" else None
    value = title.group(1).strip("\"'")
    if value.startswith("$") or project.title_ok(value):
        return None
    return "지금 제목: %s" % value[:60]


def _heads(cmd: str, cwd: str) -> List[str]:
    """The branches the PR calls in `cmd` are about: `--head`, else the one checked out where they run.

    [] when one cannot be told (a PR named by its number or branch, a branch switched to in the same command,
    a trunk): the checks then run."""
    found, here = [], None
    plain = _INERT.sub(_blank, cmd)  # same length: a quoted text does not end a call
    for call in _PR_CALL.finditer(plain):
        written = cmd[call.start():call.end()]
        named = _HEAD.search(written)
        if named:
            found.append(named.group(1).split(":")[-1])
            continue
        by_url = re.search(r"\bpr\s+edit\b", written) and _PR_URL.search(written)
        if by_url or _PR_NAMED.search(call.group(0)) or _switches(plain):
            return []
        if here is None:
            here = _branch_at(_works_in(cmd, cwd))
        if not here or here in _TRUNKS:
            return []
        found.append(here)
    return found


def _switches(cmd: str) -> bool:
    """Whether a git call in `cmd` moves to another branch (`checkout -- <file>` does not)."""
    for call in _GIT_CALL.finditer(cmd):
        words, at = _args(call.group(1)), 0
        while at < len(words) and words[at].startswith("-"):
            at += 2 if words[at] in ("-C", "-c", "--git-dir", "--work-tree") else 1
        if words[at:at + 1] == ["switch"] or (words[at:at + 1] == ["checkout"] and "--" not in words[:-1]):
            return True
    return False


def _branch_at(place: str) -> str:
    if not projects_at(place):
        return ""
    try:
        done = subprocess.run(["git", "-C", _existing(place), "branch", "--show-current"],
                              capture_output=True, text=True, timeout=projects.GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def check_bash(command: str, cwd: str) -> Optional[str]:
    cmd = strip_texts(command)
    names = [] if _ALLOW_BRANCH.search(cmd) else new_branches(cmd)
    create, titled = _PR_CREATE.search(cmd), _PR_TITLED.search(cmd)
    about = targets(cmd, cwd) if names or create or titled else []
    heads = _heads(cmd, cwd) if create or titled else []
    about_pr = [p for p in _pr_projects(cmd, about) if not heads or any(p.own_branch(head) for head in heads)]
    for name in names:
        for project in about:
            if not project.branch_ok(name):
                skill = R_BRANCH_SKILL % project.work_skill if project.work_skill else ""
                return R_BRANCH % (project.key, project.branch_name, name, skill, _short(os.path.join(ROOT, _PERSONA)))
    if _NO_VERIFY.search(cmd):
        return R_HOOKS % "--no-verify"
    if _COMMIT_N.search(cmd):
        return R_HOOKS % "git commit -n"
    if _HOOKS_PATH.search(cmd) and "--get" not in cmd:
        return R_HOOKS % "core.hooksPath"
    if _HUSKY_OFF.search(cmd):
        return R_HOOKS % "HUSKY"
    if _PR_MERGE.search(cmd) and not _ALLOW_MERGE.search(cmd):
        return R_MERGE
    if create:
        base = _BASE.search(create.group(1))
        given = base.group(1) if base else None
        for project in about_pr:
            if not project.base_ok(given):
                return R_BASE % (project.key, project.pr_base, "--base %s" % given if given else "--base 없음")
    if titled:
        for project in about_pr:
            why = bad_title(command, project)
            if why:
                return R_TITLE % (project.key, project.pr_title, why)
    return None


def check_path(path: str) -> Optional[str]:
    path = os.path.abspath(os.path.expanduser(path))
    about = projects_at(os.path.dirname(path))
    for project in [p for p in about if holds(p, path)] if about else [None]:
        for pattern in (project.generated if project else ()) or (_GENERATED,):
            if projects.search(pattern, path):
                return R_GENERATED % pattern
    beside = _COPIED.match(path)
    if _DEPLOYED.search(path) or (beside and os.path.isfile(os.path.join(beside.group(1), "docs", "fw", copied.MARK))):
        if not copied.app_of(ROOT):
            return R_DEPLOYED
        return R_PAGE_COPY if _PAGE.search(path) else R_DEPLOYED_COPY
    return None


def _short(path: str) -> str:
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if path == home or path.startswith(home + os.sep) else path


def _checkout(project) -> str:
    """The project's folder in the main checkout, to name in a refusal: hooks are read from the start folder."""
    try:
        done = subprocess.run(["git", "-C", str(project.folder), "rev-parse", "--path-format=absolute",
                               "--git-common-dir", "--show-prefix"],
                              capture_output=True, text=True, timeout=projects.GIT_TIMEOUT)
        common, prefix = (done.stdout.split("\n") + ["", ""])[:2] if done.returncode == 0 else ("", "")
    except (OSError, subprocess.SubprocessError):
        common, prefix = "", ""
    if os.path.basename(common) != ".git":
        return _short(str(project.folder))
    return _short(os.path.join(os.path.dirname(common), prefix).rstrip("/"))


def _in_repository(project, target: str, at: list) -> bool:
    """Whether `target` is a folder of the project's repository."""
    if any(found.key == project.key for found in at):
        return True
    place = _existing(target)
    return bool(project.remote and place and projects.remote_of(place) == project.remote)


def _in_this_checkout(path: str) -> bool:
    here, home = os.path.realpath(path), os.path.realpath(ROOT)
    return here == home or here.startswith(home + os.sep)


def check_session(tool_input: dict, cwd: str) -> Optional[str]:
    """A brief that starts project work somewhere else, or without the persona line."""
    prompt = tool_input.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or tool_input.get("context") == "fork":
        return None  # an offer or a proposal start has no new brief; a fork inherits this session
    target = os.path.expanduser(str(tool_input.get("cwd") or cwd or ""))
    at = projects_at(target)
    for project in _unique(known_projects() + at + projects_at(cwd)):
        skill = project.work_skill
        if skill and re.search(r"/%s(?![\w-])" % re.escape(skill), prompt):
            if not _in_repository(project, target, at):
                return R_SESSION_CWD % (skill, target or "비어 있다", _checkout(project))
            if tool_input.get("use_worktree") is not True:
                return R_SESSION_WORKTREE
    if tool_input.get("target") in ("cloud", "ssh") or not target:
        return None
    if not (_in_this_checkout(target) or at):
        return None
    head = [line for line in prompt.splitlines() if line.strip()][:3]
    if not any(_PERSONA in line for line in head):
        return R_SESSION_PERSONA % _short(os.path.join(ROOT, _PERSONA))
    return None


def no_post_channels(cwd: str = "") -> set:
    """Channels no project wants posted to: the project of `cwd` and those this checkout deploys to."""
    return {channel for project in known_projects() + projects_at(cwd) for channel in project.slack_no_post}


def check_slack(tool_input: dict, cwd: str = "") -> Optional[str]:
    channel = str(tool_input.get("channel_id") or "").strip()
    return R_SLACK % channel if channel and channel in no_post_channels(cwd) else None


def decide(event: dict) -> Optional[dict]:
    """The JSON to print for this hook event, or None to let the call through."""
    if event.get("hook_event_name") != "PreToolUse":
        return None
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    tool = str(event.get("tool_name", ""))
    reason = None
    if tool == "Bash":
        command = tool_input.get("command")
        if isinstance(command, str):
            reason = check_bash(command, str(event.get("cwd") or ""))
    elif tool in ("Edit", "Write", "NotebookEdit", "MultiEdit"):
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if isinstance(path, str) and path:
            reason = check_path(path)
    elif tool == "mcp__ccd_session__start_session":
        reason = check_session(tool_input, str(event.get("cwd") or ""))
    elif tool.startswith("mcp__") and tool.endswith(("slack_send_message", "slack_schedule_message")):
        reason = check_slack(tool_input, str(event.get("cwd") or ""))
    if not reason:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def main() -> int:
    if os.environ.get("FRONT_WIKI_GUARD_HOOK", "").lower() == "off":
        return 0
    try:
        event = json.load(sys.stdin)
        out = decide(event) if isinstance(event, dict) else None
        if out:
            print(json.dumps(out, ensure_ascii=False))
    except Exception:  # noqa: BLE001 - never block a session because the hook broke
        pass
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fwlib import copied
    sys.exit(0 if copied.superseded(__file__) else main())
