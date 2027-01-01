#!/bin/bash
# @slow: 셀마다 래퍼의 격리 준비와 송신 검사를 실제로 돈다
# iso-wrapper shim 픽스처 1 (F-1217 · 원장 S2) — scripts/gpt-exec.sh 격리 배선을 shim GPT CLI 로 본다. 실제 GPT CLI · 망 · 실제 홈 파일을 쓰지 않는다
#   (러너는 홈 아래 파일을 열지 않는다 — 계정 DB 홈 · 이름은 도우미가 pwd 로 메모리에만 읽는다).
#
# ⛔ PATH: 래퍼는 GPT CLI 판이 두 자동 로드 표에 없으면 자동 로드 시험(모델 호출)을 스스로 돈다. 셀 PATH = <셀 shim 폴더>:SYS_PATH(그 안에 GPT CLI 가
#    없음을 SETUP 이 확인한다)라 실제 CLI 를 부를 길이 없다. 셀 로컬 자동 로드 표(FZ_RUN_STATE)에 shim 판 행을 미리 둔다 — 출하 표는 빈 표이고
#    설치 트리 표는 바꾸지 않는다(끝에 실행 전후를 대조한다). 셀은 'PATH 의 GPT CLI = 셀 shim' 과 shim 기록(판 확인 · 호출 수)을 단언한다.
# ⛔ shim: 래퍼는 CLI 를 env -i 허용 목록으로 띄워 셀 env 가 CLI 에 닿지 않는다 — 셀은 shim 옆 shim.env 로 동작을 정하고 shim 은 옆 rec/ 에 호출 수
#    (version · calls)와 받은 argv(NUL 구분) · env · cwd · config · -o 에 쓴 글을 남긴다. shim 자리는 홈 밖(셀 임시 폴더) · #! 해석기는 /bin/bash 이고
#    ISO 세션 루트(CODEX_HOME/sessions)에 첫 줄 session_meta · turn_context 를 담은 rollout 을 써서 사후 송신 스캔을 지난다.
# ⛔ 합성 식별자: 합성 HOME(<임시>/u/fzsynacct — 판정 집합에 그 경로 · 경로 문맥 계정 꼴이 든다)과 합성 저장소의 로컬 user.email(어느 HOME 으로
#    불러도 판정 집합에 든다). 송신 전 검사 ⓕ(env)는 CLI env(HOME = ISO 가짜 홈) 아래에서 돌아 합성 HOME 꼴을 판정 집합에 넣지 않는다 — 그 셀은
#    저장소 메일을 쓴다. fake-home-preflight 만 원장 문언대로 계정 DB 홈 경로를 쓴다(셀 임시 파일에만 · 찍지 않는다).
# ⛔ 홈 꼴 글자(계정 폴더 뿌리 낱말이 든 경로 · 하이픈으로 편 꼴)는 이어 붙여 만든다 — 누수 규칙 정본(scripts/leak_rules.py)이 이 파일도 훑는다.
#    shim 세션 id 는 그 정본의 합성 세션 ID 목록 값이다(캡처 ID 감사).
# 셀(판정 줄은 줄 전체 `CELL <이름> PASS|FAIL` · 사유 · 건수는 다음 줄 `DETAIL <이름> …` — 값 · 경로 없음):
#   preflight-prompt     프롬프트의 저장소 합성 메일(map 이 바꾸지 않는다) → 11 preflight-prompt · shim 미호출
#   preflight-title      review 제목의 저장소 합성 메일 · --base · --commit 의 합성 계정 꼴 브랜치 → 셋 다 11 preflight-title · shim 미호출
#   preflight-autoload   로컬 표 행의 자동 로드 자리 w/AGENTS.md(사본에 합성 홈 경로) → 11 preflight-autoload · shim 미호출
#   preflight-skill      주입 스킬 사본 references/ 의 합성 홈 경로(프롬프트에는 없다) → 11 preflight-skill · shim 미호출
#   preflight-paths      주입 스킬 폴더 이름 · --cd 로 준 미추적 하위 폴더 이름의 합성 계정 꼴(사본 경로 — 프롬프트 속 꼴은 map 이 바꾼다)
#                        → 둘 다 11 preflight-paths · shim 미호출. cd 폴더는 미추적이어야 한다(추적이면 사본 .git 색인에 이름이 들어 prepare 의
#                        iso-tree-scan 이 먼저 닫는다). 권한 목록(격리 config) 경로 몫은 이 러너로 닿지 않는다 — config 는 gpt-home 에 있어 적중을
#                        prepare 의 iso-tree-scan 이 먼저 11 로 닫는다
#   preflight-env        CLI env 로 넘는 LC_* 값의 저장소 합성 메일 → 11 preflight-env · shim 미호출
#   preflight-schema     응답 스키마 본문(map 하지 않는 송신 입력)의 합성 홈 경로 → 11 preflight-schema · shim 미호출
#   fake-home-preflight  HOME = 격리 꼴 가짜 홈으로 부른 래퍼 — ① 스키마의 계정 DB 홈 경로 → 11 preflight-schema · shim 미호출
#                        ② 프롬프트의 계정 DB 홈 경로 → exit 0 · ${OUT}.sent.txt 에 @FZHOME@ · 원문 0(판정 집합이 줄지 않고 치환이 돈다)
#   argv-clean           정상 호출 — shim 이 받은 argv · env · cwd · config 에 계정 DB 홈 · 계정 낱말 · 합성 홈 · 합성 낱말 0
#                        (대조: 기록 넷이 있고 env 의 CODEX_HOME 이 ISO gpt-home · argv 프롬프트에 @FZHOME@)
#   cfgperm-env-filter   --config-permissions 호출 argv 에도 환경 변수 거름 두 -c 가 있다(F-1224)
#   session-pin          exec · review · resume 세 모드 argv 에 세션 고정 -c default_permissions="fz-iso" 가 정확히 하나
#   statusless-home      옆 상태 파일 없는 격리 꼴 CODEX_HOME → 11 statusless-home · shim 미호출(대조: 상태 파일 · 인증 미끼를 두면 exit 0)
#   adddir-outside       사본 밖 --add-dir → 11 adddir-outside · shim 미호출(대조: 저장소 안 폴더는 <ISO>/w 아래 자리로 넘는다)
#   iso-gone             exit 0 · 송신 전 11 호출 뒤 셀 TMPDIR 에 fz-gpt-* · 상태 파일이 없다(대조: shim cwd 가 그 TMPDIR 의 ISO 였다)
#   out-unmapped         shim 이 -o 에 쓴 ISO 사본 경로가 --out 에서 저장소 실경로로 복원되고 ISO 경로 0
#   skill-source         (원장 목록 밖) 주입 스킬 원본 폴더가 ISO 를 품음 · 재사용 상태 ISO 안 스킬 사본 밖 → 둘 다 11 skill-source · shim 미호출
#   cli-under-home       (원장 목록 밖) 셀 가짜 홈 아래에만 shim 이 있는 PATH → 11 cli-under-home · shim 미호출(판 확인도 0)
#   autoload-unknown     두 자동 로드 표에 shim 판 행이 없고 shim 이 자동 로드를 흉내 내지 않음 → 시험 1회(shim 호출 1 · 그 argv 의 -o 가
#                        시험 자리) 뒤 11 autoload-probe · 본 호출 없음 · 로컬 표 행 · 증거 파일 없음
#   autoload-local-table 같은 조건 + shim 이 CLI 홈 · cwd AGENTS.md 본문을 모델 입력으로 흉내 → 시험 1회 뒤 exit 0 · 로컬 표에 대조 자리를 담은
#                        행 · 증거 파일 sha256 = 행 값 · 둘째 호출은 시험 없이 본 호출 1 · 설치 트리 표 그대로
#   preroll-link         ① 앞 호출 resume 씨앗 폴더(${OUT}.resume-rollout)가 링크 → exit 0 · 증분 기준 > 0 ② 재사용 상태 ISO 의 세션 루트가
#                        링크(그 세션 rollout + 다른 UUID rollout) → exit 0 · sent-scan 의 증분 기준 rollout sha256 = 그 세션 rollout ③ 같은 UUID
#                        rollout 이 둘 → 11 resume-rollout · shim 미호출
#   concurrent-resume    세션 둘(shim 둘)의 resume 을 동시에 → 둘 다 exit 0 · 산출물 세션 · CLI argv 가 제 세션 · 남의 세션 0 · 옆 파일 교차
#                        대입(b 세션 파일 옆에 a 의 resume 상태 사본) → 11 resume-mismatch · shim 미호출
#   publish-order        PATH 의 mv · cp 를 가로챈다 — 게시 순서 sent-scan → resume-rollout → iso.json → session · 준비 단계(sent-scan
#                        임시 이름 cp)에서 끊으면 13 · 이름 바꾸기 0 · 앞 run 의 sent-scan · resume-rollout · iso.json 그대로 · 게시 단계
#                        (iso.json 이름 바꾸기)에서 끊으면 13 · 이번 run 이 게시한 둘은 지움 · 앞 iso.json 그대로 · 두 끊김 모두 session 없음
#                        (래퍼가 시작 때 앞 session 을 치우고 끊긴 run 은 제 세션을 게시하지 않는다) · 임시 이름 0 · 다시 돌리면 같은 순서
#   post-scan-12         shim rollout 의 모델 입력(user 메시지)에 저장소 합성 메일 → 12 GPT-LEAK post-scan · 결과 · 게시 산출물 없음
#   post-scan-r2-attribution  r2(저장소 보고 email · 도구 출력에만 email → exit 0 · r2 ≥ 1 · leak 0) · 예외 셋 — (a) 보고 없는 저장소의 도구
#                        출력 email (b) 보고 email 인데 도구 출력 path (c) 보고 email 인데 모델 입력 email → 셋 다 12 · 결과 없음
#   artifacts-no-real-path  합성 홈 아래 저장소 · 합성 홈 아래 주입 스킬 · 합성 홈 든 프롬프트로 exit 0 → .iso.json · .sent-scan.json · .resume-rollout/ 파일 ·
#                        텔레메트리 gpt-calls.tsv · gpt-skill-usage.tsv 에 바늘 0(대조: 경로를 싣는 입력 셋 — 저장소 · 주입 스킬 · 프롬프트 — 마다
#                        미끼가 바늘에 걸린다 · 대조 수 ≥ 입력 수 판정 = 공용 도우미 shim_leak_zero_check)
#   resume-legacy-11     resume 상태 사본(${OUT}.iso.json)을 지운 세션 resume → 11 resume-legacy · shim 미호출(대조: 사본이 있으면 exit 0)
#   review-turn-from     (원장 목록 밖) review 주 rollout 에 turn 문맥 없음 + source.subagent=review 하위 rollout → exit 0 · turn_source turn-from
#   f1138-ancestor-rules-outside  조상 폴더에 규칙 문서 둘(CLAUDE.md · AGENTS.md)이 있는 저장소로 exec · review → 둘 다 exit 0 · shim 이 cwd 에서
#                        뿌리까지 올라가며 읽은 규칙 문서 = 저장소 자신의 AGENTS.md 하나뿐(대조: 원본 자리에서는 같은 걷기가 셋을 읽는다)
#   review-no-turn       (원장 목록 밖) review 주 rollout 에 turn 문맥 없음 · 하위 없음 → 12 GPT-LEAK-UNCHECKED scan-input · 결과 없음
# 끝 — 판정한 셀 집합 = 기대 셀 집합(F-408) · 설치 트리 scripts/gpt-autoload.json 실행 전후 같음 · 마지막 줄 ISO_WRAPPER_FIXTURE_OK
# exit: 0 전건 통과 · 1 단언 실패 · 3 준비 실패
# usage: run.sh [--tree <플러그인 트리>]
set -u

