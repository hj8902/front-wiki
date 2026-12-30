#!/usr/bin/env python3
"""Claude Code hook: the parts of "check first, then ask" and of the report format a shape can tell.

Register in `~/.claude/settings.json` (`scripts/setup_machine.sh` does it):

    {"hooks": {"PreToolUse": [{"matcher": "AskUserQuestion", "hooks": [{"type": "command",
      "command": "python3 -I ~/Documents/repositories/front-wiki/scripts/hook_report.py"}]}],
     "Stop": [{"hooks": [{"type": "command", "command": "… same …"}]}]}}

Reads the hook JSON on stdin and looks at this turn in the transcript (`transcript_path`): the
rows since the last message that is not a tool result.

`PreToolUse` on `AskUserQuestion`
- refused when the turn has looked at nothing (no tool call but the plan / question tools):
  facts are checked in code, files and threads first, and only what they cannot answer is asked.
  A go-ahead question ("…할까요?") passes: nothing to look up answers it.

`Stop` (the last answer of the turn)
- its last paragraph is a question, not a go-ahead, and the turn looked at nothing: sent back
- the turn changed files or wrapped up work, the answer is a report (REPORT_CHARS or longer) and
  its first three lines are not 결론 / 상태 / 할 일: sent back
- a report already going back for its first three lines also has the paragraphs named that give the
  reason first and reach the conclusion through a connective ("…있습니다. 그래서 …"). Alone this
  sends nothing back: the first answer stays on screen, so the user read the whole report twice
  (2026-12-29). Code, `>` quotes (drafts for other people) and quoted words are left out
- the turn began with another session's report and the answer does not say what was and was not
  checked (none of MARKS): sent back
- the prompt quotes a sentence back and questions it (`<sentence> > <question>`) and the turn
  looked at nothing: sent back. A quoted-back sentence is the user saying it looks wrong; its
  ground is opened again before it is defended (2026-12-28: six such prompts were answered from
  inside a premise nobody had checked).
- the answer says something is absent or is only in one place ("…에 없습니다", "…에만 있다",
  a table cell "없음") and the turn looked at nothing: sent back

What it cannot tell, and does not try: whether what was read answers the question, whether the
look was the right one (a folder listing that shows no link targets passes), whether a premise is
the user's or one the answer added, whether a sentence carries one fact, whether a table or a
diagram was the right form, whether a paragraph with no connective puts its reason first. A `Stop` check sends an answer back once; the rewrite is not checked.
The hook never fails a session: any error lets the call through. `FRONT_WIKI_REPORT_HOOK=off`
turns it off.
"""
import json
import os
import re
import sys
from typing import List, Optional

TAIL_BYTES = 2 * 1024 * 1024
REPORT_CHARS = 400
NOT_LOOKING = {"AskUserQuestion", "ToolSearch", "MarkChapter", "mcp__ccd_turn__update_plan",
               "mcp__ccd_turn__wrap_up"}
CHANGES = {"Edit", "Write", "NotebookEdit", "MultiEdit", "mcp__ccd_turn__wrap_up"}
HEADS = ("결론", "상태", "할 일")
MARKS = ("세션 보고", "제가 확인", "확인하지 않", "확인하지 못", "확인한 것", "직접 확인")
SESSION_NOTE = "It reported (quoted child output"
SUMMARY_NOTE = "This session is being continued from a previous conversation"
_GO_AHEAD = re.compile(r"까요\s*\?\**\s*$")
_FENCE = re.compile(r"```.*?```", re.S)
_LEAD = re.compile(r"^[\s#>*_\-\d.]*")
_NOT_TYPED = re.compile(r"<(system-reminder|task-notification|side-sessions-event|pasted_content)\b.*?</\1>",
                        re.S)
