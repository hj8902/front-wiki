---
layer: wiki
type: judgment
title: 이어진 변경은 PR 하나에 커밋으로 나누고, 연관 코드가 없을 때만 PR을 나눈다
topic: 커밋·배포
status: approved
scope:
  paths: []
  tasks:
    - pr
always: false
pre_read: false
asks:
  - PR을 나눠야 하나 하나로 올려야 하나
  - 앞 PR 위에 PR을 쌓아도 되나
evidence:
  count: 1
  root_sessions: 1
  last: 2026-12-14
created: 2026-12-28
updated: 2026-12-28
---
# 이어진 변경은 PR 하나에 커밋으로 나누고, 연관 코드가 없을 때만 PR을 나눈다

## 요지
같은 대상 브랜치로 가는 이어진 변경은 PR 하나에 커밋으로 나눈다. 앞 PR 위에 쌓은 PR을 따로 열지 않는다. PR을 나누는 것은 연관된 코드가 전혀 없을 때다.

## 왜
이어진 변경을 PR 여러 개로 쪼개면 리뷰하는 사람이 앞뒤 PR을 오가며 봐야 하고, 머지 순서를 맞추는 일이 생긴다. 변경의 단위는 커밋으로 충분히 나뉜다.

## 적용
- 나눠도 되는 경우: 아예 다른 기능, 환경 설정 변경, 배포 순서가 상관없는 변경.
- 좋은 예: 조건 다섯 개를 더하는 작업을 PR 하나에 커밋 다섯 개로 올린다.
- 나쁜 예: 조건마다 PR을 열어 앞 PR 위에 쌓는다.
- 작업 계획이나 지시문에 "단계마다 PR"을 기본으로 적지 않는다.

## 관련
- [[check-pr-state-before-claiming-reflected]]
