"""Project docs (`<root>/docs/ai-context/`) and the topic indexes every layer shares.

Layout (the single definition, `doc_rel`/`doc_path`): `docs/ai-context/<type>/<slug>.md` with
`<type>` in fact/rule/incident; retired docs go to `docs/ai-context/deprecated/<slug>.md`.

Index shape (llms.txt-like; `wiki/index.md`, `projects/<key>/index.md`,
`docs/ai-context/index.md` and `~/.claude/wiki/index.md` all use it): an optional preamble
(title, frontmatter), then one `## <topic>` section per topic holding one line per page:

    - [[<type>/<slug>]] — <first sentence of ## 요지> (<type> · <scope paths or ->)

The link is the page's path relative to the index without `.md` (`[[<slug>]]` in
`projects/<key>/index.md`, where pages sit beside the index). Topic order comes from
`fwlib.topics`; pages are sorted by slug inside a topic. `parse_index`/`render_index` are
the one reader and writer; `index_with` upserts or drops one page. The old table rows are
still parsed so an index written before topics migrates on its next write. Every write
goes through `fwlib.deploy`'s guards.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

from fwlib import frontmatter, projects, topics
from fwlib.deploy import (RULES_PREFIX, WriteResult, block_lines, guarded_block_write,
                          guarded_delete, guarded_write, read_text, resolve_instruction_file)
from fwlib.state import State

DOCS_DIR = Path("docs") / "ai-context"
DOC_TYPES = ("fact", "rule", "incident")  # == candidates.LAYER_TYPES["projects"] (no import: cycle)
DEPRECATED_DIR = "deprecated"
SUMMARY_MAX = 80
DOC_INDEX_PREAMBLE = (
    "# AI 컨텍스트 문서 목차\n\n"
    "front-wiki가 배포한 이 앱의 사실·규칙·사건. 설계·판단·질문 전에 주제 섹션을 훑고 해당 쪽을 연다.")
_ENTRY_RE = re.compile(r"^- \[\[(?:([^\]/]+)/)?([^\]/]+)\]\] — (.*) \(([^ ()·]+) · ([^()]*)\)$")
_OLD_FLAT_RE = re.compile(r"^\| \[\[([^\]|/]+)\]\] \| ([^|]+?) \| ([^|]*?) \| (.*?) \|$")
_OLD_DOC_RE = re.compile(r"^\| \[\[([^\]|/]+)/([^\]|/]+)\]\] \| ([^|]*?) \| (.*?) \| [^|]*\|$")
_TABLE_START = ("| 페이지 |", "|---")


def doc_link(type_: str, slug: str) -> str:
    """`<type>/<slug>`: the doc's path under `docs/ai-context/` without `.md` (index link)."""
    if type_ not in DOC_TYPES:
        raise ValueError("project doc type must be one of %s, got %r" % ("/".join(DOC_TYPES), type_))
    return "%s/%s" % (type_, slug)


def doc_rel(type_: str, slug: str) -> str:
    """Posix path of a project doc relative to the deploy root."""
    return "%s/%s.md" % (DOCS_DIR.as_posix(), doc_link(type_, slug))


def doc_path(root: Path, type_: str, slug: str) -> Path:
    return Path(root) / doc_rel(type_, slug)


def summary(body: str) -> str:
    """First sentence of the `## 요지` section, cut at a word boundary with `…` when longer
    than SUMMARY_MAX chars; `-` if absent."""
    lines = body.split("\n")
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == "## 요지")
    except StopIteration:
        return "-"
    paragraph = []
    for line in lines[start + 1:]:
        if line.startswith("#"):
            break
        if not line.strip():
            if paragraph:
                break
            continue
        paragraph.append(line.strip())
    text = _first_sentence(" ".join(paragraph)).strip()
    if len(text) > SUMMARY_MAX:
        text = _cut(text, SUMMARY_MAX)
    return text or "-"