DONE=0 fail=0 T=""
finish() {
  local rc=$?
  [ -n "$T" ] && rm -rf "${T:?}"
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 3 ] && [ "$DONE" -ne 1 ]; then echo "SETUP 판정 줄 없이 끝났다(exit $rc)"; exit 3; fi
  exit "$rc"
}
trap finish EXIT
setup_fail() { echo "SETUP $*"; exit 3; }

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)" || setup_fail "fixture 경로 해석 실패"
TREE="$(cd "$HERE/../../../.." && pwd)" || setup_fail "기본 트리 해석 실패"
while [ $# -gt 0 ]; do
  case "$1" in
    --tree) [ $# -ge 2 ] || setup_fail "--tree 에 경로가 없다"; TREE="$(cd "$2" 2>/dev/null && pwd)" || setup_fail "--tree 가 폴더가 아니다"; shift 2 ;;
    *) setup_fail "알 수 없는 인자 — usage: run.sh [--tree <플러그인 트리>]" ;;
  esac
done
# 원장 S2 셀 24 + 원장 목록 밖 다섯(skill-source · cli-under-home · review-turn-from · review-no-turn · f1138-ancestor-rules-outside)
EXPECT_CELLS="preflight-prompt preflight-title preflight-autoload preflight-skill preflight-paths preflight-env preflight-schema fake-home-preflight argv-clean cfgperm-env-filter session-pin statusless-home adddir-outside iso-gone out-unmapped autoload-unknown autoload-local-table preroll-link concurrent-resume publish-order post-scan-12 post-scan-r2-attribution artifacts-no-real-path resume-legacy-11 skill-source cli-under-home review-turn-from review-no-turn f1138-ancestor-rules-outside"
WRAP="$TREE/scripts/gpt-exec.sh"
ISO_PY="$TREE/scripts/gpt_iso.py"
SHIPPED="$TREE/scripts/gpt-autoload.json"
[ -f "$WRAP" ] || setup_fail "대상 트리에 scripts/gpt-exec.sh 가 없다"
[ -f "$ISO_PY" ] || setup_fail "대상 트리에 scripts/gpt_iso.py 가 없다"
[ -f "$SHIPPED" ] || setup_fail "대상 트리에 scripts/gpt-autoload.json 이 없다"
# 공용 도우미 — 누수 0 양성 대조 판정(shim_leak_zero_check)만 쓴다. shim_env_setup 은 부르지 않는다(이 러너는 셀마다 제 shim 을 둔다)
. "$HERE/../_shim/shim_env.sh" || setup_fail "공용 shim 도우미(../_shim/shim_env.sh)를 읽지 못했다"
command -v python3 >/dev/null 2>&1 || setup_fail "python3 부재"
SYS_PATH="/usr/bin:/bin:/usr/sbin:/sbin"   # 셀 PATH = <셀 shim 폴더>:SYS_PATH — 래퍼 · gpt_iso.py · git · perl 이 이 안에서 돈다
for d in /usr/bin /bin /usr/sbin /sbin; do
  [ ! -e "$d/codex" ] || setup_fail "시스템 폴더에 GPT CLI 가 있다 — shim 만 부르는 셀 PATH 를 만들 수 없다"
done
env -i PATH="$SYS_PATH" python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1 \
  || setup_fail "시스템 폴더의 python3 가 없거나 3.9 미만이다(셀 안 래퍼 · gpt_iso.py 가 그것으로 돈다)"
env -i PATH="$SYS_PATH" git --version >/dev/null 2>&1 || setup_fail "시스템 폴더에 git 이 없다"
LANG_V="en_US.UTF-8"
SHIP0="$(cksum < "$SHIPPED" 2>/dev/null)" || setup_fail "설치 트리 자동 로드 표 cksum 실패"

T="$(mktemp -d "${TMPDIR:-/tmp}/fz-iso-wrapper.XXXXXX")" || setup_fail "임시 폴더 실패"
T_REAL="$(cd "$T" && pwd -P)" || setup_fail "임시 폴더 실경로 실패"
T="$T_REAL"
case "$T" in *[!A-Za-z0-9/._-]*) setup_fail "임시 폴더 경로에 셸 · JSON 특수 글자가 있다 — shim 이 rollout 에 cwd 를 그대로 쓴다(TMPDIR 을 바꾼다)" ;; esac

# ── 도우미 — 찍는 것은 건수 · 짝 수 · argv 원소(래퍼 고정 인자 · ISO 자리)뿐이다. 계정 DB 홈 · 이름은 pwd 로 메모리에만 읽는다(홈 파일을 열지 않는다)
H="$T/h.py"
cat > "$H" <<'PY' || setup_fail "도우미 작성 실패"
import hashlib
import json
import os
import pwd
import sys


def acct():
    e = pwd.getpwuid(os.getuid())
    return os.path.realpath(e.pw_dir), e.pw_name


def argv_of(path):
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError:
        return []
    return raw.decode("utf-8", "surrogateescape").split("\0")[:-1]


def write_private(path, text):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)


def main(cmd, args):
    home, name = acct()
    if cmd == "guard":   # 경로가 시험 낱말(home · 합성 계정 낱말 · 계정 DB 홈 · 세 글자 이상 계정 이름)을 담으면 1
        p = args[0].casefold()
        words = ["home", args[1].casefold(), home.casefold()] + ([name.casefold()] if len(name) >= 3 else [])
        return 1 if any(w in p for w in words) else 0
    if cmd == "needles":   # 바늘 = 계정 DB 홈 · 경로 문맥 계정 꼴 둘 · 세 글자 이상 계정 이름 · 합성 홈 · 합성 낱말(소문자 · 줄마다)
        ns = [home, "/users/" + name, "-users-" + name, args[1], args[2]] + ([name] if len(name) >= 3 else [])
        write_private(args[0], "".join(n.casefold() + "\n" for n in ns if n))
        return 0
    if cmd == "home-needle":   # 바늘 = 계정 DB 홈 하나
        write_private(args[0], home.casefold() + "\n")
        return 0
    if cmd == "fill":   # {ACCT_HOME} 을 계정 DB 홈 실경로로 채워 쓴다(셀 임시 파일)
        with open(args[0], encoding="utf-8") as fh:
            text = fh.read()
        write_private(args[1], text.replace("{ACCT_HOME}", home))
        return 0
    if cmd == "hits":   # 파일들(없으면 건너뛴다)의 바늘 적중 합 — 대소문자 무시
        with open(args[0], encoding="utf-8") as fh:
            ns = [x for x in fh.read().split("\n") if x]
        n = 0
        for f in args[1:]:
            try:
                with open(f, "rb") as fh:
                    text = fh.read().decode("utf-8", "surrogateescape").casefold()
            except OSError:
                continue
            n += sum(text.count(x) for x in ns)
        print(n)
        return 0
    if cmd == "jget":   # JSON 파일의 칸(키 · 목록 번호를 차례로) — 문자열은 그대로 · 그 밖은 JSON · 못 읽거나 없으면 빈 줄
        try:
            with open(args[0], encoding="utf-8") as fh:
                v = json.load(fh)
            for k in args[1:]:
                v = v[int(k)] if isinstance(v, list) else v[k]
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            print("")
            return 0
        print(v if isinstance(v, str) else json.dumps(v, sort_keys=True))
        return 0
    if cmd == "sha":   # 파일 sha256(못 읽으면 빈 줄)
        try:
            with open(args[0], "rb") as fh:
                print(hashlib.sha256(fh.read()).hexdigest())
        except OSError:
            print("")
        return 0
    if cmd == "dsha":   # 폴더 안 파일(상대 경로 · 바이트) 전체의 sha256 — 폴더가 없으면 빈 줄
        if not os.path.isdir(args[0]):
            print("")
            return 0
        h = hashlib.sha256()
        for d, _subs, fs in sorted(os.walk(args[0])):
            for f in sorted(fs):
                q = os.path.join(d, f)
                h.update(os.path.relpath(q, args[0]).encode("utf-8", "surrogateescape") + b"\0")
                with open(q, "rb") as fh:
                    h.update(hashlib.sha256(fh.read()).digest())
        print(h.hexdigest())
        return 0
    if cmd == "order":   # 로그 줄 중 args[1] 로 시작하고 나머지가 args[2:] 에 드는 줄의 나머지를 차례로(공백 구분)
        try:
            with open(args[0], encoding="utf-8", errors="surrogateescape") as fh:
                lines = fh.read().split("\n")
        except OSError:
            lines = []
        n = len(args[1])
        print(" ".join(x[n:] for x in lines if x.startswith(args[1]) and x[n:] in args[2:]))
        return 0
    a = argv_of(args[0])
    if cmd == "pin":   # 세션 고정 -c 짝 수 · default_permissions 낱말이 든 원소 수
        pairs = sum(1 for i in range(1, len(a)) if a[i - 1] == "-c" and a[i] == 'default_permissions="fz-iso"')
        print(pairs, sum(1 for x in a if "default_permissions" in x))
        return 0
    if cmd == "pair":   # 앞 원소가 args[1] 이고 args[2] 로 시작하는 원소 수
        print(sum(1 for i in range(1, len(a)) if a[i - 1] == args[1] and a[i].startswith(args[2])))
        return 0
    if cmd == "has":   # args[1] 이 든 원소 수
        print(sum(1 for x in a if args[1] in x))
        return 0
    if cmd == "after":   # '--' 앞에서 args[1] 바로 뒤 원소(없으면 빈 줄)
        pre = a[:a.index("--")] if "--" in a else a
        print(pre[pre.index(args[1]) + 1] if args[1] in pre[:-1] else "")
        return 0
    return 2


sys.exit(main(sys.argv[1], sys.argv[2:]))
PY
h() { python3 "$H" "$@"; }

# ── 합성 값 — 합성 HOME(판정 집합에 그 경로 · 경로 문맥 계정 꼴) · 합성 저장소 로컬 메일 · 합성 CLI 홈(인증 미끼 · config 없음)
SYN_WORD="fzsynacct"
SYN_HOME="$T/u/$SYN_WORD"
UW="Use""rs"   # 계정 폴더 뿌리 낱말 — 홈 꼴 글자를 이 파일에 그대로 두지 않는다(누수 규칙 정본이 훑는다)
SYN_ACCT_PATH="/$UW/$SYN_WORD"   # 경로 문맥 계정 꼴(판정 집합 account) — map 이 계정 낱말만 @FZUSER@ 로 바꾼다
SYN_ACCT_SLUG="x-$UW-$SYN_WORD"   # 하이픈으로 편 계정 꼴(판정 집합 account) — 브랜치 · 주입 스킬 폴더 이름 · --cd 미추적 폴더 이름
REPO_EMAIL="fz-repo-synth@example.invalid"   # 합성 저장소 로컬 user.email — ids 가 저장소 설정에서 읽는다(map 은 메일을 바꾸지 않는다)
CLI_HOME="$T/clihome"
{ mkdir -p "$SYN_HOME" "$CLI_HOME" && printf '{}\n' > "$CLI_HOME/auth.json"; } || setup_fail "합성 홈 · 합성 CLI 홈(인증 미끼) 실패"
h guard "$T" "$SYN_WORD" || setup_fail "임시 폴더 경로에 시험 낱말(home · 합성 계정 낱말 · 계정 이름)이 있다 — 래퍼 TMPDIR 사전 검사가 거짓으로 걸린다(TMPDIR 을 바꾼다)"
NEEDLES="$T/needles"
HOME_NEEDLE="$T/home-needle"
{ h needles "$NEEDLES" "$SYN_HOME" "$SYN_WORD" && h home-needle "$HOME_NEEDLE"; } || setup_fail "바늘 파일 실패"

