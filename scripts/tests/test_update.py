"""update.py on a real clone: a front-wiki of a few files, its remote, and a home of its own."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULE = """---
layer: wiki
type: judgment
title: %(slug)s
topic: 보고·소통
status: approved
scope:
  paths: []
  tasks: []
always: true
pre_read: false
line: %(line)s
asks: []
evidence:
  count: 1
  root_sessions: 1
  last: 2026-01-01
created: 2026-01-01
updated: 2026-01-01
---
# %(slug)s

## 요지
%(line)s
"""


class UpdateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name).resolve()
        self.source, self.repos = self.dir / "source", self.dir / "work"
        self.home, self.here = self.dir / "home", self.dir / "place" / "front-wiki"
        for path in (self.home, self.repos, self.here.parent):
            path.mkdir()
        for name in ("scripts", "skills", "agents", "githooks"):
            shutil.copytree(str(ROOT / name), str(self.source / name),
                            ignore=shutil.ignore_patterns("tests", "__pycache__"))
        shutil.copy(str(ROOT / ".gitignore"), str(self.source))
        self._page("first", "첫 규칙")
        self._git(self.source, "init", "-q", "-b", "main")
        self._commit("first")
        self._git(self.dir, "clone", "-q", str(self.source), str(self.here))
        self._run("bash", "scripts/setup_machine.sh", "--repos", str(self.repos), "--apply")

    def _env(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE_DIR"))}
        return dict(env, HOME=str(self.home), GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@b.c",
                    GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@b.c", PYTHONDONTWRITEBYTECODE="1")

    def _git(self, top, *args):
        subprocess.run(["git", "-C", str(top)] + list(args), check=True, env=self._env(),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def _run(self, *args):
        done = subprocess.run(list(args), cwd=str(self.here), env=self._env(),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.code = done.returncode
        return done.stdout.decode("utf-8")

    def _update(self):
        out = self._run(sys.executable, "-I", "scripts/update.py")
        self.assertEqual(self.code, 0, out)
        return out

    def _page(self, slug, line):
        page = self.source / "wiki" / "judgment" / (slug + ".md")
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(RULE % {"slug": slug, "line": line}, encoding="utf-8")

    def _commit(self, message):
        self._git(self.source, "add", "-A")
        self._git(self.source, "commit", "-qm", message)

    def _rules(self):
        return (self.home / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")

    def test_new_changed_and_removed_pages_arrive_and_the_repos_folder_is_kept(self):
        self.assertIn("첫 규칙", self._rules())
        self.assertIn("current", self._update())
        self._page("second", "둘째 규칙")
        (self.source / "wiki" / "judgment" / "first.md").unlink()
        self._commit("second")
        self.assertIn("updated", self._update())
        self.assertIn("둘째 규칙", self._rules())
        self.assertNotIn("첫 규칙", self._rules())
        self.assertFalse((self.home / ".claude" / "wiki" / "judgment" / "first.md").exists())
        saved = json.loads((self.here / "_local" / "setup.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["repos"], str(self.repos))
        self.assertIn("current", self._update())

    def test_the_owners_machine_takes_nothing(self):
        (self.here / "_local" / "owner.json").write_text('{"emails": ["a@b.c"]}', encoding="utf-8")
        self._page("second", "둘째 규칙")
        self._commit("second")
        self.assertIn("owner", self._update())
        self.assertNotIn("둘째 규칙", self._rules())

    def test_no_remote_or_a_file_changed_here_leaves_everything_as_it_is(self):
        self._page("first", "바뀐 규칙")
        self._commit("changed")
        page = self.here / "wiki" / "judgment" / "first.md"
        page.write_text("손으로 고침", encoding="utf-8")
        self.assertIn("skipped", self._update())
        self.assertEqual(page.read_text(encoding="utf-8"), "손으로 고침")
        self._git(self.here, "checkout", "--", ".")
        os.rename(str(self.source), str(self.dir / "gone"))
        self.assertIn("skipped", self._update())
        self.assertIn("첫 규칙", self._rules())

    def test_a_rule_file_edited_in_the_home_is_not_overwritten_and_is_named(self):
        copy = self.home / ".claude" / "wiki" / "judgment" / "first.md"
        copy.write_text("여기서 고침", encoding="utf-8")
        self._page("first", "바뀐 규칙")
        self._commit("changed")
        self.assertIn("not copied", self._update())
        self.assertEqual(copy.read_text(encoding="utf-8"), "여기서 고침")


if __name__ == "__main__":
    unittest.main()
