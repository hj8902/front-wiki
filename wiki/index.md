# 엔지니어링 위키 목차

## 요청 해석·범위

- [[judgment/after-compaction-summary-is-source-of-truth]] — 컨텍스트 압축 뒤에 남아 있는 스킬 호출 인자나 초기 지시는 세션 초기 것일 뿐이다. (judgment · -)
- [[judgment/apply-correction-lens-to-whole-doc]] — 문서의 한 항목을 지적받으면 그 지적이 어떤 기준에서 나왔는지 한 줄로 뽑는다. (judgment · -)
- [[judgment/ask-undefined-spec-fields-propose-unified-shape]] — 기획·운영이 준 JSON·스펙에 뜻이 명시되지 않은 필드가 있으면 그럴듯하게 해석해 구현하지 말고 먼저 묻는다. (judgment · -)
- [[judgment/delegated-work-decide-then-report-after-pr]] — "PR까지 올려 달라"처럼 끝까지 맡긴 요청과 사람이 붙어 있지 않은 자동 작업에서는, 다른 쪽이 "먼저 묻는다"·"지시를 받는다"고 적은… (judgment · -)
- [[judgment/derive-scope-from-purpose-and-review-the-request]] — 요청자가 말한 내용을 정답으로 전제하지 않고, 요청의 목적을 한 문장으로 먼저 적은 뒤 그 목적에서 작업 범위를 코드로 도출한다. (judgment · -)
- [[judgment/follow-doc-pointers-and-list-unread-files]] — 주석이 풍부한 설계자료는 그만큼 자주 낡으므로 1차 자료로 취급하지 않는다. (judgment · -)
- [[judgment/no-legal-compliance-judgments]] — 법무·컴플라이언스는 개발자의 판단 영역이 아니다. (judgment · -)
- [[judgment/no-unrequested-extras-and-field-repurposing]] — 작업은 요청받은 범위까지만 한다. (judgment · -)
- [[judgment/ops-side-items-are-not-fe-concern]] — 안내 문서 등록, 채널·분류 설정, 콘텐츠 업로드, 문구 확정처럼 운영 사이드에서 등록·수정하는 것은 FE 관심사가 아니다. (judgment · -)
- [[judgment/qa-expected-behavior-is-the-fix]] — QA 항목을 고치거나 수정 방향을 보고할 때는 항목에 적힌 기대 동작을 그대로 수정 방향으로 쓴다. (judgment · -)
- [[judgment/read-the-spec-rules-before-implementing]] — 분기 규칙이 기획·프로토타입 문서에 적혀 있으면 추론으로 동작을 정하지 않고 그 문서를 읽어 그대로 구현한다. (judgment · -)
- [[judgment/reread-task-thread-fully]] — 업무 스레드를 근거로 일할 때는 새 요청이나 수정이 올 때마다 스레드의 모든 답글을 다시 읽는다. (judgment · -)
- [[judgment/stay-in-target-app-scope]] — 질문 대상 앱의 환경·설정은 증거(빌드 설정, 번들, 레포)로 확정된 것만 말한다. (judgment · -)

## 기획·플로우

