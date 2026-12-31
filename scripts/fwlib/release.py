"""What a project's copy of front-wiki holds, and putting it there (`scripts/release.py` is the CLI).

Everyone who works on a project uses the copy in the project's repository; only the wiki owner
changes front-wiki and releases a new version. So the copy holds everything a work session reads or
runs (all approved wiki pages, the persona, the hooks, the reviewer, the search) and the commands
that gather, approve and write the pages of that one project (`/context-digest`). Nothing in it
changes the wiki, tallies sessions or sets up a machine.

Under the app folder:

    .claude/docs/fw/                         this repository's layout: wiki/ persona/ scripts/
    .claude/docs/fw/COPY.json                the front-wiki commit it was made from
    .claude/agents/code-reviewer.md
    .claude/skills/{context-review,context-digest}/SKILL.md
    .claude/rules/fw-common.md               the lines that go to `~/.claude/CLAUDE.md` on the owner's machine
    .claude/settings.json                    our hooks added; everything else in it is kept

`.claude/docs/fw/` belongs to the release: a file there that is not in the plan is deleted.
No copied file names this repository: the people who read the copy cannot open it.
"""
from __future__ import annotations

import fnmatch
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from fwlib import copied, deploy, docs, frontmatter, publish, summary, sync

SCRIPTS = ("ask.py", "plugins.py", "hook_prompt.py", "hook_language.py", "hook_guard.py", "hook_push.py",
           "hook_review.py", "hook_report.py",
           "pipeline.py", "extract.py", "import_memory.py", "candidates.py", "sync.py", "connect.py", "publish.py")
MODULES = ("__init__.py", "adopt.py", "approve.py", "ask.py", "candidates.py", "context.py", "copied.py", "deploy.py",
           "docs.py", "frontmatter.py", "incoming.py", "leaks.py", "pages.py", "pipeline.py", "projects.py",
           "publish.py", "rawout.py", "records.py", "rename.py", "repo.py", "report.py", "sessions.py", "signals.py",
           "similar.py", "state.py", "summary.py", "sync.py", "topics.py", "verify.py")
AGENTS = ("code-reviewer.md",)
SKILLS = ("context-review", "context-digest")
SOURCES = ("wiki", "persona", "scripts", "agents", "skills")  # what a released version is made of
SETTINGS = Path(".claude") / "settings.json"
COMMON = Path(".claude") / "rules" / deploy.COMMON_RULES
# (script, event, matcher): the same hooks `scripts/setup_machine.sh` registers for the owner.
HOOKS = (("hook_prompt.py", "UserPromptSubmit", None),
         ("hook_language.py", "PreToolUse", "*"),
         ("hook_language.py", "Stop", None),
         ("hook_guard.py", "PreToolUse", "Bash|Edit|Write|NotebookEdit|mcp__ccd_session__start_session"
                                         "|mcp__.*slack_send_message|mcp__.*slack_schedule_message"),
         ("hook_push.py", "PostToolUse", "Bash"),
         ("hook_review.py", "PreToolUse", "Bash|SubagentHandback|Agent|Task"),
         ("hook_review.py", "SubagentStop", "code-reviewer"),
         ("hook_report.py", "PreToolUse", "AskUserQuestion"),
         ("hook_report.py", "Stop", None))
README = """# 업무 절차와 공통 지식의 사본

이 폴더는 위키 관리자가 한곳에서 고쳐 내려보내는 사본입니다. **여기서 고치지 않습니다.** 고쳐도 다음 배포 때 되돌아갑니다.

- `persona/`: AI가 업무를 맡을 때 따르는 절차
- `wiki/`: 공통 판단·디자인·구현 지식 ([목차](wiki/index.md))
- `scripts/`: 지식 검색, 훅, 프로젝트 지식 집계(`/context-digest`)

따로 설치할 것은 없습니다. 이 앱 폴더에서 Claude Code를 열면 적용됩니다. 만든 버전은 `COPY.json`에 있습니다.
"""


