---
layer: wiki
type: judgment
title: 서버 필드의 의미로 UI를 막거나 열 때는 응답 모양에서 추측하지 않고 명세·BE에 계산 방식을 확인한다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - implement
    - debug
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-10-08
created: 2026-10-21
updated: 2026-10-21
---
# 서버 필드의 의미로 UI를 막거나 열 때는 응답 모양에서 추측하지 않고 명세·BE에 계산 방식을 확인한다

## 요지
서버 필드의 의미가 화면의 막힘·열림을 정하면, 응답 모양만 보고 의미를 추측해 확정하지 않는다. 명세를 읽거나 백엔드에 "이 값은 어떻게 계산되나요"를 먼저 묻는다.

## 왜
응답 몇 개로 추측한 의미는 정상 순서에서만 맞는 경우가 많다. 순서를 바꾼 경로나 경계 케이스에서 사용자를 잘못 막거나 잘못 통과시킨다.

## 적용
- 확인 순서: 명세의 필드 설명 → 백엔드에 계산 방식 질문 → 그 다음에 구현.
- 정상 순서만이 아니라 순서를 바꾼 경로(뒤로 갔다 다시 오기, 재진입)도 확인한다.
- 원칙을 적용할 때 확인한 근거 범위를 넘겨 일반화하지 않는다.

## 관련
- [[distinguish-confirmed-from-unverified]]
- [[ground-decisions-in-planning-intent-not-be-value]]