- [[judgment/ask-list-screen-when-api-requires-search]] — 목록 화면을 요청받았는데 목록 API가 검색 조건을 필수로 받으면, 첫 화면에 목록을 보여줄 수 없다. (judgment · -)
- [[judgment/cta-copy-conveys-feel-not-precision]] — 버튼·안내 문구의 역할은 "금방 끝난다", "답하면 추천을 받는다" 같은 인상을 짧게 주는 것이다. (judgment · -)
- [[judgment/decide-plan-alternatives-yourself]] — 대안 비교는 결정의 근거이지 사람에게 고르게 하는 메뉴가 아니다. (judgment · -)
- [[judgment/ground-decisions-in-planning-intent-not-be-value]] — 동작·분기를 정할 때 BE 응답 값이나 필드 이름을 근거로 삼지 않는다. (judgment · -)
- [[design/notify-user-when-flow-stops-or-moves]] — 실패든 오류든 어떤 이유로든 흐름이 중단되거나 유저를 다른 화면·앱으로 옮겨야 하면 모달이나 토스트로 안내한다. (design · -)
- [[judgment/plan-new-flow-from-user-journey]] — 새 기능·새 플로우를 기획할 때는 "기존 구조 어디에 끼울까"가 아니라 진입부터 완료까지 사용자가 화면마다 무엇을 보고, 무엇을 기대하고… (judgment · -)
- [[judgment/precedent-purpose-differs-by-area]] — 선례(기존 코드·화면·흐름)는 참고 자료이지 정답이 아니다. (judgment · -)
- [[judgment/prototype-is-design-reference-not-engineering]] — 디자이너가 AI로 만든 프로토타입에서는 디자인·화면 플로우·기획 의도·이벤트 정의·제약사항만 참고한다. (judgment · -)
- [[judgment/start-from-invariant-not-past-decision]] — 동작이나 순서를 바꾸는 제안을 검토할 때는 "이 구간에서 무엇이 바뀌면 안 되나"를 한 줄로 먼저 세우고, 그것을 지키는 방법을 기본값으로… (judgment · -)
- [[judgment/survey-question-design-principles]] — 사용자에게 받는 설문은 선택지를 `네 / 아니요`로 단순하게 쓰고, 기준이 모호한 질문은 사용자가 바로 떠올릴 수 있는 구체 상황으로… (judgment · -)

## 코드 설계·구현

- [[judgment/block-unconnected-parts-in-code]] — 아직 연결하지 못한 것이 있으면, 사용자에게 된 것처럼 보이지 않게 코드로 막는다. (judgment · -)
- [[judgment/check-placeholders-before-adding-identifier]] — 상수·함수·타입을 새로 추가하기 전에 같은 도메인의 placeholder·TODO를 찾는다. (judgment · -)
- [[judgment/comments-standalone-explain-why]] — 주석은 그 파일만 읽는 사람이 이해할 수 있게 내용을 먼저 쓰고 참조(티켓·문서)는 뒤에 붙인다. (judgment · -)
- [[design/cross-cutting-concern-single-layer]] — 타이밍, 에러 처리, 로깅 같은 횡단 관심사는 하나의 계층에만 책임을 준다. (design · -)
- [[judgment/dont-guard-against-server-invariant-violations]] — 한 응답 안의 필드들이 서로 어긋나는 경우처럼 서버가 보장해야 하는 불변식은 프론트가 처리할 문제가 아니다. (judgment · -)
- [[design/explicit-non-overlapping-config-conditions]] — 분기 조건이 본질적으로 둘로만 갈리지 않으면 true/false로 표현하지 말고 조건 자체(범위·열거값)로 적는다. (design · -)
- [[design/extract-hooks-by-cohesion-not-by-kind]] — 훅은 "로직이니까"가 아니라 응집된 단위일 때만 분리한다. (design · -)
- [[judgment/follow-sibling-app-integration-patterns]] — 에러 리포팅·분석 같은 SDK를 새 앱에 붙일 때는 같은 모노레포의 다른 앱이 어떻게 연동했는지 먼저 확인하고 그 방식에 맞춘다. (judgment · -)
- [[design/monorepo-keep-changes-inside-app-folder]] — 모노레포에서 한 앱의 작업은 그 앱 폴더 안에서 끝낸다. (design · -)
- [[judgment/never-hand-edit-generated-api-code]] — 스펙에 아직 없는 값이 필요해도 자동 생성된 API 코드에 손으로 써 넣지 않는다. (judgment · -)
- [[judgment/no-comments-for-hypothetical-code]] — 아직 존재하지 않는 파라미터나 기능을 가정한 경고 주석, 일어나지 않는 일에 대한 방어 가드를 넣지 않는다. (judgment · -)
- [[judgment/no-verification-only-branches-in-service-code]] — 확인·테스트만을 위한 분기(URL 파라미터로 실험안 강제 진입 등)를 서비스 코드에 넣어 PR에 올리지 않는다. (judgment · -)
- [[judgment/request-server-copy-changes-not-client-overrides]] — 서버 에러 message를 그대로 화면에 띄우는 구조에서 기획 문구와 다르면 프론트가 코드별로 문구를 덮어쓰지 않는다. (judgment · -)
- [[design/respect-domain-folder-boundaries]] — 컴포넌트 폴더가 공용과 도메인별로 나뉘어 있으면 다른 도메인 폴더의 컴포넌트를 import하지 않는다. (design · -)
- [[design/reuse-library-mechanisms-before-building]] — 큐·재시도 같은 장치를 직접 만들기 전에 쓰는 SDK나 레포에 이미 같은 기능이 있는지 소스로 확인하고, 있으면 그것을 쓴다. (design · -)
- [[design/screens-follow-design-api-adapts]] — API를 붙일 때 화면을 API 구조에 맞춰 바꾸지 않는다. (design · -)
- [[design/server-is-single-source-of-verdicts]] — 서버가 판정·계산(결과 분류, 날짜, 요약 문구, 다음 단계)을 내려주면 앱은 그 값을 따른다. (design · -)
- [[background/tanstack-query-staletime-semantics]] — TanStack Query 메서드의 실제 동작은 이름이 아니라 `staleTime`과의 조합으로 정해진다. (background · -)
- [[judgment/use-generated-api-clients-not-raw-calls]] — 서버 스펙에 정의된 엔드포인트는 fetch로 직접 호출하지 않고 API 생성기로 만든 서비스·타입을 쓴다. (judgment · -)

