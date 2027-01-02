#!/usr/bin/env python3
"""fz 플러그인 계약 lint — `fz-manage check` 의 결정론 판정기.

⛔ 본 스크립트가 **검사 항목의 SSOT**다. SKILL.md는 항목 표를 재정의하지 않고 `--list`에 위임한다.
   이유: 항목을 두 곳에 쓰면 드리프트한다 (플러그인 자체 감사에서 F-5·F-19로 실측된 실패 모드).

판정자 3분류 (guides/skill-authoring.md §11 "결과가 binary(pass/fail)인가? → 스크립트"):
  DETERMINISTIC — 스크립트가 판정
  THRESHOLD     — 임계/문법 미정 → SKIP (정하면 DETERMINISTIC 승격)
  SEMANTIC      — 의미 판단 → SKIP (사람/모델 소관)

exit code (⛔ 3분 — modules/cross-validation.md §Negative-Result Gate 요소2):
  0 = 위반 없음
  1 = 위반 있음
  2 = configuration/parse error  ⛔ PASS도 SKIP도 아니다

Python 표준 라이브러리 전용. 루트는 자기 위치에서 해석한다(CWD 비의존).
"""
from __future__ import annotations
import argparse
import ast
import io
import json
import os
import re
import sys
import tokenize
from collections import defaultdict
from pathlib import Path
# fz-readers: waived frontmatter=2,fence=12,shell=1 — #N14 는 셸 · 파이썬 · JS 를 같은 줄 규칙으로 훑어 셸 파일의 따옴표 heredoc 본문만 건너뛴다 · 템플릿 ```yaml 예시 머리(문서 머리가 아니라 본문 울타리 안 예시) · GitHub 앵커 재현용 GFM 울타리(3칸 들여쓰기 · setext) · ```bash 블록 추출
sys.path.insert(0, str(Path(__file__).resolve().parent))   # 형제 모듈 — importlib 로 이 파일만 실어도(lint fixture) 찾는다
import shell_comments
import operating_docs   # 운영 문서 글롭의 한 곳
import fz_readers   # 스킬 · 에이전트 머리(경계 · 같은 줄 값 · 이어진 줄 접기 · metadata 하위 칸) — 같은 칸을 읽는 소비자(tools · 스킬 플래그 · gpt_kinds)와 같은 규칙으로
ROOT = Path(__file__).resolve().parent.parent   # scripts/ → 플러그인 루트

# ─────────────────────────────────────────────────────────────────────────────
# 항목 레지스트리 (SSOT)
# ─────────────────────────────────────────────────────────────────────────────
ITEMS = [
    # id,   판정자,          대상,        설명
    ("1",  "DETERMINISTIC", "fz-*",      "YAML 필수 필드 (L1 fz 정책 4 + L2 fz 정책 2) — 정본 modules/governance.md §스킬 최소 기준"),
    ("2",  "SEMANTIC",      "fz-*",      "MCP 유효성 — allowed-tools의 MCP 도구 실존 (서버 상태 의존)"),
    ("3",  "DETERMINISTIC", "fz-*",      "provides/needs 충족 + DAG 사이클 부재 + 쓰는 토큰이 templates/skill-template.md § Capability Token Registry 표에 있는가(표를 못 읽으면 판정 불가 · 쓰는 스킬이 없는 등록 토큰은 보지 않는다)"),
    ("4",  "DETERMINISTIC", "fz-*",      "intent-triggers 겹침 · 누수 — 합성 corpus(tests/fixtures/routing/intent-corpus/cases.tsv)의 필수 · 금지 라벨을 scripts/intent_route_probe.py 로 판정(F-528 — 임계를 문장 단언으로 정했다) · user-invocable 스킬마다 modules/intent-registry.md 에 행이 있고 스킬 YAML 의 갈래가 그 행에 글자 그대로 있는가(한 방향 — registry 에만 있는 갈래는 보지 않는다)"),
    ("5",  "DETERMINISTIC", "fz-*",      "SKILL.md ≤500줄"),
    ("6",  "DETERMINISTIC", "all",       "깨진 파일 참조 — 백틱 경로(.md · .js · .py) + 비백틱 경로(.md 의 표 칸 · 산문 · 코드블록 — .py/.js 문자열은 범위 밖) + 루트 변수 경로(.md — `${FZ_PLUGIN_ROOT}/경로` · `$PLUGIN_ROOT/경로`, 중괄호 유무 무관 · 저장소 루트 기준만 · 다른 변수는 보지 않는다) · `skills/<이름>/` · `gpt-skills/<이름>/` 안 파일은 루트에서 못 찾으면 그 스킬 폴더 기준으로도 푼다(`references/` · `prompts/` 는 그 기준으로만 풀린다) · Markdown 링크 목적지는 #N15 소관(두 번 세지 않는다)"),
    ("7",  "DETERMINISTIC", "agents",    "에이전트 파일 필드 (name/description/model/tools · tools 는 키 줄에)"),
    ("12", "DETERMINISTIC", "agents",    "MCP 도구명 — **4축**: 2형식 문법 + retired 접두 재등장 + 인벤토리 선언 정합 + 본문 Primary ↔ frontmatter 서버 정합 (⛔ 실제 **가용성**(서버가 떠 있는가)만 #2 SEMANTIC 소관 — 정적으로 닫히지 않는다. 선언 여부는 여기서 닫는다)"),
    ("14", "DETERMINISTIC", "modules",   "100줄+ 모듈의 목차 존재"),
    ("16", "DETERMINISTIC", "agents",    "modules/native-agents.md 「fz 에이전트」 표 ↔ agents/ 양방향 일치"),
    ("N1", "DETERMINISTIC", "schemas",   "gpt_base_issue $defs 값이 소비 스키마와 일치 — severity enum + confidence 경계 (⛔ 값은 **인라인**한다: fz 스키마는 `$ref` 를 쓰지 않는다(실측 0건) — 본 검사가 인라인 정합을 본다)"),
    ("N2", "DETERMINISTIC", "infra",     "인벤토리 선언 ↔ 실측 카운트 — `CLAUDE.md` + `docs/architecture.md` 트리 표기 **양쪽** (한 곳만 보면 나머지가 조용히 낡는다)"),
    ("N3", "DETERMINISTIC", "all",       "줄번호 인용 — 현행 문서 · 워크플로 주석은 이 트리의 파일을 줄 번호로 인용하지 않는다(§ 제목이나 찾을 문구로 적는다 — 줄은 편집마다 밀린다). 이력 문서(CITE_HISTORY)만 대상 실재 + 행 범위 내 + **빈 줄 아님**을 본다. 꼴: `경로.확장자:N` · `경로.확장자 LN` · 앞 경로에 이어 적은 `:N` · 워크플로 주석의 LN · 스크립트(.py · .sh) 주석의 `폴더/파일.md:N`(이 트리에 있는 문서만 · 문자열은 보지 않는다) · 확장자 없는 `<이름>:N`(skills/<이름>/SKILL.md → agents/<이름>.md → modules/<이름>.md 순으로 풀리는 것만 — 어디서도 안 풀리면 인용이 아니라 건너뛴다) (⛔ 인용 *내용*의 정합은 여전히 검사하지 않는다 — 빈 줄만이 내용 판단 없이 닫히는 결정론 조각이다)"),
    ("N4", "DETERMINISTIC", "all",       "ERE alternation 오용 — `grep -E` 같은 줄의 `\\|` · 스킬 · 모듈 본문 `git grep -E` 안의 Perl 계열 이스케이프(F-788)"),
    ("N5", "DETERMINISTIC", "scripts",   "측정 명령의 신호 폐기 (`>/dev/null 2>&1` + exit 미사용)"),
    ("N6", "DETERMINISTIC", "scripts",   "루트 앵커 — **줄 단위 화이트리스트**(fail-closed). ⛔ 일반 분석 아님: 미지 형태는 거부하고 `ANCHOR_LINES` 에 명시 추가한다. `.sh` 는 첫 `<<` 이후를 데이터로 취급"),
    ("N7", "DETERMINISTIC", "all",       "셸 변수 정의-사용 불일치 — `[ ]`/`[[ ]]` × 인용/비인용 `-n`/`-z` 한정 (⛔ 범위 외: heredoc 내부·멀티라인 테스트·`${VAR:-기본값}`은 의도적 제외)"),
    ("N8", "DETERMINISTIC", "all",       "목차 앵커 해소 — GitHub slug + occupied 충돌 루프 + GFM fence 제외 (⛔ 범위 외: heading 내 inline markup·HTML)"),
    # ⛔ #N9 신설 근거 (2026-08-20 가이드 전수 감사): `§N.M` 참조 462건 중 어떤 검사도 해소를
    #    확인하지 않았다. 실측으로 두 형태의 성질이 갈렸다 —
    #    ⚠️ 아래 수치는 **모집단이 다르다** — (a)/(b)는 도입 판정용 프로브(guides·modules·skills·
    #       agents·templates 한정)이고, 본 검사의 실제 순회는 `walk_files()` 전체라 seen=149다.
    #    (a) `` `X.md` §N `` cross-file: 프로브 121건 → 위반 1, 오탐 0  → **본 검사가 담당**
    #    (b) 파일명 없는 `§N` self-file: 프로브 329건 → 위반 119(36%) → ⛔ **미도입**.
    #        대부분 다른 문서·논문의 절을 문맥상 축약한 표기(`§2.4`=OpenDev 논문, `§5.7`=experiment-log)라
    #        정적으로 대상 문서를 특정할 수 없다. 도입하면 오탐률이 CLAUDE.md 섹션 참조 검사를 내린 선례(89건 전부 오탐)를 재현한다.
    ("N12", "DETERMINISTIC", "all",     "`/sc:` 네임스페이스 형식 — `/sc:sc-*` 만 유효 (v4.35.0 에서 86곳을 고쳤는데 **지키는 검사가 없었다**. B14: done 판정의 오라클이 `mcp__serena__` 0건이었고 그것은 다른 대상을 잰다)"),
    ("N11", "DETERMINISTIC", "skills", "경량 경로 검증 계약 — light/tier 경로를 가진 스킬은 **그 경로 절차가 있는 문서**에 어떤 검증이 살아남는지 선언한다. ⛔ 절차를 모듈로 위임하면 그 모듈에도 있어야 한다 — SKILL.md 에만 적으면 위임 절차를 따르는 Lead 가 못 본다 (실측: Coverage Gate 가 `### 4. Confidence Matrix 출력` 안에 있는데 Tier 0 은 그 섹션을 건너뛴다)"),
    ("N10", "DETERMINISTIC", "schemas", "structured-output strict 준수 — `--output-schema`/`--schema` 로 **실제 전달되는** 스키마의 모든 객체가 `additionalProperties:false` + `required ⊇ properties` (⛔ 대상은 사용처 grep 으로 정한다: 파일명 목록도, top-level properties 유무도 아니다. gpt 에 넘기지 않는 스키마는 이 규칙의 대상이 아니다)"),
    ("N13", "DETERMINISTIC", "agents",   "memory 필드 재도입 금지 — `agents/`·`templates/` 에 `^memory:` 0 (A2-01·AC-7: 필드가 Read/Write/Edit 를 자동 부여해 Workflow 에이전트의 쓰기 없음 계약과 충돌하고, 세션 간 기록이 A/B 입력을 오염시킨다. guides 의 기능 설명 예시는 범위 밖)"),
    ("N9", "DETERMINISTIC", "all",       "cross-file 섹션 앵커 — `` `X.md` §N `` 의 번호 heading · `` `X.md` § 제목 `` 의 절 이름(F-1295)이 대상 문서에 실재 (⛔ 범위 외: 파일명 없는 `§N` — 대상 특정 불가, 실측 오탐 36%)"),
    ("N14", "DETERMINISTIC", "all",      "빈 mktemp 치환 cd — 실행 코드(.sh·.py·.js)의 `cd`/`pushd` 인자가 `$(mktemp …)` 치환 0 (F-355: mktemp 가 실패하면 `cd \"\"` 가 성공해 현재 폴더가 임시 폴더가 되고 정리가 그 폴더를 지운다. ⛔ 범위 외: 주석·`.sh` 따옴표 구분자 heredoc 본문·`.md` 의 BAD 예시 — 설명이다 · 결과를 확인 없이 변수로 받은 뒤 `cd \"$d\"` 하는 두 줄 꼴)"),
    ("N15", "DETERMINISTIC", "all",      "상대 Markdown 링크 · 앵커 해소 — `](경로#조각)` 의 경로는 **그 문서 폴더 기준**으로 실재(파일시스템)를 보고, `#조각` 은 대상 문서(조각만 있으면 그 문서)의 heading slug(#N8 규칙 + H1)에서 찾는다. 펜스 · 인라인 코드 스팬 · URL 은 뺀다. 꺾쇠 목적지 `<…>` 는 벗겨서 판정한다. 소관: 목차 블록의 같은 파일 앵커는 #N8 · 링크 목적지 밖의 경로 표기는 #6 (⛔ 범위 외 — 건너뛴다: 참조형 링크 · HTML 앵커 · .md 아닌 대상의 조각 · `%` 가 든 목적지 · `/` 로 시작하는 목적지)"),
    ("N16", "DETERMINISTIC", "scripts",  "파이썬 컴파일 경고 — `scripts/*.py` · `mods/*/hooks/*.py` 를 컴파일해 SyntaxWarning(잘못된 이스케이프) 0 (F-1152: 부를 때마다 stderr 에 경고가 섞였다)"),
    ("N17", "DETERMINISTIC", "all",      "로드본 검사 호출 — 문서가 `${FZ_PLUGIN_ROOT}/scripts/` · `{플러그인 루트}/scripts/` 로 부르는 스크립트 가운데 자기 위치의 부모 트리를 검사하는데 그 호출에 `--root` 가 없는 것 0 (F-1301: 고치는 트리가 아니라 로드된 판을 검사한다 — 그 트리의 루트에서 상대 경로로 부른다)"),
    ("N18", "DETERMINISTIC", "all",      "층 방향 — 아래 층이 위 층을 경로로 가리키는 (파일, 대상) 쌍이 허용 표 `tests/fixtures/docs/layer-allow.tsv` 와 같다: 표에 없는 쌍도, 표에만 남은 쌍도, 그 길을 적은 행이 없는 모듈 순환도, 언어 팩(`modules/domains/`)의 파일을 표를 거치지 않고 적은 줄도 위반(정본 `docs/architecture.md` § 층). 재는 방향 = modules → skills · guides · mods / skills → guides · mods / scripts → 스킬 폴더 코드 · mods. ⛔ 범위 외: 이름만 적은 참조 · 트리에 없는 대상 · workflows · agents"),
]
DET = {i for i, k, _, _ in ITEMS if k == "DETERMINISTIC"}

# ─────────────────────────────────────────────────────────────────────────────
# MIN_HITS — 각 검사가 최소 몇 개의 후보를 봐야 하는가 (순회 회귀 탐지)
#
# 왜 필요한가 (2026-08-09 외부 감사 ISSUE-001·002): `hits`는 *본 후보 수*라 패턴이나
#   순회가 고장나도 0이 아니어서 `OK [검사 대상 N]`이 찍혔다. 실제로 #N2는 INV에 5개를
#   등재하고도 **3개만** 검사하며 통과했다 — 선언 형식 불일치를 조용히 skip했기 때문이다.
#   fixture는 *판정 로직*을 지키고, MIN_HITS는 *순회·수집*을 지킨다 (두 층).
#
# ⛔ 하한은 **보수적**으로 둔다 — 파일을 정당하게 삭제해도 즉시 깨지지 않도록.
#    미달 시 exit 2 메시지가 "트리 변화인가 도구 고장인가"를 묻는다.
# ⛔ 새 DETERMINISTIC 항목은 MIN_HITS를 **함께** 선언해야 한다 (구조 불변식이 강제).
# ─────────────────────────────────────────────────────────────────────────────
MIN_HITS = {
    "1": 15,     # 스킬 21개 — 보수적
    "3": 15,     # 동일
    "4": 10,     # 합성 corpus 16문장
    "5": 15,     # 동일
    "6": 300,    # 참조 실측 1809건(백틱 1430 · 비백틱 .md 248 · 루트 변수 .md 131 — README 의 링크 목적지 9건은 #N15 소관) — 하한 300 은 보수적으로 유지
    "7": 5,      # 에이전트 8개
    "14": 20,    # 목차 보유 모듈 30개
    "16": 5,     # 에이전트 8개
    # ⛔ #12 는 agents + skills 의 `tools:`/`allowed-tools:` 를 함께 본다 — 실측 34파일.
    #    보수적으로 10. 0 으로 두면 walk 실패가 "위반 0건" 으로 조용히 통과한다(fail-open).
    "12": 10,
    # ⛔ #N12 는 `/sc:` 토큰을 센다 — 실측 8건(2026-12-24). 보수적으로 4.
    #    0 으로 두면 walk 실패가 "위반 0건" 으로 통과한다 — B14 가 고치려는 바로 그 형태다.
    "N12": 4,
    # ⛔ #N1·#N2는 **여유 0**이 의도된 설계다. 하한은 *최소*이므로 항목 추가는 발화하지 않고
    #    **삭제만** 발화한다 — 소비 스키마나 INV 카테고리가 줄면 그때는 검토가 옳다.
    #    ⚠️ 미래 편집자: 여유가 0이라고 낮추지 말 것. 낮추면 "조용히 검사에서 빠짐"이 다시 가능해진다.
    "N13": 5,    # agents 8 + templates — 순회가 죽으면 '위반 0건' 으로 통과한다(fail-open)
    "N1": 4,     # 소비 스키마 4개 — 삭제 시 발화(의도)
    "N2": 5,     # INV 카테고리 5개 전부 검사돼야 한다 (S6에서 3→5, 선언 형식 통일과 원자적)
    "N3": 10,    # 줄번호 인용 — 이력 문서에 남은 것만 센다(현행 문서는 0 이 정상)
    "N4": 15,    # grep -E 줄 29건
    # ⛔ N5·N6 는 하한만으로 "한 언어 계열 소실"을 못 잡는다(py 전멸 시 sh 6개가 남아 통과) —
    #    그 방어는 **통합 fixture 의 계열별 픽스처**(bad_n6.py + bad_n6.sh)가 담당한다 (ISSUE-007)
    "N5": 5,     # 스크립트 10개
    "N6": 5,     # 스크립트 10개
    "N7": 5,     # 셸 테스트 15건
    "N8": 100,   # 목차 앵커 237건
    "N9": 200,   # cross-file § 참조 실측 610(번호 177 · 제목 433) — 한쪽 식이 죽어도 드러나게 번호만의 수보다 높인다
    "N10": 10,   # 배선된 응답 스키마 4개 × 객체 3~6 = 17 (실측) — 보수적으로 10
    "N11": 2,    # 줄인 경로 보유 스킬 **실측 3**(fz-explain·fz-modernize·fz-peer-review — 2026-12-24 단일 방식 뒤)
                 #   ⛔ 0 으로 두면 walk 실패 시 대상 0개로 조용히 통과한다(fail-open)
                 #   ⛔ 121은 도입 판정 프로브(5개 디렉토리 한정) 값이니 하한 근거로 쓰지 말 것
    "N14": 70,   # 실행 코드의 `cd`/`pushd` 줄 **실측 147**(2026-10-08 · .sh 139 · .py 8 · .js 0 — 자기 파일 제외 · 지금 값은 `--only N14` 의 검사 대상) — 절반 이하로 보수적. 하한은 순회·확장자 집합
                 #   붕괴를 잡는다 — 주석·heredoc 과잉 제거(fail-open)는 하한 위에서도 남으므로 self-test·통합 fixture 가 잡는다
    "N16": 60,   # 파이썬 파일 실측 107(2026-12-25)
    "N17": 60,   # `${FZ_PLUGIN_ROOT}/scripts/` · `{플러그인 루트}/scripts/` 호출 실측 152
    "N18": 100,  # 위로 가리키는 참조 줄 실측 255(2026-12-27). 줄이는 것이 목적이라 하한을 낮게 둔다
    "N15": 10,   # 링크 **실측 30**(파일 링크 18 · 목차 밖 같은 파일 앵커 12 — #N8 소관으로 건너뛴 목차 앵커 275건은 세지 않는다) — 보수적으로 10
}


SKIP_DIRS = {".git", "worktrees", "node_modules", ".fz-work", "__pycache__"}
SKIP_REL_PARTS = ("docs/releases/",)


# ─────────────────────────────────────────────────────────────────────────────
# 공통 유틸
# ─────────────────────────────────────────────────────────────────────────────
def walk_files(*exts: str, root: Path | None = None):
    """⛔ `root` 는 **통합 fixture 전용** 주입점 (S8) — 기본값은 전역 ROOT로 동작 호환을 유지한다.

    신설 근거(외부 감사 ISSUE-PLAN-003): 술어 fixture + MIN_HITS 만으로는 end-to-end가 아니다.
      잘못된 파일 순회 · 잘못된 디렉토리 제외 · 잘못된 블록 문맥 · 결과 반전이 전부 통과한다.
      ⇒ 임시 트리를 주입해 `chk_*` 를 **통째로** 호출하고 위반 위치·건수를 단정한다.
    """
    base = root or ROOT
    for dp, dns, fns in os.walk(base):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            p = Path(dp) / fn
            rel = p.relative_to(base).as_posix()
            if any(s in rel for s in SKIP_REL_PARTS):
                continue
            if exts and not fn.endswith(exts):
                continue
            yield rel, p


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


NESTED_KEY = "_metadata"   # ⛔ `_` 시작 — frontmatter 키 정규식(`[A-Za-z]…`)과 충돌 불가


def frontmatter(p: Path):
    """(dict, 본문줄수). frontmatter 미존재/미종료는 None 반환 → 호출자가 parse error 처리.

    ⛔ `metadata:` 블록의 **1단계 하위 키**는 별도 dict 로 모아 `d[NESTED_KEY]` 에 담는다
       (조회는 `fm_get()` 경유 — S7 에서 최상위 폴백 회수). 표준 들여쓰기는 **2-스페이스**이고
       [실측 272/272], `^ {2,}` 는 더 깊은 `key:` 줄도 1단계로 받아 폭 차이에 깨지지 않는다.
    ⛔ 분기는 **`metadata` 블록 안에서만** 갈린다 — 그 밖의 연속행 접기는 종전과 같은 경로를
       탄다(REQ_L1·REQ_L1_FZ·에이전트 frontmatter·#N* 검사의 입력 불변).
    """
    text = read(p)
    lines = text.split("\n")
    got = fz_readers.folded_frontmatter(text)   # 경계 · 같은 줄 값 · 이어진 줄 접기 · metadata 하위 칸 = 공용 판독기(열 0 의 --- 만 경계)
    if got is None:
        return None, len(lines)
    d, nested = got
    if nested:
        d[NESTED_KEY] = nested
    n = len(lines) - (1 if lines and lines[-1] == "" else 0)
    return d, n


def fm_get(fm: dict, key: str, default=None):
    """frontmatter 조회 — **`metadata:` 하위만** (S4 하위호환 창은 S7 에서 회수).

    ⛔ 최상위 폴백을 지웠다: L2 fz 정책 키(`provides`·`needs`·`intent-triggers`)의 정본
       위치는 `metadata:` 하위 하나뿐이며, 최상위에 남은 키는 #1 에서 누락으로 잡힌다.
       정본 선언 = `modules/governance.md` § 스킬 최소 기준.
    ⛔ L1 최상위 4키(fz 정책)는 이 함수를 거치지 않는다 — `chk_1` 이 `fm` 최상위를 직접 본다.
    """
    return fm.get(NESTED_KEY, {}).get(key, default)


def find_named_defs(node, name: str, path: str = "") -> list[tuple[str, dict]]:
    """`name` 키의 정의 노드를 모두 수집한다 (범용 — severity·confidence 등)."""
    out: list[tuple[str, dict]] = []
    if isinstance(node, dict):
        for k, val in node.items():
            if k == name and isinstance(val, dict):
                out.append((f"{path}/{name}", val))
            out += find_named_defs(val, name, f"{path}/{k}")
    elif isinstance(node, list):
        for idx, x in enumerate(node):
            out += find_named_defs(x, name, f"{path}[{idx}]")
    return out


def find_severity_defs(node, path: str = "") -> list[tuple[str, dict]]:
    """JSON 트리를 순회해 `severity` 정의 노드를 모두 수집한다 (enum · `$ref` 양쪽).

    ⛔ 정규식으로 `critical` 포함 enum을 찾던 1차 방식은 *critical 삭제*를 탐지하지 못했다 (ISSUE-004).
    ⛔ 2차(inline enum만 인정)는 **`$ref` 로 base를 재사용하는 정당한 형태를 위반으로 만들었다** —
       그게 SSOT를 지키는 방식인데도 (ISSUE-005 / ISSUE-PLAN-005). 이제 `$ref` 를 resolve한다.
    """
    out: list[tuple[str, dict]] = []
    if isinstance(node, dict):
        for k, val in node.items():
            if k == "severity" and isinstance(val, dict):
                out.append((f"{path}/severity", val))
            out += find_severity_defs(val, f"{path}/{k}")
    elif isinstance(node, list):
        for idx, x in enumerate(node):
            out += find_severity_defs(x, f"{path}[{idx}]")
    return out


def resolve_ref(ref: str, base_doc: dict, base_name: str):
    """`file#/a/b` 또는 `#/a/b` 를 따라간다. 반환: (enum 또는 None, 오류 메시지 또는 None).

    ⛔ 로드/경로 실패는 **조용히 통과시키지 않는다** — 호출자가 ParseError로 승격한다.
    """
    file_part, _, frag = ref.partition("#")
    if file_part and Path(file_part).name != base_name:
        return None, f"알 수 없는 `$ref` 대상 파일: {file_part} (base는 {base_name})"
    cur = base_doc
    for seg in [s for s in frag.split("/") if s]:
        if not isinstance(cur, dict) or seg not in cur:
            return None, f"`$ref` 경로 미해소: {ref}"
        cur = cur[seg]
    if not isinstance(cur, dict) or not isinstance(cur.get("enum"), list):
        return None, f"`$ref` 대상에 enum 부재: {ref}"
    return cur["enum"], None


SKILLS = sorted(ROOT.glob(operating_docs.SKILL_DOCS))
AGENTS = sorted(ROOT.glob(operating_docs.AGENTS))
MODULES = sorted(ROOT.glob(operating_docs.MODULES))
SCRIPTS = sorted(p for p in (ROOT / "scripts").glob("*") if p.is_file())


