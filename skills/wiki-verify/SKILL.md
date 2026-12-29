---
name: wiki-verify
description: 사용자가 /wiki-verify <key>를 입력하거나 "사실 쪽 다시 대조", "ai-context 낡은 것 확인"이라고 할 때 쓴다. front-wiki가 회사 레포에 내려보낸 프로젝트 사실 쪽을 그 레포의 main 코드와 다시 대조해, 코드와 달라진 쪽을 코드대로 고치고 없어진 것은 폐기 후보로 올린다.
---

# wiki-verify

프로젝트 사실 쪽(`projects/<key>/`, 배포본은 `<deploy_root>/docs/ai-context/`)은 코드가 바뀌면 틀려진다. 이 스킬은 승인된 쪽 전부를 **`main`에 머지된 코드**와 다시 대조한다. 코드가 기준이고, 그 코드는 어느 저장소에서나 `origin/main`이다. 작업 브랜치, release 브랜치, `develop`, 열려 있는 PR, 커밋하지 않은 변경은 보지 않는다.
모든 명령은 front-wiki 저장소 루트에서 실행한다.

```
/wiki-verify <key>            # 예: acme-shop
/wiki-verify <key> --since <YYYY-MM-DD>   # 그 날짜 뒤로 대조한 적 없는 쪽만
```

## 무엇을 다시 볼지는 기계가 알려 준다

```bash
python3 -I scripts/verify.py --key <key> --fetch
```

쪽마다 마지막으로 대조한 `origin/main` 커밋이 `_local/verify/<key>.json`에 적혀 있다. 이 명령은 쪽 본문이 가리키는 파일(백틱 안의 경로) 가운데 그 커밋 뒤로 main에서 바뀐 것이 있는 쪽을 `recheck <slug>: changed: <파일>`로, 한 번도 대조하지 않은 쪽을 `recheck <slug>: never checked`로 낸다. `sync.py --key <key>`도 해당 쪽이 있으면 `recheck: N page(s)` 한 줄을 붙인다.

- 나온 쪽만 3단계로 대조하면 된다. 아무것도 안 나오면 대조할 것이 없다.
- 대조를 마친 쪽은 기록한다: `python3 -I scripts/verify.py --key <key> --mark <slug>…` (전부면 `--mark-all`). 기록하지 않으면 다음에도 같은 쪽이 나온다.
- 본문에 파일 경로가 없는 쪽은 이 검사에 걸리지 않는다. 코드 밖 사실만 적은 쪽이면 그것이 맞고, 코드를 말하면서 위치를 안 적은 쪽이면 `## 적용`에 위치를 적는다.

## 언제 돌리나

- `ai-context` PR을 올리기 전.
- `main`에서 그 앱 폴더가 크게 바뀐 뒤(리팩터링, 폴더 이동, 기능 제거).
- 한 달에 한 번. 쪽이 40개를 넘으면 더 자주.
- `sync.py --key <key>`가 `stale-path:`를 냈을 때.

## 1. 대조할 코드를 맞춘다

아래 명령의 `origin/main`은 기본값이다. 프로젝트 설정 파일(`.claude/fw-project.json`)에 `fact_base`가 있으면 그 브랜치로 바꿔 쓴다.

`deploy_root`는 그 레포의 `ai-context` 워크트리 안이다(`projects/<key>/index.md`의 `deploy_root`).

```bash
git -C <워크트리> fetch origin
git -C <워크트리> rev-list --count HEAD..origin/main   # 0이 아니면 뒤처진 것
git -C <워크트리> diff --stat origin/main...HEAD -- . ':!**/docs/ai-context/**' ':!**/.claude/rules/**' ':!**/AGENTS.md' | tail -1   # 비어 있어야 한다
```

