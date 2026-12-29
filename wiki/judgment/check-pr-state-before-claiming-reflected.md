---
layer: wiki
type: judgment
title: 후속 푸시를 PR에 반영했다고 보고하기 전에 PR이 열려 있는지 확인한다
topic: 커밋·배포
status: approved
scope:
  paths: []
  tasks:
    - pr
    - report
always: false
pre_read: false
asks:
  - 후속 커밋을 푸시한 뒤 PR에 반영됐다고 말해도 되나
  - PR이 이미 머지됐으면 어떻게 하나
evidence:
  count: 2
  root_sessions: 2
  last: 2026-12-04
created: 2026-12-28
updated: 2026-12-28
---
# 후속 푸시를 PR에 반영했다고 보고하기 전에 PR이 열려 있는지 확인한다

## 요지
후속 커밋을 푸시했으면 보고하기 전에 PR의 상태와 대상 브랜치를 조회한다. 이미 머지됐으면 같은 브랜치로 새 PR을 올리고 새 번호로 보고한다. 앞에서 본 PR 상태를 기억으로 믿지 않는다.

## 왜
브랜치에 푸시하는 것과 PR·대상 브랜치에 반영되는 것은 다른 일이다. PR이 머지된 뒤의 푸시는 어디에도 들어가지 않는데, "PR에 반영했다"고 보고하면 확인하지 않은 사실을 단정한 것이 된다.

## 적용
- 푸시 뒤 `gh pr view <번호> --json state,baseRefName`으로 열려 있는지 확인한다.
- "반영"이라는 말은 대상 브랜치에 들어갔거나 열린 PR에 올라간 것을 확인한 뒤에만 쓴다.
- 나쁜 예: 세션 앞부분에서 PR이 열려 있었으니 지금도 열려 있다고 보고 번호만 적어 보고한다.

## 관련
- [[verify-links-before-giving]]
- [[validate-review-comments-by-measurement]]