## 검증·확인

- [[judgment/audit-unverified-config-before-moving-on]] — 추측으로 고른 설정값과 한 번도 안 돌린 코드는 다음 단계 전에 출처나 실행으로 검증한다. (judgment · -)
- [[judgment/bound-verification-time-and-stop-when-stuck]] — 브라우저 자동화나 도구로 확인할 때는 도구 바깥에 시간 제한을 건다. (judgment · -)
- [[judgment/code-is-baseline-ask-only-what-code-cannot-answe]] — 사실과 현재 동작에 관한 것은 기준 브랜치(main) 코드를 먼저 읽고 코드대로 처리한다. (judgment · -)
- [[judgment/confirm-server-field-semantics-before-gating-ui]] — 서버 필드의 의미가 화면의 막힘·열림을 정하면, 응답 모양만 보고 의미를 추측해 확정하지 않는다. (judgment · -)
- [[judgment/cross-verify-docs-and-code]] — 작업을 마치기 전에 문서·지침·코드·주석·스토리를 서로 대조해 불일치를 맞춘다. (judgment · -)
- [[judgment/ground-descriptions-in-code]] — 화면·동작에 대한 설명과 "막혔다"는 결론은 코드에서 근거를 확인한 뒤에만 쓴다. (judgment · -)
- [[judgment/hypothesis-must-explain-all-observations]] — 원인 가설을 세우면 그 가설이 참일 때 다른 관측이 어떻게 보여야 하는지를 먼저 따진다. (judgment · -)
- [[judgment/never-change-production-code-for-tests]] — e2e·단위 테스트 인프라가 막혀도 프로덕션 코드(라우트·페이지·컴포넌트·loader)를 손보는 것은 선택지가 아니다. (judgment · -)
- [[judgment/read-precedent-before-citing]] — "이 레포의 선례"라고 인용할 때는 기억에 의존하지 않고 그 파일을 실제로 열어 확인한 뒤 경로·줄번호와 함께 방금 읽은 내용으로만 인용한다. (judgment · -)
- [[judgment/test-guides-by-reimplementation-gap]] — 가이드·검증기의 품질은 그것만 보고 다시 구현했을 때 기존 구현과 얼마나 갈리는지로 확인한다. (judgment · -)
- [[judgment/verify-library-behavior-with-actual-options]] — 라이브러리 메서드를 제안할 때 메서드의 일반 설명으로 답하지 않는다. (judgment · -)
- [[judgment/verify-links-before-giving]] — 사람에게 링크를 줄 때는 먼저 직접 열어 기대한 페이지가 실제로 오는지 제목과 내용으로 확인한다. (judgment · -)
- [[judgment/verify-on-all-cases-not-one-sample]] — 검증은 도메인 하나, 주 경로 하나로 끝내지 않는다. (judgment · -)
- [[judgment/verify-permission-at-api-layer]] — 관리자 전용 같은 권한 기능은 메뉴·화면이 숨겨지는지만 보지 말고, 권한 없는 계정으로 API를 직접 호출해 막히는지 확인한다. (judgment · -)

