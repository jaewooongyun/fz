#!/usr/bin/env python3
# fz-readers: waived human=9 — `origin` 은 리뷰 이슈의 출처 칸(regression · pre-existing)이다 — 대화록의 사람 글 판별이 아니다
# diff-parse: not-a-diff — 줄 앵커는 scripts/diff_anchors.py 가 계산한다. 이 파일은 diff 줄을 직접 읽지 않고,
#   self-test 의 합성 diff 는 그 스크립트에 넘기는 입력일 뿐이다.
"""리뷰 산출물 단일 출처 렌더러 (S20b) — review JSON 하나에서 review-report.md · pr-comments.md · 게시 payload 를 만든다.

Lead 는 판정과 문장만 JSON 에 쓴다. 두 문서와 payload 를 따로 쓰면 같은 이슈를 세 번 옮겨 적게 되고(peer-review 호출당 Bash 인자의
31.5% — review-report 18.1% · pr-comments 13.4%), 셋이 어긋나도 아무도 모른다. 줄 앵커는 diff_anchors.py 로만 계산한다 —
인라인 python 으로 다시 짜지 않는다. 게시 규칙의 정본은 `modules/peer-review-inline-anchoring.md` 이고 여기서 옮긴 것은 이렇다.

  payload     top-level body = review-report.md 전문(큐레이션 리포트의 기존 스레드 대비 독립 발견 절만 뺀다) · 다중 라인은 start_line·start_side·line·side 넷 · 단일 줄은 line·side 만
  구간 선택    겹치는 hunk 가 여럿이면 고르지 않는다 — site 에 pick(diff_anchors 후보 번호, 0부터)이 없으면 거부한다
  앵커 불가    diff 밖 지점은 같은 코멘트 본문에 `path:start-end` 와 함께 인용한다. 인라인 자리가 하나도 없는 이슈는
              body(리포트 전문)에만 남고 미리보기의 reportOnly 에 적힌다
  다지점      지점 3개 이상은 [k/N] 으로 나눠 각 지점에 단다(순서 = sites 순서 = Lead 가 정한 인과 순서). 앵커 불가 조각은
              같은 이슈의 첫 인라인 조각에 인용한다. 2개면 나누지 않고 한 코멘트에서 다른 지점을 가리킨다
  확인 게이트  (a) event ≠ COMMENT (b) 앵커 불가 지점 (c) Lead 가 구간을 골랐다 — render-preview.json 의 reasons.
              게시와 사용자 승인은 Lead 절차 그대로다

입력 (review JSON)
  필수  verdict(최종 판정 문장) · issues(배열 — 0건도 유효)
  선택  pr{number, headSha} · event(COMMENT · REQUEST_CHANGES · APPROVE, 기본 COMMENT) · matrix(Confidence Matrix 마크다운 — Votes 2/2 행이
        candidates 병합본 귀속 both 가 아니면 stderr WARN · F-915) ·
        severityNote(보정 근거) · strengths(배열)
  issue 필수 id · severity(critical · major · minor · suggestion) · what(WHY 포함) · sites
        선택 origin · confidence · foundBy · suggestion · comment(PR 코멘트 톤 — 없으면 what + suggestion)
  site  필수 path · start · end   선택 side(RIGHT · LEFT, 기본 RIGHT) · pick · note(조각 설명) · quote(diff 밖일 때 인용할 코드) ·
        expect(그 줄에 있어야 할 코드 조각 — ⛔ payload 를 만들 때 인라인 코멘트 **전건**에 필수 · F-069 아래)
  issue 선택 axis(발견 축 — code_quality · structure · correctness · runtime_safety · direction · other)
  review 선택 costLog(review.json 폴더 기준 cost-log.json 상대 경로 — `## 실측 비용` 절 · 파일이 없으면 UNRUN)
        cost-log.json 에서 읽는 키(형식의 정본은 여기다): tier.selected · tokens.total · tokens.method · duration_ms · phases_ms(구간별 ms) ·
        issues.{critical · major · minor · suggestion}
        ⚠️ 지금은 플러그인의 어느 단계도 cost-log.json 을 만들지 않는다 — 렌더러는 파일이 있을 때만 읽는다
  판정 한계(round 2 S9 — 키가 없으면 옛 바이트 그대로)
    issue 선택 alternatives[{label, description, pros?, cons?}] · recommended(그 label 중 하나) — 외부 렌즈(GPT)가 낸 대안을 **원문**
              그대로 옮긴다(F-115 — 자기 말로 요약하면 추천 해법이 사라졌다). recommended 가 label 에 없으면 입력 불가(재서술 차단)
    review 선택 axisCoverage — review_merge.py 병합 행({axis, status, claude[], gpt[]}) 또는 {axis, status, note} · `## 축 판정` 표.
              gap 은 '판정 안 함'으로 그린다 — 위반 없음(none)과 섞지 않는다(F-514 · F-559)
              unverifiedPremises[{claim, why?, howToMeasure?, affects?: string[], lens?}] — 렌즈의 재지 않은 전제 · `## 재지 않은 전제`(F-448) ·
              affects 가 배열이 아니면(문자열 포함) 입력 불가(F-584 — 문자열은 글자로 쪼개져 렌더됐다)
              dismissed[{id, what, reason}] — Lead 가 판단으로 뺀 관찰 · `## Lead 기각 — 의도 확인 후보` · synthesized-issues.json 에
              disposition exclude + disposition_reason(F-517 — 기각이 산출물에 흔적 없이 사라졌다). 큐레이션 excluded 의 reason 도 같은 칸에 싣는다
    판정 줄    축 행이 있으면(review.json 이든 아래 병합본이든) 판정 바로 아래 `결함 N · 제안 K · 판정 안 한 축 M (축 이름)` — N = kind bug
              (kind 가 없으면 severity suggestion 밖) · K = kind structure · quality(kind 가 없으면 severity suggestion) · 의도 질문은 둘 다 밖(F-797) ·
              M = status 가 gap(모르는 값 포함)이거나 한 모델이라도 gap 인 축 행 수(F-763 — '결함 0' 이 전 축 통과로 읽혔다)
    issue 선택 crossModel{verdict, note, disposition?, source?} — 이슈 아래 `**교차 모델 판정**` 한 줄(F-764 · 칸 계약 정본은 check_comment_worthy.py)
  작업 폴더 입력(C-9 — 작업 폴더 = review.json 폴더 · 큐레이션 여부 무관 · `--no-curate` 렌더도 같다)
    공통 입력 단계 — 렌더 전에 · 거부면 exit 1 · 파일 0(공용 판정은 review_brief.py — 검사기 · 정문 슬롯 검사와 같은 함수)
      판정 한계 보존  limits_preserved — review.json 에 axisCoverage · unverifiedPremises 키가 있으면 병합본 행을 빠짐없이(빈 배열 · 일부 누락 = 거부 · REV2-007)
      브리프 결속     brief_status(작업 폴더, tier.txt) — 목표 절이 있거나 Tier ≥ 2 면 evidence/brief-check.json ok · 해시 일치 · Tier ≥ 2 면
                     intent_echo_ok(workflow-result.json inputEcho) 도. tier.txt 가 없거나 못 읽으면 판정 불가(exit 2 — 큐레이션 여부 무관)
    병합본(F-763 · ISSUE-007)  candidates 가 가리키는 JSON 중 `groups` 키가 있는 것만 — 목록 밖에 남은 옛 merged*.json 은 보지 않는다.
              review.json 에 axisCoverage · unverifiedPremises 키가 없으면 그 행으로 `## 축 판정` · `## 재지 않은 전제` 를 그린다(키가 있으면 review 행)
    evidence/ci-status.md       있으면 첫 줄을 판정 머리에 그대로(F-766 · ci_status.py 가 쓴다)
    evidence/skipped.md         review.json 에 testRun 이 없고 `- test-run: <사유>` 가 있으면 그 사유를 판정 머리에(F-1439 · 게시 body 에는 싣지 않는다)
    evidence/brief-check.json   stale 이 있으면 `## 목표 구조 노트` 에 낡은 닻 줄(G5) — 브리프가 필수이고 결속이 맞을 때만 읽는다
    ⛔ 축 행 · 병합본 축 · 전제 · 목표 절 · ci · brief 파일이 없고 tier.txt 가 0/1 이면 출력은 이 입력들이 생기기 전과 바이트 같다

게시 글의 홈 폴더 경로(F-1441) — payload 의 body · 인라인 코멘트에 지금 사용자의 홈이나 `/Users/<이름>` 꼴이 있으면 거부(exit 1 · 찾은 경로는 다시
  찍지 않는다). `/home/<이름>` 은 앱의 화면 주소에 흔해 지금 사용자의 홈일 때만 본다. `--no-render` 로 손으로 쓴 글은 이 검사를 지나지 않는다.
게시 대상 줄 검증(Gate 4.5 · F-069) — payload 를 만들면(pr.headSha) 앵커가 붙는 코멘트 **전건**(minor · suggestion 포함)의 site 에
  expect 가 있어야 하고, 그 문구가 앵커 구간의 diff 줄 중 하나에 들어 있어야 한다. 앵커 가능 판정은 줄이 hunk 안인지만 본다 —
  엉뚱한 줄도 hunk 안이면 anchorable 이다. 없거나 어긋나면 거부(exit 1).
파생 산출물(F-201) — out-dir 에 synthesized-issues.json 이 있으면 렌더한 판정으로 disposition(include · question · exclude:<코드> · exclude)과
  최종 severity 를 다시 쓴다(바뀐 값의 처음 값은 `*_initial` 로 보존) · review-index.md 의 렌더 블록(`<!-- fz-render:begin -->`)을
  다시 쓴다(대상 head · 판정 · 이슈 목록 — 인덱스 파일이 있을 때만 · 렌더러가 새로 만들지 않는다). 재평가로 review.json 을 고치고
  다시 렌더하면 넷이 함께 바뀐다.

모드
  --review FILE --diff FILE --out-dir DIR   review-report.md · pr-comments.md · render-preview.json · payload.json(pr.headSha 가 있을 때만)
  --head-sha SHA   게시 직전 다시 읽은 대상 head(`gh pr view N --json headRefOid`) — review 의 pr.headSha · target.sha 와 다르면
              거부(exit 1 · F-068 — 리뷰 중 force-push 로 대상이 바뀌면 이미 무효인 코멘트를 게시한다)
  --lang ko   리포트 산문(verdict · what · suggestion · comment · strengths · severityNote)의 한글 비율이 30% 밖이면 거부(F-020)
  --example   위 형식의 최소 review JSON 을 stdout 으로 — Lead 가 형식을 이 코드에서 다시 읽지 않게 한다(self-test example-roundtrip 이
              같은 객체를 검증 · 렌더한다)
  --require-curation   `excluded` 키가 없는 review 를 거부한다(exit 1) — fz-peer-review 기본 경로(Curate)가 이 플래그로 렌더한다.
              `--no-curate` 일 때만 뺀다 · fz-review `--render` 같은 옛 직접 렌더는 플래그 없이 그대로다
  --example-curated-dir DIR   큐레이션한 묶음 예시(review.json · merged.json · synthesized-issues.json)를 DIR 에 쓴다 — GPT 전용 후보 포함

큐레이션(review 에 `excluded` 키가 있을 때) — 렌더 **전에** scripts/check_comment_worthy.py 의 계약을 돌린다. 위반이면 exit 1 · 판정 불가면 2 ·
  둘 다 파일을 쓰지 않는다. 통과하면 리포트는 ① 이번 PR 버그 ② 구조·품질 제안(non-blocking) ③ 의도 확인 질문 → ④ 참고(E4) → 제외 후보 표(표 아래 접기에
  E8 refute — reason 과 같은 글은 빼고 · F-903) → 기존 스레드 대조 줄 → 기존 스레드 대비 독립 발견 표 → 답글 초안(E5 reply) 순이고, pr-comments.md 끝에 답글 초안을 붙인다(payload 밖 — 기존 스레드 답글은 따로 단다).
  독립 발견 표(F-643): review.json 폴더의 curate/existing-threads.json(없으면 옛 자리 · status ok) diff 줄 스레드(첫 코멘트 · line 이 없으면 original_line)마다
  merged-prethread.json(review_merge.py 가 스레드를 읽기 전 첫 병합본으로 고정)에서 Curate 가 E5(duplicateOf = 그 스레드)로 적은 후보를 찾아
  `사전 후보 id | 관찰 id | 근접만 id | 없음`(근접만 = 같은 path ±3줄이지만 E5 짝이 없다 · 독립 발견으로 세지 않는다 · F-776)
  (관찰 = observation 표시 후보 · Lead 가 후보 전에 기각한 것)과 집계 줄을 그린다. 스레드 0개 · 스레드를 못 읽음이면 절이 없다 ·
  병합본이 없거나 읽지 못하면 '셀 수 없음' 한 줄이다(없음 행으로 그리지 않는다). 이 절은 리포트에만 있고 payload.body 에서는 빠진다(내부 측정 — 게시하지 않는다)
  추가 키: target{kind, ref, sha}(gather 의 target.json) · candidates(후보 원본 상대 경로) · issue.kind · evidence · repro · measure · refute · covers ·
  distinctFrom · premiseCheck · citeExpect · gptPass(independent · none) · excluded[{id, what, code E1~E8, reason, covers?, duplicateOf?, reply?, refute?}] — 계약 정본은 check_comment_worthy.py 머리말
  --self-test

exit: 0=렌더 · 1=거부(구간 선택 필요 · 후보 밖 pick · body 상한 초과) · 2=입력 불가(⛔ 통과 아님 — 빈 JSON · 필수 키 없음)
실패하면 어떤 파일도 쓰지 않는다 — 반쪽 산출물이 게시로 흘러가면 엉뚱한 줄에 코멘트가 달린다.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANCHORS = ROOT / "scripts" / "diff_anchors.py"
OK, REJECT, UNRUN = 0, 1, 2
SEVERITIES = ("critical", "major", "minor", "suggestion")
EVENTS = ("COMMENT", "REQUEST_CHANGES", "APPROVE")
BODY_LIMIT = 65536                        # GitHub 리뷰 body 상한 — 넘기면 게시가 거부된다
ID_RE = re.compile(r"^[A-Za-z0-9:_.\-]+$")
MARK = "<!-- fz-review:{} -->"             # 세 산출물 대조 · 게시 뒤 착지 검증에서 코멘트와 이슈의 짝을 맞춘다(렌더링에 안 보인다)
MARK_RE = re.compile(r"<!-- fz-review:([A-Za-z0-9:_.\-]+) -->")
OUTPUTS = ("review-report.md", "pr-comments.md", "render-preview.json", "payload.json")
AXES = ("code_quality", "structure", "correctness", "runtime_safety", "direction", "other")   # peer-review.js discoveryAxis 와 같은 이름
LANG_MIN = 0.3                            # --lang ko — 한글 / (한글 + 라틴 글자). 식별자를 백틱 없이 섞어도 넘고, 영어 산문은 0 근처다
INDEX_BEGIN, INDEX_END = "<!-- fz-render:begin -->", "<!-- fz-render:end -->"
STATUS_KO = {"finding": "발견", "found": "발견", "gap": "판정 안 함", "none": "위반 없음", "not_applicable": "해당 없음"}   # Claude · GPT 두 어휘(F-559)
PRETHREAD = "merged-prethread.json"       # review_merge.py 가 --out merged.json 옆에 고정한 첫 병합본 — 스레드를 읽기 전 판(F-643)
JUDGED = ("finding", "found", "none", "not_applicable")   # 이 밖의 축 status(gap · 모르는 값)는 판정 안 한 축으로 센다
CI_STATUS, BRIEF_CHECK = Path("evidence") / "ci-status.md", Path("evidence") / "brief-check.json"


class InputError(Exception):
    """입력 불가 — exit 2."""


class Reject(Exception):
    """Lead 결정이 필요한 계약 위반 — exit 1."""


def anchors_module():
    if not ANCHORS.is_file():
        raise InputError(f"diff_anchors.py 가 없다 — {ANCHORS}")
    spec = importlib.util.spec_from_file_location("diff_anchors", ANCHORS)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def validate(r) -> None:
    if not isinstance(r, dict) or not r:
        raise InputError("빈 JSON — verdict 와 issues 가 있는 객체여야 한다")
    if not isinstance(r.get("verdict"), str) or not r["verdict"].strip():
        raise InputError("verdict(최종 판정 문장)가 없다")
    if not isinstance(r.get("issues"), list):
        raise InputError("issues 배열이 없다")
    if "launchSmoke" in r and (not isinstance(r["launchSmoke"], str) or not r["launchSmoke"].strip()):
        raise InputError("launchSmoke 는 launch-smoke.md 첫 줄(문자열)이다 — 비우려면 키를 빼라")
    if r.get("event", "COMMENT") not in EVENTS:
        raise InputError(f"event 는 {' · '.join(EVENTS)} 중 하나다 — {r.get('event')!r}")
    seen = set()
    for i in r["issues"]:
        iid = i.get("id") if isinstance(i, dict) else None
        if not isinstance(iid, str) or not ID_RE.match(iid):
            raise InputError(f"issue id 가 없거나 형식 밖이다(영숫자 · : _ . -) — {iid!r}")
        if iid in seen:
            raise InputError(f"issue id 중복 — {iid}")
        seen.add(iid)
        if i.get("severity") not in SEVERITIES:
            raise InputError(f"{iid}: severity 는 {' · '.join(SEVERITIES)} 중 하나다")
        if not isinstance(i.get("what"), str) or not i["what"].strip():
            raise InputError(f"{iid}: what 이 없다")
        sites = i.get("sites")
        if not isinstance(sites, list) or not sites:
            raise InputError(f"{iid}: sites 가 비었다 — 지점이 하나는 있어야 한다")
        for s in sites:
            if not isinstance(s, dict) or not isinstance(s.get("path"), str) or not s["path"]:
                raise InputError(f"{iid}: site 에 path 가 없다")
            if not (is_int(s.get("start")) and is_int(s.get("end")) and 1 <= s["start"] <= s["end"]):
                raise InputError(f"{iid}: site 의 start·end 는 1 이상 정수이고 start ≤ end 다 — {s}")
            if s.get("side", "RIGHT") not in ("RIGHT", "LEFT"):
                raise InputError(f"{iid}: side 는 RIGHT · LEFT 다")
            if "pick" in s and not is_int(s["pick"]):
                raise InputError(f"{iid}: pick 은 후보 번호(0부터)다")
            if "expect" in s and not (isinstance(s["expect"], str) and s["expect"].strip()):
                raise InputError(f"{iid}: expect 는 그 줄에 있어야 할 코드 조각(빈 문자열 아님)이다")
        if "axis" in i and i["axis"] not in AXES:
            raise InputError(f"{iid}: axis 는 {' · '.join(AXES)} 중 하나다 — {i['axis']!r}")
        alts = i.get("alternatives")
        if alts is not None and (not isinstance(alts, list) or not alts
                                 or any(not isinstance(a, dict) or not isinstance(a.get("label"), str) or not a["label"].strip() for a in alts)):
            raise InputError(f"{iid}: alternatives 는 label 이 있는 객체 배열이다(외부 렌즈 원문 — F-115)")
        if "recommended" in i and i["recommended"] is not None:
            labels = [a["label"].strip() for a in alts or []]
            if not isinstance(i["recommended"], str) or i["recommended"].strip() not in labels:
                raise InputError(f"{iid}: recommended 는 alternatives 의 label 중 하나 그대로다 — {i['recommended']!r} ∉ {labels}(재서술하지 않는다 · F-115)")
        cm = i.get("crossModel")
        if "crossModel" in i and not (isinstance(cm, dict) and isinstance(cm.get("verdict"), str) and cm["verdict"].strip()):
            raise InputError(f"{iid}: crossModel 은 verdict 문자열이 있는 객체다(F-764) — {str(cm)[:60]!r}")
    for key, need in (("unverifiedPremises", ("claim",)), ("axisCoverage", ("axis", "status")), ("dismissed", ("id", "what", "reason"))):
        if key not in r:
            continue
        if not isinstance(r[key], list) or any(not isinstance(x, dict) or any(not isinstance(x.get(k), str) or not x[k].strip() for k in need)
                                               for x in r[key]):
            raise InputError(f"{key} 는 {' · '.join(need)} 문자열을 가진 객체 배열이다")
    # affects 는 string[] 이다 — 문자열을 받으면 렌더가 글자마다 쪼개 '기댄 판정: @, M, a, …' 로 그렸다(F-584). None 은 생략과 같다
    for k, x in enumerate(r.get("unverifiedPremises") or []):
        a = x.get("affects")
        if a is not None and (not isinstance(a, list) or any(not isinstance(v, str) or not v.strip() for v in a)):
            raise InputError(f"unverifiedPremises[{k}].affects 는 string[](기댄 판정 id · 한 줄의 배열)이다 — {type(a).__name__} {str(a)[:40]!r}(F-584)")
    if "costLog" in r and not (isinstance(r["costLog"], str) and r["costLog"].strip()):
        raise InputError("costLog 는 cost-log.json 상대 경로(문자열)다")
    # 빈 문자열 · None 은 절을 생략한다. 그 밖의 타입은 비어 있든 0 · False 든 입력 오류다 — 참 · 거짓으로 거르면 [] · 0 은 조용히
    # 넘어가고 ["x"] 는 렌더 중 .strip() 에서 죽는다(그 예외는 exit 1 = 거부로 읽히고 이전 산출물을 지우지 않는다)
    if r.get("matrix") is not None and not isinstance(r["matrix"], str):
        raise InputError(f"matrix 는 Confidence Matrix 마크다운(문자열)이다 — {type(r['matrix']).__name__}")


def loc(path: str, s: dict) -> str:
    return f"{path}:{s['start']}" if s["start"] == s["end"] else f"{path}:{s['start']}-{s['end']}"


def choose(iid: str, x: dict) -> dict:
    """앵커로 쓸 후보 — 겹치는 hunk 가 여럿이면 Lead 의 pick 없이는 고르지 않는다."""
    c = x["cands"]
    if len(c) > 1 and "pick" not in x["site"]:
        opts = " · ".join(f"{k}={a['start_line']}-{a['line']}" for k, a in enumerate(c))
        raise Reject(f"{iid}: `{x['loc']}` 가 hunk {len(c)}개에 걸친다 — site.pick 으로 후보를 고른다({opts})")
    k = x["site"].get("pick", 0)
    if not 0 <= k < len(c):
        raise Reject(f"{iid}: pick {k} 은 후보 {len(c)}개 밖이다 — `{x['loc']}`")
    return c[k]


def quote(x: dict) -> str:
    q = x["site"].get("quote")
    return f"관련 코드가 이 PR 의 diff 밖이라 인용합니다 — `{x['loc']}`" + (f"\n\n```\n{q.rstrip()}\n```" if q else "")


def units(i: dict, xs: list) -> list:
    """이슈 → 코멘트 단위. pr-comments.md 와 payload 가 이 결과 하나를 쓴다."""
    iid = i["id"]
    text = (i.get("comment") or i["what"] + (f"\n\n{i['suggestion']}" if i.get("suggestion") else "")).strip()
    n = len(xs)
    if n >= 3:
        out = []
        for k, x in enumerate(xs, 1):
            note = x["site"].get("note")
            head = text + (f"\n\n{note}" if note else "") if k == 1 else (note or f"전체 논지는 [1/{n}] `{xs[0]['loc']}` 에 있습니다.")
            refs = " · ".join(f"[{j}/{n}] `{y['loc']}`" for j, y in enumerate(xs, 1) if j != k)
            out.append({"id": iid, "part": f"{k}/{n}", "at": x, "site": k - 1,
                        "anchor": choose(iid, x) if x["cands"] else None, "body": f"[{k}/{n}] {head}\n\n→ {refs}"})
        return out
    at = next((x for x in xs if x["cands"]), xs[0])
    body = text
    for x in xs:
        if x is not at:
            note = f" — {x['site']['note']}" if x["site"].get("note") else ""
            body += "\n\n" + (f"다른 지점: `{x['loc']}`{note}" if x["cands"] else quote(x))
    return [{"id": iid, "part": None, "at": at, "site": xs.index(at),
             "anchor": choose(iid, at) if at["cands"] else None, "body": body}]


def comment(a: dict, body: str) -> dict:
    c = {"path": a["path"]}
    if a["start_line"] != a["line"]:
        c.update(start_line=a["start_line"], start_side=a["side"])   # ⛔ 짝이 빠지면 HTTP 422 로 리뷰 전체가 게시되지 않는다
    c.update(line=a["line"], side=a["side"], body=body)
    return c


def inline(us: list) -> tuple:
    """인라인 코멘트와 미리보기 행 — 앵커 불가 [k/N] 조각은 같은 이슈의 첫 인라인 조각에 인용한다."""
    comments, rows = [], []
    for iid in dict.fromkeys(u["id"] for u in us):
        group = [u for u in us if u["id"] == iid]
        placed = [u for u in group if u["anchor"]]
        carried = [u for u in group if not u["anchor"] and u["part"]]
        for k, u in enumerate(placed):
            body = u["body"]
            if k == 0:   # ⛔ 조각 본문째 옮긴다 — 첫 지점이 앵커 불가면 이슈의 논지(what · suggestion)가 그 조각 본문에만 있다
                body += "".join(f"\n\n{c['body']}\n\n{quote(c['at'])}" for c in carried)
            comments.append(comment(u["anchor"], MARK.format(iid) + "\n" + body))
            a = u["anchor"]
            rows.append({"id": iid, "part": u["part"], "site": u["site"], "path": a["path"],
                         "start_line": a["start_line"], "line": a["line"], "side": a["side"]})
    return comments, rows


def skipped_lines(r: dict) -> list:
    """열지 못했다고 적은 파일 — 처분은 있지만 본 것이 아니다. 빼면 정직하게 적을수록 리포트에 덜 보인다. 게시 본문에는 싣지 않는다."""
    skipped = [d for d in r.get("fileDispositions") or [] if isinstance(d, dict) and d.get("status") == "skipped"]
    return [f"## 열지 못한 파일 {len(skipped)}개", ""] + [f"- `{d.get('path')}` — {_cell(d.get('note'))}" for d in skipped] + [""] if skipped else []


def report(r: dict, plans: list, cost: dict | None = None, ctx: dict | None = None) -> str:
    pr = r.get("pr") or {}
    lines = [f"# PR #{pr['number']} 리뷰" if pr.get("number") is not None else "# 리뷰 보고서", "",
             f"**판정**: {r['verdict'].strip()}", ""] + head_lines(r, plans, ctx)
    if r.get("launchSmoke"):   # launch_smoke.py 요약 줄 — 리포트 · payload body 에 같이 실린다(손으로 리포트를 고치지 않는다 · F-366)
        lines += [r["launchSmoke"].strip(), ""]
    if not (ctx or {}).get("posted"):
        lines += skipped_lines(r)
    if r.get("matrix"):
        lines += ["## Confidence Matrix", "", r["matrix"].strip(), ""]
    counts = " · ".join(f"{s} {c}" for s in SEVERITIES if (c := sum(p["issue"]["severity"] == s for p in plans)))
    lines += [f"## 이슈 {len(plans)}건" + (f" — {counts}" if counts else ""), ""]
    if not plans:
        lines += ["이슈 없음 — 0건도 유효한 결과다.", ""]
    for p in plans:
        i = p["issue"]
        where = " · ".join(f"`{x['loc']}`" for x in p["sites"])
        found = i.get("foundBy")
        found = " · ".join(found) if isinstance(found, list) else (found or "—")
        conf = i.get("confidence")
        lines += [MARK.format(i["id"]), f"### [{i['severity']}] {i['id']}", "",
                  "| File:line | Origin | Confidence | Found-by |", "|---|---|---|---|",
                  f"| {where} | {i.get('origin') or '—'} | {'—' if conf is None else conf} | {found} |", "",
                  f"**What** — {i['what'].strip()}", ""]
        if i.get("suggestion"):
            lines += [f"**Suggestion** — {i['suggestion'].strip()}", ""]
        lines += alt_lines(i) + cross_lines(i, ctx)
    if r.get("severityNote"):
        lines += ["## Severity 보정 근거", "", r["severityNote"].strip(), ""]
    lines += strength_lines(r) + target_note_lines(ctx) + judgment_lines(r) + axes_lines(r, plans) + cost_lines(cost, r.get("costLog"))
    return "\n".join(lines).rstrip() + "\n"


def axis_unjudged(row: dict) -> bool:
    """판정 안 한 축 — 정본은 review_brief.axis_unjudged(검사기 limits_preserved 와 같은 함수)."""
    import review_brief as rb   # 잎 모듈 — run_render 가 scripts 폴더를 sys.path 에 넣었다
    return rb.axis_unjudged(row)


def head_lines(r: dict, plans: list, ctx: dict | None) -> list:
    """판정 바로 아래 — 판정 줄 `결함 N · 제안 K · 판정 안 한 축 M`(F-763 · 축 행이 있을 때) · CI 신호 첫 줄(F-766 · ci-status.md 가 있을 때).
    결함 = kind bug(kind 가 없으면 severity suggestion 밖) · 제안 = kind structure · quality(kind 가 없으면 severity suggestion) · 의도 질문은
    어느 쪽도 아니다(F-797 — 비차단 제안만 있는 리포트 머리에 '결함 3' 이 찍혔다).
    PR 테스트 기록 한 줄(F-1439 — testRun 이 없으면 skipped 의 test-run 사유 · 핵심 시험을 못 돌렸다는 사실이 리포트에서 사라졌다).
    셋 다 없으면 빈 목록 — 옛 바이트 그대로. ⛔ 게시 body(ctx posted)에는 싣지 않는다 — 리뷰어 내부 판정 기록이다(리포트 · 로컬에만)."""
    out = []
    if (ctx or {}).get("posted"):
        return out
    rows = [x for x in r.get("axisCoverage") or [] if isinstance(x, dict)]
    if rows:
        gaps = [str(x.get("axis")) for x in rows if axis_unjudged(x)]
        kinds = [p["issue"].get("kind") or ("structure" if p["issue"]["severity"] == "suggestion" else "bug") for p in plans]
        n, k = kinds.count("bug"), sum(x in ("structure", "quality") for x in kinds)
        out += [f"결함 {n} · 제안 {k} · 판정 안 한 축 {len(gaps)}" + (f" ({' · '.join(gaps)})" if gaps else ""), ""]
    if (ctx or {}).get("ci"):
        out += [ctx["ci"], ""]
    run = r["testRun"] if isinstance(r.get("testRun"), str) and r["testRun"].strip() else None
    if run or (ctx or {}).get("test_skip"):
        out += [("테스트 실행: " if run else "테스트 미실행: ") + " ".join((run or ctx["test_skip"]).split()), ""]
    return out


def home_lines(text: str) -> list:
    """홈 폴더 경로가 든 줄 — 경로는 가려서 낸다. 이름 경계는 leak_rules 와 같고 `/home/<이름>` 은 지금 사용자의 홈일 때만 본다(F-1441)."""
    import leak_rules   # 잎 모듈 — scripts 폴더에서 실행되거나 run_render 가 sys.path 에 넣었다
    me = re.escape(str(Path.home())) + r"(?![A-Za-z0-9_-]|\.[A-Za-z0-9])|" if len(Path.home().parts) > 1 else ""   # 홈이 `/` 면 모든 경로와 웹 주소가 걸린다
    home = re.compile(me + r"(?=/Users/)" + leak_rules.HOME_RE.pattern)
    return [home.sub("<홈 폴더>", ln).strip()[:120] for ln in text.splitlines() if home.search(ln)]


GPT_FAIL_LINE = re.compile(r"(?m)^[ \t]*((?:GATE-FAIL|GPT-CALL-FAIL|INDEPENDENT[ -]FAIL)\((1[0-7])\)[^\n]*)")   # (줄, 코드) — 래퍼 · 정문 · 독립 런처가 찍은 실패 줄(10~17 — 18 은 미사용이라 실패가 아니다)


def cross_lines(i: dict, ctx: dict | None = None) -> list:
    """이슈 아래 교차 모델 판정 한 줄(F-764) — verdict · note · disposition. crossModel 이 없으면 빈 목록 · 게시 body 에는 싣지 않는다.
    unavailable 인데 note 에 실패 줄이 있으면 '[GPT 실패 — exit N]' 으로 그린다 — 켰는데 실패한 것과 쓰지 않은 것을 섞지 않는다(F-1244)."""
    cm = i.get("crossModel")
    if not isinstance(cm, dict) or (ctx or {}).get("posted"):
        return []
    one = [str(cm.get(k) or "").strip().replace("\n", " ") for k in ("verdict", "note", "disposition")]
    hit = GPT_FAIL_LINE.search(str(cm.get("note") or "")) if one[0] == "unavailable" else None
    if hit:
        one[0] = f"[GPT 실패 — exit {hit.group(2)}]"
    return [f"**교차 모델 판정** — {one[0]} · {one[1] or '—'}" + (f" · 처분: {one[2]}" if one[2] else ""), ""]


def target_note_lines(ctx: dict | None) -> list:
    """`## 목표 구조 노트` — brief-check.json 의 낡은 닻(리뷰 대상 커밋에 없는 경로 · G5). 그 규칙은 판정 근거가 아니다."""
    stale = (ctx or {}).get("stale") or []
    if not stale or (ctx or {}).get("posted"):
        return []
    return (["## 목표 구조 노트", "", f"낡은 닻 {len(stale)}개 — 리뷰 대상 커밋에 없는 경로라 그 규칙은 판정 근거로 쓰지 않았다(노트를 고친다).", ""]
            + [f"- 낡은 닻 `{p}`" for p in stale] + [""])


def alt_lines(i: dict) -> list:
    """외부 렌즈의 대안 · 추천을 원문 그대로(F-115). 없으면 빈 목록 — 옛 바이트 그대로."""
    if not i.get("alternatives"):
        return []
    out = ["**대안** (외부 렌즈 원문)", ""]
    for a in i["alternatives"]:
        pc = " · ".join(f"{k} {'; '.join(map(str, a[f]))}" for k, f in (("장점", "pros"), ("단점", "cons")) if a.get(f))
        out.append(f"- {a['label'].strip()} — {str(a.get('description') or '').strip()}" + (f" ({pc})" if pc else ""))
    return out + ([""] + [f"**추천** — {i['recommended'].strip()}"] if i.get("recommended") else []) + [""]


def premise_key(x: dict) -> tuple:
    """렌즈 전제 한 줄의 열쇠 — Curate 검사기(premiseChecks 대조)와 이 렌더러가 같은 짝을 잇는다."""
    return str(x.get("lens") or ""), str(x.get("claim") or "").strip()


def premise_lines(r: dict) -> list:
    """`## 재지 않은 전제` — 렌즈가 확인하지 않고 기댄 전제(F-448). 참 · 거짓에 따라 위 판정이 바뀐다.
    Curate 가 잰 전제(premiseChecks how measured · swarm — 짝은 검사기와 같은 (lens, claim))는 결과와 함께 따로 적는다(F-1085)."""
    ps = r.get("unverifiedPremises") or []
    if not ps:
        return []
    key = premise_key
    done = {key(c): c for c in r.get("premiseChecks") or [] if isinstance(c, dict) and c.get("how") in ("measured", "swarm") and str(c.get("note") or "").strip()}
    known, ps = [x for x in ps if key(x) in done], [x for x in ps if key(x) not in done]
    out = [f"## 렌즈가 남긴 전제 — 리뷰에서 잰 것 {len(known)}건", ""] + [f"- {_cell(x['claim'])} — 쟀음 — {_cell(done[key(x)]['note'])}" for x in known] + [""] if known else []
    if not ps:
        return out
    out += [f"## 재지 않은 전제 {len(ps)}건", "", "판정이 기댔지만 코드로 확인하지 않은 전제다 — 참 · 거짓에 따라 위 판정이 바뀔 수 있다.", ""]
    for x in ps:
        tail = [f"못 잰 이유: {_cell(x.get('why'))}" if x.get("why") else "", f"판별: {_cell(x.get('howToMeasure'))}" if x.get("howToMeasure") else "",
                f"기댄 판정: {', '.join(map(str, x['affects']))}" if x.get("affects") else "", f"렌즈: {x['lens']}" if x.get("lens") else ""]
        out.append(f"- {_cell(x['claim'])}" + (" — " + " · ".join(s for s in tail if s) if any(tail) else ""))
    return out + [""]


def coverage_lines(r: dict) -> list:
    """`## 축 판정` — axisCoverage(병합 행 또는 한쪽 행). gap 은 '판정 안 함'(F-514) · 모르는 값도 판정 안 함으로 보인다."""
    rows = r.get("axisCoverage") or []
    if not rows:
        return []
    out = ["## 축 판정", "", "| 축 | 판정 | 근거 |", "|---|---|---|"]
    for row in rows:
        st = row["status"]
        notes = [str(row["note"])] if row.get("note") else []
        for side in ("claude", "gpt"):
            notes += [f"{side} {x.get('status')}: {x.get('note') or '—'}" for x in row.get(side) or [] if isinstance(x, dict)]
        if not notes and ("claude" in row or "gpt" in row):
            notes = ["어느 입력도 이 축을 보지 않았다"]
        # 병합 status 는 높은 쪽이라(finding > gap) 한 모델의 gap 이 가려진다 — 판정 줄의 '판정 안 한 축' 과 같은 기준으로 표에도 적는다(F-763)
        part = [s for s in ("claude", "gpt") if st in JUDGED and any(isinstance(x, dict) and x.get("status") not in JUDGED for x in row.get(s) or [])]
        label = STATUS_KO.get(st, f"{st}(모르는 값 — 판정 안 함으로 본다)") + (f"({' · '.join(part)} 판정 안 함)" if part else "")
        out.append(f"| {_cell(row['axis'])} | {label} | {_cell(' / '.join(notes))} |")
    return out + [""]


def dismissed_lines(r: dict) -> list:
    """`## Lead 기각 — 의도 확인 후보` — Lead 가 판단으로 뺀 관찰을 사유와 함께 남긴다(F-517)."""
    ds = r.get("dismissed") or []
    if not ds:
        return []
    out = [f"## Lead 기각 — 의도 확인 후보 {len(ds)}건", "",
           "Lead 가 판단으로 뺀 관찰이다 — 근거가 관례 · 추정이면 작성자 의도에 따라 뒤집힐 수 있다.", ""]
    return out + [f"- `{x['id']}` — {_cell(x['what'])} · 기각 사유: {_cell(x['reason'])}" for x in ds] + [""]


def judgment_lines(r: dict) -> list:
    return premise_lines(r) + coverage_lines(r) + dismissed_lines(r)


def axes_lines(r: dict, plans: list) -> list:
    """`## 발견 축 집계` — issue.axis 로 센다(없으면 other). 0건 축도 행을 남긴다(0 이 관측인지 미탐색인지 — tiers.md Tier 0 Deliver).

    큐레이션 리뷰는 항상 · 비큐레이션은 axis 가 하나라도 있을 때만 — 옛 렌더 바이트를 바꾸지 않는다(F-212).
    """
    if "excluded" not in r and not any("axis" in p["issue"] for p in plans):
        return []
    n = {a: 0 for a in AXES}
    for p in plans:
        n[p["issue"].get("axis", "other")] += 1
    return (["## 발견 축 집계", "", "| 축 | 건수 | 비고 |", "|---|---:|---|"]
            + [f"| {a} | {n[a]} | {'어디에도 안 맞은 것 · axis 없음 포함' if a == 'other' else ''} |" for a in AXES] + [""])


def cost_lines(cost: dict | None, rel: str | None) -> list:
    """`## 실측 비용` — review.costLog 가 가리키는 cost-log.json(형식은 이 파일 머리말 costLog)에서 그린다(F-212)."""
    if cost is None:
        return []
    tier = cost.get("tier") if isinstance(cost.get("tier"), dict) else {}
    tok = cost.get("tokens") if isinstance(cost.get("tokens"), dict) else {}
    iss = cost.get("issues") if isinstance(cost.get("issues"), dict) else {}
    ms = cost.get("duration_ms")
    dur = f"{int(ms) // 60000}분 {int(ms) % 60000 // 1000}초" if isinstance(ms, (int, float)) else "—"
    ph = cost.get("phases_ms") if isinstance(cost.get("phases_ms"), dict) else {}
    phases = " / ".join(f"{k} {int(v) // 1000}초" for k, v in ph.items() if isinstance(v, (int, float)))
    return ["## 실측 비용", "",
            f"- Tier: {tier.get('selected', '—')}",
            f"- Total tokens: {tok.get('total', '—')} (method {tok.get('method', '—')})",
            f"- Duration: {dur}" + (f"  ← 구간 {phases}" if phases else "  ← ⚠️ 구간 분해 없음(phases_ms)"),
            "- 이슈 발견 수: " + " / ".join(f"{s} {iss.get(s, 0)}" for s in SEVERITIES),
            f"- cost-log.json: {rel}", ""]


def strength_lines(r: dict) -> list:
    """강점 블록 — strengthGaps 가 있으면 그 강점이 못 막는 시나리오를 바로 아래 적는다(F-117 · F-517). 없으면 종전 바이트 그대로."""
    if not r.get("strengths"):
        return []
    gaps = {g["claim"].strip(): str(g.get("uncovered") or "").strip()
            for g in r.get("strengthGaps") or [] if isinstance(g, dict) and isinstance(g.get("claim"), str)}
    out = ["## 긍정적 측면", ""]
    for s in r["strengths"]:
        out.append(f"- {s}")
        if gaps.get(str(s).strip()):
            out.append(f"  - 못 막는 시나리오 — {gaps[str(s).strip()]}")
    return out + [""]


CURATED = (("bug",), "① 이번 PR 버그"), (("structure", "quality"), "② 구조·품질 제안 (non-blocking)"), (("intent-question",), "③ 의도 확인 질문")


def _cell(v) -> str:
    return str(v or "—").replace("|", "\\|").replace("\n", " ").strip()


def curated_report(r: dict, plans: list, info: dict, cost: dict | None = None, posted: bool = False, ctx: dict | None = None) -> str:
    pr = r.get("pr") or {}
    lines = [f"# PR #{pr['number']} 리뷰" if pr.get("number") is not None else "# 리뷰 보고서", "",
             f"**판정**: {r['verdict'].strip()}", ""] + head_lines(r, plans, ctx)
    if r.get("launchSmoke"):
        lines += [r["launchSmoke"].strip(), ""]
    if r.get("matrix"):
        lines += ["## Confidence Matrix", "", r["matrix"].strip(), ""]
    groups = [[p for p in plans if p["issue"].get("kind") in kinds] for kinds, _ in CURATED]
    lines += [f"## 코멘트 {len(plans)}건 — " + " · ".join(f"{t.split()[0]} {len(g)}" for (_, t), g in zip(CURATED, groups)), ""]
    if not plans:
        lines += ["코멘트할 것 없음 — 후보는 모두 아래 표로 처분했다.", ""]
    for (_, title), g in zip(CURATED, groups):
        if not g:
            continue
        lines += [f"### {title}", ""]
        for p in g:
            i = p["issue"]
            where = " · ".join(f"`{x['loc']}`" for x in p["sites"])
            found = i.get("foundBy")
            found = " · ".join(found) if isinstance(found, list) else (found or "—")
            conf = i.get("confidence")
            lines += [MARK.format(i["id"]), f"#### [{i['severity']}] {i['id']}", "",
                      "| File:line | Origin | Confidence | Found-by |", "|---|---|---|---|",
                      f"| {where} | {i.get('origin') or '—'} | {'—' if conf is None else conf} | {found} |", "",
                      f"**What** — {i['what'].strip()}", ""]
            if i.get("suggestion"):
                lines += [f"**Suggestion** — {i['suggestion'].strip()}", ""]
            lines += alt_lines(i)
            rp = i.get("repro") if isinstance(i.get("repro"), dict) else None
            if rp:
                lines += [f"**재현** — {rp.get('status')} · {str(rp.get('how') or '').strip()}", ""]
            if i.get("measure"):
                lines += [f"**측정** — {str(i['measure']).strip()}", ""]
            if i.get("refute"):
                lines += [f"**반박 시도** — {str(i['refute']).strip()}", ""]
            lines += cross_lines(i, ctx)
    ex = [x for x in r.get("excluded") or [] if isinstance(x, dict)]
    e4 = [x for x in ex if x.get("code") == "E4"]
    if e4:
        lines += ["## ④ 참고 — 원래 있던 문제 (E4 · 이번 PR 과 무관 · 별 티켓 제안)", ""]
        lines += [f"- `{x['id']}` — {_cell(x.get('what'))} · {_cell(x.get('reason'))}" for x in e4] + [""]
    lines += [f"## 제외 후보 {len(ex)}건", "", "| id | 한 줄 | 코드 | 근거 |", "|---|---|---|---|"]
    lines += [f"| `{x['id']}` | {_cell(x.get('what'))} | {x.get('code')} | {_cell(x.get('reason'))}"
              + (f" (+{len(x['covers'])} 묶음)" if x.get("covers") else "") + " |" for x in ex]
    e8 = [x for x in ex if x.get("code") == "E8" and str(x.get("refute") or "").strip() and _cell(x["refute"]) != _cell(x.get("reason"))]
    if e8:   # E8 반박 근거 — 검사기가 요구하는 칸인데 표는 reason 만 싣는다 · reason 과 같은 글은 다시 쓰지 않는다(F-903)
        lines += ["", f"<details><summary>E8 반박 근거 {len(e8)}건</summary>", ""] + [f"- `{x['id']}` — {_cell(x['refute'])}" for x in e8] + ["", "</details>"]
    lines += ["", "## 기존 스레드 대조", "", info.get("thread_line") or "—", ""]
    if not posted:   # ⛔ 독립 발견 표는 fz 내부 측정이다 — 리포트(로컬)에만 두고 게시 body 에는 싣지 않는다(F-643 · 답글 초안과 같은 규칙)
        lines += ([info["bot_line"], ""] if info.get("bot_line") else []) + prethread_lines(info)   # 봇 진행 중 줄도 리포트에만(F-910)
    if info.get("undisposed") and not posted:   # 카드도 관찰도 처분도 없는 파일 — 리뷰가 본 범위로 읽히지 않게 로컬 리포트에 남긴다(F-1258)
        lines += [f"## 판정 안 한 파일 {len(info['undisposed'])}개", "", "바뀐 줄이 많은데 카드 · 관찰 · 처분이 없는 파일이다 — 본 것으로 세지 않는다.", ""]
        lines += [f"- `{p}` (+{n})" for p, n in info["undisposed"]] + [""]
    if not posted:
        lines += skipped_lines(r)
    if info.get("symbol_check"):   # 제안 코드 식별자를 대조하지 못했다 — 검증 통과로 읽히지 않게 리포트에 남긴다(F-063 리뷰)
        lines += ["## 제안 식별자 대조", "", info["symbol_check"], ""]
    replies = [x for x in ex if x.get("code") == "E5" and str(x.get("reply") or "").strip()]
    if replies:   # ⛔ 본문은 넣지 않는다 — 리포트가 payload.body 로 게시되면 답글 초안이 새 리뷰에 실린다(초안은 pr-comments.md 끝 · 로컬)
        lines += [f"답글 초안 {len(replies)}건 — pr-comments.md 끝(게시 payload 밖 · 기존 스레드에 따로 단다)", ""]
    if r.get("severityNote"):
        lines += ["## Severity 보정 근거", "", r["severityNote"].strip(), ""]
    lines += strength_lines(r) + target_note_lines(ctx) + judgment_lines(r) + axes_lines(r, plans) + cost_lines(cost, r.get("costLog"))
    return "\n".join(lines).rstrip() + "\n"


def tid(v) -> str:
    """스레드 id 표기(`104` · `"104"` · `"#<id>"` · `104.0`)를 한 꼴로. 독립 발견 표와 Curate 검사기의 E5 duplicateOf 대조(F-1000)가
    같은 함수로 짝짓는다 — 둘이 다르게 접으면 검사기는 통과시키고 표는 짝을 못 찾는다."""
    k = str(v).strip().lstrip("#")
    try:
        return str(int(float(k)))
    except (ValueError, OverflowError):   # 자유 글 · 'inf' 꼴
        return k


def prethread_info(base: Path, ccw, diff: Path | None = None, excluded=None) -> dict | None:
    """'기존 스레드 대비 독립 발견' 재료(F-643) — diff 줄 스레드(첫 코멘트 · 답글은 같은 스레드)마다 스레드를 읽기 전 첫 병합본
    (review_merge.py 가 고정한 merged-prethread.json)에 그 스레드와 같은 지적이 있었나. 스레드를 못 읽었거나 diff 줄 스레드가
    0개면 None(절 없음). 병합본이 없거나 읽지 못하면 rows None + 사유 — ⛔ '없음' 행으로 그리지 않는다(셀 수 없음 ≠ 독립으로 못 봄).

    같은 지적 = Curate 가 excluded 에 E5(duplicateOf = 그 스레드 id)로 적은 항목의 id ∪ covers(check_comment_worthy 의 소유 규약).
    ⛔ 같은 path ±NEAR 줄은 짝이 아니다(F-776) — 같은 hunk 의 다른 결함도 붙는다. E5 짝이 없는 근접 후보는 near 로 따로 둔다.
    E5 가 가리킨 후보가 첫 병합본에 없으면 late 로 둔다(스레드를 읽은 뒤 생긴 지적 — 독립 발견이 아니다)."""
    import review_merge   # 줄 범위 의미(spans)는 병합기 한 곳에 둔다 — run_render 가 scripts 폴더를 sys.path 에 넣었다
    threads, _ = ccw.threads_of(base)
    roots = []
    for c in threads or []:
        ln = c.get("line") if is_int(c.get("line")) else c.get("original_line")   # 밀린 줄은 line 이 비고 original_line 이 남는다
        if not c.get("in_reply_to_id") and isinstance(c.get("path"), str) and c["path"] and is_int(ln):
            roots.append({"id": c.get("id"), "path": c["path"], "line": ln})
    if not roots:
        return None
    pt = {"threads": len(roots), "near": ccw.NEAR, "rows": None, "why": None}
    try:
        doc = json.loads((base / PRETHREAD).read_text(encoding="utf-8"))
        cands = doc.get("candidates") if isinstance(doc, dict) else None
        if not isinstance(cands, list) or not all(isinstance(c, dict) for c in cands):
            raise ValueError("candidates[] 가 객체 배열이 아니다")
        pin_sha = (doc.get("prethread") or {}).get("diffSha256") if isinstance(doc.get("prethread"), dict) else None
        if diff is not None:   # 같은 작업 폴더를 다른 diff 에 다시 쓰면 옛 고정본이 남는다 — 지금 diff 의 병합본일 때만 센다(GPT 리뷰 P2)
            now = {hashlib.sha256(f.read_bytes()).hexdigest() for f in (diff, base / "review-surface.patch") if f.is_file()}
            if not pin_sha:
                return dict(pt, why=f"{PRETHREAD} 에 diff 지문(prethread.diffSha256)이 없다 — 병합기가 고정한 판이 아니다")
            if pin_sha not in now:
                return dict(pt, why=f"{PRETHREAD} 는 다른 diff 의 병합본이다(지문 {pin_sha[:12]} ≠ 지금 diff) — 같은 폴더를 다른 diff 에 다시 썼다")
    except FileNotFoundError:
        return dict(pt, why=f"{PRETHREAD} 없음 — 스레드를 읽기 전 병합본이 없는 경로다(병합 없이 Curate · 병합 출력이 merged.json 이 아님)")
    except (OSError, ValueError) as e:
        return dict(pt, why=f"{PRETHREAD} 를 읽지 못했다({type(e).__name__})")
    root = {}   # 답글 id → 루트 스레드 id — Curate 가 답글 id 를 duplicateOf 로 적어도 그 스레드 행에 센다(셋째 검증 #12)
    for c in threads or []:
        if c.get("id") is not None:
            root[tid(c["id"])] = tid(c["in_reply_to_id"]) if c.get("in_reply_to_id") else tid(c["id"])
    same, owned = {}, {}
    for x in excluded or []:
        if isinstance(x, dict) and x.get("code") == "E5" and x.get("duplicateOf") not in (None, ""):
            cov = [str(c) for c in x.get("covers") or []]
            key = root.get(tid(x["duplicateOf"]), tid(x["duplicateOf"]))
            same.setdefault(key, set()).update([str(x.get("id"))] + cov)
            owned.setdefault(key, set()).update(cov or [str(x.get("id"))])
    ids = {str(c.get("id")) for c in cands}
    rows = []
    for t in roots:
        dup = same.get(tid(t["id"]), set())
        hit = [c for c in cands if str(c.get("id")) in dup]
        near = [str(c.get("id")) for c in cands if str(c.get("id")) not in dup and c.get("file") == t["path"]
                and any(a - pt["near"] <= t["line"] <= b + pt["near"] for a, b in review_merge.spans(c.get("line_range")))]
        rows.append(dict(t, candidates=[str(c.get("id")) for c in hit if not c.get("observation")],
                         observations=[str(c.get("id")) for c in hit if c.get("observation")],
                         near=near, late=sorted(owned.get(tid(t["id"]), set()) - ids)))
    return dict(pt, rows=rows)


def prethread_lines(info: dict) -> list:
    """`## 기존 스레드 대비 독립 발견` — 스레드 id → 사전 후보 id | 관찰 id | 근접만 id | 없음(F-643 · F-776 · 외부 리뷰어 스레드 대비 독립 커버리지)."""
    pt = info.get("prethread")
    if not pt:
        return []
    out = ["## 기존 스레드 대비 독립 발견", ""]
    if pt["rows"] is None:
        return out + [f"셀 수 없음 — {pt['why']} · diff 줄 스레드 {pt['threads']}개", ""]
    n = {"후보": 0, "관찰": 0, "근접만": 0, "없음": 0}
    rows = []
    for r in pt["rows"]:
        ids = lambda xs: ", ".join(f"`{i}`" for i in xs)
        cell = [f"사전 후보 {ids(r['candidates'])}"] if r["candidates"] else []
        cell += [f"관찰 {ids(r['observations'])}"] if r["observations"] else []
        cell += [f"근접만 {ids(r.get('near') or [])}"] if r.get("near") else []
        cell += [f"E5 {ids(r.get('late') or [])}(첫 병합본 밖)"] if r.get("late") else []
        n["후보" if r["candidates"] else "관찰" if r["observations"] else "근접만" if r.get("near") else "없음"] += 1
        where = _cell(f"`{r['path']}:{r['line']}`")
        rows.append(f"| {_cell(r['id'])} | {where} | {' · '.join(cell) or '없음'} |")
    return out + [f"스레드를 읽기 전 첫 병합본(`{PRETHREAD}`)의 후보 · 관찰 가운데 Curate 가 E5(duplicateOf)로 그 스레드와 같은 지적이라고 "
                  f"적은 것이다 — 근접만은 같은 path ±{pt['near']}줄이지만 E5 짝이 없는 후보다(주제가 다르거나 대조하지 않았다 · "
                  "독립 발견으로 세지 않는다). 없음은 fz 가 그 자리를 스레드보다 먼저 보지 못했다는 뜻이다.", "",
                  f"diff 줄 스레드 {len(rows)}개 — 사전 후보 {n['후보']} · 관찰만 {n['관찰']} · 근접만 {n['근접만']} · 없음 {n['없음']}", "",
                  "| 스레드 | 위치 | 사전 판 |", "|---|---|---|", *rows, ""]


def check_posted_lines(us: list, texts: dict) -> None:
    """게시 대상 인라인 코멘트 전건의 줄 대조(Gate 4.5 · F-069) — site.expect 가 앵커 구간의 diff 줄 중 하나에 있어야 한다."""
    for u in us:
        a = u["anchor"]
        if not a:
            continue
        s = u["at"]["site"]
        where = f"{u['id']}{' [' + u['part'] + ']' if u['part'] else ''} `{u['at']['loc']}`"
        want = s.get("expect")
        if not want:
            raise Reject(f"{where}: 게시 코멘트에 expect(그 줄에 있어야 할 코드 조각)가 없다 — Gate 4.5 는 severity 와 무관하게 게시 전건이다")
        side = texts.get(a["path"], {}).get("new" if a["side"] == "RIGHT" else "old", {})
        got = [side.get(n, "") for n in range(a["start_line"], a["line"] + 1)]
        if not any(want.strip() in g for g in got):
            raise Reject(f"{where}: expect {want.strip()[:40]!r} 가 앵커 줄 {a['start_line']}-{a['line']} 에 없다 — 지금 그 줄: "
                         f"{(got[0].strip() if got else '')[:60]!r} (줄 번호를 git show 로 다시 잰다)")


def pr_comments(r: dict, us: list) -> str:
    pr = r.get("pr") or {}
    lines = [f"# PR #{pr['number']} 코멘트 (복사용)" if pr.get("number") is not None else "# 리뷰 코멘트 (복사용)", ""]
    seen = set()
    for u in us:
        if u["id"] not in seen:
            seen.add(u["id"])
            lines.append(MARK.format(u["id"]))
        part = f" [{u['part']}]" if u["part"] else ""
        body = u["body"] if u["anchor"] else u["body"] + "\n\n" + quote(u["at"])
        lines += [f"## {u['id']}{part} · `{u['at']['loc']}`", "", body, ""]
    replies = [x for x in r.get("excluded") or [] if isinstance(x, dict) and x.get("code") == "E5" and str(x.get("reply") or "").strip()]
    if replies:   # 기존 스레드 답글 — 게시 payload 밖이다(새 코멘트가 아니라 그 스레드에 단다)
        lines += ["## 답글 초안 (기존 스레드 — payload 밖)", ""]
        lines += [f"- 스레드 {x.get('duplicateOf')}: {str(x['reply']).strip()}" for x in replies] + [""]
    return "\n".join(lines).rstrip() + "\n"


def render(review, diff_text: str, curation: dict | None = None, cost: dict | None = None, ctx: dict | None = None) -> dict:
    """ctx = input_stage 의 반환(fill · ci · stale) — None 이면 review 만으로 그린다(셀 · 옛 직접 호출)."""
    validate(review)
    if not re.search(r"^diff --git ", diff_text, re.M):
        raise InputError("diff 에 `diff --git` 헤더가 없다 — 파일 경계를 가를 수 없어 모든 지점이 앵커 불가로 조용히 떨어진다(git diff 출력만 받는다)")
    da = anchors_module()
    files = da.parse_hunks(diff_text)
    plans = []
    for i in review["issues"]:
        xs = []
        for s in i["sites"]:
            res = da.compute(files, [{"path": s["path"], "start": s["start"], "end": s["end"], "side": s.get("side", "RIGHT")}])
            cands, na = res["anchorable"], (res["non_anchorable"] or [None])[0]
            path = cands[0]["path"] if cands else na["path"]
            xs.append({"site": s, "cands": cands, "na": na, "path": path, "loc": loc(path, s)})
        plans.append({"issue": i, "sites": xs})
    plans.sort(key=lambda p: SEVERITIES.index(p["issue"]["severity"]))   # 안정 정렬 — 같은 severity 는 JSON 순서
    us = [u for p in plans for u in units(p["issue"], p["sites"])]
    view = {**review, **((ctx or {}).get("fill") or {})}   # 판정 한계 키가 없을 때만 병합본 행으로 채운 렌더 전용 사본(review 원본은 그대로)
    rep = curated_report(view, plans, curation or {}, cost, ctx=ctx) if "excluded" in review else report(view, plans, cost, ctx)
    pctx = {**(ctx or {}), "posted": True}   # 게시 body — 판정 줄 · CI 신호 · 교차 모델 판정 · 목표 구조 노트는 리포트(로컬)에만
    body = curated_report(view, plans, curation or {}, cost, posted=True, ctx=pctx) if "excluded" in review else report(view, plans, cost, pctx)
    comments, rows = inline(us)
    pr = review.get("pr") or {}
    if pr.get("headSha"):
        check_posted_lines(us, da.line_texts(diff_text))
    event = review.get("event", "COMMENT")
    payload = None
    if pr.get("headSha"):
        if len(body) > BODY_LIMIT:
            raise Reject(f"body {len(body):,}자 > {BODY_LIMIT:,}자 — Matrix 만 남기고 이슈 상세를 인라인에 맡겨야 한다(앵커 모듈 §4)")
        leaked = list(dict.fromkeys(ln for t in [body, *(c["body"] for c in comments)] for ln in home_lines(t)))
        if leaked:
            raise Reject(f"게시할 글에 홈 폴더 경로가 든 줄 {len(leaked)}개 — {' / '.join(leaked[:3])} · review.json 의 그 글을 파일 이름이나 상대 경로로 고쳐 다시 그린다(F-1441)")
        payload = {"commit_id": pr["headSha"], "event": event, "body": body, "comments": comments}
    na = [{"id": p["issue"]["id"], "loc": x["loc"], "side": x["site"].get("side", "RIGHT"), "reason": x["na"]["reason"]}
          for p in plans for x in p["sites"] if not x["cands"]]
    picked = [{"id": u["id"], "loc": u["at"]["loc"], "pick": u["at"]["site"].get("pick", 0),
               "candidates": [[a["start_line"], a["line"]] for a in u["at"]["cands"]]}
              for u in us if u["anchor"] and len(u["at"]["cands"]) > 1]
    reasons = []
    if event != "COMMENT":
        reasons.append(f"(a) event {event} — 머지를 막거나 승인하는 행위다")
    if na:
        reasons.append(f"(b) 앵커 불가 지점 {len(na)}곳 — 본문 인용이나 리포트로만 남는다")
    if picked:
        reasons.append(f"(c) 겹치는 hunk 에서 Lead 가 구간을 골랐다 {len(picked)}곳")
    by_file = {}
    for c in comments:
        by_file[c["path"]] = by_file.get(c["path"], 0) + 1
    placed = {row["id"] for row in rows}
    preview = {"event": event, "issues": len(plans), "inline": rows, "byFile": by_file, "nonAnchorable": na,
               "reportOnly": [p["issue"]["id"] for p in plans if p["issue"]["id"] not in placed],
               "picked": picked, "confirmRequired": bool(reasons), "reasons": reasons,
               "payload": "payload.json" if payload else None}
    return {"review-report.md": rep, "pr-comments.md": pr_comments(review, us), "payload": payload, "preview": preview}


def merged_fill(review: dict, base: Path) -> dict:
    """review.json 에 없는 판정 한계 키 → 이번 실행 병합본의 행(F-763). 병합본 = `candidates`(작업 폴더 상대)가 가리키는 JSON 중
    `groups` 키가 있는 것만 — 목록 밖에 남은 옛 merged*.json 은 보지 않는다(ISSUE-007). 후보 해석은 review_brief.merged_docs 하나(검사기와 같은 함수).
    - Important: 읽지 못한 후보 · 배열 아닌 값 · 행 모양 오류는 InputError(판정 불가) — 조용히 빼면 축 · 전제가 리포트에서 사라진다."""
    import review_brief as rb   # 잎 모듈 — run_render 가 scripts 폴더를 sys.path 에 넣었다
    need = [(k, f) for k, f in rb.LIMIT_KEYS if k not in review]
    if not need or not isinstance(review.get("candidates"), list):
        return {}
    docs, unread = rb.merged_docs(review, base)
    if unread:
        raise InputError(f"후보 원본 {' · '.join(unread)} 를 읽지 못했다 — 판정 한계(축 · 전제)를 병합본에서 읽을 수 없다")
    fill = {}
    for key, fields in need:
        rows, seen = [], {}
        for rel, doc in docs:
            got = doc.get(key)
            if got is None:
                continue
            if not isinstance(got, list):
                raise InputError(f"병합본 {rel} 의 {key} 가 배열이 아니다")
            for row in got:
                ident = json.dumps([row.get(f) for f in fields], ensure_ascii=False) if isinstance(row, dict) else json.dumps(row, ensure_ascii=False)
                if ident not in seen:
                    seen[ident] = len(rows)
                    rows.append(row)
                elif key == "axisCoverage" and isinstance(row, dict) and rb.axis_unjudged(row) and not rb.axis_unjudged(rows[seen[ident]]):
                    rows[seen[ident]] = row   # 병합본이 여럿이면 판정 안 한 축 행을 남긴다 — 앞 병합본의 판정이 뒤 병합본의 gap 을 가리지 않는다
        if rows:
            fill[key] = rows
    if fill:
        try:   # review.json 칸과 같은 모양 검사(F-584 affects 포함) — 병합본에서 온 행도 같은 렌더러를 탄다
            validate({"verdict": "-", "issues": [], **fill})
        except InputError as e:
            raise InputError(f"병합본({' · '.join(rel for rel, _ in docs)}) 행 — {e}")
    return fill


def matrix_vote_warns(review: dict, docs: list) -> list:
    """Votes 2/2 인데 귀속이 both 가 아닌 행의 WARN 줄(F-915 — 관찰 기각 · 대안만 겹친 것을 표로 셌다 · 1/2 규칙은 `modules/peer-review-gates.md` § 9)."""
    import check_synthesized   # 잎 모듈 — run_render 가 scripts 폴더를 sys.path 에 넣었다
    return [f"Confidence Matrix 행 {line[:60]!r} 이 Votes 2/2 인데 병합본 귀속이 both 가 아니다("
            + ", ".join(f"{x} {a or '관찰(그룹 밖)'}" for x, a in ids.items())
            + ") — 관찰 기각 · 대안만 겹친 것은 표가 아니다 · 1/2 로 적는다(F-915)" for line, ids in check_synthesized.matrix_vote_rows(review, docs)]


PEER_MARKERS = ("target.json", "base-sha.txt")   # 피어 리뷰 gather 산출물 — 이 폴더는 Tier 가 정해진 리뷰다(--no-tier 거부)
PEER_KEYS = ("gptPass", "curate", "candidates", "excluded", "target", "premiseChecks", "runtimeAxes", "pluginRefsRead")   # fz-review 최소 꼴(--example)에 없는 피어 리뷰 칸


def no_tier_refusal(review: dict, base: Path) -> list:
    """--no-tier 를 받지 않을 사유 — 이 폴더의 tier.txt · 피어 리뷰 표지 · 상위 3단계의 tier.txt(하위 폴더 사본 재렌더) · 피어 리뷰 전용 칸.
    ponytail: 상위는 3단계까지만 본다 — 더 깊은 사본은 피어 리뷰 칸 검사가 잡는다(사본은 review.json 을 그대로 옮긴다)."""
    marks = [n for n in ("tier.txt",) + PEER_MARKERS if (base / n).exists()]
    marks += [f"{up.name}/tier.txt(상위)" for up in list(base.parents)[:3] if (up / "tier.txt").exists()]
    marks += [f"review.{k}" for k in PEER_KEYS if k in review]
    return marks


def input_stage(review: dict, base: Path, no_tier: str | None = None) -> tuple:
    """공통 입력 단계(C-9 · REV2-007) — 큐레이션 여부와 무관하게 렌더 전에 부른다(`--no-curate` 렌더도). (ctx, WARN 목록).

    판정 한계 보존 → 브리프 결속(brief_status · Tier ≥ 2 면 intent_echo_ok) 순 — 위반은 Reject(exit 1), 읽지 못함은 InputError(exit 2).
    통과하면 ctx = {fill: 병합본에서 채울 판정 한계 행, ci: ci-status.md 첫 줄, stale: 낡은 닻, test_skip: skipped.md 의 test-run 사유}. 판정은 review_brief(검사기 · 정문 슬롯
    검사와 같은 함수)에 맡긴다. tier 는 check_evidence_slots.tier_file(int | None)을 그대로 넘긴다."""
    try:
        import review_brief as rb   # 잎 모듈 — run_render 가 scripts 폴더를 sys.path 에 넣었다
        from check_evidence_slots import skipped_ids, tier_file
        from fz_readers import first_n
    except Exception as e:   # noqa: BLE001 — 공용 판정을 못 부르면 통과가 아니라 판정 불가다
        raise InputError(f"공용 판정 모듈을 불러오지 못했다 — {type(e).__name__}: {e}")
    try:
        bad = rb.limits_preserved(review, str(base))
    except rb.Unrun as e:   # 못 읽음 = 판정 불가 — merged_fill 과 같은 exit 2(F-780 m10)
        raise InputError(f"판정 한계 보존(C-7) — {e}")
    if bad:
        raise Reject("판정 한계 보존(C-7) — " + first_n(bad, 3, " · ") + " (키를 빼면 렌더러가 병합본에서 읽는다)")
    if no_tier is not None:   # Tier 가 없는 호출자(fz-review --render)의 명시 면제 — 피어 리뷰 폴더에서는 받지 않는다(F-764 abstain 구멍)
        marks = no_tier_refusal(review, base)
        if not no_tier.strip() or marks:
            raise InputError("--no-tier 는 Tier 가 없는 리뷰(fz-review)의 면제다 — 사유가 비었거나 피어 리뷰 작업 폴더 표지가 있다"
                             f"({' · '.join(marks) or '사유 없음'}) · 피어 리뷰는 tier.txt 로 Tier 의무를 판정한다")
        tier = 0   # Tier 의무 없음 — 브리프는 목표 절이 있을 때만(brief_status 와 같은 규칙)
    else:
        try:
            tier = tier_file(str(base))
        except OSError as e:
            raise InputError(f"tier.txt 를 읽지 못했다 — {e}")
    if tier is None:
        raise InputError("tier.txt 가 없거나 Tier 를 읽지 못했다(형식 밖 · 값이 엇갈림) — Tier 의무를 판정할 수 없다(검사기와 같은 규칙 · 하위 폴더 사본(vN · post-N)에서 다시 돌리면 작업 폴더의 tier.txt 를 함께 복사한다)")
    required, ok, why = rb.brief_status(str(base), tier)
    if not ok:
        raise Reject("브리프 결속 — " + first_n(why, 3, " · "))
    if rb.is_deep(tier):
        eok, ewhy = rb.intent_echo_ok(str(base))
        if not eok:
            raise Reject(f"의도 글 결속(Tier {tier}) — " + first_n(ewhy, 3, " · "))
    warn = []
    ctx = {"fill": merged_fill(review, base), "ci": None, "stale": [], "test_skip": skipped_ids(str(base)).get("test-run")}
    if isinstance(review.get("matrix"), str) and isinstance(review.get("candidates"), list):
        warn += matrix_vote_warns(review, rb.merged_docs(review, base)[0])
    cp = base / CI_STATUS
    if cp.is_file():
        try:
            first = cp.read_text(encoding="utf-8").split("\n", 1)[0].rstrip()
        except (OSError, ValueError) as e:
            first = f"CI 신호: 확인 불가 — {CI_STATUS} 를 읽지 못했다({type(e).__name__})"
        ctx["ci"] = first or f"CI 신호: 확인 불가 — {CI_STATUS} 첫 줄이 비었다"
    elif (lambda t: isinstance(t, dict) and t.get("kind") == "pr")(rb.load_json(str(base / "target.json"))):   # 알리기만 한다(F-780 m6) · 객체 아니면 건너뛴다
        warn.append(f"리뷰 대상이 PR 인데 {CI_STATUS} 가 없다 — 리포트에 CI 신호 줄이 빠진다(gather 를 PR 로 다시 돌리면 생긴다)")
    if required:   # ⛔ 필수 · 결속 확인된 brief 만 — 목표 절이 없는 리뷰에 남은 옛 brief-check 의 낡은 닻을 싣지 않는다
        doc = rb.load_json(str(base / BRIEF_CHECK))
        stale = doc.get("stale") if isinstance(doc, dict) else None
        ctx["stale"] = [s for s in stale if isinstance(s, str) and s] if isinstance(stale, list) else []
    return ctx, warn


def run_render(a) -> int:
    d = Path(a.out_dir)

    def fail(code: int, msg: str) -> int:
        for f in OUTPUTS:
            (d / f).unlink(missing_ok=True)   # ⛔ 실패한 렌더 뒤에 이전 실행의 산출물이 남으면 지금 리뷰로 오인해 게시한다
        print(msg, file=sys.stderr)
        return code

    try:
        review = json.loads(Path(a.review).read_text(encoding="utf-8"))
        diff_text = Path(a.diff).read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError) as e:
        return fail(UNRUN, f"UNRUN: 입력을 읽지 못했다 — {e}")
    curated = isinstance(review, dict) and "excluded" in review
    if getattr(a, "require_curation", False) and getattr(a, "no_tier", None) is not None:
        return fail(UNRUN, "UNRUN: --no-tier 는 --require-curation(피어 리뷰 큐레이션 경로)과 함께 쓰지 않는다 — Tier 의무를 건너뛰는 길이 된다(F-764)")
    if getattr(a, "require_curation", False) and not curated:
        return fail(REJECT, "REJECT: --require-curation — excluded 키가 없다(Curate 를 건너뛴 리뷰다 · --no-curate 면 이 플래그 없이 렌더한다)")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    ctx = None
    if isinstance(review, dict):   # 객체가 아닌 입력은 render 의 validate 가 입력 불가(exit 2)로 거른다
        try:
            ctx, warn = input_stage(review, Path(a.review).resolve().parent, getattr(a, "no_tier", None))
        except Reject as e:
            return fail(REJECT, f"REJECT: {e}")
        except InputError as e:
            return fail(UNRUN, f"UNRUN: {e}")
        except Exception as e:   # noqa: BLE001 — 예외도 fail() 로 — 이전 실행의 payload · 리포트가 지금 리뷰로 남으면 게시된다
            return fail(UNRUN, f"UNRUN: 공통 입력 단계 예외 — {type(e).__name__}: {e}")
        for w in warn:
            print(f"WARN {w}", file=sys.stderr)
    curation = None
    if curated:
        try:
            validate(review)   # 공통 계약 먼저 — 깨진 site 가 큐레이션 검사 안에서 예외로 터지지 않게
        except InputError as e:
            return fail(UNRUN, f"UNRUN: {e}")
        import check_comment_worthy as ccw   # 렌더 전에 코멘트 가치 계약 — 위반 · 판정 불가면 파일을 쓰지 않는다
        from fz_readers import first_n
        try:
            code, bad, warn, curation = ccw.check_review(review, Path(a.review).resolve().parent)
        except Exception as e:   # noqa: BLE001 — 예외도 fail() 로 — 이전 실행의 payload · 리포트가 지금 리뷰로 남으면 게시된다
            return fail(UNRUN, f"UNRUN: 코멘트 가치 검사 예외 — {type(e).__name__}: {e}")
        for w in warn:
            print(f"WARN {w}", file=sys.stderr)
        if code:
            return fail(REJECT if code == ccw.VIOLATION else UNRUN,
                        ("REJECT" if code == ccw.VIOLATION else "UNRUN") + ": 코멘트 가치 검사 — " + first_n(bad, 5, " · "))
        try:
            curation["prethread"] = prethread_info(Path(a.review).resolve().parent, ccw, Path(a.diff), review.get("excluded"))
        except Exception as e:   # noqa: BLE001 — 실패도 fail() 로 — 이전 실행의 산출물이 지금 리뷰로 남지 않게
            return fail(UNRUN, f"UNRUN: 기존 스레드 대비 독립 발견 계산 예외 — {type(e).__name__}: {e}")
    want = getattr(a, "head_sha", None)
    if want is not None:          # ⛔ 넘긴 빈 값(`"$(gh pr view …)"` 조회 실패)은 생략이 아니다 — 대조를 건너뛰면 아무 head 에나 게시된다
        want = want.strip()
        sides = [(k, v) for k, v in ((("pr.headSha", (review.get("pr") or {}).get("headSha")),
                                      ("target.sha", (review.get("target") or {}).get("sha"))) if isinstance(review, dict) else ())
                 if isinstance(v, str) and v.strip()]
        # 채워진 칸 전부와 맞아야 한다 — Curate 는 target.sha 로 근거를 대조했다. pr.headSha 만 새 head 로 바뀌면 옛 근거가 새 head 에 게시된다
        off = [f"{k} {v[:12]}" for k, v in sides if min(len(want), len(v)) < 7 or want[:min(len(want), len(v))] != v[:min(len(want), len(v))]]
        if not want:
            return fail(REJECT, "REJECT: --head-sha 가 비었다 — 지금 head 조회가 실패했다(빈 값은 대조 생략이 아니다 · F-068)")
        if not sides or off:
            return fail(REJECT, f"REJECT: 게시 직전 head {want[:12]} ≠ 리뷰 대상 {' · '.join(off) or '(review 에 pr.headSha · target.sha 없음)'} — "
                                "리뷰 중 대상이 바뀌었다(force-push 등). `git log --oneline 대상..지금` 으로 차이를 먼저 보고 다시 리뷰한다(F-068)")
    cost = None
    if isinstance(review, dict) and isinstance(review.get("costLog"), str):
        cp = Path(a.review).resolve().parent / review["costLog"]
        try:
            cost = json.loads(cp.read_text(encoding="utf-8"))
            if not isinstance(cost, dict):
                raise ValueError("객체가 아니다")
        except (OSError, ValueError) as e:
            return fail(UNRUN, f"UNRUN: costLog {cp} 를 읽지 못했다 — {e} · `## 실측 비용` 절을 그릴 수 없다(⛔ 통과 아님 · F-212)")
    try:
        out = render(review, diff_text, curation, cost, ctx)
    except InputError as e:
        return fail(UNRUN, f"UNRUN: {e}")
    except Reject as e:
        return fail(REJECT, f"REJECT: {e}")
    if getattr(a, "lang", None) == "ko":
        ratio = hangul_ratio(review)
        if ratio < LANG_MIN:
            return fail(REJECT, f"REJECT: --lang ko 인데 리포트 산문의 한글 비율 {ratio:.0%} < {LANG_MIN:.0%} — 사용자 대면 산출물은 프로젝트 언어로 쓴다"
                                "(에이전트 지시 언어와 별개 축이다 · F-020)")
    try:
        synth = synth_update(d / "synthesized-issues.json", review)
    except (OSError, ValueError) as e:
        return fail(UNRUN, f"UNRUN: synthesized-issues.json 을 읽지 못했다 — {e} (파생 산출물을 맞출 수 없다 · F-201)")
    d.mkdir(parents=True, exist_ok=True)
    (d / "review-report.md").write_text(out["review-report.md"], encoding="utf-8")
    (d / "pr-comments.md").write_text(out["pr-comments.md"], encoding="utf-8")
    (d / "render-preview.json").write_text(json.dumps(out["preview"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if out["payload"]:
        (d / "payload.json").write_text(json.dumps(out["payload"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        (d / "payload.json").unlink(missing_ok=True)   # ⛔ 이전 실행의 payload 가 남아 게시되면 지금 리뷰와 다른 내용이 올라간다
    if synth is not None:
        _atomic(d / "synthesized-issues.json", json.dumps(synth, ensure_ascii=False, indent=2) + "\n")
    if (d / "review-index.md").is_file():   # Lead 가 Synthesize CHECKPOINT 에서 만든 인덱스만 고친다 — 없으면 만들지 않는다(산출물 집합 그대로)
        _atomic(d / "review-index.md", index_text(d / "review-index.md", review, out["preview"]))
    p = out["preview"]
    print(f"렌더 — 이슈 {p['issues']}건 · 인라인 {len(p['inline'])}건(파일 {len(p['byFile'])}) · 리포트만 {len(p['reportOnly'])}건 · "
          f"event {p['event']} · payload {'있음' if out['payload'] else '없음(pr.headSha 없음)'}")
    print("확인 필요 — " + " · ".join(p["reasons"]) if p["confirmRequired"] else "확인 게이트 해당 없음")
    print(f"→ {d}/  " + " · ".join(f for f in OUTPUTS if (d / f).exists()))
    return OK


CODE_SPAN = re.compile(r"`[^`]*`|https?://\S+")


def hangul_ratio(r: dict) -> float:
    """Lead 가 쓴 산문 칸의 한글 비율 — 한글 / (한글 + 라틴 글자). 백틱 코드 · URL 은 뺀다. 산문이 없으면 1.0(판정할 것 없음)."""
    parts = [r.get("verdict"), r.get("severityNote")] + list(r.get("strengths") or [])
    for i in r.get("issues") or []:
        parts += [i.get("what"), i.get("suggestion"), i.get("comment")]
    text = CODE_SPAN.sub(" ", " ".join(p for p in parts if isinstance(p, str)))
    ko = sum("\uac00" <= ch <= "\ud7a3" for ch in text)
    en = sum(ch.isascii() and ch.isalpha() for ch in text)
    return 1.0 if ko + en == 0 else ko / (ko + en)


SYN_FINAL = ("severity_final", "finalSeverity", "effectiveSeverity")


def synth_update(path: Path, r: dict):
    """synthesized-issues.json 을 렌더한 판정에 맞춘 새 객체(없으면 None) — 같은 id · covers 묶음 · excluded 를 본다(F-201)."""
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("issues") if isinstance(data, dict) and isinstance(data.get("issues"), list) else \
        data.get("candidates") if isinstance(data, dict) and isinstance(data.get("candidates"), list) else None
    if items is None:
        raise ValueError("issues[] · candidates[] 가 없다")
    want = {}
    for i in r.get("issues") or []:
        disp = "question" if i.get("kind") == "intent-question" else "include"
        for k in [i["id"]] + [c for c in i.get("covers") or [] if isinstance(c, str)]:
            want[k] = (disp, i["severity"], None)
    for x in r.get("excluded") or []:          # 묶음 카드는 covers 의 후보까지 같은 처분 — 리포트가 묶음 전체를 뺀다
        if isinstance(x, dict) and isinstance(x.get("id"), str):
            for k in [x["id"]] + [c for c in x.get("covers") or [] if isinstance(c, str)]:
                want.setdefault(k, (f"exclude:{x.get('code')}", None, x.get("reason")))
    for x in r.get("dismissed") or []:   # Lead 기각 — 사유와 함께 남긴다(F-517)
        want.setdefault(x["id"], ("exclude", None, x["reason"]))
    for it in items:
        if not isinstance(it, dict) or it.get("id") not in want:
            continue
        disp, sev, why = want[it["id"]]
        if it.get("disposition") not in (None, disp):
            it.setdefault("disposition_initial", it["disposition"])
        it["disposition"] = disp
        if why:
            it["disposition_reason"] = why
        if sev:
            # 최종 별칭이 둘 이상이면 전부 고친다 — 하나만 고치면 별칭끼리 어긋나 check_synthesized 가 충돌로 거부한다(F-201 · ISSUE-202624)
            keys = [k for k in SYN_FINAL if k in it]
            if not keys and any(k in it for k in ("severity_raw", "rawSeverity")):
                keys = ["severity"]  # 원본 칸을 따로 적은 Lead 모양에서는 `severity` 가 최종 칸이다(check_synthesized.normalize 와 같은 규칙)
            now = it.get(keys[0]) if keys else it.get("severity")
            if any(it.get(k) != sev for k in keys or ["severity_final"]):
                if now is not None and now != sev:
                    it.setdefault("severity_initial", now)
                for k in keys or ["severity_final"]:
                    it[k] = sev
    return data


def index_text(path: Path, r: dict, preview: dict) -> str:
    """review-index.md — 렌더 블록만 새로 쓰고 Lead 가 쓴 나머지(Phase · Artifacts)는 그대로 둔다(F-201 · F-068 대상 head)."""
    pr = r.get("pr") or {}
    head = pr.get("headSha") or (r.get("target") or {}).get("sha") or "—"
    rows = [f"- {i['id']} [{i['severity']}]" for i in sorted(r["issues"], key=lambda i: SEVERITIES.index(i["severity"]))]
    block = "\n".join([INDEX_BEGIN, "## 렌더 결과 (render_review.py — 다시 렌더하면 이 블록을 덮는다)", "",
                       f"- 대상 head: {head}", f"- 판정: {r['verdict'].strip()}",
                       f"- 이슈 {len(rows)}건 · 제외 {len(r.get('excluded') or [])}건 · 인라인 {len(preview['inline'])}건",
                       *rows, INDEX_END])
    old = path.read_text(encoding="utf-8")
    b, e = old.find(INDEX_BEGIN), old.find(INDEX_END)
    if b >= 0 and e > b:
        return old[:b] + block + old[e + len(INDEX_END):]
    return old.rstrip("\n") + "\n\n" + block + "\n"


def _atomic(path: Path, text: str) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


# ── self-test ──────────────────────────────────────────────────────────────
SELF_DIFF = """diff --git a/src/a.swift b/src/a.swift
--- a/src/a.swift
+++ b/src/a.swift
@@ -10,3 +10,5 @@
 l10
