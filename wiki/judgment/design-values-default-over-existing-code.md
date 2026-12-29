---
layer: wiki
type: judgment
title: 디자인 수치가 기존 코드와 다르면 디자인 값을 기본 적용한다
topic: 디자인·스토리북
status: approved
scope:
  paths: []
  tasks:
    - implement
    - design
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last:
created: 2026-10-21
updated: 2026-10-21
---
# 디자인 수치가 기존 코드와 다르면 디자인 값을 기본 적용한다

## 요지
디자인의 아이콘 크기·간격·패딩 수치가 기존 코드 값과 다르면 디자인 값을 기본 적용한다. 기존 값 유지를 "작업 범위 외"로 스스로 축소 판단하지 않는다.

## 왜
디자인 파일이 현재 의도의 원본이다. 기존 코드 값은 이전 디자인이거나 임의 값일 수 있고, 개발자가 "범위 외"로 남기면 디자인과 구현이 조용히 어긋난 채 남는다.

## 적용
- 유지할 구체적 이유(접근성·테스트·다른 화면과의 일관성)가 있을 때만 사용자에게 선택지로 올린다.
- 수치는 눈대중이 아니라 디자인 도구의 실제 값으로 확인한다.
- 나쁜 예: "기존 16px을 유지했습니다(범위 외)"라고 보고하고 넘어간다.

## 관련
- [[prototype-is-design-reference-not-engineering]]
- [[copy-changes-go-to-designer]]
