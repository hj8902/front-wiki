"""Sync approved pages to their deploy targets (`scripts/sync.py` is the CLI).

`run_global` owns the user-global layer: the marked block of `<claude_dir>/CLAUDE.md`
(rebuilt deterministically from approved `wiki/` pages with `always`, approved `projects/`
metas with `pre_read`, and the `wiki-index` line telling the agent to run `scripts/ask.py`
first; the topic index is named there for browsing, not read whole, since its size grows
with the page count while ask.py's answer stays five lines),
`<claude_dir>/rules/fw-<slug>.md` for approved `wiki/` pages with `scope.paths`, and
`<claude_dir>/wiki/<type>/<slug>.md` + `<claude_dir>/wiki/index.md` for every approved
`wiki/` page (the whole page, frontmatter kept, a generated marker below it). Files under
`<claude_dir>/wiki/` that no approved page owns any more are deleted (guarded).

`run_project` re-checks what `approve` deployed into a project repo, re-renders each
deployed rules/doc file from its local meta (so a frontmatter change such as `topic` reaches
the repo), regenerates `docs/ai-context/index.md` by topic and keeps the `ai-context-index`
line in the deploy root's instruction-file block (not for `single_app` keys, whose root is
the repo root). `run_global` checks every limit before anything is written.
"""
from __future__ import annotations

import datetime
import glob
import hashlib
import os
import re
from pathlib import Path
from typing import Iterator, List, Optional, Sequence, Tuple

from fwlib import approve, deploy, docs, frontmatter, projects, topics
from fwlib.deploy import LimitError, WriteResult
from fwlib.state import State

TAG = " <!-- fw:%s -->"
TAG_MARK = "<!-- fw:"
_TAG_RE = re.compile(r" <!-- fw:(.+?) -->$")
BLOCK_FILES = ("CLAUDE.md", "AGENTS.md")  # deploy targets that are instruction-file blocks
INDEX_FILE = "index.md"
DEPLOY_STATUSES = ("approved", "deprecated")  # statuses that own deploy targets
DEFAULT_CLAUDE_DIR = Path.home() / ".claude"
STALE_DAYS = 180     # cleanup candidate: no new evidence for longer than this
CROWDED_PAGES = 40   # above this many pages, the CROWDED_LIST oldest are listed too
CROWDED_LIST = 10
WIKI_OUT_DIR = "wiki"  # `<claude_dir>/wiki/`: every approved wiki page and its topic index
WIKI_INDEX_SLUG = "wiki-index"
_ASK = str(Path(__file__).resolve().parents[1] / "ask.py").replace(str(Path.home()), "~", 1)  # of this checkout
WIKI_INDEX_LINE = ("설계·판단·질문 전에 `python3 -I %s "
                   "\"<질문>\" [--key <레포-앱>]`를 돌려 상위 쪽을 연다 (주제별 목차: `~/.claude/wiki/index.md`)." % _ASK)
AI_CONTEXT_INDEX_SLUG = "ai-context-index"
AI_CONTEXT_INDEX_LINE = "설계·판단·질문 전에 `docs/ai-context/index.md`를 읽는다."
WIKI_OUT_PREAMBLE = (
    "# 엔지니어링 위키 목차\n\n"
    "회사 무관 판단·설계·구현 지식. 설계·판단·질문 전에 주제 섹션을 훑고 해당 쪽을 연다.\n"
    "질문 한 줄로 찾으려면: `python3 -I %s \"<질문>\"`" % _ASK)


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _read_page(path: Path) -> Tuple[dict, str]:
    return frontmatter.parse(deploy.read_text(path) or "")


def _wiki_pages(wiki_dir: Path) -> List[Tuple[str, str, dict, str]]:
    """(slug, rel, meta, body) for every `wiki/**/*.md` but `index.md`, sorted by slug.

    `rel` is the page's posix path relative to `wiki/`. Two approved or deprecated pages
    sharing a slug would fight over the same targets, so that raises ValueError naming both.
    """
    wiki_dir = Path(wiki_dir)
    pages, seen = [], {}
    for path in sorted(wiki_dir.rglob("*.md")):
        if path.name == INDEX_FILE:
            continue
        meta, body = _read_page(path)
        rel = path.relative_to(wiki_dir)
        if meta.get("status") in DEPLOY_STATUSES:
            if path.stem in seen:
                raise ValueError("duplicate wiki slug %r: %s and %s"
                                 % (path.stem, seen[path.stem], path))
            seen[path.stem] = path
        pages.append((path.stem, rel.as_posix(), meta, body))
    return sorted(pages, key=lambda p: (p[0], p[1]))


