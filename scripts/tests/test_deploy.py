import os
import tempfile
import unittest
from pathlib import Path

from fwlib import frontmatter, topics
from fwlib.deploy import (
    deployed_page,
    END_MARKER,
    START_MARKER,
    LimitError,
    block_hash,
    block_key,
    block_lines,
    check_deploy_root,
    guarded_block_write,
    guarded_write,
    resolve_instruction_file,
    rules_file_content,
    rules_total_lines,
    update_block,
    would_block,
    would_block_block,
)
from fwlib.docs import (DOC_INDEX_PREAMBLE, IndexEntry, doc_rel, index_with, parse_index, remove_deprecated,
                        render_index, write_doc)
from fwlib.state import State

SCOPED = {"scope": {"paths": ["src/**"]}}


class ResolveInstructionFileTest(unittest.TestCase):
    def test_resolve_follows_claude_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# agents\n", encoding="utf-8")
            os.symlink("AGENTS.md", str(root / "CLAUDE.md"))
            resolved = resolve_instruction_file(root)
            expected = Path(os.path.realpath(str(root / "AGENTS.md")))
        self.assertEqual(resolved, expected)

    def test_resolve_prefers_agents_when_no_claude(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# agents\n", encoding="utf-8")
            resolved = resolve_instruction_file(root)
        self.assertEqual(resolved, root / "AGENTS.md")

    def test_resolve_never_creates_claude_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            resolved = resolve_instruction_file(root)
            created = sorted(p.name for p in root.iterdir())
        self.assertEqual(resolved, root / "AGENTS.md")
        self.assertEqual(created, [])

    def test_resolve_follows_agents_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "shared.md").write_text("# shared\n", encoding="utf-8")
            os.symlink("shared.md", str(root / "AGENTS.md"))
            resolved = resolve_instruction_file(root)
            expected = Path(os.path.realpath(str(root / "shared.md")))
            claude_exists = (root / "CLAUDE.md").exists()
        self.assertEqual(resolved, expected)
        self.assertFalse(claude_exists)


