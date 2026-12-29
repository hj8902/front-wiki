import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from fwlib import projects

FULL = {
    "key": "acme-shop",
    "remote": "github.example.com/acme/front",
    "branch_name": r"^(?:[a-z]{2,6}-\d+|release-[a-z0-9]+)$",
    "pr_base": "^release-",
    "pr_title": r"^\[[A-Za-z]{2,6}-\d+[^\]]*\]\s*\S",
    "work_skill": "acme-shop-feature",
    "review_before_push": True,
    "memory_dirs": ["-acme-front"],
    "slack_no_post": ["C0000000000"],
    "generated": [r"/src/api/[^/]+/types/"],
    "topics": ["결제", "배포·환경"],
    "fact_base": "origin/main",
    "plugins": {"acme-review@acme-plugins": "https://github.example.com/acme/plugins.git"},
}


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd)] + list(args), check=True, capture_output=True)


class ProjectsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(os.path.realpath(tmp.name))
        self.repo = self.tmp / "front"
        self.app = self.repo / "apps" / "shop"
        (self.app / "src").mkdir(parents=True)
        git(self.repo, "init", "-q")
        git(self.repo, "remote", "add", "origin", "https://github.example.com/Acme/front.git")

    def _write(self, folder, data):
        (folder / ".claude").mkdir(parents=True, exist_ok=True)
        text = data if isinstance(data, str) else json.dumps(data)
        (folder / ".claude" / "fw-project.json").write_text(text, encoding="utf-8")

    def test_load_reads_every_field(self):
        self._write(self.app, FULL)
        found = projects.load(self.app / ".claude" / "fw-project.json")
        self.assertEqual((found.key, found.remote, found.work_skill), ("acme-shop", FULL["remote"], "acme-shop-feature"))
        self.assertEqual(found.folder, self.app)
        self.assertTrue(found.review_before_push)
        self.assertEqual((found.memory_dirs, found.slack_no_post), (("-acme-front",), ("C0000000000",)))

        self.assertEqual((found.generated, found.topics, found.fact_base),
                         ((r"/src/api/[^/]+/types/",), ("결제", "배포·환경"), "origin/main"))
        self.assertEqual(found.plugins, tuple(FULL["plugins"].items()))

    def test_topic_order_is_empty_without_a_usable_file(self):
        self.assertEqual((projects.topic_order(self.app), projects.topic_order("")), ((), ()))
        self._write(self.app, {"key": "acme-shop", "topics": ["결제"]})
        self.assertEqual(projects.topic_order(str(self.app)), ("결제",))
        self._write(self.app, {"key": "acme-shop", "topics": ["결제"], "generated": ["("]})
        self.assertEqual(projects.topic_order(self.app), ())

    def test_missing_fields_mean_no_check(self):
        self._write(self.app, {"key": "acme-shop"})
        found = projects.load(self.app / ".claude" / "fw-project.json")
        self.assertEqual((found.branch_name, found.pr_base, found.pr_title, found.work_skill), ("", "", "", ""))
        self.assertFalse(found.review_before_push)
        self.assertTrue(found.branch_ok("anything"))
        self.assertTrue(found.base_ok(None))
        self.assertTrue(found.title_ok("anything"))

    def test_patterns_decide(self):
        self._write(self.app, FULL)
        found = projects.load(self.app / ".claude" / "fw-project.json")
        self.assertTrue(found.branch_ok("shop-12"))
        self.assertTrue(found.branch_ok("SHOP-12"))
        self.assertFalse(found.branch_ok("feature/x"))
        self.assertTrue(found.base_ok("release-ab12"))
        self.assertFalse(found.base_ok("main"))
        self.assertFalse(found.base_ok(None))  # a required base that is not given
        self.assertTrue(found.title_ok("[SHOP-1] 장바구니를 고친다"))
        self.assertFalse(found.title_ok("fix(shop): cart"))

    def test_bad_files_raise(self):
        for data in ("{not json", "[]", {"remote": "x"}, {"key": ""}, dict(FULL, branch_name="("),
                     dict(FULL, memory_dirs="-acme"), dict(FULL, review_before_push="yes"),
                     dict(FULL, plugins=["acme-review@acme-plugins"]), dict(FULL, plugins={"acme-review": "x"}),
                     dict(FULL, plugins={"--help@acme": "https://github.example.com/acme/plugins.git"}),
                     dict(FULL, plugins={"acme-review@acme-plugins": "--upload-pack=x"})):
            self._write(self.app, data)
            with self.assertRaises(projects.ConfigError, msg=repr(data)):
                projects.load(self.app / ".claude" / "fw-project.json")

    def test_remote_spellings_normalize(self):
        want = "github.example.com/acme/front"
        for url in ("https://github.example.com/Acme/front.git", "git@github.example.com:acme/front.git",
                    "ssh://git@github.example.com/acme/front", "https://user@github.example.com/acme/front/",
                    "github.example.com/acme/front"):
            self.assertEqual(projects.normalize_remote(url), want, url)
        self.assertEqual(projects.normalize_remote(""), "")
        self.assertEqual(projects.remote_of(self.app / "src"), want)
        self.assertEqual(projects.remote_of(self.tmp), "")

    def test_inside_walks_up_to_the_app(self):
        self._write(self.app, FULL)
        self.assertEqual([p.key for p in projects.inside(self.app / "src")], ["acme-shop"])
        self.assertEqual([p.key for p in projects.inside(self.app)], ["acme-shop"])

    def test_inside_from_repo_root_finds_every_app(self):
        self._write(self.app, FULL)
        other = self.repo / "apps" / "blog"
        self._write(other, {"key": "acme-blog"})
        (self.repo / "apps" / "plain").mkdir()
        self.assertEqual([p.key for p in projects.inside(self.repo)], ["acme-blog", "acme-shop"])
        self.assertEqual([p.key for p in projects.inside(self.repo / "apps")], ["acme-blog", "acme-shop"])

    def test_inside_single_app_repo(self):
        self._write(self.repo, {"key": "acme-front"})
        self.assertEqual([p.key for p in projects.inside(self.repo / "apps" / "shop" / "src")], ["acme-front"])

    def test_inside_stops_at_the_repo(self):
        self._write(self.tmp, {"key": "outer"})  # above the repo: not this repo's file
        self.assertEqual(projects.inside(self.app), [])
        self.assertEqual(projects.inside("/no-such-folder-for-this-test/deep"), [])

    def test_inside_skips_a_broken_file(self):
        self._write(self.app, "{broken")
        self._write(self.repo / "apps" / "blog", {"key": "acme-blog"})
        self.assertEqual([p.key for p in projects.inside(self.repo)], ["acme-blog"])

    def _known(self, key, deploy_root):
        folder = self.tmp / "front-wiki" / "projects" / key
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.md").write_text("---\ndeploy_root: %s\n---\n" % deploy_root, encoding="utf-8")
        return self.tmp / "front-wiki" / "projects"

    def test_known_reads_deploy_roots(self):
        deployed = self.tmp / "elsewhere" / "apps" / "shop"
        self._write(deployed, FULL)
        listed = self._known("acme-shop", deployed)
        self._known("acme-none", self.tmp / "missing")
        (listed / "acme-bare").mkdir()
        self.assertEqual([p.key for p in projects.known(listed)], ["acme-shop"])
        self.assertEqual(projects.known(self.tmp / "no-such-dir"), [])

    def test_for_folder_prefers_the_file_in_the_tree(self):
        self._write(self.app, dict(FULL, work_skill="from-tree"))
        deployed = self.tmp / "elsewhere"
        self._write(deployed, dict(FULL, work_skill="from-known"))
        listed = self._known("acme-shop", deployed)
        self.assertEqual([p.work_skill for p in projects.for_folder(self.app, listed)], ["from-tree"])

    def test_for_folder_falls_back_to_known_by_remote(self):
        """A checkout cut before the file reached its base branch still gets the checks."""
        deployed = self.tmp / "elsewhere"
        self._write(deployed, FULL)
        other = self.tmp / "other"
        self._write(other, dict(FULL, key="acme-other", remote="github.example.com/acme/other"))
        listed = self._known("acme-shop", deployed)
        self._known("acme-other", other)
        self.assertEqual([p.key for p in projects.for_folder(self.app / "src", listed)], ["acme-shop"])
        self.assertEqual(projects.for_folder(self.tmp, listed), [])  # no repo, no remote: nothing applies

    def test_for_folder_without_projects_dir(self):
        self.assertEqual(projects.for_folder(self.app, None), [])

    def test_prefix_of_is_the_path_below_the_repository_root(self):
        self.assertEqual(projects.prefix_of(self.app / "src"), "apps/shop/src/")
        self.assertEqual(projects.prefix_of(self.repo), "")
        self.assertIsNone(projects.prefix_of(self.tmp))
        self.assertIsNone(projects.prefix_of(self.tmp / "no-such-dir"))

    def test_for_path_keeps_the_projects_whose_app_holds_the_folder(self):
        self._write(self.app, FULL)
        (self.repo / "apps" / "blog" / "src").mkdir(parents=True)
        self.assertEqual([p.key for p in projects.for_path(self.app / "src")], ["acme-shop"])
        self.assertEqual(projects.for_path(self.repo), [])               # the root is no app
        self.assertEqual(projects.for_path(self.repo / "apps" / "blog" / "src"), [])  # another app
        self.assertEqual(projects.for_path(self.tmp), [])

    def test_for_path_matches_a_known_project_by_the_same_app_path(self):
        """The file sits in another checkout of the repository: the app path decides, not the folder."""
        deployed = self.tmp / "elsewhere"
        (deployed / "apps" / "shop").mkdir(parents=True)
        git(deployed, "init", "-q")
        self._write(deployed / "apps" / "shop", FULL)
        (self.repo / "apps" / "blog").mkdir(parents=True)
        listed = self._known("acme-shop", deployed / "apps" / "shop")
        self.assertEqual([p.key for p in projects.for_path(self.app / "src", listed)], ["acme-shop"])
        self.assertEqual(projects.for_path(self.repo / "apps" / "blog", listed), [])
        self.assertEqual(projects.for_path(self.repo, listed), [])

    def test_for_path_single_app_repository_matches_everywhere(self):
        self._write(self.repo, {"key": "acme-front"})
        self.assertEqual([p.key for p in projects.for_path(self.app / "src")], ["acme-front"])
        self.assertEqual([p.key for p in projects.for_path(self.repo)], ["acme-front"])


if __name__ == "__main__":
    unittest.main()