def _first_sentence(text: str) -> str:
    """Up to the first sentence end. A dot inside a code span (`acme.isAvailable`) or one
    not followed by a space (`_app.page`, `v1.5`) does not end the sentence."""
    in_code = False
    for i, char in enumerate(text):
        if char == "`":
            in_code = not in_code
        elif char in ".。" and not in_code and (i + 1 == len(text) or text[i + 1].isspace()):
            return text[:i + 1]
    return text


def _cut(text: str, limit: int) -> str:
    """At most `limit` chars, cut at a word boundary with a trailing `…`; a code span left
    open by the cut is dropped so the line never ends inside backticks."""
    cut = text[:limit - 1]
    if " " in cut:
        cut = cut[:cut.rindex(" ")]
    if cut.count("`") % 2:
        cut = cut[:cut.rindex("`")]
    return cut.rstrip(" ,(·") + "…"


def _scope_paths(meta: dict) -> str:
    scope = meta.get("scope") or {}
    paths = scope.get("paths") if isinstance(scope, dict) else None
    return ", ".join(paths) if paths else "-"


# ---------------------------------------------------------------- topic index

@dataclass
class IndexEntry:
    slug: str
    type: str
    topic: str
    summary: str
    scope: str  # rendered: `-` or comma-joined paths

    def line(self, typed_links: bool) -> str:
        link = "%s/%s" % (self.type, self.slug) if typed_links else self.slug
        return "- [[%s]] — %s (%s · %s)" % (link, self.summary, self.type, self.scope)


def index_entry(slug: str, meta: dict, body: str) -> IndexEntry:
    """The index line's data for a page: topic/type/scope from `meta`, summary from `body`."""
    return IndexEntry(slug, str(meta.get("type", "-")), topics.normalize(meta.get("topic")),
                      summary(body), _scope_paths(meta))


def _parse_line(line: str, topic: str) -> Optional[IndexEntry]:
    match = _ENTRY_RE.match(line)
    if match:
        _link_type, slug, text, type_, scope = match.groups()
        return IndexEntry(slug, type_, topic, text, scope)
    match = _OLD_FLAT_RE.match(line)
    if match and match.group(1) != "페이지":
        slug, type_, scope, text = match.groups()
        return IndexEntry(slug, type_.strip(), topics.DEFAULT_TOPIC, text.strip().replace("\\|", "|"),
                          scope.strip() or "-")
    match = _OLD_DOC_RE.match(line)
    if match:
        type_, slug, scope, text = match.groups()
        return IndexEntry(slug, type_, topics.DEFAULT_TOPIC, text.strip().replace("\\|", "|"),
                          scope.strip() or "-")
    return None


def parse_index(text: Optional[str]) -> Tuple[str, List[IndexEntry]]:
    """(preamble, entries) of an index in the topic shape (old table rows parse as DEFAULT_TOPIC).

    The preamble is everything before the first `## ` heading, table or entry line, trailing
    blank lines removed (`""` when there is none).
    """
    lines = (text or "").split("\n")
    preamble: List[str] = []
    entries: List[IndexEntry] = []
    topic = topics.DEFAULT_TOPIC
    in_body = False
    for line in lines:
        if line.startswith("## "):
            in_body = True
            heading = line[3:].strip()
            topic = topics.DEFAULT_TOPIC if heading in DOC_TYPES else (heading or topics.DEFAULT_TOPIC)
            continue
        entry = _parse_line(line, topic)
        if entry is not None:
            in_body = True
            entries.append(entry)
            continue
        if line.startswith(_TABLE_START):
            in_body = True
            continue
        if not in_body:
            preamble.append(line)
    return "\n".join(preamble).rstrip("\n"), entries


def render_index(preamble: str, entries: List[IndexEntry], typed_links: bool,
                 order: Sequence[str] = ()) -> str:
    """The index text: preamble, then `## <topic>` sections, the topics of `order` first."""
    out: List[str] = []
    if preamble.strip():
        out += [preamble.rstrip("\n"), ""]
    by_topic = {}
    for entry in entries:
        by_topic.setdefault(entry.topic, []).append(entry)
    for topic in sorted(by_topic, key=lambda t: topics.order_key(t, order)):
        out += ["## " + topic, ""]
        out += [e.line(typed_links) for e in sorted(by_topic[topic], key=lambda e: e.slug)]
        out.append("")
    text = "\n".join(out).rstrip("\n")
    return text + "\n" if text else ""


