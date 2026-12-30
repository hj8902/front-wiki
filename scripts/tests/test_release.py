"""The copy a project gets: complete without front-wiki, and quiet beside it."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fwlib import copied, release

ROOT = Path(__file__).resolve().parents[2]
VERSION = {"commit": "a" * 40, "date": "2026-01-02"}
PAGE = """---
layer: projects
type: fact
key: acme-shop
title: 주문 취소 버튼은 배송이 시작되면 숨는다
topic: 결제
status: approved
---
# 주문 취소 버튼은 배송이 시작되면 숨는다

## 요지
배송이 시작되면 주문 취소 버튼을 숨긴다.
"""


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(os.path.realpath(self.temp.name))
        self.home = base / "home"
        self.home.mkdir()
        self.repo = base / "my shop"  # a folder name with a space must work
        self.app = self.repo / "apps" / "shop"
        (self.app / ".claude").mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "t")
        self.git("config", "user.email", "t@example.com")
        self.git("remote", "add", "origin", "https://github.example.com/acme/front.git")
        (self.app / ".claude" / "fw-project.json").write_text(json.dumps(
            {"key": "acme-shop", "remote": "github.example.com/acme/front", "review_before_push": True}))
        doc = self.app / "docs" / "ai-context" / "fact" / "cancel-button.md"
        doc.parent.mkdir(parents=True)
        doc.write_text(PAGE, encoding="utf-8")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo)] + list(args), check=True, capture_output=True, text=True).stdout

    def put(self):
        return release.release(ROOT, self.app, VERSION, True)

    def hook(self, script, event, **env):
        """The registered command, run the way Claude Code runs it."""
        done = subprocess.run(["sh", "-c", release.command(script)], input=json.dumps(event), capture_output=True,
                              text=True, cwd=str(self.app),
                              env={"PATH": os.environ["PATH"], "HOME": str(self.home),
                                   "TMPDIR": str(self.home), "CLAUDE_PROJECT_DIR": str(self.app), **env})
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def test_every_approved_page_and_only_the_working_half(self):
        self.put()
        fw = self.app / copied.PLACE
        approved = [p for p in (ROOT / "wiki").glob("*/*.md") if "\nstatus: approved\n" in p.read_text(encoding="utf-8")]
        self.assertEqual(len(list((fw / "wiki").glob("*/*.md"))), len(approved))
        self.assertTrue((fw / "persona" / "persona.md").is_file())
        names = {p.name for p in (fw / "scripts").rglob("*.py")}
        self.assertFalse(names & {"setup_machine.sh", "update.py", "candidates.py", "sync.py", "pipeline.py", "publish.py"})

    def test_second_run_changes_nothing_and_strays_go(self):
        self.put()
        stray = self.app / copied.PLACE / "wiki" / "judgment" / "old-page.md"
        stray.write_text("x")
        changed = [(c.status, c.path) for c in self.put() if c.status != "unchanged"]
        self.assertEqual(changed, [("deleted", stray.relative_to(self.app).as_posix())])
        self.assertFalse(stray.exists())
        self.assertFalse([c for c in self.put() if c.status != "unchanged"])

    def test_dry_run_writes_nothing(self):
        release.release(ROOT, self.app, VERSION, False)
        self.assertFalse((self.app / copied.PLACE).exists())

    def test_settings_of_others_are_kept(self):
        theirs = {"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}}
        once = release.merged_settings(json.dumps(theirs))
        self.assertEqual(release.merged_settings(once), once)
        data = json.loads(once)
        self.assertEqual(data["model"], "opus")
        self.assertEqual(data["hooks"]["Stop"][0], theirs["hooks"]["Stop"][0])

    def test_the_same_hooks_as_the_owner(self):
        setup = (ROOT / "scripts" / "setup_machine.sh").read_text(encoding="utf-8")
        named = set(re.findall(r'\("(hook_\w+\.py)", "(\w+)"', setup)) | {("hook_prompt.py", "UserPromptSubmit")}
        self.assertEqual({(script, event) for script, event, _m in release.HOOKS}, named)

    def test_prompt_finds_the_apps_pages_and_the_persona_without_front_wiki(self):
        self.put()
        out = self.hook("hook_prompt.py", {"prompt": "주문 취소 버튼은 언제 숨나 배송 시작", "cwd": str(self.app), "session_id": "s1"})
        context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("docs/ai-context/fact/cancel-button.md", context)
        self.assertIn(".claude/docs/fw/persona/persona.md", context)
        self.assertNotIn("front-wiki (", context)
        self.assertNotIn(str(ROOT), context)

    def test_ask_prints_paths_that_open_from_the_app(self):
        self.put()
        done = subprocess.run([sys.executable, "-I", str(copied.PLACE / "scripts" / "ask.py"), "링크를 주기 전에 열어 확인하나"],
                              cwd=str(self.app), capture_output=True, text=True, check=True)
        for line in done.stdout.splitlines():
            self.assertTrue((self.app / line.split(" · ")[1]).is_file(), line)

    def test_push_is_refused_until_a_review_and_nothing_is_left_in_the_tree(self):
        self.put()
        self.git("add", "-A")
        self.git("commit", "-qm", "first")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        (self.app / "a.ts").write_text("export const a = 1\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "second")
        push = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(self.app),
                "tool_input": {"command": "git push origin main"}}
        self.assertIn("a.ts", self.hook("hook_review.py", push))
        self.hook("hook_review.py", {"hook_event_name": "SubagentStop", "agent_type": "code-reviewer", "cwd": str(self.app),
                                     "last_assistant_message": "결론: 푸시 가능\n상태: 발견 0건"})
        self.assertTrue((self.repo / ".git" / "front-wiki" / "reviews.jsonl").is_file())
        self.assertEqual(self.hook("hook_review.py", push), "")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_copy_is_not_edited_by_hand(self):
        self.put()
        out = self.hook("hook_guard.py", {"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": str(self.app),
                                          "tool_input": {"file_path": str(self.app / copied.PLACE / "persona" / "persona.md")}})
        self.assertIn("deny", out)
        self.assertNotIn("candidates.py", out)

    def test_steps_aside_beside_the_owners_hook(self):
        self.put()
        event = {"prompt": "커밋해", "cwd": str(self.app), "session_id": "s2"}
        self.assertTrue(self.hook("hook_prompt.py", event))
        config = self.home / ".claude"
        config.mkdir()
        (config / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [
            {"type": "command", "command": "python3 -I %s/scripts/hook_prompt.py" % ROOT}]}]}}))
        self.assertEqual(self.hook("hook_prompt.py", event), "")

    def test_checkout_without_the_copy_is_not_blocked(self):
        self.assertEqual(self.hook("hook_prompt.py", {"prompt": "x"}), "")

    def test_state_is_shared_by_linked_worktrees(self):
        self.put()
        self.git("add", "-A")
        self.git("commit", "-qm", "first")
        other = self.repo / ".claude" / "worktrees" / "key-1"
        self.git("worktree", "add", "-q", "-b", "key-1", str(other))
        self.assertEqual(os.path.realpath(copied.state_dir(other / "apps" / "shop" / copied.PLACE)),
                         os.path.realpath(copied.state_dir(self.app / copied.PLACE)))


if __name__ == "__main__":
    unittest.main()
