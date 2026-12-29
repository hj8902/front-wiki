---
layer: wiki
type: design
title: 서버가 판정을 주면 앱은 같은 규칙을 두 벌 들지 않는다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - design
    - review
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 2
  last: 2026-10-01
created: 2026-10-21
updated: 2026-10-21
---
# 서버가 판정을 주면 앱은 같은 규칙을 두 벌 들지 않는다

## 요지
서버가 판정·계산(결과 분류, 날짜, 요약 문구, 다음 단계)을 내려주면 앱은 그 값을 따른다. 같은 규칙을 앱 코드로 다시 들지 않는다.

## 왜
같은 판정이 두 곳에 있으면 관리가 어렵고, 어긋나는 날 사용자를 잘못된 화면으로 보낸다. 서버가 흐름을 이끄는데 앱이 자체 순서를 끼워 넣으면 두 주체가 번갈아 정해 순서가 꼬인다.

## 적용
- 좋은 예: 서버가 `nextStep`을 주면 앱은 그것만 그린다. 앱이 주도하는 "다시 확인" 단계를 두지 않는다.
- 나쁜 예: 서버가 준 배송 가능 여부를 앱이 주소로 다시 계산해 덮어쓴다.
- 서버 값이 틀린 것 같으면 앱에서 보정하지 말고 서버에 수정을 요청한다.

## 관련
- [[dont-guard-against-server-invariant-violations]]
- [[request-server-copy-changes-not-client-overrides]]
- [[cross-cutting-concern-single-layer]]
