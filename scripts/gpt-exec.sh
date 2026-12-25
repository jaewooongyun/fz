#!/bin/bash
# lint:no-root-anchor — 플러그인 루트를 참조하지 않는다. 작업 대상은 `--cd`로 받아 게이트 11에서
#   존재를 검증하고, 스키마·프롬프트도 호출자가 절대경로로 넘긴다 (lint #N6 면제 형태 c).
#
# gpt 호출 hygiene 실행체 — modules/fz-gpt-bash-hygiene.md §8의 구현
#
# 왜 스크립트인가: hygiene 규칙은 전부 binary(pass/fail)다
#   (guides/skill-authoring.md §11 "결과가 binary인가? → 스크립트").
#   산문 체크리스트는 호출자가 매번 기억해야 하고, 실측상 누락이 재발했다:
#   ① `review` + PROMPT 인자 충돌로 exit 2 (core.md:36에 문서화돼 있었음)
#   ② 래퍼 마지막 문장이 exit code를 덮어 측정 실패를 "결과 0건"으로 오독
#   본 스크립트는 ①을 구조적으로 거부하고 ②를 게이트로 차단한다.
#
# usage:
#   gpt-exec.sh review --cd DIR --out FILE (--base BR | --uncommitted | --commit SHA)
#                        [--model M] [--effort E] [--schema F] [--title T] [--ephemeral]
#                        ⛔ review 는 --add-dir 미지원 (codex exec review 가 거부) — exec 모드를 쓸 것
#                        [--expected-branch B] [--gpt-skill N] [--gpt-skill-path P]
#   gpt-exec.sh exec   --cd DIR --out FILE --prompt-file F
#                        [--model M] [--effort E] [--schema F] [--add-dir D] [--gpt-skill N] [--gpt-skill-path P] [--inject-skill F]
#   gpt-exec.sh resume --cd DIR --out FILE --prompt-file F --session-file PREV_OUT.session
#                        [--model M] [--effort E] [--schema F] [--gpt-skill N] [--gpt-skill-path P]
#                        ⛔ 이전 exec/review 가 남긴 `${OUT}.session`(UUID) 으로 **그 세션**을 잇는다.
#                           `--last` 를 쓰지 않는다 — 사이에 다른 GPT 실행이 끼면 엉뚱한 세션을 잇는다.
#   (모든 모드) 성공 시 세션 UUID(resume 은 이은 세션 · 그 밖은 스트림 로그의 `session id:`)를 `${OUT}.session` 에 기록한다(게시 순서는 아래 격리 절).
#   --model · --effort: 보통 넘기지 않는다. effort 기본값 없음 — 정본 modules/gpt-strategy.md § 모델·effort 선택
#                     필드마다 플래그 > 세션 선택(같은 폴더 gpt-choice.sh get) > config.toml(넘기지 않음) 순으로 정한다. resume 도 같다 —
#                     선택을 바꾼 뒤의 resume 은 새 값으로 돈다(원래 모델로 이으려면 플래그로 고정한다). 값 config = 그 필드를 넘기지 않는다.
#                     적용값·출처는 호출 직전 stderr 한 줄 'GPT-CHOICE model=<값> (flag|session|config) effort=<값> (flag|session|config)'
#                     — 출처 config 인 필드는 config.toml 최상위 값이다(모르면 '?'). 세션 선택을 읽지 못하면 exit 11.
#                     세션 id 가 없거나(env -i) 세션 선택 파일이 없어 config 로 가는데 같은 세션 decide 가 run 을 냈으면 그 줄 끝에
#                     ' ≠ decide model=… effort=… — 세션 선택을 읽지 못했다(사유)' 를 붙인다(gpt-choice.sh decided · F-836)
#   --gpt-skill-path: 계측 전용(모든 모드) — 호출부가 해석한 SKILL.md 경로다. exec·resume 는 그 본문이 최종 프롬프트에
#                     들어 있는지만 판정해 injected 열에 적고, 넣지는 않는다.
#   --inject-skill:   exec 전용 주입 — 그 SKILL.md 본문을 프롬프트 앞에 넣는다(멱등). resume 은 세션 이력에 본문이
#                     이미 있고 review 는 프롬프트가 없어 둘 다 exit 10 이다.
#   --config-permissions: 호환 플래그 — 받기만 한다. 이제 모든 모드가 격리 config 의 권한 프로필(default_permissions)로 돌고, 래퍼는
#                     샌드박스 모드 · 읽기 범위 -c 를 넘기지 않는다(넘기면 프로필의 경로 deny 를 덮는다 — F-348). 환경 변수 거름 두 -c 는
#                     이 플래그에서도 남긴다(F-1224). 권한 프로필 판정(사전 게이트 7)은 모든 모드에 한다.
#   격리(F-1217 · 모든 모드) — GPT CLI 는 ISO(scripts/gpt_iso.py 가 TMPDIR 아래 만드는 격리 폴더)에서 뜬다: cwd = ISO 사본(w/) 안 --cd 대응
#                     자리 · CODEX_HOME = ISO gpt-home · HOME = ISO home · env = 허용 목록뿐(env -i — 홈 아래 항목을 뺀 PATH · LANG · LC_* ·
#                     TERM · TMPDIR · USER=LOGNAME=fz) · 모든 모드 argv 에 세션 고정 -c default_permissions 하나 · -o · --output-schema = ISO io/
#                     자리(끝나면 결과를 실경로로 되돌려 --out 에 쓴다). GPT CLI 판정 · CLI env · 고정 인자는 gpt_iso.py 한 곳(cli-probe ·
#                     cli-env · cli-args)이 낸다 — 자동 로드 시험과 같은 판정이다. env FZ_GPT_ISO_STATE(상태 파일)가 있으면 그 ISO 를 확인해
#                     이어 쓰고(정리는 넘긴 쪽) · 없으면 래퍼가 prepare 하고 끝에 지운다. 격리 단계 실패는 11 'GPT-ISO(<단계>): <사유 낱말>'
#                     (경로 · 계정 · 메일 값 없음). 격리를 끄는 env · 플래그는 없다.
#                     · 권한 프로필(사전 게이트 7) — 첫 table 앞 default_permissions = 세션 고정 · extends 키 없음 · 권한 표는 <프로필>.filesystem ·
#                       <프로필>.network 뿐 · filesystem 은 read · deny 만(쓰기 0) · read 는 :minimal · ISO 아래 · Homebrew 접두뿐 · network 는
#                       enabled = false 하나. 어기면 11 이고 CLI 를 부르지 않는다
#                     · 송신 전 검사 — 프롬프트(map 한 본문) · 응답 스키마 · review 제목 · --base · --commit · 자동 로드 입력 · 주입 스킬 사본 ·
#                       경로 · CLI env 를 판정 집합(gpt_iso.py ids)으로 본다. 하나라도 걸리면 11 이고 CLI 를 부르지 않는다
#                     · 설치 CLI 판이 두 자동 로드 표에 없으면 자동 로드 시험(모델 호출 1회 · 합성 표지 · stderr 머리 GPT-ISO-AUTOLOAD: · 증거는
#                       로컬 자동 로드 표 옆 gpt-autoload-evidence/)을 먼저 돈다 — 시험이 실패하면 11
#                     · GPT CLI 나 그 #! 해석기가 홈 항목을 뺀 PATH 로 홈 밖에서 풀리지 않으면 11 cli-under-home(홈 아래 설치는 쓰지 않는다)
#                     · --add-dir 는 ISO 사본 안 자리로 바꿔 넘긴다 — 사본 밖이면 11 adddir-outside
#                     · resume 은 --session-file(${PREV_OUT}.session) 옆 ${PREV_OUT}.iso.json(없으면 11 resume-legacy) ·
#                       ${PREV_OUT}.resume-rollout/(그 세션 rollout 하나 · 세션 루트 상대 자리)로 새 ISO 에서 잇는다(재사용 상태면 그 ISO 의
#                       세션). resume-rollout 은 독립 런처의 감사용 <BASE>.rollouts/(평면 · 전부)와 다른 산출물이다
#                     · 산출물 — ${OUT}.sent.txt(실제로 보낸 가린 본문 · 호출 직전) · 성공이면 ${OUT}.sent-scan.json(사후 송신 스캔 · ephemeral
#                       이면 unrecorded) → ${OUT}.resume-rollout/(래퍼가 만든 ISO 일 때) → ${OUT}.iso.json(resume 상태 사본 · 실경로 없음) →
#                       ${OUT}.session 순서로 게시한다(모두 임시 이름에 만든 뒤 rename — 만들다 실패하면 앞 run 증거는 그대로 · rename 단계
#                       실패면 이번 run 이 게시한 것을 지우고 13)
#   gpt-exec.sh cli-check  GPT CLI 가 PATH 에 있는가만 본다(호출 아님 · 호출 행 없음) — 0=있음 · 18=없음. gpt-choice.sh get · 독립 런처가
#                     'CLI 없음' 을 이 판정으로 본다 — 실행 파일 이름은 이 래퍼 한 곳에 둔다(scripts/check_gpt_surface.py 경계 파일)
#   gpt-exec.sh auth-check GPT CLI 인증이 있는가만 본다(모델 호출 아님 · 호출 행 없음) — 0=있음 · 18=없음(로그인 필요) · 11=판정 도구 실패.
#                     판정 = `gpt_iso.py auth-status` 한 곳(래퍼 본 경로 · 독립 런처 · prepare 가 같은 답): CLI 홈(${CODEX_HOME} · 없으면
#                     계정 DB 홈의 .codex)의 auth.json 이 파일(링크면 대상이 파일 — 내용은 읽지 않는다)이면 있음. 0.67.1 부터 API 키 env 와
#                     CLI 의 login status 는 보지 않는다 — ISO 는 그 auth.json 을 링크 하나로 잇기 때문에, 키 env 만 · 자격 증명 저장소
#                     로그인만인 사용자는 18 이다. gpt-choice.sh decide · 독립 런처가 '로그인 필요' 를 이 판정으로 본다
#
# exit: 0=성공(결과 유효) / 10=사용법·플래그 충돌 / 11=사전조건(세션 선택 판독 실패 · review --base 의 merge-base · 변경 파일 조회 실패 ·
#       격리 준비 · 권한 프로필 · 송신 전 검사 실패 포함 — 'GPT-ISO(<단계>): <사유 낱말>') / 12=gpt 비정상종료
#       13=출력 없음·빈 파일(결과를 실경로로 되돌리지 못함 · 게시 실패 GPT-PUBLISH 포함) / 14=출력이 계약 위반(파싱·필수키·타입·enum)
#          · kind check 의 본문에 판정 신호가 없음(stdout GATE-UNRUN — --out 은 남긴다 · F-1175)
#       18=GPT 미사용 — 세션 선택 off · 플래그 --model off · GPT CLI 없음 · 격리 인증 파일 없음(CLI 홈에 auth.json 이 없다). CLI 를 부르지 않고
#          stderr 에 'GPT-OFF: <사유> — …' 한 줄
#   ⛔ 10~14는 전부 **측정 실패**다 — "이슈 0건"으로 해석하면 안 된다.
#   ⛔ 18 은 측정 실패가 아니다 — 소비자는 그 단계를 건너뛰고 [GPT 미사용 — 사유] 를 남긴다(정본 modules/gpt-strategy.md § GPT 미사용)
#   ⛔ 12 에는 진행 감시 종료도 든다(F-364) — 그 호출의 스트림 로그(${OUT}.stream.log) 크기가 FZ_GPT_IDLE_SEC(기본 900 · 0 = 끔)초
#      동안 그대로면 CLI 자손 트리를 TERM → KILL 하고 12 로 끝낸다. 가르는 표지는 메시지 머리 토큰 `GPT-IDLE` · 텔레메트리 9열 `idle` 이다
#      (gpt 종료코드 열은 143 같은 신호값이라 CLI 스스로의 실패와 구분되지 않는다). FZ_GPT_IDLE_SEC 형식 불량(0 이상 정수 아님)은 10
#   ⛔ 12 에는 사후 송신 스캔도 든다(F-1217) — 이번 호출 rollout 의 모델 입력에 판정 집합 적중 · 저장소 보고(prepare)에 없던 꼴의 도구 출력 적중 ·
#      turn cwd 가 격리 폴더 밖이면 GPT-LEAK · 스캔을 돌리지 못하면 GPT-LEAK-UNCHECKED — 둘 다 결과(--out)를 쓰지 않는다
set -u

die() { echo "GATE-FAIL($1): $2" >&2; exit "$1"; }
# F-1261 — 독립 런처는 HOME 을 격리 홈으로 바꿔 래퍼를 띄운다. HOME 기준 사용자 shim(`exec "$HOME/…/python3"`)은 그 HOME 에서 풀리지 않으므로
#    런처가 바꾸기 전에 고정한 해석기(FZ_PYTHON3)를 python3 이름으로 쓴다(bash 자식 gpt-choice.sh 까지). PATH 로 넘기지 않는다 — CLI env 의 PATH 가 바뀐다
if [ -x "${FZ_PYTHON3:-}" ]; then python3() { "$FZ_PYTHON3" "$@"; }; export FZ_PYTHON3; export -f python3; fi
py_err() { sed -E '/^[[:space:]]*$/d; s#/[^[:space:]:"]*/##g' "$1" 2>/dev/null | tail -1 | cut -c1-200; }   # 해석기 stderr 끝 줄(경로는 파일 이름만)
# GPT 미사용 — CLI 를 부르지 않고 18. 머리 토큰 GPT-OFF 와 사유(사용자 선택 · 플래그 · CLI 없음)를 소비자가 읽는다(GATE-FAIL 이 아니다 — 측정 실패가 아니므로)
gpt_off() { echo "GPT-OFF: $1 — GPT CLI 를 부르지 않았다(GPT 미사용 · 측정 실패 아님 — 그 단계를 건너뛰고 [GPT 미사용 — 사유] 를 남긴다 · modules/gpt-strategy.md § GPT 미사용)${2:+ · $2}" >&2; exit 18; }
# ⛔ 값 옵션의 arity 가드 — 없으면 `set -u` 하에서 `$2` 참조가 **exit 1(unbound variable)** 로 죽어
#    문서상 게이트 10과 어긋난다 (2026-08-09 감사 ISSUE-011: `review --cd` 가 exit 1이었다).
need() { [ "$1" -ge 2 ] || die 10 "$2 는 값이 필요하다"; }
# ⛔ gpt-choice.sh 의 MODEL_RE 와 **같은 문자열**이다 — 모델은 TOML 문자열(-c 'model="<slug>"')로 넘기므로 따옴표·역슬래시·공백·개행은
#    문자열을 깨고, '-' 로 시작하면 플래그로 읽힌다. 두 파일의 일치는 tests/fixtures/gpt/choice(--scope wrapper)가 대조한다.
MODEL_RE='^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$'
CHOICE_RE='^model=([^ ]+) effort=([^ ]+)$'   # gpt-choice.sh get · config 의 stdout 한 줄
# ── HOME 기준 기본값을 시작에서 실경로로 고정한다(D3) — 래퍼가 띄우는 자식(격리 CLI 는 HOME = ISO home)과 무관하게 기록 · 선택 자리가 처음
#    HOME 기준이다. 폴더가 있으면 실경로 · 없으면 그 값 그대로(만들지 않는다 — 없는 텔레메트리 폴더는 기록을 건너뛴다는 계약 그대로)
pin_dir() { if [ -n "$1" ] && [ -d "$1" ]; then (CDPATH= cd "$1" 2>/dev/null && pwd -P) || printf '%s\n' "$1"; else printf '%s\n' "$1"; fi; }
FZ_TELEMETRY_DIR="$(pin_dir "${FZ_TELEMETRY_DIR:-${HOME:+$HOME/.fz/telemetry}}")"
FZ_GPT_CHOICE_DIR="$(pin_dir "${FZ_GPT_CHOICE_DIR:-${HOME:+$HOME/.fz/gpt-choice}}")"
[ -z "$FZ_TELEMETRY_DIR" ] || export FZ_TELEMETRY_DIR
[ -z "$FZ_GPT_CHOICE_DIR" ] || export FZ_GPT_CHOICE_DIR

