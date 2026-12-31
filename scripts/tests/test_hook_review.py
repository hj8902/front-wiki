import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS)

import hook_review as hr  # noqa: E402
from fwlib import release  # noqa: E402

URL = "https://github.example.com/acme/acme_front.git"
OK = "결론: 수정 뒤 푸시 가능(내가 고침). 사람이 정할 것 0건.\n상태: …"
HOLD = "결론: 푸시 보류(사람 확인 필요 1건, 보류 #1).\n상태: …"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.store = os.path.join(self.tmp, "reviews.jsonl")
        self.guard(URL)
        self.repo = self.make_repo("repo", URL)

    def guard(self, url):
        """A wiki checkout that deploys to a project of `url` which asks for a review before a push."""
        deployed = os.path.join(self.tmp, "deployed")
        listed = os.path.join(self.tmp, "listed-projects")
        os.makedirs(os.path.join(deployed, ".claude"))
        os.makedirs(os.path.join(listed, "acme-shop"))
        with open(os.path.join(deployed, ".claude", "fw-project.json"), "w", encoding="utf-8") as f:
            json.dump({"key": "acme-shop", "remote": url, "review_before_push": True}, f)
        with open(os.path.join(listed, "acme-shop", "index.md"), "w", encoding="utf-8") as f:
            f.write("---\ndeploy_root: %s\n---\n" % deployed)
        old = hr.PROJECTS_DIR
        self.addCleanup(setattr, hr, "PROJECTS_DIR", old)
        hr.PROJECTS_DIR = listed

    def make_repo(self, name, url):
        path = os.path.join(self.tmp, name)
        os.mkdir(path)
        self.git("init", "-q", "-b", "abc-1", at=path)
        self.git("remote", "add", "origin", url, at=path)
        self.write("base.ts", "const base = 1;\n", at=path)
        self.commit(at=path)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD", at=path)
        return path

    def git(self, *args, at=None):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
                              + list(args), cwd=at or self.repo, check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True).stdout

    def write(self, name, text, at=None):
        path = os.path.join(at or self.repo, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def commit(self, at=None):
        self.git("add", "-A", at=at)
        self.git("commit", "-q", "-m", "x", at=at)

    def review(self, report=OK, brief=None, cwd="/", agent="code-reviewer"):
        main = os.path.join(self.tmp, "main.jsonl")
        sub = os.path.join(self.tmp, "main", "subagents")
        os.makedirs(sub, exist_ok=True)
        with open(os.path.join(sub, "agent-a1.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {
                "role": "user", "content": brief or "- 워크트리: %s (브랜치 abc-1)" % self.repo}}) + "\n")
        return hr.decide({"hook_event_name": "PreToolUse", "tool_name": "SubagentHandback", "agent_id": "a1",
                          "agent_type": agent, "transcript_path": main, "cwd": cwd,
                          "tool_input": {"message": report}}, self.store)

    def push(self, command="git push", cwd=None):
        out = hr.decide({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": cwd or self.repo,
                         "tool_input": {"command": command}}, self.store)
        if out is None:
            return None
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")
        return out["hookSpecificOutput"]["permissionDecisionReason"]


