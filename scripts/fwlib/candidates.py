"""Candidate bundles under `_local/candidates/`: the state machine between digest judgments
and approved pages (approval lives in `fwlib.approve`, the read-only reports in
`fwlib.report`).

The digest LLM only emits judgment JSON and page bodies; this module owns every write to
`_local/candidates/` and `_local/rejected.md`. Invariants: a candidate file or evidence item
is never deleted, and `edited` is never overwritten.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from fwlib import frontmatter, pages, rawout, similar

CANDIDATES_DIR = "candidates"
BAK_DIR = ".bak"
RAW_DIR = "raw"
REJECTED_FILE = "rejected.md"
STATUSES = ("pending", "review", "approved", "approved-undeployed", "rejected")
OPEN_STATUSES = ("pending", "review")
APPROVED_STATUSES = ("approved", "approved-undeployed")
IMPORT_SOURCES = ("memory", "rules", "slack")  # already filtered by a person: one is enough
REPO_EDIT_SOURCE = "repo-edit"  # a repo-side edit taken in by `adopt` (fwlib.adopt)
SLACK_SOURCE = "slack"
# One piece of such evidence sends a wiki bundle to review. A Slack thread is not here: other
# people speak in it, so it counts as one piece of work like a session does.
ONE_IS_ENOUGH = ("memory", "rules", REPO_EDIT_SOURCE)
WIKI_MIN_ROOTS = 3  # separate pieces of work (root sessions) before a wiki bundle is reviewed
OWNER_FILE = "owner.json"
VERDICTS = ("knowledge", "skip")
LAYER_TYPES = {
    "wiki": ("design", "implementation", "judgment", "solution", "background"),
    "projects": ("fact", "rule", "incident"),
}
SLUG_MAX = 48
_CID_RE = re.compile(r"^c-\d{8}-(.+)$")


class ApplyError(ValueError):
    """The judgment batch failed validation; nothing was written."""

    def __init__(self, errors: List[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass
class Report:
    before: Tuple[int, int]  # (candidate files, evidence items)
    after: Tuple[int, int]
    added: int = 0
    evidence_added: int = 0
    skipped: int = 0
    wiki_dropped: int = 0  # wiki items on a machine that is not the owner's
    duplicates: int = 0
    invalid: int = 0  # malformed judgments, left undigested
    warnings: List[str] = field(default_factory=list)  # `<new id> ~ <id> (<reason>)`, spec 6.2.1

    @property
    def decreased(self) -> bool:
        return self.after[0] < self.before[0] or self.after[1] < self.before[1]

    def line(self) -> str:
        return ("candidates %d -> %d, evidence %d -> %d (added=%d evidence_added=%d "
                "skipped=%d duplicates=%d invalid=%d)%s" % (
                    self.before[0], self.after[0], self.before[1], self.after[1], self.added,
                    self.evidence_added, self.skipped, self.duplicates, self.invalid,
                    " wiki_dropped=%d" % self.wiki_dropped if self.wiki_dropped else ""))


# ---------------------------------------------------------------- files

def today() -> str:
    return datetime.date.today().isoformat()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".cand-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, str(path))
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _cand_path(local_dir: Path, cid: str) -> Path:
    return Path(local_dir) / CANDIDATES_DIR / ("%s.md" % cid)


def load(local_dir: Path, cid: str) -> dict:
    path = _cand_path(local_dir, cid)
    if not path.exists():
        raise KeyError("no candidate %s" % cid)
    return frontmatter.parse(path.read_text(encoding="utf-8"))[0]


def save(local_dir: Path, meta: dict) -> None:
    _write(_cand_path(local_dir, meta["id"]), frontmatter.dump(meta, ""))


def load_all(local_dir: Path) -> List[dict]:
    """Every candidate, sorted by id."""
    folder = Path(local_dir) / CANDIDATES_DIR
    if not folder.is_dir():
        return []
    return [frontmatter.parse(p.read_text(encoding="utf-8"))[0] for p in sorted(folder.glob("*.md"))]


def _counts(local_dir: Path) -> Tuple[int, int]:
    metas = load_all(local_dir)
    return len(metas), sum(len(m.get("evidence") or []) for m in metas)


def _snapshot(local_dir: Path) -> Path:
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    target = Path(local_dir) / BAK_DIR / stamp
    n = 2
    while target.exists():
        target = Path(local_dir) / BAK_DIR / ("%s-%d" % (stamp, n))
        n += 1
    source = Path(local_dir) / CANDIDATES_DIR
    if source.is_dir():
        shutil.copytree(str(source), str(target))
    else:
        target.mkdir(parents=True)
    return target


# ---------------------------------------------------------------- evidence helpers

def slug_of(cid: str) -> str:
    match = _CID_RE.match(cid)
    if not match:
        raise ValueError("bad candidate id %r" % cid)
    return match.group(1)


def root_count(evidence: List[dict]) -> int:
    return len({e.get("root_session") for e in evidence if e.get("root_session")})


def last_date(evidence: List[dict]) -> str:
    return max((e.get("date") or "" for e in evidence), default="")


def owner_emails(local_dir: Path) -> frozenset:
    """Addresses of the wiki's owner, from `<local_dir>/owner.json` (`{"emails": [...]}`).

    No file: nobody is the owner, so no Slack message counts as theirs. A file that cannot be read
    raises: taken for "not the owner", it would drop every wiki item without a word.
    """
    path = Path(local_dir) / OWNER_FILE
    try:
        emails = json.loads(path.read_text(encoding="utf-8")).get("emails") or []
    except FileNotFoundError:
        return frozenset()
    except (OSError, ValueError, AttributeError) as error:
        raise ValueError('%s cannot be read (%s): write {"emails": ["<address>"]}' % (path, error))
    return frozenset(str(e).strip().lower() for e in emails if str(e).strip())


def is_owner(local_dir: Path) -> bool:
    """Whether this machine is the wiki owner's: `owner.json` names an address. Without it the
    machine gathers project knowledge only: no wiki bundle, no wiki approval, no commit here."""
    return bool(owner_emails(local_dir))


def is_own(ev: dict) -> bool:
    """Whether the owner said it. Session, memory and rules evidence is theirs by construction;
    a Slack message is theirs only when it was marked so on the way in (`own`)."""
    if "own" in ev:
        return bool(ev["own"])
    return ev.get("source") != SLACK_SOURCE


def status_for(evidence: List[dict], layer: Optional[str] = None,
               unshipped: bool = False) -> str:
    """`review` when the evidence is strong enough to ask for approval, else `pending`.

    `unshipped` (project bundles only): the feature the fact is about is not on `main` yet, so
    there is no code to check it against and it may still change. It stays `pending` however
    much evidence it has, until `amend --shipped` clears the mark.

    A project page states a fact, so one piece of evidence is enough. A wiki page states a
    judgment: it needs `WIKI_MIN_ROOTS` separate pieces of work, or the owner saying outright
    that it is a rule (`meta`), or a source a person already filtered (`ONE_IS_ENOUGH`).
    Repeating it within one piece of work, or someone else saying "remember this", is not enough.
    """
    if not evidence:
        return "pending"
    if layer == "projects":
        return "pending" if unshipped else "review"
    if root_count(evidence) >= WIKI_MIN_ROOTS:
        return "review"
    if any(e.get("meta") is True and is_own(e) for e in evidence):
        return "review"
    if any(e.get("source") in ONE_IS_ENOUGH for e in evidence):
        return "review"
    return "pending"


# ---------------------------------------------------------------- apply

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:SLUG_MAX].strip("-")


def _page_slugs(wiki_dir: Optional[Path], projects_dir: Optional[Path]) -> set:
    slugs = set()
    for base in (wiki_dir, projects_dir):
        if base is not None and Path(base).is_dir():
            slugs.update(p.stem for p in Path(base).glob("*/*.md") if p.name != "index.md")
    return slugs


def _new_id(title_en: str, taken: set) -> str:
    base = slugify(title_en)
    slug, n = base, 2
    while slug in taken:
        slug = "%s-%d" % (base, n)
        n += 1
    taken.add(slug)
    return "c-%s-%s" % (datetime.date.today().strftime("%Y%m%d"), slug)


def _evidence(section: rawout.Section, meta: bool, claim: Optional[str] = None,
              owners: frozenset = frozenset()) -> dict:
    f = section.fields
    source = f.get("source", "raw")
    own = source != SLACK_SOURCE or (f.get("author_email") or "").strip().lower() in owners
    return {"source": source,
            "root_session": section.root_session or f.get("session", ""),
            "uuid": f.get("uuid", ""), "date": (f.get("time") or "")[:10],
            "turn": int(f.get("turn") or 0), "raw": "%s#%s" % (section.path, section.uuid8),
            "meta": bool(meta), "own": own, "claim": claim or None}


def add_evidence(meta: dict, ev: dict) -> bool:
    """Append `ev` unless its uuid is already there; move the status along. True when added.

    Open bundles follow `status_for`; an approved bundle that gains evidence comes back to
    `review` with `reapprove: true` so the page is re-approved against the new claim (6.2.1).
    """
    evidence = meta.get("evidence") or []
    meta["evidence"] = evidence
    if any(e.get("uuid") == ev["uuid"] for e in evidence):
        return False
    evidence.append(ev)
    if meta.get("status") == "pending":  # a bundle already in review is never sent back
        meta["status"] = status_for(evidence, meta.get("layer"), bool(meta.get("unshipped")))
    elif meta.get("status") in APPROVED_STATUSES:
        meta["status"] = "review"
        meta["reapprove"] = True
    meta["updated"] = today()
    return True


def _managed_by(item: dict, source: str) -> Optional[str]:
    """Only project pages can be owned by the repo; wiki pages are always written."""
    if item.get("layer") != "projects":
        return None
    return item.get("managed_by") or ("repo" if source == "rules" else None)


def _new_candidate(cid: str, item: dict, source: str) -> dict:
    scope = item.get("scope") or {}
    return {
        "id": cid, "status": "pending", "layer": item.get("layer"), "type": item.get("type"),
        "key": item.get("key"), "title": item.get("title"), "topic": item.get("topic") or None,
        "proposed": item.get("proposed"), "edited": None,
        "scope": {"paths": list(scope.get("paths") or []), "tasks": list(scope.get("tasks") or [])},
        "always": bool(item.get("always")), "pre_read": bool(item.get("pre_read")),
        "line": item.get("line"), "managed_by": _managed_by(item, source),
        "evidence": [], "created": today(), "updated": today(),
    }


def _section_key(ref) -> Tuple[str, str]:
    path, _, uuid8 = str(ref or "").rpartition("#")
    return Path(path).name, uuid8


def _for_page(cands: Dict[str, dict], page: dict) -> Optional[str]:
    """Id of the candidate that produced `page` (same slug, layer, type and key), or None."""
    for cid in sorted(cands):
        meta = cands[cid]
        if (slug_of(cid), meta.get("layer"), meta.get("type"), meta.get("key") or None) == (
                page["slug"], page["layer"], page["type"], page["key"]):
            return cid
    return None


def _page_id(page: dict) -> str:
    return "c-%s-%s" % (datetime.date.today().strftime("%Y%m%d"), page["slug"])


def _page_candidate(page: dict) -> dict:
    """An `approved` candidate for a page no candidate produced (hand-written), linked by `page`."""
    meta = page["meta"]
    scope = meta.get("scope") if isinstance(meta.get("scope"), dict) else {}
    item = dict(meta, layer=page["layer"], type=page["type"], key=page["key"],
                proposed=meta.get("title"), scope=scope)
    return dict(_new_candidate(_page_id(page), item, ""), status=meta["status"], page=page["ref"],
                managed_by=None)


def _resolve_page(ref: str, cands: Dict[str, dict], wiki_dir: Optional[Path],
                  projects_dir: Optional[Path]) -> Tuple[Optional[str], dict]:
    """(candidate id or None, page) for a `page:` match; ValueError if it cannot be used."""
    page = pages.find(ref, wiki_dir, projects_dir)
    if page["meta"].get("status") not in pages.MATCHABLE:
        raise ValueError("%s: page %s has status %r; only %s pages can be matched" % (
            ref, page["path"], page["meta"].get("status"), "/".join(pages.MATCHABLE)))
    if page["type"] not in LAYER_TYPES[page["layer"]]:
        raise ValueError("%s: page type %r is not a %s type" % (ref, page["type"], page["layer"]))
    cid = _for_page(cands, page)
    if cid is None and _page_id(page) in cands:
        raise ValueError("%s: candidate id %s is taken by another topic" % (ref, _page_id(page)))
    return cid, page


def _validate(judgments: List[dict], sections: Dict[Tuple[str, str], rawout.Section],
              existing: Dict[str, dict], wiki_dir: Optional[Path] = None,
              projects_dir: Optional[Path] = None) -> Tuple[list, int, List[str]]:
    """Split the batch into (applicable (judgment, section) pairs, invalid count, hard errors)."""
    valid, invalid, errors = [], 0, []
    for judgment in judgments:
        ref = judgment.get("raw")
        section = sections.get(_section_key(ref))
        if section is None:
            errors.append("%s: no such raw section" % ref)
            continue
        verdict, items = judgment.get("verdict"), judgment.get("items")
        if verdict not in VERDICTS or (verdict == "knowledge" and not items):
            invalid += 1
            continue
        try:
            int(section.fields.get("turn") or 0)
        except ValueError:
            errors.append("%s: turn %r is not an integer" % (ref, section.fields.get("turn")))
        for item in (items or []) if verdict == "knowledge" else []:
            match = item.get("match")
            if pages.is_ref(match):
                try:
                    _resolve_page(match, existing, wiki_dir, projects_dir)
                except ValueError as e:
                    errors.append("%s: match %s" % (ref, e))
                continue
            if match:
                if match not in existing:
                    errors.append("%s: match %s is not an existing candidate" % (ref, match))
                continue
            if not slugify(item.get("title_en")):
                errors.append("%s: title_en %r gives an empty slug (use English)"
                              % (ref, item.get("title_en")))
            layer = item.get("layer")
            if item.get("type") not in LAYER_TYPES.get(layer, ()):
                errors.append("%s: bad layer/type %s/%s" % (ref, layer, item.get("type")))
            elif layer == "projects" and not item.get("key"):
                errors.append("%s: projects item needs a key" % ref)
            topic = item.get("topic")
            if topic is not None and (not isinstance(topic, str) or not topic.strip()):
                errors.append("%s: topic must be a non-empty string or null" % ref)
            if item.get("unshipped") and layer != "projects":
                errors.append("%s: unshipped is for projects items only" % ref)
        valid.append((judgment, section))
    return valid, invalid, errors


def _same_topic(meta: dict, item: dict) -> bool:
    """Same layer, type, key and slug base (`slugify(title_en)`, a `-N` suffix tolerated)."""
    same = (meta.get("layer"), meta.get("type"), meta.get("key")) == (
        item.get("layer"), item.get("type"), item.get("key"))
    base = re.escape(slugify(item.get("title_en")))
    return same and bool(re.match(r"^%s(-\d+)?$" % base, slug_of(meta["id"])))


def _has_uuid(meta: dict, uuid: str) -> bool:
    return any(e.get("uuid") == uuid for e in meta.get("evidence") or [])


def _rerun_of(meta: dict, item: dict, ev: dict) -> bool:
    """`meta` was created by this very item before (same section uuid, layer, type, key, slug)."""
    return _same_topic(meta, item) and _has_uuid(meta, ev["uuid"])


def _target(cands: Dict[str, dict], item: dict, ev: dict, taken: set,
            earlier: set, batch: List[str], wiki_dir: Optional[Path] = None,
            projects_dir: Optional[Path] = None) -> Tuple[dict, bool]:
    """(candidate to receive `ev`, whether it is new).

    A candidate from before this batch (`earlier` ids) is joined only by a rerun of the same
    judgment. A candidate created earlier in this batch (`batch` ids, creation order) is
    joined by the same topic from another section; two items of one judgment (same section
    uuid) never merge into each other. A `page:` match joins the candidate that produced the
    page, or creates an `approved` one linked to it (hand-written page).
    """
    new = False
    if pages.is_ref(item.get("match")):
        cid, page = _resolve_page(item["match"], cands, wiki_dir, projects_dir)
        if cid is None:
            meta, new = _page_candidate(page), True
            cands[meta["id"]] = meta
            taken.add(page["slug"])
        else:
            meta = cands[cid]
        if meta.get("layer") == "projects" and ev["source"] == "rules" and not meta.get("managed_by"):
            meta["managed_by"] = "repo"
        return meta, new
    if item.get("match"):
        meta = cands[item["match"]]
        if meta.get("layer") == "projects" and ev["source"] == "rules" and not meta.get("managed_by"):
            meta["managed_by"] = "repo"
        return meta, False
    for cid in sorted(earlier):  # a rerun of the same judgment joins its earlier candidate
        if _rerun_of(cands[cid], item, ev):
            return cands[cid], False
    for cid in batch:  # the same topic seen again in this batch, from another section
        if _same_topic(cands[cid], item) and not _has_uuid(cands[cid], ev["uuid"]):
            return cands[cid], False
    meta = _new_candidate(_new_id(item.get("title_en"), taken), item, ev["source"])
    cands[meta["id"]] = meta
    batch.append(meta["id"])
    return meta, True


def _layer_of(item: dict, cands: Dict[str, dict]) -> Optional[str]:
    match = item.get("match")
    if pages.is_ref(match):
        return "wiki" if str(match).startswith("page:wiki/") else "projects"
    return cands[match].get("layer") if match else item.get("layer")


def _similarity_warnings(cands: Dict[str, dict], new_ids: List[str]) -> List[str]:
    """One line per linked pair that touches a candidate created in this batch (spec 6.2.1)."""
    pairs = similar.shortlist(cands.values(), only=set(new_ids))
    return [p.line() for p in pairs]


def apply(local_dir: Path, judgments: Iterable[dict], wiki_dir: Optional[Path] = None,
          projects_dir: Optional[Path] = None, strict: bool = False,
          wiki: bool = True) -> Report:
    """Apply digest judgments: create candidates or add evidence, then mark raw sections digested.

    `wiki=False` (a machine that is not the owner's) drops the wiki items; the sections still
    count as judged.

    The whole batch is validated first (`ApplyError`, nothing written). New candidates that
    look like an existing one in their layer/type/key are reported in `Report.warnings`; with
    `strict` they are an `ApplyError` instead and nothing is written. Any exception carries
    the partial `Report` as `.report`.
    """
    local_dir = Path(local_dir)
    before = _counts(local_dir)
    rep = Report(before, before)
    try:
        sections = {(s.path.name, s.uuid8): s for s in rawout.iter_sections(local_dir / RAW_DIR)}
        cands = {m["id"]: m for m in load_all(local_dir)}
        owners = owner_emails(local_dir)
        valid, rep.invalid, errors = _validate(list(judgments), sections, cands, wiki_dir,
                                               projects_dir)
        if errors:
            raise ApplyError(errors)
        _snapshot(local_dir)
        earlier = set(cands)
        batch: List[str] = []  # ids created in this batch, in creation order
        taken = _page_slugs(wiki_dir, projects_dir) | {slug_of(cid) for cid in cands}
        touched: Dict[str, dict] = {}
        for judgment, section in valid:
            if judgment["verdict"] == "skip":
                rep.skipped += 1
            for item in judgment["items"] if judgment["verdict"] == "knowledge" else []:
                if not wiki and _layer_of(item, cands) == "wiki":
                    rep.wiki_dropped += 1
                    continue
                ev = _evidence(section, item.get("meta"), item.get("proposed"), owners)
                meta, new = _target(cands, item, ev, taken, earlier, batch, wiki_dir,
                                    projects_dir)
                rep.added += int(new)
                if (item.get("unshipped") and meta.get("status") == "pending"
                        and meta.get("layer") == "projects"):
                    meta["unshipped"] = True  # an open project bundle waits for the feature
                if add_evidence(meta, ev):
                    rep.evidence_added += 1
                else:
                    rep.duplicates += 1
                meta["updated"] = today()
                touched[meta["id"]] = meta
        rep.warnings = _similarity_warnings(cands, batch)
        if strict and rep.warnings:
            rep.added = rep.evidence_added = rep.duplicates = rep.skipped = 0
            raise ApplyError(["similar: %s" % w for w in rep.warnings])
        for meta in touched.values():
            save(local_dir, meta)
        for _, section in valid:
            rawout.mark_digested(section.path, section.uuid8)
    except Exception as e:
        rep.after = _counts(local_dir)
        e.report = rep  # type: ignore[attr-defined]
        raise
    rep.after = _counts(local_dir)
    return rep


# ---------------------------------------------------------------- reject / merge

def _log_rejected(local_dir: Path, cand: dict, reason: str) -> None:
    path = Path(local_dir) / REJECTED_FILE
    with open(str(path), "a", encoding="utf-8") as f:
        f.write("- %s %s %s: %s\n" % (today(), cand["id"], cand.get("title"), reason))


def reject(local_dir: Path, cid: str, reason: str) -> None:
    cand = load(local_dir, cid)
    cand["status"] = "rejected"
    cand["updated"] = today()
    save(local_dir, cand)
    _log_rejected(local_dir, cand, reason)


def amend(local_dir: Path, cid: str, title: Optional[str] = None,
          paths: Optional[List[str]] = None, topic: Optional[str] = None,
          unshipped: Optional[bool] = None, asks: Optional[List[str]] = None,
          line: Optional[str] = None) -> dict:
    """Correct a bundle's title, `scope.paths` and/or topic before (re-)approval: the page's
    title and the globs its rules file loads on come from the bundle, and evidence can name a
    folder that has since moved. `paths=[]` makes it a doc-only page. `topic` is the index
    section the page is filed under.

    `unshipped=True` marks an open project bundle as waiting for its feature to reach `main`
    and takes it out of `review`; `unshipped=False` clears the mark and judges it again.
    A page that is already approved (or back for re-approval) cannot be marked.

    `asks` are the questions the page is there to answer: `ask.py` weighs them above the body,
    and an approval is refused while one of them does not find the page. `asks=[]` clears them.
    `line` is the one line an `always`/`pre_read` page puts in the instruction file.
    Returns the saved bundle."""
    meta = load(local_dir, cid)
    if unshipped is not None:
        if meta.get("layer") != "projects":
            raise ValueError("%s: only a projects bundle can be marked unshipped" % cid)
        if meta.get("status") not in ("pending", "review") or meta.get("reapprove"):
            raise ValueError("%s: status %s%s cannot be marked; only an open bundle can" % (
                cid, meta.get("status"), " (reapprove)" if meta.get("reapprove") else ""))
        if unshipped:
            meta["unshipped"] = True
        else:
            meta.pop("unshipped", None)
        meta["status"] = status_for(meta.get("evidence") or [], "projects", unshipped)
    if line is not None:
        if not line.strip() or "\n" in line.strip():
            raise ValueError("line must be one non-empty line")
        if not (meta.get("always") or meta.get("pre_read")):
            raise ValueError("%s: only an always/pre_read bundle has a block line" % cid)
        meta["line"] = line.strip()
    if asks is not None:
        kept = [a.strip() for a in asks if a.strip()]
        if kept:
            meta["asks"] = kept
        else:
            meta.pop("asks", None)
    if topic is not None:
        if not topic.strip():
            raise ValueError("topic must not be empty")
        meta["topic"] = topic.strip()
    if title is not None:
        if not title.strip():
            raise ValueError("title must not be empty")
        meta["title"] = title.strip()
    if paths is not None:
        scope = dict(meta.get("scope") or {})
        scope["paths"] = [p.strip() for p in paths if p.strip()]
        scope.setdefault("tasks", [])
        meta["scope"] = scope
    meta["updated"] = today()
    save(local_dir, meta)
    return meta


def recheck(local_dir: Path, dry_run: bool = True) -> List[str]:
    """Judge every `pending` bundle again with the current `status_for` (run it after the
    review criteria change). Returns the ids that are (or, in a dry run, would be) `review`.
    Nothing is ever sent back from `review`."""
    risen = [m for m in load_all(local_dir) if m.get("status") == "pending"
             and status_for(m.get("evidence") or [], m.get("layer"),
                            bool(m.get("unshipped"))) == "review"]
    if risen and not dry_run:
        _snapshot(local_dir)
        for meta in risen:
            meta["status"] = "review"
            meta["updated"] = today()
            save(local_dir, meta)
    return [m["id"] for m in risen]


def merge(local_dir: Path, source: str, target: str) -> int:
    """Fold `source` into `target` (same layer, type and key): copy its evidence (claims kept,
    uuids deduplicated), reject `source` with reason `merged into <target>`. The target's
    `edited` is untouched; its status moves as for new evidence. Returns evidence items added.
    """
    if source == target:
        raise ValueError("cannot merge %s into itself" % source)
    src, tgt = load(local_dir, source), load(local_dir, target)
    if src.get("status") == "rejected":
        raise ValueError("%s is rejected; nothing to merge" % source)
    if tgt.get("status") == "rejected":
        raise ValueError("%s is rejected; merge into a live candidate" % target)
    if similar.group_key(src) != similar.group_key(tgt):
        raise ValueError("%s is %s but %s is %s; merge only within one layer/type/key" % (
            source, "/".join(str(v) for v in similar.group_key(src) if v),
            target, "/".join(str(v) for v in similar.group_key(tgt) if v)))
    _snapshot(local_dir)
    added = sum(int(add_evidence(tgt, dict(ev))) for ev in src.get("evidence") or [])
    tgt["updated"] = today()
    save(local_dir, tgt)
    src["status"] = "rejected"
    src["updated"] = today()
    save(local_dir, src)
    _log_rejected(local_dir, src, "merged into %s" % target)
    return added
