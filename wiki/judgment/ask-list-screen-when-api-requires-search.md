---
layer: wiki
type: judgment
title: 검색 필수 API면 목록 화면이 성립하는지 먼저 묻는다
topic: 기획·플로우
status: approved
scope:
  paths: []
  tasks:
    - design
    - implement
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 2
  last: 2026-10-26
created: 2026-10-26
updated: 2026-10-26
---
# 검색 필수 API면 목록 화면이 성립하는지 먼저 묻는다

## 요지
목록 화면을 요청받았는데 목록 API가 검색 조건을 필수로 받으면, 첫 화면에 목록을 보여줄 수 없다. 이때는 첫 화면을 검색 화면으로 두고 검색 결과로 목록을 보여줘도 되는지 구현 전에 기획에 묻는다.

## 왜
- 진입 시 전체 목록을 띄울 API가 없기 때문이다. 요청대로 만들 수 없는 화면을 임의로 바꿔 구현하면 기획 의도와 어긋난다.

## 적용
- 좋은 예: "API가 검색어 필수라 첫 화면은 검색창만 두고, 검색하면 목록을 보여주면 될까요?"라고 묻고 진행한다.
- 나쁜 예: 빈 검색어로 API를 억지 호출하거나, 묻지 않고 검색 화면으로 바꿔 만든다.

## 관련
