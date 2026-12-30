"""Read-only reports over `_local/candidates/` and the approved pages (`candidates.py report`, `check` and `approve`)."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fwlib import candidates, frontmatter, pages, rawout, similar


def _layer_label(meta: dict) -> str:
    return "/".join(str(v) for v in (meta.get("layer"), meta.get("type"), meta.get("key")) if v)


def _field_line(fields: dict) -> str:
    return rawout.FIELD_SEP.join("%s: %s" % (k, v) for k, v in fields.items())


def report(local_dir: Path, undigested: bool = False, limit: int = 0) -> str:
    local_dir = Path(local_dir)
    if undigested:
        out = []
        for section in rawout.iter_sections(local_dir / candidates.RAW_DIR):
            if section.digested:
                continue
            if limit and len(out) >= limit:
                break
            out.append("\n".join([
                "## " + section.uuid8, "raw: %s#%s" % (section.path, section.uuid8),
                _field_line(section.fields), rawout.PREV_HEADING, section.prev,
                rawout.TEXT_HEADING, section.text, ""]))
        return "\n".join(out)
    metas = candidates.load_all(local_dir)
    counts = " ".join("%s=%d" % (s, sum(1 for m in metas if m.get("status") == s))
                      for s in candidates.STATUSES)
    lines = [counts, "", "review:"]
    for m in metas:
        if m.get("status") != "review":
            continue
        ev = m.get("evidence") or []
        line = "- %s | %s | %d | %d | %s" % (m["id"], m.get("title"), len(ev),
                                             candidates.root_count(ev),
                                             candidates.last_date(ev) or "-")
        if m.get("reapprove"):
            line += " (재승인)"
        lines.append(line)
    held = [m for m in metas if m.get("status") == "pending" and m.get("unshipped")]
    if held:  # project facts about a feature that is not on main yet: never asked for approval
        lines += ["", "unshipped:"] + ["- %s | %s | %d" % (
            m["id"], m.get("title"), len(m.get("evidence") or [])) for m in held]
    return "\n".join(lines) + "\n"


def claims(local_dir: Path, cid: str) -> str:
    """One line per evidence claim of a bundle, oldest first: `<date> <uuid8> <claim>`."""
    meta = candidates.load(Path(local_dir), cid)
    by_date = sorted((e for e in meta.get("evidence") or [] if e.get("claim")),
                     key=lambda e: e.get("date") or "")
    return "".join("%s %s %s\n" % (e.get("date") or "-", (e.get("uuid") or "")[:8], e["claim"])
                   for e in by_date)


def check(local_dir: Path) -> str:
    """Read-only duplicate shortlist over every live candidate (6.2.1): `<id> ~ <id> (<이유>)`."""
    pairs = similar.shortlist(candidates.load_all(Path(local_dir)))
    lines = ["중복 후보:" + ("" if pairs else " 없음")] + ["- " + p.line() for p in pairs]
    return "\n".join(lines) + "\n"


DRIFT_FIELDS = ("title", "asks", "type", "layer", "key")
DRIFT_FLAGS = ("always", "pre_read")
BODIES_DIR = "bodies"


def _same_text(a: str, b: str) -> bool:
    strip = lambda t: "\n".join(line.rstrip() for line in (t or "").strip().split("\n"))
    return strip(a) == strip(b)


def drift(local_dir: Path, wiki_dir: Path, projects_dir: Path) -> List[str]:
    """`<id>: <field> differs from <page>` for every approved bundle whose page says something
    else: the settings both carry (title, line, asks, scope, always/pre_read, layer/type/key)
    and the body (`_local/bodies/<id>.md` against the page or the deployed doc; a page with only a
    rules file has no body to compare). The bundle and its body file are what the next approval reads, so they must
    say what is out there. A page whose source is the repo (`managed_by: repo`) or that was
    never written is skipped; the evidence count is not compared (new evidence waits for a
    re-approval). Reads files only: ~0.1 s for 200 pages."""
    from fwlib import approve, sync  # here, not at the top: both import this package's siblings
    out = []
    for cand in candidates.load_all(Path(local_dir)):
        if cand.get("status") != "approved" or cand.get("managed_by") == "repo":
            continue
        cid = cand["id"]
        slug = candidates.slug_of(cid)
        project = cand.get("layer") == "projects"
        page = (Path(projects_dir) / str(cand.get("key")) / ("%s.md" % slug) if project
                else Path(wiki_dir) / str(cand.get("type")) / ("%s.md" % slug))
        if not page.exists():
            continue
        meta, page_body = frontmatter.parse(page.read_text(encoding="utf-8"))
        differs = [n for n in DRIFT_FIELDS if (cand.get(n) or None) != (meta.get(n) or None)]
        differs += [n for n in DRIFT_FLAGS if bool(cand.get(n)) != bool(meta.get(n))]
        if (cand.get("always") or cand.get("pre_read")) and cand.get("line") != meta.get("line"):
            differs.append("line")
        ours, theirs = cand.get("scope") or {}, meta.get("scope") or {}
        differs += ["scope.%s" % n for n in ("paths", "tasks")
                    if (ours.get(n) or []) != (theirs.get(n) or [])]
        source = Path(local_dir) / BODIES_DIR / ("%s.md" % cid)
        deployed = sync.project_body(meta, page_body) if project else page_body
        if source.exists() and (deployed or "").strip():
            text = source.read_text(encoding="utf-8")
            part = approve.sections(text, ("## 요지", "## 적용")).strip()
            if not _same_text(text, deployed) and not (part and part in deployed):
                differs.append("body")
        out += ["%s: %s differs from %s" % (cid, name, page) for name in differs]
    return out


def topics(local_dir: Path, wiki_dir: Optional[Path], projects_dir: Optional[Path]) -> str:
    """Every candidate (all statuses), then every page (index row or page file), one per line:
    `<id or page:ref> | <layer>/<type>[/<key>] | <title> | <status>` (digest's match list)."""
    lines = ["%s | %s | %s | %s" % (m["id"], _layer_label(m), m.get("title"), m.get("status"))
             for m in candidates.load_all(local_dir)]
    for page in pages.listed(wiki_dir, projects_dir):
        meta = page["meta"]
        lines.append("%s | %s | %s | %s" % (page["ref"], _layer_label(page),
                                             meta.get("title") or "-",
                                             meta.get("status") or "missing"))
    return "".join(line + "\n" for line in lines)
