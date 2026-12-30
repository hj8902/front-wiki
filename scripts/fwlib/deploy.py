"""Deployment primitives.

What `approve` and `sync` write into a deploy target (an instruction file's marked block,
`.claude/rules/fw-<slug>.md`, `docs/ai-context/`) goes through `guarded_write` or
`guarded_block_write` (`fwlib.incoming`, which follows main, and `fwlib.release`, which writes the
copy, have their own checks). The two refuse to overwrite a target someone edited after our last
write; `would_block`/`would_block_block` state that rule without writing, so callers can
check every target before the first write. This module never decides *what* to deploy;
callers pass the content. `fwlib.docs` owns the `docs/ai-context/` layout and retraction.
Callers must surface every WriteResult they get back: a `blocked` result means a target
was left untouched.

`deploy_hashes` keys are `os.path.realpath` of the target, so every spelling
of a path (relative, through a symlinked dir or file) shares one guard.
Writes go to a symlink's target, never replacing the link. Line endings pass
through unchanged (files are read and written with `newline=""`).

Block-line convention: every line sync writes into the marked block ends with
` <!-- fw:<slug> -->`, so lines can be removed per slug.

Instruction files (`AGENTS.md`, `CLAUDE.md`) are shared with people and other tools, so
their guard is block-scoped (`guarded_block_write`): only the lines inside the marked block
are compared with the last block we wrote (`deploy_hashes[realpath + "#block"]`); edits
outside the block never block a write. Rules and doc files keep the whole-file guard.
"""
from __future__ import annotations

import difflib
import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from fwlib import frontmatter
from fwlib.state import State

START_MARKER = "<!-- fw-block:start -->"
END_MARKER = "<!-- fw-block:end -->"
_MARKER = r"<!-- (?:fw-block|[a-z]+-wiki):%s -->"  # the second is what blocks written before are marked with
_START_RE, _END_RE = re.compile(_MARKER % "start"), re.compile(_MARKER % "end")
RULES_BODY_LIMIT = 15
RULES_PREFIX = "fw-"
STATUSES = ("created", "updated", "unchanged", "blocked", "deleted", "moved", "missing")
_GENERATED_RE = re.compile(r"^<!-- generated from \S+ -->$")
BLOCK_KEY_SUFFIX = "#block"


class LimitError(Exception):
    """A block or rules file would exceed (or already exceeds) its line limit."""


@dataclass
class WriteResult:
    status: str  # one of STATUSES
    diff: str
    path: str = ""  # target path, for reporting lists of results


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_text(path: Path) -> Optional[str]:
    path = Path(path)
    if not path.exists():
        return None
    with open(str(path), "r", encoding="utf-8", newline="") as f:
        return f.read()


def _key(path: Path) -> str:
    return os.path.realpath(str(path))


def _split_lines(text: str) -> List[str]:
    """Split keeping each line's terminator (`\n` or `\r\n`)."""
    return re.findall(r"[^\n]*\n|[^\n]+$", text)


def _strip_eol(line: str) -> str:
    return line[:-2] if line.endswith("\r\n") else line.rstrip("\n")


def check_deploy_root(root, single_app: bool = False) -> Path:
    """Return `root` (`~` expanded) if it is a safe deploy root, else raise ValueError.

    A deploy root must be absolute, must exist, and must not be a git repo root (no `.git`
    file or dir in it): the repo root's `.claude/` and instruction files are never touched.
    `single_app` (a key whose app is the whole repo) allows the repo root; such a key only
    ever gets `docs/ai-context/` files (`approve` refuses rules files and blocks for it).
    """
    path = Path(os.path.expanduser(str(root)))
    if not path.is_absolute():
        raise ValueError("deploy_root must be an absolute path: %s" % root)
    if not path.is_dir():
        raise ValueError("deploy_root does not exist: %s" % path)
    git = path / ".git"
    if not single_app and (git.exists() or git.is_symlink()):
        raise ValueError("deploy_root is a git repo root (has .git), refusing: %s" % path)
    return path


# ---------------------------------------------------------------- instruction file

def resolve_instruction_file(root: Path) -> Path:
    """Return the file holding the repo's agent instructions.

    CLAUDE.md wins if it exists, else AGENTS.md, existing or not; either is
    followed to its real target when it is a symlink. A CLAUDE.md that does not
    exist is never returned, so it is never created.
    """
    root = Path(root)
    claude = root / "CLAUDE.md"
    chosen = claude if claude.exists() else root / "AGENTS.md"
    return Path(os.path.realpath(str(chosen))) if chosen.is_symlink() else chosen


def has_block(text: str) -> bool:
    """True if `text` holds a (well-formed) marked block; malformed raises ValueError."""
    return _find_block(text) is not None


def _find_block(text: str) -> Optional[Tuple[int, int]]:
    """Return (start, end) line indexes of the markers, or None if no block."""
    lines = [_strip_eol(line) for line in _split_lines(text)]
    starts = [i for i, line in enumerate(lines) if _START_RE.fullmatch(line)]
    ends = [i for i, line in enumerate(lines) if _END_RE.fullmatch(line)]
    if not starts and not ends:
        return None
    if len(starts) != 1 or len(ends) != 1 or ends[0] < starts[0]:
        raise ValueError("malformed fw block: %d start, %d end markers" % (len(starts), len(ends)))
    return starts[0], ends[0]


