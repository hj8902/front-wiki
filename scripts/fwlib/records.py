"""Turn Claude Code session-transcript records into utterance text."""
from __future__ import annotations

import re
from typing import Optional

# A text block whose (left-stripped) text opens with a tag is system-injected
# (<system-reminder>, <command-name>, ...), except user pastes.
SYSTEM_BLOCK_RE = re.compile(r"\s*<(?!pasted_content)")

_EXCLUDED_PROMPT_SOURCES = ("suggestion_accepted", "system")


def _text_blocks(content) -> list:
    if not isinstance(content, list):
        return []
    return [b.get("text") or "" for b in content
            if isinstance(b, dict) and b.get("type") == "text"]


def user_text(rec: dict) -> Optional[str]:
    if rec.get("type") != "user":
        return None
    if rec.get("isSidechain") or rec.get("isMeta") or rec.get("isCompactSummary"):
        return None
    if rec.get("promptSource") in _EXCLUDED_PROMPT_SOURCES:
        return None
    content = (rec.get("message") or {}).get("content")
    # A string content is treated as a single text block.
    blocks = [content] if isinstance(content, str) else _text_blocks(content)
    kept = [t for t in blocks if not SYSTEM_BLOCK_RE.match(t)]
    text = "\n".join(kept)
    return text if text.strip() else None


def assistant_text(rec: dict) -> Optional[str]:
    if rec.get("type") != "assistant":
        return None
    texts = _text_blocks((rec.get("message") or {}).get("content"))
    return "\n".join(texts) if texts else None
