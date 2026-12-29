import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import import_slack
from fwlib import candidates, frontmatter, rawout

CH = "C0000000001"
THREAD = "1792550400.000100"


def _msg(ts, user, text, time, email="", thread_ts=THREAD):
    return {"ts": ts, "channel": CH, "thread_ts": thread_ts, "user": user,
            "email": email, "time": time, "text": text}


MESSAGES = [
    # Out of order on purpose: turns follow ts, not line order.
    _msg("1792569500.000300", "개발자C/프론트", "variants가 한 개면 그대로 고정하죠.\n## 제목처럼 보이는 줄",
         "2026-10-21T16:58:33+09:00", email="dev@example.com"),
    _msg(THREAD, "기획자", "배너 진입 실험 설정 정리합니다.", "2026-10-21T09:15:04+09:00"),
    _msg("1792560000.000100", "운영자", "방문자별로 나눠 배정해 주세요.", "2026-10-21T14:20:00+09:00"),
]


def _sha8(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:8]


class ImportSlackTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.local = tmp / "_local"
        self.raw = self.local / "raw"
        self.jsonl = tmp / "thread.jsonl"
        self._write(MESSAGES)

    def tearDown(self):
        self._tmp.cleanup()

    def _write(self, msgs):
        self.jsonl.write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs),
                              encoding="utf-8")

    def _run(self):
        return import_slack.run([self.jsonl], self.local)

    def _file(self):
        return self.raw / ("2026-10-21-slack-%s-%s.md" % (CH, _sha8(THREAD)))

    def test_thread_becomes_one_file_with_one_section_per_message(self):
        s = self._run()
        self.assertEqual(s.line(), "slack_threads=1 messages=3 new=3 dedup=0")
        path = self._file()
        self.assertTrue(path.is_file(), sorted(p.name for p in self.raw.glob("*")))
        meta, _ = frontmatter.parse(path.read_text(encoding="utf-8"))
        thread_id = "slack:%s:%s" % (CH, THREAD)
        self.assertEqual(meta["key"], "slack-%s" % CH)
        self.assertEqual(meta["root_session"], "%s:%s" % (_sha8(THREAD), thread_id))
        secs = list(rawout.iter_sections(self.raw))
        self.assertEqual([x.fields["turn"] for x in secs], ["1", "2", "3"])
        first, second, third = secs
        uid = "slack:%s:%s" % (CH, THREAD)
        self.assertEqual(first.uuid8, _sha8(uid))
        self.assertEqual(first.fields["uuid"], "%s:%s" % (_sha8(uid), uid))
        self.assertEqual(first.fields["source"], "slack")
        self.assertEqual(first.fields["session"], meta["root_session"])
        self.assertEqual(first.fields["time"], "2026-10-21T09:15:04+09:00")
        self.assertEqual(first.fields["author"], "기획자")
        self.assertEqual(first.fields["author_email"], "")
        self.assertEqual(first.prev, "")
        self.assertEqual(first.text, "배너 진입 실험 설정 정리합니다.")
        self.assertEqual(second.prev, "기획자: 배너 진입 실험 설정 정리합니다.")
        self.assertEqual(third.fields["author"], "개발자C/프론트")
        self.assertEqual(third.fields["author_email"], "dev@example.com")
        self.assertEqual(third.prev, "운영자: 방문자별로 나눠 배정해 주세요.")
        self.assertEqual(third.text, "variants가 한 개면 그대로 고정하죠.\n## 제목처럼 보이는 줄")
        self.assertFalse(third.digested)

    def test_rerun_and_new_reply_dedup_by_uuid(self):
        self._run()
        before = self._file().read_text(encoding="utf-8")
        s = self._run()
        self.assertEqual(s.line(), "slack_threads=1 messages=3 new=0 dedup=3")
        self.assertEqual(self._file().read_text(encoding="utf-8"), before)
        reply = _msg("1792570000.000001", "기획자", "네 그렇게 갈게요.", "2026-10-21T17:06:40+09:00")
        self._write(MESSAGES + [reply])
        s = self._run()
        self.assertEqual(s.line(), "slack_threads=1 messages=4 new=1 dedup=3")
        secs = list(rawout.iter_sections(self.raw))
        self.assertEqual(len(secs), 4)
        self.assertEqual(secs[-1].fields["turn"], "4")
        self.assertEqual(secs[-1].prev, "개발자C/프론트: variants가 한 개면 그대로 고정하죠.\n"
                                        "## 제목처럼 보이는 줄")

    def test_parent_without_thread_ts_and_two_threads(self):
        other = dict(_msg("1792600000.000200", "운영자", "다른 스레드", "2026-10-22T10:00:00+09:00"),
                     thread_ts=None)
        self._write(MESSAGES + [other])
        s = self._run()
        self.assertEqual(s.line(), "slack_threads=2 messages=4 new=4 dedup=0")
        self.assertTrue((self.raw / ("2026-10-22-slack-%s-%s.md" % (CH, _sha8("1792600000.000200")))).is_file())

    def test_bad_line_raises(self):
        self.jsonl.write_text('{"ts": "1.2"}\n', encoding="utf-8")
        with self.assertRaises(ValueError):
            self._run()
        self.assertFalse(self.raw.exists())

    def test_slack_evidence_is_the_owners_only_when_the_author_is(self):
        self._run()
        sec = next(s for s in rawout.iter_sections(self.raw) if s.fields.get("author_email"))
        email = sec.fields["author_email"]
        other = candidates._evidence(sec, meta=True)
        self.assertEqual((other["source"], other["own"]), ("slack", False))
        self.assertEqual(candidates.status_for([other]), "pending")
        mine = candidates._evidence(sec, meta=True, owners=frozenset({email.lower()}))
        self.assertTrue(mine["own"])
        self.assertEqual(candidates.status_for([mine]), "review")
        self.assertEqual(candidates.status_for([other], "projects"), "review")  # a fact: at once

    def test_main_prints_summary(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = import_slack.main([str(self.jsonl), "--local-dir", str(self.local)])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), "slack_threads=1 messages=3 new=3 dedup=0\n")


