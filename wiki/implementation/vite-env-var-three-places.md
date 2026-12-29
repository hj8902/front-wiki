---
layer: wiki
type: implementation
title: VITE_ 환경변수를 추가하면 .env 파일들과 vite-env.d.ts 타입 선언을 세트로 고친다
topic: 도구·환경
status: approved
scope:
  paths:
    - ".env*"
    - src/vite-env.d.ts
  tasks:
    - implement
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
# VITE_ 환경변수를 추가하면 .env 파일들과 vite-env.d.ts 타입 선언을 세트로 고친다

## 요지
`VITE_` 환경변수를 추가할 때는 환경별 `.env.*` 파일 전부와 `src/vite-env.d.ts`의 `ImportMetaEnv` 타입 선언을 함께 수정한다.

## 왜
`.env`만 고치면 타입이 없어 `import.meta.env.VITE_X`가 `any`로 흘러가고, 한 환경 파일만 고치면 다른 환경에서 값이 비어 배포된다. 세 곳이 한 세트다.

## 적용
- 체크리스트: `.env.development`·`.env.staging`·`.env.production`(레포의 환경 파일 전부) + `src/vite-env.d.ts`.
- 커밋 전 `grep VITE_X`로 네 곳 모두에 있는지 확인한다.
- 나쁜 예: `.env.development`에만 넣고 타입 선언을 빠뜨린다.

## 관련
- [[audit-unverified-config-before-moving-on]]
