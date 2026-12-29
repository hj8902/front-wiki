import json
import os
import subprocess
import sys
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS)

import hook_push as hp  # noqa: E402

WT = "/Users/x/repositories/acme_front/.claude/worktrees/abc-263"
MERGED = [{"number": 101, "state": "MERGED", "baseRefName": "release-ab12", "mergedAt": "2026-12-04T00:00:00Z"}]
OPEN = [{"number": 102, "state": "OPEN", "baseRefName": "release-ab12", "mergedAt": None}]


def runner(prs, branch="abc-263", url="git@github.example.com:acme/acme_front.git", calls=None):
    def run(argv, directory):
        if calls is not None:
            calls.append((argv, directory))
        if argv[:2] == ["git", "rev-parse"]:
            return branch + "\n"
        if argv[:2] == ["git", "remote"]:
            return url + "\n"
        if argv[0] == "gh":
            return None if prs is None else json.dumps(prs)
        return None
    return run


class PushesTest(unittest.TestCase):
    def test_directory_and_branch(self):
        self.assertEqual(hp.pushes("cd %s && git push 2>&1 | tail -1" % WT, "/tmp"), [(WT, None)])
        self.assertEqual(hp.pushes("git push origin abc-263", WT), [(WT, "abc-263")])
        self.assertEqual(hp.pushes("git -C %s push -u origin HEAD" % WT, "/tmp"), [(WT, None)])
        self.assertEqual(hp.pushes("git push origin +abc-1:refs/heads/abc-2", WT), [(WT, "abc-2")])
        self.assertEqual(hp.pushes("cd /a && git commit -m 'x' && cd /b && git push", "/tmp"), [("/b", None)])
        self.assertEqual(hp.pushes("git push", "/tmp/r"), [("/tmp/r", None)])

    def test_not_a_push(self):
        for command in ("git push --dry-run", "git push origin --delete abc-1", "git push --tags",
                        "git commit -m 'git push 뒤에 확인'", "git status", "echo push",
                        "cat <<'EOF'\ngit push origin x\nEOF"):
            self.assertEqual(hp.pushes(command, "/tmp"), [], command)


class RemoteTest(unittest.TestCase):
    def test_parse_remote(self):
        want = ("github.example.com", "acme/acme_front")
        for url in ("git@github.example.com:acme/acme_front.git",
                    "https://github.example.com/acme/acme_front",
                    "https://user@github.example.com/acme/acme_front.git",
                    "ssh://git@github.example.com/acme/acme_front.git"):
            self.assertEqual(hp.parse_remote(url), want, url)
        self.assertIsNone(hp.parse_remote("/local/path/repo"))
        self.assertIsNone(hp.parse_remote(""))


class CheckTest(unittest.TestCase):
    def test_merged_only_warns(self):
        calls = []
        text = hp.check("cd %s && git push" % WT, "/tmp", runner(MERGED, calls=calls))
        self.assertIn("`abc-263`에는 열린 PR이 없다", text)
        self.assertIn("#101(→ release-ab12) MERGED 2026-12-04T00:00:00Z", text)
        gh = [argv for argv, _ in calls if argv[0] == "gh"][0]
        self.assertIn("github.example.com/acme/acme_front", gh)
        self.assertEqual(gh[gh.index("--head") + 1], "abc-263")
        self.assertTrue(all(directory == WT for _, directory in calls))

    def test_silent_cases(self):
        self.assertIsNone(hp.check("git push", WT, runner(OPEN)))
        self.assertIsNone(hp.check("git push", WT, runner(MERGED + OPEN)))
        self.assertIsNone(hp.check("git push", WT, runner([])))
        self.assertIsNone(hp.check("git push", WT, runner(None)))
        self.assertIsNone(hp.check("git push", WT, runner(MERGED, branch="main")))
        self.assertIsNone(hp.check("git push", WT, runner(MERGED, url="/local/repo")))
        self.assertIsNone(hp.check("git status", WT, runner(MERGED)))

    def test_open_pr_reports_unanswered_comments_and_failed_checks(self):
        def run_with(comments, checks):
            def run(argv, directory):
                if argv[:2] == ["gh", "api"]:
                    self.assertIn("repos/acme/acme_front/pulls/102/comments", argv)
                    self.assertEqual(argv[argv.index("--hostname") + 1], "github.example.com")
                    return comments
                if argv[:3] == ["gh", "pr", "view"]:
                    return None if checks is None else json.dumps({"statusCheckRollup": checks})
                return runner(OPEN)(argv, directory)
            return run

        threads = "11\t\n12\t11\n13\t\n14\t\n15\t14\n"   # 13 has no reply
        red = [{"conclusion": "FAILURE"}, {"conclusion": "SUCCESS"}, {"state": "ERROR"}, {"status": "IN_PROGRESS"}]
        text = hp.check("git push", WT, run_with(threads, red))
        self.assertIn("PR #102", text)
        self.assertIn("답글 없는 리뷰 코멘트 1개, 실패한 검사 2개", text)
        self.assertIn("실패한 검사 1개", hp.check("git push", WT, run_with("", red[:2])))
        self.assertNotIn("실패한 검사 ", hp.check("git push", WT, run_with("21\t\n", [{"conclusion": "SUCCESS"}])))
        self.assertIsNone(hp.check("git push", WT, run_with("11\t\n12\t11\n", [{"conclusion": "SUCCESS"}])))
        self.assertIsNone(hp.check("git push", WT, run_with(None, None)))

    def test_closed_pr_warns(self):
        closed = [{"number": 7, "state": "CLOSED", "baseRefName": "main", "closedAt": "2026-12-01T00:00:00Z"}]
        self.assertIn("#7(→ main) CLOSED", hp.check("git push origin xyz-1", WT, runner(closed)))


class DecideAndCliTest(unittest.TestCase):
    def test_decide(self):
        event = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": WT,
                 "tool_input": {"command": "git push"}}
        out = hp.decide(event, runner(MERGED))
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("열린 PR이 없다", out["hookSpecificOutput"]["additionalContext"])
        self.assertIsNone(hp.decide(dict(event, hook_event_name="PreToolUse"), runner(MERGED)))
        self.assertIsNone(hp.decide(dict(event, tool_name="Edit"), runner(MERGED)))
        self.assertIsNone(hp.decide(dict(event, tool_input={"command": "ls"}), runner(MERGED)))

    def _run(self, payload, env=None):
        done = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "hook_push.py")], input=payload,
                              stdout=subprocess.PIPE, universal_newlines=True, env=dict(os.environ, **(env or {})))
        return done.returncode, done.stdout

    def test_cli_is_silent_when_off_broken_or_nothing_to_say(self):
        payload = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": "/nonexistent-dir",
                              "tool_input": {"command": "git push"}})
        self.assertEqual(self._run(payload), (0, ""))
        self.assertEqual(self._run(payload, {"FRONT_WIKI_PUSH_HOOK": "off"}), (0, ""))
        self.assertEqual(self._run("{broken"), (0, ""))


if __name__ == "__main__":
    unittest.main()
