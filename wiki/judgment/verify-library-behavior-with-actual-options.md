---
layer: wiki
type: judgment
title: 라이브러리 메서드는 전달되는 옵션값과 조합한 실제 실행 경로를 추적한 뒤 제안한다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - implement
    - review
    - debug
always: false
pre_read: false
evidence:
  count: 3
  root_sessions: 0
  last:
created: 2026-10-21
updated: 2026-11-16
---
# 라이브러리 메서드는 전달되는 옵션값과 조합한 실제 실행 경로를 추적한 뒤 제안한다

## 요지
라이브러리 메서드를 제안할 때 메서드의 일반 설명으로 답하지 않는다. 그 호출에 실제로 전달되는 옵션값(예: `staleTime`)과 조합해 실행 경로를 소스로 추적하고 검증한 뒤 답한다.

## 왜
같은 메서드도 옵션에 따라 네트워크를 타기도 안 타기도 한다. 문서의 일반 설명으로 제안하면 "분명 refetch인데 왜 안 되지"가 생긴다.
- 메모리에도 같은 원칙이 있다: fetchQuery·ensureQueryData는 staleTime을 존중하고 invalidateQueries는 fetch하지 않는다.

## 적용
- 순서: 호출 지점의 옵션값 확인 → 라이브러리 소스에서 그 조합의 분기 추적 → 필요하면 실행으로 확인 → 제안.
- 나쁜 예: "`invalidateQueries`를 부르면 새로 가져옵니다"를 observer 유무를 보지 않고 말한다.

## 관련
- [[tanstack-query-staletime-semantics]]
- [[state-code-provenance]]
- [[sdk-autocapture-collects-current-url]]
