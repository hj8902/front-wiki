"""Claude Code hooks that refuse user-facing text written in English.

Register in `~/.claude/settings.json` (`scripts/setup_machine.sh` does it):

    {"hooks": {
      "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command",
        "command": "python3 -I ~/Documents/repositories/front-wiki/scripts/hook_language.py"}]}],
      "Stop": [{"hooks": [{"type": "command",
        "command": "python3 -I ~/Documents/repositories/front-wiki/scripts/hook_language.py"}]}]}}

Reads the hook JSON on stdin and acts on `hook_event_name`:

- `PreToolUse` — the texts the app shows from the call (`wrap_up`: recap, ask, button labels;
  `update_plan`: step names; any tool: `description`, `action_summary`). If one of them is
  English prose, the call is denied and the reason tells the session to write it again
  in Korean. The refused text is never shown.
  It also looks at the progress sentence the session wrote just before the call (the last
  assistant text in the transcript since the last tool result or user message). That sentence
  is already on screen, so the denial makes the session say it again in Korean; the retry
  passes because the sentence is then Korean, or because a tool result now follows it.
  Calls made by a subagent (`agent_id` in the event) are not checked: the user does not read them.
- `Stop` — the turn's last message. If it is English prose, the stop is blocked once
  (`stop_hook_active` lets the second stop through, so a session can never loop here).

"English prose" is judged on what is left once code spans, fenced blocks, URLs and paths are
taken out: at least MIN_WORDS plain English words (identifiers such as `camelCase`, `ALLCAPS`
and words with digits do not count) and more than RATIO times as many of them as words with
Hangul. So a reply that is only a command, a path or an identifier passes, a Korean sentence
with a few English terms passes, and an English answer that merely quotes some Korean does
not. (Until 2026-11-24 one Hangul letter anywhere let the whole text through.)
`FRONT_WIKI_LANG_HOOK=off` turns both checks off. Anything unexpected exits 0 without output:
a broken hook must never block a session. Standard library only.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import List, Optional

MIN_WORDS = 3
RATIO = 2            # English words may be up to RATIO times the Hangul words
_HANGUL_WORD = re.compile(r"[^\s`]*[가-힣][^\s`]*")
_FENCE = re.compile(r"```.*?```", re.S)
_SPAN = re.compile(r"`[^`\n]*`")
_URL = re.compile(r"https?://\S+")
_PATHLIKE = re.compile(r"\S*[/\\_.#=:@]\S*")
_WORD = re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z][a-z]+(?![A-Za-z0-9_-])")  # plain word, not an identifier
TOOL_REASON = ("사용자에게 보이는 글은 한국어로 쓴다. 영어로 쓴 칸: %s. "
               "같은 호출을 한국어로 다시 보낸다 (식별자·명령·경로는 그대로 둔다).")
PROGRESS_REASON = ("방금 도구 호출 앞에 쓴 진행 문장이 영어다. 사용자에게 보이는 글은 한국어로 쓴다. "
                   "그 문장을 한국어로 한 줄 다시 쓰고 같은 호출을 다시 보낸다. 이후 진행 문장도 한국어로 쓴다.")
TAIL_BYTES = 256 * 1024
WAIT_SECONDS = 0.6   # how long to wait for the app to write this call into the transcript
WAIT_STEP = 0.05
STOP_REASON = ("방금 마지막 답이 영어다(한글 인용이 섞여 있어도 문장이 영어면 영어다). "
               "사용자에게 보이는 글은 한국어로 쓴다. "
               "같은 내용을 한국어로 다시 답한다 (식별자·명령·경로는 그대로 둔다).")


def needs_korean(text: object) -> bool:
    """True when `text` is English prose: MIN_WORDS+ plain English words, and more than
    RATIO times as many of them as words with Hangul (code, URLs and paths left out)."""
    if not isinstance(text, str):
        return False
    plain = _FENCE.sub(" ", text)
    plain = _SPAN.sub(" ", plain)
    plain = _URL.sub(" ", plain)
    hangul = len(_HANGUL_WORD.findall(plain))
    plain = _HANGUL_WORD.sub(" ", plain)
    plain = _PATHLIKE.sub(" ", plain)
    english = len(_WORD.findall(plain))
    return english >= MIN_WORDS and english > RATIO * hangul


def tool_texts(tool_name: str, tool_input: dict) -> List[tuple]:
    """[(field label, text)] the app shows to the user from this call."""
    out: List[tuple] = []
    if tool_name.endswith("wrap_up"):
        out.append(("recap", tool_input.get("recap")))
        out.append(("ask", tool_input.get("ask")))
        for i, action in enumerate(_items(tool_input.get("actions")), 1):
            if isinstance(action, dict):
                out.append(("actions[%d].label" % i, action.get("label")))
    elif tool_name.endswith("update_plan"):
        for i, item in enumerate(_items(tool_input.get("items")), 1):
            if isinstance(item, dict):
                out.append(("items[%d]" % i, item.get("content")))
    for field in ("description", "action_summary"):
        out.append((field, tool_input.get(field)))
    return out


def _items(value: object) -> list:
    """A list field, also when the client sent it as a JSON string."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    return value if isinstance(value, list) else []


