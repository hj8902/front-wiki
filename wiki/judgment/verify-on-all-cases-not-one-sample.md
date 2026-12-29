---
layer: wiki
type: judgment
title: 표본 하나로 결론내지 않고 전체를 돌린다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - review
    - report
always: false
pre_read: false
evidence:
  count: 7
  root_sessions: 3
  last: 2026-10-06
created: 2026-10-21
updated: 2026-10-21
---
# 표본 하나로 결론내지 않고 전체를 돌린다

## 요지
검증은 도메인 하나, 주 경로 하나로 끝내지 않는다. 가능한 전체 대상에 같은 검증을 돌리고 종합 결과로 판단한다. 추측으로 "문제 없다"고 하지 않는다.

## 왜
한 케이스가 통과해도 다른 도메인·분기에서 깨지는 일이 흔하다. "주 경로는 훑었다"는 나머지가 미확인이라는 뜻이다.

## 적용
- 공용 컴포넌트를 바꿨으면 그것을 쓰는 다른 도메인까지 전수 테스트한다.
- 라우팅(뒤로가기 포함)까지 모든 플로우를 확인하고 빠진 것을 목록으로 올린다.
- 커밋 전에 지금까지의 수정사항을 하나하나 실제로 확인하고 사이드 이펙트 유무까지 본다.

## 관련
- [[say-how-you-verified-and-pass-is-not-done]]
- [[respect-domain-folder-boundaries]]
- [[validate-review-comments-by-measurement]]