# "<my sentence> > <their question>": one ">" (or ">>") on the line, a sentence before it.
_QUOTED_BACK = re.compile(r"^[^>\n]{12,}[.다요음됨]\s*>{1,2}\s*[^>\s][^>\n]*$", re.M)
_SAID = re.compile(r'"[^"\n]*"|“[^”\n]*”|「[^」\n]*」')  # words quoted from someone, not a claim
_ABSENT = re.compile(r"(?:에|에는|에도|에서는)\s?없(?:습니다|음|다|어요)|어디에도\s?없|에만\s?(?:있|남)|\|\s*없음")
_QUOTE_LINE = re.compile(r"^[ \t]*>.*$", re.M)
_CODE = re.compile(r"`[^`\n]*`")
# A blank line, or a line that starts a list item, a heading, a table row or a "**label" line.
_PARAGRAPH = re.compile(r"\n[ \t]*\n|\n(?=[ \t]*(?:[-*+] |\d+[.)] |#|\||\*\*))")
_REASON_FIRST = re.compile(r"[.!?][)\]*_]*\s+[*_]*(?:그래서|따라서|그러므로|그러니까?)[*_]*[\s,]")

R_ASK = ("이 턴에 아무것도 읽지 않고 묻고 있다. 사실·동작은 코드·파일·스레드에서 먼저 확인하고, "
         "거기서 답이 안 나오는 것만 묻는다. 확인한 뒤 다시 묻는다. "
         "진행 승인(\"…할까요?\")만 묻는 것이면 질문을 그 형태로 쓴다.")
R_HEADS = ("작업을 한 턴의 보고인데 첫 세 줄이 결론·상태·할 일이 아니다. 답을 "
           "`**결론:** …` / `**상태:** …` / `**할 일:** …` 세 줄로 시작해 다시 쓴다.")
R_ORDER = ("사유를 먼저 쓰고 \"그래서·따라서\"로 결론을 낸 문단이 있다. 결론을 문단 맨 앞으로 옮기고 사유를 "
           "뒤에 붙여(\"…합니다. …이기 때문입니다.\") 답 전체를 다시 쓴다. 접속어만 지우지 않는다. 걸린 문단: ")
R_QUOTED = ("사용자가 내 문장을 인용해 되묻고 있는데 이 턴에 아무것도 열어 보지 않았다. 인용된 문장은 "
            "\"그 말이 이상하다\"는 신호다. 그 문장의 근거(파일·코드·기록)를 다시 열어 확인하고, 내가 덧붙인 "
            "전제가 있는지 본 뒤 다시 답한다.")
R_ABSENT = ("답이 무엇이 없다거나 한 곳에만 있다고 단정하는데 이 턴에 아무것도 열어 보지 않았다. 그 자리를 "
            "직접 열어(연결 파일이면 가리키는 곳까지) 확인한 뒤 다시 쓴다.")
R_SESSION = ("이 턴은 다른 세션의 보고로 시작했는데, 답에 무엇을 직접 확인했고 무엇이 세션 보고인지가 "
             "없다. 확인할 수 있는 것은 확인하고, \"제가 확인한 것\"과 \"세션 보고이고 제가 확인하지 "
             "않은 것\"을 갈라 다시 쓴다.")


def _rows(transcript_path: str) -> list:
    """The rows in the last TAIL_BYTES of a transcript, newest first."""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - TAIL_BYTES))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    rows = []
    for line in reversed(data.splitlines()):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and not row.get("isSidechain"):
            rows.append(row)
    return rows


