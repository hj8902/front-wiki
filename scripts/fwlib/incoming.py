"""Bring this machine's records of one project in line with the project's `main`.

The project's repository is the only original. Every machine keeps its own records
(`projects/<key>/*.md`, bundles, deployed-file hashes) and its own worktree, so a page that reached
`main` from another machine is unknown here until `pull` runs. It runs before a digest (so the new
judgments are made against what is there) and right before a push.

Per page, three versions of its files are compared, as git blobs:

    base    the commit of `main` this machine was last in line with (`_local/synced.json`), else the
            point where the worktree's branch left `main`
    main    the commit just fetched
    here    the worktree, with what was approved here and is not on `main` yet

    here == main          nothing to write; the local record follows the file
    main == base          only this machine changed the page (or nobody did): left alone
    here == base          `taken`: main's version is written, records follow
    gone from main        and unchanged here: `retired`, the files go, the record is marked deprecated,
                          an approved bundle is rejected (an open one keeps its status, see below)
    main in our history   an earlier version of ours arrived on main; ours is newer: left alone
    all three differ      `conflict`: nothing is overwritten; when the page has a bundle, main's version is put in
                          `_local/incoming/<key>/<slug>.md` and the bundle goes back to review
    uncommitted hand edit `blocked`: neither ours nor main's, a person looks at it

An open bundle about a page that main changed is reported as `overlap` and marked `main_changed`;
`candidates.py approve` refuses it until its body file is written again after that moment.
The doc index is never merged: it is generated from the pages every time.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from fwlib import candidates, deploy, docs, frontmatter, projects, sync
from fwlib.deploy import WriteResult
from fwlib.state import State

SYNCED_FILE = "synced.json"
LANDED_FILE = "landed.json"
INCOMING_DIR = "incoming"
GIT_SECONDS = 180
GH_SECONDS = 30
RULES_DIR = ".claude/rules"
BRANCH = "ai-context"  # the branch the pages are written on (scripts/connect.py makes it)
HELD = ("conflict", "blocked")
OPEN = ("pending", "review")
FIELDS = ("type", "title", "topic", "scope", "asks")  # a bundle's settings that its page repeats
_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


class GitError(ValueError):
    pass


def git(cwd, *args: str, stdin: Optional[str] = None) -> str:
    try:
        done = subprocess.run(["git", "-C", str(cwd)] + list(args), capture_output=True,
                              input=stdin.encode("utf-8") if stdin else None, timeout=GIT_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        raise GitError("git %s: %s" % (args[0], error))
    if done.returncode != 0:
        raise GitError("git %s: %s" % (args[0], done.stderr.decode("utf-8", "replace").strip()
                                       or "exit %d" % done.returncode))
    return done.stdout.decode("utf-8")  # bytes, so that a CRLF file keeps its hash


def _try(cwd, *args: str) -> Optional[str]:
    try:
        return git(cwd, *args).strip()
    except GitError:
        return None


def default_ref(cwd, root: Optional[Path] = None) -> str:
    """The branch the project's facts live on: its `fact_base`, else origin's default branch."""
    config = Path(root) / projects.CONFIG if root else None
    if config is not None and config.is_file():
        try:
            named = projects.load(config).fact_base
        except projects.ConfigError:
            named = ""
        if named and _try(cwd, "rev-parse", "--verify", "-q", named + "^{commit}"):
            return named
    head = _try(cwd, "rev-parse", "--abbrev-ref", "origin/HEAD")
    for name in ([head] if head and head != "origin/HEAD" else []) + ["origin/main", "origin/master"]:
        if _try(cwd, "rev-parse", "--verify", "-q", name + "^{commit}"):
            return name
    raise GitError("no main branch of origin is known in %s" % cwd)


def fetch(cwd) -> None:
    """The latest state of origin; an error stops the caller (an old copy would look up to date)."""
    git(cwd, "fetch", "-q", "origin")


@dataclass
class Page:
    """One page's files, by path relative to the deploy root, in the three versions (blob ids)."""
    slug: str
    base: Dict[str, str] = field(default_factory=dict)
    main: Dict[str, str] = field(default_factory=dict)
    here: Dict[str, str] = field(default_factory=dict)