# ─────────────────────────────────────────────────────────────────────────────
# 검사 구현 — 각 함수는 (violations, positive_control_hits) 반환
#   positive_control_hits: 검사기가 실제로 무언가를 봤다는 증거 (0이면 도구 고장 의심)
# ─────────────────────────────────────────────────────────────────────────────
REQ_L1 = ("name", "description", "user-invocable")
REQ_L1_FZ = ("allowed-tools",)   # 최상위 키지만 공식 사양에서는 선택 — fz 정책으로 필수다(정본 modules/governance.md § 스킬 최소 기준)
REQ_L2 = ("provides", "needs")


def chk_1():
    v, seen = [], 0
    for p in SKILLS:
        name = p.parent.name
        fm, _ = frontmatter(p)
        if fm is None:
            raise ParseError(f"skills/{name}/SKILL.md: frontmatter 파싱 실패")
        seen += 1
        miss = ([f for f in REQ_L1 + REQ_L1_FZ if f not in fm]
                + [f for f in REQ_L2 if fm_get(fm, f) is None])   # ⛔ L2 는 `metadata:` 하위**만** (S7 창 회수)
        if miss:
            v.append(f"skills/{name}/SKILL.md: 필수 필드 누락 {miss}")
    return v, seen


TOKEN_ROW = re.compile(r"^\| `([A-Za-z][A-Za-z0-9_-]*)` \|", re.M)


def token_registry(root: Path) -> set[str]:
    """templates/skill-template.md 의 토큰 표 — 못 읽으면 ParseError(빈 표로 통과시키지 않는다)."""
    p = root / "templates" / "skill-template.md"
    m = re.search(r"^## Capability Token Registry[ \t]*\n(.*?)(?=^## |\Z)", read(p) if p.is_file() else "", re.M | re.S)
    toks = set(TOKEN_ROW.findall(m.group(1))) if m else set()
    if not toks:
        raise ParseError("templates/skill-template.md 의 Capability Token Registry 표를 읽지 못했다 — 토큰 등록 여부 판정 불가")
    return toks


def chk_3(root: Path | None = None):
    prov, need, seen = {}, {}, 0
    table = token_registry(root or ROOT)
    for p in sorted((root / "skills").glob("*/SKILL.md")) if root else SKILLS:
        name = p.parent.name
        fm, _ = frontmatter(p)
        if fm is None:
            raise ParseError(f"skills/{name}: frontmatter 파싱 실패")
        seen += 1
        prov[name] = re.findall(r"[A-Za-z][A-Za-z0-9_-]*", fm_get(fm, "provides", ""))
        need[name] = [t for t in re.findall(r"[A-Za-z][A-Za-z0-9_-]*", fm_get(fm, "needs", "")) if t != "none"]
    producer = defaultdict(set)
    for s, ts in prov.items():
        for t in ts:
            producer[t].add(s)
    v = [f"{s}: needs '{t}' — provides 하는 스킬 없음" for s, ts in need.items() for t in ts if t not in producer]
    v += [f"{s}: {field} '{t}' — templates/skill-template.md 의 Capability Token Registry 표에 없음"
          for field, used in (("provides", prov), ("needs", need)) for s, ts in used.items() for t in ts if t != "none" and t not in table]
    # DAG 사이클
    edges = defaultdict(set)
    for s, ts in need.items():
        for t in ts:
            edges[s] |= producer.get(t, set())
    color = {}

    def dfs(u, stack):
        color[u] = 1
        for w in edges.get(u, ()):
            if w == u:
                v.append(f"자기 순환: {u}")
            elif color.get(w) == 1:
                v.append("사이클: " + " -> ".join(stack + [w]))
            elif color.get(w, 0) == 0:
                dfs(w, stack + [w])
        color[u] = 2

    for s in prov:
        if color.get(s, 0) == 0:
            dfs(s, [s])
    return v, seen


def chk_4(root: Path | None = None):
    """intent-triggers 겹침 · 누수 — 합성 corpus 단언과 스킬 YAML 갈래의 등록 여부를 intent_route_probe 로 판정한다(F-528). 표가 깨지면 위반 1건(판정 불가 사유)."""
    import importlib.util
    base = root or ROOT
    probe = ROOT / "scripts" / "intent_route_probe.py"
    cases = base / "tests" / "fixtures" / "routing" / "intent-corpus" / "cases.tsv"
    if not probe.is_file() or not cases.is_file():
        return [f"#4 판정 불가 — {probe.name} 또는 cases.tsv 가 없다"], 0
    spec = importlib.util.spec_from_file_location("intent_route_probe", probe)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        v, n = mod.run_cases(cases, mod.rows_of(base))
        return v + mod.yaml_gap(base), n
    except mod.Unrun as e:
        return [f"#4 판정 불가 — {e}"], 0


def chk_5():
    v, seen = [], 0
    for p in SKILLS:
        _, n = frontmatter(p)
        seen += 1
        if n > 500:
            v.append(f"skills/{p.parent.name}/SKILL.md: {n}줄 > 500")
    return v, seen


_REF_PATH = (r"((?:guides|modules|skills|workflows|agents|scripts|schemas|examples|templates|gpt-skills|references|prompts)"
             r"/[A-Za-z0-9_./\-]+\.(?:md|js|py|sh|json))")
PATHREF = re.compile(r"`" + _REF_PATH + r"`")
# 비백틱 경로 — **.md 전용**(표 칸 · 산문 · 코드블록). .py/.js 는 백틱만 본다: 문자열 리터럴의 예시 경로가
#   깨진 참조 142건으로 걸린다(이 검사를 넣을 때의 실측 — self-test · fixture 의 합성 경로). .md 의 비백틱 적중은 256건 중 깨진 것 1건(REF_ALLOW 의 fixture 경로)이었다.
# 앞 경계: 낱말 글자 · 백틱(백틱 경로는 PATHREF 몫 — 두 번 세지 않는다) · `/`(상대 · URL 경로의 꼬리) · `.` · `-` · `$` · `}`
# 뒤 경계: 낱말 글자 · `-` · 이어지는 확장자(`.` + 영숫자 — `hooks.json.example` 이 `hooks.json` 으로 잘리지 않게)
# ⛔ 낱말 글자는 ASCII 로 둔다 — `\w` 는 한글을 포함해 `modules/x.md의` 처럼 조사가 붙은 참조를 놓친다(현 트리 1건 실측)
_REF_TAIL = r"(?![A-Za-z0-9_\-]|\.[A-Za-z0-9])"
PATHREF_BARE = re.compile(r"(?<![A-Za-z0-9_`/.\-$}])" + _REF_PATH + _REF_TAIL)
# 루트 변수 경로 — **.md 전용** · `"${FZ_PLUGIN_ROOT}/scripts/x.sh"` · `"$PLUGIN_ROOT/scripts/x.py"`(중괄호 유무 무관). 코드블록의 정규
#   표기인데 앞 경계(`/`)가 막아 PATHREF_BARE 는 이 꼴을 보지 않는다. 변수는 이 트리가 플러그인 루트(= 저장소 루트)로 쓰는 두 이름뿐이다 —
#   아무 `$X/` 나 받지 않는다(GPT CLI 홈 · mod 의 `${CLAUDE_PLUGIN_ROOT}` 는 저장소 루트가 아니고, `$R` 같은 한 글자 이름은 스니펫마다
#   뜻이 다르다). 저장소 루트를 못 박은 표기라 스킬 폴더 기준으로 다시 풀지 않는다. 뒤 경계(_REF_TAIL)는 PATHREF_BARE 와 같다
PATHREF_ROOT = re.compile(r"\$(?:\{(?:FZ_)?PLUGIN_ROOT\}|(?:FZ_)?PLUGIN_ROOT)/" + _REF_PATH + _REF_TAIL)
# 의도된 플레이스홀더·예시 (본 감사에서 FP로 판정된 것 — 근거는 plan/plan-final.md S9)
REF_ALLOW = {
    "modules/X.md", "templates/X.md",
    "modules/shared-utils.md",            # forward-looking 후보 (governance 게이트)
    "scripts/check_patterns.sh",          # skill-authoring §11 표의 예시
    "scripts/parse_build_log.sh",         # 동
    "scripts/foo.py",                     # 게이트 fixture(tests/fixtures/gates/affected)의 합성 경로 — 기대 출력이 이 글자를 단정한다
}


# 절 제목 참조 — `` `파일.md` § 제목 ``(F-1295). 번호 절은 SECREF 다(둘 다 #N9). 제목 뒤에 본문이 조사까지 붙어 이어지므로 '제목이 어디서 끝나는가'
#   를 정하지 않는다 — 대상 문서의 이름 하나라도 참조 글의 앞머리이거나, 참조 첫 토막(4자 이상 — 짧으면 아무 절에나 맞는다)이 이름의 앞머리이거나, 앞 12자가 같으면 있는 절로 본다.
#   오탐 실측: 출하본 0.69.0 의 제목 참조 427건에서 0 · 0.68.0 의 458건에서 1(제목 일부만 적음) · 0.60.0 의 415건에서 8(없는 제목 3 · 일부만 적은 것 5).
#   ponytail: 앞 12자가 같은 다른 제목이 남아 있으면 지운 절을 놓친다 — 놓침이 관측되면 낱말 단위 대조로 바꾼다.
SECTITLE = re.compile(r"`([A-Za-z0-9_./\-]+\.md)`\s*§\s*(?=[^\s§0-9])")
_SEC_NUM = re.compile(r"^§?\s*(?:[0-9]+[a-z]?(?:[.\-][0-9]+[a-z]?)*|([a-z]))[.)]?\s+")
_SEC_BOLD = re.compile(r"^(?:[>\-*]\s+)*(?:[⛔⭐✅]\s*)?\*\*([^*]+)\*\*", re.M)
_SEC_CUT = re.compile(r"\s*[(:—]|\s+[-–]+\s")
_SEC_CHUNK = re.compile(r"\s*[—(),;:|§→]|\s+[·+/]\s|\.(?:\s|$)")


