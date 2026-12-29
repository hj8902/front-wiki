import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import import_memory
from fwlib import frontmatter, rawout
from fwlib.state import State

FIXTURES = Path(__file__).resolve().parent / "fixtures"
FIXTURE_PROJECTS = FIXTURES / "memory"
FIXTURE_RULES = FIXTURES / "repos" / "acme" / "front" / ".claude" / "rules"
KEYS = {"-repo-a": "acme-shop"}


class ImportMemoryTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        # Work on a copy so the mtime test never touches the committed fixtures.
        self.projects = tmp / "projects"
        shutil.copytree(str(FIXTURE_PROJECTS), str(self.projects))
        self.local = tmp / "_local"
        self.raw = self.local / "raw"
        # a wiki checkout that deploys to one project: where the memory folder suffixes are read
        self.listed = tmp / "wiki" / "projects"
        deployed = tmp / "deployed"
        (deployed / ".claude").mkdir(parents=True)
        (deployed / ".claude" / "fw-project.json").write_text(json.dumps({
            "key": "acme-shop", "remote": "github.example.com/acme/front",
            "memory_dirs": ["-acme-front", "-front"]}), encoding="utf-8")
        (self.listed / "acme-shop").mkdir(parents=True)
        (self.listed / "acme-shop" / "index.md").write_text("---\ndeploy_root: %s\n---\n" % deployed, encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self):
        return import_memory.run(self.projects, self.local, key_for_dir=KEYS, known_dir=self.listed,
                                 rules=[(FIXTURE_RULES, "acme-root")])

    def _sections(self, name):
        return [s for s in rawout.iter_sections(self.raw) if s.path.name == name]

    def test_key_for_reads_the_listed_projects_and_worktree_dirs(self):
        keys, repos = import_memory.memory_keys(self.listed)
        self.assertEqual((keys, repos), ({"-acme-front": "acme-shop", "-front": "acme-shop", "-acme-shop": "acme-shop"},
                                         {"acme-shop": "acme/front"}))
        base = "-Users-x-Documents-repositories-"
        self.assertEqual(import_memory.key_for(base + "acme-front", keys), "acme-shop")
        self.assertEqual(import_memory.key_for(base + "acme-front--claude-worktrees-pages", keys), "acme-shop")
        self.assertEqual(import_memory.key_for(base + "other", keys), "_misc")
        self.assertEqual(import_memory.key_for(base + "acme-front"), "_misc")  # no project listed
        # the longest suffix wins, whatever the order
        self.assertEqual(import_memory.key_for("-x-acme-front", {"-front": "short", "-acme-front": "long"}), "long")
        self.assertEqual(import_memory.memory_keys(self.listed.parent / "none"), ({}, {}))

    def test_memory_file_becomes_section_with_origin_session(self):
        s = self._run()
        self.assertEqual((s.memory_files, s.memory_sections, s.rules_files), (3, 3, 1))
        path = self.raw / "import--repo-a.md"
        meta, _ = frontmatter.parse(path.read_text(encoding="utf-8"))
        self.assertEqual((meta["key"], meta["root_session"]), ("acme-shop", ""))
        fb = [x for x in self._sections("import--repo-a.md") if "feedback" in x.fields["kinds"]]
        self.assertEqual(len(fb), 1)
        f = fb[0].fields
        self.assertEqual(f["session"], "11111111-2222-4333-8444-555555555555")
        self.assertEqual(f["time"], "2026-10-12T06:33:49.933Z")
        self.assertEqual((f["source"], f["repo"], f["kinds"]), ("memory", "acme/front", "feedback"))
        self.assertIn("mem:-repo-a/feedback_x.md@", f["uuid"])
        self.assertEqual(fb[0].prev, "X를 할 때는 Y 방식으로 한다")
        self.assertEqual(fb[0].text, "X를 할 때는 Y 방식으로 한다. 이유: Z.")
        copy = self.local / "memory-import" / "-repo-a" / "feedback_x.md"
        self.assertEqual(copy.read_bytes(),
                         (self.projects / "-repo-a" / "memory" / "feedback_x.md").read_bytes())

    def test_memory_index_split_by_h2_skips_link_lines(self):
        self._run()
        idx = [x for x in self._sections("import--repo-a.md") if x.fields["kinds"] == "index"]
        self.assertEqual(len(idx), 1)
        self.assertEqual(idx[0].text, "## 섹션\n섹션 본문 한 줄.")
        self.assertIn("mem:-repo-a/MEMORY.md#1@", idx[0].fields["uuid"])

    def test_rules_file_imported_with_managed_by_hint(self):
        self._run()
        path = self.raw / "import-rules-acme-root.md"
        meta, _ = frontmatter.parse(path.read_text(encoding="utf-8"))
        self.assertEqual(meta["key"], "acme-root")
        secs = self._sections(path.name)
        self.assertEqual(len(secs), 1)
        f = secs[0].fields
        self.assertEqual((f["source"], f["kinds"], f["repo"]), ("rules", "rules", ""))
        self.assertIn("rules:acme-root/r1.md@", f["uuid"])
        self.assertEqual(secs[0].text, "# r1\n\n규칙 본문.")
        self.assertTrue((self.local / "memory-import" / "acme-root-rules" / "r1.md").is_file())

    def test_no_rules_folder_named_means_no_rules(self):
        s = import_memory.run(self.projects, self.local, key_for_dir=KEYS)
        self.assertEqual((s.memory_files, s.rules_files), (3, 0))

    def test_rerun_imports_nothing(self):
        self._run()
        before = {p.name: p.read_text(encoding="utf-8") for p in self.raw.glob("*.md")}
        s = self._run()
        self.assertEqual((s.memory_files, s.memory_sections, s.rules_files), (0, 0, 0))
        after = {p.name: p.read_text(encoding="utf-8") for p in self.raw.glob("*.md")}
        self.assertEqual(before, after)
        state = State.load(self.local / "state.json")
        self.assertEqual(len([u for u in state.seen_uuids if ":mem:" in u or ":rules:" in u]), 4)

    def test_modified_memory_file_is_reimported(self):
        self._run()
        target = self.projects / "-repo-a" / "memory" / "feedback_x.md"
        st = target.stat()
        os.utime(str(target), (st.st_atime + 2, st.st_mtime + 2))
        s = self._run()
        self.assertEqual((s.memory_files, s.memory_sections, s.rules_files), (1, 1, 0))
        self.assertEqual(len(self._sections("import--repo-a.md")), 4)
        state = State.load(self.local / "state.json")
        self.assertEqual(state.memory_mtimes[str(target)], target.stat().st_mtime)

    def test_flat_frontmatter_fields_are_read(self):
        # Older memory files keep `type`/`originSessionId` at the top level, not under `metadata:`.
        (self.projects / "-repo-a" / "memory" / "feedback_flat.md").write_text(
            "---\nname: flat\ndescription: 납작한 형식\ntype: feedback\n"
            "originSessionId: 99999999-0000-4000-8000-000000000000\n---\n본문.\n", encoding="utf-8")
        self._run()
        secs = [x for x in self._sections("import--repo-a.md") if "feedback_flat.md@" in x.fields["uuid"]]
        self.assertEqual(len(secs), 1)
        f = secs[0].fields
        self.assertEqual((f["kinds"], f["session"]), ("feedback", "99999999-0000-4000-8000-000000000000"))
        self.assertEqual((secs[0].prev, secs[0].text), ("납작한 형식", "본문."))


