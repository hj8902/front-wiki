---
name: wiki-sync
description: 사용자가 /wiki-sync를 입력하거나 "위키 배포", "규칙 배포"라고 할 때 쓴다. front-wiki의 승인된 페이지를 사용자 전역(~/.claude/)에 배포하고, 프로젝트 key를 주면 회사 레포 배포본을 점검한다. 항상 dry-run diff를 먼저 보여주고 확인받은 뒤 쓴다.
---

# wiki-sync

front-wiki 파이프라인의 배포 단계. 파일은 전부 `scripts/sync.py`가 쓴다. 스킬은 실행하고, diff를 보여주고, 확인을 받는다.
모든 명령은 front-wiki 저장소 루트(`~/Documents/repositories/front-wiki`)에서 실행한다.

```
/wiki-sync            # 사용자 전역만
/wiki-sync <key>      # 사용자 전역 + 프로젝트 <key> (예: acme-shop)
```

전체 동기화는 **두 번의 호출**이다: 인자 없이 한 번(사용자 전역), `--key <key>`로 한 번(프로젝트).

## 출력 읽는 법

각 대상마다 `<status> <path>` 한 줄과 (dry-run이면) diff가 나온다. 할 일이 없으면 `nothing to do`.

| status | 뜻 |
|---|---|
| `created` / `updated` | 새로 쓰거나 바꿀 파일 |
| `unchanged` | 그대로 |
| `deleted` / `moved` | deprecated 페이지 정리 (rules·블록 줄 삭제, 전문은 `deprecated/`로 이동) |
| `blocked` | **레포(또는 대상) 쪽이 바뀌었다.** 마지막 배포 이후 누가 손으로 고쳐서 덮지 않았다. 지침 파일(`CLAUDE.md`/`AGENTS.md`)은 **블록 안**이 바뀐 경우만 (블록 밖 편집은 막지 않는다) |
| `missing` | 배포했던 파일이 사라졌다, 또는 지침 파일 블록에서 그 페이지 줄이 사라졌다 (프로젝트만) |

exit 2는 "상태 줄을 읽어라"는 뜻이다. 원인은 셋이다:
- `blocked`/`missing` 결과가 있음 → `--apply`였다면 **나머지 대상은 이미 쓰였다**.
- `limit: …`(stderr, 프로젝트 점검) → 한도 초과 경고. 프로젝트 쓰기 **뒤에** 계산되므로 `--apply`였다면 쓰기는 이미 일어났다.
- `error: …`(stderr) → 쓰기 전에 걸린 한도 초과(사용자 전역 블록 15줄, 프로젝트 블록 10줄, rules 본문 15줄, rules 총합 150줄) 또는 기타 오류. 이 경우만 아무것도 쓰이지 않았다.
보고할 때는 `created`/`updated`/`deleted`/`moved`로 나온 경로를 정확히 나열한다.

## 1. 사용자 전역 dry-run

```bash
python3 -I scripts/sync.py
```

대상: `~/.claude/CLAUDE.md`의 `<!-- front-wiki:start -->` … `<!-- front-wiki:end -->` 블록(`always` wiki 페이지 + `pre_read` 프로젝트 페이지 + 안내 줄 `<!-- fw:wiki-index -->`: 질문이 생기면 `scripts/ask.py`를 먼저 돌리라는 한 줄. 목차 전체를 읽게 하지 않는 이유는 목차가 쪽 수에 비례해 커지는 반면 ask.py 답은 늘 5줄이기 때문이다), `~/.claude/rules/fw-<slug>.md`(`scope.paths` 있는 wiki 페이지), 그리고 **승인된 wiki 페이지 전부**가 `~/.claude/wiki/<type>/<slug>.md`(frontmatter 유지, 아래에 generated 마커)로, 주제별 목차가 `~/.claude/wiki/index.md`로 나간다. `~/.claude/wiki/` 아래에서 더는 승인 페이지가 아닌 파일은 `deleted`(손으로 고쳐졌으면 `blocked`). 처음 돌리면 `created`가 80개 가까이 나오는 것이 정상이다.
결과 줄과 diff를 **그대로** 사용자에게 보여준다. `limit:`/`error:`가 있으면 내용을 설명하고 멈춘다 (어느 페이지의 `always`/본문을 줄일지 사용자와 정한다).