def _slug_at(rel: str) -> Optional[str]:
    """The slug of a page file (`docs/ai-context/<type>/<slug>.md`, `.claude/rules/fw-<slug>.md`)."""
    folder, _, name = rel.rpartition("/")
    if not name.endswith(".md") or rel == "%s/%s" % (RULES_DIR, deploy.COMMON_RULES):
        return None
    name = name[:-3]
    if folder == RULES_DIR and name.startswith(deploy.RULES_PREFIX):
        name = name[len(deploy.RULES_PREFIX):]
    elif folder not in ["%s/%s" % (docs.DOCS_DIR.as_posix(), t) for t in docs.DOC_TYPES]:
        return None
    return name if _SLUG.fullmatch(name) else None


def _tree(top: Path, commit: str, prefix: str) -> Dict[str, str]:
    out = {}
    listed = git(top, "ls-tree", "-r", "-z", commit, "--", prefix + docs.DOCS_DIR.as_posix(), prefix + RULES_DIR)
    for entry in listed.split("\0"):
        head, _, path = entry.partition("\t")
        if head and head.split()[0] != "120000":  # a symlink is nobody's page
            out[path[len(prefix):]] = head.split()[2]
    return out


def _worktree(top: Path, root: Path, prefix: str) -> Dict[str, str]:
    files = [p for folder in (root / docs.DOCS_DIR, root / RULES_DIR) if folder.is_dir()
             for p in sorted(folder.rglob("*.md")) if p.is_file() and not p.is_symlink()]
    rels = [p.relative_to(root).as_posix() for p in files]
    if not rels:
        return {}
    blobs = git(top, "hash-object", "--stdin-paths", stdin="".join(prefix + r + "\n" for r in rels)).split()
    return dict(zip(rels, blobs))


def _pages(base, main, here) -> List[Page]:
    found: Dict[str, Page] = {}
    for name, tree in (("base", base), ("main", main), ("here", here)):
        for rel, blob in tree.items():
            slug = _slug_at(rel)
            if slug:
                getattr(found.setdefault(slug, Page(slug)), name)[rel] = blob
    return [found[slug] for slug in sorted(found)]


def _ours_before(top: Path, prefix: str, page: Page) -> bool:
    """main's version of every changed file was once this branch's own, after the base version."""
    changed = [r for r in set(page.main) | set(page.base) if page.main.get(r) != page.base.get(r)]
    for rel in changed:
        blob = page.main.get(rel)
        log = git(top, "log", "--format=", "--raw", "--no-abbrev", "--no-renames", "HEAD", "--", prefix + rel)
        seen = [line.split()[3] for line in log.splitlines() if line.startswith(":")]  # newest first
        if blob is None or blob not in seen:
            return False
        base = page.base.get(rel)
        if base in seen and seen.index(base) < seen.index(blob):
            return False  # main went back to an older version: a change somebody made
    return True


def _recorded(root: Path, rel: str, state: State) -> bool:
    """The file is as this machine last wrote it, or it is committed."""
    path = root / rel
    text = deploy.read_text(path)
    if text is None:
        return True
    return (state.deploy_hashes.get(os.path.realpath(str(path))) == sync._sha256(text)
            or _try(root, "status", "--porcelain", "--", rel) == "")


def _bundle(local_dir: Path, key: str, slug: str) -> Optional[dict]:
    """The bundle of a page: the open one if there is one, else the approved one."""
    found = [c for c in candidates.load_all(local_dir)
             if (c.get("layer"), c.get("key")) == ("projects", key) and candidates.slug_of(c["id"]) == slug
             and c.get("status") in OPEN + candidates.APPROVED_STATUSES]
    return next((c for c in found if c.get("status") in OPEN), found[0] if found else None)


