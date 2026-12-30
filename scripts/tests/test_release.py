"""The copy a project gets: complete without front-wiki, and quiet beside it."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fwlib import copied, deploy, release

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
        self.assertFalse(names & {"setup_machine.sh", "update.py", "release.py", "tally_turns.py", "import_slack.py"})

    def test_second_run_changes_nothing_and_strays_go(self):
        self.put()
        stray = self.app / copied.PLACE / "wiki" / "judgment" / "old-page.md"
        stray.write_text("x")
        changed = [(c.status, c.path) for c in self.put() if c.status != "unchanged"]
        self.assertEqual(changed, [("deleted", stray.relative_to(self.app).as_posix())])
        self.assertFalse(stray.exists())
        self.assertFalse([c for c in self.put() if c.status != "unchanged"])

    def test_no_copied_file_names_the_wiki_repository(self):
        name = re.compile("front[-_ ]?" + "wiki", re.I)
        self.assertEqual([rel for rel, text in release.plan(ROOT, self.app, VERSION).items() if name.search(rel + text)], [])

    def test_generated_lines_of_an_earlier_form_are_renewed(self):
        old = "old" + "-wiki"
        rule = self.app / ".claude" / "rules" / "fw-a.md"
        rule.parent.mkdir()
        rule.write_text("---\npaths:\n- src/**\n---\n<!-- generated from %s/projects/acme-shop/a.md -->\n\n## 요지\n%s 이야기\n"
                        % (old, old), encoding="utf-8")
        index = self.app / "docs" / "ai-context" / "index.md"
        index.write_text("# 목차\n\n%s가 배포한 이 앱의 사실·규칙·사건. 훑는다.\n" % old, encoding="utf-8")
        told = self.app / "AGENTS.md"
        told.write_text("# 앱\n\n<!-- %s:start -->\n\n줄 <!-- fw:a -->\n\n<!-- %s:end -->\n\n끝\n" % (old, old), encoding="utf-8")
        release.release(ROOT, self.app, VERSION, False)
        self.assertIn(old + ":start", told.read_text(encoding="utf-8"))
        self.put()
        self.assertIn("---\n<!-- generated from projects/acme-shop/a.md -->\n\n## 요지\n%s 이야기\n" % old, rule.read_text(encoding="utf-8"))
        self.assertEqual(index.read_text(encoding="utf-8"), "# 목차\n\n이 앱의 사실·규칙·사건. 훑는다.\n")
        self.assertEqual(told.read_text(encoding="utf-8"), "# 앱\n\n%s\n\n줄 <!-- fw:a -->\n\n%s\n\n끝\n"
                         % (deploy.START_MARKER, deploy.END_MARKER))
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
        self.assertTrue((self.repo / ".git" / "fw" / "reviews.jsonl").is_file())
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


class CopyDigestTest(unittest.TestCase):
    """A person who never had front-wiki: a finished ticket becomes a page of the project."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(os.path.realpath(self.temp.name))
        self.home, self.repo = base / "home", base / "work" / "front"
        remote = base / "remote.git"
        self.home.mkdir()
        self.repo.mkdir(parents=True)
        self.app = self.repo / "apps" / "shop"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
        self.git("init", "-q", "-b", "main")
        for name, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            self.git("config", name, value)
        self.git("remote", "add", "origin", str(remote))
        (self.app / ".claude").mkdir(parents=True)
        (self.app / ".claude" / "fw-project.json").write_text(json.dumps(
            {"key": "acme-shop", "work_skill": "acme-shop-feature", "memory_dirs": ["-work"]}))
        doc = self.app / "docs" / "ai-context" / "fact" / "cancel-button.md"
        doc.parent.mkdir(parents=True)
        doc.write_text(PAGE, encoding="utf-8")
        release.release(ROOT, self.app, VERSION, True)
        self.git("add", "-A")
        self.git("commit", "-qm", "first")
        self.git("push", "-q", "-u", "origin", "main")
        self.records = self.repo / ".git" / "fw"

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-C", str(cwd or self.repo)] + list(args), check=True, capture_output=True, text=True).stdout

    def run_(self, script, *args, stdin="", code=0):
        done = subprocess.run([sys.executable, "-I", str(copied.PLACE / "scripts" / script)] + list(args), input=stdin,
                              cwd=str(self.app), capture_output=True, text=True,
                              env={"PATH": os.environ["PATH"], "HOME": str(self.home), "TMPDIR": str(self.home)})
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def prompt(self, text="다음"):
        out = self.run_("hook_prompt.py", stdin=json.dumps({"prompt": text, "cwd": str(self.app), "session_id": "s1"}))
        return json.loads(out)["hookSpecificOutput"]["additionalContext"]

    def say(self, name, cwd, text, when):
        folder = self.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
        folder.mkdir(parents=True, exist_ok=True)
        self.transcripts = getattr(self, "transcripts", {})
        path = self.transcripts.setdefault(name, folder / (name + ".jsonl"))
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(
            {"type": "user", "uuid": "%s-%s" % (name, when[17:19]), "parentUuid": None, "sessionId": name, "timestamp": when,
             "cwd": str(cwd), "message": {"role": "user", "content": text}}, ensure_ascii=False) + "\n")

    def test_from_done_to_a_page(self):
        other = self.repo.parent / "secret"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        rule = "그건 아니지. 쿠폰 할인 금액은 서버 값을 그대로 보여줘야 해. 화면에서 다시 계산하지 말고, 반올림이 다르기 때문이야. 기억해"
        self.say("aaaaaaa1", self.app, "예전 " + rule, "2020-01-01T00:00:00.000Z")
        memory = self.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.repo)) / "memory"
        memory.mkdir(parents=True, exist_ok=True)
        (memory / "old.md").write_text("---\nname: old\n---\n\n오래된 기억\n", encoding="utf-8")
        foreign = self.home / ".claude" / "projects" / "-elsewhere" / "memory"
        foreign.mkdir(parents=True)
        self.assertNotIn("대기열", self.prompt())
        (memory / "old.md").write_text("---\nname: old\n---\n\n오래된 기억\n\n한 줄 더함\n", encoding="utf-8")
        (foreign / "x.md").write_text("---\nname: x\n---\n\n남의 기억\n", encoding="utf-8")
        self.say("aaaaaaa2", self.app, rule, "2099-01-01T00:00:00.000Z")
        self.say("aaaaaaa3", other, "다른 회사 " + rule, "2099-01-01T00:00:00.000Z")

        # Work goes on at the root of the ticket's worktree; a session that never enters the app is not ours.
        ticket = self.repo / ".claude" / "worktrees" / "key-1"
        self.say("aaaaaaa4", self.app, "시작", "2099-01-01T00:00:00.000Z")
        self.say("aaaaaaa4", ticket, "워크트리에서 " + rule, "2099-01-01T00:00:01.000Z")
        self.say("aaaaaaa5", self.repo, "다른 앱 " + rule, "2099-01-01T00:00:00.000Z")
        shared = self.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.repo.parent)) / "memory"
        shared.mkdir(parents=True)  # `memory_dirs` below names it: the folder several repositories are in
        (shared / "y.md").write_text("---\nname: y\n---\n\n남의 기억\n", encoding="utf-8")
        (memory / "note.md").write_text("---\nname: note\n---\n\n기억한 내용\n", encoding="utf-8")

        self.run_("pipeline.py", "add", "KEY-1", "--title", "쿠폰", "--key", "acme-shop", "--main", "yes")
        waiting = self.prompt()
        self.assertIn("KEY-1", waiting)
        self.assertIn("/context-digest", waiting)
        self.assertNotIn("wiki-digest", waiting)
        self.assertIn("/context-digest", self.run_("pipeline.py", "status"))

        self.assertIn("connect  acme-shop", self.run_("connect.py", "--apply"))
        self.run_("sync.py", "--key", "acme-shop", "--pull", "--apply")
        self.assertIn("new=2 ", self.run_("extract.py"))
        self.run_("import_memory.py")
        raw = "".join(p.read_text(encoding="utf-8") for p in (self.records / "raw").rglob("*.md"))
        self.assertNotIn("예전", raw)
        self.assertNotIn("다른 회사", raw)
        self.assertNotIn("다른 앱", raw)
        self.assertIn("워크트리에서", raw)
        self.assertIn("기억한 내용", raw)
        self.assertNotIn("오래된 기억", raw)
        self.assertFalse([p for p in self.records.rglob("*.md") if "남의 기억" in p.read_text(encoding="utf-8")])
        # a person's own older copy of the work skill is not this repository's business
        stale = self.home / ".claude" / "skills" / "acme-shop-feature"
        stale.mkdir(parents=True)
        (stale / "SKILL.md").write_text("old", encoding="utf-8")

        # the copy's own rules file takes nothing from the lines the project's rules may use
        rules = self.repo / ".claude" / "worktrees" / "ai-context" / "apps" / "shop" / ".claude" / "rules"
        self.assertGreater(deploy.rules_body_lines((rules / "fw-common.md").read_text(encoding="utf-8")), 5)
        self.assertEqual(deploy.rules_total_lines(rules), 0)
        self.assertIn("cancel-button", self.run_("candidates.py", "report", "--topics"))
        listed = self.run_("candidates.py", "report", "--undigested")
        item = {"match": None, "layer": "projects", "type": "rule", "key": "acme-shop", "title": "쿠폰 금액은 서버 값을 그대로 보인다",
                "title_en": "coupon-amount-from-server", "topic": "결제", "proposed": "서버 값을 보인다. 반올림이 다르기 때문이다",
                "scope": {"paths": [], "tasks": []}, "always": False, "pre_read": False, "meta": False, "managed_by": None, "line": None}
        wiki = dict(item, layer="wiki", type="judgment", key=None, title="일반", title_en="general-thing")
        self.run_("candidates.py", "apply", stdin=json.dumps(
            {"raw": re.search(r"raw: (\S+)", listed).group(1), "verdict": "knowledge", "items": [item, wiki]}, ensure_ascii=False))
        found = [p.stem for p in (self.records / "candidates").glob("*.md")]
        self.assertEqual(len(found), 1, found)  # the wiki item is dropped
        self.assertIn("승인 대기 1개", self.prompt())

        body = self.records / "bodies" / (found[0] + ".md")
        body.parent.mkdir(exist_ok=True)
        body.write_text("# 쿠폰 금액은 서버 값을 그대로 보인다\n\n## 요지\n쿠폰 할인 금액은 서버 값을 그대로 보인다.\n\n## 왜\n반올림이 다르다.\n\n"
                        "## 적용\n- 화면에서 계산하지 않는다.\n", encoding="utf-8")
        head = self.git("rev-parse", "origin/main").strip()
        self.run_("candidates.py", "approve", found[0], "--body", str(body), "--checked", head)
        tree = self.repo / ".claude" / "worktrees" / "ai-context" / "apps" / "shop"
        self.assertTrue((tree / "docs" / "ai-context" / "rule" / "coupon-amount-from-server.md").is_file())
        self.assertIn("쿠폰 금액은", (tree / "docs" / "ai-context" / "index.md").read_text(encoding="utf-8").replace("할인 ", ""))
        self.assertEqual(self.git("status", "--porcelain"), "")  # the person's own checkout is not touched
        self.assertFalse((self.home / ".claude" / "CLAUDE.md").exists())
        self.assertFalse((self.home / ".claude" / "wiki").exists())
        while "raw: " in self.run_("candidates.py", "report", "--undigested"):
            left = re.findall(r"raw: (\S+)", self.run_("candidates.py", "report", "--undigested"))
            self.run_("candidates.py", "apply", stdin="".join(json.dumps({"raw": r, "verdict": "skip"}) + "\n" for r in left))
        self.assertIn("digested 1", self.run_("pipeline.py", "digested"))
        self.assertIn("올리지 않은 것", self.prompt())

        paths = re.search(r"paths[=:] ?(\S.*?)(?: \||$)", self.run_("publish.py", "status"), re.M).group(1)
        self.git("add", *paths.replace(",", " ").split(), cwd=self.repo / ".claude" / "worktrees" / "ai-context")
        self.assertIn("coupon-amount", self.git("diff", "--cached", "--name-only", cwd=tree))
        self.git("commit", "-qm", "docs", cwd=tree)
        self.git("push", "-q", "origin", "HEAD:refs/heads/key-1", cwd=tree)
        self.run_("publish.py", "check")
        self.assertNotIn("대기열", self.prompt())
        self.git("push", "-q", "origin", "origin/key-1:refs/heads/main")
        self.assertNotIn("conflict", self.run_("sync.py", "--key", "acme-shop", "--pull", "--apply"))
        self.assertNotIn("대기열", self.prompt())

    def test_what_was_said_before_the_session_entered_the_app_is_read_later(self):
        rule = "그건 아니지. 쿠폰 할인 금액은 서버 값을 그대로 보여줘야 해. 화면에서 다시 계산하지 말고, 반올림이 다르기 때문이야. 기억해"
        self.prompt()
        self.say("bbbbbbb1", self.repo, rule, "2099-01-01T00:00:00.000Z")
        self.assertIn("new=0 ", self.run_("extract.py"))
        self.say("bbbbbbb1", self.app, "시작", "2099-01-01T00:00:01.000Z")
        self.assertIn("new=1 ", self.run_("extract.py"))
        self.assertIn("new=0 ", self.run_("extract.py"))

    def test_without_the_list_of_that_day_no_old_memory_is_read(self):
        self.prompt()
        memory = self.home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.repo)) / "memory"
        memory.mkdir(parents=True)
        (memory / "a.md").write_text("---\nname: a\n---\n\n기억\n", encoding="utf-8")
        (self.records / "memory-before.json").write_text("[")
        self.assertIn("memory_sections=0", self.run_("import_memory.py"))
        (memory / "b.md").write_text("---\nname: b\n---\n\n기억\n", encoding="utf-8")
        self.assertIn("memory_sections=1", self.run_("import_memory.py"))

    def test_nothing_is_left_after_a_squash_merge(self):
        self.run_("connect.py", "--apply")
        tree = self.repo / ".claude" / "worktrees" / "ai-context"
        docs = tree / "apps" / "shop" / "docs" / "ai-context"
        index = docs / "index.md"
        for text in ("하나", "둘"):
            (docs / "fact" / "new.md").write_text(text, encoding="utf-8")
            index.write_text(text, encoding="utf-8")
            self.git("add", "-A", cwd=tree)
            self.git("commit", "-qm", text, cwd=tree)
        self.run_("publish.py", "check", code=2)
        self.git("push", "-q", "origin", "HEAD:refs/heads/key-1", cwd=tree)
        self.run_("publish.py", "check")
        # somebody merges it by squash, deletes the branch, and main goes on
        self.git("merge", "-q", "--squash", "origin/key-1")
        self.git("commit", "-qm", "squash")
        (self.app / "docs" / "ai-context" / "index.md").write_text("셋", encoding="utf-8")
        self.git("commit", "-qam", "later")
        self.git("push", "-q", "origin", "main", ":refs/heads/key-1")
        self.run_("publish.py", "check")
        self.run_("sync.py", "--key", "acme-shop", "--pull", "--apply")
        self.run_("publish.py", "check")
        self.assertEqual(index.read_text(encoding="utf-8"), "셋")  # the next pull request starts from main
        (docs / "fact" / "new.md").write_text("넷", encoding="utf-8")
        self.git("commit", "-qam", "넷", cwd=tree)
        self.run_("publish.py", "check", code=2)

    def test_a_deleted_worktree_is_made_again(self):
        self.run_("connect.py", "--apply")
        tree = self.repo / ".claude" / "worktrees" / "ai-context"
        shutil.rmtree(tree)
        self.assertIn("connect  acme-shop", self.run_("connect.py", "--apply"))
        self.assertTrue((tree / ".git").exists())
        self.assertIn("ok ", self.run_("connect.py", "--apply"))

    def test_a_rule_about_files_the_repository_does_not_keep_is_left_out(self):
        rules = self.app / ".claude" / "rules" / "fw-common.md"
        self.assertNotIn("파일을 고칠 때", rules.read_text(encoding="utf-8"))
        (self.repo / "pnpm-lock.yaml").write_text("x")
        self.git("add", "-A")
        release.release(ROOT, self.app, VERSION, True)
        text = rules.read_text(encoding="utf-8")
        self.assertIn("`pnpm-lock.yaml` 파일을 고칠 때", text)
        self.assertNotIn(".env", text)

    def test_a_copy_never_writes_the_persons_own_settings(self):
        self.assertIn("--key", self.run_("sync.py", "--apply", code=2))
        self.assertFalse((self.home / ".claude").exists())

    def test_beside_a_front_wiki_checkout_the_command_goes_there(self):
        checkout = self.home / "front-wiki"
        for name in release.SCRIPTS:
            (checkout / "scripts").mkdir(parents=True, exist_ok=True)
            (checkout / "scripts" / name).write_text((ROOT / "scripts" / name).read_text(encoding="utf-8"), encoding="utf-8")
        (checkout / "scripts" / "fwlib").mkdir()
        for name in release.MODULES:
            (checkout / "scripts" / "fwlib" / name).write_text((ROOT / "scripts" / "fwlib" / name).read_text(encoding="utf-8"), encoding="utf-8")
        (self.home / ".claude").mkdir()
        (self.home / ".claude" / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [
            {"type": "command", "command": "python3 -I %s/scripts/hook_prompt.py" % checkout}]}]}}))
        self.run_("pipeline.py", "add", "KEY-2", "--title", "x")
        self.assertTrue((checkout / "_local" / "pipeline.json").is_file())
        self.assertFalse((self.records / "pipeline.json").exists())


if __name__ == "__main__":
    unittest.main()
