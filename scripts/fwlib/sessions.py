"""Discover session transcripts and link continued sessions to a root session."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Set, Tuple

SUPERSEDED_MARK = ".superseded-"


def find_session_files(projects_dir: Path) -> List[Path]:
    """Top-level `<project>/<session>.jsonl` files, skipping superseded projects.

    Subagent transcripts (`<project>/<session>/subagents/*.jsonl`) are one level
    deeper and therefore never matched.
    """
    return sorted(p for p in Path(projects_dir).glob("*/*.jsonl")
                  if p.is_file() and SUPERSEDED_MARK not in p.parent.name)


def read_records(path: Path, start_line: int = 0) -> Iterator[Tuple[int, dict]]:
    """Yield (1-based line number, record), skipping the first `start_line` lines.

    Blank lines are skipped. Reading stops at the first line that fails to parse
    (typically a line still being written), so a caller's cursor stays before it.
    """
    with open(path, encoding="utf-8", errors="replace") as f:
        for line_no, line in enumerate(f, start=1):
            if line_no <= start_line or not line.strip():
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                return
            yield line_no, rec


@dataclass
class FileMeta:
    path: Path
    session_id: str
    first_ts: Optional[str]
    continued_in: List[str] = field(default_factory=list)
    first_user_parent: Optional[str] = None
    uuids: Set[str] = field(default_factory=set)


def scan_meta(path: Path) -> FileMeta:
    path = Path(path)
    meta = FileMeta(path=path, session_id=path.stem, first_ts=None)
    seen_user = False
    for _, rec in read_records(path):
        if not isinstance(rec, dict):
            continue
        if meta.first_ts is None and rec.get("timestamp"):
            meta.first_ts = rec["timestamp"]
        if rec.get("type") == "continued-in" and rec.get("continuedInSessionId"):
            meta.continued_in.append(rec["continuedInSessionId"])
        if rec.get("uuid"):
            meta.uuids.add(rec["uuid"])
        if rec.get("type") == "user" and not seen_user:
            seen_user = True
            meta.first_user_parent = rec.get("parentUuid")
    return meta


def link_roots(metas: List[FileMeta]) -> Dict[str, str]:
    """Map every sessionId to the root sessionId of its connected component.

    Edges: `continued_in`; a non-local `first_user_parent` found in another
    file's uuids; and any record uuid shared by several files (continued/forked
    files duplicate earlier records verbatim). Root = smallest `first_ts`; on a
    tie (the duplicated head keeps its timestamp, so ties are normal) prefer a
    session that is not a continued_in/parent target, then the file with fewer
    uuids (the original is a prefix of its continuation), then the smaller id.
    """
    ids = {m.session_id for m in metas}
    parent = {sid: sid for sid in ids}

    def find(sid: str) -> str:
        while parent[sid] != sid:
            parent[sid] = parent[parent[sid]]
            sid = parent[sid]
        return sid

    owners: Dict[str, Set[str]] = {}
    for m in metas:
        for u in m.uuids:
            owners.setdefault(u, set()).add(m.session_id)

    successors: Set[str] = set()
    for m in metas:
        linked = [(m.session_id, t) for t in m.continued_in if t in ids and t != m.session_id]
        if m.first_user_parent and m.first_user_parent not in m.uuids:
            linked += [(o, m.session_id) for o in owners.get(m.first_user_parent, ())
                       if o != m.session_id]
        for older, newer in linked:
            successors.add(newer)
            parent[find(older)] = find(newer)

    for sharing in owners.values():
        first, *rest = sharing
        for other in rest:
            parent[find(other)] = find(first)

    by_id = {m.session_id: m for m in metas}

    def rank(sid: str):
        ts = by_id[sid].first_ts
        return (ts is None, ts or "", sid in successors, len(by_id[sid].uuids), sid)

    best: Dict[str, str] = {}
    for sid in ids:
        comp = find(sid)
        if comp not in best or rank(sid) < rank(best[comp]):
            best[comp] = sid
    return {sid: best[find(sid)] for sid in ids}
