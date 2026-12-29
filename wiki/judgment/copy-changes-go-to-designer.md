---
layer: wiki
type: judgment
title: 문구·디자인 판단은 임의로 바꾸지 않고 디자이너에게 확인한다
topic: 디자인·스토리북
status: approved
scope:
  paths: []
  tasks:
    - implement
    - report
always: false
pre_read: false
evidence:
  count: 3
  root_sessions: 3
  last: 2026-09-29
created: 2026-10-21
updated: 2026-10-21
---
# 문구·디자인 판단은 임의로 바꾸지 않고 디자이너에게 확인한다

## 요지
사용자에게 보이는 문구·색·아이콘 같은 디자이너·기획 결정사항은 사실과 어긋나 보여도 코드에서 임의로 바꾸지 않는다. 그대로 두고 확인 요청으로 넘긴다.

## 왜
문구와 디자인은 기획 의도가 담긴 결정이다. 개발자가 보기에 어색해도 의도가 있을 수 있고, 임의로 바꾸면 결정 주체가 모르는 사이 제품이 달라진다.

## 적용
- 코드 리뷰 발견사항에서 라벨·CTA 카피·색상·폰트·아이콘은 사전 필터링하고, 필요해 보이면 "디자이너 확인 필요"로만 적는다.
- 코드 동작 버그와 디자인 의도 충돌은 다른 범주로 구분한다.
- 기획이 정하지 않은 유저 노출 문구를 지어 넣지 않는다. 문구를 요청하거나, 눈에 띄는 기본값을 내보내 QA 때 빠진 문구가 드러나게 한다.

## 관련
- [[request-server-copy-changes-not-client-overrides]]
- [[no-legal-compliance-judgments]]
