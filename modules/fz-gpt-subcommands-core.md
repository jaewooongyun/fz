# fz-gpt 서브커맨드 (Core) — review / verify / verify-gates / validate / check

> **Scope of Applicability**: `fz-gpt` SKILL.md의 주력 서브커맨드. 어느 스킬이 어느 kind 를 부르는지는 레지스트리 `scripts/gpt-kinds.json` 의 `callers` 가 정본이다.
>
> **Purpose**: 가장 자주 사용되는 서브커맨드(주력) 정의 + verdict contract. 보조는 `modules/fz-gpt-subcommands-aux.md` 참조.

## 목차

**review** (주력, fz-review P5) · **verify** (Q1-Q8, fz-plan P2) · **verify-gates** (게이트 원장 판정, fz-plan P2 **추가** 호출) · **validate** (역검증, fz-review P5.5) · **check** (verdict contract: pass/warn/fail)

> ⛔ **아래 예시는 전부 정문(`scripts/gpt-call.sh <kind>`) 호출이다** — 호출자는 kind 와 입력(`--cd` · `--out` · `--prompt-file` …)만 쓴다. 모드 · 역할 스킬 · schema · 고정 플래그는 레지스트리 `scripts/gpt-kinds.json` 이 정한다(생성 표: `skills/fz-gpt/SKILL.md`). 모델·effort 는 적지 않는다(`modules/gpt-strategy.md` § 모델·effort 선택). ⛔ 래퍼 · GPT CLI 를 직접 부르지 않는다.
> 정문이 부르는 래퍼(`scripts/gpt-exec.sh`)가 `modules/fz-gpt-bash-hygiene.md` 의 교훈(stdin 닫기 · trust check · readback · `--` 구분자 · review 모드 Base Verification Gate)을 대신 처리한다.
> 프롬프트는 `--prompt-file` 로만 받는다 — 아래 `P_*` 는 앞 줄에서 heredoc 으로 쓴 임시 파일이다. 읽기 범위는 래퍼가 모든 호출에 격리 config 의 허용 목록 권한 프로필(세션 고정 `-c default_permissions="…"`)로 **강제**한다(사용자 config 보다 우선) — 읽는 곳은 `:minimal` · 격리 사본 · 도구 뿌리뿐이고 디스크 전체 읽기는 없다. 옛 `sandbox_mode` 읽기 전용 · `--sandbox` 플래그는 쓰지 않는다.
> 재검증 횟수 · 같은 입력 멈춤 · 사후 대조 뒤 재호출(`FZ_GPT_RECALL=post-check`)은 `modules/cross-validation.md` § 재검증 라운드 상한 이 정본이다 — 넘치면 정문 exit 19. 세는 kind 의 아래 호출 줄은 env `FZ_GPT_ARTIFACT=<산출물 계열>` · `FZ_WORK_DIR` 를 단다 — 계열과 작업 폴더는 **호출자가 정한다**(§ verify · § verify-gates · § validate 호출자 표 · 단일 호출자 레시피 § resume 교차 는 `plan`). 빠진 줄은 상한 밖이라 `gpt_kinds.py lint --consumers` 가 실패한다. exit 19 면 다시 부르지 않는다(`same-input` 은 stderr 가 가리킨 직전 판정 파일을 쓴다).

## review -- 코드 리뷰 (주력)

fz-review의 Phase 5 GPT 부분. **래퍼 review 모드 한 경로.**

```bash
# 공유 모듈은 대상 저장소 사본 안에 있어야 읽힌다(허용 목록 — 사본 밖은 못 읽는다)
"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" review --cd "$GIT_ROOT" --out "$REVIEW_FILE" --base "$BASE_BRANCH"
# reviewer 는 CLI 암묵 선택이다 — 정문은 텔레메트리 라벨(--gpt-skill reviewer)만 붙이고 경로를 넘기지 않는다
```

**정문 입력**: kind 마다 `scripts/gpt-kinds.json` 의 `inputs` 다(review: `--cd` · `--out` · `--base|--uncommitted|--commit` · 선택 `--title` · `--expected-branch`). `--schema` · `--ephemeral` 은 레지스트리 몫이라 넘기면 정문이 10 으로 거부한다. `--model` · `--effort` 는 보통 넘기지 않는다 — 세션 선택 > config 다(정본 `modules/gpt-strategy.md` § 모델·effort 선택)

