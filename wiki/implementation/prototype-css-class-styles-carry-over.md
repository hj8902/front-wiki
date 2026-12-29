---
layer: wiki
type: implementation
title: 시안 코드를 옮길 때 CSS 클래스가 주는 스타일까지 옮기고 계산값으로 대조한다
topic: 디자인·스토리북
status: approved
scope:
  paths: []
  tasks: []
always: false
pre_read: false
asks:
  - 시안 코드를 옮길 때 무엇까지 옮기나
  - 시안과 같은지 어떻게 확인하나
evidence:
  count: 1
  root_sessions: 1
  last: 2026-12-14
created: 2026-12-28
updated: 2026-12-28
---
# 시안 코드를 옮길 때 CSS 클래스가 주는 스타일까지 옮기고 계산값으로 대조한다

## 요지
시안 코드를 옮길 때는 JSX에 적힌 props만 보지 않는다. 같은 요소의 클래스가 별도 CSS 파일에서 주는 스타일(라운드·테두리·그림자·줄 높이·상태별 배경)까지 옮긴다. 옮기지 않은 것은 PR 본문에 하나씩 적는다.

## 왜
카드 모양이나 줄 높이처럼 클래스에만 있는 스타일은 JSX를 읽어서는 보이지 않는다. 앱의 기본 줄 높이가 시안과 다르면 줄 높이를 주지 않은 문구는 높이가 달라진다. 에러 없이 렌더되는지만 보는 확인으로는 이런 누락을 잡지 못한다.

## 적용
- 시안 요소마다 브라우저에서 계산된 스타일(크기·여백·라운드·그림자·줄 높이·색)을 뽑아 로컬 화면과 숫자로 대조한 뒤 "확인"이라고 쓴다.
- 상태별 규칙(`[data-...]`)이 있으면 상태마다 대조한다.
- 나쁜 예: JSX props만 옮기고, 클래스에 있던 라운드와 그림자가 빠진 것을 PR에 적지 않는다.

## 관련
- [[fluid-width-within-container-limits]]
- [[screens-follow-design-api-adapts]]
