---
layer: wiki
type: judgment
title: 서버 문구가 기획과 다르면 프론트에서 갈아끼우지 말고 서버에 수정을 요청한다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - report
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 1
  last: 2026-10-07
created: 2026-10-21
updated: 2026-10-21
---
# 서버 문구가 기획과 다르면 프론트에서 갈아끼우지 말고 서버에 수정을 요청한다

## 요지
서버 에러 message를 그대로 화면에 띄우는 구조에서 기획 문구와 다르면 프론트가 코드별로 문구를 덮어쓰지 않는다. 서버에 수정을 요청하되, 에러 코드는 유지하고 현재 문구와 바꿀 문구를 코드별로 나란히 적어 보낸다.

## 왜
프론트가 덮어쓰면 같은 문구가 두 곳에 생겨 한쪽만 바뀌고, 서버가 문구를 고친 뒤에도 프론트의 낡은 덮어쓰기가 남는다.

## 적용
- 요청 형식: `코드 4001: "현재 문구" → "변경 문구"` 처럼 코드별 현재→변경 표.
- 나쁜 예: "기획 문구와 다르니 고쳐 달라"만 보내거나, 프론트에 코드→문구 매핑 테이블을 만든다.

## 관련
- [[server-is-single-source-of-verdicts]]
- [[copy-changes-go-to-designer]]