def index_with(current: Optional[str], slug: str, entry: Optional[IndexEntry],
               typed_links: bool, order: Sequence[str] = (), preamble: str = "") -> str:
    """Index text with the page `slug` replaced by `entry`, added, or (entry=None) dropped.

    `preamble` is used only when the current index has none (new or title-less index).
    """
    head, entries = parse_index(current)
    kept = [e for e in entries if e.slug != slug]
    if entry is not None:
        kept.append(entry)
    return render_index(head or preamble, kept, typed_links, order)


def doc_index_path(root: Path) -> Path:
    return Path(root) / DOCS_DIR / "index.md"


def doc_writes(root: Path, slug: str, meta: dict, body: str) -> List[Tuple[Path, str]]:
    """[(doc path, content), (index path, content)] that `write_doc` writes (nothing written).

    The doc goes to `docs/ai-context/<meta["type"]>/<slug>.md`.
    """
    type_ = meta.get("type")
    index = doc_index_path(root)
    path = doc_path(root, type_, slug)  # validates the type before the index is touched
    content = index_with(read_text(index), slug, index_entry(slug, meta, body), True,
                         projects.topic_order(root), preamble=DOC_INDEX_PREAMBLE)
    return [(path, frontmatter.dump(meta, body)), (index, content)]


def write_doc(root: Path, slug: str, meta: dict, body: str, state: State,
              dry_run: bool) -> List[WriteResult]:
    """Write `docs/ai-context/<type>/<slug>.md` and refresh its line in `index.md`.

    Returns [doc_result, index_result].
    """
    return [guarded_write(path, content, state, dry_run)
            for path, content in doc_writes(root, slug, meta, body)]


# ---------------------------------------------------------------- deprecation

def _mentions(line: str, slug: str) -> bool:
    links = ["[[%s]]" % slug] + ["[[%s]]" % doc_link(t, slug) for t in DOC_TYPES]
    return any(link in line for link in links) or line.endswith(" <!-- fw:%s -->" % slug)


def remove_deprecated(root: Path, slug: str, state: State, dry_run: bool,
                      unguarded: Tuple[str, ...] = ()) -> List[WriteResult]:
    """Retract a deprecated page from every deploy target; steps without files are skipped.

    `unguarded` holds realpaths whose hash check is skipped (the file carrying the user's
    `status: deprecated` edit).
    """
    root = Path(root)
    results = []

    rules_file = root / ".claude" / "rules" / ("%s%s.md" % (RULES_PREFIX, slug))
    if rules_file.exists():
        results.append(guarded_delete(rules_file, state, dry_run,
                                      check=os.path.realpath(str(rules_file)) not in unguarded))

    instruction = resolve_instruction_file(root)
    existing = block_lines(instruction)
    kept = [line for line in existing if not _mentions(line, slug)]
    if len(kept) != len(existing):
        results.append(guarded_block_write(instruction, kept, len(existing), state, dry_run))

    docs = root / DOCS_DIR
    index = docs / "index.md"
    current = read_text(index)
    if current is not None:
        dropped = index_with(current, slug, None, True, projects.topic_order(root))
        if dropped != current:
            results.append(guarded_write(index, dropped, state, dry_run))

    for doc in (doc_path(root, type_, slug) for type_ in DOC_TYPES):
        if not doc.exists():
            continue
        target = docs / DEPRECATED_DIR / ("%s.md" % slug)
        if target.exists() or target.is_symlink():
            results.append(WriteResult("blocked", "", str(target)))  # never clobber an older retirement
        else:
            if not dry_run:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(str(doc), str(target))
                state.deploy_hashes.pop(os.path.realpath(str(doc)), None)
            results.append(WriteResult("moved", "", str(target)))
        break
    return results