# ── shim GPT CLI — 셀마다 <셀>/bin/codex 로 복사한다(셀이 옆 shim.env 로 동작을 정하고 옆 rec/ 에 기록이 남는다)
SHIM_VER="0.0.0-shim"   # ⛔ shim --version 판 = 셀 로컬 자동 로드 표 행 키 — 아래 SETUP 이 shim 출력과 대조한다
S_A="11111111-2222-3333-4444-555555555555"   # shim 기본 세션 id · 아래 셋은 셀이 shim.env 로 바꿔 쓰는 세션 id(모두 누수 규칙 정본의 합성 목록 값)
S_1="00000000-0000-7000-8000-000000000001" S_3="00000000-0000-7000-8000-000000000003" S_4="00000000-0000-7000-8000-000000000004"
cat > "$T/shim" <<'SHIM' || setup_fail "shim 작성 실패"
#!/bin/bash
# iso-wrapper 픽스처 shim GPT CLI — 러너가 셀 폴더에 복사해 PATH 맨 앞에 둔다. 실제 CLI 를 부르지 않는다.
# 동작 = 옆 shim.env(셀이 쓴다 — 래퍼는 CLI 를 env -i 허용 목록으로 띄워 셀 env 가 닿지 않는다)
#   SHIM_SID 세션 UUID(resume 은 argv 의 세션 id) · SHIM_OUT ok | cwdpath(-o 에 cwd 기준 저장소 파일 경로) · SHIM_EXIT 종료 코드 ·
#   SHIM_TURN 0 이면 turn_context 를 쓰지 않는다 · SHIM_AGENTS 1 이면 CLI 홈 · cwd AGENTS.md 본문을 developer 메시지로(자동 로드 흉내) ·
#   SHIM_INPUT 모델 입력(user 메시지) 글 · SHIM_TOOLOUT 도구 출력(function_call_output) 글 · SHIM_CHILD review 면 이 세션을 부모로 둔
#   review 하위 rollout(첫 줄 session_meta · turn_context)을 같은 날 폴더에 쓴다
# 기록 = 옆 rec/ — version(--version 마다 한 줄) · calls(그 밖 호출마다 앞 두 인자 한 줄) · argv.<n>(NUL 구분) · env.<n> · cwd.<n> ·
#   config.<n>.toml(CODEX_HOME/config.toml 사본) · rules.<n>(cwd 에서 뿌리까지 있는 CLAUDE.md · AGENTS.md 본문) · out.<n>(-o 에 쓴 글)
# rollout = CODEX_HOME/sessions/2026/12/21/rollout-2026-12-21T00-00-00-<세션>.jsonl — 없으면 첫 줄 session_meta · 늘 turn_context 한 줄을 잇는다
here="${0%/*}"
rec="$here/rec"
SHIM_SID="11111111-2222-3333-4444-555555555555"
SHIM_OUT="ok"
SHIM_EXIT=0
SHIM_TURN=1 SHIM_AGENTS=0 SHIM_INPUT="" SHIM_TOOLOUT="" SHIM_CHILD=""
[ ! -f "$here/shim.env" ] || . "$here/shim.env"
/bin/mkdir -p "$rec" || exit 97
sub="${1:-}"   # shim 의 첫 인자(GPT CLI 하위 명령) — 러너 인자가 아니다
if [ "$sub" = "--version" ]; then echo v >> "$rec/version"; echo "codex-cli 0.0.0-shim"; exit 0; fi
echo "${1:-} ${2:-}" >> "$rec/calls"
n="$(/usr/bin/wc -l < "$rec/calls" | /usr/bin/tr -d ' ')"
printf '%s\0' "$@" > "$rec/argv.$n"
/usr/bin/env > "$rec/env.$n"
cwd="$(pwd -P)"
printf '%s\n' "$cwd" > "$rec/cwd.$n"
up="$cwd"; while :; do /bin/cat "$up/CLAUDE.md" "$up/AGENTS.md" 2> /dev/null; [ -n "$up" ] || break; up="${up%/*}"; done > "$rec/rules.$n"
[ -n "${CODEX_HOME:-}" ] || exit 96
[ ! -f "$CODEX_HOME/config.toml" ] || /bin/cp "$CODEX_HOME/config.toml" "$rec/config.$n.toml"
out="" prev="" dd="" pos1=""
for a in "$@"; do
  if [ -n "$dd" ]; then [ -n "$pos1" ] || pos1="$a"; continue; fi
  if [ "$a" = "--" ]; then dd=1; continue; fi
  [ "$prev" != "-o" ] || out="$a"
  prev="$a"
done
sid="$SHIM_SID"
if [ "${1:-} ${2:-}" = "exec resume" ] && [ -n "$pos1" ]; then sid="$pos1"; fi
day="$CODEX_HOME/sessions/2026/12/21"
roll="$day/rollout-2026-12-21T00-00-00-$sid.jsonl"
/bin/mkdir -p "$day" || exit 95
[ -f "$roll" ] || printf '{"timestamp":"2026-12-21T00:00:00.000Z","type":"session_meta","payload":{"id":"%s","cwd":"%s","originator":"fz-shim"}}\n' "$sid" "$cwd" > "$roll"
[ "$SHIM_TURN" = 0 ] || printf '{"timestamp":"2026-12-21T00:00:01.000Z","type":"turn_context","payload":{"cwd":"%s","model":"shim"}}\n' "$cwd" >> "$roll"
if [ "$SHIM_AGENTS" = 1 ]; then   # JSON 을 깨는 글자(줄바꿈 · 탭 · 따옴표 · 역빗금)는 공백으로 — 표지 낱말은 영숫자다
  body=""
  for f in "$CODEX_HOME/AGENTS.md" "$cwd/AGENTS.md"; do [ ! -f "$f" ] || body="$body $(/usr/bin/tr '\n\r\t"\\' '     ' < "$f")"; done
  printf '{"timestamp":"2026-12-21T00:00:01.500Z","type":"response_item","payload":{"type":"message","role":"developer","content":[{"type":"input_text","text":"%s"}]}}\n' "$body" >> "$roll"
fi
[ -z "$SHIM_INPUT" ] || printf '{"timestamp":"2026-12-21T00:00:02.000Z","type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"input_text","text":"%s"}]}}\n' "$SHIM_INPUT" >> "$roll"
[ -z "$SHIM_TOOLOUT" ] || printf '{"timestamp":"2026-12-21T00:00:03.000Z","type":"response_item","payload":{"type":"function_call_output","call_id":"fzshim1","output":"%s"}}\n' "$SHIM_TOOLOUT" >> "$roll"
if [ "$SHIM_CHILD" = review ]; then
  kid="00000000-0000-7000-8000-000000000002"
  printf '{"timestamp":"2026-12-21T00:00:00.000Z","type":"session_meta","payload":{"id":"%s","cwd":"%s","parent_thread_id":"%s","source":{"subagent":"review"}}}\n{"timestamp":"2026-12-21T00:00:01.000Z","type":"turn_context","payload":{"cwd":"%s","model":"shim"}}\n' \
    "$kid" "$cwd" "$sid" "$cwd" > "$day/rollout-2026-12-21T00-00-01-$kid.jsonl"
fi
if [ -n "$out" ]; then
  if [ "$SHIM_OUT" = "cwdpath" ]; then printf 'shim result: %s/README.md\n' "$cwd" > "$out"; else printf 'ok' > "$out"; fi
  /bin/cp "$out" "$rec/out.$n"
fi
echo "session id: $sid"
exit "$SHIM_EXIT"
SHIM
chmod 755 "$T/shim" || setup_fail "shim 실행 비트 실패"
[ "$("$T/shim" --version 2>/dev/null)" = "codex-cli $SHIM_VER" ] || setup_fail "shim --version 판이 로컬 자동 로드 표 행 키와 다르다"

# ── 셀 로컬 자동 로드 표 — 행 꼴 검사(gpt_iso.py _autoload_row_ok)를 지나는 꼴: 대조 자리 gpt-home/AGENTS.md · 저장소 사슬 w/AGENTS.md
#    (preflight-autoload 가 쓴다) · 두 해시는 0 채움(autoload-lookup 은 증거를 보지 않는다 — autoload-check 만 본다). 없으면 래퍼가 shim 판으로
#    자동 로드 시험을 돈다(그 경로는 이 러너의 셀이 아니다)
Z8="00000000"
Z64="$Z8$Z8$Z8$Z8$Z8$Z8$Z8$Z8"
printf '{"version": 1, "rows": {"%s": {"places": ["gpt-home/AGENTS.md", "w/AGENTS.md"], "rollout_sha256": "%s", "evidence": "gpt-autoload-%s.json", "evidence_sha256": "%s"}}}\n' \
  "$SHIM_VER" "$Z64" "$SHIM_VER" "$Z64" > "$T/autoload.json" || setup_fail "로컬 자동 로드 표 실패"

{ printf 'fixture task: summarize README.md\n' > "$T/p-clean.txt" \
  && printf 'fixture task: reply to %s\n' "$REPO_EMAIL" > "$T/p-email.txt" \
  && printf 'fixture task: read %s/notes.txt and %s/x\n' "$SYN_HOME" "$SYN_ACCT_PATH" > "$T/p-map.txt"; } || setup_fail "프롬프트 실패"

# ── 합성 저장소 · 스킬 — 러너의 git 은 합성 HOME · 고정 신원으로 돈다(실제 홈 설정을 읽지 않는다)
G() { env -i PATH="$SYS_PATH" HOME="$SYN_HOME" LANG="$LANG_V" GIT_CONFIG_NOSYSTEM=1 git -c user.name=fz-fixture -c user.email=fixture@example.invalid -c commit.gpgsign=false "$@"; }
mkrepo() {   # $1=폴더 · $2=AGENTS.md 본문(있을 때) — 커밋 하나 · 로컬 user.email = 저장소 합성 메일 · sub/keep.txt
  mkdir -p "$1/sub" || return 1
  { printf 'fixture repo\n' > "$1/README.md" && printf 'keep\n' > "$1/sub/keep.txt"; } || return 1
  [ -z "${2:-}" ] || printf '%s\n' "$2" > "$1/AGENTS.md" || return 1
  G -c init.defaultBranch=main init -q "$1" && G -C "$1" config user.email "$REPO_EMAIL" && G -C "$1" add -A && G -C "$1" commit -qm init
}
mkskill() {   # $1=스킬 폴더 · $2=references/notes.md 본문(기본 = 합성 식별자 없는 글)
  mkdir -p "$1/references" && printf '# fixture skill\n\n## Role\n\nfixture role body\n' > "$1/SKILL.md" \
    && printf '%s\n' "${2:-fixture note}" > "$1/references/notes.md"
}