## 리뷰

- [[judgment/answer-review-comments-on-pr-as-part-of-review]] — PR 리뷰 지적을 검토·반영했으면 해당 리뷰 코멘트에 답변을 다는 것까지 한 묶음으로 한다. (judgment · -)
- [[judgment/dont-flag-missing-env-fallback-in-review]] — 환경 변수에 fallback이 없다는 지적("미주입 시 undefined 호스트가 된다" 류)은 하지 않는다. (judgment · -)
- [[judgment/pr-replies-state-what-was-done-only]] — PR 리뷰 답글에 인사와 내 선택을 설득하는 이유 문장을 쓰지 않는다. (judgment · -)
- [[judgment/preexisting-gap-is-out-of-scope]] — 리뷰가 "이 에러 대응이 없다" 같은 누락이나 버그를 지적하면, 먼저 이번 변경 전 기존 코드가 어떻게 하는지 확인한다. (judgment · -)
- [[judgment/validate-review-comments-by-measurement]] — 외부 코드 리뷰 지적은 그대로 반영하지 않는다. (judgment · -)

## 커밋·배포

- [[judgment/amend-only-instructed-change]] — `git commit --amend`와 스쿼시는 사용자가 지시한 그 변경 범위에만 적용한다. (judgment · -)
- [[judgment/check-pr-state-before-claiming-reflected]] — 후속 커밋을 푸시했으면 보고하기 전에 PR의 상태와 대상 브랜치를 조회한다. (judgment · -)
- [[judgment/commit-and-push-before-replying]] — 외부로 나가는 것(PR 답변·리뷰 코멘트·"반영했습니다" 보고)은 해당 코드를 커밋·푸시한 뒤에만 쓴다. (judgment · -)
- [[judgment/commit-only-on-instruction]] — 맡긴 작업은 계획 승인 뒤 PR까지 스스로 진행한다. (judgment · -)
- [[judgment/confirm-external-config-in-prod-before-release]] — 코드가 읽는 외부 설정 파일(CDN JSON 등)이 있으면, 운영 배포 전에 그 파일이 운영 환경에도 올라가 있는지, 환경별로 나뉘는지… (judgment · -)
- [[judgment/deploy-only-on-explicit-instruction]] — 배포(워크플로 실행 포함)는 사용자가 분명히 시켰을 때만 실행한다. (judgment · -)
- [[judgment/dont-commit-test-data-unasked]] — "테스트 데이터를 넣어줘"는 워킹트리에 임시로 넣으라는 뜻이지 커밋 지시가 아니다. (judgment · -)
- [[judgment/lint-typecheck-before-commit]] — 커밋 직전에 항상 lint와 타입 체크를 실행하고 정상 통과 출력을 확인한 뒤 커밋한다. (judgment · -)
- [[judgment/pr-split-only-when-unrelated]] — 같은 대상 브랜치로 가는 이어진 변경은 PR 하나에 커밋으로 나눈다. (judgment · -)
- [[judgment/remove-scratch-artifacts-before-commit]] — 작업 중 만든 스크린샷, 콘솔 로그 폴더, 메모 파일 같은 확인용 산출물은 커밋에 섞지 않고 커밋 전에 제거한다. (judgment · -)
- [[judgment/scan-everything-before-publishing-publicly]] — 공개 저장소에는 조직·프로젝트를 특정하는 정보와 비밀값을 어디에도 넣지 않는다. (judgment · -)
- [[judgment/ship-what-you-changed-in-the-same-turn]] — 무엇이든 고쳤으면 그 턴에 나가는 곳(원격 브랜치, PR)까지 올리거나, 올릴지 묻는다. (judgment · -)
- [[judgment/split-side-effect-commands-and-check-state-after]] — 명령이 거절되거나 중단됐다는 표시가 뜨면 "실행 안 됨"이라고 말하기 전에 실제 상태부터 조회한다. (judgment · -)