@dataclass
class Change:
    status: str  # created, updated, unchanged, deleted
    path: str    # below the app folder


def command(script: str) -> str:
    """Runs the copied hook, and does nothing where the checked-out commit has no copy."""
    return ('f="$CLAUDE_PROJECT_DIR/%s/scripts/%s"; [ ! -f "$f" ] || python3 -I "$f"'
            % (copied.PLACE.as_posix(), script))


def merged_settings(current: Optional[str]) -> str:
    """`current` with our hooks in it; hooks and keys that are not ours stay as they are."""
    settings = json.loads(current) if current else {}
    if not isinstance(settings, dict) or not isinstance(settings.get("hooks", {}), dict):
        raise ValueError("%s: not a settings object" % SETTINGS)
    ours = copied.PLACE.as_posix() + "/scripts/"
    hooks: Dict[str, list] = {}
    for event, groups in settings.get("hooks", {}).items():
        for group in groups:
            left = [hook for hook in group.get("hooks", []) if ours not in str(hook.get("command", ""))]
            if left:
                hooks.setdefault(event, []).append(dict(group, hooks=left))
    for script, event, matcher in HOOKS:
        group = {"matcher": matcher} if matcher else {}
        group["hooks"] = [{"type": "command", "command": command(script)}]
        hooks.setdefault(event, []).append(group)
    settings["hooks"] = hooks
    return json.dumps(settings, ensure_ascii=False, indent=2) + "\n"


def _tracked(app: Path) -> List[str]:
    """Every tracked file of the repository `app` is in; [] outside one."""
    done = subprocess.run(["git", "-C", str(app), "ls-files", "-z", "--full-name", ":/"], capture_output=True, text=True)
    return [f for f in done.stdout.split("\0") if f] if done.returncode == 0 else []


def _concerns(paths: List[str], tracked: List[str]) -> bool:
    """Whether each glob names a file the repository tracks: a rule about files it does not keep misleads there."""
    return all(any(fnmatch.fnmatch("/" + f, "*/" + glob.lstrip("/")) for f in tracked) for glob in paths)


def common_rules(wiki_dir: Path, tracked: List[str]) -> str:
    """The always-on lines, as a rules file: people who use the copy have no global block.

    A page for certain files is one line here too, not a rules file of its own: its globs are about
    the repository root, and a rules file in the app folder never matches a file above that folder. It is left out where the repository has no such file."""
    ask = ("설계·판단·질문 전에 이 앱 폴더에서 `python3 -I %s/scripts/ask.py \"<질문>\"`를 돌려 상위 쪽을 연다 "
           "(주제별 목차: `%s/wiki/index.md`)." % (copied.PLACE.as_posix(), copied.PLACE.as_posix()))
    lines = [ask] + [sync._page_line(slug, meta, body) for slug, _rel, meta, body in sync._wiki_pages(wiki_dir)
                     if meta.get("status") == "approved" and meta.get("always")]
    lines += ["`%s` 파일을 고칠 때: %s" % ("`, `".join(sync._paths(meta)), summary.summary(body, 200))
              for _slug, _rel, meta, body in sync._wiki_pages(wiki_dir)
              if meta.get("status") == "approved" and sync._paths(meta) and not meta.get("always")
              and _concerns(sync._paths(meta), tracked)]
    return "# 모든 작업에 적용하는 규칙\n\n" + "\n".join("- " + line for line in lines) + "\n"