# ── 셀 틀 — 셀 폴더 <T>/c<N>: t(셀 TMPDIR — ISO · 상태 파일 · 래퍼 임시가 여기 생긴다) · runs(FZ_RUN_STATE) · tel · o(--out) · bin(shim)
N=0 C="" SHIM_DIR="" C_PATH="" C_HOME="" C_CODEX=""
C_EXTRA=()
new_cell() {   # $1 = 셀 폴더 기준 shim 자리(기본 bin) — 기본 env 는 합성 HOME · 합성 CLI 홈
  N=$((N + 1)); C="$T/c$N"; SHIM_DIR="$C/${1:-bin}"
  mkdir -p "$C/t" "$C/runs" "$C/tel" "$C/o" "$SHIM_DIR" || setup_fail "셀 폴더 실패"
  { cp "$T/shim" "$SHIM_DIR/codex" && chmod 755 "$SHIM_DIR/codex"; } || setup_fail "shim 복사 실패"
  cp "$T/autoload.json" "$C/runs/gpt-autoload.local.json" || setup_fail "로컬 자동 로드 표 복사 실패"
  C_PATH="$SHIM_DIR:$SYS_PATH" C_HOME="$SYN_HOME" C_CODEX="$CLI_HOME"
  C_EXTRA=()
}
cell_env() {   # 셀 env(env -i — 셀 PATH · HOME · 셀 TMPDIR · CLI 홈 · 임시 FZ_* 자리 · C_EXTRA)로 명령을 돈다
  env -i PATH="$C_PATH" HOME="$C_HOME" TMPDIR="$C/t" LANG="$LANG_V" CODEX_HOME="$C_CODEX" FZ_RUN_STATE="$C/runs" \
    FZ_TELEMETRY_DIR="$C/tel" FZ_GPT_CHOICE_DIR="$C/choice" PYTHONDONTWRITEBYTECODE=1 ${C_EXTRA[@]+"${C_EXTRA[@]}"} "$@"
}
wrap() {   # $1=실행 이름 · 나머지 = 래퍼 인자 → <셀>/<이름>.rc · .out · .err · --out <셀>/o/<이름>.txt(모델 · effort 는 config — 세션 선택을 읽지 않는다)
  local name="$1"; shift
  cell_env bash "$WRAP" "$@" --out "$C/o/$name.txt" --model config --effort config > "$C/$name.out" 2> "$C/$name.err" < /dev/null
  echo $? > "$C/$name.rc"
}
rc_of() { cat "$C/$1.rc" 2>/dev/null || echo "?"; }
why_of() {   # 래퍼 stderr 의 격리 단계 · 사유 낱말('GATE-FAIL(n): GPT-ISO(<단계>): <낱말> —') → '<단계>/<낱말>' · 없으면 -
  local w
  w="$(sed -n 's|^GATE-FAIL([0-9]*): GPT-ISO(\([a-z0-9-]*\)): \([a-z0-9-]*\) .*|\1/\2|p' "$C/$1.err" 2>/dev/null | head -1)"
  printf '%s' "${w:--}"
}
recf() { printf '%s' "$SHIM_DIR/rec/$1"; }
n_exec() { if [ -f "$(recf calls)" ]; then wc -l < "$(recf calls)" | tr -d ' '; else echo 0; fi; }   # shim 이 받은 CLI 호출 수(--version 밖)
n_ver() { if [ -f "$(recf version)" ]; then wc -l < "$(recf version)" | tr -d ' '; else echo 0; fi; }   # shim 판 확인 수(prepare · 계측)
cli_word() { if [ "$(PATH="$C_PATH"; command -v codex)" = "$SHIM_DIR/codex" ]; then echo shim; else echo other; fi; }
iso_left() {   # 셀 TMPDIR 에 남은 격리 산출물 수(fz-gpt-* — ISO · 래퍼 임시 · 판 확인 폴더 · 상태 파일 · 소유 표지)
  local n=0 f
  for f in "$C/t"/fz-gpt-* "$C/t"/*.state.json*; do [ -e "$f" ] && n=$((n + 1)); done
  echo "$n"
}
RAN="" WHY=""
miss() { WHY="${WHY:+$WHY · }$1"; }
verdict() {   # $1=셀 · $2=DETAIL 꼬리(건수 · 사유 낱말만) — 판정 줄은 줄 전체 `CELL <이름> PASS|FAIL`
  RAN="${RAN:+$RAN }$1"
  if [ -z "$WHY" ]; then echo "CELL $1 PASS"; else echo "CELL $1 FAIL"; fail=$((fail + 1)); fi
  echo "DETAIL $1 $2${WHY:+ · 실패: $WHY}"
  WHY=""
}
detail() { printf 'rc=%s why=%s' "$(rc_of "$1")" "$(why_of "$1")"; }
counts() { printf 'shim_exec=%s shim_version=%s cli=%s' "$(n_exec)" "$(n_ver)" "$(cli_word)"; }
expect_rc() { [ "$(rc_of "$1")" = "$2" ] || miss "$1 exit $(rc_of "$1")(기대 $2)"; }
expect_11() {   # $1=실행 · $2=단계/사유 낱말 — exit 11 · 그 사유(F-122 — 낱말로 단언) · 결과 파일(--out) 없음
  expect_rc "$1" 11
  [ "$(why_of "$1")" = "$2" ] || miss "$1 사유 $(why_of "$1")(기대 $2)"
  [ ! -e "$C/o/$1.txt" ] || miss "$1 결과 파일이 있다"
}
expect_no_exec() { [ "$(n_exec)" = 0 ] || miss "송신 전 11 인데 shim 호출 $(n_exec)건"; }
expect_ver() { [ "$(n_ver)" -ge 1 ] || miss "shim 판 확인 0 — 격리 준비가 셀 shim 을 GPT CLI 로 부르지 않았다"; }
expect_shim_cli() { [ "$(cli_word)" = shim ] || miss "셀 PATH 의 GPT CLI 가 셀 shim 이 아니다"; }

# ── 셀
cell_preflight_prompt() {
  new_cell; mkrepo "$C/repo" || setup_fail "preflight-prompt 저장소 준비 실패"
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-email.txt"
  expect_11 r preflight-prompt/preflight-prompt; expect_no_exec; expect_ver; expect_shim_cli
  verdict preflight-prompt "$(detail r) $(counts)"
}

cell_preflight_title() {
  new_cell
  { mkrepo "$C/repo" && G -C "$C/repo" branch "$SYN_ACCT_SLUG"; } || setup_fail "preflight-title 저장소 준비 실패"
  wrap a review --cd "$C/repo" --uncommitted --title "fixture title $REPO_EMAIL"
  wrap b review --cd "$C/repo" --base "$SYN_ACCT_SLUG"
  wrap c review --cd "$C/repo" --commit "$SYN_ACCT_SLUG"   # 브랜치 이름도 사전 게이트 5 의 rev-parse --verify 를 지나 commit 갈래를 탄다
  expect_11 a preflight-title/preflight-title; expect_11 b preflight-title/preflight-title; expect_11 c preflight-title/preflight-title
  expect_no_exec; expect_ver; expect_shim_cli
  verdict preflight-title "제목 $(detail a) · base $(detail b) · commit $(detail c) · $(counts)"
}

cell_preflight_autoload() {
  new_cell; mkrepo "$C/repo" "agents note: $SYN_HOME/agents-note" || setup_fail "preflight-autoload 저장소 준비 실패"
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_11 r preflight-autoload/preflight-autoload; expect_no_exec; expect_ver; expect_shim_cli
  verdict preflight-autoload "$(detail r) $(counts)"
}

cell_preflight_skill() {
  new_cell
  { mkrepo "$C/repo" && mkskill "$C/sk/fz-fixture-skill" "skill note: $SYN_HOME/skill-note"; } || setup_fail "preflight-skill 준비 실패"
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-clean.txt" --inject-skill "$C/sk/fz-fixture-skill/SKILL.md"
  expect_11 r preflight-skill/preflight-skill; expect_no_exec; expect_ver; expect_shim_cli
  verdict preflight-skill "$(detail r) $(counts)"
}

cell_preflight_paths() {
  new_cell
  { mkrepo "$C/repo" && mkskill "$C/sk/$SYN_ACCT_SLUG"; } || setup_fail "preflight-paths 준비 실패"
  wrap s exec --cd "$C/repo" --prompt-file "$T/p-clean.txt" --inject-skill "$C/sk/$SYN_ACCT_SLUG/SKILL.md"
  # cd 몫 — 커밋 뒤 만든 미추적 하위 폴더(사본에 복제되고 색인에는 이름이 들지 않는다 · iso-tree-scan 은 이름을 보지 않는다)를 --cd 로 준다
  #    → CLI cwd = <ISO>/w/<그 이름> 이 송신 전 검사 ⓔ 의 경로 값으로 든다
  { mkdir -p "$C/repo/$SYN_ACCT_SLUG" && printf 'untracked\n' > "$C/repo/$SYN_ACCT_SLUG/f.txt"; } || setup_fail "preflight-paths cd 폴더 준비 실패"
  wrap d exec --cd "$C/repo/$SYN_ACCT_SLUG" --prompt-file "$T/p-clean.txt"
  expect_11 s preflight-paths/preflight-paths; expect_11 d preflight-paths/preflight-paths
  expect_no_exec; expect_ver; expect_shim_cli
  verdict preflight-paths "스킬 $(detail s) · cd $(detail d) · $(counts)"
}

cell_preflight_env() {
  new_cell; mkrepo "$C/repo" || setup_fail "preflight-env 저장소 준비 실패"
  C_EXTRA=("LC_FZPROBE=$REPO_EMAIL")   # CLI env 허용 목록(LC_*)으로 넘는 값 — 검사 ⓕ 는 HOME = ISO 홈 아래라 저장소 메일로 판정한다
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_11 r preflight-env/preflight-env; expect_no_exec; expect_ver; expect_shim_cli
  verdict preflight-env "$(detail r) $(counts)"
}

cell_preflight_schema() {
  new_cell; mkrepo "$C/repo" || setup_fail "preflight-schema 저장소 준비 실패"
  printf '{"type": "object", "description": "%s/schema-note", "properties": {"ok": {"type": "string"}}}\n' "$SYN_HOME" > "$C/schema.json" \
    || setup_fail "preflight-schema 스키마 실패"
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-clean.txt" --schema "$C/schema.json"
  expect_11 r preflight-schema/preflight-schema; expect_no_exec; expect_ver; expect_shim_cli
  verdict preflight-schema "$(detail r) $(counts)"
}

cell_fake_home_preflight() {
  new_cell; mkrepo "$C/repo" || setup_fail "fake-home-preflight 저장소 준비 실패"
  local sent hits
  C_HOME="$C/fh/fz-gpt-iso.fakeho/home"   # 격리 꼴 가짜 HOME(독립 런처가 래퍼를 부르는 꼴) — 판정 집합은 이 HOME 을 빼고 계정 DB 홈으로 남는다
  { mkdir -p "$C_HOME" \
    && printf '{"type": "object", "description": "{ACCT_HOME}/fz-fixture-schema", "properties": {"ok": {"type": "string"}}}\n' > "$C/schema.tpl" \
    && printf 'fixture task: see {ACCT_HOME}/fz-fixture-note.txt\n' > "$C/p.tpl" \
    && h fill "$C/schema.tpl" "$C/schema.json" && h fill "$C/p.tpl" "$C/p.txt"; } || setup_fail "fake-home-preflight 입력 준비 실패"
  wrap a exec --cd "$C/repo" --prompt-file "$T/p-clean.txt" --schema "$C/schema.json"
  expect_11 a preflight-schema/preflight-schema
  [ "$(n_exec)" = 0 ] || miss "① 송신 전 11 인데 shim 호출 $(n_exec)건"
  wrap b exec --cd "$C/repo" --prompt-file "$C/p.txt"
  expect_rc b 0
  [ "$(n_exec)" = 1 ] || miss "② shim 호출 $(n_exec)건(기대 1)"
  sent="$C/o/b.txt.sent.txt"
  { [ -s "$sent" ] && grep -qF '@FZHOME@' "$sent"; } || miss "② 보낸 본문(\${OUT}.sent.txt)에 @FZHOME@ 가 없다"
  hits="$(h hits "$HOME_NEEDLE" "$sent" "$(recf argv.1)")"
  [ "$hits" = 0 ] || miss "② 보낸 본문 · shim argv 에 계정 DB 홈 원문 ${hits}건"
  expect_ver; expect_shim_cli
  verdict fake-home-preflight "① $(detail a) · ② $(detail b) home_hits=$hits · $(counts)"
}

cell_argv_clean() {
  new_cell; mkrepo "$C/repo" || setup_fail "argv-clean 저장소 준비 실패"
  local f hits
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-map.txt"
  expect_rc r 0
  [ "$(n_exec)" = 1 ] || miss "shim 호출 $(n_exec)건(기대 1)"
  for f in argv.1 env.1 cwd.1 config.1.toml; do [ -s "$(recf "$f")" ] || miss "대조: shim 기록 $f 가 없다"; done
  grep -q '^CODEX_HOME=.*/fz-gpt-iso\.[^/]*/gpt-home$' "$(recf env.1)" 2>/dev/null || miss "대조: shim env 의 CODEX_HOME 이 ISO gpt-home 이 아니다"
  [ "$(h has "$(recf argv.1)" '@FZHOME@')" -ge 1 ] || miss "대조: argv 프롬프트에 @FZHOME@ 가 없다(합성 홈 치환을 보지 못했다)"
  hits="$(h hits "$NEEDLES" "$(recf argv.1)" "$(recf env.1)" "$(recf cwd.1)" "$(recf config.1.toml)")"
  [ "$hits" = 0 ] || miss "shim 이 받은 argv · env · cwd · config 에 실제 홈 · 계정 낱말 · 합성 홈 ${hits}건"
  expect_ver; expect_shim_cli
  verdict argv-clean "$(detail r) hits=$hits $(counts)"
}

