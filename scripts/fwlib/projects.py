"""Per-project values the hooks check, read from the project's own repository.

A project keeps one file in its app folder, `<app>/.claude/fw-project.json` (the repository root for
a single-app repository). The wiki repository holds the checks; the values live there, so this repository
names no organization, repository or channel.

    {
      "key": "acme-shop",                         required; the wiki key of the project
      "remote": "github.example.com/acme/front",  host/owner/name of origin, any spelling
      "branch_name": "^(?:[a-z]{2,6}-\\d+)$",     new branch names must match (case ignored)
      "work_branch": "^abc-",                     branches of this app's work; the rest of a repository
                                                  with several apps is other people's
      "pr_base": "^release-",                     a PR must name a base that matches
      "pr_title": "^\\[[A-Z]+-\\d+\\]\\s*\\S",    a PR title must match
      "work_skill": "acme-shop-feature",          the skill a work session of this project starts with
      "review_before_push": true,                 pushes need a review verdict first
      "memory_dirs": ["-acme-front"],             memory folders that belong to this project
      "slack_no_post": ["C0000000000"],           channels never posted to
      "generated": ["/src/api/[^/]+/types/"],     generated files, never edited by hand
      "topics": ["결제", "배포·환경"],              order of the topic sections in the doc index
      "plugins": {"acme-review@acme-plugins":     Claude Code plugins the work uses, each with the
          "https://github.example.com/acme/plugins.git"},    git address of its marketplace
      "fact_base": "origin/main"                  the branch `sync.py --pull` follows and facts are read from
    }

A field left out switches its check off (`generated` falls back to `hook_guard`'s common pattern). A file that does not parse raises `ConfigError` from
`load`; the finders skip it, so one broken file never switches the other projects' checks off.

Finding the projects of a folder (`for_folder`):
1. `inside`: walk up from the folder. The first `.claude/fw-project.json` on the way is the project.
   At the repository root (a `.git` entry), every `apps/*/.claude/fw-project.json` counts. Nothing
   above the repository root is read.
2. If the tree has none, `known`: the files under each `projects/<key>/index.md` `deploy_root` of
   this checkout, kept when their `remote` is the folder's origin. This covers a checkout cut before
   the file reached its base branch.

`for_folder` answers for the repository: from the repository root, or by remote, it gives every
project of the repository. `for_path` narrows that to the projects whose app folder holds the
folder, by the path below the repository root (`apps/shop/` in any checkout of the repository).
"""
from __future__ import annotations

import json
import re
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from fwlib import frontmatter

CONFIG = Path(".claude") / "fw-project.json"
GIT_TIMEOUT = 5
_TEXT = ("remote", "branch_name", "work_branch", "pr_base", "pr_title", "work_skill", "fact_base")
_PATTERNS = ("branch_name", "work_branch", "pr_base", "pr_title")
_LISTS = ("memory_dirs", "slack_no_post", "generated", "topics")
_PATTERN_LISTS = ("generated",)


# A key and a skill name become folder names on this machine, so they may not hold a path.
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# Both go to the `claude plugin` command line, so neither may read as an option.
_PLUGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9._-]*")
_PLUGIN_SOURCE = re.compile(r"https://[A-Za-z0-9.-]+/[A-Za-z0-9._/-]+\.git")
MATCH_SECONDS = 0.5   # one pattern
BUDGET_SECONDS = 2.0  # every pattern of one hook run


class ConfigError(ValueError):
    pass


class _TooSlow(Exception):
    pass


_spent = 0.0


def search(pattern: str, text: str, flags: int = 0) -> Optional[bool]:
    """Whether a project's pattern matches; None when it takes too long to tell (a name is then refused).

    The pattern comes from a repository this machine merely cloned, and one like `(a+)+$` would
    hold a hook, and with it the session, for hours. `re` looks at signals while it matches."""
    global _spent
    left = min(MATCH_SECONDS, BUDGET_SECONDS - _spent)
    if left <= 0:
        return None

    def stop(_signal, _frame):
        raise _TooSlow()

    try:
        before = signal.signal(signal.SIGALRM, stop)
    except (AttributeError, ValueError):  # no such signal here, or not the main thread
        return re.search(pattern, text, flags) is not None
    started = time.monotonic()
    try:
        signal.setitimer(signal.ITIMER_REAL, left)
        try:
            return re.search(pattern, text, flags) is not None
        finally:  # inside: the time may run out right here
            signal.setitimer(signal.ITIMER_REAL, 0)
    except _TooSlow:
        return None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)
        _spent += time.monotonic() - started