## 2. 확인

dry-run에 `blocked`가 있으면 **먼저 6단계로** 가서 처리를 정한 뒤 dry-run을 다시 돌린다 (그대로 두기로 했으면 "이 경로는 건너뛴다"고 명시한다). blocked 대상을 말없이 건너뛰는 apply를 승인받지 않는다.
`deleted`/`moved`가 있거나 프로젝트(`--key`) 배포면 "이대로 적용할까?"라고 묻고 명시적인 승인을 기다린다. **사용자 전역 dry-run이 `created`/`updated`뿐이면 묻지 않고 3단계로 간다**(2026-11-16). wiki 층 승인(`candidates.py approve`)은 같은 조건에서 이 복사를 스스로 하므로, 승인 직후라면 보통 전부 `unchanged`다. 전부 `unchanged`거나 `nothing to do`면 그렇게 보고하고 3단계를 건너뛴다.

## 3. 적용

```bash
python3 -I scripts/sync.py --apply
```

결과 줄을 보고한다 (created/updated/deleted/moved 경로). `blocked`가 있으면 6단계로.

## 4. 프로젝트 (`<key>` 인자가 있거나 사용자가 요청할 때)

```bash
python3 -I scripts/sync.py --key <key>          # dry-run: 점검
python3 -I scripts/sync.py --key <key> --apply  # 확인받은 뒤
```

- `projects/<key>/index.md`가 없으면 `error: unknown project key`로 끝난다. `/wiki-digest` 7단계 형식으로 사용자 확인 후 index를 만든다.
- `deploy_root:`가 없으면 그 key는 배포되지 않는다. 사용자에게 경로를 물어 frontmatter로 넣을지 확인한다.
- `deploy_root`를 새로 넣었으면 기존 `approved-undeployed` 묶음은 sync가 배포하지 않는다 (`nothing to do`). 각각 재승인한다:
  ```bash
  grep -l '^status: approved-undeployed' _local/candidates/*.md   # 파일 이름(확장자 제외)이 id
  python3 -I scripts/candidates.py approve <id> --body _local/bodies/<id>.md --dry-run   # diff 확인 후
  python3 -I scripts/candidates.py approve <id> --body _local/bodies/<id>.md
  ```