def _deploy_root(project: Path) -> Optional[Path]:
    root = _read_page(project / INDEX_FILE)[0].get("deploy_root")
    return Path(os.path.expanduser(str(root))) if root else None


def _project_metas(project: Path) -> Iterator[Tuple[str, Path, dict, str]]:
    """(slug, path, meta, body) for every page meta of one `projects/<key>/`, sorted by slug."""
    for path in sorted(project.glob("*.md")):
        if path.name != INDEX_FILE:
            meta, body = _read_page(path)
            yield path.stem, path, meta, body


def _paths(meta: dict) -> List[str]:
    scope = meta.get("scope") or {}
    return list(scope.get("paths") or []) if isinstance(scope, dict) else []


def _page_line(slug: str, meta: dict, body: str) -> str:
    line = meta.get("line") or docs.summary(body)
    if not line or line == "-":
        raise ValueError("wiki page %s is always: true but has no line and no ## 요지" % slug)
    return str(line)


def _slug_of_line(line: str) -> Optional[str]:
    match = _TAG_RE.search(line)
    return match.group(1) if match else None


def global_block_lines(wiki_dir: Path, projects_dir: Path, claude_md: Path) -> List[str]:
    """The block rebuilt in a stable order (same order `approve` produces).

    Untagged lines already in the block first, then tagged lines already present in their
    current order (text refreshed, dropped when no longer wanted), then new tagged lines
    (`always` wiki pages and pre_read project guards) sorted by slug;
    a new `wiki-index` line comes before them.
    """
    current = deploy.block_lines(claude_md)
    kept = [l for l in current if TAG_MARK not in l]
    pages = _wiki_pages(wiki_dir)
    wanted = [(WIKI_INDEX_SLUG, WIKI_INDEX_LINE + TAG % WIKI_INDEX_SLUG)] if any(
        meta.get("status") == "approved" for _s, _r, meta, _b in pages) else []
    wanted += [(slug, _page_line(slug, meta, body) + TAG % slug)
               for slug, _rel, meta, body in pages
               if meta.get("status") == "approved" and meta.get("always")]
    for project in sorted(p for p in Path(projects_dir).glob("*") if p.is_dir()):
        root = _deploy_root(project)
        for slug, _path, meta, _body in _project_metas(project):
            if root and meta.get("status") == "approved" and meta.get("pre_read") and meta.get("line"):
                wanted.append((slug, "%s 작업 시: %s%s" % (approve.repo_rel(root), meta["line"],
                                                          TAG % slug)))
    ordered, done = [], set()
    for line in current:
        slug = _slug_of_line(line) if TAG_MARK in line else None
        if slug is not None and slug not in done:
            done.add(slug)
            ordered += [l for s, l in wanted if s == slug]
    ordered += [l for _s, l in sorted((p for p in wanted if p[0] not in done),
                                      key=lambda p: (p[0] != WIKI_INDEX_SLUG, p[0]))]
    return kept + ordered


def _rules_content(rel: str, meta: dict, body: str) -> str:
    return deploy.rules_file_content("wiki/%s" % rel, meta,
                                     approve.sections(body, approve.RULES_SECTIONS))


def wiki_out_content(rel: str, meta: dict, body: str) -> str:
    """A page as deployed to `<claude_dir>/wiki/`: frontmatter kept, generated marker below."""
    return frontmatter.dump(meta, deploy.generated_marker("wiki/%s" % rel) + "\n\n" + body)