def _sec_norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[`*\"'“”‘’「」\[\]⛔⭐✅]", "", s)).strip().lower()


def sec_names(txt: str) -> set[str]:
    """문서가 절 이름으로 불릴 수 있는 글 — heading(번호 뗀 것 · 괄호 · 대시 앞까지 · 괄호 안 별칭)과 줄 머리 굵은 글. 글자 번호 절(`### e. …`)은 `e!`."""
    out: set[str] = set()
    for h in iter_headings(txt, h1=True):
        n = _sec_norm(h)
        m = _SEC_NUM.match(n)
        if m and m.group(1):
            out.add(m.group(1) + "!")
        for x in (n, _SEC_NUM.sub("", n)):
            out |= {x, _SEC_CUT.split(x)[0].strip()} | {a.strip() for a in re.findall(r"\(([^()]{4,})\)", x)}
    for b in _SEC_BOLD.findall(txt):
        n = _sec_norm(b)
        out |= {n, _SEC_CUT.split(n)[0].rstrip(" .")}
    return {x for x in out if len(x) > 1}


def sec_found(rest: str, names: set[str]) -> bool:
    """참조 글(§ 뒤 줄 끝까지)이 가리키는 절이 있는가."""
    rest = _sec_norm(rest)
    head = _SEC_CHUNK.split(rest)[0].strip()
    if not rest:
        return True
    return any((rest[0] == n[0] and not re.match(r"[a-z0-9]", rest[1:2])) if n[1:] == "!" else
               rest.startswith(n) or (len(head) > 3 and n.startswith(head)) or len(os.path.commonprefix([rest, n])) >= 12
               for n in names)


def chk_6(root: Path | None = None):
    """깨진 파일 참조. 백틱 경로는 .md · .js · .py 전부, 비백틱 경로 · 루트 변수 경로는 .md 만 본다(PATHREF_BARE · PATHREF_ROOT 주석).

    `skills/<이름>/` 안 파일의 경로는 저장소 루트에서 못 찾으면 그 스킬 폴더 기준으로 한 번 더 푼다
    (스킬 문서는 자기 `scripts/` · `templates/` 를 스킬 폴더 기준으로 적는다 — 현 트리 비백틱 3건이 이 기준으로만 풀린다).
    루트 변수 경로(`${FZ_PLUGIN_ROOT}/…`)는 저장소 루트로만 푼다.
    ⛔ Markdown 링크 목적지(펜스 · 코드 스팬 밖 — md_links)는 #N15 소관이라 그 열의 적중은 건너뛴다. 링크는 문서 폴더 기준으로
       풀어야 하고, 두 검사가 같은 깨진 목적지를 각자 보고하면 한 위반이 두 줄이 된다.
    """
    existing = {rel for rel, _ in walk_files(root=root)}
    v, seen = [], 0
    for rel, p in walk_files(".md", ".js", ".py", root=root):
        if rel == "CHANGELOG.md":
            continue
        parts = rel.split("/")
        skill = f"{parts[0]}/{parts[1]}/" if len(parts) > 2 and parts[0] in ("skills", "gpt-skills") else None
        pats = (PATHREF, PATHREF_BARE, PATHREF_ROOT) if rel.endswith(".md") else (PATHREF,)
        txt = read(p)
        links = defaultdict(list)
        if rel.endswith(".md"):
            for li, _, s, e, _ in md_links(txt):
                links[li].append((s, e))
        for i, line in enumerate(txt.split("\n"), 1):
            for pat in pats:
                for m in pat.finditer(line):
                    if any(s <= m.start() < e for s, e in links.get(i, ())):
                        continue                          # 링크 목적지 — #N15 소관
                    seen += 1
                    t = m.group(1)
                    own = pat is not PATHREF_ROOT and t.startswith(("references/", "prompts/"))
                    if own and not skill and not rel.endswith(".md"):
                        continue                          # 스킬 밖 코드 주석의 일반 표기 — 어느 스킬 폴더인지 정하지 않는다
                    if t in REF_ALLOW or (t in existing and not (own and skill)) or (skill and pat is not PATHREF_ROOT and skill + t in existing):
                        continue
                    v.append(f"{rel}:{i}: 깨진 참조 `{t}`")
    return v, seen


def _tools_off_key_line(text: str) -> bool:
    """에이전트 `tools:` 가 키 줄 아래로 이어지는가 — 같은 줄만 읽는 소비자(declared_tools · _agent_tools · fz_wf_metrics)와 답이 갈린다."""
    got = fz_readers.folded_frontmatter(text)
    return bool(got) and "tools" in got[0] and got[0]["tools"] != (fz_readers.frontmatter(text) or {}).get("tools")


def chk_7():
    v, seen = [], 0
    for p in AGENTS:
        fm, _ = frontmatter(p)
        if fm is None:
            raise ParseError(f"agents/{p.name}: frontmatter 파싱 실패")
        seen += 1
        miss = [f for f in ("name", "description", "model", "tools") if f not in fm]
        if miss:
            v.append(f"agents/{p.name}: 필드 누락 {miss}")
        if _tools_off_key_line(read(p)):
            v.append(f"agents/{p.name}: tools 는 키 줄에 쉼표로 적는다 — 아래로 이어 쓰면 같은 줄만 읽는 소비자가 다른 목록을 읽는다")
    return v, seen


# ─────────────────────────────────────────────────────────────────────────────
# #12 MCP 도구명 — 3축 (문법 · retired 재등장 · Primary 정합)
#
# 왜 필요한가: 같은 클래스가 **세 서버째** 손으로 고쳐졌다 — `/sc:` 네임스페이스(v4.35.0 86곳) ·
#   Serena 런타임 접두(v4.35.0 148곳) · LSP·JIRA(v4.36.0 18곳). 매번 배선이 죽어 있었고
#   오류는 나지 않았다: `tools:` 는 목록이 **전부** 미해결일 때만 launch 가 실패하므로
#   `Read, Grep, Glob` 이 살아 있으면 MCP 항목만 조용히 빠진다(워커 251회 Serena 호출 0).
#
# ⛔ 전체 문법을 정하지 않는다 — 아래 3축만 결정론으로 닫고 나머지는 SKIP 으로 **인쇄**한다.
#   축3(실제 가용성)은 #2 SEMANTIC 소관이다: 문법이 맞아도 등록되지 않은 서버는 여기서 못 잡는다.
#
# 형식 2종 [verified: code.claude.com/docs/en/mcp · 실측 27 고유 토큰]:
#   플러그인 제공 — mcp__plugin_<plugin>_<server>__<tool>
#   일반         — mcp__<server>__<tool>
#   ⛔ 도구명에 하이픈이 들어간다(`mcp__context7__query-docs`) — 문자 클래스에 포함해야 한다.
MCP_TOKEN = re.compile(r"mcp__[A-Za-z0-9_-]+(?:__[A-Za-z0-9_-]+)?")
# ⛔ 플러그인 이름은 **kebab-case** 를 허용한다 [verified: code.claude.com/docs/en/plugins-reference].
#    이전 판은 `plugin_[A-Za-z0-9]+_` 라 `mcp__plugin_my-plugin_server__tool` 을 위반으로 잡았다
#    (현재 트리는 플러그인명이 `fz` 라 오탐 0 — 다른 플러그인 도입 시 발화했을 잠재 오탐).
MCP_OK = re.compile(r"^mcp__(?:plugin_[A-Za-z0-9-]+_[A-Za-z0-9-]+|[A-Za-z0-9-]+)__[A-Za-z0-9_-]+$")
# 본문의 서버 접두 언급(`mcp__plugin_fz_serena__` — 도구 이름 없이 그 서버의 도구 전부를 가리킨다)은
#   도구 이름이 아니라 이름공간이다. 심볼 도구 공통 블록이 이 꼴로 조건을 건다.
#   ⛔ 본문에서만 받는다 — frontmatter 선언의 빈 도구 이름은 배선 고장이라 형식 위반 그대로다.
#   받은 접두도 retired 축과 선언 축은 그대로 거친다(없는 서버의 접두는 잡힌다).
MCP_PREFIX_OK = re.compile(r"^mcp__(?:plugin_[A-Za-z0-9-]+_[A-Za-z0-9-]+|[A-Za-z0-9-]+)__$")

# ⛔ retired 접두 — 과거 드리프트로 **이미 고친** 이름이다. 문법만으로는 정상 형식과
#   구분되지 않으므로(둘 다 `mcp__<a>__<b>`) 명시 목록이 유일한 판별 수단이다.
#   재등장 = 회귀. 새 드리프트를 고칠 때마다 여기에 한 줄 추가한다.
# ⛔ **하드코딩하지 않는다.** 목록이 소비자마다 흩어지면 한 곳만 고쳐진다 —
#    N4 가 기록한 *"세 서버째 손으로 고쳤고 검사는 없다"* 가 그 증상이다.
#    단일 출처: `schemas/tool-inventory.json` (S3·S6·S20 이 같은 파일을 읽는다).
def _inventory() -> dict:
    """도구 인벤토리. ⛔ 부재·파싱 실패는 **빈 목록이 아니라 예외**다 —
    빈 목록으로 폴백하면 retired 축과 선언 축이 조용히 죽고 '위반 0건' 이 된다."""
    q = ROOT / "schemas" / "tool-inventory.json"
    try:
        with open(q, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        # ⛔ exit 2 = 설정/파싱 오류. PASS 도 SKIP 도 아니다 (이 파일의 3분 규약).
        print(f"⛔ 도구 인벤토리를 읽지 못했다 — {q}: {type(e).__name__}: {e}\n"
              f"   #12 의 retired·선언 축이 이 파일에 의존한다. 빈 목록으로 넘기면 축이 조용히 죽는다.",
              file=sys.stderr)
        raise SystemExit(2)


_INV = _inventory()
RETIRED_MCP = dict(_INV["retired_mcp_prefixes"])
DECLARED_SERVERS = set(_INV["mcp_servers"])

# 본문 Primary 는 **축약 이름**이다(`**Primary**: serena`) — frontmatter 의 전체 이름과
# 직접 대조할 수 없어 **서버 단위**로 맞춘다.
# ⛔ 실제 문서 형식은 `- **Primary**: serena` 다 — 리스트 접두 `- `/`*`/`+` 와 괄호 설명을
#    허용해야 한다. 이전 판(`^\s*\**Primary`)은 13개 에이전트에서 **매칭 0건**이었고, 그 0을
#    "위반 없음" 으로 읽으면 축 자체가 죽은 것을 통과로 오인한다 [외부: fz-gpt review #2].
PRIMARY_LINE = re.compile(r"^\s*(?:[-*+]\s*)?\**\s*Primary\**[^:：\n]{0,24}[:：]\s*(.+)$", re.M)
PRIMARY_ALIAS = {"serena": "plugin_fz_serena", "심볼 도구": "plugin_fz_serena", "문서 조회 도구": "context7",
                 "context7": "context7", "sequential-thinking": "sequential-thinking"}


def _mcp_servers(tools_field) -> set[str]:
    """frontmatter tools: 에서 서버 부분만 뽑는다."""
    raw = tools_field if isinstance(tools_field, str) else " ".join(map(str, tools_field or []))
    out = set()
    for t in MCP_TOKEN.findall(raw):
        m = re.match(r"^mcp__([A-Za-z0-9_-]+)__", t)
        if m:
            out.add(m.group(1))
    return out


def chk_12(root: Path | None = None):
    v, seen, primary_seen = [], 0, 0
    base = root or ROOT
    if root is None:
        targets = list(AGENTS) + list(SKILLS)
    else:
        targets = sorted((root / "agents").glob("*.md")) + sorted((root / "skills").glob("*/SKILL.md"))
    for p in targets:
        # ⛔ frontmatter() 의 두 번째 반환은 본문 **줄수(int)** 다 — 텍스트가 아니다.
        fm, _ = frontmatter(p)
        if fm is None:
            continue
        body = read(p)
        seen += 1
        rel = p.relative_to(base).as_posix()
        decl = fm.get("tools") or fm.get("allowed-tools") or ""
        decl_raw = decl if isinstance(decl, str) else " ".join(map(str, decl))
        # 축1 — 문법: frontmatter 와 본문의 모든 mcp 토큰
        decl_toks = set(MCP_TOKEN.findall(decl_raw))
        for tok in decl_toks | set(MCP_TOKEN.findall(body)):
            tok_ok = bool(MCP_OK.match(tok)) or (tok not in decl_toks and bool(MCP_PREFIX_OK.match(tok)))
            if not tok_ok:
                v.append(f"{rel}: MCP 도구명 형식 위반 `{tok}` — mcp__<server>__<tool> 또는 mcp__plugin_<plugin>_<server>__<tool>")
            # 축2 — retired 재등장
            for bad, fix in RETIRED_MCP.items():
                if tok.startswith(bad):
                    v.append(f"{rel}: retired MCP 접두 `{bad}` 재등장 ({tok}) → {fix}")
            # 축4 — **선언 정합**: 서버가 인벤토리에 있는가.
            # ⛔ 문법 축과 다르다 — `mcp__nosuchserver__x` 는 문법이 맞고 선언이 없다.
            # ⛔ 가용성 축과도 다르다 — 여기는 *우리가 선언했는가* 를 정적으로 닫고,
            #    *실제로 떠 있는가* 는 #2(SEMANTIC) 가 본다. 선언에 없는 이름은
            #    오타이거나 배선 누락이므로 정적으로 잡힌다(계획 C1: "문법만으로는
            #    '문법은 맞지만 등록되지 않은 서버' 를 못 잡는다").
            # ⛔ retired 토큰은 제외한다 — 같은 사실이 두 줄로 인쇄되고, 사람이 할 일은
            #    "인벤토리에 추가" 가 아니라 "새 이름으로 교체" 다(retired 축이 그것을 준다).
            if tok_ok and not any(tok.startswith(b) for b in RETIRED_MCP):
                srv = _mcp_servers(tok)
                for sv in srv:
                    if sv not in DECLARED_SERVERS:
                        v.append(f"{rel}: 미선언 MCP 서버 `{sv}` ({tok}) — "
                                 f"`schemas/tool-inventory.json` 의 mcp_servers 에 없다. "
                                 f"오타이거나 인벤토리 갱신 누락이다")
        # 축3 — 본문 Primary ↔ frontmatter 서버 정합
        if decl_raw:
            have = _mcp_servers(decl_raw)
            for m in PRIMARY_LINE.finditer(body):
                primary_seen += 1
                line = m.group(1).lower()
                for alias, server in PRIMARY_ALIAS.items():
                    if alias in line and server not in have:
                        v.append(f"{rel}: 본문 Primary 가 `{alias}` 를 지목하나 frontmatter 에 `mcp__{server}__*` 가 없다")
    # ⛔ 축 3 이 한 건도 안 돌면 **측정 실패**다 — 파일 수(seen)는 그것을 증명하지 않는다.
    if primary_seen == 0 and seen > 0:
        v.append(f"#12 축3(Primary 정합) 미작동 — Primary 선언 {primary_seen}건 / 대상 {seen}파일. 정규식이 실제 형식을 놓쳤을 수 있다")
    return v, seen


TOC = re.compile(r"^#+\s*(목차|Index|Contents|TOC)\b", re.M)


def chk_14():
    v, seen = [], 0
    for p in MODULES:
        txt = read(p)
        n = txt.count("\n") + 1
        if n < 100:
            continue
        seen += 1
        if not TOC.search(txt):
            v.append(f"{p.relative_to(ROOT).as_posix()}: {n}줄인데 목차 없음")
    return v, seen






# ⛔ 따옴표 키(`"memory": project`)도 YAML 에서 같은 키다 — 맨 앞 `memory:` 만 보면 재도입을 놓친다(GPT R-A 검토 001)
MEMORY_FIELD = re.compile(r"^[\"']?memory[\"']?\s*:\s*\S", re.M)


def chk_N13():
    """#N13 — `agents/`·`templates/` 의 `memory:` 필드. 가이드 §8.1 이 이유를 설명한다."""
    v, seen = [], 0
    files = [p for p in AGENTS] + sorted((ROOT / "templates").glob("*.md"))
    for p in files:
        tpl = p.parent.name == "templates"
        lines = read(p).split("\n")
        span = _frontmatter_span(lines, template=tpl)
        if not span:
            continue   # ⛔ frontmatter 를 못 찾은 파일은 검사한 것이 아니다 — 분모에 넣지 않는다(v4.40.0 리뷰: 템플릿 0줄 검사)
        seen += 1
        for i in span:
            if MEMORY_FIELD.match(lines[i]):
                v.append(f"{p.parent.name}/{p.name}:{i + 1}: memory 필드 — Workflow 계약(쓰기 없음)과 A/B 입력 고정을 깬다(guides/agent-team-guide.md §8.1)")
    return v, seen


def _frontmatter_span(lines, template=False):
    """frontmatter 줄 범위(0 기준) — 맨 앞 `---`~`---` 만 본다(본문의 예시 코드는 필드가 아니다 — GPT R-A 2라운드 001).
    템플릿은 1행이 제목이고 frontmatter 예시가 ```yaml 펜스 안에 있다 — 펜스 안 `---`~`---` 를 본다."""
    text = "\n".join(lines)
    close = fz_readers.frontmatter_close(text)   # 맨 앞 머리 — 경계는 frontmatter() 와 같은 공용 규칙
    if close is not None:
        return range(1, text.count("\n", 0, close[0]))
    if template:
        f0 = next((j for j, l in enumerate(lines) if l.strip().startswith("```yaml")), None)
        a0 = next((j for j in range(f0 + 1, len(lines)) if lines[j].strip() == "---"), None) if f0 is not None else None
        a1 = next((j for j in range(a0 + 1, len(lines)) if lines[j].strip() in ("---", "```")), None) if a0 is not None else None
        return range(a0 + 1, a1) if a1 else range(0)
    return range(0)


def chk_16():
    reg = ROOT / "modules" / "native-agents.md"
    if not reg.exists():
        raise ParseError("modules/native-agents.md 부재")
    sec = re.search(r"^## fz 에이전트\n(.*?)(?=^## |\Z)", read(reg), re.M | re.S)
    if not sec:
        raise ParseError("modules/native-agents.md 에 '## fz 에이전트' 절이 없다")
    listed = set(re.findall(r"^\|\s*([a-z][a-z0-9-]+)\s*\|", sec.group(1), re.M))
    actual = {p.stem for p in AGENTS}
    v = []
    for a in sorted(actual - listed):
        v.append(f"agents/{a}.md: native-agents.md 미등재")
    for a in sorted(listed - actual):
        v.append(f"native-agents.md: '{a}' 등재됐으나 agents/{a}.md 부재")
    return v, len(actual)


def chk_N1():
    sd = ROOT / "schemas"
    base = sd / "gpt_base_issue_schema.json"
    if not base.exists():
        raise ParseError("schemas/gpt_base_issue_schema.json 부재")
    try:
        bd = json.loads(read(base))
    except json.JSONDecodeError as e:
        raise ParseError(f"gpt_base_issue_schema.json JSON 파싱 실패: {e}")
    sev = bd.get("$defs", {}).get("severity", {}).get("enum")
    if not sev:
        raise ParseError("base 스키마에 $defs.severity.enum 부재")
    # ⛔ 대상은 **issue 스키마**다 — base 의 severity/confidence 를 소비하는 것들.
    #    2026-08-24 정정: 본 검사가 `schemas/*.json` 전부를 issue 로 가정해,
    #    게이트 처분(accept/revise/demote_to_manual)을 담는 `gpt_gate_verdict_schema` 를
    #    "severity 부재" 위반으로 만들었다. severity(문제 심각도)와 verdict(게이트 처분)는 축이 다르다.
    #    비-issue 스키마는 **파일명으로 제외하지 않는다** — 새 issue 스키마가 severity 를 빠뜨리면
    #    여전히 잡아야 하므로, `issues` 배열 보유 여부로 판별한다.
    # issue 스키마인지 **내용으로** 판정한다 — 파일명 목록은 새 스키마마다
    # 린터를 고치게 만든다(주석이 거부한 바로 그 결합).
    def _is_issue_schema(doc) -> bool:
        props = (doc.get("properties") or {})
        node = props.get("issues") or props.get("new_issues_found")
        return isinstance(node, dict) and node.get("type") == "array"
    v, seen = [], 0
    for f in sorted(sd.glob("*.json")):
        if f.name == base.name:
            continue
        try:
            doc = json.loads(read(f))
        except json.JSONDecodeError as e:
            raise ParseError(f"{f.name} JSON 파싱 실패: {e}")
        defs = find_severity_defs(doc)
        if not defs:
            if not _is_issue_schema(doc):
                continue  # issue 스키마가 아니다 — 대조 대상 자체가 없다
            seen += 1
            v.append(f"schemas/{f.name}: severity 정의 부재 — base와 대조 불가 (⛔ skip 아님)")
            continue
        for path, node in defs:
            seen += 1
            if isinstance(node.get("enum"), list):
                got = node["enum"]
            elif isinstance(node.get("$ref"), str):
                got, err = resolve_ref(node["$ref"], json.loads(read(base)), base.name)
                if err:
                    v.append(f"schemas/{f.name}{path}: {err}")
                    continue
            else:
                v.append(f"schemas/{f.name}{path}: enum도 `$ref`도 없다 — 대조 불가")
                continue
            if got != sev:
                v.append(f"schemas/{f.name}{path}: severity enum {got} ≠ base {sev}")

        # ⛔ 2026-08-10 확장 (4라운드 감사 ISSUE-004): severity **만** 보던 탓에
        #    `gpt_review_schema` 의 `confidence` 가 base 의 `minimum/maximum` 을 잃은 채
        #    통과했고 → `confidence: 101` 이 검증기를 통과했다. **경계도 정합 대상**이다.
        base_doc = json.loads(read(base))
        for cname, keys in (("confidence", ("minimum", "maximum")),):
            bdefs = find_named_defs(base_doc, cname)
            if not bdefs:
                continue
            want = {k: bdefs[0][1].get(k) for k in keys if k in bdefs[0][1]}
            if not want:
                continue
            for path, node in find_named_defs(doc, cname):
                seen += 1
                got = {k: node.get(k) for k in want}
                if got != want:
                    v.append(f"schemas/{f.name}{path}: {cname} 경계 {got} ≠ base {want}")
    return v, seen


# ⛔ 선언 카운트를 갖는 디렉토리는 전부 등재한다 — scripts/는 2026-08-09에 한 세션 안에서
#    6→7로 늘며 CLAUDE.md가 stale해졌다(미등재 탓에 #N2가 침묵). 새 디렉토리 카운트 추가 시 여기도 추가.
INV = {
    # ⛔ `skills` 는 두 문서가 모두 카운트를 적는데 INV 에 없어 **검사 밖이었다**
    #    (실측 2026-09-21: architecture.md 를 99개로 바꿔도 통과했다)
    "skills": lambda: len([q for q in (ROOT / "skills").iterdir() if q.is_dir()]),
    "modules": lambda: len(MODULES),
    "guides": lambda: len(list((ROOT / "guides").glob("*.md"))),
    "scripts": lambda: len(SCRIPTS),
    "agents": lambda: len(AGENTS),
    "workflows": lambda: len(list((ROOT / "workflows").glob("*.js"))),
}


# ⛔ 인벤토리 선언은 **CLAUDE.md 한 곳이 아니다** — `docs/architecture.md` 의 트리 표기도
#    같은 수를 적는다. 실측(2026-09-21): 그쪽 6개 중 **5개가 어긋나 있었다**(skills 21→22 ·
#    modules 42→45 · workflows 6→8 · scripts 13→33 · patterns 이동 미반영). 한 곳만 검사하면
#    나머지가 조용히 낡는다 — 같은 클래스가 `INDEX.md` 「다음 ID」에서도 났다(fz-findings F-032).
INV_DOCS = {
    "CLAUDE.md":           r"`{key}/`[^\n]*?\((\d+)\s*개",          # - `skills/` — 설명 (22개)
    "docs/architecture.md": r"├──\s*{key}/\s+(\d+)개",                # ├── skills/    22개
}


def chk_N2():
    v, seen = [], 0
    for doc, pat_tpl in INV_DOCS.items():
        dp = ROOT / doc
        if not dp.exists():
            raise ParseError(f"{doc} 부재")
        txt = read(dp)
        for key, counter in INV.items():
            m = re.search(pat_tpl.replace("{key}", re.escape(key)), txt)
            seen += 1
            if not m:
                if doc != "CLAUDE.md":
                    # architecture.md 는 전 디렉토리를 적지 않는다 — 적힌 것만 대조한다
                    continue
                v.append(f"{doc}: `{key}/` 카운트 선언 부재 또는 형식 불일치 "
                         f"— 형식은 `` - `{key}/` — 설명 (N개) `` (⛔ skip 아님)")
                continue
            declared, actual = int(m.group(1)), counter()
            if declared != actual:
                v.append(f"{doc}: `{key}/` 선언 {declared}개 ≠ 실측 {actual}개")
    return v, seen


# 숫자 뒤 경계는 ASCII 로 본다 — 한글도 \w 라 조사가 붙은 `x.md:12에` 를 놓친다. 띄어 쓴 `L3` 한 자리는 단계 이름(L1~L4)이라 뺀다
CITE = re.compile(r"([A-Za-z0-9_./\-]+\.(?:md|js|py|sh|json))(?::L?|#L|`?\s+line\s+|`?\s+\(?L(?=\d\d))(\d+)\b", re.A)
ANY_REPO = ("CLAUDE.md", "README.md")   # 어느 저장소에나 있는 이름 — 폴더 없이 적으면 대상 저장소의 파일일 수 있다
# 과거를 적는 문서 — 그때의 줄 번호가 기록이다. 그 밖의 문서 · 워크플로 주석에서는 줄 번호 인용이 위반이다
CITE_HISTORY = re.compile(r"^(?:experiment-log\.md$|modules/promotion-ledger\.md$|docs/(?:design|rationale)/|tests/)|/references/rationale\.md$")
# 파일 이름 없이 줄만 적은 꼴 — 앞에 든 경로에 이어 적은 `:203` · 워크플로 주석의 L47-55(그 주석은 이 트리의 문서를 가리킨다)
CITE_PATH = re.compile(r"[\w./-]+\.(?:md|js|py|sh|json|jsonl|tsv|ya?ml|toml|txt|swift|kt|java|tsx?|jsx|mm?|h|c|cpp|go|rs|rb|html|css)\b", re.A)   # 파일 확장자만 — `args.tier` 같은 코드 낱말은 주인이 아니다
JS_COMMENT = re.compile(r"(?:^|\s)//")
CITE_LINE = {".md": re.compile(r"`:\d{2,4}\b", re.A), ".js": re.compile(r"`:\d{2,4}\b|(?<![\w`])L\d{2,4}\b(?!\s*=)(?:-L?\d+)?", re.A)}
PORT = re.compile(r"(?:(?<![가-힣])포트|(?<![A-Za-z])port)[가-힣 ]{0,6}$", re.I)   # '리포트 · import' 는 포트가 아니다
PORT_AFTER = re.compile(r"`?\s*(?:번\s*)?(?:포트|port)", re.I)
# 확장자 없는 `<이름>:N` — 앞 경계가 낱말 글자 · `.` · `/` · `-` 가 아닌 자리만 본다(`SKILL.md:267` 의 `md:267` 이나
#   `a/이름:N` 꼬리를 다시 물지 않는다). 이름은 아래 순서로 실제 파일로 풀고, 어디서도 안 풀리면(`tier:3` · `path:120` ·
#   `ledger:81`) 인용이 아니라 건너뛴다. 확장자 있는 꼴은 basename 이 둘 이상이면 건너뛰므로 이 꼴을 하나도 보지 못했다.
CITE_BARE = re.compile(r"(?<![\w./-])([a-z][a-z0-9-]+)(?::|\s+line\s+)(\d+)")
CITE_BARE_TARGETS = ("skills/{}/SKILL.md", "agents/{}.md", "modules/{}.md")
# 스크립트는 주석의 `폴더/파일.md:N` 만 본다 — 이름만 적은 꼴과 문자열은 시험 자료 · 출력 예시가 대부분이다
SCRIPT_CITE = re.compile(r"(?<![\w.-])((?:[\w.-]+/)+[\w.-]+\.md):L?\d+\b", re.A)
def script_comments(txt: str, suffix: str) -> list[tuple[int, str]]:
    """(줄 번호, 주석 글) — .py 는 토큰으로 읽고(문자열 안의 `#` 은 주석이 아니다) .sh 는 `shell_comments` 로 읽는다. 이 저장소의 셸 스크립트는 파이썬을 heredoc 으로
    담고, 그 주석도 이 트리의 문서를 가리킨다."""
    if suffix == ".py":
        return [(t.start[0], t.string) for t in tokenize.generate_tokens(io.StringIO(txt).readline) if t.type == tokenize.COMMENT]
    return shell_comments.comments(txt)


def chk_N3(root: Path | None = None):
    """현행 문서는 이 트리 파일의 줄 번호 인용 자체가 위반이다 · 이력 문서(CITE_HISTORY)는 인용의 **구조**만 판정한다 — 파일 실재 · 행 범위 · 빈 줄 여부.

    꼴은 CITE(확장자 있음) · CITE_BARE(확장자 없음) 둘이다. 이름이 이 트리에서 안 풀리는 인용(사용자 코드 · 외부 저장소)은 건너뛴다.

    ⛔ 인용 *내용*의 정합(그 줄이 정말 그 주장을 뒷받침하는가)은 여전히 사람 몫이다.
       빈 줄만 예외인 이유: 내용을 읽지 않고도 오류임이 확정되는 유일한 조각이다.
    ⛔ `root` 는 통합 fixture 주입점이다(walk_files 와 같은 규약) — 순회와 대상 읽기를 같은 기준으로 한다.
    """
    base = root or ROOT
    by_base = defaultdict(list)
    for rel, _ in walk_files(root=base):
        by_base[Path(rel).name].append(rel)
    existing = {rel for rel, _ in walk_files(root=base)}
    tops = {e.split("/")[0] for e in existing if "/" in e}
    v, seen = [], 0
    for rel, p in walk_files(".md", ".js", root=base):
        if rel == "CHANGELOG.md":
            continue
        for i, line in enumerate(read(p).split("\n"), 1):
            cites, live = [], not CITE_HISTORY.search(rel)
            named = [m.span() for m in CITE.finditer(line)]   # 파일 이름과 함께 잡힌 자리 — 두 번 세지 않는다
            note = JS_COMMENT.search(line)
            for m in CITE_LINE[p.suffix].finditer(line) if live else ():
                # `:N` 은 같은 줄 앞에 이 트리의 파일 경로가 있어야 줄 번호다(포트는 뺀다) · `LN` 은 주석 글이어야 한다(코드면 변수 이름이다)
                before = line[:m.start()]
                if m.group(0).startswith("`"):   # 주인은 바로 앞에 든 경로다
                    own = ([x.group(0) for x in CITE_PATH.finditer(before)] or [None])[-1]
                    ok = own and own not in ANY_REPO and any(e == own or e.endswith("/" + own) for e in existing) and not PORT.search(before) and not PORT_AFTER.match(line[m.end():])
                else:
                    ok = note and note.start() < m.start()
                if ok and not any(a <= m.start() < b for a, b in named):
                    seen += 1
                    v.append(f"{rel}:{i}: 줄 번호 인용 `{m.group(0).lstrip('`')}` — § 제목이나 찾을 문구로 적는다")
            for m in CITE.finditer(line):
                raw, num = m.group(1).lstrip("./"), int(m.group(2))
                if live and raw in ANY_REPO:
                    continue
                if live:
                    # 폴더를 틀리게 적어도 이 트리의 폴더이고 이름이 하나뿐인 파일이면 이 트리를 가리킨다(`guides/gates.md:9`)
                    if raw in existing or any(e.endswith("/" + raw) for e in existing) or (raw.split("/")[0] in tops and len(by_base.get(Path(raw).name, [])) == 1):
                        seen += 1
                        v.append(f"{rel}:{i}: 줄 번호 인용 `{m.group(0)}` — § 제목이나 찾을 문구로 적는다")
                    continue
                target = raw if raw in existing else (by_base[Path(raw).name][0]
                                                     if len(by_base.get(Path(raw).name, [])) == 1 else None)
                cites.append((target, num))
            for m in CITE_BARE.finditer(line):
                target = next((t for t in (f.format(m.group(1)) for f in CITE_BARE_TARGETS) if t in existing), None)
                if live and target:
                    seen += 1
                    v.append(f"{rel}:{i}: 줄 번호 인용 `{m.group(0)}` — § 제목이나 찾을 문구로 적는다")
                    continue
                cites.append((target, int(m.group(2))))
            for target, num in cites:
                if target is None:
                    continue
                seen += 1
                tl = read(base / target).split("\n")
                if num > len(tl):
                    v.append(f"{rel}:{i}: → {target}:{num} 범위 초과 (파일 {len(tl)}줄)")
                elif not tl[num - 1].strip():
                    # ⛔ 빈 줄 인용 (2026-08-20 신설): 인용 *내용*의 정합은 여전히 사람 몫이나,
                    #    **빈 줄을 가리키는 인용**은 내용을 읽지 않고도 오류다 — 대상 문서가
                    #    편집되며 앵커가 공백으로 흘러간 상태다. 이것이 이 검사에서 내용 판단
                    #    없이 닫히는 유일한 결정론 조각이라 여기까지만 자동화한다.
                    v.append(f"{rel}:{i}: → {target}:{num} 은 **빈 줄** — 앵커가 밀렸다")
    for rel, p in walk_files(".py", ".sh", root=base):
        txt = read(p)
        if CITE_HISTORY.search(rel) or not SCRIPT_CITE.search(txt):
            continue
        for i, note in script_comments(txt, p.suffix):
            for m in SCRIPT_CITE.finditer(note):
                if m.group(1).lstrip("./") in existing:
                    seen += 1
                    v.append(f"{rel}:{i}: 줄 번호 인용 `{m.group(0)}` — § 제목이나 찾을 문구로 적는다")
    return v, seen


# ⛔ #N8 신설 근거 (2026-08-09 외부 감사 ISSUE-014 + **본 세션의 자기 오류**):
#    ① 24개 모듈에 추가한 목차의 앵커 8개가 실제 heading과 불일치 ② 그걸 고치려고 쓴 첫 스크립트가
#    `\s+ → -` 로 **공백 연속을 합쳐** 14곳을 새로 깨뜨렸다. GitHub slugger는 구두점 제거 후
#    **공백 하나당 하이픈 하나**다 (`A + B` → `a--b`). 사람이 slug를 손으로 맞추면 또 틀린다.
GH_STRIP = re.compile(r"[^\w \-]", re.UNICODE)
# GFM fence 여닫이 — ⛔ ``` 만 보면 부족하다 (외부 감사 ISSUE-PLAN-008):
#   `~~~` · 4-backtick 이상 · 최대 3칸 인덴트 · **닫는 fence는 여는 것과 같은 문자이고 길이가 ≥** 여야 한다.
FENCE_OPEN = re.compile(r"^( {0,3})(`{3,}|~{3,})")
# 닫는 fence — 뒤에 fence 문자 외 내용이 있으면 닫지 못한다 (```python 은 여는 것)
FENCE_CLOSE = re.compile(r"^( {0,3})(`{3,}|~{3,})\s*$")
# 단락 줄 — setext 밑줄이 붙을 수 있는 유일한 선행 문맥.
#   ⛔ 리스트(`- ` `* ` `+ ` `1. `)·인용(`>`)·heading(`#`)·표(`|`)·들여쓴 코드(4칸)·빈 줄은 제외.
# ⛔ 4라운드 ISSUE-008 정정: 마커는 **뒤에 공백이 있을 때만** 리스트/heading 이다.
#    `-foo`·`*emphasis*`·`#hashtag` 는 **단락**이므로 setext 밑줄을 받을 수 있다.
PARAGRAPH_LINE = re.compile(r"^ {0,3}(?!([-*+]|>|#{1,6}|\d+[.)])(\s|$))\S")


def gh_slug(heading: str) -> str:
    """GitHub slugger: 소문자화 → 영숫자/공백/하이픈/`_` 외 제거 → 공백 각각을 하이픈으로."""
    return GH_STRIP.sub("", heading.strip().lower()).replace(" ", "-")


def iter_headings(txt: str, h1: bool = False):
    """fenced 코드 블록 **밖**의 heading 텍스트만 순서대로 낸다.

    ⛔ 신설 근거: 1차 구현은 fence 안의 `## …` 도 heading으로 셌다 — 목차가 실재하지 않는
       앵커를 가리켜도 '해소됨'으로 보일 수 있었다 (외부 감사 ISSUE-007).
    `h1` — ATX `# …` 도 낸다(#N15: 링크는 문서 제목도 가리킨다). 기본값(#N8 목차)은 `##` 이상만 본다.
    """
    fence: str | None = None
    prev: str | None = None
    for line in txt.split("\n"):
        if fence is None:
            m = FENCE_OPEN.match(line)
            if m:
                fence = m.group(2)
                prev = None
                continue
        else:
            m = FENCE_CLOSE.match(line)
            # ⛔ 닫는 fence 는 **같은 문자 + 길이 ≥ + 뒤에 fence 문자 외 내용 없음**.
            #    3라운드 감사 ISSUE-004: 접두만 보면 ```python 이 기존 ``` 를 닫아버렸다.
            if m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence):
                fence = None
            continue
        h = re.match(r"^ {0,3}(#{1,6})\s+(.*?)\s*$", line)
        if h and (h1 or len(h.group(1)) > 1):
            # ⛔ ATX 닫는 해시 제거 — `## Foo ##` 의 GitHub slug 는 `foo` 다 (ISSUE-004)
            yield re.sub(r"\s+#+\s*$", "", h.group(2))
            prev = None
            continue
        # setext heading — 직전 줄이 **단락**이고 이 줄이 `===`/`---` 이면 heading 이다 (ISSUE-004)
        # ⛔ GFM 은 setext 밑줄이 **단락**만 뒤따르게 허용한다. 리스트 항목·인용·표·heading 뒤의
        #    `---` 는 thematic break 다 — 이를 setext 로 읽으면 **유령 heading**이 생기고,
        #    존재하지 않는 절을 가리키는 목차 앵커가 "해소됨"으로 통과한다 (Lead 자체 발견, 2026-08-10).
        if prev and re.match(r"^ {0,3}(=+|-+)\s*$", line):
            yield prev.strip()
            prev = None
            continue
        prev = line if PARAGRAPH_LINE.match(line) else None


def gh_anchors(txt: str, h1: bool = False) -> dict:
    """slug → heading. 중복은 **github-slugger의 occupied-slug 루프**를 따른다. `h1` 은 iter_headings 로 넘긴다.

    ⛔ 1차 구현은 `slug-N` 을 만들고 그것이 이미 점유됐는지 확인하지 않아 덮어썼다:
       `Foo`/`Foo`/`Foo-1` → foo, foo-1 (2개) — GitHub는 foo, foo-1, **foo-1-1** (3개).
       [외부: GPT — github-slugger 2.0.0 occupied-slug 루프 검증 통과]
    """
    out: dict[str, str] = {}
    counts: dict[str, int] = {}
    for heading in iter_headings(txt, h1):
        base = gh_slug(heading)
        slug = base
        if slug in out:
            n = counts.get(base, 0)
            while True:
                n += 1
                slug = f"{base}-{n}"
                if slug not in out:                # ⛔ 점유됐으면 계속 증가시킨다
                    break
            counts[base] = n
        out[slug] = heading
    return out


TOC_LINK = re.compile(r"\]\(#([^)]+)\)")


def chk_N8(root: Path | None = None):
    v, seen = [], 0
    for rel, p in walk_files(".md", root=root):
        txt = read(p)
        if "## 목차" not in txt:
            continue
        valid = gh_anchors(txt)
        rest = txt.split("## 목차", 1)[1]
        block = rest.split("\n##", 1)[0] if "\n##" in rest else rest
        for line in block.split("\n"):
            m = TOC_LINK.search(line)
            if not m:
                continue
            seen += 1
            if m.group(1) not in valid:
                v.append(f"{rel}: 목차 앵커 `#{m.group(1)}` 가 어떤 heading으로도 해소되지 않는다")
    return v, seen


# ─────────────────────────────────────────────────────────────────────────────
# #N15 상대 Markdown 링크 · 앵커 해소
#
# ⛔ 신설 근거: #6 은 경로 표기(백틱 · 비백틱)만, #N8 은 '## 목차' 블록의 `](#…)` 만 본다. 일반 링크 `](경로#조각)` 와
#    목차 밖 본문 앵커 · 다른 파일의 조각은 어떤 검사도 해소를 확인하지 않았다(도입 시 실측: 파일 링크 18 · 앵커 287 · 깨진 것 0).
# 규칙: 경로는 **그 문서가 있는 폴더 기준**으로 풀고(GitHub 와 같다 — 루트로 다시 풀지 않는다) 실재는 파일시스템으로 본다
#    (walk_files 는 docs/releases/ 를 건너뛰어 폴더 링크가 오탐이 된다). `#조각` 은 대상 문서(조각만 있으면 그 문서)의
#    heading slug(gh_anchors · H1 포함)에서 찾는다. 대상이 .md 가 아니면 조각은 보지 않는다(`x.py#L3` 은 heading 이 아니다).
# ⛔ 소관 — 같은 위반을 두 번 보고하지 않는다:
#    · 링크 목적지(펜스 · 코드 스팬 밖)의 실재는 이 검사 하나가 본다. #6 은 그 목적지 열에 든 경로 적중을 건너뛴다(chk_6).
#    · 목차 블록의 같은 파일 앵커는 #N8 이 본다 — #N8 이 무는 바로 그 자리(_n8_owned)만 여기서 뺀다.
# 꺾쇠 목적지(`](<경로>)` — 안에 공백 · 괄호가 들어도 된다)는 꺾쇠를 벗겨 다른 목적지와 같은 규칙으로 판정한다.
# 목적지 뒤에는 따옴표 · 괄호로 싼 제목만 받는다 — `[x](a b.md)` 는 CommonMark 에서 링크가 아니라 판정하지 않는다.
# ⛔ 범위 외: 참조형 링크(`[x][id]` · `[id]: 경로`) · HTML 앵커(`<a id>`) · 꺾쇠 밖 목적지의 괄호 · 공백 · 여러 줄 코드 스팬 ·
#    퍼센트 인코딩 · 스킴 없는 절대 경로(`/x` 는 저장소가 아니라 파일시스템 루트로 풀린다 · `//호스트` 는 URL 이다).
#    `%` 가 든 목적지와 `/` 로 시작하는 목적지는 판정하지 않고 건너뛴다(위반 아님 · 세지 않는다).
# ─────────────────────────────────────────────────────────────────────────────
MD_LINK = re.compile(r"\]\((<[^<>\n]*>|[^()\s]+)(?:\s+(?:\"[^\"]*\"|'[^']*'|\([^()]*\)))?\s*\)")
CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
URL_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")


def md_links(txt: str):
    """(줄 번호, `]` 열, 목적지 시작 열, 목적지 끝 열, 목적지) — 펜스 · 인라인 코드 스팬 밖의 인라인 링크 · 이미지만, URL 은 뺀다.

    펜스 여닫이는 iter_headings 와 같은 규칙이다. 코드 스팬은 같은 길이의 공백으로 지워 열을 보존한다 —
    chk_6 이 목적지 열로 소관을 가르고, chk_N15 가 `]` 열로 #N8 의 목차 자리를 가린다.
    꺾쇠 목적지 `<…>` 는 꺾쇠를 벗긴 목적지와 그 열을 낸다.
    """
    fence: str | None = None
    for i, line in enumerate(txt.split("\n"), 1):
        if fence is None:
            m = FENCE_OPEN.match(line)
            if m:
                fence = m.group(2)
                continue
        else:
            m = FENCE_CLOSE.match(line)
            if m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence):
                fence = None
            continue
        for m in MD_LINK.finditer(CODE_SPAN.sub(lambda c: " " * len(c.group(0)), line)):
            s, e, dest = m.start(1), m.end(1), m.group(1)
            if dest.startswith("<") and dest.endswith(">"):
                s, e, dest = s + 1, e - 1, dest[1:-1]
            if not URL_SCHEME.match(dest):
                yield i, m.start(), s, e, dest