cell_cfgperm_env_filter() {
  new_cell; mkrepo "$C/repo" || setup_fail "cfgperm-env-filter 저장소 준비 실패"
  local a b
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-clean.txt" --config-permissions
  expect_rc r 0
  [ "$(n_exec)" = 1 ] || miss "shim 호출 $(n_exec)건(기대 1)"
  a="$(h pair "$(recf argv.1)" -c 'shell_environment_policy.ignore_default_excludes=false')"
  b="$(h pair "$(recf argv.1)" -c 'shell_environment_policy.exclude=')"
  { [ "$a" -ge 1 ] && [ "$b" -ge 1 ]; } 2>/dev/null || miss "--config-permissions 호출 argv 에 환경 변수 거름 -c 가 없다(ignore_default_excludes $a · exclude $b)"
  expect_ver; expect_shim_cli
  verdict cfgperm-env-filter "$(detail r) ignore_default_excludes=$a exclude=$b $(counts)"
}

cell_session_pin() {
  new_cell; mkrepo "$C/repo" || setup_fail "session-pin 저장소 준비 실패"
  local r i=0 p pins="" modes
  wrap e exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  wrap v review --cd "$C/repo" --uncommitted
  wrap s resume --cd "$C/repo" --prompt-file "$T/p-clean.txt" --session-file "$C/o/e.txt.session"
  for r in e v s; do
    i=$((i + 1))
    expect_rc "$r" 0
    p="$(h pin "$(recf "argv.$i")")"
    pins="$pins $r=${p// //}"
    [ "$p" = "1 1" ] || miss "$r argv 의 세션 고정 -c 짝 · default_permissions 원소 수가 1 · 1 이 아니다(${p// //})"
  done
  modes="$(tr '\n' '|' 2>/dev/null < "$(recf calls)")"
  [ "$modes" = "exec -C|exec review|exec resume|" ] || miss "shim 이 받은 모드 순서가 exec · review · resume 이 아니다"
  expect_ver; expect_shim_cli
  verdict session-pin "pins:$pins · exec $(detail e) · review $(detail v) · resume $(detail s) · $(counts)"
}

cell_statusless_home() {
  new_cell; mkrepo "$C/repo" || setup_fail "statusless-home 저장소 준비 실패"
  local sl="$C/sl/fz-gpt-iso.stless"
  mkdir -p "$sl/gpt-home" || setup_fail "statusless-home 격리 꼴 CLI 홈 실패"
  C_CODEX="$sl/gpt-home"
  wrap a exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_11 a check-home/statusless-home
  { [ "$(n_exec)" = 0 ] && [ "$(n_ver)" = 0 ]; } || miss "격리 준비 전 11 인데 shim 이 불렸다(호출 $(n_exec) · 판 확인 $(n_ver))"
  [ "$(iso_left)" = 0 ] || miss "11 뒤 셀 TMPDIR 에 격리 산출물이 남았다"
  # 대조 — 같은 격리 꼴 CODEX_HOME 에 옆 상태 파일 · 인증 미끼를 두면 지난다(11 이 '상태 없음' 때문임을 가른다)
  { : > "$sl.state.json" && printf '{}\n' > "$sl/gpt-home/auth.json"; } || setup_fail "statusless-home 대조 준비 실패"
  wrap b exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_rc b 0
  [ "$(n_exec)" = 1 ] || miss "대조: 상태 파일을 둔 같은 CODEX_HOME 호출에서 shim 호출 $(n_exec)건(기대 1)"
  expect_shim_cli
  verdict statusless-home "상태 없음 $(detail a) · 대조 $(detail b) · $(counts)"
}

cell_adddir_outside() {
  new_cell; { mkrepo "$C/repo" && mkdir -p "$C/outside"; } || setup_fail "adddir-outside 준비 실패"
  local ad
  wrap a exec --cd "$C/repo" --prompt-file "$T/p-clean.txt" --add-dir "$C/outside"
  expect_11 a add-dir/adddir-outside
  [ "$(n_exec)" = 0 ] || miss "사본 밖 --add-dir 인데 shim 호출 $(n_exec)건"
  expect_ver
  wrap b exec --cd "$C/repo" --prompt-file "$T/p-clean.txt" --add-dir "$C/repo/sub"
  expect_rc b 0
  [ "$(n_exec)" = 1 ] || miss "대조: shim 호출 $(n_exec)건(기대 1)"
  ad="$(h after "$(recf argv.1)" --add-dir)"
  case "$ad" in "$C/t/fz-gpt-iso."*/w/sub) ;; *) miss "대조: 저장소 안 --add-dir 가 ISO 사본 자리(<ISO>/w/sub)로 넘지 않았다" ;; esac
  expect_shim_cli
  verdict adddir-outside "밖 $(detail a) · 대조 $(detail b) · $(counts)"
}

cell_iso_gone() {
  new_cell; mkrepo "$C/repo" || setup_fail "iso-gone 저장소 준비 실패"
  local cwd rel iso left_a left_b
  wrap a exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_rc a 0
  cwd="$(cat "$(recf cwd.1)" 2>/dev/null)"
  rel="${cwd#"$C/t/"}"
  iso="$C/t/${rel%%/*}"
  case "$cwd" in
    "$C/t/fz-gpt-iso."*) [ ! -e "$iso" ] || miss "exit 0 뒤 그 호출의 ISO 가 남았다" ;;
    *) miss "대조: shim cwd 가 셀 TMPDIR 아래 ISO 가 아니다(ISO 가 그 자리에 생겼음을 확인하지 못했다)" ;;
  esac
  left_a="$(iso_left)"
  wrap b exec --cd "$C/repo" --prompt-file "$T/p-email.txt"
  expect_11 b preflight-prompt/preflight-prompt
  [ "$(n_ver)" -ge 2 ] || miss "대조: 송신 전 11 호출이 격리 준비(판 확인)에 닿지 않았다"
  left_b="$(iso_left)"
  { [ "$left_a" = 0 ] && [ "$left_b" = 0 ]; } || miss "호출 뒤 셀 TMPDIR 에 격리 산출물이 남았다(exit 0 뒤 ${left_a} · 11 뒤 ${left_b})"
  expect_shim_cli
  verdict iso-gone "exit0 $(detail a) left=$left_a · 11 $(detail b) left=$left_b · $(counts)"
}

cell_out_unmapped() {
  new_cell; mkrepo "$C/repo" || setup_fail "out-unmapped 저장소 준비 실패"
  local real
  printf 'SHIM_OUT=cwdpath\n' > "$SHIM_DIR/shim.env" || setup_fail "out-unmapped shim 동작 실패"
  real="$(cd "$C/repo" && pwd -P)" || setup_fail "out-unmapped 저장소 실경로 실패"
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_rc r 0
  grep -qF '/fz-gpt-iso.' "$(recf out.1)" 2>/dev/null || miss "대조: shim 이 -o 에 쓴 글에 ISO 사본 경로가 없다"
  grep -qxF "shim result: $real/README.md" "$C/o/r.txt" 2>/dev/null || miss "--out 의 경로가 저장소 실경로로 복원되지 않았다"
  ! grep -qF '/fz-gpt-iso.' "$C/o/r.txt" 2>/dev/null || miss "--out 에 ISO 경로가 남았다"
  expect_ver; expect_shim_cli
  verdict out-unmapped "$(detail r) $(counts)"
}

cell_skill_source() {
  new_cell; mkrepo "$C/repo" || setup_fail "skill-source 저장소 준비 실패"
  local st iso
  printf '# fixture skill\n\n## Role\n\nfixture role body\n' > "$C/t/SKILL.md" || setup_fail "skill-source 스킬 실패"
  # ① 주입 스킬 원본 폴더 = 셀 TMPDIR — 래퍼가 그 아래에 ISO 를 만든다(원본이 ISO 를 품는다)
  wrap a exec --cd "$C/repo" --prompt-file "$T/p-clean.txt" --inject-skill "$C/t/SKILL.md"
  expect_11 a skill/skill-source
  # ② 재사용 상태(독립 런처 꼴 — FZ_GPT_ISO_STATE) ISO 안 스킬 사본(gpt-home/skills) 밖 원본
  st="$(cell_env python3 "$ISO_PY" prepare --profile wrapper --cd "$C/repo" 2> "$C/prep.err")"
  case "$st" in
    "$C/t/fz-gpt-iso."*.state.json)
      iso="${st%.state.json}"
      { mkdir -p "$iso/io/sk" && cp "$C/t/SKILL.md" "$iso/io/sk/SKILL.md"; } || setup_fail "skill-source 재사용 ISO 스킬 실패"
      C_CODEX="$iso/gpt-home"
      C_EXTRA=("FZ_GPT_ISO_STATE=$st")
      wrap b exec --cd "$iso/w" --prompt-file "$T/p-clean.txt" --inject-skill "$iso/io/sk/SKILL.md"
      expect_11 b skill/skill-source
      cell_env python3 "$ISO_PY" cleanup --iso "$iso" > /dev/null 2>&1 || miss "재사용 ISO 정리(cleanup) 실패" ;;
    *) miss "재사용 상태 준비(gpt_iso.py prepare) 실패" ;;
  esac
  expect_no_exec
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict skill-source "ISO 를 품음 $(detail a) · ISO 안 스킬 사본 밖 $(detail b) · $(counts)"
}

