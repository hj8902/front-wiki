"""Claude Code `UserPromptSubmit` hook: put the pages that answer the prompt into context.

Register in `~/.claude/settings.json` (or pass with `claude --settings`):

    {"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command",
      "command": "python3 -I <this checkout>/scripts/hook_prompt.py"}]}]}}

Reads the hook JSON on stdin (`prompt`, `cwd`), scores the approved pages with `fwlib.ask`
(wiki pages plus the project of `cwd`, found by `fwlib.projects`; `FRONT_WIKI_KEY` overrides),
and prints `{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext":
...}}`. The context holds the best page's path, title, `## 요지` and `## 적용` when its BM25
score reaches THRESHOLD, plus one line (path · title) for the next two; below the threshold
nothing is printed, so "커밋해" or "다음" costs nothing. Paths are ones the session can open from `cwd`
(`openable`): the deployed doc for a project page, `~/.claude/wiki/<type>/<slug>.md` for a
wiki page. Always exits 0: a broken wiki must
never block a prompt. Standard library only; well under a second.

Every prompt also gets the LANGUAGE line, wiki match or not: in a long session the rule in
CLAUDE.md is far behind and English narration comes back, and `hook_language.py` can only
refuse a call after the English sentence is already on screen. `FRONT_WIKI_LANG_HOOK=off`
drops the line. The REPORT line follows it for the same reason: `hook_report.py` sees a report only
once it is on screen. `FRONT_WIKI_REPORT_HOOK=off` drops it.

The first prompt of a session also gets the PERSONA line, when `cwd` is this checkout or a
repository with a project file (`.claude/fw-project.json`, see `fwlib/projects.py`): a brief that forgets to point at `persona/persona.md` must not let a work session skip
it (two sessions did, and started without a ticket). "First" is a marker file per `session_id`
under the temp dir, so the line comes once; no `session_id`, no line. `FRONT_WIKI_PERSONA_HOOK=off`
drops it. The line comes again on the first prompt after the conversation was summarized
(a new `isCompactSummary` record in `transcript_path`): the summary drops what the session
read from the persona file, and in one long session 23 of 25 avoidable corrections came after
a summary. The marker keeps how far the transcript was read, so each prompt reads only what
was added since.

A prompt that asks for research, in a session whose `cwd` is front-wiki, gets the RESEARCH line:
the parent session hands research to a new session instead of doing it itself (asked 2026-12-03;
a memory note alone does not hold in a long session). The session that receives the research
must not hand it on again, so a brief carrying RESEARCH_MARK leaves a marker for that
`session_id` and the session never gets the line. `FRONT_WIKI_RESEARCH_HOOK=off` drops it.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fwlib import ask, copied, frontmatter, projects, repo  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent
THRESHOLD = 10.0   # BM25 of the best page; one-word commands score 4-8, real questions 12-30
MAX_CONTEXT = 2500  # chars of the best page's sections we are willing to add
EXTRA = 2          # runners-up listed by path and title only
HEADER = "front-wiki (질문과 관련된 승인 쪽, 먼저 읽고 답한다):"
HEADER_COPY = "공통 지식 (질문과 관련된 승인 쪽, 먼저 읽고 답한다):"  # readers of a copy do not know front-wiki
FOOTER = ("(위 요지·적용은 그 파일 본문 그대로다. 같은 내용을 다시 읽을 필요는 없고, 더 필요한 것이 있을 때만 "
          "그 경로를 연다.)")
LANGUAGE = ("언어: 이 턴의 모든 글을 한국어로 쓴다. 생각(thinking), 도구 호출 앞 진행 문장, 도구 설명, "
            "요약 상자, 답이 모두 해당한다. \"Now …\", \"Next, …\" 같은 영어 진행 문장을 쓰지 않는다. "
            "코드·경로·식별자만 원문 그대로 둔다.")

REPORT = ("보고: 파일을 고쳤거나 요약 상자를 낸 턴의 답은 첫 세 줄을 `**결론:** …` / `**상태:** …` / `**할 일:** …`로 "
          "시작한다. 문단도 결론을 먼저, 사유를 뒤에 쓴다.")

PERSONA = ("업무 절차: 프로젝트 레포(`.claude/fw-project.json`이 있는 레포)의 업무를 맡은 세션이면, 다른 "
           "일을 하기 전에 `%s`를 처음부터 끝까지 읽고 그 절차대로 일한다. 브리프에 이 말이 없어도 "
           "읽는다. 티켓을 먼저 만들고 그 키로 워크트리를 만드는 순서도 거기에 있다. 프로젝트 레포의 코드를 "
           "고치지 않는 세션(위키 정리, 조사)이면 이 줄은 무시한다.")
PERSONA_AGAIN = "대화가 요약돼 앞에서 읽은 업무 절차가 빠졌을 수 있다. 아래대로 다시 읽는다.\n"
MARKS = Path(tempfile.gettempdir()) / "front-wiki-hook"
_SUMMARY = re.compile(rb'"isCompactSummary":\s*true')


def _summaries_since(transcript: str, offset: int) -> tuple:
    """(summary records added after `offset` bytes, new offset). A missing or shrunk file
    (a resumed copy) is read from the start."""
    try:
        size = os.path.getsize(transcript)
        if size < offset:
            offset = 0
        with open(transcript, "rb") as handle:
            handle.seek(offset)
            return len(_SUMMARY.findall(handle.read())), size
    except OSError:
        return 0, offset


def persona_line(session_id: str, cwd: str, repo_dir: Path = REPO_DIR, marks: Path = MARKS,
                 *, transcript: str = "") -> str:
    """The PERSONA line for the first prompt of a session started in this checkout or in a
    repository with a project file, and for the first prompt after each summary of the
    conversation, else "". The marker holds how far `transcript` was read."""
    persona = Path(repo_dir) / "persona" / "persona.md"
    if not re.match(r"^[\w-]{1,80}$", session_id or "") or not persona.is_file():
        return ""
    here = os.path.realpath(cwd) if cwd else ""
    home = os.path.realpath(str(repo_dir))
    if not (here == home or here.startswith(home + os.sep)
            or (os.path.isdir(here) and projects.for_folder(here, Path(repo_dir) / "projects"))):
        return ""
    mark = Path(marks) / ("persona-%s" % session_id)
    line = PERSONA % str(persona).replace(str(Path.home()), "~", 1)
    first = not mark.exists()
    try:
        offset = 0 if first else int(mark.read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        offset = 0
    found, offset = _summaries_since(transcript, offset) if transcript else (0, offset)
    Path(marks).mkdir(parents=True, exist_ok=True)
    mark.write_text(str(offset), encoding="utf-8")
    if first:
        return line
    return PERSONA_AGAIN + line if found else ""


RESEARCH_MARK = "[리서치 세션]"
RESEARCH = ("리서치: 이 글이 리서치 요청(가능한지 조사, 코드·스레드·문서 조사)이면 이 세션에서 직접 조사하지 "
            "않고 `start_session`으로 새 세션을 띄워 맡긴다(fresh, cwd는 front-wiki, 모델 `claude-opus-5-5`). "
            "브리프 첫 줄에 `%s`를 적고, 질문 원문·링크·끝난 모습을 적는다. 이미 여기서 한 조사에 붙는 짧은 "
            "후속 질문이거나 리서치 요청이 아니면 이 줄은 무시한다." % RESEARCH_MARK)
_RESEARCH_WORDS = re.compile(r"리서치|조사해|조사 ?좀|알아봐|알아 ?봐|가능한지")


def research_line(prompt: str, session_id: str, cwd: str, repo_dir: Path = REPO_DIR,
                  marks: Path = MARKS) -> str:
    """The RESEARCH line when `prompt` asks for research in a front-wiki session, else "".
    A session whose brief carries RESEARCH_MARK is the research session: it never gets it."""
    here = os.path.realpath(cwd) if cwd else ""
    home = os.path.realpath(str(repo_dir))
    if not (here == home or here.startswith(home + os.sep)):
        return ""
    mark = None
    if re.match(r"^[\w-]{1,80}$", session_id or ""):
        mark = Path(marks) / ("research-%s" % session_id)
    if RESEARCH_MARK in prompt:
        if mark is not None:
            Path(marks).mkdir(parents=True, exist_ok=True)
            mark.write_text("", encoding="utf-8")
        return ""
    if mark is not None and mark.exists():
        return ""
    return RESEARCH if _RESEARCH_WORDS.search(prompt) else ""


def key_for(cwd: str, repo_dir: Path = REPO_DIR) -> str:
    """The project key whose `deploy_root` (in `projects/<key>/index.md`) contains `cwd`;
    `FRONT_WIKI_KEY` overrides; else the project whose app folder holds `cwd` (`fwlib.projects`),
    when that project dir exists."""
    override = os.environ.get("FRONT_WIKI_KEY")
    if override:
        return override
    try:
        here = os.path.realpath(cwd) + os.sep
        for index in sorted(Path(repo_dir, "projects").glob("*/index.md")):
            root = frontmatter.parse(index.read_text(encoding="utf-8"))[0].get("deploy_root")
            if root and here.startswith(os.path.realpath(os.path.expanduser(str(root))) + os.sep):
                return index.parent.name
        if not os.path.isdir(cwd):  # a worktree that was removed: its path still tells the app
            key = repo.resolve(str(cwd), Path("/"), Path(repo_dir, "projects")).key
            return key if Path(repo_dir, "projects", key).is_dir() else ""
        found = projects.for_path(cwd, Path(repo_dir, "projects"))
    except Exception:  # noqa: BLE001 - never block a prompt
        return ""
    keys = [project.key for project in found if Path(repo_dir, "projects", project.key).is_dir()]
    return keys[0] if len(keys) == 1 else ""


def openable(page: ask.Page, cwd: str, repo_dir: Path = REPO_DIR,
             claude_dir: Path = Path.home() / ".claude") -> str:
    """A path the session can open from `cwd`: a project page's deployed doc (relative when it
    is under `cwd`), a wiki page's copy under `~/.claude/wiki/`, else the front-wiki path."""
    if page.layer == "projects" and page.deploy_doc and os.path.exists(page.deploy_doc):
        doc = os.path.realpath(page.deploy_doc)
        root = os.path.realpath(cwd) if cwd else ""
        return os.path.relpath(doc, root) if root and doc.startswith(root + os.sep) else doc
    if page.layer == "wiki":
        copy = Path(claude_dir) / "wiki" / page.type / ("%s.md" % page.slug)
        if copy.exists():
            return str(copy).replace(str(Path.home()), "~", 1)
    return str((copied.app_of(repo_dir) or Path(repo_dir)) / page.path)


