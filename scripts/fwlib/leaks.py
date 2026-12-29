"""What must not leave this machine: secret values, personal data, private names.

Three users:

    mask(text)      session text on its way into `_local/raw/` (`rawout.py`). The raw files stay on
                    this machine, but pages are written from them, so a token is cut out at the door
    find(text, ..)  text on its way into a commit of this public repository (`scripts/leaks.py`,
                    run by `githooks/pre-commit` and `githooks/commit-msg`)

    find_personal(text)   a project page about to be written into its company repository
                    (`candidates.py approve`): secrets and personal data only, names are fine there

Private names (company, products, repositories, ticket prefixes, people) differ per owner and are
themselves private, so they are read from `_local/private-words.txt`, which git does not track: one
regular expression per line, case ignored, `#` starts a comment.

This finds what has a shape or a name. A sentence that gives something away by its meaning is not
found; the person or the session that commits reads the diff for that (`skills/wiki-publish`).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional, Tuple

WORDS_FILE = "private-words.txt"
PRIVATE_DIRS = ("_local/", "projects/")  # never tracked, even when added by force

# The group `v`, when there is one, is the value; else the whole match is.
SECRETS = tuple((kind, re.compile(pattern)) for kind, pattern in (
    ("비밀 키", r"-----BEGIN [A-Z ]*PRIVATE KEY-----(?:[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)?"),
    ("JWT", r"\beyJ[\w-]{8,}\.[\w-]{8,}(?:\.[\w-]*)?"),
    ("Slack 토큰", r"\bxox[a-z]-[\w-]{10,}|\bxapp-[\w-]{10,}"),
    ("Slack 웹훅", r"hooks\.slack\.com/services/[\w/]{10,}"),
    ("GitHub 토큰", r"\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}"),
    ("GitLab 토큰", r"\bglpat-[\w-]{15,}"),
    ("AWS 키", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("Google 키", r"\bAIza[\w-]{30,}"),
    ("API 키", r"(?<![\w-])sk-(?=[\w-]*\d)(?=[\w-]*[A-Z])[\w-]{20,}"),
    ("서비스 토큰", r"\b(?:ntn|npm|figd)_[\w-]{20,}"),
    ("Bearer 토큰", r"(?i)\bbearer\s+(?P<v>(?=[\w.~+/-]*\d)[\w.~+/-]{16,})"),
    ("주소 속 비밀번호", r"://[^\s/:@]+:(?P<v>[^\s/@]{3,})@"),
    ("이름 붙은 비밀값", r"(?i)(?:password|passwd|secret|token|api[_-]?key|비밀번호|인증번호)[\"']?\s*[:=]\s*(?P<q>[\"'])?"
                       # not `user.password1` in code: words joined by dots, without quotes
                       r"(?(q)|(?!(?:[a-z_$]+\d{0,2}\.)+[a-z_$]+\d{0,2}(?![\w.~+/!@#$%^&*-])))"
                       r"(?P<v>(?=[\w.~+/!@#$%^&*-]*\d)[\w.~+/!@#$%^&*-]{8,})"),
))
PERSONAL = tuple((kind, re.compile(pattern)) for kind, pattern in (
    ("이메일", r"(?i)\b[\w.+-]+@(?!(?:[\w-]+\.)*example\.(?:com|org)\b|users\.noreply\.github\.com\b"
              r"|github\.com\b|anthropic\.com\b)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
    ("전화번호", r"(?<![\w-])(?!010-?(?:1234-?5678|0000-?0000))01[016789]-?\d{3,4}-?\d{4}(?![\w-])"),
    ("주민등록번호", r"(?<![\w-])\d{6}-[1-4]\d{6}(?![\w-])"),
    ("내부 주소", r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"
                r"|\b[\w-]+\.(?:internal|corp)\b"),
    ("사용자 폴더", r"(?<![\w.)}\]*-])/(?:Users/(?!x\b)[A-Za-z][\w.-]*|home/(?!x\b)[A-Za-z][\w.-]*(?=/[\w.-]))"),
))

Found = Tuple[int, str, str]  # line number, kind, what to show


def mask(text: str) -> str:
    """`text` with every secret value replaced by `[가린 값: <kind>]`."""
    for kind, pattern in SECRETS:
        def cut(match, kind=kind):
            whole, note = match.group(0), "[가린 값: %s]" % kind
            if "v" not in pattern.groupindex:
                return note
            start, end = match.start("v") - match.start(), match.end("v") - match.start()
            return whole[:start] + note + whole[end:]
        text = pattern.sub(cut, text)
    return text


def load_words(local_dir) -> Optional[List["re.Pattern"]]:
    """The private names; None when the file is not there (an empty file means "none")."""
    try:
        lines = (Path(local_dir) / WORDS_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    out = []
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if line and not line.startswith("#"):
            try:
                out.append(re.compile(line, re.I))
            except re.error as error:
                raise ValueError("%s:%d: %s" % (WORDS_FILE, number, error))
    return out


def find(text: str, words) -> List[Found]:
    """Every leak in `text`. A secret value is never shown, only its kind and its first letters."""
    out = []
    for kind, pattern in SECRETS:
        for match in pattern.finditer(text):
            value = match.group("v") if "v" in pattern.groupindex else match.group(0)
            out.append((match.start(), kind, value[:4] + "…"))
    for kind, pattern in PERSONAL:
        out += [(m.start(), kind, m.group(0)) for m in pattern.finditer(text)]
    for pattern in words or ():
        out += [(m.start(), "회사·프로젝트 낱말", m.group(0)) for m in pattern.finditer(text) if m.group(0)]
    return [(text.count("\n", 0, at) + 1, kind, shown) for at, kind, shown in sorted(out)]


def find_personal(text: str) -> List[Found]:
    """What may not enter a company repository either. Its own internal addresses may."""
    return [hit for hit in find(text, None) if hit[1] != "내부 주소"]


def private_path(path: str) -> bool:
    return path.startswith(PRIVATE_DIRS)
