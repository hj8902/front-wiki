"""Context around an utterance: the assistant text it was replying to."""
from __future__ import annotations

from typing import Dict

from fwlib.records import assistant_text


def previous_assistant_text(by_uuid: Dict[str, dict], rec: dict, limit: int = 800) -> str:
    """Walk up `parentUuid` to the nearest assistant record that has text."""
    seen = set()
    parent = rec.get("parentUuid")
    while parent and parent not in seen and parent in by_uuid:
        seen.add(parent)
        ancestor = by_uuid[parent]
        text = assistant_text(ancestor)
        if text is not None:
            return text[:limit]
        parent = ancestor.get("parentUuid")
    return ""