def _n8_owned(txt: str) -> set[int]:
    """#N8 이 판정하는 목차 링크의 `]` 오프셋(문서 전체 기준) — chk_N8 과 같은 블록 · 같은 정규식 · 줄마다 첫 적중."""
    k = txt.find("## 목차")
    if k < 0:
        return set()
    off = k + len("## 목차")
    out: set[int] = set()
    for line in txt[off:].split("\n##", 1)[0].split("\n"):
        m = TOC_LINK.search(line)
        if m:
            out.add(off + m.start())
        off += len(line) + 1
    return out


def chk_N15(root: Path | None = None):
    base = root or ROOT
    anchors: dict[str, dict] = {}
    v, seen = [], 0
    for rel, p in walk_files(".md", root=root):
        if rel == "CHANGELOG.md":
            continue
        txt = read(p)
        starts = [0]
        for line in txt.split("\n"):
            starts.append(starts[-1] + len(line) + 1)
        toc = _n8_owned(txt)
        for i, col, _, _, dest in md_links(txt):
            if starts[i - 1] + col in toc:
                continue                                  # 목차 블록의 같은 파일 앵커 — #N8 소관
            if "%" in dest or dest.startswith("/"):
                continue                                  # 퍼센트 인코딩 · 스킴 없는 절대 경로 — 범위 외(머리 주석)
            seen += 1
            path, _, frag = dest.partition("#")
            t = os.path.normpath(os.path.join(os.path.dirname(rel), path)) if path else rel
            if path and not (base / t).exists():
                v.append(f"{rel}:{i}: 링크 대상 없음 `{dest}` — 문서 폴더 기준 `{t}`")
                continue
            if not frag or not t.endswith(".md"):
                continue
            if t not in anchors:
                anchors[t] = gh_anchors(read(base / t), h1=True)
            if frag not in anchors[t]:
                v.append(f"{rel}:{i}: 앵커 `{dest}` 가 `{t}` 의 heading 으로 해소되지 않는다")
    return v, seen


# ⛔ #N7 신설 근거 (2026-08-09 외부 감사 ISSUE-008): `get_codex_skill()` → `get_gpt_skill_path()`
#    전환에서 **할당은 `_SKILL_PATH`로 바뀌고 조건문은 옛 `_SKILL`을 검사**하는 스니펫이 3곳 남았다
#    (`SEARCHER_SKILL`·`FIXER_SKILL`·`CHALLENGER_SKILL`). `[ -n "$미정의" ]`는 false라 searcher 보조·
#    fixer 보조·final DA가 **조용히 실행되지 않았다.** 사람 눈으로 한 번 잡고도 3곳을 놓쳤으므로 기계화한다.
# ⛔ `local`/`export`/`declare`/`readonly` 접두를 포함한다 — 누락 시 `local SKILL=`가 미할당으로 오판된다
#    (첫 실행에서 cross-validation.md:317·325 오탐 2건. 대상이 아니라 도구가 틀렸다)
# 할당 인정 형태 — ⛔ 2026-08-09 S3 확장 (외부 감사 ISSUE-006):
#   `local`/`export`/`declare`/`readonly` 접두(1차) + `read`·`printf -v`·`for X in`(2차).
#   누락하면 정당한 할당을 미할당으로 오판한다(1차에서 `local SKILL=` 오탐 2건 실측).
ASSIGN = re.compile(
    r"^\s*(?:local|export|declare|readonly)?\s*([A-Z][A-Z0-9_]*)="      # X= / local X=
    r"|^\s*read\s+(?:-\w+\s+)*([A-Z][A-Z0-9_]*)"                        # read X
    r"|^\s*printf\s+-v\s+([A-Z][A-Z0-9_]*)"                            # printf -v X
    r"|^\s*for\s+([A-Z][A-Z0-9_]*)\s+in\b"                             # for X in …
)
# 검사 형태 — `[ ]`/`[[ ]]` × 인용/비인용 × `-n`/`-z`.
# ⛔ `${VAR:-default}`는 **의도적으로 제외**한다 — 기본값을 공급하므로 미정의가 결함이 아니다.
#    (`\}` 를 이름 직후에 요구하여 `:-`/`:=`/`:?` 형태를 배제)
TESTED = re.compile(
    r'\[\[?\s*-[nz]\s+"?(?:\$([A-Z][A-Z0-9_]*)\b|\$\{([A-Z][A-Z0-9_]*)\})'
)
# 환경/외부 주입 변수 — 스니펫 안에 할당이 없어도 정당하다.
# ⛔ 알려진 한계 (외부 감사 ISSUE-006): 전역 허용목록이라 **여기 등재된 이름은
#    로컬 할당이 삭제·개명돼도 통과한다**(예: `SKIP_FLAG`). 제거하면 오탐이 폭증하므로
#    유지하되, 이 목록에 이름을 추가하는 것은 그 변수의 회귀 탐지를 포기하는 것이다.
EXTERNAL_OK = {
    "FZ_PLUGIN_ROOT", "GIT_ROOT", "PROJECT_ROOT", "HOME", "CODEX_HOME", "SHARED_MODULES",
    "BASE_BRANCH", "PLAN_CONTENT", "AFFECTED_SYMBOLS", "HAS_FIXABLE_ISSUES",
    "MAJOR_ISSUES_COUNT", "REVIEW_FILE", "DA_REVIEW_FILE", "RESULT_FILE", "WORK_DIR",
    "EXPECTED_BRANCH", "SKIP_FLAG", "PLUGIN_AVAILABLE", "CLAUDE_PROJECT_DIR",
}


def chk_N7(root: Path | None = None):
    """마크다운 ```bash 블록 안에서 `[ -n "$VAR" ]`를 검사하는데 같은 블록에 `VAR=` 할당이 없는 경우."""
    v, seen = [], 0
    for rel, p in walk_files(".md", root=root):
        if rel == "CHANGELOG.md":
            continue
        lines = read(p).split("\n")
        in_block, start, assigned = False, 0, set()
        for i, line in enumerate(lines, 1):
            if re.match(r"\s*```(bash|sh|shell)\b", line):
                in_block, start, assigned = True, i, set()
                continue
            if in_block and re.match(r"\s*```\s*$", line):
                in_block = False
                continue
            if not in_block:
                continue
            m = ASSIGN.match(line)
            if m:
                assigned.add(next(g for g in m.groups() if g))
            for t2 in TESTED.finditer(line):
                name = t2.group(1) or t2.group(2)
                seen += 1
                if name in assigned or name in EXTERNAL_OK:
                    continue
                v.append(f"{rel}:{i}: `${name}`를 검사하는데 같은 bash 블록(:{start}~)에 "
                         f"`{name}=` 할당이 없다 — 오타/이름 변경 잔존 의심")
    return v, seen


ERE_BAD = re.compile(r"grep\s+(?:-\w+\s+)*-\w*E\w*\b")
# F-788 — `git grep -E` 안의 Perl 계열 이스케이프(`\b` · `\s` · `\w` · `\d` · 대문자) — git 의 기본 ERE 엔진은 처리하지 않아 에러 없이 0건이다.
#   함정을 설명하는 줄(`미지원` · `함정` · `처리하지 않는다`)은 명령이 아니다
GIT_GREP_E = re.compile(r"\bgit\b[^|;&\n]*?\bgrep\s+(?:-[\w-]+\s+)*-\w*E\w*\b")
PERL_ESC = re.compile(r"\\[sbwdSBWD]")
TRAP_NOTE = ("미지원", "함정", "처리하지 않는다")


def n4_perl_escape(line: str) -> bool:
    m = GIT_GREP_E.search(line)
    return bool(m) and bool(PERL_ESC.search(line[m.end():])) and not any(w in line for w in TRAP_NOTE)


def chk_N4(root: Path | None = None):
    """ERE에서 `\\|`는 alternation이 아니다 — 항상 매칭 실패한다.
    ⚠️ BRE(`grep` 무옵션)의 `\\|`는 정당하므로 `grep -E` **같은 줄**만 본다."""
    self_rel = Path(__file__).resolve().relative_to(ROOT).as_posix()
    v, seen = [], 0
    for rel, p in walk_files(".md", ".sh", ".py", root=root):
        if rel == "CHANGELOG.md":
            continue
        # ⛔ 자기 참조 제외 — 검사기의 *설명 문구*가 검사 대상 패턴을 포함한다 (첫 실행에서 3건 오탐)
        if rel == self_rel:
            continue
        for i, line in enumerate(read(p).split("\n"), 1):
            if not ERE_BAD.search(line):
                continue
            # ⛔ 마크다운 표 행 제외 — 표 셀 안의 `\|`는 **파이프 이스케이프**이지 ERE가 아니다
            #    (verify-evidence-matrix.md:11 `curl -s "$url" \| grep -iE` 가 실제 오탐이었다)
            if line.lstrip().startswith("|"):
                continue
            seen += 1
            if "\\|" in line:
                v.append(f"{rel}:{i}: `grep -E` 같은 줄의 `\\|` — ERE alternation 아님 (항상 0건)")
            if rel.startswith(("skills/", "modules/")) and rel.endswith(".md") and n4_perl_escape(line):
                v.append(f"{rel}:{i}: `git grep -E` 안의 Perl 계열 이스케이프(`\\b` · `\\s` · `\\w` · `\\d`) — git ERE 는 처리하지 않아 "
                         "에러 없이 0건 · POSIX 클래스(`[[:space:]]` · `[[:alnum:]_]`) 또는 `git grep -P`")
    return v, seen


SC_NS = re.compile(r"/sc:([a-z][a-z0-9-]*)")


def chk_N12(root: Path | None = None):
    """`/sc:` 네임스페이스는 `/sc:sc-*` 형태만 유효하다.

    ⛔ **왜 필요한가**: v4.35.0 이 86곳을 고쳤으나 그 형태를 **지키는 검사가 없었다**.
       B14 가 지적한 done 판정의 한계가 이것이다 — 오라클이 `mcp__serena__` 0건이었고
       그것은 `/sc:` 치환과 **다른 대상을 잰다**. 0건은 고쳐진 증거가 아니라 다른 것의 증거였다.
    """
    self_rel = Path(__file__).resolve().relative_to(ROOT).as_posix()
    v, seen = [], 0
    for rel, p in walk_files(".md", ".sh", ".py", ".js", root=root):
        if rel == "CHANGELOG.md" or rel.startswith("docs/releases/"):
            continue          # 사료 — 옛 형태가 남는 것이 정상이다
        if rel == self_rel:
            continue          # ⛔ 자기 참조 제외 — 이 설명 문구가 대상 패턴을 담는다
        for i, line in enumerate(read(p).split("\n"), 1):
            for m in SC_NS.finditer(line):
                seen += 1
                if not m.group(1).startswith("sc-"):
                    v.append(f"{rel}:{i}: `/sc:{m.group(1)}` — `/sc:sc-{m.group(1)}` 형태여야 한다")
    return v, seen


def chk_N5(root: Path | None = None):
    v, seen = [], 0
    scripts = (sorted(p for p in (root / "scripts").glob("*") if p.is_file())
               if root else SCRIPTS)
    for p in scripts:
        if p.name == Path(__file__).name:
            continue
        seen += 1
        txt = read(p)
        for i, line in enumerate(txt.split("\n"), 1):
            if ">/dev/null 2>&1" not in line and "> /dev/null 2>&1" not in line:
                continue
            # 같은 줄 또는 다음 2줄에서 exit code를 쓰는지
            ctx = "\n".join(txt.split("\n")[i - 1:i + 2])
            if not re.search(r"\$\?|returncode|check=|\|\||&&|if\s", ctx):
                v.append(f"scripts/{p.name}:{i}: 측정 신호 폐기 — exit code 미사용")
    return v, seen


# ─────────────────────────────────────────────────────────────────────────────
# #N6 루트 앵커 — **줄 단위 화이트리스트**(.py/.sh 공통). fail-closed.
#
# ⛔ 설계 전환 (2026-08-10, 4라운드 감사 ISSUE-005·006 + GPT C3):
#   3차 구현은 `.py` 를 `ast` 로 **일반 분석**했다. 그 방향은 실패했다 —
#     · `from evil import Path as P` → `P(__file__)` 통과 (ImportFrom.module 미검증)
#     · `X().resolve(__file__)` 통과 (임의 attr 이름이 화이트리스트와 충돌)
#     · 고치려면 import 해소·스코프·shadowing 분석이 따라온다 (반응적 확장)
#   그리고 `.sh` 의 heredoc 제거도 POSIX 규칙(정확 일치 / `<<-` 탭만 / `<<\EOF` / 다중)을
#   재구현하려다 3방향으로 틀렸다.
#   ⇒ **일반 분석을 포기한다.** 대상은 우리 스크립트 **10개**(.py 4 · .sh 6)뿐이므로
#      *실제로 쓰는 루트 해석 줄*을 정확히 열거하고, **미지 형태는 거부**한다.
#      새 형태가 필요하면 여기 추가한다 — 그게 명시 승인이다.
#
# ⛔ heredoc: 종료 규칙을 재구현하지 않는다. `<<` 가 보이면 **그 줄 이후 전체를 데이터로 취급**
#    (fail-closed). 앵커는 heredoc **앞**에 있어야 한다 — 과도하게 숨기는 방향은 안전하다.
# ─────────────────────────────────────────────────────────────────────────────

# 허용 형태 — 정확히 이 형태의 **한 줄**이 있어야 한다 (양끝 공백만 무시)
ANCHOR_LINES = [
    # .py — 자기 위치에서 루트 해석
    re.compile(r"^[A-Za-z_]\w* = Path\(__file__\)\.resolve\(\)(\.parent)*\s*(#.*)?$"),
    re.compile(r"^[A-Za-z_]\w* = Path\(__file__\)\.parent(\.parent)*\s*(#.*)?$"),
    re.compile(r"^[A-Za-z_]\w* = os\.path\.dirname\(os\.path\.abspath\(__file__\)\)\s*(#.*)?$"),
    re.compile(r"^[A-Za-z_]\w* = os\.path\.dirname\(__file__\)\s*(#.*)?$"),
    # .sh — 자기 위치 또는 git 루트
    re.compile(r'^[A-Z_]\w*="\$\(\s*cd\s+"\$\(\s*dirname\s+"\$\{?BASH_SOURCE\[0\]\}?"\s*\)"'
               r'\s*&&\s*pwd(\s+-P)?\s*\)"\s*$'),
    # ⛔ 2026-08-10 Lead 자체 발견: 이전 판은 `[A-Z_]*="$(cd "…" && pwd)"` 를 **경로 무관**하게 허용해
    #    `X="$(cd "/tmp" && pwd)"` 나 `$HOME` 도 루트 앵커로 인정했다 — fail-closed 화이트리스트에
    #    내가 직접 구멍을 냈다. **자기 위치에서 유도한 경로만** 허용한다.
    re.compile(r'^[A-Z_]\w*="\$\(\s*cd\s+"\$(\{?BASH_SOURCE\[0\]\}?|0|\{?\w*(?:DIR|ROOT|dir|root)\w*\}?)'
               r'[^"]*"\s*&&\s*pwd(\s+-P)?\s*\)"\s*$'),
    re.compile(r'^[A-Z_]\w*="\$\(\s*dirname\s+"\$0"\s*\)"\s*$'),
    re.compile(r'^[A-Z_]\w*="\$\(\s*cd\s+"\$\(\s*dirname\s+"\$0"\s*\)"\s*&&\s*pwd(\s+-P)?\s*\)"\s*$'),
    re.compile(r'^(cd\s+|[A-Z_]\w*=)"\$\(\s*git rev-parse --show-toplevel\s*\)"\s*$'),
]
# CWD·인수 루트를 쓰되 **마커로 fail-closed 검증**하는 형태 (형태 b)
ROOT_MARKER = re.compile(r'["\']?(guides|skills|gpt-skills)["\']?\s*\)?\s*(?:/|\)\s*)?'
                         r'\.?(?:is_dir|exists)\(\)'
                         r'|-d\s+"?\$?\{?\w*(?:ROOT|root)\w*\}?/(guides|skills|gpt-skills)')
NONZERO_EXIT = re.compile(r"return\s+[1-9]|exit\s+[1-9]|sys\.exit\(\s*[1-9]")
# 명시 면제 — 루트를 아예 참조하지 않는 스크립트. 상단 20줄 + 사유 10자+
WAIVER = re.compile(r"lint:no-root-anchor\s*[—:-]\s*(\S.{9,})")


def code_lines(txt: str, suffix: str) -> list[str]:
    """검사 대상 '코드 줄'. 주석 제거 + `.sh` 는 **첫 `<<` 이후 전체를 데이터로 취급**(fail-closed)."""
    out: list[str] = []
    for line in txt.split("\n"):
        if suffix == ".sh" and "<<" in line:
            out.append(re.sub(r"(^|\s)#.*$", r"\1", line))
            break                                   # ⛔ 이후는 heredoc 가능성 → 전부 버린다
        out.append(re.sub(r"(^|\s)#.*$", r"\1", line))
    return out


def anchored_line(txt: str, suffix: str) -> bool:
    """허용 형태에 **정확히** 매칭되는 줄이 있는가 (fail-closed)."""
    return any(any(p.match(l.strip()) for p in ANCHOR_LINES)
               for l in code_lines(txt, suffix))


def n6_ok(txt: str, suffix: str) -> bool:
    """루트 해석이 안전한가. ⛔ chk_N6 와 self-test 가 **같은 함수**를 쓴다.

    허용 3형태:
      (a) `ANCHOR_LINES` 중 하나와 **정확히 일치하는 줄** (주석·문자열·heredoc 은 제외됨)
      (b) 마커(`guides`/`skills`/`gpt-skills`) 검사 + 3줄 내 비0 종료
      (c) 상단 20줄 내 `# lint:no-root-anchor — 사유(10자+)`
    """
    if anchored_line(txt, suffix):
        return True
    lines = code_lines(txt, suffix)
    for i, line in enumerate(lines):
        if ROOT_MARKER.search(line) and NONZERO_EXIT.search("\n".join(lines[i:i + 3])):
            return True
    return bool(WAIVER.search("\n".join(txt.split("\n")[:20])))


def chk_N6(root: Path | None = None):
    v, seen = [], 0
    scripts = sorted(p for p in ((root / "scripts") if root else (ROOT / "scripts")).glob("*")
                     if p.is_file()) if root else SCRIPTS
    for p in scripts:
        if p.suffix not in (".py", ".sh"):
            continue
        seen += 1
        if not n6_ok(read(p), p.suffix):
            v.append(f"scripts/{p.name}: 루트 해석 불안전 — (a) 허용 형태 줄과 정확히 일치 · (b) 마커 검사 + 3줄 내 비0 종료 · (c) 상단 20줄 내 `# lint:no-root-anchor — 사유(10자+)` 중 하나도 없다 (허용 형태는 ANCHOR_LINES 에 명시 추가한다)")
    return v, seen


class ParseError(Exception):
    pass


