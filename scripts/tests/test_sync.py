import datetime
import hashlib
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import sync as cli
from fwlib import deploy, docs, frontmatter, sync
from fwlib.deploy import END_MARKER, START_MARKER, LimitError
from fwlib.state import State

MINE = "# mine\nkeep me\n"
INDEX_LINE = sync.WIKI_INDEX_LINE + " <!-- fw:wiki-index -->"
BODY = (
    "# 제목\n\n"
    "## 요지\n관측을 원인으로 쓰지 않는다. 검증 후에 쓴다.\n\n"
    "## 왜\n추측이 굳는다.\n\n"
    "## 적용\n- 나쁜 예: X가 보였으니 X가 원인\n\n"
    "## 관련\n[[other]]\n"
)


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(os.path.realpath(self._tmp.name))
        self.wiki = self.tmp / "wiki"
        self.projects = self.tmp / "projects"
        self.claude = self.tmp / "claude"
        self.root = self.tmp / "repo" / "apps" / "shop"
        self.wiki.mkdir()
        (self.wiki / "index.md").write_text("# 목차\n", encoding="utf-8")
        (self.projects / "shop").mkdir(parents=True)
        (self.projects / "shop" / "index.md").write_text(
            frontmatter.dump({"key": "shop", "deploy_root": str(self.root)}, "# shop\n"),
            encoding="utf-8")
        self.root.mkdir(parents=True)
        (self.root / "AGENTS.md").write_text("# agents\n", encoding="utf-8")
        os.symlink("AGENTS.md", str(self.root / "CLAUDE.md"))
        self.claude.mkdir()
        (self.claude / "CLAUDE.md").write_text(MINE, encoding="utf-8")
        self.state = State()

    def tearDown(self):
        self._tmp.cleanup()

    def _page(self, slug, type_="judgment", status="approved", paths=(), always=False,
              line=None, body=BODY, topic=None):
        meta = {"layer": "wiki", "type": type_, "title": slug, "status": status,
                "scope": {"paths": list(paths), "tasks": []}, "always": always,
                "pre_read": False}
        if topic is not None:
            meta["topic"] = topic
        if line is not None:
            meta["line"] = line
        path = self.wiki / type_ / ("%s.md" % slug)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(frontmatter.dump(meta, body), encoding="utf-8")
        return path

    def _meta(self, slug, deploy_path, deployed_hash, status="approved", pre_read=False,
              always=False, line=None):
        meta = {"layer": "projects", "type": "rule", "key": "shop", "title": slug,
                "status": status, "scope": {"paths": [], "tasks": []}, "always": always,
                "pre_read": pre_read, "line": line, "deploy_path": [str(p) for p in deploy_path],
                "deployed_hash": deployed_hash}
        path = self.projects / "shop" / ("%s.md" % slug)
        path.write_text(frontmatter.dump(meta, ""), encoding="utf-8")
        return path

    def _global(self, dry_run=False):
        return sync.run_global(self.wiki, self.projects, self.claude, self.state, dry_run)

    def _claude_md(self):
        return (self.claude / "CLAUDE.md").read_text(encoding="utf-8")

    def _main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        local = self.tmp / "_local"
        common = ["--local-dir", str(local), "--wiki-dir", str(self.wiki),
                  "--projects-dir", str(self.projects), "--claude-dir", str(self.claude)]
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(common + list(args))
        return code, out.getvalue(), err.getvalue()


