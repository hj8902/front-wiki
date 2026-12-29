"""Mechanical duplicate / claim-divergence shortlist over candidate bundles (spec 6.2.1).

This never decides anything: it ranks pairs for a judge (the digest LLM or the user) to look
at. Signal order: shared evidence section > text (title + proposed) > slug tokens.

Claims (one per evidence item: the `proposed` of the judgment that added it) are kept as the
audit trail a judge reads (`report --claims`). No text metric over them separated
contradictions from paraphrase on real data (spec 6.2.1), so none is computed here.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple

from fwlib import candidates

TEXT_MIN = 0.20      # char-bigram Jaccard over title + proposed
SLUG_MIN = 0.50      # token Jaccard over slugs, group-common tokens dropped
COMMON_SHARE = 0.20  # a slug token in at least this share of a group (and >= 3 ids) is noise
COMMON_MIN = 3
TOKEN_MIN = 3        # shorter slug tokens carry no meaning


@dataclass
class Pair:
    left: str
    right: str
    shared: int = 0
    text: float = 0.0
    slug: float = 0.0
    reasons: List[str] = field(default_factory=list)

    def line(self) -> str:
        return "%s ~ %s (%s)" % (self.left, self.right, ", ".join(self.reasons))


def jaccard(a: Set, b: Set) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def bigrams(text: str) -> Set[str]:
    norm = re.sub(r"\s+", " ", (text or "").strip().lower())
    return {norm[i:i + 2] for i in range(len(norm) - 1)}


def _text(meta: dict) -> str:
    return "%s %s" % (meta.get("title") or "", meta.get("proposed") or "")


def text_similarity(a: dict, b: dict) -> float:
    return jaccard(bigrams(_text(a)), bigrams(_text(b)))


def _tokens(cid: str) -> List[str]:
    return [t for t in candidates.slug_of(cid).split("-") if len(t) >= TOKEN_MIN]


def common_tokens(ids: Iterable[str]) -> Set[str]:
    """Slug tokens shared by so many ids of one group that they say nothing (`order-hub-*`)."""
    ids = list(ids)
    counts: Dict[str, int] = {}
    for cid in ids:
        for t in set(_tokens(cid)):
            counts[t] = counts.get(t, 0) + 1
    need = max(COMMON_MIN, int(math.ceil(COMMON_SHARE * len(ids))))
    return {t for t, n in counts.items() if n >= need}


def slug_tokens(cid: str, common: Set[str] = frozenset()) -> Set[str]:
    return set(_tokens(cid)) - set(common)


def _uuids(meta: dict) -> Set[str]:
    return {e.get("uuid") for e in meta.get("evidence") or [] if e.get("uuid")}


def compare(a: dict, b: dict, common: Set[str] = frozenset()) -> Optional[Pair]:
    """The pair with its reasons, or None when nothing links the two."""
    pair = Pair(a["id"], b["id"], shared=len(_uuids(a) & _uuids(b)),
                text=text_similarity(a, b),
                slug=jaccard(slug_tokens(a["id"], common), slug_tokens(b["id"], common)))
    if pair.shared:
        pair.reasons.append("근거 공유 %d건" % pair.shared)
    if pair.text >= TEXT_MIN:
        pair.reasons.append("문구 유사 %.2f" % pair.text)
    if pair.slug >= SLUG_MIN:
        pair.reasons.append("slug 유사 %.2f" % pair.slug)
    return pair if pair.reasons else None


def group_key(meta: dict) -> Tuple:
    return (meta.get("layer"), meta.get("type"), meta.get("key") or None)


def groups(metas: Iterable[dict]) -> Dict[Tuple, List[dict]]:
    """Live (not rejected) candidates by layer/type/key; only these can duplicate each other."""
    out: Dict[Tuple, List[dict]] = {}
    for m in metas:
        if m.get("status") == "rejected":
            continue
        out.setdefault(group_key(m), []).append(m)
    return out


def shortlist(metas: Iterable[dict], only: Optional[Set[str]] = None) -> List[Pair]:
    """Linked pairs within each group, strongest first. `only` keeps pairs touching those ids."""
    pairs: List[Pair] = []
    for members in groups(metas).values():
        members = sorted(members, key=lambda m: m["id"])
        common = common_tokens(m["id"] for m in members)
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if only is not None and a["id"] not in only and b["id"] not in only:
                    continue
                pair = compare(a, b, common)
                if pair is not None:
                    if only is not None and b["id"] in only and a["id"] not in only:
                        pair.left, pair.right = pair.right, pair.left
                    pairs.append(pair)
    pairs.sort(key=lambda p: (-p.shared, -p.text, -p.slug, p.left, p.right))
    return pairs


def claims(meta: dict) -> List[Tuple[str, str]]:
    """(date, claim) per evidence item that carries a claim, oldest first."""
    found = [(e.get("date") or "", e.get("claim")) for e in meta.get("evidence") or []
             if e.get("claim")]
    return sorted(found, key=lambda dc: dc[0])
