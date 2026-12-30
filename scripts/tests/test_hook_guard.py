import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS)

import hook_guard as hg  # noqa: E402

# Three made-up repositories with their own `.claude/fw-project.json`, and a wiki checkout that
# deploys to two of them. The hook reads the values from these files, never from its own code.
TMP = os.path.realpath(tempfile.mkdtemp(prefix="fw-guard-"))
BRANCH = r"^(?:[a-z]{2,6}-\d+|ai-context|release-[a-z0-9]+)$"
SHOP = os.path.join(TMP, "front")    # base, title and branch forms, a work skill, a closed channel
DESK = os.path.join(TMP, "tools")    # a branch form and a work skill only
NOTES = os.path.join(TMP, "notes")   # a single-app repository with no form at all
PLAIN = os.path.join(TMP, "plain")   # no project file
SHOP_WORKTREE = os.path.join(SHOP, ".claude", "worktrees", "shop-1")  # not there: its parent decides
LISTED = os.path.join(TMP, "wiki", "projects")
_OLD_PROJECTS_DIR = hg.PROJECTS_DIR


def _repo(folder, name, app, data):
    os.makedirs(os.path.join(folder, app, ".claude"))
    for args in (["init", "-q"], ["remote", "add", "origin", "https://github.example.com/acme/%s.git" % name]):
        subprocess.run(["git", "-C", folder] + args, check=True, capture_output=True)
    if data:
        with open(os.path.join(folder, app, ".claude", "fw-project.json"), "w", encoding="utf-8") as f:
            json.dump(dict(data, remote="github.example.com/acme/%s" % name), f)
        os.makedirs(os.path.join(LISTED, data["key"]))
        with open(os.path.join(LISTED, data["key"], "index.md"), "w", encoding="utf-8") as f:
            f.write("---\ndeploy_root: %s\n---\n" % os.path.join(folder, app))


def setUpModule():
    _repo(SHOP, "front", "apps/shop", {"key": "acme-shop", "branch_name": BRANCH, "pr_base": "^release-",
                                       "pr_title": r"^\[[A-Za-z]{2,6}-\d+[^\]]*\]\s*\S",
                                       "work_skill": "acme-shop-feature", "slack_no_post": ["C1"]})
    _repo(DESK, "tools", "apps/desk", {"key": "acme-desk", "branch_name": BRANCH, "work_skill": "acme-desk-feature",
                                       "generated": [r"/routes\.gen\.ts$"]})
    _repo(NOTES, "notes", ".", {"key": "acme-notes"})
    _repo(PLAIN, "plain", ".", None)
    hg.PROJECTS_DIR = LISTED


def tearDownModule():
    hg.PROJECTS_DIR = _OLD_PROJECTS_DIR
    shutil.rmtree(TMP, ignore_errors=True)


