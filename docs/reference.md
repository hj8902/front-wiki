# 자세한 설명서

front-wiki를 고치거나 직접 명령을 돌리는 사람을 위한 문서다. 무엇을 하는 저장소인지, 어떻게 시작하는지는 [README](../README.md)에 있다.

모든 명령은 저장소 루트에서 실행한다. git으로 추적하는 것은 `wiki/`, `persona/`, `agents/`, `skills/`, `scripts/`, `githooks/`, `docs/`이고 `projects/`, `_local/`은 이 컴퓨터에만 있다.

## 실행 순서

1. **extract**: 세션 기록(`~/.claude/projects/**/*.jsonl`)에서 지식 후보 발화를 `_local/raw/`로 추출한다.
   Slack 스레드의 결정은 `/wiki-slack <스레드 링크>`(`skills/wiki-slack/SKILL.md`)가 커넥터로 읽어 `_local/slack/*.txt`로 저장, `import_slack.py --from-text`로 `*.jsonl`을 만들고 `scripts/import_slack.py`로 `_local/raw/`에 넣는다.
2. **digest**: `/wiki-digest`로 raw를 판정해 `_local/candidates/`의 후보 묶음으로 정리한다.
3. **approve**: 후보를 검토해 승인하면 `wiki/<type>/` 페이지(또는 프로젝트 배포본)가 만들어진다. wiki 층 승인은 이어서 사용자 전역 `~/.claude/`로 복사까지 한다(아래 "승인 뒤 자동 전역 복사").
4. **sync**: `/wiki-sync`는 자동 복사가 보류됐을 때(`global-sync: not applied`)와 프로젝트 배포본 점검(`--key`)에 쓴다.
5. **ask**: `python3 -I scripts/ask.py "<질문>"`으로 승인된 쪽 중 질문에 맞는 쪽을 찾는다 (아래).

## 목차와 topic

모든 페이지는 frontmatter에 `topic:`을 가진다 (섹션 순서는 위키는 `fwlib/topics.py`, 프로젝트는 설정 파일의 `topics`가 정한다). 목차 네 개(`wiki/index.md`, `projects/<key>/index.md`, 배포본 `docs/ai-context/index.md`, `~/.claude/wiki/index.md`)는 같은 모양이다: `## <topic>` 섹션 아래 `- [[<type>/<slug>]] — 요지 첫 문장 (type · scope)` 한 줄. `topic:`을 손으로 고쳤으면 `python3 -I scripts/sync.py --rebuild-index`(dry-run 뒤 `--apply`)로 로컬 목차를 다시 만들고, 전역·`--key` sync가 배포본 목차와 frontmatter를 따라 고친다.

## 질문으로 찾기

```
python3 -I scripts/ask.py "주문 취소 버튼은 언제 숨나" [--key acme-shop] [--n 5] [--full]
```

전역 `~/.claude/CLAUDE.md` 블록의 안내 줄이 세션에게 이 명령을 먼저 돌리라고 알려 준다 (목차 전체를 읽는 비용은 쪽 수에 비례해 커지지만 이 답은 늘 5줄이다). wiki + projects의 승인 쪽을 제목·요지·본문으로 BM25 점수(한글은 글자 2-gram, 영문·식별자는 단어)를 매겨 상위 N쪽을 `순위 · 경로 · 제목 · topic · 요지 첫 문장`으로 보여준다. `--full`은 요지·적용 절까지, `--key`는 그 프로젝트 쪽만(wiki 쪽은 항상 포함). 표준 라이브러리만 쓰고 1초 안에 끝난다. 배포된 projects 쪽의 본문은 배포본(`docs/ai-context/`)에서, 미배포 쪽은 `_local/bodies/`에서 읽는다(읽기만).

## 테스트

```
python3 -I scripts/run_tests.py
```

## 스킬

`skills/`의 스킬 가운데 아래 셋이 파이프라인을 구동한다. LLM은 판정 JSON과 페이지 본문만 만들고, 파일은 CLI가 쓴다.

