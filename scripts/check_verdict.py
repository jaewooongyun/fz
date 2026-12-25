#!/usr/bin/env python3
"""check verdict contract 판정 — GPT check(리뷰 모드 자유 서식) 출력 → pass · warn · fail · unrun (F-581).

  fail   `[P0]` · `[P1]` 머리, 또는 한 줄에 severity 와 critical · major
  warn   `[P2]` · `[P3]` 머리, 또는 한 줄에 severity 와 minor · suggestion
  pass   위가 하나도 없고, 지적이 없다는 문장이 있을 때만
  unrun  그 밖 — 파일 없음 · 빈 파일 · 판정 신호가 없는 본문. 못 읽은 출력을 지적 0 으로 읽지 않는다(호출자는 본문을 읽는다)
severity 낱말만 보던 옛 판정 grep 은 리뷰 모드의 `[P2]` 머리를 보지 못해 지적 6건이 든 출력을 pass 로 읽었다(F-581).

사용: check_verdict.py FILE   (stdout 한 줄 = verdict — 호출자는 이 글자로 분기한다 · exit 0 · 사용법 오류만 exit 2)
      check_verdict.py --self-test
"""
# lint:no-root-anchor — 판정할 파일은 인자로 받는다(플러그인 루트를 추론하지 않는다)
from __future__ import annotations

import pathlib
import re
import sys
import tempfile

P_TAG = re.compile(r"(?m)^\s*(?:[-*]\s+|\d+\.\s+)?(?:\*\*)?\[P([0-3])\]")   # 지적 머리 자리만 — 요약 · 설명 속 `[P0]` 언급은 지적이 아니다
SEV_FAIL = re.compile(r"severity.*\b(critical|major)\b", re.I)
SEV_WARN = re.compile(r"severity.*\b(minor|suggestion)\b", re.I)
# 한국어 부재 문장의 끝맺음 — 뒤에 한글이 이어지면(`없는지` · `없음을` · `않았는지` · `없다면`) 미확인 · 조건 문장이라 세지 않는다
_KO_END = r"(?:발견하지 못(?:했습니다|했다|함)|발견되지 않(?:았습니다|았다|음|습니다|는다)|없(?:습니다|다(?![고면는])|음))(?![가-힣])"
# 영어 부재 문장은 `no` 와 명사 사이 허용 형용사 두 개까지(F-825 — 리뷰 모드의 'No actionable defects were found') · 목록 밖 낱말('no way to verify issues')은 세지 않는다
_EN_ADJ = r"(?:(?:actionable|discrete|new|additional|further|remaining|outstanding|significant|blocking|material|substantive|obvious|correctness|other)[ ,]+(?:(?:or|and) )?){0,2}"
# 명사와 같은 절(쉼표 · 쌍반점 · 쌍점 · 괄호 · 줄표 · 마침표 앞까지)의 동사가 '확인하지 못했다' 쪽이면('No regressions could yet be ruled out' · 'No regressions
#   or issues were tested') 부재 문장이 아니다(F-1286). 찾았다는 동사 · 다른 주어를 여는 말(_EN_ELSE)이 먼저 오면('were found in the files that were tested')
#   그 뒤는 보지 않는다. 'could … be' 는 나열의 쉼표를 넘어 본다('No regressions, crashes, or defects could be ruled out')
_EN_ELSE = r"\b(?:found|identified|detected|observed|that|which|after|once|because|since|but|though|although|however|and (?:all|every|each|the))\b"
_EN_DONE = r"(?:checked|tested|verified|ruled out|excluded|evaluated|reviewed|assessed|examined)\b"
_EN_UNCHECKED = (rf"(?! {_EN_DONE}|(?:(?!{_EN_ELSE})[^.,;:()—–\n])*\b(?:are|were|be|been) (?:\w+ ){{0,3}}{_EN_DONE}"
                 rf"|(?:(?!{_EN_ELSE})[^.;:()—–\n])*\bcould (?:\w+ ){{0,2}}be (?:\w+ ){{0,3}}{_EN_DONE})")
NO_FINDINGS = re.compile(rf"\bno {_EN_ADJ}(?:issues|findings|problems|defects|regressions)\b{_EN_UNCHECKED}|\bdid(?: not|n't) find\b|\bnothing to (?:report|flag)\b"
                         rf"|지적(?:이|할 것이|사항이)? {_KO_END}|문제(?:가|를)? {_KO_END}|발견(?:된|한) (?:문제|이슈|지적)(?:가|이|는)? {_KO_END}"
                         rf"|(?:결함|회귀|이슈)(?:은|는|이|가)? {_KO_END}", re.I)