class PushTest(Base):
    def test_unreviewed_push_is_refused(self):
        self.write("a.ts", "1\n")
        self.commit()
        self.assertIn("a.ts", self.push())

    def test_reviewed_then_committed_passes(self):
        self.write("a.ts", "const a = 1;\n")
        self.write("한글 이름.ts", "1\n")
        self.assertIsNone(self.review())
        self.commit()
        self.assertIsNone(self.push())
        self.assertIsNone(self.push("git push -u origin abc-1"))
        self.assertIsNone(self.push("git push origin HEAD:refs/heads/abc-1"))

    def test_change_after_review_is_refused(self):
        self.write("a.ts", "1\n")
        self.review()
        self.write("a.ts", "2\n")
        self.write("b.ts", "2\n")
        self.commit()
        why = self.push()
        self.assertIn("a.ts", why)
        self.assertIn("b.ts", why)

    def test_formatter_whitespace_passes(self):
        self.write("a.ts", "const a = {b: 1};\n")
        self.review()
        self.write("a.ts", "const a = {\n  b: 1\n};\n")
        self.commit()
        self.assertIsNone(self.push())

    def test_deleted_file(self):
        os.remove(os.path.join(self.repo, "base.ts"))
        self.commit()
        self.assertIn("base.ts", self.push())
        self.review()
        self.assertIsNone(self.push())

    def test_hold_is_refused_until_a_later_review_lets_it_through(self):
        self.write("a.ts", "1\n")
        self.review(HOLD)
        self.commit()
        self.assertIn("푸시 보류", self.push())
        self.review(OK)
        self.assertIsNone(self.push())
        self.review(HOLD)
        self.assertIn("푸시 보류", self.push())

    def test_second_review_of_the_rest(self):
        self.write("a.ts", "1\n")
        self.commit()
        self.review()
        self.git("update-ref", "refs/remotes/origin/abc-1", "HEAD")
        self.write("b.ts", "1\n")
        self.review()
        self.git("add", "-A")
        self.git("commit", "-q", "--amend", "-m", "y")  # both files are unpushed again
        self.assertIsNone(self.push("git push --force-with-lease"))

    def test_merging_what_is_on_the_remote_needs_no_review(self):
        self.write("a.ts", "1\n")
        self.review()
        self.commit()
        self.git("checkout", "-q", "-b", "other", "origin/main")
        self.write("from-main.ts", "1\n")
        self.commit()
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "abc-1")
        self.git("merge", "-q", "--no-edit", "other")
        self.assertIsNone(self.push())

    def test_conflict_resolution_needs_review(self):
        self.write("base.ts", "mine\n")
        self.review()
        self.commit()
        self.git("checkout", "-q", "-b", "other", "origin/main")
        self.write("base.ts", "theirs\n")
        self.commit()
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.git("checkout", "-q", "abc-1")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("merge", "other")
        self.write("base.ts", "both\n")
        self.commit()
        self.assertIn("base.ts", self.push())

    def test_nothing_new_passes(self):
        self.assertIsNone(self.push("git push origin origin/main:refs/heads/release-ab12"))

    def test_commit_and_push_in_one_command(self):
        self.write("a.ts", "1\n")
        command = "git add -A && git commit -m 'x' && git push"
        self.assertIn("a.ts", self.push(command))
        self.review()
        self.assertIsNone(self.push(command))

    def test_merge_and_push_in_one_command_is_refused(self):
        self.assertIn("나눠", self.push("git merge origin/main && git push"))
        self.assertIn("나눠", self.push("git pull --rebase; git push"))

    def test_directory_forms(self):
        self.write("a.ts", "1\n")
        self.commit()
        for command in ("cd %s && git push" % self.repo, "git -C %s push" % self.repo,
                        "WT=%s; cd \"$WT\" && git push" % self.repo, "WT=%s\ngit -C $WT push" % self.repo):
            self.assertIn("a.ts", self.push(command, cwd=self.tmp) or "", command)
        self.assertIn("경로", self.push("cd $(pwd)/x && git push", cwd=self.tmp))

    def test_worktree_shares_records(self):
        self.write("a.ts", "1\n")
        self.review()
        self.commit()
        other = os.path.join(self.tmp, "wt")
        self.git("worktree", "add", "-q", "--detach", other)
        self.assertIsNone(self.push("git push origin HEAD:abc-1", cwd=other))

    def test_let_through(self):
        self.write("a.ts", "1\n")
        self.commit()
        for command in ("FW_ALLOW_PUSH=1 git push", "git push --dry-run", "git push origin --delete abc-9",
                        "git push origin :abc-9", "git push --tags", "git commit -m 'git push'", "git status"):
            self.assertIsNone(self.push(command), command)

    def test_all_is_not_a_way_around(self):
        self.write("a.ts", "1\n")
        self.commit()
        self.assertIn("a.ts", self.push("git push --all"))

    def test_other_repo_passes(self):
        other = self.make_repo("wiki", "https://github.com/acme/front-wiki.git")
        self.write("a.ts", "1\n", at=other)
        self.commit(at=other)
        self.assertIsNone(self.push(cwd=other))

    def test_deployed_copies_need_no_review(self):
        self.write("apps/shop/docs/ai-context/fact/x.md", "1\n")
        self.write("apps/shop/.claude/rules/fw-x.md", "1\n")
        self.write("apps/shop/.claude/docs/fw/wiki/x.md", "1\n")
        self.write("apps/shop/.claude/docs/fw/COPY.json", "{}\n")
        self.commit()
        self.assertIsNone(self.push())

    def test_copied_scripts_need_review(self):
        self.write("apps/shop/.claude/docs/fw/scripts/x.py", "1\n")
        self.commit()
        self.assertIsNotNone(self.push())


