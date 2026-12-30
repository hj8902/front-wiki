"""Give a project page a new slug (`candidates.py rename`).

A page's file name and its `[[slug]]` links come from the slug the bundle was born with. When
the claim is later corrected against the code, the title and body change but the slug keeps
saying the old claim. `rename` moves everything that carries the slug: the bundle and its
approve bodies, the local meta, the deployed rules/doc files and index line, and the
`[[old]]` links in other bundles' bodies (approved project pages among them are re-approved so
their deployed text follows).

Project pages only, and not `always`/`pre_read` ones (their instruction-file line carries the
slug too; retitle those by hand). Nothing is written when a deployed file was edited since
our last write.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import List, Optional, Tuple

from fwlib import approve, candidates, deploy, docs, frontmatter, projects
from fwlib.deploy import WriteResult
from fwlib.state import State

BODIES_DIR = "bodies"
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class RenameError(ValueError):
    """The rename cannot be done; nothing was written."""


def _bodies(local_dir: Path, cid: str) -> List[Path]:
    folder = Path(local_dir) / BODIES_DIR
    return [p for p in (folder / ("%s.md" % cid), folder / ("%s.repo.md" % cid)) if p.exists()]


def _linking_bodies(local_dir: Path, old: str, skip: str) -> List[Tuple[str, Path]]:
    """(bundle id, approve body) for every other bundle whose body links `[[old]]`."""
    out = []
    for path in sorted((Path(local_dir) / BODIES_DIR).glob("c-*.md")):
        if path.name.endswith(".repo.md") or path.stem == skip:
            continue
        if "[[%s]]" % old in path.read_text(encoding="utf-8"):
            out.append((path.stem, path))
    return out


def rename(local_dir: Path, wiki_dir: Path, projects_dir: Path, cid: str, new_slug: str,
           state: State, dry_run: bool, claude_dir: Path = Path.home() / ".claude"
           ) -> Tuple[str, List[WriteResult]]:
    """Rename bundle `cid`'s slug to `new_slug`. Returns (new id, results).

    Results: `deleted` for each old file, `moved` for the bundle and bodies, then what
    re-approving the page (and every page that linked to it) wrote. A dry run returns the
    plan (`deleted`/`moved`/`relinked` lines) and writes nothing. Raises RenameError before
    any write when the rename is not possible.
    """
    local_dir, projects_dir = Path(local_dir), Path(projects_dir)
    cand = candidates.load(local_dir, cid)
    old = candidates.slug_of(cid)
    if not _SLUG_RE.match(new_slug or "") or len(new_slug) > candidates.SLUG_MAX:
        raise RenameError("bad slug %r (lowercase words joined by hyphens)" % new_slug)
    if new_slug == old:
        raise RenameError("%s already has that slug" % cid)
    if cand.get("layer") != "projects":
        raise RenameError("%s is a %s bundle; only project pages can be renamed" % (
            cid, cand.get("layer")))
    if cand.get("always") or cand.get("pre_read"):
        raise RenameError("%s is always/pre_read: its instruction-file line carries the slug" % cid)
    if cand.get("status") not in candidates.APPROVED_STATUSES + candidates.OPEN_STATUSES:
        raise RenameError("%s is %s" % (cid, cand.get("status")))
    new_id = "c-%s-%s" % (cid.split("-")[1], new_slug)
    taken = candidates._page_slugs(wiki_dir, projects_dir) | {
        candidates.slug_of(m["id"]) for m in candidates.load_all(local_dir)}
    if new_slug in taken:
        raise RenameError("slug %r is already used by a bundle or a page" % new_slug)

    project = projects_dir / str(cand.get("key"))
    local_page = project / ("%s.md" % old)
    page_text = deploy.read_text(local_page)
    page_meta = frontmatter.parse(page_text)[0] if page_text is not None else {}
    deployed = [Path(os.path.expanduser(str(raw))) for raw in page_meta.get("deploy_path") or []]
    body = Path(local_dir) / BODIES_DIR / ("%s.md" % cid)
    if page_text is not None and not body.exists():
        raise RenameError("no approve body %s; the page cannot be re-approved" % body)
    for path in deployed:
        text = deploy.read_text(path)
        recorded = state.deploy_hashes.get(os.path.realpath(str(path)))
        if text is not None and recorded is not None and deploy._sha256(text) != recorded:
            raise RenameError("%s was edited since our last write; adopt or accept it first" % path)
    linking = _linking_bodies(local_dir, old, cid)

    results: List[WriteResult] = []
    results += [WriteResult("deleted", "", str(p)) for p in deployed if p.exists()]
    if page_text is not None:
        results.append(WriteResult("deleted", "", str(local_page)))
    results.append(WriteResult("moved", "", "%s -> %s" % (cid, new_id)))
    results += [WriteResult("relinked", "", str(path)) for _cid, path in linking]
    if dry_run:
        return new_id, results

    candidates._snapshot(local_dir)
    index_meta = frontmatter.parse(deploy.read_text(project / "index.md") or "")[0]
    root = index_meta.get("deploy_root")
    order = projects.topic_order(str(root)) if root else ()
    for path in deployed:
        if path.exists():
            deploy.guarded_delete(path, state, False)
    if root and deployed:
        index = docs.doc_index_path(Path(os.path.expanduser(str(root))))
        current = deploy.read_text(index)
        if current is not None:
            dropped = docs.index_with(current, old, None, True, order)
            if dropped != current:
                deploy.guarded_write(index, dropped, state, False)
    if page_text is not None:
        deploy.guarded_delete(local_page, state, False, check=False)
        local_index = project / "index.md"
        current = deploy.read_text(local_index)
        if current is not None:
            dropped = docs.index_with(current, old, None, False, order)
            if dropped != current:
                deploy.guarded_write(local_index, dropped, state, False)

    for path in _bodies(local_dir, cid):
        path.rename(path.with_name(path.name.replace(cid, new_id, 1)))
    moved = dict(cand, id=new_id, updated=candidates.today())
    if not moved.get("topic") and page_meta.get("topic"):
        moved["topic"] = page_meta["topic"]  # the page's topic lived only in the old meta
    candidates.save(local_dir, moved)
    candidates._cand_path(local_dir, cid).unlink()

    for _cid, path in linking:
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("[[%s]]" % old, "[[%s]]" % new_slug), encoding="utf-8")

    if page_text is not None:
        new_body = Path(local_dir) / BODIES_DIR / ("%s.md" % new_id)
        results += approve.approve(local_dir, wiki_dir, projects_dir, new_id, new_body, None,
                                   state, False, claude_dir=claude_dir)
    for other, path in linking:
        linked = candidates.load(local_dir, other)
        if linked.get("status") in candidates.APPROVED_STATUSES and linked.get("layer") == "projects":
            results += approve.approve(local_dir, wiki_dir, projects_dir, other, path,
                                       linked.get("line"), state, False, claude_dir=claude_dir)
    return new_id, results
