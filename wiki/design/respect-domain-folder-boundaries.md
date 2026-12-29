---
layer: wiki
type: design
title: 도메인 폴더 경계를 넘어 import하지 않는다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - review
    - design
always: false
pre_read: false
evidence:
  count: 4
  root_sessions: 2
  last: 2026-09-30
created: 2026-10-21
updated: 2026-10-21
---
# 도메인 폴더 경계를 넘어 import하지 않는다

## 요지
컴포넌트 폴더가 공용과 도메인별로 나뉘어 있으면 다른 도메인 폴더의 컴포넌트를 import하지 않는다. 함께 쓰게 되면 공용으로 승격하고, 파일은 종류별 관례 자리에 둔다.

## 왜
도메인 간 import가 생기면 한 도메인을 고칠 때 다른 도메인이 조용히 깨진다. 폴더 경계가 의존 방향을 말해 주지 못하게 되고, 어디까지 테스트해야 하는지도 알 수 없게 된다.

## 적용
- 두 도메인이 같은 컴포넌트를 쓰게 되면 공용 폴더로 승격하고, 한 도메인 전용 속성은 콜백·props로 빼낸다. 승격 뒤에는 원래 도메인까지 전수 테스트한다.
- 새 파일을 만들 때마다 레포의 폴더 관례(상수·유틸·훅의 자리)에 맞는 위치인지 확인한다. 구조 정리를 하면 같은 종류의 파일을 빠짐없이 옮긴다.
- 독립 파일(예: 컴포넌트 폴더 안의 `constants.ts`)은 존재해야 할 이유가 있어야 한다. 이유를 댈 수 없으면 합치거나 관례 자리로 옮긴다.
- 나쁜 예: `components/a/`에서 `components/b/Button`을 가져다 쓰고 b 쪽 변경에 a가 깨진다.

## 관련
- [[extract-hooks-by-cohesion-not-by-kind]]
- [[verify-on-all-cases-not-one-sample]]