class _Pull:
    def __init__(self, key, project, root, top, prefix, commit, state, dry_run, local_dir):
        self.key, self.project, self.root, self.top = key, project, root, top
        self.prefix, self.commit, self.state = prefix, commit, state
        self.dry_run, self.local_dir = dry_run, local_dir
        self.results: List[WriteResult] = []

    def say(self, status: str, what) -> None:
        self.results.append(WriteResult(status, "", str(what)))

    def text(self, rel: str) -> str:
        return git(self.top, "show", "%s:%s" % (self.commit, self.prefix + rel))

    def record(self, page: Page) -> Optional[Tuple[dict, str]]:
        """(local record, doc body) of main's version; None when it is not a page we can carry."""
        rules = next((r for r in page.main if r.startswith(RULES_DIR + "/")), None)
        doc = next((r for r in sorted(page.main) if r != rules), None)
        texts = {rel: self.text(rel) for rel in (rules, doc) if rel}
        meta, body = deploy.deployed_page(texts[doc or rules])
        if (meta.get("layer"), meta.get("key"), meta.get("status")) != ("projects", self.key, "approved"):
            return None
        if meta.get("always") or meta.get("pre_read"):
            return None  # it also owns a line in an instruction file: taken by hand (`--accept`)
        first = rules or doc
        record = dict(meta, line=None, deploy_path=[str(self.root / rel) for rel in (rules, doc) if rel],
                      primary_kind="rules" if rules else "doc", deployed_hash=sync._sha256(texts[first]))
        return record, body if doc else ""

    def write_files(self, page: Page) -> None:
        for rel in sorted(set(page.here) | set(page.main)):
            path = self.root / rel
            if self.dry_run or page.here.get(rel) == page.main.get(rel):
                if not self.dry_run:
                    sync.record_current(self.state, path)
                continue
            if rel in page.main:
                deploy._atomic_write(path, self.text(rel))
                sync.record_current(self.state, path)
            else:
                path.unlink()
                self.state.deploy_hashes.pop(os.path.realpath(str(path)), None)

    def follow(self, page: Page) -> bool:
        """The local record, and the bundle, say what main says. True when something changed."""
        got = self.record(page)
        if got is None:
            self.say("skipped", page.slug)
            return False
        record, body = got
        path = self.project / ("%s.md" % page.slug)
        old = frontmatter.parse(deploy.read_text(path) or "")[0]
        self.write_files(page)
        if old == record:
            return False
        if not self.dry_run:
            deploy._atomic_write(path, frontmatter.dump(record, ""))
            sync.record_current(self.state, path)
        self.follow_bundle(page, old, record, body, bool(old))
        return True

    def follow_bundle(self, page: Page, old: dict, record: dict, body: str, known: bool) -> None:
        cand = _bundle(self.local_dir, self.key, page.slug)
        if cand is None:
            return
        for name in FIELDS if known else ():  # what was not changed here follows main
            if (cand.get(name) or None) == (old.get(name) or None):
                if record.get(name):
                    cand[name] = record[name]
                else:
                    cand.pop(name, None)
        if cand.get("status") in OPEN:
            self.say("overlap", cand["id"])
            self.reopen(page, cand, body, False)
        elif not self.dry_run:
            candidates.save(self.local_dir, cand)
            source = self.local_dir / "bodies" / ("%s.md" % cand["id"])
            if source.exists() and body:
                source.write_text(body, encoding="utf-8")

    def reopen(self, page: Page, cand: dict, body: str, conflict: bool) -> None:
        """Leave main's version beside the bundle; its approval waits for a body written after now."""
        if self.dry_run:
            return
        copy = self.local_dir / INCOMING_DIR / self.key / ("%s.md" % page.slug)
        copy.parent.mkdir(parents=True, exist_ok=True)
        if not body and page.main:  # a rule without a doc, or a page we cannot carry
            body = self.text(sorted(page.main)[-1])
        copy.write_text(body or "(main에서 삭제됨)\n", encoding="utf-8")
        cand["main_changed"] = "%.3f" % time.time()
        if conflict:
            cand.update(status="review", reapprove=True, main_conflict=True)
        candidates.save(self.local_dir, cand)

    def retire(self, page: Page) -> None:
        self.say("retired", page.slug)
        path = self.project / ("%s.md" % page.slug)
        old, body = frontmatter.parse(deploy.read_text(path) or "")
        cand = _bundle(self.local_dir, self.key, page.slug)
        if cand is not None and cand.get("status") in OPEN:
            self.say("overlap", cand["id"])
        if self.dry_run:
            return
        self.write_files(page)
        if old:
            deploy._atomic_write(path, frontmatter.dump(dict(old, status="deprecated"), body))
            sync.record_current(self.state, path)
        if cand is not None and cand.get("status") in OPEN:
            self.reopen(page, cand, "", False)
        elif cand is not None:
            candidates.reject(self.local_dir, cand["id"], "main에서 삭제됨")

    def hold(self, page: Page) -> None:
        """Both sides changed the page. Overwrites nothing."""
        if not all(_recorded(self.root, rel, self.state) for rel in page.here):
            return self.say("blocked", page.slug)
        self.say("conflict", page.slug)
        cand = _bundle(self.local_dir, self.key, page.slug)
        if cand is not None:
            got = self.record(page) if page.main else None
            self.reopen(page, cand, got[1] if got else "", True)

    def page(self, page: Page) -> None:
        ours = frontmatter.parse(deploy.read_text(self.project / ("%s.md" % page.slug)) or "")[0].get("status")
        if page.main and page.here == page.main:
            if self.follow(page):
                self.say("taken", page.slug)
        elif page.main == page.base:
            pass  # nothing new on main
        elif page.here == page.base or not page.here:
            if page.main:
                if self.record(page) is None:
                    self.say("skipped", page.slug)
                elif not page.here and page.base and ours == "deprecated":
                    self.hold(page)  # retired here, changed there
                else:
                    self.say("taken", page.slug)
                    self.follow(page)
            elif page.here or ours == "approved":
                self.retire(page)
        elif not _ours_before(self.top, self.prefix, page):
            self.hold(page)


