"""Classify one user utterance by the knowledge signals it carries (spec 6.1)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List

MAX_CANDIDATE_CHARS = 2000

# `->` or `→` with at least 2 non-space characters before it on the same line.
# `(?<!-)` keeps `-->` (HTML comment close) from firing; `<-` has no `->`.
ARROW_PATTERN = r"(?m)^[^\S\n]*\S[^\S\n]*\S[^\n]*?(?<!-)(?:->|→)"

KIND_PATTERNS: Dict[str, List[str]] = {
    "correction": [
        ARROW_PATTERN,                       # 「건너뛴다」가 구현돼 있지 않다 -> 간다고 했잖아
        r"아니[,.]",                         # 아니, 그 파일 말고  (아니면 is not matched)
        r"그게 아니라",                      # 그게 아니라 BE 값이야
        r"말고",                             # 기준으로 하지 말고
        r"하지\s?마",                        # 그렇게 하지 마 / 하지마
        r"금지",                             # any 사용 금지
        r"절대",                             # 절대 force push 하지 마
        r"말했잖",                           # 간다고 말했잖아
        r"했잖",                             # 내가 아까 했잖아
        r"잘못",                             # 잘못 이해했어
        r"틀렸",                             # 그 값 틀렸어
        r"왜.{0,20}?(?:했|됐|한 거|된 거)",  # 왜 이걸 삭제했어
    ],
    "explanation": [
        r"왜냐면",                           # 왜냐면 BE가 null을 줄 수 있어
        r"이유는",                           # 이유는 캐시 때문이야
        r"기준은",                           # 기준은 기획 의도야
        r"원칙은",                           # 원칙은 한 PR에 한 기능
        r"나라면",                           # 나라면 훅으로 뺄 듯
        r"[가-힣]야지",                      # 기획 의도를 봐야지 / 이렇게 해야지
        r"[가이게] 맞아",                    # 이쪽이 맞아 / 그게 맞아
        r"보다.{1,20}?가",                   # A보다 B가 낫다
        r"하지 않니",                        # 이걸 먼저 하지 않니?
        r"않을까",                           # 훅으로 빼는 게 낫지 않을까
    ],
    "decision": [
        r"로 가자",                          # A로 가자
        r"로 하자",                          # 2안으로 하자
        r"로 결정",                          # B안으로 결정
        r"(?<!미)확정",                      # 이 스펙으로 확정  (미확정 is not)
    ],
    "meta": [
        r"기억해",                           # 이거 기억해
        r"문서에 적어",                      # 문서에 적어둬
        r"기입",                             # AGENTS.md에 기입해
        r"(?i:AGENTS\.md)",                  # AGENTS.md에 추가해
        r"(?i:CLAUDE\.md)",                  # CLAUDE.md에 써줘
        r"원칙은",                           # 원칙은 ... (also explanation)
    ],
}

# Recorded for weighting downstream, never a kind ("앞으로 진행해" is not knowledge).
WEIGHT_WORDS = ("항상", "앞으로")

_ARROW_RE = re.compile(ARROW_PATTERN)
_KIND_RES = {kind: [re.compile(p) for p in patterns]
             for kind, patterns in KIND_PATTERNS.items()}


@dataclass
class Signals:
    kinds: set = field(default_factory=set)   # subset of KIND_PATTERNS keys
    arrow: bool = False
    weight: list = field(default_factory=list)


def detect(text: str) -> Signals:
    kinds = {kind for kind, regexes in _KIND_RES.items()
             if any(r.search(text) for r in regexes)}
    return Signals(
        kinds=kinds,
        arrow=bool(_ARROW_RE.search(text)),
        weight=[w for w in WEIGHT_WORDS if w in text],
    )


def is_candidate(text: str, sig: Signals) -> bool:
    return bool(sig.kinds) and (len(text) <= MAX_CANDIDATE_CHARS or sig.arrow)
