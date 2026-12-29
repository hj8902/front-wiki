---
layer: wiki
type: judgment
title: MCP 서버는 -s user로 전역 등록한다
topic: 도구·환경
status: approved
scope:
  paths: []
  tasks:
    - setup
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 0
  last:
created: 2026-10-21
updated: 2026-10-21
---
# MCP 서버는 -s user로 전역 등록한다

## 요지
`claude mcp add`로 MCP 서버를 추가할 때는 항상 `-s user` 플래그로 사용자 전역에 등록한다.

## 왜
모든 프로젝트에서 쓰기를 원하는 서버를 프로젝트별로 등록하면 레포마다 같은 작업을 반복하고, 설정이 레포 파일에 섞인다.

## 적용
- 좋은 예: `claude mcp add -s user <name> …`
- 나쁜 예: 플래그 없이 추가해 현재 프로젝트에만 등록된다.

## 관련
