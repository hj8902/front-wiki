"""Approve a candidate: write its page (`wiki/` or `projects/`) and deploy project pages.

Every write is planned first; every limit (rules body, block lines, rules total budget), the
block line requirement and every guard (rules, doc, doc index, instruction blocks, local meta,
indexes) are checked before the first write. A target that would be `blocked` raises
`BlockedError` and nothing at all is written (the candidate's status is unchanged too).
"""
from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from fwlib import candidates, deploy, docs, frontmatter, projects, topics
from fwlib.deploy import LimitError, WriteResult
from fwlib.state import State

PROJECT_BLOCK_LIMIT = 10
GLOBAL_BLOCK_LIMIT = 15
RULES_TOTAL_LIMIT = 150
RULES_SECTIONS = ("## 요지", "## 적용")
WHY_HEADING = "## 왜"
REPOS_ROOT = Path("~/Documents/repositories")


class BudgetError(LimitError):
    """The rules dir would exceed its total line budget; nothing was written."""


class BlockedError(Exception):
    """A target was edited since our last write; nothing was written.

    `.results` holds the would-be (dry-run) result of every planned write.
    """

    def __init__(self, message: str, results: List[WriteResult]):
        super().__init__(message)
        self.results = results


def _page_meta(cand: dict, status: str, line: Optional[str], current: Optional[dict] = None) -> dict:
    """Frontmatter of the page `cand` produces. `topic` comes from the candidate, else from
    `current` (the page's present frontmatter, so a re-approval keeps a hand-set topic),
    else `topics.DEFAULT_TOPIC`."""
    ev = cand.get("evidence") or []
    summary = {"count": len(ev), "root_sessions": candidates.root_count(ev),
               "last": candidates.last_date(ev) or None}
    meta = {"layer": cand.get("layer"), "type": cand.get("type")}
    if cand.get("layer") == "projects":
        meta["key"] = cand.get("key")
    topic = topics.normalize(cand.get("topic") or (current or {}).get("topic"))
    meta.update({"title": cand.get("title"), "topic": topic, "status": status,
                 "scope": cand.get("scope") or {"paths": [], "tasks": []},
                 "always": bool(cand.get("always")), "pre_read": bool(cand.get("pre_read"))})
    if cand.get("always") or cand.get("pre_read"):
        meta["line"] = line
    if cand.get("asks"):
        meta["asks"] = list(cand["asks"])
    meta.update({"evidence": summary, "created": cand.get("created") or candidates.today(),
                 "updated": candidates.today()})
    return meta


def sections(body: str, headings: Tuple[str, ...]) -> str:
    """Only the `## ` sections of `body` whose heading is in `headings`, in body order."""
    keep, out = False, []
    for line in body.split("\n"):
        if line.startswith("#"):
            keep = line.strip() in headings
        if keep:
            out.append(line)
    return "\n".join(out).strip("\n") + "\n"


def tagged(slug: str, line: str) -> str:
    return line + " <!-- fw:%s -->" % slug


def block_with(current: List[str], slug: str, line: str) -> List[str]:
    """`current` block lines with the page's tagged line replaced in place (appended if absent)."""
    tag = " <!-- fw:%s -->" % slug
    new = tagged(slug, line)
    out, placed = [], False
    for l in current:
        if l.endswith(tag):
            if not placed:
                out.append(new)
                placed = True
        else:
            out.append(l)
    return out if placed else out + [new]


def repo_rel(root: Path) -> str:
    try:
        return root.relative_to(REPOS_ROOT.expanduser()).as_posix()
    except ValueError:
        return "/".join(root.parts[-2:])


@dataclass
class Write:
    """One planned guarded write: a whole file (`content`) or an instruction block (`lines`)."""
    path: Path
    content: Optional[str] = None
    lines: Optional[List[str]] = None
    limit: int = 0

    def blocked(self, state: State) -> bool:
        if self.lines is not None:
            return deploy.would_block_block(self.path, self.lines, state)
        return deploy.would_block(self.path, self.content or "", state)

    def run(self, state: State, dry_run: bool) -> WriteResult:
        if self.lines is not None:
            return deploy.guarded_block_write(self.path, self.lines, self.limit, state, dry_run)
        return deploy.guarded_write(self.path, self.content or "", state, dry_run)


