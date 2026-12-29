---
layer: wiki
type: judgment
title: 가이드는 재구현했을 때 생기는 차이로 검증한다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - document
    - review
always: false
pre_read: false
evidence:
  count: 6
  root_sessions: 1
  last: 2026-08-19
created: 2026-10-21
updated: 2026-10-21
---
# 가이드는 재구현했을 때 생기는 차이로 검증한다

## 요지
가이드·검증기의 품질은 그것만 보고 다시 구현했을 때 기존 구현과 얼마나 갈리는지로 확인한다. 갈리는 지점은 설명을 늘리기보다 검사로 옮겨 기계가 드러내게 한다.

## 왜
가이드를 읽고 "충분하다"고 느끼는 것과 그것만으로 같은 결과가 나오는 것은 다르다. 재구현 차이는 가이드에 빠진 기준을 정확히 짚는다.

## 적용
- 블라인드 테스트: 대화 맥락이 없는 서브에이전트에 문서만 주어 재구현시키고 기존 구현과 비교한다.
- 코드가 일관된 기준을 쓰는데 문서에 없으면 그 기준을 문서에 적는다.
- 갈리는 지점이 반복되면 설명을 늘리지 말고 린트·테스트 같은 검사로 옮긴다.

## 관련
- [[cross-verify-docs-and-code]]
- [[verify-on-all-cases-not-one-sample]]
