---
layer: wiki
type: judgment
title: "\"BE가 고치면 FE는 자동 반영된다\"는 설명을 보고에 쓰지 않는다"
topic: 보고·소통
status: approved
scope:
  paths: []
  tasks:
    - report
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-08-24
created: 2026-10-21
updated: 2026-10-21
---
# "BE가 고치면 FE는 자동 반영된다"는 설명을 보고에 쓰지 않는다

## 요지
FE 작업 보고에 "BE가 스펙·데이터를 고치면 FE는 코드 변경 없이 자동으로 따라온다" 류의 문장을 쓰지 않는다. BE 요청 항목에는 무엇을 어떻게 고쳐야 하는지만 적고, FE에 남은 작업만 따로 적는다.

## 왜
서버 주도 구조는 이미 아는 사실이다. 반복되면 보고가 길어지고 실제 확인 항목이 묻힌다.

## 적용
- 좋은 예: "BE 요청: 코드 4001의 message를 '…'로 변경. FE 남은 작업: 없음."
- 나쁜 예: "BE가 문구를 고치면 FE는 그대로 반영되므로 FE 변경은 불필요합니다."

## 관련
- [[report-to-pm-pd-non-technical]]
- [[dont-explain-obvious-principles]]