# ── 호출 행 (spawn 감사 · 관측 전용) — 종료 경로마다(사용법 거부 10 · 사전 게이트 11 · 사후 게이트 12~14 포함) gpt-calls.tsv 에 한 행.
#    열(헤더 없음 · 뒤에만 붙인다): start · end · call_id · label · mode · session · spawn · child_results · tokens · idle_sec · idle_src · exit · origin
#    spawn · child_results · tokens 는 이 호출의 rollout 에서 센다(CLI 0.159.2 형식 — spawn = function_call spawn_agent · 자식 결과 =
#    수신자 /root 의 agent_message · 토큰 = token_count 누적값 · 자식 = session_meta.parent_thread_id 가 이 세션인 rollout).
#    ⛔ rollout 이 없거나(--ephemeral · 세션 id 없음) 모양을 모르면 '?' 다 — 0 으로 쓰면 '하위 에이전트 없음' 으로 읽힌다(AC-4).
#    ⛔ resume 은 호출 전 rollout 크기 이후 사건만 세고 토큰은 증분이다 — 부모 run 의 spawn 이 이번 호출에 섞이지 않게.
#       자식도 같다 — 호출 시작 전 시각의 token_count 를 빼서 앞 호출이 만든 자식의 누적값이 이번 행에 들어오지 않게.
#    ⛔ exit 를 바꾸지 않는다(행 실패는 조용히 건너뛴다). 9열 gpt-skill-usage.tsv 와 별개 파일이다. label · call_id 는 정문이 넘긴다.
#    ⛔ rollout 은 이 호출의 격리 CLI 홈(ISO gpt-home/sessions)에서 센다 — EXIT 정리가 ISO 를 지우기 **전에** 부른다(ISO 를 만들기 전 종료면 '?').
CALL_T0="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
CALL_T0_F="$(perl -MTime::HiRes=time -e 'printf "%.3f", time' 2>/dev/null || true)"   # 소수초 — 같은 초 안의 앞 기록을 가른다(없으면 초 단위)
CALL_ID="${FZ_GPT_CALL_ID:-$(date -u +%Y%m%dT%H%M%SZ)-$$-${RANDOM}}"
PRE_BYTES=""
calls_row() {
  local rc="$1" dir="${FZ_TELEMETRY_DIR:-${HOME:-}/.fz/telemetry}" sid="${SESSION_ID:-}" src="default"
  [ -d "$dir" ] || return 0
  if [ -z "$sid" ] && [ -n "${LOG:-}" ] && [ -f "${LOG:-}" ]; then
    sid="$(sed $'s/\x1b\\[[0-9;]*m//g' "$LOG" | grep -m1 -oE 'session id: *[0-9a-f-]{36}' | grep -oE '[0-9a-f-]{36}')"
  fi
  [ -n "${FZ_GPT_IDLE_SEC+x}" ] && src="env"
  python3 - "$dir/gpt-calls.tsv" "$CALL_T0" "$CALL_ID" "${FZ_GPT_CALL_LABEL:--}" "${MODE:--}" "${sid:--}" "${EPHEMERAL:-}" \
    "${PRE_BYTES:-}" "${ISO_GH:-}" "${IDLE_SEC:--}" "$src" "$rc" "${CALL_T0_F:-}" <<'PY' 2>/dev/null || true
import calendar, json, os, re, sys, time
out, t0, cid, label, mode, sid, eph, pre, home, idle, src, rc, t0f = sys.argv[1:14]
Q = "?"
pl = lambda r: r.get("payload") if isinstance(r.get("payload"), dict) else {}


def rows_of(raw):
    out = []
    for line in raw.decode("utf-8", "replace").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict):
            out.append(r)
    return out


def last_total(rows):
    t = None
    for r in rows:
        p = pl(r)
        if r.get("type") == "event_msg" and p.get("type") == "token_count":
            v = ((p.get("info") or {}).get("total_token_usage") or {}).get("total_tokens")
            if isinstance(v, int):
                t = v
    return t


def epoch(ts):
    """rollout row time (UTC, e.g. 2026-10-13T09:28:18.601Z) -> seconds with the fraction, or None."""
    m = re.match(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(\.\d+)?Z?$", str(ts))
    return calendar.timegm(time.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S")) + float(m.group(2) or 0) if m else None


def since(rows, start):
    """Tokens a rollout added from start on — a child that existed before this call (resume) counts only its increment."""
    end = last_total(rows)
    if end is None:
        return None
    before = [r for r in rows if (epoch(r.get("timestamp")) or start) < start]
    return end - (last_total(before) or 0)


spawn = kids = tokens = Q
if home and not eph and sid != "-" and mode in ("exec", "review", "resume") and not (mode == "resume" and not pre.isdigit()):
    start = float(t0f) if re.fullmatch(r"\d+(\.\d+)?", t0f or "") else calendar.timegm(time.strptime(t0, "%Y-%m-%dT%H:%M:%SZ"))
    own, children = None, []
    for d, _, fs in os.walk(os.path.join(home, "sessions")):
        for f in fs:
            if not (f.startswith("rollout-") and f.endswith(".jsonl")):
                continue
            p = os.path.join(d, f)
            if f.endswith(sid + ".jsonl"):
                own = p
                continue
            try:
                if os.path.getmtime(p) + 1 < start:
                    continue
                with open(p, "rb") as fh:
                    first = rows_of(fh.readline())
            except OSError:
                continue
            if first and pl(first[0]).get("parent_thread_id") == sid:
                children.append(p)
    if own:
        raw = open(own, "rb").read()
        base = int(pre) if pre.isdigit() else 0
        if base <= len(raw):
            prev, rows = rows_of(raw[:base]), rows_of(raw[base:])
            kid_rows = [rows_of(open(k, "rb").read()) for k in children]
            review_tc = any(r.get("type") == "turn_context" for kr in kid_rows for r in kr
                            if (pl(kr[0]).get("source") or {}).get("subagent") == "review") if kid_rows else False
            if any(r.get("type") == "turn_context" for r in rows) or review_tc:
                spawn = sum(1 for r in rows if r.get("type") == "response_item" and pl(r).get("type") == "function_call"
                            and pl(r).get("name") == "spawn_agent")
                kids = sum(1 for r in rows if r.get("type") == "response_item" and pl(r).get("type") == "agent_message"
                           and pl(r).get("recipient") == "/root" and pl(r).get("author") != "/root")
                spawned = sum(1 for kr in kid_rows if kr and isinstance((pl(kr[0]).get("source") or {}).get("subagent"), dict))
                own_t, prev_t = last_total(rows), last_total(prev)
                kid_t = [since(kr, start) for kr in kid_rows]
                if spawned >= spawn and None not in kid_t and (own_t is not None or kid_t):
                    tokens = (own_t - (prev_t or 0) if own_t is not None else 0) + sum(kid_t)
clean = lambda v: str(v).replace("\t", " ").replace("\n", " ").replace("\r", " ")
row = [t0, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), cid, label, mode, sid, spawn, kids, tokens,
       idle, src if idle != "-" else "-", rc, "wrapper"]
with open(out, "a", encoding="utf-8") as fh:
    fh.write("\t".join(clean(v) for v in row) + "\n")
PY
}
# ── cli-check — GPT CLI 존재만 본다. ⛔ 호출 행 trap 보다 먼저 끝낸다(gpt-calls.tsv 행 = GPT 호출 1:1 — 확인은 호출이 아니다)
if [ "${1:-}" = "cli-check" ]; then
  [ $# -eq 1 ] || die 10 "cli-check 는 인자를 받지 않는다: $2"
  command -v codex >/dev/null 2>&1 && exit 0
  exit 18
fi
# ── auth-check — 격리 호출 인증 유무만 본다. cli-check 와 같이 호출 행 trap 보다 먼저 끝낸다(확인은 모델 호출이 아니다)
#    판정 = gpt_iso.py auth-status 한 곳(m5 — 래퍼 · 독립 런처 · prepare 가 같은 답): 실제 CLI 홈의 auth.json 이 일반 파일(링크면 대상)이면 0 ·
#    아니면 18. ISO 는 그 파일을 링크 하나로 잇는다 — API 키 env 만 · 자격 증명 저장소 로그인만이면 18(동작 변화 · CLI 의 login status 를
#    묻지 않는다). 판정 도구가 다른 종료(python3 없음 등)면 11 — gpt-choice.sh decide 는 18 만 '없음' 으로 읽는다(그 밖은 모름 · fail-open)
if [ "${1:-}" = "auth-check" ]; then
  [ $# -eq 1 ] || die 10 "auth-check 는 인자를 받지 않는다: $2"
  python3 "$(dirname "$0")/gpt_iso.py" auth-status > /dev/null 2>&1
  case $? in 0) exit 0 ;; 18) exit 18 ;; esac
  exit 11
fi
# ── 격리(ISO) 상태 — 사전 게이트 6 이 채운다. EXIT 정리 순서: 호출 행(calls_row — ISO rollout 을 센다) → 래퍼가 만든 ISO · 상태 정리
#    (FZ_GPT_ISO_STATE 로 받은 재사용 상태는 넘긴 쪽이 정리한다) → 래퍼 임시 폴더(WRAP_TMP)
# ⛔ RESUME_ROLL — resume 용 세션 rollout 산출물의 접미(${OUT}<접미>/ · 그 세션 주 rollout 하나 · 세션 루트 상대 자리). 이름 · 꼴은 이 한 곳이다 —
#    게시(사후)와 resume 씨앗(사전 게이트 뒤)이 같이 쓴다. 독립 런처의 감사용 <BASE>.rollouts/(평면 · 그 ISO 의 rollout 전부)와 다른 산출물이다
ISO_PY="$(dirname "$0")/gpt_iso.py"
RESUME_ROLL=".resume-rollout"
ISO_STATE="" ISO_DIR="" ISO_GH="" ISO_OWNED="" ISO_ERR="" WRAP_TMP="" PREV_BASE="" SKILL_DIR="" MAIN_ROLL=""
on_exit() {
  calls_row "$1"
  if [ -n "$ISO_OWNED" ] && [ -n "$ISO_DIR" ]; then
    python3 "$ISO_PY" cleanup --iso "$ISO_DIR" > /dev/null 2>&1 \
      || echo "WARN: GPT-ISO(cleanup): 래퍼가 만든 격리 폴더를 지우지 못했다(TMPDIR 아래 fz-gpt-iso.* 가 남았다)" >&2
  fi
  [ -z "$WRAP_TMP" ] || rm -rf "$WRAP_TMP"
}
trap 'on_exit $?' EXIT

MODE="${1:-}"; shift || true
case "$MODE" in
  review|exec|resume) ;;
  *) die 10 "mode는 review|exec|resume — 받은 값: '${MODE}'" ;;
esac

CD="" OUT="" PROMPT_FILE="" SCHEMA="" MODEL="" MODEL_SET="" EFFORT="" EFFORT_SET="" TITLE="" EPHEMERAL="" EXPECTED_BRANCH="" GPT_SKILL="" GPT_SKILL_PATH="" INJECT_SKILL="" SESSION_FILE=""
ADD_DIRS=()
SCOPE_ARGS=()          # ⛔ 문자열이 아니라 **배열** — 비인용 확장의 단어분할·glob를 차단한다
SCOPE_KIND=""          # base|uncommitted|commit — 중복 지정을 거부하기 위해 기록
SCOPE_REF=""

set_scope() {          # $1=kind  $2=ref(옵션)
  [ -z "$SCOPE_KIND" ] || die 10 "review 스코프는 하나만 — 이미 '--$SCOPE_KIND' 가 지정됐다"
  SCOPE_KIND="$1"; SCOPE_REF="${2:-}"
}

while [ $# -gt 0 ]; do
  case "$1" in
    --cd)              need $# "--cd";              CD="$2"; shift 2 ;;
    --out)             need $# "--out";             OUT="$2"; shift 2 ;;
    --prompt-file)     need $# "--prompt-file";     PROMPT_FILE="$2"; shift 2 ;;
    --schema)          need $# "--schema";          SCHEMA="$2"; shift 2 ;;
    --effort)          need $# "--effort";          EFFORT="$2"; EFFORT_SET=1; shift 2 ;;
    --model)           need $# "--model";           MODEL="$2"; MODEL_SET=1; shift 2 ;;
    --title)           need $# "--title";           TITLE="$2"; shift 2 ;;
    --add-dir)         need $# "--add-dir";         ADD_DIRS+=("$2"); shift 2 ;;
    --expected-branch) need $# "--expected-branch"; EXPECTED_BRANCH="$2"; shift 2 ;;
    # --gpt-skill = 역할 이름 · --gpt-skill-path = 호출부가 해석한 SKILL.md 경로 — 둘 다 계측 전용(gpt 에 전달하지 않는다).
    #   resolved 해석은 resolver(scripts/gpt_kinds.py skill-path — 정문 gpt-call.sh 가 부른다) 소관. 주입은 --inject-skill 하나만 한다(F-335 — 한 플래그가 모드마다 뜻이 달랐다).
    --gpt-skill)       need $# "--gpt-skill";       GPT_SKILL="$2"; shift 2 ;;
    --gpt-skill-path)  need $# "--gpt-skill-path";  GPT_SKILL_PATH="$2"; shift 2 ;;
    --inject-skill)    need $# "--inject-skill";    INJECT_SKILL="$2"; shift 2 ;;
    --base)            need $# "--base";            set_scope base "$2"
                       SCOPE_ARGS=(--base "$2");   shift 2 ;;
    --commit)          need $# "--commit";          set_scope commit "$2"
                       SCOPE_ARGS=(--commit "$2"); shift 2 ;;
    --uncommitted)     set_scope uncommitted
                       SCOPE_ARGS=(--uncommitted); shift ;;
    --ephemeral)       EPHEMERAL="--ephemeral";     shift ;;
    --config-permissions) shift ;;   # 호환 플래그 — 받기만 한다(권한 프로필 판정은 사전 게이트 7 이 모든 모드에 · 환경 변수 거름은 늘 남는다 — F-1224)
    --session-file)    need $# "--session-file";    SESSION_FILE="$2"; shift 2 ;;
    *) die 10 "알 수 없는 인자: $1" ;;
  esac
done