def _prompt_text(row: dict) -> Optional[str]:
    """The text of a user row that starts a turn, None for a tool result row."""
    content = (row.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return None
    texts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text"]
    return "\n".join(texts) if texts else None


def turn(transcript_path: str) -> dict:
    """What this turn did so far: tool names, the prompt that began it, the last answer text."""
    tools: List[str] = []
    prompt, answer = "", None
    for row in _rows(transcript_path):
        kind = row.get("type")
        if kind == "user":
            text = _prompt_text(row)
            if text is not None:
                prompt = text
                break
        elif kind == "assistant":
            content = (row.get("message") or {}).get("content")
            blocks = content if isinstance(content, list) else []
            tools += [str(b.get("name", "")) for b in blocks
                      if isinstance(b, dict) and b.get("type") == "tool_use"]
            if answer is None:
                parts = [b.get("text", "") for b in blocks
                         if isinstance(b, dict) and b.get("type") == "text"]
                if isinstance(content, str):
                    answer = content
                elif any(parts):
                    answer = "\n".join(parts)
    return {"tools": tools, "prompt": prompt, "answer": answer or ""}


def looked(tools: List[str]) -> bool:
    return any(name and name not in NOT_LOOKING for name in tools)


def is_go_ahead(question: str) -> bool:
    return bool(_GO_AHEAD.search(question.strip()))


def closing_question(text: str) -> str:
    """The last paragraph when it ends as a question, else ''."""
    paragraphs = [p.strip() for p in _FENCE.sub("", text).split("\n\n") if p.strip()]
    last = paragraphs[-1] if paragraphs else ""
    return last if last.rstrip("*_ ").endswith("?") else ""


def has_heads(text: str) -> bool:
    lines = [_LEAD.sub("", line) for line in text.splitlines() if line.strip()][:3]
    return len(lines) == 3 and all(line.startswith(head) for line, head in zip(lines, HEADS))


def reason_first(text: str) -> List[str]:
    """The paragraphs and list items that reach their conclusion through a connective."""
    text = _QUOTE_LINE.sub("", _FENCE.sub("", text))
    return [" ".join(p.split()) for p in _PARAGRAPH.split(text)
            if _REASON_FIRST.search(_SAID.sub("", _CODE.sub("", p)))]


def quoted_back(prompt: str) -> bool:
    """The user typed `<a sentence of mine> > <a question about it>`."""
    typed = _FENCE.sub("", _NOT_TYPED.sub("", prompt))
    if SESSION_NOTE in prompt or SUMMARY_NOTE in prompt:
        return False
    return bool(_QUOTED_BACK.search(typed))


def check_ask(tool_input: dict, tools: List[str]) -> Optional[str]:
    questions = [str(q.get("question", "")) for q in tool_input.get("questions") or []
                 if isinstance(q, dict)]
    if looked(tools) or (questions and all(is_go_ahead(q) for q in questions)):
        return None
    return R_ASK


def check_answer(text: str, seen: dict) -> Optional[str]:
    tools = seen["tools"]
    question = closing_question(text)
    if question and not is_go_ahead(question) and not looked(tools):
        return R_ASK
    if SESSION_NOTE in seen["prompt"] and not any(mark in text for mark in MARKS):
        return R_SESSION
    if not looked(tools):
        if quoted_back(seen["prompt"]):
            return R_QUOTED
        if _ABSENT.search(_SAID.sub("", _FENCE.sub("", text))):
            return R_ABSENT
    if (not any(name in CHANGES for name in tools) or len(_FENCE.sub("", text)) < REPORT_CHARS
            or has_heads(text)):
        return None
    late = reason_first(text)
    if not late:
        return R_HEADS
    return f"{R_HEADS} {R_ORDER}" + " / ".join(f"「{p[:60]}…」" for p in late[:5])


def decide(event: dict) -> Optional[dict]:
    """The JSON to print for this hook event, or None to let it through."""
    if event.get("agent_id"):
        return None
    name = event.get("hook_event_name")
    path = str(event.get("transcript_path") or "")
    if name == "PreToolUse" and event.get("tool_name") == "AskUserQuestion":
        tool_input = event.get("tool_input")
        if not isinstance(tool_input, dict) or not path:
            return None
        reason = check_ask(tool_input, turn(path)["tools"])
        if reason:
            return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                           "permissionDecisionReason": reason}}
    elif name == "Stop" and not event.get("stop_hook_active") and path:
        seen = turn(path)
        text = event.get("last_assistant_message")
        reason = check_answer(text if isinstance(text, str) else seen["answer"], seen)
        if reason:
            return {"decision": "block", "reason": reason}
    return None


def main() -> int:
    if os.environ.get("FRONT_WIKI_REPORT_HOOK", "").lower() == "off":
        return 0
    try:
        event = json.load(sys.stdin)
        out = decide(event) if isinstance(event, dict) else None
        if out:
            print(json.dumps(out, ensure_ascii=False))
    except Exception:  # noqa: BLE001 - never block a session because the hook broke
        pass
    return 0


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fwlib import copied
    sys.exit(0 if copied.superseded(__file__) else main())