def plan(repo_dir: Path, app: Path, version: Dict[str, str]) -> Dict[str, str]:
    """{path below the app folder: content} of the whole copy."""
    repo_dir, app = Path(repo_dir), Path(app)
    fw = copied.PLACE.as_posix()

    def read(rel: str) -> str:
        return (repo_dir / rel).read_text(encoding="utf-8")

    files = {fw + "/" + copied.MARK: json.dumps(version, ensure_ascii=False, indent=2) + "\n",
             fw + "/README.md": README,
             fw + "/.gitignore": "__pycache__/\n",
             fw + "/wiki/index.md": read("wiki/index.md")}
    for path in sorted((repo_dir / "wiki").glob("*/*.md")):
        text = path.read_text(encoding="utf-8")
        if frontmatter.parse(text)[0].get("status") == "approved":
            files["%s/%s" % (fw, path.relative_to(repo_dir).as_posix())] = text
    for path in sorted((repo_dir / "persona").glob("*.md")):
        files["%s/persona/%s" % (fw, path.name)] = path.read_text(encoding="utf-8")
    for name in SCRIPTS:
        files["%s/scripts/%s" % (fw, name)] = read("scripts/" + name)
    for name in MODULES:
        files["%s/scripts/fwlib/%s" % (fw, name)] = read("scripts/fwlib/" + name)
    for name in AGENTS:
        files[".claude/agents/" + name] = read("agents/" + name)
    for name in SKILLS:
        files[".claude/skills/%s/SKILL.md" % name] = read("skills/%s/SKILL.md" % name)
    files[COMMON.as_posix()] = common_rules(repo_dir / "wiki", _tracked(app))
    settings = app / SETTINGS
    files[SETTINGS.as_posix()] = merged_settings(settings.read_text(encoding="utf-8") if settings.is_file() else None)
    return files


def relabeled(app: Path) -> Dict[str, str]:
    """{path below the app folder: content} of the deployed pages whose generated lines (block marks, the
    rules' origin, the index's preamble) are written in an earlier form. What they say stays as it is."""
    files = {}
    for path in sorted((app / ".claude" / "rules").glob(deploy.RULES_PREFIX + "*.md")):
        text = path.read_text(encoding="utf-8")
        files[path] = re.sub(r"^<!-- generated from [a-z]+-wiki/(?=projects/\S+ -->$)", "<!-- generated from ", text,
                             count=1, flags=re.M)
    index = docs.doc_index_path(app)
    if index.is_file():
        files[index] = re.sub(r"^[a-z]+-wiki가 배포한 (?=이 앱의 사실)", "", index.read_text(encoding="utf-8"), count=1, flags=re.M)
    told = deploy.resolve_instruction_file(app)
    if told.is_file() and app in told.parents and deploy.has_block(told.read_text(encoding="utf-8")):
        lines = deploy.block_lines(told)
        files[told] = deploy.update_block(told, lines, len(lines))
    return {path.relative_to(app).as_posix(): text for path, text in files.items()
            if text != path.read_text(encoding="utf-8") and path.name != deploy.COMMON_RULES}