# ── 사전 게이트 0: effort 화이트리스트 (2026-09-06 신설) · 모델 형식 — **플래그 값만** 본다(순수 검사). 세션 선택 값은 게이트 2 뒤 결정에서 같은 effort_ok 로 본다
# ⛔ 왜: Codex CLI 는 무효 effort 를 **로컬에서 거부하지 않는다**. 실측 —
#    `codex exec -c model_reasoning_effort=bogus` 가 배너에 `reasoning effort: bogus` 를 찍고
#    서버까지 왕복한 뒤에야 실패한다. 오타가 조용히 통과하면 "올렸다고 믿는데 무효"가 된다.
# 값 출처 ① [verified: official, raw] OpenAI Model guidance — API 는 low/medium/high/xhigh/max (`none` 은 HTTP 400)
#          ② [verified: measured] `~/.codex/models_cache.json` (CLI 0.153.4 가 서버에서 받은 목록) —
#             `gpt-6-astra` 의 supported_reasoning_levels 에 **`ultra` 실재**
#             ("Maximum reasoning with automatic task delegation"). gpt-5.6 계열도 동일, gpt-5.5 는 xhigh 까지.
# ⛔ 최초판은 문서에 `ultra` 가 없다는 이유로 제외했으나 **캐시 실측이 그것을 뒤집었다** — 문서보다 캐시가 최신이다.
# ⚠️ 구버전 CLI 나 ultra 미지원 모델에서는 서버가 거부한다(로컬 게이트가 아니라 호출 시점에 드러남).
# ⛔ gpt-choice.sh EFFORT_WHITELIST 와 같은 집합이다 — 한쪽만 넓히면 set 이 받은 값을 래퍼가 막는다(또는 그 반대).
#    두 파일의 일치는 tests/fixtures/gpt/choice 가 아래 case 줄로 대조한다. 플래그 값(여기)과 세션 선택 값(게이트 2 뒤 결정)이 이 함수 하나를 쓴다.
effort_ok() {
  case "$1" in
    low|medium|high|xhigh|max|ultra) return 0 ;;
  esac
  return 1
}
# 값 config = 그 필드를 넘기지 않는다. ⛔ 명시적 빈 값(--effort '' · --model '')도 10 이다 — 호출부의 빈 변수를 조용히 config 로 돌리면
#    의도한 값이 빠진 것을 아무도 모른다.
if [ -n "$EFFORT_SET" ] && [ "$EFFORT" != "config" ] && ! effort_ok "$EFFORT"; then
  die 10 "--effort 는 low|medium|high|xhigh|max|ultra 중 하나 또는 config — 받은 값: '$EFFORT'"
fi
if [ -n "$MODEL_SET" ] && [ "$MODEL" != "config" ] && ! [[ "$MODEL" =~ $MODEL_RE ]]; then
  die 10 "--model 형식 불량 '$MODEL' — 첫 글자 영숫자 + [A-Za-z0-9._:/-] 128자 이하, 또는 config"
fi
# 진행 감시 임계(초) — 0 = 끔. ⛔ 형식을 여기서 막는다 — 불량 값이 감시 루프의 산술 비교까지 가면 bash 오류로 exit 1 이 되어 10~14 계약 밖이다
IDLE_SEC="${FZ_GPT_IDLE_SEC:-900}"
case "$IDLE_SEC" in
  ''|*[!0-9]*|??????????*) die 10 "FZ_GPT_IDLE_SEC 는 0 이상 정수(초 · 9자리 이하 · 0 = 감시 끔) — 받은 값: '$IDLE_SEC'" ;;
esac

# ── 사전 게이트 1: 플래그 상호 배타 (실측 근거: codex 0.144.1)
#    `codex exec review`는 flag-only — PROMPT positional과 --uncommitted/--base가 충돌한다.
if [ "$MODE" = "review" ] && [ -n "$PROMPT_FILE" ]; then
  die 10 "review 모드는 PROMPT를 받지 않는다 (flag-only). 커스텀 지시가 필요하면 mode=exec 사용 — modules/fz-gpt-subcommands-core.md §review"
fi
[ "$MODE" = "review" ] && [ -z "$SCOPE_KIND" ] && die 10 "review 모드는 --base|--uncommitted|--commit 중 하나 필수"
[ "$MODE" = "exec" ] && [ -z "$PROMPT_FILE" ] && die 10 "exec 모드는 --prompt-file 필수"
[ "$MODE" = "exec" ] && [ -n "$SCOPE_KIND" ] && die 10 "exec 모드에 review 스코프 플래그를 줄 수 없다 (diff는 프롬프트에 인라인)"
# ── resume: 이을 세션을 **명시**로만 받는다 (--last 금지 — 동시 실행 시 다른 세션을 잇는다)
if [ "$MODE" = "resume" ]; then
  [ -n "$PROMPT_FILE" ] || die 10 "resume 모드는 --prompt-file 필수"
  [ -n "$SCOPE_KIND" ] && die 10 "resume 모드에 review 스코프 플래그를 줄 수 없다"
  [ "${#ADD_DIRS[@]}" -gt 0 ] && die 10 "resume 모드는 --add-dir 미지원 (이 래퍼가 넘기지 않는다 — 빼고 부른다. 대상 저장소 사본은 그대로 읽힌다)"
  [ -n "$SESSION_FILE" ] || die 10 "resume 모드는 --session-file 필수 (이전 exec/review 의 \${OUT}.session)"
  [ -s "$SESSION_FILE" ] || die 10 "세션 파일 없음/빈 파일: $SESSION_FILE"
  SESSION_ID="$(tr -d '[:space:]' < "$SESSION_FILE")"
  printf '%s' "$SESSION_ID" | grep -qE '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' \
    || die 10 "세션 파일 내용이 UUID 가 아니다: '$SESSION_ID'"
  # 앞 호출 산출물 짝 — ${PREV_OUT}.session 옆 ${PREV_OUT}.iso.json(resume 상태 사본) · ${PREV_OUT}${RESUME_ROLL}/(그 세션 rollout)로 잇는다(사전 게이트 6 뒤)
  case "$SESSION_FILE" in
    *.session) PREV_BASE="${SESSION_FILE%.session}" ;;
    *) die 10 "resume 의 --session-file 은 앞 호출의 \${OUT}.session 이어야 한다(옆 \${OUT}.iso.json · \${OUT}${RESUME_ROLL}/ 로 잇는다)" ;;
  esac
elif [ -n "$SESSION_FILE" ]; then
  die 10 "--session-file 은 resume 모드 전용"
fi

# ── 사전 게이트 2: 경로·파일 존재
[ -n "$CD" ] || die 10 "--cd 필수"
# ⛔ review 는 `--add-dir` 를 받지 않는다 (F-015) — 조용히 무시하면 "컨텍스트 확장됨"으로 오인된다.
[ "$MODE" = "review" ] && [ "${#ADD_DIRS[@]}" -gt 0 ] \
  && die 10 "review 모드는 --add-dir 미지원 (codex exec review 가 거부). exec 모드를 쓰거나 --add-dir 를 빼라"
[ -d "$CD" ] || die 11 "--cd 디렉토리 없음: $CD"
[ -n "$OUT" ] || die 10 "--out 필수"
# ⛔ 상위 폴더가 없으면 CLI 가 결과를 쓰다 실패해 exit 12(CLI 비정상 종료)로 원인이 가려진다 — 사전조건으로 먼저 알린다
[ -d "$(dirname "$OUT")" ] || die 11 "--out 상위 폴더 없음: $(dirname "$OUT")"
[ -n "$PROMPT_FILE" ] && { [ -s "$PROMPT_FILE" ] || die 11 "프롬프트 파일 없음/빈 파일: $PROMPT_FILE"; }
[ -n "$SCHEMA" ] && { [ -s "$SCHEMA" ] || die 11 "스키마 파일 없음: $SCHEMA"; }
# ⛔ 주입은 exec 전용이다 — resume 은 세션 이력에 본문이 이미 있어 다시 넣으면 두 번이 되고(리뷰 A:A9), review 는 프롬프트가 없다.
if [ -n "$INJECT_SKILL" ]; then
  [ "$MODE" = "exec" ] || die 10 "--inject-skill 은 exec 전용 — ${MODE} 는 본문을 넣을 프롬프트가 없거나(review) 세션 이력에 이미 있다(resume)"
  [ -z "$GPT_SKILL_PATH" ] || [ "$GPT_SKILL_PATH" = "$INJECT_SKILL" ] \
    || die 10 "--inject-skill 과 --gpt-skill-path 가 다른 파일을 가리킨다 — 어느 본문을 판정할지 정할 수 없다"
fi
# ⛔ exec·resume 는 본문 파일을 읽어 판정한다(넣든 확인만 하든) — 경로가 있는데 파일이 없으면 역할 없이 도는 run 을 호출 전에 막는다.
#    빈 문자열은 "해석 실패 → 일반 프롬프트 폴백" 이라 여기서 막지 않는다(fallback=1 로 기록된다).
SKILL_SRC="${INJECT_SKILL:-$GPT_SKILL_PATH}"
if [ -n "$SKILL_SRC" ] && [ "$MODE" != "review" ]; then
  # ⛔ `-s` 는 디렉터리·공백뿐 파일도 통과시킨다 — 빈 본문은 `*""*` 가 늘 참이라 주입 없이 injected=1 이 됐다(v4.40.0 리뷰)
  { [ -f "$SKILL_SRC" ] && [ -r "$SKILL_SRC" ] && grep -q '[^[:space:]]' "$SKILL_SRC"; } \
    || die 11 "스킬 본문 경로가 읽을 수 있는 본문 파일이 아니다(없음·디렉터리·공백뿐): $SKILL_SRC"
fi
# ── 사전 게이트 2.5: 모델·effort 결정 — 필드마다 플래그 > 세션 선택 > config.toml(넘기지 않음). effort 기본값 없음 — 정본 modules/gpt-strategy.md § 모델·effort 선택
# ⛔ 왜 래퍼 한 곳인가: 호출부마다 붙이면 한 곳만 빠져도 조용히 config 로 돈다. 적용값·출처는 호출 직전 stderr GPT-CHOICE 한 줄로 늘 보인다.
# ⛔ 사용법·경로 게이트(0~2) **뒤**에 둔다 — 선택 판독은 자식 프로세스(gpt-choice.sh get → autonomy_decide.py)다. 앞에 두면 선택 파일이
#    손상된 세션에서 사용법 오류(10)가 11 로 가려져, Lead 가 사용자에게 먼저 다시 묻고 진짜 호출 버그는 그 뒤에야 드러난다.
MODEL_SRC="" EFFORT_SRC="" CHOICE_DRIFT=""
[ -n "$MODEL_SET" ] && MODEL_SRC="flag"
[ -n "$EFFORT_SET" ] && EFFORT_SRC="flag"
# ⛔ 세션 선택은 같은 폴더 gpt-choice.sh get 으로만 읽는다(판독·검증 규칙이 그 한 곳이다) — `bash` 로 부른다(실행 비트 비의존).
#    get exit: 0=적용 · 3/4/5=선택 없음(config) · 그 밖(11 손상 · 126/127 스크립트 부재 포함)=exit 11.
#    ⛔ 읽지 못한 선택을 config 로 넘기면 사용자가 고른 것이 아닌 모델·effort 로 조용히 돈다 — fail-closed.
#    ⛔ stdout 만 파싱한다(get 계약 = stdout 한 줄). stderr 를 섞으면 자식 셸 경고 한 줄에 정상 선택이 매 호출 11 이 되고 set 으로
#       덮어써도 풀리지 않는다. stderr 는 임시 파일로 받아 비정상 exit 일 때만 메시지에 붙인다(3/4/5 의 안내는 버린다 — 출처는
#       GPT-CHOICE 줄이 적는다). 두 필드가 모두 플래그면 읽지 않는다 — 쓰지 않을 값이다.
#    get 이 검증한 값도 여기서 다시 본다(모델 = MODEL_RE · effort = effort_ok) — 두 규칙이 어긋나면 스크립트 오류(11)로 멈춘다.
# ⛔ 11 의 처방은 원인마다 다르다 — 메시지 머리의 ASCII 태그로 가른다(문서는 한국어 문구가 아니라 태그를 인용한다):
#    CHOICE-UNREADABLE  = get exit 11(선택 파일 손상) → Lead 는 다시 묻고 set 으로 덮어쓴다
#    CHOICE-SCRIPT-ERROR = 그 밖(스크립트 부재·오류 · get 출력과 이 규칙의 불일치) → 다시 물어도 풀리지 않는다 — 묻지 않는다
CHOICE_FIX="이 세션의 GPT 호출은 --model config --effort config 로 부르거나(두 필드가 플래그면 선택을 읽지 않는다 · 사용자가 off 를 골랐으면 --model off) gpt-choice.sh 를 고친다"
# ── GPT 미사용(18) — 정본 modules/gpt-strategy.md § GPT 미사용. 사용법·경로 게이트(0~2) 뒤 · 선택 판독 앞이다.
# ⛔ 플래그 --model off 는 선택 파일을 읽지 않고 끝낸다 — off 기록이 실패한 세션의 우회 경로다(손상 선택 파일의 11 이 off 를 가리지 않게).
# ⛔ CLI 없음도 선택 판독 앞이다 — CLI 가 없으면 선택을 다시 물어도(11 의 처방) 쓸 데가 없다. get 이 'CLI 없음' 으로 남긴 off 를
#    '사용자 선택' 으로 잘못 적지 않는 순서이기도 하다.
[ -n "$MODEL_SET" ] && [ "$MODEL" = "off" ] && gpt_off "플래그" "--model off"
command -v codex >/dev/null 2>&1 || gpt_off "CLI 없음" "GPT CLI 가 PATH 에 없다"
# ⛔ 모델 목록 캐시는 읽지 않는다 — 독립 런처는 격리 CODEX_HOME(실제 CLI 홈에 캐시가 없으면 캐시 없음)에서 래퍼를 띄운다. 모델별 검증은 gpt-choice.sh set 한 곳이 한다.
if [ -z "$MODEL_SRC" ] || [ -z "$EFFORT_SRC" ]; then
  CHOICE_ERR="$(mktemp "${TMPDIR:-/tmp}/fz-gpt-choice.XXXXXX" 2>/dev/null)" || die 11 "선택 판독용 임시 파일을 만들지 못했다(TMPDIR='${TMPDIR:-}')"
  CHOICE_OUT="$(bash "$(dirname "$0")/gpt-choice.sh" get 2> "$CHOICE_ERR")"; CHOICE_RC=$?
  CHOICE_MSG="$(head -3 "$CHOICE_ERR" 2>/dev/null | tr '\n' ' ')"; rm -f "$CHOICE_ERR"
  case "$CHOICE_RC" in
    0)
      [[ "$CHOICE_OUT" =~ $CHOICE_RE ]] \
        || die 11 "CHOICE-SCRIPT-ERROR: 선택 스크립트 오류 — 다시 묻지 않는다. $CHOICE_FIX (get 출력 형식 불량: '$CHOICE_OUT')"
      S_MODEL="${BASH_REMATCH[1]}" S_EFFORT="${BASH_REMATCH[2]}"
      # ⛔ 세션 선택 off 는 effort 검증(effort=off 는 화이트리스트 밖) 앞에서 끝낸다. 플래그가 한 필드만이어도 off 가 이긴다 —
      #    호출 하나만 켜는 길은 두 필드를 모두 플래그로 주는 것(선택을 읽지 않는다)뿐이다
      [ "$S_MODEL" = "off" ] && [ "$S_EFFORT" = "off" ] && gpt_off "사용자 선택" "세션 선택 model=off"
      [ "$S_MODEL" = "config" ] || [[ "$S_MODEL" =~ $MODEL_RE ]] \
        || die 11 "CHOICE-SCRIPT-ERROR: 선택 스크립트 오류 — 다시 묻지 않는다. $CHOICE_FIX (get 이 낸 모델이 래퍼 형식 밖: '$S_MODEL')"
      [ "$S_EFFORT" = "config" ] || effort_ok "$S_EFFORT" \
        || die 11 "CHOICE-SCRIPT-ERROR: 선택 스크립트 오류 — 다시 묻지 않는다. $CHOICE_FIX (get 이 낸 effort 가 래퍼 화이트리스트 밖: '$S_EFFORT')"
      [ -n "$MODEL_SRC" ] || { MODEL="$S_MODEL"; MODEL_SRC="session"; }
      [ -n "$EFFORT_SRC" ] || { EFFORT="$S_EFFORT"; EFFORT_SRC="session"; } ;;
    3|5)   # F-836 — 세션 선택을 읽지 못했다(5 세션 id 없음·불량 · 3 이 세션 선택 파일 없음). 같은 세션 decide 가 run 을 냈으면 그 값을 GPT-CHOICE 줄에 함께 적는다
      D_OUT="$(bash "$(dirname "$0")/gpt-choice.sh" decided 2>/dev/null)" && [[ "$D_OUT" =~ $CHOICE_RE ]] && [ "$D_OUT" != "model=config effort=config" ] \
        && CHOICE_DRIFT=" ≠ decide ${D_OUT} — 세션 선택을 읽지 못했다($([ "$CHOICE_RC" = 5 ] && echo '세션 id 없음·불량 · env -i 면 CLAUDE_CODE_SESSION_ID 를 넘긴다' || echo '이 세션 선택 파일 없음'))" ;;
    4) ;;
    11) die 11 "CHOICE-UNREADABLE: 선택 파일을 읽지 못했다 — Lead 는 다시 묻고 gpt-choice.sh set 으로 덮어쓴다 (get: ${CHOICE_MSG:-출력 없음})" ;;
    *) die 11 "CHOICE-SCRIPT-ERROR: 선택 스크립트 오류 — 다시 묻지 않는다. $CHOICE_FIX (get exit $CHOICE_RC: ${CHOICE_MSG:-출력 없음})" ;;
  esac