def block_lines(path: Path) -> List[str]:
    """Lines currently inside the marked block of `path` ([] if none)."""
    text = read_text(path) or ""
    span = _find_block(text)
    if span is None:
        return []
    inner = [_strip_eol(line) for line in _split_lines(text)[span[0] + 1:span[1]]]
    # The block is written with a blank line after the start marker and before the end
    # marker (the layout prettier keeps). Those padding lines are not block content.
    while inner and inner[0].strip() == "":
        inner.pop(0)
    while inner and inner[-1].strip() == "":
        inner.pop()
    return inner


def update_block(path: Path, lines: List[str], limit: int) -> str:
    """Return the content of `path` with the marked block set to `lines` (does not write)."""
    for line in lines:
        if "\n" in line or "\r" in line or _START_RE.search(line) or _END_RE.search(line):
            raise ValueError("block line must be one line without markers: %r" % line)
    if len(lines) > limit:
        raise LimitError("new block has %d lines, limit is %d" % (len(lines), limit))
    text = read_text(path) or ""
    span = _find_block(text)
    all_lines = _split_lines(text)
    eol = "\r\n" if all_lines and all_lines[0].endswith("\r\n") else "\n"
    # Prettier-stable layout: a blank line before the start marker, after it, before the end
    # marker and after it. Written any other way, a formatter in the target repo's commit
    # hook re-indents or pads the block and the block guard then reports an edit.
    body = [START_MARKER + eol, eol] + [line + eol for line in lines]
    body += ([eol] if lines else []) + [END_MARKER + eol]
    if span is None:
        prefix = text if text == "" or text.endswith("\n") else text + eol
        prefix_lines = _split_lines(prefix)
        gap = eol if prefix_lines and prefix_lines[-1].strip() != "" else ""
        return prefix + gap + "".join(body)
    start, end = span
    existing = len(block_lines(path))
    if existing > limit:
        raise LimitError("existing block over limit: %d lines, limit is %d" % (existing, limit))
    before, after = all_lines[:start], all_lines[end + 1:]
    if before and before[-1].strip() != "":
        before = before + [eol]
    if after and after[0].strip() != "":
        after = [eol] + after
    return "".join(before + body + after)


# ---------------------------------------------------------------- guarded write