cell_cli_under_home() {
  new_cell hh/bin; mkrepo "$C/repo" || setup_fail "cli-under-home 저장소 준비 실패"
  C_HOME="$C/hh"   # 셀 가짜 홈 — shim 이 그 아래(hh/bin)에만 있다
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_11 r cli/cli-under-home
  { [ "$(n_exec)" = 0 ] && [ "$(n_ver)" = 0 ]; } || miss "shim 이 불렸다(호출 $(n_exec) · 판 확인 $(n_ver))"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_shim_cli
  verdict cli-under-home "$(detail r) $(counts)"
}

# ── S2c2 셀 도우미
leak_of() {   # 래퍼 stderr 의 사후 단계 머리('GATE-FAIL(n): GPT-<머리>: <낱말> —') → 'GPT-<머리>/<낱말>' · 없으면 -
  local w
  w="$(sed -n 's/^GATE-FAIL([0-9]*): \(GPT-[A-Z-]*\): \([a-z0-9.-]*\) .*/\1\/\2/p' "$C/$1.err" 2>/dev/null | head -1)"
  printf '%s' "${w:--}"
}
shim_set() {   # $1=shim 폴더 · 나머지 KEY=VALUE — 옆 shim.env 를 그 값만으로 다시 쓴다(셸 인용)
  local d="$1" kv; shift
  : > "$d/shim.env" || return 1
  for kv in "$@"; do printf '%s=%q\n' "${kv%%=*}" "${kv#*=}" >> "$d/shim.env" || return 1; done
}
n_calls_in() { if [ -f "$1/rec/calls" ]; then wc -l < "$1/rec/calls" | tr -d ' '; else echo 0; fi; }   # 다른 shim 폴더의 CLI 호출 수
no_publish() {   # $1=실행 — 결과 파일 · 게시 산출물 넷이 없다
  local f
  [ ! -e "$C/o/$1.txt" ] || miss "$1 결과 파일이 있다"
  for f in sent-scan.json resume-rollout iso.json session; do [ ! -e "$C/o/$1.txt.$f" ] || miss "$1 실패인데 $f 가 게시됐다"; done
}

cell_autoload_unknown() {
  new_cell; mkrepo "$C/repo" || setup_fail "autoload-unknown 저장소 준비 실패"
  rm -f "$C/runs/gpt-autoload.local.json" || setup_fail "autoload-unknown 로컬 표 치우기 실패"   # 출하 표는 빈 표 — 두 표에 shim 판 행이 없다
  local probe row
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"   # shim 은 자동 로드를 흉내 내지 않는다 → 대조 자리 표지가 rollout 에 없다
  expect_11 r autoload-probe/autoload-probe
  grep -q '^GPT-ISO-AUTOLOAD:' "$C/r.err" 2>/dev/null || miss "자동 로드 시험 알림(GPT-ISO-AUTOLOAD:)이 없다 — 시험을 돌지 않았다"
  probe="$(h has "$(recf argv.1)" /io/autoload-probe.txt)"
  { [ "$(n_exec)" = 1 ] && [ "$probe" = 1 ]; } || miss "shim 호출 $(n_exec)건 · 첫 호출 시험 argv $probe(기대 1 · 1 — 시험 1회 · 본 호출 없음)"
  row="$(h jget "$C/runs/gpt-autoload.local.json" rows "$SHIM_VER")"
  [ -z "$row" ] || miss "시험 실패인데 로컬 표에 shim 판 행이 있다"
  [ -z "$(ls -A "$C/runs/gpt-autoload-evidence" 2>/dev/null)" ] || miss "시험 실패인데 증거 파일이 남았다"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict autoload-unknown "$(detail r) probe_argv=$probe $(counts)"
}

cell_autoload_local_table() {
  new_cell; mkrepo "$C/repo" || setup_fail "autoload-local-table 저장소 준비 실패"
  { rm -f "$C/runs/gpt-autoload.local.json" && shim_set "$SHIM_DIR" SHIM_AGENTS=1; } || setup_fail "autoload-local-table 준비 실패"
  local p1 p2 places esha ev
  wrap a exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_rc a 0
  grep -q '^GPT-ISO-AUTOLOAD:' "$C/a.err" 2>/dev/null || miss "첫 호출에 자동 로드 시험 알림이 없다"
  p1="$(h has "$(recf argv.1)" /io/autoload-probe.txt)"; p2="$(h has "$(recf argv.2)" /io/autoload-probe.txt)"
  { [ "$(n_exec)" = 2 ] && [ "$p1" = 1 ] && [ "$p2" = 0 ]; } || miss "첫 호출 shim 호출 $(n_exec)건 · 시험 argv $p1/$p2(기대 2 · 1/0 — 시험 1 · 본 호출 1)"
  places="$(h jget "$C/runs/gpt-autoload.local.json" rows "$SHIM_VER" places)"
  case "$places" in *'"gpt-home/AGENTS.md"'*) ;; *) miss "로컬 표 shim 판 행의 자리 목록에 대조 자리(gpt-home/AGENTS.md)가 없다" ;; esac
  ev="$C/runs/gpt-autoload-evidence/gpt-autoload-$SHIM_VER.json"
  esha="$(h jget "$C/runs/gpt-autoload.local.json" rows "$SHIM_VER" evidence_sha256)"
  { [ -s "$ev" ] && [ -n "$esha" ] && [ "$(h sha "$ev")" = "$esha" ]; } || miss "증거 파일이 없거나 sha256 이 행의 evidence_sha256 과 다르다"
  wrap b exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_rc b 0
  [ "$(n_exec)" = 3 ] || miss "둘째 호출 뒤 shim 호출 $(n_exec)건(기대 3 — 로컬 표 행으로 시험 없이 본 호출 1)"
  ! grep -q '^GPT-ISO-AUTOLOAD:' "$C/b.err" 2>/dev/null || miss "둘째 호출이 자동 로드 시험을 다시 돌았다"
  [ "$(cksum < "$SHIPPED" 2>/dev/null)" = "$SHIP0" ] || miss "설치 트리 자동 로드 표가 바뀌었다"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict autoload-local-table "첫 $(detail a) · 둘째 $(detail b) · places=${places// /} $(counts)"
}

cell_preroll_link() {
  new_cell; mkrepo "$C/repo" || setup_fail "preroll-link 저장소 준비 실패"
  local st iso real dup since sha_now n0
  local roll="2026/12/21/rollout-2026-12-21T00-00-00-$S_A.jsonl"
  wrap e exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_rc e 0
  # ① 앞 호출 resume 씨앗 폴더(${OUT}.resume-rollout)가 링크 — 실경로로 풀어 그 세션 rollout 을 새 ISO 세션 루트에 들인다
  { mv "$C/o/e.txt.resume-rollout" "$C/seed-real" && ln -s "$C/seed-real" "$C/o/e.txt.resume-rollout"; } || setup_fail "preroll-link 링크 씨앗 준비 실패"
  wrap s resume --cd "$C/repo" --prompt-file "$T/p-clean.txt" --session-file "$C/o/e.txt.session"
  expect_rc s 0
  since="$(h jget "$C/o/s.txt.sent-scan.json" main since_bytes)"
  [ "$since" -gt 0 ] 2>/dev/null || miss "① 링크 씨앗 resume 의 증분 기준(since_bytes)이 0 이거나 없다"
  # ② 재사용 상태(독립 런처 꼴) ISO 의 세션 루트(gpt-home/sessions)가 링크 — 그 세션 rollout 하나 + 다른 UUID rollout 하나
  st="$(cell_env python3 "$ISO_PY" prepare --profile wrapper --cd "$C/repo" 2> "$C/prep.err")"
  case "$st" in
    "$C/t/fz-gpt-iso."*.state.json)
      iso="${st%.state.json}"
      real="$iso/io/sess-real"
      { rm -rf "$iso/gpt-home/sessions" && mkdir -p "$real/2026/12/21" && cp "$C/seed-real/$roll" "$real/$roll" \
        && cp "$real/$roll" "$real/2026/12/21/rollout-2026-12-21T00-00-00-$S_1.jsonl" \
        && ln -s "$real" "$iso/gpt-home/sessions"; } || setup_fail "preroll-link 링크 세션 루트 준비 실패"
      C_CODEX="$iso/gpt-home"
      C_EXTRA=("FZ_GPT_ISO_STATE=$st")
      wrap a resume --cd "$iso/w" --prompt-file "$T/p-clean.txt" --session-file "$C/o/e.txt.session"
      expect_rc a 0
      since="$(h jget "$C/o/a.txt.sent-scan.json" main since_bytes)"
      sha_now="$(h sha "$real/$roll")"
      { [ "$since" -gt 0 ] && [ "$(h jget "$C/o/a.txt.sent-scan.json" main rollout_sha256)" = "$sha_now" ]; } 2>/dev/null \
        || miss "② 증분 기준 rollout 이 그 세션 UUID 의 rollout 이 아니다(since_bytes $since · rollout sha256 대조)"
      # ③ 같은 UUID rollout 이 둘(다른 날 폴더) → 11 resume-rollout · shim 미호출
      dup="$real/2026/12/20"
      { mkdir -p "$dup" && cp "$real/$roll" "$dup/rollout-2026-12-20T00-00-00-$S_A.jsonl"; } || setup_fail "preroll-link 겹친 rollout 준비 실패"
      n0="$(n_exec)"
      wrap b resume --cd "$iso/w" --prompt-file "$T/p-clean.txt" --session-file "$C/o/e.txt.session"
      expect_11 b resume/resume-rollout
      [ "$(n_exec)" = "$n0" ] || miss "③ 11 인데 shim 이 불렸다"
      cell_env python3 "$ISO_PY" cleanup --iso "$iso" > /dev/null 2>&1 || miss "재사용 ISO 정리(cleanup) 실패" ;;
    *) miss "재사용 상태 준비(gpt_iso.py prepare) 실패" ;;
  esac
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict preroll-link "① $(detail s) · ② $(detail a) · ③ $(detail b) · $(counts)"
}