def wiki_out_writes(wiki_dir: Path, claude_dir: Path) -> Tuple[List[Tuple[Path, str]], List[Path]]:
    """([(path, content)] to write under `<claude_dir>/wiki/`, [paths] there to delete).

    Every approved page goes to `wiki/<type>/<slug>.md`; `wiki/index.md` is the topic index
    (`WIKI_OUT_PREAMBLE`). Any other `*.md` under `<claude_dir>/wiki/` is stale and deleted.
    """
    out = Path(claude_dir) / WIKI_OUT_DIR
    writes = []
    for slug, rel, meta, body in _wiki_pages(wiki_dir):
        if meta.get("status") == "approved":
            writes.append((out / str(meta.get("type")) / ("%s.md" % slug),
                           wiki_out_content(rel, meta, body)))
    if writes:
        entries = [docs.index_entry(slug, meta, body) for slug, _rel, meta, body in _wiki_pages(wiki_dir)
                   if meta.get("status") == "approved"]
        writes.append((out / INDEX_FILE, docs.render_index(WIKI_OUT_PREAMBLE, entries, True, topics.WIKI_TOPICS)))
    wanted = {os.path.realpath(str(path)) for path, _content in writes}
    deletes = [path for path in sorted(out.rglob("*.md")) if out.is_dir()
               and os.path.realpath(str(path)) not in wanted]
    return writes, deletes


def run_global(wiki_dir: Path, projects_dir: Path, claude_dir: Path, state: State,
               dry_run: bool) -> List[WriteResult]:
    """Deploy approved `wiki/` pages (and pre_read guards) to the user-global layer.

    Raises LimitError (block over 15 lines, a rules body over 15, rules total over 150)
    before writing anything.
    """
    claude_dir = Path(claude_dir)
    rules_dir = claude_dir / "rules"
    claude_md = claude_dir / "CLAUDE.md"
    pages = _wiki_pages(wiki_dir)

    writes = []
    for slug, rel, meta, body in pages:
        if meta.get("status") == "approved" and _paths(meta):
            path = rules_dir / ("%s%s.md" % (deploy.RULES_PREFIX, slug))
            writes.append((path, _rules_content(rel, meta, body)))
    deletes = []
    for slug, _rel, meta, _body in pages:
        path = rules_dir / ("%s%s.md" % (deploy.RULES_PREFIX, slug))
        if meta.get("status") == "deprecated" and path.exists():
            deletes.append((path, deploy.guarded_delete(path, state, True).status == "deleted"))
    page_writes, page_deletes = wiki_out_writes(wiki_dir, claude_dir)

    total = deploy.rules_total_lines(rules_dir)
    for path, content in writes:
        existing = deploy.read_text(path)
        total += deploy.rules_body_lines(content) - (
            deploy.rules_body_lines(existing) if existing is not None else 0)
    total -= sum(deploy.rules_body_lines(deploy.read_text(path)) for path, ok in deletes if ok)
    if total > approve.RULES_TOTAL_LIMIT:
        raise approve.BudgetError("rules total would be %d lines in %s, limit is %d"
                                  % (total, rules_dir, approve.RULES_TOTAL_LIMIT))

    lines = global_block_lines(wiki_dir, projects_dir, claude_md)
    has_block = deploy.has_block(deploy.read_text(claude_md) or "")
    write_block = bool(lines or has_block)
    if write_block:
        deploy.update_block(claude_md, lines, approve.GLOBAL_BLOCK_LIMIT)  # limit check first

    results = [deploy.guarded_write(path, content, state, dry_run) for path, content in writes]
    results += [deploy.guarded_delete(path, state, dry_run) for path, _ok in deletes]
    results += [deploy.guarded_write(path, content, state, dry_run) for path, content in page_writes]
    results += [deploy.guarded_delete(path, state, dry_run) for path in page_deletes]
    if write_block:
        results.append(deploy.guarded_block_write(claude_md, lines, approve.GLOBAL_BLOCK_LIMIT,
                                                  state, dry_run))
    return results


def _drop_block_line(path: Path, slug: str, state: State, dry_run: bool) -> List[WriteResult]:
    existing = deploy.block_lines(path)
    kept = [l for l in existing if not l.endswith(TAG % slug)]
    if len(kept) == len(existing):
        return []
    return [deploy.guarded_block_write(path, kept, len(existing), state, dry_run)]


def _is_block_target(meta: dict, index: int, path: Path) -> bool:
    if index == 0 and meta.get("primary_kind"):
        return meta["primary_kind"] == "block"
    return path.name in BLOCK_FILES


def _tagged_line(path: Path, slug: str) -> Optional[str]:
    tag = TAG % slug
    return next((l for l in deploy.block_lines(path) if l.endswith(tag)), None)


def _guard_prefix(root: Optional[Path]) -> Optional[str]:
    return "%s 작업 시: " % approve.repo_rel(Path(root)) if root else None