- `/wiki-digest` (`skills/wiki-digest/SKILL.md`): extract·import → 미판정 raw 섹션 판정 → `candidates.py apply` → review 묶음 보고 → 승인(`approve`)·수정(`edited`)·거절(`reject`)·병합(`merge`).
- `/wiki-slack <스레드 링크>` (`skills/wiki-slack/SKILL.md`): Slack 스레드 → `_local/slack/<channel>-<ts>.txt` → `--from-text` → `.jsonl` → `import_slack.py` → raw. 요약 줄 `slack_threads=N messages=N new=N dedup=N`. 이어서 `/wiki-digest --no-extract`. Slack 근거(`source: slack`)는 1개로 `review`.
- `/wiki-sync [key]` (`skills/wiki-sync/SKILL.md`): 배포. 동기화는 두 단계다.
  1. `python3 -I scripts/sync.py` — 사용자 전역(`~/.claude/CLAUDE.md` 블록, `~/.claude/rules/fw-*.md`, 승인된 wiki 페이지 전부와 주제별 목차 `~/.claude/wiki/<type>/<slug>.md`·`~/.claude/wiki/index.md`). dry-run diff 확인 후 `--apply`. wiki 층 승인 직후라면 자동 복사가 이미 끝나 보통 전부 `unchanged`다.
  2. `python3 -I scripts/sync.py --key <key>` — 프로젝트 배포본 점검. dry-run 확인 후 `--apply`. `blocked`는 아래 세 가지 해결 중 하나로 처리한다. 회사 레포 커밋은 사용자가 한다. 배포 대상 `deploy_root`(`projects/<key>/index.md`)는 메인 체크아웃이 아니라 그 레포의 장기 브랜치 `ai-context` 워크트리(`<레포>/.claude/worktrees/ai-context/apps/<앱>`)다. 배포본을 절대 경로로 추적하므로 워크트리는 지우지 않는다 (`skills/wiki-sync/SKILL.md` 8단계). 단일 앱 레포는 `index.md`에 `single_app: true`를 두고 워크트리 루트를 `deploy_root`로 쓰며, `docs/ai-context/` 전문만 받는다.

### 승인 뒤 자동 전역 복사

`candidates.py approve`는 wiki 층 묶음을 승인한 뒤 `sync.run_global`을 dry-run으로 먼저 돌린다. 결과가 `created`·`updated`·`unchanged`뿐이면 그대로 적용하고 `global-sync: applied (N changed)`를 낸다. `blocked`(복사본이 손으로 고쳐짐)·`deleted`(더는 승인 쪽이 아님)·한도 초과가 하나라도 있으면 복사본에 아무것도 쓰지 않고 `global-sync: not applied …`와 exit 2를 낸다(승인 자체는 유효). 이때는 `/wiki-sync`로 사람이 정한다. `--dry-run`과 projects 층 승인은 복사하지 않는다. 끄려면 `--no-global-sync`.

### 지침 파일 블록의 배치

`CLAUDE.md`·`AGENTS.md`의 `<!-- fw-block:start -->` … `<!-- fw-block:end -->` 블록은 마커 앞뒤와 안쪽에 빈 줄을 두고 쓴다. prettier가 그대로 두는 배치라서, 대상 레포의 커밋 훅이 블록을 고쳐 `blocked`가 나는 일이 없다. 블록의 내용 비교(`block_lines`)는 안쪽 앞뒤 빈 줄을 뗀 줄만 본다.

### 중복 검사와 주장 기록

기계는 후보만 뽑고 판정은 사람이 한다. 근거마다 그 근거를 붙인 판정의 `proposed`가 `claim`으로 남는다.