@dataclass(frozen=True)
class Project:
    key: str
    folder: Path
    remote: str = ""
    branch_name: str = ""
    work_branch: str = ""
    pr_base: str = ""
    pr_title: str = ""
    work_skill: str = ""
    review_before_push: bool = False
    memory_dirs: Tuple[str, ...] = ()
    slack_no_post: Tuple[str, ...] = ()
    generated: Tuple[str, ...] = ()
    topics: Tuple[str, ...] = ()
    fact_base: str = ""
    plugins: Tuple[Tuple[str, str], ...] = ()

    def branch_ok(self, name: str) -> bool:
        return not self.branch_name or bool(search(self.branch_name, name, re.I))

    @property
    def prefix(self) -> str:
        """The app folder below the repository root (`apps/shop/`); "" when the repository is the project."""
        return prefix_of(self.folder) or ""

    def own_branch(self, name: str) -> bool:
        """Whether `name` is a branch of this project's work, and not of another app in the repository.

        A project that names no `work_branch`, or that has the repository to itself, owns every branch."""
        return not self.work_branch or not self.prefix or search(self.work_branch, name, re.I) is not False

    def base_ok(self, base: Optional[str]) -> bool:
        """A project that names a base pattern needs a base, so a PR without one is not ok."""
        return not self.pr_base or bool(base and search(self.pr_base, base))

    def title_ok(self, title: str) -> bool:
        return not self.pr_title or bool(search(self.pr_title, title))


def normalize_remote(url: str) -> str:
    """`host/owner/name`, lower case, for any spelling of a git remote."""
    text = (url or "").strip()
    text = re.sub(r"^[a-z][a-z0-9+.-]*://", "", text, flags=re.I)
    text = re.sub(r"^[^@/]+@", "", text)
    text = re.sub(r"^([^/:]+):(?!\d+/)", r"\1/", text)
    text = re.sub(r"\.git$", "", text.rstrip("/"))
    return text.lower()


