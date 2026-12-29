---
layer: wiki
type: judgment
title: 코드를 바꾸면 딸린 산출물도 같은 작업에서 갱신한다
topic: 디자인·스토리북
status: approved
scope:
  paths: []
  tasks:
    - implement
    - storybook
    - document
always: false
pre_read: false
evidence:
  count: 4
  root_sessions: 4
  last: 2026-11-05
created: 2026-10-21
updated: 2026-11-16
---
# 코드를 바꾸면 딸린 산출물도 같은 작업에서 갱신한다

## 요지
화면·기능 코드를 추가·수정·삭제했으면 그에 딸린 스토리·문서·스펙·가이드 재확인까지 같은 작업의 일부로 끝낸다. 기능만 고치고 멈추지 않는다.

## 왜
산출물이 코드와 어긋나면 다음 사람이 낡은 스토리·문서를 믿는다. 사용자가 "스펙도 커밋에 포함했니?"라고 묻는 것은 이미 누락 신호다.

## 적용
- 화면 코드를 고쳤으면 그 화면의 스토리도 같은 작업에서 고친다.
- 변경으로 영향받는 테스트·픽스처·스토리·주석은 추가 작업이 아니라 그 변경의 범위다. 범위 밖으로 빼지 않고 같이 고친다.
- 스펙을 먼저 쓰고 구현하는 흐름에서 설계가 바뀌면 스펙 문서도 같은(또는 가까운) 커밋에 넣는다.
- 커밋 직전에 관련 md 문서가 있는지, 어떤 항목이 stale 됐는지 확인한다.

## 관련
- [[cross-verify-docs-and-code]]
- [[nitro-static-manifest-requires-prebuild]]
