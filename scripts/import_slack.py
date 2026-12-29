"""Import Slack thread messages (JSONL written by the wiki-slack skill) into `_local/raw/`.

    python3 -I scripts/import_slack.py <thread.jsonl>... [--local-dir D]
    python3 -I scripts/import_slack.py --parse-link <slack message link>
    python3 -I scripts/import_slack.py --from-text <thread.txt> --channel C --out <thread.jsonl>

Each JSONL line is one message: `{"ts", "channel", "thread_ts", "user", "email", "time",
"text"}`. Every thread goes to `_local/raw/<YYYY-MM-DD>-slack-<channel>-<thread8>.md`, one
section per message in ts order; the previous message (`<user>: <text>`) fills the
"직전 AI" slot. Sections already in the file (same uuid8) are skipped, so a rerun or a
re-read thread with new replies only appends what is new.
Prints one line: `slack_threads=N messages=N new=N dedup=N`.

`--from-text` turns the text the Slack connector's `slack_read_thread` returns (saved as is)
into that JSONL, so no one hand-writes JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fwlib import rawout  # noqa: E402
from fwlib.rawout import RawCandidate  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = "raw"
SOURCE = "slack"
REQUIRED = ("ts", "channel", "text")
_LINK_RE = re.compile(r"/archives/([A-Z0-9]+)/p(\d{10})(\d{6})$")
_TS_RE = re.compile(r"^\d{10}\.\d{6}$")
# slack_read_thread text format
_MSG_START_RE = re.compile(r"^(=== THREAD PARENT MESSAGE ===|--- Reply \d+ of \d+ ---)$")
_REPLIES_RE = re.compile(r"^=== THREAD REPLIES")
_FROM_RE = re.compile(r"^From: (.*?)(?: <([^>]*)>)?(?: \(([A-Z0-9]+)\))?$")
_TIME_RE = re.compile(r"^Time: (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2}) ?(\S*)$")
_TZ = {"KST": "+09:00", "UTC": "+00:00", "GMT": "+00:00"}


@dataclass
class Summary:
    slack_threads: int
    messages: int
    new: int

    def line(self) -> str:
        return "slack_threads=%d messages=%d new=%d dedup=%d" % (
            self.slack_threads, self.messages, self.new, self.messages - self.new)


def _sha8(s: str) -> str:
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:8]


def parse_link(url: str) -> Tuple[str, str]:
    """`(channel, thread_ts)` of a Slack message link; a reply link's `thread_ts` is the parent."""
    parsed = urlparse(url.strip())
    m = _LINK_RE.search(parsed.path)
    if not m:
        raise ValueError("not a Slack message link: %s" % url)
    thread_ts = parse_qs(parsed.query).get("thread_ts", [""])[0]
    if thread_ts and not _TS_RE.match(thread_ts):
        raise ValueError("bad thread_ts in link: %s" % url)
    return m.group(1), thread_ts or "%s.%s" % (m.group(2), m.group(3))


def _iso(m) -> str:
    date, clock, tz = m.groups()
    offset = _TZ.get(tz)
    return "%sT%s%s" % (date, clock, offset) if offset else "%s %s %s" % (date, clock, tz)


def _body(lines: List[str]) -> str:
    """Message text: connector trailers (reactions, app unfurls) dropped, `Files:` kept."""
    out: List[str] = []
    for line in lines:
        if line.startswith("App notification from "):
            break
        if not line.startswith("Reactions: "):
            out.append(line)
    return "\n".join(out).strip()


def parse_thread_text(text: str, channel: str) -> List[dict]:
    """Messages (JSONL dicts) of one `slack_read_thread` text output; parent first."""
    blocks: List[List[str]] = []
    for line in text.split("\n"):
        if _MSG_START_RE.match(line):
            blocks.append([])
        elif _REPLIES_RE.match(line):
            continue
        elif blocks:
            blocks[-1].append(line)
    msgs: List[dict] = []
    for block in blocks:
        head = {}
        i = 0
        while i < len(block) and len(head) < 3:
            line = block[i]
            if line.startswith("From: "):
                head["from"] = _FROM_RE.match(line)
            elif line.startswith("Time: "):
                head["time"] = _TIME_RE.match(line)
            elif line.startswith("Message TS: "):
                head["ts"] = line[len("Message TS: "):].strip()
            i += 1
        if not head.get("ts") or not _TS_RE.match(head["ts"]):
            raise ValueError("message without a Message TS line: %r" % block[:3])
        sender, time = head.get("from"), head.get("time")
        msgs.append({"ts": head["ts"], "channel": channel, "thread_ts": "",
                     "user": sender.group(1) if sender else "",
                     "email": (sender.group(2) or "") if sender else "",
                     "time": _iso(time) if time else "", "text": _body(block[i:])})
    if not msgs:
        raise ValueError("no messages found in the thread text")
    for m in msgs:
        m["thread_ts"] = msgs[0]["ts"]
    return msgs