def meta_block_lines(slug: str, meta: dict, root: Optional[Path]) -> List[str]:
    """Tagged block lines `approve` may have written for a project meta: the project block form
    and (pre_read) the user-global guard form. [] when the meta has no `line`."""
    line = meta.get("line")
    if not line:
        return []
    out = [approve.tagged(slug, str(line))]
    prefix = _guard_prefix(root)
    if prefix:
        out.append(approve.tagged(slug, prefix + str(line)))
    return out


def written_block_lines(wiki_dir: Optional[Path], projects_dir: Optional[Path]) -> dict:
    """slug -> every tagged block line our records say we wrote (wiki `always` pages, project
    metas with a `line`), for pages in a deploy-owning status."""
    expected: dict = {WIKI_INDEX_SLUG: [WIKI_INDEX_LINE + TAG % WIKI_INDEX_SLUG],
                      AI_CONTEXT_INDEX_SLUG: [AI_CONTEXT_INDEX_LINE + TAG % AI_CONTEXT_INDEX_SLUG]}
    if wiki_dir is not None and Path(wiki_dir).is_dir():
        for slug, _rel, meta, body in _wiki_pages(wiki_dir):
            if meta.get("status") in DEPLOY_STATUSES and meta.get("always"):
                expected.setdefault(slug, []).append(_page_line(slug, meta, body) + TAG % slug)
    if projects_dir is not None and Path(projects_dir).is_dir():
        for project in sorted(p for p in Path(projects_dir).glob("*") if p.is_dir()):
            root = _deploy_root(project)
            for slug, _path, meta, _body in _project_metas(project):
                if meta.get("status") in DEPLOY_STATUSES:
                    expected.setdefault(slug, []).extend(meta_block_lines(slug, meta, root))
    return expected


def foreign_edits(path: Path, skip: Tuple[str, ...], wiki_dir: Optional[Path],
                  projects_dir: Optional[Path]) -> List[str]:
    """Slugs (not in `skip`) whose tagged line in the block of `path` is not what we wrote."""
    expected = written_block_lines(wiki_dir, projects_dir)
    bad = []
    for line in deploy.block_lines(path):
        slug = _slug_of_line(line)
        if slug is not None and slug not in skip and line not in expected.get(slug, []):
            bad.append(slug)
    return bad


def _check_target(meta: dict, slug: str, index: int, path: Path, text: str,
                  root: Optional[Path] = None) -> str:
    """Status of one existing deploy target of an approved project page.

    Block target: the tagged line gone -> `missing`; a block primary whose line hash differs
    from `deployed_hash`, or a line that differs from what the meta's `line` says we wrote
    -> `blocked`.
    """
    if _is_block_target(meta, index, path):
        line = _tagged_line(path, slug)
        if line is None:
            return "missing"
        if index == 0 and meta.get("primary_kind") == "block" and _sha256(line) != meta.get(
                "deployed_hash"):
            return "blocked"
        expected = meta_block_lines(slug, meta, root)
        if expected and line not in expected:
            return "blocked"
        return "unchanged"
    if index == 0 and _sha256(text) != meta.get("deployed_hash"):
        return "blocked"
    return "unchanged"


LOCAL_ONLY_FIELDS = ("deploy_path", "primary_kind", "deployed_hash")


def deployed_meta(meta: dict) -> dict:
    """The frontmatter a deployed rules/doc file carries, from the page's local meta (the
    bookkeeping fields dropped; `line` kept only for always/pre_read pages, as `approve` writes it)."""
    out = {k: v for k, v in meta.items() if k not in LOCAL_ONLY_FIELDS}
    if not (meta.get("always") or meta.get("pre_read")):
        out.pop("line", None)
    return out


def _is_rules_file(path: Path) -> bool:
    return path.name.startswith(deploy.RULES_PREFIX) and path.parent.name == "rules"


def rendered_target(key: str, slug: str, meta: dict, path: Path, text: str) -> str:
    """`text` of a deployed rules/doc file re-rendered from the current local meta (body kept)."""
    body = deploy.deployed_page(text)[1]
    if _is_rules_file(path):
        return deploy.rules_file_content("projects/%s/%s.md" % (key, slug), deployed_meta(meta), body)
    return frontmatter.dump(deployed_meta(meta), body)


