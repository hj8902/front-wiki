import datetime
import hashlib
import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import candidates as cli
from fwlib import approve, candidates, deploy, frontmatter, rawout, report, sync
from fwlib.deploy import END_MARKER, START_MARKER, LimitError
from fwlib.rawout import RawCandidate
from fwlib.state import State

TODAY = datetime.date.today().strftime("%Y%m%d")
ROOT_A = "aaaa0000-0000-0000-0000-000000000001"
ROOT_B = "bbbb0000-0000-0000-0000-000000000002"
BODY = (
    "# 관측을 원인으로 쓰지 않는다\n\n"
    "## 요지\n관측된 현상을 원인으로 적지 않는다. 원인은 검증 후에 쓴다.\n\n"
    "## 왜\n추측이 사실처럼 굳는다.\n\n"
    "## 적용\n- 나쁜 예: 로그에 X가 보였으니 X가 원인\n\n"
    "## 관련\n[[other]]\n"
)


def _ev(root="r1", turn=1, source="raw", meta=False, uuid="u"):
    return {"source": source, "root_session": root, "uuid": uuid, "date": "2026-10-01",
            "turn": turn, "raw": "x.md#u", "meta": meta}


class StatusForTest(unittest.TestCase):
    def test_status_wiki_needs_three_pieces_of_work(self):
        self.assertEqual(candidates.status_for([_ev("r1"), _ev("r2")], "wiki"), "pending")
        self.assertEqual(candidates.status_for([_ev("r1"), _ev("r2"), _ev("r3")], "wiki"), "review")

    def test_status_without_layer_is_judged_as_wiki(self):
        self.assertEqual(candidates.status_for([_ev("r1"), _ev("r2")]), "pending")

    def test_status_repeats_within_one_piece_of_work_stay_pending(self):
        self.assertEqual(candidates.status_for([_ev(turn=3), _ev(turn=20), _ev(turn=90)]), "pending")

    def test_status_project_fact_is_review_at_once(self):
        self.assertEqual(candidates.status_for([_ev()], "projects"), "review")
        self.assertEqual(candidates.status_for([], "projects"), "pending")

    def test_status_unshipped_project_fact_waits_however_much_evidence(self):
        many = [_ev("r1", uuid="a"), _ev("r2", uuid="b"), _ev("r3", source="memory", uuid="c")]
        self.assertEqual(candidates.status_for(many, "projects", unshipped=True), "pending")
        self.assertEqual(candidates.status_for(many, "projects"), "review")

    def test_amend_unshipped_holds_an_open_project_bundle_and_shipped_releases_it(self):
        with tempfile.TemporaryDirectory() as d:
            local = Path(d)
            base = {"type": "fact", "title": "t", "proposed": "p", "edited": None,
                    "scope": {"paths": [], "tasks": []}, "always": False, "pre_read": False,
                    "line": None, "managed_by": None, "created": "2026-10-01", "updated": "2026-10-01"}
            candidates.save(local, dict(base, id="c-20261001-open", status="review",
                                        layer="projects", key="k", evidence=[_ev()]))
            candidates.save(local, dict(base, id="c-20261001-again", status="review", reapprove=True,
                                        layer="projects", key="k", evidence=[_ev()]))
            candidates.save(local, dict(base, id="c-20261001-wiki", status="review", layer="wiki",
                                        key=None, type="judgment", evidence=[_ev(meta=True)]))
            got = candidates.amend(local, "c-20261001-open", unshipped=True)
            self.assertEqual((got["status"], got["unshipped"]), ("pending", True))
            self.assertEqual(candidates.recheck(local, dry_run=False), [])  # recheck does not lift it
            meta = candidates.load(local, "c-20261001-open")
            candidates.add_evidence(meta, _ev("r2", uuid="b"))  # nor does more evidence
            self.assertEqual(meta["status"], "pending")
            got = candidates.amend(local, "c-20261001-open", unshipped=False)
            self.assertEqual((got["status"], "unshipped" in got), ("review", False))
            for cid in ("c-20261001-again", "c-20261001-wiki"):  # a deployed page, a wiki judgment
                with self.assertRaises(ValueError):
                    candidates.amend(local, cid, unshipped=True)

    def test_status_owner_saying_remember_is_review(self):
        self.assertEqual(candidates.status_for([_ev(meta=True)]), "review")
        own_slack = dict(_ev(source="slack", meta=True), own=True)
        self.assertEqual(candidates.status_for([own_slack]), "review")

    def test_status_someone_else_saying_remember_stays_pending(self):
        other = dict(_ev(source="slack", meta=True), own=False)
        self.assertEqual(candidates.status_for([other]), "pending")
        legacy = _ev(source="slack", meta=True)  # written before `own` existed: not the owner's
        self.assertEqual(candidates.status_for([legacy]), "pending")

    def test_status_memory_single_is_review(self):
        self.assertEqual(candidates.status_for([_ev(source="memory")]), "review")

    def test_status_slack_thread_counts_as_one_piece_of_work(self):
        self.assertEqual(candidates.status_for([_ev(source="slack")]), "pending")
        three = [_ev("t1", source="slack"), _ev("t2", source="slack"), _ev("r3")]
        self.assertEqual(candidates.status_for(three), "review")

    def test_review_bundle_is_not_sent_back_to_pending_by_new_evidence(self):
        meta = {"status": "review", "layer": "wiki", "evidence": [_ev("r1", uuid="a")]}
        self.assertTrue(candidates.add_evidence(meta, _ev("r2", uuid="b")))
        self.assertEqual(meta["status"], "review")

    def test_recheck_raises_pending_bundles_that_now_qualify_and_only_those(self):
        with tempfile.TemporaryDirectory() as d:
            local = Path(d)
            base = {"type": "fact", "title": "t", "proposed": "p", "edited": None,
                    "scope": {"paths": [], "tasks": []}, "always": False, "pre_read": False,
                    "line": None, "managed_by": None, "created": "2026-10-01", "updated": "2026-10-01"}
            fact = dict(base, id="c-20261001-fact", status="pending", layer="projects", key="k",
                        evidence=[_ev()])
            wiki = dict(base, id="c-20261001-wiki", status="pending", layer="wiki", key=None,
                        type="judgment", evidence=[_ev("r1", uuid="a"), _ev("r2", uuid="b")])
            for meta in (fact, wiki):
                candidates.save(local, meta)
            self.assertEqual(candidates.recheck(local), ["c-20261001-fact"])
            self.assertEqual(candidates.load(local, "c-20261001-fact")["status"], "pending")  # dry run
            self.assertEqual(candidates.recheck(local, dry_run=False), ["c-20261001-fact"])
            self.assertEqual(candidates.load(local, "c-20261001-fact")["status"], "review")
            self.assertEqual(candidates.load(local, "c-20261001-wiki")["status"], "pending")
            self.assertEqual(candidates.recheck(local, dry_run=False), [])

    def test_amend_corrects_title_and_paths_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as d:
            local = Path(d)
            meta = {"id": "c-20261001-x", "status": "review", "layer": "projects", "type": "fact",
                    "key": "k", "title": "옛 제목", "proposed": "p", "edited": None,
                    "scope": {"paths": ["src/gone/**"], "tasks": ["implement"]}, "always": False,
                    "pre_read": False, "line": None, "managed_by": None, "evidence": [_ev()],
                    "created": "2026-10-01", "updated": "2026-10-01"}
            candidates.save(local, meta)
            candidates.amend(local, "c-20261001-x", title=" 새 제목 ", paths=["src/now/**", " "])
            got = candidates.load(local, "c-20261001-x")
            self.assertEqual((got["title"], got["scope"]), ("새 제목", {"paths": ["src/now/**"],
                                                                     "tasks": ["implement"]}))
            self.assertEqual((got["status"], len(got["evidence"])), ("review", 1))
            candidates.amend(local, "c-20261001-x", paths=[])
            self.assertEqual(candidates.load(local, "c-20261001-x")["scope"]["paths"], [])
            with self.assertRaises(ValueError):
                candidates.amend(local, "c-20261001-x", title="  ")

    def test_owner_emails_reads_local_file_and_defaults_to_nobody(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(candidates.owner_emails(Path(d)), frozenset())
            (Path(d) / "owner.json").write_text('{"emails": ["Me@Example.com "]}', encoding="utf-8")
            self.assertEqual(candidates.owner_emails(Path(d)), frozenset({"me@example.com"}))


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(os.path.realpath(self._tmp.name))
        self.local = self.tmp / "_local"
        self.raw = self.local / "raw"
        self.wiki = self.tmp / "wiki"
        self.projects = self.tmp / "projects"
        self.claude = self.tmp / "claude"
        self.root = self.tmp / "repo" / "apps" / "shop"
        self.local.mkdir()
        (self.local / "owner.json").write_text('{"emails": ["owner@example.com"]}', encoding="utf-8")
        self.wiki.mkdir()
        (self.wiki / "index.md").write_text(
            "# 목차\n\n| 페이지 | type | scope | 요약 |\n|---|---|---|---|\n", encoding="utf-8")
        (self.projects / "shop").mkdir(parents=True)
        (self.projects / "shop" / "index.md").write_text(
            frontmatter.dump({"key": "shop", "deploy_root": str(self.root)}, "# shop\n"),
            encoding="utf-8")
        self.root.mkdir(parents=True)
        (self.root / "AGENTS.md").write_text("# agents\n", encoding="utf-8")
        os.symlink("AGENTS.md", str(self.root / "CLAUDE.md"))
        self.claude.mkdir()
        (self.claude / "CLAUDE.md").write_text("# mine\nkeep me\n", encoding="utf-8")
        self.state = State()

    def tearDown(self):
        self._tmp.cleanup()

    def _section(self, uuid, root=ROOT_A, turn=3, source="raw", time="2026-10-01T09:00:00Z"):
        c = RawCandidate(uuid=uuid, root_session=root, session_id=root, timestamp=time,
                         repo="acme_front", branch="main", key="shop", cwd="/x",
                         file="s.jsonl", line=turn, turn=turn, text="발화 " + uuid,
                         prev_assistant="직전 " + uuid, source=source)
        rawout.append(self.raw, [c])
        return next(s for s in rawout.iter_sections(self.raw) if s.uuid8 == uuid[:8])

    def _judgment(self, section, match=None, verdict="knowledge", **item):
        base = {"match": match, "layer": "wiki", "type": "judgment", "key": None,
                "title": "관측을 원인으로 쓰지 않는다", "title_en": "Observation is not cause",
                "proposed": "관측을 원인으로 쓰지 않는다.", "scope": {"paths": [], "tasks": []},
                "always": False, "pre_read": False, "meta": False, "managed_by": None,
                "line": None}
        base.update(item)
        return {"raw": "%s#%s" % (section.path, section.uuid8), "verdict": verdict,
                "items": [base]}

    def _cand(self, cid):
        return frontmatter.parse((self.local / "candidates" / ("%s.md" % cid)).read_text(
            encoding="utf-8"))[0]

    def _make(self, **item):
        s = self._section("11111111-0000")
        candidates.apply(self.local, [self._judgment(s, **item)])
        return "c-%s-observation-is-not-cause" % TODAY

    def _main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        common = ["--local-dir", str(self.local), "--wiki-dir", str(self.wiki),
                  "--projects-dir", str(self.projects), "--claude-dir", str(self.claude)]
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(args[:1]) + common + list(args[1:]))
        return code, out.getvalue(), err.getvalue()

    def _jsonl(self, judgments):
        path = self.tmp / "j.jsonl"
        path.write_text("".join(json.dumps(j, ensure_ascii=False) + "\n" for j in judgments),
                        encoding="utf-8")
        return path

    def _project_rule(self):
        return self._make(layer="projects", type="rule", key="shop",
                          scope={"paths": ["src/**/*.tsx"], "tasks": []})

    def _fill_rules(self, lines):
        rules = self.root / ".claude" / "rules"
        rules.mkdir(parents=True, exist_ok=True)
        n = 0
        while lines > 0:
            chunk = min(lines, 10)
            (rules / ("fw-filler-%d.md" % n)).write_text(
                "---\npaths: x\n---\n" + "".join("l%d\n" % i for i in range(chunk)), encoding="utf-8")
            lines -= chunk
            n += 1

    def _body_file(self, body=BODY):
        path = self.tmp / "body.md"
        path.write_text(body, encoding="utf-8")
        return path

    def _approve(self, cid, body=BODY, line=None, dry_run=False):
        return approve.approve(self.local, self.wiki, self.projects, cid, self._body_file(body),
                                  line, self.state, dry_run, claude_dir=self.claude)


