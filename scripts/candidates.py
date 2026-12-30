"""Candidate bundles: apply digest judgments, approve, reject, report.

    python3 -I scripts/candidates.py apply [--judgments FILE] [--strict]  # JSON lines, stdin by default
    python3 -I scripts/candidates.py approve <id> --body FILE [--line "..."] [--checked COMMIT] [--dry-run] [--no-global-sync]
        # a wiki approval then copies approved wiki pages to the user-global layer (--claude-dir)
    python3 -I scripts/candidates.py reject <id> [--reason "..."]
    python3 -I scripts/candidates.py adopt <id> [<id> ...] --from PATH   # repo-side edit -> evidence
    python3 -I scripts/candidates.py merge <id> --into <id>          # fold a duplicate bundle
    python3 -I scripts/candidates.py check                            # likely duplicates; exit 2 when a page differs from its bundle
    python3 -I scripts/candidates.py amend <id> [--title T] [--paths a,b] [--topic T] [--line L] [--ask Q]… [--unshipped|--shipped]  # fix title / rules globs / index section / hold until the feature is on main
    python3 -I scripts/candidates.py rename <id> --slug <new-slug> [--apply]  # project page: new file name, links follow
    python3 -I scripts/candidates.py recheck [--apply]              # judge pending bundles again (after a criteria change)
    python3 -I scripts/candidates.py report [--undigested [--limit N] | --topics | --claims <id>]

Common options: --local-dir --wiki-dir --projects-dir --claude-dir.
Exit codes: 0 ok, 2 limit exceeded, counts decreased, global copy held back, or any other error.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fwlib import adopt, approve, ask, candidates, copied, deploy, frontmatter, leaks, rename, report, sync, verify  # noqa: E402
from fwlib.deploy import LimitError  # noqa: E402
from fwlib.state import State  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent
STATE_FILE = "state.json"


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--local-dir", type=Path, default=copied.state_dir(REPO_DIR))
    common.add_argument("--wiki-dir", type=Path, default=REPO_DIR / "wiki")
    common.add_argument("--projects-dir", type=Path, default=copied.projects_dir(REPO_DIR))
    common.add_argument("--claude-dir", type=Path, default=Path.home() / ".claude")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("apply", parents=[common])
    p.add_argument("--judgments", type=Path)
    p.add_argument("--strict", action="store_true",
                   help="refuse the batch when a new candidate resembles an existing one")
    p = sub.add_parser("approve", parents=[common])
    p.add_argument("id")
    p.add_argument("--body", type=Path, required=True)
    p.add_argument("--line")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--no-global-sync", action="store_true",
                   help="do not copy approved wiki pages to the user-global layer afterwards")
    p.add_argument("--checked", metavar="COMMIT",
                   help="projects pages: the origin/main commit the body was checked against "
                        "(required unless --dry-run; recorded in <local-dir>/verify/<key>.json)")
    p = sub.add_parser("reject", parents=[common])
    p.add_argument("id")
    p.add_argument("--reason", default="-")
    p = sub.add_parser("adopt", parents=[common])
    p.add_argument("id", nargs="+")
    p.add_argument("--from", dest="from_path", type=Path, required=True)
    p = sub.add_parser("merge", parents=[common])
    p.add_argument("id")
    p.add_argument("--into", required=True)
    sub.add_parser("check", parents=[common])
    p = sub.add_parser("amend", parents=[common])
    p.add_argument("id")
    p.add_argument("--title")
    p.add_argument("--paths", help="comma-separated globs; an empty string makes it doc-only")
    p.add_argument("--topic", help="index section; also written to the page's local meta")
    p.add_argument("--ask", action="append", metavar="QUESTION",
                   help="a question this page must be found for (repeat; replaces the list; "
                        "an empty string clears it). Takes effect at the next approve")
    p.add_argument("--line", help="the one line of an always/pre_read page; takes effect at "
                                  "the next approve")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--unshipped", dest="unshipped", action="store_true", default=None,
                   help="the feature is not on main yet: hold the bundle out of review")
    g.add_argument("--shipped", dest="unshipped", action="store_false",
                   help="the feature reached main: clear the mark and judge again")
    p = sub.add_parser("rename", parents=[common])
    p.add_argument("id")
    p.add_argument("--slug", required=True)
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("recheck", parents=[common])
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("report", parents=[common])
    p.add_argument("--undigested", action="store_true")
    p.add_argument("--topics", action="store_true")
    p.add_argument("--claims", metavar="ID")
    p.add_argument("--limit", type=int, default=0)
    return parser


def _judgments(path: Optional[Path]) -> List[dict]:
    text = path.read_text(encoding="utf-8") if path else sys.stdin.read()
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _print_results(results, dry_run: bool) -> None:
    for r in results:
        print("%s %s" % (r.status, r.path))
        if r.diff and (dry_run or r.status == "blocked"):
            print(r.diff, end="" if r.diff.endswith("\n") else "\n")


def _apply(args) -> int:
    try:
        rep = candidates.apply(args.local_dir, _judgments(args.judgments),
                               wiki_dir=args.wiki_dir, projects_dir=args.projects_dir,
                               strict=args.strict, wiki=candidates.is_owner(args.local_dir))
    except Exception as e:
        partial = getattr(e, "report", None)
        if partial is not None:
            print(partial.line())
        for message in getattr(e, "errors", []):
            print("validation: %s" % message, file=sys.stderr)
        raise
    print(rep.line())
    for warning in rep.warnings:
        print("warning: %s" % warning, file=sys.stderr)
    if rep.decreased:
        print("error: candidate or evidence count decreased; restore from %s"
              % (args.local_dir / candidates.BAK_DIR), file=sys.stderr)
        return 2
    if rep.invalid:
        print("error: %d malformed judgment(s) left undigested" % rep.invalid, file=sys.stderr)
        return 2
    return 0


def _approve(args) -> int:
    state_path = args.local_dir / STATE_FILE
    state = State.load(state_path)
    cand = candidates.load(args.local_dir, args.id)
    if cand.get("layer") == "wiki" and not candidates.is_owner(args.local_dir):
        raise ValueError("%s: a wiki page is approved on the owner's machine only (%s names the owner)"
                         % (args.id, args.local_dir / candidates.OWNER_FILE))
    if cand.get("pre_read") and copied.app_of(REPO_DIR):
        raise ValueError("%s: a pre_read page writes to this person's own ~/.claude/CLAUDE.md; from a project's "
                         "copy only the repository is written. Leave it to the wiki owner, or reject it and judge it again as a doc under another `title_en`" % args.id)
    _check_rewritten(args, cand)
    if cand.get("layer") == "projects":
        _check_leaks(args, cand)
    checked = None
    if (cand.get("layer") == "projects" and cand.get("key") and cand.get("managed_by") != "repo"
            and not args.dry_run):  # refuse before anything is written
        checked = verify.checked_commit(str(cand["key"]), args.projects_dir, args.checked)
    _check_asks(args, cand)  # refuse before anything is written
    try:
        results = approve.approve(args.local_dir, args.wiki_dir, args.projects_dir, args.id,
                                  args.body, args.line, state, args.dry_run,
                                  claude_dir=args.claude_dir)
    except approve.BlockedError as e:
        _print_results(e.results, True)  # would-be results; nothing was written
        raise
    _print_results(results, args.dry_run)
    if args.dry_run:
        return 0
    state.save(state_path)
    cand = candidates.load(args.local_dir, args.id)
    if checked and cand.get("status") == "approved":
        verify.mark(str(cand["key"]), args.projects_dir, args.local_dir,
                    [candidates.slug_of(args.id)], checked)
        print("checked %s against %s" % (candidates.slug_of(args.id), checked[:9]))
    code = 0
    if cand.get("layer") == "wiki" and not args.no_global_sync:
        code = _global_sync(args, state, state_path)
    return _report_drift(args, args.id) or code


def _check_rewritten(args, cand: dict) -> None:
    """Refuse a body older than the change main made to the same page: it would undo that change."""
    changed = cand.get("main_changed")
    if changed and args.body.stat().st_mtime <= float(changed):
        raise ValueError(
            "%s: main changed this page after the body was written. Read %s, "
            "write the merged text into %s, then approve again"
            % (args.id, args.local_dir / "incoming" / str(cand.get("key")) / (candidates.slug_of(args.id) + ".md"),
               args.body))


def _check_leaks(args, cand: dict) -> None:
    """Refuse a project page that holds a secret or personal data: it goes to the company's
    repository. Company names are fine there."""
    texts = [("본문", args.body.read_text(encoding="utf-8")),
             ("제목·설정", "\n".join([str(cand.get("title") or ""), str(args.line or cand.get("line") or "")]
                                  + [str(a) for a in cand.get("asks") or []]))]
    found = [(where,) + hit for where, text in texts for hit in leaks.find_personal(text)]
    if found:
        raise ValueError("%s: 회사 레포에도 올리면 안 되는 것 %d건:\n%s\n값을 빼고 뜻만 남긴 뒤 다시 승인한다."
                         % (args.id, len(found), "\n".join("  %s:%d  %s: %s" % hit for hit in found)))


def _report_drift(args, cid: str) -> int:
    """After an approval, say where a bundle and its page disagree. 2 when it is the bundle
    just approved (the approval left its source and its page apart); other bundles are noted:
    an `amend` that waits for its approval is such a difference."""
    code = 0
    for line in report.drift(args.local_dir, args.wiki_dir, args.projects_dir):
        mine = line.startswith(cid + ":")
        print("%s: %s" % ("drift" if mine else "note", line))
        code = 2 if mine else code
    return code


def _check_asks(args, cand: dict) -> None:
    """Refuse the approval while a page's `asks` would not find it: this page's own, and any
    other page's that this one would push out of the first results."""
    repo_dir = args.wiki_dir.parent
    pages = ask.load_pages(repo_dir, args.wiki_dir, args.projects_dir, args.local_dir)
    slug, layer = candidates.slug_of(args.id), str(cand.get("layer") or "")
    key = str(cand.get("key")) if layer == "projects" and cand.get("key") else None
    folder = Path("projects") / key if key else Path("wiki") / str(cand.get("type") or "")
    body = Path(args.body).read_text(encoding="utf-8")
    before = set(ask.unanswered(pages))
    page = ask.Page((folder / ("%s.md" % slug)).as_posix(), layer, key, str(cand.get("title") or slug),
                    "-", "", body, type=str(cand.get("type") or ""), slug=slug,
                    asks=ask.asks_of(cand))
    missed = [line for line in ask.unanswered(ask.with_page(pages, page)) if line not in before]
    if missed:
        raise ValueError("this approval would leave a question without its page:\n  %s\n"
                         "reword the title / 요지, or fix the questions with `amend --ask`"
                         % "\n  ".join(missed))


