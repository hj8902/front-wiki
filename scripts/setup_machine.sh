#!/usr/bin/env bash
# Connect this machine's Claude Code (~/.claude) to this front-wiki checkout.
# People who only work on a project do not need this: its repository carries a copy (scripts/release.py).
#
#   bash scripts/setup_machine.sh [--repos DIR] [--owner] [--apply]
#
# Without --apply nothing is written: the script prints what it would do.
#
# What it does (each step is safe to repeat):
#   1. links the reviewer agent and the skills of this checkout into ~/.claude
#      and the commit checks (githooks/) into this repository's git hooks
#   2. links the work skill of every project found under --repos: a repository that keeps
#      `.claude/fw-project.json` in its app folder names its skill there (`work_skill`)
#      and connects this machine to each project (scripts/connect.py): a worktree for its
#      pages, projects/<key>/index.md, and the records of the pages already on its main
#   3. registers the wiki lookup hook and the enforcing hooks (scripts/hook_language.py,
#      scripts/hook_guard.py, scripts/hook_push.py, scripts/hook_review.py,
#      scripts/hook_report.py)
#      in ~/.claude/settings.json (the file is backed up first)
#   4. copies the approved wiki pages into ~/.claude (scripts/sync.py)
# Later versions arrive with scripts/update.py, run by hand.
#
# --repos DIR   folder that holds the project repositories (default: this checkout's parent);
#               repositories are looked for at DIR/<repo> and DIR/<group>/<repo>
# --owner       this is the wiki owner's machine: also link the skills only the owner uses
#               (wiki-slack, wiki-verify, gap-tally, wiki-release). The mark itself is _local/owner.json
#               ({"emails": ["<address>"]}), written by hand and never tracked. Without it a
#               machine gathers project knowledge only: wiki items are dropped, wiki pages are
#               not approved, and commits to this repository are refused.
#
# What it does NOT do: install git / python3 / node / Claude Code / gh, clone the project
# repositories, or log in anywhere (a person does those). Plugins: scripts/plugins.py.
# macOS, Linux and WSL only (it makes symbolic links).
set -euo pipefail

FW="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLAUDE_DIR="${CLAUDE_DIR:-$HOME/.claude}"
REPOS="$(dirname "$FW")"
APPLY=0
OWNER=0
LOCAL_DIR=""
PROJECTS_DIR=""

while [ $# -gt 0 ]; do
  case "$1" in
    --repos) REPOS="$2"; shift 2 ;;
    --local-dir) LOCAL_DIR="$2"; shift 2 ;;
    --projects-dir) PROJECTS_DIR="$2"; shift 2 ;;
    --owner) OWNER=1; shift ;;
    --apply) APPLY=1; shift ;;
    -h|--help) sed -n '2,36p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

problems=0
say() { printf '%s\n' "$*"; }
need() { command -v "$1" >/dev/null 2>&1 || { say "missing  $1 — $2"; problems=1; }; }

say "front-wiki : $FW"
say "claude dir : $CLAUDE_DIR"
STATE_DIR="${LOCAL_DIR:-$FW/_local}"
MACHINE="$(python3 -I - "$FW/scripts" "$STATE_DIR" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from fwlib import candidates
try:
    print("owner" if candidates.is_owner(Path(sys.argv[2])) else "project")
except ValueError as error:
    sys.exit("stopped    %s" % error)
PY
)"
say "machine    : $MACHINE ($([ "$MACHINE" = owner ] && echo "wiki and project knowledge" || echo "project knowledge only"))"
say "repos      : $REPOS"
[ "$APPLY" -eq 1 ] || say "(dry run — add --apply to write)"
say ""

need git "install git"
need python3 "install Python 3"
command -v claude >/dev/null 2>&1 || say "note     claude is not on PATH (install Claude Code and log in before running sessions)"
command -v gh >/dev/null 2>&1 || say "note     gh is not on PATH (needed for PRs; log in to each GitHub host yourself)"
[ "$problems" -eq 0 ] || { say ""; say "fix the missing tools, then run again"; exit 2; }

# link <target> <link path>: make a symbolic link, never replacing a real file or folder.
link() {
  local target="$1" dest="$2"
  if [ ! -e "$target" ]; then
    say "skipped  $dest (not there yet: $target)"
    return 0
  fi
  if [ -L "$dest" ]; then
    if [ "$(readlink "$dest")" = "$target" ]; then
      say "ok       $dest"
      return 0
    fi
    say "relink   $dest -> $target (was $(readlink "$dest"))"
    [ "$APPLY" -eq 1 ] && { rm "$dest"; ln -s "$target" "$dest"; }
    return 0
  fi
  if [ -e "$dest" ]; then
    say "kept     $dest (a real file or folder is there; move it away to link $target)"
    problems=1
    return 0
  fi
  say "link     $dest -> $target"
  if [ "$APPLY" -eq 1 ]; then
    mkdir -p "$(dirname "$dest")"
    ln -s "$target" "$dest"
  fi
}