def _doc_index_result(root: Path, project: Path, state: State, dry_run: bool) -> Optional[WriteResult]:
    """Regenerate `docs/ai-context/index.md` (topic sections) from the approved metas that
    deployed a doc, keeping other lines whose doc file is there; None when there is nothing to list and no index."""
    index = docs.doc_index_path(root)
    current = deploy.read_text(index)
    entries = []
    for slug, _path, meta, body in _project_metas(project):
        if meta.get("status") != "approved":
            continue
        if any(docs.DOCS_DIR.as_posix() in str(raw) for raw in meta.get("deploy_path") or []):
            entries.append(docs.index_entry(slug, meta, project_body(meta, body)))
    if current is None and not entries:
        return None
    preamble, kept = docs.parse_index(current)
    slugs = {e.slug for e in entries}  # a line whose page file is gone is dropped
    kept = [e for e in kept if e.slug not in slugs
            and (e.type not in docs.DOC_TYPES or docs.doc_path(root, e.type, e.slug).exists())]
    content = docs.render_index(preamble or docs.DOC_INDEX_PREAMBLE, kept + entries, True,
                                projects.topic_order(root))
    return deploy.guarded_write(index, content, state, dry_run)


def _index_line_result(root: Path, want: bool, state: State, dry_run: bool) -> Optional[WriteResult]:
    """Keep (or drop) the `ai-context-index` line in the deploy root's instruction block."""
    instruction = deploy.resolve_instruction_file(root)
    current = deploy.block_lines(instruction)
    if want:
        lines = approve.block_with(current, AI_CONTEXT_INDEX_SLUG, AI_CONTEXT_INDEX_LINE)
    else:
        lines = [l for l in current if not l.endswith(TAG % AI_CONTEXT_INDEX_SLUG)]
    if lines == current:
        return None  # (a missing instruction file has no lines, so a wanted line always differs)
    deploy.update_block(instruction, lines, approve.PROJECT_BLOCK_LIMIT)  # limit check first
    return deploy.guarded_block_write(instruction, lines, approve.PROJECT_BLOCK_LIMIT, state, dry_run)


def _deprecated_in_repo(meta: dict, deployed: List[Path]) -> List[str]:
    """Realpaths of deployed rules/doc files whose frontmatter says `status: deprecated`."""
    hits = []
    for i, path in enumerate(deployed):
        text = deploy.read_text(path)
        if text is None or _is_block_target(meta, i, path):
            continue
        if deploy.deployed_page(text)[0].get("status") == "deprecated":
            hits.append(os.path.realpath(str(path)))
    return hits


def _retract(root: Path, slug: str, meta: dict, state: State, dry_run: bool, claude_dir: Path,
             unguarded: Tuple[str, ...] = ()) -> List[WriteResult]:
    results = docs.remove_deprecated(root, slug, state, dry_run, unguarded=unguarded)
    if meta.get("pre_read"):
        results += _drop_block_line(Path(claude_dir) / "CLAUDE.md", slug, state, dry_run)
    return results