def remote_of(folder) -> str:
    try:
        done = subprocess.run(["git", "-C", str(folder), "config", "--get", "remote.origin.url"],
                              capture_output=True, text=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return ""
    return normalize_remote(done.stdout) if done.returncode == 0 else ""


def prefix_of(folder) -> Optional[str]:
    """The path of `folder` below its repository root (`apps/shop/`, "" at the root); None outside one.

    Read from the folders alone (the first `.git` entry on the way up), so it also answers for a
    folder that is gone, as long as the repository root is still there."""
    start = Path(folder)
    for place in (start, *start.parents):
        if (place / ".git").exists():
            below = start.relative_to(place).as_posix()
            return "" if below == "." else below + "/"
    return None


def load(path) -> Project:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ConfigError("%s: %s" % (path, error))
    if not isinstance(data, dict):
        raise ConfigError("%s: not an object" % path)
    key = data.get("key")
    if not isinstance(key, str) or not key.strip():
        raise ConfigError("%s: `key` is required" % path)
    values = {"key": key.strip(), "folder": path.parent.parent}
    for name in _TEXT:
        value = data.get(name, "")
        if not isinstance(value, str):
            raise ConfigError("%s: `%s` must be text" % (path, name))
        values[name] = value.strip()
    for name in ("key", "work_skill"):
        if values[name] and not _NAME.fullmatch(values[name]):
            raise ConfigError("%s: `%s` must be a plain name (letters, digits, `.`, `_`, `-`)" % (path, name))
    for name in _PATTERNS:
        try:
            re.compile(values[name])
        except re.error as error:
            raise ConfigError("%s: `%s` is not a pattern (%s)" % (path, name, error))
    values["remote"] = normalize_remote(values["remote"])
    review = data.get("review_before_push", False)
    if not isinstance(review, bool):
        raise ConfigError("%s: `review_before_push` must be true or false" % path)
    values["review_before_push"] = review
    for name in _LISTS:
        value = data.get(name, [])
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ConfigError("%s: `%s` must be a list of text" % (path, name))
        values[name] = tuple(item.strip() for item in value if item.strip())
    for name in _PATTERN_LISTS:
        for pattern in values[name]:
            try:
                re.compile(pattern)
            except re.error as error:
                raise ConfigError("%s: `%s` has a bad pattern (%s)" % (path, name, error))
    plugins = data.get("plugins", {})
    if not isinstance(plugins, dict) or not all(
            _PLUGIN.fullmatch(name) and isinstance(source, str) and _PLUGIN_SOURCE.fullmatch(source)
            for name, source in plugins.items()):
        raise ConfigError("%s: `plugins` must map `<plugin>@<marketplace>` to an https git address" % path)
    values["plugins"] = tuple(plugins.items())
    return Project(**values)


def topic_order(app_root) -> Tuple[str, ...]:
    """The `topics` of the project whose app folder is `app_root`; () when it names none."""
    if not app_root:
        return ()
    found = _loaded([Path(app_root).expanduser() / CONFIG])
    return found[0].topics if found else ()


def _loaded(paths) -> List[Project]:
    found = []
    for path in paths:
        try:
            found.append(load(path))
        except ConfigError:
            continue
    return found


def inside(folder) -> List[Project]:
    """The projects whose file is in the tree of `folder`: on the way up, or under the repository root."""
    start = Path(folder)
    for place in (start, *start.parents):
        if (place / CONFIG).is_file():
            return _loaded([place / CONFIG])
        if (place / ".git").exists():
            return _loaded(sorted(place.glob("apps/*/%s" % CONFIG.as_posix())))
    return []


def known(projects_dir) -> List[Project]:
    """The projects this checkout deploys to: the file under each `deploy_root`."""
    if not projects_dir:
        return []
    paths = []
    for index in sorted(Path(projects_dir).glob("*/index.md")):
        try:
            meta, _ = frontmatter.parse(index.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        root = str(meta.get("deploy_root") or "").strip()
        if root and (Path(root).expanduser() / CONFIG).is_file():
            paths.append(Path(root).expanduser() / CONFIG)
    return _loaded(paths)


def connected(projects_dir) -> Tuple[str, ...]:
    """The keys of the projects this machine deploys to (`projects/<key>/` with a `deploy_root`)."""
    out = []
    for index in sorted(Path(projects_dir).glob("*/index.md")):
        try:
            if frontmatter.parse(index.read_text(encoding="utf-8"))[0].get("deploy_root"):
                out.append(index.parent.name)
        except (OSError, ValueError):
            continue
    return tuple(out)


def repositories(root) -> List[Path]:
    """The checkouts at `<root>/<repo>` and `<root>/<group>/<repo>`."""
    out = []
    for first in sorted(Path(root).iterdir()) if Path(root).is_dir() else []:
        if (first / ".git").exists():
            out.append(first)
        elif first.is_dir() and not first.name.startswith("."):
            out += [sub for sub in sorted(first.iterdir()) if (sub / ".git").exists()]
    return out


def for_folder(folder, projects_dir=None) -> List[Project]:
    found = inside(folder)
    if found or not projects_dir:
        return found
    remote = remote_of(folder)
    return [project for project in known(projects_dir) if remote and project.remote == remote]


def for_path(folder, projects_dir=None) -> List[Project]:
    """The projects of `folder`'s repository whose app folder holds `folder`."""
    found = for_folder(folder, projects_dir)
    if not found:
        return []
    here = prefix_of(folder)
    if here is None:
        return []
    apps = [(project, prefix_of(project.folder)) for project in found]
    return [project for project, app in apps if app is not None and here.startswith(app)]
