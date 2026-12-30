"""Approved pages as `digest` sees them: `page:<layer>/<key-or-type>/<slug>` references.

A wiki page is `page:wiki/<type>/<slug>` (`wiki/<type>/<slug>.md`); a project page is
`page:projects/<key>/<slug>` (`projects/<key>/<slug>.md`, a meta file). Pages are listed from
the rows of `wiki/index.md` and `projects/*/index.md` and from the page files themselves (a
hand-written page needs no index row). Only `approved`/`approved-undeployed` pages may be
matched (`MATCHABLE`). Read only.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

from fwlib import docs, frontmatter

PAGE_PREFIX = "page:"
LAYERS = ("wiki", "projects")
INDEX_FILE = "index.md"
MATCHABLE = ("approved", "approved-undeployed")
_REF_RE = re.compile(r"^page:(wiki|projects)/([^/]+)/([^/]+)$")


def is_ref(match) -> bool:
    return isinstance(match, str) and match.startswith(PAGE_PREFIX)


def _page(layer: str, mid: str, slug: str, path: Path, row_type: Optional[str]) -> dict:
    meta = {}
    if path.exists():
        meta = frontmatter.parse(path.read_text(encoding="utf-8"))[0]
    return {"ref": "%s%s/%s/%s" % (PAGE_PREFIX, layer, mid, slug), "layer": layer, "slug": slug,
            "type": mid if layer == "wiki" else (meta.get("type") or row_type),
            "key": mid if layer == "projects" else None, "path": path, "exists": path.exists(),
            "meta": meta}


def _wiki_file(wiki_dir: Path, type_: str, slug: str) -> Path:
    """`wiki/<type>/<slug>.md`, else a nested `wiki/**/<slug>.md` whose meta type is `type_`."""
    direct = Path(wiki_dir) / type_ / ("%s.md" % slug)
    if direct.exists():
        return direct
    for path in sorted(Path(wiki_dir).rglob("%s.md" % slug)):
        if frontmatter.parse(path.read_text(encoding="utf-8"))[0].get("type") == type_:
            return path
    return direct


def find(ref: str, wiki_dir: Optional[Path], projects_dir: Optional[Path]) -> dict:
    """The page a `page:` reference names; ValueError if malformed or the file is missing."""
    match = _REF_RE.match(str(ref))
    if not match:
        raise ValueError("%s is not page:<wiki|projects>/<type-or-key>/<slug>" % ref)
    layer, mid, slug = match.groups()
    base = wiki_dir if layer == "wiki" else projects_dir
    if base is None:
        raise ValueError("%s: no %s dir given" % (ref, layer))
    path = (_wiki_file(base, mid, slug) if layer == "wiki"
            else Path(base) / mid / ("%s.md" % slug))
    page = _page(layer, mid, slug, path, None)
    if not page["exists"]:
        raise ValueError("%s: no such page %s" % (ref, page["path"]))
    return page


def _rows(index: Path) -> List[tuple]:
    """(slug, type) of every page listed in `index` (topic shape, or the old table rows)."""
    if not index.exists():
        return []
    return [(e.slug, e.type) for e in docs.parse_index(index.read_text(encoding="utf-8"))[1]]


def listed(wiki_dir: Optional[Path], projects_dir: Optional[Path]) -> List[dict]:
    """Every page with a row in `wiki/index.md` or `projects/*/index.md`, plus every page file
    without one (`wiki/<folder>/**/*.md`, `projects/<key>/*.md`, index files excluded), deduplicated by
    reference: wiki pages first, each layer sorted by reference."""
    found = {}
    if wiki_dir is not None and Path(wiki_dir).is_dir():
        wiki_dir = Path(wiki_dir)
        for slug, type_ in _rows(wiki_dir / INDEX_FILE):
            page = _page("wiki", type_, slug, _wiki_file(wiki_dir, type_, slug), None)
            found.setdefault(page["ref"], page)
        for path in sorted(wiki_dir.rglob("*.md")):
            if path.name == INDEX_FILE or path.parent == wiki_dir:
                continue
            meta = frontmatter.parse(path.read_text(encoding="utf-8"))[0]
            type_ = str(meta.get("type") or path.relative_to(wiki_dir).parts[0])
            page = _page("wiki", type_, path.stem, path, None)
            found.setdefault(page["ref"], page)
    if projects_dir is not None and Path(projects_dir).is_dir():
        for project in sorted(p for p in Path(projects_dir).iterdir() if p.is_dir()):
            for slug, type_ in _rows(project / INDEX_FILE):
                page = _page("projects", project.name, slug, project / ("%s.md" % slug), type_)
                found.setdefault(page["ref"], page)
            for path in sorted(project.glob("*.md")):
                if path.name != INDEX_FILE:
                    page = _page("projects", project.name, path.stem, path, None)
                    found.setdefault(page["ref"], page)
    pages = sorted(found.values(), key=lambda p: p["ref"])
    return [p for p in pages if p["layer"] == "wiki"] + [p for p in pages if p["layer"] == "projects"]