def run_project(key: str, wiki_dir: Path, projects_dir: Path, state: State, dry_run: bool,
                claude_dir: Path = DEFAULT_CLAUDE_DIR) -> List[WriteResult]:
    """Re-check what `approve` deployed for `projects/<key>/`; retract deprecated pages.

    Deployed file gone (or, for an instruction-file block, the page's tagged line gone) ->
    `missing` and the meta goes back to `approved-undeployed`; primary rules/doc file's hash,
    or a block primary's tagged line hash, differs from `deployed_hash` -> `blocked`.
    A page is deprecated by `status: deprecated` in its local meta or in
    a deployed rules/doc file: it is retracted (that file's hash check skipped) and the meta
    gets `status: deprecated`.
    """
    project = Path(projects_dir) / key
    if not (project / INDEX_FILE).exists():
        raise ValueError("unknown project key %r (no %s)" % (key, project / INDEX_FILE))
    root = _deploy_root(project)
    if root is None:
        return []
    single_app = bool(_read_page(project / INDEX_FILE)[0].get("single_app"))
    root = deploy.check_deploy_root(root, single_app)
    results: List[WriteResult] = []
    for slug, meta_path, meta, body in _project_metas(project):
        status = meta.get("status")
        if status == "deprecated":
            results += _retract(root, slug, meta, state, dry_run, claude_dir)
        elif status == "approved":
            deployed = meta.get("deploy_path") or []
            if not isinstance(deployed, list):
                raise ValueError("%s: deploy_path must be a list, got %r" % (meta_path, deployed))
            paths = [Path(os.path.expanduser(str(raw))) for raw in deployed]
            unguarded = _deprecated_in_repo(meta, paths)
            if unguarded:
                results += _retract(root, slug, meta, state, dry_run, claude_dir,
                                    unguarded=tuple(unguarded))
                results.append(deploy.guarded_write(
                    meta_path, frontmatter.dump(dict(meta, status="deprecated"), body),
                    state, dry_run))
                continue
            missing, new_hash = False, None
            for i, path in enumerate(paths):
                text = deploy.read_text(path)
                status = "missing" if text is None else _check_target(meta, slug, i, path, text,
                                                                      root)
                if status == "unchanged" and not _is_block_target(meta, i, path):
                    try:
                        content = rendered_target(key, slug, meta, path, text)
                    except (LimitError, ValueError):
                        content = text  # not renderable from this meta (hand-made file): keep it
                    if content != text:  # the local meta changed (e.g. topic): re-render in place
                        result = deploy.guarded_write(path, content, state, dry_run)
                        results.append(result)
                        if i == 0 and result.status == "updated":
                            new_hash = _sha256(content)
                        continue
                results.append(WriteResult(status, "", str(path)))
                missing = missing or status == "missing"
            if missing:
                meta = dict(meta, status="approved-undeployed")
                results.append(deploy.guarded_write(meta_path, frontmatter.dump(meta, body),
                                                    state, dry_run))
            elif new_hash:
                results.append(deploy.guarded_write(
                    meta_path, frontmatter.dump(dict(meta, deployed_hash=new_hash), body),
                    state, dry_run))
    index_result = _doc_index_result(root, project, state, dry_run)
    if index_result is not None:
        results.append(index_result)
    if not single_app:
        has_docs = any(meta.get("status") == "approved" and any(
            docs.DOCS_DIR.as_posix() in str(raw) for raw in meta.get("deploy_path") or [])
            for _slug, _path, meta, _body in _project_metas(project))
        line_result = _index_line_result(root, has_docs, state, dry_run)
        if line_result is not None:
            results.append(line_result)
    return results


LISTED_STATUSES = ("approved", "approved-undeployed")  # statuses an index lists
WIKI_INDEX_TITLE = "# 엔지니어링 위키 목차"


def project_body(meta: dict, body: str) -> str:
    """The page body behind a project meta: its own body, else the deployed doc's (the meta of
    a deployed page holds frontmatter only; the body lives in `docs/ai-context/`)."""
    if body.strip():
        return body
    for raw in meta.get("deploy_path") or []:
        path = Path(os.path.expanduser(str(raw)))
        if docs.DOCS_DIR.as_posix() in path.as_posix() and path.suffix == ".md":
            text = deploy.read_text(path)
            if text is not None:
                return deploy.deployed_page(text)[1]
    return ""


def wiki_index_entries(wiki_dir: Path) -> List[docs.IndexEntry]:
    return [docs.index_entry(slug, meta, body) for slug, _rel, meta, body in _wiki_pages(wiki_dir)
            if meta.get("status") in LISTED_STATUSES]


def project_index_entries(project: Path) -> List[docs.IndexEntry]:
    return [docs.index_entry(slug, meta, project_body(meta, body))
            for slug, _path, meta, body in _project_metas(project)
            if meta.get("status") in LISTED_STATUSES]


def local_topic_order(index: Path) -> Tuple[str, ...]:
    """The topic order of the project whose local `projects/<key>/index.md` is `index`."""
    text = deploy.read_text(index)
    root = frontmatter.parse(text)[0].get("deploy_root") if text else None
    return projects.topic_order(str(root)) if root else ()


def _rebuild_index(path: Path, entries: List[docs.IndexEntry], typed: bool,
                   order: Sequence[str], default_preamble: str, state: State, dry_run: bool) -> WriteResult:
    current = deploy.read_text(path)
    preamble = docs.parse_index(current)[0] if current is not None else ""
    content = docs.render_index(preamble or default_preamble, entries, typed, order)
    if current is not None and current != content:
        record_current(state, path)  # a rebuild takes the index as it is, then regenerates it
    return deploy.guarded_write(path, content, state, dry_run)  # (dry-run state is never saved)