fi
# 값 config = 그 필드를 넘기지 않는다(플래그 · 세션 선택 공통) — 출처는 config 로 적는다
[ "$MODEL" = "config" ] && MODEL=""
[ "$EFFORT" = "config" ] && EFFORT=""
[ -n "$MODEL" ] || MODEL_SRC="config"
[ -n "$EFFORT" ] || EFFORT_SRC="config"
# ⛔ 권한 프로필 판정(옛 --config-permissions 사전 게이트)은 사전 게이트 7 로 옮겼다 — 이제 모든 모드가 격리 config 의 프로필로 돌고, 그
#    config 는 격리 폴더(사전 게이트 6)를 만든 뒤에야 있다.

# ── 사전 게이트 3: (폐지 2026-09-25) trust_level 경고 — 쓰기 금지는 래퍼 쪽이 강제하므로(지금은 사전 게이트 7 이 보는 격리 권한 프로필) "읽기 전용으로 강제될 수 있다" 는 경고는 거짓 경보였다

# ── 사전 게이트 4: git repo 판정 → skip flag (hygiene §2)
IS_REPO=1
git -C "$CD" rev-parse --git-dir >/dev/null 2>&1 || IS_REPO=0
SKIP_FLAG=""
[ "$IS_REPO" -eq 1 ] || SKIP_FLAG="--skip-git-repo-check"

# ── 사전 게이트 5: Base Verification Gate (hygiene §5.5 구현)
#    ⛔ 신설 근거(감사 ISSUE-012): 이 스크립트를 의무화하면서 §5.5를 생략하면 **의무화가 §5.5를 우회시킨다**.
#    ⛔ `merge-base A B` 는 공통 조상 존재만 증명한다 → 도달성이 필요하면 `--is-ancestor` 를 쓴다 (ISSUE-PLAN-011).
if [ "$MODE" = "review" ] && [ "$IS_REPO" -eq 1 ]; then
  CUR_BRANCH="$(git -C "$CD" branch --show-current 2>/dev/null || echo '?')"
  HEAD_SHA="$(git -C "$CD" rev-parse --short HEAD 2>/dev/null || echo '?')"
  if [ -n "$EXPECTED_BRANCH" ] && [ "$CUR_BRANCH" != "$EXPECTED_BRANCH" ]; then
    die 11 "branch mismatch: current=$CUR_BRANCH expected=$EXPECTED_BRANCH"
  fi
  # ⛔ 스코프별로 변경 파일 집합을 **분리 산출**하고 **잘리기 전에** 센다
  case "$SCOPE_KIND" in
    base)
      git -C "$CD" rev-parse --verify --quiet "$SCOPE_REF" >/dev/null \
        || die 11 "base '$SCOPE_REF' 가 존재하지 않는다"
      git -C "$CD" merge-base --is-ancestor "$SCOPE_REF" HEAD 2>/dev/null \
        || echo "WARN: base '$SCOPE_REF' 가 HEAD의 조상이 아니다 (분기된 브랜치) — diff가 예상과 다를 수 있다" >&2
      # ⛔ F-628 — merge-base 이후 추적 변경(merge-base → 작업 트리 · 인덱스)과 미추적을 NUL 구분으로 합쳐 센다. 커밋만(BASE...HEAD) 세면
      #    HEAD == base 인 미커밋 리뷰가 0 이 된다. 조회 실패(공통 조상 없음 · git 오류)는 빈 집합 0 이 아니라 11 이다 — 0 은 '대상 없음' 으로 읽힌다.
      #    셸 변수는 NUL 을 버리고 파이프는 git 의 exit 를 가리므로 임시 파일로 받아 명령마다 exit 를 본다
      MB="$(git -C "$CD" merge-base "$SCOPE_REF" HEAD 2>/dev/null)" && [ -n "$MB" ] \
        || die 11 "base '$SCOPE_REF' 와 HEAD 의 merge-base 조회 실패(공통 조상 없음 등) — 변경 파일 수를 0 으로 세지 않는다"
      SCOPE_LIST="$(mktemp "${TMPDIR:-/tmp}/fz-gpt-scope.XXXXXX")" || die 11 "변경 파일 목록 임시 파일 생성 실패(mktemp)"
      { git -C "$CD" diff --name-only -z "$MB" && git -C "$CD" diff --cached --name-only -z "$MB" \
          && git -C "$CD" ls-files --others --exclude-standard -z; } > "$SCOPE_LIST" 2>/dev/null \
        || { rm -f "$SCOPE_LIST"; die 11 "base '$SCOPE_REF' 범위 변경 파일 조회 실패 — 변경 파일 수를 0 으로 세지 않는다"; }
      N_FILES="$(python3 -c 'import sys; print(len({p for p in open(sys.argv[1], "rb").read().split(b"\0") if p}))' "$SCOPE_LIST")" \
        || { rm -f "$SCOPE_LIST"; die 11 "base '$SCOPE_REF' 범위 변경 파일 수 계산 실패"; }
      rm -f "$SCOPE_LIST" ;;
    commit)
      git -C "$CD" rev-parse --verify --quiet "$SCOPE_REF" >/dev/null \
        || die 11 "commit '$SCOPE_REF' 가 존재하지 않는다"
      FILES="$(git -C "$CD" show --name-only --pretty=format: "$SCOPE_REF" 2>/dev/null)" ;;
    uncommitted)
      FILES="$(
        { git -C "$CD" diff --name-only; git -C "$CD" diff --cached --name-only;
          git -C "$CD" ls-files --others --exclude-standard; } 2>/dev/null | sort -u
      )" ;;
  esac
  [ "$SCOPE_KIND" = "base" ] || N_FILES="$(printf '%s\n' "$FILES" | grep -c . || true)"   # base 는 위에서 NUL 구분으로 셌다
  echo "▶ 분석 기준 — branch=$CUR_BRANCH HEAD=$HEAD_SHA scope=$SCOPE_KIND${SCOPE_REF:+ ref=$SCOPE_REF} changed_files=${N_FILES}개"
  [ "$N_FILES" -gt 0 ] || echo "WARN: 변경 파일 0개 — 리뷰 대상이 비어 있다" >&2
fi