def context_for(prompt: str, key: str, repo_dir: Path = REPO_DIR, cwd: str = "") -> str:
    pages = ask.load_pages(repo_dir, repo_dir / "wiki", repo_dir / "projects", repo_dir / "_local",
                           key or None)
    results = ask.rank(prompt, pages, 1 + EXTRA)
    if not results or results[0][0] < THRESHOLD:
        return ""
    best = results[0][1]
    lines = [HEADER_COPY if copied.app_of(repo_dir) else HEADER, "- %s · %s · %s" % (openable(best, cwd, repo_dir), best.title, best.topic)]
    for heading in ("## 요지", "## 적용"):
        text = ask.section(best.body, heading)
        if text:
            lines.append("  " + heading)
            lines += ["  " + l for l in text.split("\n")]
    body = "\n".join(lines)
    if len(body) > MAX_CONTEXT:
        body = body[:MAX_CONTEXT].rstrip() + " …"
    more = ["- %s · %s" % (openable(p, cwd, repo_dir), p.title) for _s, p in results[1:]]
    if more:
        body += "\n그 밖에 관련 쪽:\n" + "\n".join(more)
    return body + "\n" + FOOTER


PIPELINE = ("집계 대기열 (front-wiki 상위 세션만 해당): 아래가 남아 있으면 이 턴의 요청을 마친 뒤, 턴을 "
            "끝내기 전에 순서대로 처리한다. 사용자에게 묻지 않는다. 승인만 사용자 몫이다: 승인 대기는 "
            "번호 목록으로 묻고, 승인한 것은 묻지 않고 올린다.")