- `python3 -I scripts/candidates.py check` — 읽기 전용. 같은 layer/type/key 안에서 **근거 섹션을 공유**하거나(한 발화가 두 묶음으로 갈라진 경우), 제목+제안 문구의 문자 2-gram Jaccard ≥ 0.20, slug 토큰 Jaccard ≥ 0.50(그룹 공통 토큰은 뺀다)인 쌍을 `<id> ~ <id> (<이유>)`로 나열한다. 모순(갈림)은 기계가 뽑지 않는다: 실제 212개 묶음에서 claim 문구 거리로 뽑은 후보 38개가 전부 같은 규칙의 다른 면이거나 한 사실 묶음의 세부였다. 대신 `report --claims <id>`가 claim을 날짜순으로 보여 주고, 판정자가 `match`를 쓰는 순간(기존 `proposed`를 읽은 뒤) 발화가 그와 모순이면 사용자에게 올린다.
- `apply`는 이번 배치에 새로 만든 묶음이 기존 묶음과 위 기준으로 닿으면 stderr에 `warning: <새 id> ~ <id> (<이유>)`를 낸다. `--strict`면 경고가 검증 오류가 되어 아무것도 쓰지 않는다.
- `python3 -I scripts/candidates.py merge <id> --into <id>` — 같은 layer/type/key의 중복 묶음을 합친다. 근거(claim 포함)를 대상에 복사하고(uuid 중복 제외) 원본은 `merged into <id>` 사유로 `rejected`가 된다. 대상의 `edited`는 건드리지 않는다. 먼저 `_local/.bak/`에 스냅샷을 뜬다.
- 승인된 묶음(`approved`·`approved-undeployed`)에 새 근거가 붙으면(`apply`의 match, `merge`, `adopt`) `review`로 돌아오고 `reapprove: true`가 붙는다. `report`는 그 줄 끝에 `(재승인)`을 표시한다. 다시 `approve`하면 같은 페이지와 배포본이 제자리에서 갱신되고 표시가 사라진다. 페이지와 배포본은 재승인 전까지 이전 승인 내용 그대로다.

### 기준을 바꾼 뒤 다시 판정하기, 묶음 바로잡기

- `python3 -I scripts/candidates.py recheck [--apply]` — `pending` 묶음을 지금 기준으로 다시 판정해 `review`로 올린다(내리지는 않는다). 기준을 바꾼 뒤 한 번 돌린다. dry-run이 기본이다.
- `python3 -I scripts/candidates.py amend <id> [--title T] [--paths a,b] [--topic T]` — 묶음의 제목, 규칙 파일이 걸리는 경로(`scope.paths`), 목차 주제를 고친다. `--topic`은 쪽 파일에도 바로 적히므로, 이어서 `sync.py --rebuild-index --apply`와 `sync.py --key <key> --apply`를 돌리면 재승인 없이 목차의 묶음 위치가 옮겨진다(묶음을 만들 때 주제를 안 정하면 "기타"에 들어간다). 쪽 제목과 경로는 묶음에서 나오는데, 근거가 오래되면 제목이 지금 사실과 어긋나거나 폴더가 옮겨져 있다. `--paths ""`는 문서 전용 쪽으로 만든다(프로젝트 규칙 파일은 합계 150줄 한도가 있어, 고치다 실수하면 버그가 나는 규칙만 경로를 둔다). 승인 전에 고치고, 승인된 쪽이면 고친 뒤 재승인한다.

- `python3 -I scripts/candidates.py rename <id> --slug <새-이름> [--apply]` — 프로젝트 쪽의 파일 이름(slug)을 바꾼다. 주장을 코드에 맞춰 뒤집으면 제목·본문은 고쳐지지만 파일 이름과 `[[링크]]`는 옛 주장을 말하게 된다(예: 제목은 "실패하면 닫는다"인데 이름은 `…does-not-close`). 묶음·승인 본문·로컬 메타·배포된 규칙/문서 파일·목차 줄을 새 이름으로 옮기고, 다른 묶음 본문의 `[[옛-이름]]` 링크를 고쳐 그 쪽들도 재승인한다. dry-run이 기본이다. 배포본이 손으로 고쳐져 있으면 아무것도 쓰지 않고 멈춘다. wiki 층과 `always`/`pre_read` 쪽은 지원하지 않는다.

