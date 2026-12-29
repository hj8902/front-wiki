---
layer: wiki
type: background
title: TanStack Query 메서드는 staleTime과 조합해 실제 동작이 정해진다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - debug
always: false
pre_read: false
evidence:
  count: 3
  root_sessions: 0
  last:
created: 2026-10-21
updated: 2026-12-28
---
# TanStack Query 메서드는 staleTime과 조합해 실제 동작이 정해진다

## 요지
TanStack Query 메서드의 실제 동작은 이름이 아니라 `staleTime`과의 조합으로 정해진다. `fetchQuery`·`ensureQueryData`·`invalidateQueries`가 모두 그렇다. 강제 refetch가 필요하면 `staleTime: 0`을 명시한다.

## 동작
- `fetchQuery`와 `ensureQueryData`는 `staleTime`을 존중한다. `staleTime: Infinity`면 캐시가 있을 때 네트워크를 타지 않는다.
- `invalidateQueries`는 캐시를 stale로 표시만 한다. fetch는 active observer가 있을 때만 백그라운드로 일어난다.
- 강제 refetch는 `fetchQuery({ ...options, staleTime: 0 })` 또는 `invalidateQueries` 뒤 `ensureQueryData` 조합으로 한다.

## 흔한 오해
- "`fetchQuery`는 항상 서버를 친다": `staleTime`이 길면 캐시를 돌려준다.
- "`invalidateQueries`를 부르면 데이터가 새로 온다": 보고 있는 observer가 없으면 아무 요청도 안 나간다.
- 메서드를 제안하기 전에 그 호출에 실제로 넘어가는 queryOptions를 보고 실행 경로를 소스로 추적한다.

## 관련
- [[verify-library-behavior-with-actual-options]]
