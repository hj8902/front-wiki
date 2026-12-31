---
layer: wiki
type: judgment
title: 요청 범위만 하고, 새 값은 새 필드로 제안한다
topic: 요청 해석·범위
status: approved
scope:
  paths: []
  tasks:
    - implement
    - plan
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 1
  last: 2026-11-05
created: 2026-11-16
updated: 2026-12-31
---
# 요청 범위만 하고, 새 값은 새 필드로 제안한다

## 요지
작업은 요청받은 범위까지만 한다. "이것도 필요하겠다" 싶은 것은 먼저 물어본 뒤 진행하고, 요청에 없는 후속 작업을 공유 글에서 약속하지 않는다. 새로 수집한 값은 의미가 다른 기존 필드에 끼워 넣지 않고 새 필드의 모양(이름·타입)을 FE가 먼저 정의해 BE에 제안한다.

## 왜
코드를 따라가면 "BE 필드가 없으니 있는 필드에 임시로 넣자", "옆 앱 화면도 고쳐야겠다"처럼 다음 빈칸이 저절로 보인다. 그 빈칸을 메우는 것은 잘하는 일이 아니라 범위 밖 결정이다. 기존 필드는 다른 곳(운영 통계 등)에서 쓰이고 있어 의미가 섞이면 되돌리기 어렵다. 반면 인터페이스를 FE가 먼저 정의해 제안하는 것은 협의를 빠르게 하므로 괜찮다.

## 적용
- 요청 글에 없는 작업(다른 화면·다른 레포·후속 PR)은 결론 한 줄로 끊고, 하려면 물어본 뒤 한다.
- 새 필드 모양을 제안할 때는 요청자가 준 필드 이름을 그대로 쓰고, "필드 없음"과 `false`를 구분할 수 있게 한다.
- 실험 플래그에 아직 없는 안을 확인하려고 서비스 코드에 확인용 분기를 넣지 않는다. 확인은 플래그 쪽에서 한다.

## 관련
- [[block-unconnected-parts-in-code]]
- [[commit-only-on-instruction]]
- [[ask-undefined-spec-fields-propose-unified-shape]]
- [[ops-side-items-are-not-fe-concern]]
