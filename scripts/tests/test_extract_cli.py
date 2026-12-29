import json
import tempfile
import unittest
from pathlib import Path

import extract
from fwlib import rawout

FIXTURE_PROJECTS = Path(__file__).resolve().parent / "fixtures" / "projects"
# Virtual: the fixture cwds use the worktree form, which resolves without disk access.
FIXTURE_REPOS = Path("/Users/x/Documents/repositories")
A_ID = "aaaa0001-0000-0000-0000-000000000001"


class ExtractCliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_local = Path(self._tmp.name) / "_local"

    def tearDown(self):
        self._tmp.cleanup()

    def test_extract_cli_on_fixture(self):
        s = extract.run(FIXTURE_PROJECTS, self.tmp_local, FIXTURE_REPOS)
        self.assertEqual(s.files, 3)
        self.assertEqual(s.root_sessions, 2)        # A·B가 하나로, 0003은 단독
        self.assertEqual(s.dedup_skipped, 9)        # B가 복제한 A의 user 레코드
        self.assertEqual(s.new_candidates, 5)       # typed교정, mixed, pasted->, 장문->, B의 새 교정
        again = extract.run(FIXTURE_PROJECTS, self.tmp_local, FIXTURE_REPOS)
        self.assertEqual((again.new_candidates, again.dedup_skipped), (0, 0))

    def test_raw_file_goes_to_root_session(self):
        extract.run(FIXTURE_PROJECTS, self.tmp_local, FIXTURE_REPOS)
        raw = self.tmp_local / "raw"
        self.assertEqual([p.name for p in raw.iterdir()], ["2026-10-01-acme_front-shop-aaaa0001.md"])
        sections = list(rawout.iter_sections(raw))
        self.assertEqual([s.uuid8 for s in sections],
                         ["a1000001", "a1000005", "a1000009", "a1000010", "b2000001"])
        self.assertEqual([s.fields["turn"] for s in sections], ["1", "2", "6", "7", "10"])
        self.assertTrue(all(s.root_session == A_ID for s in sections))
        b_section = sections[-1]
        self.assertEqual(b_section.fields["session"], "aaaa0002-0000-0000-0000-000000000002")
        self.assertTrue(b_section.fields["file"].endswith("aaaa0002-0000-0000-0000-000000000002.jsonl:14"))
        self.assertEqual(b_section.text, "아니, 그건 지시한 적 없어")
        self.assertEqual(sections[1].prev, "…")     # mixed: 직전 AI 텍스트
        self.assertEqual(sections[1].fields["repo"], "acme_front")
        self.assertEqual(sections[1].fields["branch"], "abc-1")
        state = json.loads((self.tmp_local / "state.json").read_text(encoding="utf-8"))
        cursors = {Path(k).name: v for k, v in state["cursors"].items()}
        self.assertEqual(cursors[A_ID + ".jsonl"], 14)
        self.assertEqual(cursors["aaaa0003-0000-0000-0000-000000000003.jsonl"], 1)

    def test_dry_run_writes_nothing(self):
        s = extract.run(FIXTURE_PROJECTS, self.tmp_local, FIXTURE_REPOS, dry_run=True)
        self.assertEqual(s.new_candidates, 5)
        self.assertFalse(self.tmp_local.exists())


class WrongFolderTest(unittest.TestCase):
    def test_what_was_said_in_an_unknown_folder_is_read_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp).resolve()
            app = tmp / "repos" / "front" / "apps" / "shop"
            (tmp / "repos" / "front" / ".git").mkdir(parents=True)
            (app / ".claude").mkdir(parents=True)
            (app / ".claude" / "fw-project.json").write_text('{"key": "acme-shop"}', encoding="utf-8")
            log = tmp / "sessions" / "-x" / "s1.jsonl"
            log.parent.mkdir(parents=True)
            log.write_text(json.dumps({
                "type": "user", "uuid": "11111111-1", "sessionId": "s1", "cwd": str(app),
                "timestamp": "2026-12-29T00:00:00Z",
                "message": {"role": "user", "content": "아니 앞으로는 항상 이렇게 해. 규칙으로 기억해줘"}}) + "\n", encoding="utf-8")
            local = tmp / "_local"

            def new(root):
                return extract.run(log.parent.parent, local, root, keys=["acme-shop"]).new_candidates

            self.assertEqual(new(tmp / "other"), 0)
            (local / "setup.json").write_text(json.dumps({"repos": str(tmp / "repos")}), encoding="utf-8")
            root = extract.repos_folder(local)
            self.assertEqual((new(root), new(root)), (1, 0))
