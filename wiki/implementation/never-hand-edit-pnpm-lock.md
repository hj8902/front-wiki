---
layer: wiki
type: implementation
title: pnpm-lock.yaml은 손으로 고치지 않고 충돌 시 HEAD 쪽을 받아 pnpm으로 다시 만든다
topic: 도구·환경
status: approved
scope:
  paths:
    - pnpm-lock.yaml
  tasks:
    - commit
    - merge
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-09-14
created: 2026-10-21
updated: 2026-10-21
---
# pnpm-lock.yaml은 손으로 고치지 않고 충돌 시 HEAD 쪽을 받아 pnpm으로 다시 만든다

## 요지
`pnpm-lock.yaml`은 에디터·스크립트·sed로 직접 수정하지 않는다. 충돌이 나면 main이 반영된 쪽(우리 브랜치 HEAD)의 락파일을 받아 `pnpm install --lockfile-only`로 재생성하고 `--frozen-lockfile`로 확인한다.

## 왜
락파일은 pnpm이 해석하는 생성물이라 손으로 고친 부분이 다음 install에서 뒤집히거나 미묘하게 깨진다. 반대쪽 락파일에서 시작하면 main에서 올린 버전들이 되돌아가는 대량 표류가 생기고, 무관한 패키지까지 diff에 섞인다.

## 적용
- 충돌 시: 우리 HEAD 쪽 락파일 채택 → `pnpm install --lockfile-only` → `pnpm install --frozen-lockfile`로 정합성 확인.
- 나쁜 예: 충돌 마커 주변만 손으로 지워 커밋한다.
- 재생성 뒤 diff에 무관한 패키지 변경이 보이면 시작점을 잘못 고른 것이다.

## 관련
- [[switch-node-with-nvm-use]]