def execute(writes: List[Write], state: State, dry_run: bool) -> List[WriteResult]:
    """Run `writes` in order, after checking every guard first.

    If any target would be `blocked`, nothing is written and BlockedError carries the
    would-be (dry-run) result of every write.
    """
    if any(w.blocked(state) for w in writes):
        results = [w.run(state, True) for w in writes]
        _check_blocked(results)
    return [w.run(state, dry_run) for w in writes]


def _index_write(path: Path, slug: str, meta: dict, body: str, typed_links: bool,
                 order: Tuple[str, ...]) -> Write:
    """Upsert the page's line in `wiki/index.md` (typed links) or `projects/<key>/index.md`."""
    entry = docs.index_entry(slug, meta, body)
    content = docs.index_with(deploy.read_text(path), slug, entry, typed_links, order)
    return Write(path, content)


def _current_meta(path: Path) -> Optional[dict]:
    text = deploy.read_text(path)
    return frontmatter.parse(text)[0] if text is not None else None


def _rules_plan(cand: dict, slug: str, root: Path, meta: dict, body: str,
                with_doc: bool) -> Tuple[Path, str]:
    """Rules file path and content, after the body and total-budget checks."""
    rules_dir = root / ".claude" / "rules"
    path = rules_dir / ("%s%s.md" % (deploy.RULES_PREFIX, slug))
    header = "전문: %s\n\n" % docs.doc_rel(meta.get("type"), slug) if with_doc else ""
    origin = "projects/%s/%s.md" % (cand.get("key"), slug)
    content = deploy.rules_file_content(origin, meta, header + sections(body, RULES_SECTIONS))
    existing = deploy.read_text(path)
    total = (deploy.rules_total_lines(rules_dir)
             - (deploy.rules_body_lines(existing) if existing is not None else 0)
             + deploy.rules_body_lines(content))
    if total > RULES_TOTAL_LIMIT:
        raise BudgetError("rules total would be %d lines in %s, limit is %d"
                          % (total, rules_dir, RULES_TOTAL_LIMIT))
    return path, content


def _deploy_plan(cand: dict, slug: str, root: Path, meta: dict, body: str, line: Optional[str],
                 claude_dir: Path, single_app: bool = False) -> Tuple[List[Write], List[str], str, str]:
    """Plan the project page's deploy targets (nothing is written).

    Returns (writes, deploy paths, primary kind, primary hash). The primary is the first
    rules/doc target (hash of the whole file); a block target is primary only when there is
    no rules/doc target, and then its hash is that of the page's tagged block line.
    A `single_app` key (deploy root = repo root) gets the doc only: `paths` write no rules
    file, and `always`/`pre_read` pages are refused.
    """
    paths = (cand.get("scope") or {}).get("paths") or []
    always, pre_read = bool(cand.get("always")), bool(cand.get("pre_read"))
    if single_app:
        if always or pre_read:
            raise ValueError("%s: single_app key %s takes docs only, always/pre_read refused"
                             % (cand["id"], cand.get("key")))
        if paths:
            print("note: single_app key %s writes no rules file; %s goes to docs/ai-context only"
                  % (cand.get("key"), slug), file=sys.stderr)
            paths = []
    if (always or pre_read) and not line:
        raise ValueError("%s needs a block line (--line)" % cand["id"])
    has_why = any(l.strip() == WHY_HEADING for l in body.split("\n"))
    with_doc = has_why or not paths
    writes, deployed, primaries = [], [], []
    if paths:
        rules_path, rules_content = _rules_plan(cand, slug, root, meta, body, with_doc)
        writes.append(Write(rules_path, rules_content))
        deployed.append(str(rules_path))
        primaries.append(("rules", _sha256(rules_content)))
    if with_doc:
        doc_writes = docs.doc_writes(root, slug, meta, body)
        writes += [Write(path, content) for path, content in doc_writes]
        deployed.append(str(doc_writes[0][0]))
        primaries.append(("doc", _sha256(doc_writes[0][1])))
    blocks = []
    if always:
        blocks.append((deploy.resolve_instruction_file(root), line, PROJECT_BLOCK_LIMIT))
    if pre_read:
        blocks.append((Path(claude_dir) / "CLAUDE.md", "%s 작업 시: %s" % (repo_rel(root), line),
                       GLOBAL_BLOCK_LIMIT))
    for target, text, limit in blocks:
        lines = block_with(deploy.block_lines(target), slug, text)
        deploy.update_block(target, lines, limit)  # limit check before anything is written
        writes.append(Write(target, lines=lines, limit=limit))
        deployed.append(str(target))
        primaries.append(("block", _sha256(tagged(slug, text))))
    kind, digest = primaries[0] if primaries else ("", "")
    return writes, deployed, kind, digest


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_blocked(results: List[WriteResult]) -> None:
    blocked = [r.path for r in results if r.status == "blocked"]
    if blocked:
        raise BlockedError("edited since last deploy, left untouched: %s" % ", ".join(blocked),
                           results)


