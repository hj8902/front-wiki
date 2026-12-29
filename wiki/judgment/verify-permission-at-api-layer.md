---
layer: wiki
type: judgment
title: 권한 기능은 화면 가림만이 아니라 API 층까지 확인한다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - review
    - qa
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-10-22
created: 2026-10-26
updated: 2026-10-26
---
# 권한 기능은 화면 가림만이 아니라 API 층까지 확인한다

## 요지
관리자 전용 같은 권한 기능은 메뉴·화면이 숨겨지는지만 보지 말고, 권한 없는 계정으로 API를 직접 호출해 막히는지 확인한다.

## 왜
- 화면에서 감춰도 API가 열려 있으면 권한이 실제로는 없는 것이기 때문이다. 화면만 확인하면 이 차이가 드러나지 않는다.

## 적용
- 좋은 예: 권한 없는 계정 토큰으로 API를 호출해 403 등 거절을 확인하고, 열려 있으면 BE에 알린다.
- 나쁜 예: 메뉴가 안 보이니 권한 처리가 끝났다고 보고한다.

## 관련
