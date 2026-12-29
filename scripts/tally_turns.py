#!/usr/bin/env python3
"""시험 집계용 추출: 세션 전사 하나에서 사용자 턴·메모리 쓰기·기억 요청을 뽑는다.

    python3 -I scripts/tally_turns.py <세션 id 앞자리 | jsonl 경로> [--projects-dir DIR]

뽑는 것 넷과 빈 표 하나:
  1. 사용자 턴 — `type=user` 줄(U)과, 세션이 일하는 중에 보내 대기열 줄
     (`queue-operation`·`enqueue`)이나 첨부 줄(`queued_command`)에만 남은 글(Q).
     두 곳에 다 있으면 한 번만. 요약 줄(`isCompactSummary`)은 사람 글이 아니다.
  2. 메모리 쓰기 — 메모리 폴더(`…/memory/*.md`)에 쓴 Write·Edit·Bash 호출과 직전 사용자 말.
  3. 기억 요청 — "기억해", "다음부터", "앞으로 … 하지 마" 같은 말이 든 사용자 턴.
     뒤따른 메모리 쓰기가 있으면 그 파일을, 없으면 "세션 안에만"이라고 적는다.
     어휘로 고른 후보라 오탐이 섞인다. 판정은 집계하는 쪽이 한다.

  4. 세션의 약속 — 세션이 "앞으로 …하겠습니다"처럼 답한 문장. 같은 구간에 메모리 쓰기가
     없으면 "세션 안에만"이다. 그 약속은 세션이 끝나면 사라진다.
  5. 조치 표 — 빈 표와 원인·처방 대응. 집계하는 쪽이 채운다.

같은 세션의 전사가 여럿이면(요약·재개 때 사본이 생긴다) 첫 기록이 같은 것 중
가장 늦게 끝난 파일을 쓴다. 읽기만 하고 아무것도 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

# Claude Code names a project's session folder after its path, every other character a dash.
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECTS = Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))

_REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
# 사람 글이 아닌 것의 머리말: 알림, 서브에이전트 회신, 세션 간 메시지, 스킬 로드, 요약, 브리프.
NOT_HUMAN = (
    "<task-notification", "<agent-message", "<cross-session-message", "<system-reminder",
    "<side-sessions-event", "<ci-monitor-event", "<local-command", "<command-name",
    "<artifact-content-authored-by-others",
    "Another Claude session sent", "Base directory for this skill",
    "This session is being continued", "Background (from the session",
    "[Request interrupted", "Caveat:",
)
# 기억 요청 후보를 고르는 어휘. 넓게 잡고 사람이 거른다.
REMEMBER = re.compile(
    r"기억해|기억하|유념|명심|다음부터|앞으로|이제부터|원칙은|문서에 적어|메모(?:해|에)"
    r"|(?:하지|쓰지|넣지|만들지|올리지|묻지)\s*(?:마|말)|말아\s*줘|말라고|절대|항상"
)
# 세션이 답에서 한 약속. 메모리에 안 쓰면 그 세션 안에만 남는다.
PROMISE = re.compile(
    r"(?:앞으로|다음부터|이제부터|이후로는)[^.。\n]{0,80}(?:겠|ㄹ게|할게|을게|습니다|어요|아요|한다|않는다)"
    r"|기억하겠|기억해\s*두|명심하겠|유념하겠|메모리에\s*(?:저장|적)"
)
_SENTENCE = re.compile(r"[^.。\n]*")
_MEMORY_PATH = re.compile(r"/memory/([\w.-]+\.md)")
_BASH_WRITES = re.compile(
    r">>?|\btee\b|\bsed\s+-i|\brm\b|\bmv\b|\bcp\b|open\([^)]*['\"][wa]['\"]|\.write_text\(|\.write\(")
FOLLOW_TURNS = 2  # 기억 요청 뒤 이만큼의 사용자 턴 안에 쓴 메모리를 그 요청의 기록으로 본다.
DELIVERY_SPAN = 3  # 대기열 글은 뒤따르는 user 줄 이만큼 안에서만 "전달된 것"을 찾는다.


def norm(text: str) -> str:
    return " ".join(text.split())


def is_human(text: Optional[str]) -> bool:
    return bool(text) and not text.lstrip().startswith(NOT_HUMAN)


def user_text(record: dict) -> Optional[str]:
    """user 줄에서 사람이 쓴 글만. 도구 결과·메타 줄·붙은 알림은 뺀다."""
    if record.get("type") != "user" or record.get("isMeta") or record.get("isSidechain"):
        return None
    if record.get("isCompactSummary"):
        # 요약 줄은 앞 구간의 사용자 말을 인용한다. 사람 글로 세면 인용된 대기열 글이 중복으로 버려진다.
        return None
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        text = _REMINDER.sub("", content).strip()
        return text if is_human(text) else None
    if not isinstance(content, list):
        return None
    if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return None
    parts = [_REMINDER.sub("", b.get("text", "")).strip()
             for b in content if isinstance(b, dict) and b.get("type") == "text"]
    text = "\n".join(p for p in parts if is_human(p))
    return text or None


def queued_text(record: dict) -> Optional[str]:
    if record.get("type") != "queue-operation" or record.get("operation") != "enqueue":
        return None
    content = record.get("content")
    return content if isinstance(content, str) and is_human(content) else None


def attached_text(record: dict) -> Optional[str]:
    """일하는 중에 보낸 글이 턴 사이에 끼어 전달될 때 남는 첨부 줄. 대기열 줄의 content가 빈 경우가 있다."""
    if record.get("type") != "attachment":
        return None
    attachment = record.get("attachment") or {}
    if attachment.get("type") != "queued_command":
        return None
    prompt = attachment.get("prompt")
    if isinstance(prompt, list):
        parts = [_REMINDER.sub("", b.get("text", "")).strip()
                 for b in prompt if isinstance(b, dict) and b.get("type") == "text"]
        prompt = "\n".join(p for p in parts if is_human(p))
    if not isinstance(prompt, str):
        return None
    prompt = _REMINDER.sub("", prompt).strip()
    return prompt if is_human(prompt) else None


@dataclass
class Turn:
    ts: str
    source: str  # "U" = user 줄, "Q" = 대기열에만
    text: str


@dataclass
class MemoryWrite:
    ts: str
    tool: str
    file: str
    body: str
    after_turn: int  # 직전 사용자 턴 번호(1부터), 없으면 0


@dataclass
class Promise:
    ts: str
    text: str
    after_turn: int


@dataclass
class Tally:
    path: Path
    siblings: int
    turns: List[Turn] = field(default_factory=list)
    writes: List[MemoryWrite] = field(default_factory=list)
    promises: List[Promise] = field(default_factory=list)


def _records(path: Path):
    with open(path, errors="replace") as handle:
        for line in handle:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def _span(path: Path) -> Tuple[Optional[str], Optional[str]]:
    """(첫 기록의 uuid, 마지막 시각). 같은 세션의 사본은 첫 uuid가 같다."""
    first = last = None
    with open(path, errors="replace") as handle:
        for line in handle:
            if first is None:
                match = re.search(r'"uuid":\s*"([^"]+)"', line)
                if match:
                    first = match.group(1)
            match = re.search(r'"timestamp":\s*"([^"]+)"', line)
            if match:
                last = match.group(1)
    return first, last


def pick_transcript(path: Path) -> Tuple[Path, int]:
    """같은 세션의 사본 전사 중 가장 늦게 끝난 것과, 사본 수.

    시작 시각만으로 가리면 안 된다. 동시에 띄운 다른 세션은 0.3초 차로 시작한다.
    """
    first, last = _span(path)
    if not first:
        return path, 1
    best, best_last, count = path, last or "", 1
    for other in path.parent.glob("*.jsonl"):
        if other == path:
            continue
        o_first, o_last = _span(other)
        if o_first != first:
            continue
        count += 1
        if (o_last or "") > best_last:
            best, best_last = other, o_last or ""
    return best, count


def resolve(target: str, projects_dir: Path) -> Path:
    path = Path(target).expanduser()
    if path.is_file():
        return path
    matches = sorted(projects_dir.glob(target + "*.jsonl"))
    if len(matches) != 1:
        raise SystemExit("error: 전사를 하나로 못 정했다 ({}개): {}".format(len(matches), target))
    return matches[0]


def _memory_writes(record: dict) -> List[Tuple[str, str, str]]:
    found = []
    for block in (record.get("message") or {}).get("content") or []:
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        args = block.get("input") or {}
        name = block.get("name")
        if name in ("Write", "Edit"):
            match = _MEMORY_PATH.search(args.get("file_path", ""))
            if match:
                found.append((name, match.group(1), norm(args.get("content") or args.get("new_string") or "")))
        elif name == "Bash":
            command = args.get("command", "")
            files = _MEMORY_PATH.findall(command)
            if "/memory/" in command and _BASH_WRITES.search(command):
                found.append((name, ", ".join(dict.fromkeys(files)) or "(memory/)", norm(command)))
    return found


def _promises(record: dict) -> List[str]:
    found = []
    for block in (record.get("message") or {}).get("content") or []:
        if not isinstance(block, dict) or block.get("type") != "text":
            continue
        text = block.get("text", "")
        for match in PROMISE.finditer(text):
            start = max(text.rfind("\n", 0, match.start()), text.rfind(". ", 0, match.start())) + 1
            sentence = norm(_SENTENCE.match(text, start).group(0))
            if sentence and sentence not in found:
                found.append(sentence)
    return found


def tally(path: Path) -> Tally:
    path, siblings = pick_transcript(path)
    result = Tally(path=path, siblings=siblings)
    events = []  # (ts, kind, payload)
    for record in _records(path):
        ts = (record.get("timestamp") or "")[:19]
        text = user_text(record)
        if text:
            events.append((ts, "U", norm(text)))
            continue
        text = queued_text(record)
        if text:
            events.append((ts, "Q", norm(text)))
            continue
        text = attached_text(record)
        if text:
            events.append((ts, "A", norm(text)))
            continue
        if record.get("type") == "assistant" and not record.get("isSidechain"):
            for tool, name, body in _memory_writes(record):
                events.append((ts, "W", (tool, name, body)))
            for sentence in _promises(record):
                events.append((ts, "P", sentence))
    dropped = _delivered(events)
    for index, (ts, kind, payload) in enumerate(events):
        if kind == "U":
            result.turns.append(Turn(ts, "U", payload))
        elif kind in ("Q", "A"):
            if index not in dropped:
                result.turns.append(Turn(ts, "Q", payload))
        elif kind == "W":
            tool, name, body = payload
            result.writes.append(MemoryWrite(ts, tool, name, body, len(result.turns)))
        else:
            result.promises.append(Promise(ts, payload, len(result.turns)))
    return result


def _delivered(events: list) -> set:
    """대기열·첨부 글 가운데 세지 않을 것의 자리.

    같은 글은 세 곳에 남을 수 있다: 대기열 줄(Q), 첨부 줄(A), 뒤에 전달된 user 줄(U).
    - Q·A 뒤의 user 줄 DELIVERY_SPAN개 안에 같은 글(또는 그 글이 절반 이상인 글)이 있으면 그 user 줄이 전달본이다.
      user 줄 하나는 대기열 글 하나만 받는다. 전사 어디든 글자가 겹치면 빼던 방식은, 사용자 말을
      인용한 긴 글과 짧은 대기열 글을 같은 글로 봤다.
    - 첨부 줄은 앞의 같은 대기열 줄과 한 건이다.
    """
    dropped, used_u, used_q = set(), set(), set()
    user_at = [i for i, e in enumerate(events) if e[1] == "U"]
    for index, (_, kind, payload) in enumerate(events):
        if kind not in ("Q", "A"):
            continue
        if kind == "A":
            twin = next((j for j in range(index - 1, -1, -1)
                         if events[j][1] == "Q" and events[j][2] == payload and j not in used_q), None)
            if twin is not None:
                used_q.add(twin)
                dropped.add(index)
                continue
        later = [j for j in user_at if j > index][:DELIVERY_SPAN]
        match = next((j for j in later if j not in used_u and events[j][2] == payload), None)
        if match is None:
            # 여러 대기열 글이 한 user 줄로 묶여 전달된 경우. 짧은 글("응")이 긴 글 안의 글자와
            # 겹친 것은 전달본이 아니므로, 그 user 줄의 절반 이상을 차지할 때만 같은 글로 본다.
            match = next((j for j in later if j not in used_u and payload in events[j][2]
                          and len(payload) * 2 >= len(events[j][2])), None)
        if match is not None:
            used_u.add(match)
            dropped.add(index)
    return dropped


def _files_near(result: Tally, turn_index: int, span: int = FOLLOW_TURNS) -> List[str]:
    """그 턴부터 span개 턴 구간 안에 쓴 메모리 파일(색인 제외)."""
    files: List[str] = []
    for write in result.writes:
        if turn_index <= write.after_turn < turn_index + span:
            files.extend(f for f in write.file.split(", ") if f != "MEMORY.md" and f not in files)
    return files


def session_promises(result: Tally) -> List[Tuple[Promise, List[str]]]:
    """세션의 약속마다 (약속, 같은 구간의 메모리 파일들). 파일이 없으면 세션 안에만 남은 것."""
    # 약속은 그 답을 한 구간에 쓴 메모리만 본다. 다음 턴의 쓰기는 다른 일이다.
    return [(p, _files_near(result, p.after_turn, span=1)) for p in result.promises if p.after_turn]


def remember_requests(result: Tally) -> List[Tuple[int, Turn, List[str]]]:
    """기억 요청 후보마다 (턴 번호, 턴, 뒤따른 메모리 파일들). 파일이 없으면 세션 안에만 남은 것."""
    out = []
    for index, turn in enumerate(result.turns, start=1):
        if not REMEMBER.search(turn.text):
            continue
        out.append((index, turn, _files_near(result, index)))
    return out


# 집계하는 쪽이 채우는 빈 표. 교정을 보고 곧바로 "규칙 한 줄 추가"로 가지 않게 한다.
# "이미 있는 자리" 칸을 채우려면 persona·위키·레포 지침을 먼저 찾아봐야 한다.
ACTION_TABLE = """## 5. 조치 표 — 집계하는 쪽이 채운다. 빈 칸이 있으면 처방을 쓰지 않는다
| 교정(턴) | 이미 있는 자리(경로:줄, 없으면 "없음") | 세션이 알았나(전사 근거) | 원인 | 처방 |
|---|---|---|---|---|
| | | | | |