def thread_id(channel: str, thread_ts: str) -> str:
    """Root session of a thread; the `thread_ts` hash leads so the raw file name gets it."""
    return "%s:slack:%s:%s" % (_sha8(thread_ts), channel, thread_ts)


def message_uuid(channel: str, ts: str) -> str:
    origin = "slack:%s:%s" % (channel, ts)
    return "%s:%s" % (_sha8(origin), origin)


def _field(value) -> str:
    """One field value: no newlines, no `|` (the field separator)."""
    return " ".join(str(value or "").split()).replace("|", "/")


def read_messages(path: Path) -> List[Tuple[int, dict]]:
    out = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                msg = json.loads(line)
            except ValueError as e:
                raise ValueError("%s:%d: %s" % (path, n, e))
            missing = [k for k in REQUIRED if not isinstance(msg, dict) or not msg.get(k)]
            if missing:
                raise ValueError("%s:%d: missing %s" % (path, n, ", ".join(missing)))
            out.append((n, msg))
    return out


def _cands(path: Path, thread: List[Tuple[int, dict]]) -> List[RawCandidate]:
    thread = sorted(thread, key=lambda x: float(x[1]["ts"]))
    out: List[RawCandidate] = []
    prev = ""
    for turn, (line, msg) in enumerate(thread, 1):
        channel = msg["channel"]
        root = thread_id(channel, msg.get("thread_ts") or msg["ts"])
        author = _field(msg.get("user"))
        out.append(RawCandidate(
            uuid=message_uuid(channel, msg["ts"]), root_session=root, session_id=root,
            timestamp=str(msg.get("time") or ""), repo="", branch="",
            key="slack-%s" % channel, cwd="", file=str(path), line=line, turn=turn,
            text=msg["text"].strip(), prev_assistant=prev, source=SOURCE,
            extra={"author": author, "author_email": _field(msg.get("email"))}))
        prev = "%s: %s" % (author, msg["text"].strip())
    return out


def run(paths: List[Path], local_dir: Path) -> Summary:
    threads: Dict[Tuple[str, str], List[Tuple[int, dict]]] = {}
    files: Dict[Tuple[str, str], Path] = {}
    for path in paths:
        for line, msg in read_messages(Path(path)):
            key = (msg["channel"], msg.get("thread_ts") or msg["ts"])
            threads.setdefault(key, []).append((line, msg))
            files.setdefault(key, Path(path))
    messages = new = 0
    raw_dir = Path(local_dir) / RAW_DIR
    for key, thread in threads.items():
        cands = _cands(files[key], thread)
        messages += len(cands)
        first_date = cands[0].timestamp[:10]
        new += sum(rawout.append(raw_dir, cands,
                                 root_dates={cands[0].root_session: first_date}).values())
    return Summary(slack_threads=len(threads), messages=messages, new=new)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("jsonl", nargs="*", type=Path)
    parser.add_argument("--local-dir", type=Path, default=REPO_DIR / "_local")
    parser.add_argument("--parse-link", metavar="URL")
    parser.add_argument("--from-text", type=Path, metavar="TXT")
    parser.add_argument("--channel")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.parse_link:
            print("%s %s" % parse_link(args.parse_link))
            return 0
        if args.from_text:
            if not (args.channel and args.out):
                parser.error("--from-text needs --channel and --out")
            msgs = parse_thread_text(args.from_text.read_text(encoding="utf-8"), args.channel)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs),
                                encoding="utf-8")
            print("messages=%d -> %s" % (len(msgs), args.out))
            return 0
        if not args.jsonl:
            parser.error("give a JSONL file or --parse-link")
        print(run(args.jsonl, args.local_dir.expanduser()).line())
    except ValueError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