### 프로젝트 사실 쪽을 코드와 다시 대조하기

사실 쪽은 코드가 바뀌면 틀려진다. 두 가지로 잡는다.

- `python3 -I scripts/sync.py --key <key>`는 승인된 쪽의 `scope.paths` 가운데 배포 루트에서 아무 파일과도 맞지 않는 글롭을 `stale-path: <slug>: <glob>`(stderr, exit 2)로 알린다. 그 규칙은 한 번도 붙지 않는다는 뜻이다. `candidates.py amend <id> --paths`로 고친다.
- `python3 -I scripts/verify.py --key <key>`는 쪽 본문이 가리키는 파일이 마지막 대조 뒤 main에서 바뀐 쪽을 `recheck <slug>: changed: <파일>`로 알린다. 대조를 마치면 `--mark <slug>…`(전부는 `--mark-all`)로 그 커밋을 `_local/verify/<key>.json`에 적는다. 쪽을 고치지는 않는다.
- `/wiki-verify <key>`(`skills/wiki-verify`)는 승인된 쪽 전부를 `main`에 머지된 코드(`origin/main`)와 대조한다. 작업 브랜치·release·`develop`은 보지 않는다. 코드와 다르면 묻지 않고 코드대로 고쳐 재승인하고, 코드에서 없어진 것만 폐기 후보로 올려 사용자가 고르게 한다. 대조 기록은 `_local/verify/<key>.tsv`에 남는다. `ai-context` PR을 올리기 전, 앱 폴더가 크게 바뀐 뒤, 한 달에 한 번 돌린다.

### 검토 대상(`review`)으로 오르는 기준

묶음에 근거가 붙을 때 CLI가 계산한다. 이미 `review`인 묶음은 되돌리지 않는다.

- `projects`(사실): 근거 1건. 사실은 한 번 확인하면 사실이고, 배포본 PR이 검토 자리다.
- `wiki`(판단): 서로 다른 작업 3건. 작업은 루트 세션 하나 또는 Slack 스레드 하나다. 한 작업 안에서 여러 번 나와도 1건이다.
- `wiki`의 1건 예외: 위키 주인이 직접 "기억해"처럼 지시한 발화(`meta`), 메모리·rules에서 들여온 근거, 레포 쪽 편집(`adopt`).
- Slack 글이 주인의 글인지는 `_local/owner.json`(`{"emails": ["..."]}`)의 주소와 글쓴이 주소를 대조한다. 파일이 없으면 Slack의 어떤 글도 주인의 글로 치지 않는다. 세션 기록의 발화는 주인의 것으로 본다.

### 컴퓨터가 여러 대일 때

프로젝트 지식의 원본은 그 프로젝트 레포의 `main`이다. 컴퓨터마다의 기록은 `python3 -I scripts/sync.py --key <key> --pull`(dry-run, `--apply`로 쓴다)로 거기에 맞춘다. 정제 전과 올리기 직전에 돌린다(`scripts/fwlib/incoming.py`).

- `main`에서 새로 생기거나 바뀐 쪽은 들어오고(`taken`), 삭제된 쪽은 내려간다(`retired`).
- 양쪽이 같은 쪽을 고쳤으면(`conflict`) 덮지 않는다. `main`의 내용을 `_local/incoming/`에 두고 묶음을 `review`로 돌린다. 합친 본문을 새로 쓰기 전에는 승인되지 않고, 그 프로젝트는 올리지 않는다.
- 목차는 합치지 않고 쪽에서 다시 만든다.

위키 쪽은 주인 컴퓨터에서만 쌓는다. 주인 컴퓨터는 `_local/owner.json`(`{"emails": ["<주소>"]}`)이 있는 컴퓨터다. git에 올라가지 않으므로, 이 저장소를 새로 받은 컴퓨터는 모두 주인이 아닌 쪽에서 시작한다.