cell_concurrent_resume() {
  new_cell; mkrepo "$C/repo" || setup_fail "concurrent-resume 저장소 준비 실패"
  local b2="$C/bin2" x="$C/x" pa pb n1 n2
  { mkdir -p "$b2" && cp "$T/shim" "$b2/codex" && chmod 755 "$b2/codex" && shim_set "$b2" "SHIM_SID=$S_1"; } \
    || setup_fail "concurrent-resume 둘째 shim 준비 실패"
  wrap a exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"   # 세션 S_A — 셀 shim
  C_PATH="$b2:$SYS_PATH"
  wrap b exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"   # 세션 S_1 — 둘째 shim
  expect_rc a 0; expect_rc b 0
  # ① 동시 resume 둘 — 각자 제 ISO · 제 세션 · 제 산출물
  C_PATH="$SHIM_DIR:$SYS_PATH"
  wrap ra resume --cd "$C/repo" --prompt-file "$T/p-clean.txt" --session-file "$C/o/a.txt.session" & pa=$!
  C_PATH="$b2:$SYS_PATH"
  wrap rb resume --cd "$C/repo" --prompt-file "$T/p-clean.txt" --session-file "$C/o/b.txt.session" & pb=$!
  wait "$pa" "$pb"
  C_PATH="$SHIM_DIR:$SYS_PATH"
  expect_rc ra 0; expect_rc rb 0
  { [ "$(cat "$C/o/ra.txt.session" 2>/dev/null)" = "$S_A" ] && [ "$(cat "$C/o/rb.txt.session" 2>/dev/null)" = "$S_1" ]; } \
    || miss "동시 resume 산출물 세션이 제 세션이 아니다"
  { [ "$(h has "$(recf argv.2)" "$S_A")" -ge 1 ] && [ "$(h has "$(recf argv.2)" "$S_1")" = 0 ] \
    && [ "$(h has "$b2/rec/argv.2" "$S_1")" -ge 1 ] && [ "$(h has "$b2/rec/argv.2" "$S_A")" = 0 ]; } 2>/dev/null \
    || miss "동시 resume 의 CLI argv 가 제 세션이 아니거나 남의 세션을 담았다"
  # ② 옆 파일 교차 대입 — b 의 세션 파일 옆에 a 의 resume 상태 사본 → 11 resume-mismatch · shim 미호출
  { mkdir -p "$x" && cp "$C/o/b.txt.session" "$x/x.txt.session" && cp "$C/o/a.txt.iso.json" "$x/x.txt.iso.json" \
    && cp -R "$C/o/b.txt.resume-rollout" "$x/x.txt.resume-rollout"; } || setup_fail "concurrent-resume 교차 대입 준비 실패"
  n1="$(n_exec)" n2="$(n_calls_in "$b2")"
  C_PATH="$b2:$SYS_PATH"
  wrap c resume --cd "$C/repo" --prompt-file "$T/p-clean.txt" --session-file "$x/x.txt.session"
  C_PATH="$SHIM_DIR:$SYS_PATH"
  expect_11 c prepare/resume-mismatch
  { [ "$(n_exec)" = "$n1" ] && [ "$(n_calls_in "$b2")" = "$n2" ]; } || miss "교차 대입 11 인데 shim 이 불렸다"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict concurrent-resume "a $(detail ra) · b $(detail rb) · 교차 $(detail c) · $(counts) shim2_exec=$(n_calls_in "$b2")"
}

cell_publish_order() {
  new_cell; mkrepo "$C/repo" || setup_fail "publish-order 저장소 준비 실패"
  local want="sent-scan.json resume-rollout iso.json session" pre="$C/o/p.txt." oa ob oc da d1 d2 dc scan0 roll0 iso0 parts
  # PATH 의 mv · cp 를 가로챈다 — mv 는 옮길 자리(마지막 인자)를 rec/mv.log 에 적고 옆 mv.fail 꼬리로 끝나는 자리에서 1 · cp 는 옆 cp.fail
  #   글이 든 자리에서 1 · 그 밖은 /bin/mv · /bin/cp 로 그대로 넘긴다
  { mkdir -p "$SHIM_DIR/rec" && cat > "$SHIM_DIR/mv" <<'MV'
#!/bin/bash
here="${0%/*}"
for last; do :; done
printf '%s\n' "$last" >> "$here/rec/mv.log"
if [ -f "$here/mv.fail" ]; then w="$(/bin/cat "$here/mv.fail")"; case "$last" in *"$w") exit 1 ;; esac; fi
exec /bin/mv "$@"
MV
  } || setup_fail "publish-order 기록용 mv 실패"
  { cat > "$SHIM_DIR/cp" <<'CP'
#!/bin/bash
here="${0%/*}"
for last; do :; done
if [ -f "$here/cp.fail" ]; then w="$(/bin/cat "$here/cp.fail")"; case "$last" in *"$w"*) exit 1 ;; esac; fi
exec /bin/cp "$@"
CP
  } || setup_fail "publish-order 가로채기 cp 실패"
  chmod 755 "$SHIM_DIR/mv" "$SHIM_DIR/cp" || setup_fail "publish-order 가로채기 실행 비트 실패"
  ord() { h order "$(recf mv.log)" "$pre" sent-scan.json resume-rollout iso.json session; }
  nparts() { find "$C/o" -name '*.part.*' | wc -l | tr -d ' '; }
  # A — 끝까지 게시
  : > "$(recf mv.log)"
  wrap p exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  da="$(detail p)"; expect_rc p 0
  oa="$(ord)"; [ "$oa" = "$want" ] || miss "A 게시 순서가 sent-scan → resume-rollout → iso.json → session 이 아니다"
  scan0="$(h sha "${pre}sent-scan.json")"; roll0="$(h dsha "${pre}resume-rollout")"; iso0="$(h sha "${pre}iso.json")"
  { [ -n "$scan0" ] && [ -n "$roll0" ] && [ -n "$iso0" ] && [ "$(cat "${pre}session" 2>/dev/null)" = "$S_A" ]; } || miss "A 산출물 넷이 게시되지 않았다"
  # B1 — 준비 단계(sent-scan 임시 이름 cp)에서 끊는다 → 13 GPT-PUBLISH sent-scan · 이름 바꾸기 0 · A 의 sent-scan · resume-rollout · iso.json
  #   그대로 · session 없음(래퍼가 시작 때 앞 session 을 치운다) · 임시 이름 0
  : > "$(recf mv.log)"
  { printf '.sent-scan.json.part.' > "$SHIM_DIR/cp.fail" && shim_set "$SHIM_DIR" "SHIM_SID=$S_1"; } || setup_fail "publish-order 준비 끊기 실패"
  wrap p exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  d1="$(detail p) $(leak_of p)"; expect_rc p 13
  [ "$(leak_of p)" = GPT-PUBLISH/sent-scan ] || miss "B1 사유 $(leak_of p)(기대 GPT-PUBLISH/sent-scan)"
  [ -z "$(ord)" ] || miss "B1 준비 단계에서 끊겼는데 게시 이름 바꾸기가 있었다"
  { [ "$(h sha "${pre}sent-scan.json")" = "$scan0" ] && [ "$(h dsha "${pre}resume-rollout")" = "$roll0" ] && [ "$(h sha "${pre}iso.json")" = "$iso0" ]; } \
    || miss "준비 단계 끊김이 앞 run 의 sent-scan · resume-rollout · iso.json 을 바꿨다"
  [ ! -e "${pre}session" ] || miss "B1 뒤 session 이 남았다"
  [ "$(nparts)" = 0 ] || miss "B1 뒤 임시 이름 $(nparts)개가 남았다"
  rm -f "$SHIM_DIR/cp.fail" || setup_fail "publish-order cp 끊기 치우기 실패"
  # B2 — 게시 단계(iso.json 이름 바꾸기)에서 끊는다 → 13 GPT-PUBLISH iso.json · 순서 sent-scan → resume-rollout → iso.json 에서 멈춤 ·
  #   이번 run 이 게시한 sent-scan · resume-rollout 은 지운다(없음) · A 의 iso.json 그대로 · session 없음 · 임시 이름 0
  : > "$(recf mv.log)"
  { printf '.iso.json' > "$SHIM_DIR/mv.fail" && shim_set "$SHIM_DIR" "SHIM_SID=$S_3"; } || setup_fail "publish-order 게시 끊기 실패"
  wrap p exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  d2="$(detail p) $(leak_of p)"; expect_rc p 13
  [ "$(leak_of p)" = GPT-PUBLISH/iso.json ] || miss "B2 사유 $(leak_of p)(기대 GPT-PUBLISH/iso.json)"
  ob="$(ord)"; [ "$ob" = "sent-scan.json resume-rollout iso.json" ] || miss "B2 게시가 sent-scan → resume-rollout → iso.json 에서 끊기지 않았다"
  [ "$(h sha "${pre}iso.json")" = "$iso0" ] || miss "게시 단계 끊김이 앞 run 의 iso.json 을 덮었다"
  { [ ! -e "${pre}sent-scan.json" ] && [ ! -e "${pre}resume-rollout" ]; } || miss "B2 가 게시한 sent-scan · resume-rollout 이 남았다"
  [ ! -e "${pre}session" ] || miss "B2 뒤 session 이 남았다(앞 run 것이든 끊긴 run 것이든 resume 이 이을 수 있다)"
  parts="$(nparts)"; [ "$parts" = 0 ] || miss "B2 뒤 임시 이름 ${parts}개가 남았다"
  # C — 다시 돌린다 → 같은 순서로 새 세션 게시
  : > "$(recf mv.log)"
  { rm -f "$SHIM_DIR/mv.fail" && shim_set "$SHIM_DIR" "SHIM_SID=$S_4"; } || setup_fail "publish-order 재시도 준비 실패"
  wrap p exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  dc="$(detail p)"; expect_rc p 0
  oc="$(ord)"; [ "$oc" = "$want" ] || miss "C 게시 순서가 다르다"
  [ "$(cat "${pre}session" 2>/dev/null)" = "$S_4" ] || miss "다시 돌린 run 의 세션이 게시되지 않았다"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict publish-order "A $da · B1 $d1 · B2 $d2 parts=$parts · C $dc · $(counts)"
}

cell_post_scan_12() {
  new_cell; mkrepo "$C/repo" || setup_fail "post-scan-12 저장소 준비 실패"
  shim_set "$SHIM_DIR" "SHIM_INPUT=fixture echo $REPO_EMAIL" || setup_fail "post-scan-12 shim 동작 실패"
  wrap r exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  expect_rc r 12
  [ "$(leak_of r)" = GPT-LEAK/post-scan ] || miss "사유 $(leak_of r)(기대 GPT-LEAK/post-scan)"
  no_publish r
  [ "$(n_exec)" = 1 ] || miss "shim 호출 $(n_exec)건(기대 1)"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict post-scan-12 "rc=$(rc_of r) why=$(leak_of r) $(counts)"
}

