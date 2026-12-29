import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import hook_prompt
from fwlib.repo import resolve

# Git refuses to track paths with a `.git` component, so the repo tree is built
# in a temp dir: `.git` dirs at each repo root, and a worktree marker FILE.
#   front        a project in apps/shop (key acme-shop); apps/blog has none
#   group/notes  a single-app repository (key acme-notes), the project file at its root
#   solo         no project at all
_TMP = None
REPOS = None
LISTED = None


def _project(folder, data):
    (folder / ".claude").mkdir(parents=True)
    (folder / ".claude" / "fw-project.json").write_text(json.dumps(data), encoding="utf-8")


def setUpModule():
    global _TMP, REPOS, LISTED
    _TMP = tempfile.TemporaryDirectory()
    base = Path(_TMP.name).resolve()
    REPOS = base / "repos"
    for repo in ("front", "group/notes", "solo"):
        (REPOS / repo / ".git").mkdir(parents=True)
    worktree = REPOS / "front/.claude/worktrees/shop-1"
    worktree.mkdir(parents=True)
    (worktree / ".git").write_text("gitdir: ../../../.git/worktrees/shop-1\n", encoding="utf-8")
    _project(REPOS / "front/apps/shop", {"key": "acme-shop"})
    (REPOS / "front/apps/blog").mkdir(parents=True)
    _project(REPOS / "group/notes", {"key": "acme-notes"})
    (REPOS / "notarepo/sub").mkdir(parents=True)
    LISTED = base / "wiki" / "projects"
    (LISTED / "acme-desk").mkdir(parents=True)


def tearDownModule():
    _TMP.cleanup()


def _fields(r):
    return (r.repo_name, r.worktree, r.rel_path, r.key)


class ResolveTest(unittest.TestCase):
    def test_worktree_cwd(self):
        r = resolve(str(REPOS / "front/.claude/worktrees/shop-1/apps/shop/src"), REPOS)
        self.assertEqual(_fields(r), ("front", "shop-1", "apps/shop/src", "acme-shop"))
        self.assertEqual(r.repo_root, REPOS / "front")

    def test_worktree_root_cwd_uses_the_key_prefix(self):
        r = resolve(str(REPOS / "front/.claude/worktrees/shop-1"), REPOS)
        self.assertEqual(_fields(r), ("front", "shop-1", "", "acme"))

    def test_worktree_rule_needs_no_disk(self):
        r = resolve(str(REPOS / "front/.claude/worktrees/gone/apps/old"), REPOS)
        self.assertEqual(_fields(r), ("front", "gone", "apps/old", "acme-old"))
        r = resolve(str(REPOS / "front/.claude/worktrees/gone/apps/shop/src/pages"), REPOS)
        self.assertEqual(r.key, "acme-shop")

    def test_another_app_of_the_repository_takes_the_key_prefix(self):
        self.assertEqual(resolve(str(REPOS / "front/apps/blog"), REPOS).key, "acme-blog")

    def test_main_repo_root_key_drops_trailing_dash(self):
        r = resolve(str(REPOS / "front"), REPOS)
        self.assertEqual(_fields(r), ("front", None, "", "acme"))

    def test_repo_without_a_project_uses_dir_name_prefix(self):
        self.assertEqual(resolve(str(REPOS / "solo/apps/web/src"), REPOS).key, "solo-web")
        self.assertEqual(resolve(str(REPOS / "solo/lib"), REPOS).key, "solo")
        self.assertEqual(resolve(str(REPOS / "solo"), REPOS).key, "solo")

    def test_single_app_repo_has_one_key(self):
        for cwd in ("group/notes", "group/notes/src/pages", "group/notes/.claude/worktrees/pages"):
            self.assertEqual(resolve(str(REPOS / cwd), REPOS).key, "acme-notes")
        self.assertEqual(resolve(str(REPOS / "group/notes"), REPOS).repo_name, "group/notes")

    def test_projects_the_wiki_deploys_to_count_only_when_listed(self):
        """A checkout without the project file gets its key from the listed project of the same remote."""
        tools = REPOS.parent / "real" / "tools"
        (tools / "apps" / "desk" / "src").mkdir(parents=True)
        (tools / "apps" / "web").mkdir()
        for args in (["init", "-q"], ["remote", "add", "origin", "https://github.example.com/acme/tools.git"]):
            subprocess.run(["git", "-C", str(tools)] + args, check=True, capture_output=True)
        deployed = REPOS.parent / "real" / "tools-pages"
        (deployed / ".git").mkdir(parents=True)
        _project(deployed / "apps/desk", {"key": "acme-desk", "remote": "github.example.com/acme/tools"})
        (LISTED / "acme-desk" / "index.md").write_text(
            "---\ndeploy_root: %s\n---\n" % (deployed / "apps/desk"), encoding="utf-8")
        root = REPOS.parent / "real"
        self.assertEqual(resolve(str(tools / "apps/desk/src"), root).key, "tools-desk")  # not listed: the plain rule
        self.assertEqual(resolve(str(tools / "apps/desk/src"), root, LISTED).key, "acme-desk")
        self.assertEqual(resolve(str(tools / "apps/web"), root, LISTED).key, "acme-web")
        self.assertEqual(resolve(str(tools / ".claude/worktrees/desk-9/apps/desk"), root, LISTED).key, "acme-desk")
        self.assertEqual(resolve(str(tools), root, LISTED).key, "acme")

    def test_cwd_outside_repos_root_gives_misc(self):
        r = resolve("/Users/x/Library/Application Support/Claude/scratch", REPOS)
        self.assertEqual((r.repo_root, r.key), (None, "_misc"))

    def test_no_git_under_repos_root_gives_misc(self):
        r = resolve(str(REPOS / "notarepo/sub"), REPOS)
        self.assertEqual((r.repo_root, r.repo_name, r.worktree, r.rel_path, r.key),
                         (None, "", None, "", "_misc"))


class GoneRepositoryTest(unittest.TestCase):
    def test_a_repository_that_is_gone_keeps_the_key_of_its_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            gone = Path(tmp).resolve() / "repos" / "front"
            page = Path(tmp) / "projects" / "acme-shop"
            page.mkdir(parents=True)
            (page / "index.md").write_text("---\ndeploy_root: %s/.claude/worktrees/ai-context/apps/shop\n---\n" % gone,
                                           encoding="utf-8")
            old = str(gone / ".claude/worktrees/shop-1/apps/shop/src")
            self.assertEqual(resolve(old, gone.parent, Path(tmp) / "projects").key, "acme-shop")
            self.assertEqual(hook_prompt.key_for(old, Path(tmp)), "acme-shop")
            self.assertEqual(hook_prompt.key_for(str(gone / ".claude/worktrees/x/apps/blog"), Path(tmp)), "")


if __name__ == "__main__":
    unittest.main()
