---
layer: wiki
type: judgment
title: 가설은 모든 관측과 맞아야 한다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - debug
    - review
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-11-04
created: 2026-11-16
updated: 2026-11-16
---
# 가설은 모든 관측과 맞아야 한다

## 요지
원인 가설을 세우면 그 가설이 참일 때 다른 관측이 어떻게 보여야 하는지를 먼저 따진다. 한 관측이라도 어긋나면 그 가설은 기각하고 다음으로 간다. 눈앞의 증상 하나에만 맞는 가설을 "추정 원인"으로 내지 않는다.

## 왜
"광고 차단 확장이 분석 서버를 막았다"는 가설이 맞다면 그 세션의 다른 이벤트도 전부 안 찍혀야 한다. 다른 이벤트가 정상이면 가설은 이미 틀렸는데, 증상 하나만 보고 내면 사용자가 그 모순을 대신 짚게 된다.

## 적용
- 가설 표에 "이 가설이 참이면 X도 보여야 한다"는 반증 조건을 쓰고, X를 확인한 뒤에만 상태를 올린다.
- 같은 세션·같은 사용자·같은 환경의 다른 데이터(다른 이벤트, 다른 화면)로 교차 확인한다.
- 환경 차이를 원인으로 들 때는 그 환경에서 정상인 다른 사례를 먼저 찾는다.

## 관련
- [[distinguish-confirmed-from-unverified]]
- [[ground-descriptions-in-code]]
