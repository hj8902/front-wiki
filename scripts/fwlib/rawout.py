"""Raw candidate files: one markdown file per root session (and key) under `_local/raw/`."""
from __future__ import annotations

import datetime
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from fwlib import frontmatter, leaks

FIELD_ORDER = ("uuid", "session", "time", "file", "turn", "repo", "branch",
               "kinds", "arrow", "weight", "source")
FIELD_SEP = " | "
PREV_HEADING = "### 직전 AI"
TEXT_HEADING = "### 발화"
_HEADER_RE = re.compile(r"^## (\S{8})$")
_DIGESTED_RE = re.compile(r"^digested: (true|false)$")


@dataclass
class RawCandidate:
    uuid: str
    root_session: str
    session_id: str
    timestamp: str
    repo: str
    branch: str
    key: str
    cwd: str
    file: str
    line: int
    turn: int              # 1-based ordinal of the user record within its file
    text: str
    prev_assistant: str
    kinds: List[str] = field(default_factory=list)
    arrow: bool = False
    weight: List[str] = field(default_factory=list)
    source: str = "raw"    # "raw" | "memory" | "rules" | "slack"
    extra: Dict[str, str] = field(default_factory=dict)  # fields rendered after FIELD_ORDER


@dataclass
class Section:
    path: Path
    uuid8: str
    digested: bool
    fields: Dict[str, str]
    prev: str
    text: str
    root_session: str


def _escape_line(line: str) -> str:
    """Prefix one `\\` to a body line that could be read as structure (or starts with `\\`)."""
    if (line.startswith("\\") or line.startswith("digested:") or _HEADER_RE.match(line)
            or line in (PREV_HEADING, TEXT_HEADING)):
        return "\\" + line
    return line


def _escape_body(text: str) -> str:
    return "\n".join(_escape_line(line) for line in text.rstrip("\n").split("\n"))


def _unescape_line(line: str) -> str:
    return line[1:] if line.startswith("\\") else line


def _one_line(value) -> str:
    return " ".join(str(value).split())


def _render(c: RawCandidate) -> str:
    values = {
        "uuid": c.uuid, "session": c.session_id, "time": c.timestamp,
        "file": "%s:%d" % (c.file, c.line), "turn": c.turn, "repo": c.repo,
        "branch": c.branch, "kinds": ",".join(sorted(c.kinds)),
        "arrow": "true" if c.arrow else "false", "weight": ",".join(c.weight),
        "source": c.source,
    }
    pairs = [(k, values[k]) for k in FIELD_ORDER] + list(c.extra.items())
    field_line = FIELD_SEP.join("%s: %s" % (k, _one_line(v)) for k, v in pairs)
    return "\n".join([
        "## " + c.uuid[:8], "digested: false", field_line,
        PREV_HEADING, _escape_body(leaks.mask(c.prev_assistant)),
        TEXT_HEADING, _escape_body(leaks.mask(c.text)), "", "",
    ])


def _is_header(lines: List[str], i: int) -> bool:
    """`## <uuid8>` followed by `digested:` and the `uuid: ` field line."""
    return (bool(_HEADER_RE.match(lines[i])) and i + 2 < len(lines)
            and bool(_DIGESTED_RE.match(lines[i + 1])) and lines[i + 2].startswith("uuid: "))


def _parse_fields(line: str) -> Dict[str, str]:
    out = {}
    for part in line.split(FIELD_SEP):
        key, _, value = part.partition(":")
        out[key.strip()] = value.strip()
    return out


def _file_name(date: str, key: str, root: str) -> str:
    return "%s-%s-%s.md" % (date, key, root[:8])


def _existing_file(raw_dir: Path, key: str, root: str) -> Optional[Path]:
    matches = sorted(raw_dir.glob("*-%s-%s.md" % (key, root[:8])))
    for path in matches:
        name = path.name
        # `<YYYY-MM-DD>-<key>-<root8>.md`: guard against a key that is a suffix of another.
        if name[11:] == "%s-%s.md" % (key, root[:8]):
            return path
    return None


