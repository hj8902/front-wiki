---
layer: wiki
type: judgment
title: "주석은 그 파일만 읽고 이해할 수 있게, 코드가 말하지 못하는 \"왜\"를 쓴다"
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - review
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 0
  last:
created: 2026-10-21
updated: 2026-10-21
---
# 주석은 그 파일만 읽고 이해할 수 있게, 코드가 말하지 못하는 "왜"를 쓴다

## 요지
주석은 그 파일만 읽는 사람이 이해할 수 있게 내용을 먼저 쓰고 참조(티켓·문서)는 뒤에 붙인다. "무엇을 하는지"는 코드가 말하므로 비직관적 선택의 근거, 깨지기 쉬운 전제, 의도적 한계를 적는다.

## 왜
티켓 ID나 회의록 이름만 적은 주석은 그 문서에 접근할 수 없는 리뷰어와 6개월 뒤의 작성자에게 아무것도 설명하지 못한다. 코드와 어긋난 주석은 없는 것보다 나쁘다.

## 적용
- 좋은 예: `// 서버가 빈 배열과 null을 다르게 취급해서 여기서 구분한다 (TICKET-123)`
- 나쁜 예: `// TICKET-123 참고`
- 로직을 바꿀 때 근처 주석이 아직 맞는지 확인한다.

## 관련
- [[no-comments-for-hypothetical-code]]
- [[cross-verify-docs-and-code]]
