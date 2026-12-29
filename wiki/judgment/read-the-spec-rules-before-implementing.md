---
layer: wiki
type: judgment
title: 기획 규칙 문서가 있으면 그것을 먼저 읽고 그대로 구현한다
topic: 요청 해석·범위
status: approved
scope:
  paths: []
  tasks:
    - implement
    - plan
always: false
pre_read: false
evidence:
  count: 4
  root_sessions: 3
  last: 2026-10-07
created: 2026-10-21
updated: 2026-10-21
---
# 기획 규칙 문서가 있으면 그것을 먼저 읽고 그대로 구현한다

## 요지
분기 규칙이 기획·프로토타입 문서에 적혀 있으면 추론으로 동작을 정하지 않고 그 문서를 읽어 그대로 구현한다. 문서와 데이터가 어긋나면 어긋난다고 보고한다.

## 왜
문서가 있는데 추론으로 구현하면 기획과 다른 동작이 나오고, 사용자가 바로 알아챈다. 추론한 동작을 설명하는 비용이 문서를 읽는 비용보다 크다.

## 적용
- "해당 없음" 같은 분기 처리는 프로토타입 동작과 대조해 같게 만든다.
- 프로토타입에 없는 UI를 임의로 추가하지 않는다.
- 문서와 데이터가 어긋나면 임의로 택하지 말고 어긋난다고 보고한다.

## 관련
- [[ground-decisions-in-planning-intent-not-be-value]]
- [[prototype-is-design-reference-not-engineering]]
- [[follow-doc-pointers-and-list-unread-files]]