class BashTest(unittest.TestCase):
    def denied(self, command, cwd="/tmp"):
        return hg.check_bash(command, cwd)

    def test_hook_bypass_is_denied(self):
        for command in ("git commit --no-verify -m 'x'",
                        "git push --no-verify origin xyz-19",
                        "git commit -n -m 'x'",
                        "git commit -anm 'x'",
                        "git -c core.hooksPath=/dev/null commit -m 'x'",
                        "git -c \"core.hooksPath=/dev/null\" commit -m 'x'",
                        "git config core.hooksPath /dev/null",
                        "HUSKY=0 git commit -m 'x'"):
            self.assertIn("커밋 훅", self.denied(command) or "", command)

    def test_plain_git_passes(self):
        for command in ("git commit -m 'fix: 훅 수정'",
                        "git commit --amend --no-edit",
                        "git commit -am 'x'",
                        "git config --get core.hooksPath",
                        "git config core.hooksPath",
                        "git log -n 5",
                        "git push origin xyz-19",
                        "git status --short"):
            self.assertIsNone(self.denied(command), command)

    def test_the_next_line_is_another_command(self):
        for command in ("git commit -m 'a'\ngit log -n 3", "git commit -F m.txt\nsed -n 1,3p a.md"):
            self.assertIsNone(hg.check_bash(command, "/tmp"), command)
        self.assertIsNotNone(hg.check_bash("git commit \\\n  -n -F m.txt", "/tmp"))

    def test_words_inside_messages_do_not_count(self):
        self.assertIsNone(self.denied("git commit -m \"docs: --no-verify 를 쓰지 않는다\""))
        self.assertIsNone(self.denied("git commit -m \"$(cat <<'EOF'\nnever use --no-verify or gh pr merge\nEOF\n)\""))
        self.assertIsNone(self.denied("gh pr create --base release-ab12 --title \"[ABC-1] x\" --body \"base main 아님, gh pr merge 금지\"",
                                      SHOP_WORKTREE))

    def test_pr_needs_the_base_its_project_names(self):
        self.assertIn("^release-", self.denied("gh pr create --title 'x' --body 'y'", SHOP_WORKTREE))
        self.assertIn("--base 없음", self.denied("gh pr create --title 'x' --body 'y'", SHOP_WORKTREE))
        self.assertIn("--base main", self.denied("gh pr create --base main --title 'x'", SHOP_WORKTREE))
        self.assertIn("acme-shop", self.denied("cd %s && gh pr create -B master --fill" % SHOP))
        self.assertIn("--base shop-1", self.denied("gh pr create --base shop-1 --title '[SHOP-2] x'", SHOP))
        self.assertIsNone(self.denied("gh pr create --base release-cd34 --title '[SHOP-1] x'", SHOP_WORKTREE))

    def test_pr_title_has_the_form_its_project_names(self):
        create = "GH_HOST=github.example.com gh pr create -R acme/front -B release-g7js -H shop-273 "
        for title in ('-t "fix(shop): 장바구니가 비면 안내를 보인다 (SHOP-273)"',
                      "--title 'SHOP-273 장바구니'", '--title="장바구니"', "--title [SHOP-273]"):
            self.assertIn("PR 제목", self.denied(create + title + ' --body-file b.md'), title)
        self.assertIn("--fill", self.denied("gh pr create -B release-cd34 --fill", SHOP_WORKTREE))
        self.assertIn("fix(shop)", self.denied("gh pr edit 5336 --title 'fix(shop): x (SHOP-273)'", SHOP_WORKTREE))
        for title in ('-t "[SHOP-273] 장바구니가 비면 안내를 보인다"', "--title '[shop-264] 테스트를 더한다'",
                      '--title "[SHOP-264~268] 여러 티켓을 묶는다"', "--title '[SHOP-272, SHOP-273] 둘'",
                      '--title "$TITLE"'):
            self.assertIsNone(self.denied(create + title + ' --body "fix(shop): 본문"'), title)
        self.assertIsNone(self.denied("gh pr edit 5336 --title '[SHOP-273] x'", SHOP_WORKTREE))
        self.assertIsNone(self.denied("gh pr edit 5336 --body-file b.md", SHOP_WORKTREE))
        self.assertIsNone(self.denied("gh pr view 5336 --json title", SHOP_WORKTREE))
        self.assertIsNone(self.denied(
            "FW_ALLOW_TITLE=1 gh pr create -B release-x -H conflict-release-x --title 'Sync main Changes'",
            SHOP_WORKTREE))
        self.assertIsNone(self.denied("cat <<'EOF'\ngh pr create --title 'x'\nEOF", SHOP_WORKTREE))

    def test_a_remote_is_matched_as_a_whole_name(self):
        self.assertIsNone(self.denied("gh pr create -R acme/front-end --fill"))
        self.assertIsNone(self.denied("gh pr create -R other/acme/frontier --fill"))
        self.assertIn("acme-shop", self.denied("gh pr create -R Acme/front --fill"))

    def test_other_repos_may_target_main(self):
        self.assertIsNone(self.denied("gh pr create --base main --title 'x'", DESK))
        self.assertIsNone(self.denied("gh pr create --fill", DESK))

    def test_merge_needs_the_flag(self):
        self.assertIn("머지", self.denied("gh pr merge 103 --squash", SHOP_WORKTREE))
        self.assertIn("머지", self.denied("gh api -X PUT repos/o/r/pulls/12/merge"))
        self.assertIsNone(self.denied("FW_ALLOW_MERGE=1 gh pr merge 103 --squash", SHOP_WORKTREE))
        self.assertIsNone(self.denied("gh pr view 103 --json mergeable"))
        self.assertIsNone(self.denied("git merge origin/main"))


