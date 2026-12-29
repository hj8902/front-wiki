---
layer: wiki
type: judgment
title: 「확인했다」에는 무엇으로 확인했는지 붙이고, 타입·린트·테스트 통과를 완료로 보고하지 않는다
topic: 보고·소통
status: approved
scope:
  paths: []
  tasks:
    - report
    - test
always: false
pre_read: false
evidence:
  count: 3
  root_sessions: 2
  last: 2026-10-22
created: 2026-10-21
updated: 2026-10-26
---
# 「확인했다」에는 무엇으로 확인했는지 붙이고, 타입·린트·테스트 통과를 완료로 보고하지 않는다

## 요지
"확인했다"에는 수단을 붙인다(스토리북 픽스처로, 실 서버 응답으로, 실제 앱을 띄워). 타입·린트·테스트 통과는 "내가 쓴 대로 돈다"는 뜻이지 "맞다"는 뜻이 아니므로 완료로 보고하지 않는다.

## 왜
수단이 없는 "확인했다"는 읽는 사람이 신뢰 범위를 알 수 없다. 통과를 완료로 보고하면 실물과 대조하지 않은 구간이 완료로 둔갑한다.
- '따로 확인하지 못했다'던 항목을 뒤이어 확인한 것처럼 정리했다가 "이것도 확인한 거 맞아?"라는 질문을 받았다.

## 적용
- 완료라고 말하기 전에 해당 실물(실 API, 프로토타입)에 대조한다.
- 못 돌린 구간은 "인증 이후는 확인 못 했습니다"처럼 경계를 명시한다.
- 도구로 확인할 수 없는 것(예: 텍스트 추출로는 링크 메타데이터를 볼 수 없음)은 한계를 숨기지 않고 말한다. 사용자 지적을 수긍할 때도 직접 확인했는지 여부를 구분한다.

## 관련
- [[distinguish-confirmed-from-unverified]]
- [[lint-typecheck-before-commit]]
- [[verify-on-all-cases-not-one-sample]]
