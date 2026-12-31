import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import hook_prompt
import publish as cli
import release as release_cli
from fwlib import copied, publish


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "-c", "commit.gpgsign=false"] + list(args), check=True, capture_output=True)


class PublishTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))
        self.repo = self.tmp / "front-wiki"
        self.local = self.repo / "_local"
        (self.local / "candidates").mkdir(parents=True)
        (self.local / "owner.json").write_text('{"emails": ["owner@example.com"]}', encoding="utf-8")
        (self.repo / "wiki" / "judgment").mkdir(parents=True)

    def _candidate(self, cid, status="review"):
        (self.local / "candidates" / (cid + ".md")).write_text(
            "---\nid: %s\nstatus: %s\n---\n" % (cid, status), encoding="utf-8")

    def _init(self, path, with_remote=True):
        path.mkdir(parents=True, exist_ok=True)
        git(path, "init", "-q", "-b", "main")
        (path / "README.md").write_text("x\n", encoding="utf-8")
        git(path, "add", "README.md")
        git(path, "commit", "-q", "-m", "init")
        if with_remote:
            bare = self.tmp / (path.name + ".git")
            subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
            git(path, "remote", "add", "origin", str(bare))
            git(path, "push", "-q", "origin", "main")
        return path

    def _project(self, key="acme-shop"):
        top = self._init(self.tmp / "company")
        deploy = top / "apps" / "shop"
        (deploy / "docs" / "ai-context" / "fact").mkdir(parents=True)
        (self.repo / "projects" / key).mkdir(parents=True)
        (self.repo / "projects" / key / "index.md").write_text(
            "---\ndeploy_root: %s\n---\n" % deploy, encoding="utf-8")
        return top, deploy

    # --- asking about review bundles -------------------------------------------------------
    def test_review_bundle_is_unasked_until_marked(self):
        self._candidate("c-1")
        self._candidate("c-2", status="pending")
        self.assertEqual(publish.unasked(self.local), ["c-1"])
        self.assertEqual(publish.mark_asked(self.local), ["c-1"])
        self.assertEqual(publish.unasked(self.local), [])

    def test_new_review_bundle_asks_again(self):
        self._candidate("c-1")
        publish.mark_asked(self.local)
        self._candidate("c-3")
        self.assertEqual(publish.unasked(self.local), ["c-3"])
        line = publish.lines(self.repo)[0]
        self.assertIn("승인 대기 2개", line)
        self.assertIn("묻지 않은 것 1개", line)

    def test_no_line_when_everything_was_asked(self):
        self._candidate("c-1")
        publish.mark_asked(self.local)
        self.assertEqual(publish.lines(self.repo), [])

    # --- approved but not pushed -----------------------------------------------------------
    def test_folder_that_is_not_a_checkout_has_no_targets(self):
        self.assertEqual(publish.targets(self.repo), [])

    def test_wiki_change_counts_and_other_folders_do_not(self):
        self._init(self.repo)
        (self.repo / "scripts").mkdir()
        (self.repo / "scripts" / "a.py").write_text("x\n", encoding="utf-8")
        self.assertEqual(publish.unpublished(self.repo), [])
        (self.repo / "wiki" / "judgment" / "a.md").write_text("x\n", encoding="utf-8")
        left = publish.unpublished(self.repo)
        self.assertEqual([(t["name"], t["dirty"], t["unpushed"]) for t in left], [("front-wiki", 1, 0)])

    def test_commit_no_remote_has_is_unpushed_and_push_clears_it(self):
        self._init(self.repo)
        (self.repo / "wiki" / "judgment" / "a.md").write_text("x\n", encoding="utf-8")
        git(self.repo, "add", "wiki")
        git(self.repo, "commit", "-q", "-m", "wiki")
        left = publish.unpublished(self.repo)
        self.assertEqual((left[0]["dirty"], left[0]["unpushed"]), (0, 1))
        git(self.repo, "push", "-q", "origin", "main")
        self.assertEqual(publish.unpublished(self.repo), [])

    def test_project_deploy_folder_is_a_target(self):
        self._init(self.repo)
        top, deploy = self._project()
        (deploy / "docs" / "ai-context" / "fact" / "a.md").write_text("x\n", encoding="utf-8")
        (top / "src.ts").write_text("x\n", encoding="utf-8")  # outside the deployed folders
        left = publish.unpublished(self.repo)
        self.assertEqual([(t["name"], t["dirty"]) for t in left], [("acme-shop", 1)])
        self.assertEqual(left[0]["paths"], ["apps/shop/docs/ai-context"])  # only what `git add` can take
        self.assertIn("acme-shop(바뀐 파일 1)", publish.lines(self.repo)[0])
        self.assertIn("/wiki-publish", publish.lines(self.repo)[0])

    def test_project_branch_without_remote_copy_is_unpushed(self):
        self._init(self.repo)
        top, deploy = self._project()
        git(top, "checkout", "-q", "-b", "ai-context")
        (deploy / "docs" / "ai-context" / "fact" / "a.md").write_text("x\n", encoding="utf-8")
        git(top, "add", "apps")
        git(top, "commit", "-q", "-m", "docs")
        self.assertEqual(publish.unpublished(self.repo)[0]["unpushed"], 1)
        git(top, "push", "-q", "origin", "ai-context")
        self.assertEqual(publish.unpublished(self.repo), [])

    def test_local_only_project_is_never_listed(self):
        self._init(self.repo)
        top, deploy = self._project()
        index = self.repo / "projects" / "acme-shop" / "index.md"
        index.write_text("---\ndeploy_root: %s\npublish: local\n---\n" % deploy, encoding="utf-8")
        (deploy / "docs" / "ai-context" / "fact" / "a.md").write_text("x\n", encoding="utf-8")
        self.assertEqual([t["name"] for t in publish.targets(self.repo)], ["front-wiki"])
        self.assertEqual(publish.lines(self.repo), [])

    def test_ticket_and_base_come_from_the_project_index(self):
        self._init(self.repo)
        top, deploy = self._project()
        index = self.repo / "projects" / "acme-shop" / "index.md"
        index.write_text("---\ndeploy_root: %s\npublish_ticket: SHOP-1\npublish_base: main\n"
                         "publish_head: shop-1\n---\n" % deploy, encoding="utf-8")
        found = publish.targets(self.repo)[1]
        self.assertEqual((found["ticket"], found["base"], found["head"]), ("SHOP-1", "main", "shop-1"))
        self.assertIn("ticket=SHOP-1 | base=main | head=shop-1", self._run("status")[1])

    def test_project_without_deploy_root_is_skipped(self):
        self._init(self.repo)
        (self.repo / "projects" / "no-root").mkdir(parents=True)
        (self.repo / "projects" / "no-root" / "index.md").write_text("## 주제\n", encoding="utf-8")
        self.assertEqual([t["name"] for t in publish.targets(self.repo)], ["front-wiki"])

    # --- CLI and hook ----------------------------------------------------------------------
    def _run(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = cli.main(list(argv) + ["--repo-dir", str(self.repo)])
        return code, out.getvalue()

    def test_check_fails_until_pushed(self):
        self._init(self.repo)
        (self.repo / "wiki" / "judgment" / "a.md").write_text("x\n", encoding="utf-8")
        code, out = self._run("check")
        self.assertEqual(code, 2)
        self.assertIn("left front-wiki: dirty=1 unpushed=0", out)
        git(self.repo, "add", "wiki")
        git(self.repo, "commit", "-q", "-m", "wiki")
        git(self.repo, "push", "-q", "origin", "main")
        self.assertEqual(self._run("check"), (0, "published\n"))

    def test_asked_command_clears_the_line(self):
        self._candidate("c-1")
        self.assertIn("review=1 unasked=1", self._run("status")[1])
        self.assertEqual(self._run("asked"), (0, "asked 1 review bundle(s)\n"))
        self.assertIn("review=1 unasked=0", self._run("status")[1])

    def test_hook_shows_both_lines_only_in_the_wiki_folder(self):
        self._init(self.repo)
        self._candidate("c-1")
        (self.repo / "wiki" / "judgment" / "a.md").write_text("x\n", encoding="utf-8")
        text = hook_prompt.pipeline_lines(str(self.repo), repo_dir=self.repo)
        self.assertIn("승인 대기 1개", text)
        self.assertIn("front-wiki(바뀐 파일 1)", text)
        self.assertEqual(hook_prompt.pipeline_lines(str(self.tmp), repo_dir=self.repo), "")


    def _pushed(self, extra=""):
        """A project checkout with a pushed branch, its deploy folder, and the index that points at it."""
        origin = self.tmp / "origin.git"
        git(self.tmp, "init", "-q", "--bare", str(origin))
        top = self.tmp / "front"
        app = top / "apps" / "shop"
        (app / "docs" / "ai-context").mkdir(parents=True)
        (app / "docs" / "ai-context" / "a.md").write_text("a\n", encoding="utf-8")
        git(top, "init", "-q", "-b", "main")
        git(top, "remote", "add", "origin", str(origin))
        git(top, "add", "-A")
        git(top, "commit", "-q", "-m", "first")
        git(top, "push", "-q", "-u", "origin", "main")
        index = self.repo / "projects" / "acme-shop" / "index.md"
        index.parent.mkdir(parents=True, exist_ok=True)
        index.write_text("---\ndeploy_root: %s\n%s---\n" % (app, extra), encoding="utf-8")
        return top, app

    def _issues(self, skills=None):
        found = [t for t in publish.targets(self.repo, skills_dir=skills or self.tmp / "no-skills")
                 if t["name"] == "acme-shop"]
        return found[0]["dirty"], found[0]["issues"]

    def test_instruction_file_and_settings_count(self):
        top, app = self._pushed()
        self.assertEqual(self._issues(), (0, []))
        (app / "AGENTS.md").write_text("block\n", encoding="utf-8")
        (app / ".claude").mkdir()
        (app / ".claude" / "fw-project.json").write_text('{"key": "acme-shop"}', encoding="utf-8")
        (app / "src.ts").write_text("x", encoding="utf-8")  # app code is not ours to publish
        self.assertEqual(self._issues()[0], 2)

    def test_branch_gone_from_the_remote(self):
        top, app = self._pushed()
        git(top, "switch", "-q", "-c", "pages")
        self.assertEqual(self._issues()[1], ["원격에 pages 브랜치 없음"])
        git(top, "push", "-q", "-u", "origin", "pages")
        self.assertEqual(self._issues()[1], [])

    def test_branch_merged_and_left_behind(self):
        top, app = self._pushed()
        git(top, "switch", "-q", "-c", "pages")
        git(top, "push", "-q", "-u", "origin", "pages")
        git(top, "switch", "-q", "main")
        (top / "other.txt").write_text("x", encoding="utf-8")
        git(top, "add", "-A")
        git(top, "commit", "-q", "-m", "main moves on")
        git(top, "push", "-q", "origin", "main")
        git(top, "switch", "-q", "pages")
        self.assertEqual(self._issues()[1], ["origin/main에 머지됨, 따라가야 함(뒤 1)"])
        git(top, "merge", "-q", "origin/main")
        git(top, "push", "-q", "origin", "pages")
        self.assertEqual(self._issues()[1], [])

    def test_work_skill_differs_from_the_repository(self):
        top, app = self._pushed()
        skill_in_repo = app / ".claude" / "skills" / "acme-shop-feature"
        skill_in_repo.mkdir(parents=True)
        (app / ".claude" / "fw-project.json").write_text(
            '{"key": "acme-shop", "work_skill": "acme-shop-feature"}', encoding="utf-8")
        (skill_in_repo / "SKILL.md").write_text("# 스킬\n\n| 확인   | 방법 |\n| ------ | ---- |\n| a      | b    |\n", encoding="utf-8")
        git(top, "add", "-A")
        git(top, "commit", "-q", "-m", "skill")
        git(top, "push", "-q", "origin", "main")
        skills = self.tmp / "skills"
        (skills / "acme-shop-feature").mkdir(parents=True)
        mine = skills / "acme-shop-feature" / "SKILL.md"
        mine.write_text("# 스킬\n\n| 확인 | 방법 |\n| --- | --- |\n| a | b |\n", encoding="utf-8")
        self.assertEqual(self._issues(skills)[1], [])  # a formatter's table padding is not a difference
        mine.write_text(mine.read_text(encoding="utf-8") + "\n### 새 단계\n", encoding="utf-8")
        self.assertEqual(self._issues(skills)[1], ["작업 스킬 acme-shop-feature이 origin/main와 다름(1줄)"])
        self.assertIn("작업 스킬", publish.lines(self.repo, self.local, skills_dir=skills)[-1])

    def test_work_skill_missing_from_the_repository(self):
        top, app = self._pushed()
        (app / ".claude").mkdir()
        (app / ".claude" / "fw-project.json").write_text(
            '{"key": "acme-shop", "work_skill": "acme-shop-feature"}', encoding="utf-8")
        git(top, "add", "-A")
        git(top, "commit", "-q", "-m", "settings")
        git(top, "push", "-q", "origin", "main")
        skills = self.tmp / "skills"
        (skills / "acme-shop-feature").mkdir(parents=True)
        (skills / "acme-shop-feature" / "SKILL.md").write_text("# 스킬\n", encoding="utf-8")
        self.assertEqual(self._issues(skills)[1], ["작업 스킬 acme-shop-feature이 origin/main에 없음"])
        self.assertEqual(self._issues()[1], [])  # no private copy on this machine: nothing to compare

    # --- the copy of the wiki in a project -------------------------------------------------
    def _copied(self):
        """A project whose main holds a copy made from this repository's first commit."""
        self._init(self.repo)
        (self.repo / "wiki" / "judgment" / "a.md").write_text("x\n", encoding="utf-8")
        self._commit(self.repo)
        top, app = self._project()
        self._mark(top, app)
        return top, app

    def _commit(self, top, branch="main"):
        git(top, "add", "wiki" if top == self.repo else "apps")
        git(top, "commit", "-q", "-m", "x")
        git(top, "push", "-q", "origin", "HEAD:refs/heads/" + branch)

    def _mark(self, top, app, branch="main"):
        made = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        mark = app / copied.PLACE / copied.MARK
        mark.parent.mkdir(parents=True, exist_ok=True)
        mark.write_text('{"commit": "%s"}\n' % made, encoding="utf-8")
        self._commit(top, branch)

    def _new_page(self):
        (self.repo / "wiki" / "judgment" / "b.md").write_text("x\n", encoding="utf-8")
        self._commit(self.repo)

    def test_copy_left_behind_is_said_until_a_branch_carries_the_new_one(self):
        top, app = self._copied()
        self.assertEqual(self._run("check"), (0, "published\n"))
        self._new_page()
        code, out = self._run("check")
        self.assertEqual(code, 2)
        self.assertIn("left acme-shop: dirty=0 unpushed=0 | 위키 사본이 뒤처짐(바뀐 파일 1,", out)
        self.assertIn("위키 사본이 뒤처짐", publish.lines(self.repo)[0])
        self._mark(top, app, "shop-2")  # waits in a PR, or its PR was closed: only the host knows
        code, out = self._run("check")
        self.assertEqual(code, 0)
        self.assertIn("waiting acme-shop: 새 위키 사본이 기본 브랜치에 아직 없음(shop-2에 있음)\npublished\n", out)
        self.assertEqual(publish.lines(self.repo), [])

    def test_the_newest_copy_is_the_one_of_the_newest_version(self):
        top, app = self._copied()
        old = (app / copied.PLACE / copied.MARK).read_text(encoding="utf-8")
        self._new_page()
        self._mark(top, app, "shop-2")
        (app / copied.PLACE / copied.MARK).write_text(old + "\n", encoding="utf-8")
        self._commit(top)  # the older version lands on main after the newer one was pushed
        self.assertEqual(self._run("check")[0], 0)
        git(top, "rm", "-q", "-r", "apps/shop/.claude")
        git(top, "commit", "-q", "-m", "gone")
        git(top, "push", "-q", "origin", "HEAD:refs/heads/gone")
        self.assertEqual(self._run("check")[0], 0)
        git(top, "push", "-q", "origin", ":shop-2")
        self.assertIn("위키 사본이 뒤처짐", self._run("check")[1])

    def test_only_what_is_pushed_here_makes_a_copy_old(self):
        self._copied()
        (self.repo / "persona").mkdir()
        (self.repo / "persona" / "persona.md").write_text("x\n", encoding="utf-8")
        git(self.repo, "add", "persona")
        git(self.repo, "commit", "-q", "-m", "x")
        self.assertEqual(self._run("check"), (0, "published\n"))
        git(self.repo, "push", "-q", "origin", "main")
        self.assertIn("위키 사본이 뒤처짐", self._run("check")[1])

    def test_release_is_refused_while_a_commit_is_not_on_the_default_branch(self):
        self._init(self.repo)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "x")
        git(self.repo, "push", "-q", "origin", "HEAD:refs/heads/topic")
        out = io.StringIO()
        with mock.patch.object(release_cli, "REPO_DIR", self.repo), redirect_stdout(out):
            self.assertEqual(release_cli.main([str(self.tmp), "--apply"]), 2)
        self.assertIn("refused: 원격 기본 브랜치에 없는 커밋이 있다", out.getvalue())

    def test_copy_newer_than_this_checkout_is_not_called_behind(self):
        top, app = self._copied()
        self._new_page()
        self._mark(top, app)
        git(self.repo, "update-ref", "refs/remotes/origin/main", "HEAD~1")
        git(self.repo, "reset", "-q", "--hard", "HEAD~1")
        out = self._run("check")[1]
        self.assertIn("위키 사본의 버전을 알 수 없음", out)
        self.assertNotIn("뒤처짐", out)

    def test_change_that_no_copy_holds_leaves_it_current(self):
        self._copied()
        (self.repo / "README.md").write_text("y\n", encoding="utf-8")
        git(self.repo, "commit", "-q", "-am", "readme")
        self.assertEqual(self._run("check"), (0, "published\n"))

    def test_copy_of_an_unknown_version_is_said(self):
        top, app = self._copied()
        (app / copied.PLACE / copied.MARK).write_text('{"commit": "%s"}\n' % ("0" * 40), encoding="utf-8")
        self._commit(top)
        self.assertIn("위키 사본의 버전을 알 수 없음", self._run("check")[1])
        self._mark(top, app, "shop-2")  # released again, not merged yet
        self.assertEqual(self._run("check")[0], 0)

    def test_copy_is_the_owners_business_only(self):
        self._copied()
        self._new_page()
        (self.local / "owner.json").unlink()
        self.assertEqual(self._run("check"), (0, "published\n"))
        self.assertEqual(publish.lines(self.repo), [])


if __name__ == "__main__":
    unittest.main()
