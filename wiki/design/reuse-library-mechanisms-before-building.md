---
layer: wiki
type: design
title: 라이브러리가 이미 제공하는 메커니즘을 재사용한다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - design
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 2
  last: 2026-09-16
created: 2026-10-21
updated: 2026-10-21
---
# 라이브러리가 이미 제공하는 메커니즘을 재사용한다

## 요지
큐·재시도 같은 장치를 직접 만들기 전에 쓰는 SDK나 레포에 이미 같은 기능이 있는지 소스로 확인하고, 있으면 그것을 쓴다.

## 왜
SDK가 이미 큐잉·재시도·배치를 하는데 앱이 한 벌 더 만들면 두 장치가 겹쳐 동작이 예측 불가능해진다. 레포에 같은 역할의 컴포넌트가 있는데 새로 만들면 같은 UI가 두 벌 생겨 한쪽만 고쳐진다.

## 적용
- 만들기 전에 SDK 소스와 레포를 먼저 찾는다. "있을 것 같다"가 아니라 실제 코드를 연다.
- 좋은 예: SDK의 오프라인 큐가 있음을 확인하고 앱 쪽 재전송 로직을 만들지 않는다.
- 좋은 예: 레포에 웹뷰 전용 닫기 버튼 컴포넌트가 있으면 그것을 쓴다.
- 나쁜 예: 기존 구현을 찾지 않고 비슷한 컴포넌트를 하나 더 만든다.

## 관련
- [[follow-sibling-app-integration-patterns]]
- [[read-precedent-before-citing]]
