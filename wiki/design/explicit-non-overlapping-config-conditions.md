---
layer: wiki
type: design
title: 설정 분기 조건은 의미가 드러나고 경계가 겹치지 않게 정의한다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - design
    - review
always: false
pre_read: false
evidence:
  count: 4
  root_sessions: 2
  last: 2026-10-21
created: 2026-10-26
updated: 2026-10-26
---
# 둘로만 갈리지 않는 분기 조건은 true/false 대신 조건 자체로 적는다

## 요지
분기 조건이 본질적으로 둘로만 갈리지 않으면 true/false로 표현하지 말고 조건 자체(범위·열거값)로 적는다. 갈래가 셋 이상이거나, "모름" 상태가 있거나, 기준값이 바뀔 수 있거나, 조건 축이 늘어날 수 있으면 둘로만 갈리는 조건이 아니다. 범위로 나눌 때는 경계값이 한 구간에만 속하게 한다.

## 왜
- true/false로 적은 조건은 기준값과 숨은 갈래를 가려서, 기준이 바뀌거나 경계값·"모름"에 해당하는 대상이 오면 배정이 모호해지기 때문이다.
- 예: 주문 금액 기준 분기를 `true`/`false`/`unknown` 키로 적은 설정이 있었다. boolean처럼 보이지만 실제로는 세 갈래였고, `true`가 어느 쪽인지 드러나지 않았으며, "이상/이하"로 적혀 경계값이 두 구간에 겹쳤다. 조건을 `minAmount`/`maxAmount`(경계 포함)로 바꾸자 겹침이 사라지고, 새 조건도 키 하나 추가로 확장됐다.

## 적용
- true/false는 갈래가 둘뿐이고 기준이 고정돼 있으며 이름만으로 어느 쪽인지 알 수 있을 때만 쓴다 (`isLoggedIn`).
- 좋은 예: `{ minAmount: 50000 }` / `{ maxAmount: 49999 }`, 기준 없는 대상은 기본 분기로 보낸다.
- 나쁜 예: `amountSplit: { true: …, false: …, unknown: … }`, "5만 원 이상 / 5만 원 이하".
- 필드 이름만으로 의미가 드러나지 않는 조건을 받으면 구현 전에 정의를 묻는다.

## 관련
- [[config-candidates-with-decided-slot]]
