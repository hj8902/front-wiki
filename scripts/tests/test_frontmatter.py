import unittest

from fwlib import frontmatter

FIXTURE_MEMORY_TEXT = """---
name: feedback-observation-is-not-cause
description: 관측(클릭 실패·그래프 엣지)을 원인으로 바꿔 쓰지 말 것 — 막혔다는 결론은 코드 근거(파일:줄)와 함께만
metadata: 
  node_type: memory
  type: feedback
  originSessionId: 9b48a264-cf87-48c8-893d-403130637e1d
  modified: 2026-08-14T07:58:46.561Z
---

**관측은 증상일 뿐이다.**
"""


class FrontmatterTest(unittest.TestCase):
    def test_roundtrip_all_types(self):
        meta = {"layer": "wiki", "always": False, "count": 3, "key": None,
                "scope": {"paths": ["src/**/*.tsx"], "tasks": []},
                "evidence": [{"source": "raw", "uuid": "abc", "date": "2026-09-21"}],
                "title": "값: 콜론 # 해시 \"따옴표\""}
        text = frontmatter.dump(meta, "본문\n둘째 줄\n")
        self.assertEqual(frontmatter.parse(text), (meta, "본문\n둘째 줄\n"))

    def test_glob_list_items_are_quoted_and_roundtrip(self):
        globs = ["**/*.ts", "{src,lib}/**/*.tsx", "src/*.{ts,tsx}", "plain/path.md"]
        meta = {"paths": globs, "scope": {"paths": globs}, "alias": "*x", "flow": "[a]"}
        text = frontmatter.dump(meta, "")
        for line in ('  - "**/*.ts"', '  - "{src,lib}/**/*.tsx"', '  - "src/*.{ts,tsx}"',
                     "  - plain/path.md", '    - "**/*.ts"', 'alias: "*x"', 'flow: "[a]"'):
            self.assertIn(line + "\n", text)
        self.assertEqual(frontmatter.parse(text), (meta, ""))

    def test_no_frontmatter(self):
        self.assertEqual(frontmatter.parse("그냥 본문"), ({}, "그냥 본문"))

    def test_real_memory_file_parses(self):
        meta, body = frontmatter.parse(FIXTURE_MEMORY_TEXT)
        self.assertEqual(meta["metadata"]["originSessionId"], "9b48a264-cf87-48c8-893d-403130637e1d")


if __name__ == "__main__":
    unittest.main()
