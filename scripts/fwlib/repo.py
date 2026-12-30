"""Map a session cwd to its repo, worktree, and wiki key.

The key comes from the project files of the cwd's repository (`fwlib/projects.py`), so no
repository is named here:

- a project whose app folder holds the cwd gives its key; a project at the repository root (a
  single-app repository) gives its key for every cwd of the repository
- another app of a repository that has a project is `<prefix><app>`: the prefix is what a
  project's key carries before the name of its app folder (`acme-shop` in `apps/shop` gives
  `acme-`). The root of such a repository is the prefix without its dash
- a repository with no project is `<repository folder>-<app>`, and `<repository folder>` at its root

The cwd may be gone (an old worktree), so the path is taken apart as text and only the
repository root is read from disk.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Optional, Tuple

from fwlib import frontmatter, projects

MISC_KEY = "_misc"
_WORKTREES_MARKER = "/.claude/worktrees/"


@dataclass
class RepoInfo:
    repo_root: Optional[Path]
    repo_name: str
    worktree: Optional[str]
    rel_path: str
    key: str


def _misc() -> RepoInfo:
    return RepoInfo(repo_root=None, repo_name="", worktree=None, rel_path="", key=MISC_KEY)


@lru_cache(maxsize=None)
def _apps(repo_root: str, projects_dir: Optional[str]) -> Tuple[Tuple[str, str], ...]:
    """(app path below the repository root, key) of the repository's projects, deepest path first."""
    found = []
    for project in projects.for_folder(repo_root, projects_dir) if Path(repo_root).is_dir() else ():
        app = projects.prefix_of(project.folder)
        if app is not None:
            found.append((app, project.key))
    if not found and projects_dir:  # the repository is gone: where its pages were deployed still tells
        for index in sorted(Path(projects_dir).glob("*/index.md")):
            root = os.path.expanduser(str(frontmatter.parse(index.read_text(encoding="utf-8"))[0].get("deploy_root") or ""))
            before, mark, after = (root + "/").partition(_WORKTREES_MARKER)
            if mark and before == repo_root:
                app = after.partition("/")[2].strip("/")
                found.append((app + "/" if app else "", index.parent.name))
    return tuple(sorted(found, key=lambda pair: -len(pair[0])))


def _prefix(apps: Tuple[Tuple[str, str], ...]) -> Optional[str]:
    """What a key of this repository carries before its app folder's name."""
    for app, key in apps:
        name = PurePosixPath(app).name if app else ""
        if name and key.endswith(name) and key != name:
            return key[:-len(name)]
    return None


def _key(repo_root: Path, rel_path: str, apps: Tuple[Tuple[str, str], ...] = ()) -> str:
    here = rel_path + "/" if rel_path else ""
    for app, key in apps:
        if here.startswith(app):
            return key
    prefix = _prefix(apps)
    if prefix is None:
        prefix = f"{repo_root.name}-"
    parts = PurePosixPath(rel_path).parts if rel_path else ()
    if len(parts) >= 2 and parts[0] == "apps":
        return prefix + parts[1]
    return prefix.rstrip("-") or repo_root.name


def _relative(path: PurePosixPath, base: PurePosixPath) -> Optional[str]:
    try:
        rel = path.relative_to(base).as_posix()
    except ValueError:
        return None
    return "" if rel == "." else rel


def _find_git_root(cwd: PurePosixPath, root: PurePosixPath) -> Optional[PurePosixPath]:
    for candidate in (cwd, *cwd.parents):
        if _relative(candidate, root) is None:
            return None
        if (Path(candidate) / ".git").exists():
            return candidate
    return None


def resolve(cwd: str, repos_root: Path, projects_dir: Optional[Path] = None) -> RepoInfo:
    """`projects_dir` is the folder of the connected projects' records: the projects it deploys to count
    for a repository whose own checkout has no project file yet."""
    root = PurePosixPath(repos_root)
    if _WORKTREES_MARKER in cwd + "/":
        before, after = (cwd + "/").split(_WORKTREES_MARKER, 1)
        worktree, _, rel_path = after.partition("/")
        repo_root = PurePosixPath(before)
        rel_path = rel_path.rstrip("/")
    else:
        worktree = None
        path = PurePosixPath(cwd)
        repo_root = _find_git_root(path, root)
        if repo_root is None:
            return _misc()
        rel_path = _relative(path, repo_root) or ""
    repo_name = _relative(repo_root, root)
    if not repo_name:
        return _misc()
    apps = _apps(str(repo_root), str(projects_dir) if projects_dir else None)
    return RepoInfo(repo_root=Path(repo_root), repo_name=repo_name, worktree=worktree,
                    rel_path=rel_path, key=_key(Path(repo_root), rel_path, apps))