cell_post_scan_r2_attribution() {
  new_cell
  { mkrepo "$C/re" && printf 'contact %s\n' "$REPO_EMAIL" > "$C/re/notes.txt" && G -C "$C/re" add notes.txt && G -C "$C/re" commit -qm notes \
    && mkrepo "$C/rc"; } || setup_fail "post-scan-r2-attribution 저장소 준비 실패"   # re = 추적 파일에 저장소 합성 메일(저장소 보고 email) · rc = 깨끗
  local kinds r2 lk r
  # r2 통과 — 보고에 email · 도구 출력에만 email → 보고만(r2) · 0
  shim_set "$SHIM_DIR" "SHIM_TOOLOUT=notes.txt: contact $REPO_EMAIL" || setup_fail "post-scan-r2-attribution shim 동작 실패"
  wrap p exec --cd "$C/re" --prompt-file "$T/p-clean.txt"
  expect_rc p 0
  kinds="$(h jget "$C/o/p.txt.sent-scan.json" main repo_kinds)"
  r2="$(h jget "$C/o/p.txt.sent-scan.json" main r2)"; lk="$(h jget "$C/o/p.txt.sent-scan.json" main leak)"
  { [ "$kinds" = '["email"]' ] && [ "$r2" -ge 1 ] && [ "$lk" = 0 ]; } 2>/dev/null || miss "r2 통과: 보고 꼴 · r2 · leak 이 기대(email · 1 이상 · 0)와 다르다"
  # (a) 예외 없음 — 보고 없는 저장소 · 도구 출력 email → 12
  wrap a exec --cd "$C/rc" --prompt-file "$T/p-clean.txt"
  # (b) 전량 면제 아님 — 보고 email · 도구 출력 path(합성 홈) → 12
  shim_set "$SHIM_DIR" "SHIM_TOOLOUT=listing $SYN_HOME/notes.txt" || setup_fail "post-scan-r2-attribution shim 동작 실패"
  wrap b exec --cd "$C/re" --prompt-file "$T/p-clean.txt"
  # (c) 이웃 꼴 — 보고 email · 모델 입력 email → 12(r2 는 도구 출력에만)
  shim_set "$SHIM_DIR" "SHIM_INPUT=fixture echo $REPO_EMAIL" || setup_fail "post-scan-r2-attribution shim 동작 실패"
  wrap c exec --cd "$C/re" --prompt-file "$T/p-clean.txt"
  for r in a b c; do
    expect_rc "$r" 12
    [ "$(leak_of "$r")" = GPT-LEAK/post-scan ] || miss "($r) 사유 $(leak_of "$r")(기대 GPT-LEAK/post-scan)"
    no_publish "$r"
  done
  [ "$(n_exec)" = 4 ] || miss "shim 호출 $(n_exec)건(기대 4)"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict post-scan-r2-attribution "r2 $(detail p) kinds=$kinds r2=$r2 leak=$lk · (a) $(rc_of a) $(leak_of a) · (b) $(rc_of b) $(leak_of b) · (c) $(rc_of c) $(leak_of c) · $(counts)"
}

cell_artifacts_no_real_path() {
  new_cell
  local repo="$SYN_HOME/c$N-repo" sk="$SYN_HOME/c$N-sk/fz-fixture-skill" f hits ctl files inputs
  { mkrepo "$repo" && mkskill "$sk"; } || setup_fail "artifacts-no-real-path 준비 실패"   # 저장소 · 주입 스킬 모두 합성 홈 아래(실사용 꼴)
  { (cd "$repo" && pwd -P) > "$C/realpath-repo.txt" && (cd "$sk" && pwd -P) > "$C/realpath-skill.txt"; } || setup_fail "artifacts-no-real-path 실경로 실패"
  # 대조 — 경로를 싣는 입력(저장소 · 주입 스킬 · 프롬프트) 셋마다 합성 홈 미끼가 바늘에 걸리는지 따로 센다(입력마다 한 건 — 빈 판정이 아니다).
  #   저장소 · 스킬은 실경로(합성 홈 아래) · 프롬프트는 본문(합성 홈 · 경로 문맥 계정 꼴). 판정 = 공용 도우미 shim_leak_zero_check(대조 수 ≥ 입력 수)
  inputs=3 ctl=0
  for f in "$C/realpath-repo.txt" "$C/realpath-skill.txt" "$T/p-map.txt"; do
    [ "$(h hits "$NEEDLES" "$f")" -ge 1 ] 2>/dev/null && ctl=$((ctl + 1))
  done
  wrap r exec --cd "$repo" --prompt-file "$T/p-map.txt" --inject-skill "$sk/SKILL.md"
  expect_rc r 0
  files=("$C/o/r.txt.iso.json" "$C/o/r.txt.sent-scan.json" "$C/tel/gpt-calls.tsv" "$C/tel/gpt-skill-usage.tsv")
  for f in "${files[@]}"; do [ -s "$f" ] || miss "대조: ${f##*/} 가 없거나 비었다"; done
  while IFS= read -r f; do files+=("$f"); done < <(find "$C/o/r.txt.resume-rollout" -type f 2>/dev/null)
  [ "${#files[@]}" -ge 5 ] || miss "대조: resume-rollout 안 파일이 없다"
  hits="$(h hits "$NEEDLES" "${files[@]}")"
  shim_leak_zero_check artifacts-no-real-path "$inputs" "$ctl" \
    || miss "대조: 경로를 싣는 입력 ${inputs}개 중 미끼가 바늘에 걸린 입력 ${ctl}개(셀이 빈 판정이다)"
  [ "$hits" = 0 ] || miss "resume 상태 사본 · sent-scan · resume-rollout · 텔레메트리에 미끼 홈 경로 · 계정 낱말 ${hits}건"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict artifacts-no-real-path "$(detail r) files=${#files[@]} hits=$hits inputs=$inputs ctl=$ctl $(counts)"
}

cell_resume_legacy_11() {
  new_cell; mkrepo "$C/repo" || setup_fail "resume-legacy-11 저장소 준비 실패"
  wrap e exec --cd "$C/repo" --prompt-file "$T/p-clean.txt"
  wrap s resume --cd "$C/repo" --prompt-file "$T/p-clean.txt" --session-file "$C/o/e.txt.session"   # 대조 — 사본이 있으면 이어진다
  expect_rc e 0; expect_rc s 0
  rm -f "$C/o/e.txt.iso.json" || setup_fail "resume-legacy-11 사본 치우기 실패"
  wrap l resume --cd "$C/repo" --prompt-file "$T/p-clean.txt" --session-file "$C/o/e.txt.session"
  expect_11 l prepare/resume-legacy
  [ "$(n_exec)" = 2 ] || miss "shim 호출 $(n_exec)건(기대 2 — exec · 대조 resume · 11 resume 은 부르지 않는다)"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict resume-legacy-11 "대조 $(detail s) · 사본 없음 $(detail l) · $(counts)"
}

cell_review_turn_from() {
  new_cell; mkrepo "$C/repo" || setup_fail "review-turn-from 저장소 준비 실패"
  shim_set "$SHIM_DIR" SHIM_TURN=0 SHIM_CHILD=review || setup_fail "review-turn-from shim 동작 실패"
  local src kid
  wrap v review --cd "$C/repo" --uncommitted
  expect_rc v 0
  src="$(h jget "$C/o/v.txt.sent-scan.json" main turn_source)"
  kid="$(h jget "$C/o/v.txt.sent-scan.json" children 0 turn_source)"
  [ "$src" = turn-from ] || miss "주 rollout turn_source 가 turn-from 이 아니다($src)"
  [ "$kid" = own ] || miss "review 하위 rollout 을 따로 훑지 않았다(children[0].turn_source $kid)"
  [ -s "$C/o/v.txt" ] || miss "결과 파일이 없다"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict review-turn-from "$(detail v) turn_source=$src child=$kid $(counts)"
}

cell_review_no_turn() {
  new_cell; mkrepo "$C/repo" || setup_fail "review-no-turn 저장소 준비 실패"
  shim_set "$SHIM_DIR" SHIM_TURN=0 || setup_fail "review-no-turn shim 동작 실패"
  wrap v review --cd "$C/repo" --uncommitted
  expect_rc v 12
  [ "$(leak_of v)" = GPT-LEAK-UNCHECKED/scan-input ] || miss "사유 $(leak_of v)(기대 GPT-LEAK-UNCHECKED/scan-input)"
  no_publish v
  [ "$(n_exec)" = 1 ] || miss "shim 호출 $(n_exec)건(기대 1)"
  [ "$(iso_left)" = 0 ] || miss "셀 TMPDIR 에 격리 산출물이 남았다"
  expect_ver; expect_shim_cli
  verdict review-no-turn "rc=$(rc_of v) why=$(leak_of v) $(counts)"
}

cell_ancestor_rules_outside() {   # F-1138 — 격리 사본으로 옮겨 돌므로 원본 자리의 조상 규칙 문서가 CLI 의 상위 폴더에 없다
  new_cell; local n
  { mkdir -p "$C/up" && printf 'UP-RULE-C\n' > "$C/up/CLAUDE.md" && printf 'UP-RULE-A\n' > "$C/up/AGENTS.md" \
    && mkrepo "$C/up/repo" "OWN-RULE" && printf 'change\n' >> "$C/up/repo/README.md"; } || setup_fail "f1138 저장소 준비 실패"
  wrap e exec --cd "$C/up/repo" --prompt-file "$T/p-clean.txt"
  wrap r review --cd "$C/up/repo" --uncommitted
  expect_rc e 0; expect_rc r 0
  [ "$(n_exec)" = 2 ] || miss "shim 호출 $(n_exec)건(기대 2)"
  for n in 1 2; do [ "$(cat "$(recf rules.$n)" 2>/dev/null)" = "OWN-RULE" ] || miss "호출 $n 이 cwd 위에서 읽은 규칙 문서 $(grep -c . "$(recf rules.$n)" 2>/dev/null)줄(기대 저장소 자신의 1줄)"; done
  (cd "$C/up/repo" && CODEX_HOME="$C/ctl" "$SHIM_DIR/codex" exec probe > /dev/null 2>&1)
  [ "$(grep -c 'RULE' "$(recf rules.3)" 2>/dev/null)" = 3 ] || miss "대조: 원본 자리의 같은 걷기가 규칙 문서 셋을 읽지 못했다"
  expect_shim_cli
  verdict f1138-ancestor-rules-outside "exec $(detail e) · review $(detail r) $(counts)"
}

cell_preflight_prompt
cell_preflight_title
cell_preflight_autoload
cell_preflight_skill
cell_preflight_paths
cell_preflight_env
cell_preflight_schema
cell_fake_home_preflight
cell_argv_clean
cell_cfgperm_env_filter
cell_session_pin
cell_statusless_home
cell_adddir_outside
cell_iso_gone
cell_out_unmapped
cell_skill_source
cell_cli_under_home
cell_autoload_unknown
cell_autoload_local_table
cell_preroll_link
cell_concurrent_resume
cell_publish_order
cell_post_scan_12
cell_post_scan_r2_attribution
cell_artifacts_no_real_path
cell_resume_legacy_11
cell_review_turn_from
cell_review_no_turn
cell_ancestor_rules_outside

want=$(printf '%s\n' $EXPECT_CELLS | LC_ALL=C sort -u); got=$(printf '%s\n' $RAN | LC_ALL=C sort -u)
if [ "$want" = "$got" ]; then echo "PASS  셀 집합: 판정한 셀 = 기대 셀 ($(printf '%s\n' "$want" | grep -c .)개)"
else echo "FAIL  셀 집합  — 빠짐 [$(comm -23 <(printf '%s\n' "$want") <(printf '%s\n' "$got") | tr '\n' ' ')] · 더함 [$(comm -13 <(printf '%s\n' "$want") <(printf '%s\n' "$got") | tr '\n' ' ')]"; fail=$((fail + 1)); fi
if [ "$(cksum < "$SHIPPED" 2>/dev/null)" = "$SHIP0" ]; then echo "PASS  설치 트리 자동 로드 표: 실행 전후 같다"
else echo "FAIL  설치 트리 자동 로드 표(scripts/gpt-autoload.json)가 실행 중 바뀌었다"; fail=$((fail + 1)); fi
echo
echo "$fail 건 실패"
DONE=1
[ "$fail" -eq 0 ] || exit 1
echo "ISO_WRAPPER_FIXTURE_OK"
