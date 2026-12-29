---
layer: wiki
type: judgment
title: 당연한 엔지니어링 원칙을 설명하거나 설득하지 않는다
topic: 보고·소통
status: approved
scope:
  paths: []
  tasks:
    - report
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-10-08
created: 2026-10-21
updated: 2026-10-21
---
# 당연한 엔지니어링 원칙을 설명하거나 설득하지 않는다

## 요지
당연한 엔지니어링 원칙을 사용자에게 설명하거나 설득하지 않는다. "확정 전 입력은 화면 상태로 둔다", "API 요청은 최소화한다" 같은 것을 "~가 맞다고 봐요"처럼 말하지 않는다. 원인·사실·영향·바뀌는 동작만 말한다.

## 왜
사용자는 이미 아는 원칙을 다시 듣느라 시간을 쓰고, 설득조는 결론을 낸 사항을 재논의하는 것처럼 읽힌다.

## 적용
- 사용자가 이미 결론을 낸 것은 재확인 없이 진행한다.
- 좋은 예: "입력값은 확정 전까지 로컬 상태에 두고 확정 시 한 번 저장합니다."
- 나쁜 예: "일반적으로 확정 전 입력은 서버에 보내지 않는 것이 좋다고 봐요. 그래서…"

## 관련
- [[dont-escalate-settled-questions]]
- [[explain-changes-with-code-concisely]]