| 단계 | 주인 컴퓨터 | 그 밖의 컴퓨터 |
|---|---|---|
| 작업이 끝난 뒤 | `/gap-tally`(채점은 시험일 때만) → `/wiki-digest` | 바로 `/wiki-digest` |
| 추출 | 모든 세션 | 연결된 프로젝트의 세션, 설치한 날부터 |
| 정제 | 위키 + 프로젝트 | 프로젝트만. 위키 항목은 `apply`가 버린다 |
| 승인 | 주인 | 그 작업을 한 사람. 위키 쪽 승인은 거부된다 |
| 올리기 | front-wiki + 프로젝트 레포 PR | 프로젝트 레포 PR만 |
| front-wiki 커밋 | 공개 검사 뒤 허용 | 훅이 막는다 |
| 대기열 안내 | front-wiki 폴더의 세션 | front-wiki와 프로젝트 폴더의 세션 |

승인하는 사람이 달라도 `origin/main` 코드 대조(`--checked`)와 PR 리뷰를 거치는 것은 같다. 머지는 사람이 한다.

프로젝트 쪽을 승인할 때도 비밀값과 개인정보(이메일·전화번호·주민등록번호·사용자 폴더)를 검사한다. 걸리면 회사 레포에 쓰지 않는다. 회사 이름과 사내 주소는 거기서는 괜찮다.

### `blocked`의 세 가지 해결

`blocked`는 배포본(rules 파일, 전문, 지침 파일 블록)이 마지막 배포 뒤 레포 쪽에서 고쳐졌다는 뜻이고, 그 편집도 지식으로 다룬다. **병합**(기본): `python3 -I scripts/candidates.py adopt <id> --from <path>`가 레포 쪽 본문을 `_local/bodies/<id>.repo.md`에 저장하고 `repo-edit` 근거를 붙여 묶음을 `review`로 돌린다. 스킬이 두 본문을 병합해 제안하고, 사용자가 승인하면 `approve`가 병합본을 다시 배포한다. **레포 버전 채택**: `python3 -I scripts/sync.py --accept <path>`로 레포 쪽 내용을 그대로 우리 것으로 기록한다. **위키 버전 재배포**: 사용자가 명시적으로 고른 경우에만, `--accept` 뒤 기존 본문으로 재승인해 레포 편집을 덮는다 (diff 확인 필수). 어느 경우든 `approve`는 쓰기 전에 모든 대상을 점검하므로 `blocked`가 하나라도 있으면 아무것도 쓰지 않는다.

## 공개 검사

이 저장소는 공개다. 커밋마다 git 훅(`githooks/pre-commit`, `githooks/commit-msg`)이 `scripts/leaks.py`를 돌리고, 하나라도 걸리면 커밋이 멈춘다. 누가 커밋하든 같다.

| 보는 것 | 기준 |
|---|---|
| 비밀값 | JWT, Slack·GitHub·AWS·API 키, `password=…` 같은 꼴 (`scripts/fwlib/leaks.py`) |
| 개인정보 | 이메일, 전화번호, 주민등록번호, 내부 주소, `/Users/<이름>` |
| 회사·프로젝트·사람 이름 | `_local/private-words.txt` (한 줄에 정규식 하나. 목록 자체가 비공개라 git에 없다) |
| 올리지 않는 폴더 | `_local/`, `projects/` |

- 보는 대상은 스테이징한 파일의 내용과 이름, 커밋 메시지, 작성자 이메일의 도메인이다.
- 목록 파일이 없으면 검사를 못 한 것으로 보고 커밋을 멈춘다. 적을 이름이 없으면 빈 파일을 둔다.
- 전체 파일을 보려면 `python3 -I scripts/leaks.py --all`. 공개하기 전에 한 번 돌린다.
- 뜻으로 드러나는 것(약점이 읽히는 일화 등)은 잡지 못한다. `/wiki-publish`가 커밋 전에 diff를 읽는다.
- 세션 기록은 `_local/raw/`에 들어올 때 비밀값을 가린다. 그 폴더는 이 컴퓨터에만 있다.

