---
layer: wiki
type: design
title: 모노레포에서 한 앱의 작업은 루트 파일 변경을 최소로 하고 그 앱 폴더 안에서 끝낸다
topic: 코드 설계·구현
status: approved
scope:
  paths: []
  tasks:
    - create-file
    - commit
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 1
  last: 2026-12-30
created: 2026-12-31
updated: 2026-12-31
---
# 모노레포에서 한 앱의 작업은 루트 파일 변경을 최소로 하고 그 앱 폴더 안에서 끝낸다

## 요지
모노레포에서 한 앱의 작업은 그 앱 폴더 안에서 끝낸다. 루트 파일은 앱 폴더 안에서 할 수 없는 것만 최소로 바꾼다.

## 왜
루트 파일은 모든 앱이 함께 쓴다. 루트를 바꾸면 다른 앱 개발자의 작업과 다른 앱의 배포에 영향이 간다(2d3c4bcc).

## 적용
- 설정, 규칙, 문서, 도구는 먼저 앱 폴더에 둘 수 있는지 본다.
- 도구가 루트의 설정만 읽어 루트를 바꿔야 하면, 적용 대상을 그 앱 폴더로 좁힌다.
- 루트를 바꾸기 전에 다른 앱의 커밋 검사와 배포 조건에 걸리는지 확인하고, 그 결과를 PR에 적는다.
- 나쁜 예: 한 앱에만 필요한 검사 규칙을 루트 설정에 모든 앱 대상으로 넣는다.

## 관련
- [[follow-sibling-app-integration-patterns]]
- [[respect-domain-folder-boundaries]]
