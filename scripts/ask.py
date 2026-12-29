"""Find the approved pages that answer a question (BM25 over title, 요지 and body).

    python3 -I scripts/ask.py "<질문>" [--key KEY] [--n 5] [--full]

Prints one line per hit, best first: `<순위> · <경로> · <제목> · <topic> · <요지 첫 문장>`.
--key limits the project pages to one key (wiki pages are always searched); --n sets how
many hits; --full also prints each page's `## 요지` and `## 적용` sections. Standard library
only; finishes in well under a second. Exit 0 (even with no hit: prints `no match`).
Common options: --local-dir (bodies of undeployed project pages) --wiki-dir --projects-dir.

Example:
    python3 -I scripts/ask.py "주문 취소 버튼은 언제 숨나"
    python3 -I scripts/ask.py "결제 화면 배너 설정" --key acme-shop --full
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fwlib import ask  # noqa: E402

REPO_DIR = Path(__file__).resolve().parent.parent


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("question")
    parser.add_argument("--key")
    parser.add_argument("--n", type=int, default=5)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--local-dir", type=Path, default=REPO_DIR / "_local")
    parser.add_argument("--wiki-dir", type=Path, default=REPO_DIR / "wiki")
    parser.add_argument("--projects-dir", type=Path, default=REPO_DIR / "projects")
    parser.add_argument("--repo-dir", type=Path, default=REPO_DIR, help=argparse.SUPPRESS)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = _parser().parse_args(argv)
    pages = ask.load_pages(args.repo_dir, args.wiki_dir, args.projects_dir, args.local_dir, args.key)
    results = ask.rank(args.question, pages, args.n)
    print(ask.format_results(results, args.full) if results else "no match", end="" if results else "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
