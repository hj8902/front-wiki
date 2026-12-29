"""Take a repo-side edit of a deployed page in as knowledge (`candidates.py adopt`).

`adopt` reads the deployed file (a rules or doc file, or an instruction file whose block holds
the page's tagged line), stores its body at `_local/bodies/<id>.repo.md`, appends a
`repo-edit` evidence item (deduplicated by the file's hash) and sets the candidate back to
`review`. The evidence uuid is `repo:` + sha256 of that body (first 16 hex). It also records the file's current hash as ours (`sync.record_current`), so the
next `approve` of the merged body overwrites it instead of reporting `blocked`. Nothing else
is written.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from fwlib import candidates, deploy, sync
from fwlib.state import State

BODIES_DIR = "bodies"


def repo_body(path: Path, slug: str) -> str:
    """The page's body as it is in the repo-side file `path`.

    Rules/doc file: the body after the generated header and frontmatter. Instruction file
    (has a marked block): the page's tagged line without its tag, plus a newline.
    """
    text = deploy.read_text(path)
    if text is None:
        raise FileNotFoundError("no such file: %s" % path)
    if Path(path).name in sync.BLOCK_FILES or deploy.has_block(text):
        tag = sync.TAG % slug
        line = next((l for l in deploy.block_lines(path) if l.endswith(tag)), None)
        if line is None:
            raise ValueError("%s: no block line tagged fw:%s" % (path, slug))
        return line[:-len(tag)] + "\n"
    return deploy.deployed_page(text)[1]


def current_body(local_dir: Path, cand: dict, wiki_dir: Path) -> str:
    """Where the wiki-side body of `cand` is: its approve body file, else its wiki page."""
    body = Path(local_dir) / BODIES_DIR / ("%s.md" % cand["id"])
    if body.exists():
        return str(body)
    if cand.get("layer") == "wiki":
        page = Path(wiki_dir) / str(cand.get("type")) / ("%s.md" % candidates.slug_of(cand["id"]))
        if page.exists():
            return str(page)
    return "-"


def _is_instruction(path: Path) -> bool:
    text = deploy.read_text(path)
    return Path(path).name in sync.BLOCK_FILES or (text is not None and deploy.has_block(text))


def adopt_many(local_dir: Path, cids: Sequence[str], path: Path, state: State,
               wiki_dir: Optional[Path] = None, projects_dir: Optional[Path] = None
               ) -> List[Tuple[str, Path, bool]]:
    """Adopt the repo-side file `path` for every candidate in `cids`.

    Several ids only for an instruction file. Before anything is written: for an instruction
    file every OTHER tagged line in its block must still be what our records say we wrote
    (`sync.foreign_edits`), because recording the block hash would adopt those edits too;
    otherwise ValueError names the slugs (adopt them together, or `--accept`). Returns
    [(id, repo body path, whether evidence was added)]. Raises KeyError (no candidate),
    FileNotFoundError, or ValueError (no tagged line, foreign edits) with nothing written.
    """
    cids = list(dict.fromkeys(cids))
    instruction = _is_instruction(path)
    if len(cids) > 1 and not instruction:
        raise ValueError("%s: several ids can only be adopted from an instruction file" % path)
    plans = []
    for cid in cids:
        cand = candidates.load(local_dir, cid)
        plans.append((cand, repo_body(path, candidates.slug_of(cid))))
    if instruction:
        skip = tuple(candidates.slug_of(cid) for cid in cids)
        foreign = sync.foreign_edits(path, skip, wiki_dir, projects_dir)
        if foreign:
            raise ValueError("%s: block lines of other pages differ from what we wrote: %s; "
                             "adopt them together (adopt <id> <id> ... --from %s) or use "
                             "sync.py --accept" % (path, ", ".join(foreign), path))
    out = []
    for cand, body in plans:
        cid = cand["id"]
        uuid = "repo:" + hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
        evidence = cand.get("evidence") or []
        added = not any(e.get("uuid") == uuid for e in evidence)
        if added:
            evidence.append({"source": candidates.REPO_EDIT_SOURCE, "root_session": "",
                             "uuid": uuid, "date": candidates.today(), "turn": 0,
                             "raw": str(path), "meta": False, "claim": None})
        target = Path(local_dir) / BODIES_DIR / ("%s.repo.md" % cid)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        cand.update(evidence=evidence, status="review", reapprove=True, updated=candidates.today())
        candidates.save(local_dir, cand)
        out.append((cid, target, added))
    sync.record_current(state, path)
    return out


def adopt(local_dir: Path, cid: str, path: Path, state: State,
          wiki_dir: Optional[Path] = None, projects_dir: Optional[Path] = None
          ) -> Tuple[Path, bool]:
    """Adopt `path` for one candidate; returns (repo body path, whether evidence was added)."""
    _cid, target, added = adopt_many(local_dir, [cid], path, state, wiki_dir, projects_dir)[0]
    return target, added