GLOBAL_SYNC_SAFE = ("created", "updated", "unchanged")


def _global_sync(args, state: State, state_path: Path) -> int:
    """After a wiki approval, copy approved wiki pages to the user-global layer (~/.claude).

    The page is approved either way. The copy runs only when a dry run shows nothing but
    created/updated/unchanged; a blocked target, a deletion or a limit error is reported
    instead (exit 2) and left for `sync.py`, where a person decides.
    """
    try:
        planned = sync.run_global(args.wiki_dir, args.projects_dir, args.claude_dir, state, True)
    except (LimitError, approve.BudgetError) as e:
        print("global-sync: not applied, %s. Run sync.py to resolve." % e)
        return 2
    held = [r for r in planned if r.status not in GLOBAL_SYNC_SAFE]
    if held:
        for r in held:
            print("global-sync: %s %s" % (r.status, r.path))
        print("global-sync: not applied (%d target(s) need a decision). Run sync.py." % len(held))
        return 2
    results = sync.run_global(args.wiki_dir, args.projects_dir, args.claude_dir, state, False)
    state.save(state_path)
    changed = [r for r in results if r.status != "unchanged"]
    for r in changed:
        print("global-sync: %s %s" % (r.status, r.path))
    print("global-sync: applied (%d changed)" % len(changed))
    return 0