_CHANGE = re.compile(r":\d+ \d+ [0-9a-f]+ ([0-9a-f]+) [A-Z]\0([^\0]+)\0")


def _github(top: Path, root: Path) -> str:
    """`host/owner/name` to ask `gh` about: the project's own `remote` first, because `origin` may
    name an SSH alias instead of the host."""
    try:
        said = projects.load(root / projects.CONFIG).remote
    except projects.ConfigError:
        said = ""
    return said or projects.remote_of(top)


def merged_prs(remote: str) -> List[Tuple[str, str]]:
    """(last commit of the PR, the commit it became) of this person's merged PRs, from GitHub.

    An error stops the caller: guessing from the files may undo what somebody put back. A remote whose
    host has no dot (a path) is not asked."""
    if "." not in remote.split("/")[0]:
        return []
    command = ["gh", "pr", "list", "--repo", remote, "--state", "merged", "--author", "@me", "--limit", "100",
               "--json", "headRefOid,mergeCommit"]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=GH_SECONDS)
        if done.returncode:
            raise ValueError(done.stderr.strip())
        return [(pr["headRefOid"], (pr.get("mergeCommit") or {}).get("oid") or "") for pr in json.loads(done.stdout)]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        raise GitError("GitHub did not say which PRs are merged (%s). If you are logged out, run `gh auth login "
                       "--hostname %s`, then this again" % (error, remote.split("/")[0]))


