---
layer: wiki
type: judgment
title: 배포는 분명한 지시가 있을 때만 실행한다
topic: 커밋·배포
status: approved
scope:
  paths: []
  tasks:
    - deploy
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-10-30
created: 2026-11-16
updated: 2026-11-16
---
# 배포는 분명한 지시가 있을 때만 실행한다

## 요지
배포(워크플로 실행 포함)는 사용자가 분명히 시켰을 때만 실행한다. "새로 배포해야겠네" 같은 관찰·혼잣말은 지시가 아니다. 배포 언급이 나오면 대상을 확인하고 실행 여부를 묻는다.

## 왜
- 배포는 팀 알림이 나가고 환경이 생기는 외부 행동이다. 브랜치 전용 검증 환경이라도 마찬가지다.
- 관찰을 지시로 읽고 배포를 돌렸다가 사용자가 시작된 실행을 직접 취소한 일이 있었다.
- 그 말은 어느 레포의 앱을 가리키는지도 모호했다.

## 적용
- 배포 언급이 나오면 대상(레포·앱·환경·브랜치)을 한 줄로 확인하고 "실행할까요?"를 묻는다.
- 같은 이름의 앱이 여러 레포에 있으면 어느 쪽인지 먼저 확정한다.
- 지시가 아닌 말: "배포해야겠네", "배포가 필요하겠다".
- 지시인 말: "이 브랜치를 검증 환경에 배포해 줘".

## 관련
- [[commit-only-on-instruction]]
- [[confirm-external-config-in-prod-before-release]]
