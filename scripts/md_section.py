#!/usr/bin/env python3
# lint:no-root-anchor — 읽을 문서는 부르는 쪽이 준다. 플러그인 루트를 참조하지 않는다.
"""md_section.py — 마크다운 절 추출 공용 함수 (F-335 ⑰).

왜: '제목을 찾고 다음 제목 전까지 자른다' 가 검사기마다 따로 있었다 — `NEXT_H` 는 세 파일에 글자 그대로
복사돼 있었고, 끝 패턴만 다른 두 벌이 더 있었다. 한 벌만 고치면 나머지가 조용히 옛 경계로 자른다.

소비자(import md_section): check_failure_table(끝 `^#{1,2}\\s`) ·
check_ab_protocol(제목 포함 · 끝 `^##\\s`) · check_release_notes(끝 `^### v\\d`).
⛔ 모양이 다른 추출은 옮기지 않았다 — check_gpt_skill_portability 는 제목 색인을, extract_project_rules 는
여러 절 분할을, measure_constraint_load 는 절별 집계를 돌려준다(한 함수로 합치면 인자가 모양마다 자란다).

셸에서 부르기: `md_section.py <문서> '<제목 줄 정규식>'` — 울타리(``` · ~~~) 안을 비운 글에서 그 제목 아래를, 같은 급이나 윗급의 다음 제목 앞까지 낸다. 문서의 확인 블록이 awk 로 절을
다시 자르지 않게 하는 진입점이다. exit 0 절 하나 · 1 절이 없거나 둘 이상(어느 쪽인지 모른다) · 2 문서를 못 읽음.

Python 3.9 stdlib 전용. 함수의 동작은 소비자 self-test 가, 셸 진입점은 `--self-test` 가 잰다.
"""
from __future__ import annotations

import os
import re
import sys

# 다음 절 경계 기본값 — `#` ~ `###` 제목 줄(`####` 이하 소제목은 절 안에 둔다)
NEXT_H = re.compile(r"^#{1,3}\s", re.M)


def section(text: str, start: "re.Pattern[str]", end: "re.Pattern[str]" = NEXT_H, *, keep_heading: bool = False):
    """`start` 가 처음 맞은 곳 **뒤**부터 그 뒤에서 `end` 가 처음 맞는 곳 **앞**까지를 돌려준다. `start` 가 없으면 None.

    - Parameters: `start` · `end` 는 컴파일한 정규식이다(줄 머리 앵커면 `re.M`). `keep_heading=True` 면 `start` 가 맞은 글자를 앞에 붙인다.
    - Returns: 절 본문 문자열. `end` 가 없으면 문서 끝까지.
    - Important: `end` 는 `start` 가 맞은 끝 **이후**에서만 찾는다 — 제목 줄 자신이 `end` 에 걸려 빈 절이 되지 않게.
    """
    m = start.search(text)
    if not m:
        return None
    rest = text[m.end():]
    nxt = end.search(rest)
    body = rest[: nxt.start()] if nxt else rest
    return m.group(0) + body if keep_heading else body


def under(text: str, start: "re.Pattern[str]"):
    """`start` 가 처음 맞은 제목의 절 — 그 제목과 같은 급이나 윗급의 다음 제목 앞까지. `start` 는 제목 줄 머리의 `#` 부터 맞아야 한다. 없으면 None."""
    m = start.search(text)
    level = len(re.match(r"#+", m.group(0)).group(0)) if m else 0
    return section(text, start, re.compile(rf"^#{{1,{level}}}\s", re.M)) if m else None


def main(argv) -> int:
    if argv == ["--self-test"]:
        return self_test()
    if len(argv) != 2:
        print("usage: md_section.py <문서> '<제목 줄 정규식>' | --self-test", file=sys.stderr)
        return 2
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import fz_readers   # 셸 진입점만 쓴다 — 함수만 import 하는 검사기는 울타리를 스스로 정한다
    try:
        text = fz_readers.outside_fences(open(argv[0], encoding="utf-8").read())
    except (OSError, UnicodeDecodeError) as exc:
        print(f"문서를 읽지 못했다 — {type(exc).__name__}: {argv[0]}", file=sys.stderr)
        return 2
    head = re.compile(rf"^#{{1,6}}[ \t]+(?:{argv[1]})[^\n]*$", re.M)
    found = head.findall(text)
    if len(found) != 1:
        print(f"제목이 하나가 아니다({len(found)}개): {argv[1]}", file=sys.stderr)
        return 1
    print(under(text, head).strip("\n"))
    return 0


def self_test() -> int:
    import contextlib
    import io
    import tempfile
    cells = (
        ("one", "# 문서\n\n## 가\n\n본문\n\n#### 작은 제목\n\n끝\n\n## 나\n\n밖\n", "가", 0, "본문\n\n#### 작은 제목\n\n끝\n"),
        ("deep-heading-stops-at-sibling", "### 위\n\n#### 가\n\n본문\n\n##### 아래\n\n끝\n\n#### 나\n\n밖\n", "가", 0, "본문\n\n##### 아래\n\n끝\n"),
        ("shallow-heading-keeps-children", "## 가\n\n본문\n\n### 아래\n\n끝\n\n# 나\n\n밖\n", "가", 0, "본문\n\n### 아래\n\n끝\n"),
        ("four-backtick-fence", "## 가\n\n````md\n```\n## 가\n```\n위장\n````\n\n참\n", "가", 0, "참\n"),   # 안쪽 세 백틱이 바깥 네 백틱을 닫지 않는다
        ("tab-heading", "##\t가\n\n참\n", "가", 0, "참\n"),
        ("fenced-heading-only", "```\n## 가\n```\n", "가", 1, ""),
        ("two-headings", "## 가\n\n하나\n\n## 가\n\n둘\n", "가", 1, ""),
        ("regex", "## Phase 0.5: 감지\n\n참\n", r"Phase 0\.5\b", 0, "참\n"),
    )
    failed = 0
    with tempfile.TemporaryDirectory(prefix="md-section-") as d:
        for name, body, head, want_rc, want in cells:
            path = os.path.join(d, name + ".md")
            open(path, "w", encoding="utf-8").write(body)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = main([path, head])
            got = re.sub(r"\A\n+", "", out.getvalue())
            ok = rc == want_rc and got == want
            failed += not ok
            print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f": rc={rc} {out.getvalue()!r}"))
        with contextlib.redirect_stderr(io.StringIO()):
            ok = main([os.path.join(d, "none.md"), "가"]) == 2
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  unreadable-exit2")
    print(f"self-test {len(cells) + 1 - failed}/{len(cells) + 1} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
