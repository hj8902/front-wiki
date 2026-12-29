import unittest

from fwlib import similar


def _meta(cid, layer="wiki", type_="judgment", key=None, title="", proposed="", uuids=(), claims=()):
    ev = [{"uuid": u, "date": "2026-10-%02d" % (i + 1), "claim": c}
          for i, (u, c) in enumerate(zip(uuids, list(claims) + [None] * (len(uuids) - len(claims))))]
    return {"id": cid, "status": "review", "layer": layer, "type": type_, "key": key,
            "title": title, "proposed": proposed, "evidence": ev}


class SimilarityTest(unittest.TestCase):
    def test_jaccard(self):
        self.assertEqual(similar.jaccard({1, 2}, {2, 3}), 1 / 3)
        self.assertEqual(similar.jaccard(set(), set()), 0.0)

    def test_text_similarity_uses_char_bigrams_of_title_and_proposed(self):
        a = _meta("c-20261021-a", title="관측을 원인으로 쓰지 않는다", proposed="관측을 원인으로 적지 않는다.")
        b = _meta("c-20261021-b", title="관측을 원인으로 쓰지 않는다", proposed="관측을 원인으로 적지 않는다.")
        c = _meta("c-20261021-c", title="커밋은 지시할 때만", proposed="커밋은 사용자가 지시할 때만 한다.")
        self.assertEqual(similar.text_similarity(a, b), 1.0)
        self.assertLess(similar.text_similarity(a, c), 0.2)

    def test_slug_tokens_drop_group_common_tokens_and_short_ones(self):
        ids = ["c-20261021-order-hub-auth-code-rules", "c-20261021-order-hub-date-format",
               "c-20261021-order-hub-deploy-setup", "c-20261021-order-hub-scope-split",
               "c-20261021-order-hub-error-page", "c-20261021-order-hub-x-y"]
        common = similar.common_tokens(ids)
        self.assertEqual(common, {"order", "hub"})
        self.assertEqual(similar.slug_tokens("c-20261021-order-hub-auth-code-rules", common),
                         {"auth", "code", "rules"})
        self.assertEqual(similar.slug_tokens("c-20261021-order-hub-x-y", common), set())

    def test_shortlist_reports_shared_evidence_first(self):
        a = _meta("c-20261021-a", uuids=("u1", "u2"))
        b = _meta("c-20261021-b", uuids=("u2",))
        pairs = similar.shortlist([a, b])
        self.assertEqual([(p.left, p.right) for p in pairs], [("c-20261021-a", "c-20261021-b")])
        self.assertEqual(pairs[0].reasons, ["근거 공유 1건"])

    def test_shortlist_ignores_other_layer_type_or_key(self):
        a = _meta("c-20261021-a", uuids=("u1",))
        b = _meta("c-20261021-b", layer="projects", type_="fact", key="shop", uuids=("u1",))
        c = _meta("c-20261021-c", layer="projects", type_="fact", key="acme-desk", uuids=("u1",))
        self.assertEqual(similar.shortlist([a, b, c]), [])

    def test_shortlist_text_and_slug_reasons(self):
        a = _meta("c-20261021-worktree-full-paths", title="워크트리 전체 경로를 쓴다",
                  proposed="워크트리에서는 파일 경로와 명령 대상에 전체 경로를 쓴다.")
        b = _meta("c-20261021-use-full-worktree-paths", title="워크트리 전체 경로를 쓴다",
                  proposed="워크트리에서는 파일 경로와 명령에 전체 경로를 쓴다.")
        pairs = similar.shortlist([a, b])
        self.assertEqual(len(pairs), 1)
        self.assertTrue(any(r.startswith("문구 유사") for r in pairs[0].reasons))
        self.assertTrue(any(r.startswith("slug 유사") for r in pairs[0].reasons))

    def test_shortlist_skips_rejected(self):
        a = _meta("c-20261021-a", uuids=("u1",))
        b = dict(_meta("c-20261021-b", uuids=("u1",)), status="rejected")
        self.assertEqual(similar.shortlist([a, b]), [])

    def test_claims_sorted_by_date(self):
        m = _meta("c-20261021-a", uuids=("u1", "u2"), claims=("둘째", "첫째"))
        m["evidence"][0]["date"], m["evidence"][1]["date"] = "2026-10-05", "2026-10-01"
        self.assertEqual([c for _, c in similar.claims(m)], ["첫째", "둘째"])


if __name__ == "__main__":
    unittest.main()