say "== 1. agent and skills of this checkout"
link "$FW/agents/code-reviewer.md" "$CLAUDE_DIR/agents/code-reviewer.md"
link "$FW/skills/wiki-sync" "$CLAUDE_DIR/skills/wiki-sync"
link "$FW/skills/worktree" "$CLAUDE_DIR/skills/worktree"
link "$FW/skills/context-review" "$CLAUDE_DIR/skills/context-review"
link "$FW/skills/wiki-digest" "$CLAUDE_DIR/skills/wiki-digest"
link "$FW/skills/wiki-publish" "$CLAUDE_DIR/skills/wiki-publish"
if [ "$OWNER" -eq 1 ]; then
  [ "$MACHINE" = owner ] || say "note     write $STATE_DIR/owner.json ({\"emails\": [\"<your address>\"]}); until then this counts as a project machine"
  link "$FW/skills/wiki-slack" "$CLAUDE_DIR/skills/wiki-slack"
  link "$FW/skills/wiki-verify" "$CLAUDE_DIR/skills/wiki-verify"
  link "$FW/skills/gap-tally" "$CLAUDE_DIR/skills/gap-tally"
  link "$FW/skills/wiki-release" "$CLAUDE_DIR/skills/wiki-release"
fi

say ""
say "== 1b. commit checks of this repository (secrets, personal data, private names)"
hooks_dir="$(git -C "$FW" rev-parse --path-format=absolute --git-path hooks 2>/dev/null || true)"
git_dir="$(git -C "$FW" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
if [ -z "$hooks_dir" ]; then
  say "skipped  not a git checkout"
elif [ "$hooks_dir" != "$git_dir/hooks" ]; then
  say "kept     $hooks_dir (core.hooksPath: a link there would check every repository; call $FW/githooks from it by hand)"
  problems=1
else
  link "$FW/githooks/pre-commit" "$hooks_dir/pre-commit"
  link "$FW/githooks/commit-msg" "$hooks_dir/commit-msg"
  [ -f "$FW/_local/private-words.txt" ] || say "note     write $FW/_local/private-words.txt (names that must not be published, one pattern per line; empty = none). Commits stop until it is there"
fi

say ""
say "== 2. work skills of the projects under $REPOS (each lives in its project's repository)"
skills="$(python3 -I - "$FW/scripts" "$REPOS" <<'PY'
import os, sys
sys.path.insert(0, sys.argv[1])
from fwlib import projects
for repo in projects.repositories(sys.argv[2]):
    for project in projects.inside(repo):
        if project.work_skill:
            print("%s\t%s" % (os.path.join(str(project.folder), ".claude", "skills", project.work_skill),
                              project.work_skill))
PY
)"
if [ -z "$skills" ]; then
  say "none     no project file (.claude/fw-project.json) with a work skill under $REPOS"
else
  while IFS=$'\t' read -r target name; do
    dest="$CLAUDE_DIR/skills/$name"
    if [ -e "$FW/skills/$name" ]; then
      say "kept     $dest ($target has the name of a skill of this checkout; not linked)"
      problems=1
      continue
    fi
    if [ -L "$dest" ] && [ -e "$dest" ] && [ "$(readlink "$dest")" != "$target" ]; then
      say "kept     $dest (already links $(readlink "$dest"); remove it to link $target)"
      problems=1
      continue
    fi
    link "$target" "$CLAUDE_DIR/skills/$name"
  done <<< "$skills"
fi

say ""
say "== 2b. worktree and records of each project"
CONNECT=(python3 -I "$FW/scripts/connect.py" --repos "$REPOS" --local-dir "$STATE_DIR")
[ -z "$PROJECTS_DIR" ] || CONNECT+=(--projects-dir "$PROJECTS_DIR")
[ "$APPLY" -eq 0 ] || CONNECT+=(--apply)
"${CONNECT[@]}" || problems=1
if [ "$MACHINE" = project ] && [ "$OWNER" -eq 0 ] && [ ! -f "$STATE_DIR/started" ]; then
  say "start    sessions and memory from before today are not gathered"
  if [ "$APPLY" -eq 1 ]; then
    python3 -I "$FW/scripts/extract.py" --local-dir "$STATE_DIR" --projects-dir "$CLAUDE_DIR/projects" --mark-seen >/dev/null
    python3 -I "$FW/scripts/import_memory.py" --local-dir "$STATE_DIR" --projects-dir "$CLAUDE_DIR/projects" --mark-seen >/dev/null
    date +%F > "$STATE_DIR/started"
  fi
fi

say ""
say "== 3. wiki lookup hook"
HOOK_CMD="python3 -I $FW/scripts/hook_prompt.py"
python3 -I - "$CLAUDE_DIR/settings.json" "$HOOK_CMD" "$APPLY" <<'PY'
import json, os, shutil, sys, time
path, cmd, apply = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
try:
    with open(path, encoding="utf-8") as f:
        settings = json.load(f)
except FileNotFoundError:
    settings = {}