class BranchTest(unittest.TestCase):
    def denied(self, command, cwd="/tmp"):
        return hg.check_bash(command, cwd)

    def test_branch_outside_the_form_its_project_names_is_denied(self):
        cd = "cd %s && " % SHOP
        for command, cwd in (
                (cd + "git worktree add -b cart-summary .claude/worktrees/cart-summary origin/main 2>&1 | tail -2", "/tmp"),
                (cd + "git worktree add -b quiz .claude/worktrees/quiz origin/main 2>&1 | tail -2", "/tmp"),
                ("git worktree add .claude/worktrees/quiz", SHOP_WORKTREE),
                ("git worktree add --no-track -B fix/typo \"$PWD/.claude/worktrees/x\" origin/main", SHOP_WORKTREE),
                ("git checkout -b feat/start", SHOP_WORKTREE),
                ("git -C %s switch -c scan" % DESK, "/tmp"),
                ("git switch --create=scan", DESK),
                ("git branch --no-track temp origin/main", DESK)):
            self.assertIn("새 브랜치 이름", self.denied(command, cwd) or "", command)
        self.assertIn("/acme-desk-feature", self.denied("git switch -c scan", DESK))

    def test_ticket_keys_and_fixed_names_pass(self):
        for command in ("git worktree add --no-track -b abc-258 .claude/worktrees/abc-258 origin/main 2>&1",
                        "git worktree add .claude/worktrees/abc-260",
                        "git worktree add .claude/worktrees/xyz-19 -b xyz-19 --no-track origin/main",
                        "git checkout -b ABC-259",
                        "git branch --no-track ai-context origin/main",
                        "git switch -c release-ef56",
                        "git branch -m coupon-game abc-260"):
            self.assertIsNone(self.denied(command, SHOP_WORKTREE), command)

    def test_calls_that_create_no_branch_pass(self):
        for command in ("git worktree add --detach /tmp/exp origin/main 2>/dev/null",
                        "git worktree add .claude/worktrees/review origin/release-ab12",
                        "git worktree list",
                        "git worktree remove .claude/worktrees/coupon-game",
                        "git checkout main",
                        "git checkout -- src/a.ts",
                        "git switch release-ab12",
                        "git branch",
                        "git branch -vv",
                        "git branch --show-current",
                        "git branch -D coupon-game",
                        "git branch -r --sort=-committerdate",
                        "git log --oneline -5 branch",
                        "git commit -m 'feat: checkout -b coupon-game 안내'",
                        "ls .git/worktrees"):
            self.assertIsNone(self.denied(command, SHOP_WORKTREE), command)

    def test_reading_about_branches_passes(self):
        for command in ("grep -rn \"git branch\" docs", "git branch -u origin/abc-258 abc-258",
                        "rg 'git checkout -b' notes"):
            self.assertIsNone(self.denied(command, SHOP_WORKTREE), command)

    def test_a_call_is_found_wherever_a_command_starts(self):
        for command in ("A='x y' git switch -c scan", "if true; then git switch -c scan; fi",
                        "(git switch -c scan)", "ls\ngit switch -c scan", "git switch \\\n  -c scan"):
            self.assertIn("새 브랜치 이름", self.denied(command, SHOP_WORKTREE) or "", command)

    def test_calls_behind_a_wrapper_are_found_and_quoted_words_are_not(self):
        for command in ("if git checkout -b bad; then :; fi", "timeout 10 git switch -c bad", "bash -c \"git checkout -b bad\"",
                        "sh -lc 'cd /x && git switch -c bad'", "# don't\ngit checkout -b bad\necho 'x'"):
            self.assertEqual(hg.new_branches(hg.strip_texts(command)), ["bad"], command)
        for command in ('grep -rnE "git switch|git branch" docs', 'grep "a; git switch -c x" f', 'echo "if git switch -c x"'):
            self.assertEqual(hg.new_branches(hg.strip_texts(command)), [], command)
        self.assertIn("--no-verify", self.denied('git commit -m"a\nb" --no-verify') or "")

    def test_the_share_done_in_another_repository_follows_that_repository(self):
        pr = "gh pr create --base main --title 'feat: x' --body a"
        self.assertIn("대상 브랜치", self.denied(pr, SHOP) or "")
        self.assertIsNone(self.denied("cd %s && %s" % (DESK, pr), SHOP))
        self.assertIsNone(self.denied("cd %s\n%s" % (PLAIN, pr), SHOP))
        self.assertIsNone(self.denied("gh pr create --repo acme/tools --base main --title 'feat: x' --body a", SHOP))
        self.assertIn("브랜치 이름", self.denied("cd %s && git switch -c feature/x" % DESK, NOTES) or "")
        for command in ("cd %s && %s" % (SHOP, pr), "cd %s/apps/shop && cd .. && %s" % (DESK, pr), "cd $X && " + pr,
                        "gh pr create --repo github.example.com/acme/front --base main --title 'feat: x' --body a",
                        pr + " --repo acme/front; echo done", "url=$(" + pr + " -R acme/front)", pr + " --repo acme/front.git",
                        "gh pr edit 5 -R acme/tools --add-label a && " + pr):
            self.assertIn("대상 브랜치", self.denied(command, SHOP) or "", command)

    def test_other_repos_and_the_flag_pass(self):
        self.assertIsNone(self.denied("git checkout -b feat/order-history", NOTES))
        self.assertIsNone(self.denied("git checkout -b anything", hg.ROOT))
        self.assertIsNone(self.denied("FW_ALLOW_BRANCH=1 git checkout -b spike/zero-upgrade", SHOP_WORKTREE))