훅들은 실수를 막는 장치이지 보안 경계가 아니다. `FW_ALLOW_*` 값이나 `--no-verify`로 넘길 수 있다.

## 프로젝트에 사본 넣기 (`scripts/release.py`)

프로젝트에서 일하는 사람은 이 저장소를 받지 않는다. 프로젝트 레포의 앱 폴더에 들어 있는 사본을 쓴다. 위키 주인이 승인한 것을 `/wiki-publish`로 올리면 이어서 `/wiki-release`가 돌아 프로젝트마다 사본을 바꾸는 PR을 연다. 사본은 그 PR이 머지될 때 바뀐다. `publish.py status`와 `check`는 사본이 이 저장소에 푸시된 것보다 오래되면 `위키 사본이 뒤처짐`이라고 알린다. 새 사본이 다른 원격 브랜치에만 있으면 뒤처진 것으로 세지 않고 그 브랜치 이름을 알린다. PR이 열려 있는지는 `/wiki-publish`가 확인한다. 주인의 컴퓨터에서만 본다.

```bash
python3 -I scripts/release.py <앱 폴더> [--apply]
```

- 들어가는 것: 승인된 위키 전부, `persona/`, 훅 6개, 검색(`ask.py`), 플러그인 설치(`plugins.py`), `code-reviewer`, `context-review`, 전역 규칙 줄(`.claude/rules/fw-common.md`. 특정 파일에만 적용하는 위키 규칙도 여기에 한 줄로 들어간다), 그 프로젝트의 지식을 쌓는 `context-digest`와 그 명령들. 목록은 `scripts/fwlib/release.py`에 있다.
- 들어가지 않는 것: 위키를 고치는 스킬, 시험 집계, Slack 가져오기, 설치 도구, `_local/`.
- 자리: `<앱>/.claude/docs/fw/`(이 저장소와 같은 폴더 모양). 만든 버전은 `COPY.json`에 커밋으로 적힌다. 훅은 `<앱>/.claude/settings.json`에 더하고 있던 설정은 남긴다.
- 적용 범위: Claude Code는 훅 설정을 대화를 시작한 폴더에서만 읽는다. 앱 폴더에서 대화를 열어야 훅이 돈다.
- 사본에서 달라지는 것(`scripts/fwlib/copied.py`): 프로젝트 쪽은 그 앱의 `docs/ai-context/`에서 읽는다. 리뷰 기록은 그 레포의 `.git/fw/`에 둔다. 사본의 파일은 훅이 손 편집을 막는다.
- 프로젝트 지식 집계: 위 표의 「그 밖의 컴퓨터」와 같은 규칙으로 돈다. 기록(원문·묶음·대기열)은 그 레포의 `.git/fw/`에 두고, 읽는 대화는 그 프로젝트에서 사본을 처음 쓴 뒤의 것뿐이다. 작업 스킬의 `done`이 대기열에 올리면 그 레포의 대화에 안내가 붙고, `/context-digest`가 정제·승인·PR까지 한다. 위키와 `~/.claude/`에는 쓰지 않는다.
- 이 저장소를 연결해 둔 컴퓨터에서는 `~/.claude/settings.json`의 훅이 돌고, 같은 이름의 사본 훅은 아무것도 하지 않는다. 사본의 집계 명령은 이 저장소의 같은 명령으로 넘어간다.

## 다른 컴퓨터에 연결하기 (`scripts/setup_machine.sh`)

지식을 직접 쌓고 승인하는 컴퓨터에서만 한다. 프로젝트에서 일하기만 하는 사람은 위의 사본을 쓴다.