class UpdateBlockTest(unittest.TestCase):
    def test_update_block_creates_block_at_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            p.write_text("# Rules\nkeep me", encoding="utf-8")
            new = update_block(p, ["a", "b"], 15)
            missing = update_block(Path(tmp) / "nope.md", ["a"], 15)
        self.assertEqual(new, "# Rules\nkeep me\n\n%s\n\na\nb\n\n%s\n" % (START_MARKER, END_MARKER))
        self.assertEqual(missing, "%s\n\na\n\n%s\n" % (START_MARKER, END_MARKER))

    def test_update_block_replaces_only_inside_markers(self):
        before = "# Figma 디자인 구현 규칙\n\n- 추측 금지\n\n"
        after = "\n## 끝\n아래 규칙 유지  \n"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            p.write_text(before + START_MARKER + "\nold1\nold2\nold3\n" + END_MARKER + after, encoding="utf-8")
            new = update_block(p, ["new1"], 15)
        self.assertEqual(new, before + START_MARKER + "\n\nnew1\n\n" + END_MARKER + "\n" + after)

    def test_update_block_separates_new_block_with_one_blank_line(self):
        expected_block = "%s\n\na\n\n%s\n" % (START_MARKER, END_MARKER)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            p.write_text("# Rules\nkeep me\n", encoding="utf-8")
            after_text = update_block(p, ["a"], 15)
            p.write_text("# Rules\nkeep me\n\n", encoding="utf-8")
            after_blank = update_block(p, ["a"], 15)
        self.assertEqual(after_text, "# Rules\nkeep me\n\n" + expected_block)
        self.assertEqual(after_blank, "# Rules\nkeep me\n\n" + expected_block)

    def test_update_block_starts_empty_or_missing_file_with_start_marker(self):
        expected = "%s\n\na\n\n%s\n" % (START_MARKER, END_MARKER)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            p.write_text("", encoding="utf-8")
            empty = update_block(p, ["a"], 15)
            missing = update_block(Path(tmp) / "nope.md", ["a"], 15)
        self.assertEqual(empty, expected)
        self.assertEqual(missing, expected)

    def test_update_block_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            for start in ("", "# Rules\nkeep me",
                          "# head\n%s\nold\n%s\ntail\n" % (START_MARKER, END_MARKER),
                          "# head\r\n%s\r\nold\r\n%s\r\ntail\r\n" % (START_MARKER, END_MARKER)):
                for lines in (["a", "b"], []):
                    p.write_bytes(start.encode("utf-8"))
                    once = update_block(p, lines, 15)
                    p.write_bytes(once.encode("utf-8"))
                    twice = update_block(p, lines, 15)
                    self.assertEqual(twice, once, (start, lines))

    def test_block_lines_strips_inner_blank_padding(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            p.write_text("# x\n\n%s\n\n\na\n\nb\n\n\n%s\n" % (START_MARKER, END_MARKER), encoding="utf-8")
            padded = block_lines(p)
            p.write_text("# x\n%s\na\n\nb\n%s\n" % (START_MARKER, END_MARKER), encoding="utf-8")
            tight = block_lines(p)
            p.write_text("%s\n\n%s\n" % (START_MARKER, END_MARKER), encoding="utf-8")
            empty = block_lines(p)
        self.assertEqual(padded, ["a", "", "b"])  # only leading/trailing blanks go
        self.assertEqual(tight, padded)
        self.assertEqual(block_hash(tight), block_hash(padded))
        self.assertEqual(empty, [])

    def test_update_block_adds_blank_line_after_end_marker(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            p.write_text("# head\n\n%s\nold\n%s\n## 끝\n" % (START_MARKER, END_MARKER), encoding="utf-8")
            touching = update_block(p, ["new"], 15)
            p.write_text("# head\n\n%s\nold\n%s\n\n## 끝\n" % (START_MARKER, END_MARKER), encoding="utf-8")
            spaced = update_block(p, ["new"], 15)
        expected = "# head\n\n%s\n\nnew\n\n%s\n\n## 끝\n" % (START_MARKER, END_MARKER)
        self.assertEqual(touching, expected)
        self.assertEqual(spaced, expected)

    def test_update_block_with_no_lines_is_start_blank_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            fresh = update_block(p, [], 15)
            p.write_text("%s\n\nold1\nold2\n\n%s\n" % (START_MARKER, END_MARKER), encoding="utf-8")
            emptied = update_block(p, [], 15)
        self.assertEqual(fresh, "%s\n\n%s\n" % (START_MARKER, END_MARKER))
        self.assertEqual(emptied, fresh)

    def test_update_block_refuses_over_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            with self.assertRaises(LimitError):
                update_block(p, ["x"] * 16, 15)

    def test_update_block_refuses_when_existing_over_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "CLAUDE.md"
            body = "\n".join(["hand"] * 16)
            p.write_text("%s\n%s\n%s\n" % (START_MARKER, body, END_MARKER), encoding="utf-8")
            with self.assertRaises(LimitError) as ctx:
                update_block(p, ["x"], 15)
            p.write_text("%s\n%s\n" % (START_MARKER, START_MARKER), encoding="utf-8")
            with self.assertRaises(ValueError):
                update_block(p, ["x"], 15)
        self.assertIn("existing block over limit", str(ctx.exception))

    def test_update_block_preserves_crlf(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "AGENTS.md"
            p.write_bytes(b"# head\r\nkeep\r\n")
            appended = update_block(p, ["a"], 15)
            p.write_bytes(b"# head\r\n" + START_MARKER.encode() + b"\r\nold\r\n"
                          + END_MARKER.encode() + b"\r\ntail\r\n")
            replaced = update_block(p, ["n1", "n2"], 15)
            state = State()
            guarded_write(p, replaced, state, False)
            written = p.read_bytes()
        self.assertEqual(appended, "# head\r\nkeep\r\n\r\n%s\r\n\r\na\r\n\r\n%s\r\n"
                         % (START_MARKER, END_MARKER))
        self.assertEqual(replaced, "# head\r\n\r\n%s\r\n\r\nn1\r\nn2\r\n\r\n%s\r\n\r\ntail\r\n"
                         % (START_MARKER, END_MARKER))
        self.assertEqual(written, replaced.encode("utf-8"))

    def test_update_block_rejects_multiline_or_marker_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "AGENTS.md"
            for bad in ("a\nb", "a\rb", "x " + END_MARKER, START_MARKER):
                with self.assertRaises(ValueError):
                    update_block(p, [bad], 15)


class GuardedWriteTest(unittest.TestCase):
    def test_guarded_write_blocks_when_target_changed_since_last_deploy(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "sub" / "AGENTS.md"
            state = State()
            dry = guarded_write(p, "v1\n", state, True)
            dry_exists = p.exists()
            created = guarded_write(p, "v1\n", state, False)
            unchanged = guarded_write(p, "v1\n", state, False)
            updated = guarded_write(p, "v2\n", state, False)
            p.write_text("hand edit\n", encoding="utf-8")
            blocked = guarded_write(p, "v3\n", state, False)
            final = p.read_text(encoding="utf-8")
            leftovers = sorted(x.name for x in p.parent.iterdir())
        self.assertEqual((dry.status, dry_exists), ("created", False))
        self.assertEqual(created.status, "created")
        self.assertEqual((unchanged.status, unchanged.diff), ("unchanged", ""))
        self.assertEqual(updated.status, "updated")
        self.assertIn("-v1", updated.diff)
        self.assertIn("+v2", updated.diff)
        self.assertIn(str(p) + " (new)", updated.diff)
        self.assertEqual(blocked.status, "blocked")
        self.assertEqual(final, "hand edit\n")
        self.assertEqual(leftovers, ["AGENTS.md"])

    def test_guarded_write_through_symlink_keeps_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("old\n", encoding="utf-8")
            os.symlink("AGENTS.md", str(root / "CLAUDE.md"))
            result = guarded_write(root / "CLAUDE.md", "new\n", State(), False)
            still_link = (root / "CLAUDE.md").is_symlink()
            target = (root / "AGENTS.md").read_text(encoding="utf-8")
        self.assertEqual(result.status, "updated")
        self.assertTrue(still_link)
        self.assertEqual(target, "new\n")

    def test_hash_key_is_realpath(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / "real"
            real.mkdir()
            os.symlink("real", str(Path(tmp) / "alias"))
            state = State()
            guarded_write(real / "f.md", "v1\n", state, False)
            (real / "f.md").write_text("hand edit\n", encoding="utf-8")
            via_alias = guarded_write(Path(tmp) / "alias" / "f.md", "v2\n", state, False)
            final = (real / "f.md").read_text(encoding="utf-8")
            keys = list(state.deploy_hashes)
            expected_key = os.path.realpath(str(real / "f.md"))
        self.assertEqual(via_alias.status, "blocked")
        self.assertEqual(final, "hand edit\n")
        self.assertEqual(keys, [expected_key])

    def test_guarded_write_preserves_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            existing = Path(tmp) / "existing.md"
            existing.write_text("old\n", encoding="utf-8")
            os.chmod(str(existing), 0o644)
            guarded_write(existing, "new\n", State(), False)
            existing_mode = existing.stat().st_mode & 0o777
            fresh = Path(tmp) / "fresh.md"
            guarded_write(fresh, "x\n", State(), False)
            fresh_mode = fresh.stat().st_mode & 0o777
        self.assertEqual(existing_mode, 0o644)
        self.assertNotEqual(fresh_mode, 0o600)
        self.assertTrue(fresh_mode & 0o044)


class RulesFileTest(unittest.TestCase):
    def test_rules_file_content_emits_top_level_paths_first(self):
        meta = {"type": "rule", "scope": {"paths": ["a/**", "b/*.ts"], "tasks": []}}
        content = rules_file_content("o", meta, "x\n")
        # frontmatter must be the very first line: Claude Code ignores `paths:` otherwise
        self.assertTrue(content.startswith("---\npaths:\n  - \"a/**\"\n  - \"b/*.ts\"\ntype: rule\n"))
        self.assertIn("\n---\n<!-- generated from front-wiki/o -->\n\nx\n", content)

    def test_rules_file_content_quotes_glob_paths(self):
        meta = {"scope": {"paths": ["**/*.ts", "{src,lib}/**/*.tsx"]}}
        content = rules_file_content("o", meta, "x\n")
        self.assertIn('\n  - "**/*.ts"\n  - "{src,lib}/**/*.tsx"\n', content)
        self.assertEqual(frontmatter.parse(content)[0]["paths"], ["**/*.ts", "{src,lib}/**/*.tsx"])

    def test_rules_file_content_refuses_without_paths(self):
        for meta in ({}, {"scope": {"paths": [], "tasks": []}}, {"paths": ["top/**"]}):
            with self.assertRaises(ValueError):
                rules_file_content("o", meta, "x\n")

    def test_rules_file_content_refuses_over_15_lines(self):
        meta = {"type": "rule", "scope": {"paths": ["src/**/*.ts"], "tasks": []}}
        ok_body = "\n" + "\n".join(["line"] * 15) + "\n\n"
        content = rules_file_content("rules/foo.md", meta, ok_body)
        with self.assertRaises(LimitError):
            rules_file_content("rules/foo.md", meta, "\n".join(["line"] * 16))
        self.assertTrue(content.startswith("---\n"))
        meta_out, body_out = frontmatter.parse(content)
        self.assertEqual(meta_out, dict(paths=["src/**/*.ts"], **meta))
        self.assertTrue(body_out.startswith("<!-- generated from front-wiki/rules/foo.md -->\n"))
        self.assertEqual(deployed_page(content), (meta_out, ok_body))  # marker stripped, limit unaffected
        with tempfile.TemporaryDirectory() as tmp:
            rules = Path(tmp) / "rules"
            missing_total = rules_total_lines(rules)
            rules.mkdir()
            (rules / "fw-foo.md").write_text(content, encoding="utf-8")
            (rules / "fw-bar.md").write_text(rules_file_content("b", SCOPED, "a\n\nb\n"), encoding="utf-8")
            (rules / "other.md").write_text(content, encoding="utf-8")
            total = rules_total_lines(rules)
        self.assertEqual(missing_total, 0)
        self.assertEqual(total, 15 + 3)


class WriteDocTest(unittest.TestCase):
    def test_write_doc_uses_type_folder_and_topic_index_sections(self):
        meta_a = {"type": "rule", "topic": "쿠폰", "scope": {"paths": ["apps/shop", "libs/ui"]},
                  "evidence": {"count": 2, "last": "2026-09-01"}}
        body_a = "# A\n\n## 요지\n첫 문장입니다. 둘째 문장.\n\n## 근거\nx\n"
        meta_b = {"type": "fact", "topic": "배포·환경", "scope": {"paths": []}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".claude").mkdir()
            (root / ".claude" / "fw-project.json").write_text(
                '{"key": "acme-shop", "topics": ["쿠폰", "배포·환경"]}', encoding="utf-8")
            state = State()
            res_a = write_doc(root, "alpha", meta_a, body_a, state, False)[0]
            write_doc(root, "beta", meta_b, "# B\n본문만\n", state, False)
            write_doc(root, "gamma", dict(meta_b, type="incident", topic="쿠폰"), "## 요지\n사건.\n",
                      state, False)
            index = root / "docs/ai-context/index.md"
            before = index.read_text(encoding="utf-8")
            meta_a2 = dict(meta_a, evidence={"last": "2026-10-02"})
            body_a2 = "# A\n\n## 요지\n바뀐 요지\n이어지는 줄\n\n다음 문단\n"
            res_a2, res_idx2 = write_doc(root, "alpha", meta_a2, body_a2, state, False)
            doc = (root / "docs/ai-context/rule/alpha.md").read_text(encoding="utf-8")
            flat = (root / "docs/ai-context/alpha.md").exists()
            beta = (root / "docs/ai-context/fact/beta.md").exists()
            after = index.read_text(encoding="utf-8")
        self.assertEqual((res_a.status, res_a2.status, res_idx2.status), ("created", "updated", "updated"))
        self.assertEqual(res_a.path, os.path.realpath(str(Path(tmp) / "docs/ai-context/rule/alpha.md")))
        self.assertEqual(doc, frontmatter.dump(meta_a2, body_a2))
        self.assertFalse(flat)
        self.assertTrue(beta)
        # topics in the project's own order (쿠폰 before 배포·환경, against the alphabet), pages by slug inside a topic
        self.assertEqual(after.splitlines(), DOC_INDEX_PREAMBLE.split("\n") + ["",
            "## 쿠폰", "",
            "- [[rule/alpha]] — 바뀐 요지 이어지는 줄 (rule · apps/shop, libs/ui)",
            "- [[incident/gamma]] — 사건. (incident · -)", "",
            "## 배포·환경", "",
            "- [[fact/beta]] — - (fact · -)"])
        self.assertIn("- [[rule/alpha]] — 첫 문장입니다. (rule · apps/shop, libs/ui)", before)

    def test_index_round_trip_keeps_preamble_and_orders_topics(self):
        entries = [IndexEntry("b", "judgment", "검증·확인", "둘.", "-"),
                   IndexEntry("a", "design", "코드 설계·구현", "하나 (괄호 포함). ", "src/**, lib/*"),
                   IndexEntry("c", "judgment", "낯선 주제", "셋.", "-"),
                   IndexEntry("d", "judgment", "기타", "넷.", "-")]
        text = render_index("# 목차\n\n설명 한 줄.", entries, True, topics.WIKI_TOPICS)
        self.assertEqual(text.splitlines(), [
            "# 목차", "", "설명 한 줄.", "",
            "## 코드 설계·구현", "", "- [[design/a]] — 하나 (괄호 포함).  (design · src/**, lib/*)", "",
            "## 검증·확인", "", "- [[judgment/b]] — 둘. (judgment · -)", "",
            "## 낯선 주제", "", "- [[judgment/c]] — 셋. (judgment · -)", "",
            "## 기타", "", "- [[judgment/d]] — 넷. (judgment · -)"])
        preamble, parsed = parse_index(text)
        self.assertEqual(preamble, "# 목차\n\n설명 한 줄.")
        self.assertEqual(sorted(parsed, key=lambda e: e.slug), sorted(entries, key=lambda e: e.slug))
        self.assertEqual(render_index(preamble, parsed, True, topics.WIKI_TOPICS), text)
        self.assertEqual(render_index("", [], True), "")

    def test_index_with_upserts_drops_and_migrates_old_rows(self):
        old = ("---\ndeploy_root: /x\n---\n# shop\n\n| 페이지 | type | scope | 요약 |\n|---|---|---|---|\n"
               "| [[old]] | fact | - | 옛 요약 \\| 파이프. |\n")
        preamble, entries = parse_index(old)
        self.assertEqual(preamble, "---\ndeploy_root: /x\n---\n# shop")
        self.assertEqual(entries, [IndexEntry("old", "fact", "기타", "옛 요약 | 파이프.", "-")])
        out = index_with(old, "new", IndexEntry("new", "rule", "쿠폰", "새.", "src"), False)
        self.assertEqual(out, "---\ndeploy_root: /x\n---\n# shop\n\n## 쿠폰\n\n- [[new]] — 새. (rule · src)\n\n"
                              "## 기타\n\n- [[old]] — 옛 요약 | 파이프. (fact · -)\n")
        self.assertEqual(index_with(out, "old", None, False),
                         "---\ndeploy_root: /x\n---\n# shop\n\n## 쿠폰\n\n- [[new]] — 새. (rule · src)\n")
        doc_old = "## fact\n\n| 페이지 | scope | 요약 | 마지막 근거 |\n|---|---|---|---|\n| [[fact/f]] | - | y | - |\n"
        self.assertEqual(parse_index(doc_old), ("", [IndexEntry("f", "fact", "기타", "y", "-")]))
        self.assertEqual(index_with(None, "f", None, True, preamble="# 제목"), "# 제목\n")
        self.assertEqual(index_with(None, "f", IndexEntry("f", "fact", "쿠폰", "y", "-"),
                                    True, preamble="# 제목"),
                         "# 제목\n\n## 쿠폰\n\n- [[fact/f]] — y (fact · -)\n")

    def test_doc_layout_refuses_unknown_type(self):
        self.assertEqual(doc_rel("incident", "x"), "docs/ai-context/incident/x.md")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                write_doc(Path(tmp), "a", {"type": "convention"}, "x\n", State(), False)

    def test_write_doc_reports_blocked_index(self):
        meta = {"type": "fact", "scope": {"paths": []}}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = State()
            first = write_doc(root, "a", meta, "## 요지\n하나.\n", state, False)
            index = root / "docs/ai-context/index.md"
            index.write_text(index.read_text(encoding="utf-8") + "손으로 고침\n", encoding="utf-8")
            second = write_doc(root, "a", meta, "## 요지\n둘.\n", state, False)
            index_text = index.read_text(encoding="utf-8")
        self.assertEqual([r.status for r in first], ["created", "created"])
        self.assertEqual([r.status for r in second], ["updated", "blocked"])
        self.assertIn("손으로 고침", index_text)


class RemoveDeprecatedTest(unittest.TestCase):
    def test_remove_deprecated_moves_doc_and_strips_block_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = State()
            meta = {"type": "rule", "scope": {"paths": ["src"]}}
            write_doc(root, "old", meta, "## 요지\n낡음.\n", state, False)
            write_doc(root, "keep", meta, "## 요지\n유지.\n", state, False)
            rules = root / ".claude" / "rules"
            rules.mkdir(parents=True)
            (rules / "fw-old.md").write_text(rules_file_content("o", SCOPED, "x\n"), encoding="utf-8")
            (root / "AGENTS.md").write_text("# head\n", encoding="utf-8")
            os.symlink("AGENTS.md", str(root / "CLAUDE.md"))
            agents = root / "AGENTS.md"
            block = ["- 낡은 규칙 <!-- fw:old -->", "- 참고 [[rule/old]]", "- 유지 <!-- fw:keep -->"]
            guarded_write(agents, update_block(agents, block, 15), state, False)

            dry = remove_deprecated(root, "old", state, True)
            dry_untouched = (rules / "fw-old.md").exists() and (root / "docs/ai-context/rule/old.md").exists()
            results = remove_deprecated(root, "old", state, False)

            agents_text = agents.read_text(encoding="utf-8")
            index = (root / "docs/ai-context/index.md").read_text(encoding="utf-8")
            moved = (root / "docs/ai-context/deprecated/old.md").exists()
            original_gone = not (root / "docs/ai-context/rule/old.md").exists()
            rules_gone = not (rules / "fw-old.md").exists()
            claude_still_link = (root / "CLAUDE.md").is_symlink()
        self.assertTrue(dry_untouched)
        self.assertEqual(len(dry), len(results))
        self.assertIn("deleted", [r.status for r in results])
        self.assertTrue(rules_gone and moved and original_gone and claude_still_link)
        self.assertEqual(agents_text, "# head\n\n%s\n\n- 유지 <!-- fw:keep -->\n\n%s\n" % (START_MARKER, END_MARKER))
        self.assertNotIn("[[rule/old]]", index)
        self.assertIn("- [[rule/keep]] — 유지. (rule · src)", index)

    def test_remove_deprecated_refuses_to_clobber_existing_deprecated_doc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = State()
            meta = {"type": "fact", "scope": {"paths": []}}
            write_doc(root, "old", meta, "## 요지\n새.\n", state, False)
            older = root / "docs/ai-context/deprecated/old.md"
            older.parent.mkdir(parents=True)
            older.write_text("older retirement\n", encoding="utf-8")
            results = remove_deprecated(root, "old", state, False)
            older_text = older.read_text(encoding="utf-8")
            doc_still_there = (root / "docs/ai-context/fact/old.md").exists()
        self.assertEqual([r.status for r in results], ["updated", "blocked"])
        self.assertEqual(older_text, "older retirement\n")
        self.assertTrue(doc_still_there)



class GuardedBlockWriteTest(unittest.TestCase):
    def test_outside_block_edit_does_not_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "AGENTS.md"
            p.write_text("# agents\n", encoding="utf-8")
            state = State()
            first = guarded_block_write(p, ["a <!-- fw:a -->"], 10, state, False)
            p.write_text("팀원이 추가한 문단\n\n" + p.read_text(encoding="utf-8") + "끝에 붙은 줄\n",
                         encoding="utf-8")
            second = guarded_block_write(p, ["a <!-- fw:a -->", "b <!-- fw:b -->"], 10, state,
                                         False)
            text = p.read_text(encoding="utf-8")
        self.assertEqual((first.status, second.status), ("updated", "updated"))
        self.assertTrue(text.startswith("팀원이 추가한 문단\n\n# agents\n"))
        self.assertIn("b <!-- fw:b -->\n\n" + END_MARKER + "\n\n끝에 붙은 줄\n", text)

    def test_inside_block_hand_edit_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "AGENTS.md"
            state = State()
            created = guarded_block_write(p, ["a <!-- fw:a -->"], 10, state, False)
            p.write_text(p.read_text(encoding="utf-8").replace("a <!--", "손댄 a <!--"),
                         encoding="utf-8")
            blocked = guarded_block_write(p, ["a <!-- fw:a -->", "b <!-- fw:b -->"], 10, state,
                                          False)
            lines = block_lines(p)
        self.assertEqual((created.status, blocked.status), ("created", "blocked"))
        self.assertIn("+b <!-- fw:b -->", blocked.diff)
        self.assertEqual(lines, ["손댄 a <!-- fw:a -->"])

    def test_unchanged_lines_after_in_block_edit_are_blocked_not_adopted(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "AGENTS.md"
            state = State()
            guarded_block_write(p, ["a <!-- fw:a -->", "b <!-- fw:b -->"], 10, state, False)
            recorded = dict(state.deploy_hashes)
            p.write_text(p.read_text(encoding="utf-8").replace("b <!--", "손댄 b <!--"),
                         encoding="utf-8")
            lines = block_lines(p)  # requested lines equal the current ones
            result = guarded_block_write(p, lines, 10, state, False)
            blocked = would_block_block(p, lines, state)
        self.assertEqual(result.status, "blocked")
        self.assertTrue(blocked)
        self.assertEqual(state.deploy_hashes, recorded)

    def test_unchanged_block_without_recorded_hash_is_adopted(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "AGENTS.md"
            p.write_text("# x\n\n%s\n\na <!-- fw:a -->\n\n%s\n" % (START_MARKER, END_MARKER),
                         encoding="utf-8")
            state = State()
            result = guarded_block_write(p, ["a <!-- fw:a -->"], 10, state, False)
            key = block_key(p)
        self.assertEqual(result.status, "unchanged")
        self.assertEqual(state.deploy_hashes[key], block_hash(["a <!-- fw:a -->"]))

    def test_old_layout_block_with_same_lines_is_updated_not_blocked(self):
        lines = ["a <!-- fw:a -->", "b <!-- fw:b -->"]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "AGENTS.md"
            p.write_text("# x\n%s\n%s\n%s\ntail\n" % (START_MARKER, "\n".join(lines), END_MARKER),
                         encoding="utf-8")
            state = State()
            key = block_key(p)
            state.deploy_hashes[key] = block_hash(lines)  # recorded when the old layout was written
            blocked = would_block_block(p, lines, state)
            result = guarded_block_write(p, lines, 10, state, False)
            text = p.read_text(encoding="utf-8")
            again = guarded_block_write(p, lines, 10, state, False)
        self.assertFalse(blocked)
        self.assertEqual(result.status, "updated")
        self.assertEqual(text, "# x\n\n%s\n\n%s\n\n%s\n\ntail\n" % (START_MARKER, "\n".join(lines), END_MARKER))
        self.assertEqual(state.deploy_hashes[key], block_hash(lines))
        self.assertEqual(again.status, "unchanged")

    def test_would_block_mirrors_guarded_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "f.md"
            state = State()
            fresh = would_block(p, "x\n", state)
            guarded_write(p, "x\n", state, False)
            p.write_text("edited\n", encoding="utf-8")
            same = would_block(p, "edited\n", state)  # equal content is never blocked
            other = would_block(p, "y\n", state)
            status = guarded_write(p, "y\n", state, False).status
        self.assertEqual((fresh, same, other, status), (False, False, True, "blocked"))

    def test_dry_run_records_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "AGENTS.md"
            state = State()
            result = guarded_block_write(p, ["a <!-- fw:a -->"], 10, state, True)
            exists = p.exists()
        self.assertEqual((result.status, exists, state.deploy_hashes), ("created", False, {}))

    def test_limit_is_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(LimitError):
                guarded_block_write(Path(tmp) / "AGENTS.md", ["x"] * 3, 2, State(), False)


class CheckDeployRootTest(unittest.TestCase):
    def test_accepts_app_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "repo" / "apps" / "x"
            app.mkdir(parents=True)
            (Path(tmp) / "repo" / ".git").mkdir()
            self.assertEqual(check_deploy_root(str(app)), app)

    def test_refuses_relative(self):
        with self.assertRaises(ValueError) as ctx:
            check_deploy_root("apps/shop")
        self.assertIn("absolute", str(ctx.exception))

    def test_refuses_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError) as ctx:
                check_deploy_root(str(Path(tmp) / "nope"))
        self.assertIn("does not exist", str(ctx.exception))

    def test_refuses_git_dir_and_git_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo, worktree = Path(tmp) / "repo", Path(tmp) / "wt"
            (repo / ".git").mkdir(parents=True)
            worktree.mkdir()
            (worktree / ".git").write_text("gitdir: /x\n", encoding="utf-8")
            for root in (repo, worktree):
                with self.assertRaises(ValueError) as ctx:
                    check_deploy_root(str(root))
                self.assertIn(".git", str(ctx.exception))


    def test_single_app_allows_repo_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            worktree = Path(tmp)
            (worktree / ".git").write_text("gitdir: /x\n", encoding="utf-8")
            self.assertEqual(check_deploy_root(str(worktree), single_app=True), worktree)


if __name__ == "__main__":
    unittest.main()