except ValueError as e:
    print("kept     %s (not valid JSON: %s) — fix it by hand, then run again" % (path, e))
    sys.exit(3)
entries = settings.setdefault("hooks", {}).setdefault("UserPromptSubmit", [])
ours = [h for e in entries for h in e.get("hooks", []) if "hook_prompt.py" in str(h.get("command", ""))]
if any(h.get("command") == cmd for h in ours):
    print("ok       hook is registered in %s" % path)
    sys.exit(0)
if ours:
    print("rehook   %s: %s (was %s)" % (path, cmd, ours[0].get("command")))
    for h in ours:
        h["command"] = cmd
else:
    print("hook     %s: UserPromptSubmit -> %s" % (path, cmd))
    entries.append({"hooks": [{"type": "command", "command": cmd}]})
if apply:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, "%s.bak-%s" % (path, time.strftime("%Y%m%d-%H%M%S")))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)
        f.write("\n")
PY

say ""
say "== 3b. enforcing hooks (Korean-only text; rules a command or a path can tell; open PR after a push; review before a push)"
python3 -I - "$CLAUDE_DIR/settings.json" "python3 -I $FW/scripts" "$APPLY" <<'PY'
import json, os, shutil, sys, time
path, base, apply = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
SPECS = (("hook_language.py", "PreToolUse", "*"),
         ("hook_language.py", "Stop", None),
         ("hook_guard.py", "PreToolUse", "Bash|Edit|Write|NotebookEdit|mcp__ccd_session__start_session"
                                         "|mcp__.*slack_send_message|mcp__.*slack_schedule_message"),
         ("hook_push.py", "PostToolUse", "Bash"),
         ("hook_review.py", "PreToolUse", "Bash|SubagentHandback|Agent|Task"),
         ("hook_review.py", "SubagentStop", "code-reviewer"),
         ("hook_report.py", "PreToolUse", "AskUserQuestion"),
         ("hook_report.py", "Stop", None))
try:
    with open(path, encoding="utf-8") as f:
        settings = json.load(f)
except FileNotFoundError:
    settings = {}
except ValueError as e:
    print("kept     %s (not valid JSON: %s) — fix it by hand, then run again" % (path, e))
    sys.exit(3)
hooks = settings.setdefault("hooks", {})
changed = False
for script, event, matcher in SPECS:
    cmd = "%s/%s" % (base, script)
    entries = hooks.setdefault(event, [])
    mine = [e for e in entries
            if any(script in str(h.get("command", "")) for h in e.get("hooks", []))]
    want = {"hooks": [{"type": "command", "command": cmd}]}
    if matcher:
        want["matcher"] = matcher
    if mine == [want]:
        print("ok       %s %s hook is registered in %s" % (script, event, path))
        continue
    print("%s %s: %s -> %s" % ("rehook  " if mine else "hook    ", path, event, cmd))
    entries[:] = [e for e in entries if e not in mine] + [want]
    changed = True
if changed and apply:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, "%s.bak-%s" % (path, time.strftime("%Y%m%d-%H%M%S")))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(settings, f, ensure_ascii=False, indent=2)
        f.write("\n")
PY

say ""
say "== 4. approved wiki pages -> $CLAUDE_DIR"
SYNC=(python3 -I "$FW/scripts/sync.py" --claude-dir "$CLAUDE_DIR")
[ -z "$LOCAL_DIR" ] || SYNC+=(--local-dir "$LOCAL_DIR")
set +e
plan="$("${SYNC[@]}" 2>&1)"
code=$?
set -e
printf '%s\n' "$plan" | grep -E '^(created|updated|deleted|moved|blocked|missing|unchanged|nothing|error|limit)' \
  | awk '{print $1}' | sort | uniq -c | sed 's/^/         /'
# A page removed or moved in the wiki is looked at where the wiki is edited; elsewhere it follows.
stop='^(blocked|missing|deleted|moved) '
[ "$MACHINE" = owner ] || stop='^(blocked|missing) '
if [ "$code" -ne 0 ] || printf '%s\n' "$plan" | grep -qE "$stop"; then
  say "not copied: the plan has something a person should look at. Run: ${SYNC[*]}"
  problems=1
elif [ "$APPLY" -eq 1 ]; then
  "${SYNC[@]}" --apply >/dev/null
  say "copied"
fi
if [ "$APPLY" -eq 1 ]; then
  # What scripts/update.py needs to run this again after it took a new version.
  python3 -I -c 'import json, os, sys; os.makedirs(os.path.dirname(sys.argv[1]), exist_ok=True); json.dump({"repos": os.path.abspath(sys.argv[2]), "commit": sys.argv[3]}, open(sys.argv[1], "w"))' \
    "$STATE_DIR/setup.json" "$REPOS" "$(git -C "$FW" rev-parse HEAD 2>/dev/null || true)"
fi

say ""
if [ "$problems" -ne 0 ]; then
  say "done, with items to look at (lines starting with kept / not copied)"
  exit 2
fi
[ "$APPLY" -eq 1 ] && say "done" || say "dry run finished — run again with --apply"
