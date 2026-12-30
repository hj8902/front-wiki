"""Two machines, one project repository: `sync.py --key K --pull`, `connect.py`, and what an
approval, a digest and a commit may do on a machine that is not the wiki owner's."""
import io
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import candidates as cand_cli
import connect
import extract
import hook_prompt
import leaks as leaks_cli
import sync as sync_cli
from fwlib import candidates, frontmatter, incoming, pipeline, publish, report

APP = "apps/shop"
BODY = "# %s\n\n## 요지\n%s\n\n## 왜\n이유다.\n\n## 적용\n- 이렇게 한다.\n"


def git(cwd, *args):
    done = subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.com",
                           "-c", "commit.gpgsign=false"] + list(args), capture_output=True, text=True)
    if done.returncode:
        raise AssertionError("git %s: %s" % (args, done.stderr))
    return done.stdout.strip()


class Machine:
    """One person's computer: a clone of the company repository and a front-wiki folder."""

    def __init__(self, tmp, name, remote, owner=False):
        self.home = tmp / name
        self.repos, self.wiki = self.home / "repos", self.home / "front-wiki" / "wiki"
        self.projects, self.local = self.wiki.parent / "projects", self.wiki.parent / "_local"
        self.repos.mkdir(parents=True)
        self.wiki.mkdir(parents=True)
        self.local.mkdir()
        if owner:
            (self.local / "owner.json").write_text('{"emails": ["owner@example.com"]}', encoding="utf-8")
        git(self.repos, "clone", "-q", str(remote), "company")
        for name, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            git(self.repos / "company", "config", name, value)
        self.tree = self.repos / "company" / ".claude" / "worktrees" / "ai-context"
        self.root = self.tree / APP

    def run(self, main, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue() + err.getvalue()

    def connect(self, apply=True):
        return self.run(connect.main, "--repos", str(self.repos), "--projects-dir", str(self.projects),
                        "--local-dir", str(self.local), *(["--apply"] if apply else []))

    def pull(self, apply=True):
        code, out = self.run(sync_cli.main, "--key", "acme-shop", "--pull", "--local-dir", str(self.local),
                             "--wiki-dir", str(self.wiki), "--projects-dir", str(self.projects),
                             "--claude-dir", str(self.home / "claude"), *(["--apply"] if apply else []))
        return code, out

    def check(self):
        return self.run(sync_cli.main, "--key", "acme-shop", "--local-dir", str(self.local), "--wiki-dir",
                        str(self.wiki), "--projects-dir", str(self.projects), "--claude-dir",
                        str(self.home / "claude"))

    def bundle(self, slug, status="review", **more):
        cid = "c-20261229-" + slug
        candidates.save(self.local, dict({
            "id": cid, "status": status, "layer": "projects", "type": "fact", "key": "acme-shop",
            "title": slug, "topic": "쿠폰", "proposed": "x", "scope": {"paths": [], "tasks": []},
            "always": False, "pre_read": False, "line": None, "managed_by": None,
            "evidence": [{"uuid": "u-" + slug, "source": "raw", "root_session": "r", "date": "2026-12-29"}],
            "created": "2026-12-29", "updated": "2026-12-29"}, **more))
        return cid

    def approve(self, slug, text, new=True, **more):
        cid = "c-20261229-" + slug
        if new:
            self.bundle(slug, **more)
        body = self.local / "bodies" / (cid + ".md")
        body.parent.mkdir(exist_ok=True)
        body.write_text(BODY % (slug, text), encoding="utf-8")
        return self.approve_as_is(cid)

    def approve_as_is(self, cid):
        head = git(self.tree, "rev-parse", "origin/main")
        return self.run(cand_cli.main, "approve", cid, "--body", str(self.local / "bodies" / (cid + ".md")),
                        "--checked", head, "--local-dir", str(self.local), "--wiki-dir", str(self.wiki),
                        "--projects-dir", str(self.projects), "--claude-dir", str(self.home / "claude"))

    def publish(self, branch):
        git(self.tree, "add", "-A", APP)
        git(self.tree, "commit", "-q", "-m", "docs")
        git(self.tree, "push", "-q", "-f", "origin", "HEAD:refs/heads/" + branch)

    def doc(self, slug, type_="fact"):
        return self.root / "docs" / "ai-context" / type_ / (slug + ".md")

    def record(self, slug):
        path = self.projects / "acme-shop" / (slug + ".md")
        return frontmatter.parse(path.read_text(encoding="utf-8"))[0] if path.exists() else None

    def index(self):
        return (self.root / "docs" / "ai-context" / "index.md").read_text(encoding="utf-8")


class TwoMachines(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))
        self.remote = self.tmp / "company.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True)
        self.admin = self.tmp / "admin"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(self.admin)], check=True, capture_output=True)
        config = self.admin / APP / ".claude" / "fw-project.json"
        config.parent.mkdir(parents=True)
        (self.admin / APP / "src").mkdir()
        (self.admin / APP / "src" / "x.ts").write_text("x\n", encoding="utf-8")
        config.write_text(json.dumps({"key": "acme-shop", "topics": ["쿠폰"]}), encoding="utf-8")
        git(self.admin, "checkout", "-q", "-B", "main")
        git(self.admin, "add", ".")
        git(self.admin, "commit", "-q", "-m", "init")
        git(self.admin, "push", "-q", "origin", "main")
        self.prs = []  # what GitHub knows: (last commit of the PR, the commit it became)
        asked = mock.patch.object(incoming, "merged_prs", lambda _remote: list(self.prs))
        asked.start()
        self.addCleanup(asked.stop)
        self.a = Machine(self.tmp, "a", self.remote, owner=True)
        self.b = Machine(self.tmp, "b", self.remote)
        for machine in (self.a, self.b):
            code, out = machine.connect()
            self.assertEqual(code, 0, out)

    def merge(self, branch, squash=True, solve=False):
        """A person merges the PR of `branch` into main (`solve`: after solving its conflict on the branch)."""
        git(self.admin, "fetch", "-q", "origin")
        if solve:
            git(self.admin, "checkout", "-q", "-B", branch, "origin/" + branch)
            git(self.admin, "merge", "-q", "-X", "ours", "-m", "solved", "origin/main")
            git(self.admin, "push", "-q", "origin", branch)
            git(self.admin, "checkout", "-q", "main")
        git(self.admin, "merge", "-q", *(["--squash"] if squash else ["--no-ff", "-m", "m"]), "origin/" + branch)
        if squash:
            git(self.admin, "commit", "-q", "-m", branch)
        git(self.admin, "push", "-q", "origin", "main")
        self.prs.append((git(self.admin, "rev-parse", "origin/" + branch), git(self.admin, "rev-parse", "HEAD")))

    def shared(self, slug="base", text="처음 내용."):
        """A page both machines know and main has."""
        code, out = self.a.approve(slug, text)
        self.assertEqual(code, 0, out)
        self.a.publish("t-" + slug)
        self.merge("t-" + slug)
        for machine in (self.a, self.b):
            code, out = machine.pull()
            self.assertEqual(code, 0, out)

    def edit_main(self, change):
        git(self.admin, "pull", "-q", "origin", "main")
        change(self.admin / APP / "docs" / "ai-context")
        git(self.admin, "add", "-A")
        git(self.admin, "commit", "-q", "-m", "edit")
        git(self.admin, "push", "-q", "origin", "main")

    def clean(self, machine):
        code, out = machine.check()
        self.assertNotIn("blocked", out)
        self.assertNotIn("missing", out)
        self.assertEqual(report.drift(machine.local, machine.wiki, machine.projects), [])
        self.assertEqual(machine.pull(apply=False)[1].splitlines()[0], "nothing to do")

    def test_new_and_changed_pages_reach_the_other_machine(self):
        self.shared()
        self.assertEqual(self.b.record("base")["title"], "base")
        self.assertIn("[[fact/base]]", self.b.index())
        code, out = self.b.approve("from-b", "비개발자가 쌓은 사실.")  # b has no owner.json
        self.assertEqual(code, 0, out)
        self.b.publish("t-2")
        self.merge("t-2")
        code, out = self.a.pull(apply=False)
        self.assertIn("taken from-b", out)
        self.assertIsNone(self.a.record("from-b"))  # a dry run writes nothing
        code, out = self.a.pull()
        self.assertEqual(code, 0, out)
        self.assertIn("비개발자가 쌓은 사실.", self.a.doc("from-b").read_text(encoding="utf-8"))
        self.assertIn("[[fact/from-b]]", self.a.index())
        self.assertIn("[[fact/base]]", self.a.index())
        self.clean(self.a)

    def test_change_on_main_replaces_an_untouched_page_and_its_body_file(self):
        self.shared()
        self.edit_main(lambda d: (d / "fact" / "base.md").write_text(
            (d / "fact" / "base.md").read_text(encoding="utf-8").replace("처음 내용.", "바뀐 내용.")
            .replace("title: base", "title: 새 제목"), encoding="utf-8"))
        self.a.approve("mine", "아직 안 올린 것.")  # uncommitted work of ours stays
        code, out = self.a.pull()
        self.assertEqual(code, 0, out)
        self.assertIn("바뀐 내용.", self.a.doc("base").read_text(encoding="utf-8"))
        self.assertIn("바뀐 내용.", (self.a.local / "bodies" / "c-20261229-base.md").read_text(encoding="utf-8"))
        self.assertEqual(candidates.load(self.a.local, "c-20261229-base")["title"], "새 제목")
        self.assertIn("아직 안 올린 것.", self.a.doc("mine").read_text(encoding="utf-8"))
        self.assertIn("[[fact/mine]]", self.a.index())
        self.clean(self.a)

    def test_page_deleted_on_main_is_not_brought_back(self):
        self.shared()
        self.edit_main(lambda d: (d / "fact" / "base.md").unlink())
        code, out = self.a.pull()
        self.assertEqual(code, 0, out)
        self.assertIn("retired base", out)
        self.assertFalse(self.a.doc("base").exists())
        self.assertEqual(self.a.record("base")["status"], "deprecated")
        self.assertEqual(candidates.load(self.a.local, "c-20261229-base")["status"], "rejected")
        self.assertNotIn("base", self.a.index())
        self.a.approve("later", "다른 쪽.")
        self.assertFalse(self.a.doc("base").exists())
        self.assertNotIn("[[fact/base]]", self.a.index())
        self.clean(self.a)

    def test_same_page_changed_on_both_sides_waits_for_a_merged_body(self):
        self.shared()
        self.assertEqual(self.a.approve("base", "A가 고친 내용.", new=False)[0], 0)
        self.edit_main(lambda d: (d / "fact" / "base.md").write_text(
            (d / "fact" / "base.md").read_text(encoding="utf-8").replace("처음 내용.", "B가 고친 내용."),
            encoding="utf-8"))
        code, out = self.a.pull()
        self.assertEqual(code, 2)
        self.assertIn("conflict base", out)
        self.assertIn("A가 고친 내용.", self.a.doc("base").read_text(encoding="utf-8"))  # nothing overwritten
        theirs = self.a.local / "incoming" / "acme-shop" / "base.md"
        self.assertIn("B가 고친 내용.", theirs.read_text(encoding="utf-8"))
        cid = "c-20261229-base"
        self.assertEqual(candidates.load(self.a.local, cid)["status"], "review")
        self.assertEqual(publish.conflicts(self.a.local, "acme-shop"), [cid])
        left = publish.targets(self.a.wiki.parent, self.a.projects)
        self.assertIn(cid, " ".join(next(t for t in left if t["name"] == "acme-shop")["issues"]))
        code, out = self.a.approve_as_is(cid)  # the body from before the change
        self.assertEqual(code, 2)
        self.assertIn("main changed this page", out)
        time.sleep(0.02)
        self.assertEqual(self.a.approve("base", "A와 B를 합친 내용.", new=False)[0], 0)
        self.assertEqual(publish.conflicts(self.a.local, "acme-shop"), [])
        self.clean(self.a)  # the same change of main is not reported twice
        self.a.publish("t-3")
        code, out = self.a.pull()
        self.assertEqual(code, 0, out)

    def test_open_bundle_about_a_changed_page_is_flagged(self):
        self.shared()
        cid = self.b.bundle("base", reapprove=True)
        self.edit_main(lambda d: (d / "fact" / "base.md").write_text(
            (d / "fact" / "base.md").read_text(encoding="utf-8").replace("처음 내용.", "바뀐 내용."), encoding="utf-8"))
        code, out = self.b.pull()
        self.assertEqual(code, 0, out)
        self.assertIn("overlap " + cid, out)
        self.assertIn("바뀐 내용.", self.b.doc("base").read_text(encoding="utf-8"))
        self.assertTrue(candidates.load(self.b.local, cid)["main_changed"])

    def test_our_older_version_arriving_on_main_does_not_undo_the_newer_one(self):
        for squash in (True, False):
            slug = "ours-%s" % str(squash).lower()
            self.a.approve(slug, "첫 판.")
            self.a.publish("t-" + slug)
            self.a.approve(slug, "둘째 판.", new=False)
            self.merge("t-" + slug, squash)
            code, out = self.a.pull()
            self.assertEqual(code, 0, out)
            self.assertIn("둘째 판.", self.a.doc(slug).read_text(encoding="utf-8"))
            self.a.publish("t2-" + slug)
            self.assertEqual(self.a.pull()[0], 0)
            git(self.admin, "fetch", "-q", "origin")
            git(self.admin, "merge", "-q", "--no-ff", "-X", "theirs", "-m", "m", "origin/t2-" + slug)
            git(self.admin, "push", "-q", "origin", "main")
            self.assertEqual(self.a.pull()[0], 0)

    def test_a_line_undone_on_main_after_our_squash_stays_undone(self):
        self.shared()
        folder = self.a.doc("base").parent
        lines = ["%d번째 줄" % n for n in range(1, 31)]
        self.edit_main(lambda docs: (docs / "fact" / "lines.txt").write_text("\n".join(lines), encoding="utf-8"))
        self.a.pull()
        ours = list(lines)
        ours[2], ours[24] = "우리 3", "우리 25"
        mine = folder / "lines.txt"
        mine.write_text("\n".join(ours), encoding="utf-8")
        self.a.publish("t-lines")
        self.merge("t-lines")
        ours[24], ours[9] = lines[24], "동료 10"
        self.edit_main(lambda docs: (docs / "fact" / "lines.txt").write_text("\n".join(ours), encoding="utf-8"))
        self.a.pull()
        self.assertEqual(mine.read_text(encoding="utf-8"), "\n".join(ours))
        self.assertEqual(git(self.a.tree, "status", "--porcelain"), "")
        self.assertEqual(git(self.a.tree, "diff", "origin/main", "--", APP), "")

    def commit_text(self, text, name="note.txt"):
        path = self.a.doc("base").parent / name
        path.write_text(text, encoding="utf-8")
        git(self.a.tree, "add", "-A", APP)
        git(self.a.tree, "commit", "-q", "-m", text)
        return path

    def left(self):
        found = publish.targets(self.a.wiki.parent, self.a.projects, local_dir=self.a.local)
        return next(t["unpushed"] for t in found if t["name"] == "acme-shop")

    def test_a_change_undone_inside_one_pr_does_not_hold_the_branch(self):
        self.shared()
        self.edit_main(lambda docs: (docs / "fact" / "note.txt").write_text("3", encoding="utf-8"))
        self.a.pull()
        self.commit_text("5")
        note = self.commit_text("3")
        self.commit_text("1", "other.txt")
        git(self.a.tree, "push", "-q", "origin", "HEAD:refs/heads/t-one")
        self.merge("t-one")
        self.edit_main(lambda docs: (docs / "fact" / "note.txt").write_text("9", encoding="utf-8"))
        self.assertEqual(self.a.pull()[0], 0)
        self.assertEqual(note.read_text(encoding="utf-8"), "9")
        self.assertEqual(git(self.a.tree, "rev-list", "--count", "HEAD..origin/main"), "0")
        self.assertEqual(git(self.a.tree, "status", "--porcelain"), "")
        self.assertEqual(self.left(), 0)

    def test_a_change_put_back_after_two_prs_is_kept(self):
        self.shared()
        for text in "57":
            self.commit_text(text)
            git(self.a.tree, "push", "-q", "-f", "origin", "HEAD:refs/heads/t-" + text)
            self.merge("t-" + text, solve=text == "7")
        note = self.commit_text("5")
        for _ in range(2):
            self.assertEqual(self.a.pull()[0], 0)
            self.assertEqual(note.read_text(encoding="utf-8"), "5")
        self.assertGreater(self.left(), 0)
        git(self.a.tree, "push", "-q", "-f", "origin", "HEAD:refs/heads/t-back")

    def test_a_change_undone_by_somebody_after_two_prs_is_followed(self):
        self.shared()
        for text in "57":
            note = self.commit_text(text)
            git(self.a.tree, "push", "-q", "-f", "origin", "HEAD:refs/heads/t-" + text)
            self.merge("t-" + text, solve=text == "7")
        self.edit_main(lambda docs: (docs / "fact" / "note.txt").write_text("5", encoding="utf-8"))
        self.assertEqual(self.a.pull()[0], 0)
        self.assertEqual(note.read_text(encoding="utf-8"), "5")
        self.assertEqual(self.left(), 0)

    def test_no_answer_from_github_stops_the_pull_and_writes_nothing(self):
        self.shared()
        note = self.commit_text("5")
        self.edit_main(lambda docs: (docs / "fact" / "base.md").write_text("main", encoding="utf-8"))
        head, synced = git(self.a.tree, "rev-parse", "HEAD"), (self.a.local / "synced.json").read_text()

        def silent(_remote):
            raise incoming.GitError("gh auth login")
        with mock.patch.object(incoming, "merged_prs", silent):
            code, out = self.a.pull()
        self.assertEqual(code, 2)
        self.assertIn("gh auth login", out)
        self.assertEqual((git(self.a.tree, "rev-parse", "HEAD"), (self.a.local / "synced.json").read_text()), (head, synced))
        self.assertEqual(note.read_text(encoding="utf-8"), "5")

    def test_a_file_in_the_way_does_not_stop_the_pull(self):
        self.shared()
        head = git(self.a.tree, "rev-parse", "HEAD")
        self.edit_main(lambda docs: (docs / "fact" / "new.txt").write_text("main", encoding="utf-8"))
        mine = self.a.doc("base").parent / "new.txt"
        mine.write_text("mine", encoding="utf-8")
        self.a.pull()
        self.assertEqual(mine.read_text(encoding="utf-8"), "mine")
        self.assertEqual(git(self.a.tree, "rev-parse", "HEAD"), head)

    def test_a_file_removed_after_our_squash_is_still_to_be_sent(self):
        self.shared()
        gone = self.a.doc("base").parent / "gone.txt"
        gone.write_text("x", encoding="utf-8")
        self.a.publish("t-gone")
        self.merge("t-gone")
        git(self.a.tree, "fetch", "-q")
        self.assertTrue(incoming.landed(self.a.tree, "origin/main", [APP]))
        gone.unlink()
        git(self.a.tree, "commit", "-qam", "gone")
        self.assertFalse(incoming.landed(self.a.tree, "origin/main", [APP]))
        git(self.admin, "rm", "-q", APP + "/docs/ai-context/fact/gone.txt")
        git(self.admin, "commit", "-qm", "gone")
        git(self.admin, "push", "-q", "origin", "main")
        git(self.a.tree, "fetch", "-q")
        self.assertTrue(incoming.landed(self.a.tree, "origin/main", [APP]))

    def test_two_open_prs_that_meet_in_the_index_are_solved_as_the_skill_says(self):
        self.shared()
        for machine, slug in ((self.a, "one"), (self.b, "two")):
            self.assertEqual(machine.approve(slug, "내용 %s." % slug)[0], 0)
            machine.publish("t-" + slug)
        self.merge("t-one")
        git(self.admin, "fetch", "-q", "origin")
        tried = subprocess.run(["git", "-C", str(self.admin), "merge-tree", "--write-tree", "origin/main",
                                "origin/t-two"], capture_output=True)
        self.assertEqual(tried.returncode, 1)  # the host shows a conflict
        self.assertEqual(self.b.pull()[0], 0)  # skills/wiki-publish, step 3
        git(self.b.tree, "add", "-A", APP)
        git(self.b.tree, "commit", "-q", "-m", "docs")
        git(self.b.tree, "merge", "-q", "-X", "ours", "origin/main")
        code, out = self.b.run(sync_cli.main, "--key", "acme-shop", "--apply", "--local-dir", str(self.b.local),
                               "--wiki-dir", str(self.b.wiki), "--projects-dir", str(self.b.projects),
                               "--claude-dir", str(self.b.home / "claude"))
        self.assertEqual(code, 0, out)
        if git(self.b.tree, "status", "--porcelain"):
            self.b.publish("t-two")
        else:
            git(self.b.tree, "push", "-q", "-f", "origin", "HEAD:refs/heads/t-two")
        self.merge("t-two")
        self.assertEqual(self.a.pull()[0], 0)
        for machine in (self.a, self.b):
            for slug in ("base", "one", "two"):
                self.assertEqual(machine.index().count("[[fact/%s]]" % slug), 1)

    def test_hand_edit_is_blocked_and_the_change_is_offered_again(self):
        self.shared()
        self.a.doc("base").write_text("손으로 고침\n", encoding="utf-8")
        self.edit_main(lambda d: (d / "fact" / "base.md").write_text(
            (d / "fact" / "base.md").read_text(encoding="utf-8").replace("처음", "바뀐"), encoding="utf-8"))
        for _ in range(2):
            code, out = self.a.pull()
            self.assertEqual(code, 2)
            self.assertIn("blocked base", out)
        self.assertEqual(self.a.doc("base").read_text(encoding="utf-8"), "손으로 고침\n")

    def test_rules_file_and_doc_travel_together(self):
        self.a.approve("scoped", "규칙이다.", type="rule", scope={"paths": ["src/**"], "tasks": []})
        self.a.publish("t-r")
        self.merge("t-r")
        code, out = self.b.pull()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.b.record("scoped")["primary_kind"], "rules")
        self.assertEqual(len(self.b.record("scoped")["deploy_path"]), 2)
        self.assertNotIn("blocked", self.b.check()[1])

    def test_unreachable_remote_stops_and_writes_nothing(self):
        self.shared()
        before = (self.a.local / "synced.json").read_text()
        shutil.move(str(self.remote), str(self.tmp / "gone"))
        code, out = self.a.pull()
        self.assertEqual(code, 2)
        self.assertIn("git fetch", out)
        self.assertEqual((self.a.local / "synced.json").read_text(), before)

    def test_connect_leaves_the_persons_checkout_alone_and_is_repeatable(self):
        self.shared()
        c = Machine(self.tmp, "c", self.remote)
        code, out = c.connect(apply=False)
        self.assertIn("connect  acme-shop", out)
        self.assertFalse(c.tree.exists())
        code, out = c.connect()
        self.assertEqual(code, 0, out)
        self.assertIn("pages=1", out)
        self.assertEqual(c.record("base")["status"], "approved")
        self.assertEqual(git(c.repos / "company", "status", "--porcelain"), "")
        self.assertIn("ok       acme-shop", c.connect()[1])
        self.clean(c)

    # --- a machine that is not the owner's ------------------------------------------------
    def test_wiki_page_is_not_approved_there(self):
        cid = "c-20261229-w"
        self.b.bundle("w", layer="wiki", type="judgment", key=None)
        (self.b.local / "bodies").mkdir(exist_ok=True)
        (self.b.local / "bodies" / (cid + ".md")).write_text(BODY % ("w", "판단."), encoding="utf-8")
        code, out = self.b.approve_as_is(cid)
        self.assertEqual(code, 2)
        self.assertIn("owner's machine only", out)
        self.assertEqual(list(self.b.wiki.rglob("*.md")), [])

    def test_commit_to_the_wiki_repository_is_refused_there(self):
        (self.b.local / "private-words.txt").write_text("", encoding="utf-8")
        (self.a.local / "private-words.txt").write_text("", encoding="utf-8")
        for machine, code in ((self.a, 0), (self.b, 1)):
            message = machine.local / "m"
            message.write_text("docs: x\n", encoding="utf-8")
            self.assertEqual(machine.run(leaks_cli.main, "--message", str(message), "--local-dir",
                                         str(machine.local))[0], code)

    def test_front_wiki_is_no_publish_target_there(self):
        for machine, names in ((self.a, ["front-wiki", "acme-shop"]), (self.b, ["acme-shop"])):
            git(machine.wiki.parent, "init", "-q")
            found = publish.targets(machine.wiki.parent, machine.projects)
            self.assertEqual([t["name"] for t in found], names)

    def test_queue_goes_from_done_to_digest_and_shows_in_the_project(self):
        for machine in (self.a, self.b):
            pipeline.add(machine.local, "ABC-1", "제목", key="acme-shop", on_main=True)
        company = str(self.b.repos / "company")
        self.assertIn("/wiki-digest", hook_prompt.pipeline_lines(company, self.b.wiki.parent))
        self.assertNotIn("gap-tally", hook_prompt.pipeline_lines(company, self.b.wiki.parent))
        self.assertEqual(hook_prompt.pipeline_lines(str(self.b.home), self.b.wiki.parent), "")
        self.assertEqual(hook_prompt.pipeline_lines(str(self.a.repos / "company"), self.a.wiki.parent), "")
        self.assertEqual(pipeline.digested(self.b.local, lambda: None), ["ABC-1"])
        self.assertEqual(pipeline.digested(self.a.local, lambda: None), [])

    def test_only_connected_projects_are_gathered_there(self):
        self.assertIsNone(extract.keys_for(self.a.local, False, self.a.projects))
        self.assertEqual(extract.keys_for(self.b.local, False, self.b.projects), ("acme-shop",))
        self.assertEqual(extract.keys_for(self.a.local, True, self.a.projects), ())

    # --- what may not enter a company repository ------------------------------------------
    def test_secret_or_personal_data_stops_a_project_approval(self):
        for text in ("토큰은 ghp_" + "a1" * 12 + " 이다.", "문의는 kim@" + "acme.co.kr 로 한다.",
                     "번호는 010-2345" + "-6789 이다."):
            code, out = self.a.approve("leaky", text)
            self.assertEqual(code, 2, text)
            self.assertIn("회사 레포에도 올리면 안 되는 것", out)
            self.assertFalse(self.a.doc("leaky").exists())
        code, out = self.a.approve("fine", "예시 번호는 010-1234" + "-5678, 서버는 10.0" + ".0.7 이다.")
        self.assertEqual(code, 0, out)

    def test_somebody_elses_branch_is_not_moved(self):
        git(self.b.tree, "checkout", "-q", "-b", "person-work")
        before = git(self.b.tree, "rev-parse", "HEAD")
        self.shared()
        self.assertEqual(git(self.b.tree, "rev-parse", "HEAD"), before)
        self.assertTrue(self.b.doc("base").exists())  # the pages still come

    def test_a_page_brought_back_on_main_is_taken(self):
        self.shared()
        text = self.a.doc("base").read_text(encoding="utf-8")
        self.edit_main(lambda d: (d / "fact" / "base.md").unlink())
        self.a.pull()
        self.edit_main(lambda d: (d / "fact" / "base.md").write_text(text, encoding="utf-8"))
        code, out = self.a.pull()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.a.record("base")["status"], "approved")
        self.clean(self.a)

    def test_the_copy_of_a_conflict_says_what_main_has(self):
        self.shared()
        self.a.approve("base", "A가 고친 내용.", new=False)
        self.edit_main(lambda d: (d / "fact" / "base.md").write_text(
            (d / "fact" / "base.md").read_text(encoding="utf-8").replace("처음 내용.", "B가 고친 내용.")
            .replace("status: approved", "status: draft"), encoding="utf-8"))
        self.a.pull()
        copy = (self.a.local / "incoming" / "acme-shop" / "base.md").read_text(encoding="utf-8")
        self.assertIn("B가 고친 내용.", copy)

    def test_a_file_that_is_not_utf8_leaves_the_others(self):
        self.shared()

        def change(docs):
            (docs / "fact" / "bad.md").write_bytes(b"---\ntitle: \xff\n---\n")
            page = docs / "fact" / "base.md"
            page.write_text(page.read_text(encoding="utf-8").replace("처음", "둘째"), encoding="utf-8")

        self.edit_main(change)
        code, out = self.b.pull()
        self.assertEqual(code, 0, out)
        self.assertIn("skipped bad", out)
        self.assertIn("둘째", self.b.doc("base").read_text(encoding="utf-8"))


