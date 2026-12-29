---
layer: wiki
type: judgment
title: 디자이너 확인 요청에는 확인할 스토리 위치를 함께 적는다
topic: 기타
status: approved
scope:
  paths: []
  tasks:
    - report
    - storybook
always: false
pre_read: false
evidence:
  count: 2
  root_sessions: 2
  last: 2026-11-04
created: 2026-10-21
updated: 2026-11-16
---
# 디자이너 확인 요청에는 확인할 스토리 위치를 함께 적는다

## 요지
디자이너·기획에 확인을 요청할 때는 어느 스토리북 스토리(또는 화면)에서 보면 되는지를 항목마다 함께 적는다. 스토리북으로만 확인했다고 공유하는 글에는 그 스토리북 주소도 넣는다.

## 왜
- 추정: 읽는 사람이 같은 화면을 바로 열어 볼 수 있어야 확인이 이루어진다.
- 첫 근거의 원문에는 사유가 없다.

## 적용
- 확인 요청 항목마다 "무엇을 봐 달라"와 "어디서 보면 되는지(스토리 이름·주소 또는 화면 경로)"를 한 쌍으로 적는다.
- 확인 수단이 스토리북뿐이었으면 그 사실과 주소를 함께 적는다. 실제 환경에서 못 본 것은 못 봤다고 적는다.
- 나쁜 예: "완료 화면 분기 문구 확인 부탁드립니다."
- 좋은 예: "완료 화면 분기 문구 확인 부탁드립니다. 스토리 `완료/재진입`에서 볼 수 있습니다: <주소>"

## 관련
- [[say-how-you-verified-and-pass-is-not-done]]
- [[copy-changes-go-to-designer]]
- [[report-to-pm-pd-non-technical]]
