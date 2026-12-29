import typing
import unittest

from fwlib import signals
from fwlib.signals import detect, is_candidate


class SignalsTest(unittest.TestCase):
    def test_kind_patterns_annotation_uses_typing(self):
        self.assertEqual(typing.get_type_hints(signals)["KIND_PATTERNS"],
                         typing.Dict[str, typing.List[str]])

    def test_arrow_quote_rebuttal(self):
        s = detect("「값이 없으면 숨긴다」가 구현돼 있지 않다 -> 값이 없어도 보인다고 말했잖아")
        self.assertTrue(s.arrow)
        self.assertIn("correction", s.kinds)

    def test_explanation(self):
        self.assertIn("explanation", detect("BE 값을 기준으로 하지 말고 기획 의도를 봐야지").kinds)

    def test_decision(self):
        self.assertIn("decision", detect("A로 가자. 그리고 커밋해줘").kinds)

    def test_meta(self):
        self.assertIn("meta", detect("이건 AGENTS.md에 기입하면 좋겠네").kinds)

    def test_plain_instruction_is_not_candidate(self):
        t = "스토리북 서버 켜줘"
        self.assertFalse(is_candidate(t, detect(t)))

    def test_long_with_arrow_is_candidate(self):
        t = "x" * 2400 + " -> 아니야"
        self.assertTrue(is_candidate(t, detect(t)))

    def test_long_without_arrow_is_not(self):
        t = "아니, " + "x" * 2400
        self.assertFalse(is_candidate(t, detect(t)))

    def test_weight_words_marked_not_kind(self):
        s = detect("앞으로 진행해")
        self.assertEqual(s.kinds, set())
        self.assertEqual(s.weight, ["앞으로"])

    def test_explanation_ge_maja(self):
        self.assertIn("explanation", detect("그게 맞아").kinds)

    def test_html_comment_arrow_is_not_arrow(self):
        s = detect("<!-- note --> 본문")
        self.assertFalse(s.arrow)
        self.assertNotIn("correction", s.kinds)

    def test_left_arrow_is_not_arrow(self):
        self.assertFalse(detect("a <- b").arrow)

    def test_anijeon_does_not_fire_correction(self):
        self.assertNotIn("correction", detect("아니면 이게 낫지 않니").kinds)

    def test_mi_hwakjeong_is_not_decision(self):
        self.assertNotIn("decision", detect("아직 미확정이야").kinds)


if __name__ == "__main__":
    unittest.main()