def rebuild_indexes(wiki_dir: Path, projects_dir: Path, state: State,
                    dry_run: bool) -> List[WriteResult]:
    """Regenerate `wiki/index.md` and every `projects/<key>/index.md` from the page files.

    Preambles (title, a project's `deploy_root` frontmatter) are kept; the current index is
    taken as ours first, so a hand edit never blocks a rebuild. Use after editing `topic:`
    by hand.
    """
    results = [_rebuild_index(Path(wiki_dir) / INDEX_FILE, wiki_index_entries(wiki_dir), True,
                              topics.WIKI_TOPICS, WIKI_INDEX_TITLE, state, dry_run)]
    for project in sorted(p for p in Path(projects_dir).glob("*") if p.is_dir()):
        results.append(rebuild_project_index(project, state, dry_run))
    return results


def rebuild_project_index(project: Path, state: State, dry_run: bool) -> WriteResult:
    return _rebuild_index(project / INDEX_FILE, project_index_entries(project), False,
                          local_topic_order(project / INDEX_FILE), "", state, dry_run)


def _last_date(meta: dict) -> Optional[datetime.date]:
    evidence = meta.get("evidence")
    last = evidence.get("last") if isinstance(evidence, dict) else None
    try:
        return datetime.date.fromisoformat(str(last)) if last else None
    except ValueError:
        return None


def project_summary(key: str, projects_dir: Path,
                    today: Optional[datetime.date] = None) -> List[str]:
    """Report lines for `projects/<key>/`: page counts by type, then cleanup candidates.

    Pages are the metas that are not `deprecated`. Cleanup candidates: pages whose
    `evidence.last` is more than STALE_DAYS before `today` (or missing), plus, when there are
    more than CROWDED_PAGES pages, the CROWDED_LIST oldest; oldest first. Nothing is written.
    """
    today = today or datetime.date.today()
    pages = []
    for slug, _path, meta, _body in _project_metas(Path(projects_dir) / key):
        if meta.get("status") != "deprecated":
            pages.append((_last_date(meta), str(meta.get("type")), slug))
    counts = " ".join("%s=%d" % (t, sum(1 for p in pages if p[1] == t)) for t in docs.DOC_TYPES)
    ordered = sorted(pages, key=lambda p: (p[0] or datetime.date.min, p[1], p[2]))
    picked = [p for p in ordered if p[0] is None or (today - p[0]).days > STALE_DAYS]
    if len(pages) > CROWDED_PAGES:
        picked = [p for p in ordered if p in picked or p in ordered[:CROWDED_LIST]]
    lines = ["pages=%d (%s)" % (len(pages), counts)]
    if not picked:
        return lines + ["cleanup candidates: none"]
    return lines + ["cleanup candidates:"] + [
        "  %s/%s last=%s" % (t, slug, last.isoformat() if last else "-") for last, t, slug in picked]


def stale_paths(key: str, projects_dir: Path) -> List[str]:
    """`<slug>: <glob>` for every `scope.paths` glob of an approved page that matches nothing
    under the project's deploy root. Such a rule never loads: the folder it names was moved
    or renamed after the page was written. Empty when the key has no deploy root on disk."""
    project = Path(projects_dir) / key
    root = _deploy_root(project) if (project / INDEX_FILE).exists() else None
    if root is None or not root.is_dir():
        return []
    out = []
    for slug, _path, meta, _body in _project_metas(project):
        if meta.get("status") != "approved":
            continue
        scope = meta.get("scope") if isinstance(meta.get("scope"), dict) else {}
        for pattern in scope.get("paths") or []:
            hits = glob.glob(os.path.join(str(root), str(pattern)), recursive=True)
            # a trailing `**` yields its base folder even when that folder does not exist
            if not any(os.path.exists(hit) for hit in hits):
                out.append("%s: %s" % (slug, pattern))
    return out


_LINK_RE = re.compile(r"\[\[([^\]\n]+)\]\]")


