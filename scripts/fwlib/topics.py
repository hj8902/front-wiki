"""Page topics: the `topic:` frontmatter field and the order index sections appear in.

Every page carries one `topic` (a short Korean label such as `검증·확인`). Indexes group pages
under `## <topic>` headings (`fwlib.docs`). A list only fixes the *order* of known topics:
WIKI_TOPICS (workflow order) for `wiki`, the project's own `topics` in `.claude/fw-project.json`
(`projects.topic_order`) for `projects`. A topic not listed is still valid and goes after the
listed ones, alphabetically. Digest picks the topic when it judges a section (the lists double
as its suggestions); `approve` falls back to the page's current topic, then to DEFAULT_TOPIC.
"""
from __future__ import annotations

from typing import Sequence, Tuple

DEFAULT_TOPIC = "기타"

WIKI_TOPICS = (
    "요청 해석·범위",
    "기획·플로우",
    "코드 설계·구현",
    "검증·확인",
    "리뷰",
    "커밋·배포",
    "보고·소통",
    "실험·이벤트",
    "디자인·스토리북",
    "도구·환경",
)

def normalize(topic) -> str:
    """The topic label to file a page under (DEFAULT_TOPIC when missing or blank)."""
    text = str(topic).strip() if topic is not None else ""
    return text or DEFAULT_TOPIC


def order_key(topic: str, known: Sequence[str]) -> Tuple[int, str]:
    """Sort key: `known` topics in list order, then the others alphabetically, DEFAULT_TOPIC last."""
    if topic in known:
        return (list(known).index(topic), topic)
    if topic == DEFAULT_TOPIC:
        return (len(known) + 1, topic)
    return (len(known), topic)
