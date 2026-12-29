---
layer: wiki
type: judgment
title: 프로토타입은 디자인·플로우만 참고하고 엔지니어링 구조는 따르지 않는다
topic: 기획·플로우
status: approved
scope:
  paths: []
  tasks:
    - plan
    - implement
    - design
always: true
pre_read: false
line: 프로토타입은 디자인·플로우·기획·이벤트만 참고한다. 라우트·컴포넌트 구조는 따르지 않는다.
asks:
  - 프로토타입 코드를 그대로 옮겨도 되나
  - 프로토타입의 라우트 구조를 따라야 하나
  - 시안에서 무엇을 참고하나
evidence:
  count: 4
  root_sessions: 2
  last: 2026-09-21
created: 2026-10-21
updated: 2026-12-28
---
# 프로토타입은 디자인·플로우만 참고하고 엔지니어링 구조는 따르지 않는다

## 요지
디자이너가 AI로 만든 프로토타입에서는 디자인·화면 플로우·기획 의도·이벤트 정의·제약사항만 참고한다. 컴포넌트 설계, 라우트 구조, 상태 관리, 디렉토리 구조, 네이밍 같은 엔지니어링 결정은 프로토타입을 따르지 않는다.

## 왜
프로토타입의 구조는 검증된 설계가 아니다. "원본이 이렇게 되어 있다"는 구조 선택의 근거가 될 수 없고, 뒤로가기·딥링크·새로고침 같은 실제 요구는 레포 선례와 엔지니어링 판단으로 정해야 한다.

## 적용
- 참고하는 것: 화면, 플로우, 문구, 이벤트 정의, 설계자료의 제약.
- 참고하지 않는 것: 라우트, 컴포넌트·함수·인터페이스 설계, 상태 관리, 컨벤션.
- 플로우와 설계자료가 어긋나는 곳은 따로 목록으로 올린다.
- 프로토타입에 없는 UI(모달 등)를 임의로 추가하지 않는다.

## 관련
- [[read-the-spec-rules-before-implementing]]
- [[design-values-default-over-existing-code]]
- [[read-precedent-before-citing]]
