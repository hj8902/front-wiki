"""What the digest left for a person to decide, and what was approved but is not yet where
other people (and other checkouts) get it (`scripts/publish.py` is the CLI, `hook_prompt.py`
shows both next to the queue).

Why this exists: the queue in `fwlib/pipeline.py` ends at "digested". After that two things
were left to memory and both were dropped (2026-12-28): bundles waiting for approval piled up
to 36 because nothing asked again, and approved project pages sat uncommitted in the company
repo worktrees because "push" only ever meant the wiki repo.

Two facts are computed, neither is stored as a stage:

    unasked      review bundles the user has not been shown yet (`mark_asked` records the ids
                 shown, so the same list is not asked twice; a new bundle asks again)
    unpublished  per target, files changed and commits no remote has, limited to the deployed
                 paths: `wiki/` here; under each project's `deploy_root`
                 `docs/ai-context`, `.claude/rules`, the instruction files and
                 `.claude/fw-project.json`. On the owner's machine also a project whose copy of this
                 repository is older than what is pushed here (`release.copy_state`): approved pages
                 were pushed here and never reached the projects, and nothing said so (2026-12-31)

What differs per project lives in the head of `projects/<key>/index.md` (that folder is not
tracked, so no company value enters this repo):

    publish: local          keep the pages on this machine, never listed as unpublished
    publish_ticket: KEY-1   ticket key for the commit message and the PR title
    publish_base: <branch>  PR base when no open PR carries the branch yet; empty = ask
    publish_skill: <ref>    the ref that carries the work skill until it is on the default branch
    publish_head: <branch>  open the PR from a copy of the branch under this name (the host
                            deletes a PR's head on merge; the long-lived branch must survive)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from fwlib import candidates, copied, frontmatter, incoming, projects

ASKED_FILE = "review-asked.json"
WIKI_DIRS = ("wiki",)
DEPLOY_DIRS = ("docs/ai-context", ".claude/rules")
# Also written for a project, outside those folders: the instruction-file block and the project settings.
DEPLOY_FILES = ("AGENTS.md", "CLAUDE.md", ".claude/fw-project.json")
SKILLS_DIR = Path("~/.claude/skills")
GIT_TIMEOUT = 10
LOCAL_ONLY = ("local", "false", "no", "off")  # `publish:` in projects/<key>/index.md


def review_ids(local_dir: Path) -> List[str]:
    try:
        metas = candidates.load_all(local_dir)
    except (OSError, ValueError):
        return []
    return sorted(m["id"] for m in metas if m.get("status") == "review" and m.get("id"))


def _asked(local_dir: Path) -> List[str]:
    path = Path(local_dir) / ASKED_FILE
    try:
        return list(json.loads(path.read_text(encoding="utf-8")).get("ids") or [])
    except (OSError, ValueError, AttributeError):
        return []


def unasked(local_dir: Path) -> List[str]:
    """Review bundles that were not in the list last shown to the user."""
    seen = set(_asked(local_dir))
    return [cid for cid in review_ids(local_dir) if cid not in seen]


def mark_asked(local_dir: Path) -> List[str]:
    """Record that the current review list was shown and the user was asked."""
    ids = review_ids(local_dir)
    path = Path(local_dir) / ASKED_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"ids": ids}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return ids


def _git(cwd: Path, *args: str) -> Optional[str]:
    try:
        done = subprocess.run(["git", "-C", str(cwd)] + list(args), capture_output=True,
                              text=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _default_ref(top: Path) -> str:
    """`origin/<default branch>` as this checkout knows it, or "" when it knows none."""
    head = (_git(top, "rev-parse", "--abbrev-ref", "origin/HEAD") or "").strip()
    if head and head != "origin/HEAD":
        return head
    for name in ("origin/main", "origin/master"):
        if _git(top, "rev-parse", "--verify", "-q", name) is not None:
            return name
    return ""


def _branch_issues(top: Path, branch: str, remote: str) -> List[str]:
    """What is wrong with the branch itself, from what this checkout already knows (no fetch)."""
    if not branch or not remote:
        return []
    out = []
    if _git(top, "rev-parse", "--verify", "-q", "refs/remotes/origin/" + branch) is None:
        out.append("원격에 %s 브랜치 없음" % branch)
    base = _default_ref(top)
    if base and base != "origin/" + branch:
        behind = (_git(top, "rev-list", "--count", "HEAD.." + base) or "0").strip()
        merged = subprocess.run(["git", "-C", str(top), "merge-base", "--is-ancestor", "HEAD", base],
                                capture_output=True).returncode == 0
        if merged and behind not in ("", "0"):
            out.append("%s에 머지됨, 따라가야 함(뒤 %s)" % (base, behind))
    return out


def normalize(text: str) -> List[str]:
    """Lines as a formatter leaves them equal: runs of blanks and of table dashes do not count."""
    out = []
    for line in text.splitlines():
        line = re.sub(r"-{3,}", "---", re.sub(r"\s+", " ", line.strip()))
        line = re.sub(r"\s*\|\s*", "|", line)
        if line:
            out.append(line)
    return out


def skill_issue(top: Path, rel: str, skill: str, ref: str, skills_dir: Path) -> Optional[str]:
    """The work skill on this machine against the copy the repository carries at `ref`."""
    local = Path(skills_dir).expanduser() / skill / "SKILL.md"
    if not skill or local.parent.is_symlink() or not local.is_file():
        return None  # no private copy on this machine: the repository's file is the one in use
    ref = ref if ref and _git(top, "rev-parse", "--verify", "-q", ref) is not None else _default_ref(top)
    if not ref:
        return None
    inside = ".claude/skills/%s/SKILL.md" % skill
    there = _git(top, "show", "%s:%s" % (ref, inside if rel == "." else "%s/%s" % (rel, inside)))
    if there is None:
        return "작업 스킬 %s이 %s에 없음" % (skill, ref)
    mine, theirs = normalize(local.read_text(encoding="utf-8")), normalize(there)
    if mine == theirs:
        return None
    differ = len(set(mine) ^ set(theirs))
    return "작업 스킬 %s이 %s와 다름(%d줄)" % (skill, ref, differ)


def _target(name: str, top: Path, paths: List[str], owner: bool = True, since: Sequence[str] = ()) -> Optional[dict]:
    """`since`: the branch's newest merged PR as the last pull saw it (`incoming.last_landed`)."""
    dirty = _git(top, "status", "--porcelain", "--", *paths)
    if dirty is None:
        return None  # not a git checkout: nothing to publish from here
    ahead = _git(top, "rev-list", "--count", "HEAD", "--not", "--remotes", "--", *paths)
    waiting = int((ahead or "0").strip() or 0)
    base = _default_ref(top) if waiting else ""
    if base and incoming.landed(top, base, paths, since):
        waiting = 0  # merged by squash and its branch deleted: the commits are nowhere, their content is on main
    branch = (_git(top, "branch", "--show-current") or "").strip()
    remote = (_git(top, "remote", "get-url", "origin") or "").strip()
    return {"name": name, "top": str(top), "paths": paths, "branch": branch, "remote": remote,
            "dirty": len([line for line in dirty.splitlines() if line.strip()]),
            "unpushed": waiting,
            "issues": _branch_issues(top, branch, remote) if owner else []}


