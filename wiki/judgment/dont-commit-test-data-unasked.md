---
layer: wiki
type: judgment
title: 테스트·더미 데이터는 지시 없이 커밋하지 않는다
topic: 커밋·배포
status: approved
scope:
  paths: []
  tasks:
    - commit
    - test
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last:
created: 2026-10-21
updated: 2026-11-19
---
# 테스트·더미 데이터는 지시 없이 커밋하지 않는다

## 요지
"테스트 데이터를 넣어줘"는 워킹트리에 임시로 넣으라는 뜻이지 커밋 지시가 아니다. 디버그 로그·더미 데이터·픽스처는 기본 미커밋이다. 요청에 들어 있을 때만 커밋한다(예: "BE API가 아직 없으니 더미 데이터로 개발해서 올려줘").

## 왜
임시 데이터가 커밋되면 팀 전체 히스토리에 남고, 누가 왜 넣었는지 모른 채 쌓인다. 기존 코드베이스에 유사한 픽스처가 커밋돼 있어도 이번 것을 커밋할 근거는 아니다.

## 적용
- 요청에 "더미 데이터로 올려 달라"가 있으면 커밋한다. 없으면 커밋하지 않는다. 도구화가 유용해 보이면 커밋 전에 먼저 묻는다.
- 커밋 전 staged diff에서 `console.log`·더미 값 같은 오염을 검사한다.
- 나쁜 예: 확인용으로 넣은 하드코딩 응답을 기능 커밋에 함께 올린다.

## 관련
- [[commit-only-on-instruction]]
- [[remove-scratch-artifacts-before-commit]]