class AskGithubTest(unittest.TestCase):
    def ask(self, remote, **answer):
        done = subprocess.CompletedProcess([], answer.pop("code", 0), answer.pop("out", "[]"), answer.pop("err", ""))
        with mock.patch.object(incoming.subprocess, "run", return_value=done, **answer) as run:
            return incoming.merged_prs(remote), run

    def test_the_projects_own_remote_comes_before_an_ssh_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            git(root, "init", "-q")
            git(root, "remote", "add", "origin", "git@github.com-work:acme/front.git")
            self.assertEqual(incoming._github(root, root), "github.com-work/acme/front")
            (root / ".claude").mkdir()
            (root / ".claude" / "fw-project.json").write_text(
                '{"key": "acme-shop", "remote": "https://github.com/acme/front"}', encoding="utf-8")
            self.assertEqual(incoming._github(root, root), "github.com/acme/front")

    def test_reads_the_merged_prs(self):
        found, run = self.ask("github.example.com/acme/front", out=json.dumps(
            [{"headRefOid": "a", "mergeCommit": {"oid": "b"}}, {"headRefOid": "c", "mergeCommit": None}]))
        self.assertEqual(found, [("a", "b"), ("c", "")])
        self.assertIn("github.example.com/acme/front", run.call_args[0][0])

    def test_a_folder_remote_is_not_asked(self):
        found, run = self.ask("/tmp/company")
        self.assertEqual(found, [])
        run.assert_not_called()

    def test_a_failure_says_how_to_log_in(self):
        for answer in ({"code": 4, "err": "expired"}, {"out": "?"}, {"side_effect": OSError("no gh")}):
            with self.assertRaisesRegex(incoming.GitError, "gh auth login --hostname github.example.com"):
                self.ask("github.example.com/acme/front", **answer)


if __name__ == "__main__":
    unittest.main()