def approve(local_dir: Path, wiki_dir: Path, projects_dir: Path, cid: str, body_file: Path,
            line: Optional[str], state: State, dry_run: bool,
            claude_dir: Path = Path.home() / ".claude") -> List[WriteResult]:
    """Turn a candidate into a page (and deploy it, for `projects`). Returns every WriteResult."""
    cand = candidates.load(local_dir, cid)
    slug = candidates.slug_of(cid)
    body = Path(body_file).read_text(encoding="utf-8")
    line = line or cand.get("line")
    writes: List[Write] = []
    status = "approved"
    if cand.get("layer") == "wiki":
        page = Path(wiki_dir) / str(cand.get("type")) / ("%s.md" % slug)
        meta = _page_meta(cand, status, line, _current_meta(page))
        writes.append(Write(page, frontmatter.dump(meta, body)))
        writes.append(_index_write(Path(wiki_dir) / "index.md", slug, meta, body, True, topics.WIKI_TOPICS))
    elif cand.get("layer") == "projects":
        if not cand.get("key"):
            raise ValueError("projects candidate %s has no key" % cid)
        project = Path(projects_dir) / str(cand.get("key"))
        index = project / "index.md"
        index_meta = frontmatter.parse(deploy.read_text(index) or "")[0]
        deploy_root, single_app = index_meta.get("deploy_root"), bool(index_meta.get("single_app"))
        local_page = project / ("%s.md" % slug)
        current = _current_meta(local_page)
        if cand.get("managed_by") == "repo":
            pass  # the repo owns this rule; nothing is deployed
        elif not deploy_root:
            status = "approved-undeployed"
            meta = _page_meta(cand, status, line, current)
            writes.append(Write(local_page, frontmatter.dump(meta, body)))
        else:
            root = deploy.check_deploy_root(deploy_root, single_app)
            meta = _page_meta(cand, status, line, current)
            planned, paths, kind, digest = _deploy_plan(cand, slug, root, meta, body, line,
                                                        claude_dir, single_app)
            writes += planned
            local_meta = dict(meta, line=line, deploy_path=paths, primary_kind=kind,
                              deployed_hash=digest)
            writes.append(Write(local_page, frontmatter.dump(local_meta, "")))
        if cand.get("managed_by") != "repo":
            writes.append(_index_write(index, slug, meta, body, False,
                                       projects.topic_order(str(deploy_root)) if deploy_root else ()))
    else:
        raise ValueError("candidate %s has unknown layer %r" % (cid, cand.get("layer")))
    results = execute(writes, state, dry_run)
    if not dry_run:
        cand["status"] = status
        if line and (cand.get("always") or cand.get("pre_read")):
            cand["line"] = line  # the bundle is the source: a later approval without --line reads it
        for mark in ("reapprove", "main_changed", "main_conflict"):
            cand.pop(mark, None)
        cand["updated"] = candidates.today()
        candidates.save(local_dir, cand)
    return results
