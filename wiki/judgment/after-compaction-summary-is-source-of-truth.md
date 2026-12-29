---
layer: wiki
type: judgment
title: 컨텍스트 압축 뒤에는 요약의 현재 작업이 단일 진실 소스다
topic: 요청 해석·범위
status: approved
scope:
  paths: []
  tasks:
    - meta
always: false
pre_read: false
evidence:
  count: 4
  root_sessions: 0
  last:
created: 2026-10-21
updated: 2026-12-28
---
# 컨텍스트 압축 뒤에는 요약의 현재 작업이 단일 진실 소스다

## 요지
컨텍스트 압축 뒤에 남아 있는 스킬 호출 인자나 초기 지시는 세션 초기 것일 뿐이다. 압축 요약의 "현재 작업"과 "남은 작업"이 단일 진실 소스이며, 둘이 충돌하면 요약을 따른다.

## 왜
초기 인자는 그 뒤의 대화에서 바뀌거나 끝난 요청일 수 있다. 그것을 다시 실행하면 이미 끝난 작업을 반복하거나 사용자가 취소한 일을 되살린다.
- 메모리에도 같은 원칙이 있다: 압축 뒤 남은 스킬 ARGUMENTS 때문에 무관한 행동을 반복한 일이 있었다.

## 적용
- 압축 직후에는 요약의 현재 작업을 먼저 읽고, 남아 있는 초기 인자는 참고로만 본다.
- 요약이 "이미 끝났다"고 한 단계를 다시 실행하지 않는다.
- 요약과 파일 상태가 다르면 파일 상태를 확인해 요약을 보정한다.

## 관련
- [[distinguish-confirmed-from-unverified]]