- 뒤처져 있으면 `git -C <워크트리> merge origin/main`으로 따라간다(리베이스하지 않는다). 병합이 충돌하면 멈추고 보고한다.
- 그 `ai-context` 브랜치로 **열려 있는 PR이 있으면 병합하지 않는다**(main의 커밋이 PR에 섞인다). 대신 읽기 전용 사본을 따로 꺼내 그것을 읽는다: `git -C <레포> worktree add --detach .claude/worktrees/verify-main origin/main`. 대조가 끝나면 `git -C <레포> worktree remove .claude/worktrees/verify-main`으로 지운다.
- 세 번째 명령이 비어 있으면 워크트리의 코드가 `origin/main`과 같다. 워크트리 파일을 그대로 읽어 대조한다.
- 비어 있지 않으면 그 워크트리에는 `main`에 없는 코드가 섞여 있다(`ai-context` 브랜치를 `main`이 아닌 곳에서 딴 경우다). 이때는 **워크트리 파일을 읽지 않는다.** `git -C <워크트리> grep <패턴> origin/main -- <경로>`와 `git -C <워크트리> show origin/main:<경로>`로 `origin/main`의 내용을 읽는다. 2단계의 `stale-path`는 워크트리 파일로 검사하므로 이 경우 `git -C <워크트리> ls-tree -r --name-only origin/main -- <경로>`로 다시 확인한다.

## 2. 도구가 잡는 것부터 본다

```bash
python3 -I scripts/sync.py --key <key>
```

- `blocked` / `missing` → `/wiki-sync` 6단계로 먼저 푼다.
- `stale-path: <slug>: <glob>` → 그 규칙이 가리키는 폴더가 없다. 코드에서 지금 위치를 찾아 `python3 -I scripts/candidates.py amend <id> --paths <새 경로들>`로 고치고 재승인한다. 그 내용이 통째로 없어졌으면 4단계의 폐기 후보로 넘긴다.

## 3. 쪽마다 코드와 대조한다

대상은 `projects/<key>/`에서 `status: approved`인 쪽 전부다(`--since`를 주면 `_local/verify/<key>.tsv`에 그 날짜 뒤 기록이 없는 쪽만). 쪽이 10개를 넘으면 10개 안팎으로 묶어 서브에이전트에 나눠 준다. 서브에이전트에는 아래를 그대로 준다.

> 쪽마다 배포본(`<deploy_root>/docs/ai-context/<type>/<slug>.md`)의 `## 요지`·`## 적용`을 읽고, 그 주장을 `origin/main`의 코드에서 직접 찾아 확인한다(읽기만. 1단계에서 정한 방법대로 워크트리 파일을 읽거나 `git grep`/`git show origin/main:`으로 읽는다). 판정은 넷 중 하나다.
> - `same`: 코드와 같다. 확인한 파일:줄을 적는다.
> - `differs`: 코드와 다르다. 지금 코드가 어떻게 되어 있는지와 파일:줄을 적는다. 뜻이 반대가 됐으면 `flipped`라고 덧붙인다.
> - `gone`: 그 화면·기능·값이 코드에서 없어졌다. 무엇으로 확인했는지 적는다.
> - `unverifiable`: 코드로 확인할 수 없는 주장이다(타 팀 합의, 인프라, 서버 쪽 값, 결정). 무엇이 코드에 없는지 적는다.
> 코드 위치가 본문과 달라졌으면(파일 이동·이름 변경) 내용이 같아도 `differs`로 올리고 새 위치를 적는다. 아무 파일도 고치지 않는다. 보고는 `<slug> | <판정> | <파일:줄> | <한 줄>` 형식으로만 한다.

## 4. 판정대로 처리한다

| 판정 | 처리 | 사용자에게 묻나 |
|---|---|---|
| `same` | 그대로 둔다 | 아니요 |
| `differs` | `_local/bodies/<id>.md`를 **코드대로** 고쳐 재승인한다. 제목이 어긋나면 `amend --title`, 규칙 경로가 어긋나면 `amend --paths` | 아니요. 고친 내용만 보고한다 |
| `differs` + `flipped` | 위와 같이 고치고, 파일 이름이 반대 뜻이 되면 `candidates.py rename <id> --slug <새-이름>`(dry-run 뒤 `--apply`) | 아니요 |
| `gone` | **폐기 후보로 올린다.** 스킬이 스스로 폐기하지 않는다. 사용자가 고르면 `/wiki-sync` 5단계로 폐기한다 | 예 |
| `unverifiable` | 그대로 둔다. 본문이 그 값을 코드로 확인한 것처럼 단정하고 있으면 "코드로는 확인할 수 없다"를 한 번 밝히게 고쳐 재승인한다 | 아니요 |

