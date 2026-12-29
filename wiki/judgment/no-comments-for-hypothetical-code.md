---
layer: wiki
type: judgment
title: 아직 없는 파라미터·기능을 가정한 주석과 가드를 넣지 않는다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - review
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 1
  last: 2026-09-14
created: 2026-10-21
updated: 2026-10-21
---
# 아직 없는 파라미터·기능을 가정한 주석과 가드를 넣지 않는다

## 요지
아직 존재하지 않는 파라미터나 기능을 가정한 경고 주석, 일어나지 않는 일에 대한 방어 가드를 넣지 않는다. 주석은 현재 코드가 왜 이런지를 적는 것이고 미래 지침이 아니다.

## 왜
가정에 기반한 주석·가드는 그 기능을 붙일 사람의 판단을 선점하고, 실제로는 실행되지 않는 코드가 쌓인다. 선례 패턴은 모양이 같다고 근거가 되지 않는다.

## 적용
- 가드는 증상을 실제로 재현했을 때만 넣는다.
- 선례 패턴을 가져올 때는 그 선례가 왜 필요했는지 확인한다.
- 안 쓰는 헬퍼·핸들러·prop은 만들지 않고, 있으면 지운다.
- 진짜 걱정되면 주석이 아니라 구조(타입·불변식)로 막는다.

## 관련
- [[comments-standalone-explain-why]]
- [[dont-guard-against-server-invariant-violations]]
- [[dont-flag-missing-env-fallback-in-review]]