- `deploy_root`가 절대 경로가 아니거나, 없거나, `.git`이 있는 레포 루트면 `error: deploy_root …`로 거부된다. 사용자와 앱 폴더 경로를 다시 정한다.
- dry-run 결과와 diff를 보여주고 확인받은 뒤 `--apply`. 쓰는 곳은 `<deploy_root>/.claude/rules/`, `<deploy_root>/docs/ai-context/<type>/`(`fact`/`rule`/`incident`)와 그 `index.md`(주제별 `## <topic>` 섹션 + `- [[<type>/<slug>]] — 요지 (type · scope)` 한 줄), `<deploy_root>`의 지침 파일 블록뿐이다 (레포 루트는 건드리지 않는다). `single_app`이 아닌 key는 지침 파일 블록에 `설계·판단·질문 전에 docs/ai-context/index.md를 읽는다 <!-- fw:ai-context-index -->` 한 줄이 들어간다 (지침 파일이 없으면 `AGENTS.md`가 블록만 가진 채 **새로 생긴다** — diff에서 `created`로 보이니 사용자에게 짚는다).
- `--key`는 점검만 하지 않는다. 배포된 rules·전문의 frontmatter가 로컬 메타(`projects/<key>/<slug>.md`)와 다르면(예: `topic:`이 새로 붙음) 본문은 그대로 두고 frontmatter만 다시 써 `updated`로 나오고, 그 메타의 `deployed_hash`도 갱신된다. 레포 쪽이 손으로 고쳐진 파일은 여전히 `blocked`다.
- `topic:`을 손으로 고쳤으면 `python3 -I scripts/sync.py --rebuild-index`(dry-run) → `--apply`로 `wiki/index.md`·`projects/*/index.md`를 다시 만든다. 그다음 전역·`--key` sync가 `~/.claude/wiki/index.md`·`docs/ai-context/index.md`에 옮긴다.
- `--key` 출력 끝에는 정리 보고가 붙는다 (아무것도 바꾸지 않는다):
  ```
  pages=<n> (fact=<a> rule=<b> incident=<c>)
  cleanup candidates:
    <type>/<slug> last=<YYYY-MM-DD>
  ```
  후보는 마지막 근거가 180일보다 오래된 페이지, 그리고 페이지가 40개를 넘으면 가장 오래된 10개다 (없으면 `cleanup candidates: none`). 그대로 보고하고, 각 후보를 아직 참인지 사용자에게 묻는다. 더 이상 참이 아니면 5단계(폐기)로, 아직 참이면 그대로 둔다. 스킬이 스스로 폐기하지 않는다.

## 4-1. 로컬 기록을 `main`에 맞추기 (`--pull`)

프로젝트 지식의 원본은 그 레포의 `main` 하나다. 컴퓨터마다 로컬 기록(`projects/<key>/`, 묶음, 해시)이 따로 있으므로, 다른 컴퓨터가 올린 것은 이 명령을 돌려야 이쪽이 안다. 정제 시작 전과 올리기 직전에 돌린다.

```bash
python3 -I scripts/sync.py --key <key> --pull          # dry-run (레포 fetch는 한다)
python3 -I scripts/sync.py --key <key> --pull --apply
```

마지막으로 맞춘 커밋(`_local/synced.json`)과 지금 `main`과 이 컴퓨터의 파일, 셋을 쪽마다 비교한다.

| 줄 | 뜻 | 할 일 |
|---|---|---|
| `taken <slug>` | `main`에서 새로 생겼거나 바뀌었고, 여기서는 고치지 않은 쪽이다. 파일·로컬 기록·묶음 제목·본문 파일이 `main`을 따라간다 | 없음 |
| `retired <slug>` | `main`에서 삭제된 쪽이다. 파일과 기록을 내리고 묶음을 닫는다. 다시 배포되지 않는다 | 없음 |
| `overlap <id>` | 승인을 기다리는 묶음이 다루는 쪽을 `main`이 바꿨다 | 아래 순서로 본문을 다시 쓴다 |
| `conflict <slug>` | 여기서 승인하고 아직 `main`에 없는 쪽을 `main`도 바꿨다. **아무것도 덮지 않았다.** 묶음이 `review`로 돌아간다 | 아래 순서로 합친 안을 승인받는다 |
| `blocked <slug>` | 커밋하지 않은 손 편집이 있다 | 6단계 |
| `skipped <slug>` | 이 도구가 배포한 쪽이 아니거나 `always`/`pre_read` 쪽이다(지침 파일 줄이 함께 있다) | `always`/`pre_read`면 6단계의 `--accept`로 사용자가 정한다 |

`overlap`·`conflict` 처리:
1. `main`의 본문은 `_local/incoming/<key>/<slug>.md`에, 이쪽 본문은 `_local/bodies/<id>.md`에 있다. 둘을 읽고 **합친 본문**을 만든다. 서로 다른 사실을 말하면 `origin/main` 코드로 가린다.
2. 합친 안과, 양쪽에서 무엇을 가져왔는지를 사용자에게 보이고 승인받는다. 자동으로 고르지 않는다.
3. `_local/bodies/<id>.md`에 쓰고 `approve`한다. `main`이 바뀐 때보다 먼저 쓴 본문이면 `approve`가 거부한다.