**공유 모듈**: `--add-dir` 는 **쓰기 가능한 작업공간 뿌리**를 더하는 플래그다. CLI 의 `resume` 은 그 앞에 둔 `--add-dir` 를 저장된 집합에 더한다 [verified: https://learn.chatgpt.com/docs/non-interactive-mode 2026-12-23] — 래퍼의 resume 모드는 받지 않는다(exit 10 · last audited: 2026-12-23 — 이 플래그만). GPT 는 허용 목록 격리 프로필로 돌아 대상 저장소(`--cd`) git 최상위의 사본 · 도구 뿌리만 읽는다 — 사본 밖(홈 · 다른 저장소)의 공유 모듈은 읽지 못한다. 래퍼는 `--add-dir` 를 사본 안 자리로 바꿔 넘기고 사본 밖이면 11(adddir-outside)로 막는다. 모듈화 리뷰에서 공유 모듈·소비자 코드를 꼭 보게 하려면 프로젝트 `CLAUDE.md` `## Shared Modules` 경로를 exec 프롬프트에 적는다 — review 모드는 diff 를 기준으로 필요한 파일을 스스로 연다.

**⚠️ `review`는 flag-only**: GPT CLI review 모드는 PROMPT positional을 받지 않는다 — 리뷰 대상 선택은 플래그(`--base`/`--uncommitted`/`--commit`)로만. 프롬프트 주입이 필요하면 review 모드 kind 가 아니라 exec 모드 kind(`gpt-call.sh verify` 형식, §verify)를 쓴다. 정문은 review 모드 kind 에 `--prompt-file` 을 받지 않고 래퍼는 review 에 프롬프트를 넘기지 않아 이 충돌을 구조적으로 막는다.

## verify -- 계획 검증

fz-plan의 Phase 2. **kind `verify` — 래퍼 exec · architect 본문 주입 · `gpt_review_schema`(레지스트리).** 역할 본문을 찾지 못하면 정문이 레지스트리의 폴백 지시를 프롬프트 앞에 붙인다.

⛔ **verify 는 Claude 가 쓴 계획을 받아 대조한다** — 입력에 계획 본문이 있고, 합격은 Q1~Q8 판정과 issues 다. 계획을 보지 않고 요구 원문만으로 GPT 가 자기 계획을 세우는 것은 `independent-plan` 이다(`modules/fz-gpt-subcommands-aux.md` § independent-plan). 둘을 같은 검증으로 세지 않는다(F-471 · F-508).

**산출물 계열(`ARTIFACT`)과 작업 폴더(`WORK_DIR`)는 호출자가 정한다** — 이 레시피는 여러 호출자가 같이 쓴다. 계열을 밝힌 호출만 재검증 라운드 상한(`modules/cross-validation.md` § 재검증 라운드 상한)에 센다.

| 호출자 | `ARTIFACT` | `WORK_DIR` |
|---|---|---|
| fz-plan Phase 2 | `plan` | 티켓 작업 폴더 — 같은 라운드의 `verify-gates` 와 한 원장(`{WORK_DIR}/gpt-rounds.json`). 작업 폴더가 없으면(저장 없이 진행) `WORK_DIR=` 빈 값 — 세션 원장(`${FZ_RUN_STATE:-~/.fz/runs}/<pipeline_id>/gpt-rounds.json`)에 센다 |
| fz-discover `--deep` · 직접 `/fz-gpt verify` | 빈 값(`ARTIFACT=`) — 산출물 계열 밖이라 세지 않는다 | 없어도 된다 |

```bash
: "${ARTIFACT?호출자가 산출물 계열을 정한다 — 위 호출자 표(빈 값이면 세지 않는다)}"
: "${ARTIFACT:+${WORK_DIR?세는 호출은 호출자가 WORK_DIR 를 정한다 — 작업 폴더 없음(저장 없이 진행)은 WORK_DIR 를 빈 값으로 정한다 → 세션 원장}}"
cat > "$P_VERIFY" <<EOF
이 구현 계획을 검증하라.
CLAUDE.md ## Code Conventions 섹션의 가이드라인을 참조하라.

## 계획
$PLAN_CONTENT

## 영향 심볼
$AFFECTED_SYMBOLS

## 설계 스트레스 테스트 독립 검증 (필수)
계획의 핵심 설계 결정에 대해 아래 8가지 질문을 독립적으로 평가하라.
계획에 이미 리스크 매트릭스가 있더라도, 동의 여부와 무관하게 자체 판단하라.

Q1 다중성: 제안된 설계가 1개일 때와 N개일 때 동일하게 작동하는가?
Q2 소비자 영향: 변경의 소비자(상위 레이어)에 새 분기/타입/프로토콜이 필요한가?
Q3 복잡도 이동: 한 레이어의 단순화가 다른 레이어의 복잡도 증가로 이어지는가?
Q4 경계 케이스: 이 추상화가 커버하지 못하는 케이스는 무엇이고, 대안은?
Q5 접근 경계: '차단/제거/캡슐화'를 의도한 접근 경로가 실제로 차단되는가? access modifier(public/internal/private)가 의도와 일치하는가? 기존 코드가 이벤트 채널을 우회하여 직접 호출하는 경로가 남아있지 않은가?
Q6 이벤트 스코프: 이벤트/로그 전송 설계가 포함되어 있다면, 각 이벤트가 측정 목적에 부합하는가? 이벤트 발화 위치의 컨텍스트가 측정 대상과 일치하는가?
Q7 소비자 코드 품질: 모듈화/캡슐화 작업인 경우, 앱 측 소비자 코드가 모듈의 public API를 올바르게 사용하는가? 앱 생명주기 진입점(AppDelegate, SceneDelegate, UIWindow extension)의 모듈 연동이 정상인가? 모듈화 이전의 레거시 패턴이 앱에 남아있지 않은가?
Q8 함의 커버리지: 계획이 지시의 "문자적 범위"뿐 아니라 "의미론적 범위"를 커버하는가? 제거/변경 대상이 존재하게 된 이유(원인 코드)까지 범위에 포함됐는가? 지시로 인해 무효화되는 코드(결과 코드)가 처리됐는가? verdict: pass/warn/fail + reasoning. (참조: modules/lead-reasoning.md)

각 질문에 대해 verdict(pass/warn/fail)와 reasoning을 제시하라.
계획의 리스크 매트릭스가 빈약하거나 누락된 경우 반드시 지적하라.
Anti-Pattern Constraints가 있으면 각 금지 패턴의 실효성을 검증하라.
EOF
FZ_GPT_ARTIFACT="$ARTIFACT" FZ_WORK_DIR="${WORK_DIR:-}" "${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify --cd "$GIT_ROOT" --out "$REVIEW_FILE" --prompt-file "$P_VERIFY"
```

### resume 교차 (fz-plan Phase 2 · 1a 독립 플랜을 띄운 run — 기본)

독립 플래너(kind `independent-plan` · `--keep-iso`)의 세션을 이어 위 틀(Q1–Q8 · `gpt_review_schema`)로 Claude 플랜을 검증한다 — 플래너가 이미 읽은 맥락을 다시 읽지 않는다. ⛔ 세션 파일이 없으면 위 기본 `verify` 다 — 그 프롬프트 · 인자는 바뀌지 않는다(`tests/fixtures/plan-wiring/parallel-arms/run.sh` 가 가짜 CLI 로 대조한다).

```bash
# 정문이 감사(gpt-{run}.audit.json)의 iso · sessionFile 을 읽는다 — sessionFile 은 런처 판정까지 통과한(exit 0) run 에만 있다
#   (오염 15 · 6축 14 · planner 거부 17 로 끝난 run 은 런처가 세션 파일을 지운다).
# ⛔ resume 은 --inject-skill 을 받지 않는다 — 정문이 architect 본문을 P_VERIFY 앞에 붙여 $P_CROSS 에 쓰고 --gpt-skill-path 로 판정만 받는다.
#    격리 홈(CODEX_HOME=<iso>/gpt-home)은 이 호출의 래퍼에만 주고, 끝나면 런처 cleanup 으로 지운다(E3 — 인증은 링크뿐이다)
FZ_GPT_ARTIFACT=plan FZ_WORK_DIR="${WORK_DIR:?fz-plan 작업 폴더 — 라운드 원장 자리}" "${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify-cross --audit "$AUDIT" --cd "$GIT_ROOT" --out "$REVIEW_FILE" \
  --prompt-file "$P_VERIFY" --prompt-out "$P_CROSS"
```
- ⛔ 감사에 `sessionFile` 이 없으면(런처가 `--keep-iso` 없이 돌았거나 실패했다) 정문이 resume 하지 않고 10 으로 끝낸다 — 그때 `iso` 가 있으면 같은 cleanup 으로 지운다. 호출자는 기본 `verify` 로 간다
- ⛔ 앞 라운드 resume 교차가 격리 폴더를 지웠으면(플랜을 고친 뒤 두 번째 Phase 2 — 감사의 `iso` 가 이미 없다) 정문이 같은 10 으로 끝낸다 — 호출자는 같은 폴백대로 기본 `verify` 로 간다(F-578)
- resume 도 같은 허용 목록 권한 프로필로 돈다 — 교차 전에 정문이 `cross-open` 으로 첫 패스의 작업 폴더 deny 를 풀고 작업 폴더 사본을 다시 복사 · 가린다(옛 읽기 전용 덮어쓰기는 디스크 전체 읽기가 생겨 없앴다). 이 단계는 교차 검증이라 독립이 아니어도 된다. 독립은 첫 패스의 몫이다

## verify-gates -- 게이트 원장 판정 (fz-plan Phase 2 추가 호출)

⛔ **`verify`를 대체하지 않는다 — 별도 호출로 추가한다.** `gpt_gate_verdict_schema`에는 `issues`·`verdict`가 없어, 교체하면 fz-plan의 Issue Tracker 기록·scope challenge·Gate 2 승인 입력이 사라진다.

발동: 원장이 있을 때만. 원장이 없으면 게이트 판정이 무의미하다.

⛔ **대상 원장 · 산출물 계열 · 작업 폴더는 호출자가 정한다** — 특정 파일명에 묶지 않는다. 작업 폴더(`WORK_DIR`)는 라운드 원장 `{WORK_DIR}/gpt-rounds.json` 의 자리다 — 같은 라운드의 `verify` · `validate` 와 같은 폴더여야 한 원장에 든다(`modules/cross-validation.md` § 재검증 라운드 상한). 작업 폴더가 없는 세션(저장 없이 진행)에는 게이트 원장이 없어 이 kind 를 부르지 않는다.

| 호출자 | 원장 | 시점 | 계열(`ARTIFACT`) |
|---|---|---|---|
| fz-plan Phase 2 | `{WORK_DIR}/gates/plan.draft.md` | 확정 **전** — 판정을 반영해 확정한다 | `plan` |
| fz-review Phase 5.5 | `--verify-scope` 부분 원장 `{WORK_DIR}/review/verify-scope.md`(고른 게이트 0 이면 부르지 않는다) | 확정 **후** — 변경된 코드 기준 재판정 | `code` |

```bash
: "${LEDGER:?호출자가 원장 경로를 정한다 — plan: gates/plan.draft.md · review: --verify-scope 부분 원장}"
: "${ARTIFACT:?호출자가 산출물 계열을 정한다 — fz-plan Phase 2: plan · fz-review Phase 5.5: code}"
: "${WORK_DIR:?호출자가 작업 폴더를 정한다 — 라운드 원장이 그 폴더에 남는다}"
[ -f "$LEDGER" ] || exit 0   # 원장 없으면 이 호출 자체를 생략

# ⛔ 정본 경로로 부른다 — 상대 경로는 cwd 가 플러그인 루트가 아닐 때 조용히 깨진다
#    (`FZ_PLUGIN_ROOT` 는 `scripts/resolve-plugin-root.sh` 로 해석한다). 역할 없음 · gpt_gate_verdict_schema 는 레지스트리 몫이다
FZ_GPT_ARTIFACT="$ARTIFACT" FZ_WORK_DIR="$WORK_DIR" "${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify-gates --cd "$GIT_ROOT" --out "$GATE_VERDICT_FILE" --prompt-file "$PROMPT"
```

프롬프트에 **원장 경로와 내용을 함께** 넣는다. CHECK · PIN 이 부르는 파일 가운데 저장소(`--cd`) 밖의 것은 본문도 싣는다 — 평가자는 그 파일을 열 수 없다. 빠지면 `--verdict-check` 가 이름을 댄다(F-1289). 현재 `verify` 템플릿에는 WORK_DIR·ledger 변수가 없어 그대로는 게이트를 볼 수 없다.

```
[원장 경로] {LEDGER 절대경로}
[원장 내용]
{cat "$LEDGER"}

각 게이트마다 판정 1행. ⛔ 통과한 게이트도 표현하라 — 누락은 미판정이며 통과가 아니다.
id·title·kind 는 원장 줄과 **글자 그대로** 복사하라(축약·요약 금지 — `--verdict-check` 가 stale 응답으로 거부한다). title 이 100자를 넘어도 그대로 쓴다.
축: measurement_fit(CHECK 가 제목이 말하는 것을 측정하는가) · noninteractive · rerunnable ·
    determinism · side_effects(서술) · post_procedure(판 끝 절차 뒤 시점 — 아래)
[판 끝 절차] {원장 머리 RELEASE_PROCEDURE 원문 — 머리가 없으면 이 줄을 빼고 post_procedure 는 전부 n/a}
post_procedure: 배출 · 이동 · 버전 올림 같은 판 끝 절차를 마친 뒤 --reverify 로 다시 돌려도 이 CHECK 가 참인가 —
    holds · breaks(그러면 verdict 는 revise) · unknown. 예: 판 끝에 entries/ 에서 .archive/ 로 옮겨질 ID 를 live 로 단언하는 CHECK 는 breaks
추가 질문(해당하는 게이트만 — 답은 reason · suggestion 에 적는다):
- 대체 블록: 기존 블록을 대체하는 구현을 승인하는 CHECK 라면, 대체되는 블록이 불리던 실패 경로마다 기준 · 후보를 재는 셀이 있는가
- 이름 바꾸기: 새 env · 플래그 이름을 재는 셀이 기본값과 **다른** 값을 주는가 — 같은 값이면 새 이름을 무시하는 구현도 통과한다
- 선례 재생: 선례를 근거로 쓴 CHECK 가 그 상태의 마지막 쓰기(최종 소비 지점)까지 재생하는가 — 분기 블록에서 멈추면 아래 단락이 덮는 결함이 통과한다
```

fz-review Phase 5.5(확정 후)는 `gate_check.py --verify-scope` 가 고른 게이트만 담은 부분 원장을 싣는다(F-826) — 고르는 규칙은 `modules/gates.md` § 검증 기록과 범위. 고른 게이트마다 `VERIFY_SCOPE` 사유 줄을 `[게이트 변화]` 로 싣고 '바뀐 코드에서도 CHECK 가 그 파일을 재는가' 만 묻는다 — 설계 축은 계획 판정을 잇는다. 검증 기록은 아래 사후 검증의 `--record` 가 쓴다.

### ⛔ 사후 검증 (스키마만으로는 보장되지 않는다)

`gpt_gate_verdict_schema`는 `gates: []`(빈 배열)·중복 id·원장에 없는 id·거짓 `summary` 합계를 **전부 통과시킨다.** 호출자가 대조한다.

이 대조는 **눈으로 하지 않는다** — 판정기가 한다.

```bash
: "${VERIFIED:?호출자가 검증 기록 경로를 정한다 — 작업 폴더의 gates/verified.json}"
python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --verdict-check "$GATE_VERDICT_FILE" "$LEDGER" --record "$VERIFIED" --prompt-file "$PROMPT" || {
  # 사후 대조 실패 뒤 1회만 다시 부른다 — FZ_GPT_RECALL=post-check 는 직전 판정의 라운드를 잇고 라운드를 쓰지 않는다(라운드당 1회).
  #   계열 · 작업 폴더는 위 verify-gates 호출과 같다 — 새 셸이라 비었으면 여기서 멈춘다(빈 계열은 원장 밖으로 샌다)
  FZ_GPT_RECALL=post-check FZ_GPT_ARTIFACT="${ARTIFACT:?verify-gates 와 같은 계열}" FZ_WORK_DIR="${WORK_DIR:?verify-gates 와 같은 작업 폴더}" "${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" verify-gates --cd "$GIT_ROOT" --out "$GATE_VERDICT_FILE" --prompt-file "$PROMPT"
  python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py" --verdict-check "$GATE_VERDICT_FILE" "$LEDGER" --record "$VERIFIED" --prompt-file "$PROMPT"   # 다시 1 이면 미판정으로 기록한다
}
```

| 검사 | 왜 필요한가 |
|------|------------|
| 게이트 수 == 원장 게이트 수 | 빈 배열이 "문제 없음"으로 읽히면 판정 자체가 사라진다 |
| id 집합 일치 + 중복 없음 | ⛔ 개수만 세면 중복이 누락을 가린다 — `G1` 두 번 + `G3` 없음이 3개로 보인다 |
| `(id, title, kind)` 일치 | ⛔ id 만 보면 **stale 응답**이 통과한다. 제목이 바뀌어도 id 는 그대로여서 옛 oracle 판정이 새 oracle 에 붙는다 |
| `summary` 를 배열에서 **재계산**해 비교 | 신고값을 믿으면 보고가 거짓이 된다. 음수끼리 상쇄해 합계만 맞추는 것도 막는다 |
| `--record` 는 통과한 응답이고 원장 본문이 `--prompt-file` 에 그대로 있을 때만 accept · revise 판정을 계약과 병합한다 · demote_to_manual 은 앞 기록을 지운다(계약 정본 `modules/gates.md` § 검증 기록과 범위) | 옛 판정을 기록하면 다음 `--verify-scope` 가 그 게이트를 싣지 않는다(F-826) · 응답 · 프롬프트가 한 호출의 짝일 때만 기록한다(F-971) |
| `post_procedure`(원장 머리 `RELEASE_PROCEDURE` 가 있을 때만) | 지금 시점 판정만으로는 판 끝 절차(배출 · 이동 · 버전 올림)가 CHECK 를 깨는지 안 보인다 — 값이 없거나 n/a 면 거부, breaks 인데 accept 면 거부(F-390) |

exit 1 이면 위 블록대로 재호출 1회(`FZ_GPT_RECALL=post-check` — 정본 `modules/cross-validation.md` § 재검증 라운드 상한) 후 다시 1 이면 **미판정으로 기록**하고 Lead가 판단한다 — 조용히 통과시키지 않는다.

## validate -- 피드백 역검증

fz-review의 Phase 5.5. **kind `validate` — 래퍼 exec · guardian 본문 주입 · `gpt_verification_schema`(레지스트리).** 역할 본문을 찾지 못하면 정문이 폴백 지시를 붙인다.

산출물 계열(`ARTIFACT`)과 작업 폴더(`WORK_DIR`)는 호출자가 정한다 — fz-review Phase 5.5 는 `code` · 티켓 작업 폴더(같은 라운드의 `verify-gates` 와 한 원장 · 작업 폴더가 없으면 `WORK_DIR=` 빈 값 — 세션 원장), 직접 `/fz-gpt validate` 는 빈 값(`ARTIFACT=` — 재검증 라운드 상한에 세지 않는다).

```bash
: "${ARTIFACT?호출자가 산출물 계열을 정한다 — fz-review Phase 5.5: code · 직접 호출: 빈 값}"
: "${ARTIFACT:+${WORK_DIR?세는 호출은 호출자가 WORK_DIR 를 정한다 — 작업 폴더 없음(저장 없이 진행)은 WORK_DIR 를 빈 값으로 정한다 → 세션 원장}}"
cat > "$P_VALIDATE" <<EOF
피드백 반영 여부를 검증하라.
CLAUDE.md ## Code Conventions 섹션의 리뷰 가이드라인을 참조하라.

## 원본 이슈
$ORIGINAL_ISSUES

## 적용된 수정
$FIXES_APPLIED

## 같은 기제의 다른 상태
원본 이슈가 지적한 함수 · 분기에서, 수정이 다루지 않은 다른 상태(같은 진입 경로가 읽는 다른 변수 · 낡은 값)에 같은 결함이 남았는지도 본다 — 지적된 이름만 고치고 이웃 값을 두면 같은 경로가 다시 깨진다.

## 근거를 갖춘 기각 (Evidence-backed rejections)
${REJECTIONS:-없음}
여기 든 이슈는 고치지 않았다. 적힌 path:line 을 직접 열어 원 지적이 성립하지 않으면 withdrawn, 근거가 성립하지 않으면 unresolved 로 판정하고 그 줄을 notes 에 인용한다.
EOF
FZ_GPT_ARTIFACT="$ARTIFACT" FZ_WORK_DIR="${WORK_DIR:-}" "${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" validate --cd "$GIT_ROOT" --out "$VERIFICATION_FILE" --prompt-file "$P_VALIDATE"
python3 "${FZ_PLUGIN_ROOT}/scripts/reflection_rate.py" --validate "$VERIFICATION_FILE" ${REJECTIONS_FILE:+--rejections} ${REJECTIONS_FILE:+"$REJECTIONS_FILE"} ${DEFERRALS_FILE:+--deferrals} ${DEFERRALS_FILE:+"$DEFERRALS_FILE"} ${DEFERRALS_FILE:+--origin} ${DEFERRALS_FILE:+"$REVIEW_FILE"}
```

> **근거를 갖춘 기각**(`modules/cross-validation.md` § Reflection Rate 분모 한정 2): Lead 가 고치지 않기로 한 GPT 지적은 `REJECTIONS_FILE`(`{WORK_DIR}/review/rejections.json` — `{"rejections": [{issue_id, evidence: "path:line", reason, simpler?}]}`)에 쓰고 같은 내용을 `REJECTIONS` 로 프롬프트에 싣는다. 판정의 그 지적에 `remaining_work`(처방)가 있으면 `simpler` 에 "결함이 아니어도 이 처방이 더 단순한가" 의 답 한 줄을 적는다 — 없으면 그 기각을 인정하지 않는다(F-1313). 레지스트리로 넘긴 지적은 `DEFERRALS_FILE`(`review/deferrals.json` · 있을 때만)에 쓴다(F-977) — `validate_sha256`=판정 파일 sha256(F-983) · `origin_sha256`=원본 리뷰 sha256(F-992). Rate 는 마지막 줄 `reflection_rate.py` 의 첫 줄을 쓴다 — GPT 가 적은 `feedback_reflection_rate` 는 쓰지 않는다(다르면 WARN) · 통과는 `gate=` 칸(남은 지적 0)을 읽는다 · exit 2 는 판정 불가다(통과 아님)

## check -- 커밋 전 빠른 검증

스테이징/언스테이징 변경을 커밋 전에 빠르게 검증합니다.

```bash
"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" check --cd "$GIT_ROOT" --out "$REVIEW_FILE"
```

> kind `check` 는 레지스트리가 `--uncommitted --ephemeral` 을 고정한다 — 일회성 검증이라 세션을 남기지 않는다. 스키마가 없다(아래 판정 grep 이 스키마의 `"critical": 0` 을 결함으로 읽기 때문 — XE-08).

### check verdict contract (호출자 분기 규칙)

`/fz-gpt check` 결과는 다음 verdict 중 하나로 분류 (호출자 SKILL — fz-fix 등 — 이 분기 처리):

| verdict | 조건 | 호출자 권장 행동 |
|---------|------|----------------|
| `pass` | 지적 0건 — 지적이 없다는 문장이 있다 | 다음 단계 진행 |
| `warn` | `[P2]` · `[P3]` 또는 minor · suggestion 지적 1건+ · fail 신호 0건 | 사용자 보고 + 진행 옵션 |
| `fail` | `[P0]` · `[P1]` 또는 critical · major 지적 1건+ | 차단, 사용자 결정 필수 |
| `unrun` | 파일 없음 · 빈 파일 · 판정 신호가 없는 본문 | 정문 `check` 는 본문을 남기고 `GATE-UNRUN` · exit 14 로 끝난다 — 본문을 읽고 판정한다. 지적 0 으로 읽지 않는다 |

**판정**: `python3 "${FZ_PLUGIN_ROOT}/scripts/check_verdict.py" "$REVIEW_FILE"` 가 stdout 한 줄로 위 넷 중 하나를 낸다. 손 grep 으로 대신하지 않는다 — check 는 리뷰 모드 자유 서식이라 지적 머리가 `- [P2] 제목 — 경로:줄` 꼴이고 `severity` 낱말이 없다. severity 낱말만 보던 옛 grep 은 지적 6건이 든 출력을 pass 로 읽었다(F-581).

> severity enum: `critical | major | minor | suggestion` (review schemas 정의). `warn`/`warning`은 매칭 대상 아님.

---

## 참조 스킬

| 스킬 | 사용 서브커맨드 |
|------|----------------|
| /fz-review | Phase 5 → review, Phase 5.5 → validate |
| /fz-code | 8.5 → check |
| /fz-plan | Phase 2 → verify |
| /fz-fix | check verdict contract 분기 처리 |
| /fz | cross-validation 게이트 주입 시 verify/validate — GPT 켬이면 늘(끔 · CLI 없음은 `modules/gpt-strategy.md` § GPT 미사용) |

## 설계 원칙

- Progressive Disclosure Level 3 (fz-gpt 호출 시 *명시 Read*. 자동 로드 X — GPT 검증 §추가 발견 정정)
- 200줄 한도 — 본 모듈은 verify Q1-Q8 + verdict contract 포함으로 약간 초과 가능
