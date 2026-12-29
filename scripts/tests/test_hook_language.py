import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS)

import hook_language as hl  # noqa: E402


class NeedsKoreanTest(unittest.TestCase):
    def test_english_prose_needs_korean(self):
        self.assertTrue(hl.needs_korean("The rename to order-agency is done in desk and shop."))

    def test_korean_or_mixed_passes(self):
        self.assertFalse(hl.needs_korean("앱은 stg에 다시 배포했습니다."))
        self.assertFalse(hl.needs_korean("pushed `1a2b3c4d` to xyz-19 — 배포 대기 중"))

    def test_english_answer_that_quotes_korean_needs_korean(self):
        self.assertTrue(hl.needs_korean(
            "Yes, the API spec describes it that way. I'm quoting the generated code's descriptions.\n"
            "- Coupon lookup, the point value: PARTNER=#14 확인 시트 제휴사 제공(배송 연결 요청 시)\n"
            "- List fetch (A01): returns whether the user already joined."))
        self.assertTrue(hl.needs_korean("Now the notice route for the two 안내 screens."))

    def test_korean_with_english_terms_passes(self):
        self.assertFalse(hl.needs_korean("CI 10개가 전부 통과했고 claude-review 지적도 없다."))
        self.assertFalse(hl.needs_korean("CouponBottomSheet applyAllOnConfirm defaultChecked groups 를 확인했다"))
        self.assertFalse(hl.needs_korean("release merge 뒤 stg 저장 확인이 남았습니다."))

    def test_code_paths_and_identifiers_pass(self):
        self.assertFalse(hl.needs_korean("`pnpm lint && pnpm type-check`"))
        self.assertFalse(hl.needs_korean("scripts/fwlib/verify.py https://example.com/a/b"))
        self.assertFalse(hl.needs_korean("ABC-254"))
        self.assertFalse(hl.needs_korean("```\nthe quick brown fox jumps\n```"))
        self.assertFalse(hl.needs_korean(""))
        self.assertFalse(hl.needs_korean(None))