def _apart(top: Path, commit: str, since: Sequence[str]) -> Optional[Tuple[str, str]]:
    """`since` (see `landed`) when it still says something: its PR is of this branch, is on main, and
    the branch has not taken main in after it."""
    if len(since) != 2 or not all(since):
        return None
    head, became = since
    said = (_try(top, "merge-base", "--is-ancestor", head, "HEAD") is not None
            and _try(top, "merge-base", "--is-ancestor", became, commit) is not None
            and _try(top, "merge-base", "--is-ancestor", became, "HEAD") is None)
    return (head, became) if said else None


def last_landed(top: Path, commit: str, remote: str) -> Tuple[str, ...]:
    """(our newest commit in it, the commit it became) of the branch's newest merged PR, for `landed`;
    () when there is none. A PR may end in a commit we never had: a conflict was solved on its branch."""
    new = [(head, became) for head, became in merged_prs(remote) if became
           and _try(top, "merge-base", "--is-ancestor", became, commit) is not None
           and _try(top, "merge-base", "--is-ancestor", became, "HEAD") is None]
    unknown = [head for head, _ in new if _try(top, "cat-file", "-e", head) is None]
    if unknown:
        git(top, "fetch", "-q", "--no-tags", "origin", *unknown)
    found = [(_try(top, "merge-base", "HEAD", head) or "", became) for head, became in new]
    # what is on main itself is no work of ours: somebody's other PR
    found = [pr for pr in found if pr[0] and _try(top, "merge-base", "--is-ancestor", pr[0], commit) is None]
    return min(found, key=lambda pr: int(git(top, "rev-list", "--count", pr[0] + "..HEAD")), default=())


def landed(top: Path, commit: str, paths: Sequence[str] = (), since: Sequence[str] = ()) -> bool:
    """Whether every file our commits touched (in `paths`) has been on main as HEAD has it.

    `since` is the newest merged PR of the branch (`last_landed`): what came before it is on main for
    certain, so only later commits are compared, with what main got after it. The files alone cannot
    tell a line we put back after our PR from one somebody changed after it.

    True after a squash merge, which leaves our commits out of main but not their content, also
    when main went on changing the same files. A file we put back as it was (or took away again)
    counts as landed only if main did not change it or came to the same state."""
    fork = became = (_try(top, "merge-base", "HEAD", commit) or "").strip()
    known = _apart(top, commit, since)
    if known:
        fork, became = known
    raw = ("--raw", "--no-abbrev", "--no-renames", "-z")
    net = _try(top, "diff", *raw, fork, "HEAD", "--", *paths) if fork else None
    # --ancestry-path: what was on the branch before it last took main in has been settled then
    mine = _try(top, "log", *raw, "--format=", "--no-merges", "--ancestry-path", fork + "..HEAD", "--", *paths)
    theirs = _try(top, "log", *raw, "--format=", "--first-parent", "-m", became + ".." + commit, "--", *paths)
    if net is None or mine is None or theirs is None:
        return False
    ours, there = set(_CHANGE.findall(net)), set(_CHANGE.findall(theirs))
    settled = {name for _, name in ours} | ({name for _, name in _CHANGE.findall(mine)} - {name for _, name in there})
    for blob, name in _CHANGE.findall(mine):  # newest first
        if name not in settled:
            settled.add(name)
            ours.add((blob, name))
    return ours <= there


def _move_up(top: Path, commit: str, remote: str) -> Sequence[str]:
    """Bring the worktree's branch to main when nothing of ours is missing there.

    A PR merged by squash leaves the branch apart from main though the files are the same, and
    every later PR would then conflict in the index; that case takes a merge commit whose files are
    main's: merging line by line would bring back a line somebody has undone on main since.
    When git refuses, the branch stays where it is and the pull goes on.
    Returns the `last_landed` it asked for, () when there was no need to ask."""
    if git(top, "branch", "--show-current").strip() != BRANCH:
        return ()  # somebody's own branch
    touched = bool(git(top, "status", "--porcelain", "-uno").strip())
    if _try(top, "merge-base", "--is-ancestor", "HEAD", commit) is not None:
        if not touched:
            _try(top, "merge", "-q", "--ff-only", commit)  # an untracked file may be in the way
        return ()
    if _try(top, "merge-base", "--is-ancestor", commit, "HEAD") is not None:
        return ()
    since = last_landed(top, commit, remote)
    if touched or not landed(top, commit, since=since):
        return since  # something of ours is still waiting for its PR
    merged = _try(top, "commit-tree", commit + "^{tree}", "-p", "HEAD", "-p", commit, "-m", "Merge main")
    if merged:  # None when git knows no name to commit under
        _try(top, "merge", "-q", "--ff-only", merged)
    return since


