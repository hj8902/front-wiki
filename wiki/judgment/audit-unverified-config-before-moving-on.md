---
layer: wiki
type: judgment
title: 추측으로 넣은 설정값과 한 번도 안 돌린 코드는 다음 단계 전에 검증한다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - implement
    - review
    - setup
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 1
  last: 2026-09-18
created: 2026-10-21
updated: 2026-10-21
---
# 추측으로 넣은 설정값과 한 번도 안 돌린 코드는 다음 단계 전에 검증한다

## 요지
추측으로 고른 설정값과 한 번도 안 돌린 코드는 다음 단계 전에 출처나 실행으로 검증한다. 플랜에서 복사한 값, 만들어 놓고 동작을 보지 않은 코드가 대상이다.

## 왜
추측값은 다음 단계의 전제가 되어 틀린 채로 굳는다. 나중에 발견하면 그 위에 쌓인 작업까지 되돌려야 한다. 검증 중 틀린 것이 하나 나오면 같은 방식으로 넣은 다른 값도 틀렸을 가능성이 높다.

## 적용
- 감사는 기억이 아니라 주장 하나하나를 출처(문서·소스·실행 결과)와 대조해서 한다.
- 검증 중 또 틀린 것이 나오면 추측성 항목이 더 남아 있다는 신호로 보고 남은 주장을 전부 대조한다.
- 나쁜 예: 플랜에 적힌 포트·키 이름을 그대로 넣고 "플랜에 있었다"를 근거로 넘어간다.

## 관련
- [[vite-env-var-three-places]]
- [[say-how-you-verified-and-pass-is-not-done]]
