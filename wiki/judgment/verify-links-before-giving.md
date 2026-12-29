---
layer: wiki
type: judgment
title: 링크는 직접 열어 기대한 페이지인지 확인한 뒤 준다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - report
always: false
pre_read: false
asks:
  - 링크를 주기 전에 무엇을 확인하나
  - 200이 오면 맞는 링크인가
evidence:
  count: 1
  root_sessions: 1
  last: 2026-11-23
created: 2026-12-28
updated: 2026-12-28
---
# 링크는 직접 열어 기대한 페이지인지 확인한 뒤 준다

## 요지
사람에게 링크를 줄 때는 먼저 직접 열어 기대한 페이지가 실제로 오는지 제목과 내용으로 확인한다. HTTP 200만으로 판단하지 않는다.

## 왜
단일 페이지 앱은 없는 경로에도 앱의 index를 200으로 준다. 응답 코드만 보면 "없는 페이지" 화면이 뜨는 주소를 맞는 링크로 주게 되고, 확인은 받는 사람의 몫이 된다.

## 적용
- 링크를 주기 전에 `<title>`이나 본문 한 줄을 확인하고, 무엇으로 확인했는지 함께 적는다.
- 정적 문서(스토리북 등)는 폴더 경로가 아니라 `index.html`까지 붙여야 열리는 경우가 있다. 열어 보고 준다.
- 나쁜 예: 주소 규칙으로 만든 링크를 열어 보지 않고 준다.

## 관련
- [[check-pr-state-before-claiming-reflected]]
- [[bound-verification-time-and-stop-when-stuck]]