원인은 셋 중 하나다. 처방은 원인이 정한다.
- 규칙이 없었다 → 규칙을 더한다.
- 규칙이 있는데 세션에 닿지 않았다 → 전달 경로(브리프·스킬·배포)를 고친다.
- 규칙을 알고도 어겼다 → 검사(리뷰 정의·훅·스크립트)를 고친다. 글을 더하지 않는다."""


def render(result: Tally, width: int = 300) -> str:
    lines = ["# 전사 {} (같은 세션의 전사 {}개 중 가장 늦게 끝난 것)".format(result.path.name, result.siblings), ""]
    queued = sum(1 for t in result.turns if t.source == "Q")
    lines.append("## 1. 사용자 턴 {}개 (user 줄 {}, 대기열에만 {}) — 시각은 UTC".format(
        len(result.turns), len(result.turns) - queued, queued))
    for index, turn in enumerate(result.turns, start=1):
        lines.append("{:>3} {} {} | {}".format(index, turn.source, turn.ts[:16], turn.text[:width]))
    lines += ["", "## 2. 메모리 쓰기 {}건".format(len(result.writes))]
    for write in result.writes:
        after = result.turns[write.after_turn - 1].text[:120] if write.after_turn else "(사용자 턴 전)"
        lines.append("- {} {} {} ← 턴 {}: {}".format(write.ts[:16], write.tool, write.file, write.after_turn, after))
        lines.append("    {}".format(write.body[:width]))
    requests = remember_requests(result)
    kept_only_here = sum(1 for _, _, files in requests if not files)
    lines += ["", "## 3. 기억 요청 후보 {}건 (그중 세션 안에만 {}건) — 어휘로 고른 후보다".format(
        len(requests), kept_only_here)]
    for index, turn, files in requests:
        where = "메모리: " + ", ".join(files) if files else "세션 안에만"
        lines.append("- 턴 {} [{}] {}".format(index, where, turn.text[:width]))
    promises = session_promises(result)
    lines += ["", "## 4. 세션의 약속 {}건 (그중 세션 안에만 {}건) — 메모리에 안 쓰면 세션이 끝날 때 사라진다".format(
        len(promises), sum(1 for _, files in promises if not files))]
    for promise, files in promises:
        where = "메모리: " + ", ".join(files) if files else "세션 안에만"
        said = result.turns[promise.after_turn - 1].text[:120]
        lines.append("- 턴 {} 뒤 [{}] {}".format(promise.after_turn, where, promise.text[:width]))
        lines.append("    ← {}".format(said))
    lines += ["", ACTION_TABLE]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("target", help="세션 id 앞자리 또는 jsonl 경로")
    parser.add_argument("--projects-dir", default=os.environ.get("FW_PROJECTS_DIR", str(DEFAULT_PROJECTS)))
    parser.add_argument("--width", type=int, default=300, help="글 한 건을 자르는 길이")
    args = parser.parse_args(argv)
    result = tally(resolve(args.target, Path(args.projects_dir).expanduser()))
    sys.stdout.write(render(result, args.width))
    return 0


if __name__ == "__main__":
    sys.exit(main())
