---
layer: wiki
type: design
title: 커스텀 훅은 응집된 단위일 때만 분리하고 호스트 컴포넌트 이름으로 짓지 않는다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - refactor
    - review
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 0
  last:
created: 2026-10-21
updated: 2026-10-21
---
# 커스텀 훅은 응집된 단위일 때만 분리하고 호스트 컴포넌트 이름으로 짓지 않는다

## 요지
훅은 "로직이니까"가 아니라 응집된 단위일 때만 분리한다. 분리 이유를 한 문장으로 쓸 수 있어야 하고, 이름은 호스트 컴포넌트가 아니라 하는 일로 짓는다.

## 왜
"로직은 훅, JSX는 컴포넌트"로 기계적으로 나누면 컴포넌트마다 1:1 god hook이 생긴다. 파일 수만 늘고 응집도는 그대로이며, 훅과 컴포넌트를 오가며 읽어야 해서 오히려 이해가 어려워진다.

## 적용
- 분리 기준은 셋 중 하나다: 여러 상태에 걸친 불변식을 한곳에서 지킨다, 외부 세계(DOM·브라우저 API·스토리지) 접점을 감싼다, 실제로 2곳 이상에서 재사용한다.
- 좋은 예: `useCountdown`, `useClipboard`처럼 무엇을 하는지가 이름에 있다.
- 나쁜 예: `useCheckoutPage`처럼 컴포넌트 이름을 딴 훅에 그 컴포넌트의 상태 전부를 옮긴다.
- 긴 컴포넌트는 훅으로 쪼갤 문제가 아니라 컴포넌트·도메인 단위로 쪼갤 신호다.

## 관련
- [[respect-domain-folder-boundaries]]
