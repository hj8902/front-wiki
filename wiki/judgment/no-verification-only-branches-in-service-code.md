---
layer: wiki
type: judgment
title: 확인·테스트만을 위한 분기를 서비스 코드에 넣지 않는다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - review
    - experiment
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-11-02
created: 2026-11-16
updated: 2026-11-16
---
# 확인·테스트만을 위한 분기를 서비스 코드에 넣지 않는다

## 요지
확인·테스트만을 위한 분기(URL 파라미터로 실험안 강제 진입 등)를 서비스 코드에 넣어 PR에 올리지 않는다. 환경 조건으로 운영을 막아도 마찬가지다.

## 왜
- 그런 분기는 테스트 코드나 마찬가지다.
- 플래그에 없는 실험안을 검증 환경에서 보려고 강제 진입 파라미터를 라우트에 넣었다가 되돌린 일이 있었다.
- 실험안을 플래그에 추가해 테스트하는 것은 기획 쪽 몫이다.

## 적용
- 실험안 화면은 스토리북으로 보여 준다.
- 검증 환경 확인은 플래그에 안을 추가하는 것(사람 몫)을 전제로 보고한다.
- PR 전에 diff에 확인용 코드가 남아 있지 않은지 본다.
- 스토리북 하네스처럼 번들에 들어가지 않는 코드는 해당하지 않는다.
- 나쁜 예: 운영이 아닐 때만 동작하는 강제 진입 쿼리 파라미터를 라우트에 넣는다.

## 관련
- [[never-change-production-code-for-tests]]
- [[remove-scratch-artifacts-before-commit]]
- [[config-candidates-with-decided-slot]]