def last_assistant_text(transcript_path: str) -> str:
    """Text of the last assistant message in a session transcript (JSONL), '' if none."""
    try:
        with open(transcript_path, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return ""
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get("type") != "assistant" or row.get("isSidechain"):
            continue
        content = (row.get("message") or {}).get("content")
        if isinstance(content, str):
            return content
        parts = [b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"]
        return "\n".join(parts)
    return ""


def _tail_rows(transcript_path: str) -> list:
    """The rows in the last TAIL_BYTES of a transcript, newest first."""
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    rows = []
    for line in reversed(data.splitlines()):
        try:
            row = json.loads(line)
        except ValueError:
            continue  # the cut first line, or a blank
        if isinstance(row, dict):
            rows.append(row)
    return rows


def _tail_has(transcript_path: str, needle: str) -> bool:
    try:
        with open(transcript_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - TAIL_BYTES))
            return needle.encode("utf-8") in f.read()
    except OSError:
        return True  # nothing to wait for


def pending_progress_text(transcript_path: str, tool_use_id: str = "") -> str:
    """The assistant text written since the last tool result / user message, '' if none.

    The app writes the transcript a moment after the hook starts, so when the event names
    its call (`tool_use_id`) this waits, at most WAIT_SECONDS, until that call is in the file.
    """
    if tool_use_id:
        deadline = time.time() + WAIT_SECONDS
        while not _tail_has(transcript_path, tool_use_id) and time.time() < deadline:
            time.sleep(WAIT_STEP)
    for row in _tail_rows(transcript_path):
        if row.get("isSidechain"):
            continue
        kind = row.get("type")
        if kind == "user":
            return ""
        if kind != "assistant":
            continue
        content = (row.get("message") or {}).get("content")
        if isinstance(content, str):
            return content
        parts = [b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text"]
        if any(parts):
            return "\n".join(parts)
    return ""


def decide(event: dict) -> Optional[dict]:
    """The JSON to print for this hook event, or None to let it through."""
    name = event.get("hook_event_name")
    if name == "PreToolUse":
        tool_input = event.get("tool_input")
        if not isinstance(tool_input, dict):
            return None
        if event.get("agent_id"):
            return None
        bad = [label for label, text in tool_texts(str(event.get("tool_name", "")), tool_input)
               if needs_korean(text)]
        if bad:
            reason = TOOL_REASON % ", ".join(bad)
        elif needs_korean(pending_progress_text(str(event.get("transcript_path") or ""),
                                                str(event.get("tool_use_id") or ""))):
            reason = PROGRESS_REASON
        else:
            return None
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                       "permissionDecisionReason": reason}}
    if name == "Stop":
        if event.get("stop_hook_active"):
            return None
        text = event.get("last_assistant_message")
        if not isinstance(text, str):
            text = last_assistant_text(str(event.get("transcript_path", "")))
        return {"decision": "block", "reason": STOP_REASON} if needs_korean(text) else None
    return None


def main() -> int:
    if os.environ.get("FRONT_WIKI_LANG_HOOK", "").lower() == "off":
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
