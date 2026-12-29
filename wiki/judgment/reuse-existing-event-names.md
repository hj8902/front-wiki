---
layer: wiki
type: judgment
title: 기존 이벤트 로그명이 있으면 새 이름을 만들지 않고 재사용한다
topic: 실험·이벤트
status: approved
scope:
  paths: []
  tasks:
    - analytics
    - implement
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 0
  last:
created: 2026-10-21
updated: 2026-10-21
---
# 기존 이벤트 로그명이 있으면 새 이름을 만들지 않고 재사용한다

## 요지
이벤트 로그를 추가할 때 기존 이벤트 타입에 같은·유사한 이벤트가 있는지 먼저 확인하고 있으면 그대로 재사용한다. 사용자가 "그대로 해줘"라고 하면 기존 이벤트명을 유지하라는 뜻이다.

## 왜
비슷한 이름의 이벤트가 늘어나면 분석 쪽에서 어느 것을 봐야 하는지 알 수 없고, 과거 데이터와 끊긴다.

## 적용
- 추가 전 이벤트 타입 정의를 grep한다.
- 나쁜 예: `button_click`이 있는데 `cta_click`을 새로 만든다.

## 관련
- [[check-placeholders-before-adding-identifier]]
