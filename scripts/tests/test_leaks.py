import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

import leaks as cli
from fwlib import leaks, projects, rawout

# Put together here, so this file holds nothing with the shape of a secret.
JWT = ".".join(["eyJ" + "hbGciOiJIUzI1", "eyJ" + "zdWIiOiIxMjM0", "c2lnbmF0dXJlMTIz"])
SLACK = "xox" + "b-1234567890-abcdef"
API = "sk" + "-ant-Abc123Abc123Abc123Abc"
EMAIL = "someone" + "@corp-mail.co"


def kinds(text, words=()):
    return [kind for _line, kind, _shown in leaks.find(text, words)]


class LeaksTest(unittest.TestCase):
    def test_secrets_are_masked_and_found_without_their_value(self):
        for value in (JWT, SLACK, API):
            self.assertNotIn(value, leaks.mask("앞 %s 뒤" % value))
            self.assertTrue(leaks.mask("앞 %s 뒤" % value).endswith(" 뒤"))
            self.assertNotIn(value, str(leaks.find(value, ())))
            self.assertTrue(kinds(value))
        self.assertEqual(leaks.mask("pass" + "word=abcd12345 끝"), "password=[가린 값: 이름 붙은 비밀값] 끝")

    def test_plain_text_is_left_alone(self):
        for text in ("ask-only-what-code-cannot-answer", "토큰: 디자인 토큰", "token = page.terms.get(token)",
                     "/Users/x/repo", "src/components/home/Banner.tsx", "dev@example.com", "noreply@anthropic.com", "010-0000-4000-8000"):
            self.assertEqual(leaks.mask(text), text)
            self.assertEqual(kinds(text), [], text)

    def test_code_and_routes_are_not_secrets(self):
        for text in ("password: user.password1", "apiKey = import.meta.env.VITE_KEY2", "import '/home/theme'"):
            self.assertEqual(leaks.mask(text), text)
            self.assertEqual(kinds(text), [], text)
        for text in ('password: "user.' + 'password1"', "tok" + "en=a1b2c3d4.e5f6g7h8", "/home/" + "kim/work", "/Users/" + "kim"):
            self.assertTrue(kinds(text), text)

    def test_personal_data(self):
        self.assertEqual(kinds(EMAIL), ["이메일"])
        self.assertEqual(kinds("010-2345" + "-6789"), ["전화번호"])
        self.assertEqual(kinds("010-1234" + "-5678"), [])  # the example number
        self.assertEqual(kinds("192.168" + ".0.12"), ["내부 주소"])
        self.assertEqual(kinds("/Users/" + "someone/repo"), ["사용자 폴더"])

    def test_raw_sections_never_hold_the_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            c = rawout.RawCandidate(uuid="a" * 36, root_session="r" * 36, session_id="s", timestamp="2026-10-01T00:00:00Z",
                                    repo="", branch="", key="k", cwd="", file="f", line=1, turn=1,
                                    text="토큰은 " + JWT, prev_assistant="봤다 " + SLACK)
            rawout.append(Path(tmp), [c])
            text = next(Path(tmp).glob("*.md")).read_text(encoding="utf-8")
            self.assertNotIn(JWT, text)
            self.assertNotIn(SLACK, text)
            self.assertIn("가린 값", text)


class CommitTest(unittest.TestCase):
    """The real git hooks, linked the way setup_machine.sh links them."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.top = Path(self._tmp.name) / "repo"
        self.local = Path(self._tmp.name) / "_local"
        self.local.mkdir()
        (self.local / "owner.json").write_text('{"emails": ["owner@example.com"]}', encoding="utf-8")
        self.words("acme-secret-name")
        self.git("init", "-q", str(self.top), cwd=self._tmp.name)
        for key, value in (("user.name", "t"), ("user.email", "t@example.com")):
            self.git("config", key, value)

    def tearDown(self):
        self._tmp.cleanup()

    def words(self, text):
        (self.local / leaks.WORDS_FILE).write_text(text + "\n", encoding="utf-8")

    def git(self, *args, cwd=None):
        return subprocess.run(["git"] + list(args), cwd=cwd or self.top, capture_output=True, text=True, timeout=30)

    def stage(self, name, text):
        path = self.top / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        self.git("add", "-f", name)

    def run_cli(self, *args):
        err = io.StringIO()
        with redirect_stderr(err):
            code = cli.main(["--repo-dir", str(self.top), "--local-dir", str(self.local)] + list(args))
        return code, err.getvalue()

    def test_clean_commit_passes(self):
        self.stage("a.md", "일반 글\n")
        self.assertEqual(self.run_cli(), (0, ""))

    def test_word_secret_file_name_and_private_folder_stop_it(self):
        self.stage("a.md", "하나\nACME-Secret-Name 이야기\n%s\n" % JWT)
        self.stage("acme-secret-name.md", "x\n")
        self.stage("_local/raw/x.md", "x\n")
        code, err = self.run_cli()
        self.assertEqual(code, 1)
        for part in ("a.md:2", "a.md:3  JWT", "(파일 이름)", "올리지 않는 폴더"):
            self.assertIn(part, err)
        self.assertNotIn(JWT, err)

    def test_the_staged_text_is_read_not_the_file(self):
        self.stage("a.md", "acme-secret-name\n")
        (self.top / "a.md").write_text("깨끗\n", encoding="utf-8")
        self.assertEqual(self.run_cli()[0], 1)

    def test_no_word_list_stops_and_an_empty_one_passes(self):
        self.stage("a.md", "글\n")
        (self.local / leaks.WORDS_FILE).unlink()
        self.assertEqual(self.run_cli()[0], 2)
        self.words("")
        self.assertEqual(self.run_cli()[0], 0)

    def test_work_address_of_the_author(self):
        self.words(r"corp-mail")
        self.git("config", "user.email", EMAIL)
        self.assertEqual(self.run_cli()[0], 1)

    def test_message(self):
        note = self.top / "msg"
        note.write_text("fix: acme-secret-name\n", encoding="utf-8")
        self.assertEqual(self.run_cli("--message", str(note))[0], 1)
        note.write_text("fix: 글\n#acme-secret-name\n", encoding="utf-8")  # `commit -m` keeps this line
        self.assertEqual(self.run_cli("--message", str(note))[0], 1)
        note.write_text("fix: 글\n# ------------------------ >8 ------------------------\n-acme-secret-name\n", encoding="utf-8")
        self.assertEqual(self.run_cli("--message", str(note))[0], 0)  # the diff that `commit -v` shows

    def test_broken_owner_file_is_said(self):
        (self.local / "owner.json").write_text('{"emails": [', encoding="utf-8")
        code, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("owner.json cannot be read", err)


class ConfigFromACloneTest(unittest.TestCase):
    def test_names_may_not_hold_a_path(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".claude" / "fw-project.json"
            path.parent.mkdir()
            for data in ({"key": "a", "work_skill": "../../x"}, {"key": "../a"}, {"key": "a", "work_skill": "a\nb"}):
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(projects.ConfigError):
                    projects.load(path)

    def test_a_pattern_that_never_ends_is_given_up(self):
        projects._spent = 0.0
        self.assertIsNone(projects.search(r"^(a+)+$", "a" * 40 + "_x"))
        self.assertTrue(projects.search("^a", "ab"))
        self.assertFalse(projects.search("^b", "ab"))
        projects._spent = 0.0
        slow = projects.Project(key="a", folder=Path("."), branch_name=r"^(a+)+$")
        self.assertFalse(slow.branch_ok("a" * 40 + "_x"))  # not told in time: refused, not let through
        projects._spent = 0.0


if __name__ == "__main__":
    unittest.main()
