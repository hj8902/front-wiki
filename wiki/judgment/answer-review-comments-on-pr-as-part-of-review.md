---
layer: wiki
type: judgment
title: PR 리뷰 검토는 해당 코멘트에 답변을 다는 것까지 한 묶음이고 Suggestion은 보지 않는다
topic: 리뷰
status: approved
scope:
  paths: []
  tasks:
    - review
    - pr
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-09-30
created: 2026-10-21
updated: 2026-10-21
---
# PR 리뷰 검토는 해당 코멘트에 답변을 다는 것까지 한 묶음이고 Suggestion은 보지 않는다

## 요지
PR 리뷰 지적을 검토·반영했으면 해당 리뷰 코멘트에 답변을 다는 것까지 한 묶음으로 한다. "댓글 달까요?"를 따로 묻지 않는다. Should Fix 이상만 대상이고 Suggestion은 검토하지도 보고하지도 않는다.

## 왜
반영만 하고 답변을 남기지 않으면 리뷰어가 다시 확인해야 하고, 기각 사유가 코드 밖 어디에도 남지 않는다. Suggestion까지 다루면 중요한 지적이 노이즈에 묻힌다.

## 적용
- 반영한 건: 무엇을 어떻게 고쳤는지와 커밋 SHA.
- 반영 안 한 건: 근거(파일:줄)와 이유.
- 답변은 커밋·푸시 이후에만 단다.
- 나쁜 예: Suggestion을 "남은 것"으로 보고한다.

## 관련
- [[commit-and-push-before-replying]]
- [[validate-review-comments-by-measurement]]