class CommentTest(Base):
    CODE = "import a from 'a';\n/**\n * 설명\n */\nexport const url = `https://a.com`;\n// 메모\nconst b = 1; // 꼬리\n"

    def reviewed(self, name="a.ts", text=None):
        self.write(name, text or self.CODE)
        self.review()
        self.commit()

    def change(self, old, new, name="a.ts", text=None):
        self.write(name, (text or self.CODE).replace(old, new))
        self.git("commit", "-q", "-am", "y")
        return self.push()

    def test_comments_alone_need_no_review(self):
        self.reviewed()
        self.assertIsNone(self.change(" * 설명", " * 다른 설명\n * 한 줄 더"))
        self.assertIsNone(self.change("// 메모\n", ""))
        self.assertIsNone(self.change("// 메모", "/* 메모 */\n  // 둘째"))

    def test_code_and_doubtful_changes_need_review(self):
        for old, new in (("const b = 1", "const b = 2"), ("https://a.com", "https://b.com"), ("// 꼬리", "// 다른 꼬리"),
                         ("// 메모", "// @ts-ignore"), ("// 메모", "/* eslint-disable */"), ("// 메모", "/* 메모 */ b()"),
                         (" * 설명", " * 설명 */ evil(); /*")):
            with self.subTest(new):
                self.setUp()
                self.reviewed()
                self.assertIn("거치지 않은", self.change(old, new))

    def test_inside_a_template_literal_is_code(self):
        text = "const t = `\n// 글자\n`;\n"
        self.reviewed(text=text)
        self.assertIn("거치지 않은", self.change("// 글자", "// 다른 글자", text=text))

    def test_other_files_and_new_files_need_review(self):
        self.reviewed("a.md", "# 제목\n// 메모\n")
        self.assertIn("거치지 않은", self.change("// 메모", "// 다른 메모", "a.md", "# 제목\n// 메모\n"))
        self.write("new.ts", "// 주석뿐\n")
        self.commit()
        self.assertIn("거치지 않은", self.push())

    def test_comment_in_a_file_the_review_never_saw(self):
        self.write("old.ts", self.CODE)
        self.commit()
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.write("old.ts", self.CODE.replace("// 메모", "// 다른 메모"))
        self.commit()
        self.assertIn("거치지 않은", self.push())  # nothing of this push was reviewed
        self.git("reset", "-q", "--hard", "HEAD~1")
        self.write("a.ts", "1\n")
        self.review()
        self.commit()
        self.assertIsNone(self.change("// 메모", "// 다른 메모", "old.ts"))
        self.assertIn("(바뀐 파일 없음)", hr.recall("워크트리: " + self.repo, "/", self.store))
        self.assertIn("old.ts", self.change("const b = 1", "const b = 2", "old.ts"))

    def test_records_before_this_change_still_count(self):
        self.reviewed()
        with open(self.store, encoding="utf-8") as f:
            row = json.loads(f.read())
        del row["code"]
        with open(self.store, "w", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        self.assertIsNone(self.push())
        self.assertIn("거치지 않은", self.change("// 메모", "// 다른 메모"))


class RecordTest(Base):
    def test_only_the_reviewer_with_a_conclusion(self):
        self.write("a.ts", "1\n")
        self.review(agent="general-purpose")
        self.review("2단계를 기다립니다.")
        self.review("결론: 시운전은 2단계에서 멈췄다. 리뷰는 돌지 않았다.")
        self.assertFalse(os.path.exists(self.store))

    def test_verdict(self):
        for text, want in ((OK, "ok"), (HOLD, "hold"), ("결론: 수정 뒤 푸시할 수 있다. 낡은 주석은 고쳤다.", "ok"),
                           ("**결론:** 고쳤으니 푸시해도 된다.", "ok"), ("결론: 푸시 가능. 사람이 정할 것 0건.", "ok"),
                           ("결론: 푸시할 수 없다.", None), ("검토할 변경 없음", None)):
            self.assertEqual(hr.verdict(text), want, text)

    def test_place(self):
        paths = hr.places("레포: 워크트리 `~/r/wt` (앱 `apps/shop`)\n- 레포 규칙: /etc/x", "/cwd")
        self.assertEqual(paths[0], os.path.expanduser("~/r/wt"))
        self.assertEqual(paths[-1], "/cwd")
        self.assertEqual(hr.places("같은 사본: /other/wt\n저장소: /mine/wt", "/cwd"), ["/mine/wt", "/cwd"])
        self.assertEqual(hr.places("- 워크트리: /mine/wt, **같은 사본**: /other/wt", "/cwd"), ["/mine/wt", "/cwd"])

    def test_falls_back_to_cwd(self):
        self.write("a.ts", "1\n")
        self.review(brief="지금 폴더의 변경을 리뷰해 주세요.", cwd=self.repo)
        self.commit()
        self.assertIsNone(self.push())

    def test_subagent_stop_is_read_too(self):
        self.write("a.ts", "1\n")
        hr.decide({"hook_event_name": "SubagentStop", "agent_type": "code-reviewer", "agent_id": "a1",
                   "cwd": self.repo, "last_assistant_message": OK}, self.store)
        self.commit()
        self.assertIsNone(self.push())


class RecallTest(Base):
    def call(self, brief=None, cwd="/", agent="code-reviewer", tool="Agent"):
        out = hr.decide({"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": cwd,
                         "tool_input": {"subagent_type": agent, "prompt": brief or "워크트리: %s" % self.repo}},
                        self.store)
        return None if out is None else out["hookSpecificOutput"]["permissionDecisionReason"]

    def seen(self, report=OK, count=3):
        for at in range(count):
            self.write("s%d.ts" % at, "1\n")
        self.review(report)

    def test_first_review_and_mostly_new_work_run_in_full(self):
        self.write("a.ts", "1\n")
        self.assertIsNone(self.call())
        self.review()
        for at in range(2):
            self.write("n%d.ts" % at, "1\n")
        self.assertIsNone(self.call())  # one file seen, two new

    def test_full_review_after_a_review_is_refused(self):
        self.seen()
        self.write("s0.ts", "2\n")
        why = self.call()
        self.assertIn("전체를 다시 돌리지 않는다", why)
        self.assertIn("\ns0.ts\n", why)
        self.assertNotIn("s1.ts", why)
        self.assertNotIn("보류 항목", why)
        self.assertIn("전체를 다시", self.call("재리뷰\n워크트리: %s" % self.repo))  # the changed file is not named
        self.assertIsNone(self.call("재리뷰\n워크트리: %s\n범위: s0.ts" % self.repo))
        self.assertIsNone(self.call("워크트리: %s\n전체 리뷰: 사용자 지시" % self.repo))
        self.assertIsNone(self.call(cwd=self.repo, agent="general-purpose"))
        self.assertIn("전체를 다시", self.call(tool="Task"))

    def test_hold_needs_the_holds_in_the_brief(self):
        self.seen(HOLD)
        why = self.call()
        self.assertIn("보류 항목을 사용자에게", why)
        self.assertIn("(바뀐 파일 없음)", why)
        self.assertIn("전체를 다시", self.call("재리뷰\n워크트리: %s" % self.repo))
        self.assertIsNone(self.call("재리뷰\n워크트리: %s\n앞 리뷰의 보류 #1: 사용자가 유지로 정함" % self.repo))

    def test_other_repo_and_pushed_work_pass(self):
        other = self.make_repo("other", "https://github.com/someone/else.git")
        self.assertIsNone(self.call("워크트리: %s" % other))
        self.seen()
        self.commit()
        self.git("update-ref", "refs/remotes/origin/abc-1", "HEAD")
        self.write("next.ts", "1\n")
        self.assertIsNone(self.call())  # what was reviewed is on the remote: this is new work

    def test_report_without_a_conclusion_goes_back(self):
        self.write("a.ts", "1\n")
        long = "발견 3건을 보고합니다. " * 30
        out = self.review(long)
        self.assertIsNone(self.review("2단계를 기다립니다."))
        self.assertIn("결론 줄이 없어", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self.review("검토할 변경 없음"))
        self.assertIsNone(self.review(long, agent="general-purpose"))
        self.assertIsNone(self.review(long, brief="워크트리: %s" % self.make_repo("o", "https://github.com/a/b.git")))
        stop = {"hook_event_name": "SubagentStop", "agent_type": "code-reviewer", "agent_id": "a1",
                "cwd": self.repo, "last_assistant_message": long}
        self.assertEqual(hr.decide(stop, self.store)["decision"], "block")
        self.assertIsNone(hr.decide(dict(stop, stop_hook_active=True), self.store))
        self.assertFalse(os.path.exists(self.store))

    def reason(self, report):
        out = self.review(report)
        return out["hookSpecificOutput"]["permissionDecisionReason"] if out else None

    def test_measure_section_must_say_measured_or_not(self):
        self.write("a.ts", "1\n")
        self.assertIn("쟀는지가 없다", self.reason(OK + "\n## 실측 필요\n- 목록 500건일 때 스크롤 지연\n## 검증: lint 통과"))
        self.assertFalse(os.path.exists(self.store))
        self.assertIn("못 쟀다", self.reason(OK + "\n## 실측 필요\n- 스크롤 지연 — 못 쟀다: 로그인 필요\n"))
        self.assertFalse(os.path.exists(self.store))
        self.assertIsNone(self.reason(HOLD + "\n## 실측 필요\n- 스크롤 지연 — 못 쟀다: 로그인 필요\n"))
        self.assertIsNone(self.reason(OK + "\n## 실측 필요\n- 스크롤 지연 — 쟀다: 500건 12ms\n## 검증: 통과"))
        self.assertIsNone(self.reason(OK + "\n## 실측 필요\n없음\n## 돌지 않은 것\n- 없음"))
        self.assertIsNone(self.reason(OK + "\n## 실측 필요: 없음\n"))
        self.assertIsNone(self.reason(OK + "\n## 수정한 것\n| # | 위치 |\n|---|---|\n| 1 | a.ts:1 |"))

    def test_unseen_screen_must_say_whether_login_was_asked(self):
        self.write("a.ts", "1\n")
        self.assertIn("로그인 요청함", self.reason(OK + "\n## 화면 미확인\n- 결과 화면\n"))
        self.assertIn("표시 없음", self.reason(OK + "\n## 화면 미확인\n- 결과 화면 — 표시 없음\n"))
        self.assertFalse(os.path.exists(self.store))
        self.assertIsNone(self.reason(HOLD + "\n## 화면 미확인\n- 결과 화면 — 표시 없음\n"))
        self.assertIsNone(self.reason(OK + "\n## 화면 미확인\n- 결과 화면 — 로그인 요청함\n- 목록 — 요청 못 함: 사용자 없이 진행 중"))
        self.assertIsNone(self.reason(OK + "\n## 화면 미확인\n- 없음\n"))

    def test_none_may_say_why(self):
        self.write("a.ts", "1\n")
        for text in ("- 없음. 스토리북 캡처로 확인했고, \"화면을 보지 못했다\"는 표시는 어디에도 없다.", "- 없음 — 문서만 바뀌었다",
                     "없음(문서만 바뀜)", "해당 없음: 화면이 없다"):
            for title in ("화면 미확인", "실측 필요"):
                self.assertIsNone(self.reason(OK + "\n## %s\n%s\n" % (title, text)), text)
        for text in ("- 없음. 다만 결과 화면은 표시 없음", "- 없음 화면", "- 없음. 다만 결제 화면은 로그인이 없어 보지 못했다",
                     "- 0건(빈 목록) 화면", "없음 - 결제는 미확인", "- 없음. 단 저장 응답 시간은 재지 못했다"):
            self.assertIsNotNone(self.reason(OK + "\n## 화면 미확인\n%s\n" % text), text)
        self.assertIsNotNone(self.reason(OK + "\n## 실측 필요\n- 없음. 스크롤 지연은 못 쟀다: 로그인 필요\n"))


class OneAppOfMany(Base):
    """A repository with several apps: only the work of the app that asks for reviews is judged."""

    def setUp(self):
        super().setUp()
        hr.PROJECTS_DIR = os.path.join(self.tmp, "none")
        self.write("apps/shop/.claude/fw-project.json", json.dumps({
            "key": "acme-shop", "review_before_push": True, "work_branch": r"^(?:abc-\d+|ai-context$)",
            "branch_name": r"^(?:[a-z]{2,6}-\d+|ai-context|release-[a-z0-9]+)$"}))
        self.commit()
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def on(self, branch, *files):
        self.git("checkout", "-q", "-B", branch, "refs/remotes/origin/main")
        for name in files:
            self.write(name, "const changed = '%s';\n" % branch)
        self.commit()

    def test_another_apps_work_passes(self):
        for branch in ("xyz-3", "fix-something"):
            self.on(branch, "apps/desk/a.ts", "packages/ui/b.ts")
            self.assertIsNone(self.push("git push -u origin %s" % branch), branch)
            self.assertIsNone(hr.recall("워크트리: %s" % self.repo, self.repo, self.store))

    def test_its_ticket_is_reviewed_wherever_the_files_are(self):
        for branch in ("abc-9", "ABC-10", "ai-context"):
            self.on(branch, "packages/ui/b.ts")
            self.assertIn("packages/ui/b.ts", self.push())
        self.git("checkout", "-q", "-B", "side")
        self.assertIn("packages/ui/b.ts", self.push("git push origin side:abc-9"))

    def test_its_files_on_another_ticket_are_reviewed(self):
        self.on("xyz-3", "apps/shop/a.ts")
        self.assertIn("code-reviewer", self.push())

    def test_its_files_on_a_branch_without_a_ticket_go_to_the_user(self):
        self.on("fix-something", "apps/shop/a.ts")
        for command in ("git push", "git push origin fix-something", "git push origin @:refs/heads/fix-something",
                        "git push origin HEAD:$NAME"):
            why = self.push(command)
            self.assertIn("사용자에게 묻는다", why, command)
            self.assertIn("apps/shop/a.ts", why)
        self.assertIn("code-reviewer", self.push("FW_ALLOW_BRANCH=1 git push"))
        self.assertIn("code-reviewer", self.push("git push origin HEAD:abc-9"))

    def test_a_project_that_names_no_work_branch_reviews_every_branch(self):
        self.write("apps/shop/.claude/fw-project.json", '{"key": "acme-shop", "review_before_push": true}')
        self.commit()
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.on("fix-something", "apps/desk/a.ts")
        self.assertIn("apps/desk/a.ts", self.push())


class ReleasedCopy(Base):
    """The wiki's copy in a project, released from the checkout this hook runs in."""

    def setUp(self):
        super().setUp()
        hr.PROJECTS_DIR = os.path.join(self.tmp, "none")
        self.write("apps/shop/.claude/fw-project.json", '{"key": "acme-shop", "review_before_push": true}')
        self.commit()
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.wiki = self.make_repo("wiki", "https://github.example.com/acme/wiki.git")
        for rel in release.sources():
            source = os.path.join(os.path.dirname(SCRIPTS), rel)
            if os.path.isfile(source):
                with open(source, encoding="utf-8") as f:
                    self.write(rel, f.read(), at=self.wiki)
        self.write("wiki/index.md", "# 목차\n", at=self.wiki)
        self.write("persona/persona.md", "# 절차\n", at=self.wiki)
        self.publish_wiki()
        old = hr.ROOT
        self.addCleanup(setattr, hr, "ROOT", old)
        hr.ROOT = self.wiki
        self.app = os.path.join(self.repo, "apps", "shop")
        self.git("checkout", "-q", "-B", "abc-5", "refs/remotes/origin/main")
        release.release(Path(self.wiki), Path(self.app), {"commit": "x"}, True)
        self.git("checkout", "-q", "--", ".")
        os.remove(os.path.join(self.app, ".claude", "settings.json"))
        self.commit()

    def publish_wiki(self):
        self.commit(at=self.wiki)
        self.git("update-ref", "refs/remotes/origin/main", "HEAD", at=self.wiki)

    def test_the_copy_alone_passes(self):
        self.assertIsNone(self.push())
        self.assertIsNone(self.push("git push -u origin abc-5"))

    def test_a_file_gone_from_the_original_passes(self):
        self.write("apps/shop/.claude/docs/fw/scripts/old.py", "1\n")
        self.commit()
        self.assertIn("code-reviewer", self.push())
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        os.remove(os.path.join(self.app, ".claude/docs/fw/scripts/old.py"))
        self.commit()
        self.assertIsNone(self.push())

    def test_one_other_file_and_the_push_is_reviewed(self):
        self.write("apps/shop/a.ts", "1\n")
        self.commit()
        self.assertIn("code-reviewer", self.push())

    def test_settings_are_the_projects_too(self):
        self.write("apps/shop/.claude/settings.json", release.merged_settings('{"env": {"A": "1"}}'))
        self.commit()
        self.assertIn("code-reviewer", self.push())

    def test_an_edited_copy_is_reviewed_even_for_a_blank(self):
        path = "apps/shop/.claude/docs/fw/scripts/ask.py"
        with open(os.path.join(self.repo, path), encoding="utf-8") as f:
            text = f.read()
        self.write(path, text + "\n")
        self.assertIn("ask.py", self.push("git commit -am x && git push"))
        self.commit()
        self.assertIn("ask.py", self.push())

    def test_an_original_that_is_not_pushed_lets_nothing_through(self):
        with open(os.path.join(self.wiki, "scripts", "ask.py"), "a", encoding="utf-8") as f:
            f.write("# x\n")
        self.assertIn("code-reviewer", self.push())
        self.commit(at=self.wiki)
        self.assertIn("code-reviewer", self.push())

    def test_a_settings_file_that_does_not_parse_lets_nothing_through(self):
        self.write("apps/shop/.claude/settings.json", '{"env": {},}')
        self.commit()
        self.assertIn("code-reviewer", self.push())
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.write("apps/shop/a.ts", "1\n")
        self.commit()
        self.assertIn("a.ts", self.push())
        self.git("reset", "-q", "--hard", "HEAD~1")
        os.remove(os.path.join(self.app, ".claude/docs/fw/README.md"))
        self.commit()
        self.assertIn("README.md", self.push())

    def test_a_review_that_held_the_copy_still_holds_it(self):
        self.review("결론: 푸시 보류(사람 확인 필요 1건). 사람이 정할 것 1건.\n상태: …")
        self.assertIn("푸시 보류", self.push())

    def test_a_commit_in_the_same_command_cannot_be_compared(self):
        self.write("apps/shop/.claude/docs/fw/scripts/extra.py", "1\n")
        self.commit()
        os.remove(os.path.join(self.app, ".claude/docs/fw/scripts/extra.py"))
        self.assertIn("code-reviewer", self.push("git commit -m y && git push"))

    def test_an_original_that_does_not_load_lets_nothing_through(self):
        self.write("apps/shop/a.ts", "1\n")
        self.commit()
        with mock.patch.dict(sys.modules, {"fwlib.release": None}), mock.patch.object(sys.modules["fwlib"], "release"):
            del sys.modules["fwlib"].release
            self.assertIn("code-reviewer", self.push())

    def test_a_nested_repository_is_not_a_deletion(self):
        self.git("update-index", "--add", "--cacheinfo",
                 "160000,%s,apps/shop/.claude/docs/fw/scripts/sub" % self.git("rev-parse", "HEAD").strip())
        self.git("commit", "-q", "-m", "x")
        self.assertIn("code-reviewer", self.push())


class OwnRepository(Base):
    """The wiki repository itself: a push here reaches the projects without another review."""

    def setUp(self):
        super().setUp()
        self.wiki = self.make_repo("wiki", "https://github.example.com/acme/wiki.git")
        old = hr.ROOT
        self.addCleanup(setattr, hr, "ROOT", old)
        hr.ROOT = self.wiki

    def changed(self, name, text="1\n"):
        self.write(name, text, at=self.wiki)
        self.commit(at=self.wiki)

    def test_unreviewed_is_refused_then_reviewed_passes(self):
        for name in ("scripts/a.py", "persona/persona.md", "skills/x/SKILL.md", "README.md"):
            self.changed(name)
            self.assertIn(name, self.push(cwd=self.wiki))
        self.review(brief="워크트리: %s" % self.wiki)
        self.assertIsNone(self.push(cwd=self.wiki))
        self.changed("scripts/a.py", "2\n")
        self.assertIn("scripts/a.py", self.push(cwd=self.wiki))

    def test_a_hold_is_refused(self):
        self.changed("scripts/a.py")
        self.review(HOLD, brief="워크트리: %s" % self.wiki)
        self.assertIn("푸시 보류", self.push(cwd=self.wiki))

    def test_approved_pages_alone_pass(self):
        self.changed("wiki/judgment/x.md")
        self.assertIsNone(self.push(cwd=self.wiki))
        self.changed("scripts/a.py")
        why = self.push(cwd=self.wiki)
        self.assertIn("scripts/a.py", why)
        self.assertNotIn("wiki/judgment", why)

    def test_a_worktree_of_it_is_guarded_too(self):
        tree = os.path.join(self.tmp, "tree")
        self.git("worktree", "add", "-q", "-b", "abc-2", tree, at=self.wiki)
        self.write("scripts/a.py", "1\n", at=tree)
        self.commit(at=tree)
        self.assertIn("scripts/a.py", self.push(cwd=tree))

    def test_a_review_of_something_else_is_not_taken_for_its_own(self):
        self.changed("scripts/a.py")
        other = self.make_repo("other", "https://github.example.com/acme/other.git")
        self.review(brief="워크트리: %s\n절차: %s" % (other, self.wiki), cwd=self.wiki)
        self.assertIn("scripts/a.py", self.push(cwd=self.wiki))

    def test_its_path_beside_another_worktree_is_not_taken_for_its_own(self):
        self.changed("scripts/a.py")
        other = self.make_repo("other", "https://github.example.com/acme/other.git")
        for brief in ("워크트리: %s (절차: %s)" % (other, self.wiki),
                      "워크트리: %s\n레포 루트: %s" % (other, self.wiki)):
            self.review(brief=brief)
            self.assertIn("scripts/a.py", self.push(cwd=self.wiki))

    def test_a_projects_review_that_mentions_it_stays_the_projects(self):
        self.changed("scripts/a.py")
        self.write("a.ts", "1\n")
        self.commit()
        self.review(brief="워크트리 규칙은 %s 참고\n작업 폴더: %s" % (self.wiki, self.repo))
        self.assertIsNone(self.push())
        self.assertIn("scripts/a.py", self.push(cwd=self.wiki))

    def test_its_own_review_that_mentions_a_project_stays_its_own(self):
        self.changed("scripts/a.py")
        self.write("a.ts", "1\n")
        self.commit()
        self.review(brief="원본 워크트리는 %s 참고\n워크트리: %s" % (self.repo, self.wiki))
        self.assertIsNone(self.push(cwd=self.wiki))
        self.assertIn("a.ts", self.push())

    def test_the_ways_a_brief_names_it(self):
        for at, form in enumerate(("- **워크트리**: `%s`", "레포 루트(워크트리 경로): %s (브랜치 main)", "워크트리 절대 경로: %s")):
            self.changed("scripts/a.py", "%d\n" % at)
            self.review(brief=form % self.wiki)
            self.assertIsNone(self.push(cwd=self.wiki), form)

    def test_python_indentation_is_code(self):
        self.changed("scripts/a.py", "if a:\n    x()\n    y()\n")
        self.review(brief="워크트리: %s" % self.wiki)
        self.changed("scripts/a.py", "if a:\n    x()\ny()\n")
        self.assertIn("scripts/a.py", self.push(cwd=self.wiki))
        self.changed("scripts/a.py", "if a:\n    x( )\n\n    y()\n")
        self.assertIsNone(self.push(cwd=self.wiki))

    def test_a_projects_copy_does_not_guard_the_project_by_itself(self):
        app = os.path.join(self.wiki, "apps", "shop")
        self.write("apps/shop/.claude/docs/fw/COPY.json", "{}\n", at=self.wiki)
        self.changed("apps/shop/a.ts")
        hr.ROOT = os.path.join(app, ".claude", "docs", "fw")
        self.assertIsNone(self.push(cwd=self.wiki))


class SwitchedOff(Base):
    def test_the_file_on_main_keeps_the_review_on(self):
        hr.PROJECTS_DIR = os.path.join(self.tmp, "none")
        config = "apps/shop/.claude/fw-project.json"
        self.write(config, '{"key": "acme-shop", "review_before_push": true}')
        self.commit()
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.write(config, '{"key": "acme-shop", "review_before_push": false}')
        self.commit()
        self.assertTrue(hr.scopes(self.repo))
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.assertFalse(hr.scopes(self.repo))


if __name__ == "__main__":
    unittest.main()
