---
layer: wiki
type: judgment
title: API 준비 전 선구현에서도 생성 코드는 손으로 고치지 않는다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 1
  last: 2026-11-05
created: 2026-11-16
updated: 2026-11-16
---
# API 준비 전 선구현에서도 생성 코드는 손으로 고치지 않는다

## 요지
스펙에 아직 없는 값이 필요해도 자동 생성된 API 코드에 손으로 써 넣지 않는다. 선구현은 API 응답을 가정한 타입·상수·목을 앱 코드에 따로 두어 해결하고, 스펙이 올라오면 재생성으로 맞춘다.

## 왜
- 선구현은 당장 동작하는 것을 만드는 일이 아니라 API가 준비되기 전에 미리 구현하는 단계다. 생성물을 건드리지 않고도 충분히 가능하다.
- 추측한 이름을 생성물에 넣으면 타입이 통과해 틀린 값이 빌드에서 잡히지 않는다. 실제로 틀린 값이 개발 환경까지 배포된 일이 있었다.

## 적용
- 선례가 있어도, 스펙에 값이 아직 없어도, 별도 커밋으로 분리해도 손으로 쓰지 않는다.
- 스펙에 없는 값은 BE에 이름을 확인한다.
- 앱 쪽 타입에 예상 값을 더하고, 값은 상수 한 곳에 모아 "BE 확정 전 가정"이라고 적는다. 화면은 스토리 목으로 확인한다.
- 스펙이 올라오면 재생성으로 맞추고 가정을 지운다.
- 재생성은 필요한 API만 필터해서 한다. 대상 API 목록을 먼저 보여 준다.
- 레포 규칙에 손수정 금지가 있으면 스스로 예외를 만들지 않는다.

## 관련
- [[use-generated-api-clients-not-raw-calls]]
- [[ask-undefined-spec-fields-propose-unified-shape]]
- [[never-hand-edit-pnpm-lock]]
- [[read-precedent-before-citing]]