class OneAppOfManyTest(unittest.TestCase):
    """The PR form of an app is not asked of another app's work in the same repository."""

    @classmethod
    def setUpClass(cls):
        cls.repo = os.path.join(TMP, "many")
        _repo(cls.repo, "many", "apps/cart", {
            "key": "acme-cart", "branch_name": BRANCH, "work_branch": r"^(?:abc-\d+|ai-context$)",
            "pr_base": "^release-", "pr_title": r"^\[ABC-\d+\] ", "generated": [r"/gen/"]})

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(os.path.join(LISTED, "acme-cart"))

    def denied(self, command, branch):
        subprocess.run(["git", "-C", self.repo, "symbolic-ref", "HEAD", "refs/heads/" + branch], check=True)
        return hg.check_bash(command, self.repo)

    def test_pr_form_follows_the_branch(self):
        create = "gh pr create --base main --title 'fix: x'"
        for branch in ("xyz-3", "fix-something", "release-ab12"):
            self.assertIsNone(self.denied(create, branch), branch)
        for branch in ("abc-3", "ABC-3", "ai-context"):
            self.assertIn("대상 브랜치", self.denied(create, branch) or "", branch)
        self.assertIn("대상 브랜치", self.denied(create + " --head abc-3", "xyz-3") or "")
        self.assertIsNone(self.denied(create + " --head me:xyz-3", "abc-3"))
        self.assertIn("PR 제목", self.denied("gh pr edit 12 --title 'fix: x'", "main") or "")

    def test_a_pr_whose_branch_cannot_be_told_is_checked(self):
        create = "gh pr create --base main --title 'fix: x'"
        for command, branch in ((create + " && gh api -H Accept:json /x", "abc-3"),
                                ("gh pr edit 12 --title 'fix: x'", "xyz-3"), ("gh pr edit --title 'fix: x' 12", "xyz-3"),
                                ("gh pr edit abc-3 --title 'fix: x'", "xyz-3"),
                                ("git switch abc-3 && " + create, "xyz-3"), (create, "develop"),
                                (create + " --head xyz-3; " + create + " --head abc-3", "xyz-3")):
            self.assertIsNotNone(self.denied(command, branch), command)
        self.assertIsNone(self.denied("gh pr edit --title 'fix: x'", "xyz-3"))

    def test_words_that_look_like_a_number_or_a_switch_do_not_count(self):
        create = "gh pr create --base main "
        for command in (create + "-t 'add 3 things'", create + "-t x -b 'fix 3 things'", create + "-t x --milestone 3",
                        "git add src/checkout/a.ts && " + create + "-t x", "git checkout -- a.ts && " + create + "-t x"):
            self.assertIsNone(self.denied(command, "xyz-3"), command)
        for command in ("git checkout abc-3 -- && " + create + "-t x",
                        "gh pr edit --add-label x \"https://github.example.com/acme/front/pull/12\" --title 'fix: x'"):
            self.assertIsNotNone(self.denied(command, "xyz-3"), command)
        body = create + "-t x -b \"first; line\nsecond & line\" --head "
        self.assertIsNotNone(self.denied(body + "abc-3", "xyz-3"))
        self.assertIsNone(self.denied(body + "xyz-3", "abc-3"))

    def test_a_branch_without_a_ticket_is_still_refused(self):
        why = self.denied("git switch -c fix-something", "main")
        self.assertIn("사용자에게 묻는다", why)
        self.assertIsNone(self.denied("git switch -c xyz-3", "main"))
        self.assertIsNone(self.denied("FW_ALLOW_BRANCH=1 git switch -c fix-something", "main"))

    def test_generated_files_are_the_apps_own(self):
        self.assertIsNotNone(hg.check_path(os.path.join(self.repo, "apps/cart/gen/a.ts")))
        self.assertIsNone(hg.check_path(os.path.join(self.repo, "apps/desk/gen/a.ts")))


