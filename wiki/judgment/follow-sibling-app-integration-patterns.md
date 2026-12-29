---
layer: wiki
type: judgment
title: 모노레포에서 SDK를 붙일 때는 타 앱의 연동 방식을 먼저 확인한다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - implement
    - setup
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 1
  last: 2026-09-28
created: 2026-10-21
updated: 2026-10-21
---
# 모노레포에서 SDK를 붙일 때는 타 앱의 연동 방식을 먼저 확인한다

## 요지
에러 리포팅·분석 같은 SDK를 새 앱에 붙일 때는 같은 모노레포의 다른 앱이 어떻게 연동했는지 먼저 확인하고 그 방식에 맞춘다.

## 왜
앱마다 다른 방식으로 붙이면 키 관리·프록시·필터가 제각각이 되어 운영이 어렵다. 타 앱의 방식은 이미 그 조직의 인프라에서 검증된 것이다.

## 적용
- 선택지가 갈리면(키·프록시 방식 등) 비슷한 성격의 기존 앱 하나를 기준으로 삼아 동일하게 맞춘다.
- 기준으로 삼은 앱과 다른 점이 있으면 이유를 한 줄로 남긴다.

## 관련
- [[reuse-library-mechanisms-before-building]]
- [[read-precedent-before-citing]]
