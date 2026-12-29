---
layer: wiki
type: judgment
title: 확인용 스크린샷·로그·메모 파일은 커밋 전에 모두 제거한다
topic: 커밋·배포
status: approved
scope:
  paths: []
  tasks:
    - commit
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 1
  last: 2026-09-28
created: 2026-10-21
updated: 2026-10-21
---
# 확인용 스크린샷·로그·메모 파일은 커밋 전에 모두 제거한다

## 요지
작업 중 만든 스크린샷, 콘솔 로그 폴더, 메모 파일 같은 확인용 산출물은 커밋에 섞지 않고 커밋 전에 제거한다. 내가 만들지 않은 untracked 파일은 무엇인지 사용자에게 확인한다.

## 왜
부산물이 커밋되면 팀 전체 레포에 쌓인다. `.gitignore`로 덮으면 같은 자리에 계속 쌓이고 아무에게도 안 보인다.

## 적용
- 임시 파일은 애초에 스크래치패드(레포 밖)에 만든다.
- 지우기 전에 내용을 읽어 조사 결과가 들어 있으면 메모리·문서로 옮긴 뒤 지운다.
- 커밋 직전 `git status`의 `??` 줄을 훑는다.
- 나쁜 예: 확인용 스크린샷 폴더를 `.gitignore`에 추가하고 넘어간다.

## 관련
- [[dont-commit-test-data-unasked]]
- [[cross-verify-docs-and-code]]