def _default_mode() -> int:
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def _atomic_write(path: Path, content: str) -> None:
    """Replace `path` (its real target if it is a symlink) via temp file + os.replace."""
    path = Path(path)
    if path.is_symlink():
        path = Path(os.path.realpath(str(path)))
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = (path.stat().st_mode & 0o777) if path.exists() else _default_mode()
    fd, tmp = tempfile.mkstemp(prefix=".fw-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(content)
        os.chmod(tmp, mode)
        os.replace(tmp, str(path))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def would_block(path: Path, content: str, state: State) -> bool:
    """True if `guarded_write(path, content, ...)` would report `blocked` (the one rule).

    Blocked: the file exists, differs from `content`, and its hash differs from the hash we
    recorded at our last write. No recorded hash, or no file, never blocks.
    """
    current = read_text(path)
    if current is None or current == content:
        return False
    recorded = state.deploy_hashes.get(_key(path))
    return recorded is not None and _sha256(current) != recorded


def guarded_write(path: Path, content: str, state: State, dry_run: bool) -> WriteResult:
    """Write `content` to `path` unless it was edited since our last deploy.

    A file that exists but has no recorded hash is overwritten (`updated`);
    callers show the diff first when that matters.
    """
    path = Path(path)
    key = _key(path)
    current = read_text(path)
    if current is None:
        status = "created"
    elif current == content:
        return WriteResult("unchanged", "", key)
    elif would_block(path, content, state):
        status = "blocked"
    else:
        status = "updated"
    diff = "".join(difflib.unified_diff(
        _split_lines(current or ""),
        _split_lines(content),
        fromfile=str(path),
        tofile=str(path) + " (new)",
    ))
    if status != "blocked" and not dry_run:
        _atomic_write(path, content)
        state.deploy_hashes[key] = _sha256(content)
    return WriteResult(status, diff, key)


def block_hash(lines: List[str]) -> str:
    """Hash of a block's lines (markers and line endings excluded)."""
    return _sha256("\n".join(lines))


def block_key(path: Path) -> str:
    return _key(path) + BLOCK_KEY_SUFFIX


def would_block_block(path: Path, lines: List[str], state: State) -> bool:
    """True if `guarded_block_write(path, lines, ...)` would report `blocked` (the one rule).

    Blocked: the file exists and its block's current lines differ from the last block we
    wrote (`deploy_hashes[realpath + "#block"]`), even when `lines` equal the current lines
    (someone edited the block; that is surfaced, never adopted). No recorded block hash
    never blocks. `lines` does not change the answer; it is taken for symmetry.
    """
    if read_text(path) is None:
        return False
    recorded = state.deploy_hashes.get(block_key(path))
    return recorded is not None and block_hash(block_lines(path)) != recorded


def guarded_block_write(path: Path, lines: List[str], limit: int, state: State,
                        dry_run: bool) -> WriteResult:
    """Set the marked block of instruction file `path` to `lines`, guarding only the block.

    `blocked` only when the block's current lines differ from the last block we wrote; text
    outside the block may change freely. On `unchanged` the block hash is recorded only when
    none is recorded yet (upgrade from the whole-file guard). Raises LimitError/ValueError
    like `update_block`.
    """
    path = Path(path)
    key = block_key(path)
    current = read_text(path)
    content = update_block(path, lines, limit)
    if current is None:
        status = "created"
    elif would_block_block(path, lines, state):
        status = "blocked"
    elif current == content:
        if not dry_run and key not in state.deploy_hashes:
            state.deploy_hashes[key] = block_hash(lines)
        return WriteResult("unchanged", "", _key(path))
    else:
        status = "updated"
    diff = "".join(difflib.unified_diff(
        _split_lines(current or ""),
        _split_lines(content),
        fromfile=str(path),
        tofile=str(path) + " (new)",
    ))
    if status != "blocked" and not dry_run:
        _atomic_write(path, content)
        state.deploy_hashes[key] = block_hash(lines)
        state.deploy_hashes.pop(_key(path), None)  # instruction files have no whole-file guard
    return WriteResult(status, diff, _key(path))


# ---------------------------------------------------------------- rules files

def _body_line_count(body: str) -> int:
    """Lines of `body` after stripping leading/trailing blank lines; blank lines inside count."""
    stripped = body.strip("\n")
    return 0 if stripped == "" else stripped.count("\n") + 1


def rules_file_content(origin: str, meta: dict, body: str) -> str:
    """Render a generated `.claude/rules/fw-*.md` file.

    Claude Code scopes a rules file only by a top-level `paths:` key, so it is emitted first,
    copied from `meta["scope"]["paths"]`; without paths the file would load unconditionally.
    """
    scope = meta.get("scope")
    paths = list(scope.get("paths") or []) if isinstance(scope, dict) else []
    if not paths:
        raise ValueError("rules file for %s needs scope.paths (it would load unconditionally)"
                         % origin)
    count = _body_line_count(body)
    if count > RULES_BODY_LIMIT:
        raise LimitError("rules body has %d lines, limit is %d" % (count, RULES_BODY_LIMIT))
    rules_meta = dict([("paths", paths)] + [(k, v) for k, v in meta.items() if k != "paths"])
    # The marker goes below the frontmatter: Claude Code only honours `paths:` when the YAML
    # block is the very first line, otherwise the rule loads for every file.
    return frontmatter.dump(rules_meta, generated_marker(origin) + "\n\n" + body)


COMMON_RULES = RULES_PREFIX + "common.md"  # a copy's always-on wiki lines (`fwlib/release.py`), no page of the project


def rules_total_lines(rules_dir: Path) -> int:
    """Sum of body lines over `fw-*.md` files directly in `rules_dir` (0 if missing). The copy's
    COMMON_RULES are not counted: `fwlib/release.py` writes them, not the project's approvals."""
    rules_dir = Path(rules_dir)
    if not rules_dir.is_dir():
        return 0
    return sum(rules_body_lines(path.read_text(encoding="utf-8"))
               for path in sorted(rules_dir.glob(RULES_PREFIX + "*.md")) if path.name != COMMON_RULES)


def generated_marker(origin: str) -> str:
    return "<!-- generated from %s -->" % origin


def strip_generated(body: str) -> str:
    """`body` without a leading generated marker line (and the blank line after it)."""
    first, sep, rest = body.partition("\n")
    if _GENERATED_RE.match(first.rstrip("\r")):
        return rest[1:] if rest.startswith("\n") else rest
    return body


def deployed_page(text: str) -> Tuple[dict, str]:
    """(frontmatter, body) of a deployed rules or doc file, the generated marker removed.

    The marker is the first body line (current layout). Files written before the marker
    moved below the frontmatter still parse: there it was the first line of the file.
    """
    first, _sep, rest = text.partition("\n")
    if _GENERATED_RE.match(first.rstrip("\r")):
        text = rest
    meta, body = frontmatter.parse(text)
    return meta, strip_generated(body)


def rules_body_lines(text: str) -> int:
    """Body lines of one rules file's text (generated header and frontmatter excluded)."""
    return _body_line_count(deployed_page(text)[1])


# ---------------------------------------------------------------- delete

def guarded_delete(path: Path, state: State, dry_run: bool, check: bool = True) -> WriteResult:
    """Delete an existing `path` unless it was edited since our last write (`blocked`).

    `check=False` skips the hash check (the edit itself asked for the retraction).
    """
    key = _key(path)
    recorded = state.deploy_hashes.get(key)
    if check and recorded is not None and _sha256(read_text(path)) != recorded:
        return WriteResult("blocked", "", key)  # hand-edited since our last write
    if not dry_run:
        Path(path).unlink()
        state.deploy_hashes.pop(key, None)
    return WriteResult("deleted", "", key)
