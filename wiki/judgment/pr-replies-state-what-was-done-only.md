---
layer: wiki
type: judgment
title: PR 답글에는 인사·설득 문장 없이 한 일만 적는다
topic: 리뷰
status: approved
scope:
  paths: []
  tasks:
    - review
    - pr-reply
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 0
  last:
created: 2026-11-16
updated: 2026-11-16
---
# PR 답글에는 인사·설득 문장 없이 한 일만 적는다

## 요지
PR 리뷰 답글에 인사와 내 선택을 설득하는 이유 문장을 쓰지 않는다. 리뷰어가 제시한 안과 다르게 반영했어도 무엇을 어떻게 했는지와 확인한 사실만 적는다.

## 왜
- 사용자가 답글에서 인사 문장과 설득 문장을 직접 지우고 그런 문장을 쓰지 말라고 지시했다.
- 추정: 리뷰어가 이미 안을 제시한 자리에서 설득은 필요 없는 말이다.

## 적용
- 답글에는 결정과 확인한 사실만 남긴다.
- 사용자가 글을 고치면 지운 문장을 쓰지 말라는 신호로 읽는다. 같은 유형을 다시 쓰지 않는다.
- 나쁜 예: "리뷰 감사합니다. 이 정보도 사용자가 알아야 한다고 생각해서 그대로 두었습니다."
- 좋은 예: "빈 값일 때도 항목을 표시하도록 바꿨습니다. 스토리 두 개로 확인했습니다."

## 관련
- [[answer-review-comments-on-pr-as-part-of-review]]
- [[commit-and-push-before-replying]]
- [[dont-explain-obvious-principles]]