# ─────────────────────────────────────────────────────────────────────────────
# 양성 대조 (self-test) — ⛔ 패턴이 곧 검사인 항목에 한정
#
# 왜 필요한가: `hits`(검사 대상 수)는 *본 후보 수*이지 *탐지 능력*이 아니다. 패턴이 고장나도
#   후보는 세어지므로 `OK [검사 대상 N]`이 찍힌다. 실제로 #15는 `head -n 5`를 못 잡는 채
#   13개 후보를 세며 통과했고(ISSUE-003), #N6는 주석 속 토큰으로 통과했다(ISSUE-005).
# 왜 4개만인가: `guides/harness-engineering.md` §6 AP1(과도한 구조화) — 정규식이 판정의 전부인
#   항목만 fixture가 이득이다. 구조 순회형(#N1·N2·N16)은 파싱 실패가 곧 ParseError로 드러난다.
# ─────────────────────────────────────────────────────────────────────────────
SELF_TESTS: list[tuple[str, str, bool, str]] = [
    # (항목, 입력, 매칭 기대, 설명)
    ("3",   "provides: [planning]\nneeds: [none]",           False, "token-in-registry — 표에 있는 토큰과, 표에만 있고 쓰는 스킬이 없는 토큰은 통과"),
    ("3",   "provides: [planning, zz-token]\nneeds: [none]", True,  "token-not-in-registry — 스킬이 내는 토큰이 등록표에 없으면 위반"),
    ("3",   "provides: [planning]\nneeds: [zz-token]",       True,  "token-not-in-registry-needs — 스킬이 받는 토큰도 같다"),
    ("3",   "provides: [none]\nneeds: [none]",               False, "token-none — `none` 은 토큰이 아니라 없음이라는 말이다"),
    ("3",   "표 파일 없음",                 True,  "token-registry-missing-file — 틀 파일이 없으면 판정 불가"),
    ("3",   "표 절 없음",                   True,  "token-registry-missing-section — 표의 절이 없으면 판정 불가"),
    # #4 — 첫 줄 = 스킬 이름 · user-invocable 값, 뒤 = intent-triggers 목록 줄. registry 의 fz-fix 행은 YAML_GAP_REGISTRY 다
    ("4",   'fz-none true\n- "고쳐"',          True,  "yaml-gap-missing-row — registry 에 행이 없는 스킬은 위반"),
    ("4",   'fz-none false\n- "고쳐"',         False, "yaml-gap-not-invocable — 부를 수 없는 스킬은 행이 없어도 통과"),
    ("4",   'fz-fix true\n- "고쳐|없는말"',      True,  "yaml-gap-yaml-only — YAML 에만 있는 갈래는 스킬 이름과 갈래를 대며 위반"),
    ("4",   'fz-fix true\n- "고쳐"',           False, "yaml-gap-registry-only — registry 에만 있는 갈래는 통과"),
    ("4",   'fz-fix true\n- "FIX|v5\\\\.\\\\d|[(|]x|(a|b)c"  # 영문\n- \'안 돼\'', False,
                                              "yaml-gap-forms — 대소문자 · 큰따옴표의 역슬래시 둘 · 묶음 안의 `|` · 줄 끝 주석 · 작은따옴표 · 구어체 표"),
    ("4",   'fz-fix true\n- "(a|d)c"',         True,  "yaml-gap-group-mix — registry 의 다른 두 묶음에서 조각을 이어 붙인 갈래는 통과하지 않는다"),
    ("4",   "fz-fix true\n- 고쳐",             True,  "yaml-gap-unread-form — 따옴표 없는 목록 줄은 조용히 통과하지 않는다"),
    ("4",   'fz-none true unclosed\n- "고쳐"', True,  "yaml-gap-broken-head — 머리가 닫히지 않은 스킬은 판정 불가"),
    ("4",   'fz-none false alone\n- "고쳐"',   True,  "yaml-gap-no-skill — 부를 수 있는 스킬을 하나도 못 읽으면 판정 불가"),
    ("7",   "TOOLS_ONE_LINE",                 True,  "tools-key-line — 에이전트 tools 를 키 줄 아래로 이어 쓰면 위반 · 키 줄에 쉼표로 적으면 통과 · 뒤 주석 줄은 값이 아니다"),
    ("N13", "memory: project",                True,  "frontmatter 의 memory 필드"),
    ("N13", '"memory": project',              True,  "따옴표 키도 같은 필드"),
    ("N13", "# memory: 필드를 넣지 않는다",       False, "주석은 필드가 아니다(템플릿의 금지 안내)"),
    ("N13", "TEMPLATE_FENCE",                 True,  "템플릿 ```yaml 펜스 안 frontmatter 의 memory 필드도 잡는다"),
    ("N13", "SHARED_FM",                      True,  "fm-shared-boundary-value — 머리 경계 · 같은 줄 값은 공용 판독기 규칙(들여 쓴 --- 는 닫는 줄이 아니다 · # 주석 · 따옴표)"),
    ("N13", "TEMPLATE_NO_FM",                 False, "frontmatter 없는 파일은 검사 구간이 0줄 — 분모에 넣지 않는다"),
    ("N4", 'grep -E "^(a\\|b)" f',           True,  "ERE에서 `\\|`는 alternation 아님"),
    ("N4", 'grep -E "^(a|b)" f',             False, "정상 ERE"),
    ("N4", 'grep "a\\|b" f',                 False, "BRE의 `\\|`는 정당"),
    ("N5", "cmd >/dev/null 2>&1",            True,  "신호 폐기 후보"),
    ("N5", "cmd > /dev/null 2>&1",           True,  "공백 변형"),
    ("N5", "cmd 2>/dev/null",                False, "stderr만 → 후보 아님"),
    ("N6", "root = Path(__file__).resolve().parent", True,  "(a) .py 허용 형태"),
    ("N6", "d = os.path.dirname(__file__)",   True,  "(a) .py os.path 형태"),
    ("N6", '__file__ = "fake"',              False, "⛔ 재바인딩 — 허용 형태 아님"),
    ("N6", 'x = f"{__file__}"',              False, "⛔ f-string 내부"),
    ("N6", 'marker = "BASH_SOURCE"',         False, "⛔ 문자열 리터럴"),
    ("N6", "log.debug(__file__)",            False, "⛔ 무관한 읽기"),
    ("N6", "from evil import Path as P\nr = P(__file__)", False,
                                                    "⛔ 악성 출처 alias (4R ISSUE-005)"),
    ("N6", 'D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"', True, "(a) .sh 허용 형태"),
    ("N6", 'DIR="$(dirname "$0")"',          True,  "(a) .sh dirname"),
    ("N6", 'echo "BASH_SOURCE[0]"',          False, "⛔ .sh 언급만"),
    ("N6", 'cat <<EOF\nDIR="$(dirname "$0")"\nEOF', False,
                                                    "⛔ heredoc 본문 (4R ISSUE-006)"),
    ("N6", "if err:\n    return 2",          False, "⛔ 무관한 비0 종료"),
    ("N6", 'if not (root / "guides").is_dir():\n    return 2', True,
                                                    "(b) 마커 + 비0 종료"),
    ("N6", 'if not (root / "guides").is_dir():\n    warn()', False,
                                                    "⛔ 마커만 — fail-closed 아님"),
    ("N6", "# lint:no-root-anchor — 경로를 인수로 받는다", True, "(c) 사유 있는 면제"),
    ("N6", "# lint:no-root-anchor",          False, "⛔ 사유 없는 면제"),
    ("N1", "REF_OK",                         True,  "정상 `$ref` → base enum resolve"),
    ("N1", "REF_WRONG_PATH",                 True,  "⛔ 오참조 경로 → 위반 메시지"),
    ("N1", "REF_WRONG_FILE",                 True,  "⛔ 알 수 없는 대상 파일 → 위반 메시지"),
    ("N4", "git grep -nE '^\\s*weak let ' -- '*.swift'", True, "F-788 — git grep -E 안의 \\s"),
    ("N4", 'git -C "$R" grep -E \'\\bSym\\b\'',       True,  "F-788 — -C 인자 뒤 grep -E 안의 \\b"),
    ("N4", "git grep -nE '^[[:space:]]*weak let '",   False, "F-788 — POSIX 클래스는 정상"),
    ("N4", "git grep -nP '^\\s*weak let '",          False, "F-788 — -P(Perl 엔진)는 정상"),
    ("N4", "`git grep -nE '\\bSym\\b'` 가 ERE `\\b` 미지원으로 0건", False, "F-788 — 함정을 설명하는 줄은 명령이 아니다"),
    ("N7", 'if [ -n "$VAR" ]; then',         True,  "인용 단일 대괄호"),
    ("N7", 'if [ -z "$VAR" ]; then',         True,  "-z"),
    ("N7", 'if [[ -n $VAR ]]; then',         True,  "⛔ 이중 대괄호 + 비인용 — 1차에서 미탐"),
    ("N7", 'if [ -n $VAR ]; then',           True,  "⛔ 단일 대괄호 비인용 — 1차에서 미탐"),
    ("N7", 'if [ -n "${VAR}" ]; then',       True,  "중괄호"),
    ("N7", 'if [ -n "${VAR:-x}" ]; then',    False, "⛔ 기본값 공급 — 의도적 제외"),
    ("N7", 'read VAR',                       True,  "read 할당 인정"),
    ("N7", 'printf -v VAR "%s" x',           True,  "printf -v 할당 인정"),
    ("N7", 'for VAR in a b; do',             True,  "for 할당 인정"),
    ("N8", "## A + B",                       True,  "⛔ 구두점 제거로 생긴 공백 2개 → 하이픈 2개"),
    ("N8", "## Plain Head",                  True,  "단일 공백 → 하이픈 1개"),
    ("N8", "COLLISION",                      True,  "⛔ Foo/Foo/Foo-1 → foo, foo-1, foo-1-1 (occupied 루프)"),
    ("N8", "FENCE_BACKTICK",                 True,  "⛔ ``` 안 heading 제외"),
    ("N8", "FENCE_TILDE",                    True,  "⛔ ~~~ 안 heading 제외"),
    ("N8", "FENCE_LONG",                     True,  "⛔ 4-backtick 안의 ``` 는 닫지 못한다"),
    ("N8", "FENCE_INDENT",                   True,  "⛔ 인덴트된 fence도 fence다"),
    ("N8", "SETEXT_PARA",                    True,  "단락 + --- → setext heading"),
    ("N8", "SETEXT_LIST",                    True,  "⛔ 리스트 + --- → thematic break (유령 heading 금지)"),
    ("N8", "SETEXT_QUOTE",                   True,  "⛔ 인용 + --- → 유령 금지"),
    ("N8", "ATX_TRAILING_HASH",              True,  "`## Foo ##` → foo"),
    ("N8", "FENCE_UNCLOSED",                 True,  "미종료 fence 내부 heading 제외"),
    # #N14 — 접두 `py:`·`js:`·`md:` 는 확장자(없으면 .sh). 양성 = 위반 줄이 있다
    ("N14", 'ISO="$(cd "$(mktemp -d "${TMPDIR:-/tmp}/fz-gpt-iso.XXXXXX")" && pwd -P)" || die 11 "격리 폴더 생성 실패"',
                                              True,  "v4.42.0 이전 런처 원형(db7c411^ gpt_independent.sh)"),
    ("N14", 'T="$(cd "$(mktemp -d)" && pwd -P)"; trap \'rm -rf "$T"\' EXIT', True, "러너 원형 — trap 이 현재 폴더를 지운다"),
    ("N14", 'cd "$(mktemp -d)" || exit 2   # 재현 줄',  True,  "뒤 주석은 앞 코드를 가리지 않는다(E1-0 재현 줄)"),
    ("N14", 'pushd "$(mktemp -d)" >/dev/null', True,  "pushd 변형"),
    ("N14", 'cd "$(mktemp -d -t fz-x)"',        True,  "mktemp -d -t 변형"),
    ("N14", 'cd $(mktemp -d)',                  True,  "따옴표 없음 — 빈 치환이면 인자 없는 cd 가 HOME 으로 간다"),
    ("N14", 'cd "`mktemp -d`"',                 True,  "백틱 치환"),
    ("N14", 'cd -P -- "$(mktemp -d)"',          True,  "옵션 · `--` 뒤"),
    ("N14", 'cd "$(TMPDIR=/x mktemp -d)"',      True,  "치환 안 환경 접두"),
    ("N14", 'py:subprocess.run("cd \\"$(mktemp -d)\\" && make", shell=True)', True, ".py 의 셸 문자열"),
    ("N14", "js:execSync('cd \"$(mktemp -d)\" && make')", True, ".js 의 셸 문자열"),
    ("N14", "cat <<'EOF' > ok.txt\nx\nEOF\ncd \"$(mktemp -d)\"", True, "닫힌 heredoc 뒤의 코드는 본다"),
    ("N14", "cat <<EOF\nx\ncd \"$(mktemp -d)\"", True, "⛔ 종결자 없는 `<<` 는 heredoc 으로 접지 않는다(미탐 방향)"),
    ("N14", 'while read -r l; do :; done <<< EOF\ncd "$(mktemp -d)"\nEOF', True,
                                              "`<<<` here-string 은 heredoc 이 아니다 — 뒤 줄이 낱말과 같아도 접지 않는다"),
    ("N14", '# ⛔ mktemp 결과를 따로 받는다 — `cd "$(mktemp -d)"` 는 mktemp 가 실패해도 `cd ""` 가 성공해',
                                              False, "주석 — 고친 자리의 설명문(현 트리 4곳)"),
    ("N14", "cat > bad.sh <<'EOF'\ncd \"$(mktemp -d)\"\nEOF", False, "heredoc 본문 BAD 예시는 데이터"),
    ("N14", "\tcat <<-'EOF'\n\tcd \"$(mktemp -d)\"\n\tEOF", False, "`<<-'EOF'` 따옴표 탭 종결자 — 본문은 데이터"),
    ("N14", "\tcat <<-EOF\n\tcd \"$(mktemp -d)\"\n\tEOF", True, "⛔ 따옴표 없는 `<<-EOF` 본문은 생성 셸이 `$(…)` 를 실행한다 — 코드로 본다"),
    ("N14", "cat > g.sh <<EOF\nX=\"$(cd \"$(mktemp -d)\" && pwd -P)\"\nEOF", True, "⛔ 따옴표 없는 `<<EOF` 본문 — 현재 폴더 경로가 생성물에 박힌다"),
    ("N14", "cat > g.sh <<\\EOF\ncd \"$(mktemp -d)\"\nEOF", False, "`<<\\EOF` 는 따옴표 구분자와 같다(확장 없음)"),
    ("N14", 'T0="$(mktemp -d)" || { echo "mktemp 실패" >&2; exit 2; }; T="$(cd "$T0" && pwd -P)"',
                                              False, "안전 꼴 — 결과를 따로 받고 실패면 멈춘다(현 러너)"),
    ("N14", 'd=$(mktemp -d) || exit 1\ncd "${d:?}"', False, "안전 꼴 — `:?` 로 빈 값을 막는다"),
    ("N14", 'cd "$(dirname "$0")"',             False, "mktemp 가 아닌 치환"),
    ("N14", 'abcd "$(mktemp -d)"',              False, "낱말 안의 cd 는 cd 가 아니다"),
    ("N14", 'py:# cd "$(mktemp -d)" 는 쓰지 않는다', False, ".py 주석"),
    ("N14", 'js:// cd "$(mktemp -d)" 는 쓰지 않는다', False, ".js 주석"),
    ("N14", 'md:```bash\ncd "$(mktemp -d)"\n```', False, ".md BAD 예시 — 대상 확장자가 아니다"),
]
SELF_TEST_COUNT = len(SELF_TESTS)


