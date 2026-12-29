---
layer: wiki
type: judgment
title: 화면 설명은 코드 근거를 확인한 뒤 쓴다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - document
    - storybook
always: false
pre_read: false
evidence:
  count: 4
  root_sessions: 2
  last: 2026-09-22
created: 2026-10-21
updated: 2026-10-21
---
# 화면 설명은 코드 근거를 확인한 뒤 쓴다

## 요지
화면·동작에 대한 설명과 "막혔다"는 결론은 코드에서 근거를 확인한 뒤에만 쓴다. 추론으로 채운 설명은 쓰지 않고, 근거를 찾지 못했으면 미확인이라고 표시한다.

## 왜
그래프 엣지나 관측만 보고 "~할 때만 거친다"고 적으면 틀린 설명이 문서로 굳는다. 관측(클릭 실패 등)은 증상일 뿐이라 첫 시도가 실패한 것과 불가능한 것은 다르다. 근거 표기를 규칙으로 두면 코드를 읽지 않을 수 없다.

## 적용
- 값·매핑·동작을 말할 때는 출처(파일:줄·자료)를 함께 밝힌다. 출처 없는 단정은 하지 않는다.
- "만들 수 없었다"고 보고하기 전에 관련 코드를 끝까지 읽어 실제로 막힌 지점을 특정한다. 진단 순서: 실패 단계를 떼고 그 전 상태 확인 → 원하는 상태를 만드는 조건을 코드에서 찾기 → 조건 충족 여부 확인.
- 나쁜 예: 스토리 설명에 "이 화면은 인증 뒤에만 보인다"를 코드 확인 없이 적는다.

## 관련
- [[distinguish-confirmed-from-unverified]]
- [[read-precedent-before-citing]]
- [[state-code-provenance]]
