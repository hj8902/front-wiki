---
layer: wiki
type: judgment
title: 결정을 물을 때는 문제·해결 방법·사이드 이펙트를 함께 제시한다
topic: 보고·소통
status: approved
scope:
  paths: []
  tasks:
    - report
    - plan
always: false
pre_read: false
evidence:
  count: 3
  root_sessions: 2
  last: 2026-11-04
created: 2026-10-21
updated: 2026-11-16
---
# 결정을 물을 때는 문제·해결 방법·사이드 이펙트를 함께 제시한다

## 요지
사용자에게 선택을 물을 때 "어느 쪽으로 할까요"만 던지지 않는다. 무엇이 문제인지, 어떻게 고칠 생각인지(어느 값을 무엇으로), 각 선택의 사이드 이펙트를 같이 적는다.

## 왜
문제와 대안이 없는 질문은 사용자가 조사부터 다시 해야 한다. 구체안이 있어야 선택이 되고, 사이드 이펙트가 있어야 비교가 된다.

## 적용
- 형식: 문제 한 줄 → 권고안(구체 변경) → 대안 → 각각의 사이드 이펙트.
- 담당자에게 목적이나 방향을 물을 때는 답이 무엇이냐에 따라 개발이 어떻게 달라지는지도 함께 적는다. 답하는 사람이 자기 답의 결과를 알아야 판단할 수 있다.
- 나쁜 예: "원하시면 바꾸겠습니다."
- 좋은 예: "A 값이 B와 어긋납니다. A를 B로 맞추려 합니다(영향: 화면 X 문구 변경). 그대로 두면 Y 케이스에서 불일치가 남습니다."

## 관련
- [[dont-escalate-settled-questions]]
- [[explain-changes-with-code-concisely]]