# ─────────────────────────────────────────────────────────────────────────────
# 통합 fixture — 임시 트리에 known-bad 파일을 놓고 `chk_*` 를 **통째로** 호출한다.
#
# ⛔ 술어 fixture가 못 잡는 회귀를 잡는다 (외부 감사 ISSUE-PLAN-003):
#    잘못된 파일 순회 · 잘못된 확장자 필터 · 잘못된 디렉토리 제외 · 결과 반전 ·
#    `([], 그럴듯한 hits)` 반환. 위반의 **정확한 위치와 건수**를 단정한다.
# ─────────────────────────────────────────────────────────────────────────────
INTEG_TREE = {
    # ── #12 MCP 도구명 3축 (2026-09-18 신설) ─────────────────────────────────
    # ⛔ 이 다섯은 **축마다 하나씩** 이다. 축이 죽으면 그 줄만 조용히 사라지므로
    #    양성 3 + 음성 2 를 함께 둔다 — 음성이 없으면 "전부 위반" 으로 뒤집혀도 통과한다.
    # (양성) retired 접두 재등장 — 문법은 정상이라 문법 축으로는 못 잡는다
    "agents/bad_12_retired.md": "---\nname: b\ntools: mcp__serena__find_symbol\n---\n\n본문\n",
    # (양성) 형식 위반 — 구분자 `__` 가 하나뿐
    "agents/bad_12_syntax.md": "---\nname: b\ntools: mcp__badformat\n---\n\n본문\n",
    # (양성) 본문 Primary 가 지목한 서버가 frontmatter 에 없다
    "agents/bad_12_primary.md": "---\nname: b\ntools: mcp__context7__query-docs\n---\n\n**Primary**: serena — 참조 추적\n",
    # (음성) 정상 2형식 — 플러그인 제공 + 일반
    "agents/ok_12_both.md": "---\nname: o\ntools: mcp__plugin_fz_serena__find_symbol, mcp__context7__query-docs\n---\n\n**Primary**: serena\n",
    # (양성) ⭐ 실제 문서 형식 `- **Primary**: …` — 이전 정규식은 이것을 0건으로 놓쳤다
    "agents/bad_12_primary_role.md": "---\nname: b\ntools: mcp__context7__query-docs\n---\n\n- **Primary**: 심볼 도구 — 정의 · 호출자\n",
    "agents/bad_12_primary_list.md": "---\nname: b\ntools: mcp__context7__query-docs\n---\n\n- **Primary**: serena (`find_symbol`) — 참조 추적\n",
    # (양성, 축4 전용) ⭐ 플러그인 이름 kebab-case — **문법은 통과**하고(형식 위반 줄이 안 나온다)
    #   선언 축만 발화한다. ⚠️ 축4 도입 전에는 음성이었다 — 대조할 인벤토리가 없었기 때문이다.
    #   ⛔ 이 가짜 서버를 인벤토리에 넣지 않는다(시험용 이름으로 실 인벤토리를 오염시킨다).
    "agents/bad_12_kebab_undeclared.md": "---\nname: o\ntools: mcp__plugin_my-plugin_server__tool\n---\n\n본문\n",
    # (양성) ⛔ 문법은 맞고 **인벤토리에 선언되지 않은** 서버 — 축4 가 잡는다.
    #        ⚠️ **경계가 이동했다**: 인벤토리(`schemas/tool-inventory.json`)가 생기기 전에는
    #        대조할 것이 없어 통과가 정답이었고 이 fixture 가 음성이었다. 이제 선언 여부는
    #        정적으로 닫히므로 양성이다. #2 에 남는 것은 *선언됐으나 실제로 안 떠 있는* 경우뿐이다.
    "agents/bad_12_undeclared.md": "---\nname: b\ntools: mcp__nosuchserver__sometool\n---\n\n본문\n",
    # (음성) 본문의 서버 접두 언급은 이름공간이다 — 형식 위반이 아니다
    "agents/ok_12_prefix_body.md": "---\nname: o\ntools: mcp__plugin_fz_serena__find_symbol\n---\n\nIf any `mcp__plugin_fz_serena__` tool is in your tool list\n",
    # (양성) 같은 접두가 frontmatter 선언에 있으면 빈 도구 이름이다 — 형식 위반
    "agents/bad_12_prefix_decl.md": "---\nname: b\ntools: Read, mcp__plugin_fz_serena__\n---\n\n본문\n",
    # (양성) 본문 접두도 선언 축을 거친다 — 인벤토리에 없는 서버
    "agents/bad_12_prefix_undeclared.md": "---\nname: b\ntools: Read\n---\n\n`mcp__nosuchserver__` 도구를 쓴다\n",
    # #15: 잘림 + 3줄 뒤 카운트 → 위반 1
    # #N12: `/sc:` 네임스페이스 → 위반 1 (양성) + 정상형 1 (음성 — "전부 위반" 뒤집힘 방어)
    "modules/bad_n12.md": '실행: `/sc:analyze` 로 본다\n정상형: `/sc:sc-analyze` 도 함께 쓴다\n',
    # #N4: grep -E 같은 줄의 `\|` → 위반 1
    "modules/bad_n4.md": 'run: grep -E "^(a\\|b)" f\n',
    # #N4 F-788: 모듈 본문 git grep -E 안의 \s → 위반 1 (POSIX 클래스 줄은 통과)
    "modules/bad_n4p.md": "run: git grep -nE '^\\s*weak let '\nok: git grep -nE '^[[:space:]]*weak let '\n",
    # #N7: 할당 없는 $VAR 검사 → 위반 1
    "modules/bad_n7.md": '```bash\nif [ -n "$NOPE" ]; then echo x; fi\n```\n',
    # #N8: 목차 앵커 미해소 → 위반 1
    "modules/bad_n8.md": '# T\n\n## 목차\n\n- [없는절](#없는절)\n\n## 실제절\n\n본문\n',
    # #N6: 앵커·면제 없는 스크립트 → 위반 2 (⛔ **언어 계열별로 각 1개** — 한 계열 순회가 죽으면 잡힌다)
    "scripts/bad_n6.sh": '#!/bin/bash\ncd ./somewhere\necho hi\n',
    "scripts/bad_n6.py": 'import os\nroot = os.getcwd()\nprint(root)\n',
    # #N5: 측정 신호 폐기(exit code 미사용) → **계열별 각 1개** (4R ISSUE-009)
    "scripts/bad_n5.sh": '#!/bin/bash\nDIR="$(dirname "$0")"\ngrep -q x f >/dev/null 2>&1\necho done\n',
    "scripts/bad_n5.py": 'from pathlib import Path\nroot = Path(__file__).parent\n'
                         'import subprocess\nsubprocess.run(["x"], stdout=None) >/dev/null 2>&1\n',
    # #N4 · #N7 도 계열별로 (스캔 대상이 .md/.sh/.py 인데 fixture 가 .md 뿐이었다)
    "scripts/bad_n4.sh": '#!/bin/bash\nDIR="$(dirname "$0")"\ngrep -E "^(a\\|b)" f\n',
    "scripts/bad_n4.py": 'from pathlib import Path\nroot = Path(__file__).parent\n'
                         '# run: grep -E "^(x\\|y)" f\n',
    # ⛔ SKIP_DIRS 미끼 — 제외 로직이 죽으면 여기가 세어져 카운트가 어긋난다
    # ⛔ SKIP 미끼 — 제외 로직이 죽으면 여기가 세어져 카운트가 어긋난다.
    #    내용은 **#N4·#N7 을 발동**시킨다 (2026-08-10 감사 ISSUE-009: 미끼가 #15 만 검증했다)
    "worktrees/decoy/modules/bad_n4.md": 'run: grep -E "^(a\\|b)" f\n',
    "node_modules/decoy_n4.md": 'run: grep -E "^(c\\|d)" f\n',
    "docs/releases/decoy_n7.md": '```bash\nif [ -n "$GONE" ]; then echo x; fi\n```\n',
    # #N9: cross-file § 앵커. 대상에 §1(번호형)·§5.7(§ 접두형)을 **둘 다** 두는 것이 핵심이다 —
    #      `re.M` 누락(앵커 전멸)·`§?` 누락(§ 접두 미인식) 회귀를 **정상 대조군 2건이** 잡는다
    #      (구현 중 실측: 두 결함이 각각 142/142·11/12 오탐을 냈고 fixture 없이는 조용히 통과했다)
    "modules/target_n9.md": '# T\n\n## 1. 정상절\n\n본문\n\n## §5.7 § 접두절\n\n본문\n\n### 3) 괄호형 절\n\n본문\n',
    "modules/bad_n9.md": '`target_n9.md` §1 정상\n`target_n9.md` §5.7 § 접두 정상\n`target_n9.md` §3 괄호형 정상\n`target_n9.md` §9 부재\n',
    # #N14: 빈 mktemp 치환 cd → **계열별 각 1개 이상**(.sh 2 · .py 1 · .js 1). 같은 파일에 음성(주석 · heredoc 본문 ·
    #       안전 꼴)을 함께 둬 '전부 위반' 뒤집힘과 주석·heredoc 처리 소실을 같이 잡는다.
    #       ⛔ scripts/ 밖에 둔다 — scripts/ 의 .sh/.py 는 #N5·#N6 대상이라 그 건수가 바뀐다
    "tests/bad_n14.sh": '#!/bin/bash\n# 설명 주석 cd "$(mktemp -d)" 는 데이터다\ncat > ex.sh <<\'EOF\'\n'
                        'cd "$(mktemp -d)"\nEOF\nT0="$(mktemp -d)" || exit 2; T="$(cd "$T0" && pwd -P)"\n'
                        'X="$(cd "$(mktemp -d)" && pwd -P)"\npushd "$(mktemp -d -t fz)"\n',
    "tests/bad_n14.py": 'import subprocess\nsubprocess.run(\'cd "$(mktemp -d)" && true\', shell=True)\n'
                        '# cd "$(mktemp -d)" 는 쓰지 않는다\n',
    "tests/bad_n14.js": '// cd "$(mktemp -d)" 는 쓰지 않는다\n'
                        'require("child_process").execSync(\'cd "$(mktemp -d)" && true\');\n',
    # (음성) .md BAD 예시 — 대상 확장자가 아니다 · SKIP 미끼 2종(제외 디렉터리 · docs/releases/)
    "modules/ok_n14.md": '```bash\ncd "$(mktemp -d)"\n```\n',
    "node_modules/decoy_n14.sh": 'cd "$(mktemp -d)"\n',
    "docs/releases/decoy_n14.sh": 'cd "$(mktemp -d)"\n',
    # #6: 깨진 파일 참조 — 비백틱(.md 의 표 칸 · 산문 · 코드블록) × 저장소 기준 · 스킬 폴더 기준 + 루트 변수 경로(코드블록).
    #     같은 파일에 음성(해소되는 경로 · 이어지는 확장자 · 앞뒤 경계)을 함께 둬 경계 소실과 '전부 위반' 뒤집힘을 잡는다.
    #     루트 변수: 중괄호 · 맨 이름 둘 다 양성 · 해소되는 경로와 루트 변수가 아닌 이름(`$HOME` · 이름을 품은 `$MY_…` · 한 글자)은 음성 ·
    #     스킬 문서의 루트 변수 경로는 그 스킬 폴더에만 있는 파일이어도 양성(저장소 루트로만 푼다).
    #     백틱 줄은 한 번만 세져야 한다(비백틱 정규식이 백틱 뒤를 다시 물면 2건이 된다).
    #     ⛔ 백틱 경로는 문자열을 조각내 적는다 — 이 파일도 #6 의 .py 백틱 대상이라 그대로 쓰면 실제 참조로 걸린다
    #     ⛔ scripts/ 밖에 둔다 — scripts/ 의 .sh/.py 는 #N5·#N6 대상이라 그 건수가 바뀐다
    "modules/bad_6.md": '| 칸 | 경로 |\n|---|---|\n| 표 칸 | modules/nope_6_cell.md |\n'
                        '산문 참조 modules/nope_6_prose.md 를 본다\n'
                        '조사가 붙은 참조 modules/nope_6_josa.md를 본다\n'
                        '백틱 참조 `modules' '/nope_6_tick.md` 는 한 번만 센다\n'
                        '```bash\nbash scripts/nope_6_code.sh\n```\n'
                        '해소되는 참조 modules/ok.md · 이어지는 확장자 scripts/hooks_6.json.example · '
                        '꼬리 modules/nope_6.md-x · modules/nope_6.mdx\n'
                        '앞 경계 ../modules/nope_6.md · ${R}modules/nope_6.md · $modules/nope_6.md · '
                        'a.modules/nope_6.md · a-modules/nope_6.md · amodules/nope_6.md\n'
                        '```bash\nbash "${FZ_PLUGIN_ROOT}/scripts/nope_6_root.sh"\npython3 "$PLUGIN_ROOT/scripts/nope_6_root.py"\n'
                        'python3 "${FZ_PLUGIN_ROOT}/scripts/ok.py" · cat "$HOME/modules/nope_6_home.md" '
                        '"$MY_PLUGIN_ROOT/modules/nope_6_my.md" "${R}/modules/nope_6_r.md"\n```\n',
    # (스킬 폴더 상대) `references/` · `prompts/` — 그 스킬 폴더에 있으면 음성, 없으면 양성. 스킬 밖 문서가 적으면 양성(어느 스킬인지 풀 수 없다)
    "skills/s6r/SKILL.md": '정상 references/ok_6r.md\n깨짐 references/nope_6r.md\n',
    "skills/s6r/references/ok_6r.md": 'x\n',
    "skills/s6r/scripts/run_6r.py": '# 근거 `references/nope_6r.md` · 정상 `references/ok_6r.md`\n',
    "tests/any_6r.py": '# 스킬 문서는 `references/ANY_6r.md` 꼴로 적는다\n',
    "gpt-skills/g6r/SKILL.md": '정상 references/ok_6g.md\n깨짐 prompts/nope_6g.md\n',
    "gpt-skills/g6r/references/ok_6g.md": 'x\n',
    "modules/bad_6r.md": '스킬 밖 references/ok_6r.md\n',
    # (스킬 폴더) 루트에 없고 그 스킬 폴더에 있는 경로는 음성 · 두 기준 모두에 없는 경로는 양성
    "skills/s6/SKILL.md": '# S6\n\n| 도구 | 경로 |\n|---|---|\n| 수집 | scripts/gather_6.sh |\n'
                          '스킬 기준 산문 scripts/gather_6.sh 와 루트 기준 modules/ok.md\n'
                          '```bash\nbash scripts/gather_6.sh\n```\n'
                          '두 기준 모두에 없는 scripts/nope_6_skill.sh\n'
                          '루트 변수 경로는 저장소 루트만 본다 "${FZ_PLUGIN_ROOT}/scripts/gather_6.sh"\n',
    "skills/s6/scripts/gather_6.sh": '#!/bin/bash\necho ok\n',
    # (.py) 백틱 경로는 본다(양성) · 백틱 없는 문자열 리터럴은 보지 않는다(음성)
    "tests/bad_6.py": '# 백틱 참조 `modules' '/nope_6_py.md` 는 .py 에서도 본다\nX = "modules/nope_6_pystr.md"\n',
    # #N15: 상대 Markdown 링크 · 앵커 — 경로는 **그 문서 폴더 기준**, 다른 파일의 `#조각` 은 **그 파일**의 heading 에서 찾는다.
    #      ⛔ 소관(두 번 세지 않는다): 링크 목적지의 실재는 #N15 하나가 본다. bad_n15.md 5번째 줄은 #6 의 비백틱 경로 꼴이기도
    #         하지만 #6 은 링크 목적지 열을 건너뛴다 — 아래 "6" 기대에 bad_n15.md 가 없는 것이 그 단정이다. 목차 블록의 같은 파일 앵커는
    #         #N8 소관이라 bad_n8.md 의 목차 앵커는 #N15 가 세지 않는다(아래 "N8" · "N15" 기대가 함께 단정한다).
    #      양성: 없는 본문 앵커 · 없는 파일(문서 폴더 기준) · 루트에만 있는 파일 · 꺾쇠를 벗겨도 없는 파일 · 제목이 붙은 링크의 없는 파일 ·
    #            중첩 폴더 문서의 없는 조각 · 없는 파일
    #      음성: 같은 문서 H1 · 중복 제목 slug · 폴더 링크(walk_files 가 건너뛰는 docs/releases/) · URL · .md 아닌 대상의 조각 ·
    #            코드 스팬 · 펜스 · 다른 파일의 H1 · H2 조각 · CHANGELOG.md · 꺾쇠 목적지(조각 · 안 공백) ·
    #            범위 밖 목적지(퍼센트 인코딩 · `//호스트` · `/` 절대 경로) · 꺾쇠 밖 공백(링크가 아니다)
    "modules/bad_n15.md": '# N15 Title\n\n[t](#n15-title) 같은 문서 H1 · [d](#dup-1) 중복 제목 slug\n'
                          '[a](#n15-gone) 없는 본문 앵커\n'
                          '[x](modules/nope_n15.md) 문서 폴더 기준으로 푼다 — #6 의 비백틱 꼴이기도 하다\n'
                          '[y](modules/ok.md) 루트에만 있는 파일 — 문서 폴더 기준으로는 없다\n'
                          '[r](../docs/releases/) 폴더 · [u](https://example.com/nope_n15.md) URL · '
                          '[c](../scripts/ok.py#L2) .md 아닌 대상의 조각\n'
                          '자리표시 `[topic.md](topic.md)` 는 코드 스팬이다\n'
                          '[p](<target_n15.md#둘째-절>) 꺾쇠 목적지 · [sp](<n15 sp.md>) 꺾쇠 안 공백\n'
                          '[q](<nope n15 angle.md>) 꺾쇠를 벗겨도 없는 파일(안 공백)\n'
                          '[t](nope_n15_title.md "제목") 제목이 붙은 링크도 판정한다\n'
                          '[e](n15%20sp.md) 퍼센트 인코딩 · [s](//example.com/nope_n15) · [b](/nope_n15_abs.md) 스킴 없는 절대 경로 · '
                          '[w](n15 sp.md) 꺾쇠 밖 공백은 링크가 아니다\n'
                          '```md\n[f](nope_n15_fence.md)\n```\n\n## Dup\n\n## Dup\n',
    "modules/target_n15.md": '# Alpha Beta\n\n## 둘째 절\n\n본문\n',
    "modules/n15 sp.md": '# Sp\n',
    "guides/n15/linker.md": '# Linker\n\n'
                            '[ok](../../modules/target_n15.md#alpha-beta) H1 조각 · [ok2](../../modules/target_n15.md#둘째-절)\n'
                            '[bad](../../modules/target_n15.md#no-such-frag-n15)\n'
                            '[gone](../../modules/nope_n15_file.md)\n',
    "CHANGELOG.md": '[x](nope_n15_changelog.md)\n',
    # #N3: 줄번호 인용 — 격자 축은 꼴(확장자 있음 · 없음) × 풀이(스킬 · 모듈 · 안 풀림) × 대상 줄(빈 줄 · 범위 밖 · 정상).
    #      확장자 있는 인용의 빈 줄 · 범위 밖 두 줄은 넓히기 전부터 있던 판정이다 — 넓힌 뒤에도 그대로 걸려야 한다.
    #      음성: 정상 줄 · 파일로 안 풀리는 이름(`tier` · `path`) · 없는 파일 · 앞 경계(`.` · `/` · `-` · `_` 뒤 — 빈 줄을 가리켜
    #      경계가 사라지면 위반으로 늘어난다) · 이름에 붙은 꼴(`a-n3t` · `an3t` — 다른 이름이라 안 풀린다).
    #      확장자 있는 인용의 `md:2` 를 확장자 없는 꼴로 다시 세면 4번째 줄이 2건이 된다.
    #      ⛔ 백틱 경로를 넣지 않는다(#6 대상) · 비백틱 경로는 이 트리에 있는 파일만 쓴다
    "modules/n3t.md": 'a\n\nc\n',
    "CLAUDE.md": 'a\nb\nc\n',
    "skills/n3s/SKILL.md": 'x\n\ny\n',
    #      현행 문서(modules/bad_n3c.md)는 줄 번호 인용 자체가 위반이다 — 꼴 넷(경로 · 이름 · `LN` · 확장자 없음)을 잡고, 안 풀리는 이름은 건너뛴다.
    #      구조 판정(범위 · 빈 줄)은 이력 문서(docs/design/)에서만 돈다
    "modules/bad_n3c.md": '경로 modules/n3t.md:3 · 이름 n3t.md:3 · 폴더 일부 n3s/SKILL.md:3\n'
                          '확장자 없음 n3s:3\n'
                          '엘 표기 `n3t.md` L33\n'
                          '이어 적기 `modules' '/n3t.md` 의 `:12`\n'
                          '건너뜀 a/none_n3.md:3 · nope_n3.md:2 · tier:3 · 시각 12:30 · 문서의 L47\n'
                          '포트 `:8080` 으로 띄운다\n'
                          '`modules' '/n3t.md` 를 보고 포트 `:8080` 을 연다\n'
                          '`modules' '/n3t.md` 의 포트는 `:8080` 이다\n'
                          '바깥 `out/none_n3.md` 의 `:12`\n'
                          '낱말 n3t line 3 · 조사 modules/n3t.md:3에 · 괄호 `n3t.md` (L12-15) · 앵커 n3t.md#L12\n'
                          '단계 이름 `n3t.md` L1~L4 · 대상 저장소 `CLAUDE.md:3` · 뒤에 오는 말 `n3t.md` 뒤 `:8080` 포트 · `n3t.md` 포트 번호 `:8080`\n'
                          '가까운 주인 `n3t.md` 대로 `Home.swift` 의 `:12`\n'
                          '대상 저장소 `CLAUDE.md` 의 `:12`\n'
                          '포트 아님 `n3t.md` 리포트 절 `:12`\n'
                          '포트 아님 `n3t.md` import 는 `:12`\n'
                          '코드 낱말 `n3t.md` 의 `args.tier` 검사 `:12`\n'
                          '틀린 폴더 `skills/n3t.md:3`\n'
                          '엘 붙임 n3t.md:L12\n',
    "workflows/bad_n3.js": '// 근거 collaborative L47-55\n// const L123 = 3 · `L99`\nconst L12 = `:8080`\nrun(L123)\n// 근거 n3t.md L47-55 · 조사 L48에\n',
    #      스크립트는 주석의 `폴더/파일.md:N` 만 — 음성: 문자열(안에 `#` 이 있어도) · 이름만 · 없는 문서 · 문서 아닌 파일 · tests/
    "scripts/bad_n3.py": '#!/usr/bin/env python3\n# lint:no-root-anchor — 줄 번호 인용 시험 파일이다\nx = 1   # 근거(modules/n3t.md:3)에\n'
                         'y = "a # modules/n3t.md:3"   # 이름만 n3t.md:3 · 없는 문서 a/none_n3.md:3 · 코드 scripts/ok.py:3\n"""\n# modules/n3t.md:3\n"""\n',
    "scripts/bad_n3.sh": '#!/bin/bash\n# lint:no-root-anchor — 줄 번호 인용 시험 파일이다\n# 근거: ../modules/n3t.md:3\n'
                         'echo "it\'s"   # 근거 modules/n3t.md:3\necho "a # modules/n3t.md:3" \'b # modules/n3t.md:3\' ${x# modules/n3t.md:3}\n'
                         "cat > out.md <<'MD'\n# 제목 modules/n3t.md:3\nMD\n"
                         "python3 - <<'PY'\n# 근거 modules/n3t.md:3\nPY\ncat <<'PY' | python3 -\n# 근거 modules/n3t.md:3\nPY\ncat <<'NONE'\n# 근거 modules/n3t.md:3\n"
                         #  따옴표 안의 `<<` · 여러 줄 문자열 · 셰뱅으로 시작하는 본문 · 한 줄의 heredoc 둘
                         "printf '%s' 'run cat <<true'\n# 근거 modules/n3t.md:3\ntrue\nX='여러 줄\n# 글 modules/n3t.md:3'\n"
                         "cat > s <<'SH'\n#!/bin/sh\n# 근거 modules/n3t.md:3\nSH\ncat <<A; cat <<'B'\n# 글 modules/n3t.md:3\nA\n# 글 modules/n3t.md:3\nB\n# 근거 modules/n3t.md:3\n"
                         #  변수에 담는 파이썬(종결자 PY) · 인터프리터가 받는 다른 종결자
                         "read -r V <<'PY'\n# 근거 modules/n3t.md:3\nPY\npython3 - <<'E'\n# 근거 modules/n3t.md:3\nE\n",
    "tests/ok_n3.sh": '# 이력 modules/n3t.md:3\n',
    "docs/design/bad_n3.md": '확장자 없음 · 모듈 · 빈 줄 n3t:2\n'
                         '확장자 없음 · 스킬 · 빈 줄 n3s:2\n'
                         '확장자 없음 · 범위 밖 n3t:9 · n3s:9\n'
                         '확장자 있음 · 빈 줄 n3t.md:2\n'
                         '확장자 있음 · 범위 밖 modules/n3t.md:9\n'
                         '정상 n3t:3 · n3s:3 · n3t.md:3 · 안 풀림 tier:3 · path:120 · nope_n3.md:2\n'
                         '앞 경계 x.n3t:2 · a/n3t:2 · -n3t:2 · _n3t:2 · a-n3t:2 · an3t:2\n'
                         '이력의 구조 판정 CLAUDE.md:99\n',
    "skills/n3s/references/rationale.md": '이력 문서는 줄 번호를 적는다 modules/n3t.md:3\n',
    # #N9 절 제목 — 없는 제목만 든다. 음성: 조사 · 본문이 이어진 제목 · 괄호 안 별칭 · 줄 머리 굵은 글 · 글자 번호 절 · 모르는 파일
    "modules/t9s.md": '# T9\n\n## 남은 절 (Alias Title)\n\n**굵은 머리(근거).** 본문\n\n### e. 글자 번호 절\n\n## 맺음\n\n```\n## 7. 울타리 안\n```\n',
    "modules/bad_9s.md": '지운 절 `t9s.md` § 지운 제목 을 본다\n'
                         '남은 절 `t9s.md` § 남은 절의 표 · `t9s.md` § Alias Title) · `t9s.md` § 굵은 머리 · `t9s.md` § E 가 정본\n'
                         '모르는 파일 `none_9s.md` § 아무 제목\n'
                         '짧은 머리 `t9s.md` § 남은 · 짧은 이름 `t9s.md` § 맺음 · 울타리 안 번호 `t9s.md` §7\n',
    # #N16 — 두 폴더 하나씩
    "scripts/bad_n16.py": "# lint:no-root-anchor — 경로를 쓰지 않는 합성 사본\nX = 'a\\d'\n",
    "mods/m16/hooks/bad_n16.py": 'Y = 1\nX = "a\\`b"\n',
    # 참조를 문서로 푸는 순서 — 같은 이름이 셋이라 스킬 폴더 기준 · 적은 문서의 폴더 기준으로만 정해진다
    "skills/s9a/references/r9.md": '## 1. 하나\n', "skills/s9b/references/r9.md": '## 2. 둘\n', "guides/n9/r9.md": '## 3. 셋\n',
    "skills/s9a/references/from9.md": '`references/r9.md` §1 · `references/r9.md` §2\n', "guides/n9/from9.md": '`r9.md` §3 · `./r9.md` §1\n이름이 하나뿐인 문서 `t9s.md` §4\n',
    "scripts/ok_n16.py": "# lint:no-root-anchor — 이스케이프가 아닌 문법 경고\nX = 1 is 1\n",
    # #N17 — 자기 트리를 훑는 스크립트만 든다. 음성: `--root` 를 넘긴 호출 · 자산 하나만 읽는 것 · 상대 경로 호출
    "scripts/own17.py": 'from pathlib import Path\nROOT = Path(__file__).resolve().parent.parent\nprint(list((ROOT / "skills").glob("*")))\n',
    "scripts/own17.sh": 'SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"\nROOT="$(cd "$SELF_DIR/.." && pwd)"\nfor d in "$ROOT"/skills/*/; do echo "$d"; done\n',
    "scripts/rooted17.py": 'from pathlib import Path\nROOT = Path(__file__).resolve().parent.parent\nA = "--root"\nprint(list((ROOT / "skills").glob("*")))\n',
    "scripts/asset17.py": 'from pathlib import Path\nROOT = Path(__file__).resolve().parent.parent\nprint((ROOT / "skills" / "x.json").read_text())\n',
    "modules/bad_n17.md": 'python3 "${FZ_PLUGIN_ROOT}/scripts/own17.py"\nbash "$FZ_PLUGIN_ROOT/scripts/own17.sh"\n'
                          'python3 "${FZ_PLUGIN_ROOT}/scripts/rooted17.py" --root . · "${FZ_PLUGIN_ROOT}/scripts/asset17.py"\npython3 scripts/own17.py\n'
                          '{플러그인 루트}/scripts/own17.sh\n"${FZ_PLUGIN_ROOT}/scripts/rooted17.py" · "${FZ_PLUGIN_ROOT}/scripts/asset17.py" --root .\n'
                          '`${FZ_PLUGIN_ROOT}/scripts/own17.py` 를 부른다 — 다른 도구는 `--root` 를 받는다\npython3 "${FZ_PLUGIN_ROOT}/scripts/own17.py" \\\n  --root .\n',
    # #N18 — 방향마다 하나 + 표에만 남은 행. 음성: 표에 적은 쌍 · 아래로 가는 참조 · 트리에 없는 대상 · 스킬 폴더의 코드가 아닌 파일을 적은 스크립트
    "mods/m18/hooks/h.py": "X = 1\n", "guides/g18.md": "# G\n", "skills/s18/references/r18.md": "# R\n", "skills/s18/scripts/c18.py": "X = 1\n",
    "skills/s18/scripts/in/one.py": "X = 1\n", "skills/s18/scripts/in/two.py": "X = 1\n",
    "scripts/deep_n18.py": '# lint:no-root-anchor — 경로를 쓰지 않는 합성 사본\nA = "skills/s18/scripts/in/one.py"\nB = "skills/s18/scripts/in/two.py"\n',   # 깊은 폴더의 한 파일을 허용해도 옆 파일은 아니다
    "modules/bad_n18.md": "skills/s18/references/r18.md를 읽는다\nguides/g18.md · mods/m18/hooks/h.py\nscripts/ok.py · mods/none18/x.py\n",
    "modules/ok_n18.md": "guides/g18.md 를 읽는다\n", "modules/kind_n18.md": "guides/g18.md\n",
    "modules/" + "domains/zz/p18.md": "# P\nmodules/" + "domains/zz/p18.md\n", "modules/stack-skill.md": "modules/" + "domains/zz/p18.md\n",
    "modules/pack_n18.md": "modules/" + "domains/zz/p18.md\nmodules/domains/*/p18.md · modules/domains/<언어>/ · modules/" + "domains/zz/none.md\ndomains/zz/p18.md\n",
    "docs/pack_n18.md": "modules/" + "domains/zz/p18.md\n", "docs/rationale/pack_n18.md": "modules/" + "domains/zz/p18.md\n",
    "modules/stack-skill.md-notes.md": "modules/" + "domains/zz/p18.md\n",   # 허용한 파일과 앞글자만 같다
    "scripts/pack_n18.py": '# lint:no-root-anchor — 경로를 쓰지 않는 합성 사본\nP = ("modules", "domains", "zz", "p18.md")\n',
    "modules/loop2a_n18.md": "정본: modules/loop3a_n18.md § 실제절 · `loop2b_n18.md` 를 읽는다\n",   # 한 줄의 앞 언급이 인용이어도 뒤 언급은 읽기다
    "modules/loop2b_n18.md": "loop2a_n18.md 참조\n",
    "modules/loop3a_n18.md": "## 실제절\n\n소비자: `loop2a_n18.md` — 절차는 `loop3b_n18.md` 를 읽는다\n",   # 줄표 뒤는 소비자 목록이 아니다
    "modules/loop3b_n18.md": "```\nmodules/loop2a_n18.md\n```\n`loop3c_n18.md` 를 읽는다\n", "modules/loop3c_n18.md": "`loop3a_n18.md` 를 읽는다\n",
    "modules/cite_n18.md": "## 실제절\n\n`back_n18.md` 를 읽는다\n",   # 음성: 돌아오는 언급이 모두 출처나 울타리 안 예시다
    "modules/back_n18.md": "정본: modules/cite_n18.md § 실제절\n소비자: 합성 스킬 Phase 0.7 · `cite_n18.md`\n```\nmodules/cite_n18.md\n```\n",
    "modules/kept1_n18.md": "`kept2_n18.md` 를 읽는다\n", "modules/kept2_n18.md": "`kept1_n18.md` 를 읽는다\n`kept3_n18.md` 를 읽는다\n",   # 1줄은 음성: 허용 표에 적은 순환. 2줄은 허용한 간선을 지나는 새 순환이다
    "modules/kept3_n18.md": "`kept1_n18.md` 를 읽는다\n",
    **{f"modules/tri{n}_n18.md": f"`tri{a}_n18.md` 를 읽는다\n`tri{b}_n18.md` 를 읽는다\n" for n, a, b in ((1, 2, 3), (2, 1, 3), (3, 1, 2))},   # 둘씩 도는 셋은 허용했고, 셋이 도는 순환은 아니다
    "skills/s18/bad_n18.md": "guides/g18.md\nmodules/ok.md · skills/s18/references/r18.md\n",
    "scripts/bad_n18.py": '# lint:no-root-anchor — 경로를 쓰지 않는 합성 사본\nA = ("skills", "s18", "scripts", "c18.py")\nB = "skills/s18/references/r18.md"\n',
    "tests/fixtures/docs/layer-allow.tsv": "from\tto\tkind\t사유\nmodules/ok_n18.md\tguides/g18.md\tkeep\t합성\nmodules/ok_n18.md\tmods/m18\tdebt\t트리에서 사라진 쌍\nmodules/kind_n18.md\tguides/g18.md\tmaybe\t모르는 종류라 쌍도 허용하지 않는다\n"
                                           "modules/kept1_n18.md\tmodules/kept2_n18.md\tkeep\t합성\tmodules/kept1_n18.md>modules/kept2_n18.md>modules/kept1_n18.md\nmodules/tri1_n18.md\tmodules/tri2_n18.md\tkeep\t합성\tmodules/tri1_n18.md>modules/tri2_n18.md>modules/tri1_n18.md\n"
                                           "modules/tri1_n18.md\tmodules/tri3_n18.md\tkeep\t합성\tmodules/tri1_n18.md>modules/tri3_n18.md>modules/tri1_n18.md\n"
                                           "modules/tri2_n18.md\tmodules/tri3_n18.md\tkeep\t합성\tmodules/tri2_n18.md>modules/tri3_n18.md>modules/tri2_n18.md\nmodules/cite_n18.md\tmodules/back_n18.md\tkeep\t돌지 않는 읽기라 적을 것이 없다\n"
                                           "scripts/deep_n18.py\tskills/s18/scripts/in/one.py\tkeep\t합성\nmodules/loop3b_n18.md\tmodules/loop3c_n18.md\tkeep\t길을 적지 않은 행은 순환을 풀지 못한다\n",
    # 정상 대조군 — 위반 0이어야 한다
    "modules/ok.md": '# T\n\n## 목차\n\n- [실제절](#실제절)\n\n## 실제절\n\n본문\n',
    "scripts/ok.py": 'from pathlib import Path\nroot = Path(__file__).resolve().parent\n',
}
# ⛔ 위반 **건수 + 정확한 위치**를 단정한다 (3라운드 감사 ISSUE-006: 건수만 보면
#    잘못된 파일을 잡아도 통과한다). 위치는 `rel:line` 접두로 대조한다.
INTEG_EXPECT = {
    "N12": ["modules/bad_n12.md"],
           "12": ["agents/bad_12_retired.md", "agents/bad_12_syntax.md", "agents/bad_12_primary.md",
           "agents/bad_12_primary_list.md", "agents/bad_12_primary_role.md", "agents/bad_12_undeclared.md", "agents/bad_12_kebab_undeclared.md",
           "agents/bad_12_prefix_decl.md", "agents/bad_12_prefix_undeclared.md"],
    "N4": ["modules/bad_n4.md:1", "modules/bad_n4p.md:1", "scripts/bad_n4.sh:3", "scripts/bad_n4.py:3"],
    "N5": ["scripts/bad_n5.sh:3", "scripts/bad_n5.py:4"],
    "N6": ["scripts/bad_n6.py", "scripts/bad_n6.sh"],
    "N7": ["modules/bad_n7.md:2"],
    "N8": ["modules/bad_n8.md"],
    "N9": ["modules/bad_n9.md:4", "modules/bad_9s.md:1", "modules/bad_9s.md:4", "modules/bad_9s.md:4",
           "skills/s9a/references/from9.md:1", "guides/n9/from9.md:1", "guides/n9/from9.md:2"],
    "N3": ["modules/bad_n3c.md:14", "modules/bad_n3c.md:15", "modules/bad_n3c.md:16", "modules/bad_n3c.md:17", "modules/bad_n3c.md:18", "docs/design/bad_n3.md:8",
           "docs/design/bad_n3.md:1", "docs/design/bad_n3.md:2", "docs/design/bad_n3.md:3", "docs/design/bad_n3.md:3",
           "docs/design/bad_n3.md:4", "docs/design/bad_n3.md:5",
           "modules/bad_n3c.md:1", "modules/bad_n3c.md:1", "modules/bad_n3c.md:1", "modules/bad_n3c.md:2", "modules/bad_n3c.md:3",
           "modules/bad_n3c.md:4", "modules/bad_n15.md:7", "modules/bad_n3c.md:10", "modules/bad_n3c.md:10", "modules/bad_n3c.md:10", "modules/bad_n3c.md:10",
           "workflows/bad_n3.js:1", "workflows/bad_n3.js:5", "workflows/bad_n3.js:5",
           "scripts/bad_n3.py:3", "scripts/bad_n3.sh:3", "scripts/bad_n3.sh:4", "scripts/bad_n3.sh:10", "scripts/bad_n3.sh:13", "scripts/bad_n3.sh:16",
           "scripts/bad_n3.sh:18", "scripts/bad_n3.sh:24", "scripts/bad_n3.sh:31", "scripts/bad_n3.sh:33", "scripts/bad_n3.sh:36"],
    "N14": ["tests/bad_n14.sh:7", "tests/bad_n14.sh:8", "tests/bad_n14.py:2", "tests/bad_n14.js:2"],
    "6": ["modules/bad_6.md:3", "modules/bad_6.md:4", "modules/bad_6.md:5", "modules/bad_6.md:6",
          "modules/bad_6.md:8", "modules/bad_6.md:13", "modules/bad_6.md:14",
          "skills/s6/SKILL.md:10", "skills/s6/SKILL.md:11", "tests/bad_6.py:1",
          "skills/s6r/SKILL.md:2", "skills/s6r/scripts/run_6r.py:1", "gpt-skills/g6r/SKILL.md:2", "modules/bad_6r.md:1", "modules/pack_n18.md:2"],
    "N16": ["scripts/bad_n5.py:4", "scripts/bad_n16.py:2", "mods/m16/hooks/bad_n16.py:2"],
    "N17": ["modules/bad_n17.md:1", "modules/bad_n17.md:2", "modules/bad_n17.md:5", "modules/bad_n17.md:6", "modules/bad_n17.md:7"],
    "N18": ["modules/bad_n18.md:1", "modules/bad_n18.md:2", "modules/bad_n18.md:2", "skills/s18/bad_n18.md:1", "scripts/bad_n18.py:2", "modules/kind_n18.md:1",
            "modules/loop2a_n18.md:1", "modules/loop3a_n18.md:3", "modules/kept1_n18.md:1", "modules/tri1_n18.md:1", "modules/pack_n18.md:1", "modules/pack_n18.md:3", "docs/pack_n18.md:1", "modules/stack-skill.md-notes.md:1", "scripts/pack_n18.py:2", "scripts/deep_n18.py:3",
            "tests/fixtures/docs/layer-allow.tsv:3", "tests/fixtures/docs/layer-allow.tsv:4", "tests/fixtures/docs/layer-allow.tsv:9", "tests/fixtures/docs/layer-allow.tsv:11"],
    "N15": ["modules/bad_n15.md:4", "modules/bad_n15.md:5", "modules/bad_n15.md:6", "modules/bad_n15.md:10",
            "modules/bad_n15.md:11", "guides/n15/linker.md:4", "guides/n15/linker.md:5"],
}


INTEG_WHY = {"N3": "n3-script-comment-cite — 스크립트 주석의 문서 줄 번호 인용 포함(문자열 · tests/ 는 뺀다)", "N9": "F-1295 — 지운 절 제목을 가리키는 줄 포함", "N16": "F-1152 — 잘못된 이스케이프", "N17": "F-1301 — 로드본 경로로 부른 자기 트리 검사기", "N18": "허용 표에 없는 쌍 · 표에만 남은 행 · 모르는 종류 · 모듈끼리 서로 읽는 순환(둘 · 셋 · 허용한 둘씩의 순환에 가려진 셋 · 행으로 풀려 한 셋) · 표를 거치지 않은 언어 팩"}


def run_integration_tests() -> list[str]:
    """실패 메시지 목록 반환 (빈 목록 = 전부 통과).

    ⛔ 3라운드 감사(ISSUE-006) 정정 3건:
      ① `tempfile.TemporaryDirectory()` 가 예외를 던지면 main 을 탈출해 **exit 1** 이 됐다
         (읽기 전용 환경에서 실측) — configuration error 는 exit 2 여야 한다 → 예외를 메시지로 변환
      ② 위반 **건수만** 단정해 잘못된 파일을 잡아도 통과했다 → **정확한 위치**를 단정
      ③ `#N5` 누락 + `#N6` 가 셸 픽스처만 있어 **파이썬 계열 순회 소실**이 통과했다 → 계열별 픽스처
    """
    import tempfile
    fails: list[str] = []
    try:
        td_ctx = tempfile.TemporaryDirectory()
    except Exception as e:                                            # noqa: BLE001
        return [f"임시 트리 생성 실패({type(e).__name__}: {e}) — 통합 fixture 실행 불가"]
    with td_ctx as td:
        root = Path(td)
        try:
            for rel, body in INTEG_TREE.items():
                fp = root / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(body, encoding="utf-8")
            (root / "guides").mkdir(exist_ok=True)      # 루트 마커
        except OSError as e:
            return [f"임시 트리 기록 실패({e}) — 통합 fixture 실행 불가"]

        for item, want_locs in INTEG_EXPECT.items():
            try:
                v, hits = CHECKS[item](root=root)
            except TypeError:
                fails.append(f"#{item}: root 주입 미지원 — 통합 fixture 불가")
                continue
            except Exception as e:                                    # noqa: BLE001
                fails.append(f"#{item}: 통합 실행 예외 {type(e).__name__}: {e}")
                continue
            if len(v) != len(want_locs):
                fails.append(f"#{item} 통합 fixture: 위반 {len(v)}건 (기대 {len(want_locs)}) "
                             f"hits={hits} → {v}")
                continue
            for want in want_locs:
                # ⛔ 4R ISSUE-009: `startswith` 는 ':3' 이 ':30' 에 매칭됐다 → **경계**를 요구한다
                if not any(msg == want or msg.startswith(want + ":") or msg.startswith(want + " ")
                           for msg in v):
                    fails.append(f"#{item} 통합 fixture: 기대 위치 '{want}' 미검출 → {v}")
            if hits == 0:
                fails.append(f"#{item} 통합 fixture: 후보 0 — 순회가 트리를 못 봤다")
    return fails


