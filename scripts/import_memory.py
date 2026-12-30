"""Import existing Claude memory files and a repository's rule files into `_local/raw/` as candidates.

    python3 -I scripts/import_memory.py [--projects-dir D] [--local-dir D] [--rules DIR=KEY ...] [--mark-seen]

Reads `<projects-dir>/*/memory/*.md` and, for each `--rules DIR=KEY`, `DIR/*.md` (never writes
there; without `--rules`, the `.claude/rules` folders of the connected repositories; the deployed
copies `fw-*.md` are left out; a project's copy reads no rule files by itself), copies them under `_local/memory-import/`, and appends one raw section per memory file,
per `## ` section of `MEMORY.md`, and per rules file.
Prints one line: `memory_files=N memory_sections=N rules_files=N`.

Which project a memory folder belongs to is read from the projects this checkout deploys to: a
folder whose name ends with one of a project's `memory_dirs` (`.claude/fw-project.json`, see
`fwlib/projects.py`) gets that project's key, the rest `_misc`. A project's copy reads only the
memory folders of its own checkout. No project is named here.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Collection, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from extract import keys_for  # noqa: E402
from fwlib import copied, deploy, frontmatter, projects, rawout, repo  # noqa: E402
from fwlib.rawout import RawCandidate  # noqa: E402
from fwlib.state import State  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = "state.json"
RAW_DIR = "raw"
COPY_DIR = "memory-import"
INDEX_FILE = "MEMORY.md"
MISC_KEY = "_misc"

# A worktree dirname (`<repo>--claude-worktrees-<name>`) is matched by its repo part.
WORKTREE_DIR_MARK = "--claude-worktrees-"
_LINK_LINE_RE = re.compile(r"^- \[.*\]\(.*\)")


@dataclass
class Summary:
    memory_files: int
    memory_sections: int
    rules_files: int

    def line(self) -> str:
        return "memory_files=%d memory_sections=%d rules_files=%d" % (
            self.memory_files, self.memory_sections, self.rules_files)


def memory_keys(known_dir) -> Tuple[Dict[str, str], Dict[str, str]]:
    """(memory folder suffix -> key, key -> `owner/name` of its repository) of the listed projects."""
    suffixes: Dict[str, str] = {}
    repos: Dict[str, str] = {}
    for project in projects.known(known_dir):
        repos[project.key] = project.remote.split("/", 1)[-1] if "/" in project.remote else ""
        for suffix in project.memory_dirs:
            suffixes.setdefault(suffix, project.key)
    for index in sorted(Path(known_dir).glob("*/index.md")) if known_dir else []:
        suffixes.setdefault("-" + index.parent.name, index.parent.name)  # a repository with no project file
    return suffixes, repos


def rule_folders(known_dir) -> List[Tuple[Path, str]]:
    """(folder of a connected repository's own rule files, key), in the checkout people work in."""
    found: Dict[Path, str] = {}
    for project in projects.known(known_dir):
        root = repo.resolve(str(project.folder), Path("/"), known_dir)
        if root.repo_root is not None:
            top = repo.resolve(str(root.repo_root), Path("/"), known_dir).key
            whole = top + "-root"
            found[root.repo_root / ".claude" / "rules"] = whole if (Path(known_dir) / whole).is_dir() else top
            app = projects.prefix_of(project.folder)
            if app:
                found[root.repo_root / app / ".claude" / "rules"] = project.key
    return sorted(found.items())


def key_for(dirname: str, mapping: Optional[Dict[str, str]] = None) -> str:
    """The key of the longest suffix in `mapping` the dirname ends with, `_misc` when none does."""
    dirname = dirname.split(WORKTREE_DIR_MARK, 1)[0]
    for suffix in sorted(mapping or {}, key=len, reverse=True):
        if dirname.endswith(suffix):
            return mapping[suffix]
    return MISC_KEY


def synthetic_uuid(origin: str) -> str:
    """Hash prefix first so `rawout`'s `uuid[:8]` section ids stay unique."""
    return "%s:%s" % (hashlib.sha1(origin.encode("utf-8")).hexdigest()[:8], origin)


def _parse(text: str) -> Tuple[dict, str]:
    try:
        return frontmatter.parse(text)
    except ValueError:
        return {}, text


def _str(value) -> str:
    return "" if value is None else str(value)


def _meta_field(meta: dict, name: str) -> str:
    """`metadata.<name>`, falling back to a top-level `<name>` (older flat memory files)."""
    info = meta.get("metadata") if isinstance(meta.get("metadata"), dict) else {}
    return _str(info.get(name) if info.get(name) is not None else meta.get(name))


def _cand(origin: str, key: str, path: Path, text: str, meta: dict,
          kinds: List[str], source: str, repo: str = "") -> RawCandidate:
    session = _meta_field(meta, "originSessionId")
    return RawCandidate(
        uuid=synthetic_uuid(origin), root_session=session, session_id=session,
        timestamp=_meta_field(meta, "modified"), repo=repo, branch="",
        key=key, cwd="", file=str(path), line=0, turn=0, text=text.strip(),
        prev_assistant=_str(meta.get("description")), kinds=kinds, arrow=False,
        weight=[], source=source)


def index_sections(body: str) -> List[Tuple[int, str]]:
    """`(n, heading + body)` per `## ` section (1-based), link lines dropped, empty ones skipped."""
    out: List[Tuple[int, str]] = []
    current: Optional[List[str]] = None
    n = 0

    def flush() -> None:
        if current is None:
            return
        rest = "\n".join(current[1:]).strip()
        if rest:
            out.append((n, current[0] + "\n" + rest))

    for line in body.split("\n"):
        if line.startswith("## "):
            flush()
            n += 1
            current = [line.rstrip()]
        elif current is not None and not _LINK_LINE_RE.match(line):
            current.append(line)
    flush()
    return out


def _memory_cands(path: Path, dirname: str, key: str, mtime: int, repo: str = "") -> List[RawCandidate]:
    meta, body = _parse(path.read_text(encoding="utf-8"))
    if path.name == INDEX_FILE:
        return [_cand("mem:%s/%s#%d@%d" % (dirname, INDEX_FILE, n, mtime), key, path, text,
                      {}, ["index"], "memory", repo)
                for n, text in index_sections(body)]
    if not body.strip():
        return []
    kind = _meta_field(meta, "type")
    kinds = [kind] if kind else []
    return [_cand("mem:%s/%s@%d" % (dirname, path.name, mtime), key, path, body, meta,
                  kinds, "memory", repo)]


def _rules_cands(path: Path, mtime: int, key: str, repo: str = "") -> List[RawCandidate]:
    meta, body = _parse(path.read_text(encoding="utf-8"))
    if not body.strip():
        return []
    return [_cand("rules:%s/%s@%d" % (key, path.name, mtime), key, path, body,
                  meta, ["rules"], "rules", repo)]


def _changed(path: Path, state: State) -> Optional[float]:
    """The file's mtime if it differs from the last one seen, else None."""
    mtime = path.stat().st_mtime
    return None if state.memory_mtimes.get(str(path)) == mtime else mtime


def _import(paths: List[Path], copy_dir: Path, state: State, build) -> Tuple[int, List[RawCandidate]]:
    files = 0
    cands: List[RawCandidate] = []
    for path in paths:
        mtime = _changed(path, state)
        if mtime is None:
            continue
        files += 1
        copy_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(path), str(copy_dir / path.name))
        for c in build(path, int(mtime)):
            if c.uuid not in state.seen_uuids:
                state.seen_uuids.add(c.uuid)
                cands.append(c)
        state.memory_mtimes[str(path)] = mtime
    return files, cands