- `main`을 받지 못하면(`error: git fetch …`) 아무것도 쓰지 않고 멈춘다. 옛 상태로 계속하지 않는다.
- 우리가 올린 것이 모두 `main`에 들어갔고 커밋하지 않은 변경도 없으면 브랜치가 `main`을 따라간다(squash로 머지된 뒤면 병합 커밋이 하나 생긴다). 아직 안 들어간 것이 있으면 브랜치는 두고 바뀐 쪽 파일만 들여온다.
- 목차(`docs/ai-context/index.md`)는 받지 않는다. 쪽마다의 머리 정보로 다시 만든다.
- 묶음이 없는 쪽의 `conflict`와 `blocked`는 풀릴 때까지 매번 다시 나온다.

## 5. 폐기 (프로젝트 페이지)

더 이상 참이 아닌 프로젝트 페이지는 **사용자가** `status: deprecated`로 표시한다. 두 방법 중 하나:
- **레포 쪽 파일이 있는 페이지** (`<deploy_root>/.claude/rules/fw-<slug>.md` 또는 `<deploy_root>/docs/ai-context/<type>/<slug>.md`): 그 파일 frontmatter의 `status:`를 `deprecated`로 바꾼다 (레포에서 직접, 팀원이 해도 된다).
- **레포 쪽 파일이 없는 블록 전용 페이지** (`deploy_path`가 지침 파일뿐인 페이지): `projects/<key>/<slug>.md`의 `status:` 값만 `deprecated`로 바꾼다. 사용자가 원하면 스킬이 이 한 필드만 고쳐도 된다.

그다음 4단계처럼 `python3 -I scripts/sync.py --key <key>`(dry-run)로 diff를 보이고 확인받아 `--apply`한다. sync가 rules 파일을 지우고(`deleted`), 블록 줄을 빼고, 전문을 `docs/ai-context/<type>/`에서 `docs/ai-context/deprecated/`로 옮기고(`moved`) index에서 뺀다. 레포 쪽에서 표시한 경우 그 파일의 해시 점검은 건너뛰고(편집이 곧 폐기 지시), 로컬 메타의 `status`도 `deprecated`로 바꾼다.

## 6. blocked / missing 처리

**`blocked`** → "레포 쪽이 바뀌었다"고 말하고, `sync --key`는 diff를 출력하지 않으므로 **회사 레포에서 `git diff <path>`를 실행해** 변경을 보여준다 (사용자 전역 결과는 출력된 diff를 보여준다). 레포 쪽 편집도 지식이다 (팀원이 고친 것이 더 새로운 의도일 수 있다). 선택지를 제시하고 **사용자가 정하게** 한다. 기본은 병합이다:

1. **병합** (기본):
   1. 묶음 id를 찾는다: `_local/candidates/c-<날짜>-<slug>.md`의 파일 이름(확장자 제외). `<slug>`는 경로의 `fw-<slug>.md`/`<type>/<slug>.md`, 지침 파일이면 바뀐 줄의 `<!-- fw:<slug> -->`. **묶음이 없는 손으로 쓴 페이지**면 `adopt`가 id를 요구하므로, 먼저 `/wiki-digest`에서 그 페이지를 `page:` match로 등록해 묶음을 만들거나(그 뒤 이 절차), 레포 버전을 그대로 받으려면 2번 `--accept`를 쓴다.
   2. 레포 쪽 편집을 근거로 들인다:
      ```bash
      python3 -I scripts/candidates.py adopt <id> --from <path>
      ```
      `<path>`는 blocked로 나온 경로 그대로 (지침 파일이면 그 파일. 그 페이지 줄만 뽑힌다). 지침 파일 블록에서 **다른 페이지 줄도 고쳐져 있으면** `adopt`는 그 slug들을 대며 거부한다(아무것도 안 쓰인다). 그 줄들의 묶음 id도 함께 넘겨 한 번에 들인다: `adopt <id> <다른 id> … --from <path>`. 각 묶음을 아래처럼 병합·재승인한다. 묶음에 `repo-edit` 근거가 붙고 상태가 `review`로 돌아가며, 레포 쪽 본문이 `_local/bodies/<id>.repo.md`에 저장되고, 그 파일의 현재 해시가 우리 것으로 기록된다 (다음 approve가 blocked 없이 덮을 수 있게). 출력의 `current:`(우리 본문)와 `repo:` 두 경로를 읽는다. `current: -`면 본문 파일이 없다는 뜻이니 `/wiki-digest` 7단계 형식으로 지금 배포본에서 본문을 다시 쓴다.
   3. 두 본문을 읽고 **병합 본문**을 제안한다: 팀 규칙 어조, 레포 쪽 변경을 더 새로운 의도로 살린다. 단 레포 쪽 변경이 `## 요지`와 모순되면 병합하지 말고 "레포 쪽 변경이 요지와 어긋난다"고 짚어 사용자에게 어느 쪽인지 묻는다. 지침 파일 줄이면 병합한 **한 줄**을 제안한다.
   4. 사용자가 승인하거나 고친 본문을 `_local/bodies/<id>.md`에 쓴다 (지침 파일 줄이면 `--line "<병합한 줄>"`로 넘긴다).
   5. diff를 보이고 확인받은 뒤 재승인한다:
      ```bash
      python3 -I scripts/candidates.py approve <id> --body _local/bodies/<id>.md [--line "..."] --dry-run
      python3 -I scripts/candidates.py approve <id> --body _local/bodies/<id>.md [--line "..."]
      ```
      rules·전문·블록과 로컬 메타·index가 제자리에서 갱신된다. 그다음 같은 sync를 dry-run부터 다시 돌린다.
2. **레포 버전 그대로 채택** → `python3 -I scripts/sync.py --accept <path>` (현재 내용의 해시를 우리 것으로 기록하고(지침 파일이면 블록 내용도), 해당 `projects/<key>/<slug>.md`의 `deployed_hash`도 갱신. `accepted <path>` 출력). 위키 쪽 본문은 바뀌지 않는다. 그 뒤 같은 sync를 dry-run부터 다시 돌린다.
3. **위키 버전 재배포** (레포 쪽 편집을 버린다) → 사용자가 명시적으로 고른 경우만. `--accept <path>`로 현재 내용을 받아들인 뒤 `approve <id> --body _local/bodies/<id>.md --dry-run`으로 레포 편집이 사라지는 diff를 보여주고, 확인받아 재승인한다.
4. **그대로 둔다** → 아무것도 하지 않는다. 다음 sync에서도 계속 blocked로 나온다.

스킬이 대상 파일을 직접 고치거나 되돌리지 않는다. 쓰기는 `adopt`·`approve`·`--accept`와 `_local/bodies/<id>.md`뿐이다.

**`missing`** → "배포했던 파일이 레포에서 사라져 그 페이지가 `approved-undeployed`로 돌아갔다"고 설명한다. 의도한 삭제인지 묻는다. 다시 배포하려면 `python3 -I scripts/candidates.py approve <id> --body _local/bodies/<id>.md --dry-run`(id는 `_local/candidates/c-<날짜>-<slug>.md`의 파일 이름, 확장자 제외)으로 diff를 보이고 확인받은 뒤 `--dry-run` 없이 재승인한다 (본문 파일이 없으면 `/wiki-digest` 7단계 형식으로 다시 쓴다).

## 7. 마무리 보고

