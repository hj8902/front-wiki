---
layer: wiki
type: judgment
title: 새 식별자를 추가하기 전에 같은 성격의 placeholder·TODO가 있는지 확인하고 묻는다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last:
created: 2026-10-21
updated: 2026-10-21
---
# 새 식별자를 추가하기 전에 같은 성격의 placeholder·TODO가 있는지 확인하고 묻는다

## 요지
상수·함수·타입을 새로 추가하기 전에 같은 도메인의 placeholder·TODO를 찾는다. 같은 모양의 placeholder가 살아 있거나 "신규"인지 불명확하면 자동 모드라도 멈추고 묻는다.

## 왜
기존 placeholder의 진짜 값을 "새 항목"으로 추가하면 같은 것이 두 개가 되고, 나중에 어느 쪽이 쓰이는지 정리하는 비용이 질문 한 번보다 훨씬 크다.

## 적용
- 추가 전 grep: 같은 도메인의 `TODO`, `placeholder`, 임시값.
- 묻는 조건: 같은 shape의 placeholder가 있다 / 추가 후 사용처가 없다 / 요청이 "추가"만 말하고 "신규"를 명시하지 않았다 / 함께 온 엔티티 관계가 불명확하다.
- 질문 형태: "기존 X의 진짜 값인가요, 별개인가요?"

## 관련
- [[reuse-existing-event-names]]
- [[questions-come-with-problem-fix-and-side-effects]]
