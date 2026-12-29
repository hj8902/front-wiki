---
layer: wiki
type: design
title: 실험 설정은 후보 목록과 확정안 자리를 나눠 둔다
topic: 실험·이벤트
status: approved
scope:
  paths: []
  tasks:
    - design
    - implement
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-10-21
created: 2026-10-21
updated: 2026-10-21
---
# 실험 설정은 후보 목록과 확정안 자리를 나눠 둔다

## 요지
A/B 후보를 설정(JSON 등)으로 관리할 때는 후보 목록과 확정안 필드를 분리한다. 확정안이 비어 있으면 후보 중 랜덤 배정하고, 채워지면 그 안만 쓴다.

## 왜
- 실험 결과가 나오면 코드 수정·배포 없이 설정만 바꿔 승자를 적용하려는 요구가 있었기 때문이다 (승자가 나오면 후보를 하나만 남겨 자동 적용되길 원함).
- 후보에서 하나만 남기는 방식보다 확정안 자리를 따로 두면 후보 이력이 남고 "결정 전/후" 상태가 필드 하나로 드러난다.

## 적용
- 좋은 예: `{ "variants": [{"variant":"A","layoutId":3},{"variant":"B","layoutId":4}], "variant": null }` → null이면 랜덤, `"B"`로 채우면 B 고정.
- 나쁜 예: 확정하려고 후보 배열에서 나머지를 지운다(무엇과 비교했는지 사라진다). 배정 로직을 코드에 하드코딩해 확정 때마다 배포한다.

## 관련
- [[id-based-split-may-skew]]
