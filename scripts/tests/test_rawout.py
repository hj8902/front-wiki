import tempfile
import unittest
from pathlib import Path

from fwlib import frontmatter, rawout
from fwlib.rawout import RawCandidate

ROOT = "aaaa0001-0000-0000-0000-000000000001"


def _cand(uuid, text, **kw):
    fields = dict(uuid=uuid, root_session=ROOT, session_id="aaaa0002-0000-0000-0000-000000000002",
                  timestamp="2026-10-01T02:00:00.000Z", repo="acme_front", branch="abc-1",
                  key="shop", cwd="/c", file="/p/b.jsonl", line=14, turn=10, text=text,
                  prev_assistant="이전 답변", kinds=["explanation", "correction"], arrow=False,
                  weight=[], source="raw")
    fields.update(kw)
    return RawCandidate(**fields)


class RawOutTest(unittest.TestCase):
    def test_rawout_appends_section_and_marks_digested(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            first = _cand("b2000001-0000-4000-8000-000000000001", "아니, 그건 지시한 적 없어\n## 제목 같은 줄")
            counts = rawout.append(raw, [first], root_dates={ROOT: "2026-10-01"})
            path = raw / "2026-10-01-shop-aaaa0001.md"
            self.assertEqual(counts, {path: 1})
            text = path.read_text(encoding="utf-8")
            meta, body = frontmatter.parse(text)
            self.assertEqual((meta["key"], meta["root_session"]), ("shop", ROOT))
            self.assertIn("created", meta)
            self.assertIn(
                "## b2000001\n"
                "digested: false\n"
                "uuid: b2000001-0000-4000-8000-000000000001 | session: aaaa0002-0000-0000-0000-000000000002"
                " | time: 2026-10-01T02:00:00.000Z | file: /p/b.jsonl:14 | turn: 10"
                " | repo: acme_front | branch: abc-1 | kinds: correction,explanation"
                " | arrow: false | weight:  | source: raw\n"
                "### 직전 AI\n이전 답변\n### 발화\n아니, 그건 지시한 적 없어\n## 제목 같은 줄\n",
                body)

            second = _cand("c3000001-0000-4000-8000-000000000001", "두 번째", arrow=True,
                           weight=["항상"], prev_assistant="")
            counts = rawout.append(raw, [second, first], root_dates={ROOT: "2026-10-01"})
            self.assertEqual(counts, {path: 1})                 # first already present

            sections = list(rawout.iter_sections(raw))
            self.assertEqual([s.uuid8 for s in sections], ["b2000001", "c3000001"])
            self.assertEqual([s.digested for s in sections], [False, False])
            self.assertEqual(sections[0].text, "아니, 그건 지시한 적 없어\n## 제목 같은 줄")
            self.assertEqual(sections[0].prev, "이전 답변")
            self.assertEqual(sections[0].root_session, ROOT)
            self.assertEqual(sections[0].fields["file"], "/p/b.jsonl:14")
            self.assertEqual(sections[0].fields["kinds"], "correction,explanation")
            self.assertEqual(sections[1].fields["weight"], "항상")
            self.assertEqual(sections[1].fields["arrow"], "true")
            self.assertEqual(sections[1].prev, "")
            self.assertEqual(sections[1].path, path)

            before = path.read_text(encoding="utf-8")
            rawout.mark_digested(path, "c3000001")
            after = path.read_text(encoding="utf-8")
            self.assertEqual([s.digested for s in rawout.iter_sections(raw)], [False, True])
            self.assertEqual(after, before.replace(
                "## c3000001\ndigested: false\n", "## c3000001\ndigested: true\n"))

    def test_body_with_pasted_section_roundtrips(self):
        text = "pasted:\n## deadbeef\ndigested: false\nuuid: zzz | session: q\n### 발화\ninner"
        prev = "AI가 쓴 줄\n### 직전 AI\n### 발화\n끝"
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            counts = rawout.append(raw, [_cand("b2000001-0000-4000-8000-000000000001", text,
                                               prev_assistant=prev)])
            (path,) = counts
            sections = list(rawout.iter_sections(raw))
            self.assertEqual(len(sections), 1)
            self.assertEqual((sections[0].uuid8, sections[0].text, sections[0].prev),
                             ("b2000001", text, prev))
            with self.assertRaises(KeyError):
                rawout.mark_digested(path, "deadbeef")

    def test_body_line_starting_with_backslash_roundtrips(self):
        text = "\\path\\to\n\\## deadbeef\n\\\\double\nplain \\ mid"
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            rawout.append(raw, [_cand("b2000001-0000-4000-8000-000000000001", text,
                                      prev_assistant="\\x")])
            (section,) = rawout.iter_sections(raw)
        self.assertEqual((section.text, section.prev), (text, "\\x"))

    def test_append_with_file_name_forces_one_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            a = _cand("c3000001-0000-4000-8000-000000000001", "하나", root_session="r1")
            b = _cand("c3000002-0000-4000-8000-000000000002", "둘", root_session="r2")
            counts = rawout.append(raw, [a, b], file_name="import-x.md")
            path = raw / "import-x.md"
            self.assertEqual(counts, {path: 2})
            self.assertEqual([p.name for p in raw.iterdir()], ["import-x.md"])
            meta, _ = frontmatter.parse(path.read_text(encoding="utf-8"))
            self.assertEqual((meta["key"], meta["root_session"]), ("shop", ""))
            again = rawout.append(raw, [a], file_name="import-x.md")
            self.assertEqual(again, {})
            self.assertEqual(len(list(rawout.iter_sections(raw))), 2)

    def test_iter_sections_on_missing_dir_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(list(rawout.iter_sections(Path(tmp) / "raw")), [])