class ApplyTest(Base):
    def test_apply_creates_candidate_and_marks_raw_digested(self):
        s = self._section("11111111-0000")
        rep = candidates.apply(self.local, [self._judgment(s)])
        cid = "c-%s-observation-is-not-cause" % TODAY
        meta = self._cand(cid)
        self.assertEqual((meta["id"], meta["status"], meta["layer"]), (cid, "pending", "wiki"))
        self.assertIsNone(meta["edited"])
        self.assertEqual(meta["evidence"], [{
            "source": "raw", "root_session": ROOT_A, "uuid": "11111111-0000",
            "date": "2026-10-01", "turn": 3, "raw": "%s#11111111" % s.path, "meta": False, "own": True,
            "claim": "관측을 원인으로 쓰지 않는다."}])
        self.assertTrue(next(rawout.iter_sections(self.raw)).digested)
        self.assertEqual((rep.before, rep.after, rep.added, rep.evidence_added), ((0, 0), (1, 1), 1, 1))

    def test_apply_appends_evidence_and_dedups_uuid(self):
        cid = self._make()
        s2 = self._section("22222222-0000", root=ROOT_B)
        candidates.apply(self.local, [self._judgment(s2, match=cid)])
        candidates.apply(self.local, [self._judgment(s2, match=cid)])
        meta = self._cand(cid)
        self.assertEqual([e["uuid"] for e in meta["evidence"]], ["11111111-0000", "22222222-0000"])
        self.assertEqual(meta["status"], "pending")  # two pieces of work: a wiki bundle waits for a third

    def test_apply_unshipped_project_item_stays_pending_and_is_listed_apart(self):
        s1 = self._section("11111111-0000")
        fact = dict(layer="projects", type="fact", key="shop", unshipped=True)
        candidates.apply(self.local, [self._judgment(s1, **fact)])
        cid = "c-%s-observation-is-not-cause" % TODAY
        self.assertEqual((self._cand(cid)["status"], self._cand(cid)["unshipped"]), ("pending", True))
        s2 = self._section("22222222-0000", root=ROOT_B, source="memory")
        candidates.apply(self.local, [self._judgment(s2, match=cid)])  # more evidence, no flag
        self.assertEqual(self._cand(cid)["status"], "pending")
        out = report.report(self.local)
        self.assertIn("review=0", out)
        self.assertEqual(out.splitlines()[-2:], ["unshipped:", "- %s | 관측을 원인으로 쓰지 않는다 | 2" % cid])
        code, out, _ = self._main("amend", cid, "--shipped")
        self.assertEqual(code, 0)
        self.assertIn("status=review", out)
        self.assertEqual(self._cand(cid)["status"], "review")

    def test_apply_unshipped_does_not_touch_a_bundle_already_in_review_or_a_wiki_item(self):
        s1 = self._section("11111111-0000")
        fact = dict(layer="projects", type="fact", key="shop")
        candidates.apply(self.local, [self._judgment(s1, **fact)])
        cid = "c-%s-observation-is-not-cause" % TODAY
        s2 = self._section("22222222-0000", root=ROOT_B)
        candidates.apply(self.local, [self._judgment(s2, match=cid, unshipped=True)])
        self.assertEqual((self._cand(cid)["status"], self._cand(cid).get("unshipped")), ("review", None))
        s3 = self._section("33333333-0000")
        with self.assertRaises(candidates.ApplyError):
            candidates.apply(self.local, [self._judgment(s3, title_en="Other topic", unshipped=True)])

    def test_apply_slug_collision_appends_suffix(self):
        self._make()
        s2 = self._section("22222222-0000")
        candidates.apply(self.local, [self._judgment(s2)])
        self.assertTrue((self.local / "candidates" / ("c-%s-observation-is-not-cause-2.md" % TODAY)).exists())

    def test_apply_never_overwrites_edited(self):
        cid = self._make()
        path = self.local / "candidates" / ("%s.md" % cid)
        meta, body = frontmatter.parse(path.read_text(encoding="utf-8"))
        meta["edited"] = "사용자가 고친 문구"
        path.write_text(frontmatter.dump(meta, body), encoding="utf-8")
        s2 = self._section("22222222-0000", root=ROOT_B)
        candidates.apply(self.local, [self._judgment(s2, match=cid, proposed="새 제안")])
        self.assertEqual(self._cand(cid)["edited"], "사용자가 고친 문구")

    def test_apply_snapshots_before_write(self):
        cid = self._make()
        s2 = self._section("22222222-0000", root=ROOT_B)
        candidates.apply(self.local, [self._judgment(s2, match=cid)])
        snaps = sorted((self.local / ".bak").iterdir())
        self.assertTrue(all(re.match(r"^\d{8}-\d{6}(-\d+)?$", p.name) for p in snaps))
        self.assertEqual(len(snaps), 2)
        old = frontmatter.parse((snaps[-1] / ("%s.md" % cid)).read_text(encoding="utf-8"))[0]
        self.assertEqual(len(old["evidence"]), 1)

    def test_apply_sets_managed_by_repo_for_rules_source(self):
        s = self._section("33333333-0000", source="rules")
        candidates.apply(self.local, [self._judgment(s, layer="projects", type="rule", key="shop")])
        meta = self._cand("c-%s-observation-is-not-cause" % TODAY)
        self.assertEqual((meta["managed_by"], meta["status"]), ("repo", "review"))

    def test_apply_wiki_item_from_rules_source_is_not_managed_by_repo(self):
        s = self._section("33333333-0000", source="rules")
        candidates.apply(self.local, [self._judgment(s, managed_by="repo")])
        meta = self._cand("c-%s-observation-is-not-cause" % TODAY)
        self.assertEqual((meta["managed_by"], meta["status"]), (None, "review"))

    def test_apply_invalid_judgment_is_not_digested_and_counted(self):
        s1 = self._section("11111111-0000")
        s2 = self._section("22222222-0000")
        s3 = self._section("33333333-0000")
        bad_verdict = dict(self._judgment(s1), verdict="maybe")
        no_items = dict(self._judgment(s2), items=[])
        rep = candidates.apply(self.local, [bad_verdict, no_items, self._judgment(s3)])
        self.assertEqual((rep.invalid, rep.added), (2, 1))
        self.assertIn("invalid=2", rep.line())
        digested = {x.uuid8: x.digested for x in rawout.iter_sections(self.raw)}
        self.assertEqual(digested, {"11111111": False, "22222222": False, "33333333": True})
        jfile = self.tmp / "bad.jsonl"
        jfile.write_text(json.dumps(bad_verdict) + "\n", encoding="utf-8")
        code, out, _ = self._main("apply", "--judgments", str(jfile))
        self.assertEqual(code, 2)
        self.assertIn("invalid=1", out)

    def test_apply_validates_whole_batch_before_writing(self):
        s1 = self._section("11111111-0000")
        s2 = self._section("22222222-0000")
        batch = [self._judgment(s1), self._judgment(s2, match="c-20260101-nope")]
        with self.assertRaises(candidates.ApplyError) as ctx:
            candidates.apply(self.local, batch)
        self.assertIn("c-20260101-nope", str(ctx.exception))
        self.assertFalse((self.local / "candidates").exists())
        self.assertFalse(any(x.digested for x in rawout.iter_sections(self.raw)))
        with self.assertRaises(candidates.ApplyError) as ctx:
            candidates.apply(self.local, [self._judgment(s1, title_en="관측")])
        self.assertIn("%s#11111111" % s1.path, str(ctx.exception))
        with self.assertRaises(candidates.ApplyError):
            candidates.apply(self.local, [self._judgment(s1, type="rule")])
        code, out, err = self._main("apply", "--judgments", str(self._jsonl(batch)))
        self.assertEqual(code, 2)
        self.assertIn("candidates 0 -> 0", out)
        self.assertIn("error:", err)
        self.assertFalse((self.local / "candidates").exists())

    def test_apply_two_items_from_one_section_make_two_candidates(self):
        s = self._section("11111111-0000")
        j = self._judgment(s)
        second = dict(j["items"][0], title="다른 판단", title_en="Another judgment")
        j["items"].append(second)
        rep = candidates.apply(self.local, [j])
        self.assertEqual((rep.after, rep.added, rep.duplicates), ((2, 2), 2, 0))
        self.assertTrue((self.local / "candidates" / ("c-%s-another-judgment.md" % TODAY)).exists())

    def test_apply_same_topic_twice_in_one_batch_joins(self):
        a = self._section("11111111-0000", root=ROOT_A)
        b = self._section("22222222-0000", root=ROOT_B)
        rep = candidates.apply(self.local, [self._judgment(a), self._judgment(b)])
        self.assertEqual((rep.after, rep.added, rep.evidence_added), ((1, 2), 1, 2))
        cand = self._cand("c-%s-observation-is-not-cause" % TODAY)
        self.assertEqual(len(cand["evidence"]), 2)
        self.assertEqual(cand["status"], "pending")

    def test_apply_same_topic_in_batch_joins_suffixed_slug(self):
        self._make(layer="wiki", type="design")  # takes the bare slug, other type
        a = self._section("22222222-0000", root=ROOT_A)
        b = self._section("33333333-0000", root=ROOT_B)
        rep = candidates.apply(self.local, [self._judgment(a), self._judgment(b)])
        self.assertEqual((rep.after[0], rep.added), (2, 1))
        cand = self._cand("c-%s-observation-is-not-cause-2" % TODAY)
        self.assertEqual(len(cand["evidence"]), 2)

    def test_apply_same_topic_in_batch_other_layer_does_not_join(self):
        a = self._section("11111111-0000", root=ROOT_A)
        b = self._section("22222222-0000", root=ROOT_B)
        rep = candidates.apply(self.local, [
            self._judgment(a), self._judgment(b, layer="projects", type="rule", key="shop")])
        self.assertEqual((rep.after, rep.added), ((2, 2), 2))

    def test_apply_two_same_title_items_of_one_section_do_not_merge(self):
        s = self._section("11111111-0000")
        j = self._judgment(s)
        j["items"].append(dict(j["items"][0], title="같은 제목 다른 항목"))
        rep = candidates.apply(self.local, [j])
        self.assertEqual((rep.after, rep.added), ((2, 2), 2))

    def test_apply_rerun_of_same_judgment_joins_not_duplicates(self):
        s = self._section("11111111-0000")
        j = self._judgment(s)
        j["items"].append(dict(j["items"][0], title="다른 판단", title_en="Another judgment"))
        jfile = self._jsonl([j])
        self.assertEqual(self._main("apply", "--judgments", str(jfile))[0], 0)
        code, out, _ = self._main("apply", "--judgments", str(jfile))
        self.assertEqual(code, 0)
        self.assertIn("candidates 2 -> 2, evidence 2 -> 2 (added=0 evidence_added=0", out)

    def test_apply_new_item_with_known_uuid_joins_existing_candidate(self):
        cid = self._make()
        s = next(rawout.iter_sections(self.raw))
        rep = candidates.apply(self.local, [self._judgment(s)])
        self.assertEqual((rep.added, rep.duplicates), (0, 1))
        self.assertEqual([p.stem for p in (self.local / "candidates").glob("*.md")], [cid])
        self.assertEqual(len(self._cand(cid)["evidence"]), 1)

    def test_apply_stores_claim_per_evidence(self):
        cid = self._make()
        s2 = self._section("22222222-0000", root=ROOT_B)
        candidates.apply(self.local, [self._judgment(s2, match=cid, proposed="두 번째 주장.")])
        self.assertEqual([e.get("claim") for e in self._cand(cid)["evidence"]],
                         ["관측을 원인으로 쓰지 않는다.", "두 번째 주장."])

    def test_apply_warns_when_new_candidate_shares_evidence_with_existing_one(self):
        cid = self._make()
        s = next(rawout.iter_sections(self.raw))
        rep = candidates.apply(self.local, [self._judgment(s, title="다른 판단", title_en="Another judgment",
                                                     proposed="전혀 다른 문장이다.")])
        self.assertEqual(rep.added, 1)
        self.assertEqual(rep.warnings, ["c-%s-another-judgment ~ %s (근거 공유 1건)" % (TODAY, cid)])

    def test_apply_strict_turns_similarity_warning_into_error_and_writes_nothing(self):
        cid = self._make()
        s = next(rawout.iter_sections(self.raw))
        with self.assertRaises(candidates.ApplyError) as ctx:
            candidates.apply(self.local, [self._judgment(s, title="다른 판단", title_en="Another judgment",
                                                     proposed="전혀 다른 문장이다.")],
                             strict=True)
        self.assertIn("another-judgment ~ %s (근거 공유 1건)" % cid, ctx.exception.errors[0])
        self.assertEqual([p.stem for p in (self.local / "candidates").glob("*.md")], [cid])

    def test_apply_no_warning_for_matched_or_other_layer_items(self):
        cid = self._make()
        s = next(rawout.iter_sections(self.raw))
        j = self._judgment(s, match=cid)
        j["items"].append(dict(j["items"][0], match=None, layer="projects", type="fact",
                               key="shop", title="사실", title_en="Project fact"))
        rep = candidates.apply(self.local, [j])
        self.assertEqual(rep.warnings, [])

    def test_apply_new_evidence_on_approved_candidate_returns_it_to_review(self):
        cid = self._make(meta=True)
        self._approve(cid)
        self.assertEqual(self._cand(cid)["status"], "approved")
        s2 = self._section("22222222-0000", root=ROOT_B)
        candidates.apply(self.local, [self._judgment(s2, match=cid, proposed="바뀐 주장.")])
        meta = self._cand(cid)
        self.assertEqual((meta["status"], meta.get("reapprove")), ("review", True))
        page = frontmatter.parse((self.wiki / "judgment" / "observation-is-not-cause.md")
                                 .read_text(encoding="utf-8"))[0]
        self.assertEqual(page["status"], "approved")
        self._approve(cid)
        meta = self._cand(cid)
        self.assertEqual((meta["status"], meta.get("reapprove")), ("approved", None))

    def test_apply_skip_only_marks_digested(self):
        s = self._section("11111111-0000")
        rep = candidates.apply(self.local, [self._judgment(s, verdict="skip")])
        self.assertTrue(next(rawout.iter_sections(self.raw)).digested)
        self.assertEqual((rep.added, rep.skipped), (0, 1))
        self.assertEqual(list((self.local / "candidates").glob("*.md")), [])


