import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import hook_prompt
import hook_push
import pipeline as cli
from fwlib import pipeline, rawout
from fwlib.rawout import RawCandidate

GAP = "# 집계\n\n## 조치 (기준 문서 4.8의 표)\n| 원인 | 처방 |\n"


class PipelineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(os.path.realpath(tmp.name)) / "front-wiki"
        self.local = self.repo / "_local"
        self.gap = self.local / "profile" / "gap"
        (self.gap / "t0").mkdir(parents=True)
        (self.local / "owner.json").write_text('{"emails": ["owner@example.com"]}', encoding="utf-8")
        self.extracted = []

    def _gap(self, name="2026-12-28-x.md", text=GAP, sub=""):
        path = self.gap / sub / name
        path.write_text(text, encoding="utf-8")
        return path

    def _section(self, uuid="11111111-0000"):
        c = RawCandidate(uuid=uuid, root_session="r", session_id="r", timestamp="2026-12-28T00:00:00Z",
                         repo="x", branch="main", key="k", cwd="/x", file="s.jsonl", line=1, turn=1,
                         text="발화", prev_assistant="직전", source="raw")
        rawout.append(self.local / "raw", [c])
        return next(s for s in rawout.iter_sections(self.local / "raw") if s.uuid8 == uuid[:8])

    def _digest(self):
        return pipeline.digested(self.local, lambda: self.extracted.append(1))

    def test_each_step_is_refused_until_the_one_before_left_its_mark(self):
        pipeline.add(self.local, "ABC-1", "제목", key="acme-shop", on_main=True)
        self.assertEqual(self._digest(), [])  # nothing tallied yet: nothing to close
        self.assertEqual(self.extracted, [])
        with self.assertRaises(ValueError):  # a record without the action table is not a tally
            pipeline.tallied(self.local, "ABC-1", self._gap(text="# 집계\n"))
        with self.assertRaises(ValueError):  # the answer key is not the tally
            pipeline.tallied(self.local, "ABC-1", self._gap(sub="t0"))
        with self.assertRaises(ValueError):
            pipeline.tallied(self.local, "ABC-1", self.gap / "missing.md")
        with self.assertRaises(ValueError):
            pipeline.tallied(self.local, "ABC-2", self._gap())
        self.assertEqual(pipeline.stage(pipeline.load(self.local)[0]), "done")
        pipeline.tallied(self.local, "ABC-1", self._gap())
        section = self._section()
        with self.assertRaises(ValueError) as left:  # extraction ran, a section is unjudged
            self._digest()
        self.assertIn("1 raw section", str(left.exception))
        self.assertEqual(self.extracted, [1])
        rawout.mark_digested(section.path, section.uuid8)
        self.assertEqual(self._digest(), ["ABC-1"])
        self.assertEqual(pipeline.lines(self.local), [])
        self.assertEqual(self._digest(), [])

    def test_adding_again_fills_gaps_and_never_moves_an_entry_back(self):
        pipeline.add(self.local, "xyz-19", "제목")
        pipeline.tallied(self.local, "xyz-19", self._gap())
        again = pipeline.add(self.local, "xyz-19", "다른 제목", pr="https://x/pr/1", on_main=False)
        self.assertEqual((again["title"], again["pr"], pipeline.stage(again)),
                         ("제목", "https://x/pr/1", "tallied"))
        self.assertEqual(len(pipeline.load(self.local)), 1)
        for bad in ("", "a b", "../x"):
            with self.assertRaises(ValueError):
                pipeline.add(self.local, bad, "t")

    def test_lines_name_the_next_command_and_flag_work_that_is_not_on_main(self):
        pipeline.add(self.local, "ABC-1", "첫째", on_main=False)
        pipeline.add(self.local, "ABC-2", "둘째", on_main=True)
        pipeline.tallied(self.local, "ABC-2", self._gap())
        first, second = pipeline.lines(self.local)
        self.assertIn("`/gap-tally ABC-1`", first)
        self.assertIn("unshipped", first)
        self.assertIn("`pipeline.py digested`", second)

    def test_prompt_hook_shows_the_queue_only_in_the_front_wiki_folder(self):
        pipeline.add(self.local, "ABC-1", "첫째")
        shown = hook_prompt.pipeline_lines(str(self.repo), repo_dir=self.repo)
        self.assertIn("집계 대기열", shown)
        self.assertIn("/gap-tally ABC-1", shown)
        self.assertEqual(hook_prompt.pipeline_lines(str(self.local), repo_dir=self.repo), "")
        self.assertEqual(hook_prompt.pipeline_lines("/somewhere/else", repo_dir=self.repo), "")
        pipeline.tallied(self.local, "ABC-1", self._gap())
        self._digest()
        self.assertEqual(hook_prompt.pipeline_lines(str(self.repo), repo_dir=self.repo), "")

    def test_bash_hook_stamps_the_entry_with_the_session_that_queued_it(self):
        pipeline.add(self.local, "ABC-1", "첫째")
        event = {"tool_name": "Bash", "session_id": "abc", "transcript_path": "/p/abc.jsonl",
                 "tool_input": {"command": "python3 -I ~/x/scripts/pipeline.py add ABC-1 --title t"}}
        self.assertFalse(hook_push.stamp(dict(event, tool_input={"command": "git status"}),
                                         str(self.local)))
        self.assertTrue(hook_push.stamp(event, str(self.local)))
        entry = pipeline.load(self.local)[0]
        self.assertEqual((entry["session"], entry["transcript"]), ("abc", "/p/abc.jsonl"))
        self.assertFalse(hook_push.stamp(dict(event, session_id="other"), str(self.local)))  # already stamped
        # queued again beside an older entry that has no transcript: that one is another session's work
        pipeline.add(self.local, "ABC-2", "둘째")
        again = {"command": "D=~/x/scripts; python3 -I \"$D\"/pipeline.py add ABC-1 --title t"}
        self.assertFalse(hook_push.stamp(dict(event, tool_input=again), str(self.local)))
        self.assertIsNone(pipeline.load(self.local)[1]["transcript"])
        self.assertTrue(hook_push.stamp(dict(event, tool_input={"command": again["command"].replace("ABC-1", "ABC-2")}), str(self.local)))

    def test_cli_reports_refusals_with_exit_2(self):
        def run(*args):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = cli.main(list(args) + ["--local-dir", str(self.local)])
            return code, out.getvalue(), err.getvalue()
        self.assertEqual(run("status")[1].strip(), "nothing waiting")
        self.assertEqual(run("add", "ABC-1", "--title", "첫째", "--main", "yes")[0], 0)
        code, _, err = run("tallied", "ABC-1", "--gap", str(self.gap / "none.md"))
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)
        self.assertEqual(run("tallied", "ABC-1", "--gap", str(self._gap()))[0], 0)
        self.assertIn("pipeline.py digested", run("status")[1])
        self.assertTrue(json.loads((self.local / "pipeline.json").read_text(encoding="utf-8"))[0]["on_main"])


if __name__ == "__main__":
    unittest.main()
