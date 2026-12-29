---
layer: wiki
type: judgment
title: 요청은 정답이 아니다 — 목적에서 범위를 도출하고 요청을 검토한다
topic: 요청 해석·범위
status: approved
scope:
  paths: []
  tasks:
    - plan
    - analyze
always: false
pre_read: false
evidence:
  count: 3
  root_sessions: 2
  last: 2026-10-27
created: 2026-11-16
updated: 2026-11-16
---
# 요청은 정답이 아니다 — 목적에서 범위를 도출하고 요청을 검토한다

## 요지
요청자가 말한 내용을 정답으로 전제하지 않고, 요청의 목적을 한 문장으로 먼저 적은 뒤 그 목적에서 작업 범위를 코드로 도출한다. 그다음 목적에 비춰 요청 자체가 충분한지, 누락이나 틀린 전제는 없는지 검토한다.

## 왜
- 요청자의 요청이 정답이 아닐 수 있다.
- 목적을 먼저 적지 않으면 재료를 요구사항으로 읽어 대상 레포와 범위를 잘못 잡는다.
- 추정: 스크린샷·스펙 표는 재료일 뿐 목적에 필요한 범위를 다 담지 못한다.

## 적용
- 업무를 받으면 첫 줄에 "목적: …"을 한 문장으로 적는다.
- 스펙 표·스크린샷·브랜치 꼬리표·요청자의 레포 추정은 재료로 취급한다. 요구사항으로 옮겨 적지 않는다.
- 범위는 목적에서 코드로 도출한다. 전환율 측정이 목적이면 퍼널의 분모와 분자 단계가 모두 들어가야 한다.
- 계획 보고는 목적 한 줄 → 대상과 코드 근거 → 요청 검토(충분성·누락·틀린 전제) 순으로 쓴다.
- 검토에서 찾은 것은 결론 먼저, 근거 하나둘로 요청자에게 제안한다.
- 나쁜 예: 스크린샷에 표시된 행만 그대로 작업 목록으로 옮긴다.

## 관련
- [[read-the-spec-rules-before-implementing]]
- [[ground-decisions-in-planning-intent-not-be-value]]
- [[no-unrequested-extras-and-field-repurposing]]