class PathTest(unittest.TestCase):
    def test_generated_types_are_denied_services_are_not(self):
        base = SHOP_WORKTREE + "/apps/shop/src/api-generated/core/"
        self.assertIn("생성된 파일", hg.check_path(base + "types/claim.ts"))
        self.assertIsNone(hg.check_path(base + "services/claim/index.ts"))

    def test_a_project_names_its_own_generated_files(self):
        desk = DESK + "/apps/desk/"
        self.assertIn("생성된 파일", hg.check_path(desk + "src/routes.gen.ts"))
        self.assertIsNone(hg.check_path(desk + "src/api-generated/core/types/a.ts"))  # not in its list
        self.assertIsNone(hg.check_path(SHOP + "/apps/shop/src/routes.gen.ts"))

    def test_deployed_copies_are_denied(self):
        for path in (SHOP_WORKTREE + "/apps/shop/docs/ai-context/fact/a.md",
                     SHOP_WORKTREE + "/apps/shop/.claude/rules/fw-a.md",
                     "/Users/x/.claude/wiki/judgment/a.md"):
            self.assertIn("배포본", hg.check_path(path), path)

    def test_a_copy_says_how_each_file_is_changed(self):
        old = hg.copied.app_of
        hg.copied.app_of = lambda _root: SHOP
        self.addCleanup(setattr, hg.copied, "app_of", old)
        base = SHOP + "/apps/shop/"
        for name, way in (("docs/ai-context/fact/a.md", "/context-digest"), (".claude/rules/fw-a.md", "/context-digest"),
                          (".claude/rules/fw-common.md", "관리자"), (".claude/docs/fw/wiki/a.md", "관리자")):
            self.assertIn(way, hg.check_path(base + name), name)

    def test_reviewer_and_skill_are_denied_only_beside_a_copy(self):
        with tempfile.TemporaryDirectory() as app:
            files = [os.path.join(app, ".claude", *p) for p in (("agents", "code-reviewer.md"),
                                                                ("skills", "context-review", "SKILL.md"))]
            for path in files:
                self.assertIsNone(hg.check_path(path), path)
            os.makedirs(os.path.join(app, ".claude", "docs", "fw"))
            open(os.path.join(app, ".claude", "docs", "fw", "COPY.json"), "w").close()
            for path in files:
                self.assertIn("배포본", hg.check_path(path), path)

    def test_other_files_pass(self):
        for path in (SHOP_WORKTREE + "/apps/shop/src/utils/a.ts",
                     SHOP_WORKTREE + "/apps/shop/.claude/rules/team.md",
                     "/Users/x/repositories/front-wiki/wiki/judgment/a.md",
                     "/Users/x/repositories/front-wiki/_local/bodies/c-1.md"):
            self.assertIsNone(hg.check_path(path), path)


class DecideAndCliTest(unittest.TestCase):
    def test_decide_routes_by_tool(self):
        deny = hg.decide({"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": "/tmp",
                          "tool_input": {"file_path": "/r/src/api-generated/core/types/a.ts"}})
        self.assertEqual(deny["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIsNone(hg.decide({"hook_event_name": "PreToolUse", "tool_name": "Read",
                                     "tool_input": {"file_path": "/r/src/api-generated/core/types/a.ts"}}))
        self.assertIsNone(hg.decide({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                     "tool_input": {"command": "ls"}}))

    def _run(self, payload, env=None):
        done = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "hook_guard.py")], input=payload,
                              stdout=subprocess.PIPE, universal_newlines=True, env=dict(os.environ, **(env or {})))
        return done.returncode, done.stdout

    def test_cli_denies_and_stays_silent_when_off_or_broken(self):
        payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": "/tmp",
                              "tool_input": {"command": "git commit --no-verify -m x"}})
        code, out = self._run(payload)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(self._run(payload, {"FRONT_WIKI_GUARD_HOOK": "off"}), (0, ""))
        self.assertEqual(self._run("{broken"), (0, ""))