## 보고·소통

- [[judgment/distinguish-confirmed-from-unverified]] — "그럴 수 있다"와 "실제로 그렇다"를 섞지 않는다. (judgment · -)
- [[judgment/do-not-attribute-own-brief-constraints-to-user]] — 다른 세션에 넘긴 브리프의 제약은 출처를 구분해 말한다. (judgment · -)
- [[judgment/dont-escalate-settled-questions]] — 설계 의도가 자료에서 읽히거나 플로우에 이미 답이 있으면 "정할 것"으로 올리지 않는다. (judgment · -)
- [[judgment/dont-explain-obvious-principles]] — 당연한 엔지니어링 원칙을 사용자에게 설명하거나 설득하지 않는다. (judgment · -)
- [[judgment/dont-say-be-fix-auto-reflects]] — FE 작업 보고에 "BE가 스펙·데이터를 고치면 FE는 코드 변경 없이 자동으로 따라온다" 류의 문장을 쓰지 않는다. (judgment · -)
- [[judgment/drafts-for-people-in-readable-prose]] — 사람에게 그대로 전달될 글의 초안은 수집 메모를 압축한 형태가 아니라, 항목마다 어떤 상황에서 무엇이 있었고 그 영향이 어땠는지가 문장으로… (judgment · -)
- [[judgment/explain-changes-with-code-concisely]] — 무엇을·왜·어떻게 바꿨는지 설명할 때는 긴 산문 대신 이전/이후 코드 조각과 짧은 문장으로 보인다. (judgment · -)
- [[judgment/post-only-in-designated-thread]] — 메신저 게시는 사용자가 지정한 과제 스레드 안에서만 한다. (judgment · -)
- [[judgment/questions-come-with-problem-fix-and-side-effects]] — 사용자에게 선택을 물을 때 "어느 쪽으로 할까요"만 던지지 않는다. (judgment · -)
- [[judgment/readable-report-format]] — 사람의 일은 "하기"에서 "감독하고 이해하기"로 옮겨 간다. (judgment · -)
- [[judgment/redevelopment-spec-not-patch-list]] — 다시 만드는 SDK·모듈의 인터페이스 문서는 "새 것이 이렇게 동작한다"는 명세만 쓴다. (judgment · -)
- [[judgment/report-to-pm-pd-non-technical]] — PM·PD에게 변경사항을 보고할 때는 FE가 이번에 바꾼 것만 토대로, 기술 용어 없이 알아보기 쉽게 쓴다. (judgment · -)
- [[judgment/say-how-you-verified-and-pass-is-not-done]] — "확인했다"에는 수단을 붙인다(스토리북 픽스처로, 실 서버 응답으로, 실제 앱을 띄워). (judgment · -)
- [[judgment/state-code-provenance]] — 코드를 인용하거나 동작을 설명할 때 그것이 우리 코드인지 서드파티(`node_modules`) 코드인지 파일 경로와 함께 먼저 밝힌다. (judgment · -)
- [[judgment/state-why-before-reading-out-of-scope]] — 직접 근거가 없어 다른 기능의 선례를 보려면 「무엇을 알려고 · 왜 여기를」 한 줄과 선례의 한계(같은 방식이라는 보장 없음)를 먼저 말한다. (judgment · -)
- [[judgment/user-visible-text-in-conversation-language]] — 최종 보고뿐 아니라 작업 중 진행 메모, 도구 호출 설명, 중간 안내까지 사용자에게 보이는 문장은 대화 언어로 쓴다. (judgment · -)

## 실험·이벤트