def conflicts(local_dir: Path, key: str) -> List[str]:
    """Bundles of the project whose page main changed too: pushing now would undo that change."""
    return sorted(m["id"] for m in candidates.load_all(local_dir)
                  if m.get("main_conflict") and m.get("key") == key and m.get("status") == "review")


def targets(repo_dir: Path, projects_dir: Optional[Path] = None,
            skills_dir: Optional[Path] = None, local_dir: Optional[Path] = None) -> List[dict]:
    """The wiki repo (on its owner's machine) and every project that has a `deploy_root`, each with what is left."""
    repo_dir = Path(repo_dir)
    out = []
    local_dir = Path(local_dir) if local_dir else copied.state_dir(repo_dir)
    owner = candidates.is_owner(local_dir)
    wiki = _target(repo_dir.resolve().name, repo_dir, list(WIKI_DIRS)) if owner else None
    if wiki:
        out.append(wiki)
    projects_dir = Path(projects_dir) if projects_dir else copied.projects_dir(repo_dir)
    for index in sorted(projects_dir.glob("*/index.md")) if projects_dir.is_dir() else []:
        try:
            meta = frontmatter.parse(index.read_text(encoding="utf-8"))[0]
        except (OSError, ValueError):
            continue
        root = meta.get("deploy_root")
        if not root or str(meta.get("publish", "")).strip().lower() in LOCAL_ONLY:
            continue  # no deploy folder, or the project keeps its pages on this machine
        deploy = Path(os.path.expanduser(str(root)))
        top = (_git(deploy, "rev-parse", "--show-toplevel") or "").strip() if deploy.is_dir() else ""
        if not top:
            continue
        rel = os.path.relpath(os.path.realpath(str(deploy)), os.path.realpath(top))
        paths = [d if rel == "." else "%s/%s" % (rel, d) for d in DEPLOY_DIRS + DEPLOY_FILES]
        # `git add` stages nothing at all when one of its paths is neither there nor tracked.
        paths = [p for p in paths if (Path(top) / p).exists() or _git(Path(top), "ls-files", "--", p)]
        # Off the owner's machine the long-lived branch is never pushed, and the next digest brings it up to main.
        found = _target(index.parent.name, Path(top), paths, owner,
                        incoming.load_landed(local_dir).get(index.parent.name, ()))
        if found:
            try:
                skill = projects.load(deploy / projects.CONFIG).work_skill
            except projects.ConfigError:
                skill = ""
            # With a copy the repository's skill is the one in use, whatever a person keeps besides.
            wrong = None if copied.app_of(repo_dir) else skill_issue(
                Path(top), rel, skill, str(meta.get("publish_skill") or "").strip(), skills_dir or SKILLS_DIR)
            if wrong:
                found["issues"].append(wrong)
            if owner and not copied.app_of(repo_dir):
                from fwlib import release  # the owner's tool: a project's copy does not hold it
                found["copy"], found["waiting"] = release.copy_state(repo_dir, Path(top), rel)
                if found["copy"]:
                    found["issues"].append(found["copy"])
            both = conflicts(local_dir, index.parent.name)
            if both:
                found["issues"].append("main도 바꾼 쪽 %d개를 먼저 합쳐 승인한다(%s)" % (len(both), ", ".join(both)))
            found["ticket"] = str(meta.get("publish_ticket") or "")
            found["base"] = str(meta.get("publish_base") or "")
            found["head"] = str(meta.get("publish_head") or "")
            out.append(found)
    return out


