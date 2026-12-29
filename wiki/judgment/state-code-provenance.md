---
layer: wiki
type: judgment
title: 코드를 설명할 때 우리 코드인지 서드파티 코드인지 먼저 밝힌다
topic: 보고·소통
status: approved
scope:
  paths: []
  tasks:
    - report
    - debug
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-08-19
created: 2026-10-21
updated: 2026-10-21
---
# 코드를 설명할 때 우리 코드인지 서드파티 코드인지 먼저 밝힌다

## 요지
코드를 인용하거나 동작을 설명할 때 그것이 우리 코드인지 서드파티(`node_modules`) 코드인지 파일 경로와 함께 먼저 밝힌다. 번들 dist를 인용할 때는 원본 소스 경로도 함께 보인다.

## 왜
라이브러리 내부 동작은 고칠 수 없고 옵션·prop으로만 제어할 수 있다. 출처가 곧 "무엇을 할 수 있는가"를 가른다.

## 적용
- 좋은 예: "`node_modules/@tanstack/query-core/build/…` (원본 `src/queryClient.ts`)의 동작입니다. 우리가 바꿀 수 있는 건 `staleTime` 옵션뿐입니다."
- 나쁜 예: 라이브러리 내부 코드를 우리 코드처럼 보여 주고 "여기를 고치면 됩니다"라고 한다.

## 관련
- [[ground-descriptions-in-code]]
- [[verify-library-behavior-with-actual-options]]