def _adopt(args) -> int:
    state_path = args.local_dir / STATE_FILE
    state = State.load(state_path)
    done = adopt.adopt_many(args.local_dir, args.id, args.from_path, state,
                            wiki_dir=args.wiki_dir, projects_dir=args.projects_dir)
    state.save(state_path)
    for cid, repo_body, added in done:
        print("adopted %s from %s: %s, status review" % (
            cid, args.from_path, "evidence added" if added else "evidence already there"))
        cand = candidates.load(args.local_dir, cid)
        print("current: %s" % adopt.current_body(args.local_dir, cand, args.wiki_dir))
        print("repo: %s" % repo_body)
    return 0


def _retopic_page(args, cand: dict) -> None:
    """Carry a bundle's new topic to its page file now, so an index rebuild and `sync.py --key`
    move it without a re-approval (a re-approval would also pick it up from the bundle)."""
    slug = candidates.slug_of(cand["id"])
    if cand.get("layer") == "projects":
        page = args.projects_dir / str(cand.get("key")) / ("%s.md" % slug)
    else:
        page = args.wiki_dir / str(cand.get("type")) / ("%s.md" % slug)
    text = deploy.read_text(page)
    if text is None:
        return
    meta, body = frontmatter.parse(text)
    if meta.get("topic") == cand["topic"]:
        return
    state_path = args.local_dir / STATE_FILE
    state = State.load(state_path)
    result = deploy.guarded_write(page, frontmatter.dump(dict(meta, topic=cand["topic"]), body),
                                  state, False)
    if result.status == "blocked":
        raise ValueError("%s was edited since our last write" % page)
    state.save(state_path)


