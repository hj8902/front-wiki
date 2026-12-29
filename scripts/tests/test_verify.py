import datetime
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from fwlib import frontmatter, verify


class RefsTest(unittest.TestCase):
    def test_keeps_paths_and_known_bare_files_only(self):
        body = ("본다 `src/utils/a.ts`와 `AGENTS.md`, `src/routes/api/core/coupons*`, `.github/workflows/x.yml`.\n"
                "아니다 `response.data`, `flow.events`, `prev_event_type=HOME_MAIN`, `src/<도메인>/x.ts`, "
                "`https://a.b/c`, `go('loading')`, `/booking/start`, `src/utils/a.ts`.")
        self.assertEqual(verify.refs(body), ["src/utils/a.ts", "AGENTS.md", "src/routes/api/core/coupons*",
                                             ".github/workflows/x.yml"])

    def test_touched_tries_app_folder_then_repo_root_and_matches_folders_and_globs(self):
        files = {"apps/x/src/a.ts", "apps/x/src/dir/b.ts", "apps/x/src/r/coupons.agree.ts",
                 ".github/w.yml", "src/a.ts"}
        body = "`src/a.ts` `src/dir/` `src/r/coupons*` `.github/w.yml` `src/none.ts`"
        self.assertEqual(verify.touched(body, "apps/x/", files, set(files)),
                         [".github/w.yml", "apps/x/src/a.ts", "apps/x/src/dir/b.ts",
                          "apps/x/src/r/coupons.agree.ts"])  # root `src/a.ts` is not the app's
        self.assertEqual(verify.touched(body, "apps/x/", files, {"apps/x/src/other.ts"}), [])


class RecheckTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.repo = base / "repo"
        self.root = self.repo / "apps" / "x"
        self.projects = base / "projects"
        self.local = base / "_local"
        (self.root / "src").mkdir(parents=True)
        (self.projects / "k").mkdir(parents=True)
        (self.projects / "k" / "index.md").write_text(
            "---\nkey: k\ndeploy_root: %s\n---\n# k\n" % self.root, encoding="utf-8")
        self._git("init", "-q")
        self._file("src/a.ts", "1")
        self._file("src/b.ts", "1")
        self.first = self._commit("first")

    def _git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t",
                               "-c", "commit.gpgsign=false"] + list(args), check=True,
                              stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()

    def _file(self, rel, text):
        (self.root / rel).write_text(text, encoding="utf-8")

    def _commit(self, message):
        self._git("add", "-A")
        self._git("commit", "-q", "-m", message)
        return self._git("rev-parse", "HEAD")

    def _page(self, slug, body, status="approved", deployed=None):
        meta = {"type": "fact", "status": status, "title": slug}
        (self.projects / "k" / ("%s.md" % slug)).write_text(frontmatter.dump(meta, body), encoding="utf-8")
        if deployed is not None:
            doc = self.root / "docs" / "ai-context" / "fact" / ("%s.md" % slug)
            doc.parent.mkdir(parents=True, exist_ok=True)
            doc.write_text(frontmatter.dump(meta, deployed), encoding="utf-8")

    def _recheck(self):
        return verify.recheck("k", self.projects, self.local, ref="HEAD")

    def test_off_until_something_is_marked_then_lists_never_and_changed(self):
        self._page("a", "# a\n\n`src/a.ts`를 본다.\n")
        self._page("b", "", deployed="# b\n\n`src/b.ts`를 본다.\n")   # body comes from the deployed doc
        self._page("c", "# c\n\n코드 밖 사실.\n")
        self._page("old", "# old\n\n`src/a.ts`\n", status="deprecated")
        self.assertIsNone(self._recheck())
        done = verify.mark("k", self.projects, self.local, ["a", "b"], ref="HEAD",
                           today=datetime.date(2026, 11, 19))
        self.assertEqual(done, ["a", "b"])
        ledger = json.loads((self.local / "verify" / "k.json").read_text(encoding="utf-8"))
        self.assertEqual(ledger["a"], {"commit": self.first, "date": "2026-11-19"})
        self.assertEqual(self._recheck(), [("c", verify.NEVER)])
        self._file("src/b.ts", "2")
        self._commit("change b")
        self.assertEqual(self._recheck(), [("b", "changed: apps/x/src/b.ts"), ("c", verify.NEVER)])
        verify.mark("k", self.projects, self.local, None, ref="HEAD")   # all approved pages
        self.assertEqual(self._recheck(), [])

    def test_unknown_slug_and_unknown_commit(self):
        self._page("a", "# a\n\n`src/a.ts`\n")
        with self.assertRaises(ValueError):
            verify.mark("k", self.projects, self.local, ["nope"], ref="HEAD")
        verify.mark("k", self.projects, self.local, ["a"], commit="0" * 40)
        self.assertEqual(self._recheck(), [("a", "unknown commit 000000000")])
        with self.assertRaises(ValueError):
            verify.recheck("zzz", self.projects, self.local)


if __name__ == "__main__":
    unittest.main()


class SummaryAndLinksTest(unittest.TestCase):
    def test_summary_ends_at_a_real_sentence_end_and_never_inside_a_code_span(self):
        from fwlib import docs
        self.assertEqual(docs.summary("# t\n\n## 요지\n`_app.page.*` 라우트는 밖에 있다. 둘째.\n"),
                         "`_app.page.*` 라우트는 밖에 있다.")
        self.assertEqual(docs.summary("# t\n\n## 요지\nv1.5부터 쓴다. 둘째.\n"), "v1.5부터 쓴다.")
        long = "# t\n\n## 요지\n" + "가나다 " * 18 + "`acme.isAvailable` 조회가 true면 전용 플로우로 보낸다.\n"
        out = docs.summary(long)
        self.assertLessEqual(len(out), docs.SUMMARY_MAX)
        self.assertTrue(out.endswith("…"))
        self.assertEqual(out.count("`") % 2, 0)

    def test_dangling_links_lists_targets_that_are_not_deployed_pages_of_the_key(self):
        from fwlib import sync
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        root, project = base / "app", base / "projects" / "k"
        (root / "docs" / "ai-context" / "fact").mkdir(parents=True)
        project.mkdir(parents=True)
        (project / "index.md").write_text("---\nkey: k\ndeploy_root: %s\n---\n# k\n" % root, encoding="utf-8")
        for slug, body in (("a", "# a\n\n## 관련\n- [[b]]\n- [[fact/b]]\n- [[global-page]]\n- [[c]]\n"), ("b", "# b\n")):
            meta = {"type": "fact", "status": "approved", "title": slug}
            (project / ("%s.md" % slug)).write_text(frontmatter.dump(meta, ""), encoding="utf-8")
            (root / "docs" / "ai-context" / "fact" / ("%s.md" % slug)).write_text(
                frontmatter.dump(meta, body), encoding="utf-8")
        (project / "c.md").write_text(frontmatter.dump(
            {"type": "fact", "status": "approved-undeployed", "title": "c"}, ""), encoding="utf-8")
        self.assertEqual(sync.dangling_links("k", base / "projects"), ["a: [[global-page]]", "a: [[c]]"])
