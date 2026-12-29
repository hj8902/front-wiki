---
layer: wiki
type: background
title: Nitro node-server는 정적 파일을 빌드타임 매니페스트로 서빙하므로 빌드 뒤 복사한 파일은 404다
topic: 도구·환경
status: approved
scope:
  paths: []
  tasks:
    - deploy
    - storybook
    - setup
always: false
pre_read: false
evidence:
  count: 1
  root_sessions: 1
  last: 2026-08-12
created: 2026-10-21
updated: 2026-10-21
---
# Nitro node-server는 정적 파일을 빌드타임 매니페스트로 서빙하므로 빌드 뒤 복사한 파일은 404다

## 요지
Nitro node-server preset은 빌드 시점에 만든 assets 매니페스트에 있는 정적 파일만 서빙한다. 빌드가 끝난 뒤 `public/`에 파일을 복사해 넣으면 파일이 있어도 404가 난다. 부가 정적 산출물은 앱 빌드 전에 만들어 둔다.

## 동작
- 빌드가 `.output/server/index.mjs`에 허용 목록과 헤더 메타데이터(매니페스트)를 인라인한다.
- 런타임 `readAsset`은 매니페스트에 있는 경로만 `.output/public`에서 읽는다.
- 따라서 서빙 여부는 "파일이 디스크에 있는가"가 아니라 "빌드 때 매니페스트에 들어갔는가"로 정해진다.

## 흔한 오해
- "`.output/public`에 파일이 있으니 서빙된다": 매니페스트에 없으면 404다.
- "스토리북 같은 정적 산출물은 앱 빌드 뒤 복사하면 된다": 앱 빌드 **전에** `public/` 아래에 만들어 두어야 매니페스트에 포함된다.
- 배포 파이프라인에서 빌드 순서를 바꾸면 이 전제가 깨진다. 정적 산출물 단계가 앱 빌드보다 앞에 있는지 확인한다.

## 관련
- [[update-derived-artifacts-with-code]]
