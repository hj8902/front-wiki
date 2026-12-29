---
layer: wiki
type: judgment
title: 테스트를 통과시키려고 프로덕션 코드를 고치지 않는다
topic: 검증·확인
status: approved
scope:
  paths: []
  tasks:
    - test
    - implement
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last:
created: 2026-10-21
updated: 2026-10-21
---
# 테스트를 통과시키려고 프로덕션 코드를 고치지 않는다

## 요지
e2e·단위 테스트 인프라가 막혀도 프로덕션 코드(라우트·페이지·컴포넌트·loader)를 손보는 것은 선택지가 아니다. 우선순위는 fixture·mock 보강 → dev 서버 미들웨어로 mock 주입 → 환경변수 분기 → 해당 케이스 skip과 사유 명시다.

## 왜
테스트 때문에 바뀐 프로덕션 코드는 사용자에게 배포된다. "사실 안전한 변경"이라는 자기 설득은 검증되지 않은 가정이다.

## 적용
- 막히면 위 우선순위를 순서대로 시도하고, skip할 때는 사유를 테스트 파일에 적는다.
- 나쁜 예: 테스트에서 인증을 우회하려고 loader에 테스트 전용 분기를 넣는다.

## 관련
- [[no-comments-for-hypothetical-code]]
