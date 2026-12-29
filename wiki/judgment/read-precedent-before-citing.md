---
layer: wiki
type: judgment
title: 선례라고 인용하기 전에 그 파일을 먼저 읽는다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - implement
    - report
always: true
pre_read: false
line: 선례라고 인용하기 전에 그 파일을 실제로 읽어 확인한다.
asks:
  - 선례가 있다고 말해도 되나
  - 기존 코드가 이렇게 한다고 인용해도 되나
  - 선례를 어떻게 확인하나
evidence:
  count: 2
  root_sessions: 1
  last: 2026-09-14
created: 2026-10-21
updated: 2026-12-28
---
# 선례라고 인용하기 전에 그 파일을 먼저 읽는다

## 요지
"이 레포의 선례"라고 인용할 때는 기억에 의존하지 않고 그 파일을 실제로 열어 확인한 뒤 경로·줄번호와 함께 방금 읽은 내용으로만 인용한다.

## 왜
잘못 인용한 선례는 되돌리는 데 왕복이 여러 번 든다. 인용한 코드가 결함일 수도 있으므로 의도된 관례인지도 따져야 한다.

## 적용
- "이 앱에는 X가 있다/없다"는 전수 grep으로 확인한다. 관례를 주장하려면 같은 성격의 화면들을 훑는다.
- 확인하지 못했으면 "미확인"으로 적는다.
- 나쁜 예: "다른 화면도 이렇게 합니다"를 파일을 열지 않고 말한다.

## 관련
- [[ground-descriptions-in-code]]
- [[reuse-library-mechanisms-before-building]]
- [[state-why-before-reading-out-of-scope]]
