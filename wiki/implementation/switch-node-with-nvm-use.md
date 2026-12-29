---
layer: wiki
type: implementation
title: Node 버전은 PATH를 손대지 않고 nvm use로 바꾼다
topic: 도구·환경
status: approved
scope:
  paths: []
  tasks:
    - commit
    - setup
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 2
  last: 2026-10-15
created: 2026-10-21
updated: 2026-10-21
---
# Node 버전은 PATH를 손대지 않고 nvm use로 바꾼다

## 요지
커밋 훅이나 빌드가 특정 Node 버전을 요구하면 PATH를 직접 조작하지 말고 `nvm use <버전>`으로 전환한다. 훅은 `--no-verify`로 건너뛰지 않는다.

## 왜
PATH 접두사로 바꾼 Node는 셸·훅·서브프로세스마다 다르게 잡혀 "내 셸에서는 되는데 훅에서는 안 되는" 상태를 만든다. 훅을 건너뛰면 버전 문제가 검사 누락으로 바뀐다.

## 적용
- 좋은 예: `nvm use 22` 뒤 `pnpm install`·`git commit`.
- 나쁜 예: `PATH=/path/to/node22/bin:$PATH git commit` 또는 `git commit --no-verify`.
- 레포의 `engines` 요구 버전을 먼저 확인한다.

## 관련
- [[lint-typecheck-before-commit]]
- [[never-hand-edit-pnpm-lock]]
