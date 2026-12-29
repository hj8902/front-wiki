import tempfile
import unittest
from pathlib import Path

from fwlib.sessions import FileMeta, find_session_files, link_roots, read_records, scan_meta

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "projects"
A_ID = "aaaa0001-0000-0000-0000-000000000001"
B_ID = "aaaa0002-0000-0000-0000-000000000002"
C_ID = "aaaa0003-0000-0000-0000-000000000003"


def _meta(session_id, first_ts, continued_in=(), parent=None, uuids=()):
    return FileMeta(path=Path(session_id + ".jsonl"), session_id=session_id, first_ts=first_ts,
                    continued_in=list(continued_in), first_user_parent=parent, uuids=set(uuids))


class FindSessionFilesTest(unittest.TestCase):
    def test_find_excludes_subagents_and_superseded(self):
        names = {p.parent.name + "/" + p.name for p in find_session_files(FIXTURE)}
        self.assertNotIn("subagents/agent-1.jsonl", {n.split("/", 1)[1] for n in names})
        self.assertNotIn("subagents/agent-1.jsonl", names)
        self.assertFalse(any(".superseded-" in n for n in names))

    def test_find_lists_top_level_session_files_sorted(self):
        self.assertEqual(
            [p.name for p in find_session_files(FIXTURE)],
            [A_ID + ".jsonl", B_ID + ".jsonl", C_ID + ".jsonl"],
        )


class ReadRecordsTest(unittest.TestCase):
    def test_truncated_last_line_is_skipped_and_cursor_stays(self):
        rows = list(read_records(FIXTURE / "-repo-a" / (C_ID + ".jsonl")))
        self.assertEqual(rows[-1][0], 1)   # 2번째 줄(잘림)은 포함되지 않음
        self.assertEqual(len(rows), 1)

    def test_line_numbers_are_one_based_and_start_line_skips(self):
        path = FIXTURE / "-repo-a" / (A_ID + ".jsonl")
        rows = list(read_records(path))
        self.assertEqual([n for n, _ in rows], list(range(1, 15)))
        resumed = list(read_records(path, start_line=12))
        self.assertEqual([n for n, _ in resumed], [13, 14])
        self.assertEqual(resumed[-1][1]["type"], "continued-in")
        self.assertEqual(list(read_records(path, start_line=14)), [])

    def test_stops_at_bad_line_without_reading_past_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.jsonl"
            path.write_text('{"a": 1}\n\n{broken\n{"a": 3}\n', encoding="utf-8")
            rows = list(read_records(path))
        self.assertEqual(rows, [(1, {"a": 1})])

    def test_undecodable_byte_does_not_abort(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.jsonl"
            path.write_bytes(b'{"t": "x\xff"}\n{"a": 2}\n')
            rows = list(read_records(path))
        self.assertEqual([n for n, _ in rows], [1, 2])


class ScanMetaTest(unittest.TestCase):
    def test_scan_meta_of_continued_session(self):
        meta = scan_meta(FIXTURE / "-repo-a" / (A_ID + ".jsonl"))
        self.assertEqual(meta.session_id, A_ID)
        self.assertEqual(meta.first_ts, "2026-10-01T01:01:00.000Z")
        self.assertEqual(meta.continued_in, [B_ID])
        self.assertIsNone(meta.first_user_parent)
        self.assertIn("a1000002-0000-4000-8000-000000000002", meta.uuids)  # assistant uuid too
        self.assertEqual(len(meta.uuids), 12)

    def test_scan_meta_of_continuation(self):
        meta = scan_meta(FIXTURE / "-repo-a" / (B_ID + ".jsonl"))
        self.assertIsNone(meta.first_user_parent)  # faithful copy of A's head record
        self.assertEqual(meta.continued_in, [])
        self.assertIn("b2000002-0000-4000-8000-000000000002", meta.uuids)


class LinkRootsTest(unittest.TestCase):
    def test_link_roots_via_continued_in_and_parent_uuid(self):
        roots = link_roots([scan_meta(p) for p in find_session_files(FIXTURE)])
        self.assertEqual(roots[B_ID], A_ID)
        self.assertEqual(roots[A_ID], A_ID)
        self.assertEqual(roots[C_ID], C_ID)

    def test_parent_uuid_edge_alone_links(self):
        roots = link_roots([
            _meta("s1", "2026-01-01T00:00:00Z", uuids={"u1"}),
            _meta("s2", "2026-01-02T00:00:00Z", parent="u1", uuids={"u2"}),
        ])
        self.assertEqual(roots, {"s1": "s1", "s2": "s1"})

    def test_chain_resolves_to_earliest_and_own_uuids_do_not_link(self):
        roots = link_roots([
            _meta("s3", "2026-01-03T00:00:00Z", parent="u3", uuids={"u3"}),
            _meta("s2", "2026-01-02T00:00:00Z", continued_in=["s3"]),
            _meta("s1", "2026-01-01T00:00:00Z", continued_in=["s2"]),
            _meta("x", "2026-01-01T00:00:00Z", parent="ux", uuids={"ux"}),
        ])
        self.assertEqual(roots, {"s1": "s1", "s2": "s1", "s3": "s1", "x": "x"})

    def test_tied_first_ts_prefers_predecessor(self):
        # A continuation duplicates earlier records, so first_ts ties are normal.
        roots = link_roots([
            _meta("b-old", "2026-01-01T00:00:00Z", continued_in=["a-new"]),
            _meta("a-new", "2026-01-01T00:00:00Z"),
        ])
        self.assertEqual(roots, {"b-old": "b-old", "a-new": "b-old"})

    def test_local_parent_copied_into_continuation_does_not_demote_root(self):
        # The root's first user parent is one of its own records; the continuation
        # copies that record. Root id sorts AFTER the continuation id on purpose.
        roots = link_roots([
            _meta("zzzz-root", "2026-01-01T00:00:00Z", parent="u0", uuids={"u0", "u1"}),
            _meta("aaaa-cont", "2026-01-01T00:00:00Z", parent="u0", uuids={"u0", "u1", "u2"}),
        ])
        self.assertEqual(roots, {"zzzz-root": "zzzz-root", "aaaa-cont": "zzzz-root"})

    def test_shared_uuid_alone_links(self):
        roots = link_roots([
            _meta("s2", "2026-01-02T00:00:00Z", uuids={"shared", "u2"}),
            _meta("s1", "2026-01-01T00:00:00Z", uuids={"shared", "u1"}),
            _meta("s3", "2026-01-03T00:00:00Z", uuids={"u3"}),
        ])
        self.assertEqual(roots, {"s1": "s1", "s2": "s1", "s3": "s3"})

    def test_faithful_fixture_copy_links_without_continued_in(self):
        metas = [scan_meta(p) for p in find_session_files(FIXTURE)]
        for m in metas:
            m.continued_in = []
        roots = link_roots(metas)
        self.assertEqual(roots[B_ID], A_ID)
        self.assertEqual(roots[A_ID], A_ID)

    def test_continued_in_unknown_session_is_ignored(self):
        self.assertEqual(link_roots([_meta("s1", "t", continued_in=["gone"])]), {"s1": "s1"})


if __name__ == "__main__":
    unittest.main()