+l11
+l12
 l13
 l14
@@ -30,2 +32,3 @@
 l32
+l33
 l34
diff --git a/src/b.swift b/src/b.swift
--- a/src/b.swift
+++ b/src/b.swift
@@ -1,2 +1,3 @@
 k1
+k2
 k3
"""

# --example 이 내는 최소 review JSON — 지점은 SELF_DIFF 의 앵커 가능한 줄이라 self-test 가 이 객체를 그대로 렌더한다
EXAMPLE = {
    "verdict": "코멘트 수준 — 머지를 막을 결함은 없다",
    "event": "COMMENT",
    "pr": {"number": 7, "headSha": "abc123"},
    "strengths": ["변경 범위가 요구사항과 맞는다"],
    "issues": [
        {"id": "A1", "severity": "major", "origin": "regression", "confidence": 90, "foundBy": ["arch", "gpt"],
         "what": "무엇이 왜 문제인지(WHY 포함)", "suggestion": "어떻게 고칠지",
         "comment": "PR 코멘트 톤 본문 — 없으면 what + suggestion 을 쓴다",
         "sites": [{"path": "src/a.swift", "start": 11, "end": 12, "expect": "l11"}]},
        {"id": "Q1", "severity": "minor", "what": "한 줄 지적", "sites": [{"path": "src/b.swift", "start": 2, "end": 2, "note": "조각 설명", "expect": "k2"}]},
    ],
}


def self_test() -> int:
    passed = total = 0

    def case(name, ok, detail=""):
        nonlocal passed, total
        total += 1
        passed += bool(ok)
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f" — {detail}"))

    def site(path, start, end, **kw):
        kw.setdefault("expect", "k" if path.endswith("b.swift") else "l")   # F-069 — 셀이 따로 재지 않는 자리는 줄 접두 글자
        return dict(path=path, start=start, end=end, **kw)

    def review(issues, **kw):
        return {"pr": {"number": 7, "headSha": "abc123"}, "verdict": "코멘트 수준", "strengths": ["s1"], "issues": issues, **kw}

    base = [{"id": "A1", "severity": "major", "origin": "regression", "confidence": 90, "foundBy": ["arch", "gpt"],
             "what": "w1", "suggestion": "g1", "comment": "c1", "sites": [site("src/a.swift", 11, 12)]},
            {"id": "Q1", "severity": "minor", "what": "w2", "sites": [site("a.swift", 33, 33)]},
            {"id": "S1", "severity": "suggestion", "what": "w3", "sites": [site("src/a.swift", 20, 25, quote="let x = 1")]}]

    def ids_of(out):
        rep = set(MARK_RE.findall(out["review-report.md"]))
        com = set(MARK_RE.findall(out["pr-comments.md"]))
        pay = {m for c in out["payload"]["comments"] for m in MARK_RE.findall(c["body"])} | set(out["preview"]["reportOnly"])
        return rep, com, pay

    def by_id(out, iid):
        return [c for c in out["payload"]["comments"] if MARK.format(iid) in c["body"]]

    tmp = Path(tempfile.mkdtemp(prefix="render-review-"))
    (tmp / "tier.txt").write_text("TIER=0 (fixture)\n", encoding="utf-8")   # 기본 Tier 0 — tier.txt 없음 = 판정 불가
    diff = tmp / "d.patch"
    diff.write_text(SELF_DIFF, encoding="utf-8")

    def cli_anchor(s):
        t = [{"path": s["path"], "start": s["start"], "end": s["end"], "side": s.get("side", "RIGHT")}]
        r = subprocess.run([sys.executable, str(ANCHORS), "--diff", str(diff), "--targets", json.dumps(t)], capture_output=True, text=True)
        return json.loads(r.stdout)["anchorable"] if r.returncode == 0 else None

    def main_exit(obj, out_dir, raw=None):
        f = tmp / f"in-{out_dir}.json"
        f.write_text(raw if raw is not None else json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, __file__, "--review", str(f), "--diff", str(diff), "--out-dir", str(tmp / out_dir)],
                           capture_output=True, text=True)
        return r.returncode, sorted(p.name for p in (tmp / out_dir).glob("*")) if (tmp / out_dir).exists() else []

    tests = []

    def t_ids():
        rep, com, pay = ids_of(render(review(base), SELF_DIFF))
        case("id-sets — 리포트 · 코멘트 · payload(인라인 ∪ reportOnly) 의 이슈 id 집합이 같다",
             rep == com == pay == {"A1", "Q1", "S1"}, (rep, com, pay))

    def t_anchor():
        out = render(review(base), SELF_DIFF)
        got = [(c["path"], c.get("start_line", c["line"]), c["line"], c["side"]) for c in out["payload"]["comments"]]
        want = []
        for row in out["preview"]["inline"]:
            s = next(i for i in base if i["id"] == row["id"])["sites"][row["site"]]
            a = cli_anchor(s)[s.get("pick", 0)]
            want.append((a["path"], a["start_line"], a["line"], a["side"]))
        case("anchors — 인라인 앵커가 diff_anchors.py CLI 결과와 같다(basename 은 diff 경로로 풀린다)",
             got == want and got[1][0] == "src/a.swift", (got, want))

    def t_lines():
        out = render(review(base), SELF_DIFF)
        a1, q1 = by_id(out, "A1")[0], by_id(out, "Q1")[0]
        case("multi-line — 다중 라인은 start_line · start_side · line · side 넷",
             (a1.get("start_line"), a1.get("start_side"), a1["line"], a1["side"]) == (11, "RIGHT", 12, "RIGHT"), a1)
        case("single-line — 단일 줄은 line · side 만(start_* 생략)", "start_line" not in q1 and "start_side" not in q1 and q1["line"] == 33, q1)

    def t_body():
        out = render(review(base), SELF_DIFF)
        case("body — top-level body 는 review-report.md 전문", out["payload"]["body"] == out["review-report.md"])
        sm = "launch smoke — SMOKE PASS · exit 0 · expect 일치 · HEAD abc1234"
        out = render({**review(base), "launchSmoke": sm}, SELF_DIFF)
        rl = out["review-report.md"].splitlines()
        case("launch-smoke — launchSmoke 줄이 판정 바로 뒤 · payload body 에도 같이",
             sm in rl and rl.index(sm) == next(k for k, x in enumerate(rl) if x.startswith("**판정**")) + 2
             and out["payload"]["body"] == out["review-report.md"])
        try:
            render({**review(base), "launchSmoke": 1}, SELF_DIFF)
            case("launch-smoke-type — 문자열이 아니면 거부", False)
        except InputError:
            case("launch-smoke-type — 문자열이 아니면 거부", True)

    def t_na():
        out = render(review(base), SELF_DIFF)
        p = out["preview"]
        case("non-anchorable — diff 밖 지점은 인라인 없이 리포트에만 · 코멘트 문서엔 인용 · 게이트 (b)",
             p["reportOnly"] == ["S1"] and not by_id(out, "S1") and any(r.startswith("(b)") for r in p["reasons"])
             and "let x = 1" in out["pr-comments.md"] and "src/a.swift:20-25" in out["review-report.md"], p)

    def t_pick():
        over = [{"id": "C1", "severity": "major", "what": "w", "sites": [site("src/a.swift", 12, 33)]}]
        try:
            render(review(over), SELF_DIFF)
            refused = False
        except Reject:
            refused = True
        over[0]["sites"][0]["pick"] = 1
        out = render(review(over), SELF_DIFF)
        c = by_id(out, "C1")[0]
        case("overlap-pick — 겹치는 hunk 가 여럿이면 pick 없이 거부 · pick 이 있으면 그 구간과 게이트 (c)",
             refused and (c.get("start_line"), c["line"]) == (32, 33) and any(r.startswith("(c)") for r in out["preview"]["reasons"]),
             (refused, c))
        over[0]["sites"][0]["pick"] = 2
        try:
            render(review(over), SELF_DIFF)
            ok = False
        except Reject:
            ok = True
        case("pick-range — 후보 밖 pick 은 거부", ok)

    def t_event():
        out = render(review(base, event="REQUEST_CHANGES"), SELF_DIFF)
        case("event — COMMENT 밖이면 게이트 (a)", any(r.startswith("(a)") for r in out["preview"]["reasons"])
             and out["payload"]["event"] == "REQUEST_CHANGES")

    def t_split():
        three = {"id": "M1", "severity": "major", "what": "w", "sites": [site("src/a.swift", 11, 12), site("src/a.swift", 33, 33), site("src/b.swift", 2, 2)]}
        two = {"id": "T1", "severity": "minor", "what": "w", "sites": [site("src/a.swift", 11, 12), site("src/b.swift", 2, 2)]}
        out = render(review([three, two]), SELF_DIFF)
        m, t = by_id(out, "M1"), by_id(out, "T1")
        heads = [c["body"].split("\n", 1)[1].split(" ", 1)[0] for c in m]
        case("split — 지점 3개 이상은 [k/N] 코멘트 N개 · 2개는 한 코멘트가 다른 지점을 가리킨다",
             heads == ["[1/3]", "[2/3]", "[3/3]"] and len(t) == 1 and "다른 지점: `src/b.swift:2`" in t[0]["body"], (heads, t))

    def t_carry():
        three = {"id": "M2", "severity": "major", "what": "w", "sites": [site("src/a.swift", 11, 12), site("src/a.swift", 20, 25), site("src/b.swift", 2, 2)]}
        out = render(review([three]), SELF_DIFF)
        m = by_id(out, "M2")
        case("carry — 앵커 불가 조각은 같은 이슈 첫 인라인 조각에 인용한다",
             len(m) == 2 and "[2/3] 전체 논지는" in m[0]["body"] and "관련 코드가 이 PR 의 diff 밖이라" in m[0]["body"]
             and "src/a.swift:20-25" in m[0]["body"], m)
        first_out = {"id": "M3", "severity": "major", "what": "w", "comment": "논지 본문",
                     "sites": [site("src/a.swift", 20, 25), site("src/a.swift", 11, 12), site("src/b.swift", 2, 2)]}
        m = by_id(render(review([first_out]), SELF_DIFF), "M3")
        case("carry-first — 첫 지점이 앵커 불가여도 논지 본문이 인라인 코멘트에 남는다(인용만 옮기면 본문이 사라진다)",
             len(m) == 2 and "논지 본문" in m[0]["body"], m)

    def t_nodiff():
        try:
            render(review(base), "변경 요약만 있고 diff 헤더가 없다\n@@ -1 +1 @@\n-a\n+b\n")
            refused = False
        except InputError:
            refused = True
        case("no-diff-header — `diff --git` 헤더가 없으면 입력 불가(전부 앵커 불가로 떨어뜨려 exit 0 하지 않는다)", refused)

    def t_empty():
        try:
            render({}, SELF_DIFF)
            refused = False
        except InputError:
            refused = True
        case("empty — 빈 JSON 은 입력 불가", refused)

    def t_nopr():
        r = review(base)
        del r["pr"]
        out = render(r, SELF_DIFF)
        case("no-pr — pr.headSha 가 없으면 payload 를 만들지 않는다(리포트 · 코멘트는 만든다)",
             out["payload"] is None and out["preview"]["payload"] is None and "### [major] A1" in out["review-report.md"])

    def t_det():
        a = render(review(base), SELF_DIFF)
        b = render(json.loads(json.dumps(review(base))), SELF_DIFF)
        case("deterministic — 같은 입력은 같은 산출물", a == b)

    def t_limit():
        big = [dict(base[0], what="x" * (BODY_LIMIT + 1))]
        try:
            render(review(big), SELF_DIFF)
            ok = False
        except Reject:
            ok = True
        case("body-limit — body 가 65,536자를 넘으면 거부", ok)

    def t_cli():
        rc_ok, files_ok = main_exit(review(base), "ok")
        rc_empty, files_empty = main_exit(None, "empty", raw="{}")
        rc_blank, files_blank = main_exit(None, "blank", raw="")
        over = [{"id": "C1", "severity": "major", "what": "w", "sites": [site("src/a.swift", 12, 33)]}]
        rc_rej, files_rej = main_exit(review(over), "rej")
        case("cli-exit — 정상 0 · 거부 1 · 빈 JSON 2 · 빈 파일 2 · 실패하면 파일 0개",
             (rc_ok, rc_rej, rc_empty, rc_blank) == (0, 1, 2, 2) and files_ok == sorted(OUTPUTS)
             and files_rej == files_empty == files_blank == [], (rc_ok, rc_rej, rc_empty, rc_blank, files_ok))
        r = review(base)
        del r["pr"]
        f = tmp / "in-ok.json"
        f.write_text(json.dumps(r), encoding="utf-8")
        subprocess.run([sys.executable, __file__, "--review", str(f), "--diff", str(diff), "--out-dir", str(tmp / "ok")], capture_output=True)
        case("stale-payload — headSha 없는 재실행은 이전 payload.json 을 지운다", not (tmp / "ok" / "payload.json").exists())
        rc1, files1 = main_exit(review(base), "same")
        rc2, files2 = main_exit(review(over), "same")
        case("stale-on-failure — 같은 out-dir 에서 실패하면 이전 실행의 산출물 넷을 지운다",
             (rc1, rc2) == (0, 1) and files1 == sorted(OUTPUTS) and files2 == [], (rc1, rc2, files1, files2))

    def t_example():
        r = subprocess.run([sys.executable, __file__, "--example"], capture_output=True, text=True)
        cli = json.loads(r.stdout) if r.returncode == 0 else None
        rep, com, pay = ids_of(render(EXAMPLE, SELF_DIFF))   # render 가 validate 를 먼저 부른다
        want = {i["id"] for i in EXAMPLE["issues"]}
        case("example-roundtrip — --example 출력이 예시 객체와 같고 검증 · 렌더를 통과한다(세 산출물의 이슈 id 일치)",
             cli == EXAMPLE and rep == com == pay == want, (r.returncode, rep, com, pay))

    def t_curated():
        ex = tmp / "curated"
        subprocess.run([sys.executable, __file__, "--example-curated-dir", str(ex)], capture_output=True, text=True)
        args = ["--review", str(ex / "review.json"), "--diff", str(diff), "--require-curation"]
        r = subprocess.run([sys.executable, __file__, *args, "--out-dir", str(tmp / "cur-ok")], capture_output=True, text=True)
        rep = (tmp / "cur-ok" / "review-report.md").read_text(encoding="utf-8") if r.returncode == 0 else ""
        case("curated-report — 예시 묶음이 계약을 통과하고 ① · ③ · 제외 표 · 스레드 대조 줄을 그린다(옛 report 경로는 그대로)",
             r.returncode == 0 and "### ① 이번 PR 버그" in rep and "### ③ 의도 확인 질문" in rep and "## 제외 후보 2건" in rep
             and "## ④ 참고" in rep and "## 기존 스레드 대조" in rep, (r.returncode, r.stderr[-200:]))
        bad = json.loads((ex / "review.json").read_text(encoding="utf-8"))
        bad["issues"][0].pop("evidence")
        (ex / "bad.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, __file__, "--review", str(ex / "bad.json"), "--diff", str(diff), "--out-dir", str(tmp / "cur-bad")],
                           capture_output=True, text=True)
        case("curated-violation — 계약 위반이면 exit 1 · 파일 0", r.returncode == 1 and not any((tmp / "cur-bad").glob("*")), (r.returncode, r.stderr[-200:]))
        f = tmp / "uncur.json"
        f.write_text(json.dumps(review(base), ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, __file__, "--review", str(f), "--diff", str(diff), "--out-dir", str(tmp / "uncur"), "--require-curation"],
                           capture_output=True, text=True)
        case("require-curation — excluded 없는 review 는 exit 1 · 파일 0", r.returncode == 1 and not any((tmp / "uncur").glob("*")), r.returncode)
        rep5 = json.loads((ex / "review.json").read_text(encoding="utf-8"))
        rep5["excluded"].append({"id": "T1", "what": "같은 지적", "code": "E5", "reason": "기존 스레드", "duplicateOf": "77", "reply": "REPLY-DRAFT-MARK"})
        (ex / "e5.json").write_text(json.dumps(rep5, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, __file__, "--review", str(ex / "e5.json"), "--diff", str(diff), "--out-dir", str(tmp / "cur-e5")], capture_output=True, text=True)
        pay = json.loads((tmp / "cur-e5" / "payload.json").read_text(encoding="utf-8")) if r.returncode == 0 else {}
        com = (tmp / "cur-e5" / "pr-comments.md").read_text(encoding="utf-8") if r.returncode == 0 else ""
        case("e5-reply-outside-payload — 답글 초안은 payload.body 에 없고 pr-comments.md 끝에만",
             r.returncode == 0 and "REPLY-DRAFT-MARK" not in pay.get("body", "") and "REPLY-DRAFT-MARK" in com, (r.returncode, r.stderr[-200:]))
        br = json.loads((ex / "review.json").read_text(encoding="utf-8"))
        br.pop("pr")
        br["target"] = {"kind": "branch", "ref": "feature/curate", "sha": br["target"]["sha"]}
        (ex / "branch.json").write_text(json.dumps(br, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, __file__, "--review", str(ex / "branch.json"), "--diff", str(diff), "--out-dir", str(tmp / "cur-br"), "--require-curation"],
                           capture_output=True, text=True)
        case("curated-branch-target — 브랜치 대상(pr 없음 · target.kind branch)은 렌더하고 payload 를 만들지 않는다",
             r.returncode == 0 and (tmp / "cur-br" / "review-report.md").exists() and not (tmp / "cur-br" / "payload.json").exists(), (r.returncode, r.stderr[-200:]))
        broken = json.loads((ex / "review.json").read_text(encoding="utf-8"))
        broken["issues"][0]["sites"][0]["end"] = None
        (ex / "broken.json").write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, __file__, "--review", str(ex / "broken.json"), "--diff", str(diff), "--out-dir", str(tmp / "cur-ok")], capture_output=True, text=True)
        case("curated-broken-site — 깨진 site 는 UNRUN · 이전 산출물을 지운다", r.returncode == 2 and not any((tmp / "cur-ok").glob("*")), (r.returncode, r.stderr[-200:]))

    def t_s8():
        # F-117 · F-517 — 강점 블록 · F-037 — 렌더 경로의 base 대조(check_review 가 review.json 폴더의 base-sha.txt 를 읽는다)
        ex = tmp / "s8"
        subprocess.run([sys.executable, __file__, "--example-curated-dir", str(ex)], capture_output=True, text=True)
        args = ["--review", str(ex / "review.json"), "--diff", str(diff), "--require-curation"]
        r = subprocess.run([sys.executable, __file__, *args, "--out-dir", str(tmp / "s8-ok")], capture_output=True, text=True)
        rep = (tmp / "s8-ok" / "review-report.md").read_text(encoding="utf-8") if r.returncode == 0 else ""
        un = render(review(base, strengthGaps=[{"claim": "s1", "uncovered": "U1"}]), SELF_DIFF)["review-report.md"]
        case("strength-gaps-rendered — 두 렌더러가 강점 바로 아래 못 막는 시나리오를 그린다",
             "- 변경 범위가 요구사항과 맞는다\n  - 못 막는 시나리오 — 목록이 빈 채로" in rep and "- s1\n  - 못 막는 시나리오 — U1" in un, (r.returncode, r.stderr[-200:]))
        plain = render(review(base), SELF_DIFF)["review-report.md"]
        case("uncurated-strings-unchanged — strengthGaps 없는 비큐레이션 리포트는 종전 강점 블록 그대로", plain.endswith("## 긍정적 측면\n\n- s1\n")
             and "못 막는" not in plain, plain[-80:])
        (ex / "base-sha.txt").write_text("feedfacecafe0000000000000000000000000000\n", encoding="utf-8")
        r1 = subprocess.run([sys.executable, __file__, *args, "--out-dir", str(tmp / "s8-sha")], capture_output=True, text=True)
        (ex / "base-sha.txt").write_text(CURATED_BASE_SHA + "\n", encoding="utf-8")
        both = json.loads((ex / "review.json").read_text(encoding="utf-8"))
        both["meta"]["base_sha"] = "2222222222222222"
        for i in both["issues"]:
            i["base_evidence"] = i["base_evidence"].rsplit("@", 1)[0] + "@2222222"
        (ex / "both.json").write_text(json.dumps(both, ensure_ascii=False), encoding="utf-8")
        r2 = subprocess.run([sys.executable, __file__, "--review", str(ex / "both.json"), "--diff", str(diff), "--require-curation",
                             "--out-dir", str(tmp / "s8-both")], capture_output=True, text=True)
        case("render-rejects-base-sha-mismatch — base-sha.txt 와 다른 근거 · meta 와 근거를 함께 바꾼 입력은 exit 1 · 파일 0",
             r1.returncode == 1 and r2.returncode == 1 and not any((tmp / "s8-sha").glob("*")) and not any((tmp / "s8-both").glob("*")),
             (r1.returncode, r2.returncode, r1.stderr[-160:]))

    def cli_run(rv, out, *extra):
        f = tmp / f"{out}.json"
        f.write_text(json.dumps(rv, ensure_ascii=False), encoding="utf-8")
        return subprocess.run([sys.executable, __file__, "--review", str(f), "--diff", str(diff), "--out-dir", str(tmp / out), *extra],
                              capture_output=True, text=True)

    def files_in(out):
        return sorted(q.name for q in (tmp / out).glob("*")) if (tmp / out).is_dir() else []

    def t_round2():
        # F-212 — 발견 축 집계 · 실측 비용(규칙끼리 충돌: tiers.md 는 두 절을 요구하는데 렌더 경로에 받을 키가 없었다)
        ax = json.loads(json.dumps(base))
        ax[0]["axis"] = "correctness"
        rep = render(review(ax), SELF_DIFF)["review-report.md"]
        case("f212-axes-section — axis 가 있으면 발견 축 집계 표(0건 축 행 유지 · axis 없음 = other)",
             "## 발견 축 집계" in rep and "| correctness | 1 |" in rep and "| direction | 0 |" in rep and "| other | 2 |" in rep, rep[-300:])
        plain = render(review(base), SELF_DIFF)["review-report.md"]
        case("f212-axes-absent-unchanged — axis 없는 비큐레이션 리포트는 표를 넣지 않는다(옛 바이트)", "발견 축 집계" not in plain, plain[-120:])
        (tmp / "cost-log.json").write_text(json.dumps({"tier": {"selected": 1}, "tokens": {"total": 41000, "method": "actual"},
                                                       "duration_ms": 125000, "phases_ms": {"gather": 30000, "analyze": 60000},
                                                       "issues": {"major": 1, "minor": 1}}), encoding="utf-8")
        r = cli_run(review(base, costLog="cost-log.json"), "cost-ok")
        rep = (tmp / "cost-ok" / "review-report.md").read_text(encoding="utf-8") if r.returncode == 0 else ""
        case("f212-cost-section — costLog 가 가리키는 cost-log.json 으로 실측 비용 절을 그린다",
             r.returncode == 0 and "## 실측 비용" in rep and "- Tier: 1" in rep and "- Total tokens: 41000" in rep and "2분 5초" in rep,
             (r.returncode, r.stderr[-200:]))
        r = cli_run(review(base, costLog="no-such-cost-log.json"), "cost-miss")
        case("f212-cost-log-missing-unrun — costLog 파일이 없으면 UNRUN(exit 2) · 파일 0", r.returncode == 2 and files_in("cost-miss") == [],
             (r.returncode, r.stderr[-200:]))
        # 문자열이 아닌 matrix 는 입력 오류다 — 예외로 죽으면 exit 1(거부)로 읽히고 이전 렌더의 산출물이 그대로 남는다
        ok0 = cli_run(review(base), "matrix-bad")
        r = cli_run(review(base, matrix=["| a |"]), "matrix-bad")
        case("matrix-not-string-unrun — matrix 가 문자열이 아니면 UNRUN(exit 2) · 이전 렌더의 산출물도 지운다",
             ok0.returncode == 0 and r.returncode == 2 and files_in("matrix-bad") == [], (ok0.returncode, r.returncode, r.stderr[-200:]))

        def shape(v):
            try:
                render(review(base, matrix=v), SELF_DIFF)
                return "R"
            except InputError:
                return "E"
            except Exception:
                return "C"
        got = "".join(shape(v) for v in (["x"], [], {"a": 1}, {}, 0, 5, False, True)) + " " + "".join(shape(v) for v in ("", None, "| a |"))
        case("matrix-type-table — list · dict · 숫자 · bool 은 비어 있든 0 · False 든 입력 오류(E), 빈 문자열 · None · 문자열은 렌더(R)",
             got == "EEEEEEEE RRR", got)
        # F-201 — 재평가 뒤 파생 산출물(인덱스 · 구조화 JSON)도 같은 판정으로
        d = tmp / "reeval"
        d.mkdir()
        (d / "tier.txt").write_text("TIER=0 (fixture)\n", encoding="utf-8")
        (d / "review-index.md").write_text("# review-index\n\n- Phase: Deliver\n", encoding="utf-8")
        (d / "synthesized-issues.json").write_text(json.dumps({"issues": [{"id": "A1", "severity": "major", "disposition": "include"},
                                                                          {"id": "Z9", "severity": "minor", "disposition": "include"}]}),
                                                   encoding="utf-8")
        r1 = cli_run(review(base), "reeval")
        down = json.loads(json.dumps(base))
        down[0]["severity"] = "minor"
        r2 = cli_run(review(down), "reeval")
        idx = (d / "review-index.md").read_text(encoding="utf-8")
        case("f201-index-rerendered — 재평가 렌더가 review-index.md 렌더 블록을 덮는다(Lead 줄 유지 · 블록 하나 · 대상 head)",
             (r1.returncode, r2.returncode) == (0, 0) and idx.count(INDEX_BEGIN) == 1 and "- A1 [minor]" in idx and "- A1 [major]" not in idx
             and "- Phase: Deliver" in idx and "- 대상 head: abc123" in idx, (r1.returncode, r2.returncode, idx[-300:]))
        syn = json.loads((d / "synthesized-issues.json").read_text(encoding="utf-8"))
        a1, z9 = (next(x for x in syn["issues"] if x["id"] == k) for k in ("A1", "Z9"))
        ccode = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "check_synthesized.py"), str(d / "synthesized-issues.json")],
                               capture_output=True, text=True).returncode
        case("f201-synthesized-rerendered — synthesized-issues.json 의 최종 severity 를 렌더 판정으로 다시 쓰고 처음 값을 보존한다(남의 id 무변경 · 계약 통과)",
             a1.get("severity_final") == "minor" and a1.get("severity_initial") == "major" and z9 == {"id": "Z9", "severity": "minor", "disposition": "include"}
             and not any(d.glob(".*.tmp")) and ccode == 0, (a1, z9, ccode))
        # F-068 — 게시 직전 head 대조
        rv = review(base)
        rv["pr"] = {"number": 7, "headSha": "abc1234def"}
        r = cli_run(rv, "head-bad", "--head-sha", "deadbeef00")
        case("f068-head-mismatch-refused — --head-sha 가 리뷰 대상 sha 와 다르면 exit 1 · 파일 0",
             r.returncode == 1 and "≠" in r.stderr and files_in("head-bad") == [], (r.returncode, r.stderr[-200:]))
        r = cli_run(rv, "head-ok", "--head-sha", "abc1234def0000000000")
        case("f068-head-match-ok — 같은 head(접두 일치)는 렌더한다", r.returncode == 0, (r.returncode, r.stderr[-200:]))
        r = cli_run(rv, "head-empty", "--head-sha", "")
        case("f068-empty-head-refused — 넘긴 빈 --head-sha(조회 실패)는 생략이 아니라 거부 · 파일 0",
             r.returncode == 1 and "비었다" in r.stderr and files_in("head-empty") == [], (r.returncode, r.stderr[-200:]))
        rt = review(base, target={"kind": "pr", "ref": "pr-7", "sha": "aaaaaaa1111"})
        rt["pr"] = {"number": 7, "headSha": "bbbbbbb2222"}
        r = cli_run(rt, "head-target", "--head-sha", "bbbbbbb2222")
        case("f068-target-sha-also-checked — pr.headSha 만 새 head 와 맞고 target.sha(근거 대조 head)가 다르면 거부",
             r.returncode == 1 and "target.sha aaaaaaa1111" in r.stderr and files_in("head-target") == [], (r.returncode, r.stderr[-200:]))
        # F-069 — 게시 코멘트 전건 줄 대조(minor · suggestion 포함)
        def rejected(rs):
            try:
                render(review(rs), SELF_DIFF)
                return ""
            except Reject as e:
                return str(e)
        wrong = json.loads(json.dumps(base))
        wrong[1]["sites"][0]["expect"] = "zzz"
        miss = json.loads(json.dumps(base))
        del miss[1]["sites"][0]["expect"]
        case("f069-all-posted-anchored — 게시 코멘트(minor 포함)의 expect 가 앵커 줄에 없거나 빠지면 거부",
             "Q1" in rejected(wrong) and "Q1" in rejected(miss), (rejected(wrong)[:120], rejected(miss)[:120]))
        quoted = json.loads(json.dumps(base))
        del quoted[2]["sites"][0]["expect"]
        nopr = review(miss)
        del nopr["pr"]
        case("f069-unposted-no-check — 앵커 불가 지점(인용) · payload 없는 렌더는 expect 를 요구하지 않는다",
             rejected(quoted) == "" and render(nopr, SELF_DIFF)["payload"] is None, rejected(quoted)[:120])
        # F-020 — 사용자 대면 산출물 언어
        en = review(json.loads(json.dumps(base)), verdict="Comment level only - nothing blocks the merge", strengths=["Scope matches the requirement"])
        for i in en["issues"]:
            i["what"] = "The new guard returns an empty array when the input is nil"
            i.pop("comment", None)
            i.pop("suggestion", None)
        r = cli_run(en, "lang-en", "--lang", "ko")
        case("f020-report-language-mismatch — --lang ko 인데 리포트 산문이 영어면 exit 1 · 파일 0",
             r.returncode == 1 and "한글 비율" in r.stderr and files_in("lang-en") == [], (r.returncode, r.stderr[-200:]))
        r = cli_run(review(base), "lang-ko", "--lang", "ko")
        case("f020-korean-report-ok — 한국어 산문(식별자 섞임)은 통과", r.returncode == 0, (r.returncode, r.stderr[-200:]))

    def t_judgment():
        # F-514 · F-559 — 병합 axisCoverage 의 gap 행
        merged = [{"axis": "architecture", "status": "gap", "claude": [{"status": "none", "note": "레이어 위반 없음"}],
                   "gpt": [{"status": "gap", "note": "지침의 의존 방향이 서로 반대라 판정하지 않았다"}]},
                  {"axis": "naming", "status": "none", "claude": [{"status": "none", "note": "규칙 준수"}], "gpt": []},
                  {"axis": "placement", "status": "gap", "claude": [], "gpt": []}]
        rep = render(review(base, axisCoverage=merged), SELF_DIFF)["review-report.md"]
        case("f514-gap-row-rendered — 병합 axisCoverage 의 gap 행을 '판정 안 함' 으로 · 양쪽 근거 · 아무도 안 본 축도 행으로 그린다",
             "## 축 판정" in rep and "| architecture | 판정 안 함 | claude none: 레이어 위반 없음 / gpt gap: 지침의 의존 방향이 서로 반대라 판정하지 않았다 |" in rep
             and "| naming | 위반 없음 |" in rep and "| placement | 판정 안 함 | 어느 입력도 이 축을 보지 않았다 |" in rep, rep[-500:])
        plain = render(review(base), SELF_DIFF)["review-report.md"]
        case("f514-no-coverage-unchanged — 판정 한계 키가 없으면 옛 바이트(세 절 모두 없음)",
             not any(h in plain for h in ("## 축 판정", "## 재지 않은 전제", "## Lead 기각", "**대안**")), plain[-200:])
        # F-448 — 재지 않은 전제
        prem = [{"claim": "새 결제 SDK 에서도 같은 취소 알림이 온다", "why": "렌즈는 옛 SDK 코드만 읽었다", "howToMeasure": "새 SDK 빌드에서 취소 로그",
                 "affects": ["A1"], "lens": "arch"}]
        rep = render(review(base, unverifiedPremises=prem), SELF_DIFF)["review-report.md"]
        case("f448-premises-rendered — unverifiedPremises 를 `## 재지 않은 전제` 절로 · 이유 · 판별 방법 · 기댄 판정이 함께 실린다",
             "## 재지 않은 전제 1건" in rep and "- 새 결제 SDK 에서도 같은 취소 알림이 온다 — 못 잰 이유: 렌즈는 옛 SDK 코드만 읽었다 · 판별: 새 SDK 빌드에서 취소 로그 · 기댄 판정: A1 · 렌즈: arch" in rep,
             rep[-400:])
        # F-584 — affects 가 문자열이면 글자로 쪼개지 않고 입력 불가 · 배열은 그대로 렌더한다
        got = []
        for aff in ("@MainActor 격리 오류", ["A1", ""], 3):
            try:
                render(review(base, unverifiedPremises=[{"claim": "c", "affects": aff}]), SELF_DIFF)
                got.append("통과")
            except InputError as e:
                got.append("affects" in str(e))
            except Exception as e:   # noqa: BLE001 — 검사가 빠지면 렌더 중 TypeError 로 터진다 — 이 셀의 FAIL 로 센다
                got.append(type(e).__name__)
        ok_ = render(review(base, unverifiedPremises=[{"claim": "c", "affects": ["@MainActor 격리 오류"]}, {"claim": "d", "affects": None}]),
                     SELF_DIFF)["review-report.md"]
        case("f584-affects-string-rejected — affects 가 문자열 · 빈 원소 · 배열 아님이면 입력 불가(affects 지목) · 배열 · None 은 렌더(글자 분할 없음)",
             got == [True] * 3 and "기댄 판정: @MainActor 격리 오류" in ok_ and "@, M, a" not in ok_, (got, ok_[-300:]))
        # F-115 — 외부 렌즈 대안 · 추천 원문 이송
        alt = json.loads(json.dumps(base))
        alt[0]["alternatives"] = [{"label": "A: 현재 만료 방식", "description": "그대로 둔다", "pros": ["변경 없음"], "cons": ["누수"]},
                                  {"label": "B: 범위 기반 정리", "description": "화면 범위를 벗어나면 지운다", "pros": [], "cons": []}]
        alt[0]["recommended"] = "B: 범위 기반 정리"
        rep = render(review(alt), SELF_DIFF)["review-report.md"]
        case("f115-alternatives-rendered — 이슈 아래 대안 label · 설명 · 장단점과 추천 label 을 원문 그대로 싣는다",
             "**대안** (외부 렌즈 원문)" in rep and "- A: 현재 만료 방식 — 그대로 둔다 (장점 변경 없음 · 단점 누수)" in rep
             and "- B: 범위 기반 정리 — 화면 범위를 벗어나면 지운다" in rep and "**추천** — B: 범위 기반 정리" in rep, rep[:900])
        para = json.loads(json.dumps(alt))
        para[0]["recommended"] = "범위 정리 방식"
        try:
            render(review(para), SELF_DIFF)
            got = "통과"
        except InputError as e:
            got = str(e)
        case("f115-recommended-must-match-label — 추천을 label 아닌 말로 바꿔 쓰면 입력 불가(재서술 차단)", "recommended" in got and got != "통과", got)
        # F-517 — Lead 기각 관찰
        dis = [{"id": "L9", "what": "상품 클릭 로그가 상품 노출 로그와 같은 키로 두 번 나간다", "reason": "기존 상품 노출 파이프라인 관례와 같다"}]
        rep = render(review(base, dismissed=dis), SELF_DIFF)["review-report.md"]
        d = tmp / "dismiss"
        d.mkdir()
        (d / "tier.txt").write_text("TIER=0 (fixture)\n", encoding="utf-8")
        (d / "synthesized-issues.json").write_text(json.dumps({"issues": [{"id": "L9", "severity": "minor", "disposition": "include"},
                                                                          {"id": "Z8", "severity": "minor", "disposition": "include"}]}),
                                                   encoding="utf-8")
        r = cli_run(review(base, dismissed=dis), "dismiss")
        syn = json.loads((d / "synthesized-issues.json").read_text(encoding="utf-8"))
        l9, z8 = (next(x for x in syn["issues"] if x["id"] == k) for k in ("L9", "Z8"))
        case("f517-dismissal-rendered — dismissed 를 리포트 `## Lead 기각 — 의도 확인 후보` 절과 synthesized disposition exclude + disposition_reason 으로 남긴다",
             "## Lead 기각 — 의도 확인 후보 1건" in rep and "- `L9` — 상품 클릭 로그가 상품 노출 로그와 같은 키로 두 번 나간다 · 기각 사유: 기존 상품 노출 파이프라인 관례와 같다" in rep
             and r.returncode == 0 and l9.get("disposition") == "exclude" and l9.get("disposition_reason") == "기존 상품 노출 파이프라인 관례와 같다"
             and l9.get("disposition_initial") == "include" and z8 == {"id": "Z8", "severity": "minor", "disposition": "include"},
             (r.returncode, r.stderr[-200:], l9, z8))

    def t_synth_sync():
        # F-201 — 파생 산출물 동기화: Lead 별칭 모양(severity_raw + severity=최종) · 묶음 excluded 카드의 covers
        d = tmp / "synth-sync"
        d.mkdir()
        (d / "tier.txt").write_text("TIER=0 (fixture)\n", encoding="utf-8")
        f = d / "synthesized-issues.json"
        f.write_text(json.dumps({"issues": [{"id": "A1", "severity_raw": "major", "severity": "minor", "disposition": "include"},
                                            {"id": "E1", "severity": "minor", "disposition": "include"},
                                            {"id": "C1", "severity": "minor", "disposition": "include"},
                                            {"id": "C2", "severity": "minor", "disposition": "include"}]}), encoding="utf-8")
        syn = synth_update(f, {"issues": [{"id": "A1", "severity": "suggestion"}],
                               "excluded": [{"id": "E1", "code": "E3", "reason": "같은 뿌리", "covers": ["C1", "C2"]}]})
        f.write_text(json.dumps(syn, ensure_ascii=False), encoding="utf-8")
        a1 = syn["issues"][0]
        ccode = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "check_synthesized.py"), str(f)],
                               capture_output=True, text=True)
        case("f201-lead-alias-final-kept — severity_raw 를 적은 Lead 모양은 severity(최종)를 고치고 severity_final 을 새로 만들지 않는다(계약 통과)",
             a1.get("severity") == "suggestion" and a1.get("severity_raw") == "major" and "severity_final" not in a1
             and a1.get("severity_initial") == "minor" and ccode.returncode == 0, (a1, ccode.stdout[-200:]))
        disp = {x["id"]: (x.get("disposition"), x.get("disposition_reason")) for x in syn["issues"][1:]}
        case("f201-excluded-covers-propagated — 묶음 excluded 카드의 covers 후보도 같은 처분 · 사유",
             all(v == ("exclude:E3", "같은 뿌리") for v in disp.values()), disp)
        g = d / "aliases.json"
        g.write_text(json.dumps({"issues": [{"id": "M1", "severity": "major", "severity_final": "major", "effectiveSeverity": "major"}]}),
                     encoding="utf-8")
        renders = []
        for _ in range(2):   # 같은 판정으로 두 번 — 두 번째 렌더가 첫 렌더와 같아야 한다(재평가 뒤 다시 렌더해도 흔들리지 않는다)
            g.write_text(json.dumps(synth_update(g, {"issues": [{"id": "M1", "severity": "minor"}]}), ensure_ascii=False), encoding="utf-8")
            renders.append(g.read_text(encoding="utf-8"))
        m1 = json.loads(renders[0])["issues"][0]
        gcode = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "check_synthesized.py"), str(g)],
                               capture_output=True, text=True)
        case("r3-f201-all-severity-aliases — 최종 별칭(severity_final · effectiveSeverity)이 모두 major 인 후보를 minor 로 재평가하면 둘 다 minor"
             " · 계약 통과 · 두 번째 렌더가 첫 렌더와 같다",
             m1.get("severity_final") == "minor" and m1.get("effectiveSeverity") == "minor" and m1.get("severity_initial") == "major"
             and gcode.returncode == 0 and renders[0] == renders[1], (m1, gcode.stdout[-200:], renders[0] == renders[1]))
        unv = curated_report({"verdict": "v", "excluded": []}, [], {"thread_line": "t", "symbol_check": "제안 식별자 X 미검증"})
        ok_ = curated_report({"verdict": "v", "excluded": []}, [], {"thread_line": "t"})
        und = {"thread_line": "t", "undisposed": [("src/Footer.swift", 78)]}
        got = [curated_report({"verdict": "v", "excluded": []}, [], und), curated_report({"verdict": "v", "excluded": []}, [], und, posted=True)]
        case("f1258-undisposed-file-in-report — 판정 안 한 파일을 로컬 리포트에 절로 남긴다 · 게시 본문과 없는 리뷰에는 절이 없다",
             "## 판정 안 한 파일 1개" in got[0] and "- `src/Footer.swift` (+78)" in got[0] and "판정 안 한 파일" not in got[1] + ok_, got)
        skp = {"verdict": "v", "excluded": [], "fileDispositions": [{"path": "src/Big.swift", "status": "skipped", "note": "도구 한도"},
                                                                     {"path": "src/Seen.swift", "status": "seen", "note": "봤음"}]}
        got = [curated_report(skp, [], {"thread_line": "t"}), curated_report(skp, [], {"thread_line": "t"}, posted=True)]
        got += [report(skp, []), report(skp, [], ctx={"posted": True})]
        case("skipped-file-in-report — 열지 못했다고 적은 파일을 두 로컬 리포트(Curate 켬 · 끔)에 남긴다 · 본 파일과 게시 본문에는 없다",
             all("## 열지 못한 파일 1개" in g and "- `src/Big.swift` — 도구 한도" in g and "src/Seen.swift" not in g for g in (got[0], got[2]))
             and "열지 못한 파일" not in got[1] + got[3] + ok_, got)
        case("f063-unverified-symbols-in-report — 대조 못 한 제안 식별자는 리포트에 미검증으로 남는다",
             "## 제안 식별자 대조" in unv and "미검증" in unv and "제안 식별자 대조" not in ok_, unv[-200:])

    def t_prethread():
        # F-643 — 스레드를 읽기 전 첫 병합본(review_merge.py 가 merged.json 옆에 고정) × existing-threads.json
        ex = tmp / "pre"
        subprocess.run([sys.executable, __file__, "--example-curated-dir", str(ex)], capture_output=True, text=True)
        pdir = tmp / "pre-merge"
        pdir.mkdir()
        (pdir / "tier.txt").write_text("TIER=0 (fixture)\n", encoding="utf-8")
        (pdir / "lead.json").write_text(json.dumps({
            "issues": [{"id": "C1", "severity": "minor", "file": "src/b.swift", "line_range": "2", "discoveryAxis": "correctness",
                        "title": "t", "evidence": "`k2`"}],
            "observations": [{"id": "O1", "file": "a.swift", "line_range": "33", "what": "33행 경계 값", "reason": "도달 경로 없음"}]},
            ensure_ascii=False), encoding="utf-8")
        m = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "review_merge.py"), "--claude", str(pdir / "lead.json"),
                            "--diff", str(diff), "--gpt-unavailable", "시험", "--out", str(pdir / "merged.json")], capture_output=True, text=True)
        pin = (pdir / PRETHREAD).read_bytes() if (pdir / PRETHREAD).is_file() else b""
        nopin = json.dumps(dict(json.loads(pin), prethread={k: v for k, v in json.loads(pin)["prethread"].items() if k != "pinnedAt"}), ensure_ascii=False).encode() if pin else b""
        late = {"fetchedAt": "2099-01-01T00:00:00Z"}   # 첫 병합 뒤에 다시 받은 스레드(F-1243)
        th = {"status": "ok", "reviews": [], "comments": [
            {"id": 104, "path": "src/b.swift", "line": 2, "in_reply_to_id": None},
            {"id": 102, "path": "src/a.swift", "line": None, "original_line": 33, "in_reply_to_id": None},
            {"id": 103, "path": "src/a.swift", "line": 33, "in_reply_to_id": 102},
            {"id": 105, "path": "src/a.swift", "line": 40, "in_reply_to_id": None}]}

        def rend(name, threads, pinned, review="review.json"):
            (ex / "existing-threads.json").unlink(missing_ok=True)
            (ex / PRETHREAD).unlink(missing_ok=True)
            if threads is not None:
                (ex / "existing-threads.json").write_text(json.dumps(dict(late, **threads), ensure_ascii=False), encoding="utf-8")
            if pinned is not None:
                (ex / PRETHREAD).write_bytes(pinned)
            r = subprocess.run([sys.executable, __file__, "--review", str(ex / review), "--diff", str(diff), "--out-dir", str(tmp / name),
                                "--require-curation"], capture_output=True, text=True)
            return r, (tmp / name / "review-report.md").read_text(encoding="utf-8") if r.returncode == 0 else ""
        r, rep = rend("pre-ok", th, pin)
        case("f643-prethread-table — 스레드마다 사전 후보 id | 관찰 id | 없음(병합기가 고정한 merged-prethread.json) · 답글은 행이 아니다 · "
             "line 이 없으면 original_line · 집계 줄 · 기존 스레드 대조 뒤",
             m.returncode == 0 and r.returncode == 0 and "diff 줄 스레드 3개 — 사전 후보 0 · 관찰만 0 · 근접만 2 · 없음 1" in rep
             and "| 104 | `src/b.swift:2` | 근접만 `claude:C1` |" in rep and "| 102 | `src/a.swift:33` | 근접만 `claude:O1` |" in rep
             and "| 105 | `src/a.swift:40` | 없음 |" in rep and "| 103 |" not in rep
             and rep.find("## 기존 스레드 대조") < rep.find("## 기존 스레드 대비 독립 발견"), (m.returncode, m.stderr[-200:], r.returncode, r.stderr[-200:], rep[-600:]))
        # F-999(wave2 S17) — 스레드 파일은 curate/existing-threads.json 이 먼저 · 없으면 옛 자리 · 둘 다 없으면 독립 발견 절이 없다
        def th1(i):
            return {"status": "ok", "reviews": [], "comments": [{"id": i, "path": "src/b.swift", "line": 2, "in_reply_to_id": None}]}
        cur = ex / "curate" / "existing-threads.json"
        cur.parent.mkdir(exist_ok=True)
        cur.write_text(json.dumps(dict(th1(201), **late)), encoding="utf-8")
        rb, repb = rend("pre-both", th1(301), pin)
        cur.unlink()
        rl, repl = rend("pre-legacy", th1(301), pin)
        rn, repn = rend("pre-none", None, nopin)
        sec = "## 기존 스레드 대비 독립 발견"
        case("f999-curate-threads-first — 둘 다 있으면 curate/ 의 스레드만 · 옛 자리만 있으면 그것 · 둘 다 없으면 독립 발견 절 없음",
             rb.returncode == 0 and "| 201 |" in repb and "| 301 |" not in repb and rl.returncode == 0 and "| 301 |" in repl
             and "| 201 |" not in repl and rn.returncode == 0 and sec in repb and sec not in repn,
             (rb.returncode, rl.returncode, rn.returncode, rb.stderr[-200:]))
        rv = json.loads((ex / "review.json").read_text(encoding="utf-8"))
        rv["excluded"] = [dict(x, code="E5", duplicateOf="#0104", reason="같은 스레드의 같은 지적", reply="답글 초안")
                          if x.get("id") == "gpt:G2" else x for x in rv.get("excluded", [])]
        (ex / "review-e5.json").write_text(json.dumps(rv, ensure_ascii=False), encoding="utf-8")
        r5, rep5 = rend("pre-e5r", th, pin, review="review-e5.json")
        case("f776-prethread-render-wires-excluded — 렌더 경로가 review.json 의 excluded(E5)를 표까지 넘긴다(첫 병합본 밖 짝 표시)",
             r5.returncode == 0 and "| 104 | `src/b.swift:2` | 근접만 `claude:C1` · E5 `gpt:G2`(첫 병합본 밖) |" in rep5,
             (r5.returncode, r5.stderr[-300:], rep5[-500:]))
        import check_comment_worthy as ccw
        bdir = tmp / "pre-e5"
        bdir.mkdir()
        (bdir / "existing-threads.json").write_text(json.dumps(th, ensure_ascii=False), encoding="utf-8")
        (bdir / PRETHREAD).write_bytes(pin)
        info = prethread_info(bdir, ccw, diff, [
            {"id": "claude:C1", "code": "E5", "duplicateOf": 104},                       # 근접 + E5 = 같은 지적
            {"id": "claude:O1", "code": "E5", "duplicateOf": 105},                       # 7줄 떨어져도 E5 면 같은 지적(근접은 기준이 아니다)
            {"id": "X9", "code": "E5", "duplicateOf": 102, "covers": ["claude:O9"]},     # 첫 병합본에 없는 지적 — 스레드 뒤에 생겼다
            {"id": "claude:C1", "code": "E8", "duplicateOf": 102}]) or {}                # E5 가 아니면 짝이 아니다
        e5 = "\n".join(prethread_lines({"prethread": info}))
        case("f776-prethread-pairs-by-e5-not-proximity — 짝은 Curate 의 E5(duplicateOf) · 근접만 맞은 후보는 '근접만' 으로 따로 센다 · "
             "E5 가 가리킨 후보가 첫 병합본 밖이면 그렇게 적는다(독립 발견 아님)",
             "diff 줄 스레드 3개 — 사전 후보 1 · 관찰만 1 · 근접만 1 · 없음 0" in e5
             and "| 104 | `src/b.swift:2` | 사전 후보 `claude:C1` |" in e5 and "| 105 | `src/a.swift:40` | 관찰 `claude:O1` |" in e5
             and "| 102 | `src/a.swift:33` | 근접만 `claude:O1` · E5 `claude:O9`(첫 병합본 밖) |" in e5, e5[-700:])
        e5b = "\n".join(prethread_lines({"prethread": prethread_info(bdir, ccw, diff, [
            {"id": "claude:C1", "code": "E5", "duplicateOf": "#0104"},    # '#' · 앞 0 표기
            {"id": "claude:O1", "code": "E5", "duplicateOf": 103}]) or {}}))   # 답글 id → 루트 102
        case("f776-prethread-dup-of-reply-and-hash-normalized — E5 duplicateOf 가 답글 id 면 루트 스레드 행에 · `#<id>` · 앞 0 꼴도 같은 스레드로 센다",
             "| 104 | `src/b.swift:2` | 사전 후보 `claude:C1` |" in e5b and "| 102 | `src/a.swift:33` | 관찰 `claude:O1` |" in e5b, e5b[-500:])
        pay = json.loads((tmp / "pre-ok" / "payload.json").read_text(encoding="utf-8")) if r.returncode == 0 else {"body": "## 기존 스레드 대비"}
        case("f643-prethread-not-posted — 독립 발견 절은 리포트에만 있고 payload.body 에는 없다(내부 측정 · 나머지 본문은 같다)",
             "## 기존 스레드 대비 독립 발견" in rep and "## 기존 스레드 대비" not in pay["body"]
             and pay["body"].split("## 기존 스레드 대조")[0] == rep.split("## 기존 스레드 대조")[0], pay["body"][-300:])
        rbot, repbot = rend("pre-bot", dict(th, botRunning=[{"author": "review-bot", "state": "code_review status=running"}]), pin)
        paybot = json.loads((tmp / "pre-bot" / "payload.json").read_text(encoding="utf-8")) if rbot.returncode == 0 else {"body": "봇 리뷰"}
        case("f910-bot-running-report-only — 봇 진행 중(botRunning)이면 리포트 '기존 스레드 대조' 절에 줄이 있고 게시 body 에는 없다",
             "⚠️ 봇 리뷰 진행 중 — 스레드 대조 불완전(review-bot code_review status=running" in repbot.split("## 기존 스레드 대조")[-1]
             and "봇 리뷰" not in paybot["body"] and "봇 리뷰" not in rep, (rbot.returncode, rbot.stderr[-200:], paybot["body"][-200:]))
        quiet = [rend("pre-zero", {"status": "ok", "reviews": [], "comments": [], "conversation": [{"author": "x", "body": "대화"}]}, pin),
                 rend("pre-reply-only", {"status": "ok", "reviews": [], "comments": [th["comments"][2]]}, pin),
                 rend("pre-unavailable", {"status": "unavailable", "reason": "gh 실패", "comments": []}, pin), rend("pre-no-file", None, nopin)]
        case("f643-prethread-no-threads-no-section — diff 줄 스레드 0개(빈 목록 · 대화 · 답글뿐) · 스레드를 못 읽음 · 파일 없음이면 절이 없다",
             all(q.returncode == 0 and "## 기존 스레드 대비" not in t for q, t in quiet), [(q.returncode, q.stderr[-120:]) for q, _ in quiet])
        stale = json.loads(pin.decode() or "{}") if pin else {}
        other = json.dumps(dict(stale, prethread={"diffSha256": "0" * 64}), ensure_ascii=False).encode()
        nometa = json.dumps({k: v for k, v in stale.items() if k != "prethread"}, ensure_ascii=False).encode()
        (ro, repo_), (rn, repn) = rend("pre-other-diff", th, other), rend("pre-no-meta", th, nometa)
        case("f643-prethread-diff-bound — 고정본이 다른 diff 의 병합본이거나 지문이 없으면 '셀 수 없음'(옛 후보를 독립 발견으로 세지 않는다)",
             ro.returncode == rn.returncode == 0 and "다른 diff 의 병합본이다" in repo_ and "diff 지문(prethread.diffSha256)이 없다" in repn
             and "| 104 |" not in repo_ + repn, ([l for l in repo_.splitlines() if "셀 수 없음" in l], [l for l in repn.splitlines() if "셀 수 없음" in l]))
        (rm, repm), (rb, repb) = rend("pre-missing", th, None), rend("pre-broken", th, b"{")
        case("f643-prethread-missing-not-none — 고정본이 없거나 읽지 못하면 '셀 수 없음' 한 줄 · 없음 행으로 그리지 않는다",
             rm.returncode == rb.returncode == 0 and f"셀 수 없음 — {PRETHREAD} 없음" in repm and f"셀 수 없음 — {PRETHREAD} 를 읽지 못했다" in repb
             and "diff 줄 스레드 3개" in repm and "| 105 |" not in repm + repb and "| 없음 |" not in repm + repb, (repm[-300:], repb[-300:]))
        # 병합본의 관찰 후보 — Curate 커버리지가 제외 표로 끌어올린다(처분하지 않으면 렌더가 파일 없이 멈춘다)
        merged = json.loads((pdir / "merged.json").read_text(encoding="utf-8")) if m.returncode == 0 else {"candidates": []}
        o1 = next((c for c in merged["candidates"] if c["id"] == "claude:O1"), {"id": "claude:O1"})
        exm = json.loads((ex / "merged.json").read_text(encoding="utf-8"))
        exm["candidates"].append(o1)
        (ex / "merged.json").write_text(json.dumps(exm, ensure_ascii=False), encoding="utf-8")
        lost = rend("pre-obs-lost", None, None)[0]
        rv = json.loads((ex / "review.json").read_text(encoding="utf-8"))
        rv["excluded"].append({"id": "claude:O1", "what": o1.get("title"), "code": "E1", "reason": o1.get("disposition_reason"),
                               "cannotJudge": "호출 순서가 서버 응답에 달렸다", "scope": {"forms": ["row("], "overloads": 1}})
        (ex / "obs.json").write_text(json.dumps(rv, ensure_ascii=False), encoding="utf-8")
        ok, rep = rend("pre-obs-ok", None, None, review="obs.json")
        case("f643-observation-in-excluded-table — 병합본의 관찰을 처분하지 않으면 렌더 거부(exit 1 · 파일 0) · excluded 로 두면 제외 표에 사유와 함께",
             lost.returncode == 1 and "claude:O1" in lost.stderr and files_in("pre-obs-lost") == [] and ok.returncode == 0
             and "## 제외 후보 3건" in rep and "| `claude:O1` | 33행 경계 값 | E1 | 도달 경로 없음 |" in rep, (lost.returncode, lost.stderr[-200:], ok.stderr[-200:]))

    # ── C-9 작업 폴더 입력(F-763 · F-764 · F-766 · G5 · REV2-007) — 셀마다 하위 폴더(tmp 바로 아래 tier.txt · evidence/ 는 다른 CLI 셀의 작업 폴더다)
    rb_py = Path(__file__).resolve().parent / "review_brief.py"
    tree_sha = "c0de" * 10
    block = "## 목표 구조\n\n- 새 화면은 참조 모듈 모양을 따른다 — 닻: `src/feature/Ref.swift`"
    merged_doc = {"schemaVersion": 1, "candidates": [], "groups": [], "summary": {},
                  "axisCoverage": [
                      {"axis": "architecture", "status": "gap", "claude": [{"status": "none", "note": "레이어 위반 없음"}],
                       "gpt": [{"status": "gap", "note": "지침 없음"}]},
                      {"axis": "naming", "status": "finding", "claude": [{"status": "finding", "note": "접미사 불일치"}],
                       "gpt": [{"status": "gap", "note": "판정 근거 없음"}]},
                      {"axis": "placement", "status": "none", "claude": [{"status": "none", "note": "형제 폴더와 같다"}],
                       "gpt": [{"status": "none", "note": "같은 위치"}]}],
                  "unverifiedPremises": [{"lens": "arch", "claim": "SDK 콜백은 메인 스레드다", "why": "SDK 소스 없음",
                                          "howToMeasure": "콜백에서 Thread.isMainThread 로그", "affects": ["A1"]},
                                         {"lens": "runtime", "claim": "재진입 때 캐시가 비어 있다", "why": "실행 안 함", "howToMeasure": "재진입 로그"}]}

    def work(name, rv, *, tier=0, target=False, stale=False, brief=False, intent=False, echo=None, files=None):   # 기본 Tier 0 · tier=None = tier.txt 없음
        """작업 폴더 — review.json · 관점 · 의도 글 · tier.txt · 실제 `review_brief.py check --tree swarm-tree-<40hex>` 로 만든 brief-check.json."""
        w = tmp / name
        w.mkdir()
        blk = block + (" · `src/old/Gone.swift`" if stale else "")
        itext = "리뷰 의도 — 목록 화면 구조 변경\n" + (f"\n{blk}\n" if target else "")
        if target or brief or intent:
            (w / "review-perspective.md").write_text("## 요청 원문\n\n이 PR 리뷰 부탁\n" + (f"\n{blk}\n" if target else ""), encoding="utf-8")
        if intent:
            (w / "intent-context.md").write_text(itext, encoding="utf-8")
        if echo is not None:   # True = 의도 글 그대로 · 문자열 = 그 글
            (w / "workflow-result.json").write_text(json.dumps({"reviews": [], "inputEcho": {"intentContext": itext if echo is True else echo}},
                                                               ensure_ascii=False), encoding="utf-8")
        if tier is not None:
            (w / "tier.txt").write_text(f"tier={tier}\n", encoding="utf-8")
        if brief:
            tree = w / f"swarm-tree-{tree_sha}"
            (tree / "src" / "feature").mkdir(parents=True)
            (tree / "src" / "feature" / "Ref.swift").write_text("struct Ref {}\n", encoding="utf-8")
            cmd = [sys.executable, str(rb_py), "check", "--perspective", str(w / "review-perspective.md"), "--tree", str(tree),
                   "--out", str(w / "evidence" / "brief-check.json")] + (["--intent", str(w / "intent-context.md")] if intent else [])
            subprocess.run(cmd, capture_output=True, text=True)
            (w / "target.json").write_text(json.dumps({"root": "/r", "sha": tree_sha}), encoding="utf-8")   # gather 산출물(F-780 M5)
        for rel, obj in (files or {}).items():
            (w / rel).parent.mkdir(parents=True, exist_ok=True)
            (w / rel).write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        (w / "review.json").write_text(json.dumps(rv, ensure_ascii=False), encoding="utf-8")
        return w

    def go(w, *extra):
        r = subprocess.run([sys.executable, __file__, "--review", str(w / "review.json"), "--diff", str(diff), "--out-dir", str(w / "out"), *extra],
                           capture_output=True, text=True)
        return r, (w / "out" / "review-report.md").read_text(encoding="utf-8") if r.returncode == 0 else ""

    def nfiles(w):
        return sorted(q.name for q in (w / "out").glob("*")) if (w / "out").is_dir() else []

    def t_merged_limits():
        w = work("f763", review(base, candidates=["merged.json"]), files={"merged.json": merged_doc})
        r, rep = go(w)
        case("f763-axis-from-merged — review.json 에 axisCoverage 가 없으면 candidates 병합본의 축 행으로 `## 축 판정`(gap = 판정 안 함 · 양쪽 근거)",
             r.returncode == 0 and "## 축 판정" in rep and "| architecture | 판정 안 함 | claude none: 레이어 위반 없음 / gpt gap: 지침 없음 |" in rep
             and "| placement | 위반 없음 |" in rep, (r.returncode, r.stderr[-200:], rep[-600:]))
        case("f763-premises-from-merged — unverifiedPremises 가 없으면 병합본의 렌즈 전제로 `## 재지 않은 전제`(렌즈 · 판별 방법 · 기댄 판정)",
             "## 재지 않은 전제 2건" in rep and "- SDK 콜백은 메인 스레드다 — 못 잰 이유: SDK 소스 없음 · 판별: 콜백에서 Thread.isMainThread 로그 · "
             "기댄 판정: A1 · 렌즈: arch" in rep and "- 재진입 때 캐시가 비어 있다 — 못 잰 이유: 실행 안 함 · 판별: 재진입 로그 · 렌즈: runtime" in rep, rep[-600:])
        pcs = [{"lens": "arch", "claim": "SDK 콜백은 메인 스레드다", "how": "measured", "note": "로그 3회 모두 메인"},
               {"lens": "runtime", "claim": "재진입 때 캐시가 비어 있다", "how": "unmeasured", "note": "환경 없음", "disposition": "local", "why": "결론에 쓰지 않았다"}]
        r2, rep2 = go(work("f1085", review(base, candidates=["merged.json"], premiseChecks=pcs), files={"merged.json": merged_doc}))
        r3, rep3 = go(work("f1085-lens", review(base, candidates=["merged.json"], premiseChecks=[dict(pcs[0], lens="runtime")]), files={"merged.json": merged_doc}))
        case("f1085-measured-premise-shown — Curate 가 잰 전제는 '쟀음' 과 결과로 · 못 잰 전제만 `## 재지 않은 전제` 에 남는다 · 렌즈가 다른 기록은 짝이 아니다(옛 바이트)",
             "- SDK 콜백은 메인 스레드다 — 쟀음 — 로그 3회 모두 메인" in rep2 and "## 재지 않은 전제 1건" in rep2 and "SDK 콜백" not in rep2.split("## 재지 않은 전제")[1]
             and rep3 == rep, (r2.stderr[-200:], rep2[-500:], r3.stderr[-200:]))
        rl = rep.splitlines()
        at = next((k for k, x in enumerate(rl) if x.startswith("**판정**")), -9)
        q = json.loads(json.dumps(base))
        q[2]["kind"] = "intent-question"
        own = render(review(q, axisCoverage=[{"axis": "naming", "status": "none", "note": "규칙 준수"}]), SELF_DIFF)["review-report.md"].splitlines()
        case("f763-gap-count-judgment — 판정 바로 아래 `결함 N · 제안 K · 판정 안 한 축 M` — 한 모델만 gap 인 축(병합 status finding)도 센다 · "
             "review.json 축 행도 같은 줄 · kind 없는 리뷰는 severity suggestion 이 제안 · 의도 질문은 둘 다 밖",
             rl[at + 2:at + 3] == ["결함 2 · 제안 1 · 판정 안 한 축 2 (architecture · naming)"] and "| naming | 발견(gpt 판정 안 함) |" in rep
             and own[own.index(next(x for x in own if x.startswith("**판정**"))) + 2] == "결함 2 · 제안 0 · 판정 안 한 축 0", (rl[at:at + 4], own[2:6]))
        old = dict(merged_doc, axisCoverage=[{"axis": "legacy-axis", "status": "gap", "claude": [], "gpt": []}],
                   unverifiedPremises=[{"lens": "arch", "claim": "옛 실행 전제", "why": "-", "howToMeasure": "-"}])
        nogroups = {k: v for k, v in old.items() if k != "groups"}
        w = work("cand-only", review(base, candidates=["merged.json", "synthesized-issues.json"]),
                 files={"merged.json": dict(merged_doc, unverifiedPremises=[]), "merged-old.json": old, "merged-prethread.json": old,
                        "synthesized-issues.json": dict(nogroups, issues=[])})
        r, rep = go(w)
        case("merged-from-candidates-only — candidates 의 `groups` 병합본만 읽는다(목록 밖 merged-old · prethread · groups 없는 후보 원본은 무시)",
             r.returncode == 0 and "| architecture | 판정 안 함 |" in rep and "legacy-axis" not in rep and "옛 실행 전제" not in rep
             and "재지 않은 전제" not in rep, (r.returncode, r.stderr[-200:], rep[-500:]))
        axes = [dict(x, note=f"Lead 확인 {x['axis']}") for x in merged_doc["axisCoverage"]]   # 모델별 행(claude · gpt)은 그대로 — 판정 안 한 축 보존
        w = work("key-full", review(base, candidates=["merged.json"], axisCoverage=axes), files={"merged.json": merged_doc})
        r2, rep2 = go(w)
        cut = [{"axis": x["axis"], "status": x["status"], "note": "줄임"} for x in merged_doc["axisCoverage"]]
        w = work("key-cut", review(base, candidates=["merged.json"], axisCoverage=cut), files={"merged.json": merged_doc})
        r3, _ = go(w)
        w = work("key-absent", review(base, candidates=["merged.json"]), files={"merged.json": merged_doc})
        r1, rep1 = go(w)
        case("render-key-absent-fallback — 키가 없으면 위반 아님 · 병합본 행으로 그리고, 키가 있으면(행 전부 · 모델별 행 그대로) review.json 행을 그린다 · 모델별 gap 을 지운 행은 거부",
             r1.returncode == 0 and "claude none: 레이어 위반 없음" in rep1 and r2.returncode == 0
             and any(l.startswith("| architecture |") and "판정 안 함" in l and "Lead 확인 architecture" in l for l in rep2.splitlines())
             and "## 재지 않은 전제 2건" in rep2 and r3.returncode != 0 and "판정 안 한 축" in r3.stderr,
             (r1.returncode, r2.returncode, r3.returncode, r1.stderr[-160:], r2.stderr[-160:], r3.stderr[-160:]))
        w = work("tier-garbage", review(base, candidates=["merged.json"]), tier="garbage", files={"merged.json": merged_doc})
        rg, _ = go(w)
        ra, _ = go(work("tier-absent", review(base, candidates=["merged.json"]), tier=None, files={"merged.json": merged_doc}))
        wn = Path(tempfile.mkdtemp(prefix="render-no-tier-")) / "review"   # tmp 밖 — tmp 의 기본 tier.txt 가 '상위 tier.txt' 로 걸리지 않게
        shutil.move(str(work("no-tier-ok", review(base), tier=None)), str(wn))
        rn, _ = go(wn, "--no-tier", "fz-review — Tier 없음")
        shutil.rmtree(wn.parent, ignore_errors=True)
        wp = work("no-tier-peer", review(base), tier=None, files={"base-sha.txt": "a" * 40 + "\n"})
        rp, _ = go(wp, "--no-tier", "fz-review — Tier 없음")
        rc_, _ = go(work("no-tier-cur", review(base), tier=None), "--no-tier", "x", "--require-curation")
        rt, _ = go(work("no-tier-with-tier", review(base), tier=1), "--no-tier", "x")
        up = work("no-tier-parent", review(base), tier=1)
        (up / "v2").mkdir()
        (up / "v2" / "review.json").write_text((up / "review.json").read_text(encoding="utf-8"), encoding="utf-8")
        rsub, _ = go(up / "v2", "--no-tier", "x")
        rkey, _ = go(work("no-tier-peer-key", dict(review(base), gptPass="independent"), tier=None), "--no-tier", "x")
        case("render-no-tier-exemption — Tier 없는 호출자(fz-review --render)는 --no-tier 사유로 렌더 · 피어 리뷰 표지(base-sha.txt) · tier.txt · "
             "--require-curation 과 함께면 거부 · 상위 폴더 tier.txt(하위 사본) · 피어 리뷰 칸(gptPass 등)이 있어도 거부(exit 2 · F-764)",
             rn.returncode == 0 and rp.returncode == 2 and "--no-tier" in rp.stderr and rc_.returncode == 2 and rt.returncode == 2
             and rsub.returncode == 2 and "상위" in rsub.stderr and rkey.returncode == 2 and "review.gptPass" in rkey.stderr,
             (rn.returncode, rn.stderr[-160:], rp.returncode, rc_.returncode, rt.returncode, rsub.returncode, rkey.returncode))
        case("render-tier-unreadable-unrun — tier.txt 가 없거나 못 읽으면 비큐레이션 렌더도 판정 불가(exit 2 · 검사기와 같은 규칙)",
             rg.returncode == 2 and "tier.txt" in rg.stderr and ra.returncode == 2 and "tier.txt" in ra.stderr,
             (rg.returncode, ra.returncode, rg.stderr[-160:], ra.stderr[-160:]))
        judged = {"axis": "placement", "status": "none", "claude": [{"status": "none", "note": "a"}], "gpt": [{"status": "none", "note": "b"}]}
        gapped = {"axis": "placement", "status": "gap", "claude": [{"status": "none", "note": "a"}], "gpt": [{"status": "gap", "note": "없음"}]}
        ma, mb = dict(merged_doc, axisCoverage=[judged], unverifiedPremises=[]), dict(merged_doc, axisCoverage=[gapped], unverifiedPremises=[])
        counts = []
        for order, nm in ((["ma.json", "mb.json"], "dup-ab"), (["mb.json", "ma.json"], "dup-ba")):
            rd, rep = go(work(nm, review(base, candidates=order), files={"ma.json": ma, "mb.json": mb}))
            mt = re.search(r"판정 안 한 축 (\d+)", rep)
            counts.append((rd.returncode, mt.group(1) if mt else None))
        case("merged-dup-axis-keeps-gap — 병합본 여럿에 같은 축이 있으면 판정 안 한 축 행을 남긴다(순서를 바꿔도 머리 줄 수가 같다)",
             counts == [(0, "1"), (0, "1")], counts)
        w = work("nc-empty-axis", review(base, candidates=["merged.json"], axisCoverage=[]), files={"merged.json": merged_doc})
        r, _ = go(w)
        case("render-no-curate-empty-axis-reject — 큐레이션 없는 렌더도 빈 axisCoverage 가 병합본 행을 지우면 exit 1 · 파일 0(REV2-007)",
             r.returncode == 1 and "axisCoverage" in r.stderr and nfiles(w) == [] and r2.returncode == 0, (r.returncode, r.stderr[-200:]))
        part = merged_doc["unverifiedPremises"][:1]
        w = work("nc-part-prem", review(base, candidates=["merged.json"], unverifiedPremises=part), files={"merged.json": merged_doc})
        r, _ = go(w)
        w = work("nc-full-prem", review(base, candidates=["merged.json"], unverifiedPremises=merged_doc["unverifiedPremises"]),
                 files={"merged.json": merged_doc})
        rf, _ = go(w)
        case("render-no-curate-partial-premise-reject — 병합본 전제 일부만 옮긴 review.json 은 exit 1 · 파일 0 · 전부 옮기면 렌더",
             r.returncode == 1 and "unverifiedPremises" in r.stderr and "일부 누락" in r.stderr and nfiles(tmp / "nc-part-prem") == []
             and rf.returncode == 0, (r.returncode, rf.returncode, r.stderr[-200:], rf.stderr[-200:]))

    def t_signals():
        cm = {"verdict": "challenge", "note": "GPT 는 nil 이 상위에서 걸러진다고 본다", "disposition": "호출부 3곳 확인 — 걸러지지 않는다 · 유지",
              "source": {"file": "gpt-crossmodel-result.json", "targetId": "A1"}}
        iss = json.loads(json.dumps(base))
        iss[0]["crossModel"] = cm
        iss[0]["kind"] = "bug"
        line = "**교차 모델 판정** — challenge · GPT 는 nil 이 상위에서 걸러진다고 본다 · 처분: 호출부 3곳 확인 — 걸러지지 않는다 · 유지"
        plain = render(review(iss), SELF_DIFF)["review-report.md"]
        cur = render(review(iss, excluded=[]), SELF_DIFF)["review-report.md"]
        blk = plain.split("### [major] A1", 1)[-1].split("### [", 1)[0]
        case("f764-crossmodel-line — crossModel 이 있는 이슈 아래 한 줄(verdict · note · 처분) · 두 리포트 모두 · 없는 이슈엔 없다",
             line in blk and plain.count("교차 모델 판정") == 1 and line in cur.split("#### [major] A1", 1)[-1] and cur.count("교차 모델 판정") == 1,
             (blk[-300:], cur[-300:]))
        def drawn(verdict, note):
            iss[0]["crossModel"] = {"verdict": verdict, "note": note}
            rep = render(review(iss), SELF_DIFF)["review-report.md"]
            return next((ln for ln in rep.splitlines() if ln.startswith("**교차 모델 판정**")), "")
        got = [drawn("unavailable", "GATE-FAIL(12): GPT CLI 비정상 종료"), drawn("unavailable", "사유:\nINDEPENDENT FAIL(16) mode=review"),
               drawn("unavailable", "GPT-DECIDE skip reason=off-user"), drawn("unavailable", "GPT-OFF: 인증 없음"),
               drawn("agree", "GATE-FAIL(12) 를 내는 분기도 확인했다")]
        case("f1244-gpt-failure-drawn — unavailable 의 실패 줄은 '[GPT 실패 — exit N]' · 끔(skip · GPT-OFF)과 판정이 있는 이슈는 그대로",
             [g.split(" · ", 1)[0].split(" — ", 1)[-1] for g in got] == ["[GPT 실패 — exit 12]", "[GPT 실패 — exit 16]", "unavailable", "unavailable", "agree"], got)
        ci = "CI 신호: 미실행 1 · 확인 불가 0 · cross-repo true"
        w = work("ci", review(base), files={"evidence/ci-status.md": f"{ci}\n\n## 미실행\n\n- lint (.github/workflows/lint.yml) — 미실행(사유 후보: fork)\n"})
        r, rep = go(w)
        rl = rep.splitlines()
        pay = json.loads((w / "out" / "payload.json").read_text(encoding="utf-8")) if r.returncode == 0 else {}
        case("f766-ci-line — evidence/ci-status.md 첫 줄을 판정 바로 아래 그대로(본문 절은 싣지 않는다 · 게시 body 에는 CI 줄이 없고 나머지는 리포트와 같다)",
             r.returncode == 0 and rl[rl.index(next(x for x in rl if x.startswith("**판정**"))) + 2] == ci and "## 미실행" not in rep
             and pay.get("body") == rep.replace(ci + "\n\n", "", 1) and ci not in pay.get("body", ""), (r.returncode, r.stderr[-200:], rl[:6]))
        # F-1439 — PR 테스트 기록. 기준은 review.json 의 폴더라 다른 폴더에서 불러도 같다
        def tests(name, run=None, skip=None):
            w = work(name, review(base, **({"testRun": run} if run is not None else {})), files={"evidence/skipped.md": skip} if skip else None)
            r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--review", str(w / "review.json"), "--diff", str(diff), "--out-dir", str(w / "out")],
                               capture_output=True, text=True, cwd=tempfile.gettempdir())
            if r.returncode:
                return r.stderr[-200:]
            rep, body = (w / "out" / "review-report.md").read_text(encoding="utf-8"), json.loads((w / "out" / "payload.json").read_text(encoding="utf-8"))["body"]
            said = [ln for ln in rep.splitlines() if ln.startswith("테스트 ")]
            return said, rep.split("\n\n")[2:3] == said, body == rep.replace("".join(s + "\n\n" for s in said), "", 1)
        got = [tests("tr-run", "20개 중 19개 통과\n1개 측정 불가"), tests("tr-skip", skip="- test-run: 앱 타깃이라 돌지 않는다\n"), tests("tr-both", "3/3 통과", "- test-run: 옛 사유\n"),
               tests("tr-blank", " ", "- test-run: 못 돌렸다\n"), tests("tr-none", skip="- caller-analysis: 새 파일뿐\n")]
        case("f1439-test-run-line — testRun(없으면 skipped 의 test-run 사유)을 판정 바로 아래 한 줄로 · 게시 body 에는 없다 · 둘 다 없으면 줄이 없다",
             got == [(["테스트 실행: 20개 중 19개 통과 1개 측정 불가"], True, True), (["테스트 미실행: 앱 타깃이라 돌지 않는다"], True, True), (["테스트 실행: 3/3 통과"], True, True),
                     (["테스트 미실행: 못 돌렸다"], True, True), ([], False, True)], got)
        # F-1441 — 게시 글의 홈 폴더 경로. 이름은 지어내고 경로는 여기서 잇는다(이 파일에 홈 경로를 적지 않는다)
        def leaky(text, field="launchSmoke", home="/" + "home/fixture-me", **kw):
            rv = review(json.loads(json.dumps(base)), **({field: text} if field != "comment" else {}))
            if field == "comment":
                rv["issues"][0]["comment"] = text
            w = work(f"home-{len(list(tmp.glob('home-*')))}", dict(rv, **kw))
            env = {**os.environ, "HOME": home}
            r = subprocess.run([sys.executable, __file__, "--review", str(w / "review.json"), "--diff", str(diff), "--out-dir", str(w / "out")], capture_output=True, text=True, env=env)
            return r.returncode if r.returncode == 0 or (r.returncode == REJECT and "F-1441" in r.stderr and "fixture-" not in r.stderr and nfiles(w) == []) else r.stderr[-200:]
        me, other, lin = "/" + "home/fixture-me", "/" + "Users/fixture-kim", "/" + "home/fixture-lee"
        got = [leaky(f"규칙 없음({other}/rules.json 부재)"), leaky(f"작업 폴더는 {other}"), leaky(f"규칙 없음({me}/rules.json 부재)"), leaky(f"작업 폴더는 {me}."), leaky(f"`{other}/a.swift` 를 연다", "comment"),
               leaky(f"화면 주소 {lin}/detail 로 간다", "comment"), leaky(f"{me}-next/detail 로 간다", "comment"), leaky("규칙 없음(rules/rules.json 부재)"),
               leaky(f"/srv/fixture-box/work/a 부재", home="/srv/fixture-box"), leaky(f"규칙 없음({other}/rules.json 부재)", pr={"number": 7}),
               leaky("문서는 https://example.com/a 에 있다", home="/"), leaky(f"작업 폴더는 {other}", home="/")]
        case("f1441-home-path-refused — 게시할 body · 코멘트에 지금 홈이나 다른 계정의 홈 경로가 있으면 exit 1 · 파일 0 · 경로를 다시 찍지 않는다 · 앱의 화면 주소와 게시하지 않는 리포트는 그대로 · 홈이 `/` 여도 웹 주소는 막지 않는다",
             got == [REJECT] * 5 + [OK] * 3 + [REJECT, OK, OK, REJECT], got)
        w = work("m10-unread", dict(review(base), candidates=["gone-merged.json"], axisCoverage=[], unverifiedPremises=[]))
        r, _ = go(w)
        case("f780-limits-source-unread-unrun — 판정 한계 키가 있는데 후보 원본을 못 읽으면 판정 불가(exit 2 · 파일 0) — 위반 exit 1 과 섞지 않는다(F-780 m10)",
             r.returncode == UNRUN and nfiles(w) == [] and "판정 한계 보존" in r.stderr, (r.returncode, r.stderr[-200:]))
        outs = {}
        for kind in ("pr", "branch"):
            w = work(f"ci-missing-{kind}", review(base), files={"target.json": {"kind": kind, "ref": "x", "sha": "abc1234"}})
            rr, rep_k = go(w)
            outs[kind] = (rr.returncode, rep_k, (w / "out" / "payload.json").read_text(encoding="utf-8") if rr.returncode == 0 else "",
                          "리뷰 대상이 PR 인데" in rr.stderr)
        w = work("ci-target-not-object", review(base), files={"target.json": "[1]"})
        rr, _ = go(w)
        case("target-json-not-object-renders — target.json 이 객체가 아닌 JSON 이어도 CI WARN 줄이 렌더를 멈추지 않는다(exit 0 · sc-analyze SA-1)",
             rr.returncode == 0, (rr.returncode, rr.stderr[-200:]))
        case("f780-pr-without-ci-status-warns — PR 대상인데 evidence/ci-status.md 가 없으면 stderr WARN · 리포트 · payload 바이트는 브랜치 대상과 같다(F-780 m6)",
             outs["pr"][0] == 0 and outs["pr"][3] and not outs["branch"][3] and outs["pr"][1:3] == outs["branch"][1:3],
             {k: (v[0], v[3]) for k, v in outs.items()})
        w = work("g5", review(base), tier=1, target=True, stale=True, brief=True, intent=True)
        r, rep = go(w)
        w = work("g5-fresh", review(base), tier=1, target=True, brief=True, intent=True)
        rf, repf = go(w)
        note = rep.split("## 목표 구조 노트", 1)[-1].split("\n## ", 1)[0]
        case("g5-stale-anchor-line — brief-check.json stale 이 있으면 `## 목표 구조 노트` 에 낡은 닻 줄(있는 닻은 싣지 않는다) · 낡은 닻이 없으면 절 없음",
             r.returncode == 0 and "## 목표 구조 노트" in rep and "- 낡은 닻 `src/old/Gone.swift`" in note and "Ref.swift" not in note
             and rf.returncode == 0 and "목표 구조 노트" not in repf, (r.returncode, r.stderr[-200:], rf.stderr[-200:], rep[-400:]))
        gcm = json.loads(json.dumps(review(base)))   # 깊은 사본 — review(base) 의 이슈 객체는 다른 셀과 공유된다
        gcm["issues"][0]["crossModel"] = {"verdict": "agree", "note": "반증 못 함"}
        gcm["axisCoverage"] = [{"axis": "architecture", "status": "gap"}]
        w2 = work("posted", gcm, tier=1, target=True, stale=True, brief=True, intent=True)
        r2, rep2 = go(w2)
        body2 = json.loads((w2 / "out" / "payload.json").read_text(encoding="utf-8")).get("body", "") if r2.returncode == 0 else ""
        case("posted-body-excludes-internal-lines — 판정 줄 · 교차 모델 판정 · 목표 구조 노트는 리포트에만 있고 게시 body 에는 없다(리뷰어 내부 판정 기록)",
             r2.returncode == 0 and all(k in rep2 for k in ("판정 안 한 축", "교차 모델 판정", "## 목표 구조 노트"))
             and not any(k in body2 for k in ("판정 안 한 축", "교차 모델 판정", "## 목표 구조 노트")) and "## 축 판정" in body2,
             (r2.returncode, r2.stderr[-200:], body2[:300]))

    def t_brief():
        cases = {"no-brief": dict(tier=1, target=True), "hash": dict(tier=1, target=True, brief=True, intent=True),
                 "tier2": dict(tier=2), "ok": dict(tier=1, target=True, brief=True, intent=True), "no-tier": dict(tier=None, target=False, brief=False, intent=True)}
        got, first = {}, None
        for k, kw in cases.items():
            w = work(f"brief-{k}", review(base), **kw)
            if k == "hash":   # 결속이 맞는 첫 렌더(산출물 넷) 뒤 관점 파일이 바뀌었다 — 같은 out-dir 재렌더는 이전 산출물까지 지운다(fail 경로)
                first = (go(w)[0].returncode, nfiles(w))
                (w / "review-perspective.md").write_text((w / "review-perspective.md").read_text(encoding="utf-8") + "\n- 덧붙인 규칙\n", encoding="utf-8")
            r, _ = go(w)
            got[k] = (r.returncode, nfiles(w), r.stderr)
        refused = all(got[k][0] == 1 and got[k][1] == [] and "브리프 결속" in got[k][2] for k in ("no-brief", "hash", "tier2"))
        case("brief-not-ok-render-refused — 목표 절인데 brief 없음 · 검사 뒤 관점 파일 바뀜(이전 산출물도 지움) · Tier 2 인데 brief 없음이면 큐레이션 없는 렌더도 "
             "exit 1 · 파일 0 · 결속이 맞으면 렌더 · tier.txt 없이 관점 파일만 있으면 판정 불가(exit 2 · 파일 0 — WARN 으로 통과하지 않는다)",
             refused and first == (0, sorted(OUTPUTS)) and got["ok"][0] == 0
             and got["no-tier"][0] == 2 and got["no-tier"][1] == [] and "tier.txt" in got["no-tier"][2],
             (first, {k: (v[0], v[1], v[2][-160:]) for k, v in got.items()}))
        res = {}
        for k, echo in (("none", None), ("diff", "다른 의도 글\n"), ("same", True)):
            w = work(f"echo-{k}", review(base), tier=2, brief=True, intent=True, echo=echo)
            if echo is None:
                (w / "workflow-result.json").write_text(json.dumps({"reviews": []}), encoding="utf-8")   # inputEcho 없는 옛 실행
            r, _ = go(w)
            res[k] = (r.returncode, nfiles(w), r.stderr)
        case("render-tier2-intent-echo-refused — Tier 2 는 workflow-result.json inputEcho.intentContext 가 의도 글과 바이트로 같아야 렌더(없음 · 다름 = exit 1 · 파일 0)",
             all(res[k][0] == 1 and res[k][1] == [] and "의도 글 결속" in res[k][2] for k in ("none", "diff")) and res["same"][0] == 0,
             {k: (v[0], v[1], v[2][-160:]) for k, v in res.items()})

    def t_unchanged():
        # 이 입력들(축 행 · 병합본 · 목표 절 · ci · 결속 brief 없음)을 이 기능 전 렌더러로 그린 산출물 넷의 sha256 — 전후 바이트 대조
        golden = {"plain": "4c96fcc984b92d7471a117e6bcbb911733db3dbfe2407adbe159a085466b4f47",
                  "limits": "dc0f68657d141cd57a6868b033183c15592718aade9fa470e54a65a2bd6eaaec",
                  "curated": "f1de6553a86fe3de98499bcffae05e216791f063ab024c4d6c00932960ab3e2f"}
        prem = [{"claim": "새 결제 SDK 에서도 같은 취소 알림이 온다", "why": "렌즈는 옛 SDK 코드만 읽었다", "howToMeasure": "새 SDK 빌드에서 취소 로그",
                 "affects": ["A1"], "lens": "arch"}]
        dis = [{"id": "L9", "what": "상품 클릭 로그가 상품 노출 로그와 같은 키로 두 번 나간다", "reason": "기존 상품 노출 파이프라인 관례와 같다"}]
        leftover = {"tier.txt": "tier=1\n", "review-perspective.md": "## 요청 원문\n\n리뷰 부탁\n",
                    "evidence/brief-check.json": {"verdict": "reject", "stale": ["src/old/Gone.swift"], "inputs": {}}}

        def digest(w):
            h = hashlib.sha256()
            for f in OUTPUTS:
                p = w / "out" / f
                h.update(f.encode() + b"\0" + (p.read_bytes() if p.is_file() else b"<absent>") + b"\0")
            return h.hexdigest()
        got = {}
        for name, rv in (("plain", review(base)), ("limits", review(base, unverifiedPremises=prem, dismissed=dis))):
            for v, files in (("v0", None), ("v1", leftover)):
                w = work(f"nn-{name}-{v}", rv, files=files)
                got[f"{name}-{v}"] = (go(w)[0].returncode, digest(w))
        # 큐레이션 경로는 Tier 0 — Tier ≥ 1 은 검사기 계약(suggestionVerdict 등)이 예시 묶음에 칸을 더 요구한다(렌더 바이트와 별개 축)
        for v, files in (("v0", {}), ("v1", dict(leftover, **{"tier.txt": "tier=0\n"}))):
            w = tmp / f"nn-curated-{v}"
            subprocess.run([sys.executable, __file__, "--example-curated-dir", str(w)], capture_output=True, text=True)
            for rel, obj in files.items():
                (w / rel).parent.mkdir(parents=True, exist_ok=True)
                (w / rel).write_text(obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False), encoding="utf-8")
            got[f"curated-{v}"] = (go(w, "--require-curation")[0].returncode, digest(w))
        case("no-new-inputs-unchanged — 새 입력이 없으면(Tier 1 tier.txt · 목표 절 없는 관점 · 남은 옛 brief-check 포함) 산출물 넷이 이 기능 전 렌더와 바이트 같다",
             all(rc == 0 and dg == golden[k.rsplit("-", 1)[0]] for k, (rc, dg) in got.items()), got)

    def t_f797_f903_f915():
        # F-797 — 비차단 제안만 있는 리뷰(kind structure · severity suggestion · origin improvement 3건)의 머리 줄은 결함 0
        sug = [dict(base[2], id=k, kind="structure", origin="improvement") for k in ("C1", "L2", "L1")]
        ax = [{"axis": "naming", "status": "none", "note": "-"}]
        heads = [next((x for x in render(review(s, axisCoverage=ax), SELF_DIFF)["review-report.md"].splitlines() if x.startswith("결함 ")), None)
                 for s in (sug, [{k: v for k, v in x.items() if k != "kind"} for x in sug])]
        case("f797-suggestion-only-zero-defects — 제안만 있는 리뷰 머리 줄은 `결함 0 · 제안 3`(kind 가 없으면 severity suggestion 이 제안)",
             heads == ["결함 0 · 제안 3 · 판정 안 한 축 0"] * 2, heads)
        # F-903 — E8 반박 근거(refute)는 제외 표 아래 접기에 · reason 과 같은 글은 다시 쓰지 않는다
        ex = tmp / "f903"
        subprocess.run([sys.executable, __file__, "--example-curated-dir", str(ex)], capture_output=True, text=True)
        rv = json.loads((ex / "review.json").read_text(encoding="utf-8"))
        rv["excluded"] += [{"id": "T8", "what": "반박된 지적", "code": "E8", "reason": "재검증에서 반박", "refute": "REFUTE-MARK — 호출부 3곳 모두 nil 을 거른다"},
                           {"id": "T9", "what": "사본", "code": "E8", "reason": "SAME-MARK 같은 글", "refute": "SAME-MARK 같은 글"}]
        (ex / "e8.json").write_text(json.dumps(rv, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, __file__, "--review", str(ex / "e8.json"), "--diff", str(diff), "--out-dir", str(tmp / "f903-out")],
                           capture_output=True, text=True)
        rep = (tmp / "f903-out" / "review-report.md").read_text(encoding="utf-8") if r.returncode == 0 else ""
        fold = rep.split("<details><summary>E8 반박 근거", 1)[-1].split("</details>", 1)[0] if "<details><summary>E8" in rep else ""
        case("f903-e8-refute-rendered — 제외 표 아래 접기에 E8 refute 를 싣는다(reason 과 같은 사본은 빼고)",
             r.returncode == 0 and fold.startswith(" 1건</summary>") and "- `T8` — REFUTE-MARK — 호출부 3곳 모두 nil 을 거른다" in fold and "SAME-MARK" not in fold,
             (r.returncode, r.stderr[-300:], fold[:200]))
        # F-915 — Votes 2/2 행인데 병합본 귀속이 both 가 아니면(Lead 단독 · 관찰 기각) WARN
        mg = {"schemaVersion": 1, "groups": [{"group": 1, "members": ["claude:L1"], "attribution": "claude_only"},
                                             {"group": 2, "members": ["claude:L2", "gpt:R1"], "attribution": "both"}],
              "candidates": [{"id": "claude:L1", "source": "claude", "attribution": "claude_only"}, {"id": "claude:L2", "source": "claude", "attribution": "both"},
                             {"id": "gpt:R1", "source": "gpt", "attribution": "both"}, {"id": "claude:O1", "source": "claude", "observation": True}],
              "summary": {}}
        mx = ("| # | Issue | Lead | GPT | Votes |\n|---|---|---|---|---|\n| 1 | L1 렌더 경로 | ✓ | ✓ | 2/2 |\n| 2 | gpt:R1 같은 자리 | ✓ | ✓ | 2/2 |\n"
              "| 3 | O1 기각 관찰 | ✓ | ✓ | 2/2 |\n| 4 | L1 | ✓ | — | 1/2 (lead) |")
        r, _ = go(work("f915", review(base, candidates=["merged.json"], matrix=mx), files={"merged.json": mg}))
        warns = [x for x in r.stderr.splitlines() if "F-915" in x]
        case("f915-matrix-votes-vs-attribution — Votes 2/2 인데 병합본 귀속이 both 가 아닌 행(Lead 단독 · 관찰)은 stderr WARN · both 행 · 1/2 행은 조용하다",
             r.returncode == 0 and len(warns) == 2 and "claude:L1 claude_only" in warns[0] and "claude:O1 관찰" in warns[1], (r.returncode, warns, r.stderr[-300:]))

    tests = [t_ids, t_anchor, t_lines, t_body, t_na, t_pick, t_event, t_split, t_carry, t_nodiff, t_empty, t_nopr, t_det, t_limit, t_cli,
             t_example, t_curated, t_s8, t_round2, t_judgment, t_synth_sync, t_prethread, t_merged_limits, t_signals, t_brief, t_unchanged,
             t_f797_f903_f915]
    try:
        for t in tests:
            try:
                t()
            except Exception as e:   # ⛔ 케이스 안의 예외는 FAIL 로 센다 — 크래시로 끝나면 몇 건이 안 돌았는지 모른다
                case(f"{t.__name__} — 예외", False, repr(e))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"self-test {passed}/{total} passed")
    return OK if passed == total else REJECT


CURATED_SHA = "abc1234def5678"
CURATED_BASE_SHA = "0123456789abcdef0123456789abcdef01234567"   # 예시 base-sha.txt — gather 가 base/ 를 뜬 커밋
# --example-curated-dir — SELF_DIFF · 게이트 합성 patch 의 앵커 가능한 줄(src/a.swift 11-12)만 쓴다. GPT 전용 후보(gpt:G2)는 E2 로 제외
EXAMPLE_CURATED = {
    "review.json": {
        "verdict": "코멘트 1건 · 질문 1건 — 머지를 막을 결함은 없다", "event": "COMMENT",
        "pr": {"number": 7, "headSha": CURATED_SHA}, "target": {"kind": "pr", "ref": "pr-7", "sha": CURATED_SHA},
        "meta": {"base_sha": CURATED_BASE_SHA},
        "candidates": ["merged.json", "synthesized-issues.json"],
        "issues": [
            {"id": "A1", "kind": "bug", "severity": "major", "origin": "regression", "confidence": 90, "foundBy": ["claude", "gpt"],
             "covers": ["claude:C1", "gpt:G1", "S1"], "what": "nil 이면 목록이 비어 보인다(WHY — 새 guard 가 빈 배열을 반환한다)",
             "suggestion": "nil 일 때 이전 목록을 유지한다", "evidence": ["src/a.swift:11-12@abc1234"], "base_evidence": "src/a.swift:11@0123456",
             "repro": {"status": "code-determined", "how": "nil 입력 → 11행 guard → 빈 배열"}, "symptom_screen": "목록 화면",
             "symptom_reach": "탭 진입 → 목록 로드 실패", "refute": "반박 시도 — 호출부 1곳이 nil 을 걸러내는지 확인했으나 거르지 않는다",
             "base_quote": "return items", "chain": [{"step": "nil 입력", "grade": "code"}, {"step": "11행 guard 가 빈 배열을 반환", "grade": "code"}],
             "severity_basis": {"kind": "output-change", "note": "목록이 빈 화면으로 바뀐다"},
             "comment": "nil 이 들어오면 11행 guard 에서 빈 배열이 반환돼 목록이 비어 보입니다.\n이전 목록을 유지하는 쪽은 어떨지 확인 부탁드립니다.",
             "sites": [{"path": "src/a.swift", "start": 11, "end": 12, "expect": "l11"}]},
            {"id": "Q1", "kind": "intent-question", "severity": "suggestion", "origin": "regression",
             "what": "12행 재시도 횟수 3 이 의도한 값인지", "evidence": ["src/a.swift:12@abc1234"], "base_evidence": "src/a.swift:12@0123456",
             "base_quote": "let retry = 2",
             "refute": "반박 시도 — 요구사항 문서에 값이 없다", "comment": "12행 재시도 3회가 기획 값인지 여쭙습니다.",
             "sites": [{"path": "src/a.swift", "start": 12, "end": 12, "expect": "l12"}]}],
        "excluded": [
            {"id": "claude:C2", "what": "base 에도 있던 강제 언래핑", "code": "E4", "reason": "base 같은 줄 — 이번 PR 무관"},
            {"id": "gpt:G2", "what": "SDK 콜백이 메인 스레드라는 가정", "code": "E2", "reason": "SDK 내부 동작 가정 — 근거 없음"}],
        "strengths": ["변경 범위가 요구사항과 맞는다"],
        "strengthGaps": [{"claim": "변경 범위가 요구사항과 맞는다", "uncovered": "목록이 빈 채로 캐시되는 재진입 경로는 이 범위가 막지 않는다"}],
    },
    "merged.json": {
        "schemaVersion": 1, "inputs": {"claude": 2, "gpt": 2, "gptVerdicts": 0, "gptUnavailable": None, "evidenceChecked": True},
        "candidates": [
            {"id": "claude:C1", "source": "claude", "lens": "arch", "file": "src/a.swift", "line_range": "11-12", "severity": "major",
             "origin": "regression", "evidence": "src/a.swift:11", "effectiveSeverity": "major", "foundBy": ["claude"]},
            {"id": "claude:C2", "source": "claude", "lens": "quality", "file": "src/a.swift", "line_range": "13", "severity": "minor",
             "origin": "pre-existing", "evidence": "src/a.swift:13", "effectiveSeverity": "suggestion", "foundBy": ["claude"]},
            {"id": "gpt:G1", "source": "gpt", "lens": None, "file": "src/a.swift", "line_range": "11", "severity": "major",
             "origin": "regression", "evidence": "src/a.swift:11", "effectiveSeverity": "major", "foundBy": ["gpt"]},
            {"id": "gpt:G2", "source": "gpt", "lens": None, "file": "src/a.swift", "line_range": "12", "severity": "minor",
             "origin": "regression", "evidence": "src/a.swift:12", "effectiveSeverity": "minor", "foundBy": ["gpt"]}],
        "summary": {"candidatesIn": 4, "candidatesOut": 4},
    },
    "synthesized-issues.json": {"issues": [{"id": "S1", "severity": "major", "found_by": ["claude", "gpt"], "file": "src/a.swift",
                                            "line": "11-12", "symptom_screen": "목록 화면", "symptom_reach": "탭 진입 → 목록 로드 실패"}]},
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--review")
    ap.add_argument("--diff")
    ap.add_argument("--out-dir")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--example", action="store_true")
    ap.add_argument("--require-curation", action="store_true")
    ap.add_argument("--no-tier", metavar="REASON", help="Tier 가 없는 리뷰(fz-review)의 명시 면제 — 피어 리뷰 폴더 · --require-curation 과 함께 쓰면 거부")
    ap.add_argument("--example-curated-dir", metavar="DIR")
    ap.add_argument("--head-sha", metavar="SHA")
    ap.add_argument("--lang", choices=("ko",))
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if a.example:
        print(json.dumps(EXAMPLE, ensure_ascii=False, indent=2))
        return OK
    if a.example_curated_dir:
        d = Path(a.example_curated_dir)
        d.mkdir(parents=True, exist_ok=True)
        for name, obj in EXAMPLE_CURATED.items():
            (d / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (d / "base-sha.txt").write_text(CURATED_BASE_SHA + "\n", encoding="utf-8")   # gather 산출물 자리 — regression 근거 대조 기준
        (d / "tier.txt").write_text("TIER=0 (example)\n", encoding="utf-8")   # gather 5.5 산출물 자리 — 없으면 Tier 의무를 판정할 수 없다
        print(f"→ {d}/  " + " · ".join(EXAMPLE_CURATED))
        return OK
    if not (a.review and a.diff and a.out_dir):
        print("UNRUN: --review · --diff · --out-dir 가 모두 필요하다 (또는 --self-test)", file=sys.stderr)
        return UNRUN
    return run_render(a)


if __name__ == "__main__":
    sys.exit(main())
