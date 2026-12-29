---
layer: wiki
type: judgment
title: 변경 설명은 긴 산문 대신 코드로 간결하게 한다
topic: 보고·소통
status: approved
scope:
  paths: []
  tasks:
    - report
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 2
  last: 2026-09-08
created: 2026-10-21
updated: 2026-10-21
---
# 변경 설명은 긴 산문 대신 코드로 간결하게 한다

## 요지
무엇을·왜·어떻게 바꿨는지 설명할 때는 긴 산문 대신 이전/이후 코드 조각과 짧은 문장으로 보인다. 선례 없이 스스로 정한 결정은 말로 요약하지 말고 해당 코드를 그대로 보여 확인받는다.

## 왜
산문 요약은 읽는 사람이 실제 코드와 대조해야 하고, 요약 과정에서 결정의 세부가 빠진다. 코드는 그 자체로 정확하다.

## 적용
- 형식: 한 줄 설명 → before/after 코드 블록 → 영향 한 줄.
- 나쁜 예: 세 문단으로 변경 의도를 서술하고 코드는 보이지 않는다.

## 관련
- [[dont-explain-obvious-principles]]
- [[questions-come-with-problem-fix-and-side-effects]]