PIPELINE_PROJECT = ("프로젝트 지식 대기열 (이 컴퓨터는 위키 주인의 것이 아니라 프로젝트 지식만 쌓는다): 아래가 "
                    "남아 있으면 이 턴의 요청을 마친 뒤, 턴을 끝내기 전에 순서대로 처리한다. 스킬의 명령은 `%s`에서 "
                    "실행한다. 승인은 사용자에게 번호 목록으로 묻고, 승인한 것은 묻지 않고 그 프로젝트 레포의 "
                    "PR로 올린다. front-wiki에는 커밋하지 않는다.")


PIPELINE_COPY = ("프로젝트 지식 대기열: 끝난 작업에서 배운 것을 이 프로젝트의 문서(`docs/ai-context/`)에 쌓는 일이 "
                 "남아 있다. 이 턴의 요청을 마친 뒤, 턴을 끝내기 전에 처리한다. 승인은 사용자에게 번호 목록으로 묻고, "
                 "승인한 것은 묻지 않고 PR로 올린다. 사용자가 나중에 하겠다고 했으면 이 대화에서 다시 꺼내지 않는다.")


def pipeline_lines(cwd: str, repo_dir: Path = REPO_DIR) -> str:
    """What waits for a tally, a digest, an approval or a push, for a session whose folder is front-wiki itself
    (the session that owns the tally). In a project's copy: for a session of that repository. On the owner's machine a work session in a company repo never
    sees it; on any other machine nobody opens front-wiki, so a project's session gets it."""
    here = os.path.realpath(cwd) if cwd else ""
    from fwlib import candidates, pipeline, publish
    if copied.app_of(repo_dir):
        waiting = pipeline.lines(copied.state_dir(repo_dir), "/context-digest") + publish.lines(Path(repo_dir))
        return "\n".join([PIPELINE_COPY] + waiting) if waiting else ""
    try:
        owner = candidates.is_owner(Path(repo_dir) / "_local")
    except ValueError as error:
        return "front-wiki: %s" % error if here == os.path.realpath(str(repo_dir)) else ""
    if here != os.path.realpath(str(repo_dir)):
        if owner or not os.path.isdir(here) or not projects.for_folder(here, Path(repo_dir) / "projects"):
            return ""
    waiting = pipeline.lines(Path(repo_dir) / "_local")
    try:  # after the digest: bundles to ask about, approved pages not pushed
        waiting += publish.lines(Path(repo_dir))
    except Exception:  # noqa: BLE001 - a broken checkout must not hide the queue
        pass
    return "\n".join([PIPELINE if owner else PIPELINE_PROJECT % repo_dir] + waiting) if waiting else ""