def run(projects_dir: Path, local_dir: Path, key_for_dir: Optional[Dict[str, str]] = None,
        known_dir: Optional[Path] = None, rules: Sequence[Tuple[Path, str]] = (),
        keys: Optional[Sequence[str]] = None, skip: Collection[str] = ()) -> Summary:
    """`key_for_dir` (memory folder suffix -> key) is read from the projects listed under
    `known_dir` when it is not given. `rules` is (folder of rule files, key) pairs.
    `keys`: keep only the memory of these projects (None = everything; empty = keep
    nothing and count every file as seen).
    `skip`: memory files that are never read."""
    projects_dir, local_dir = Path(projects_dir), Path(local_dir)
    state_path = local_dir / STATE_FILE
    raw_dir = local_dir / RAW_DIR
    state = State.load(state_path)
    listed, repos = memory_keys(known_dir)
    if key_for_dir is None:
        key_for_dir = listed
    memory_files = memory_sections = 0
    for mem_dir in sorted(projects_dir.glob("*/memory")):
        dirname = mem_dir.parent.name
        key = key_for(dirname, key_for_dir)
        if keys and key not in keys:
            continue  # not even copied
        files, cands = _import(
            sorted(p for p in mem_dir.glob("*.md") if p.is_file() and str(p) not in skip),
            local_dir / COPY_DIR / dirname, state,
            lambda p, m, d=dirname, k=key: _memory_cands(p, d, k, m, repos.get(k, "")))
        if keys is not None and key not in keys:
            cands = []
        memory_files += files
        memory_sections += sum(rawout.append(raw_dir, cands, file_name="import-%s.md" % dirname).values())
    rules_files = 0
    for rules_dir, key in rules:
        rules_dir = Path(rules_dir).expanduser()
        paths = sorted(p for p in rules_dir.glob("*.md") if p.is_file()
                       and not p.name.startswith(deploy.RULES_PREFIX)) if rules_dir.is_dir() else []
        files, cands = _import(paths, local_dir / COPY_DIR / ("%s-rules" % key), state,
                               lambda p, m, k=key: _rules_cands(p, m, k, repos.get(k, "")))
        if keys is not None and key not in keys:
            cands = []
        rules_files += files
        rawout.append(raw_dir, cands, file_name="import-rules-%s.md" % key)
    state.save(state_path)
    return Summary(memory_files=memory_files, memory_sections=memory_sections,
                   rules_files=rules_files)


