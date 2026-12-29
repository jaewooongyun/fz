# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 형제 모듈 import 에 이 파일의 디렉토리만 쓴다.
"""fz_readers_selftest.py — 공용 판독기 self-test(`fz_readers.py --self-test` 가 이 모듈을 싣는다).

⛔ A/B 계측기 지문(INSTRUMENTS) 밖이다 — fz_readers 는 계측기가 import 하므로 지문에 든다. 사례만 고친 변경이 instrument_sha 를
   바꾸지 않게 셀은 여기에 둔다(ab_ledger_selftest 와 같은 꼴). 판독 규칙을 여기에 두지 않는다.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fz_readers import *  # noqa: E402,F401,F403 — 셀은 공용 판독기의 공개 이름을 그대로 부른다


def _fm(body: str) -> str:
    return "---\n" + body + "\n---\n# 본문\n"


def c_fm_same_line_value():   # F-847 ④ — 빈 값 뒤 다음 줄 · 목록 줄은 값이 아니다
    d = frontmatter(_fm("class:\nexit_condition:\n  - 다음 줄\ntitle: 제목"))
    assert d == {"class": "", "exit_condition": "", "title": "제목"}, d


def c_fm_comment_rule():      # F-847 ④ — 주석은 값이 아니고, 값 안의 `#` 는 값이다
    d = frontmatter(_fm("class: # 메모\nfailure_class: a-b   # 설명\ntitle: 키 #해시 고침\nref: a#b\nx: 끝 #\ny: #TODO"))
    assert d == {"class": "", "failure_class": "a-b", "title": "키 #해시 고침", "ref": "a#b", "x": "끝", "y": ""}, d


def c_fm_quotes():            # F-847 ⑥ — 한 쌍의 따옴표를 벗긴다 · 따옴표 안의 `#` 는 값
    d = frontmatter(_fm('class: "obsolescence"\na: \'hole\'\nb: "x # y"  # 주석\nc: "열림\nd: 그"대로"\ne: "A" 와 "B"'))
    assert d == {"class": "obsolescence", "a": "hole", "b": "x # y", "c": '"열림', "d": '그"대로"', "e": '"A" 와 "B"'}, d
    d = frontmatter(_fm('x: "--deny \\"$W\\" 끝"\ny: \'it\'\'s\''))   # 이스케이프한 따옴표는 닫는 따옴표가 아니다
    assert d == {"x": '--deny \\"$W\\" 끝', "y": "it''s"}, d


def c_fm_block_end_col0():    # 끝은 열 0 의 `---` 만 — 들여쓴 `  ---` · `----` 는 끝이 아니다 · 안 닫히면 None
    d = frontmatter("---\na: 1\n  ---\nb: 2\n----\nc: 3\n---\n본문\n")
    assert d == {"a": "1", "b": "2", "c": "3"}, d
    assert frontmatter("---\na: 1\n본문\n") is None
    assert frontmatter("# 제목\n---\na: 1\n---\n") is None
    assert frontmatter("---\r\na: 1\r\n---\r\n") == {"a": "1"}


def c_fm_pairs_lineno_dup():  # 중복 키는 둘 다 · 줄 번호는 문서 기준
    p = frontmatter_pairs("---\nid: F-001\ntitle: t\nid: F-002\n---\n")
    assert p == [("id", "F-001", 2), ("title", "t", 3), ("id", "F-002", 4)], p
    assert frontmatter("---\nid: F-001\nid: F-002\n---\n")["id"] == "F-001"


def c_fm_body_split():        # 본문 = 닫는 줄 다음 — 본문 안 `---` 줄은 본문에 남는다
    assert frontmatter_body("---\na: 1\n---\n# H\n---\n끝") == "# H\n---\n끝"
    assert frontmatter_body("# H\n") == ""


def c_fm_close_offsets():     # 끼워 넣기 위치 = 닫는 줄 머리 · 본문 위치 = 다음 줄 머리(개행 없이 끝나도)
    t = "---\nid: x\n---\n본문"
    s, e = frontmatter_close(t)
    assert (t[s:s + 3], t[e:]) == ("---", "본문") and e == len(t) - len(frontmatter_body(t)), (s, e)
    assert frontmatter_close("---\nid: x\n---") == (10, 13) and frontmatter_close("---\nid: x\n") is None


def c_fence_indented_in_list():   # F-847 ③ — 목록 안 네 칸 넘게 들여 쓴 울타리
    t = "1. 예시\n\n     ```\n     | a | b |\n     ```\n| 진짜 | 행 |"
    assert outside_fences(t).split("\n") == ["1. 예시", "", "", "", "", "| 진짜 | 행 |"]


def c_fence_backtick_info_inline():   # F-847 ③ — 줄 첫머리 인라인 백틱 코드는 여는 줄이 아니다 · 물결표 정보 문자열엔 백틱 허용
    t = "```코드``` 로 시작하는 줄\n| 원장 | 행 |"
    assert fence_mask(t.split("\n")) == [False, False]
    assert fence_mask(["~~~ `info`", "안", "~~~"]) == [True, True, True]


def c_fence_closer_rule():    # 닫는 줄 = 같은 글자 · 같거나 긴 길이 · 뒤 공백뿐
    lines = ["````md", "```", "~~~", "```` 꼬리", "안", "`````  ", "밖"]
    assert fence_mask(lines) == [True] * 6 + [False], fence_mask(lines)
    assert unfenced_lines("a\n```\nb\n```\nc") == [(1, "a"), (5, "c")]


def c_fence_unclosed_masks_rest():
    assert fence_mask(["a", "~~~", "b", "c"]) == [False, True, True, True]


def c_f1054_indented_backtick_not_fence():   # F-1054 — 목록 밖 네 칸 들여쓴 백틱은 들여쓴 코드 · 열린 울타리 안 들여쓴 백틱은 닫지 않는다
    t = ["산출물", "", "    ```", "    인용한 한 줄", "", "## 검증 5", "- 판정 문장"]
    assert fence_mask(t) == [False] * 7, fence_mask(t)
    t = ["```", "    ```", "## 예시 제목", "| 예 | 시 |", "```", "밖"]
    assert fence_mask(t) == [True] * 5 + [False], fence_mask(t)
    assert fence_mask(["\t```", "x"]) == [False, False]   # 탭 = 네 칸


def c_f1054_list_fence_kept():   # F-1054 — 목록 항목 본문 칸에서 세 칸 안쪽 울타리는 울타리 · 항목이 끝나면 다시 0칸 기준
    t = ["- 항목", "  ```", "  ## 예시", "  ```", "밖"]
    assert fence_mask(t) == [False, True, True, True, False], fence_mask(t)
    t = ["1. 바깥", "   - 안쪽", "", "       ```", "       x", "       ```", "끝", "    ```", "y"]
    assert fence_mask(t) == [False, False, False, True, True, True, False, False, False], fence_mask(t)
    t = ["- 항목", "  ```", "  x", "```"]   # 닫는 줄은 연 자리보다 얕아도 닫는다(세 칸 안쪽 · 작성자 의도)
    assert fence_mask(t) == [False, True, True, True], fence_mask(t)


def c_f1054_line_count_preserved():   # F-1054 — 판독을 바꿔도 줄 수 · 줄 번호는 그대로다
    t = "a\n    ```\n- b\n  ```\n  c\n  ```\n```\n    ```\nd\n```\ne"
    assert len(outside_fences(t).split("\n")) == len(t.split("\n"))
    assert unfenced_lines(t) == [(1, "a"), (2, "    ```"), (3, "- b"), (11, "e")], unfenced_lines(t)


# 실제 대화록(2026-12 · 42세션)에서 잰 꼴의 키 구성 — 값은 합성
HUMAN_USER = {"type": "user", "origin": {"kind": "human"}, "promptId": "p1", "message": {"role": "user", "content": "고쳐줘"}}
HUMAN_QUEUED = {"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "human"}, "humanTurn": True,
                                                     "prompt": "<pasted_content id=\"1\">로그</pasted_content> 이것도", "commandMode": "prompt"}}
NOTIFY_USER = {"type": "user", "origin": {"kind": "task-notification", "producer": "session-task", "runId": "r1"},
               "message": {"role": "user", "content": "<task-notification>끝남</task-notification>"}}
NOTIFY_QUEUED = {"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "task-notification", "producer": "session-task"},
                                                      "prompt": "<task-notification>끝남</task-notification>"}}
PEER_USER = {"type": "user", "isMeta": True, "origin": {"kind": "peer", "from": "a1", "name": "general-purpose", "handback": True,
                                                         "body": "[Subagent hand-back] 보고"},
             "message": {"role": "user", "content": "[Subagent hand-back] 보고"}}
PEER_QUEUED = {"type": "attachment", "attachment": {"type": "queued_command", "isMeta": True, "origin": {"kind": "peer", "from": "a1"},
                                                    "prompt": "[Subagent hand-back] 보고"}}
PEER_NO_META = {"type": "user", "origin": {"kind": "peer", "from": "a1"}, "message": {"role": "user", "content": "보고"}}
COMPACT = {"type": "user", "isCompactSummary": True, "message": {"role": "user", "content": "This session is being continued…"}}


def c_human_origin_shapes():  # F-838 — 사람만 사람 · 작업 알림 · peer 는 하네스 · 압축 요약 제외
    assert human_prompt(HUMAN_USER) == ("고쳐줘", "고쳐줘")
    assert human_prompt(HUMAN_QUEUED)[1] == " 이것도"
    for ev in (NOTIFY_USER, NOTIFY_QUEUED, PEER_USER, PEER_QUEUED, PEER_NO_META, COMPACT):
        assert human_prompt(ev) is None, ev
    # humanTurn 은 보지 않는다 — origin 이 정한다(humanTurn 없는 human 은 사람 · humanTurn 이 붙은 비인간 origin 은 하네스)
    no_turn = {"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "human"}, "prompt": "끼어든 글"}}
    assert human_prompt(no_turn) == ("끼어든 글", "끼어든 글")
    odd = {"type": "attachment", "attachment": {"type": "queued_command", "origin": {"kind": "peer"}, "humanTurn": True, "prompt": "보고"}}
    assert human_prompt(odd) is None
    tr = {"type": "user", "origin": {"kind": "human"}, "message": {"content": [{"type": "tool_result", "content": "x"}]}}
    assert human_prompt(tr) is None
    assert human_prompt({"type": "user", "origin": {"kind": "human"}, "message": {"content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}]}}) == ("a\nb", "a\nb")


def c_human_typed_pasted_args():   # F-847 ⑤ — 붙여 넣은 블록을 명령 인자보다 먼저 걷는다
    quoted = "<pasted_content>예: <command-args>가짜</command-args></pasted_content> 진짜 글"
    assert typed_text(quoted) == " 진짜 글"
    inner = "<command-name>/fz</command-name><command-args>고쳐 <pasted_content>로그 낱말</pasted_content> 줘</command-args>"
    assert typed_text(inner) == "고쳐  줘"
    assert typed_text("<command-name>/clear</command-name><command-args></command-args>") == ""
    raw, typed = human_prompt({"type": "user", "origin": {"kind": "human"}, "message": {"content": "<command-name>/clear</command-name><command-args></command-args>"}})
    assert typed == "" and raw.startswith("<command-name>")   # 인자 없는 슬래시 명령도 사람 턴이다
    assert typed_text("<div> 왜 깨져") == "<div> 왜 깨져"          # 하네스 감싸개가 아닌 `<` 시작 글은 사람이 친 글
    assert typed_text('<pasted_content id="a">붙인 글</pasted_content id="a">\n\n이렇게 나왔어') == "\n\n이렇게 나왔어"   # 닫는 태그에도 id


def c_human_old_format_tag():   # origin 없는 꼴 — 하네스 감싸개는 빼고 사람 글 · 명령 · 목록 밖 `<` 시작 글은 남긴다
    old = lambda c: {"type": "user", "message": {"content": c}}   # noqa: E731
    assert human_prompt(old("<task-notification>x</task-notification>")) is None
    assert human_prompt(old("<system-reminder>x</system-reminder>")) is None
    assert human_prompt(old("평범한 글")) == ("평범한 글", "평범한 글")
    assert human_prompt(old("<command-name>/fz</command-name><command-args>가</command-args>"))[1] == "가"
    assert human_prompt(old("<pasted_content>p</pasted_content> 글"))[1] == " 글"
    assert human_prompt({"type": "attachment", "attachment": {"type": "queued_command", "prompt": "<task-notification>y</task-notification>"}}) is None
    for harness in ("<local-command-stdout>x</local-command-stdout>", "<local-command-stderr>x</local-command-stderr>",
                    '<teammate-message teammate_id="a">x</teammate-message>', "<bash-input>ls</bash-input>",
                    "<bash-stderr>e</bash-stderr>", "<command-message>m</command-message><command-name>/clear</command-name>"):
        assert human_prompt(old(harness)) is None, harness
    assert human_prompt(old("<task>검토해</task>")) == ("<task>검토해</task>", "<task>검토해</task>")   # headless 과제 프롬프트
    assert human_prompt({"type": "attachment", "attachment": {"type": "queued_command", "prompt": "<x>y</x>"}}) == ("<x>y</x>", "<x>y</x>")
    assert human_prompt(old("  ")) is None
    assert human_prompt(old("Base directory for this skill: /x\n\n# 스킬 본문")) is None


def c_squash_multiline_quoted():   # F-847 ① — 따옴표 · 백슬래시가 든 명령은 접지 않는다
    assert squash_command("echo   1\n\n  pwd ") == "echo 1\npwd"
    assert squash_command('echo "a\n   b"') == 'echo "a\n   b"'
    assert squash_command("a\\ \nb") == "a\\ \nb"
    assert squash_command("echo 1\npwd") != squash_command("echo 1 pwd")


def c_journal_order():   # F-847 ② — (key, agentId) 순서 짝
    assert journal_order([("started", "k1", "a"), ("result", "k1", "a")]) == (0, [])
    n, bad = journal_order([("started", "k1", "a"), ("result", "k2", "a")])
    assert n == 1 and len(bad) == 1, (n, bad)
    n, bad = journal_order([("result", "k1", "a"), ("started", "k1", "a")])
    assert n == 1 and len(bad) == 1
    assert journal_order([("started", "k", "a"), ("failed", "k", "a"), ("started", "k", "a")]) == (1, [])
    assert journal_order([("other", "k", "a")]) == (0, [])
    n, bad = journal_order([("started", ["k"], "a"), ("started", None, "a"), ("result", None, "a")])   # 손상 key — 예외 없이 결손
    assert n == 0 and len(bad) == 3, (n, bad)


def c_fm_folded():   # 스킬 · 에이전트 머리 — 이어진 줄 접기 · 주석 줄 · metadata 하위 칸 · 들여 쓴 --- 는 값 · 같은 키는 첫 값
    doc = ("---\nname: a\n# 머리 주석\ndescription: >-\n  첫 줄\n  # 값 안 글\n  ---\nallowed-tools: >-\n  Read,\n  Bash(x)\n"
           "tools: Read, Grep\n  # 들여 쓴 주석\nmetadata:\n  provides: p # 주석\n  needs: n\n    이어짐\nname: b\n  버림\n---\n본문\n")
    got = folded_frontmatter(doc)
    assert got == ({"name": "a", "description": ">- 첫 줄 # 값 안 글 ---", "allowed-tools": ">- Read, Bash(x)", "tools": "Read, Grep",
                    "metadata": ""}, {"provides": "p", "needs": "n 이어짐"}), got
    assert folded_frontmatter("---\nname: a\n") is None and folded_frontmatter("본문\n") is None


def c_fm_value_written_blank():   # 적은 값 · 빈 값 — migrate(적은 칸 보존) · hygiene(출구 빈 값)가 같이 쓴다
    assert [value_written(x) for x in ('""', "''  # c", "x", "", "  ", "# TODO")] == [True, True, True, False, False, False]
    assert [value_blank(x) for x in (None, "", "   ", "x")] == [True, True, True, False]
    assert value_blank(field_value('"   "')) and not value_blank(field_value('" x "'))


def c_md_table():   # 인라인 코드 안 `|` · `\\|` 는 칸 경계가 아니다 · 구분선 없는 `|` 줄은 표가 아니다 · 표 두 개가 섞이지 않는다
    assert md_cells(r"| `a|b` | x \| y |  |") == ["`a|b`", "x | y", ""], md_cells(r"| `a|b` | x \| y |  |")
    got = md_tables(list(enumerate(["| 홑 줄 |", "", "| A | B |", "|---|:-:|", "| 1 | `x|y` |", "글", "| C |", "|---|", "| 2 |", "| - |", "| 3 |"], 1)))
    assert got == [(["A", "B"], [(5, ["1", "`x|y`"])]), (["C"], [(9, ["2"]), (10, ["-"]), (11, ["3"])])], got   # 본문의 `| - |` 는 빈 칸이지 새 구분선이 아니다


def c_f1063_answer_of():      # F-1063 — 잘린 키(앞 239자 + …) · 전문 · header 로 찾고, 다른 질문의 잘린 키 · 두 키가 맞는 꼴은 None
    q = "가" * 321
    assert answer_of({q[:239] + "…": "진행"}, q, "Phase 4") == "진행"
    assert answer_of({q: "진행", q[:239] + "…": "중단"}, q) == "진행" and answer_of({"Phase 4": "진행"}, q, "Phase 4") == "진행"
    assert answer_of({"Phase 4": "중단", q[:239] + "…": "진행"}, q, "Phase 4") == "진행"   # 두 키가 다 있으면 이 질문의 토막이 먼저다 — fz-guard 와 같은 순서
    assert answer_of({"다른 질문…": "진행"}, q, "Phase 4") is None and answer_of({q[:200]: "진행"}, q) is None
    assert answer_of({q[:239] + "…": "a", q[:100] + "…": "b"}, q) is None and answer_of({"…": "a"}, q) is None


def c_f1275_cost_complaint():   # F-1275 — 비용 · 필요성 불평은 센다 · 화면 · 문구 얘기와 기록 지시문은 세지 않는다
    yes = ("겨우 이거하는데 왜이렇게 오래걸린거야?", "너무 오래 기다리는데", "몇시간을 검증하는거야", "왜 이렇게 수시로 체크해",
           "필요없는 테스트 같아", "굳이 검사를 할 필요없지 않아?", "작업 전과 후가 별 차이가 없는데", "토큰 낭비가 심해")
    no = ("오래된 가이드는 지워줘", "오래 걸리는 단계는 예상 시간을 알린다", "왜 이렇게 작성했는지 설명해줘", "설명 문구는 필요없어",
          "가로와 세로는 별차이 없어", "실수, 홀, 오래 걸린 병목은 기록해줘", "")
    got = ([t for t in yes if not cost_complaint(t)], [t for t in no if cost_complaint(t)])
    assert got == ([], []), got


def c_state_line():   # 상태 줄 — 읽는 스크립트 셋(근거 검사 · 심볼 도구 점검 · 도구 알림)이 같은 값을 본다
    tail = " · context7 목록✗ · sc 목록✓ · seq 목록✗ · 스택 스킬 a:b, c — 빠지는 단계: 문서 조회"
    got = read_state("Serena: active /r x @abc1234 (languages: go, python)" + tail + "\n")
    assert (got["serena"]["root"], got["serena"]["sha"], got["serena"]["langs"], got["serena"]["reason"]) == ("/r x", "abc1234", "go, python", None), got
    assert got["marks"] == {"context7": "✗", "sc": "✓", "seq": "✗"} and (got["stack"], got["steps"], got["unused"], got["whole"]) == ("a:b, c", "문서 조회", set(), True), got
    off = read_state("[Serena 미사용 — 비 git [작업] 폴더] · context7 목록✓ · sc 목록✓ · seq 목록✓ · 스택 스킬 없음")
    assert (off["serena"]["reason"], off["stack"], off["steps"], off["whole"]) == ("비 git [작업] 폴더", "없음", "", True), off
    mix = read_state("[Serena 미사용 — x]" + tail + " · seq 안 씀 · 검사 건너뜀 · Serena 안 씀")   # 다른 글과 섞어 적어도 쓰지 않는 칸을 가른다
    assert (mix["steps"], mix["unused"], mix["whole"]) == ("문서 조회 · 검사 건너뜀", {"seq", "serena"}, True), mix
    for said in ("seq 안 씀 — 대체: 공식 문서", "seq 안 씀(분해할 일이 없다)", "seq 안 씀, sc 안 씀"):
        got = read_state("[Serena 미사용 — x]" + tail + " · " + said)
        assert (got["steps"], "seq" in got["unused"]) == ("문서 조회", True), got
    assert not read_state("[Serena 미사용 — x]" + tail + " · disc 안 씀")["unused"]
    assert read_state("[선택 도구] Serena 목록✗" + tail)["serena"]["listed"] == "✗"
    old = read_state("[Serena 미사용 — x] · 스택 스킬 a")   # 꼬리가 옛 꼴이어도 읽을 수 있는 부분은 읽는다
    assert (old["serena"]["reason"], old["marks"], old["stack"], old["whole"]) == ("x", None, "a", False), old
    assert not read_state("[Serena 미사용 — x" + tail + "]")["whole"] and not read_state("[Serena 미사용 — x]" + tail.replace(" — 빠", " · 덧붙임 — 빠"))["whole"]
    assert read_state("아무 글") == {"serena": None, "marks": None, "stack": None, "unused": set(), "steps": "", "whole": False}


def c_first_n_short():        # n 이하는 그냥 이은 것과 같다
    assert [first_n(list("abc")[:k], 3) for k in range(4)] == ["", "a", "a, b", "a, b, c"]


def c_first_n_over():         # 넘치면 뺀 수를 적는다 — gate_check 의 사본도 같은 답이다
    import gate_check
    got = {f(x, 3, " · ") for f in (first_n, gate_check.first_n) for x in (list("abcde"), dict.fromkeys("abcde"), iter("abcde"))}
    assert got == {"a · b · c …외 2건"}, got


def c_runtime_carries_no_cells():   # 셀은 이 모듈에만 — fz_readers 는 A/B 계측기 지문(INSTRUMENTS)에 들므로 사례를 싣지 않는다
    import fz_readers
    carried = [n for n in dir(fz_readers) if n in ("CELLS", "self_test") or n.startswith("c_")]
    assert not carried, carried


CELLS = (("fm-same-line-value", c_fm_same_line_value), ("fm-comment-rule", c_fm_comment_rule), ("fm-quotes", c_fm_quotes),
         ("fm-block-end-col0", c_fm_block_end_col0), ("fm-pairs-lineno-dup", c_fm_pairs_lineno_dup),
         ("fm-body-split", c_fm_body_split), ("fm-close-offsets", c_fm_close_offsets),
         ("fence-indented-in-list", c_fence_indented_in_list),
         ("fence-backtick-info-inline", c_fence_backtick_info_inline), ("fence-closer-rule", c_fence_closer_rule),
         ("fence-unclosed-masks-rest", c_fence_unclosed_masks_rest), ("f1054-indented-backtick-not-fence", c_f1054_indented_backtick_not_fence),
         ("f1054-list-fence-kept", c_f1054_list_fence_kept), ("f1054-line-count-preserved", c_f1054_line_count_preserved),
         ("human-origin-shapes", c_human_origin_shapes),
         ("human-typed-pasted-args", c_human_typed_pasted_args), ("human-old-format-tag", c_human_old_format_tag),
         ("squash-multiline-quoted", c_squash_multiline_quoted), ("journal-order", c_journal_order),
         ("fm-folded", c_fm_folded), ("fm-value-written-blank", c_fm_value_written_blank),
         ("md-table", c_md_table), ("f1063-answer-of", c_f1063_answer_of), ("f1275-cost-complaint", c_f1275_cost_complaint),
         ("state-line", c_state_line), ("first-n-short", c_first_n_short), ("first-n-over", c_first_n_over),
         ("runtime-carries-no-cells", c_runtime_carries_no_cells))


def self_test() -> int:
    """셀마다 `  ok   <이름>` · 실패는 `  FAIL <이름>: <사유>` · 끝에 `self-test N/M passed`."""
    failed = 0
    for name, fn in CELLS:
        try:
            fn()
            print(f"  ok   {name}")
        except AssertionError as exc:
            failed += 1
            print(f"  FAIL {name}: {exc}")
        except Exception as exc:  # noqa: BLE001 — 셀 하나가 터져도 뒤 셀을 돌리고 그 셀은 실패로 센다
            failed += 1
            print(f"  FAIL {name}: ⛔ 예외 {type(exc).__name__}: {exc}")
    print(f"self-test {len(CELLS) - failed}/{len(CELLS)} passed")
    return 1 if failed else 0
