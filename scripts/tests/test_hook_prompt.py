import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import hook_prompt
from fwlib import frontmatter

ALWAYS = hook_prompt.LANGUAGE + "\n\n" + hook_prompt.REPORT  # a prompt with nothing else to say


def _page(dir_, type_, slug, title, body, layer="wiki", key=None, status="approved"):
    meta = {"layer": layer, "type": type_}
    if key:
        meta["key"] = key
    meta.update({"title": title, "topic": "t", "status": status, "scope": {"paths": [], "tasks": []}})
    path = Path(dir_) / ("%s.md" % slug) if layer == "projects" else Path(dir_) / type_ / ("%s.md" % slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(frontmatter.dump(meta, body), encoding="utf-8")


class HookTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(os.path.realpath(self._tmp.name))
        # THRESHOLD is tuned to the real corpus (~150 pages); three pages score far lower
        patcher = mock.patch.object(hook_prompt, "THRESHOLD", 1.0)
        patcher.start()
        self.addCleanup(patcher.stop)
        (self.repo / "wiki").mkdir()
        (self.repo / "wiki" / "index.md").write_text("# 목차\n", encoding="utf-8")
        _page(self.repo / "wiki", "judgment", "commit-only", "커밋은 지시할 때만 한다",
              "# 커밋\n\n## 요지\n커밋은 사용자가 명시적으로 지시할 때만 한다.\n\n## 왜\n이유.\n\n"
              "## 적용\n- 작업 뒤 멈추고 커밋 단위를 제안한다.\n")
        _page(self.repo / "wiki", "judgment", "review-answer", "리뷰 코멘트에 답을 단다",
              "# 리뷰\n\n## 요지\nPR 리뷰 지적을 반영했으면 코멘트에 답변을 단다.\n")
        proj = self.repo / "projects" / "shop"
        proj.mkdir(parents=True)
        (proj / "index.md").write_text("---\ndeploy_root: /x\n---\n", encoding="utf-8")
        _page(proj, "fact", "port-5000", "로컬 검증은 5000 포트로 한다",
              "# 포트\n\n## 요지\n로그인이 5000 포트에 묶여 있어 로컬 검증은 5000 포트 서버로 한다.\n",
              layer="projects", key="shop")

    def tearDown(self):
        self._tmp.cleanup()

    def test_question_gets_best_page_sections_and_runners_up(self):
        out = hook_prompt.context_for("커밋은 언제 해도 되나? 작업 끝났는데 커밋해도 돼?", "", self.repo)
        self.assertTrue(out.startswith(hook_prompt.HEADER + "\n- %s · 커밋은 지시할 때만 한다 · t\n"
                                       % (self.repo / "wiki" / "judgment" / "commit-only.md")))
        self.assertIn("  ## 요지\n  커밋은 사용자가 명시적으로 지시할 때만 한다.\n", out)
        self.assertIn("  ## 적용\n  - 작업 뒤 멈추고 커밋 단위를 제안한다.", out)
        self.assertNotIn("## 왜", out)

    def test_paths_are_openable_from_cwd(self):
        deployed = self.repo / "deploy" / "docs" / "ai-context" / "fact" / "port-5000.md"
        deployed.parent.mkdir(parents=True)
        deployed.write_text("---\ntype: fact\n---\n# p\n\n## 요지\n배포본.\n", encoding="utf-8")
        meta_path = self.repo / "projects" / "shop" / "port-5000.md"
        meta, body = frontmatter.parse(meta_path.read_text(encoding="utf-8"))
        meta["deploy_path"] = [str(deployed)]
        meta_path.write_text(frontmatter.dump(meta, body), encoding="utf-8")
        q = "로컬에서 로그인 테스트하려면 어느 포트 서버를 써야 해?"
        inside = hook_prompt.context_for(q, "shop", self.repo, cwd=str(self.repo / "deploy"))
        self.assertIn("- docs/ai-context/fact/port-5000.md · 로컬 검증은 5000 포트로 한다", inside)
        outside = hook_prompt.context_for(q, "shop", self.repo, cwd="/elsewhere")
        self.assertIn("- %s · 로컬" % deployed, outside)
        copy = self.repo / "claude" / "wiki" / "judgment" / "commit-only.md"
        copy.parent.mkdir(parents=True)
        copy.write_text("x", encoding="utf-8")
        page = next(p for p in hook_prompt.ask.load_pages(self.repo, self.repo / "wiki", self.repo / "projects",
                                                           None) if p.slug == "commit-only")
        self.assertEqual(hook_prompt.openable(page, "/x", self.repo, self.repo / "claude"),
                         str(copy).replace(str(Path.home()), "~", 1))
        self.assertEqual(hook_prompt.openable(page, "/x", self.repo, self.repo / "nope"),
                         str(self.repo / "wiki" / "judgment" / "commit-only.md"))

    def test_short_command_adds_nothing(self):
        with mock.patch.object(hook_prompt, "THRESHOLD", 10.0):
            self.assertEqual(hook_prompt.context_for("커밋", "", self.repo), "")
        self.assertEqual(hook_prompt.context_for("다음", "", self.repo), "")
        self.assertEqual(hook_prompt.context_for("고마워", "", self.repo), "")
        self.assertEqual(hook_prompt.context_for("", "", self.repo), "")

    def test_key_limits_project_pages(self):
        q = "로컬에서 로그인 테스트하려면 어느 포트 서버를 써야 해?"
        self.assertIn("projects/shop/port-5000.md", hook_prompt.context_for(q, "shop", self.repo))
        self.assertIn("projects/shop/port-5000.md", hook_prompt.context_for(q, "", self.repo))
        self.assertNotIn("port-5000", hook_prompt.context_for(q, "other", self.repo))

    def test_key_for_uses_env_override_deploy_root_then_repo_resolution(self):
        with mock.patch.dict(os.environ, {"FRONT_WIKI_KEY": "acme-notes"}):
            self.assertEqual(hook_prompt.key_for("/nowhere", self.repo), "acme-notes")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FRONT_WIKI_KEY", None)
            self.assertEqual(hook_prompt.key_for("/nowhere", self.repo), "")
            root = self.repo / "deploy" / "apps" / "x"
            root.mkdir(parents=True)
            (self.repo / "projects" / "shop" / "index.md").write_text(
                frontmatter.dump({"deploy_root": str(root)}, ""), encoding="utf-8")
            self.assertEqual(hook_prompt.key_for(str(root / "src"), self.repo), "shop")
            self.assertEqual(hook_prompt.key_for(str(self.repo / "deploy"), self.repo), "")

    def test_key_for_reads_the_project_file_of_the_app_that_holds_cwd(self):
        front = self.repo / "checkouts" / "front"
        for app in ("shop", "blog"):
            (front / "apps" / app / "src").mkdir(parents=True)
        subprocess.run(["git", "-C", str(front), "init", "-q"], check=True, capture_output=True)
        (front / "apps" / "shop" / ".claude").mkdir()
        (front / "apps" / "shop" / ".claude" / "fw-project.json").write_text('{"key": "acme-shop"}', encoding="utf-8")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FRONT_WIKI_KEY", None)
            self.assertEqual(hook_prompt.key_for(str(front / "apps" / "shop" / "src"), self.repo), "")  # no project dir yet
            (self.repo / "projects" / "acme-shop").mkdir(parents=True)
            self.assertEqual(hook_prompt.key_for(str(front / "apps" / "shop" / "src"), self.repo), "acme-shop")
            self.assertEqual(hook_prompt.key_for(str(front / "apps" / "blog" / "src"), self.repo), "")
            self.assertEqual(hook_prompt.key_for(str(front), self.repo), "")

    def test_main_prints_hook_json_or_nothing_and_never_fails(self):
        with mock.patch.object(hook_prompt, "REPO_DIR", self.repo), \
                mock.patch.dict(os.environ, {"FRONT_WIKI_KEY": "shop"}):
            for prompt, expect in (("커밋은 언제 해도 되나? 작업 끝났는데 커밋해도 돼?", True), ("xyzzy", False)):
                out = io.StringIO()
                with mock.patch("sys.stdin", io.StringIO(json.dumps({"prompt": prompt, "cwd": "/x"}))), \
                        redirect_stdout(out):
                    code = hook_prompt.main()
                self.assertEqual(code, 0)
                if expect:
                    data = json.loads(out.getvalue())
                    self.assertEqual(data["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
                    self.assertIn("commit-only", data["hookSpecificOutput"]["additionalContext"])
                    self.assertTrue(data["hookSpecificOutput"]["additionalContext"].startswith(hook_prompt.LANGUAGE))
                else:
                    self.assertEqual(json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"],
                                     ALWAYS)
            out = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO(json.dumps({"prompt": "xyzzy", "cwd": "/x"}))), \
                    mock.patch.dict(os.environ, {"FRONT_WIKI_LANG_HOOK": "off", "FRONT_WIKI_REPORT_HOOK": "off"}), redirect_stdout(out):
                self.assertEqual(hook_prompt.main(), 0)
            self.assertEqual(out.getvalue(), "")
            out = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO("not json")), redirect_stdout(out):
                self.assertEqual(hook_prompt.main(), 0)
            self.assertEqual(out.getvalue(), "")


class PersonaLineTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(os.path.realpath(self._tmp.name)) / "front-wiki"
        (self.repo / "persona").mkdir(parents=True)
        (self.repo / "persona" / "persona.md").write_text("# persona\n", encoding="utf-8")
        self.marks = Path(self._tmp.name) / "marks"

    def line(self, session_id, cwd):
        return hook_prompt.persona_line(session_id, cwd, self.repo, self.marks)

    def test_first_prompt_gets_the_line_once(self):
        first = self.line("s-1", str(self.repo))
        self.assertIn("persona/persona.md", first)
        self.assertIn("티켓을 먼저", first)
        self.assertEqual(self.line("s-1", str(self.repo)), "")
        self.assertIn("persona.md", self.line("s-2", str(self.repo / "scripts")))

    def test_line_comes_again_after_each_summary_of_the_conversation(self):
        transcript = Path(self._tmp.name) / "t.jsonl"
        transcript.write_text('{"type":"user"}\n', encoding="utf-8")

        def line():
            return hook_prompt.persona_line("s-9", str(self.repo), self.repo, self.marks,
                                            transcript=str(transcript))

        self.assertIn("persona/persona.md", line())
        self.assertEqual(line(), "")
        with open(transcript, "a", encoding="utf-8") as handle:
            handle.write('{"type":"user","isCompactSummary":true}\n{"type":"assistant"}\n')
        again = line()
        self.assertTrue(again.startswith(hook_prompt.PERSONA_AGAIN))
        self.assertIn("persona/persona.md", again)
        self.assertEqual(line(), "")
        with open(transcript, "a", encoding="utf-8") as handle:
            handle.write('{"type":"user","isCompactSummary": true}\n')
        self.assertIn("persona/persona.md", line())
        self.assertEqual(hook_prompt.persona_line("s-9", str(self.repo), self.repo, self.marks,
                                                  transcript=str(transcript) + ".gone"), "")

    def test_summary_already_in_the_transcript_at_the_first_prompt_is_not_repeated(self):
        transcript = Path(self._tmp.name) / "resumed.jsonl"
        transcript.write_text('{"type":"user","isCompactSummary":true}\n', encoding="utf-8")
        args = ("s-10", str(self.repo), self.repo, self.marks)
        self.assertIn("persona/persona.md", hook_prompt.persona_line(*args, transcript=str(transcript)))
        self.assertEqual(hook_prompt.persona_line(*args, transcript=str(transcript)), "")

    def test_repositories_with_a_project_file_get_it_other_folders_do_not(self):
        base = Path(os.path.realpath(self._tmp.name))
        front, plain = base / "front", base / "plain"
        (front / "apps" / "shop" / ".claude").mkdir(parents=True)
        (front / "apps" / "shop" / ".claude" / "fw-project.json").write_text('{"key": "acme-shop"}', encoding="utf-8")
        (front / "apps" / "blog").mkdir()
        (plain / "src").mkdir(parents=True)
        for folder in (front, plain):
            subprocess.run(["git", "-C", str(folder), "init", "-q"], check=True, capture_output=True)
        self.assertIn("persona.md", self.line("a", str(front / "apps" / "shop")))
        self.assertIn("persona.md", self.line("b", str(front)))
        self.assertIn("persona.md", self.line("c", str(front / "apps" / "blog")))  # the repository, not the app
        self.assertEqual(self.line("d", str(plain / "src")), "")
        self.assertEqual(self.line("d", "/no-such-folder-for-this-test/side-project"), "")
        self.assertFalse((self.marks / "persona-d").exists())

    def test_no_session_id_or_no_persona_file_gives_nothing(self):
        self.assertEqual(self.line("", str(self.repo)), "")
        self.assertEqual(self.line("../../etc", str(self.repo)), "")
        (self.repo / "persona" / "persona.md").unlink()
        self.assertEqual(self.line("s-3", str(self.repo)), "")

    def test_main_puts_it_after_the_language_line_and_can_be_turned_off(self):
        def run(session_id, env=None):
            out = io.StringIO()
            payload = {"prompt": "xyzzy", "cwd": str(self.repo), "session_id": session_id}
            with mock.patch("sys.stdin", io.StringIO(json.dumps(payload))), \
                    mock.patch.object(hook_prompt, "REPO_DIR", self.repo), \
                    mock.patch.object(hook_prompt, "MARKS", self.marks), \
                    mock.patch.object(hook_prompt.persona_line, "__defaults__", (self.repo, self.marks)), \
                    mock.patch.dict(os.environ, env or {}), redirect_stdout(out):
                self.assertEqual(hook_prompt.main(), 0)
            return json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]

        first = run("m-1")
        self.assertTrue(first.startswith(hook_prompt.LANGUAGE))
        self.assertIn("persona/persona.md", first)
        self.assertEqual(run("m-1"), ALWAYS)
        self.assertEqual(run("m-2", {"FRONT_WIKI_PERSONA_HOOK": "off"}), ALWAYS)


class ResearchLineTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name) / "front-wiki"
        self.repo.mkdir()
        self.marks = Path(self._tmp.name) / "marks"

    def line(self, prompt, session_id="s-1", cwd=None):
        return hook_prompt.research_line(prompt, session_id, cwd or str(self.repo), self.repo, self.marks)

    def test_research_request_in_front_wiki_gets_the_line(self):
        for prompt in ("이거 가능한지 리서치", "웹뷰에서 되는지 조사해줘", "원인 좀 알아봐"):
            self.assertIn("start_session", self.line(prompt), prompt)
        self.assertEqual(self.line("커밋·푸시"), "")
        self.assertEqual(self.line("리서치", cwd="/Users/x/repositories/acme_front"), "")

    def test_research_session_never_gets_the_line(self):
        brief = hook_prompt.RESEARCH_MARK + "\n토큰 API가 가능한지 조사한다."
        self.assertEqual(self.line(brief, "child"), "")
        self.assertEqual(self.line("이것도 가능한지 조사해줘", "child"), "")
        self.assertIn("start_session", self.line("이것도 가능한지 조사해줘", "parent"))

    def test_main_adds_it_and_can_be_turned_off(self):
        def run(env):
            out = io.StringIO()
            payload = json.dumps({"prompt": "이거 가능한지 리서치", "cwd": str(self.repo), "session_id": "m"})
            with mock.patch("sys.stdin", io.StringIO(payload)), redirect_stdout(out), \
                    mock.patch.dict(os.environ, env), \
                    mock.patch.object(hook_prompt.research_line, "__defaults__", (self.repo, self.marks)), \
                    mock.patch.object(hook_prompt, "context_for", return_value=""):
                self.assertEqual(hook_prompt.main(), 0)
            return out.getvalue()
        self.assertIn("start_session", run({}))
        self.assertNotIn("start_session", run({"FRONT_WIKI_RESEARCH_HOOK": "off"}))


if __name__ == "__main__":
    unittest.main()
