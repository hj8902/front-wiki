---
layer: wiki
type: implementation
title: 워크트리에서는 파일 경로와 실행 명령 모두 워크트리 전체 경로를 쓴다
topic: 도구·환경
status: approved
scope:
  paths: []
  tasks:
    - implement
    - commit
    - test
always: false
pre_read: true
line: 워크트리 작업 중에는 파일 경로·명령 대상 모두 워크트리 전체 경로를 쓴다.
evidence:
  count: 2
  root_sessions: 2
  last:
created: 2026-10-21
updated: 2026-10-21
---
# 워크트리에서는 파일 경로와 실행 명령 모두 워크트리 전체 경로를 쓴다

## 요지
git worktree에서 작업할 때는 파일 읽기·편집 경로와 `cd`·`git`·`pnpm` 대상에 반드시 워크트리 전체 경로를 쓴다. 시작 전에 브랜치를 확인하고 의존성을 설치한다.

## 왜
메인 저장소 경로로 편집하면 변경이 메인 working tree에 쌓이고 커밋이 main에 들어간다. 메인에서 dev 서버·타입 체크·lint를 돌리면 바뀌지 않은 코드를 검사해 "반영 안 됨"으로 보인다. 잘못 쌓인 변경을 되살리려면 stash·백업 브랜치를 거쳐야 한다.

## 적용
- 작업 전 `git -C <worktree> rev-parse --abbrev-ref HEAD`로 브랜치를 확인한다.
- 워크트리에는 `node_modules`가 없으니 `pnpm install`을 먼저 한다.
- husky 훅이 없으면 수동으로 lint·typecheck를 돌린 뒤 `--no-verify`로 커밋한다.
- 나쁜 예: 워크트리를 만들어 놓고 원본 레포 경로로 Edit·Bash를 계속 보낸다.

## 관련
- [[lint-typecheck-before-commit]]