class GlobalTest(Base):
    def test_global_block_and_rules_from_approved_pages(self):
        self._page("b-rule", paths=["src/**/*.ts"])
        self._page("a-always", type_="design", always=True, line="항상 이것을 한다")
        self._page("c-always", always=True)  # line falls back to the 요지 first sentence
        results = self._global()
        self.assertEqual(self._claude_md(), MINE + "\n" + START_MARKER + "\n\n"
                         + INDEX_LINE + "\n"
                         + "항상 이것을 한다 <!-- fw:a-always -->\n"
                         + "관측을 원인으로 쓰지 않는다. <!-- fw:c-always -->\n"
                         + "\n" + END_MARKER + "\n")
        rules = self.claude / "rules" / "fw-b-rule.md"
        text = rules.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\npaths:\n  - \"src/**/*.ts\"\n"))
        self.assertIn("---\n<!-- generated from front-wiki/wiki/judgment/b-rule.md -->\n", text)
        meta, body = frontmatter.parse(text)
        self.assertEqual(meta["paths"], ["src/**/*.ts"])
        self.assertEqual(meta["scope"]["paths"], ["src/**/*.ts"])
        self.assertIn("## 요지", body)
        self.assertIn("## 적용", body)
        self.assertNotIn("## 왜", body)
        self.assertNotIn("전문:", body)
        # rules file, three pages and the index under wiki/, then the block
        self.assertEqual(sorted(r.status for r in results), ["created"] * 5 + ["updated"])
        self.assertEqual([r.status for r in self._global()], ["unchanged"] * 6)

    def test_global_skips_rules_and_lines_for_plain_pages_but_deploys_the_page(self):
        self._page("plain")
        self._page("pending", status="review", paths=["x"], always=True, line="안 나옴")
        results = self._global()
        self.assertEqual([r.status for r in results], ["created", "created", "updated"])
        self.assertEqual(self._claude_md(), MINE + "\n" + START_MARKER + "\n\n" + INDEX_LINE + "\n\n" + END_MARKER + "\n")
        self.assertFalse((self.claude / "rules").exists())
        self.assertTrue((self.claude / "wiki" / "judgment" / "plain.md").exists())
        self.assertFalse((self.claude / "wiki" / "judgment" / "pending.md").exists())

    def test_global_nothing_without_approved_pages(self):
        self._page("pending", status="review", paths=["x"], always=True, line="안 나옴")
        self.assertEqual(self._global(), [])
        self.assertEqual(self._claude_md(), MINE)
        self.assertFalse((self.claude / "wiki").exists())

    def test_global_budget_150_refuses(self):
        rules = self.claude / "rules"
        rules.mkdir()
        for n in range(15):
            (rules / ("fw-filler-%d.md" % n)).write_text(
                "---\npaths: x\n---\n" + "".join("l%d\n" % i for i in range(10)), encoding="utf-8")
        self._page("new-rule", paths=["src/**"], always=True, line="줄")
        with self.assertRaises(LimitError):
            self._global()
        self.assertFalse((rules / "fw-new-rule.md").exists())
        self.assertEqual(self._claude_md(), MINE)

    def test_global_block_limit_refuses(self):
        for n in range(16):
            self._page("p%02d" % n, always=True, line="줄 %d" % n)
        with self.assertRaises(LimitError):
            self._global()
        self.assertEqual(self._claude_md(), MINE)
        self.assertEqual(self._main("--apply")[0], 2)
        self.assertEqual(self._claude_md(), MINE)

    def test_global_pre_read_project_page_gets_guard_prefix(self):
        self._meta("guard", [self.root / "docs" / "ai-context" / "guard.md"], "x",
                   pre_read=True, line="먼저 문서를 읽는다")
        self._meta("not-approved", [], "x", status="approved-undeployed", pre_read=True,
                   line="안 나옴")
        self._global()
        self.assertEqual(self._claude_md(), MINE + "\n" + START_MARKER + "\n\n"
                         + "apps/shop 작업 시: 먼저 문서를 읽는다 <!-- fw:guard -->\n"
                         + "\n" + END_MARKER + "\n")

    def test_global_finds_nested_pages(self):
        path = self._page("deep", paths=["src/**"], always=True, line="깊은 줄")
        nested = self.wiki / "judgment" / "sub" / "deep.md"
        nested.parent.mkdir()
        os.replace(str(path), str(nested))
        self._global()
        text = (self.claude / "rules" / "fw-deep.md").read_text(encoding="utf-8")
        self.assertIn("---\n<!-- generated from front-wiki/wiki/judgment/sub/deep.md -->\n", text)
        self.assertIn("깊은 줄 <!-- fw:deep -->", self._claude_md())

    def test_global_refuses_duplicate_slugs(self):
        a = self._page("same", paths=["a/**"])
        b = self._page("same", type_="design", paths=["b/**"])
        with self.assertRaises(ValueError) as ctx:
            self._global()
        self.assertIn(str(a), str(ctx.exception))
        self.assertIn(str(b), str(ctx.exception))
        self.assertFalse((self.claude / "rules").exists())
        self.assertEqual(self._claude_md(), MINE)

    def test_global_refuses_approved_and_deprecated_same_slug(self):
        a = self._page("same", paths=["a/**"])
        b = self._page("same", type_="design", status="deprecated", paths=["b/**"])
        with self.assertRaises(ValueError) as ctx:
            self._global()
        self.assertIn(str(a), str(ctx.exception))
        self.assertIn(str(b), str(ctx.exception))
        self.assertFalse((self.claude / "rules").exists())
        self.assertEqual(self._claude_md(), MINE)

    def test_global_ignores_same_slug_in_non_deploy_status(self):
        self._page("same", paths=["a/**"])
        self._page("same", type_="design", status="review", paths=["b/**"])
        self._global()
        self.assertTrue((self.claude / "rules" / "fw-same.md").exists())

    def test_global_preserves_untagged_block_lines(self):
        (self.claude / "CLAUDE.md").write_text(
            MINE + START_MARKER + "\n손으로 쓴 줄\n옛 줄 <!-- fw:gone -->\n" + END_MARKER + "\n",
            encoding="utf-8")
        self._page("a", always=True, line="새 줄")
        self._global()
        self.assertEqual(self._claude_md(), MINE + "\n" + START_MARKER + "\n\n손으로 쓴 줄\n" + INDEX_LINE + "\n"
                         + "새 줄 <!-- fw:a -->\n\n" + END_MARKER + "\n")

    def test_global_keeps_existing_block_order_and_appends_new(self):
        (self.claude / "CLAUDE.md").write_text(
            MINE + START_MARKER + "\n손으로 쓴 줄\nB 줄 <!-- fw:b -->\nA 줄 <!-- fw:a -->\n"
            + END_MARKER + "\n", encoding="utf-8")
        for slug in ("d", "c", "a", "b"):
            self._page(slug, always=True, line="%s 줄" % slug.upper())
        self._global()
        self.assertEqual(deploy.block_lines(self.claude / "CLAUDE.md"),
                         ["손으로 쓴 줄", "B 줄 <!-- fw:b -->", "A 줄 <!-- fw:a -->",
                          INDEX_LINE, "C 줄 <!-- fw:c -->", "D 줄 <!-- fw:d -->"])  # new lines: index first
        self.assertEqual(set(r.status for r in self._global()), {"unchanged"})

    def test_global_outside_block_append_is_not_blocked(self):
        self._page("a", always=True, line="A 줄")
        self._global()
        (self.claude / "CLAUDE.md").write_text(self._claude_md() + "\nClaude Code가 붙인 줄\n",
                                               encoding="utf-8")
        self._page("b", always=True, line="B 줄")
        results = self._global()
        self.assertEqual(results[-1].status, "updated")  # the block
        self.assertIn("B 줄 <!-- fw:b -->", self._claude_md())
        self.assertTrue(self._claude_md().endswith("\nClaude Code가 붙인 줄\n"))

    def test_global_inside_block_edit_is_blocked(self):
        self._page("a", always=True, line="A 줄")
        self._global()
        (self.claude / "CLAUDE.md").write_text(self._claude_md().replace("A 줄", "고친 A 줄"),
                                               encoding="utf-8")
        self._page("b", always=True, line="B 줄")
        self.assertEqual(self._global()[-1].status, "blocked")
        self.assertNotIn("B 줄", self._claude_md())


