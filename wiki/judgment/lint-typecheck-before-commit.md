---
layer: wiki
type: judgment
title: 커밋 직전에 항상 lint와 타입 체크를 통과시킨다
topic: 커밋·배포
status: approved
scope:
  paths: []
  tasks:
    - commit
always: true
pre_read: false
line: 커밋 직전에 lint와 타입 체크를 돌려 통과를 확인한 뒤 커밋한다.
asks:
  - 커밋 전에 무엇을 돌려야 하나
  - lint 안 돌리고 커밋해도 되나
  - 타입 체크는 언제 하나
evidence:
  count: 1
  root_sessions: 1
  last:
created: 2026-10-21
updated: 2026-12-28
---
# 커밋 직전에 항상 lint와 타입 체크를 통과시킨다

## 요지
커밋 직전에 항상 lint와 타입 체크를 실행하고 정상 통과 출력을 확인한 뒤 커밋한다. 여러 커밋으로 나눌 때도 매 커밋 직전마다 반복한다.

## 왜
훅이 없는 환경(워크트리 등)이나 훅을 건너뛴 커밋은 깨진 상태를 히스토리에 남긴다. CI에서 발견하면 왕복이 한 번 더 든다.

## 적용
- 단일 앱이면 해당 앱 필터로, 여러 패키지면 루트에서 돌린다.
- 결과를 짧게 보고한다("lint·typecheck 통과").
- 통과는 커밋 조건이지 완료 조건이 아니다.

## 관련
- [[say-how-you-verified-and-pass-is-not-done]]
- [[switch-node-with-nvm-use]]
- [[use-full-worktree-paths]]
