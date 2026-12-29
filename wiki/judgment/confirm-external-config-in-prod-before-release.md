---
layer: wiki
type: judgment
title: 운영 배포 전에 외부 설정 파일의 운영 반영 여부를 확인한다
topic: 커밋·배포
status: approved
scope:
  paths: []
  tasks:
    - deploy
    - review
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-10-22
created: 2026-10-26
updated: 2026-10-26
---
# 운영 배포 전에 외부 설정 파일의 운영 반영 여부를 확인한다

## 요지
코드가 읽는 외부 설정 파일(CDN JSON 등)이 있으면, 운영 배포 전에 그 파일이 운영 환경에도 올라가 있는지, 환경별로 나뉘는지 확인한다.

## 왜
- 추정: 코드만 배포되고 운영 설정이 없거나 다른 환경 값을 읽으면 운영에서 화면이 비거나 깨지기 때문이다. 환경 구분 없이 한 파일을 쓰는 구조로 확인되면 따로 올릴 것은 없다.

## 적용
- 좋은 예: 배포 직전 "운영용 설정도 올라갔나요? 환경별 폴더인가요?"를 담당자에게 확인한다.
- 나쁜 예: 스테이징에서 보였으니 운영도 같을 거라 가정하고 배포한다.

## 관련