def _on_tree(files: dict, chk):
    """임시 트리에 파일을 두고 검사 함수를 그 트리로 부른다."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        for rel, body in files.items():
            fp = Path(td, rel)
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(body, encoding="utf-8")
        return chk(Path(td))


def _token_cell(src: str) -> bool:
    """스킬 하나와 등록표를 두고 `chk_3` 을 부른다 — True = 등록표에 없다는 위반(`표 …` 는 판정 불가) · False = 위반 0 · None = 다른 결과."""
    table = "| Token | Meaning |\n|---|---|\n| `planning` | x |\n| `unused` | x |\n"
    files = {"skills/fz-a/SKILL.md": "---\nname: fz-a\nmetadata:\n" + "".join(f"  {x}\n" for x in src.split("\n")) + "---\n",
             "templates/skill-template.md": "# T\n\n" + ("" if src == "표 절 없음" else "## Capability Token Registry\n\n") + table + "\n## 다음 절\n\n| `zz-token` | 다른 절의 표 |\n"}
    if src == "표 파일 없음":
        del files["templates/skill-template.md"]
    try:
        v, _ = _on_tree(files, chk_3)
    except ParseError:
        return src.startswith("표") or None
    return (any("Capability Token Registry 표에 없음" in x for x in v) or None) if v else False


YAML_GAP_REGISTRY = ("## 스킬별\n| 스킬 | 한 | 영 |\n|---|---|---|\n| fz-fix | `고쳐\\|버그` | `fix\\|v5\\.\\d\\|(a\\|b)c\\|(e\\|d)c\\|[(\\|]x` |\n"
                     "| fz-pass | `통과` | — |\n"
                     "## 구어체\n| 스킬 | 추가 |\n|---|---|\n| fz-fix | `안 돼` |\n## Confidence\n")


def _yaml_gap_cell(src: str):
    """임시 트리에 스킬 하나를 두고 `chk_4` 를 통째로 부른다 — True = 그 스킬(과 YAML 에만 있는 갈래)을 댄 위반 · False = 위반 0 · None = 다른 까닭의 위반."""
    head, _, items = src.partition("\n")
    name, flag, *opt = head.split()

    def doc(n, invocable, lines, close="---\n"):
        return f"---\nname: {n}\nuser-invocable: {invocable}\nmetadata:\n  intent-triggers:\n" + "".join(f"    {x}\n" for x in lines) + close
    tree = {f"skills/{name}/SKILL.md": doc(name, flag, items.split("\n"), "" if "unclosed" in opt else "---\n"),
            "modules/intent-registry.md": YAML_GAP_REGISTRY, "modules/pipelines.md": "",
            "tests/fixtures/routing/intent-corpus/cases.tsv": "버그\tfz-fix\t-\t-\n"}
    if "alone" not in opt:
        tree["skills/fz-pass/SKILL.md"] = doc("fz-pass", "true", ['- "통과"'])
    v, hits = _on_tree(tree, chk_4)
    if opt:                                              # 판정 불가 — 하한 미달(hits 0)이라 main 이 exit 2 로 끝낸다
        return hits == 0 and len(v) == 1 and "판정 불가" in v[0]
    return (any(f"skills/{name}/" in x and ("없는말" in x) == ("없는말" in src) for x in v) or None) if v else False


def way_cells() -> dict:
    """모듈 순환은 길을 적은 행으로만 풀린다(F-1415) — {셀 이름: 기대와 다른 것 또는 ""}. 셀마다 작은 트리의 위반 자리를 견준다."""
    import tempfile
    T = LAYER_ALLOW

    def doc(x):
        return "guides/g.md" if x == "G" else f"modules/{x}.md"

    def row(way, ends=None):   # "abca" → 그 길을 적은 행
        names = [doc(x) for x in way]
        a, b = map(doc, ends or way[:2])
        return f"{a}\t{b}\tkeep\t합성\t{'>'.join(names)}"

    def at(reads, *rows):   # "ab ba" = a 가 b 를, b 가 a 를 읽는다
        docs = {x: [] for e in reads.split() for x in e}
        for e in reads.split():
            docs[e[0]].append(f"`{doc(e[1])}` 를 읽는다\n")
        with tempfile.TemporaryDirectory() as td:
            for rel, body in {**{doc(x): "".join(b) for x, b in docs.items()}, T: "\n".join(["머리", *rows, ""])}.items():
                (Path(td) / rel).parent.mkdir(parents=True, exist_ok=True)
                (Path(td) / rel).write_text(body, encoding="utf-8")
            return sorted(m.split(": ")[0] for m in chk_N18(Path(td))[0])

    every = [x + y for x in "abcdefg" for y in "abcdefg" if x != y]
    listed = [row([n[len("modules/")] for n in p]) for p in cycles({(doc(x), doc(y)) for x, y in every})]
    a1, t2 = "modules/a.md:1", f"{T}:2"
    cells = {
        "f1415-path-row-allows": [(at("ab bc ca"), [a1]), (at("ab bc ca", row("abca")), [])],
        "f1415-shorter-loop-not-allowed": [(at("ab ba", row("abca")), [a1, t2])],
        "f1415-other-direction-not-allowed": [(at("ac cb ba", row("abca")), [a1, t2]),
                                              (at("ab ac ba bc ca cb", *map(row, ("aba", "aca", "bcb", "abca"))), ["modules/a.md:2"])],   # 양쪽으로 다 도는데 한쪽만 허용했다
        "f1415-shared-document-judged-apart": [(at("ab bc ca ad da", row("abca")), ["modules/a.md:2"])],
        "f1415-stale-path-row-fails": [(at("ab", row("aba")), [t2]), (at("ab bc ca", row("abca", "bc")), [a1, t2])],
        # 네 칸 행은 순환을 풀지 못하고, 모듈끼리가 아닌 행의 길은 그 행을 틀린 것으로 만든다
        "f1415-row-without-path-not-allowed": [(at("ab ba", row("aba").rsplit("\t", 1)[0]), [a1, t2]), (at("ab ba", row("aba") + "\t"), [a1, t2]),
                                               (at("aG", row("aG").rsplit("\t", 1)[0]), []), (at("aG", row("aG")), [t2])],
        "f1415-search-cap-is-not-a-pass": [(at(" ".join(every), *listed), [f"{T}:1"])],   # 찾은 순환은 모두 허용했다
    }
    return {name: "; ".join(f"{got} ≠ {want}" for got, want in pairs if got != want) for name, pairs in cells.items()}


def run_self_tests() -> list[str]:
    """실패 메시지 목록 반환 (빈 목록 = 전부 통과)."""
    fails = []
    for item, src, want, why in SELF_TESTS:
        if item == "N1":
            base_doc = {"$defs": {"severity": {"enum": ["critical", "major", "minor", "suggestion"]}}}
            if src == "REF_OK":
                enum, err = resolve_ref("gpt_base_issue_schema.json#/$defs/severity",
                                        base_doc, "gpt_base_issue_schema.json")
                got = err is None and enum == ["critical", "major", "minor", "suggestion"]
            elif src == "REF_WRONG_PATH":
                enum, err = resolve_ref("#/$defs/nope", base_doc, "gpt_base_issue_schema.json")
                got = enum is None and err is not None
            else:                                     # REF_WRONG_FILE
                enum, err = resolve_ref("other.json#/$defs/severity",
                                        base_doc, "gpt_base_issue_schema.json")
                got = enum is None and err is not None
        elif item == "3":
            got = _token_cell(src)
        elif item == "4":
            got = _yaml_gap_cell(src)
        elif item == "7":
            bad = "---\nname: a\ndescription: d\nmodel: opus\ntools: >-\n  Read, Grep\n---\n본문\n"
            ok = "---\nname: a\ndescription: d\nmodel: opus\ntools: Read, Grep\n---\n본문\n"
            noted = "---\nname: a\ndescription: d\nmodel: opus\ntools: Read, Grep\n# 주석 줄은 값이 아니다\n---\n본문\n"
            got = (_tools_off_key_line(bad), _tools_off_key_line(ok), _tools_off_key_line(noted)) == (True, False, False)
        elif item == "N13":
            if src == "TEMPLATE_FENCE":
                ls = "# T\n\n```yaml\n---\nname: x\nmemory: user\n---\n```\n".split("\n")
                got = any(MEMORY_FIELD.match(ls[i]) for i in _frontmatter_span(ls, template=True))
            elif src == "TEMPLATE_NO_FM":
                got = bool(_frontmatter_span("# T\n\n본문 memory: user\n".split("\n"), template=True))
            elif src == "SHARED_FM":
                import tempfile
                doc = '---\nname: "x"\ndescription: >-\n  설명\n  ---\ntools: Read  # 주석\n---\n본문\n'   # 들여 쓴 --- 는 접히는 값의 줄
                with tempfile.TemporaryDirectory() as td:
                    fp = Path(td, "a.md")
                    fp.write_text(doc, encoding="utf-8")
                    fm, _ = frontmatter(fp)
                got = (fm is not None and (fm.get("name"), fm.get("description"), fm.get("tools")) == ("x", ">- 설명 ---", "Read")
                       and list(_frontmatter_span(doc.split("\n"))) == [1, 2, 3, 4, 5])
            else:
                got = bool(MEMORY_FIELD.search(src))
        elif item == "N4":
            got = (bool(ERE_BAD.search(src)) and "\\|" in src) or n4_perl_escape(src)
        elif item == "N5":
            got = (">/dev/null 2>&1" in src) or ("> /dev/null 2>&1" in src)
        elif item == "N7":
            # 검사 형태 fixture는 TESTED, 할당 형태 fixture는 ASSIGN을 본다
            if src.startswith(("read ", "printf ", "for ")):
                got = bool(ASSIGN.match(src))
            else:
                got = bool(TESTED.search(src))
        elif item == "N8":
            if src == "COLLISION":
                a = gh_anchors("## Foo\n## Foo\n## Foo-1\n")
                got = sorted(a) == ["foo", "foo-1", "foo-1-1"]
            elif src == "FENCE_BACKTICK":
                a = gh_anchors("## Real\n```\n## Fake\n```\n")
                got = "fake" not in a and "real" in a
            elif src == "FENCE_TILDE":
                a = gh_anchors("## Real\n~~~\n## Fake\n~~~\n")
                got = "fake" not in a and "real" in a
            elif src == "FENCE_LONG":
                # 4-backtick 블록 안의 ``` 는 닫지 못하므로 그 뒤 heading도 fence 안이다
                a = gh_anchors("## Real\n````\n## Fake\n```\n## Also\n````\n")
                got = "fake" not in a and "also" not in a and "real" in a
            elif src == "SETEXT_PARA":
                got = sorted(gh_anchors("단락 텍스트\n---\n")) == ["단락-텍스트"]
            elif src == "SETEXT_LIST":
                # ⛔ GFM: setext 밑줄은 **단락**만 뒤따른다 — 리스트 뒤 `---` 는 thematic break
                got = gh_anchors("- 리스트\n---\n") == {}
            elif src == "SETEXT_QUOTE":
                got = gh_anchors("> 인용\n---\n") == {}
            elif src == "ATX_TRAILING_HASH":
                got = sorted(gh_anchors("## Foo ##\n")) == ["foo"]
            elif src == "FENCE_UNCLOSED":
                a = gh_anchors("## Real\n```\n## Fake\n")
                got = "fake" not in a and "real" in a
            elif src == "FENCE_INDENT":
                a = gh_anchors("## Real\n   ```\n   ## Fake\n   ```\n")
                got = "fake" not in a and "real" in a
            else:
                # slug 왕복: heading → slug
                expect = {"## A + B": "a--b", "## Plain Head": "plain-head"}[src]
                got = gh_slug(src[3:]) == expect
        elif item == "N6":
            # ⛔ chk_N6와 **동일 함수**를 호출한다 — fixture가 별도 로직을 검사하면 드리프트한다
            got = n6_ok(src, ".sh" if ("$" in src or src.startswith("echo ")) else ".py")
        elif item == "N14":
            # ⛔ chk_N14 와 **같은 술어**(n14_hits)와 같은 확장자 집합(N14_EXTS)을 쓴다
            sfx, body = ("." + src[:2], src[3:]) if src[:3] in ("py:", "js:", "md:") else (".sh", src)
            got = sfx in N14_EXTS and bool(n14_hits(body, sfx)[0])
        else:                                                     # pragma: no cover
            fails.append(f"#{item}: self-test 라우팅 미구현")
            continue
        if got != want:
            fails.append(f"#{item} 양성대조 실패 ({why}): {src!r} → 기대 {want}, 실제 {got}")
    return fails


# ⛔ #N9 — cross-file 섹션 앵커. 파일명이 **명시된** `§N` · `§ 제목`(SECTITLE)만 본다 (ITEMS 주석의 (a)/(b) 구분 참조).
SECREF = re.compile(r"`([A-Za-z0-9_./\-]+\.md)`\s*§([0-9]+(?:\.[0-9]+)*)")
# heading 앞머리의 번호 토큰: `## 5. fz…` → '5' · `### 1.2 Harness…` → '1.2'
# ⛔ `re.M` 필수 — 없으면 `^`가 문자열 시작으로만 해석돼 첫 줄만 보고, 앵커 집합이 비어
#    **검사 대상 전건이 FAIL** 한다 (구현 중 실측: 당시 순회 기준 142/142 오탐 — 현행 seen=149).
# ⛔ `§?` 필수 — fz 문서는 번호 heading 두 형식이 공존한다: `## 5.1 JSON Plan 실험`(번호만)과
#    `## §5.7 Workflow Tracing`(§ 접두, experiment-log.md). 후자를 놓치면 그 문서를 가리키는
#    참조 11건이 통째로 오탐이 된다 (구현 중 실측).
# ⛔ 구분자는 `.` `공백` `)` **셋만**이다. 실측(2026-08-20) 구분자 분포:
#      `.` 202 · 공백 59 · `-` 13 · `차` 7 · `)` 5 · `b` 4 · `가` 2 · 기타 4
#    `-`/`차`/`가`/`대`/`런`/`요`/`단`은 번호가 아니라 **낱말의 일부**다
#    (`2.5-Turn Protocol` · `1차 트리거` · `3가지 실행 모드` · `10대 원칙` · `6런타임책임`).
#    이들까지 허용하면 `## 3가지 실행 모드`가 §3 앵커로 등록돼 **없는 절이 해소된다** — 확장 금지.
#    `b`(`## 1b.` `## 3b.`)는 조치 불요: SECREF가 `§1b`에서 `1`만 캡처하고 `## 1.`이 공존한다.
HEADNUM = re.compile(r"^#{1,6}\s+§?\s*([0-9]+(?:\.[0-9]+)*)[.)\s]", re.M)


def chk_N10(root: Path | None = None):
    """structured-output strict 준수.

    OpenAI structured output 은 두 조건을 요구한다 — 모든 object 노드에
    `additionalProperties: false`, 그리고 `required` 가 `properties` 의 **전 키**를 포함.
    optional 필드는 nullable 타입(`["string","null"]`)으로 표현한다.

    ⛔ 하나라도 어기면 API 가 `invalid_json_schema` 400 을 낸다 — 스키마가 **로드조차
       되지 않는다.** 실측(2026-08-25): `gpt_gate_verdict_schema` 와
       `gpt_verification_schema` 가 이 상태였고, 후자는 `validate`(fz-review Phase 5.5)
       가 쓰는 스키마라 그 경로가 구조적으로 실행 불가였다. 파일이 존재하고 JSON 으로
       파싱되면 통과했으므로 어느 검사도 잡지 못했다.

    ⛔ **대상은 사용처가 정한다.** 파일명 목록(#N1 의 과거 결합)도, top-level
       `properties` 유무도 기준이 아니다.
       `gpt_base_issue_schema.json` 은 `$defs` 참조용이다. 실제 전달되는 것만 본다.

    ⛔ `type` 이 리스트인 객체도 대상이다. nullable 로 만들면 `"object"` →
       `["object","null"]` 이 되므로 `== "object"` 로 판정하면 **자기가 nullable 로
       만든 노드를 놓친다** (실측: `new_issues_found.items.properties.location`).
    """
    root = root or ROOT
    sd = root / "schemas"
    if not sd.is_dir():
        raise ParseError("schemas/ 디렉토리 부재")

    # 사용처 수집 — 마크다운·셸·JS 전체에서 스키마 인자를 찾는다
    used = set()
    pat = re.compile(r"(?:--output-schema|--schema)\s+[\"']?(?:[^\s\"']*/)?([a-z_]+\.json)")
    # ⛔ 배선처만 훑는다. 전 트리를 훑으면 `docs/releases/`·`CHANGELOG.md` 의 **산문**이
    #    배선으로 오인된다 — "`--schema schemas/foo.json` 이 깨져 있었다" 같은 문장 하나로
    #    은퇴한 스키마가 검사 대상에 편입된다. MIN_HITS 는 축소만 잡고 확대는 못 잡는다.
    WIRING_DIRS = ("modules", "skills", "scripts", "workflows", "agents", "gpt-skills")
    candidates = []
    for sub in WIRING_DIRS:
        base = root / sub
        if base.is_dir():
            candidates += [f for f in base.rglob("*") if f.is_file()]
    for f in candidates:
        if f.suffix not in (".md", ".sh", ".js", ".py"):
            continue
        if "/node_modules/" in str(f) or "/.git/" in str(f):
            continue
        try:
            body = read(f)
        except (OSError, UnicodeDecodeError):
            continue
        used.update(pat.findall(body))
    # ⛔ 레지스트리의 kinds.*.schema 도 사용처다 — 정문(scripts/gpt-call.sh)이 그 값을 --schema 로 넘긴다. 레시피 문자열이
    #    정문 호출로 바뀌면 위 grep 에서 사라지므로, 여기서 세지 않으면 그 스키마가 strict 검사에서 조용히 빠진다(XE-12)
    reg = root / "scripts" / "gpt-kinds.json"
    if reg.is_file():
        try:
            kinds = json.loads(read(reg)).get("kinds") or {}
        except ValueError as e:
            raise ParseError(f"scripts/gpt-kinds.json 판독 실패: {e}")
        used.update(Path(k["schema"]).name for k in kinds.values() if isinstance(k, dict) and isinstance(k.get("schema"), str))

    def is_object(node) -> bool:
        ty = node.get("type")
        return ty == "object" or (isinstance(ty, list) and "object" in ty)

    v, seen, skipped = [], 0, []
    for f in sorted(sd.glob("*.json")):
        if f.name not in used:
            skipped.append(f.name)
            continue
        try:
            doc = json.loads(read(f))
        except json.JSONDecodeError as e:
            raise ParseError(f"{f.name} JSON 파싱 실패: {e}")

        def walk(node, path="$"):
            nonlocal seen
            if isinstance(node, dict):
                if is_object(node) and isinstance(node.get("properties"), dict):
                    seen += 1
                    if node.get("additionalProperties") is not False:
                        v.append(f"schemas/{f.name} {path}: additionalProperties 가 false 가 아니다 "
                                 f"({node.get('additionalProperties')!r}) — strict 모드 거부")
                    gap = sorted(set(node["properties"]) - set(node.get("required") or []))
                    if gap:
                        v.append(f"schemas/{f.name} {path}: required 에 없는 properties {gap} — "
                                 "optional 은 nullable 타입 + required 로 표현한다")
                for k, val in node.items():
                    walk(val, f"{path}.{k}")
            elif isinstance(node, list):
                for i, val in enumerate(node):
                    walk(val, f"{path}[{i}]")
        walk(doc)

    # ⛔ 반환 계약은 `(violations, hits:int)` 다 — 형제 검사 전부 그렇고 main 이 hits 를
    #    MIN_HITS 와 **수치 비교**한다. 문자열을 넣으면 TypeError 로 exit 2 가 된다(실측).
    #    미배선 정보는 위반이 아니므로 stderr 로 따로 알린다.
    if skipped:
        print(f"   ℹ️  #N10 배선 없어 미검사: {', '.join(skipped)}", file=sys.stderr)
    return v, seen


# ⛔ 경량 경로 **식별**은 추측하지 않는다. 실측으로 두 형태만 인정한다:
#   (a) `### light 모드` / `## light 모드` 섹션 — fz-code·fz-plan·fz-review·fz-modernize
#   (b) 실행 절차를 `*-tiers.md` 모듈로 위임 — fz-peer-review
# ⛔ 단순히 "Tier" 를 **언급**하는 것은 경로가 아니다. 실측 오탐 2건:
#   `code-auditor` "Tier 1 — 필수(위반 시 반드시 지적)" = 심각도 등급
#   `fz-gpt` "Tier 1(CLAUDE.md 테이블) → Tier 2" = 디스커버리 등급
# ⛔ 헤딩만 보면 미탐이 난다 — `fz-modernize` 는 `- **light 모드 (40차)**:` 불릿로 적는다
#    (`## Boundaries` 안). 헤딩·볼드 라벨 둘 다 인정한다.
LIGHT_SECTION = re.compile(r"^#{2,3} +줄인 절차|^\s*[-*] +\*\*줄인 절차", re.M)
TIERS_DELEGATE = re.compile(r"modules/([a-z0-9-]*tiers)\.md")
# 선언 형식은 **관례를 따른다** — 형제 4스킬이 이미 쓰는 문구다. 새 마커를 발명하지 않는다.
LIGHT_CONTRACT = re.compile(r"생략 불가")


def light_path_of(text: str) -> tuple[bool, str | None]:
    """(경량 경로 보유 여부, 위임 모듈 상대경로 또는 None)"""
    delegated = TIERS_DELEGATE.search(text)
    if delegated:
        return True, f"modules/{delegated.group(1)}.md"
    return bool(LIGHT_SECTION.search(text)), None


def chk_N11(root: Path | None = None):
    base = root or ROOT
    v, seen = [], 0
    for rel, p in walk_files(".md", root=root):
        if not (rel.startswith("skills/") and rel.endswith("SKILL.md")):
            continue
        text = read(p)
        has_light, delegate = light_path_of(text)
        if not has_light:
            continue
        seen += 1
        # 위임이 있으면 **위임 대상**이 선언을 져야 한다. SKILL.md 만으로는 부족하다 —
        # Lead 가 위임 절차를 따를 때 SKILL.md 의 그 줄에 도달하지 않는다.
        target_rel = delegate or rel
        target_text = read(base / target_rel) if delegate else text
        if not LIGHT_CONTRACT.search(target_text):
            where = f"{target_rel} (위임 대상)" if delegate else rel
            v.append(f"{rel}: 경량 경로를 갖는데 검증 계약 선언이 없다 → {where}"
                     f" 에 `…는 경량 경로에서도 생략 불가` 1줄")
    return v, seen


def chk_N9(root: Path | None = None):
    base = root or ROOT
    existing = {rel for rel, _ in walk_files(root=root)}
    by_name = defaultdict(list)
    for r in existing:
        by_name[Path(r).name].append(r)
    anchors: dict[str, tuple[set[str], set[str]]] = {}

    def doc(raw: str, rel: str) -> str | None:
        """참조가 가리키는 문서 — 저장소 루트 · 그 스킬 폴더 · 적은 문서의 폴더 순, 다 없으면 이름이 트리에 하나뿐인 것. 정하지 못하면 None(경로가 깨졌으면 #6 이 든다)."""
        raw, parts, same = raw.removeprefix("./"), rel.split("/"), by_name.get(Path(raw).name, [])
        skill = f"{parts[0]}/{parts[1]}/" if len(parts) > 2 and parts[0] in ("skills", "gpt-skills") else ""
        cands = (raw, skill + raw, os.path.normpath(os.path.join(os.path.dirname(rel), raw)), *(same if len(same) == 1 else ()))
        return next((c for c in cands if c in existing), None)

    v, seen = [], 0
    for rel, p in walk_files(".md", root=root):
        if rel == "CHANGELOG.md":
            continue
        for i, line in enumerate(read(p).split("\n"), 1):
            for pat in (SECREF, SECTITLE):
                for m in pat.finditer(line):
                    target = doc(m.group(1), rel)
                    if target is None:
                        continue
                    seen += 1
                    if target not in anchors:
                        txt = read(base / target)
                        anchors[target] = {m2.group(1) for h in iter_headings(txt, h1=True) if (m2 := HEADNUM.match(f"# {h} "))}, sec_names(txt)
                    nums, names = anchors[target]
                    if pat is SECREF and m.group(2) not in nums:
                        v.append(f"{rel}:{i}: → `{target}` §{m.group(2)} — 대상 문서에 해당 번호 heading 부재")
                    elif pat is SECTITLE and not sec_found(line[m.end():], names):
                        v.append(f"{rel}:{i}: → `{target}` § {_SEC_CHUNK.split(line[m.end():])[0].strip()[:40]} — 그 제목의 절이 없다")
    return v, seen


# ─────────────────────────────────────────────────────────────────────────────
# #N14 빈 mktemp 치환 cd (F-355)
#
# ⛔ 신설 근거: `X="$(cd "$(mktemp -d)" && pwd -P)"` 꼴은 mktemp 가 실패하면 안쪽 치환이 빈 문자열이 되고
#    bash 3.2 의 `cd ""` 가 성공해 X 가 **현재 폴더**가 된다 — 정리 단계(`rm -rf "$X"` · trap)가 그 폴더를
#    지웠다(따옴표가 없으면 인자 없는 `cd` 라 HOME 으로 간다). v4.42.0(db7c411 · 4fba0db)이 복사로 퍼진
#    4곳을 고쳤으나 같은 꼴을 막는 검사가 없었다(F-355 '남은 구멍').
# 범위: 실행 코드 `.sh`·`.py`·`.js`. 주석과 `.sh` 의 **따옴표 구분자** heredoc 본문(`<<'EOF'` · `<<"EOF"` · `<<\EOF`)은
#    뺀다 — 고친 자리의 설명 주석과 fixture 의 BAD 예시가 그곳에 산다. ⛔ 따옴표 없는 `<<EOF` · `<<-EOF` 본문은 코드로
#    본다 — 생성하는 셸이 그 자리에서 `$(…)` 를 실행하므로 mktemp 실패 시 현재 폴더 경로가 생성물에 박힌다.
#    `.md`(모듈·레지스트리 INDEX 의 BAD 예시)는 보지 않는다.
# ⛔ heredoc 은 **종결자 줄을 찾았을 때만** 건너뛴다. N6 의 '첫 `<<` 뒤 전부 버림' 은 앵커를 찾는 N6 에는
#    안전 방향이지만 위험 꼴을 찾는 이 검사에서는 미탐 방향이다. `<<<` here-string 은 heredoc 이 아니다.
# 안전 꼴(음성): 결과를 따로 받아 실패를 멈춘다 — `d="$(mktemp -d)" || exit 1` 뒤 `cd "${d:?}"`.
# ⛔ 범위 외(미탐): 확인 없이 받은 변수로 cd 하는 두 줄 꼴 · 줄 이음(`\`)으로 나뉜 cd · 인터프리터에 먹이는
#    **따옴표** heredoc(`python3 - <<'PY'` · `bash <<'EOF'`) 본문 · 큰따옴표 안에서 이스케이프된 `\$(`(`eval "cd \"\$(…)\""`)
#    · `${T:-$(mktemp -d)}` 같은 기본값 확장 · 중첩 치환(`$(dirname "$(mktemp)")`) · `\cd` · 따옴표 안 ` #` 뒤의 코드 ·
#    확장자 없는 스크립트. 오탐 가능(눈에 보이는 실패): .sh 문자열 속 설명 · 한 줄 here-string · 한 줄에 여러 heredoc.
# ─────────────────────────────────────────────────────────────────────────────
N14_EXTS = (".sh", ".py", ".js")
# cd/pushd 바로 앞 경계 — 줄 시작 · 공백 · 셸 구분자 · 치환 여는 괄호 · 따옴표(.py/.js 셸 문자열)
_N14_LEAD = r"(?:^|[\s;&|(`'\"{!])"
N14_CD = re.compile(_N14_LEAD + r"(?:cd|pushd)\s")
N14_BAD = re.compile(_N14_LEAD + r"(?:cd|pushd)\s+(?:-[A-Za-z]+\s+)*(?:--\s+)?\\?[\"']?(?:\$\(|`)[^()`]*?\bmktemp\b")
N14_COMMENT = {".sh": re.compile(r"(^|\s)#.*$"), ".py": re.compile(r"(^|\s)#.*$"),
               ".js": re.compile(r"(^|\s)//.*$")}
N14_HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)\s*(?:'([^']+)'|\"([^\"]+)\"|(\\)?([A-Za-z_][A-Za-z0-9_]*))")


