"""The queue that carries a finished piece of work to its tally and then to the wiki digest
(`scripts/pipeline.py` is the CLI, `hook_prompt.py` shows what is waiting).

Why a queue and not a rule: "tally after `done`, digest after the tally" lived in memory notes
and was skipped for four weeks (2026-12-01 to 12-28). Each step now leaves a mark only a script
can write, the next step is refused until the mark is there, and every prompt of the session
that owns the tally shows what is still waiting.

Stages of an entry in `<local_dir>/pipeline.json`:

    done      added by the work session's `done` step (`add`)
    tallied   the gap record exists and has its action table (`tallied`)
    digested  extraction ran after the tally and no raw section is left unjudged (`digested`)

On a machine that is not the wiki owner's (`candidates.is_owner`) there is no tally: an entry goes
from done to digested, and only project knowledge comes out of it.

A digested entry is kept as history and no longer shown.
"""
from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Callable, Dict, List, Optional

from fwlib import candidates, rawout

QUEUE_FILE = "pipeline.json"
GAP_DIR = Path("profile") / "gap"
ACTION_HEADING = re.compile(r"^## 조치", re.M)  # gap-rubric 4.8: every record ends in this table
ID_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _now() -> str:
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def load(local_dir: Path) -> List[dict]:
    path = Path(local_dir) / QUEUE_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _save(local_dir: Path, entries: List[dict]) -> None:
    path = Path(local_dir) / QUEUE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def stage(entry: dict) -> str:
    if entry.get("digested"):
        return "digested"
    return "tallied" if entry.get("tallied") else "done"


def _find(entries: List[dict], eid: str) -> dict:
    for entry in entries:
        if entry["id"] == eid:
            return entry
    raise ValueError("no such entry: %s (see `pipeline.py status`)" % eid)


def add(local_dir: Path, eid: str, title: str, key: Optional[str] = None,
        pr: Optional[str] = None, on_main: Optional[bool] = None,
        transcript: Optional[str] = None, now: Optional[str] = None) -> dict:
    """Queue a finished piece of work for its tally. Adding the same id again only fills in
    what was missing; it never moves an entry back a stage."""
    if not ID_OK.match(eid or ""):
        raise ValueError("id must be letters, digits, '.', '_' or '-': %r" % eid)
    if not (title or "").strip():
        raise ValueError("title must not be empty")
    entries = load(local_dir)
    entry = next((e for e in entries if e["id"] == eid), None)
    if entry is None:
        entry = {"id": eid, "title": title.strip(), "key": key, "pr": pr, "on_main": on_main,
                 "transcript": transcript, "session": None, "added": now or _now(),
                 "tallied": None, "digested": None}
        entries.append(entry)
    else:
        for name, value in (("key", key), ("pr", pr), ("on_main", on_main),
                            ("transcript", transcript)):
            if value is not None and entry.get(name) is None:
                entry[name] = value
    _save(local_dir, entries)
    return entry


def attach(local_dir: Path, session: str, transcript: str, eid: str) -> Optional[dict]:
    """Stamp the entry `eid`, when it has no transcript yet, with the session that just added it.
    Called by the Bash hook right after `pipeline.py add`: the session cannot name itself."""
    entries = load(local_dir)
    for entry in entries:
        if entry["id"] == eid and stage(entry) == "done" and not entry.get("transcript"):
            entry["session"], entry["transcript"] = session or None, transcript or None
            _save(local_dir, entries)
            return entry
    return None


def tallied(local_dir: Path, eid: str, gap: Path, now: Optional[str] = None) -> dict:
    """Mark the tally as written. `gap` must be a record under `<local_dir>/profile/gap/`
    (not the answer keys in `t0/`) that has the action table."""
    entries = load(local_dir)
    entry = _find(entries, eid)
    root = (Path(local_dir) / GAP_DIR).resolve()
    path = Path(gap).resolve()
    if root not in path.parents or (root / "t0") in path.parents or path.parent != root:
        raise ValueError("%s is not a tally record in %s" % (gap, root))
    if not path.is_file():
        raise ValueError("no such file: %s" % gap)
    if not ACTION_HEADING.search(path.read_text(encoding="utf-8")):
        raise ValueError("%s has no `## 조치` table: the tally is not finished" % gap)
    if not entry.get("tallied"):
        entry["tallied"] = {"gap": path.name, "at": now or _now()}
        _save(local_dir, entries)
    return entry


def undigested(local_dir: Path) -> int:
    return sum(1 for s in rawout.iter_sections(Path(local_dir) / candidates.RAW_DIR)
               if not s.digested)


def digested(local_dir: Path, extract: Callable[[], None], now: Optional[str] = None) -> List[str]:
    """Close every tallied entry (off the owner's machine, the `done` ones too). Runs `extract` first (session records and memory files into
    raw sections), then refuses while any raw section is unjudged: the digest is finished only
    when nothing is left to judge. Returns the ids closed."""
    entries = load(local_dir)
    ready = ("tallied",) if candidates.is_owner(local_dir) else ("done", "tallied")
    waiting = [e for e in entries if stage(e) in ready]
    if not waiting:
        return []
    extract()
    left = undigested(local_dir)
    if left:
        raise ValueError("%d raw section(s) are not judged yet: judge them all "
                         "(the digest skill, without extracting again), then run this command again" % left)
    stamp = now or _now()
    for entry in waiting:
        entry["digested"] = stamp
    _save(local_dir, entries)
    return [e["id"] for e in waiting]


def pending(local_dir: Path) -> Dict[str, List[dict]]:
    entries = load(local_dir)
    return {"done": [e for e in entries if stage(e) == "done"],
            "tallied": [e for e in entries if stage(e) == "tallied"]}


def lines(local_dir: Path, skill: str = "/wiki-digest") -> List[str]:
    """What is waiting, one line per entry, in the words the session is to act on. `skill` digests
    on a machine that is not the owner's."""
    try:
        waiting = pending(local_dir)
    except (OSError, ValueError):
        return []
    out = []
    if not candidates.is_owner(local_dir):
        return ["- %s · %s: 정제 전 → `%s` 뒤 `pipeline.py digested`%s" % (
            e["id"], e["title"], skill, "" if e.get("on_main") is not False else " (main 미반영: unshipped)")
            for e in waiting["done"] + waiting["tallied"]]
    for entry in waiting["done"]:
        note = "" if entry.get("on_main") is not False else " (main 미반영: 프로젝트 사실에 unshipped)"
        out.append("- %s · %s: 집계 전 → `/gap-tally %s`%s" % (
            entry["id"], entry["title"], entry["id"], note))
    for entry in waiting["tallied"]:
        out.append("- %s · %s: 집계 끝, 정제 전 → `/wiki-digest` 뒤 `pipeline.py digested`" % (
            entry["id"], entry["title"]))
    return out