# ⛔ F-625 — 한국어 부재 문장(지적 · 문제 · 발견된 문제 · 결함 · 회귀 · 이슈)은 끝맺는 꼴(_KO_END)만 센다('발견하지 못했습니다|했다|함' · '발견되지 않았습니다|았다|음|습니다|는다' · '없습니다|없다|없음' — 뒤에 한글이 이어지면 아니다). '결함이 없는지 확인하지 못했다' 같은
#    미확인 · 조건 · 인용 문장('… 확인하지 못했다' · '없다고 보기 어렵다' · '없다면')은 pass 가 아니다. 지적 머리 · severity 가 있으면 verdict() 가 먼저 fail · warn 으로 끝낸다(부재 문장이 이기지 않는다)


def verdict(text) -> str:
    if not isinstance(text, str) or not text.strip():
        return "unrun"
    tags = {int(m.group(1)) for m in P_TAG.finditer(text)}
    if tags & {0, 1} or any(SEV_FAIL.search(ln) for ln in text.splitlines()):
        return "fail"
    if tags & {2, 3} or any(SEV_WARN.search(ln) for ln in text.splitlines()):
        return "warn"
    return "pass" if NO_FINDINGS.search(text) else "unrun"


def judge_file(path) -> str:
    try:
        return verdict(pathlib.Path(path).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return "unrun"


def self_test() -> int:
    res = []

    def case(name, ok, got=""):
        res.append(bool(ok))
        print(f"PASS {name}" if ok else f"FAIL {name} — {got}")

    p2 = "".join(f"- [P2] 제목 {i} — scripts/a.py:{i}\n  설명\n" for i in range(6))   # F-581 원사건 꼴(지적 6 · severity 낱말 0)
    got = [verdict(p2), verdict("- [P1] 막는 지적 — a.py:1\n" + p2), verdict("issue: x\nseverity: major\n"),
           verdict("severity: suggestion\n")]
    case("r3-f581-p-tags-not-pass — 리뷰 모드 [P0]~[P3] 머리를 센다([P0] · [P1] = fail · [P2] · [P3] = warn) · severity 낱말 판정은 그대로",
         got == ["warn", "fail", "fail", "warn"], got)
    with tempfile.TemporaryDirectory() as t:
        empty = pathlib.Path(t) / "e.md"
        empty.write_text("", encoding="utf-8")
        got = [judge_file(pathlib.Path(t) / "none.md"), judge_file(empty), verdict("The change looks reasonable overall.\n"),
               verdict("No issues found.\n"), verdict("검토 결과 지적할 것이 없습니다.\n")]
    case("r3-f581-unreadable-unrun — 파일 없음 · 빈 파일 · 판정 신호 없는 본문은 unrun(지적 0 으로 읽지 않는다) · 지적 없음 문장만 pass",
         got == ["unrun", "unrun", "unrun", "pass", "pass"], got)
    got = [verdict("No findings. No [P0] or [P1] issues were found.\n"), verdict("Summary: no [P0] or [P1].\n- [P2] 제목 — a.py:1\n"),
           verdict("1. [P1] 제목 — a.py:1\n"), verdict("- **[P0]** 제목 — a.py:1\n"), verdict("  - [P3] 제목\n")]
    case("r3-f581-p-tag-header-only — [P0]~[P3] 는 지적 머리 자리(줄머리 · 목록 표지 뒤)만 센다 · 요약 · 설명 속 언급은 지적이 아니다(GPT check r7 P2)",
         got == ["pass", "warn", "fail", "fail", "warn"], got)
    ko = "관련 레이아웃과 호출 경로에서 새로 도입된 결함은 발견하지 못했습니다.\n"
    got = [verdict(ko), verdict("수정이 필요한 명확한 회귀는 발견하지 못했습니다.\n"), verdict("확인된 회귀는 없습니다.\n"),
           verdict("- [P2] 제목 — a.py:1\n" + ko), verdict("issue: x\nseverity: major\n" + ko),
           verdict("결함이 없는지는 확인하지 못했습니다.\n"), verdict("결함을 발견했습니다.\n"), verdict("결함이 없다고 보기 어렵습니다.\n"),
           verdict("회귀가 없다면 병합한다.\n"),
           verdict("결함이 없음을 확인하지 못했습니다.\n"), verdict("결함 없음.\n"),
           verdict("회귀가 발견되지 않았는지는 확인하지 못했습니다.\n"), verdict("결함은 발견하지 못했는지 다시 본다.\n"), verdict("회귀가 발견되지 않았다.\n"),
           verdict("문제가 없는지 확인하지 못했습니다.\n"), verdict("지적할 것이 없는지는 모른다.\n"), verdict("지적 없음.\n"), verdict("발견된 문제가 없습니다.\n")]
    case("f625-korean-absence-narrow — '결함 · 회귀 · 이슈' 부재 문장은 pass · [P2] · severity major 와 함께면 warn · fail 이 이긴다 · 미확인 · 발견 문장은 pass 아님",
         got == ["pass", "pass", "pass", "warn", "fail", "unrun", "unrun", "unrun", "unrun", "unrun", "pass", "unrun", "unrun", "pass", "unrun", "unrun", "pass", "pass"], got)
    en = "No actionable defects were found in the staged, unstaged, or untracked changes.\n"
    got = [verdict(en), verdict("No actionable issues were found.\n"), verdict("No defects were found in the staged, unstaged, or untracked changes.\n"),
           verdict("- [P2] Title — a.swift:1\nNo actionable defects were found.\n"), verdict("No new or additional issues were found.\n"),
           verdict("There is no way to verify issues in this diff.\n"), verdict("No confidence that defects were fixed.\n")]
    case("f825-english-absence-adjective — 'no' 와 명사 사이 허용 형용사 두 개까지는 pass · [P2] 와 함께면 warn · 목록 밖 낱말은 unrun",
         got == ["pass", "pass", "pass", "warn", "pass", "unrun", "unrun"], got)
    got = [verdict("No regressions were found in static review.\n"), verdict("No issues were found in static review.\n"),
           verdict("- [P1] Title — a.py:1\nNo other regressions were found.\n"), verdict("No regression tests were run.\n"),
           verdict("No regressions could be ruled out.\n"), verdict("No regressions were tested in this pass.\n")]
    case("f1286-english-regressions — 'No regressions were found' 는 pass · [P1] 과 함께면 fail · 시험을 돌리지 않았다 · 배제하지 못했다는 문장은 unrun",
         got == ["pass", "pass", "fail", "unrun", "unrun", "unrun"], got)
    # 식의 조건마다 문장 하나 — 조건을 하나 지우면 그 문장의 답이 바뀐다(F-1298)
    unchecked = ["No regressions tested.", "No regressions could yet be ruled out.", "No regressions or issues were ruled out.", "No regressions are ruled out by this review.",
                 "No defects have been fully verified.", "No defects have been fully and independently checked.",
                 "No regressions, crashes, or defects could be ruled out.", "No regressions, crashes, or defects could not yet be ruled out.",
                 *(f"No regressions could be {w}." for w in ("checked", "tested", "verified", "ruled out", "excluded", "evaluated", "reviewed", "assessed", "examined"))]
    absent = ["No issues, all changed paths were tested.", "No issues; all changed paths were tested.", "No issues. All changed paths were tested.", 
              "No issues\nAll changed paths were tested.", "No findings (all 12 files were checked).", "No issues — all changed paths were tested.", "No issues: all paths were tested.",
              "No issues in the changed files that were tested.", "No issues remain after the previously reported ones were verified as fixed.", "No issues and all changed paths were tested.",
              "No issues, but one old race could not be ruled out.", *(f"No issues were {w} in the files that were tested." for w in ("found", "identified", "detected", "observed"))]
    got = [t for t in unchecked if verdict(t + "\n") != "unrun"] + [t for t in absent if verdict(t + "\n") != "pass"]
    case("f1286-english-unchecked-clause — 같은 절의 동사가 확인 · 배제 쪽이면 unrun(낱말마다) · 찾지 못했다는 문장 뒤 다른 절의 '시험했다' 는 pass 를 막지 않는다", not got, got)
    print(f"self-test {sum(res)}/{len(res)} passed (check_verdict)")
    return 0 if all(res) else 1


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv == ["--self-test"]:
        return self_test()
    if len(argv) != 1:
        print(__doc__.strip().splitlines()[-2].strip())
        return 2
    print(judge_file(argv[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
