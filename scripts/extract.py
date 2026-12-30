"""Extract knowledge-candidate utterances from Claude Code transcripts into `_local/raw/`.

    python3 -I scripts/extract.py [--projects-dir D] [--local-dir D] [--repos-root D] [--dry-run] [--mark-seen]

On a machine that is not the wiki owner's, only what was said in a connected project is kept: the
rest of that person's sessions is nobody's business here. In a project's copy it is only that
project, from the day the copy was first used (`copied.started`). `--mark-seen` keeps nothing and moves the
cursors to the end, so a machine starts from today (`setup_machine.sh` runs it once).

Prints one line: `files=N new=N dedup=N roots=N`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fwlib import candidates, copied, projects, rawout  # noqa: E402
from fwlib.context import previous_assistant_text  # noqa: E402
from fwlib.rawout import RawCandidate  # noqa: E402
from fwlib.records import assistant_text, user_text  # noqa: E402
from fwlib.repo import MISC_KEY, resolve  # noqa: E402
from fwlib.sessions import FileMeta, find_session_files, link_roots, read_records, scan_meta  # noqa: E402
from fwlib.signals import detect, is_candidate  # noqa: E402
from fwlib.state import State  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = "state.json"
RAW_DIR = "raw"
SETUP_FILE = "setup.json"  # written by setup_machine.sh
PREV_LIMIT = 800   # previous_assistant_text's default limit


@dataclass
class Summary:
    files: int
    new_candidates: int
    dedup_skipped: int
    root_sessions: int

    def line(self) -> str:
        return "files=%d new=%d dedup=%d roots=%d" % (
            self.files, self.new_candidates, self.dedup_skipped, self.root_sessions)


def _slim(rec: dict) -> dict:
    """Keep only what `previous_assistant_text` walks: type, parentUuid, assistant text."""
    slim = {"type": rec.get("type"), "parentUuid": rec.get("parentUuid")}
    if rec.get("type") == "assistant":
        text = assistant_text(rec)
        if text is not None:
            slim["message"] = {"content": [{"type": "text", "text": text[:PREV_LIMIT]}]}
    return slim


def _process_file(meta: FileMeta, root: str, cursor: int, seen: set, repos_root: Path,
                  cands: List[RawCandidate], counters: Dict[str, int],
                  known_dir: Optional[Path] = None, at_root: Optional[Dict[str, tuple]] = None,
                  entered: Optional[Dict[tuple, str]] = None, keys: Sequence[str] = ()) -> int:
    """Scan one transcript; returns the new cursor (last line read).

    The whole file is read every time: the `by_uuid` index and the user-turn
    ordinal need the lines before the cursor too. Lines at or before the cursor
    are only indexed; dedup and detection apply to lines after it.
    `entered`: (root session, repository) -> the one of `keys` whose folder the session was in.
    `at_root`: uuid of a candidate said at the root of a repository -> that pair.
    """
    places: Dict[str, object] = {}
    by_uuid: Dict[str, dict] = {}
    turn = 0
    last = cursor
    for line_no, rec in read_records(meta.path):
        last = max(last, line_no)
        if not isinstance(rec, dict):
            continue
        uuid = rec.get("uuid")
        if uuid:
            by_uuid[uuid] = _slim(rec)
        cwd = rec.get("cwd") or ""
        if keys and cwd and cwd not in places:
            places[cwd] = resolve(cwd, repos_root, known_dir)
            if places[cwd].key in keys:
                entered.setdefault((root, places[cwd].repo_root), places[cwd].key)
        if rec.get("type") != "user":
            continue
        turn += 1
        if line_no <= cursor or not uuid:
            continue
        if uuid in seen:
            counters["dedup"] += 1
            continue
        seen.add(uuid)
        text = user_text(rec)
        if text is None:
            continue
        sig = detect(text)
        if not is_candidate(text, sig):
            continue
        info = resolve(cwd, repos_root, known_dir)
        if at_root is not None and info.repo_root is not None and not info.rel_path:
            at_root[uuid] = (root, info.repo_root)
        cands.append(RawCandidate(
            uuid=uuid, root_session=root, session_id=meta.session_id,
            timestamp=rec.get("timestamp") or "", repo=info.repo_name,
            branch=rec.get("gitBranch") or "", key=info.key, cwd=cwd,
            file=str(meta.path), line=line_no, turn=turn, text=text,
            prev_assistant=previous_assistant_text(by_uuid, rec),
            kinds=sorted(sig.kinds), arrow=sig.arrow, weight=list(sig.weight), source="raw"))
    return last


def run(projects_dir: Path, local_dir: Path, repos_root: Path, dry_run: bool = False,
        known_dir: Optional[Path] = None, keys: Optional[Sequence[str]] = None, since: str = "") -> Summary:
    """`known_dir` is this checkout's `projects/` folder: where the keys of the projects it deploys to are read.
    `keys`: keep only what was said in these projects (None = everything).
    `since`: keep only what was said from then on (UTC, as transcripts write it)."""
    local_dir = Path(local_dir)
    state_path = local_dir / STATE_FILE
    state = State.load(state_path)
    metas = [scan_meta(p) for p in find_session_files(Path(projects_dir))]
    roots = link_roots(metas)
    by_id = {m.session_id: m for m in metas}
    root_dates = {r: (by_id[r].first_ts or "")[:10] for r in set(roots.values())}
    # Originals before their continuations, so a duplicated record is credited to the original.
    ordered = sorted(metas, key=lambda m: (m.first_ts is None, m.first_ts or "",
                                           len(m.uuids), str(m.path)))
    cands: List[RawCandidate] = []
    counters = {"dedup": 0}
    at_root: Dict[str, tuple] = {}
    entered: Dict[tuple, str] = {}
    for meta in ordered:
        key = str(meta.path)
        state.cursors[key] = _process_file(meta, roots[meta.session_id], state.cursors.get(key, 0),
                                           state.seen_uuids, Path(repos_root), cands, counters, known_dir,
                                           at_root, entered, keys or ())
    if keys is not None:
        if keys:
            # Read again later: said in no repository we can tell (perhaps the wrong --repos-root), or at the
            # root of one by a session that has not entered an app of ours yet.
            for cand in cands:
                place = at_root.get(cand.uuid)
                if cand.key == MISC_KEY or (cand.key not in keys and place and place not in entered):
                    state.seen_uuids.discard(cand.uuid)
                    state.cursors[cand.file] = min(state.cursors[cand.file], cand.line - 1)
        for cand in cands:  # work on an app goes on at the root of a ticket's worktree
            if cand.key not in keys:
                cand.key = entered.get(at_root.get(cand.uuid), cand.key)
        cands = [c for c in cands if c.key in keys]
    cands = [c for c in cands if not since or c.timestamp >= since]
    if not dry_run:
        rawout.append(local_dir / RAW_DIR, cands, root_dates=root_dates)
        state.save(state_path)
    return Summary(files=len(metas), new_candidates=len(cands),
                   dedup_skipped=counters["dedup"], root_sessions=len(set(roots.values())))


def repos_folder(local_dir: Path) -> Path:
    """Where this machine keeps its repositories: what setup_machine.sh was told, else the usual place."""
    try:
        saved = json.loads((Path(local_dir) / SETUP_FILE).read_text(encoding="utf-8")).get("repos")
    except (OSError, ValueError, AttributeError):
        saved = None
    checkout = copied.checkout_of(REPO_DIR)
    if checkout is not None:  # a copy: the folder its repository is in
        return checkout.parent
    return Path(saved) if saved else Path.home() / "Documents" / "repositories"


def keys_for(local_dir: Path, mark_seen: bool, known_dir: Path = copied.projects_dir(REPO_DIR)) -> Optional[Sequence[str]]:
    if mark_seen:
        return ()
    app = copied.app_of(REPO_DIR)
    if app is not None:  # the copy's own project, connected yet or not
        return tuple({projects.load(app / projects.CONFIG).key, *projects.connected(known_dir)})
    return None if candidates.is_owner(local_dir) else projects.connected(known_dir)


def main(argv=None) -> int:
    home = Path.home()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--projects-dir", type=Path, default=home / ".claude" / "projects")
    parser.add_argument("--local-dir", type=Path, default=copied.state_dir(REPO_DIR))
    parser.add_argument("--repos-root", type=Path, help="default: the folder given to setup_machine.sh; in a copy, the folder its repository is in")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--mark-seen", action="store_true")
    args = parser.parse_args(argv)
    summary = run(args.projects_dir.expanduser(), args.local_dir.expanduser(),
                  (args.repos_root or repos_folder(args.local_dir.expanduser())).expanduser(), dry_run=args.dry_run,
                  known_dir=copied.projects_dir(REPO_DIR), keys=keys_for(args.local_dir.expanduser(), args.mark_seen),
                  since=copied.started(REPO_DIR) if copied.app_of(REPO_DIR) else "")
    print(summary.line())
    return 0


if __name__ == "__main__":
    copied.hand_over(__file__)
    sys.exit(main())