class ReportTest(Base):
    def test_report_undigested_lists_only_undigested_sections(self):
        s1 = self._section("11111111-0000")
        self._section("22222222-0000")
        self._section("33333333-0000")
        rawout.mark_digested(s1.path, s1.uuid8)
        out = report.report(self.local, undigested=True)
        self.assertNotIn("## 11111111", out)
        self.assertIn("## 22222222", out)
        self.assertIn("발화 22222222-0000", out)
        self.assertIn("직전 22222222-0000", out)
        self.assertIn("raw: %s#22222222" % s1.path, out)
        limited = report.report(self.local, undigested=True, limit=1)
        self.assertIn("## 22222222", limited)
        self.assertNotIn("## 33333333", limited)

    def test_report_counts_and_review_list(self):
        self._make(meta=True)
        out = report.report(self.local)
        self.assertIn("review=1", out)
        self.assertIn("c-%s-observation-is-not-cause | 관측을 원인으로 쓰지 않는다 | 1 | 1 | 2026-10-01" % TODAY, out)

    def test_report_marks_reapproval_and_lists_claims(self):
        cid = self._make(meta=True)
        self._approve(cid)
        s2 = self._section("22222222-0000", root=ROOT_B)
        candidates.apply(self.local, [self._judgment(
            s2, match=cid, proposed="쿠폰 없이 ALREADY_APPLIED면 바로 결제로 보낸다.")])
        out = report.report(self.local)
        line = next(l for l in out.splitlines() if l.startswith("- %s |" % cid))
        self.assertTrue(line.endswith("(재승인)"), line)
        claims = report.claims(self.local, cid)
        self.assertEqual(claims.splitlines(), [
            "2026-10-01 11111111 관측을 원인으로 쓰지 않는다.",
            "2026-10-01 22222222 쿠폰 없이 ALREADY_APPLIED면 바로 결제로 보낸다."])

    def test_report_plain_review_line_has_no_markers(self):
        self._make(meta=True)
        line = report.report(self.local).splitlines()[-1]
        self.assertNotIn("재승인", line)


# 15 body lines: heading, 11 lines, blank, heading, 1 line
RULES_15 = "## 요지\n" + "".join("요지 %d\n" % i for i in range(11)) + "\n## 적용\n- 예\n"


