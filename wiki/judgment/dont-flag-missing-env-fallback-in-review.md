---
layer: wiki
type: judgment
title: 코드 리뷰에서 env 변수 fallback 부재는 지적하지 않는다
topic: 리뷰
status: approved
scope:
  paths: []
  tasks:
    - review
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-07-24
created: 2026-10-21
updated: 2026-10-21
---
# 코드 리뷰에서 env 변수 fallback 부재는 지적하지 않는다

## 요지
환경 변수에 fallback이 없다는 지적("미주입 시 undefined 호스트가 된다" 류)은 하지 않는다. 그 변수가 커밋된 환경 파일 전부에 정의돼 있으면 실제 결함이 아니라 방어적 가정이다.

## 왜
모든 환경 파일에 값이 있는 변수의 fallback은 실행될 일이 없는 코드다. 이런 지적은 리뷰 노이즈가 되어 진짜 지적을 가린다.

## 적용
- 지적 전에 환경 파일들을 확인한다. 전부 정의돼 있으면 넘어간다.
- 실제로 값이 비어 배포되는 정황(환경 파일 누락, CI 주입 실패)이 있을 때만 언급한다.

## 관련
- [[validate-review-comments-by-measurement]]
- [[no-comments-for-hypothetical-code]]