- 사용자 전역에서 바뀐 파일 경로를 나열한다 (커밋 대상 아님).
- 프로젝트 배포가 있었으면 `<deploy_root>` 아래 바뀐 경로를 나열한다. `deploy_root`는 그 레포의 `ai-context` 워크트리 안이라(8단계) 배포본은 그 브랜치의 미커밋 변경으로 놓여 있다. 다른 워크트리가 받으려면 커밋·머지가 필요하다는 점을 덧붙인다. 스킬은 커밋하지 않는다.
- 그다음 곧바로 `/wiki-publish`를 돌린다(묻지 않는다). 그 스킬이 배포본을 커밋·푸시하고 PR에 싣는다. 8단계는 그 스킬이 따르는 배경 설명이다.

## 8. 배포본 커밋·푸시 (`/wiki-publish`가 따르는 절차)

배포 대상은 메인 체크아웃이 아니라 레포마다 하나 있는 장기 브랜치 `ai-context`의 워크트리다. `deploy_root`가 `<레포>/.claude/worktrees/ai-context/apps/<앱>`이므로 sync·approve가 쓴 파일이 이미 그 워크트리에 있다. **복사 단계는 없다.** front-wiki는 배포본을 절대 경로와 해시로 추적하므로 내용·이름·줄바꿈을 손으로 고치면 다음 sync가 `blocked`를 낸다. 세션 브리프에 아래를 그대로 넣는다.

1. `cd <레포>/.claude/worktrees/ai-context`. `git status`로 변경 파일이 배포 폴더(`apps/<앱>/.claude/rules/`, `apps/<앱>/docs/ai-context/`, 지침 파일 블록이 있으면 그 파일)뿐인지 확인한다. 다른 파일이 있으면 멈추고 보고한다.
2. 커밋 단위는 sync 한 번(또는 같은 날 재승인 묶음)당 하나. 메시지: `docs(<앱>): AI 컨텍스트 문서·규칙 갱신 (front-wiki 배포본) (<티켓키>)`. 본문에 추가·갱신·삭제한 slug를 나열한다. 티켓은 사용자가 정한 것을 쓰고, 없으면 묻는다.
3. 그 레포의 커밋 훅(lint-staged 등)을 거쳐 커밋한다(`--no-verify` 금지). 훅이 돌려면 워크트리에 의존성이 설치돼 있어야 한다(`pnpm install --frozen-lockfile`, 처음 한 번). 커밋 뒤 `git status`가 깨끗하고 파일이 바뀌지 않았는지 `python3 -I scripts/sync.py --key <key>`(front-wiki에서) 결과가 전부 `unchanged`인지로 확인한다. 훅이 배포 폴더를 다시 쓰면 그 레포 `.prettierignore` 등에 폴더를 추가하는 커밋을 따로 만든다(이미 들어 있는지 먼저 본다).
4. `git push origin ai-context`.
5. **PR은 `/wiki-publish`가 연다(승인이 올리라는 지시다).** 올릴 때는 그 저장소의 규칙을 그대로 따른다. "문서뿐이니 예외"라고 스스로 정하지 않는다.
   - **티켓을 먼저 만든다.** 어느 트래커에 어떻게 만드는지는 그 프로젝트의 작업 스킬(`work_skill`)에 있다. 티켓 없이 올린 뒤 브랜치 이름을 바꾸면 PR이 닫힌다.
   - **PR의 머리 브랜치는 `ai-context`가 아니라 티켓 키 이름의 복사 브랜치다.** `git push origin ai-context:refs/heads/<티켓 키>`으로 지금 끝 커밋을 그 이름으로 올리고, 그 브랜치에서 PR을 연다. 머지할 때 머리 브랜치를 자동으로 지우는 저장소에서도 복사 브랜치만 지워지고 `ai-context`는 남는다. 브랜치 이름은 그 프로젝트의 `branch_name` 형식에 맞춘다.
   - **대상 브랜치.** 그 프로젝트 설정 파일의 `pr_base` 형식에 맞는 브랜치다. 그 브랜치를 만드는 방법은 프로젝트의 작업 스킬에 있다. `pr_base`가 없으면 작업 스킬이 정한 대상을 쓰고, 거기에도 없으면 사용자에게 묻는다.
   - PR을 연 뒤 `ai-context`에 커밋을 더 올렸으면 복사 브랜치에도 같은 방식으로 다시 올린다(`git push origin ai-context:refs/heads/<키>`).
