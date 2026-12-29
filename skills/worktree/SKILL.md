---
name: worktree
description: Use when the user types /worktree. Creates and manages isolated git worktrees with subcommands (enter, exit, commit, pr, status).
---

# Worktree

격리된 git worktree를 서브커맨드로 관리한다.

## 명령어

```
/worktree [이름]                  # worktree 생성 및 진입 (현재 HEAD 기준)
/worktree status                  # 현재 worktree 상태 확인
/worktree dev [앱이름]            # worktree에서 dev 서버 실행
/worktree commit [메시지]         # lint + typecheck 후 커밋
/worktree pr [base브랜치] [제목]  # PR 생성 (기본 base: main)
/worktree exit                    # worktree 나가기 (보존)
/worktree exit --remove           # worktree 나가기 (삭제)
```

## 동작 상세

### `/worktree [이름]` (진입)

1. ARGUMENTS에서 서브커맨드가 아닌 값을 이름으로 파싱 (없으면 자동 생성)
2. `EnterWorktree` 도구 호출
3. `git branch -m worktree-<이름> <이름>`으로 접두사 제거
4. `git branch --unset-upstream <이름>`으로 upstream 추적 해제 (타겟 브랜치의 upstream을 상속받아 push 시 충돌 방지)
5. worktree 경로, 변경된 브랜치명 안내

### `/worktree status`

1. `git status`와 `git log --oneline -5`를 실행
2. 현재 브랜치, 변경사항, 최근 커밋 요약 표시

### `/worktree dev [앱이름]`

1. 현재 worktree 디렉토리를 확인
2. 패키지 매니저를 lockfile로 판별
3. 앱이름이 있으면 `--filter=<앱이름>` 옵션으로 특정 앱만 실행
4. 앱이름이 없으면 전체 `dev` 실행
5. 백그라운드로 실행하고 사용자에게 URL 안내 (dev 서버가 출력한 주소를 그대로, 예: `http://localhost:3000`)

### `/worktree commit [메시지]`

1. 프로젝트의 `package.json` scripts를 확인하여 lint, typecheck 명령어를 탐지
   - lint: `lint`, `eslint` 등의 script를 찾는다
   - typecheck: `check-types`, `typecheck`, `tsc` 등의 script를 찾는다
   - 패키지 매니저는 lockfile로 판별 (`pnpm-lock.yaml` → pnpm, `yarn.lock` → yarn, 그 외 → npm)
2. lint 실행 → 실패 시 중단하고 결과 표시
3. typecheck 실행 → 실패 시 중단하고 결과 표시
4. 모두 통과하면 `git add`로 변경 파일 스테이징
5. 메시지가 없으면 변경사항 기반으로 자동 생성
6. `git commit` 실행

### `/worktree pr [base브랜치] [제목]`

1. 커밋되지 않은 변경이 있으면 먼저 커밋할지 확인
2. `git push -u origin <브랜치명>`
3. base 브랜치: 첫 번째 인자 (생략 시 `main`)
4. 제목 생성 규칙:
   - 제목 지정 시: `[브랜치명] 제목` (예: `[auth-refactor] 로그인 기능 추가`)
   - 제목 생략 시: `[브랜치명] 자동생성된제목` (커밋 히스토리 기반)
   - `[브랜치명]` 접두사는 **항상** 포함
5. `gh pr create --base <base브랜치> --head <브랜치명>`

### `/worktree exit`

1. 커밋되지 않은 변경이 있으면 경고
2. `ExitWorktree { action: "keep" }` 호출

### `/worktree exit --remove`

1. 커밋되지 않은 변경이 있으면 확인 요청
2. `ExitWorktree` 호출 **전에 브랜치명 기억**해둘 것 (`git branch --show-current`) — exit 후엔 cwd가 바뀌어 worktree 컨텍스트로 조회 불가
3. `ExitWorktree { action: "remove" }` 호출
4. **잔존 브랜치 정리** (필수):
   - `git branch --list <브랜치명>` 으로 잔존 여부 확인
   - ExitWorktree 도구 명세상 `"remove"`는 worktree + 브랜치 둘 다 삭제하지만, 실제로는 브랜치가 남는 케이스가 있음 (특히 `discard_changes: true` 와 결합 시)
   - **잔존 + 머지됨** (`git log <브랜치> --not <main브랜치>` 가 비어있음): `git branch -d <브랜치명>` 으로 안전 삭제
   - **잔존 + 미머지**: 사용자에게 잔존 사실 + 미머지 커밋 목록 알리고, 강제 삭제(`-D`) 여부 확인 받기
5. 최종 상태 보고 (worktree 제거됨 + 브랜치 처리 결과)

## 빠른 참조

| 명령어 | 설명 |
|--------|------|
| `/worktree` | 자동 이름으로 진입 |
| `/worktree auth-refactor` | 지정 이름으로 진입 (브랜치: `auth-refactor`) |
| `/worktree status` | 상태 확인 |
| `/worktree dev web` | `web` 앱 dev 서버 실행 |
| `/worktree dev` | 전체 dev 서버 실행 |
| `/worktree commit` | lint + typecheck 후 자동 메시지 커밋 |
| `/worktree commit "feat: 로그인"` | lint + typecheck 후 지정 메시지 커밋 |
| `/worktree pr` | main 대상, 제목: `[브랜치명] 자동생성` |
| `/worktree pr develop` | develop 대상, 제목: `[브랜치명] 자동생성` |
| `/worktree pr develop "로그인 기능"` | develop 대상, 제목: `[브랜치명] 로그인 기능` |
| `/worktree exit` | 나가기 (보존) |
| `/worktree exit --remove` | 나가기 (삭제) |