- [[design/config-candidates-with-decided-slot]] — A/B 후보를 설정(JSON 등)으로 관리할 때는 후보 목록과 확정안 필드를 분리한다. (design · -)
- [[background/experiment-structure-follows-purpose]] — A/B 실험을 설계할 때는 먼저 목적(전환 비교인지, 정보 수집인지)을 적고, 그 다음 **배정 시점**과 **대상 조건이 확정되는… (background · -)
- [[judgment/id-based-split-may-skew]] — 유저 ID의 짝수/홀수나 해시로 실험군을 나누면 모수가 작을 때 한쪽으로 치우칠 수 있다. (judgment · -)
- [[judgment/reuse-existing-event-names]] — 이벤트 로그를 추가할 때 기존 이벤트 타입에 같은·유사한 이벤트가 있는지 먼저 확인하고 있으면 그대로 재사용한다. (judgment · -)
- [[background/sdk-autocapture-collects-current-url]] — 분석·에러 SDK는 현재 URL을 쿼리스트링까지 스스로 수집한다. (background · -)
- [[judgment/shared-event-changes-are-separate-work]] — 여러 피처·실험안이 같이 쓰는 이벤트에 프로퍼티를 더하거나 의미를 바꾸면 진행 중인 실험 데이터와 다른 피처의 집계가 달라진다. (judgment · -)

## 디자인·스토리북

- [[judgment/copy-changes-go-to-designer]] — 사용자에게 보이는 문구·색·아이콘 같은 디자이너·기획 결정사항은 사실과 어긋나 보여도 코드에서 임의로 바꾸지 않는다. (judgment · -)
- [[judgment/design-values-default-over-existing-code]] — 디자인의 아이콘 크기·간격·패딩 수치가 기존 코드 값과 다르면 디자인 값을 기본 적용한다. (judgment · -)
- [[implementation/fluid-width-within-container-limits]] — 시안의 고정 px 너비나 `max-width`는 최소·최대 폭이 정해진 컨테이너 안이라면 그대로 옮기지 않고 100%로 채운다. (implementation · -)
- [[implementation/prototype-css-class-styles-carry-over]] — 시안 코드를 옮길 때는 JSX에 적힌 props만 보지 않는다. (implementation · -)
- [[judgment/update-derived-artifacts-with-code]] — 화면·기능 코드를 추가·수정·삭제했으면 그에 딸린 스토리·문서·스펙·가이드 재확인까지 같은 작업의 일부로 끝낸다. (judgment · -)

## 도구·환경

- [[judgment/mcp-add-user-scope]] — `claude mcp add`로 MCP 서버를 추가할 때는 항상 `-s user` 플래그로 사용자 전역에 등록한다. (judgment · -)
- [[implementation/never-hand-edit-pnpm-lock]] — `pnpm-lock.yaml`은 에디터·스크립트·sed로 직접 수정하지 않는다. (implementation · pnpm-lock.yaml)
- [[background/nitro-static-manifest-requires-prebuild]] — Nitro node-server preset은 빌드 시점에 만든 assets 매니페스트에 있는 정적 파일만 서빙한다. (background · -)
- [[implementation/switch-node-with-nvm-use]] — 커밋 훅이나 빌드가 특정 Node 버전을 요구하면 PATH를 직접 조작하지 말고 `nvm use <버전>`으로 전환한다. (implementation · -)
- [[implementation/use-full-worktree-paths]] — git worktree에서 작업할 때는 파일 읽기·편집 경로와 `cd`·`git`·`pnpm` 대상에 반드시 워크트리 전체 경로를 쓴다. (implementation · -)
- [[implementation/vite-env-var-three-places]] — `VITE_` 환경변수를 추가할 때는 환경별 `.env.*` 파일 전부와 `src/vite-env.d.ts`의 `ImportMetaEnv`… (implementation · .env*, src/vite-env.d.ts)

## 기타

- [[judgment/designer-requests-include-story-links]] — 디자이너·기획에 확인을 요청할 때는 어느 스토리북 스토리(또는 화면)에서 보면 되는지를 항목마다 함께 적는다. (judgment · -)
- [[judgment/prefer-app-config-over-shared-workflow]] — 내 앱에만 필요한 조치는 여러 앱이 함께 쓰는 공용 워크플로를 고치지 말고 앱 자체 빌드 설정에서 환경 조건으로 처리한다. (judgment · -)
