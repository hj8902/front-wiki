---
layer: wiki
type: judgment
title: 메신저 게시는 지정된 과제 스레드 안에서만 한다
topic: 보고·소통
status: approved
scope:
  paths: []
  tasks:
    - slack
    - share
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-10-26
created: 2026-11-16
updated: 2026-11-16
---
# 메신저 게시는 지정된 과제 스레드 안에서만 한다

## 요지
메신저 게시는 사용자가 지정한 과제 스레드 안에서만 한다. 스레드가 지정되지 않았으면 보내지 않고 초안만 넘긴다. 올린 글은 전문을 보고에 포함한다.

## 왜
- 글은 사용자 이름으로 나간다. 잘못 올리면 사용자가 책임진다.
- 엉뚱한 곳에 올라간 글은 지워도 이미 읽혔을 수 있어 되돌릴 수 없다.

## 적용
- 다른 채널, DM, 새 스레드, 같은 채널의 새 메시지는 전부 금지다.
- 쓰기 도구를 호출하기 전에 대상 채널과 스레드가 지정된 과제 스레드와 같은지 확인한다. 다르면 쓰지 않는다.
- 다른 에이전트에게 일을 넘길 때도 이 규칙을 브리프에 넣는다.
- 어투는 매너 있게 쓴다.
- 주장·요구·반박·변경 요청은 결론을 먼저 단순 명료하게 쓴다. 근거는 하나둘로 짧게 붙인다.

## 관련
- [[commit-and-push-before-replying]]
- [[report-to-pm-pd-non-technical]]
