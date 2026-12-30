"""The one-line summary of a page, and where a project keeps its pages.

Apart from `fwlib/docs.py` so that importing `fwlib/ask.py`, which runs on every prompt, loads none of
the code that writes pages (`ask` imports `sync` only when there are project pages to read).
"""
from __future__ import annotations

from pathlib import Path

DOCS_DIR = Path("docs") / "ai-context"
SUMMARY_MAX = 80


def summary(body: str, limit: int = SUMMARY_MAX) -> str:
    """First sentence of the `## 요지` section, cut at a word boundary with `…` when longer
    than `limit` chars; `-` if absent."""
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
    if len(text) > limit:
        text = _cut(text, limit)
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