def main() -> int:
    try:
        data = json.loads(sys.stdin.read() or "{}")
        prompt = str(data.get("prompt") or "")
        cwd = str(data.get("cwd") or os.getcwd())
        context = context_for(prompt, key_for(cwd), cwd=cwd) if prompt.strip() else ""
    except Exception as e:  # noqa: BLE001
        print("front-wiki hook: %s" % e, file=sys.stderr)
        return 0
    if copied.app_of(REPO_DIR):
        try:
            copied.started(REPO_DIR)  # what is said from here on may be gathered
        except OSError:
            pass
    if os.environ.get("FRONT_WIKI_PERSONA_HOOK", "").lower() != "off":
        try:
            persona = persona_line(str(data.get("session_id") or ""), cwd,
                                   transcript=str(data.get("transcript_path") or ""))
        except Exception:  # noqa: BLE001 - never block a prompt
            persona = ""
        if persona:
            context = persona + ("\n\n" + context if context else "")
    if os.environ.get("FRONT_WIKI_RESEARCH_HOOK", "").lower() != "off":
        try:
            research = research_line(prompt, str(data.get("session_id") or ""), cwd)
        except Exception:  # noqa: BLE001 - never block a prompt
            research = ""
        if research:
            context = research + ("\n\n" + context if context else "")
    if os.environ.get("FRONT_WIKI_PIPELINE_HOOK", "").lower() != "off":
        try:
            queue = pipeline_lines(cwd)
        except Exception:  # noqa: BLE001 - never block a prompt
            queue = ""
        if queue:
            context = queue + ("\n\n" + context if context else "")
    if os.environ.get("FRONT_WIKI_REPORT_HOOK", "").lower() != "off":
        context = REPORT + ("\n\n" + context if context else "")
    if os.environ.get("FRONT_WIKI_LANG_HOOK", "").lower() != "off":
        context = LANGUAGE + ("\n\n" + context if context else "")
    if context:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
                                                 "additionalContext": context}},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fwlib import copied
    sys.exit(0 if copied.superseded(__file__) else main())