def _rules_arg(text: str) -> Tuple[Path, str]:
    folder, mark, key = text.rpartition("=")
    if not mark or not folder or not key:
        raise argparse.ArgumentTypeError("expected DIR=KEY, got %r" % text)
    return Path(folder), key


def main(argv=None) -> int:
    home = Path.home()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--projects-dir", type=Path, default=home / ".claude" / "projects")
    parser.add_argument("--local-dir", type=Path, default=copied.state_dir(REPO_DIR))
    parser.add_argument("--rules", type=_rules_arg, action="append", default=[], metavar="DIR=KEY",
                        help="a folder of rule files to import under KEY (repeatable; default: the "
                             "`.claude/rules` folders of the connected repositories)")
    parser.add_argument("--mark-seen", action="store_true",
                        help="keep nothing; count every memory file as seen")
    args = parser.parse_args(argv)
    known, app, skip = copied.projects_dir(REPO_DIR), copied.app_of(REPO_DIR), frozenset()
    mapping = None
    if app is not None:
        project = projects.load(app / projects.CONFIG)
        # Only the folders of this checkout: the `memory_dirs` of the project file fit the wiki owner's machine.
        mapping, checkout = {}, copied.checkout_of(REPO_DIR)
        for folder in (checkout, checkout / (projects.prefix_of(app) or "")) if checkout else ():
            mapping[re.sub(r"[^A-Za-z0-9]", "-", str(folder))] = project.key
        skip = copied.memory_before(REPO_DIR)
    # In a copy the repository's rule files are left alone: a checkout writes them all anew.
    rules = args.rules or ([] if app is not None else rule_folders(known))
    summary = run(args.projects_dir.expanduser(), args.local_dir.expanduser(), key_for_dir=mapping,
                  known_dir=known, rules=rules, keys=keys_for(args.local_dir.expanduser(), args.mark_seen),
                  skip=skip)
    print(summary.line())
    return 0


if __name__ == "__main__":
    copied.hand_over(__file__)
    sys.exit(main())