재승인은 `/wiki-digest` 7단계와 같다: `candidates.py approve <id> --body _local/bodies/<id>.md --dry-run`으로 diff를 보고 실행한다. 실행할 때는 방금 대조한 커밋을 `--checked <커밋>`으로 넘긴다(없으면 거부되고, 넘기면 대조 기록까지 함께 적혀 `--mark`를 따로 돌릴 필요가 없다). 본문 파일이 없는 쪽은 배포본에서 본문을 가져와 `_local/bodies/<id>.md`를 먼저 만든다.

### 4-1. 고쳐 쓴 본문을 다시 의심한다 (재승인 전, 빼먹지 않는다)

대조와 고쳐 쓰기는 코드를 잘못 읽을 수 있다. 고쳐 쓴 쪽은 재승인하기 전에, 앞의 결론을 모르는 서브에이전트에게 예전 쪽·고쳐 쓴 본문·`origin/main` 코드 셋을 주고 다시 확인시킨다. 볼 것은 넷이다.

- **틀리게 고침**: 새 문장이 코드와 다르다. 본문이 든 파일만 보지 말고 그 동작을 정하는 호출부·분기까지 따라간다(같은 prop 이름이 옆 컴포넌트의 것일 수 있다).
- **괜히 고침**: 예전 문장도 코드와 맞았다. 낱말을 좁게 읽지 않는다("자동 저장"은 버튼으로 저장하는 길이 함께 있어도 틀린 말이 아니다). 합의·이유를 적은 `## 왜`의 낱말은 코드와 어긋날 때만 바꾼다.
- **과장·누락**: "~만", "~뿐", "하나다", "없다"는 `grep`으로 다른 곳이 없는지 확인한 뒤에만 쓴다. 코드에 근거가 없는 성질("항상 빠르다")을 덧붙이지 않는다.
- **사라진 사실**: 예전 쪽에 있다가 빠진 문장 가운데 코드로 지금도 참인 것은 되살린다.

사용자에게 "코드는 A다"라고 보고하기 전에도 같다. 보고 문장은 본문보다 더 줄이므로 뜻이 바뀌기 쉽다. 줄인 문장이 코드와 같은 말인지 한 번 더 본다.

"주장과 코드가 다른데 어느 쪽이 맞나"는 묻지 않는다. 코드대로 쓴다. 사용자의 기억과 코드가 다를 때도 같다. 묻는 것은 폐기(`gone`)뿐이다.

## 5. 기록하고 보고한다

대조한 쪽마다 `_local/verify/<key>.tsv`에 한 줄을 더한다(없으면 만든다).

```
<YYYY-MM-DD>	<slug>	<판정>	<확인한 파일:줄 또는 ->
```

보고는 이 순서다.

1. 개수: `same` / `differs`(고침) / `gone`(폐기 후보) / `unverifiable`.
2. 고친 쪽: `<slug>` — 근거는 A였는데 코드는 B라 B로 썼다(파일:줄).
3. 폐기 후보: `<slug>` — 무엇이 없어졌나. 사용자가 고르게 한다.
4. `python3 -I scripts/sync.py --key <key>`의 결과(전부 `unchanged`이고 `stale-path`가 없는지).

배포본의 커밋·푸시·PR은 `/wiki-sync` 8단계를 따른다. 이 스킬은 회사 레포에서 커밋하지 않는다.

## 금지

- 회사 레포의 앱 코드를 고치지 않는다. 고치는 것은 위키 쪽뿐이다. 코드가 틀려 보이면 쪽은 코드대로 쓰고, 어긋남을 보고에 한 줄 적는다.
- 배포본(`docs/ai-context/`, `.claude/rules/fw-*.md`)을 손으로 고치지 않는다. 본문을 고쳐 재승인한다.
- `gone` 판정만으로 폐기하지 않는다.
- 대조 없이 "지난번에 봤으니 같다"고 적지 않는다. 판정마다 이번에 확인한 파일:줄이 있어야 한다.
