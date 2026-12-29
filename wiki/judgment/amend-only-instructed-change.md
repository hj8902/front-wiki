---
layer: wiki
type: judgment
title: amend·스쿼시는 명시적으로 지시한 그 변경에만 적용한다
topic: 커밋·배포
status: approved
scope:
  paths: []
  tasks:
    - commit
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last:
created: 2026-10-21
updated: 2026-10-21
---
# amend·스쿼시는 명시적으로 지시한 그 변경에만 적용한다

## 요지
`git commit --amend`와 스쿼시는 사용자가 지시한 그 변경 범위에만 적용한다. 끝나면 새 커밋이 기본 동작으로 돌아간다.

## 왜
후속 변경(리뷰 반영 등)을 이전 커밋에 합치면 리뷰어가 본 커밋이 바뀌고, 어떤 변경이 언제 들어갔는지 추적할 수 없다. 한 번 amend 지시를 받았다고 이후 커밋까지 amend하면 의도하지 않은 히스토리 변경이 쌓인다.

## 적용
- 애매하면 amend하지 말고 새 커밋으로 올리거나 묻는다.
- 잘못 합쳤으면 `git reset --soft <기능커밋>`으로 후속 변경만 떼어 별도 커밋으로 분리한다.
- 나쁜 예: "방금 건 amend해줘" 뒤의 리뷰 반영까지 같은 커밋에 계속 합친다.

## 관련
- [[commit-only-on-instruction]]