def dangling_links(key: str, projects_dir: Path) -> List[str]:
    """`<slug>: [[target]]` for every wiki link in a deployed page of the key whose target is
    not a deployed page of the same key. The repo holds only this key's pages, so a link to a
    user-global wiki page or to an undeployed page leads nowhere for whoever reads it there."""
    project = Path(projects_dir) / key
    root = _deploy_root(project) if (project / INDEX_FILE).exists() else None
    if root is None or not root.is_dir():
        return []
    pages = []
    for slug, _path, meta, body in _project_metas(project):
        if meta.get("status") != "approved":
            continue
        doc = docs.doc_path(root, str(meta.get("type")), slug)
        if doc.exists():
            pages.append((slug, frontmatter.parse(doc.read_text(encoding="utf-8"))[1]))
    known = {slug for slug, _ in pages}
    out = []
    for slug, body in pages:
        for target in _LINK_RE.findall(body):
            if target.split("/")[-1] not in known:
                out.append("%s: [[%s]]" % (slug, target))
    return out


def project_limits(key: str, projects_dir: Path) -> List[str]:
    """Limit violations currently in the project's repo (block and rules total)."""
    root = _deploy_root(Path(projects_dir) / key)
    if root is None:
        return []
    problems = []
    instruction = deploy.resolve_instruction_file(root)
    lines = len(deploy.block_lines(instruction))
    if lines > approve.PROJECT_BLOCK_LIMIT:
        problems.append("block in %s has %d lines, limit is %d"
                        % (instruction, lines, approve.PROJECT_BLOCK_LIMIT))
    rules_dir = root / ".claude" / "rules"
    total = deploy.rules_total_lines(rules_dir)
    if total > approve.RULES_TOTAL_LIMIT:
        problems.append("rules total in %s is %d lines, limit is %d"
                        % (rules_dir, total, approve.RULES_TOTAL_LIMIT))
    return problems


def record_current(state: State, path: Path) -> str:
    """Record the current content of a deployed file as ours in `state`; returns its hash.

    For a file with a marked block, the block's current lines are recorded too (block guard).
    """
    text = deploy.read_text(path)
    if text is None:
        raise FileNotFoundError("no such file: %s" % path)
    digest = _sha256(text)
    state.deploy_hashes[os.path.realpath(str(path))] = digest
    if deploy.has_block(text):
        state.deploy_hashes[deploy.block_key(path)] = deploy.block_hash(deploy.block_lines(path))
    return digest


def _line_text(tagged: str, slug: str, root: Optional[Path]) -> str:
    """The meta `line` behind a tagged block line (tag and user-global guard prefix removed)."""
    text = tagged[:-len(TAG % slug)]
    prefix = _guard_prefix(root)
    return text[len(prefix):] if prefix and text.startswith(prefix) else text


def accept(state: State, path: Path, projects_dir: Optional[Path] = None) -> None:
    """Take the current content of a deployed file as ours (record its hash).

    For a file with a marked block, the block's current lines are recorded too (block guard).
    Also updates the `projects/*/*.md` metas: `deployed_hash` of the meta whose primary deploy
    path it is (for a block primary: the hash of the page's tagged line as it is now), and,
    for a block, the `line` of every meta that deployed a tagged line into it.
    """
    path = Path(path)
    digest = record_current(state, path)
    real = os.path.realpath(str(path))
    if projects_dir is None:
        return
    is_block = deploy.has_block(deploy.read_text(path) or "")
    for project in sorted(p for p in Path(projects_dir).glob("*") if p.is_dir()):
        root = _deploy_root(project)
        for slug, meta_path, meta, body in _project_metas(project):
            deployed = [os.path.realpath(os.path.expanduser(str(raw)))
                        for raw in meta.get("deploy_path") or []]
            if real not in deployed:
                continue
            tagged = _tagged_line(path, slug) if is_block else None
            new = dict(meta)
            if tagged is not None and meta.get("line"):
                new["line"] = _line_text(tagged, slug, root)
            if deployed[0] == real:
                if meta.get("primary_kind") == "block":
                    if tagged is None:
                        continue  # the page's line is gone; nothing to accept for it
                    new["deployed_hash"] = _sha256(tagged)
                else:
                    new["deployed_hash"] = digest
            if new == meta:
                continue
            result = deploy.guarded_write(meta_path, frontmatter.dump(new, body), state, False)
            if result.status == "blocked":
                raise ValueError("%s was edited since our last write" % meta_path)
