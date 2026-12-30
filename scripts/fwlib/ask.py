"""Answer a question with the approved pages that match it best (`scripts/ask.py`).

Corpus (in a project's copy, `fwlib/copied.py`: the copied wiki pages and the app's own documents):
approved `wiki/` pages and approved/approved-undeployed `projects/<key>/` pages. A
project meta usually holds frontmatter only, so its body is read from the deployed doc
(`sync.project_body`), else from `_local/bodies/c-*-<slug>.md` (read only).

Scoring is BM25 (k1 = 1.2, b = 0.75) over one bag of tokens per page: title tokens count
three times, `## 요지` tokens three times (twice as the section, once in the body), the rest once, and each of the page's `asks` (the
questions it is there to answer, in its frontmatter) ASK_WEIGHT times: the body is written to
be read, so whether a page is found must not hang on which words a rewrite happened to keep.
`unanswered` lists the asks whose page is not among the first ASK_TOP results. Tokens: runs of Hangul become character
2-grams (a lone syllable stays as is), runs of ASCII letters/digits become lowercase words
with camelCase split (`CouponBottomSheet` -> couponbottomsheet, coupon, bottom, sheet).
Standard library only; ~150 pages score in well under a second.
"""
from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from fwlib import copied, frontmatter
from fwlib.summary import DOCS_DIR, summary

K1 = 1.2
B = 0.75
TITLE_WEIGHT = 3
SUMMARY_WEIGHT = 2
ASK_WEIGHT = 6
ASK_TOP = 3
BODIES_DIR = "bodies"
INDEX_FILE = "index.md"
LISTED = ("approved", "approved-undeployed")
_RUN_RE = re.compile(r"[가-힣]+|[A-Za-z0-9]+")
_CAMEL_RE = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
_CAMEL_BOUNDARY_RE = re.compile(r"[a-z][A-Z]")


def tokenize(text: str) -> List[str]:
    tokens: List[str] = []
    for run in _RUN_RE.findall(text or ""):
        if "가" <= run[0] <= "힣":
            tokens += [run[i:i + 2] for i in range(len(run) - 1)] if len(run) > 1 else [run]
        else:
            tokens.append(run.lower())
            if _CAMEL_BOUNDARY_RE.search(run):  # camelCase/PascalCase only (not v2, not FOO)
                tokens += [p.lower() for p in _CAMEL_RE.findall(run)]
    return tokens


def section(body: str, heading: str) -> str:
    """Text of one `## ` section of `body` (heading line excluded), `""` if absent."""
    out, keep = [], False
    for line in body.split("\n"):
        if line.startswith("#"):
            keep = line.strip() == heading
            continue
        if keep:
            out.append(line)
    return "\n".join(out).strip("\n")


@dataclass
class Page:
    path: str   # relative to the checkout, or to the app or records folder in a project's copy
    layer: str
    key: Optional[str]
    title: str
    topic: str
    summary: str
    body: str
    type: str = ""
    slug: str = ""
    deploy_doc: str = ""  # projects: the deployed doc's absolute path (docs/ai-context/...), if any
    asks: List[str] = field(default_factory=list)  # questions this page must be found for
    terms: Dict[str, float] = field(default_factory=dict)
    length: float = 0.0

    def index(self) -> None:
        bag: Dict[str, float] = {}
        for weight, text in ((TITLE_WEIGHT, self.title), (SUMMARY_WEIGHT, section(self.body, "## 요지")),
                             (1, self.body)):
            for token in tokenize(text):
                bag[token] = bag.get(token, 0.0) + weight
        for ask in self.asks:
            for token in tokenize(ask):
                bag[token] = bag.get(token, 0.0) + ASK_WEIGHT
        self.terms, self.length = bag, sum(bag.values())


def _local_body(local_dir: Optional[Path], slug: str) -> str:
    if local_dir is None:
        return ""
    for path in sorted(Path(local_dir).glob("%s/c-*-%s.md" % (BODIES_DIR, slug))):
        if not path.name.endswith(".repo.md"):
            return path.read_text(encoding="utf-8")
    return ""


