---
layer: wiki
type: implementation
title: 컨테이너 너비 제약이 있으면 시안의 고정 px 대신 100%로 채운다
topic: 디자인·스토리북
status: approved
scope:
  paths: []
  tasks:
    - implement
    - review
always: false
pre_read: false
asks:
  - 시안의 고정 px 너비를 그대로 옮겨도 되나
  - max-width를 시안대로 넣어야 하나
evidence:
  count: 2
  root_sessions: 2
  last: 2026-11-23
created: 2026-10-26
updated: 2026-12-28
---
# 컨테이너 너비 제약이 있으면 시안의 고정 px 대신 100%로 채운다

## 요지
시안의 고정 px 너비나 `max-width`는 최소·최대 폭이 정해진 컨테이너 안이라면 그대로 옮기지 않고 100%로 채운다. 폭의 한계는 앱 레이아웃이 정한다.

## 왜
시안이나 프로토타입의 고정 폭은 한 화면 크기에 맞춰 붙은 값일 수 있고 반응형을 고려하지 않았을 수 있다. 그대로 옮기면 다른 폭의 화면에서 그 요소만 좁아 보이거나 넘친다. 컨테이너가 이미 폭을 제한하므로 고정값을 한 번 더 걸 이유가 없다.

## 적용
- 시안에서 px 폭이나 `max-w`를 가져오기 전에, 그 값이 디자인 의도인지 시안을 만들다 붙은 값인지 먼저 가른다.
- 좋은 예: 내용은 `w-full`로 두고 최소·최대 폭은 화면 레이아웃 컴포넌트에 맡긴다.
- 나쁜 예: 시안의 `max-w-[300px]`를 그대로 옮겨 목록만 안으로 들어가 보이게 한다.

## 관련
- [[precedent-purpose-differs-by-area]]
- [[prototype-css-class-styles-carry-over]]
