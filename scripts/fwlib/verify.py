"""Tell which project pages need a re-check against the repo's main code.

A project page is true only as long as the code it describes stays the same. `mark` records,
per page, the commit of `origin/main` the page was last checked against
(`_local/verify/<key>.json`). `recheck` then lists every approved page whose body names a
file (a backticked path) that changed on main since that commit, or that was never checked.
Nothing here edits a page: it only says where to look (CLI: `scripts/verify.py`, in the wiki repository only).
"""
from __future__ import annotations

import datetime
import fnmatch
import json
import re
import subprocess
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from fwlib import frontmatter
from fwlib.sync import INDEX_FILE, _deploy_root, _project_metas

DEFAULT_REF = "origin/main"
NEVER = "never checked"
_TICK = re.compile(r"`([^`\n]+)`")
_PATHISH = re.compile(r"^[\w.@$\[\]*+\-/]+$")
_BARE = (".md", ".json", ".mjs", ".js", ".ts", ".tsx", ".yml", ".yaml", ".sh")


def refs(body: str) -> List[str]:
    """Backticked tokens of a page body that look like repo paths, in order, no duplicates.
    A token counts when it has a `/` or is a bare file name of a known kind (`AGENTS.md`);
    placeholders (`<domain>`), URLs, query strings and code expressions are left out."""
    out: List[str] = []
    for token in _TICK.findall(body):
        token = token.strip().rstrip(".,;:")
        if not _PATHISH.match(token) or token.startswith(("http", "/", "-", "@")):
            continue
        if "/" not in token and not token.endswith(_BARE):
            continue  # `response.data` is code; a bare name counts only as a known file kind
        if token not in out:
            out.append(token)
    return out


def _hits(token: str, prefix: str, files: Iterable[str]) -> Set[str]:
    """Files a token names: tried under the app folder first, then from the repo root."""
    for base in ([prefix + token] if prefix else []) + [token]:
        base = base.rstrip("/")
        if "*" in base:
            found = {f for f in files if fnmatch.fnmatch(f, base) or fnmatch.fnmatch(f, base + "/*")}
        else:
            found = {f for f in files if f == base or f.startswith(base + "/")}
        if found:
            return found
    return set()


def touched(body: str, prefix: str, files: Set[str], changed: Set[str]) -> List[str]:
    """Changed files that the body names (sorted). `files` is every file on main."""
    out: Set[str] = set()
    for token in refs(body):
        out |= _hits(token, prefix, files) & changed
    return sorted(out)


def _git(root: Path, *args: str) -> Optional[str]:
    try:
        done = subprocess.run(["git", "-C", str(root)] + list(args), stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, universal_newlines=True)
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def ledger_path(local_dir: Path, key: str) -> Path:
    return Path(local_dir) / "verify" / ("%s.json" % key)


def load(local_dir: Path, key: str) -> Dict[str, dict]:
    path = ledger_path(local_dir, key)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _pages(key: str, projects_dir: Path) -> Tuple[Optional[Path], List[Tuple[str, str]]]:
    """(deploy root, [(slug, body)]) for the approved pages of a key. The body is the deployed
    full text when there is one, else what the local meta holds."""
    project = Path(projects_dir) / key
    if not (project / INDEX_FILE).exists():
        raise ValueError("unknown project key: %s" % key)
    root = _deploy_root(project)
    pages = []
    for slug, _path, meta, body in _project_metas(project):
        if meta.get("status") != "approved":
            continue
        doc = root / "docs" / "ai-context" / str(meta.get("type")) / ("%s.md" % slug) if root else None
        if doc is not None and doc.exists():
            body = frontmatter.parse(doc.read_text(encoding="utf-8"))[1]
        pages.append((slug, body))
    return root, pages


def head(key: str, projects_dir: Path, ref: str = DEFAULT_REF) -> str:
    root = _deploy_root(Path(projects_dir) / key)
    sha = _git(root, "rev-parse", ref) if root else None
    if not sha:
        raise ValueError("cannot read %s in the deploy root of %s" % (ref, key))
    return sha.strip()


