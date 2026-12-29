---
layer: wiki
type: background
title: 앰플리튜드 autocapture와 Sentry pageload transaction은 현재 URL을 쿼리까지 스스로 집어 간다
topic: 실험·이벤트
status: approved
scope:
  paths: []
  tasks:
    - analytics
    - security
    - implement
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-10-20
created: 2026-10-21
updated: 2026-10-21
---
# 앰플리튜드 autocapture와 Sentry pageload transaction은 현재 URL을 쿼리까지 스스로 집어 간다

## 요지
분석·에러 SDK는 현재 URL을 쿼리스트링까지 스스로 수집한다. URL에 토큰 같은 민감한 값을 실어 진입하는 앱은 SDK가 그 값을 가져가지 않도록 가리거나 URL에서 치워야 한다.

## 동작
- Amplitude autocapture(pageUrlEnrichment)는 `Page Location`·`Previous Page Location` 프로퍼티에 현재 URL 전체를 넣는다.
- Sentry 브라우저 SDK는 pageload transaction의 `browser.*` span description에 현재 URL을 넣는다.
- 둘 다 앱 코드가 명시적으로 보내지 않아도 일어난다. 전송 본문을 열어 보면 쿼리까지 들어 있다.

## 흔한 오해
- "우리 코드는 토큰을 로그에 안 보낸다": SDK가 URL을 통째로 가져가므로 앱 코드만 봐서는 유출 경로가 안 보인다.
- 유출 경로를 점검할 때는 "바깥 SDK가 현재 URL을 스스로 집어 간다"를 기준으로 실제 전송 본문을 연다.
- 대응은 진입 직후 URL에서 민감한 값을 제거하거나(`history.replaceState`), SDK의 URL 가공 옵션으로 가린다.

## 관련
- [[verify-library-behavior-with-actual-options]]
