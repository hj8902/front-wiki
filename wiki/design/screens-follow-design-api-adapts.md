---
layer: wiki
type: design
title: API를 붙일 때 화면은 디자인대로 두고 API 응답을 화면에 맞춰 변환한다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks: []
always: false
pre_read: false
asks:
  - API 응답이 디자인과 다르면 화면을 바꾸나
  - 서버 구조에 화면을 맞춰도 되나
evidence:
  count: 1
  root_sessions: 1
  last: 2026-11-24
created: 2026-12-28
updated: 2026-12-28
---
# API를 붙일 때 화면은 디자인대로 두고 API 응답을 화면에 맞춰 변환한다

## 요지
API를 붙일 때 화면을 API 구조에 맞춰 바꾸지 않는다. 화면은 디자인대로 구현하고 응답과 요청을 화면에 맞춰 변환한다. 구조상 맞출 수 없으면 화면을 고치지 않고 서버 쪽에 API 수정을 요청한다.

## 왜
화면은 기획과 디자인이 정한 것이고 API는 그 화면을 채우는 수단이다. 서버 구조에 맞춰 화면을 건너뛰거나 다른 모양으로 바꾸면 정해진 흐름이 구현 사정으로 바뀐다.

## 적용
- 서버 모양이 디자인과 다르면 먼저 프론트의 변환으로 맞출 수 있는지 본다.
- 변환으로 안 되면 그 화면은 디자인 그대로 두고 서버 수정 요청 초안을 만든다.
- 디자인에 없는 서버 상태(안내 화면 등)만 디자인 요청 대상이다.
- 나쁜 예: 서버 응답에 그 값이 없다는 이유로 입력 화면을 건너뛰게 만든다.

## 관련
- [[dont-guard-against-server-invariant-violations]]
- [[precedent-purpose-differs-by-area]]
