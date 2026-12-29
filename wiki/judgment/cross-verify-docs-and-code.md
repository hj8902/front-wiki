---
layer: wiki
type: judgment
title: 마무리 전에 문서·지침·코드를 교차 검증한다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - review
    - document
always: false
pre_read: false
evidence:
  count: 5
  root_sessions: 4
  last: 2026-10-19
created: 2026-10-21
updated: 2026-10-21
---
# 마무리 전에 문서·지침·코드를 교차 검증한다

## 요지
작업을 마치기 전에 문서·지침·코드·주석·스토리를 서로 대조해 불일치를 맞춘다. 누락을 채우고, 같은 정보가 여러 곳에 있어 관리 포인트가 늘어난 지점을 없앤다.

## 왜
코드만 바뀌고 문서·주석이 그대로면 다음 사람은 낡은 설명을 믿는다. 같은 정보가 두 곳에 있으면 한쪽만 고쳐져 어긋난다.

## 적용
- 시작 전: UI 설계와 구현 계획의 미결사항·불일치를 추측 없이 확인한다.
- 커밋 뒤: 코드·주석·스토리가 어긋난 곳을 찾아 고친다. 의도가 애매하면 사용자에게 올린다.
- 더는 맞지 않는 주석(API를 붙이기 전에 쓴 것 등)은 확인해서 틀리면 지운다.
- PR 전: 임시로 적어 둔 값·주소·주석이 남아 있지 않은지 확인한다.

## 관련
- [[update-derived-artifacts-with-code]]
- [[comments-standalone-explain-why]]
- [[remove-scratch-artifacts-before-commit]]