class ApproveTest(Base):
    def test_approve_wiki_candidate_with_rules_evidence_writes_page(self):
        s = self._section("33333333-0000", source="rules")
        candidates.apply(self.local, [self._judgment(s, managed_by="repo")])
        cid = "c-%s-observation-is-not-cause" % TODAY
        self._approve(cid)
        meta = frontmatter.parse((self.wiki / "judgment" / "observation-is-not-cause.md").read_text(
            encoding="utf-8"))[0]
        self.assertEqual(meta["status"], "approved")
        self.assertEqual(self._cand(cid)["status"], "approved")

    def test_approve_rules_budget_precheck_refuses_before_writing(self):
        cid = self._project_rule()
        self._fill_rules(140)
        for dry_run in (True, False):
            with self.assertRaises(approve.BudgetError):
                self._approve(cid, body=RULES_15, dry_run=dry_run)
        self.assertFalse((self.root / ".claude" / "rules" / "fw-observation-is-not-cause.md").exists())
        self.assertFalse((self.root / "docs").exists())
        self.assertFalse((self.projects / "shop" / "observation-is-not-cause.md").exists())
        self.assertEqual(self._cand(cid)["status"], "review")
        self.assertEqual(self.state.deploy_hashes, {})

    def test_approve_rules_budget_counts_replaced_file_once(self):
        cid = self._project_rule()
        self._fill_rules(130)
        self._approve(cid, body=RULES_15)
        self._approve(cid, body=RULES_15)  # replaces fw-<slug>.md: 130 - 15 + 15, not 160
        self.assertEqual(self._cand(cid)["status"], "approved")
        self.assertEqual(deploy.rules_total_lines(self.root / ".claude" / "rules"), 145)

    def test_approve_wiki_writes_page_and_index(self):
        cid = self._make()
        results = self._approve(cid)
        page = self.wiki / "judgment" / "observation-is-not-cause.md"
        meta, body = frontmatter.parse(page.read_text(encoding="utf-8"))
        self.assertEqual(body, BODY)
        self.assertEqual((meta["layer"], meta["status"], meta["title"]),
                         ("wiki", "approved", "관측을 원인으로 쓰지 않는다"))
        self.assertEqual(meta["evidence"], {"count": 1, "root_sessions": 1, "last": "2026-10-01"})
        self.assertNotIn("line", meta)
        index = (self.wiki / "index.md").read_text(encoding="utf-8")
        self.assertIn("## 기타\n\n- [[judgment/observation-is-not-cause]] — 관측된 현상을 원인으로 적지 않는다. "
                      "(judgment · -)\n", index)
        self.assertEqual(meta["topic"], "기타")  # no topic in the judgment
        self.assertTrue(index.startswith("# 목차\n"))
        self.assertEqual([r.status for r in results], ["created", "updated"])
        self.assertEqual(self._cand(cid)["status"], "approved")

    def test_approve_project_with_paths_writes_rule_and_meta_only_locally(self):
        cid = self._make(layer="projects", type="rule", key="shop",
                         scope={"paths": ["src/**/*.tsx"], "tasks": []})
        results = self._approve(cid)
        rules = self.root / ".claude" / "rules" / "fw-observation-is-not-cause.md"
        text = rules.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\npaths:\n"))  # frontmatter first, marker below it
        self.assertIn("---\n<!-- generated from front-wiki/projects/shop/observation-is-not-cause.md -->\n\n"
                      "전문: docs/ai-context/rule/observation-is-not-cause.md\n\n## 요지\n", text)
        self.assertIn("## 적용", text)
        self.assertNotIn("## 왜", text)
        self.assertNotIn("## 관련", text)
        self.assertTrue(text.startswith("---\npaths:\n  - \"src/**/*.tsx\"\n"))
        doc = self.root / "docs" / "ai-context" / "rule" / "observation-is-not-cause.md"
        self.assertIn("## 왜", doc.read_text(encoding="utf-8"))
        local_meta, local_body = frontmatter.parse(
            (self.projects / "shop" / "observation-is-not-cause.md").read_text(encoding="utf-8"))
        self.assertEqual(local_body, "")
        self.assertEqual(local_meta["key"], "shop")
        self.assertEqual(local_meta["deploy_path"], [str(rules), str(doc)])
        self.assertEqual(local_meta["deployed_hash"], hashlib.sha256(text.encode("utf-8")).hexdigest())
        self.assertIn("- [[observation-is-not-cause]] — 관측된 현상을 원인으로 적지 않는다. (rule · src/**/*.tsx)",
                      (self.projects / "shop" / "index.md").read_text(encoding="utf-8"))
        # rules, doc, doc index, local meta file, then the pre-existing project index
        self.assertEqual([r.status for r in results], ["created"] * 4 + ["updated"])
        self.assertEqual(self._cand(cid)["status"], "approved")

    def test_approve_refuses_rules_body_over_15_lines(self):
        cid = self._make(layer="projects", type="rule", key="shop",
                         scope={"paths": ["src/**/*.tsx"], "tasks": []})
        long_body = "## 요지\n" + "".join("줄 %d\n" % i for i in range(20)) + "\n## 적용\n- 예\n"
        with self.assertRaises(LimitError):
            self._approve(cid, body=long_body)
        self.assertFalse((self.root / ".claude" / "rules").exists())
        self.assertFalse((self.projects / "shop" / "observation-is-not-cause.md").exists())
        self.assertEqual(self._cand(cid)["status"], "review")

    def test_approve_without_deploy_root_is_undeployed(self):
        (self.projects / "other").mkdir()
        (self.projects / "other" / "index.md").write_text(
            frontmatter.dump({"key": "other"}, ""), encoding="utf-8")
        cid = self._make(layer="projects", type="fact", key="other")
        self._approve(cid)
        meta, body = frontmatter.parse(
            (self.projects / "other" / "observation-is-not-cause.md").read_text(encoding="utf-8"))
        self.assertEqual(body, BODY)
        self.assertEqual(meta["status"], "approved-undeployed")
        self.assertEqual(self._cand(cid)["status"], "approved-undeployed")
        self.assertFalse((self.root / "docs").exists())

    def test_approve_pre_read_goes_to_global_block_with_guard(self):
        cid = self._make(layer="projects", type="rule", key="shop", pre_read=True,
                         line="폴더는 도메인 기준으로 나눈다")
        self._approve(cid)
        text = (self.claude / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# mine\nkeep me\n"))
        self.assertIn("\n%s\n\napps/shop 작업 시: 폴더는 도메인 기준으로 나눈다 "
                      "<!-- fw:observation-is-not-cause -->\n\n%s\n" % (START_MARKER, END_MARKER), text)
        meta = frontmatter.parse(
            (self.projects / "shop" / "observation-is-not-cause.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["line"], "폴더는 도메인 기준으로 나눈다")

    def test_approve_always_writes_instruction_block_through_symlink(self):
        cid = self._make(layer="projects", type="rule", key="shop", always=True)
        with self.assertRaises(ValueError):
            self._approve(cid)
        self._approve(cid, line="커밋은 지시가 있을 때만 한다")
        self.assertTrue((self.root / "CLAUDE.md").is_symlink())
        self.assertIn("커밋은 지시가 있을 때만 한다 <!-- fw:observation-is-not-cause -->",
                      (self.root / "AGENTS.md").read_text(encoding="utf-8"))

    def test_approve_managed_by_repo_writes_nothing(self):
        cid = self._make(layer="projects", type="rule", key="shop", managed_by="repo",
                         scope={"paths": ["src/**"], "tasks": []})
        self.assertEqual(self._approve(cid), [])
        self.assertFalse((self.root / ".claude").exists())
        self.assertEqual(self._cand(cid)["status"], "approved")

    def test_approve_dry_run_writes_nothing(self):
        cid = self._make(layer="projects", type="rule", key="shop",
                         scope={"paths": ["src/**/*.tsx"], "tasks": []})
        results = self._approve(cid, dry_run=True)
        self.assertTrue(results)
        self.assertFalse((self.root / ".claude").exists())
        self.assertFalse((self.projects / "shop" / "observation-is-not-cause.md").exists())
        self.assertEqual(self._cand(cid)["status"], "review")
        self.assertEqual(self.state.deploy_hashes, {})


class ApproveBlockTest(Base):
    """Block (instruction-file) targets: guard, primary hash, order, doc, deploy_root."""

    def _block_page(self, n, title_en, always=True, **item):
        s = self._section("%d%d%d%d0000-0000" % (n, n, n, n))
        item = dict(dict(layer="projects", type="rule", key="shop", always=always,
                         title="블록 %d" % n, title_en=title_en), **item)
        candidates.apply(self.local, [self._judgment(s, **item)])
        return "c-%s-%s" % (TODAY, candidates.slugify(title_en))

    def _project(self):
        return sync.run_project("shop", self.wiki, self.projects, self.state, False,
                                claude_dir=self.claude)

    def _agents_result(self, results):
        return [r.status for r in results if r.path == str(self.root / "AGENTS.md")]

    def test_block_only_pages_stay_unchanged_after_more_approvals(self):
        one, two, three = (self._block_page(i, "block page %d" % i) for i in (1, 2, 3))
        self._approve(one, line="첫째 줄")
        self._approve(two, line="둘째 줄")
        statuses = [r.status for r in self._project()]
        self.assertTrue(statuses)
        self.assertEqual(statuses.count("updated"), 1)  # the ai-context-index block line, once
        self.assertEqual(set(statuses), {"unchanged", "updated"})
        self.assertIn(sync.AI_CONTEXT_INDEX_LINE + " <!-- fw:ai-context-index -->",
                      deploy.block_lines(self.root / "AGENTS.md"))
        self._approve(three, line="셋째 줄")
        statuses = [r.status for r in self._project()]
        self.assertEqual(len(statuses), 7)  # 3 x (doc, block line) + docs/ai-context/index.md
        self.assertEqual(set(statuses), {"unchanged"})
        meta = frontmatter.parse((self.projects / "shop" / "block-page-1.md").read_text(
            encoding="utf-8"))[0]
        self.assertEqual(meta["primary_kind"], "doc")
        self.assertEqual(meta["deploy_path"][0],
                         str(self.root / "docs" / "ai-context" / "rule" / "block-page-1.md"))

    def test_block_only_page_also_writes_full_doc(self):
        cid = self._block_page(1, "block page 1")
        self._approve(cid, line="커밋은 지시가 있을 때만 한다")
        self.assertIn("커밋은 지시가 있을 때만 한다 <!-- fw:block-page-1 -->",
                      (self.root / "AGENTS.md").read_text(encoding="utf-8"))
        doc = self.root / "docs" / "ai-context" / "rule" / "block-page-1.md"
        self.assertIn("## 왜", doc.read_text(encoding="utf-8"))
        self.assertIn("- [[rule/block-page-1]] — 관측된 현상을 원인으로 적지 않는다. (rule · -)",
                      (self.root / "docs" / "ai-context" / "index.md").read_text(encoding="utf-8"))

    def test_block_only_page_without_why_still_writes_doc(self):
        cid = self._block_page(1, "block page 1")
        self._approve(cid, body=BODY.replace("## 왜\n추측이 사실처럼 굳는다.\n\n", ""), line="줄")
        self.assertTrue((self.root / "docs" / "ai-context" / "rule" / "block-page-1.md").exists())

    def test_outside_block_edit_by_teammate_does_not_block_next_approval(self):
        one, two = self._block_page(1, "block page 1"), self._block_page(2, "block page 2")
        self._approve(one, line="첫째 줄")
        agents = self.root / "AGENTS.md"
        agents.write_text("팀원 문단\n\n" + agents.read_text(encoding="utf-8"), encoding="utf-8")
        results = self._approve(two, line="둘째 줄")
        self.assertEqual(self._agents_result(results), ["updated"])
        text = agents.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("팀원 문단\n\n# agents\n"))
        self.assertIn("둘째 줄 <!-- fw:block-page-2 -->", text)

    def test_inside_block_hand_edit_blocks_approval(self):
        one, two = self._block_page(1, "block page 1"), self._block_page(2, "block page 2")
        self._approve(one, line="첫째 줄")
        agents = self.root / "AGENTS.md"
        agents.write_text(agents.read_text(encoding="utf-8").replace("첫째 줄", "고친 첫째 줄"),
                          encoding="utf-8")
        with self.assertRaises(approve.BlockedError):
            self._approve(two, line="둘째 줄")
        self.assertNotIn("둘째 줄", agents.read_text(encoding="utf-8"))

    def test_reapprove_keeps_block_order(self):
        cids = [self._block_page(i, "block page %d" % i) for i in (1, 2, 3)]
        for i, cid in enumerate(cids):
            self._approve(cid, line="줄 %d" % (i + 1))
        before = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        results = self._approve(cids[0], line="줄 1")
        self.assertEqual(self._agents_result(results), ["unchanged"])
        self.assertEqual((self.root / "AGENTS.md").read_text(encoding="utf-8"), before)
        self._approve(cids[0], line="바뀐 줄 1")
        self.assertEqual(deploy.block_lines(self.root / "AGENTS.md"),
                         ["바뀐 줄 1 <!-- fw:block-page-1 -->", "줄 2 <!-- fw:block-page-2 -->",
                          "줄 3 <!-- fw:block-page-3 -->"])

    def test_in_block_edit_of_another_page_blocks_unchanged_reapprove(self):
        cids = [self._block_page(i, "block page %d" % i) for i in (1, 2, 3)]
        for i, cid in enumerate(cids):
            self._approve(cid, line="줄 %d" % (i + 1))
        agents = self.root / "AGENTS.md"
        agents.write_text(agents.read_text(encoding="utf-8").replace("줄 3 <!--", "고친 줄 3 <!--"),
                          encoding="utf-8")
        key = deploy.block_key(agents)
        recorded = self.state.deploy_hashes[key]
        before = agents.read_text(encoding="utf-8")
        with self.assertRaises(approve.BlockedError) as ctx:
            self._approve(cids[0], line="줄 1")  # page 1's own line is unchanged
        self.assertEqual(self._agents_result(ctx.exception.results), ["blocked"])
        self.assertEqual(self.state.deploy_hashes[key], recorded)  # the hand edit is not adopted
        self.assertEqual(agents.read_text(encoding="utf-8"), before)

    def test_blocked_rules_file_leaves_every_target_untouched(self):
        cid = self._make(layer="projects", type="rule", key="shop", always=True,
                         scope={"paths": ["src/**/*.tsx"], "tasks": []})
        self._approve(cid, line="첫 줄")
        rules = self.root / ".claude" / "rules" / "fw-observation-is-not-cause.md"
        rules.write_text(rules.read_text(encoding="utf-8") + "손으로 고친 줄\n", encoding="utf-8")
        docs = self.root / "docs" / "ai-context"
        files = [p for p in sorted(docs.rglob("*.md"))] + [
            self.root / "AGENTS.md", self.projects / "shop" / "observation-is-not-cause.md",
            self.projects / "shop" / "index.md"]
        before = {str(p): p.read_bytes() for p in files}
        hashes = dict(self.state.deploy_hashes)
        with self.assertRaises(approve.BlockedError) as ctx:
            self._approve(cid, body=BODY.replace("검증 후에", "재현 후에"), line="바뀐 줄")
        self.assertIn("blocked", [r.status for r in ctx.exception.results])
        self.assertIn("updated", [r.status for r in ctx.exception.results])  # would-be results
        self.assertEqual({str(p): p.read_bytes() for p in files}, before)
        self.assertEqual(self.state.deploy_hashes, hashes)
        self.assertEqual(self._cand(cid)["status"], "approved")

    def _set_root(self, value):
        (self.projects / "shop" / "index.md").write_text(
            frontmatter.dump({"key": "shop", "deploy_root": value}, "# shop\n"),
            encoding="utf-8")

    def test_approve_refuses_bad_deploy_root(self):
        cid = self._block_page(1, "block page 1")
        repo = self.tmp / "repo"
        (repo / ".git").mkdir()
        (repo / "AGENTS.md").write_text("# root\n", encoding="utf-8")
        for value, needle in ((str(repo), ".git"), ("repo/apps/shop", "absolute"),
                              (str(self.tmp / "nope"), "does not exist")):
            self._set_root(value)
            with self.assertRaises(ValueError) as ctx:
                self._approve(cid, line="줄")
            self.assertIn(needle, str(ctx.exception))
        self.assertEqual((repo / "AGENTS.md").read_text(encoding="utf-8"), "# root\n")
        self.assertFalse((repo / "docs").exists())
        self.assertFalse((self.projects / "shop" / "block-page-1.md").exists())
        self.assertEqual(self._cand(cid)["status"], "review")


    def _single_app_root(self):
        repo = self.tmp / "single"
        repo.mkdir()
        (repo / ".git").write_text("gitdir: /x\n", encoding="utf-8")
        (self.projects / "shop" / "index.md").write_text(
            frontmatter.dump({"key": "shop", "deploy_root": str(repo), "single_app": True},
                             "# shop\n"), encoding="utf-8")
        return repo

    def test_single_app_repo_root_gets_doc_only(self):
        repo = self._single_app_root()
        cid = self._block_page(1, "single page", always=False,
                               scope={"paths": ["src/**/*.tsx"], "tasks": []})
        err = io.StringIO()
        with redirect_stderr(err):
            self._approve(cid)
        self.assertIn("writes no rules file", err.getvalue())
        self.assertTrue((repo / "docs" / "ai-context" / "rule" / "single-page.md").exists())
        self.assertFalse((repo / ".claude").exists())
        self.assertFalse((repo / "AGENTS.md").exists())
        meta = frontmatter.parse((self.projects / "shop" / "single-page.md").read_text(
            encoding="utf-8"))[0]
        self.assertEqual(meta["primary_kind"], "doc")
        self.assertEqual(set(r.status for r in self._project()), {"unchanged"})

    def test_single_app_refuses_always_and_pre_read(self):
        repo = self._single_app_root()
        for n, item in ((1, {"always": True}), (2, {"always": False, "pre_read": True})):
            cid = self._block_page(n, "single block %d" % n, **item)
            with self.assertRaises(ValueError) as ctx:
                self._approve(cid, line="줄")
            self.assertIn("single_app", str(ctx.exception))
            self.assertEqual(self._cand(cid)["status"], "review")
        self.assertEqual(sorted(p.name for p in repo.iterdir()), [".git"])
        self.assertNotIn("줄", (self.claude / "CLAUDE.md").read_text(encoding="utf-8"))


class TopicsTest(Base):
    """`report --topics` and `match: page:<layer>/<key-or-type>/<slug>` (R28)."""

    def _hand_page(self, slug="hand-written", title="손으로 쓴 페이지"):
        meta = {"layer": "wiki", "type": "design", "title": title, "status": "approved",
                "scope": {"paths": ["src/**"], "tasks": []}, "always": False, "pre_read": False}
        page = self.wiki / "design" / ("%s.md" % slug)
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(frontmatter.dump(meta, "## 요지\n손.\n"), encoding="utf-8")
        index = self.wiki / "index.md"
        index.write_text(index.read_text(encoding="utf-8")
                         + "\n## 기타\n\n- [[design/%s]] — 손. (design · src/**)\n" % slug, encoding="utf-8")
        return "page:wiki/design/%s" % slug

    def _apply(self, judgments):
        return candidates.apply(self.local, judgments, wiki_dir=self.wiki,
                                projects_dir=self.projects)

    def test_topics_lists_all_candidates_and_approved_pages(self):
        approved = self._make()
        self._approve(approved)
        s = self._section("22222222-0000")
        self._apply([self._judgment(s, title="프로젝트 사실", title_en="project fact",
                                    layer="projects", type="fact", key="shop")])
        project_cid = "c-%s-project-fact" % TODAY
        self._approve(project_cid)
        s3 = self._section("33333333-0000")
        self._apply([self._judgment(s3, title="거절될 것", title_en="to reject")])
        candidates.reject(self.local, "c-%s-to-reject" % TODAY, "x")
        self._hand_page()
        out = report.topics(self.local, self.wiki, self.projects)
        self.assertEqual(out.splitlines(), [
            "%s | wiki/judgment | 관측을 원인으로 쓰지 않는다 | approved" % approved,
            "%s | projects/fact/shop | 프로젝트 사실 | approved" % project_cid,
            "c-%s-to-reject | wiki/judgment | 거절될 것 | rejected" % TODAY,
            "page:wiki/design/hand-written | wiki/design | 손으로 쓴 페이지 | approved",
            "page:wiki/judgment/observation-is-not-cause | wiki/judgment | 관측을 원인으로 쓰지 않는다 | approved",
            "page:projects/shop/project-fact | projects/fact/shop | 프로젝트 사실 | approved",
        ])
        code, cli_out, _ = self._main("report", "--topics")
        self.assertEqual((code, cli_out), (0, out))

    def test_page_match_joins_the_candidate_that_produced_it(self):
        cid = self._make()
        self._approve(cid)
        s2 = self._section("22222222-0000", root=ROOT_B)
        rep = self._apply([self._judgment(s2, match="page:wiki/judgment/observation-is-not-cause",
                                          title_en="something else")])
        self.assertEqual((rep.added, rep.evidence_added), (0, 1))
        meta = self._cand(cid)
        self.assertEqual([e["uuid"] for e in meta["evidence"]], ["11111111-0000", "22222222-0000"])
        self.assertEqual((meta["status"], meta["reapprove"]), ("review", True))  # v9: re-approve
        self.assertEqual(len(list((self.local / "candidates").glob("*.md"))), 1)

    def test_page_match_without_candidate_creates_approved_candidate(self):
        ref = self._hand_page()
        s1, s2 = self._section("11111111-0000"), self._section("22222222-0000", root=ROOT_B)
        rep = self._apply([self._judgment(s1, match=ref), self._judgment(s2, match=ref)])
        cid = "c-%s-hand-written" % TODAY
        meta = self._cand(cid)
        self.assertEqual((rep.added, rep.evidence_added), (1, 2))
        self.assertEqual((meta["status"], meta["layer"], meta["type"], meta["key"], meta["page"]),
                         ("review", "wiki", "design", None, ref))  # new evidence: re-approve
        self.assertTrue(meta["reapprove"])
        self.assertEqual(meta["title"], "손으로 쓴 페이지")
        self.assertEqual(meta["scope"], {"paths": ["src/**"], "tasks": []})
        self.assertEqual([e["uuid"] for e in meta["evidence"]], ["11111111-0000", "22222222-0000"])
        self.assertEqual(len(list((self.local / "candidates").glob("*.md"))), 1)
        self.assertEqual(self._approve(cid)[0].path,
                         str(self.wiki / "design" / "hand-written.md"))  # same page, updated

    def test_topics_lists_hand_written_page_without_index_row(self):
        page = self.wiki / "solution" / "nested" / "no-row.md"
        page.parent.mkdir(parents=True)
        page.write_text(frontmatter.dump({"layer": "wiki", "type": "solution", "title": "행 없음",
                                          "status": "approved"}, "## 요지\n없음.\n"),
                        encoding="utf-8")
        self._hand_page()  # has a row and a file: listed once
        out = report.topics(self.local, self.wiki, self.projects)
        self.assertIn("page:wiki/solution/no-row | wiki/solution | 행 없음 | approved\n", out)
        self.assertEqual(out.count("page:wiki/design/hand-written |"), 1)
        s = self._section("11111111-0000")
        self._apply([self._judgment(s, match="page:wiki/solution/no-row")])
        self.assertEqual(self._cand("c-%s-no-row" % TODAY)["page"], "page:wiki/solution/no-row")

    def test_page_match_to_deprecated_or_rejected_page_is_refused(self):
        s = self._section("11111111-0000")
        for status in ("deprecated", "rejected"):
            ref = self._hand_page(slug="old-%s" % status)
            path = self.wiki / "design" / ("old-%s.md" % status)
            meta, body = frontmatter.parse(path.read_text(encoding="utf-8"))
            path.write_text(frontmatter.dump(dict(meta, status=status), body), encoding="utf-8")
            with self.assertRaises(candidates.ApplyError) as ctx:
                self._apply([self._judgment(s, match=ref)])
            self.assertIn(str(path), str(ctx.exception))
            self.assertIn(status, str(ctx.exception))
        self.assertFalse((self.local / "candidates").exists())

    def test_page_match_to_unknown_page_is_a_validation_error(self):
        s = self._section("11111111-0000")
        for ref in ("page:wiki/design/nope", "page:bogus", "page:projects/shop/nope"):
            with self.assertRaises(candidates.ApplyError) as ctx:
                self._apply([self._judgment(s, match=ref)])
            self.assertIn(ref, str(ctx.exception))
        self.assertFalse(next(rawout.iter_sections(self.raw)).digested)

    def test_reapprove_updates_page_and_targets_in_place(self):
        cid = self._make(layer="projects", type="rule", key="shop", always=True,
                         scope={"paths": ["src/**/*.tsx"], "tasks": []})
        self._approve(cid, line="첫 줄")
        s2 = self._section("22222222-0000", root=ROOT_B)
        self._apply([self._judgment(s2, match="page:projects/shop/observation-is-not-cause")])
        body = BODY.replace("관측된 현상을", "관측을").replace("검증 후에", "재현 후에")
        results = self._approve(cid, body=body, line="바뀐 줄")
        # rules, doc, doc index, instruction block, local meta, project index
        self.assertEqual([r.status for r in results], ["updated"] * 6)
        rules = self.root / ".claude" / "rules" / "fw-observation-is-not-cause.md"
        doc = self.root / "docs" / "ai-context" / "rule" / "observation-is-not-cause.md"
        self.assertIn("재현 후에", rules.read_text(encoding="utf-8"))
        self.assertIn("재현 후에", doc.read_text(encoding="utf-8"))
        self.assertEqual(list((self.root / ".claude" / "rules").glob("*.md")), [rules])
        self.assertEqual(sorted(p.name for p in (self.root / "docs" / "ai-context").rglob("*.md")),
                         ["index.md", "observation-is-not-cause.md"])
        doc_index = (self.root / "docs" / "ai-context" / "index.md").read_text(encoding="utf-8")
        self.assertEqual(doc_index.count("[[rule/observation-is-not-cause]]"), 1)
        self.assertEqual(deploy.block_lines(self.root / "AGENTS.md"),
                         ["바뀐 줄 <!-- fw:observation-is-not-cause -->"])
        self.assertEqual(sorted(p.name for p in (self.projects / "shop").glob("*.md")),
                         ["index.md", "observation-is-not-cause.md"])
        project_index = (self.projects / "shop" / "index.md").read_text(encoding="utf-8")
        self.assertEqual(project_index.count("[[observation-is-not-cause]]"), 1)
        local = frontmatter.parse((self.projects / "shop" / "observation-is-not-cause.md")
                                  .read_text(encoding="utf-8"))[0]
        self.assertEqual((local["line"], local["evidence"]["count"]), ("바뀐 줄", 2))


class AdoptTest(Base):
    """`candidates.py adopt <id> --from <repo file>` (R29)."""

    def _deployed_rule(self):
        cid = self._project_rule()
        self.assertEqual(self._main("approve", cid, "--body", str(self._body_file()))[0], 0)
        rules = self.root / ".claude" / "rules" / "fw-observation-is-not-cause.md"
        rules.write_text(rules.read_text(encoding="utf-8").replace(
            "- 나쁜 예: 로그에 X가 보였으니 X가 원인", "- 나쁜 예: 로그에 X가 보였으니 X가 원인\n- 좋은 예: 재현 후 원인"),
            encoding="utf-8")
        return cid, rules

    def test_adopt_hand_edited_rules_file(self):
        cid, rules = self._deployed_rule()
        text = rules.read_text(encoding="utf-8")
        meta_path = self.projects / "shop" / "observation-is-not-cause.md"
        meta_before = meta_path.read_bytes()
        (self.local / "bodies").mkdir(parents=True)
        (self.local / "bodies" / ("%s.md" % cid)).write_text(BODY, encoding="utf-8")
        code, out, err = self._main("adopt", cid, "--from", str(rules))
        self.assertEqual((code, err), (0, ""))
        cand = self._cand(cid)
        self.assertEqual(cand["status"], "review")
        self.assertEqual(cand["evidence"][-1], {
            "source": "repo-edit", "root_session": "", "date": datetime.date.today().isoformat(),
            "uuid": "repo:" + hashlib.sha256(deploy.deployed_page(text)[1].encode("utf-8"))
            .hexdigest()[:16],
            "turn": 0, "raw": str(rules), "meta": False, "claim": None})
        self.assertTrue(cand["reapprove"])
        repo_body = self.local / "bodies" / ("%s.repo.md" % cid)
        self.assertEqual(repo_body.read_text(encoding="utf-8"), deploy.deployed_page(text)[1])
        self.assertIn("좋은 예: 재현 후 원인", repo_body.read_text(encoding="utf-8"))
        self.assertIn("current: %s" % (self.local / "bodies" / ("%s.md" % cid)), out)
        self.assertIn("repo: %s" % repo_body, out)
        self.assertEqual(rules.read_text(encoding="utf-8"), text)  # nothing else is written
        self.assertEqual(meta_path.read_bytes(), meta_before)
        state = State.load(self.local / "state.json")
        self.assertEqual(state.deploy_hashes[os.path.realpath(str(rules))],
                         hashlib.sha256(text.encode("utf-8")).hexdigest())
        # twice: no duplicate evidence
        self.assertEqual(self._main("adopt", cid, "--from", str(rules))[0], 0)
        self.assertEqual(len(self._cand(cid)["evidence"]), len(cand["evidence"]))

    def test_approve_after_adopt_redeploys_the_merged_body(self):
        cid, rules = self._deployed_rule()
        merged = BODY.replace("## 적용\n- 나쁜 예: 로그에 X가 보였으니 X가 원인\n",
                              "## 적용\n- 나쁜 예: 로그에 X가 보였으니 X가 원인\n- 좋은 예: 재현 후 원인\n")
        merged = merged.replace("원인은 검증 후에 쓴다.", "원인은 재현 후에 쓴다.")
        code, out, _ = self._main("approve", cid, "--body", str(self._body_file(merged)))
        self.assertEqual(code, 2)  # blocked before adopt
        self.assertIn("blocked %s" % rules, out)
        self.assertEqual(self._main("adopt", cid, "--from", str(rules))[0], 0)
        code, out, err = self._main("approve", cid, "--body", str(self._body_file(merged)))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("updated %s" % rules, out)
        text = rules.read_text(encoding="utf-8")
        self.assertIn("원인은 재현 후에 쓴다.", text)
        self.assertEqual(text.count("좋은 예: 재현 후 원인"), 1)
        self.assertEqual(self._cand(cid)["status"], "approved")
        meta = frontmatter.parse((self.projects / "shop" / "observation-is-not-cause.md")
                                 .read_text(encoding="utf-8"))[0]
        self.assertEqual(meta["deployed_hash"], hashlib.sha256(text.encode("utf-8")).hexdigest())
        self.assertEqual(meta["evidence"]["count"], 2)

    def test_adopt_from_instruction_file_extracts_the_tagged_line(self):
        cid = self._make(layer="projects", type="rule", key="shop", always=True)
        self._approve(cid, line="원래 줄")
        agents = self.root / "AGENTS.md"
        agents.write_text(agents.read_text(encoding="utf-8").replace("원래 줄", "팀원이 고친 줄"),
                          encoding="utf-8")
        with self.assertRaises(approve.BlockedError):
            self._approve(cid, line="합친 줄")
        self.state.save(self.local / "state.json")
        code, _out, _err = self._main("adopt", cid, "--from", str(self.root / "CLAUDE.md"))
        self.assertEqual(code, 0)
        self.assertEqual((self.local / "bodies" / ("%s.repo.md" % cid)).read_text(encoding="utf-8"),
                         "팀원이 고친 줄\n")
        self.state = State.load(self.local / "state.json")
        self._approve(cid, line="합친 줄")
        self.assertEqual(deploy.block_lines(agents), ["합친 줄 <!-- fw:observation-is-not-cause -->"])

    def _block_pages(self, n):
        cids = []
        for i in range(1, n + 1):
            s = self._section("%d%d%d%d0000-0000" % (i, i, i, i))
            title_en = "block page %d" % i
            candidates.apply(self.local, [self._judgment(
                s, layer="projects", type="rule", key="shop", always=True,
                title="블록 %d" % i, title_en=title_en)])
            cid = "c-%s-%s" % (TODAY, candidates.slugify(title_en))
            self.assertEqual(self._main("approve", cid, "--body", str(self._body_file()),
                                        "--line", "줄 %d" % i)[0], 0)
            cids.append(cid)
        return cids

    def _edit_agents(self, *pairs):
        agents = self.root / "AGENTS.md"
        text = agents.read_text(encoding="utf-8")
        for old, new in pairs:
            text = text.replace(old, new)
        agents.write_text(text, encoding="utf-8")
        return agents

    def test_adopt_from_block_refuses_when_another_page_line_was_edited(self):
        one, _two, three = self._block_pages(3)
        agents = self._edit_agents(("줄 1 <!--", "팀원 줄 1 <!--"), ("줄 3 <!--", "팀원 줄 3 <!--"))
        state_before = (self.local / "state.json").read_bytes()
        cand_before = [self._cand(c) for c in (one, three)]
        code, _out, err = self._main("adopt", one, "--from", str(agents))
        self.assertEqual(code, 2)
        self.assertIn("block-page-3", err)
        self.assertNotIn("block-page-2", err)
        self.assertEqual((self.local / "state.json").read_bytes(), state_before)
        self.assertEqual([self._cand(c) for c in (one, three)], cand_before)
        self.assertFalse((self.local / "bodies").exists())
        # re-approving page 3 still reports blocked: the teammate's edit is not lost
        code, out, _ = self._main("approve", three, "--body", str(self._body_file()),
                                  "--line", "줄 3")
        self.assertEqual(code, 2)
        self.assertIn("blocked %s" % agents, out)
        # adopted together, both edits become evidence and the block is ours again
        code, out, err = self._main("adopt", one, three, "--from", str(agents))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.count("adopted "), 2)
        self.assertEqual([self._cand(c)["status"] for c in (one, three)], ["review", "review"])
        self.assertEqual((self.local / "bodies" / ("%s.repo.md" % three)).read_text(
            encoding="utf-8"), "팀원 줄 3\n")

    def test_adopt_from_block_accepts_when_only_the_adopted_line_was_edited(self):
        one, two, _three = self._block_pages(3)
        agents = self._edit_agents(("줄 1 <!--", "팀원 줄 1 <!--"))
        self.assertEqual(self._main("adopt", one, "--from", str(agents))[0], 0)
        code, out, _ = self._main("approve", one, "--body", str(self._body_file()),
                                  "--line", "합친 줄 1")
        self.assertEqual(code, 0)
        self.assertEqual(deploy.block_lines(agents)[0], "합친 줄 1 <!-- fw:block-page-1 -->")
        code, _out, err = self._main("adopt", one, two, "--from", str(
            self.root / ".claude" / "nope.md"))
        self.assertEqual(code, 2)

    def test_adopt_refuses_file_without_the_page(self):
        cid = self._make(layer="projects", type="rule", key="shop", always=True)
        self._approve(cid, line="줄")
        other = self.tmp / "AGENTS.md"
        other.write_text("%s\n남의 줄 <!-- fw:other -->\n%s\n" % (START_MARKER, END_MARKER),
                         encoding="utf-8")
        for path in (other, self.tmp / "nope.md"):
            code, _out, err = self._main("adopt", cid, "--from", str(path))
            self.assertEqual(code, 2)
            self.assertIn("error:", err)
        self.assertEqual(self._cand(cid)["status"], "approved")
        self.assertFalse((self.local / "bodies").exists())


class CheckTest(Base):
    def test_check_lists_duplicate_candidates(self):
        cid = self._make(meta=True)
        s = next(rawout.iter_sections(self.raw))
        candidates.apply(self.local, [self._judgment(s, title="다른 판단", title_en="Another judgment",
                                                     proposed="전혀 다른 문장이다.")])
        out = report.check(self.local)
        self.assertEqual(out, "중복 후보:\n- c-%s-another-judgment ~ %s (근거 공유 1건)\n" % (TODAY, cid))

    def test_check_with_nothing_to_report(self):
        self._make()
        out = report.check(self.local)
        self.assertEqual(out, "중복 후보: 없음\n")


class MergeTest(Base):
    def _two(self):
        cid = self._make()
        s2 = self._section("22222222-0000", root=ROOT_B)
        candidates.apply(self.local, [self._judgment(s2, title="다른 판단", title_en="Another judgment",
                                                     proposed="다른 주장.")])
        return cid, "c-%s-another-judgment" % TODAY

    def test_merge_copies_evidence_and_rejects_source(self):
        target, source = self._two()
        candidates.merge(self.local, source, target)
        meta = self._cand(target)
        self.assertEqual([e["uuid"] for e in meta["evidence"]], ["11111111-0000", "22222222-0000"])
        self.assertEqual(meta["evidence"][1]["claim"], "다른 주장.")
        self.assertEqual(meta["status"], "pending")  # two root sessions: not yet three
        src = self._cand(source)
        self.assertEqual(src["status"], "rejected")
        self.assertEqual(len(src["evidence"]), 1)  # never deleted
        self.assertIn("%s 다른 판단: merged into %s" % (source, target),
                      (self.local / "rejected.md").read_text(encoding="utf-8"))

    def test_merge_dedups_uuid_and_keeps_edited(self):
        target, source = self._two()
        path = self.local / "candidates" / ("%s.md" % target)
        meta, rest = frontmatter.parse(path.read_text(encoding="utf-8"))
        meta["edited"] = "사용자 문구"
        meta["evidence"].append(dict(meta["evidence"][0], uuid="22222222-0000"))  # already there
        path.write_text(frontmatter.dump(meta, rest), encoding="utf-8")
        candidates.merge(self.local, source, target)
        meta = self._cand(target)
        self.assertEqual(len(meta["evidence"]), 2)
        self.assertEqual(meta["edited"], "사용자 문구")

    def test_merge_into_approved_target_marks_reapproval(self):
        target, source = self._two()
        path = self.local / "candidates" / ("%s.md" % target)
        meta, rest = frontmatter.parse(path.read_text(encoding="utf-8"))
        meta["status"] = "review"
        path.write_text(frontmatter.dump(meta, rest), encoding="utf-8")
        self._approve(target)
        candidates.merge(self.local, source, target)
        meta = self._cand(target)
        self.assertEqual((meta["status"], meta.get("reapprove")), ("review", True))

    def test_merge_refuses_different_layer_or_type(self):
        target, source = self._two()
        path = self.local / "candidates" / ("%s.md" % source)
        meta, rest = frontmatter.parse(path.read_text(encoding="utf-8"))
        meta["type"] = "design"
        path.write_text(frontmatter.dump(meta, rest), encoding="utf-8")
        with self.assertRaises(ValueError):
            candidates.merge(self.local, source, target)
        self.assertEqual(self._cand(source)["status"], "pending")

    def test_merge_refuses_self_and_rejected(self):
        target, source = self._two()
        with self.assertRaises(ValueError):
            candidates.merge(self.local, target, target)
        candidates.reject(self.local, source, "x")
        with self.assertRaises(ValueError):
            candidates.merge(self.local, source, target)

    def test_merge_snapshots_before_write(self):
        target, source = self._two()
        before = len(list((self.local / ".bak").iterdir()))
        candidates.merge(self.local, source, target)
        self.assertEqual(len(list((self.local / ".bak").iterdir())), before + 1)


class RejectTest(Base):
    def test_reject_appends_to_rejected_md(self):
        cid = self._make()
        candidates.reject(self.local, cid, "일반화가 안 된다")
        self.assertEqual(self._cand(cid)["status"], "rejected")
        today = datetime.date.today().isoformat()
        self.assertEqual((self.local / "rejected.md").read_text(encoding="utf-8"),
                         "- %s %s 관측을 원인으로 쓰지 않는다: 일반화가 안 된다\n" % (today, cid))


class CliTest(Base):
    def _git(self, *args):
        import subprocess
        return subprocess.run(
            ["git", "-C", str(self.tmp / "repo"), "-c", "user.name=t", "-c", "user.email=t@t",
             "-c", "commit.gpgsign=false"] + list(args), check=True, stdout=subprocess.PIPE,
            universal_newlines=True).stdout.strip()

    def test_cli_approve_projects_needs_the_main_commit_it_was_checked_against(self):
        self._git("init", "-q")
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "main")
        main = self._git("rev-parse", "HEAD")
        self._git("update-ref", "refs/remotes/origin/main", main)
        self._git("commit", "-q", "--allow-empty", "-m", "work branch only")
        work = self._git("rev-parse", "HEAD")
        cid = self._make(layer="projects", type="fact", key="shop")
        body = str(self._body_file())
        page = self.root / "docs" / "ai-context" / "fact" / "observation-is-not-cause.md"
        code, _, err = self._main("approve", cid, "--body", body)
        self.assertEqual(code, 2)
        self.assertIn("--checked", err)
        code, _, err = self._main("approve", cid, "--body", body, "--checked", work)
        self.assertEqual(code, 2)
        self.assertIn("is not on origin/main", err)
        code, _, err = self._main("approve", cid, "--body", body, "--checked", "nope")
        self.assertEqual(code, 2)
        self.assertFalse(page.exists())  # refused before anything was written
        self.assertEqual(self._cand(cid)["status"], "review")
        self.assertEqual(self._main("approve", cid, "--body", body, "--dry-run")[0], 0)  # a diff needs none
        code, out, _ = self._main("approve", cid, "--body", body, "--checked", main[:10])
        self.assertEqual(code, 0)
        self.assertTrue(page.exists())
        self.assertIn("checked observation-is-not-cause against %s" % main[:9], out)
        ledger = json.loads((self.local / "verify" / "shop.json").read_text(encoding="utf-8"))
        self.assertEqual(ledger["observation-is-not-cause"]["commit"], main)

    def test_cli_amend_ask_reaches_the_page_frontmatter(self):
        cid = self._make(meta=True)
        code, out, _ = self._main("amend", cid, "--ask", "원인을 추정으로 적어도 되나", "--ask", " ")
        self.assertEqual(code, 0)
        self.assertIn("ask: 원인을 추정으로 적어도 되나", out)
        self.assertEqual(self._cand(cid)["asks"], ["원인을 추정으로 적어도 되나"])
        body = str(self._body_file())
        self.assertEqual(self._main("approve", cid, "--body", body, "--no-global-sync")[0], 0)
        page = self.wiki / "judgment" / "observation-is-not-cause.md"
        meta, _ = frontmatter.parse(page.read_text(encoding="utf-8"))
        self.assertEqual(meta["asks"], ["원인을 추정으로 적어도 되나"])
        self.assertEqual(self._main("amend", cid, "--ask", "")[0], 0)
        self.assertNotIn("asks", self._cand(cid))

    def _page_line(self):
        page = self.wiki / "judgment" / "observation-is-not-cause.md"
        return frontmatter.parse(page.read_text(encoding="utf-8"))[0].get("line")

    def test_cli_approve_line_is_kept_in_the_bundle_for_the_next_approval(self):
        cid = self._make(meta=True, always=True, line="옛 한 줄")
        body = str(self._body_file())
        code, out, _ = self._main("approve", cid, "--body", body, "--line", "새 한 줄",
                                  "--no-global-sync")
        self.assertEqual(code, 0, out)
        self.assertEqual(self._cand(cid)["line"], "새 한 줄")
        self.assertEqual(self._main("approve", cid, "--body", body, "--no-global-sync")[0], 0)
        self.assertEqual(self._page_line(), "새 한 줄")

    def test_cli_amend_line_shows_as_drift_until_the_next_approval(self):
        cid = self._make(meta=True, always=True, line="옛 한 줄")
        body = str(self._body_file())
        self.assertEqual(self._main("approve", cid, "--body", body, "--no-global-sync")[0], 0)
        code, out, _ = self._main("check")
        self.assertEqual(code, 0)
        self.assertIn("후보와 쪽이 다른 것: 없음", out)
        self.assertEqual(self._main("amend", cid, "--line", "새 한 줄")[0], 0)
        code, out, _ = self._main("check")
        self.assertEqual(code, 2)
        self.assertIn("%s: line differs from" % cid, out)
        self.assertEqual(self._main("approve", cid, "--body", body, "--no-global-sync")[0], 0)
        self.assertEqual(self._page_line(), "새 한 줄")
        self.assertEqual(self._main("check")[0], 0)

    def test_cli_amend_line_is_refused_for_a_page_without_a_block_line(self):
        cid = self._make(meta=True)
        code, _, err = self._main("amend", cid, "--line", "한 줄")
        self.assertEqual(code, 2)
        self.assertIn("only an always/pre_read bundle", err)

    def test_cli_approve_reports_a_body_file_that_differs_from_the_page(self):
        cid = self._make(meta=True)
        kept = self.local / "bodies" / ("%s.md" % cid)
        kept.parent.mkdir(parents=True)
        kept.write_text(BODY, encoding="utf-8")
        self.assertEqual(self._main("approve", cid, "--body", str(kept), "--no-global-sync")[0], 0)
        other = self._body_file(BODY.replace("## 요지", "## 요지\n다른 문장이 들어갔다."))
        code, out, _ = self._main("approve", cid, "--body", str(other), "--no-global-sync")
        self.assertEqual(code, 2)
        self.assertIn("drift: %s: body differs from" % cid, out)
        kept.write_text(other.read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(self._main("check")[0], 0)

    def test_cli_approve_wiki_page_needs_no_checked_commit(self):
        cid = self._make(meta=True)
        self.assertEqual(self._main("approve", cid, "--body", str(self._body_file()))[0], 0)

    def test_cli_apply_approve_report(self):
        s = self._section("11111111-0000")
        jfile = self.tmp / "j.jsonl"
        jfile.write_text(json.dumps(self._judgment(s), ensure_ascii=False) + "\n", encoding="utf-8")
        code, out, _ = self._main("apply", "--judgments", str(jfile))
        self.assertEqual(code, 0)
        self.assertIn("candidates 0 -> 1", out)
        cid = "c-%s-observation-is-not-cause" % TODAY
        code, out, _ = self._main("approve", cid, "--body", str(self._body_file()))
        self.assertEqual(code, 0)
        self.assertIn("created", out)
        self.assertIn(str(self.wiki / "judgment"), json.dumps(
            State.load(self.local / "state.json").deploy_hashes))
        code, out, _ = self._main("report")
        self.assertIn("approved=1", out)

    def test_cli_approve_wiki_copies_page_to_global_layer(self):
        cid = self._make()
        code, out, _ = self._main("approve", cid, "--body", str(self._body_file()))
        self.assertEqual(code, 0)
        page = self.claude / "wiki" / "judgment" / "observation-is-not-cause.md"
        self.assertTrue(page.exists())
        self.assertTrue((self.claude / "wiki" / "index.md").exists())
        self.assertIn("global-sync: created %s" % page, out)
        self.assertIn("global-sync: applied", out)
        # a second approval of the same body has nothing left to copy
        code, out, _ = self._main("approve", cid, "--body", str(self._body_file()))
        self.assertEqual(code, 0)
        self.assertIn("global-sync: applied (0 changed)", out)

    def test_cli_approve_dry_run_and_opt_out_do_not_copy(self):
        cid = self._make()
        code, out, _ = self._main("approve", cid, "--body", str(self._body_file()), "--dry-run")
        self.assertEqual(code, 0)
        self.assertNotIn("global-sync", out)
        self.assertFalse((self.claude / "wiki").exists())
        code, out, _ = self._main("approve", cid, "--body", str(self._body_file()),
                                  "--no-global-sync")
        self.assertEqual(code, 0)
        self.assertNotIn("global-sync", out)
        self.assertFalse((self.claude / "wiki").exists())

    def test_cli_approve_project_page_does_not_run_global_sync(self):
        cid = self._project_rule()
        code, out, _ = self._main("approve", cid, "--body", str(self._body_file(RULES_15)))
        self.assertEqual(code, 0)
        self.assertNotIn("global-sync", out)
        self.assertFalse((self.claude / "wiki").exists())

    def test_cli_approve_holds_global_sync_when_a_target_was_edited(self):
        cid = self._make()
        self.assertEqual(self._main("approve", cid, "--body", str(self._body_file()))[0], 0)
        page = self.claude / "wiki" / "judgment" / "observation-is-not-cause.md"
        edited = page.read_text(encoding="utf-8") + "손으로 붙인 줄\n"
        page.write_text(edited, encoding="utf-8")
        body = BODY.replace("## 적용", "## 적용\n- 새로 붙인 적용 줄.", 1)
        self.assertNotEqual(body, BODY)
        code, out, _ = self._main("approve", cid, "--body", str(self._body_file(body)))
        self.assertEqual(code, 2)
        self.assertIn("global-sync: blocked %s" % page, out)
        self.assertIn("global-sync: not applied", out)
        self.assertEqual(page.read_text(encoding="utf-8"), edited)
        # the approval itself went through
        self.assertIn("새로 붙인 적용 줄", (self.wiki / "judgment" /
                                             "observation-is-not-cause.md").read_text(encoding="utf-8"))
        self.assertEqual(self._cand(cid)["status"], "approved")

    def test_cli_check_merge_and_claims(self):
        cid = self._make(meta=True)
        s = next(rawout.iter_sections(self.raw))
        jfile = self._jsonl([self._judgment(s, title="다른 판단", title_en="Another judgment",
                                                     proposed="전혀 다른 문장이다.")])
        code, out, err = self._main("apply", "--judgments", str(jfile))
        self.assertEqual(code, 0)
        other = "c-%s-another-judgment" % TODAY
        self.assertIn("warning: %s ~ %s (근거 공유 1건)" % (other, cid), err)
        code, out, _ = self._main("check")
        self.assertEqual(code, 0)
        self.assertIn("- %s ~ %s (근거 공유 1건)" % (other, cid), out)
        code, out, _ = self._main("merge", other, "--into", cid)
        self.assertEqual(code, 0)
        self.assertIn("merged %s into %s" % (other, cid), out)
        code, out, _ = self._main("report", "--claims", cid)
        self.assertEqual(code, 0)
        self.assertIn("11111111 관측을 원인으로 쓰지 않는다.", out)

    def test_cli_apply_strict_exits_2_on_similarity(self):
        cid = self._make()
        s = next(rawout.iter_sections(self.raw))
        jfile = self._jsonl([self._judgment(s, title="다른 판단", title_en="Another judgment",
                                                     proposed="전혀 다른 문장이다.")])
        code, out, err = self._main("apply", "--strict", "--judgments", str(jfile))
        self.assertEqual(code, 2)
        self.assertIn("validation:", err)
        self.assertFalse((self.local / "candidates" / ("c-%s-another-judgment.md" % TODAY)).exists())

    def test_cli_merge_bad_layer_exits_2(self):
        cid = self._make()
        other = self._project_rule_other()
        code, out, err = self._main("merge", other, "--into", cid)
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def _project_rule_other(self):
        s = self._section("33333333-0000", root=ROOT_B)
        candidates.apply(self.local, [self._judgment(s, layer="projects", type="rule", key="shop",
                                                     title="규칙", title_en="Some rule")])
        return "c-%s-some-rule" % TODAY

    def test_cli_approve_over_budget_exits_2_and_writes_nothing(self):
        cid = self._project_rule()
        self._fill_rules(140)
        code, out, err = self._main("approve", cid, "--body", str(self._body_file(RULES_15)))
        self.assertEqual(code, 2)
        self.assertIn("error: rules total would be 155", err)
        self.assertFalse((self.root / ".claude" / "rules" / "fw-observation-is-not-cause.md").exists())
        self.assertFalse((self.local / "state.json").exists())
        self.assertEqual(self._cand(cid)["status"], "review")

    def test_approve_blocked_deploy_keeps_status_and_exits_2(self):
        cid = self._project_rule()
        body = self._body_file()
        self.assertEqual(self._main("approve", cid, "--body", str(body))[0], 0)
        rules = self.root / ".claude" / "rules" / "fw-observation-is-not-cause.md"
        local_page = self.projects / "shop" / "observation-is-not-cause.md"
        first_hash = frontmatter.parse(local_page.read_text(encoding="utf-8"))[0]["deployed_hash"]
        rules.write_text(rules.read_text(encoding="utf-8") + "손으로 고친 줄\n", encoding="utf-8")
        path = self.local / "candidates" / ("%s.md" % cid)
        meta, rest = frontmatter.parse(path.read_text(encoding="utf-8"))
        meta["status"] = "review"
        path.write_text(frontmatter.dump(meta, rest), encoding="utf-8")
        body.write_text(BODY.replace("원인은 검증 후에 쓴다.", "원인은 재현 후에 쓴다."), encoding="utf-8")
        code, out, err = self._main("approve", cid, "--body", str(body))
        self.assertEqual(code, 2)
        self.assertIn("blocked %s" % rules, out)
        self.assertIn("error:", err)
        self.assertIn("손으로 고친 줄", rules.read_text(encoding="utf-8"))
        self.assertEqual(self._cand(cid)["status"], "review")
        self.assertEqual(frontmatter.parse(local_page.read_text(encoding="utf-8"))[0]["deployed_hash"],
                         first_hash)

    def test_cli_limit_error_exits_2(self):
        cid = self._make(layer="projects", type="rule", key="shop",
                         scope={"paths": ["src/**/*.tsx"], "tasks": []})
        long_body = "## 요지\n" + "".join("줄 %d\n" % i for i in range(20))
        code, _, err = self._main("approve", cid, "--body", str(self._body_file(long_body)))
        self.assertEqual(code, 2)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()


class RenameTest(Base):
    """`candidates.py rename`: a corrected page gets a slug that says what it now says."""

    def _approved(self, uuid, title, title_en, body, root=ROOT_A, **item):
        from fwlib import rename  # noqa: F401  (import check)
        s = self._section(uuid, root=root)
        candidates.apply(self.local, [self._judgment(s, layer="projects", type="fact", key="shop",
                                                     title=title, title_en=title_en, **item)])
        cid = "c-%s-%s" % (TODAY, candidates.slugify(title_en))
        path = self.local / "bodies" / ("%s.md" % cid)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        approve.approve(self.local, self.wiki, self.projects, cid, path, None, self.state, False,
                        claude_dir=self.claude)
        return cid

    def _rename(self, cid, slug, dry_run=False):
        from fwlib import rename
        return rename.rename(self.local, self.wiki, self.projects, cid, slug, self.state, dry_run,
                             claude_dir=self.claude)

    def _docs(self):
        return self.root / "docs" / "ai-context"

    def test_rename_moves_bundle_body_meta_doc_index_and_links(self):
        cid = self._approved("11111111-0000", "닫는다", "Does not close",
                             "# 닫는다\n\n## 요지\n실패하면 닫는다.\n")
        other = self._approved("22222222-0000", "다른 쪽", "Other page",
                               "# 다른 쪽\n\n## 요지\n다른 사실.\n\n## 관련\n- [[does-not-close]]\n",
                               root=ROOT_B)
        new_id, results = self._rename(cid, "closes-on-failure")
        self.assertEqual(new_id, "c-%s-closes-on-failure" % TODAY)
        self.assertFalse((self.local / "candidates" / ("%s.md" % cid)).exists())
        self.assertEqual(self._cand(new_id)["status"], "approved")
        self.assertEqual(len(self._cand(new_id)["evidence"]), 1)
        self.assertTrue((self.local / "bodies" / ("%s.md" % new_id)).exists())
        self.assertFalse((self.local / "bodies" / ("%s.md" % cid)).exists())
        self.assertFalse((self._docs() / "fact" / "does-not-close.md").exists())
        self.assertTrue((self._docs() / "fact" / "closes-on-failure.md").exists())
        self.assertFalse((self.projects / "shop" / "does-not-close.md").exists())
        meta = frontmatter.parse((self.projects / "shop" / "closes-on-failure.md").read_text(
            encoding="utf-8"))[0]
        self.assertEqual(meta["deploy_path"], [str(self._docs() / "fact" / "closes-on-failure.md")])
        index = (self._docs() / "index.md").read_text(encoding="utf-8")
        self.assertIn("[[fact/closes-on-failure]]", index)
        self.assertNotIn("does-not-close", index)
        local_index = (self.projects / "shop" / "index.md").read_text(encoding="utf-8")
        self.assertIn("closes-on-failure", local_index)
        self.assertNotIn("does-not-close", local_index)
        linked = (self._docs() / "fact" / "other-page.md").read_text(encoding="utf-8")
        self.assertIn("[[closes-on-failure]]", linked)
        self.assertNotIn("[[does-not-close]]", linked)
        self.assertIn("[[closes-on-failure]]",
                      (self.local / "bodies" / ("%s.md" % other)).read_text(encoding="utf-8"))
        after = sync.run_project("shop", self.wiki, self.projects, self.state, True,
                                 claude_dir=self.claude)
        changed = [r.path for r in after if r.status != "unchanged" and "AGENTS.md" not in r.path]
        self.assertEqual(changed, [])  # (the instruction-file index line is run_project's own)

    def test_rename_keeps_the_topic_that_lived_in_the_old_meta(self):
        cid = self._approved("11111111-0000", "닫는다", "Does not close",
                             "# 닫는다\n\n## 요지\n실패하면 닫는다.\n")
        local = self.projects / "shop" / "does-not-close.md"
        meta, body = frontmatter.parse(local.read_text(encoding="utf-8"))
        deploy.guarded_write(local, frontmatter.dump(dict(meta, topic="결제·화면"), body),
                             self.state, False)
        sync.run_project("shop", self.wiki, self.projects, self.state, False, claude_dir=self.claude)
        self._rename(cid, "closes-on-failure")
        new = frontmatter.parse((self.projects / "shop" / "closes-on-failure.md").read_text(
            encoding="utf-8"))[0]
        self.assertEqual(new["topic"], "결제·화면")

    def test_rename_dry_run_reports_the_plan_and_writes_nothing(self):
        cid = self._approved("11111111-0000", "닫는다", "Does not close",
                             "# 닫는다\n\n## 요지\n실패하면 닫는다.\n")
        new_id, results = self._rename(cid, "closes-on-failure", dry_run=True)
        self.assertIn(("moved", "%s -> %s" % (cid, new_id)), [(r.status, r.path) for r in results])
        self.assertTrue((self.local / "candidates" / ("%s.md" % cid)).exists())
        self.assertTrue((self._docs() / "fact" / "does-not-close.md").exists())

    def test_rename_refuses_before_writing(self):
        from fwlib import rename
        cid = self._approved("11111111-0000", "닫는다", "Does not close",
                             "# 닫는다\n\n## 요지\n실패하면 닫는다.\n")
        self._approved("22222222-0000", "다른 쪽", "Other page", "# 다른 쪽\n\n## 요지\n다른.\n",
                       root=ROOT_B)
        for slug in ("Bad Slug", "does-not-close", "other-page"):
            with self.assertRaises(rename.RenameError):
                self._rename(cid, slug)
        doc = self._docs() / "fact" / "does-not-close.md"
        doc.write_text(doc.read_text(encoding="utf-8") + "\n손으로 고침\n", encoding="utf-8")
        with self.assertRaises(rename.RenameError):
            self._rename(cid, "closes-on-failure")
        self.assertTrue(doc.exists())
        self.assertTrue((self.local / "candidates" / ("%s.md" % cid)).exists())

    def test_rename_refuses_wiki_bundles(self):
        from fwlib import rename
        cid = self._make()
        with self.assertRaises(rename.RenameError):
            self._rename(cid, "something-else")


class RetopicTest(Base):
    def test_cli_amend_topic_reaches_bundle_page_and_deployed_index(self):
        s = self._section("11111111-0000")
        candidates.apply(self.local, [self._judgment(s, layer="projects", type="fact", key="shop",
                                                     title="닫는다", title_en="Closes")])
        cid = "c-%s-closes" % TODAY
        self._approve(cid, body="# 닫는다\n\n## 요지\n실패하면 닫는다.\n")
        cli_state = self.local / "state.json"
        self.state.save(cli_state)
        code, out, err = self._main("amend", cid, "--topic", "결제·화면")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self._cand(cid)["topic"], "결제·화면")
        local = frontmatter.parse((self.projects / "shop" / "closes.md").read_text(encoding="utf-8"))[0]
        self.assertEqual(local["topic"], "결제·화면")
        state = type(self.state).load(cli_state)
        sync.run_project("shop", self.wiki, self.projects, state, False, claude_dir=self.claude)
        index = (self.root / "docs" / "ai-context" / "index.md").read_text(encoding="utf-8")
        self.assertIn("## 결제·화면\n\n- [[fact/closes]]", index)
        self.assertNotIn("## 기타", index)

    def test_amend_refuses_blank_topic(self):
        cid = self._make()
        with self.assertRaises(ValueError):
            candidates.amend(self.local, cid, topic=" ")