def _load(path: Path) -> dict:
    try:
        return dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def load_synced(local_dir: Path) -> Dict[str, str]:
    return _load(Path(local_dir) / SYNCED_FILE)


def load_landed(local_dir: Path) -> Dict[str, List[str]]:
    """key -> the `last_landed` of the last pull, for who may not ask GitHub (`publish.py` runs on every prompt)."""
    return _load(Path(local_dir) / LANDED_FILE)


def pull(key: str, projects_dir: Path, state: State, dry_run: bool, local_dir: Path) -> List[WriteResult]:
    """See the module docstring. Fetches first; a failed fetch (or, when the branch and main went apart,
    a failed question to GitHub) raises and nothing is written."""
    project, local_dir = Path(projects_dir) / key, Path(local_dir)
    if not (project / sync.INDEX_FILE).exists():
        raise ValueError("unknown project key %r (no %s)" % (key, project / sync.INDEX_FILE))
    root = sync._deploy_root(project)
    if root is None:
        raise ValueError("%s has no deploy_root: run connect.py --apply" % key)
    head = sync._read_page(project / sync.INDEX_FILE)[0]
    root = Path(os.path.realpath(str(deploy.check_deploy_root(root, bool(head.get("single_app"))))))
    top = Path(git(root, "rev-parse", "--show-toplevel").strip())
    prefix = git(root, "rev-parse", "--show-prefix").strip()
    fetch(top)
    ref = default_ref(top, root)
    commit = git(top, "rev-parse", ref).strip()
    synced = load_synced(local_dir)
    last = synced.get(key)
    if last and _try(top, "merge-base", "--is-ancestor", last, commit) is None:
        last = None  # another repository's commit, or main was rewritten
    base = last or git(top, "merge-base", "HEAD", commit).strip()
    base_tree = _tree(top, base, prefix)
    if not dry_run:
        since = list(_move_up(top, commit, _github(top, root)))
        known = load_landed(local_dir)
        if since != known.get(key, []):
            candidates._write(local_dir / LANDED_FILE, json.dumps(dict(known, **{key: since}), indent=1, sort_keys=True) + "\n")
    # The records hold the path as the index spells it; the files are the same.
    run = _Pull(key, project, sync._deploy_root(project), top, prefix, commit, state, dry_run, local_dir)
    for page in _pages(base_tree, _tree(top, commit, prefix), _worktree(top, root, prefix)):
        try:
            run.page(page)
        except UnicodeDecodeError:  # somebody's file that is not UTF-8: the other pages still come
            run.say("skipped", page.slug)
    if dry_run:
        return run.results
    if any(r.status in ("taken", "retired") for r in run.results):
        index = docs.doc_index_path(run.root)
        if index.exists():
            sync.record_current(state, index)
        written = sync._doc_index_result(run.root, project, state, False)
        if written is not None and written.status != "unchanged":
            run.results.append(written)
    unresolved = [r for r in run.results if r.status == "blocked" or (
        r.status == "conflict" and _bundle(local_dir, key, r.path) is None)]
    if not unresolved:
        candidates._write(local_dir / SYNCED_FILE,
                          json.dumps(dict(synced, **{key: commit}), indent=1, sort_keys=True) + "\n")
    return run.results