def n14_code_lines(txt: str, suffix: str) -> list[tuple[int, str]]:
    """(줄 번호, 주석을 뗀 코드). `.sh` 는 종결자가 있는 **따옴표 구분자** heredoc 본문만 건너뛴다(따옴표 없는 본문은 코드)."""
    lines, strip = txt.split("\n"), N14_COMMENT.get(suffix)
    out, i = [], 0
    while i < len(lines):
        code = strip.sub(r"\1", lines[i]) if strip else lines[i]
        out.append((i + 1, code))
        m = N14_HEREDOC.search(code) if suffix == ".sh" else None
        if m:
            word, dash = m.group(2) or m.group(3) or m.group(5), m.group(1) == "-"
            quoted = bool(m.group(2) or m.group(3) or m.group(4))
            end = next((j for j in range(i + 1, len(lines))
                        if (lines[j].lstrip("\t") if dash else lines[j]) == word), None)
            if quoted and end is not None:
                i = end + 1          # 본문과 종결자 줄은 데이터다
                continue
        i += 1
    return out


def n14_hits(txt: str, suffix: str) -> tuple[list[int], int]:
    """(위반 줄 번호, `cd`/`pushd` 코드 줄 수). ⛔ chk_N14 와 self-test 가 **같은 함수**를 쓴다."""
    bad, seen = [], 0
    for n, code in n14_code_lines(txt, suffix):
        if N14_CD.search(code):
            seen += 1
            if N14_BAD.search(code):
                bad.append(n)
    return bad, seen


def chk_N14(root: Path | None = None):
    self_rel = Path(__file__).resolve().relative_to(ROOT).as_posix()
    v, seen = [], 0
    for rel, p in walk_files(*N14_EXTS, root=root):
        if rel == self_rel:
            continue          # ⛔ 자기 참조 제외 — 정규식·self-test·통합 fixture 문자열이 대상 꼴을 담는다
        bad, n = n14_hits(read(p), p.suffix)
        seen += n
        v += [f"{rel}:{i}: `cd`/`pushd` 인자가 `$(mktemp …)` 치환 — mktemp 가 실패하면 빈 인자로 cd 가 "
              f"성공해(bash 3.2 `cd \"\"`) 현재 폴더가 임시 폴더가 되고 정리가 그 폴더를 지운다 → 결과를 "
              f"따로 받아 실패를 멈춘다: `d=\"$(mktemp -d)\" || exit 1` 뒤 `cd \"${{d:?}}\"` (F-355)"
              for i in bad]
    return v, seen


def chk_N16(root: Path | None = None):
    import warnings
    base, v, other, seen = root or ROOT, [], [], 0
    for p in sorted([*(base / "scripts").glob("*.py"), *base.glob("mods/*/hooks/*.py")]):
        seen += 1
        rel = p.relative_to(base).as_posix()
        with warnings.catch_warnings(record=True) as got:
            warnings.simplefilter("always")
            try:
                compile(read(p), rel, "exec", dont_inherit=True)
            except SyntaxError as e:
                v.append(f"{rel}:{e.lineno}: 컴파일 실패 — {e.msg}")
        # 3.12 앞 판은 같은 경고를 DeprecationWarning 으로 낸다
        for w in got:
            if issubclass(w.category, (SyntaxWarning, DeprecationWarning)):
                (v if "escape" in str(w.message) else other).append(f"{rel}:{w.lineno}: {w.category.__name__} — {w.message}")
    if other and root is None:   # 새 파이썬이 더한 다른 문법 경고 — 이 항목의 위반은 아니다
        print("   ℹ️  #N16 이스케이프가 아닌 컴파일 경고: " + " · ".join(other), file=sys.stderr)
    return v, seen


# 자기 위치의 부모 트리에서 본문 폴더를 훑는 스크립트 = 검사 대상이 '그 스크립트가 놓인 트리' 다. 자산 하나를 읽는 데만 쓰는 스크립트(스키마 ·
#   표)는 어느 판에서 불러도 답이 같아 세지 않는다. 그 호출이 `--root` 를 넘기면 대상을 정한 것이라 뺀다(스크립트가 받기만 하는 것은 근거가 아니다)
_TREE_DIRS = r"(?:skills|guides|modules|agents|workflows|docs|mods)"
_SELF_PY = re.compile(r"^([A-Za-z_]\w*)\s*=\s*Path\(__file__\)\.resolve\(\)\.parent(?:\.parent|s\[1\])\b", re.M)
_SELF_SH = re.compile(r'^\s*([A-Za-z_]\w*)="\$\(cd "[^\n]*/\.\."?[^\n]*pwd', re.M)
LOADED_CALL = re.compile(r"(?:\$\{?FZ_PLUGIN_ROOT\}?\"?|\{플러그인 루트\})/scripts/([A-Za-z0-9_.\-]+\.(?:py|sh))")


def checks_own_tree(txt: str, suffix: str) -> bool:
    if suffix == ".py":
        return any(
            re.search(rf"\b{v}\s*/\s*[\"']{_TREE_DIRS}[\"']\s*\)\.(?:r?glob|iterdir)\(|os\.walk\({v}\b", txt) for v in set(_SELF_PY.findall(txt)))
    return any(re.search(rf"\$\{{?{v}\}}?\"?/{_TREE_DIRS}/[^\s\"']*\*", txt) for v in set(_SELF_SH.findall(txt)))


def chk_N17(root: Path | None = None):
    base, v, seen = root or ROOT, [], 0
    own = {p.name for p in (base / "scripts").glob("*") if p.suffix in (".py", ".sh") and checks_own_tree(read(p), p.suffix)}
    for rel, p in walk_files(".md", root=root):
        lines = read(p).split("\n")
        for i, line in enumerate(lines, 1):
            for m in LOADED_CALL.finditer(line):
                seen += 1
                rest, j = line[m.end():], i
                while rest.endswith("\\") and j < len(lines):   # 이어진 줄은 같은 명령이다
                    rest, j = rest[:-1] + lines[j], j + 1
                if m.group(1) in own and "--root" not in re.split(r"[`#|;·]|&&", rest)[0]:   # 그 명령의 인자만 본다 — 뒤 산문 속 글자는 인자가 아니다
                    v.append(f"{rel}:{i}: `{m.group(1)}` 는 자기가 놓인 트리를 검사한다 — 고치는 트리의 루트에서 `scripts/{m.group(1)}` 로 부른다")
    return v, seen


# 층 — 위에서 아래로만 가리킨다(`docs/architecture.md` § 층). 경로 꼴만 센다: 이름만 적은 참조는 어느 층의 것인지 정적으로 풀 수 없다
# 낱말 경계는 ASCII 다 — 유니코드 `\w` 는 한글을 포함해 `…/SKILL.md를` 의 조사까지 경로로 읽는다
LAYER_ALLOW = "tests/fixtures/docs/layer-allow.tsv"
LAYER_KINDS = ("keep", "debt")
CYCLE_CAP = 200   # ponytail: 순환 찾기를 멈추는 수 — 닿으면 판정하지 못했다고 위반을 낸다
LAYER_UP = {   # 아래 층의 파일 → 위 층으로 가는 경로 꼴. mods 는 하위 플러그인 폴더까지만 본다
    "modules": ((".md",), re.compile(r"(?<![\w-])(skills/[\w-]+/[\w./-]*\w|guides/[\w.-]*\w|mods/[\w-]+)", re.A)),
    "skills": ((".md",), re.compile(r"(?<![\w-])(guides/[\w.-]*\w|mods/[\w-]+)", re.A)),
    "scripts": ((".py", ".sh"), re.compile(r"(?<![\w-])(skills/[\w-]+/scripts/[\w./-]*\w|mods/[\w-]+)", re.A)),
}


def joined(line: str) -> str:
    """조각으로 적은 경로를 잇는다 — `"skills", "x"` · `/ "skills" / "x"`."""
    return re.sub(r"""["']\s*[,/]\s*["']""", "/", line)


def layer_pairs(base: Path):
    """({(파일, 대상): 첫 줄 번호}, 본 참조 줄 수) — 아래 층이 위 층을 가리키는 쌍. 트리에 있는 대상만."""
    pairs, seen = {}, 0
    for top, (exts, up) in LAYER_UP.items():
        for rel, p in walk_files(*exts, root=base):
            if not rel.startswith(top + "/"):
                continue
            for i, line in enumerate(read(p).split("\n"), 1):
                if top == "scripts":
                    line = joined(line)
                hit = {m.group(1) for m in up.finditer(line) if (base / m.group(1)).exists()}
                seen += len(hit)
                for to in hit:
                    pairs.setdefault((rel, to), i)
    return pairs, seen


# 언어 팩 — 팩의 파일을 경로로 적는 곳은 표 하나와 팩 자신, 이력 문서와 시험뿐이다. 글롭(`domains/*/`) · 자리표시자(`<언어>`)는 맞지 않는다.
#   `modules/` 를 뺀 꼴과 코드가 조각으로 이은 꼴도 같은 경로다
PACK_PATH = re.compile(r"(?<![\w-])(?:modules/)?(domains/([\w-]+)/[\w./-]*\w)", re.A)
PACK_OK = {"modules/stack-skill.md", "modules/promotion-ledger.md", "experiment-log.md", "CHANGELOG.md"}
PACK_OK_DIRS = ("docs/releases/", "docs/rationale/", "tests/")


def pack_direct(base: Path) -> list:
    """언어 팩의 파일을 표를 거치지 않고 경로로 적은 줄 — [(파일, 줄 번호, 경로)]. 트리에 있는 대상만."""
    out = []
    for rel, p in walk_files(".md", ".py", ".sh", ".js", root=base):
        if rel not in PACK_OK and not rel.startswith(PACK_OK_DIRS):
            out += [(rel, i, m.group(0)) for i, line in enumerate(read(p).split("\n"), 1) for m in PACK_PATH.finditer(line if p.suffix == ".md" else joined(line))
                    if not rel.startswith(f"modules/domains/{m.group(2)}/") and (base / "modules" / m.group(1)).exists()]
    return out


MD_REF = re.compile(r"(?<![\w./-])(?:[\w.-]+/)*[\w-]+\.md", re.A)
CITED_AS = re.compile(r"정본: `?$|소비자:(?:(?!\. | — ).)*$")   # 언급 앞의 글 — `정본: <경로> § <절>` 이거나 `소비자:` 로 연 목록 안이다


def module_reads(base: Path) -> dict:
    """모듈이 다른 모듈을 읽으라고 대는 간선 — {(파일, 대상): 첫 줄 번호}. 한 줄에 여럿이면 언급마다 따로 본다.

    출처로만 대는 꼴 둘(`정본: <경로> § <절>` · `소비자: …`)과 울타리 안의 예시는 세지 않는다.
    이름만 적었는데 같은 이름의 모듈이 둘 이상이면 어느 것인지 알 수 없어 세지 않는다.
    """
    docs = {rel: p for rel, p in walk_files(".md", root=base) if rel.startswith("modules/")}
    out = {}
    for rel, p in docs.items():
        for i, line in fz_readers.unfenced_lines(read(p)):
            for m in MD_REF.finditer(line):
                same = [d for d in docs if d == m[0] or ("/" not in m[0] and d.endswith("/" + m[0]))]
                how = CITED_AS.search(line[:m.start()])
                cited = how and (how[0].startswith("소비자:") or re.match(r"`? §", line[m.end():]))
                if len(same) == 1 and same[0] != rel and not cited:
                    out.setdefault((rel, same[0]), i)
    return out


def way_back(edges, a: str, b: str) -> list:
    """간선 a → b 를 지나 a 로 돌아오는 가장 짧은 길 [a, b, …, a]. 없으면 빈 목록."""
    prev, todo = {b: None}, [b]
    for n in todo:
        if n == a:
            path = [a]
            while prev[n]:
                n = prev[n]
                path.insert(0, n)
            return [a, *path]
        for x, y in edges:
            if x == n and y not in prev:
                prev[y] = n
                todo.append(y)
    return []


def cycles(edges) -> list:
    """서로 다른 순환 [a, …, a] — 짧은 것부터, 순환마다 이름이 가장 앞선 문서에서 시작한다. edges 는 순환에 든 간선만 준다(순환이 없으면 걷지 않는다).
    CYCLE_CAP 개를 찾으면 멈춘다 — 그만큼 나왔으면 전부가 아니다."""
    out, nxt = [], {}
    for a, b in sorted(edges):
        nxt.setdefault(a, []).append(b)

    def walk(path):
        for n in nxt[path[-1]]:
            if n == path[0]:
                out.append([*path, n])
            elif n > path[0] and n not in path and len(out) < CYCLE_CAP:
                walk([*path, n])
    for a in sorted(nxt):
        walk([a])
    return sorted(out, key=len)


def chk_N18(root: Path | None = None):
    base, v = root or ROOT, []
    pairs, seen = layer_pairs(base)
    reads = module_reads(base)
    loops = {e: i for e, i in reads.items() if way_back(reads, *e)}
    table, allow, kept, told = base / LAYER_ALLOW, set(), set(), set()
    found = {">".join(p): p for p in cycles(loops)}   # 같은 순환은 늘 같은 글자다
    if len(found) >= CYCLE_CAP:
        v.append(f"{LAYER_ALLOW}:1: 판정하지 못했다 — 모듈이 서로 읽는 순환이 {CYCLE_CAP}개를 넘어 다 찾지 않았다. 순환을 줄이고 다시 잰다")
    for i, line in enumerate(read(table).split("\n") if table.is_file() else [], 1):
        if i == 1 or not line.strip():   # 첫 줄 = 열 이름
            continue
        col = line.split("\t")
        way = col.pop() if len(col) == 5 else ""
        if len(col) != 4 or col[2] not in LAYER_KINDS or not col[3].strip():
            v.append(f"{LAYER_ALLOW}:{i}: 행이 `from · to · kind({' | '.join(LAYER_KINDS)}) · 사유 [· path]` 꼴이 아니다")
            continue
        allow.add((col[0], col[1]))
        if way in found and way.startswith(f"{col[0]}>{col[1]}>"):   # 모듈끼리의 행은 길의 글자가 같은 순환 하나만 푼다 — 다른 줄이 바뀌어도 새 순환으로 옮겨 가지 않는다
            kept.add(way)
        elif way or (col[0], col[1]) not in pairs:
            v.append(f"{LAYER_ALLOW}:{i}: 트리에 없는 쌍이나 순환 — {col[0]} 이 {col[1]} 을 더 가리키지 않거나, path 칸이 지금 도는 순환의 길과 글자가 다르다(이름이 가장 앞선 문서에서 시작하고 from · to 가 그 첫 두 문서다). 행을 고치거나 지운다")
    for way, path in found.items():
        if way not in kept and not told & set(path):   # 겹치는 순환은 하나를 풀고 다시 재면 나온다
            told |= set(path)
            steps = " → ".join(f"{x}:{loops[x, y]}" for x, y in zip(path, path[1:]))
            v.append(f"{path[0]}:{loops[path[0], path[1]]}: 모듈이 서로 읽는 순환 — {steps} → {path[-1]}. 따르려고 지금 열어야 하는 줄이 아니면 `정본: <경로> § <절>` 이나 `소비자:` 로 적는다. 서로 열어야 하면 {LAYER_ALLOW} 에 path 칸이 `{way}` 인 keep 행을 더한다")
    v += [f"{rel}:{i}: 위 층 `{to}` 를 가리킨다 — 필요한 내용을 아래로 내리거나, 남길 까닭이 있으면 {LAYER_ALLOW} 에 행을 더한다"
          for (rel, to), i in sorted(pairs.items()) if (rel, to) not in allow]
    v += [f"{rel}:{i}: 언어 팩의 `{to}` 를 직접 가리킨다 — `modules/stack-skill.md` § 언어 팩 표의 역할 이름으로 가리킨다" for rel, i, to in pack_direct(base)]
    return v, seen


CHECKS = {
    "1": chk_1, "3": chk_3, "4": chk_4, "5": chk_5, "6": chk_6, "7": chk_7,
    "12": chk_12, "14": chk_14, "16": chk_16, "N12": chk_N12,
    "N1": chk_N1, "N2": chk_N2, "N3": chk_N3, "N4": chk_N4, "N5": chk_N5, "N6": chk_N6,
    "N7": chk_N7, "N8": chk_N8, "N9": chk_N9, "N10": chk_N10,
    "N11": chk_N11, "N13": chk_N13, "N14": chk_N14, "N15": chk_N15,
    "N16": chk_N16, "N17": chk_N17, "N18": chk_N18,
}


def check_registry_invariants() -> list[str]:
    """레지스트리 자체의 구조 불변식. ⛔ 위반은 configuration error(exit 2)다.

    신설 근거(2026-08-09 ISSUE-002): 등재만 하고 검사되지 않는 항목이 조용히 존재할 수 있었다.
    """
    v = []
    id_list = [i for i, _, _, _ in ITEMS]
    ids = set(id_list)
    # ⛔ 중복 id — set 으로 접으면 놓친다 (3라운드 감사 ISSUE-008)
    seen_once: set[str] = set()
    for i in id_list:
        if i in seen_once:
            v.append(f"ITEMS에 중복 id '{i}' — 뒤 항목이 앞 항목을 가린다")
        seen_once.add(i)
    for k in CHECKS:
        if k not in ids:
            v.append(f"CHECKS['{k}'] 가 ITEMS에 없다 — 레지스트리 불일치")
        elif k not in DET:
            # ⛔ SKIP 판정자에 구현이 있으면 "판정하지 않는다"는 선언과 모순된다
            v.append(f"CHECKS['{k}'] 는 구현이 있는데 판정자가 DETERMINISTIC 이 아니다 — SKIP 선언과 모순")
    for i in sorted(DET):
        if i not in CHECKS:
            v.append(f"#{i} 는 DETERMINISTIC인데 CHECKS 구현이 없다")
        if i not in MIN_HITS:
            v.append(f"#{i} 는 DETERMINISTIC인데 MIN_HITS 선언이 없다 (순회 회귀 무방비)")
    for i in MIN_HITS:
        if i not in DET:
            v.append(f"MIN_HITS['{i}'] 가 DETERMINISTIC 항목이 아니다")
        # ⛔ 4R ISSUE-010: 0·음수는 존재 검사를 통과하면서 하한을 **무력화**한다
        if not isinstance(MIN_HITS[i], int) or MIN_HITS[i] < 1:
            v.append(f"MIN_HITS['{i}'] = {MIN_HITS[i]!r} — 1 이상의 정수여야 한다 (하한 무력화 방지)")
    # ⛔ 4R ISSUE-010: `kind` 오타(예: "DETERMINSTIC")는 DET 집합에서 빠져 **조용히 SKIP** 된다
    for i, kind, _, _ in ITEMS:
        if kind not in ("DETERMINISTIC", "THRESHOLD", "SEMANTIC"):
            v.append(f"#{i}: 알 수 없는 판정자 '{kind}' — 오타면 조용히 SKIP 된다")
    return v


def cmd_list() -> int:
    print("=" * 78)
    print("fz 계약 lint — 검사 항목 (본 스크립트가 SSOT)")
    print("=" * 78)
    for i, kind, target, desc in ITEMS:
        mark = {"DETERMINISTIC": "✅", "THRESHOLD": "⏸", "SEMANTIC": "👤"}[kind]
        print(f"{mark} #{i:<3s} [{kind:13s}] {target:8s} {desc}")
    d = sum(1 for _, k, _, _ in ITEMS if k == "DETERMINISTIC")
    t = sum(1 for _, k, _, _ in ITEMS if k == "THRESHOLD")
    s = sum(1 for _, k, _, _ in ITEMS if k == "SEMANTIC")
    print()
    print(f"총 {len(ITEMS)}항목 — DETERMINISTIC {d} / THRESHOLD {t}(SKIP) / SEMANTIC {s}(SKIP)")
    print("⏸ THRESHOLD = 임계/문법을 정하면 DETERMINISTIC 승격  ·  👤 SEMANTIC = 사람/모델 판정")
    print()
    print("exit: 0=위반 없음 · 1=위반 있음 · 2=configuration/parse error(⛔ PASS·SKIP 아님)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="fz 플러그인 계약 lint")
    ap.add_argument("--list", action="store_true", help="검사 항목 + 판정자 출력 (SSOT)")
    ap.add_argument("--only", help="쉼표 구분 항목 id만 실행 (예: 14,N4)")
    ap.add_argument("--self-test", action="store_true", help="양성 대조만 실행하고 종료")
    ap.add_argument("--agents-root", help="agents/ 대신 검사할 폴더(음성 대조용 사본)")
    a = ap.parse_args()
    if a.agents_root:
        global AGENTS
        AGENTS = sorted(Path(a.agents_root).glob("*.md"))

    if a.list:
        return cmd_list()

    if not (ROOT / "guides").is_dir() or not (ROOT / "skills").is_dir():
        print(f"⛔ 플러그인 루트 해석 실패: {ROOT}", file=sys.stderr)
        return 2

    # ⛔ 양성 대조를 **항상** 선행한다 (Negative-Result Gate 요소1의 실체).
    #    `hits`는 *본 후보 수*라 패턴이 고장나도 0이 아니다 — 실제로 #15가 `head -n 5`를
    #    놓친 채 `OK [검사 대상 13]`을 냈다 (ISSUE-001·003). fixture 실패는 configuration error다.
    inv_fail = check_registry_invariants()
    if inv_fail:
        print("⛔ 레지스트리 구조 불변식 위반 (configuration error)", file=sys.stderr)
        for m in inv_fail:
            print(f"   {m}", file=sys.stderr)
        return 2

    it_fail = run_integration_tests()
    if it_fail:
        print("⛔ 통합 fixture 실패 — 검사기의 순회·수집이 고장났다", file=sys.stderr)
        for m in it_fail:
            print(f"   {m}", file=sys.stderr)
        return 2

    way = way_cells()
    st_fail = run_self_tests() + [f"{name}: {why}" for name, why in way.items() if why]
    if st_fail:
        print("⛔ 양성 대조 실패 — 검사기가 고장났다 (결과를 '위반 0건'으로 읽지 말 것)", file=sys.stderr)
        for m in st_fail:
            print(f"   {m}", file=sys.stderr)
        return 2
    if a.self_test:
        if os.environ.get("FZ_SELFTEST_LIST"):   # 통과한 셀 이름 — 여기 왔으면 전부 통과다
            for item, _, _, why in SELF_TESTS:
                print(f"  ok   #{item} {why}")
            for item, locs in INTEG_EXPECT.items():
                print(f"  ok   통합 #{item} {len(locs)}곳 {INTEG_WHY.get(item, '')}".rstrip())
            print("\n".join(f"  ok   {name}" for name in way))
        print(f"양성 대조 {SELF_TEST_COUNT}건 + 통합 fixture {len(INTEG_EXPECT)}검사({sum(len(x) for x in INTEG_EXPECT.values())} 위치) 전부 통과")
        return 0

    only = {x.strip() for x in a.only.split(",")} if a.only else None
    if only:
        # ⛔ 오타 하나로 enforcement 전체가 조용히 무력해지던 결함 차단 (ISSUE-002):
        #    이전에는 `--only DOES_NOT_EXIST`가 검사 0개를 돌리고 "위반 0건" exit 0을 냈다.
        unknown = sorted(only - {i for i, _, _, _ in ITEMS})
        if unknown:
            print(f"⛔ 알 수 없는 --only 항목 id: {unknown} — `--list`로 확인", file=sys.stderr)
            return 2
        if not (only & DET):
            print(f"⛔ --only {sorted(only)}에 DETERMINISTIC 항목이 없다 — 검사 대상 0", file=sys.stderr)
            return 2

    violations, skipped, under_floor = [], [], []
    print("=" * 78)
    print(f"fz 계약 lint — root {ROOT}")
    print("=" * 78)

    for i, kind, target, desc in ITEMS:
        if only and i not in only:
            continue
        if kind != "DETERMINISTIC":
            skipped.append((i, kind, desc))
            continue
        try:
            v, hits = CHECKS[i]()
        except ParseError as e:
            print(f"⛔ #{i} configuration/parse error: {e}", file=sys.stderr)
            return 2
        except Exception as e:                                  # noqa: BLE001 — 검사 구현의 예상 밖 예외는 판정 불가(2)다 · 위반(1)으로 읽히지 않게
            print(f"⛔ #{i} 예상 외 오류({type(e).__name__}): {e}", file=sys.stderr)
            return 2
        # ⛔ Negative-Result Gate 요소1 — 후보 수가 하한 미달이면 **순회·수집이 고장난 것**으로 본다
        floor = MIN_HITS.get(i)
        if floor is not None and hits < floor:
            under_floor.append((i, hits, floor))
        status = "OK  " if not v else f"FAIL({len(v)})"
        print(f"{status} #{i:<3s} {desc[:56]:<56s} [검사 대상 {hits}]")
        violations += [(i, x) for x in v]

    print()
    if skipped:
        print("── SKIP (스크립트 판정 대상 아님 — ⛔ PASS 아님)")
        for i, kind, desc in skipped:
            print(f"   ⏸ #{i:<3s} [{kind}] {desc[:70]}")
        print()
    if under_floor:
        print("⛔ 검사 대상 수가 하한 미달 — configuration error (Negative-Result Gate 요소1)",
              file=sys.stderr)
        for i, hits, floor in under_floor:
            print(f"   #{i}: 후보 {hits}개 < 하한 {floor}개", file=sys.stderr)
        print("   ⛔ 판별: 트리에서 대상이 정당하게 줄었는가(→ MIN_HITS 하향) "
              "아니면 순회·수집이 고장났는가(→ 코드 수정)? **결과를 '위반 0건'으로 읽지 말 것.**",
              file=sys.stderr)
        return 2
    if violations:
        print(f"── 위반 {len(violations)}건")
        cur = None
        for i, msg in violations:
            if i != cur:
                print(f"  #{i}")
                cur = i
            print(f"     {msg}")
        return 1
    print("위반 0건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
