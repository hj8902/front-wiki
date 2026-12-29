---
layer: wiki
type: judgment
title: PR까지 맡긴 작업은 묻느라 멈추지 않고 판단해 진행한 뒤 PR에서 보고하고 결정을 요청한다
topic: 요청 해석·범위
status: approved
scope:
  paths: []
  tasks:
    - pr
    - delegated
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 0
  last:
created: 2026-11-19
updated: 2026-11-19
---
# PR까지 맡긴 작업은 묻느라 멈추지 않고 판단해 진행한 뒤 PR에서 보고하고 결정을 요청한다

## 요지
"PR까지 올려 달라"처럼 끝까지 맡긴 요청과 사람이 붙어 있지 않은 자동 작업에서는, 다른 쪽이 "먼저 묻는다"·"지시를 받는다"고 적은 자리에서도 멈추지 않는다. 기본안을 스스로 정해 진행하고, PR을 올린 뒤 보고와 결정 요청을 남긴다. 사람과 대화하며 하는 작업에는 묻는 규칙이 그대로다.

## 왜
맡긴 작업에서 중간에 물으면 사람이 답할 때까지 일이 서고, 사람이 계속 붙어 있어야 해서 맡긴 의미가 없다. 결정은 PR에서 diff와 함께 보는 편이 빠르고, 틀렸으면 그때 고치거나 닫으면 된다.

## 적용
- 판단이 갈리는 곳(뜻 모를 필드, 화면이 성립하는지, 서버 값의 의미, 같은 성격의 자리 표시)은 코드와 자료로 가장 안전한 기본안을 정해 진행한다. PR 보고의 "결정 요청"에 무엇을 왜 그렇게 정했는지, 버린 안, 바꾸면 달라지는 곳을 적는다.
- 커밋·푸시·PR 생성은 요청에 들어 있는 것이므로 따로 지시를 기다리지 않는다.
- 요청 범위 밖의 추가 작업은 하지 않는다. 해 두면 좋을 것은 PR 보고의 "건의"에 적는다.
- 테스트·더미 데이터는 요청에 있을 때만 커밋한다. 법무·컴플라이언스 소지는 그대로 구현하고 보고에 기획 확인 요청으로 적는다.
- 보고는 PR을 올린 뒤 한 번에 한다: 한 일, 확인한 방법과 못 본 것, 결정 요청, 건의.
- 이 규칙으로 풀리지 않는 것: 머지, 운영 배포, 바깥 사람이 보는 곳에 글 올리기, 인증 정보 입력, 되돌릴 수 없는 삭제. 이것들은 지시가 있을 때만 한다.
- 나쁜 예: 맡긴 작업 중간에 "A안·B안 중 어느 것으로 할까요?"로 멈춘다. 결정을 PR 보고에 적지 않고 조용히 정한다.

## 관련
- [[commit-only-on-instruction]]
- [[no-unrequested-extras-and-field-repurposing]]
- [[decide-plan-alternatives-yourself]]
- [[deploy-only-on-explicit-instruction]]
- [[dont-commit-test-data-unasked]]
- [[no-legal-compliance-judgments]]
