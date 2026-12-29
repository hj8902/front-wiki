---
layer: wiki
type: judgment
title: 사양의 근거는 BE 값이 아니라 기획 의도다
topic: 기획·플로우
status: approved
scope:
  paths: []
  tasks:
    - plan
    - implement
always: false
pre_read: false
evidence:
  count: 3
  root_sessions: 2
  last: 2026-10-01
created: 2026-10-21
updated: 2026-10-21
---
# 사양의 근거는 BE 값이 아니라 기획 의도다

## 요지
동작·분기를 정할 때 BE 응답 값이나 필드 이름을 근거로 삼지 않는다. 기획 의도(설계자료)를 확인해 그것을 근거로 삼는다. 명세에 없는 동작을 구현자의 해석으로 넣지 않는다.

## 왜
BE 값도 기획에 따라 바뀔 수 있고 틀릴 수 있다. 응답 모양에서 역산한 동작은 기획이 바뀌는 순간 근거를 잃는다.

## 적용
- 지표를 어느 시점에 보낼지 같은 해석 문제는 BE가 아니라 기획에 확인한다.
- 기본 규칙(명세에 적힌 흐름)을 지키고, 예외는 BE·기획과 확인한 뒤 넣는다.
- 나쁜 예: 응답에 특정 상태값이 오면 "아마 이 단계는 건너뛰어도 되겠지"로 분기를 추가한다.

## 관련
- [[read-the-spec-rules-before-implementing]]
- [[confirm-server-field-semantics-before-gating-ui]]