class RuleFoldersTest(unittest.TestCase):
    def test_rules_of_connected_repositories_without_the_deployed_copies(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            front, listed = tmp / "front", tmp / "projects"
            app = front / ".claude" / "worktrees" / "ai-context" / "apps" / "shop"
            for folder in (front / ".git", app / ".claude", app.parent.parent / ".git", front / ".claude" / "rules",
                           listed / "acme-shop", listed / "acme-root", listed / "acme_desk", tmp / "none"):
                folder.mkdir(parents=True)
            config = json.dumps({"key": "acme-shop"})
            (app / ".claude" / "fw-project.json").write_text(config, encoding="utf-8")
            (front / "apps" / "shop" / ".claude").mkdir(parents=True)
            (front / "apps" / "shop" / ".claude" / "fw-project.json").write_text(config, encoding="utf-8")
            for name in ("acme-shop", "acme_desk"):
                (listed / name / "index.md").write_text(
                    "---\ndeploy_root: %s\n---\n" % app if name == "acme-shop" else "x\n", encoding="utf-8")
            for name in ("own.md", "fw-page.md"):
                (front / ".claude" / "rules" / name).write_text("규칙\n", encoding="utf-8")
            rules = import_memory.rule_folders(listed)
            self.assertEqual(rules[0], (front / ".claude" / "rules", "acme-root"))
            found = import_memory.run(tmp / "none", tmp / "_local", known_dir=listed, rules=rules)
            self.assertEqual(found.rules_files, 1)
            # a repository with no project file is known by the name of its folder here
            self.assertEqual(import_memory.memory_keys(listed)[0]["-acme_desk"], "acme_desk")


if __name__ == "__main__":
    unittest.main()
