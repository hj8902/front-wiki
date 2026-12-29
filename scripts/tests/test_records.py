import json
import os
import unittest

from fwlib.records import SYSTEM_BLOCK_RE, assistant_text, user_text

FIXTURE_SESSION_A = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "fixtures", "projects", "-repo-a", "aaaa0001-0000-0000-0000-000000000001.jsonl",
)


def _load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


RECORDS = _load(FIXTURE_SESSION_A)
REC_TYPED = RECORDS[0]
REC_THINKING = RECORDS[1]
REC_ASSIST_TEXT = RECORDS[2]
REC_TOOL_USE = RECORDS[3]
REC_MIXED = RECORDS[4]
REC_TOOL_RESULT = RECORDS[5]
REC_SUGGESTION = RECORDS[6]
REC_META = RECORDS[7]
REC_PASTED = RECORDS[8]
REC_RELOCATED = RECORDS[9]
REC_LONG_ARROW = RECORDS[10]
REC_LONG_PLAIN = RECORDS[11]
REC_STR_COMMAND = RECORDS[12]


class UserTextTest(unittest.TestCase):
    def test_plain_string_content(self):
        self.assertEqual(user_text(REC_TYPED), "폴더 구조는 feature 단위로 잡으라고 했잖아")

    def test_system_block_is_dropped_but_utterance_kept(self):
        self.assertEqual(user_text(REC_MIXED), "아니, 그게 아니라 BE 값을 기준으로 하지 말고 기획 의도를 봐야지")

    def test_pasted_content_is_kept(self):
        text = user_text(REC_PASTED)
        self.assertIn("<pasted_content", text)
        self.assertTrue(text.endswith("이거 확인해줘 -> 틀렸어"))

    def test_tool_result_only_is_not_utterance(self):
        self.assertIsNone(user_text(REC_TOOL_RESULT))

    def test_suggestion_accepted_is_excluded(self):
        self.assertIsNone(user_text(REC_SUGGESTION))

    def test_is_meta_is_excluded(self):
        self.assertIsNone(user_text(REC_META))

    def test_non_user_records_are_not_utterances(self):
        self.assertIsNone(user_text(REC_ASSIST_TEXT))
        self.assertIsNone(user_text(REC_RELOCATED))

    def test_sidechain_compact_summary_and_system_source_are_excluded(self):
        for override in ({"isSidechain": True}, {"isCompactSummary": True}, {"promptSource": "system"}):
            self.assertIsNone(user_text(dict(REC_TYPED, **override)), override)

    def test_string_content_system_injection_is_excluded(self):
        self.assertIsNone(user_text(REC_STR_COMMAND))

    def test_whitespace_only_string_content_is_none(self):
        rec = dict(REC_TYPED, message={"role": "user", "content": "  \n\t "})
        self.assertIsNone(user_text(rec))

    def test_null_text_block_does_not_raise(self):
        rec = dict(REC_MIXED, message={"role": "user", "content": [
            {"type": "text", "text": None}, {"type": "text", "text": "진짜 발화"}]})
        self.assertEqual(user_text(rec).strip(), "진짜 발화")

    def test_only_system_blocks_is_none(self):
        rec = dict(REC_MIXED, message={"role": "user", "content": REC_MIXED["message"]["content"][:1]})
        self.assertIsNone(user_text(rec))

    def test_long_records_are_returned_whole(self):
        self.assertGreater(len(user_text(REC_LONG_ARROW)), 2000)
        self.assertIn("->", user_text(REC_LONG_ARROW))
        self.assertGreater(len(user_text(REC_LONG_PLAIN)), 2000)
        self.assertNotIn("->", user_text(REC_LONG_PLAIN))


class AssistantTextTest(unittest.TestCase):
    def test_assistant_text_skips_thinking(self):
        self.assertIsNone(assistant_text(REC_THINKING))
        self.assertEqual(assistant_text(REC_ASSIST_TEXT), "…")

    def test_tool_use_has_no_text(self):
        self.assertIsNone(assistant_text(REC_TOOL_USE))

    def test_user_record_is_not_assistant_text(self):
        self.assertIsNone(assistant_text(REC_TYPED))


class SystemBlockReTest(unittest.TestCase):
    def test_matches_system_block_not_paste(self):
        self.assertTrue(SYSTEM_BLOCK_RE.match("  <system-reminder>x</system-reminder>"))
        self.assertIsNone(SYSTEM_BLOCK_RE.match("<pasted_content id=\"x\">본문</pasted_content>"))
        self.assertIsNone(SYSTEM_BLOCK_RE.match("그냥 발화"))


if __name__ == "__main__":
    unittest.main()