def unpublished(repo_dir: Path, projects_dir: Optional[Path] = None,
                skills_dir: Optional[Path] = None, local_dir: Optional[Path] = None) -> List[dict]:
    return [t for t in targets(repo_dir, projects_dir, skills_dir, local_dir)
            if t["dirty"] or t["unpushed"] or t["issues"]]


def _left(target: Dict) -> str:
    parts = []
    if target["dirty"]:
        parts.append("바뀐 파일 %d" % target["dirty"])
    if target["unpushed"]:
        parts.append("안 올린 커밋 %d" % target["unpushed"])
    parts.extend(target.get("issues") or [])
    return "%s(%s)" % (target["name"], ", ".join(parts))


def lines(repo_dir: Path, local_dir: Optional[Path] = None,
          projects_dir: Optional[Path] = None, skills_dir: Optional[Path] = None) -> List[str]:
    """What is waiting after the digest, in the words the session is to act on."""
    repo_dir = Path(repo_dir)
    local_dir = Path(local_dir) if local_dir else copied.state_dir(repo_dir)
    skill = "/context-digest" if copied.app_of(repo_dir) else "/wiki-publish"
    out = []
    new = unasked(local_dir)
    if new:
        out.append("- 승인 대기 %d개 (아직 묻지 않은 것 %d개): 번호 목록을 보이고 승인·거절을 묻는다 → "
                   "물은 뒤 `publish.py asked`" % (len(review_ids(local_dir)), len(new)))
    left = unpublished(repo_dir, projects_dir, skills_dir, local_dir)
    if left:
        out.append("- 승인했지만 올리지 않은 것: %s → `%s` (묻지 않고 커밋·푸시·PR까지)"
                   % (" · ".join(_left(t) for t in left), skill))
    return out
