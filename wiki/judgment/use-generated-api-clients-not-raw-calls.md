---
layer: wiki
type: judgment
title: 스펙에 있는 API는 직접 호출하지 않고 생성 클라이언트로 쓴다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 1
  last: 2026-09-23
created: 2026-10-21
updated: 2026-10-21
---
# 스펙에 있는 API는 직접 호출하지 않고 생성 클라이언트로 쓴다

## 요지
서버 스펙에 정의된 엔드포인트는 fetch로 직접 호출하지 않고 API 생성기로 만든 서비스·타입을 쓴다. 확인용으로 직접 찔러본 주소도 코드에 넣을 때는 생성물을 거친다.

## 왜
직접 호출은 타입이 없고 스펙이 바뀌어도 알 수 없다. 생성물을 우회한 코드는 스펙 변경 때 조용히 깨진다.

## 적용
- 생성물 내부는 수정하지 않고 오버라이드는 보존되는 설정 파일에서만 한다.
- 조건부 쿼리는 `enabled` 대신 `skipToken`으로, queryKey는 생성 함수의 base key로 통일해 수동 문자열 배열의 오타·낡은 키가 조용히 살아남지 않게 한다.
- 나쁜 예: 확인용 `fetch('/api/…')`를 그대로 기능 코드에 남긴다.

## 관련
- [[tanstack-query-staletime-semantics]]
- [[reuse-library-mechanisms-before-building]]
