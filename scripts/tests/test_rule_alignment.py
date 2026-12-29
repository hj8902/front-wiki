"""One rule written in several places stays the same rule.

The commit / push rule lives in persona 7.1 (the source), the wiki page that feeds the one line
in `~/.claude/CLAUDE.md`, and the work skill of every project this checkout deploys to. A place that still says "only on instruction"
with no exception, or that lost the "after the PR is open" sentence, fails here.
"""
import os
import unittest

from fwlib import projects

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILLS = os.path.expanduser("~/.claude/skills")
WORK_SKILLS = sorted({p.work_skill for p in projects.known(os.path.join(ROOT, "projects")) if p.work_skill})
PLACES = [os.path.join(ROOT, "persona", "persona.md"),
          os.path.join(ROOT, "wiki", "judgment", "commit-only-on-instruction.md")]
PLACES += [os.path.join(SKILLS, name, "SKILL.md") for name in WORK_SKILLS]
SHARED = ("PR이 열린 뒤의",)   # the sentence every place carries
STALE = ("커밋은 사용자가 명시적으로 지시할 때만 한다",          # the rule before 2026-12-07
         "커밋은 명시 지시가 있을 때만 한다",
         "커밋·푸시·PR·완료는 사용자 지시가 있을 때만 실행한다")


class CommitRuleAlignmentTest(unittest.TestCase):
    def test_every_place_states_the_same_commit_rule(self):
        seen = 0
        for path in PLACES:
            if not os.path.exists(path):   # the work skills are only on the owner's machine
                continue
            seen += 1
            with open(path, encoding="utf-8") as f:
                text = f.read()
            for phrase in SHARED:
                self.assertTrue(phrase in text, "%s lost %r" % (path, phrase))
            for phrase in STALE:
                self.assertFalse(phrase in text, "%s still says %r" % (path, phrase))
        self.assertGreaterEqual(seen, 2)   # persona and the wiki page are in this repo


if __name__ == "__main__":
    unittest.main()