class ProjectTest(Base):
    def _deployed_rules(self, slug="r"):
        path = self.root / ".claude" / "rules" / ("fw-%s.md" % slug)
        content = "---\npaths: x\n---\n규칙\n"
        deploy.guarded_write(path, content, self.state, False)
        deploy.guarded_block_write(self.root / "AGENTS.md", ["프로젝트 줄 <!-- fw:%s -->" % slug],
                                   10, self.state, False)
        self._meta(slug, [path, self.root / "AGENTS.md"], _sha(content))
        return path

    def _project(self, dry_run=False):
        return sync.run_project("shop", self.wiki, self.projects, self.state, dry_run,
                                claude_dir=self.claude)

    def test_project_unchanged_when_hash_matches(self):
        self._deployed_rules()
        self.assertEqual([r.status for r in self._project()], ["unchanged", "unchanged"])

    def test_project_reports_blocked_when_repo_file_edited(self):
        path = self._deployed_rules()
        path.write_text("---\npaths: x\n---\n손댐\n", encoding="utf-8")
        results = self._project()
        self.assertEqual(results[0].status, "blocked")
        self.assertEqual(results[0].path, str(path))
        self.assertEqual(path.read_text(encoding="utf-8"), "---\npaths: x\n---\n손댐\n")
        code, out, _ = self._main("--key", "shop")
        self.assertEqual(code, 2)
        self.assertIn("blocked %s" % path, out)

    def test_tampered_non_primary_block_line_is_blocked_and_accept_takes_it(self):
        path = self.root / ".claude" / "rules" / "fw-r.md"
        self._deployed_rules()
        self._meta("r", [path, self.root / "AGENTS.md"],
                   _sha("---\npaths: x\n---\n규칙\n"), always=True, line="프로젝트 줄")
        self.assertEqual([r.status for r in self._project()], ["unchanged", "unchanged"])
        agents = self.root / "AGENTS.md"
        agents.write_text(agents.read_text(encoding="utf-8").replace("프로젝트 줄", "고친 줄"),
                          encoding="utf-8")
        self.assertEqual([r.status for r in self._project()], ["unchanged", "blocked"])
        code, out, _ = self._main("--key", "shop")
        self.assertEqual(code, 2)
        self.assertIn("blocked %s" % agents, out)
        sync.accept(self.state, agents, projects_dir=self.projects)
        meta = frontmatter.parse((self.projects / "shop" / "r.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["line"], "고친 줄")
        self.assertEqual(meta["deployed_hash"], _sha("---\npaths: x\n---\n규칙\n"))
        self.assertEqual([r.status for r in self._project()], ["unchanged", "unchanged"])

    def test_project_refuses_non_list_deploy_path(self):
        meta = self._meta("bad", [], "x")
        meta.write_text(meta.read_text(encoding="utf-8").replace("deploy_path: []",
                                                                 "deploy_path: oops"),
                        encoding="utf-8")
        with self.assertRaises(ValueError) as ctx:
            self._project()
        self.assertIn(str(meta), str(ctx.exception))

    def test_project_missing_file_reverts_to_undeployed(self):
        path = self._deployed_rules()
        path.unlink()
        results = self._project()
        self.assertEqual(results[0].status, "missing")
        meta = frontmatter.parse((self.projects / "shop" / "r.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["status"], "approved-undeployed")

    def test_deprecated_page_is_removed_everywhere(self):
        # wiki layer
        self._page("w", paths=["src/**"], always=True, line="위키 줄")
        self._global()
        self.assertTrue((self.claude / "rules" / "fw-w.md").exists())
        self._page("w", status="deprecated", paths=["src/**"], always=True, line="위키 줄")
        results = self._global()
        self.assertIn("deleted", [r.status for r in results])
        self.assertFalse((self.claude / "rules" / "fw-w.md").exists())
        self.assertNotIn("fw:w", self._claude_md())
        # project layer
        rules = self._deployed_rules("p")
        (self.root / "AGENTS.md").write_text(
            "# agents\n" + START_MARKER + "\n프로젝트 줄 <!-- fw:p -->\n" + END_MARKER + "\n",
            encoding="utf-8")
        (self.claude / "CLAUDE.md").write_text(
            MINE + START_MARKER + "\nx 작업 시: 줄 <!-- fw:p -->\n" + END_MARKER + "\n",
            encoding="utf-8")
        self.state.deploy_hashes[deploy.block_key(self.claude / "CLAUDE.md")] = deploy.block_hash(
            ["x 작업 시: 줄 <!-- fw:p -->"])
        self._meta("p", [rules], _sha("whatever"), status="deprecated", pre_read=True,
                   always=True, line="줄")
        self._project()
        self.assertFalse(rules.exists())
        self.assertNotIn("fw:p", (self.root / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertEqual(self._claude_md(), MINE + "\n" + START_MARKER + "\n\n" + END_MARKER + "\n")
        # the rebuilt global block does not bring the deprecated guard line back
        self._global()
        self.assertNotIn("fw:p", self._claude_md())

    def _set_root(self, value):
        (self.projects / "shop" / "index.md").write_text(
            frontmatter.dump({"key": "shop", "deploy_root": value}, "# shop\n"),
            encoding="utf-8")

    def test_project_refuses_bad_deploy_root(self):
        repo = self.tmp / "repo"
        (repo / ".git").write_text("gitdir: /x\n", encoding="utf-8")
        for value, needle in ((str(repo), ".git"), ("repo/apps/shop", "absolute"),
                              (str(self.tmp / "nope"), "does not exist")):
            self._set_root(value)
            with self.assertRaises(ValueError) as ctx:
                self._project()
            self.assertIn(needle, str(ctx.exception))
            self.assertEqual(self._main("--key", "shop")[0], 2)

    def test_deprecated_in_repo_rules_file_is_retracted(self):
        rules = self._deployed_rules("p")
        rules.write_text("<!-- generated from front-wiki/projects/shop/p.md -->\n"
                         "---\nstatus: deprecated\npaths: x\n---\n규칙\n", encoding="utf-8")
        results = self._project()
        self.assertIn("deleted", [r.status for r in results])
        self.assertNotIn("blocked", [r.status for r in results])
        self.assertFalse(rules.exists())
        self.assertNotIn("fw:p", (self.root / "AGENTS.md").read_text(encoding="utf-8"))
        meta = frontmatter.parse((self.projects / "shop" / "p.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["status"], "deprecated")
        self.assertEqual([r.status for r in self._project()], [])

    def test_deprecated_in_repo_doc_file_is_moved(self):
        doc = self.root / "docs" / "ai-context" / "rule" / "q.md"
        docs.write_doc(self.root, "q", {"type": "rule", "status": "approved"}, BODY,
                         self.state, False)
        content = doc.read_text(encoding="utf-8")
        self._meta("q", [doc], _sha(content))
        doc.write_text(content.replace("status: approved", "status: deprecated"), encoding="utf-8")
        results = self._project()
        self.assertIn("moved", [r.status for r in results])
        self.assertTrue((self.root / "docs" / "ai-context" / "deprecated" / "q.md").exists())
        meta = frontmatter.parse((self.projects / "shop" / "q.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["status"], "deprecated")

    def test_deprecated_in_repo_dry_run_writes_nothing(self):
        rules = self._deployed_rules("p")
        rules.write_text("---\nstatus: deprecated\npaths: x\n---\n규칙\n", encoding="utf-8")
        results = self._project(dry_run=True)
        self.assertIn("deleted", [r.status for r in results])
        self.assertTrue(rules.exists())
        meta = frontmatter.parse((self.projects / "shop" / "p.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["status"], "approved")

    def test_block_only_page_deprecated_via_meta(self):
        agents = self.root / "AGENTS.md"
        deploy.guarded_block_write(agents, ["다른 줄 <!-- fw:o -->", "블록 줄 <!-- fw:b -->"], 10,
                                   self.state, False)
        self._meta("b", [agents], _sha("블록 줄 <!-- fw:b -->"), status="deprecated",
                   always=True, line="블록 줄")
        results = self._project()
        self.assertEqual([r.status for r in results], ["updated"])
        self.assertEqual(deploy.block_lines(agents), ["다른 줄 <!-- fw:o -->"])

    def _block_primary(self, line="블록 줄 <!-- fw:b -->"):
        agents = self.root / "AGENTS.md"
        deploy.guarded_block_write(agents, [line], 10, self.state, False)
        path = self._meta("b", [agents], _sha("블록 줄 <!-- fw:b -->"), always=True, line="블록 줄")
        meta, body = frontmatter.parse(path.read_text(encoding="utf-8"))
        path.write_text(frontmatter.dump(dict(meta, primary_kind="block"), body), encoding="utf-8")
        return agents

    def test_block_primary_checks_only_the_tagged_line(self):
        agents = self._block_primary()
        agents.write_text("바깥 문단\n" + agents.read_text(encoding="utf-8"), encoding="utf-8")
        deploy.guarded_block_write(agents, ["블록 줄 <!-- fw:b -->", "새 줄 <!-- fw:n -->"], 10,
                                   self.state, False)
        self.assertEqual([r.status for r in self._project()], ["unchanged"])

    def test_block_primary_changed_line_is_blocked_and_accept_takes_it(self):
        agents = self._block_primary(line="고친 줄 <!-- fw:b -->")
        self.assertEqual([r.status for r in self._project()], ["blocked"])
        sync.accept(self.state, agents, projects_dir=self.projects)
        meta = frontmatter.parse((self.projects / "shop" / "b.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["deployed_hash"], _sha("고친 줄 <!-- fw:b -->"))
        self.assertEqual(self.state.deploy_hashes[deploy.block_key(agents)],
                         deploy.block_hash(["고친 줄 <!-- fw:b -->"]))
        self.assertEqual([r.status for r in self._project()], ["unchanged"])

    def test_block_primary_line_gone_is_missing(self):
        agents = self._block_primary(line="남의 줄 <!-- fw:other -->")
        self.assertEqual([r.status for r in self._project()][0], "missing")
        meta = frontmatter.parse((self.projects / "shop" / "b.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["status"], "approved-undeployed")
        self.assertTrue(agents.exists())

    def test_dry_run_writes_nothing(self):
        self._page("a", paths=["src/**"], always=True, line="줄")
        self._meta("g", [self.root / "AGENTS.md"], "x", pre_read=True, line="가드")
        results = self._global(dry_run=True)
        self.assertEqual(sorted(r.status for r in results), ["created"] * 3 + ["updated"])
        self.assertTrue(all(r.diff for r in results))
        self.assertEqual(self._claude_md(), MINE)
        self.assertFalse((self.claude / "rules").exists())
        self.assertFalse((self.claude / "wiki").exists())
        self.assertEqual(self.state.deploy_hashes, {})
        code, out, _ = self._main()
        self.assertEqual(code, 0)
        self.assertIn("created %s" % (self.claude / "rules" / "fw-a.md"), out)
        self.assertIn("+줄 <!-- fw:a -->", out)
        self.assertEqual(self._claude_md(), MINE)
        self.assertFalse((self.tmp / "_local" / "state.json").exists())
        code, _, _ = self._main("--apply")
        self.assertEqual(code, 0)
        self.assertIn("fw:a", self._claude_md())
        self.assertTrue((self.tmp / "_local" / "state.json").exists())

    def test_accept_records_current_hash(self):
        path = self._deployed_rules()
        path.write_text("---\npaths: x\n---\n손댐\n", encoding="utf-8")
        sync.accept(self.state, path, projects_dir=self.projects)
        new = _sha("---\npaths: x\n---\n손댐\n")
        self.assertEqual(self.state.deploy_hashes[os.path.realpath(str(path))], new)
        meta = frontmatter.parse((self.projects / "shop" / "r.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["deployed_hash"], new)
        self.assertEqual(self._project()[0].status, "unchanged")
        with self.assertRaises(FileNotFoundError):
            sync.accept(self.state, self.tmp / "nope.md")
        self.assertEqual(self._main("--accept", str(self.tmp / "nope.md"))[0], 2)



class SummaryTest(Base):
    TODAY = datetime.date(2026, 10, 20)

    def _live(self, slug, type_, last, status="approved"):
        meta = {"layer": "projects", "type": type_, "key": "shop", "title": slug,
                "status": status, "evidence": {"count": 1, "last": last}}
        (self.projects / "shop" / ("%s.md" % slug)).write_text(frontmatter.dump(meta, ""),
                                                                  encoding="utf-8")

    def test_summary_counts_types_and_lists_stale_pages(self):
        self._live("a", "fact", "2026-10-01")
        self._live("b", "rule", "2026-04-22")   # 181 days old
        self._live("c", "rule", "2026-04-23")   # 180 days: not older than 180
        self._live("d", "incident", "2025-01-01", status="approved-undeployed")
        self._live("e", "rule", "2020-01-01", status="deprecated")  # retired: not counted
        lines = sync.project_summary("shop", self.projects, today=self.TODAY)
        self.assertEqual(lines, ["pages=4 (fact=1 rule=2 incident=1)", "cleanup candidates:",
                                 "  incident/d last=2025-01-01", "  rule/b last=2026-04-22"])

    def test_summary_over_40_pages_lists_10_oldest(self):
        for i in range(41):
            self._live("p%02d" % i, "fact", (self.TODAY - datetime.timedelta(days=i)).isoformat())
        lines = sync.project_summary("shop", self.projects, today=self.TODAY)
        self.assertEqual(lines[0], "pages=41 (fact=41 rule=0 incident=0)")
        self.assertEqual(lines[2:], ["  fact/p%02d last=%s" % (
            i, (self.TODAY - datetime.timedelta(days=i)).isoformat()) for i in range(40, 30, -1)])

    def test_summary_none_and_cli_prints_it_after_results(self):
        self._live("a", "fact", datetime.date.today().isoformat())
        before = (self.projects / "shop" / "a.md").read_text(encoding="utf-8")
        self.assertEqual(sync.project_summary("shop", self.projects),
                         ["pages=1 (fact=1 rule=0 incident=0)", "cleanup candidates: none"])
        code, out, _ = self._main("--key", "shop")
        self.assertEqual(code, 0)
        self.assertTrue(out.rstrip("\n").endswith(
            "pages=1 (fact=1 rule=0 incident=0)\ncleanup candidates: none"))
        self.assertEqual((self.projects / "shop" / "a.md").read_text(encoding="utf-8"), before)


class RebuildIndexTest(Base):
    def test_rebuild_groups_pages_by_topic_and_keeps_preambles(self):
        self._page("b-check", topic="검증·확인")
        self._page("a-design", type_="design", topic="코드 설계·구현", paths=["src/**"])
        self._page("gone", status="deprecated", topic="검증·확인")
        (self.wiki / "index.md").write_text("# 목차\n\n| 페이지 | type | scope | 요약 |\n|---|---|---|---|\n"
                                            "| [[stale]] | judgment | - | 옛 행 |\n", encoding="utf-8")
        doc = self.root / "docs" / "ai-context" / "fact" / "p.md"
        doc.parent.mkdir(parents=True)
        doc.write_text(frontmatter.dump({"type": "fact"}, "# p\n\n## 요지\n배포본 요지. 둘째.\n"),
                       encoding="utf-8")
        meta = self._meta("p", [doc], "x")
        meta.write_text(meta.read_text(encoding="utf-8").replace("title: p\n", "title: p\ntopic: 쿠폰\n"),
                        encoding="utf-8")
        results = sync.rebuild_indexes(self.wiki, self.projects, self.state, False)
        self.assertEqual([r.status for r in results], ["updated", "updated"])
        self.assertEqual((self.wiki / "index.md").read_text(encoding="utf-8"),
                         "# 목차\n\n## 코드 설계·구현\n\n- [[design/a-design]] — 관측을 원인으로 쓰지 않는다. (design · src/**)\n\n"
                         "## 검증·확인\n\n- [[judgment/b-check]] — 관측을 원인으로 쓰지 않는다. (judgment · -)\n")
        self.assertEqual((self.projects / "shop" / "index.md").read_text(encoding="utf-8"),
                         "---\nkey: shop\ndeploy_root: %s\n---\n# shop\n\n## 쿠폰\n\n"
                         "- [[p]] — 배포본 요지. (rule · -)\n" % self.root)
        self.assertEqual([r.status for r in sync.rebuild_indexes(self.wiki, self.projects, self.state, False)],
                         ["unchanged", "unchanged"])

    def test_rebuild_cli_dry_run_writes_nothing_and_a_hand_edit_never_blocks(self):
        self._page("a", topic="리뷰")
        index = self.wiki / "index.md"
        self.state.deploy_hashes[os.path.realpath(str(index))] = "stale-hash"  # edited since our write
        before = index.read_text(encoding="utf-8")
        code, out, _ = self._main("--rebuild-index")
        self.assertEqual(code, 0)
        self.assertIn("updated %s" % index, out)
        self.assertIn("+## 리뷰", out)
        self.assertEqual(index.read_text(encoding="utf-8"), before)
        self.assertEqual(sync.rebuild_indexes(self.wiki, self.projects, self.state, False)[0].status, "updated")
        self.assertIn("- [[judgment/a]] — 관측을 원인으로 쓰지 않는다. (judgment · -)", index.read_text(encoding="utf-8"))



class WikiOutTest(Base):
    def _out(self, *parts):
        return self.claude.joinpath("wiki", *parts)

    def test_pages_go_to_wiki_dir_with_frontmatter_marker_and_topic_index(self):
        self._page("a", topic="리뷰", paths=["src/**"])
        self._page("b", type_="design", topic="코드 설계·구현")
        self._page("skip", status="review")
        self._global()
        text = self._out("judgment", "a.md").read_text(encoding="utf-8")
        meta, body = deploy.deployed_page(text)
        self.assertEqual((meta["topic"], meta["scope"]["paths"], body), ("리뷰", ["src/**"], BODY))
        self.assertIn("---\n<!-- generated from front-wiki/wiki/judgment/a.md -->\n\n# 제목\n", text)
        self.assertTrue(self._out("design", "b.md").exists())
        self.assertFalse(self._out("judgment", "skip.md").exists())
        index = self._out("index.md").read_text(encoding="utf-8")
        self.assertTrue(index.startswith(sync.WIKI_OUT_PREAMBLE + "\n\n## 코드 설계·구현\n\n"
                                         "- [[design/b]] — 관측을 원인으로 쓰지 않는다. (design · -)\n\n"
                                         "## 리뷰\n\n- [[judgment/a]] — 관측을 원인으로 쓰지 않는다. (judgment · src/**)\n"))
        self.assertIn("scripts/ask.py", index)
        self.assertEqual(set(r.status for r in self._global()), {"unchanged"})

    def test_stale_deprecated_and_hand_edited_pages(self):
        self._page("a", topic="리뷰")
        self._page("b", topic="리뷰")
        self._global()
        stray = self._out("judgment", "stray.md")
        stray.write_text("남", encoding="utf-8")
        self._page("a", status="deprecated", topic="리뷰")
        b = self._out("judgment", "b.md")
        b.write_text(b.read_text(encoding="utf-8") + "손으로 고침\n", encoding="utf-8")
        self._page("b", topic="검증·확인")
        results = {r.path: r.status for r in self._global()}
        self.assertEqual(results[os.path.realpath(str(self._out("judgment", "a.md")))], "deleted")
        self.assertEqual(results[os.path.realpath(str(stray))], "deleted")
        self.assertEqual(results[os.path.realpath(str(b))], "blocked")
        self.assertFalse(self._out("judgment", "a.md").exists())
        self.assertFalse(stray.exists())
        self.assertIn("손으로 고침", b.read_text(encoding="utf-8"))
        self.assertNotIn("[[judgment/a]]", self._out("index.md").read_text(encoding="utf-8"))
        sync.accept(self.state, b)
        self.assertEqual({r.path: r.status for r in self._global()}[os.path.realpath(str(b))], "updated")
        # no approved page left: everything under wiki/ goes, and so does the index line
        self._page("b", status="deprecated", topic="검증·확인")
        self._global()
        self.assertEqual(list(self._out().rglob("*.md")), [])
        self.assertNotIn("fw:wiki-index", self._claude_md())


class ProjectRefreshTest(Base):
    def _doc_meta(self, slug, meta_extra=None, body="# p\n\n## 요지\n배포본 요지.\n\n## 왜\n이유.\n"):
        meta = {"layer": "projects", "type": "rule", "key": "shop", "title": slug, "topic": "쿠폰",
                "status": "approved", "scope": {"paths": [], "tasks": []}, "always": False,
                "pre_read": False, "evidence": {"count": 1}, "created": "2026-10-01",
                "updated": "2026-10-01"}
        meta.update(meta_extra or {})
        root_meta = dict(meta)
        results = docs.write_doc(self.root, slug, root_meta, body, self.state, False)
        doc = self.root / "docs" / "ai-context" / "rule" / ("%s.md" % slug)
        local = dict(meta, line=None, deploy_path=[str(doc)], primary_kind="doc",
                     deployed_hash=_sha(doc.read_text(encoding="utf-8")))
        path = self.projects / "shop" / ("%s.md" % slug)
        deploy.guarded_write(path, frontmatter.dump(local, ""), self.state, False)
        return doc, path

    def _project(self, dry_run=False):
        return sync.run_project("shop", self.wiki, self.projects, self.state, dry_run,
                                claude_dir=self.claude)

    def test_topic_change_in_local_meta_is_re_rendered_into_the_deployed_doc(self):
        doc, local = self._doc_meta("p")
        before = doc.read_text(encoding="utf-8")
        results = self._project()
        self.assertEqual([r.status for r in results if r.path == os.path.realpath(str(doc))], ["unchanged"])
        text = local.read_text(encoding="utf-8").replace("topic: 쿠폰", "topic: 예약")
        deploy.guarded_write(local, text, self.state, False)
        dry = self._project(dry_run=True)
        self.assertEqual(doc.read_text(encoding="utf-8"), before)
        self.assertEqual([r.status for r in dry if r.path == os.path.realpath(str(doc))], ["updated"])
        results = self._project()
        after = doc.read_text(encoding="utf-8")
        self.assertEqual(after, before.replace("topic: 쿠폰", "topic: 예약"))
        meta = frontmatter.parse(local.read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["deployed_hash"], _sha(after))
        index = (self.root / "docs" / "ai-context" / "index.md").read_text(encoding="utf-8")
        self.assertIn("## 예약\n\n- [[rule/p]] — 배포본 요지. (rule · -)\n", index)
        self.assertNotIn("## 쿠폰", index)
        self.assertEqual(set(r.status for r in self._project()), {"unchanged"})

    def test_rules_file_is_re_rendered_too_and_a_repo_edit_still_blocks(self):
        slug = "r"
        meta = {"layer": "projects", "type": "rule", "key": "shop", "title": slug, "topic": "쿠폰",
                "status": "approved", "scope": {"paths": ["src/**"], "tasks": []}, "always": False,
                "pre_read": False}
        rules = self.root / ".claude" / "rules" / "fw-r.md"
        content = deploy.rules_file_content("projects/shop/r.md", meta, "## 요지\n규칙.\n")
        deploy.guarded_write(rules, content, self.state, False)
        local = dict(meta, line=None, deploy_path=[str(rules)], primary_kind="rules",
                     deployed_hash=_sha(content))
        path = self.projects / "shop" / "r.md"
        deploy.guarded_write(path, frontmatter.dump(local, ""), self.state, False)
        self.assertEqual([r.status for r in self._project() if r.path == os.path.realpath(str(rules))],
                         ["unchanged"])
        deploy.guarded_write(path, path.read_text(encoding="utf-8").replace("topic: 쿠폰", "topic: 예약"),
                             self.state, False)
        self._project()
        text = rules.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\npaths:\n  - \"src/**\"\n"))
        self.assertIn("topic: 예약", text)
        self.assertIn("<!-- generated from front-wiki/projects/shop/r.md -->\n\n## 요지\n규칙.\n", text)
        rules.write_text(text + "손댐\n", encoding="utf-8")
        self.assertEqual([r.status for r in self._project() if r.path == os.path.realpath(str(rules))],
                         ["blocked"])

    def test_index_line_in_instruction_block_follows_the_docs(self):
        (self.root / "CLAUDE.md").unlink()
        (self.root / "AGENTS.md").unlink()
        self._doc_meta("p")
        dry = self._project(dry_run=True)
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertEqual(dry[-1].status, "created")
        self._project()
        self.assertEqual(deploy.block_lines(self.root / "AGENTS.md"),
                         [sync.AI_CONTEXT_INDEX_LINE + " <!-- fw:ai-context-index -->"])
        self.assertEqual([r.path for r in self._project() if r.path.endswith("AGENTS.md")], [])
        # a hand edit of the block is foreign to adopt, but the index line itself is not
        self.assertEqual(sync.foreign_edits(self.root / "AGENTS.md", (), self.wiki, self.projects), [])
        local = self.projects / "shop" / "p.md"
        deploy.guarded_write(local, local.read_text(encoding="utf-8").replace("status: approved",
                                                                                "status: deprecated"),
                             self.state, False)
        self._project()
        self.assertEqual(deploy.block_lines(self.root / "AGENTS.md"), [])

    def test_single_app_key_gets_no_index_line(self):
        repo = self.tmp / "single"
        repo.mkdir()
        (repo / ".git").write_text("gitdir: /x\n", encoding="utf-8")
        (self.projects / "shop" / "index.md").write_text(
            frontmatter.dump({"key": "shop", "deploy_root": str(repo), "single_app": True},
                             "# shop\n"), encoding="utf-8")
        self.root = repo
        self._doc_meta("p")
        self._project()
        self.assertFalse((repo / "AGENTS.md").exists())
        self.assertFalse((repo / "CLAUDE.md").exists())
        self.assertIn("## 쿠폰", (repo / "docs" / "ai-context" / "index.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()


class StalePathsTest(Base):
    def _meta(self, slug, paths, status="approved"):
        meta = {"layer": "projects", "type": "rule", "key": "shop", "title": slug,
                "status": status, "scope": {"paths": list(paths), "tasks": []},
                "always": False, "pre_read": False}
        (self.projects / "shop" / ("%s.md" % slug)).write_text(
            frontmatter.dump(meta, ""), encoding="utf-8")

    def test_reports_globs_that_match_nothing_under_the_deploy_root(self):
        (self.root / "src" / "components" / "moved" / "cart").mkdir(parents=True)
        (self.root / "src" / "components" / "moved" / "cart" / "A.tsx").write_text("x", encoding="utf-8")
        (self.root / "src" / "routes").mkdir(parents=True)
        (self.root / "src" / "routes" / "_app.cart.input.tsx").write_text("x", encoding="utf-8")
        self._meta("gone", ["src/components/cart/**", "src/routes/_app.cart*"])
        self._meta("fine", ["src/components/moved/cart/**", "src/**/*.tsx"])
        self._meta("hooks", ["src/hooks/booking/**"])
        self._meta("retired", ["src/nowhere/**"], status="deprecated")
        self.assertEqual(sync.stale_paths("shop", self.projects),
                         ["gone: src/components/cart/**", "hooks: src/hooks/booking/**"])

    def test_no_deploy_root_on_disk_reports_nothing(self):
        self._meta("gone", ["src/components/cart/**"])
        (self.projects / "shop" / "index.md").write_text(
            frontmatter.dump({"key": "shop", "deploy_root": str(self.tmp / "absent")}, "# x\n"),
            encoding="utf-8")
        self.assertEqual(sync.stale_paths("shop", self.projects), [])

    def test_cli_key_run_names_stale_paths_and_exits_2(self):
        self._meta("gone", ["src/components/cart/**"])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["--key", "shop", "--local-dir", str(self.tmp / "_local"),
                             "--wiki-dir", str(self.wiki), "--projects-dir", str(self.projects),
                             "--claude-dir", str(self.claude)])
        self.assertEqual(code, 2)
        self.assertIn("stale-path: gone: src/components/cart/**", err.getvalue())