def _rename(args) -> int:
    state_path = args.local_dir / STATE_FILE
    state = State.load(state_path)
    new_id, results = rename.rename(args.local_dir, args.wiki_dir, args.projects_dir, args.id,
                                    args.slug, state, not args.apply, claude_dir=args.claude_dir)
    for r in results:
        print("%s %s" % (r.status, r.path))
    if args.apply:
        state.save(state_path)
    print("rename: %s -> %s%s" % (args.id, new_id, "" if args.apply else " (dry run)"))
    return 0


def _run(args) -> int:
    if args.command == "apply":
        return _apply(args)
    if args.command == "approve":
        return _approve(args)
    if args.command == "adopt":
        return _adopt(args)
    if args.command == "reject":
        candidates.reject(args.local_dir, args.id, args.reason)
        print("rejected %s" % args.id)
    elif args.command == "merge":
        added = candidates.merge(args.local_dir, args.id, args.into)
        print("merged %s into %s (evidence +%d); %s rejected" % (args.id, args.into, added, args.id))
    elif args.command == "check":
        print(report.check(args.local_dir), end="")
        drifted = report.drift(args.local_dir, args.wiki_dir, args.projects_dir)
        print("후보와 쪽이 다른 것:" + ("" if drifted else " 없음"))
        for line in drifted:
            print("- " + line)
        if drifted:
            return 2
    elif args.command == "amend":
        if (args.title is None and args.paths is None and args.topic is None
                and args.unshipped is None and args.ask is None and args.line is None):
            raise ValueError("amend needs --title, --paths, --topic, --ask, --line, --unshipped or --shipped")
        meta = candidates.amend(args.local_dir, args.id, title=args.title, topic=args.topic,
                                paths=None if args.paths is None else args.paths.split(","),
                                unshipped=args.unshipped, asks=args.ask, line=args.line)
        if args.topic is not None:
            _retopic_page(args, meta)
        print("amended %s | %s | paths=%s | status=%s%s" % (
            args.id, meta.get("title"), (meta.get("scope") or {}).get("paths"),
            meta.get("status"), " (unshipped)" if meta.get("unshipped") else ""))
        for question in meta.get("asks") or []:
            print("ask: %s" % question)
    elif args.command == "rename":
        return _rename(args)
    elif args.command == "recheck":
        ids = candidates.recheck(args.local_dir, dry_run=not args.apply)
        for cid in ids:
            print("review %s" % cid)
        print("recheck: %d pending -> review%s" % (len(ids), "" if args.apply else " (dry run)"))
    elif args.claims:
        print(report.claims(args.local_dir, args.claims), end="")
    elif args.topics:
        print(report.topics(args.local_dir, args.wiki_dir, args.projects_dir), end="")
    else:
        print(report.report(args.local_dir, undigested=args.undigested, limit=args.limit), end="")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _run(args)
    except KeyError as e:
        print("error: %s" % (e.args[0] if e.args else e), file=sys.stderr)
        return 2
    except (LimitError, ValueError, OSError, approve.BlockedError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    copied.hand_over(__file__)
    sys.exit(main())