def checked_commit(key: str, projects_dir: Path, commit: Optional[str],
                   ref: str = DEFAULT_REF) -> Optional[str]:
    """Full sha of `commit`, the `ref` commit a project page was checked against before approval.

    None when the check is off: the key has no deploy root or it is not a git checkout.
    ValueError when `commit` is missing, unknown there, or not part of `ref` (a work or
    release branch is not what project facts are checked against)."""
    project = Path(projects_dir) / key
    root = _deploy_root(project) if (project / INDEX_FILE).exists() else None
    if root is None or _git(root, "rev-parse", "--git-dir") is None:
        return None
    if not commit:
        raise ValueError(
            "a projects page is approved only after its body was checked against %s: pass "
            "--checked <commit> (now %s)" % (ref, (_git(root, "rev-parse", "--short", ref) or "?").strip()))
    sha = _git(root, "rev-parse", "--verify", "--quiet", "%s^{commit}" % commit)
    if not sha:
        raise ValueError("--checked %s: no such commit in %s" % (commit, root))
    if _git(root, "merge-base", "--is-ancestor", sha.strip(), ref) is None:
        raise ValueError("--checked %s is not on %s" % (commit, ref))
    return sha.strip()


def mark(key: str, projects_dir: Path, local_dir: Path, slugs: Optional[List[str]],
         commit: Optional[str] = None, ref: str = DEFAULT_REF,
         today: Optional[datetime.date] = None) -> List[str]:
    """Record that these pages (all approved pages when `slugs` is None) were checked against
    `commit` (default: the current `ref`). Returns the slugs written."""
    _root, pages = _pages(key, projects_dir)
    known = [slug for slug, _ in pages]
    targets = known if slugs is None else slugs
    unknown = [s for s in targets if s not in known]
    if unknown:
        raise ValueError("not an approved page of %s: %s" % (key, ", ".join(unknown)))
    commit = commit or head(key, projects_dir, ref)
    ledger = load(local_dir, key)
    stamp = (today or datetime.date.today()).isoformat()
    for slug in targets:
        ledger[slug] = {"commit": commit, "date": stamp}
    path = ledger_path(local_dir, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")
    return targets


def recheck(key: str, projects_dir: Path, local_dir: Path,
            ref: str = DEFAULT_REF) -> Optional[List[Tuple[str, str]]]:
    """[(slug, reason)] for approved pages to look at again, sorted by slug. The reason is
    `never checked` or the changed files the page names. None when nothing was ever marked
    for this key or the deploy root is not a git checkout (the check is off)."""
    ledger = load(local_dir, key)
    root, pages = _pages(key, projects_dir)
    if not ledger or root is None:
        return None
    listing = _git(root, "ls-tree", "-r", "--name-only", "--full-tree", ref)
    prefix = _git(root, "rev-parse", "--show-prefix")
    if listing is None or prefix is None:
        return None
    files = set(listing.splitlines())
    prefix = prefix.strip()
    changed_by_commit: Dict[str, Optional[Set[str]]] = {}
    out = []
    for slug, body in pages:
        entry = ledger.get(slug)
        if not entry:
            out.append((slug, NEVER))
            continue
        commit = entry["commit"]
        if commit not in changed_by_commit:
            diff = _git(root, "diff", "--name-only", commit, ref)
            changed_by_commit[commit] = None if diff is None else set(diff.splitlines())
        changed = changed_by_commit[commit]
        if changed is None:
            out.append((slug, "unknown commit %s" % commit[:9]))
            continue
        hit = touched(body, prefix, files, changed)
        if hit:
            shown = ", ".join(hit[:3]) + (" (+%d)" % (len(hit) - 3) if len(hit) > 3 else "")
            out.append((slug, "changed: %s" % shown))
    return out
