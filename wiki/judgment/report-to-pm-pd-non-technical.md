---
layer: wiki
type: judgment
title: PM·PD 보고는 FE가 바꾼 것만 비기술적으로 단순하게 쓴다
topic: 보고·소통
status: approved
scope:
  paths: []
  tasks:
    - report
always: false
pre_read: false
evidence:
  count: 5
  root_sessions: 2
  last: 2026-09-21
created: 2026-10-21
updated: 2026-10-21
---
# PM·PD 보고는 FE가 바꾼 것만 비기술적으로 단순하게 쓴다

## 요지
PM·PD에게 변경사항을 보고할 때는 FE가 이번에 바꾼 것만 토대로, 기술 용어 없이 알아보기 쉽게 쓴다. 실제로 달라진 것과 달라지지 않은 것을 분명히 적고, 범위 밖 관찰은 섞지 않는다.

## 왜
"전부 바뀝니다" 같은 표현은 PM이 무엇이 바뀌었는지 다시 묻게 만든다. BE 데이터 문제 같은 범위 밖 관찰이 섞이면 받는 사람이 자기 일이 아닌 것을 떠안는다.

## 적용
- 확인·요청·결정 목록은 항목마다 세 가지를 통과한 것만 올린다: 이미 정했거나 반영한 것이 아닌가 / 답이 QA 메모·프로토타입·명세에 없는가 / 정말 받는 사람이 정할 일인가.
- 내가 정할 일이면 정하고, 다른 팀 작업은 "결정"이 아니라 "요청"으로 분리한다. 그냥 알아두면 되는 것은 참고사항으로 뺀다.
- 물어야 할 때는 무엇을 정해야 하는지와 내 권고안을 같이 낸다.

## 관련
- [[dont-escalate-settled-questions]]
- [[dont-say-be-fix-auto-reflects]]
- [[ops-side-items-are-not-fe-concern]]