def load_pages(repo_dir: Path, wiki_dir: Path, projects_dir: Path, local_dir: Optional[Path],
               key: Optional[str] = None) -> List[Page]:
    """Every listed page; with `key`, only that project's pages beside the wiki ones."""
    pages: List[Page] = []
    app = copied.app_of(repo_dir)
    base = app or repo_dir
    for path in sorted(Path(wiki_dir).rglob("*.md")):
        if path.name == INDEX_FILE:
            continue
        meta, body = frontmatter.parse(path.read_text(encoding="utf-8"))
        if meta.get("status") in LISTED:
            pages.append(Page(_rel(path, base), "wiki", None, str(meta.get("title") or path.stem),
                              str(meta.get("topic") or "-"), summary(body), body,
                              type=str(meta.get("type") or ""), slug=path.stem,
                              asks=asks_of(meta)))
    for project in sorted(p for p in Path(projects_dir).glob("*") if p.is_dir()):
        if key and project.name != key:
            continue
        for path in sorted(project.glob("*.md")):
            if path.name == INDEX_FILE:
                continue
            meta, body = frontmatter.parse(path.read_text(encoding="utf-8"))
            if meta.get("status") not in LISTED:
                continue
            from fwlib import sync  # here, not at the top: lookups run on every prompt
            body = sync.project_body(meta, body) or _local_body(local_dir, path.stem)
            doc = next((str(Path(os.path.expanduser(str(raw)))) for raw in meta.get("deploy_path") or []
                        if DOCS_DIR.as_posix() in str(raw)), "")
            pages.append(Page(_rel(path, Path(projects_dir).parent), "projects", project.name,
                              str(meta.get("title") or path.stem), str(meta.get("topic") or "-"),
                              summary(body), body, type=str(meta.get("type") or ""),
                              slug=path.stem, deploy_doc=doc, asks=asks_of(meta)))
    if app and not any(page.layer == "projects" for page in pages):
        pages += app_pages(app)  # a lookup from a copy; its approvals name the records instead
    for page in pages:
        page.index()
    return pages


def app_pages(app: Path) -> List[Page]:
    """The project pages deployed to `app`. One that does not parse is left out: people edit there too."""
    pages = []
    for path in sorted((app / DOCS_DIR).glob("*/*.md")):
        try:
            meta, body = frontmatter.parse(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if meta.get("status") in LISTED:
            pages.append(Page(_rel(path, app), "projects", str(meta.get("key") or "") or None,
                              str(meta.get("title") or path.stem), str(meta.get("topic") or "-"),
                              summary(body), body, type=str(meta.get("type") or ""), slug=path.stem,
                              deploy_doc=str(path), asks=asks_of(meta)))
    return pages


def asks_of(meta: dict) -> List[str]:
    raw = meta.get("asks") or []
    return [str(a).strip() for a in (raw if isinstance(raw, list) else [raw]) if str(a).strip()]


def with_page(pages: List[Page], page: Page) -> List[Page]:
    """`pages` with `page` put in place of the one at the same path (or added), indexed."""
    page.index()
    return [p for p in pages if p.path != page.path] + [page]


def unanswered(pages: List[Page], top: int = ASK_TOP) -> List[str]:
    """One line per ask whose page is not among the `top` results for it. A project page is
    judged as a session of that project sees it: beside the wiki and its own key's pages."""
    out = []
    for page in pages:
        if not page.asks:
            continue
        seen = [p for p in pages if p.layer == "wiki" or p.key == page.key]
        for ask in page.asks:
            found = [p.path for _s, p in rank(ask, seen, top)]
            if page.path not in found:
                out.append("%s is not in the first %d for %r (found: %s)"
                           % (page.path, top, ask, ", ".join(found) or "nothing"))
    return out


def _rel(path: Path, repo_dir: Path) -> str:
    try:
        return path.resolve().relative_to(Path(repo_dir).resolve()).as_posix()
    except ValueError:
        return str(path)


def rank(question: str, pages: Iterable[Page], n: int = 5) -> List[tuple]:
    """[(score, page)] of the `n` best pages for `question`, best first; zero scores dropped."""
    pages = list(pages)
    if not pages:
        return []
    query = tokenize(question)
    if not query:
        return []
    total = len(pages)
    avg = sum(p.length for p in pages) / total or 1.0
    df: Dict[str, int] = {}
    for token in set(query):
        df[token] = sum(1 for p in pages if token in p.terms)
    scored = []
    for page in pages:
        score = 0.0
        for token in query:
            tf = page.terms.get(token)
            if not tf:
                continue
            idf = math.log((total - df[token] + 0.5) / (df[token] + 0.5) + 1.0)
            score += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * page.length / avg))
        if score > 0:
            scored.append((score, page))
    scored.sort(key=lambda s: (-s[0], s[1].path))
    return scored[:n]


def format_results(results: List[tuple], full: bool = False) -> str:
    """`<rank> · <path> · <title> · <topic> · <summary>` per line; `full` adds 요지 and 적용."""
    lines = []
    for i, (_score, page) in enumerate(results, 1):
        lines.append("%d · %s · %s · %s · %s" % (i, page.path, page.title, page.topic, page.summary))
        if full:
            for heading in ("## 요지", "## 적용"):
                text = section(page.body, heading)
                if text:
                    lines.append("   " + heading)
                    lines += ["   " + l for l in text.split("\n")]
            lines.append("")
    return "\n".join(lines).rstrip("\n") + ("\n" if lines else "")
