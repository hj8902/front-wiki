import io
import os
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import ask as cli
from fwlib import ask, frontmatter


def _page(dir_, layer, type_, slug, title, topic, body, key=None, status="approved"):
    meta = {"layer": layer, "type": type_}
    if key:
        meta["key"] = key
    meta.update({"title": title, "topic": topic, "status": status,
                 "scope": {"paths": [], "tasks": []}})
    path = Path(dir_) / ("%s.md" % slug) if layer == "projects" else Path(dir_) / type_ / ("%s.md" % slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(frontmatter.dump(meta, body), encoding="utf-8")
    return path


class TokenizeTest(unittest.TestCase):
    def test_hangul_bigrams_and_ascii_words_with_camel_split(self):
        self.assertEqual(ask.tokenize("쿠폰 시트는 CouponBottomSheet v2"),
                         ["쿠폰", "시트", "트는", "couponbottomsheet", "coupon", "bottom", "sheet", "v2"])
        self.assertEqual(ask.tokenize("뜸"), ["뜸"])
        self.assertEqual(ask.tokenize("  ,.  "), [])

    def test_section_extracts_one_heading(self):
        body = "# t\n\n## 요지\n한 줄.\n둘.\n\n## 적용\n- 예\n"
        self.assertEqual(ask.section(body, "## 요지"), "한 줄.\n둘.")
        self.assertEqual(ask.section(body, "## 왜"), "")


class RankTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(os.path.realpath(self._tmp.name))
        self.wiki, self.projects, self.local = self.tmp / "wiki", self.tmp / "projects", self.tmp / "_local"
        self.wiki.mkdir()
        (self.wiki / "index.md").write_text("# 목차\n", encoding="utf-8")
        _page(self.wiki, "wiki", "judgment", "commit-only", "커밋은 지시할 때만 한다", "커밋·배포",
              "# 커밋\n\n## 요지\n커밋은 사용자가 지시할 때만 한다.\n\n## 적용\n- 멈추고 제안한다.\n")
        _page(self.wiki, "wiki", "judgment", "review-answer", "리뷰 코멘트에 답을 단다", "리뷰",
              "# 리뷰\n\n## 요지\nPR 리뷰 지적을 반영했으면 코멘트에 답변을 단다.\n")
        _page(self.wiki, "wiki", "judgment", "unapproved", "쿠폰 시트 미승인", "쿠폰",
              "## 요지\n쿠폰 시트 쿠폰 시트.\n", status="review")
        shop = self.projects / "shop"
        shop.mkdir(parents=True)
        (shop / "index.md").write_text("---\ndeploy_root: /x\n---\n", encoding="utf-8")
        deployed = self.tmp / "repo" / "docs" / "ai-context" / "rule" / "coupon-zero.md"
        deployed.parent.mkdir(parents=True)
        body = "# 쿠폰\n\n## 요지\n쿠폰이 0건이면 선택 시트를 열지 않는다.\n\n## 적용\n- 바로 제출로 보낸다.\n"
        deployed.write_text(frontmatter.dump({"type": "rule"}, body), encoding="utf-8")
        meta_path = _page(shop, "projects", "rule", "coupon-zero", "쿠폰이 0건이면 시트를 열지 않는다",
                          "쿠폰", "", key="shop")
        meta, _ = frontmatter.parse(meta_path.read_text(encoding="utf-8"))
        meta["deploy_path"] = [str(deployed)]
        meta_path.write_text(frontmatter.dump(meta, ""), encoding="utf-8")
        other = self.projects / "other"
        other.mkdir()
        _page(other, "projects", "fact", "undeployed", "예약 신청 응답", "예약", "", key="other",
              status="approved-undeployed")
        (self.local / "bodies").mkdir(parents=True)
        (self.local / "bodies" / "c-20261001-undeployed.md").write_text(
            "# 예약\n\n## 요지\n예약 응답은 VISIT 또는 PICKUP으로만 온다.\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def _pages(self, key=None):
        return ask.load_pages(self.tmp, self.wiki, self.projects, self.local, key)

    def test_bodies_come_from_deployed_doc_or_local_bodies_and_unapproved_is_skipped(self):
        pages = {p.path: p for p in self._pages()}
        self.assertEqual(sorted(pages), ["projects/other/undeployed.md", "projects/shop/coupon-zero.md",
                                         "wiki/judgment/commit-only.md", "wiki/judgment/review-answer.md"])
        self.assertEqual(pages["projects/shop/coupon-zero.md"].summary, "쿠폰이 0건이면 선택 시트를 열지 않는다.")
        self.assertEqual(pages["projects/other/undeployed.md"].summary, "예약 응답은 VISIT 또는 PICKUP으로만 온다.")
        self.assertEqual([p.path for p in self._pages(key="other") if p.layer == "projects"],
                         ["projects/other/undeployed.md"])

    def test_asks_find_a_page_whatever_its_body_says(self):
        pages = ask.load_pages(self.tmp, self.wiki, self.projects, self.local)
        question = "푸시해도 되나"   # no word of it is in any page
        self.assertEqual(ask.rank(question, pages), [])
        path = _page(self.wiki, "wiki", "judgment", "commit-only", "커밋은 지시할 때만 한다", "커밋·배포",
                     "# 커밋\n\n## 요지\n맡긴 범위까지 스스로 한다.\n")
        meta, body = frontmatter.parse(path.read_text(encoding="utf-8"))
        path.write_text(frontmatter.dump(dict(meta, asks=[question, "작업 끝났는데 커밋할까?"]), body),
                        encoding="utf-8")
        pages = ask.load_pages(self.tmp, self.wiki, self.projects, self.local)
        self.assertEqual(ask.rank(question, pages)[0][1].slug, "commit-only")
        self.assertEqual(ask.unanswered(pages), [])

    def test_unanswered_names_the_ask_another_page_pushed_out(self):
        pages = ask.load_pages(self.tmp, self.wiki, self.projects, self.local)
        mine = next(p for p in pages if p.slug == "commit-only")
        mine.asks = ["리뷰 코멘트 답변"]   # the review page's words: it wins the first place
        mine.index()
        self.assertEqual(ask.unanswered(pages, top=1), [])
        rival = ask.Page("wiki/judgment/a-rival.md", "wiki", None, "리뷰 코멘트 답변", "-", "", "",
                         slug="a-rival", asks=["리뷰 코멘트 답변"])
        missed = ask.unanswered(ask.with_page(pages, rival), top=1)
        self.assertEqual(len(missed), 1)
        self.assertIn("wiki/judgment/commit-only.md is not in the first 1", missed[0])
        self.assertIn("a-rival", missed[0])
        again = ask.with_page(ask.with_page(pages, rival), rival)   # same path: replaced, not added
        self.assertEqual(len(again), len(pages) + 1)

    def test_rank_puts_the_matching_page_first_and_drops_zero_scores(self):
        results = ask.rank("쿠폰 시트는 언제 뜨나", self._pages())
        self.assertEqual([p.path for _s, p in results], ["projects/shop/coupon-zero.md"])
        results = ask.rank("리뷰 코멘트 답변", self._pages(), n=1)
        self.assertEqual(results[0][1].path, "wiki/judgment/review-answer.md")
        self.assertEqual(ask.rank("", self._pages()), [])
        self.assertEqual(ask.rank("없는말", []), [])

    def test_cli_output_shape_full_and_speed(self):
        out = io.StringIO()
        common = ["--wiki-dir", str(self.wiki), "--projects-dir", str(self.projects),
                  "--local-dir", str(self.local), "--repo-dir", str(self.tmp)]
        start = time.monotonic()
        with redirect_stdout(out):
            code = cli.main(["쿠폰 시트는 언제 뜨나", "--full"] + common)
        self.assertLess(time.monotonic() - start, 1.0)
        self.assertEqual(code, 0)
        self.assertEqual(out.getvalue(), (
            "1 · projects/shop/coupon-zero.md · 쿠폰이 0건이면 시트를 열지 않는다 · 쿠폰 · "
            "쿠폰이 0건이면 선택 시트를 열지 않는다.\n"
            "   ## 요지\n   쿠폰이 0건이면 선택 시트를 열지 않는다.\n"
            "   ## 적용\n   - 바로 제출로 보낸다.\n"))
        out = io.StringIO()
        with redirect_stdout(out):
            cli.main(["zzz"] + common)
        self.assertEqual(out.getvalue(), "no match\n")


if __name__ == "__main__":
    unittest.main()