def _uuid8s(text: str) -> set:
    lines = text.split("\n")
    return {lines[i][3:] for i in range(len(lines)) if _is_header(lines, i)}


def _write_atomic(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(prefix=".raw-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def append(raw_dir: Path, cands: List[RawCandidate],
           root_dates: Optional[Dict[str, str]] = None,
           file_name: Optional[str] = None) -> Dict[Path, int]:
    """Append candidates to `<date>-<key>-<root8>.md`; returns sections written per file.

    The date is the root session's first timestamp date (`root_dates[root]`,
    falling back to the candidate's own date). A candidate whose uuid8 already
    has a section in the file is skipped, so a rerun after a crash is harmless.

    With `file_name`, every candidate goes to `raw_dir/file_name` instead; such a
    file may mix root sessions, so a new one gets `root_session: ""` and the
    first candidate's key.
    """
    raw_dir = Path(raw_dir)
    root_dates = root_dates or {}
    groups: Dict[tuple, List[RawCandidate]] = {}
    for c in cands:
        group_key = ("", cands[0].key) if file_name else (c.root_session, c.key)
        groups.setdefault(group_key, []).append(c)
    counts: Dict[Path, int] = {}
    for (root, key), group in groups.items():
        raw_dir.mkdir(parents=True, exist_ok=True)
        if file_name:
            path = raw_dir / file_name if (raw_dir / file_name).exists() else None
        else:
            path = _existing_file(raw_dir, key, root)
        if path is None:
            date = root_dates.get(root) or group[0].timestamp[:10]
            path = raw_dir / (file_name or _file_name(date, key, root))
            meta = {"key": key, "root_session": root,
                    "created": datetime.date.today().isoformat()}
            text = frontmatter.dump(meta, "\n")
        else:
            text = path.read_text(encoding="utf-8")
        present = _uuid8s(text)
        added = []
        for c in group:
            if c.uuid[:8] in present:
                continue
            present.add(c.uuid[:8])
            added.append(_render(c))
        if not added:
            continue
        _write_atomic(path, text + "".join(added))
        counts[path] = len(added)
    return counts


def _sections_of(path: Path) -> Iterator[Section]:
    meta, body = frontmatter.parse(path.read_text(encoding="utf-8"))
    root = str(meta.get("root_session") or "")
    lines = body.split("\n")
    starts = [i for i in range(len(lines)) if _is_header(lines, i)]
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        chunk = lines[start + 3:end]
        prev: List[str] = []
        text: List[str] = []
        target = None
        for line in chunk:
            if target is None and line == PREV_HEADING:
                target = prev
            elif target is prev and line == TEXT_HEADING:
                target = text
            elif target is not None:
                target.append(_unescape_line(line))
        yield Section(path=path, uuid8=lines[start][3:],
                      digested=lines[start + 1] == "digested: true",
                      fields=_parse_fields(lines[start + 2]),
                      prev="\n".join(prev).rstrip("\n"), text="\n".join(text).rstrip("\n"),
                      root_session=root)


def iter_sections(raw_dir: Path) -> Iterator[Section]:
    raw_dir = Path(raw_dir)
    if not raw_dir.is_dir():
        return
    for path in sorted(raw_dir.glob("*.md")):
        yield from _sections_of(path)


def mark_digested(path: Path, uuid8: str) -> None:
    """Flip `digested: false` to `true` for the section `## <uuid8>`; nothing else changes."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    for i in range(len(lines)):
        if lines[i] == "## " + uuid8 and _is_header(lines, i):
            if lines[i + 1] == "digested: true":
                return
            lines[i + 1] = "digested: true"
            _write_atomic(path, "\n".join(lines))
            return
    raise KeyError("no section %s in %s" % (uuid8, path))
