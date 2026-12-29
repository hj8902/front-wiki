---
layer: wiki
type: judgment
title: "말보다 커밋이 먼저: PR 답변은 푸시 뒤에만 단다"
topic: 커밋·배포
status: approved
scope:
  paths: []
  tasks:
    - pr
    - review
    - report
always: true
pre_read: false
line: "PR 답변·코멘트·\"반영했다\" 보고는 커밋·푸시가 끝난 뒤에만 쓴다. 말보다 커밋이 먼저."
asks:
  - PR 코멘트에 답글을 언제 다나
  - 반영했다고 보고해도 되나
  - 리뷰 답변을 먼저 달아도 되나
evidence:
  count: 2
  root_sessions: 1
  last: 2026-09-14
created: 2026-10-21
updated: 2026-12-28
---
# 말보다 커밋이 먼저: PR 답변은 푸시 뒤에만 단다

## 요지
외부로 나가는 것(PR 답변·리뷰 코멘트·"반영했습니다" 보고)은 해당 코드를 커밋·푸시한 뒤에만 쓴다. 코드 없이 말만 먼저 올리지 않는다.

## 왜
"반영했다"는 말이 코드보다 먼저 나가면 읽는 사람은 없는 코드를 찾고, 푸시가 막히면 거짓 보고가 된다.

## 적용
- 순서: 검증(lint·typecheck) → 커밋 → 푸시 → 외부 답변.
- 커밋 지시 원칙과 충돌하면 외부 발화를 미루고 "답변 전에 커밋·푸시할까요?"를 먼저 묻는다.
- 세션 안의 보고는 해당하지 않는다. 제3자가 보는 곳만 해당한다.
- 푸시가 막히면 답변도 보류하고 알린다.

## 관련
- [[commit-only-on-instruction]]
- [[answer-review-comments-on-pr-as-part-of-review]]
