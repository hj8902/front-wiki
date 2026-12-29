---
layer: wiki
type: judgment
title: 여러 앱이 쓰는 워크플로 대신 내 앱의 빌드 설정에서 해결한다
topic: 기타
status: approved
scope:
  paths: []
  tasks:
    - implement
    - deploy
    - setup
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 2
  last: 2026-10-29
created: 2026-10-21
updated: 2026-11-16
---
# 여러 앱이 쓰는 워크플로 대신 내 앱의 빌드 설정에서 해결한다

## 요지
내 앱에만 필요한 조치는 여러 앱이 함께 쓰는 공용 워크플로를 고치지 말고 앱 자체 빌드 설정에서 환경 조건으로 처리한다. 공용 워크플로를 꼭 고쳐야 하면 변경을 내 앱에만 한정하고 다른 앱은 이전과 똑같이 동작하게 둔다.

## 왜
- 추정: 공용 워크플로 변경은 그것을 쓰는 다른 앱의 빌드·배포에 영향을 줄 수 있다.
- 원문에는 지시만 있고 사유는 없다.

## 적용
- 고칠 수 있는 자리가 "앱 빌드 설정"과 "공용 워크플로" 둘이면 앱 빌드 설정을 고른다.
- 운영에서만 꺼야 하는 것(예: 소스맵)은 앱 빌드 설정에서 환경 값으로 분기한다.
- 공용 워크플로를 고쳐야 하면 먼저 기존에 비슷한 제외·포함 규칙이 있는지 확인하고 그 방식에 맞춘다.
- 변경 조건을 내 앱 경로·이름으로 한정한다. 다른 앱이 이전과 같게 동작하는지 확인한다.
- 나쁜 예: 공용 배포 워크플로의 업로드 단계에 제외 옵션을 넣어 모든 앱에 적용한다.
- 좋은 예: 내 앱 빌드 설정에서 운영 환경일 때만 해당 산출물을 만들지 않는다.

## 관련
- [[stay-in-target-app-scope]]
- [[follow-sibling-app-integration-patterns]]
- [[no-unrequested-extras-and-field-repurposing]]