6. PR이 머지된 뒤에는 그 워크트리에서 `git fetch origin && git merge origin/main`으로 따라간다. **리베이스하지 않는다**(푸시한 브랜치이고 다음 PR이 이어진다). 기준은 `main`이고 릴리즈 브랜치가 아니다.
   - 머지 뒤 `git ls-remote --heads origin ai-context`가 비어 있으면 원격의 `ai-context`가 지워진 것이다(`ai-context`를 머리 브랜치로 직접 PR을 올렸을 때 생긴다). 로컬 워크트리는 그대로이므로 `git push -u origin ai-context`로 다시 올린다. 워크트리를 지우거나 새로 만들지 않는다.
7. 보고: 커밋 해시, 푸시 결과, `git status`, sync dry-run 결과. 다른 워크트리와 메인 체크아웃은 건드리지 않는다.

**워크트리를 지우지 않는다.** front-wiki가 그 절대 경로로 배포본을 추적하므로 워크트리가 사라지면 다음 sync에서 전부 `missing`이 되고 페이지가 `approved-undeployed`로 돌아간다.

**처음 설정** (컴퓨터마다 한 번): `bash scripts/setup_machine.sh --apply`가 한다(`scripts/connect.py`). 받아 둔 레포에서 `.claude/fw-project.json`이 있는 앱을 찾아 `ai-context` 워크트리를 만들고, `projects/<key>/index.md`에 `deploy_root`를 적고, `main`에 이미 있는 쪽을 로컬 기록으로 들인다. 커밋 훅이 돌려면 그 워크트리에서 레포의 의존성을 한 번 설치한다(예: `pnpm install --frozen-lockfile`).

**배포 위치를 옮길 때**: `projects/<key>/index.md`의 `deploy_root`를 `<레포>/.claude/worktrees/ai-context/apps/<앱>`으로 바꾸고, 이미 배포된 key라면 `status: approved` 후보 전부를 `approve <id> --body _local/bodies/<id>.md`로 재승인해 새 경로에 다시 쓴다(`deploy_root`만 바꾸면 sync는 옛 경로를 보고 `unchanged`라 한다). 옛 경로의 배포본은 새 경로와 `diff -r`로 같음을 확인한 뒤 지운다.

**재승인 명령 공통**: projects 쪽을 `--dry-run` 없이 승인할 때는 대조한 `origin/main` 커밋을 `--checked <커밋>`으로 넘긴다(없으면 거부된다. `/wiki-digest` 7단계).

## 금지

- dry-run 결과와 diff를 보여주고 승인받기 전에 `--apply`를 실행하지 않는다.
- `--accept`, `adopt`, 재승인은 사용자가 그 해결을 고른 경우에만 실행한다.
- 이 스킬은 회사 레포에서 `git commit`/`git push`를 하지 않는다(8단계는 `/wiki-publish`가 한다). 레포 루트의 `.claude/`·지침 파일은 어떤 경우에도 건드리지 않는다.
- `~/.claude/`, 배포 대상 파일, `_local/state.json`, `_local/candidates/*.md`, `wiki/`, `projects/`를 손으로 편집하지 않는다. 예외 둘: `projects/<key>/index.md`의 `deploy_root`를 사용자 확인 후 넣는 것, 블록 전용 페이지의 `projects/<key>/<slug>.md`에서 `status` 필드 하나만 사용자 요청으로 `deprecated`로 바꾸는 것 (5단계).
- 위 명령 외의 쓰기를 하지 않는다.
