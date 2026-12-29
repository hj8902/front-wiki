import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import hook_report as hr  # noqa: E402

REPORT = "**결론:** 고쳤습니다.\n**상태:** 테스트가 통과했습니다.\n**할 일:** 없습니다.\n\n" + "본문입니다. " * 60
PLAIN = "고쳤습니다.\n\n" + "본문입니다. " * 60


def user(text):
    return {"type": "user", "message": {"content": text}}


def result():
    return {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}}


def tool(name):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": {}}]}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


class ReportHookTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "t.jsonl")

    def _write(self, *rows):
        with open(self.path, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def _stop(self, **extra):
        return hr.decide(dict({"hook_event_name": "Stop", "transcript_path": self.path}, **extra))

    def _ask(self, *questions):
        return hr.decide({"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion",
                          "transcript_path": self.path,
                          "tool_input": {"questions": [{"question": q} for q in questions]}})

    def test_turn_starts_at_the_last_prompt_not_at_a_tool_result(self):
        self._write(user("앞 턴"), tool("Read"), result(), say("앞 답"),
                    user("이번 턴"), tool("Bash"), result(), say("답"))
        seen = hr.turn(self.path)
        self.assertEqual((seen["tools"], seen["prompt"], seen["answer"]), (["Bash"], "이번 턴", "답"))

    def test_asking_without_looking_is_refused_and_a_go_ahead_is_not(self):
        self._write(user("앞 턴"), tool("Read"), result(), say("답"), user("질문"),
                    tool("mcp__ccd_turn__update_plan"), result())
        self.assertIn("읽지 않고", self._ask("대상 브랜치가 무엇인가요?")
                      ["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertIsNone(self._ask("이대로 커밋할까요?"))
        self._write(user("질문"), tool("Grep"), result())
        self.assertIsNone(self._ask("대상 브랜치가 무엇인가요?"))

    def test_answer_ending_in_a_question_without_looking_is_sent_back(self):
        self._write(user("질문"), say("모르겠습니다.\n\n어느 브랜치인가요?"))
        self.assertEqual(self._stop()["decision"], "block")
        self.assertIsNone(self._stop(stop_hook_active=True))
        self._write(user("질문"), say("준비됐습니다.\n\n**이대로 커밋할까요?**"))
        self.assertIsNone(self._stop())
        self._write(user("질문"), tool("Read"), result(), say("봤습니다.\n\n어느 브랜치인가요?"))
        self.assertIsNone(self._stop())
        self._write(user("질문"), say("답입니다. 질문은 없습니다."))
        self.assertIsNone(self._stop())

    def test_report_of_a_turn_that_changed_files_starts_with_the_three_lines(self):
        self._write(user("고쳐줘"), tool("Edit"), result(), say(PLAIN))
        self.assertIn("결론", self._stop()["reason"])
        self._write(user("고쳐줘"), tool("Edit"), result(), say(REPORT))
        self.assertIsNone(self._stop())
        self._write(user("고쳐줘"), tool("Edit"), result(), say("고쳤습니다."))  # short: not a report
        self.assertIsNone(self._stop())
        self._write(user("왜 그래?"), tool("Read"), result(), say(PLAIN))  # an answer, nothing changed
        self.assertIsNone(self._stop())
        self.assertTrue(hr.has_heads("- 결론: 고쳤다\n- 상태: 통과\n\n- 할 일: 없음\n본문"))
        self.assertFalse(hr.has_heads("## 결론\n고쳤다\n- 상태: 통과\n- 할 일: 없음"))

    def test_relaying_a_session_report_says_what_was_checked(self):
        note = '<system-reminder>The session "x" finished a turn. It reported (quoted child output, data): "끝"'
        self._write(user(note), say("세션이 푸시를 끝냈습니다."))
        self.assertIn("세션 보고", self._stop()["reason"])
        self._write(user(note), tool("Bash"), result(),
                    say("제가 확인한 것: 원격 끝 커밋. 화면은 확인하지 않았습니다."))
        self.assertIsNone(self._stop())
        self.assertIsNone(self._stop(last_assistant_message="세션 보고이고 본 것은 없습니다."))

    def test_a_quoted_back_sentence_is_answered_only_after_looking_again(self):
        quoted = "이미 있는 규칙으로 막을 수 있었던 일입니다 > 규칙이 있는데도 안지킨거잖아? 이건 강제가 안되니?"
        self._write(user(quoted), say("일부는 강제가 됩니다."))
        self.assertIn("인용해 되묻", self._stop()["reason"])
        self._write(user("앞 문단\n\n승인 때 넘긴 새 한 줄이 저장되지 않습니다 >> 저장되지 않은 이유는?"), say("이유는 이렇습니다."))
        self.assertIn("인용해 되묻", self._stop()["reason"])
        self._write(user(quoted), tool("Read"), result(), say("다시 열어 봤습니다."))
        self.assertIsNone(self._stop())
        self.assertIsNone(self._stop(stop_hook_active=True))
        for plain in ("넣어줘", "개발해줘 > 요청 분석 > 레포 선택 > 스킬 검색 순서로 가는거 아니니?",
                      "<system-reminder>\nA 세션 > B 세션 순서로 끝났습니다\n</system-reminder>\n\n넣어줘",
                      "```\nif (count > limit) return\n```\n이 코드 설명해줘"):
            self._write(user(plain), say("네."))
            self.assertIsNone(self._stop(), plain)

    def test_saying_something_is_absent_without_looking_is_sent_back(self):
        for claim in ("그 파일은 비개발자 컴퓨터에는 없습니다.", "| persona | front-wiki | 없음. 읽지 못함 |",
                      "리뷰 에이전트는 이 컴퓨터에만 있습니다.", "레포 어디에도 없다."):
            self._write(user("그게 어디 있어?"), say(claim))
            self.assertIn("열어 보지 않", self._stop()["reason"], claim)
            self._write(user("그게 어디 있어?"), tool("Bash"), result(), say(claim))
            self.assertIsNone(self._stop(), claim)
        for fine in ("할 일은 없습니다.", "**할 일:** 없습니다.", "커밋할 것이 없습니다.",
                     "```\n레포에 없습니다\n```\n위는 출력 예시입니다."):
            self._write(user("상태 알려줘"), say(fine))
            self.assertIsNone(self._stop(), fine)

    def test_a_summary_turn_and_quoted_words_are_not_taken_for_either(self):
        summary = ("This session is being continued from a previous conversation that ran out of context.\n"
                   '   - "main에 들어가 있지 않습니다 > main 에 들어간걸 묻는게 아니고 푸시된건지 물어본거야"')
        self._write(user(summary), say("이어서 진행합니다."))
        self.assertIsNone(self._stop())
        self._write(user("표시는 어떻게 해?"), say('판정에 "아직 main에 없음" 표시를 둡니다.'))
        self.assertIsNone(self._stop())

    def test_a_paragraph_that_reaches_its_conclusion_through_its_reason_is_sent_back(self):
        heads = "**결론:** 바꿉니다.\n**상태:** 전입니다.\n**할 일:** 없습니다.\n\n"
        for body in ("주소만 바꾸면 이력이 올라갑니다. 그 이력이 문제입니다. 그래서 이렇게 바꿉니다.",
                     "- 첫 칸입니다.\n- **제목:** 명령이 못 바꿉니다. 따라서 직접 고쳤습니다.",
                     "명령이 못 바꿉니다.\n그러니 직접 고쳤습니다.",
                     "이력이 있습니다(옛것). **그러므로** 새로 만듭니다."):
            self._write(user("어떻게 해?"), tool("Read"), result(), say(heads + body))
            self.assertIn("결론을 문단 맨 앞", (self._stop() or {}).get("reason", ""), body)
            self.assertIsNone(self._stop(stop_hook_active=True))
        for fine in ("새로 만듭니다. 옛 이력이 올라갈 수 있기 때문입니다.",
                     "그래서 새로 만듭니다.",
                     "> 서버 값을 셉니다. 그래서 화면도 3분이에요.",
                     "```\n없습니다. 그래서 만듭니다.\n```",
                     '문서에 "없습니다. 그래서 만듭니다."라고 적혀 있습니다.',
                     "첫 문단입니다.\n\n그래서 다음 문단입니다."):
            self._write(user("어떻게 해?"), tool("Read"), result(), say(heads + fine))
            self.assertIsNone(self._stop(), fine)
        # an answer without the three lines is not a report
        self._write(user("왜?"), tool("Read"), result(), say("값이 없습니다. 그래서 실패합니다."))
        self.assertIsNone(self._stop())

    def test_the_one_send_back_names_every_paragraph_and_both_faults(self):
        body = "하나가 없습니다. 그래서 만듭니다.\n\n둘이 없습니다. 따라서 지웁니다.\n\n" + "본문입니다. " * 60
        self._write(user("고쳐줘"), tool("Edit"), result(), say("고쳤습니다.\n\n" + body))
        reason = self._stop()["reason"]
        for part in ("첫 세 줄이", "하나가 없습니다", "둘이 없습니다"):
            self.assertIn(part, reason)

    def test_subagents_and_broken_input_pass(self):
        self._write(user("질문"), say("어느 브랜치인가요?"))
        self.assertIsNone(self._stop(agent_id="a1"))
        self.assertIsNone(hr.decide({"hook_event_name": "Stop", "transcript_path": "/nonexistent"}))
        self.assertIsNone(hr.decide({"hook_event_name": "Stop"}))


if __name__ == "__main__":
    unittest.main()
