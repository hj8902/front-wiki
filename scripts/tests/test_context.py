import unittest
from pathlib import Path

from fwlib.context import previous_assistant_text
from fwlib.sessions import read_records

FIXTURE_SESSION_A = (Path(__file__).resolve().parent / "fixtures" / "projects" / "-repo-a"
                     / "aaaa0001-0000-0000-0000-000000000001.jsonl")

RECORDS = [rec for _, rec in read_records(FIXTURE_SESSION_A)]
BY_UUID = {rec["uuid"]: rec for rec in RECORDS if rec.get("uuid")}
REC_TYPED = RECORDS[0]
REC_ASSIST_TEXT = RECORDS[2]
REC_MIXED = RECORDS[4]


class PreviousAssistantTextTest(unittest.TestCase):
    def test_previous_assistant_skips_tool_use_and_thinking(self):
        self.assertEqual(previous_assistant_text(BY_UUID, REC_MIXED), "…")

    def test_no_assistant_ancestor_gives_empty(self):
        self.assertEqual(previous_assistant_text(BY_UUID, REC_TYPED), "")

    def test_missing_parent_gives_empty(self):
        self.assertEqual(previous_assistant_text(BY_UUID, {"parentUuid": "nope"}), "")

    def test_text_is_truncated_to_limit(self):
        long_rec = dict(REC_ASSIST_TEXT, uuid="long",
                        message={"content": [{"type": "text", "text": "x" * 1000}]})
        child = {"type": "user", "parentUuid": "long"}
        self.assertEqual(previous_assistant_text({"long": long_rec}, child), "x" * 800)
        self.assertEqual(previous_assistant_text({"long": long_rec}, child, limit=5), "xxxxx")


if __name__ == "__main__":
    unittest.main()