THREAD_TEXT = """=== THREAD PARENT MESSAGE ===
From: 기획자A/앱 <planner@example.com> (U0000000001)
Time: 2026-10-21 11:41:44 KST
Message TS: 1792550400.000100
상품 홈 - 추천 섹션 추가 >
Reactions: +1 (1)

=== THREAD REPLIES (2 total) ===

--- Reply 1 of 2 ---
From: 디자이너B/앱 <designer@example.com> (U0000000002)
Time: 2026-10-21 11:58:46 KST
Message TS: 1792551500.000200
버튼 위치를 바꿔 볼까요?

화면이 길지 않더라고요
Files: image.png (ID: F0000000001, image/png, 63.6 KB)
App notification from App (https://www.figma.com/x): <https://www.figma.com/x|*상품 홈*>
Figma File Image
https://api-cdn.figma.com/resize/thumbnails/abc

--- Reply 2 of 2 ---
From: 개발자C/프론트 <dev@example.com> (U0000000003)
Time: 2026-10-21 16:58:33 KST
Message TS: 1792569500.000300
```{ "variant": A|B|C, "layoutId": 6},```
만 남기면 됩니다.
Reactions: +1 (1)
"""


class ThreadTextTest(unittest.TestCase):
    def test_connector_text_becomes_messages(self):
        msgs = import_slack.parse_thread_text(THREAD_TEXT, CH)
        self.assertEqual([m["ts"] for m in msgs],
                         [THREAD, "1792551500.000200", "1792569500.000300"])
        self.assertTrue(all(m["thread_ts"] == THREAD and m["channel"] == CH for m in msgs))
        self.assertEqual(msgs[0], {"ts": THREAD, "channel": CH, "thread_ts": THREAD,
                                   "user": "기획자A/앱", "email": "planner@example.com",
                                   "time": "2026-10-21T11:41:44+09:00",
                                   "text": "상품 홈 - 추천 섹션 추가 >"})
        self.assertEqual(msgs[1]["text"], "버튼 위치를 바꿔 볼까요?\n\n화면이 길지 않더라고요\n"
                                          "Files: image.png (ID: F0000000001, image/png, 63.6 KB)")
        self.assertEqual(msgs[2]["text"], '```{ "variant": A|B|C, "layoutId": 6},```\n만 남기면 됩니다.')
        self.assertEqual(msgs[2]["email"], "dev@example.com")

    def test_main_from_text_writes_jsonl_then_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp) / "t.txt", Path(tmp) / "t.jsonl"
            src.write_text(THREAD_TEXT, encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = import_slack.main(["--from-text", str(src), "--channel", CH, "--out", str(out)])
            self.assertEqual(code, 0)
            self.assertEqual(buf.getvalue(), "messages=3 -> %s\n" % out)
            lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(lines), 3)
            s = import_slack.run([out], Path(tmp) / "_local")
            self.assertEqual(s.line(), "slack_threads=1 messages=3 new=3 dedup=0")

    def test_text_without_messages_raises(self):
        with self.assertRaises(ValueError):
            import_slack.parse_thread_text("nothing here", CH)


class ParseLinkTest(unittest.TestCase):
    def test_parent_link(self):
        self.assertEqual(import_slack.parse_link("https://acme.slack.com/archives/C0000000001/p1792550400000100"),
                         ("C0000000001", "1792550400.000100"))

    def test_reply_link_uses_thread_ts(self):
        url = ("https://acme.slack.com/archives/C0000000001/p1792569500000300"
               "?thread_ts=1792550400.000100&cid=C0000000001")
        self.assertEqual(import_slack.parse_link(url), ("C0000000001", "1792550400.000100"))

    def test_not_a_link(self):
        for bad in ("https://example.com/x", "https://acme.slack.com/archives/C0000000001/p123"):
            with self.assertRaises(ValueError):
                import_slack.parse_link(bad)

    def test_main_parse_link(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = import_slack.main(["--parse-link",
                                      "https://acme.slack.com/archives/C0000000001/p1792550400000100"])
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), "C0000000001 1792550400.000100\n")


if __name__ == "__main__":
    unittest.main()