이 저장소를 받은 컴퓨터의 Claude Code(`~/.claude`)를 이 체크아웃에 연결한다. dry-run이 기본이고 `--apply`로 쓴다. 여러 번 돌려도 된다.

```bash
bash scripts/setup_machine.sh [--repos <회사 레포들이 있는 폴더>] [--owner] [--apply]
```

1. 커밋 전 공개 검사 훅(`githooks/`)을 이 저장소의 git 훅으로 건다. 리뷰 책임자 에이전트(`agents/code-reviewer.md`. 푸시 전에 서브에이전트 한두 명에게 세 도구를 돌리게 하고 비교·수정·리포트. md·텍스트 문서만 바뀌었으면 1명에게 필요한 도구만 돌리게 한다. 앞 지적을 고친 것만 보는 재리뷰는 책임자가 직접 `/code-review`를 한 번 돌린다. 프로젝트가 리뷰 플러그인을 정했으면 첫 리뷰에서는 그 결과가 `/code-review`를 대신한다)와 스킬(`wiki-sync`, `wiki-digest`, `wiki-publish`, `worktree`, `context-review`)을 `~/.claude`에 심볼릭 링크로 건다. 위키 주인의 컴퓨터에서는 `--owner`를 준다. 주인만 쓰는 스킬(`wiki-slack`, `wiki-verify`, `gap-tally`, `wiki-release`)도 건다. 주인 표시(`_local/owner.json`)는 사람이 따로 적는다.
2. 받아 둔 레포의 프로젝트마다 문서용 워크트리(`<레포>/.claude/worktrees/ai-context`)와 `projects/<key>/index.md`를 만들고, `main`에 이미 있는 쪽을 로컬 기록으로 들인다(`scripts/connect.py`). 사람이 쓰는 체크아웃은 건드리지 않는다. 주인 컴퓨터가 아니면 설치한 날 이전의 대화는 추출하지 않는다. 그리고 프로젝트 설정 파일(`.claude/fw-project.json`)의 `work_skill`에 적힌 작업 스킬을 회사 레포에서 찾아 건다. 레포가 없거나 스킬이 아직 머지되지 않았으면 건너뛰고 알린다.
3. 질문에 관련 위키 쪽을 붙여 주는 훅(`scripts/hook_prompt.py`)을 `~/.claude/settings.json`에 등록한다. 기존 설정은 그대로 두고 백업을 남긴다. 이 훅은 관련 쪽이 없어도 사용자 메시지마다 "모든 글을 한국어로 쓴다"는 한 줄을 붙인다(긴 세션에서 규칙이 멀어져 영어가 다시 나오는 것을 막는다). 같은 단계에서 한국어 강제 훅(`scripts/hook_language.py`)도 등록한다: 요약 상자·작업 목록·도구 호출 설명에 영어 문장이 있으면 그 호출을 거절하고, 도구 호출 바로 앞의 진행 문장이 영어면 그 호출을 한 번 거절해 한국어로 다시 쓰게 하고(서브에이전트의 호출은 보지 않는다), 마지막 답이 영어면 턴을 한 번 되돌려 한국어로 다시 쓰게 한다(`FW_LANG_HOOK=off`로 끈다). 영어인지는 코드·경로를 뺀 글에서 영어 낱말이 한글 낱말의 두 배를 넘는지로 본다(한글 인용이 섞인 영어 답도 잡는다). front-wiki 폴더의 세션에서 메시지가 리서치 요청으로 보이면("리서치", "조사해", "알아봐", "가능한지") "직접 조사하지 않고 새 세션을 띄워 맡긴다"는 한 줄도 붙인다. 브리프 첫 줄에 `[리서치 세션]`이 있는 세션에는 붙이지 않는다(`FW_RESEARCH_HOOK=off`로 끈다). 규칙 강제 훅(`scripts/hook_guard.py`)은 커밋 훅 건너뛰기, 프로젝트 설정 파일의 형식에 맞지 않는 PR 대상·제목·브랜치 이름, 지시 없는 머지, 생성된 파일과 front-wiki 배포본의 손 편집을 거절한다(`FW_GUARD_HOOK=off`로 끈다). 푸시 전 리뷰 훅(`scripts/hook_review.py`)은 설정 파일에 `review_before_push`가 켜진 레포에서 `code-reviewer`가 보지 않은 변경의 `git push`를 거절한다. 이 저장소 자신의 푸시도 같다. `wiki/`만 바뀐 푸시는 통과한다(승인됐는지는 훅이 확인하지 않는다). 레포에 앱이 여럿이면 그 앱의 작업만 본다: 설정의 `work_branch` 형식인 브랜치이거나 그 앱 폴더의 파일을 바꾼 것이다. 그 앱의 파일을 티켓이 아닌 브랜치에서 바꿨으면 사용자에게 묻게 한다. 리뷰가 끝날 때 파일 내용의 지문을 `_local/reviews.jsonl`에 남기고, 푸시할 파일과 비교해 가른다. 마지막 리뷰의 결론이 "푸시 보류"여도 거절한다. 사용자가 그 턴에 지시한 푸시는 `FW_ALLOW_PUSH=1`로 지나간다(`FW_REVIEW_HOOK=off`로 끈다).
4. 승인된 위키 쪽을 `~/.claude`로 복사한다(`sync.py`). 계획에 `blocked`·삭제가 있으면 복사하지 않고 알린다.

