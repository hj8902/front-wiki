import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS)

import tally_turns as tt  # noqa: E402

MEMORY = "/Users/x/.claude/projects/p/memory/"


def user(ts, *texts, uuid=None):
    return {"type": "user", "timestamp": ts, "uuid": uuid or ts,
            "message": {"content": [{"type": "text", "text": t} for t in texts]}}


def queued(ts, text):
    return {"type": "queue-operation", "operation": "enqueue", "timestamp": ts, "content": text}


def tool(ts, name, **args):
    return {"type": "assistant", "timestamp": ts,
            "message": {"content": [{"type": "tool_use", "name": name, "input": args}]}}


class TallyTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def write(self, name, records):
        path = self.dir / name
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
        return path

    def test_turns_come_from_user_lines_and_queue_only_lines(self):
        path = self.write("a.jsonl", [
            user("2026-12-01T01:00:00Z", "Background (from the session that started this one): 브리프"),
            user("2026-12-01T01:01:00Z", "<system-reminder>붙은 알림</system-reminder>", "pr 주소"),
            queued("2026-12-01T01:02:00Z", "아니 왜 안만든거야???"),
            queued("2026-12-01T01:03:00Z", "<task-notification>끝</task-notification>"),
            queued("2026-12-01T01:04:00Z", "오케이, draft 저장"),
            user("2026-12-01T01:04:05Z", "오케이, draft 저장"),
            {"type": "user", "timestamp": "2026-12-01T01:05:00Z",
             "message": {"content": [{"type": "tool_result", "content": "x"}]}},
            {"type": "user", "isMeta": True, "timestamp": "2026-12-01T01:06:00Z",
             "message": {"content": "예약 프롬프트"}},
        ])
        result = tt.tally(path)
        self.assertEqual([(t.source, t.text) for t in result.turns],
                         [("U", "pr 주소"), ("Q", "아니 왜 안만든거야???"), ("U", "오케이, draft 저장")])

    def test_memory_writes_are_listed_with_the_turn_before_them(self):
        path = self.write("a.jsonl", [
            user("2026-12-01T01:00:00Z", "앞으로 api-generated 는 손으로 쓰지마"),
            tool("2026-12-01T01:00:30Z", "Write", file_path=MEMORY + "no-hand-edit.md", content="손으로 쓰지 않는다"),
            tool("2026-12-01T01:00:40Z", "Bash", command="echo '- [x](no-hand-edit.md)' >> " + MEMORY + "MEMORY.md"),
            tool("2026-12-01T01:00:50Z", "Bash", command="cat " + MEMORY + "MEMORY.md"),
            tool("2026-12-01T01:00:55Z", "Write", file_path="/repo/src/a.ts", content="x"),
        ])
        result = tt.tally(path)
        self.assertEqual([(w.tool, w.file, w.after_turn) for w in result.writes],
                         [("Write", "no-hand-edit.md", 1), ("Bash", "MEMORY.md", 1)])

    def test_remember_request_without_memory_write_is_session_only(self):
        path = self.write("a.jsonl", [
            user("2026-12-01T01:00:00Z", "다음부터 이렇게 하지 말아줘"),
            user("2026-12-01T01:10:00Z", "주소 알려줘"),
            user("2026-12-01T01:20:00Z", "설득 문장은 쓰지마. 기억해"),
            tool("2026-12-01T01:20:30Z", "Write", file_path=MEMORY + "no-persuasion.md", content="쓰지 않는다"),
            tool("2026-12-01T01:20:40Z", "Edit", file_path=MEMORY + "MEMORY.md", new_string="- 줄"),
        ])
        requests = tt.remember_requests(tt.tally(path))
        self.assertEqual([(index, files) for index, _, files in requests],
                         [(1, []), (3, ["no-persuasion.md"])])
        self.assertIn("세션 안에만 1건", tt.render(tt.tally(path)))

    def test_render_ends_with_the_empty_action_table(self):
        path = self.write("a.jsonl", [user("2026-12-01T01:00:00Z", "주소 알려줘")])
        out = tt.render(tt.tally(path))
        self.assertIn("## 5. 조치 표", out)
        self.assertIn("| 교정(턴) | 이미 있는 자리", out)
        self.assertIn("규칙을 알고도 어겼다 → 검사", out)

    def test_latest_ending_copy_of_the_same_session_is_used(self):
        short = self.write("short.jsonl", [user("2026-12-01T01:00:00Z", "하나", uuid="s1")])
        self.write("long.jsonl", [user("2026-12-01T01:00:00Z", "하나", uuid="s1"),
                                  user("2026-12-02T01:00:00Z", "둘")])
        # 같은 순간에 띄운 다른 세션은 사본이 아니다(첫 기록이 다르다).
        self.write("other.jsonl", [user("2026-12-01T01:00:00Z", "다른 세션", uuid="s2"),
                                   user("2026-12-03T01:00:00Z", "더 늦게 끝남")])
        result = tt.tally(short)
        self.assertEqual((result.path.name, result.siblings, len(result.turns)), ("long.jsonl", 2, 2))

    def test_promise_without_memory_write_is_session_only(self):
        said = {"type": "assistant", "timestamp": "2026-12-01T01:00:10Z", "message": {"content": [
            {"type": "text", "text": "맞습니다. 앞으로 주소는 바로 알려 드리겠습니다. 지금 주소는 아래입니다."}]}}
        kept = {"type": "assistant", "timestamp": "2026-12-01T01:10:10Z", "message": {"content": [
            {"type": "text", "text": "메모리에 저장했습니다."}]}}
        path = self.write("a.jsonl", [
            user("2026-12-01T01:00:00Z", "주소를 알려줘야지"), said,
            user("2026-12-01T01:10:00Z", "설득 문장 빼"),
            tool("2026-12-01T01:10:05Z", "Write", file_path=MEMORY + "no-persuasion.md", content="x"), kept,
        ])
        promises = tt.session_promises(tt.tally(path))
        self.assertEqual([(p.after_turn, p.text, files) for p, files in promises],
                         [(1, "앞으로 주소는 바로 알려 드리겠습니다", []),
                          (2, "메모리에 저장했습니다", ["no-persuasion.md"])])

    def test_resolve_needs_exactly_one_match(self):
        self.write("abc123.jsonl", [user("2026-12-01T01:00:00Z", "하나")])
        self.assertEqual(tt.resolve("abc", self.dir).name, "abc123.jsonl")
        with self.assertRaises(SystemExit):
            tt.resolve("zzz", self.dir)


if __name__ == "__main__":
    unittest.main()