if __name__ == "__main__":
    unittest.main()


class SessionAndSlackTest(unittest.TestCase):
    PERSONA = "먼저 `%s/persona/persona.md`를 읽는다.\n" % hg.ROOT
    FW = hg.ROOT

    def _start(self, cwd=FW, **tool_input):
        return hg.decide({"hook_event_name": "PreToolUse", "cwd": cwd,
                          "tool_name": "mcp__ccd_session__start_session", "tool_input": tool_input})

    def _reason(self, out):
        return out["hookSpecificOutput"]["permissionDecisionReason"]

    def test_project_work_must_start_in_its_repository_with_its_own_worktree(self):
        brief = self.PERSONA + "`/acme-shop-feature`의 `start`부터 스킬 흐름대로 진행한다."
        elsewhere = self._reason(self._start(prompt=brief))
        self.assertIn("레포에서 시작", elsewhere)
        self.assertIn(os.path.join(SHOP, "apps", "shop"), elsewhere)  # names the folder to start in
        self.assertIn("레포에서 시작", self._reason(self._start(
            prompt=brief.replace("acme-shop-", "acme-desk-"), use_worktree=True, **{"cwd": SHOP})))
        self.assertIn("새 워크트리", self._reason(self._start(prompt=brief, **{"cwd": SHOP})))
        self.assertIsNone(self._start(prompt=brief, use_worktree=True, **{"cwd": SHOP}))
        self.assertIsNone(self._start(prompt=brief, use_worktree=True, **{"cwd": os.path.join(SHOP, "apps", "shop")}))
        # a longer skill name is another skill
        self.assertIsNone(self._start(prompt=self.PERSONA + "`/acme-shop-feature-old`를 쓴다."))

    def test_brief_must_point_at_persona_in_its_first_three_lines(self):
        self.assertIn("persona", self._reason(self._start(prompt="[리서치 세션]\n질문: …")))
        self.assertIn("persona", self._reason(self._start(prompt="조사한다", **{"cwd": NOTES})))
        self.assertIsNone(self._start(prompt="[리서치 세션]\n" + self.PERSONA + "질문: …"))
        late = "하나\n둘\n셋\n" + self.PERSONA
        self.assertIn("persona", self._reason(self._start(prompt=late)))

    def test_calls_without_a_new_brief_and_other_folders_pass(self):
        self.assertIsNone(self._start(title="제목", initiation="offer"))
        self.assertIsNone(self._start(proposal_id="task_1"))
        self.assertIsNone(self._start(prompt="이어서 한다", context="fork"))
        self.assertIsNone(self._start(prompt="게임 설계", **{"cwd": PLAIN}))
        self.assertIsNone(self._start(prompt="게임 설계", **{"cwd": "/no-such-folder-for-this-test/x"}))
        self.assertIsNone(self._start(prompt="클라우드", target="cloud"))

    def test_slack_post_to_a_listed_channel_is_refused_and_a_draft_is_not(self):
        self.assertIn("C1", hg.check_slack({"channel_id": "C1", "message": "m"}, "/tmp"))  # a project this checkout deploys to
        self.assertIsNone(hg.check_slack({"channel_id": "C2", "message": "m"}, SHOP))
        event = {"hook_event_name": "PreToolUse", "cwd": DESK, "tool_input": {"channel_id": "C1", "message": "m"}}
        for tool in ("mcp__abc__slack_send_message", "mcp__abc__slack_schedule_message"):
            self.assertIsNotNone(hg.decide(dict(event, tool_name=tool)))
        self.assertIsNone(hg.decide(dict(event, tool_name="mcp__abc__slack_send_message_draft")))
        old = hg.PROJECTS_DIR
        try:  # a reader's machine deploys nowhere: only the project of the session's folder counts
            hg.PROJECTS_DIR = os.path.join(TMP, "no-such-dir")
            self.assertIsNone(hg.check_slack({"channel_id": "C1"}, DESK))
            self.assertIn("C1", hg.check_slack({"channel_id": "C1"}, os.path.join(SHOP, "apps", "shop", "src")))
        finally:
            hg.PROJECTS_DIR = old