def version_at(app: Path) -> str:
    try:
        return str(json.loads((Path(app) / copied.PLACE / copied.MARK).read_text(encoding="utf-8")).get("commit") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def sources() -> List[str]:
    """What a copy is made from, as paths of this repository."""
    return (["wiki", "persona", "scripts/fwlib/release.py"] + ["scripts/" + name for name in SCRIPTS]
            + ["scripts/fwlib/" + name for name in MODULES] + ["agents/" + name for name in AGENTS]
            + ["skills/%s/SKILL.md" % name for name in SKILLS])


def _copies(top: Path, mark: str) -> Optional[Dict[str, str]]:
    """{branch on the remote: the commit its copy was made from}, from the refs this checkout holds.
    None when git could not tell; a branch without a copy is not in it."""
    listed = publish._git(top, "for-each-ref", "--format=%(refname)", "refs/remotes/origin")
    if listed is None:
        return None
    refs = [ref for ref in listed.split() if ref != "refs/remotes/origin/HEAD"]
    if not refs:
        return {}
    try:
        done = subprocess.run(["git", "-C", str(top), "grep", "--full-name", "-F", '"commit"'] + refs + ["--", ":/" + mark],
                              capture_output=True, text=True, timeout=publish.GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode > 1:  # 1: no branch holds a copy
        return None
    found = re.findall(r'^refs/remotes/origin/([^:]+):[^:]+:.*"commit": *"([^"]*)"', done.stdout, re.M)
    return dict(found)


def copy_state(repo_dir: Path, top: Path, rel: str) -> Tuple[str, str]:
    """(what is wrong with the copy in the repository at `top`, app folder `rel`; where a new one waits).

    Compared with what is pushed here, so a commit that nobody reviewed yet does not ask for a release.
    A copy that is up to date on some branch but not on the default one is not asked for again: the
    second value names the branches, because only the host knows whether its PR is still open. Nothing is
    fetched. A project with no copy has none to renew."""
    mark = (copied.PLACE / copied.MARK).as_posix()
    copies = _copies(top, mark if rel == "." else "%s/%s" % (rel, mark))
    if copies is None:
        return "위키 사본을 확인하지 못함(git 실패)", ""
    if not copies:
        return "", ""
    base = publish._default_ref(repo_dir) or "HEAD"
    changed = {}  # {version: files changed since}; None: a version that is not in what is pushed here
    for made in set(copies.values()):
        known = publish._git(repo_dir, "merge-base", "--is-ancestor", made, base) is not None
        names = publish._git(repo_dir, "diff", "--name-only", made, base, "--", *sources()) if known else None
        changed[made] = None if names is None else len(names.splitlines())
    main = copies.get(publish._default_ref(top).replace("origin/", "", 1))
    if main is not None and changed[main] == 0:
        return "", ""
    current = sorted(branch for branch, made in copies.items() if changed[made] == 0)
    if current:
        return "", "새 위키 사본이 기본 브랜치에 아직 없음(%s에 있음)" % ", ".join(current)
    known = [made for made in changed if changed[made] is not None]
    if not known or (main is not None and changed[main] is None):
        return "위키 사본의 버전을 알 수 없음", ""
    newest = min(known, key=lambda made: int(publish._git(repo_dir, "rev-list", "--count", made + ".." + base) or 0))
    return "위키 사본이 뒤처짐(바뀐 파일 %d, %s 뒤)" % (changed[newest], newest[:7]), ""


def pushed(repo_dir: Path) -> bool:
    """Whether the files here are a version the remote's default branch has: nothing uncommitted, nothing ahead."""
    base = publish._default_ref(repo_dir)
    return bool(base) and publish._git(repo_dir, "status", "--porcelain", "--", *SOURCES) == "" \
        and publish._git(repo_dir, "rev-list", "-1", "HEAD", "--not", base) == ""


def holds(rel: str) -> bool:
    """Whether `rel` (below the app folder) is a place that belongs to the copy alone; the settings file is not."""
    return (rel.startswith(copied.PLACE.as_posix() + "/") or rel in [".claude/agents/" + name for name in AGENTS]
            or rel in [".claude/skills/%s/SKILL.md" % name for name in SKILLS])


def untouched(repo_dir: Path, app: Path, files: Dict[str, Optional[bytes]]) -> bool:
    """Whether every one of `files` ({path below the app folder: content, None when deleted}) is exactly what
    a release of the pushed version puts there. The settings file is not: the project's own lines are in it."""
    if not files or not pushed(repo_dir):
        return False
    ours = plan(repo_dir, app, {})
    del ours[SETTINGS.as_posix()], ours[(copied.PLACE / copied.MARK).as_posix()]
    inside = copied.PLACE.as_posix() + "/"
    return all(ours[rel].encode("utf-8") == content if rel in ours else rel.startswith(inside) and content is None
               for rel, content in files.items())


def release(repo_dir: Path, app: Path, version: Dict[str, str], apply: bool) -> List[Change]:
    app = Path(app)
    files = dict(relabeled(app), **plan(repo_dir, app, version))
    changes = []
    for rel, text in sorted(files.items()):
        path = app / rel
        now = path.read_text(encoding="utf-8") if path.is_file() else None
        changes.append(Change("created" if now is None else "unchanged" if now == text else "updated", rel))
        if apply and now != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    for path in sorted((app / copied.PLACE).rglob("*")):
        rel = path.relative_to(app).as_posix()
        if path.is_file() and rel not in files and "__pycache__" not in path.parts:
            changes.append(Change("deleted", rel))
            if apply:
                path.unlink()
    return changes