# ── 사전 게이트 6: 격리(ISO) — 모든 모드(exec · review · resume)가 ISO 사본 · 격리 CLI 홈 · CLI env 허용 목록으로 돈다(F-1217 · D3).
#    ⛔ 격리를 끄거나 옛 길(실제 CLI 홈 · 디스크 전체 읽기)로 내려가는 env · 플래그는 없다 — 실패는 11(GPT-ISO(<단계>): <사유 낱말>)이다.
#    ⛔ 메시지 · 산출물에 실경로 · 계정 · 메일 값을 싣지 않는다 — gpt_iso.py 의 사유 낱말 · 건수만 옮긴다(ISO · 상태 파일 경로는 TMPDIR 아래다).
#    사용법 · 경로 · 선택 · git 게이트(0~5) **뒤**다 — 복제는 비싸고, 사용법 오류(10) · GPT 미사용(18)이 격리 실패(11)에 가려지지 않게 한다.
#    ⛔ GPT CLI 판정 · CLI env · CLI 고정 인자는 gpt_iso.py 한 곳(cli-probe · cli-env · cli-args)이 낸다 — 자동 로드 시험(autoload-probe)이 같은
#       함수를 쓴다(시험이 재는 호출 = 실제 송신 호출). 래퍼에 같은 규칙을 다시 적지 않는다
[ -f "$ISO_PY" ] || die 11 "GPT-ISO(tool): internal — 격리 도구 scripts/gpt_iso.py 가 없다"
WRAP_TMP="$(mktemp -d "${TMPDIR:-/tmp}/fz-gpt-wrap.XXXXXX" 2>/dev/null)" || die 11 "GPT-ISO(tmp): internal — 래퍼 임시 폴더를 만들지 못했다"
ISO_ERR="$WRAP_TMP/iso.err"
iso_run() {   # gpt_iso.py 하위 명령 — stdout 은 그대로 · stderr(사유 줄 · 건수 줄 — 값 없음)는 받아 두었다가 래퍼 stderr 로 옮긴다(iso_why 가 읽는다)
  local rc
  python3 "$ISO_PY" "$@" 2> "$ISO_ERR"; rc=$?
  cat "$ISO_ERR" >&2 2>/dev/null
  return "$rc"
}
iso_why() {   # 마지막 gpt_iso.py 호출의 사유 낱말('GPT-ISO-FAIL(<n>): <낱말>: …') — 없으면 internal
  local w
  w="$(sed -n 's/^GPT-ISO-[A-Z]*([0-9]*): \([a-z0-9-]*\): .*/\1/p' "$ISO_ERR" 2>/dev/null | head -1)"
  printf '%s' "${w:-internal}"
}
iso_fail() {  # $1=단계 · $2=gpt_iso.py 종료 코드 — 18 = GPT 미사용(격리 인증 파일 없음) · 12 = 자동 로드 시험 rollout 적중 · 그 밖 11
  case "$2" in
    18) gpt_off "격리 인증 파일 없음" "GPT CLI 홈에 auth.json 이 없다 — API 키 env · 자격 증명 저장소 로그인만으로는 격리 호출을 하지 않는다" ;;
    12) die 12 "GPT-LEAK: GPT-ISO($1): $(iso_why) — 판정 집합 적중(측정 실패 — 결과를 쓰지 않는다 · 이미 GPT 로 나갔을 수 있다)" ;;
  esac
  local w e=""; w="$(iso_why)"
  [ "$w" != internal ] || e="$(py_err "$ISO_ERR")"
  die 11 "GPT-ISO($1): $w — 본 호출 전 격리 단계 실패(exit $2)${e:+ · 해석기 stderr: $e}"
}
# GPT CLI 기동 판정(cli-probe — gpt_iso.py _probe_cli · 복제 전) — 홈 아래 PATH 항목을 뺀 PATH 로 GPT CLI 와 그 #! 해석기(env 꼴이면 그 이름)를
#    푼다. 못 찾거나 홈 아래로 풀리면 11 cli-under-home — 홈 아래 설치(nvm 등)는 거른 PATH 로 뜨지 않고, 홈 항목을 남기면 모델이 보는 env 에 홈
#    경로가 든다(완화 · 우회 shim 없음). PATH 앞쪽 CLI(prepare 가 판을 잰 실행 파일)와 다른 실행 파일이면 11 cli-path-mismatch. stdout = 실행 파일
CLI_EXE="$(iso_run cli-probe)" || iso_fail cli $?
case "$CLI_EXE" in /*) ;; *) die 11 "GPT-ISO(cli): internal — GPT CLI 실행 파일 자리를 받지 못했다" ;; esac
# CLI 고정 인자 — 세션 층 고정 default_permissions · 환경 변수 거름 두 -c. 단일 출처 = gpt_iso.py cli-args(한 줄에 argv 하나 · 자동 로드 시험도
#    같은 튜플을 쓴다). ⛔ 세션 고정이 빠지면 부르지 않는다 — 모든 모드 argv 에 한 개(보조 방어 · 5차 실측)
CLI_ARGS_TXT="$(iso_run cli-args)" || iso_fail cli-args $?
CLI_FIXED=()
while IFS= read -r a; do [ -z "$a" ] || CLI_FIXED+=("$a"); done <<< "$CLI_ARGS_TXT"
PIN_RE='default_permissions="([A-Za-z0-9._-]+)"'
[[ "$CLI_ARGS_TXT" =~ $PIN_RE ]] || die 11 "GPT-ISO(cli-args): internal — 세션 고정 인자(default_permissions)가 없다"
PIN_PROFILE="${BASH_REMATCH[1]}"
# 격리 상태 — env FZ_GPT_ISO_STATE(상태 파일)가 있으면 넘긴 쪽(독립 런처)이 만든 ISO 를 확인하고 소유 표지를 잡는다(꼴 · CODEX_HOME 실경로 ==
#    <ISO>/gpt-home · --cd 가 ISO 안 · 남이 잡았으면 11 · 정리는 넘긴 쪽). 없으면 래퍼가 prepare --profile wrapper 로 만들고 EXIT 에 지운다 —
#    CODEX_HOME 이 격리 꼴인데 옆 상태가 없으면(남은 · 지워진 격리 홈) 11 statusless-home. resume 은 앞 호출의 resume 상태 사본으로 잇는다
#    (${PREV_OUT}.iso.json — 없으면 11 resume-legacy · 값 · 세션 UUID 가 다르면 11 resume-mismatch). ISO · cwd 는 상태 파일 내용에서 읽는다
IFS= read -r -d '' ST_PY <<'PY'
import json, os, sys
p = os.path.realpath(sys.argv[1])
with open(p, encoding="utf-8") as fh:
    d = json.load(fh)
print(p)
print(d["iso"])
print(d["cd_iso"])
PY
if [ -n "${FZ_GPT_ISO_STATE:-}" ]; then
  iso_run verify-state "$FZ_GPT_ISO_STATE" --gpt-home "${CODEX_HOME:-}" --cwd "$CD" --owner-pid $$ > /dev/null || iso_fail verify-state $?
  ISO_STATE="$FZ_GPT_ISO_STATE"
else
  if [ -n "${CODEX_HOME:-}" ]; then iso_run check-home "$CODEX_HOME" > /dev/null || iso_fail check-home $?; fi
  PREP=(prepare --profile wrapper --cd "$CD")
  [ "$MODE" != "resume" ] || PREP+=(--resume-state "${PREV_BASE}.iso.json" --session-uuid "$SESSION_ID")
  ISO_STATE="$(iso_run "${PREP[@]}")" || iso_fail prepare $?
  ISO_OWNED=1
  ISO_DIR="${ISO_STATE%.state.json}"   # EXIT 정리 자리 — prepare stdout = <ISO 실경로>.state.json(아래에서 상태 내용과 대조한다)
fi
ST_RES="$(python3 -c "$ST_PY" "$ISO_STATE" 2>/dev/null)" || die 11 "GPT-ISO(state): state-mismatch — 상태 파일을 읽지 못했다"
ISO_STATE="$(printf '%s\n' "$ST_RES" | sed -n 1p)"
ST_ISO="$(printf '%s\n' "$ST_RES" | sed -n 2p)"
ST_CD="$(printf '%s\n' "$ST_RES" | sed -n 3p)"
[ -z "$ISO_OWNED" ] || [ "$ST_ISO" = "$ISO_DIR" ] || die 11 "GPT-ISO(state): state-mismatch — prepare 가 낸 상태 파일 자리와 상태의 격리 폴더가 다르다"
ISO_DIR="$ST_ISO"
if [ -n "$ISO_OWNED" ]; then CLI_CWD="$ST_CD"; else CLI_CWD="$(CDPATH= cd "$CD" 2>/dev/null && pwd -P)"; fi
case "$ISO_STATE" in /*.state.json) ;; *) die 11 "GPT-ISO(state): state-mismatch — 상태 파일 자리가 꼴에 맞지 않는다" ;; esac
case "$ISO_DIR" in /*) ;; *) die 11 "GPT-ISO(state): state-mismatch — 상태에 격리 폴더 자리가 없다" ;; esac
[ -n "$CLI_CWD" ] && [ -d "$CLI_CWD" ] || die 11 "GPT-ISO(state): state-mismatch — 격리 사본 안 작업 폴더를 정하지 못했다"
ISO_GH="$ISO_DIR/gpt-home"
# CLI env 허용 목록(D3 · ISSUE-006 · cli-env — gpt_iso.py _cli_env) — env -i 로 비우고 넘긴다: PATH(홈 아래 항목을 뺀 값) · HOME=ISO home ·
#    CODEX_HOME=ISO gpt-home · USER=LOGNAME=fz · LANG · LC_* · TERM · TMPDIR(계정 낱말 없음은 prepare 사전 검사가 보장). 그 밖(호스트 텔레메트리 ·
#    선택 변수 · GIT_* · API 키)은 넘기지 않는다. cli-env stdout = KEY=VALUE 를 NUL 로 가른 목록(자료 통로)
iso_run cli-env "$ISO_STATE" > "$WRAP_TMP/cli-env" || iso_fail cli-env $?
CLI_ENV=(env -i)
while IFS= read -r -d '' kv; do CLI_ENV+=("$kv"); done < "$WRAP_TMP/cli-env"
case " ${CLI_ENV[*]} " in
  *" CODEX_HOME=$ISO_GH "*) ;;
  *) die 11 "GPT-ISO(cli-env): internal — CLI env 허용 목록이 이 격리 CLI 홈을 가리키지 않는다" ;;
esac
# --add-dir — ISO 사본 안 자리로 바꿔 넘긴다(map — 뿌리 실경로 → 사본). 사본 밖(홈 · 그 밖 실경로)이면 11 adddir-outside — 그 경로를 읽게
#    하려면 복제 대상(--cd 의 git 최상위) 안이어야 한다(ISSUE-006)
ISO_ADD_DIRS=()
for d in ${ADD_DIRS[@]+"${ADD_DIRS[@]}"}; do
  d_real="$(CDPATH= cd "$d" 2>/dev/null && pwd -P)" || die 11 "GPT-ISO(add-dir): adddir-outside — --add-dir 가 폴더가 아니다"
  d_iso="$(printf '%s' "$d_real" | iso_run map "$ISO_STATE")" || iso_fail add-dir $?
  case "$d_iso" in
    "$ISO_DIR"/*) [ -d "$d_iso" ] || die 11 "GPT-ISO(add-dir): adddir-outside — --add-dir 의 사본 자리가 없다(무시되거나 복제되지 않은 폴더)" ;;
    *) die 11 "GPT-ISO(add-dir): adddir-outside — --add-dir 가 격리 사본 밖이다(복제 대상 --cd 의 git 최상위 안 폴더만 받는다)" ;;
  esac
  ISO_ADD_DIRS+=("$d_iso")
done

# ── 사전 게이트 7: 격리 권한 프로필 — 쓰기 금지 · 읽기 범위는 격리 config(<ISO>/gpt-home/config.toml)의 프로필이 맡는다. 래퍼는 샌드박스 모드 ·
#    읽기 범위 -c 를 넘기지 않으므로(넘기면 프로필의 경로 deny 를 덮는다 — F-348) 호출 전에 그 프로필을 본다(옛 --config-permissions 게이트를
#    모든 모드로 넓혔다): 첫 table 앞 default_permissions 가 세션 고정과 같은 이름(뒤에 두면 앞 table 의 키가 된다 — S11 ⑦ R11) · `extends` 키
#    없음(read-only 확장은 디스크 전체 읽기에서 출발한다) · 권한 표는 <프로필>.filesystem · <프로필>.network 뿐(배열 표 꼴 · 최상위 인라인 표 거부) ·
#    filesystem 은 read · deny 항목만(쓰기 항목 0 · 판정할 수 없는 줄도 거부) · ":minimal" = "read" 있음 · read 항목은 :minimal · ISO 아래 ·
#    Homebrew 접두(상태의 hb_prefix)뿐(루트 · 홈 read 거부 — 재사용 상태는 이 프로세스가 만들지 않은 config 다) · network 표는 enabled = false 하나.
IFS= read -r -d '' PERMS_PY <<'PY'
import json, re, sys


def fail(msg):
    print(msg)
    sys.exit(1)


try:
    with open(sys.argv[1], encoding="utf-8") as fh:
        t = fh.read()
    with open(sys.argv[3], encoding="utf-8") as fh:
        st = json.load(fh)
except (OSError, ValueError):
    fail("격리 config · 상태 파일을 읽지 못했다")
name = sys.argv[2]
iso = st.get("iso") if isinstance(st, dict) else None
hb = st.get("hb_prefix") if isinstance(st, dict) else None
if not isinstance(iso, str) or not iso.startswith("/"):
    fail("상태 파일에 격리 폴더 자리가 없다")
head = re.split(r"(?m)^\s*\[", t, maxsplit=1)[0]
m = re.search(r'(?m)^default_permissions\s*=\s*"([^"]+)"\s*$', head)
if not m or m.group(1) != name:
    fail("default_permissions 가 첫 table 앞에 없거나 세션 고정과 다른 프로필이다")
key = r"""(?:[A-Za-z0-9_-]+|"(?:[^"\\\n]|\\.)*"|'[^'\n]*')"""
word = r"""(?:extends|"extends"|'extends')"""
if re.search(rf"(?m)^[ \t]*(?:{key}[ \t]*\.[ \t]*)*{word}[ \t]*=", t) or re.search(rf"[{{,][ \t]*{word}[ \t]*=", t):
    fail("권한 표에 extends 키가 있다 — read-only 확장은 디스크 전체 읽기에서 출발한다")
heads = [(br, re.sub(r"\s", "", h)) for br, h in re.findall(r"(?m)^[ \t]*(\[\[?)([^\]\n]*)\]", t)]
allowed = {"permissions." + name + ".filesystem", "permissions." + name + ".network"}
if any(re.match(r"""["']?permissions""", h) and (br == "[[" or h not in allowed) for br, h in heads) \
        or re.search(r"""(?m)^[ \t]*["']?permissions["']?[ \t]*[.=]""", head):
    fail("권한 표가 허용 꼴(<프로필>.filesystem · <프로필>.network) 밖이다")


def section(sub):
    s = re.search(r"(?ms)^[ \t]*\[[ \t]*permissions[ \t]*\.[ \t]*" + re.escape(name)
                  + r"[ \t]*\.[ \t]*" + sub + r"[ \t]*\][ \t]*$(.*?)(?=^[ \t]*\[|\Z)", t)
    if s is None:
        return None
    return [x.strip() for x in s.group(1).splitlines() if x.strip() and not x.strip().startswith("#")]


fs = section("filesystem")
if fs is None:
    fail("권한 프로필의 filesystem 표가 없다")
row_re = re.compile(r'("(?:[^"\\]|\\.)*")[ \t]*=[ \t]*"(read|deny)"')
minimal = False
for s in fs:
    rm = row_re.fullmatch(s)
    if not rm:
        fail("권한 프로필 filesystem 표에 read · deny 가 아닌 항목(쓰기 등)이나 판정할 수 없는 줄이 있다")
    try:
        k = json.loads(rm.group(1))
    except ValueError:
        fail("권한 프로필 filesystem 표에 판정할 수 없는 경로 키가 있다")
    if rm.group(2) != "read":
        continue
    if k == ":minimal":
        minimal = True
    elif not (k == iso or k.startswith(iso + "/") or (isinstance(hb, str) and hb and k == hb)):
        fail("권한 프로필 filesystem 표에 허용 목록(:minimal · 격리 폴더 아래 · Homebrew 접두) 밖 읽기 항목이 있다(루트 · 홈 등)")
if not minimal:
    fail('권한 프로필 filesystem 표에 ":minimal" = "read" 가 없다')
net = section("network")
if not net or any(re.fullmatch(r"enabled[ \t]*=[ \t]*false", x) is None for x in net):
    fail("권한 프로필 network 표가 enabled = false 하나가 아니다(망을 연다)")
PY
PERMS_ERR="$(python3 -c "$PERMS_PY" "$ISO_GH/config.toml" "$PIN_PROFILE" "$ISO_STATE" 2> "$WRAP_TMP/perms.err")" \
  || die 11 "GPT-ISO(profile): ${PERMS_ERR:-권한 프로필 판정 실패 · 해석기 stderr: $(py_err "$WRAP_TMP/perms.err")} — GPT CLI 를 부르지 않았다"

# ⛔ 공용 ARGS에는 **review·exec 양쪽이 수용하는 플래그만** 넣는다 (F-015).
#    `-C/--cd` 와 `--add-dir` 는 `codex exec review` 가 거부한다 → exec 전용 배열로 분리.
#    검증: scripts/check-gpt-flags.sh (양 서브커맨드 --help 전수 대조)
# ⛔ 쓰기 금지 · 읽기 범위 — fz GPT 호출은 검증 전용이고 프롬프트 문구는 경계가 아니다 → 격리 config 의 권한 프로필(허용 목록 · 쓰기 항목 0 ·
#    사전 게이트 7)이 맡는다. 래퍼는 샌드박스 모드 · 읽기 범위 -c 를 넘기지 않는다 — 넘기면 프로필의 경로 deny 를 덮는다(F-348 · 실측 09-28).
# ⛔ 고정 인자(CLI_FIXED — gpt_iso.py cli-args)는 모든 모드 · --config-permissions 에 늘 넣는다(F-1224 — 옛 `ARGS=()` 가 거름까지 지웠다):
#    · 세션 층 고정 default_permissions — 대상 사본 하위 층 설정이 프로필을 바꾸는 길의 보조 방어(5차 실측 · 주 방어 = 신뢰하지 않은 프로젝트)
#    · F-811 환경 변수 거름 두 -c — GPT CLI 는 기본값으로 환경 변수를 거르지 않는다(shell_environment_policy.ignore_default_excludes 기본 true).
#      GPT 가 돌린 명령의 출력(시험 도구가 환경을 통째로 찍음)으로 토큰이 GPT 서버에 나갔다 → 기본 제외(*KEY* · *SECRET* · *TOKEN*)를 켜고 더
#      뺀다. CLI env 는 이미 허용 목록뿐이지만(env -i) 거름은 남긴다. 세 실행 꼴(exec · review · resume)이 이 배열을 같이 쓴다
ARGS=("${CLI_FIXED[@]}")
# ⛔ 모델·effort 는 값이 있을 때만 넘긴다 — 비면 격리 config(prepare 가 실제 config.toml 에서 옮긴 모델 키) 그대로다. 모든 모드 · --config-permissions 가 같이 받는다.
#    `-c` 값은 TOML 로 읽힌다 → 모델은 큰따옴표로 감싼 TOML 문자열이다(숫자처럼 보이는 slug 오파싱 방지). 값은 MODEL_RE 를 통과한 것뿐이라
#    따옴표·역슬래시가 없다. 모델도 `-c` 층으로 넘긴다 — exec · review · resume 가 모두 받으므로 서브커맨드별 모델 플래그 지원에 기대지 않는다.
[ -n "$MODEL" ] && ARGS+=(-c "model=\"$MODEL\"")
# ⛔ review 모드는 config 의 `review_model` 이 있으면 그것을 `model` 보다 먼저 쓴다(GPT CLI 설정 키 — 2026-09-30 GPT 리뷰 지적 · 바이너리
#    설정 필드 목록 실측). 모델을 넘길 때 함께 덮지 않으면 선택이 review·check·final 에서 조용히 빠지고 GPT-CHOICE 표시와 실제가 갈린다.
[ -n "$MODEL" ] && [ "$MODE" = "review" ] && ARGS+=(-c "review_model=\"$MODEL\"")
[ -n "$EFFORT" ] && ARGS+=(-c "model_reasoning_effort=$EFFORT")
[ -n "$SKIP_FLAG" ] && ARGS+=("$SKIP_FLAG")
# ⛔ -o · --output-schema 는 ISO io/ 자리다(호스트 산출물과 분리 · ISSUE-006) — 스키마는 사본을 넘기고(송신 전 검사가 그 본문을 본다) 결과는 사후
#    게이트가 실경로로 되돌려(unmap) --out 으로 옮긴다. 재사용 ISO 에 앞 호출 결과가 남지 않게 지우고 시작한다
ISO_SCHEMA="" ISO_OUT="$ISO_DIR/io/out"
rm -f "$ISO_OUT"
if [ -n "$SCHEMA" ]; then
  ISO_SCHEMA="$ISO_DIR/io/schema.json"
  cp "$SCHEMA" "$ISO_SCHEMA" || die 11 "GPT-ISO(schema): internal — 응답 스키마를 격리 io/ 에 복사하지 못했다"
  ARGS+=(--output-schema "$ISO_SCHEMA")
fi
[ -n "$EPHEMERAL" ] && ARGS+=("$EPHEMERAL")
ARGS+=(-o "$ISO_OUT")

LOG="${OUT}.stream.log"
# 세션 루트의 rollout 목록 — 루트를 호스트에서 한 번 실경로로 풀고(링크면 따라간다 · find -H) 그 아래 rollout-*.jsonl 경로를 줄마다 낸다(없으면
#    빈 목록). resume 증분 기준 · resume 씨앗 · 사후 송신 스캔이 같은 판독을 쓴다(ISSUE-005)
roll_list() {
  local root
  root="$(CDPATH= cd "$1" 2>/dev/null && pwd -P)" || return 0
  find -H "$root" -type f -name 'rollout-*.jsonl' 2>/dev/null | LC_ALL=C sort
}
PRE_ROLL=""
if [ "$MODE" = "resume" ]; then   # 호출 행 · 사후 송신 스캔의 증분 기준 — 부모 run 이 남긴 사건을 이번 호출로 세지 않는다
  # 래퍼가 만든 새 ISO 면 앞 호출이 게시한 ${PREV_OUT}${RESUME_ROLL}/ 의 그 세션 rollout(정확히 하나)을 같은 상대 자리로 들인다(실제 홈 세션
  #    폴더는 링크하지도 읽지도 않는다). 재사용 상태(FZ_GPT_ISO_STATE)면 그 ISO 세션 루트에 이미 있다
  if [ -n "$ISO_OWNED" ]; then
    SEED_DIR="${PREV_BASE}${RESUME_ROLL}"
    SEED="$(roll_list "$SEED_DIR" | grep -E "/rollout-[^/]*${SESSION_ID}\.jsonl\$")"
    SEED_ROOT="$(CDPATH= cd "$SEED_DIR" 2>/dev/null && pwd -P)"
    [ -n "$SEED" ] && [ "$(printf '%s\n' "$SEED" | grep -c .)" -eq 1 ] && [ -n "$SEED_ROOT" ] \
      || die 11 "GPT-ISO(resume): resume-rollout — 앞 호출 산출물(\${PREV_OUT}${RESUME_ROLL}/)에 그 세션 rollout 이 정확히 하나가 아니다"
    SEED_REL="${SEED#"$SEED_ROOT"/}"
    { mkdir -p "$ISO_GH/sessions/$(dirname "$SEED_REL")" && cp "$SEED" "$ISO_GH/sessions/$SEED_REL"; } \
      || die 11 "GPT-ISO(resume): internal — 세션 rollout 을 격리 홈에 들이지 못했다"
  fi
  PRE_ROLL="$(roll_list "$ISO_GH/sessions" | grep -E "/rollout-[^/]*${SESSION_ID}\.jsonl\$")"
  [ -n "$PRE_ROLL" ] && [ "$(printf '%s\n' "$PRE_ROLL" | grep -c .)" -eq 1 ] \
    || die 11 "GPT-ISO(resume): resume-rollout — 격리 홈 세션 루트에 그 세션 rollout 이 정확히 하나가 아니다"
  PRE_BYTES="$(wc -c < "$PRE_ROLL" | tr -d ' ')"
fi
rm -f "$OUT" "${OUT}.session" "${OUT}.sent.txt"   # 실패 시 이전 성공 run 의 session 이 남아 resume 이 엉뚱한 세션을 잇지 않게 (resume 의 SESSION_ID 는 위에서 이미 읽었다) · 보낸 본문 기록도 이번 run 것만 남긴다

# ── 스킬 본문 판정 · 주입 (A2-03 · F-335) — exec·resume 는 판정, 주입은 --inject-skill(exec) 하나만
# ⛔ 본문을 호출부가 마커 없이 `cat` 으로 넣고 --gpt-skill-path 만 넘기는 호출(resume 교차 · 외부 호출부 — 호출 계약의 exec 는 --inject-skill)은
#    판정만 받는다. 멱등 판정은 마커가 아니라 **본문 전체**가 이미 있는가다. 제목 기반 판정은 쓰지 않는다 — 번들 스킬 6개 모두 첫 제목
#    다음 줄이 `## Role` 이라 구별되지 않고, 과제 문구에 제목이 우연히 들어가면 본문 없이 injected=1 로 집계된다(GPT R-A 검토 011·2라운드 009).
#    형식이 다른 사본이 이미 있으면 두 번 들어간다 — 역할 지시가 빠지는 것보다 낫다.
# ⛔ INJECTED = 최종 프롬프트에 본문이 들어 있는가(래퍼가 넣었든 호출부가 넣었든 1). review 는 프롬프트가 없어 항상 0.
#    ⛔ 판정을 빼면 cat 으로 넣는 호출이 injected=0 이 되어 SC-1 집계(injected=1 인 호출만 스킬 사용)가 무너진다.
# ⛔ 프롬프트는 여기서(cd **전에**) 읽는다 — 상대 경로가 서브셸 cwd 기준으로 풀리면 사전 게이트가 본 파일과 다른 파일을 읽는다.
INJECTED=0
PROMPT_TEXT=""
if [ "$MODE" != "review" ]; then
  PROMPT_TEXT="$(cat "$PROMPT_FILE")"
  if [ -n "$SKILL_SRC" ]; then
    SKILL_BODY="$(cat "$SKILL_SRC")" || die 11 "스킬 본문을 읽지 못했다: $SKILL_SRC"
    if [[ "$PROMPT_TEXT" == *"$SKILL_BODY"* ]]; then
      INJECTED=1
    elif [ -n "$INJECT_SKILL" ]; then
      SKILL_NAME="$(basename "$(dirname "$INJECT_SKILL")")"
      # ⛔ 폴더 절대경로를 싣는다 — 주입된 본문은 자기 위치를 모르므로 로더 줄의 references/… 를 풀 수 없다(S12 후속)
      # ⛔ 그 폴더는 ISO 격리 홈의 스킬 사본(gpt-home/skills/<이름> — 프로필이 gpt-home 아래에서 읽기로 여는 유일한 자리)이다. 원본 자리는
      #    샌드박스 밖이라 GPT 가 읽지 못하고 경로가 사용자 값을 담는다. 링크는 대상 내용으로 복사한다(copy_skills 와 같은 관례 — ISO 안 링크는
      #    인증 하나 · 송신 전 검사가 사본을 본다). 원본이 이미 이 ISO 의 스킬 사본 아래면(독립 런처 재사용 상태의 skills/fz-<역할>) 복사하지
      #    않고 그 자리를 쓴다 — 자기 자리로 복사하면 rm 이 원본부터 지운다. ISO 를 품거나 ISO 안 스킬 사본 밖인 폴더는 11 skill-source(복사하면
      #    gpt-home/auth.json 링크 대상까지 모델이 읽는 자리로 들어간다)
      SKILL_SRC_DIR="$(CDPATH= cd "$(dirname "$INJECT_SKILL")" 2>/dev/null && pwd -P)" \
        || die 11 "GPT-ISO(skill): internal — 주입 스킬 폴더를 풀지 못했다"
      SKILLS_ROOT="$(CDPATH= cd "$ISO_GH/skills" 2>/dev/null && pwd -P)" \
        || die 11 "GPT-ISO(skill): internal — 격리 홈 스킬 폴더(gpt-home/skills)가 없다"
      case "$SKILL_SRC_DIR/" in
        "$SKILLS_ROOT"/?*) SKILL_DIR="$SKILL_SRC_DIR" ;;
        "$ISO_DIR"/*) die 11 "GPT-ISO(skill): skill-source — 주입 스킬 폴더가 격리 폴더 안 스킬 사본 밖이다" ;;
        *)
          case "$ISO_DIR/" in "$SKILL_SRC_DIR"/*) die 11 "GPT-ISO(skill): skill-source — 주입 스킬 폴더가 격리 폴더를 품는다" ;; esac
          case "$SKILL_NAME" in ''|.|..|/) die 11 "GPT-ISO(skill): internal — 주입 스킬 폴더 이름을 정할 수 없다" ;; esac
          SKILL_DIR="$SKILLS_ROOT/$SKILL_NAME"
          { rm -rf "$SKILL_DIR" && cp -RL "$SKILL_SRC_DIR" "$SKILL_DIR"; } \
            || die 11 "GPT-ISO(skill): internal — 주입 스킬 폴더를 격리 홈에 복사하지 못했다" ;;
      esac
      PROMPT_TEXT="[fz-gpt-skill-injected] ${SKILL_NAME} (${SKILL_DIR}) — 아래는 역할 스킬 본문이다(래퍼 주입) · 본문의 상대 경로(references/…)는 이 폴더 기준
${SKILL_BODY}

---

${PROMPT_TEXT}"
      INJECTED=1
    fi
  fi
fi

# ── 사전 게이트 8: 송신 전 검사(D3 ⓐ~ⓕ) — 모델로 가는 입력을 판정 집합(gpt_iso.py ids — 사용자 실제 값 · 일반 캡처 정책 아님 · M4)으로 본다.
#    하나라도 걸리면 11(GPT-ISO(preflight-<종류>))이고 CLI 를 부르지 않는다. 입력이 있을 때만 부른다(제목 없음 · 스키마 없음 · 빈 자동 로드 행은 건너뛴다).
#    ⓐ 최종 PROMPT_TEXT 를 map(뿌리 실경로 → ISO 사본 · 남은 홈 꼴 → 자리표시 · 메일은 그대로)한 본문 = 실제로 보내는 글 · 응답 스키마 사본 본문
#    ⓑ review 제목(map) · --base · --commit 값 ⓒ CLI 자동 로드 입력 ⓓ 주입 스킬 사본 ⓔ cd · 스킬 · --add-dir · 권한 목록(격리 config) 경로 ⓕ CLI env 값
SEND_PROMPT="" SEND_TITLE=""
SENT_TXT="$WRAP_TMP/sent.txt"
if [ "$MODE" != "review" ]; then
  printf '%s' "$PROMPT_TEXT" | iso_run map "$ISO_STATE" > "$SENT_TXT" || iso_fail map $?
  iso_run preflight "$ISO_STATE" --kind prompt --file "$SENT_TXT" || iso_fail preflight-prompt $?
  SEND_PROMPT="$(cat "$SENT_TXT")"
elif [ -n "$TITLE" ]; then
  printf '%s' "$TITLE" | iso_run map "$ISO_STATE" > "$SENT_TXT" || iso_fail map $?
  SEND_TITLE="$(cat "$SENT_TXT")"
fi
if [ -n "$ISO_SCHEMA" ]; then
  iso_run preflight "$ISO_STATE" --kind schema --file "$ISO_SCHEMA" || iso_fail preflight-schema $?
fi
TITLE_VALUES=()
[ -z "$SEND_TITLE" ] || TITLE_VALUES+=("--value=$SEND_TITLE")
[ -z "$SCOPE_REF" ] || TITLE_VALUES+=("--value=$SCOPE_REF")
if [ "${#TITLE_VALUES[@]}" -gt 0 ]; then
  iso_run preflight "$ISO_STATE" --kind title "${TITLE_VALUES[@]}" || iso_fail preflight-title $?
fi
if [ -n "$SKILL_DIR" ]; then
  iso_run preflight "$ISO_STATE" --kind skill --file "$SKILL_DIR" || iso_fail preflight-skill $?
fi
PATH_VALUES=("--value=$CLI_CWD")
[ -z "$SKILL_DIR" ] || PATH_VALUES+=("--value=$SKILL_DIR")
for d in ${ISO_ADD_DIRS[@]+"${ISO_ADD_DIRS[@]}"}; do PATH_VALUES+=("--value=$d"); done
iso_run preflight "$ISO_STATE" --kind paths "${PATH_VALUES[@]}" --file "$ISO_GH/config.toml" || iso_fail preflight-paths $?
# ⓕ — CLI 로 넘길 env 값(CLI_ENV 의 KEY=VALUE 중 값 몫)을 --value 로 넘겨 래퍼 env 에서 검사한다 — 판정 집합(ids)이 다른 송신 전 검사와
#    같은 HOME 으로 구해진다(CLI env 아래에서 돌리면 HOME = ISO 가짜 홈이라 호출자 $HOME 꼴이 판정 집합에서 빠진다)
ENV_VALUES=()
for kv in "${CLI_ENV[@]:1}"; do ENV_VALUES+=("--value=${kv#*=}"); done
iso_run preflight "$ISO_STATE" --kind env "${ENV_VALUES[@]}" || iso_fail preflight-env $?
# ⓒ 자동 로드 입력 — 설치 CLI 판의 자동 로드 표 행(출하 · 사용자 로컬)이 가리키는 이 ISO 의 자리 전부. 두 표에 없는 판(3)이면 자동 로드 시험
#    (autoload-probe — ⛔ 모델 호출 1회 · 합성 표지만)을 한 번 돌고 다시 찾는다. 그래도 없거나 시험이 실패하면 11(자동 로드 입력 미확인 판 ·
#    ISSUE-001 · M8). 시험 증거는 gpt_iso.py 기본 자리(로컬 자동 로드 표 옆 gpt-autoload-evidence/ — 출력 폴더 정리에 지워지지 않는다) · 행은
#    사용자 로컬 표에 쓴다(설치 트리는 바꾸지 않는다). stderr 머리 GPT-ISO-AUTOLOAD: 가 그 모델 호출을 알린다(gpt-calls.tsv 행은 래퍼 호출 하나뿐)
AL_JSON="$(iso_run autoload-lookup "$ISO_STATE")"; AL_RC=$?
if [ "$AL_RC" -eq 3 ]; then
  echo "GPT-ISO-AUTOLOAD: 설치 GPT CLI 판이 두 자동 로드 표에 없다 — 자동 로드 시험(합성 표지 · 모델 호출 1회)을 먼저 돈다" >&2
  iso_run autoload-probe "$ISO_STATE" > /dev/null || iso_fail autoload-probe $?
  AL_JSON="$(iso_run autoload-lookup "$ISO_STATE")"; AL_RC=$?
fi
[ "$AL_RC" -eq 0 ] || iso_fail autoload-lookup "$AL_RC"
AL_LIST="$(printf '%s' "$AL_JSON" | python3 -c 'import json, sys; print("\n".join(json.load(sys.stdin)["files"]))' 2>/dev/null)" \
  || die 11 "GPT-ISO(autoload-lookup): autoload-table — 자동 로드 자리 목록을 읽지 못했다"
AL_FILES=()
while IFS= read -r f; do [ -z "$f" ] || AL_FILES+=(--file "$f"); done <<< "$AL_LIST"
if [ "${#AL_FILES[@]}" -gt 0 ]; then
  iso_run preflight "$ISO_STATE" --kind autoload "${AL_FILES[@]}" || iso_fail preflight-autoload $?
fi
# ③ (나) 실제로 보낸 가린 본문 — 호출 직전에 남긴다(감사는 이 파일 해시를 쓴다 · exec · resume = map 한 프롬프트 · review = map 한 제목 · 없으면 남기지 않는다)
if [ -s "$SENT_TXT" ]; then
  { cp "$SENT_TXT" "${OUT}.sent.txt.part.$$" && mv -f "${OUT}.sent.txt.part.$$" "${OUT}.sent.txt"; } \
    || { rm -f "${OUT}.sent.txt.part.$$"; die 11 "GPT-ISO(sent): internal — 보낸 본문 기록(\${OUT}.sent.txt)을 쓰지 못했다"; }
fi

# ── 적용값 표시 — 호출 직전 stderr 한 줄(스트림 로그 $LOG 가 아니다). 출처 config 인 필드는 config.toml 최상위 값을 같은 폴더
#    gpt-choice.sh config 로 읽는다(판독 규칙 한 곳 · 모르면 '?'). CLI 와 같은 CODEX_HOME(ISO gpt-home — 실제 config.toml 에서 옮긴 모델 키)을 읽으므로 실제로 쓰일 config 다.
#    get 판독과 같이 stdout 만 읽는다 — 표시용이라 실패해도 멈추지 않고 '?' 로 적는다.
# ⛔ 이 줄에 WARN · GATE-PASS · GATE-FAIL · --gpt-skill-path 를 쓰지 않고 행머리를 'model:' 로 두지 않는다 — 소비자가 그 토큰으로 판정한다
#    (예: skill-inject 의 WARN.*--gpt-skill-path · failure-injection 의 GATE-PASS/GATE-FAIL).
SHOW_MODEL="$MODEL" SHOW_EFFORT="$EFFORT"
if [ -z "$MODEL" ] || [ -z "$EFFORT" ]; then
  CFG_OUT="$(CODEX_HOME="$ISO_GH" bash "$(dirname "$0")/gpt-choice.sh" config 2>/dev/null)" || CFG_OUT=""
  CFG_MODEL="?" CFG_EFFORT="?"
  if [[ "$CFG_OUT" =~ $CHOICE_RE ]]; then CFG_MODEL="${BASH_REMATCH[1]}"; CFG_EFFORT="${BASH_REMATCH[2]}"; fi
  [ -n "$SHOW_MODEL" ] || SHOW_MODEL="$CFG_MODEL"
  [ -n "$SHOW_EFFORT" ] || SHOW_EFFORT="$CFG_EFFORT"
fi
echo "GPT-CHOICE model=$SHOW_MODEL ($MODEL_SRC) effort=$SHOW_EFFORT ($EFFORT_SRC)$CHOICE_DRIFT" >&2

# ── 진행 감시 (F-364 · F-147) — CLI 를 백그라운드로 띄우고 그 호출의 스트림 로그($LOG) 크기를 1초마다 잰다(guard_wait).
#    크기가 IDLE_SEC 번 연속 그대로면 CLI 자손 트리를 TERM → 2초 → KILL 하고 사후 게이트가 exit 12(사유 토큰 GPT-IDLE)로 끝낸다.
#    ⛔ 생존 신호는 이 호출의 $LOG 크기(wc -c) 하나다 — GPT 세션 기록 파일의 성장은 어느 호출의 것인지 가를 수 없어 쓰지 않는다
#       (동시 호출이 같은 세션 폴더에 쓴다). ${OUT}.session 은 위에서 지웠고 성공 뒤에만 쓴다.
#    ⛔ CLI 는 래퍼 프로세스 그룹 안에 둔다 — setpgrp · `kill -- -$$` 금지. 독립 런처의 시간 초과는 래퍼 그룹째 죽인다
#       (gpt_independent.sh 감시자 — CLI 를 새 그룹에 두면 닿지 않는다). `kill -- -$$` 는 Lead 가 Bash 도구로 직접 부를 때 도구의 그룹까지 죽인다.
#       그래서 그룹이 아니라 pid 트리를 걷는다.
#    ⛔ 목록은 TERM **전에** 모은다 — TERM 으로 부모가 죽으면 TERM 을 무시한 자손이 pid 1 아래로 옮겨가 다시 걸어도 보이지 않는다.
#       KILL 은 그 목록 ∪ 남은 pid 의 새 자손이다.
#    ⛔ 경과는 벽시계가 아니라 `sleep 1` 반복 횟수다 — 부하로 루프가 늦으면 늦게 끊는 쪽이다(일찍 끊지 않는다).
#       [미검증: 실 CLI 가 SIGTERM 에 세션을 정리하는지 · 시스템 수면 중 sleep 이 흐르는지 — shim 으로만 쟀다]
#    기본 900초 근거: 정상 종료 run 의 같은 턴 무출력 최장 456초(스트림에 보이는 사건 기준) · 600초 초과 0 [미검증: 꼬리 정체 · stream.log 성장 간격]
#      반례(같은 측정 M3): 09-25 한 쌍이 1029 · 973 · 912 · 910초 무출력 간격 뒤 task_complete 없이 끝났다 — 900 이면 첫 간격에서 끊긴다.
#      그것이 정체였는지 정상이었는지는 [미검증](수면 · API 지연 · 모델 정체 구분 불가). 'reasoning summaries: none' 이라 추론 중에는
#      로그가 늘지 않는다 — 긴 추론이 예상되는 호출은 그 호출만 FZ_GPT_IDLE_SEC 를 올린다(modules/gpt-strategy.md GPT-IDLE 행)
IDLE_KILLED=""
tree_pids() {   # $1=pid — 자손부터 자기까지
  local c
  for c in $(pgrep -P "$1" 2>/dev/null); do tree_pids "$c"; done
  echo "$1"
}
guard_wait() {  # $1=백그라운드 CLI pid — 끝날 때까지 기다리고 그 종료코드를 돌려준다
  local pid="$1" last="" cur idle=0 pids more p rc
  while kill -0 "$pid" 2>/dev/null; do
    sleep 1
    cur="$(wc -c < "$LOG" 2>/dev/null | tr -d ' ')"
    if [ "$cur" != "$last" ]; then last="$cur"; idle=0; else idle=$((idle + 1)); fi
    if [ "$IDLE_SEC" -gt 0 ] && [ "$idle" -ge "$IDLE_SEC" ] && kill -0 "$pid" 2>/dev/null; then
      IDLE_KILLED="$idle"; pids="$(tree_pids "$pid")"
      kill -TERM $pids 2>/dev/null; sleep 2
      more=""; for p in $pids; do more="$more $(tree_pids "$p")"; done
      kill -KILL $pids $more 2>/dev/null
      break
    fi
  done
  wait "$pid"; rc=$?
  return "$rc"
}

# ── 호출 (hygiene §1 stdin close · §3 -o · §7 `--` 구분자) — 세 경로 모두 백그라운드 + guard_wait
#    ⛔ cwd = ISO 사본 안 --cd 대응 자리 · env = 허용 목록뿐(env -i — 사전 게이트 6 의 CLI_ENV) · 실행 파일 = 거른 PATH 로 푼 GPT CLI(CLI_EXE)
roll_list "$ISO_GH/sessions" > "$WRAP_TMP/pre-roll.lst"   # 사후 송신 스캔이 이번 호출에 생긴 rollout(주 · 하위)을 가르는 기준
if [ "$MODE" = "review" ]; then
  [ -z "$SEND_TITLE" ] || ARGS+=(--title "$SEND_TITLE")
  # ⛔ review 는 `-C` 를 받지 않는다 → 서브셸 cwd 전환으로 작업 디렉토리를 확보한다.
  #    ( ) 안에서만 cd 하므로 호출자 cwd 는 불변이다.
  ( cd "$CLI_CWD" && "${CLI_ENV[@]}" "$CLI_EXE" exec review "${ARGS[@]}" "${SCOPE_ARGS[@]}" < /dev/null ) > "$LOG" 2>&1 &
  guard_wait $!
elif [ "$MODE" = "resume" ]; then
  # ⛔ resume 뒤에는 `-C`·`--add-dir` 를 둘 수 없고 이 래퍼는 앞자리에도 넘기지 않는다 → review 와 같이 서브셸 cwd 전환. 프롬프트는 위 주입 단계에서 cd 전에 읽고 송신 전 검사에서 map 했다.
  ( cd "$CLI_CWD" && "${CLI_ENV[@]}" "$CLI_EXE" exec resume "${ARGS[@]}" -- "$SESSION_ID" "$SEND_PROMPT" < /dev/null ) > "$LOG" 2>&1 &
  guard_wait $!
else
  EXEC_ARGS=(-C "$CLI_CWD")
  for d in ${ISO_ADD_DIRS[@]+"${ISO_ADD_DIRS[@]}"}; do EXEC_ARGS+=(--add-dir "$d"); done
  ( cd "$CLI_CWD" && "${CLI_ENV[@]}" "$CLI_EXE" exec "${EXEC_ARGS[@]}" "${ARGS[@]}" -- "$SEND_PROMPT" < /dev/null ) > "$LOG" 2>&1 &
  guard_wait $!
fi
GPT_EXIT=$?

# ── 사후 비밀값 검사(F-811) — 필터 밖 경로로 샌 값을 잡는다. 이름이 KEY · SECRET · TOKEN · PASS · CREDENTIAL 꼴인 환경 변수의 값(8자 이상)이
#    CLI 출력(ISO io/ — 사후 게이트를 지나면 --out 이 된다) · 스트림 로그에 있으면 그 자리에서 가리고 측정 실패. ⛔ 값은 출력하지 않는다(건수만). 검사를 못 돌리면 통과가 아니다
SECRET_HITS="$(python3 -c '
import os, re, sys
pat = re.compile(r"KEY|SECRET|TOKEN|PASS|CREDENTIAL", re.I)
vals = {v.encode() for k, v in os.environ.items() if pat.search(k) and len(v) >= 8}
hits = 0
for f in sys.argv[1:]:
    try:
        b = open(f, "rb").read()
    except OSError:
        continue
    o = b
    for v in vals:
        if v in b:
            hits += 1
            b = b.replace(v, b"[REDACTED]")
    if b != o:
        open(f, "wb").write(b)
print(hits)
' "$ISO_OUT" "$LOG" 2>/dev/null)" || SECRET_HITS=""
case "$SECRET_HITS" in
  0) ;;
  ''|*[!0-9]*) die 12 "GPT-SECRET-UNCHECKED: 사후 비밀값 검사를 돌리지 못했다(측정 실패 — 결과를 쓰지 않는다). log: $LOG" ;;
  *) die 12 "GPT-SECRET: 비밀 꼴 환경 변수 값 ${SECRET_HITS}건이 산출물에 있어 그 자리에서 가렸다(측정 실패 — 이미 GPT 로 나갔을 수 있다 · 값 재발급을 확인한다). log: $LOG" ;;
esac

# ── gpt-skill 실사용 계측 (기록 전용) — 열: ts / mode / requested / resolved / fallback / exit / injected / cli_version (헤더 없음)
#    requested = --gpt-skill(없으면 -). resolved = SKILL.md 경로(--gpt-skill-path, 없으면 --inject-skill). 빈 값이면 일반 프롬프트
#    폴백이므로 fallback=1. ⛔ review 는 fallback='-' — 프롬프트가 없어 폴백 개념이 없고 스킬은 CLI 암묵 호출로만 뜬다(XA:A-5).
#    injected = 최종 프롬프트에 스킬 본문이 들어 있는가 — SC-1 은 이 열이 1 인 호출만 "스킬 사용" 으로 센다. review 는 항상 0.
#    ⛔ 열은 **뒤에만** 붙인다(헤더 없는 TSV — 앞 열 위치를 바꾸면 옛 행과 섞인다). cli_version 조회 실패는 `-`.
#    ⛔ exit 열은 **gpt 종료코드**다 — 사후 게이트 12~14(측정 실패)는 반영되지 않는다.
#    9열 end = 진행 감시가 CLI 를 끝냈으면 `idle`, 아니면 `-` — exit 열(143 · 137 같은 신호값)만으로는 CLI 스스로의 실패와 가를 수 없다.
#    ⛔ 로그 실패는 exit 계약(10~14)을 바꾸지 않는다. 디렉토리 부재 시 조용히 건너뛴다.
TELEMETRY_DIR="${FZ_TELEMETRY_DIR:-${HOME:-}/.fz/telemetry}"   # 기본값 출처: scripts/fz_stop_telemetry.py:34
if { [ -n "$GPT_SKILL" ] || [ -n "$SKILL_SRC" ]; } && [ -d "$TELEMETRY_DIR" ]; then
  # ⛔ 필드 안의 탭·개행은 공백으로 — 한 호출이 9열이 아니게 되거나 여러 행으로 갈라지지 않게(검토 012)
  tsv() { printf '%s' "$1" | tr '\t\n\r' '   '; }
  CLI_VERSION="$(codex --version 2>/dev/null | head -1)"
  if [ "$MODE" = "review" ]; then FALLBACK="-"; elif [ -n "$SKILL_SRC" ]; then FALLBACK=0; else FALLBACK=1; fi
  END_REASON="-"; [ -n "$IDLE_KILLED" ] && END_REASON="idle"
  # ⛔ 4열(resolved)은 스킬 본문 sha256 앞 16자(`sha256:<hex>`)다 — 원본 경로는 홈 아래 플러그인 자리라 텔레메트리 행에 실경로를 남긴다(F-1217)
  SKILL_ID="-"
  [ -z "$SKILL_SRC" ] || SKILL_ID="$(python3 -c 'import hashlib, sys; print("sha256:" + hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()[:16])' "$SKILL_SRC" 2>/dev/null || echo '?')"
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$MODE" "$(tsv "${GPT_SKILL:--}")" \
    "$SKILL_ID" "$FALLBACK" "$GPT_EXIT" "$INJECTED" "$(tsv "${CLI_VERSION:--}")" "$END_REASON" \
    2>/dev/null >> "$TELEMETRY_DIR/gpt-skill-usage.tsv" || true
fi

# ── 사후 게이트: exit → 파일 → **계약**. 어느 하나라도 실패면 측정 실패.
# ⛔ 진행 감시 종료를 일반 12 보다 먼저 본다 — 메시지 머리 토큰 GPT-IDLE 이 CLI 스스로의 실패(같은 12 · 같은 신호값 exit)와 가른다
[ -z "$IDLE_KILLED" ] || { tail -20 "$LOG" >&2; die 12 "GPT-IDLE: 스트림 로그가 ${IDLE_KILLED}초 동안 자라지 않아 진행 감시가 CLI 를 종료했다(FZ_GPT_IDLE_SEC=${IDLE_SEC} · CLI exit=${GPT_EXIT} · 측정 실패 — 리뷰 결과 아님). log: $LOG"; }
[ "$GPT_EXIT" -eq 0 ] || { tail -20 "$LOG" >&2; die 12 "codex exit=$GPT_EXIT (측정 실패 — 리뷰 결과 아님). log: $LOG"; }
[ -s "$ISO_OUT" ] || { tail -20 "$LOG" >&2; die 13 "출력 파일 없음/빈 파일 (측정 실패). log: $LOG"; }
# ── 사후 송신 스캔(D3 · F-1217) — 이번 호출 rollout(주 하나 + 이번에 생긴 이 세션 계보의 하위 — review 하위 에이전트 등)의 모델 입력 · 도구 출력을
#    판정 집합으로 센다(gpt_iso.py scan — 저장소 보고는 상태의 repo_kinds · resume 주 rollout 은 호출 전 크기 뒤만 · review 주 rollout 은 판독 창에
#    turn 문맥이 없으면 review 하위 rollout 의 것으로 — calls_row 의 review_tc 꼴). 모델 입력 적중 · 저장소 보고에 없던 꼴의 도구 출력 적중이면
#    12 GPT-LEAK · turn cwd 가 ISO 밖이어도 12(닫힌 쪽) — 결과(--out)를 쓰지 않는다. 스캔을 돌리지 못하면(주 rollout 을 정확히 하나로 못 찾음 ·
#    이 세션 계보 밖 rollout · 판독할 수 없는 rollout · turn 문맥 없음) 12 GPT-LEAK-UNCHECKED. ephemeral 은 rollout 이 없다 — sent-scan 을
#    unrecorded 로 남긴다. ⛔ 세는 것은 ids 집합뿐이다(`ls -l` 소유자 칸 같은 맨 계정 낱말은 R5 라 세지 않는다)
SID="$(sed $'s/\x1b\\[[0-9;]*m//g' "$LOG" | grep -m1 -oE 'session id: *[0-9a-f-]{36}' | grep -oE '[0-9a-f-]{36}' || true)"
SCAN_OUT="$WRAP_TMP/sent-scan.json"
scan_one() {   # $1=결과 이름(main | child.<n>) · 나머지 = gpt_iso.py scan 인자(rollout [--since-bytes N] [--turn-from R]...) — 결과 JSON = WRAP_TMP/scan.<이름>.json
  local name="$1" rc
  shift
  iso_run scan "$ISO_STATE" "$@" > "$WRAP_TMP/scan.$name.json"; rc=$?
  case "$rc" in
    0) ;;
    12) die 12 "GPT-LEAK: post-scan — 이번 호출 rollout 의 모델 입력 또는 저장소 보고에 없던 꼴의 도구 출력에 판정 집합 적중(측정 실패 — 결과를 쓰지 않는다 · 이미 GPT 로 나갔다). log: $LOG" ;;
    *) die 12 "GPT-LEAK-UNCHECKED: $(iso_why) — 사후 송신 스캔을 돌리지 못했다(exit $rc · 측정 실패 — 결과를 쓰지 않는다). log: $LOG" ;;
  esac
}
# 이번 호출 rollout 가르기 — stdin = 지금 세션 루트 목록(roll_list) · 인자 = 호출 전 목록 · 모드 · resume 주 rollout · 배너 session id. 출력 'M <주>'
#    한 줄 + 하위마다 'C <하위>'(review 하위 에이전트면 'R <하위>'). resume 은 호출 전 주 rollout · 그 밖은 이번에 생긴 부모 없는 rollout 정확히 하나
#    (session id 가 있으면 그 id). 이번에 생긴 나머지는 부모(session_meta payload.parent_thread_id)가 이 세션 계보(주 · 이번에 생긴 하위)여야 한다 —
#    하나라도 아니면(부모 없음 · 판독 불가 · 남의 계보) 1(닫힌 쪽 — 가르지 못한 rollout 을 스캔 밖에 두지 않는다). 부모 칸은 gpt_iso.py
#    _rollout_child · calls_row 와 같다
IFS= read -r -d '' ROLL_PY <<'PY'
import json, os, sys
pre_file, mode, pre_roll, sid = sys.argv[1:5]
with open(pre_file, encoding="utf-8", errors="surrogateescape") as fh:
    pre = {ln for ln in fh.read().split("\n") if ln}
now = [ln for ln in sys.stdin.read().split("\n") if ln]
new = [p for p in now if p not in pre]


def meta(p):
    try:
        with open(p, "rb") as fh:
            r = json.loads(fh.readline())
    except (OSError, ValueError):
        return None, None
    pl = r.get("payload") if isinstance(r, dict) else None
    if not isinstance(pl, dict):
        return None, None
    src = pl.get("source")
    return pl.get("parent_thread_id") or None, (src.get("subagent") if isinstance(src, dict) else None)


def uid(p):
    return os.path.basename(p)[:-len(".jsonl")][-36:]


if mode == "resume":
    if pre_roll not in now:
        sys.exit(1)
    main = pre_roll
else:
    mains = [p for p in new if not meta(p)[0]]
    if sid:
        mains = [p for p in mains if uid(p) == sid]
    if len(mains) != 1:
        sys.exit(1)
    main = mains[0]
rest = [p for p in new if p != main]
family = {uid(main), *(uid(p) for p in rest)}
kids = [(p, *meta(p)) for p in rest]
if any(parent not in family for _p, parent, _sub in kids):
    sys.exit(1)
print("M " + main)
for p, _parent, sub in kids:
    print(("R " if sub == "review" else "C ") + p)
PY
# 스캔 결과 모으기 — sent-scan 본문(값 없음 · 건수 · sha256 · 꼴 이름)을 쓰고 turn cwd 가 모두 ISO 안이 아니면 3
IFS= read -r -d '' SCAN_PY <<'PY'
import glob, json, os, sys
out, tmp = sys.argv[1:3]
with open(os.path.join(tmp, "scan.main.json"), encoding="utf-8") as fh:
    main = json.load(fh)
kids = []
for p in sorted(glob.glob(os.path.join(tmp, "scan.child.*.json"))):
    with open(p, encoding="utf-8") as fh:
        kids.append(json.load(fh))
with open(out, "w", encoding="utf-8") as fh:
    json.dump({"version": 1, "scan": "recorded", "main": main, "children": kids}, fh, ensure_ascii=False, sort_keys=True)
    fh.write("\n")
sys.exit(0 if all(d.get("turn_cwd_in_iso") is True for d in [main, *kids]) else 3)
PY
if [ -n "$EPHEMERAL" ]; then
  printf '%s\n' '{"version": 1, "scan": "unrecorded", "reason": "ephemeral"}' > "$SCAN_OUT"
else
  ROLLS="$(roll_list "$ISO_GH/sessions" | python3 -c "$ROLL_PY" "$WRAP_TMP/pre-roll.lst" "$MODE" "$PRE_ROLL" "$SID" 2>/dev/null)" \
    || die 12 "GPT-LEAK-UNCHECKED: rollout — 이번 호출 rollout(주 하나 · 이 세션 계보의 하위)을 가르지 못했다(측정 실패 — 결과를 쓰지 않는다). log: $LOG"
  KIDS=() TURN_FROM=()
  while IFS= read -r line; do
    case "$line" in
      "M "*) MAIN_ROLL="${line#M }" ;;
      "C "*) KIDS+=("${line#C }") ;;
      "R "*) KIDS+=("${line#R }"); TURN_FROM+=(--turn-from "${line#R }") ;;
    esac
  done <<< "$ROLLS"
  [ -n "$MAIN_ROLL" ] || die 12 "GPT-LEAK-UNCHECKED: rollout — 이번 호출 주 rollout 이 없다(측정 실패 — 결과를 쓰지 않는다). log: $LOG"
  MAIN_ARGS=("$MAIN_ROLL")
  [ "$MODE" != "resume" ] || MAIN_ARGS+=(--since-bytes "$PRE_BYTES")
  [ "$MODE" != "review" ] || MAIN_ARGS+=(${TURN_FROM[@]+"${TURN_FROM[@]}"})
  scan_one main "${MAIN_ARGS[@]}"
  N=0
  for k in ${KIDS[@]+"${KIDS[@]}"}; do N=$((N + 1)); scan_one "child.$N" "$k"; done
  python3 -c "$SCAN_PY" "$SCAN_OUT" "$WRAP_TMP" 2>/dev/null
  case $? in
    0) ;;
    3) die 12 "GPT-LEAK: post-scan — turn cwd 가 격리 폴더 밖이다(측정 실패 — 결과를 쓰지 않는다). log: $LOG" ;;
    *) die 12 "GPT-LEAK-UNCHECKED: internal — 사후 송신 스캔 결과를 모으지 못했다(측정 실패 — 결과를 쓰지 않는다). log: $LOG" ;;
  esac
fi
# ── 결과를 실경로로 되돌려(unmap — ISO 사본 경로 · 자리표시 → 정규 실경로 · 값) --out 에 쓴다(같은 폴더 임시 이름 → rename)
iso_run unmap "$ISO_STATE" "$ISO_OUT" > /dev/null || die 13 "GPT-ISO(unmap): $(iso_why) — 결과를 실경로로 되돌리지 못했다(측정 실패). log: $LOG"
{ cp "$ISO_OUT" "${OUT}.part.$$" && mv -f "${OUT}.part.$$" "$OUT"; } \
  || { rm -f "${OUT}.part.$$"; die 13 "출력 파일을 --out 에 쓰지 못했다 (측정 실패). log: $LOG"; }
if [ -n "$SCHEMA" ]; then
  # ⛔ 문법만 보면 `{}` 가 `issues=0 verdict=None` 으로 GATE-PASS 된다 (감사 ISSUE-013).
  #    `jsonschema` 는 부재하므로(표준 라이브러리 전용) required·타입·enum을 **직접** 검사한다.
  # ⛔ validator 의 exit 1(출력 계약 위반) 과 2(스키마·사용법 실패)를 **구별**한다 (ISSUE-014).
  #    합치면 스키마가 깨진 것을 "출력이 나쁘다"로 오귀속한다.
  python3 "$(dirname "$0")/validate-gpt-output.py" "$OUT" "$SCHEMA"; VAL_RC=$?
  case "$VAL_RC" in
    0) ;;
    1) # ⛔ 14 는 '답이 없다' 가 아니다 — 스키마를 무시하고 사람이 읽는 글로 답한 리뷰도 여기로 온다(F-255). 버리기 전에 열 수 있게 크기 · 첫 줄을 남긴다
       echo "GPT-NONJSON-INFO: --out $(wc -c < "$OUT" | tr -d ' ') bytes · 첫 줄: $(head -1 "$OUT" | cut -c1-160) — 형식만 다른 답일 수 있다. 버리기 전에 $OUT 을 연다" >&2
       die 14 "출력이 스키마 계약 위반 (측정 실패)" ;;
    *) die 11 "스키마 로드·사용법 실패 (validator exit=$VAL_RC) — 출력 문제가 아니다" ;;
  esac
elif [ "${FZ_GPT_CALL_LABEL:-}" = "check" ] && { VERDICT="$(python3 "$(dirname "$0")/check_verdict.py" "$OUT")"; case "$VERDICT" in pass|warn|fail) false ;; esac; }; then
  # F-1175 — check 는 판정 계약(check_verdict.py)이 있는 자유 서식이다. 판정 신호가 없는 본문을 GATE-PASS 로 적으면 그 줄만 읽는 쪽이 통과로 읽는다.
  #   ⛔ 통과 조건은 'unrun 이 아님' 이 아니라 '세 값 가운데 하나' 다 — 판정기가 죽으면 값이 비고, 빈 값은 통과가 아니다
  echo "GATE-UNRUN check verdict=${VERDICT:-none} bytes=$(wc -c < "$OUT" | tr -d ' ')"
  [ -n "$VERDICT" ] || die 14 "check 판정기(check_verdict.py)가 값을 내지 못했다(위 오류) — 통과도 지적 0 도 아니다. $OUT 본문을 읽고 판정한다"
  die 14 "check 출력에 판정 신호(지적 머리 · severity · 지적 없음 문장)가 없다 — 통과도 지적 0 도 아니다. $OUT 본문을 읽고 판정한다"
else
  echo "GATE-PASS text_ok bytes=$(wc -c < "$OUT" | tr -d ' ')"
fi
# ── 게시(D3 · ISSUE-004) — ⛔ 사후 게이트(exit · 파일 · 송신 스캔 · 스키마) **전부 통과 뒤**에만 쓴다. 두 단계다:
#    ① 준비 — 자리마다 같은 폴더 임시 이름(<자리>.part.<pid>)에 만든다. 실패하면 임시 이름만 지우고 13 — 앞 run 의 증거는 그대로다(덮지 않는다)
#    ② 게시 — sent-scan → resume-rollout(래퍼가 만든 ISO 일 때 — resume 이 새 ISO 에 들일 이 세션 주 rollout · 세션 루트 상대 자리) → iso.json
#       (resume 상태 사본 · 실경로 없음) → session 순서로 rename 한다. 실패하면 이번 run 이 게시한 것 · 남은 임시 이름을 지우고 13 — 실패 run 의
#       세션을 resume 에 넘기지 않는다
#    세션 UUID — resume 은 이은 세션(SESSION_ID — 사후 스캔이 본 주 rollout)으로 게시한다(배너 값이 다르면 WARN — 세 산출물이 같은 세션을 가리키게) ·
#    그 밖은 배너(ANSI 색 코드를 벗긴 첫 `session id:`) 값이다. 없으면 resume-rollout · iso.json · session 을 남기지 않는다(resume 불가)
PUB_SID="$SID"
if [ "$MODE" = "resume" ]; then
  [ -z "$SID" ] || [ "$SID" = "$SESSION_ID" ] || echo "WARN: resume 배너의 session id 가 이은 세션과 다르다 — 이은 세션으로 게시한다" >&2
  PUB_SID="$SESSION_ID"
fi
PARTS=() PUBLISHED=()
pub_fail() {   # $1=단계 — 남은 임시 이름 · 이번 run 이 게시한 것을 지우고 13
  local p
  for p in ${PARTS[@]+"${PARTS[@]}"} ${PUBLISHED[@]+"${PUBLISHED[@]}"}; do rm -rf "$p"; done
  die 13 "GPT-PUBLISH: $1 게시 실패 — 이번 run 의 임시 이름 · 게시한 증거를 지웠다(측정 실패 · resume 불가). log: $LOG"
}
pub_mv() {   # $1=임시 이름 · $2=게시 자리 — rename(폴더면 옛 자리를 먼저 지운다 — mv 가 옛 폴더 안으로 옮기지 않게)
  if [ -d "$1" ]; then rm -rf "$2" || return 1; fi
  mv -f "$1" "$2" || return 1
  PUBLISHED+=("$2")
}
P_SCAN="${OUT}.sent-scan.json.part.$$" P_ROLL="" P_ISO="" P_SES=""
PARTS+=("$P_SCAN")
cp "$SCAN_OUT" "$P_SCAN" || pub_fail sent-scan
if [ -n "$PUB_SID" ]; then
  if [ -n "$ISO_OWNED" ] && [ -n "$MAIN_ROLL" ]; then
    R_ROOT="$(CDPATH= cd "$ISO_GH/sessions" 2>/dev/null && pwd -P)" || pub_fail resume-rollout
    case "$MAIN_ROLL" in "$R_ROOT"/*) ;; *) pub_fail resume-rollout ;; esac
    R_REL="${MAIN_ROLL#"$R_ROOT"/}"
    P_ROLL="${OUT}${RESUME_ROLL}.part.$$"
    PARTS+=("$P_ROLL")
    { rm -rf "$P_ROLL" && mkdir -p "$P_ROLL/$(dirname "$R_REL")" && cp "$MAIN_ROLL" "$P_ROLL/$R_REL"; } || pub_fail resume-rollout
  fi
  P_ISO="${OUT}.iso.json.part.$$"
  PARTS+=("$P_ISO")
  iso_run export-resume "$ISO_STATE" "$P_ISO" --session-uuid "$PUB_SID" > /dev/null || pub_fail iso.json
  P_SES="${OUT}.session.part.$$"
  PARTS+=("$P_SES")
  printf '%s\n' "$PUB_SID" > "$P_SES" || pub_fail session
fi
pub_mv "$P_SCAN" "${OUT}.sent-scan.json" || pub_fail sent-scan
if [ -n "$PUB_SID" ]; then
  [ -z "$P_ROLL" ] || pub_mv "$P_ROLL" "${OUT}${RESUME_ROLL}" || pub_fail resume-rollout
  pub_mv "$P_ISO" "${OUT}.iso.json" || pub_fail iso.json
  pub_mv "$P_SES" "${OUT}.session" || pub_fail session
else
  echo "WARN: 스트림 로그에서 session id 를 찾지 못했다 — resume 불가(\${OUT}.iso.json · \${OUT}.session 을 남기지 않는다)" >&2
fi
exit 0