이미 실제 파일이나 폴더가 있는 자리는 덮지 않고 `kept`로 알린다. 도구 설치(git·python3·node·Claude Code·gh), 회사 레포 받기, 로그인은 하지 않는다. 플러그인은 여기서 설치하지 않고 아래 `scripts/plugins.py`가 설치한다. macOS·Linux·WSL에서만 돈다. 

**설정한 뒤의 갱신**은 `scripts/update.py`가 한다. 필요할 때 직접 돌린다(`python3 -I scripts/update.py`). 새 커밋을 받고(fast-forward만), 바뀐 것이 있으면 위 설정을 같은 `--repos`로 다시 돌린다. 위키 주인의 컴퓨터에서는 아무것도 받지 않는다. 네트워크가 없거나 받은 폴더의 파일을 고쳐 둔 것이 겹치면 건너뛰고, 작업은 있던 버전으로 이어 간다. `~/.claude/CLAUDE.md`에 새로 들어온 줄은 다음 세션부터 읽힌다.

**프로젝트가 쓰는 플러그인**은 `scripts/plugins.py`가 설치한다. 작업 스킬의 `start` 0단계에서 돌린다. 이름과 마켓 주소는 프로젝트 설정 파일(`.claude/fw-project.json`)의 `plugins`에서 읽으므로 이 저장소에는 적지 않는다. 이미 있는 플러그인은 갱신하지 않고, 사람이 꺼 둔 것은 다시 켜지 않는다. 접근 권한이나 네트워크가 없으면 `skipped`로 알리고 끝나며, 작업은 플러그인 없이 이어 간다.

## 페르소나 (에이전트 정의)

`persona/`에 에이전트의 성향 정의가 있다. 공통 핵심 + 개발 역할 `persona.md` 위에 역할 파일(`persona-planning.md` 기획, `persona-design.md` 디자인, `persona-research.md` 리서치)을 덧씌우는 구조이고, 세션은 브리프의 "먼저 읽어라"로 읽는다(자동 로드 아님). 역할은 `persona.md` §1-7로 세션이 스스로 고른다. 프로젝트에서는 사본(`<앱>/.claude/docs/fw/persona/`)을 읽는다. 판단 규칙은 여기 없고 위키 페이지(`[[slug]]`)를 가리킨다. 시험 기록·정답지·브리프는 동료 이름과 원문이 들어 있어 `_local/profile/`에 남는다(비추적).
