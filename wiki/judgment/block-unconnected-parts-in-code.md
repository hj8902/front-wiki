---
layer: wiki
type: judgment
title: 아직 연결하지 못한 것(저장 API·외부에서 받을 값)은 된 것처럼 보이지 않게 코드로 막는다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - plan
    - implement
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 2
  last: 2026-12-31
created: 2026-12-31
updated: 2026-12-31
---
# 아직 연결하지 못한 것(저장 API·외부에서 받을 값)은 된 것처럼 보이지 않게 코드로 막는다

## 요지
아직 연결하지 못한 것이 있으면, 사용자에게 된 것처럼 보이지 않게 코드로 막는다. "연결 전에는 머지하지 않는다"는 약속으로 대신하지 않는다. 막는 방법은 기능에 맞게 정해 계획에 적는다.

## 왜
약속은 코드에 남지 않는다. 머지하는 사람이 그 약속을 모르면 저장되지 않은 신청이 "완료"로 보인 채 사용자에게 나간다. 코드로 막아 두면 누가 언제 머지해도 그런 일이 생기지 않는다.

## 적용
- 계획에 아직 연결하지 못한 것(저장 API, 발급받을 코드, 상대 앱의 주소, 외부에서 받을 값)을 적고, 옆에 무엇으로 막는지와 연결하면 어디를 고치는지를 함께 적는다.
- 예: 저장 API가 아직 없으면 저장이 실패해도 된다. QA는 API가 올라간 뒤 요청한다. 임시 우회(다른 필드에 싣기)를 넣지 않는다.

## 관련
- [[no-unrequested-extras-and-field-repurposing]]
- [[no-verification-only-branches-in-service-code]]
- [[confirm-external-config-in-prod-before-release]]