class DecideTest(unittest.TestCase):
    def test_wrap_up_english_recap_is_denied(self):
        out = hl.decide({"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_turn__wrap_up",
                         "tool_input": {"recap": "The stg deploy is still running, nothing verified.",
                                        "actions": [{"label": "네"}]}})
        spec = out["hookSpecificOutput"]
        self.assertEqual(spec["permissionDecision"], "deny")
        self.assertIn("recap", spec["permissionDecisionReason"])

    def test_wrap_up_korean_passes(self):
        self.assertIsNone(hl.decide({"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_turn__wrap_up",
                                     "tool_input": {"recap": "stg에 올렸습니다.", "ask": "커밋할까요?"}}))

    def test_plan_names_the_english_step(self):
        out = hl.decide({"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_turn__update_plan",
                         "tool_input": {"items": [{"content": "기존 훅 확인"},
                                                  {"content": "Run the lint and type checks"}]}})
        reason = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("items[2]", reason)
        self.assertNotIn("items[1]", reason)

    def test_plan_items_sent_as_json_string(self):
        items = json.dumps([{"content": "Look at how hooks are set up"}])
        out = hl.decide({"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_turn__update_plan",
                         "tool_input": {"items": items}})
        self.assertIsNotNone(out)

    def test_advance_only_and_other_tools_pass(self):
        self.assertIsNone(hl.decide({"hook_event_name": "PreToolUse", "tool_name": "mcp__ccd_turn__update_plan",
                                     "tool_input": {"advance": True}}))
        self.assertIsNone(hl.decide({"hook_event_name": "PreToolUse", "tool_name": "Read",
                                     "tool_input": {"file_path": "/a/b.py"}}))

    def test_tool_description_needs_korean(self):
        out = hl.decide({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                         "tool_input": {"command": "ls", "description": "List all the files here"}})
        self.assertIn("description", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(hl.decide({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                     "tool_input": {"command": "ls -la the whole folder now",
                                                    "description": "파일 목록 보기"}}))
        self.assertIsNotNone(hl.decide({"hook_event_name": "PreToolUse", "tool_name": "mcp__Claude_Browser__computer",
                                        "tool_input": {"action": "left_click", "action_summary": "Opens the Filters menu"}}))

    def test_subagent_calls_are_not_checked(self):
        self.assertIsNone(hl.decide({"hook_event_name": "PreToolUse", "tool_name": "Bash", "agent_id": "a1",
                                     "tool_input": {"command": "ls", "description": "List all the files here"}}))

    def _transcript(self, rows):
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def _call(self, path):
        return hl.decide({"hook_event_name": "PreToolUse", "tool_name": "Bash", "transcript_path": path,
                          "tool_input": {"command": "ls", "description": "목록 보기"}})

    @staticmethod
    def _assistant(block):
        return {"type": "assistant", "message": {"content": [block]}}

    def test_english_progress_sentence_before_the_call_is_denied(self):
        text = self._assistant({"type": "text", "text": "Types and lint pass. Running tests and build."})
        use = self._assistant({"type": "tool_use", "name": "Bash", "input": {"command": "ls"}})
        result = {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}}
        out = self._call(self._transcript([result, text, use]))
        self.assertIn("진행 문장", out["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNotNone(self._call(self._transcript([result, text])))

    def test_progress_check_passes_after_a_result_or_in_korean(self):
        english = self._assistant({"type": "text", "text": "Types and lint pass. Running tests and build."})
        korean = self._assistant({"type": "text", "text": "타입과 린트가 통과했습니다."})
        use = self._assistant({"type": "tool_use", "name": "Bash", "input": {"command": "ls"}})
        result = {"type": "user", "message": {"content": [{"type": "tool_result", "content": "denied"}]}}
        side = dict(english, isSidechain=True)
        self.assertIsNone(self._call(self._transcript([english, use, result, use])))
        self.assertIsNone(self._call(self._transcript([english, use, result, korean, use])))
        self.assertIsNone(self._call(self._transcript([result, korean, side, use])))
        self.assertIsNone(self._call("/no/such/file.jsonl"))

    def test_stop_blocks_english_once(self):
        event = {"hook_event_name": "Stop", "last_assistant_message": "All done, the tests pass now."}
        self.assertEqual(hl.decide(event)["decision"], "block")
        self.assertIsNone(hl.decide(dict(event, stop_hook_active=True)))

    def test_stop_reads_transcript_when_no_message_field(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {"content": "hi"}}) + "\n")
            f.write(json.dumps({"type": "assistant", "message": {"content": [
                {"type": "text", "text": "Everything is committed and pushed now."}]}}) + "\n")
            path = f.name
        try:
            self.assertEqual(hl.decide({"hook_event_name": "Stop", "transcript_path": path})["decision"], "block")
        finally:
            os.unlink(path)

    def test_stop_passes_korean_and_empty(self):
        self.assertIsNone(hl.decide({"hook_event_name": "Stop", "last_assistant_message": "커밋했습니다."}))
        self.assertIsNone(hl.decide({"hook_event_name": "Stop", "last_assistant_message": ""}))


class CliTest(unittest.TestCase):
    def _run(self, payload, env=None):
        full = dict(os.environ, **(env or {}))
        done = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "hook_language.py")],
                              input=payload, stdout=subprocess.PIPE, universal_newlines=True, env=full)
        return done.returncode, done.stdout

    def test_prints_deny_json_and_exits_zero(self):
        code, out = self._run(json.dumps({"hook_event_name": "Stop",
                                          "last_assistant_message": "This is plain English text."}))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["decision"], "block")

    def test_broken_input_and_off_switch_are_silent(self):
        self.assertEqual(self._run("not json"), (0, ""))
        payload = json.dumps({"hook_event_name": "Stop", "last_assistant_message": "This is plain English text."})
        self.assertEqual(self._run(payload, {"FRONT_WIKI_LANG_HOOK": "off"}), (0, ""))


if __name__ == "__main__":
    unittest.main()
