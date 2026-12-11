# Completion Gates (실행 가능한 완료 원장)

> 완료 판정을 모델의 선언이 아니라 **프로세스 exit code**로 옮기는 모듈.
> fz는 완료 강제 규칙을 산문으로 갖고 있으나(`cross-validation.md` Coverage Gate 등) 그 규칙이 지켜졌는지 판정하는 실행 코드가 없었다 — 모델이 "통과"라고 쓰면 그것이 통과였다.
> 근거: "산문 규칙은 가드 아님" 교훈 · Coverage Gate 근거 기록 "95개 중 25개만 읽고 완료 보고"(2026-04-16) · "잘린 출력 '2곳뿐' 단정 4턴 생존, 실제 11곳"(2026-06-12).

## 목차

- [Module Role](#module-role)
- [원장 위치와 수명](#원장-위치와-수명)
- [원장 문법 (요약)](#원장-문법-요약)
- [판정 계약](#판정-계약)
- [스킬 배선 5지점](#스킬-배선-5지점)
- [이탈 경로](#이탈-경로)
- [원장 운용 규율](#원장-운용-규율)
- [시나리오 ID 규약](#시나리오-id-규약)
- [릴리스 경계](#릴리스-경계)
- [승인 계약 (APPROVED_ORACLE_HASH)](#승인-계약-approved_oracle_hash)
- [관측 (FZ_GATES_TRACE)](#관측-fz_gates_trace)
- [실행 사건 (gate-events.jsonl)](#실행-사건-gate-eventsjsonl)
- [참조 스킬](#참조-스킬)
- [설계 원칙](#설계-원칙)

---

## Module Role

- **Role**: **Producer** (게이트 수명주기 + 스킬 배선 정책)
- **Consumed by**: `skills/fz-plan/SKILL.md`(생성) · `skills/fz-code/SKILL.md`(Step 판정) · `skills/fz-review/SKILL.md`(재검증)
- **Direction**: producer → consumer
- **책임 경계** (⛔ 3분 — 같은 사실을 두 곳에 두지 않는다):

| 대상 | SSOT | 담는 것 |
|------|------|--------|
| 실행 문법·exit·한계값 | `scripts/gate_check.py --help` + 모듈 docstring | 파싱 규칙, exit code 의미, timeout·출력 상한 값 |
| 수명주기·배선 | **본 모듈** | STATE 전이, 어느 스킬이 언제 무엇을 하는가 |
| 원장 경로 | `modules/context-artifacts.md` | `{WORK_DIR}/gates/` 위치와 backlink |

> ⛔ **호출은 절대 경로로** — `python3 "${FZ_PLUGIN_ROOT}/scripts/gate_check.py"`. `FZ_PLUGIN_ROOT`는 `scripts/resolve-plugin-root.sh`로 해석한다. 상대 경로는 설치된 플러그인에서 대상 레포에 파일이 없어 exit 2(인프라 통과)로 떨어지고 **강제력이 조용히 사라진다**.

> 아래 [원장 문법 (요약)](#원장-문법-요약)은 **참조 편의용 요약이며 권위가 아니다.** 문법이 어긋나면 `gate_check.py`가 정답이다.

## 원장 위치와 수명

```
{WORK_DIR}/gates/
├── plan.md              canonical (fz-plan이 생성, Lead 소유)
├── gate-events.jsonl    실행 사건 (판정기만 덧붙인다 — § 실행 사건)
└── shards/<worker>.md   BATCH worker별 (append-only, 2차 계층)
```

WORK_DIR 결정은 `modules/context-artifacts.md` Work Dir Resolution을 따른다. **저장 없이 진행한 세션(disk WORK_DIR 없음)은 명시적 비지원** — 원장을 만들지 않는다.

### STATE 와 전이표

`STATE:` 값은 다섯이다 — 수명주기 셋(`active` → `ready_for_review` → `closed`)과 승인·미착수 `planned`(F-190), 릴리스 시점 고정 `released <tag>`(F-344). ⛔ `planned` 는 수명주기 순서에 넣지 않는다 — 순서 산술로 두면 `active → planned` 가 '역행(자유)' 이 되어 진행 기록이 있는 원장도 착수 전으로 돌아간다. 간선과 전제는 `gate_check.py` 의 `TRANSITIONS` 가 정본이고 표 밖 간선(`active → closed` · `planned → ready_for_review|closed` · `ready_for_review|closed → planned`)은 거부한다.

| 전이 | 주체 | 조건 |
|------|------|------|
| (생성) → `active` | `/fz-plan` | 원장 생성. `--finalize` 는 STATE 를 쓰지 않는다 — 확정은 승인이지 착수 판정이 아니라, 진행 기록이 있는 원장을 다시 확정해도 `planned` 가 되지 않는다 |
| `active` → `planned` | `/fz-plan` 4.5 | `APPROVED: yes` + 진행 기록 0 — 아니면 `REJECT: not-approved` · `REJECT: work-recorded` |
| `planned` → `active` | `/fz-code` Phase 0.4 | 없음 — 착수는 완료 주장이 아니다 |
| `active` → `ready_for_review` | `/fz-code` | 전 Step 게이트 충족 |
| `ready_for_review` → `closed` | `/fz-review` | reverify 통과 + guardian `regressed` 0 · 미룬 게이트 0 |
| `ready_for_review`·`closed` → `active`, `closed` → `ready_for_review` | 누구나 | 없음 — 역행은 재작업이다 |
| `closed` → `released <tag>` | 릴리스 뒤 Lead | 전 게이트 충족 · 미룬 게이트 0 (`--set-state "released v4.54.0"`). 역행 `released` → `closed` · `active` 는 자유 |
| `ready_for_review` → `closed` (전량 `ABANDON:`) | 사용자 | 포기한 게이트는 미충족으로 세지 않아 위 전진 조건을 지난다 — `--set-state` 는 인접 전진만 받으므로 `active` 에서 닫는 길은 `ready_for_review` 를 거치거나 손으로 `STATE:` 를 고치는 것뿐이다 |

`released <tag>` 원장은 실행(기본 · `--reverify`)도 CHECK 를 다시 돌리지 않고 기록으로 판정한다 — `--status` 와 같은 판정이고 충족 게이트는 `RELEASED <id>` 로 표시한다. 릴리스 시점 사실(버전 · 이력 재작성 전 SHA · 지운 객체)을 박은 CHECK 는 이후 어떤 트리에서도 재통과할 수 없어, 다시 돌리면 FAIL · 강등만 남기 때문이다(F-344).

`planned` 원장은 `--status`(Stop hook · `--discover` 경로)에서만 no-op 이다 — exit 0, `--discover` 는 '착수 전' 수로 따로 센다. 실행(기본 · `--reverify`) · `--only` · `--confirm` 은 exit 3 이고 착수는 `--set-state active` 다. 전제가 깨진 `planned`(미승인이거나 진행 기록이 있는데 손으로 STATE 만 바꾼 원장)는 no-op 이 아니라 `active` 로 판정한다.

**진행 기록** = `- [x]` · 빈 값/`pending` 이 아닌 `EVIDENCE:`(위조·낡은 증거 포함 — 진위가 아니라 흔적을 본다) · `CONFIRMED:`. 진행 기록이 있던 게이트(직전 met · `- [x]` · 증거 흔적 — 재승인으로 unmet 이 된 PASS 포함)가 재실행에서 떨어지면 `EVIDENCE: pending; demoted` 로 남아(reverify 이력) 미착수와 갈린다. ⛔ **잡지 못하는 것(잔존 위험) 두 갈래**: ① 코드를 고치고도 게이트를 한 번도 안 돌렸거나 실패만 한 세션은 흔적이 0 이라 `planned` 로 갈 수 있고 Stop hook 도 통과한다 — 거부 범위를 '진행 기록이 있는 원장' 으로 정한 결과다. ② 진행 중인 원장에서 `/fz-plan` 4.5 를 다시 돌리면 산문 단계 `cp plan.draft.md plan.md` 가 기록을 판정기 밖에서 먼저 덮고, 이어지는 `--finalize` · `--set-state planned` 는 전제(승인 · 기록 0)를 갖춘 원장을 보게 된다. 훅 차단 사유가 `--set-state planned` 를 안내하므로 두 갈래 모두 닿기 쉽다(`tests/fixtures/gates/planned-state` 의 `residual-no-record` · `residual-replan` 셀이 지금 동작을 고정한다).

⛔ **하향 설치 전**: 4.44.0 이하 판정기는 `STATE: planned` 를 모른다 — exit 3 으로 읽어 Stop hook 이 '원장 계약 위반' 으로 막는다. 이전 판으로 되돌리기 전에 `planned` 원장마다 `--set-state active` 를 돌린다. 같은 이유로 R-F4 이전 판정기는 `ENV:` 를 미지 속성(exit 3)으로 읽는다 — 되돌리기 전에 원장의 `ENV:` 줄을 지운다 — `ENV:` 선언은 승인 해시 안이라 지운 게이트는 미충족이 되고, 재확정(`--finalize`)과 재실행이 필요하다. `SIDE_EFFECTS:` 도 같다 — 4.52.0 이하 판정기는 미지 속성(exit 3)으로 읽으므로 되돌리기 전에 그 줄을 지우고 재확정한다. 같은 판에 들어온 `PIN:` · `PIN_DIGEST:` 도 같은 처리다(`BASELINE:` 헤더는 구판이 무시한다). 4.53.0 이하 판정기는 `ONCE:` 를 미지 속성으로, `STATE: released <tag>` 를 모르는 STATE 로 읽는다(둘 다 exit 3) — 되돌리기 전에 `ONCE:` 줄을 지우고 재확정하며 released 원장은 `--set-state closed` 로 돌린다. `IMPL_ROOT:` 헤더는 구판이 무시하지만 구판 도장 계산에 없어 도장이 어긋난다 — 헤더를 지우고 재확정한다.

⛔ **`ready_for_review`도 미완료다.** fz-code가 끝났다고 원장을 닫으면 fz-review의 재검증이 강등을 수행할 수 없다 — 중간 상태가 그 구멍을 막는다.

⛔ **kill-switch는 영속 상태를 변경하지 않는다.** `FZ_GATES_OFF=1`은 세션 단위 bypass이므로 STATE를 건드리면 후속 세션까지 지속된다.

## 원장 문법 (요약)

```markdown
# Gates: 사용자 이력 API 재정비
ROOT: {WORK_DIR}
STATE: active
CURRENT_RELEASE: R-A
Scope: 이력 조회 API를 v2로 이관하고 기존 소비자 3곳을 무중단 전환한다

- [x] G1: 빌드 성공
  CHECK: xcodebuild -workspace app.xcworkspace -scheme app build
  # 시뮬레이터 대상이면 -destination 'platform=iOS Simulator,name=<기기>,OS=<판>' 처럼 OS= 를 함께 적는다 — 빼면 OS:latest 로 찾아 최신 아닌 런타임 기기는 exit 70 (F-802)
  EXPECT: BUILD SUCCEEDED
  CWD: {GIT_ROOT}
  APPROVED_ORACLE_HASH: 3f9a1c2b8e04
  EVIDENCE: sig=7b2e91c4f0a3; exit=0; cwd={GIT_ROOT}; env=a41c9e02b7d5; output=BUILD SUCCEEDED

- [ ] G2: 디자인 QA 반영 확인
  MANUAL: 시뮬레이터에서 셀 마진이 48pt인지 육안 확인
  CRITERION_HASH: 9c1e7f2a4b8d
  EVIDENCE: pending

ABANDON: G3 서버 API 미배포 — TKT-9999로 핸드오프
DEFER: G4 R-B 소비자 전환은 다음 릴리즈에서 한다
```

- `ROOT:`는 이 원장이 속한 WORK_DIR의 **realpath 절대경로**다. 발견 키가 아니라 **검증 키**다(발견은 `cwd` 하위 glob · `FZ_GATES_LEDGER` 이고, 세션과는 transcript 소유 판정으로 묶는다 — [스킬 배선 5지점](#스킬-배선-5지점) 참조).
- 실행 게이트는 `CHECK:`와 `EXPECT:` **둘 다** 갖는다. 수동 게이트는 `MANUAL:`만 갖는다. 하나만 있으면 오류다.
- `EXPECT:`는 **부분 문자열 매칭**이다. 정규식을 지원하지 않는다 — 이유는 [설계 원칙](#설계-원칙) 참조.
- `CWD:`는 절대경로만 허용한다. `..` 포함 시 오류다.
- `TOOLS:`는 이 `CHECK:`가 필요로 하는 **외부 명령**을 쉼표로 나열한다(선택). 하나라도 PATH에 없으면 CHECK를 **돌리지 않고** 미판정으로 남긴다 — 자세한 이유는 [미판정](#미판정--도구-부재는-실패가-아니다) 참조.
- `EVIDENCE:`의 `sig=`는 **체커가 발급한 서명**이다. `oracle_hash + exit + output`에 묶여 있어 손으로 쓴 증거는 met 이 되지 않는다.
  ⛔ **암호학적 위조 방지가 아니다** — 알고리즘이 공개돼 있어 작정하면 재계산할 수 있다. 이것이 막는 것은 *우연한* false-green(CHECK 를 안 돌리고 통과 텍스트만 쓰는 경로)이다.
- `ABANDON:`도 같은 성격이다. 누구나 append 할 수 있으므로 **위조 방지가 아니라 표면화 장치**다 — 있으면 최종 보고에 반드시 찍힌다.
- `DEFER: <id> <릴리즈> <이유>`는 **포기가 아니라 예정**이다(F-328). 여러 릴리즈로 나눈 원장에서 `CURRENT_RELEASE:` 헤더와 다른 릴리즈로 미룬 게이트는 판정·차단 대상이 아니고, 출력에 `DEFER` 줄과 `deferred` 수로 남는다. 헤더를 그 릴리즈로 바꾸면 평소처럼 판정한다. 헤더는 승인 도장에 들어가지 않으므로 바꿔도 재승인이 필요 없다.
- `RELEASE_PROCEDURE: <절차 한 줄>`(선택)은 판 끝 절차가 CHECK 의 대상을 옮기거나 바꿀 때 단다(F-390 — 배출 entries → .archive · 이동 · 버전 올림 뒤 `--reverify`). GPT verify-gates 가 게이트마다 `post_procedure`(그 절차 뒤에도 참인가)를 판정하고, `--verdict-check` 는 이 머리가 있을 때만 그 축 값을 요구한다(없거나 n/a 면 거부 · breaks 인데 accept 면 거부). `--from-plan` 은 steps.json 의 `releaseProcedure` 를 이 머리로 옮기고, 계획이 상태를 바꾸는데(처분 · 배출 · `.archive` · 판 올림) 그 값이 없으면 경고한다(F-760).

### 파서 fail-closed

| 형태 | 판정 | 이유 |
|---|---|---|
| 헤더 중복 선언 (`STATE:` 두 번) | exit 3 | ⛔ 마지막이 이기면 `STATE: closed` 를 한 줄 append 해서 원장을 **통째로 no-op** 으로 만들 수 있다. `ABANDON:` 처럼 흔적이 남는 이탈로가 아니라 조용한 무력화다 |
| 헤더 중복 (`ROOT:` 두 번) | exit 3 | 실행 디렉토리가 바뀐다. ROOT 를 상위로 두면 소유 검사도 통과한다 |
| 게이트 밖 들여쓰기 속성 | exit 3 | 오타로 게이트 줄이 빠지면 그 CHECK 가 통째로 사라지는데, 게이트 수 감소를 알아챌 오라클이 없다 |
| 게이트 뒤 헤더 재선언 | 무시 | 헤더는 첫 게이트 앞에서만 읽는다 (설계) |
| `DEFER:` 가 있는데 `CURRENT_RELEASE:` 없음 | exit 3 | 지금이 어느 릴리즈인지 모르면 미룸을 판정할 수 없다 — 전부 미룬 것으로 읽지 않는다 |
| 한 게이트에 `DEFER:` 와 `ABANDON:` | exit 3 | 예정과 포기는 다른 기록이다 |
| 릴리즈·이유가 빠진 `DEFER:` | exit 3 | 산문으로 흘러가면 미룸이 없던 일이 된다 |
| 모르는 게이트 속성(설치본보다 새 판의 원장 칸 포함) | exit 3 | 오타와 '아직 설치되지 않은 판의 새 칸' 을 가르지 못한다 — Stop 훅은 설치본 판정기로 원장을 읽어, 작업 트리에서 만든 새 칸을 같은 판 원장에 쓰면 원장 전체가 무효가 된다. ⛔ 새 원장 칸은 그 칸을 만든 판이 설치된 뒤에 원장에 쓰고, 쓰기 전에 설치본 판정기로 `gate_check.py <원장> --status` 를 돌려 본다 · 같은 판의 오라클은 판정기 self-test 사례로 둔다(F-783) |

## 판정 계약

실행 게이트는 **프로세스 exit 0 그리고 `EXPECT:` 매치**일 때만 통과한다. 하나만 만족하면 미통과다.

> exit 0만 보면 "실행됐다"만 증명한다. `EXPECT:`만 보면 실패한 프로세스가 에러 텍스트에 성공 토큰을 담고 있을 때 통과한다.

### exit code 4상태

| exit | 의미 | Stop hook 동작 | 근거 |
|-----:|------|---------------|------|
| 0 | satisfied | 통과 | 게이트 충족 |
| 1 | unmet | **차단** | 판정 결과. timeout·출력 초과 포함 |
| 3 | invalid-ledger | **차단** | fz가 만든 원장의 계약 위반. 평가 불가는 통과가 아니다 |
| 2 | infrastructure | 통과 + 진단 | python 부재·스크립트 손상·파일시스템 오류(`OSError`). 세션 감금이 게이트 누락보다 나쁘다 |

⛔ **판정의 fail-open은 금지, 인프라 부재의 fail-open은 허용.** 이 구분이 exit 1·3과 exit 2를 가른다. `scripts/lint_contracts.py`가 이미 같은 3분 구조를 쓰고(`2 = configuration/parse error ⛔ PASS도 SKIP도 아니다`) 게이트는 파싱 오류를 차단 쪽에 두므로 3을 추가한다.

⛔ **timeout·출력 초과는 exit 1(미충족)이다.** 인프라가 아니라 판정이다 — 시간이 없었다는 것은 통과가 아니다.

⛔ **기본 실행은 충족 게이트를 다시 돌리지 않는다**(F-330). 그 게이트마다 `MET … 다시 돌리지 않았다` 줄을 내고, 요약에 `reran`(재실행 수)과 `stamp-only`(기록된 증거만 읽은 수)를 0 이어도 적는다. 코드를 고친 뒤 게이트를 다시 확인하려면 `--reverify`(충족 게이트도 재실행)를 쓴다 — `ALL MET` 만 보고 재실행했다고 읽지 않는다.

### `ONCE:` — 1회성 게이트는 `--reverify` 가 건너뛴다

`ONCE: <사유>` 는 다시 돌리면 안 되는 게이트(동결 기준선 쓰기 등)다. 충족 뒤 `--reverify` 는 그 CHECK 를 돌리지 않고 `ONCE <id>` 로 표시하며 기록으로 판정한다(F-235 — 다시 돌려 동결 기준선을 덮어쓰고 그 오염이 다른 게이트 판정을 느슨하게 했다). `--only` 로 이름을 대면 돈다. 선언은 승인 도장 안이다 — 승인 뒤 더하면 재검증에서 빠져나가기 때문이다.

### `INSTRUMENT_REVIEW:` — 측정 도구는 첫 측정 전에 검토를 받았는가

`INSTRUMENT_REVIEW: <검토 산출 파일> before <첫 측정 산출 glob>` 은 A/B 계측처럼 측정 도구로 결론을 내는 게이트의 선언이다(F-779). 게이트를 돌릴 때 CHECK 보다 먼저 두 파일 시각을 대조한다 — 검토 파일이 없거나 · glob 에 맞는 측정 산출이 없거나 · 검토가 가장 이른 측정 산출보다 늦으면 CHECK 를 돌리지 않고 FAIL 이다. 경로는 게이트 CWD 기준이고 시각은 파일 mtime 이다(복사 · 체크아웃이 시각을 바꾸므로 측정 산출은 그 자리에서 쓴다). 선언은 승인 도장 안이다. `--finalize` 는 제목 · CRITERION · CHECK 에 `A/B` 낱말이 있는데 이 칸이 없는 게이트를 확정하지 않는다(exit 3 — 다른 낱말로 적은 측정 원장은 저자가 선언한다). 측정이 아닌 게이트가 기능 이름으로 `A/B` 를 적어 걸리면 그 낱말을 바꾼다(예: '측정 게이트') — 빠져나갈 선언 칸은 두지 않는다(측정 게이트도 같은 칸으로 빠져나간다). 플랜 VerifySpec 의 `instrument_review` 가 `--from-plan` 으로 이 줄이 된다.

### `--only` — 이름을 댄 게이트는 충족이어도 다시 돈다

`--only <id,…>` 로 이름을 댄 게이트는 이미 충족이어도 CHECK 를 다시 실행하고 그 결과로 증거를 새로 찍는다(F-330). 고친 뒤 그 게이트를 지목한 호출이 옛 도장만 읽고 `ALL MET` 을 내면 '재실행 PASS' 로 읽히기 때문이다. 떨어졌을 때의 처리(exit 1 · 강등 기록)는 `--reverify` 와 같다. 선택자 없는 기본 실행은 위 문단 그대로 도장만 읽고, `--status --only` 는 실행하지 않으며, `closed` 원장은 no-op 이다(`tests/fixtures/gates/only-rerun`).

⛔ `--only` 에는 **지금 확인할 게이트만** 넣는다 — 충족 게이트를 함께 적으면 그 CHECK 가 다시 돌고(시간), 지금 트리에서 떨어지면 강등된다. 전부 다시 확인하려면 `--reverify` 를 쓴다.

### 미판정 — 도구 부재는 실패가 아니다

`TOOLS:`로 선언한 명령이 PATH에 없으면 체커는 CHECK를 실행하지 않는다. 대신 `UNRUN`을 찍고 그 게이트를 미충족으로 센다.

돌려버리면 무엇이 잘못되는지가 이 속성의 존재 이유다. CHECK는 `shell=True`로 돈다. 그래서 도구가 없으면 셸이 **exit 127**을 내고, 체커는 그것을 다른 실패와 구별하지 못한 채 `FAIL`로 기록한다. 그러면 원인이 "게이트가 깨졌다"로 오귀속되고, 사람이 할 일이 뒤바뀐다 — 고쳐야 할 것은 코드가 아니라 **없는 도구**다. 같은 오귀속의 실측 사례가 `fz-findings` F-288이다(`node` 부재를 문법 오류 8건으로 인쇄).

판정은 두 축으로 나뉜다.

| 축 | 동작 | 이유 |
|---|---|---|
| exit code | 1(미충족) | 도구가 없었다는 것은 통과가 아니다. timeout과 같은 자리다 |
| 원장 | 건드리지 않는다 | 판정을 못 했을 뿐이므로 과거 증거를 `pending`으로 지우지 않는다. 예산 소진(`BUDGET`)과 같은 처리다 |

⛔ 원장은 건드리지 않지만 **`--status` · `--discover` 는 기록된 met 게이트의 `TOOLS:` 도구 부재를 '환경 드리프트' 로 미충족 처리한다**(R-F4 · F-291 — 예전에는 `--reverify` 만 `UNMET` 이고 `--status` 는 `ALL MET` 이라 Stop hook 이 보지 못했다). 출력은 `DRIFT <id>: 도구 부재 — …` · Stop hook 사유에 '환경 드리프트 N(도구 부재: …)'. 강등하지 않는다 — 로컬 셸 한 번이 다른 환경(CI)의 증거를 지우면 안 된다. ⛔ `ENV:` 는 드리프트로 보지 않는다 — Stop hook 은 세션 안 `export` 를 물려받지 않는다.

`ENV:`(R-F4 · F-342)는 같은 자리 · 같은 처리다 — 선언한 환경 변수가 없거나 비면 CHECK 를 돌리지 않고 `UNRUN … 필요 환경 변수 부재`(exit 1 · 원장 무변경). `${NAME:?}` 로 막아 둔 CHECK 를 변수 없이 다시 돌려 통과 증거가 강등되던 것을 막는다. 이름 문법 `[A-Za-z_][A-Za-z0-9_]*` · CHECK 없는 게이트에 쓰면 원장 오류 · steps `verify.env` 를 from_plan 이 `ENV:` 줄로 옮긴다(VerifySpec `env`). CHECK 본문에서 추론하지 않는다 — 선언한 것만 본다.

⛔ **선언하지 않은 도구 부재 · 셸 오류도 미판정이다**(F-229 · F-409). CHECK 를 돌린 뒤 출력에 `…: command not found` · `…: not found` 줄이 있거나 exit 127 이면, 통과했어도 `UNRUN … CHECK 출력에 셸 오류 흔적` 이다(exit 1 · 원장 무변경). 통과했는데 `…: Is a directory` 줄이 있으면 같은 처리다 — 이스케이프 안 된 백틱(명령 치환)이나 잘못 푼 경로가 다른 것을 재고도 EXPECT 를 냈다는 흔적이다. 백틱은 `--from-plan` 이 생성 때 경고한다.

⛔ `TOOLS:` 는 **승인 도장(`APPROVED_ORACLE_HASH`)에 넣지 않는다**. 도장이 묶는 것은 "무엇을 어떻게 재는가"이고, `TOOLS:`는 게이트를 **통과시킬 수 없다**(부재면 미충족 · 통과 뒤 부재는 드리프트). 완화 레버가 되지 못하므로 재승인 대상이 아니다.
⛔ `ENV:` 선언(이름 목록)은 **도장에 넣는다**(선언이 있는 게이트만 — 없는 원장의 도장은 종전 그대로). `ENV:` 는 완화 레버다 — 변수가 없으면 `--reverify` 가 CHECK 를 건너뛰어 강등하지 않고, `--status` · 드리프트는 ENV 를 보지 않는다(Stop 훅은 세션 export 를 못 물려받는다). 도장 밖이면 승인 뒤 met 게이트에 `ENV: 없는변수` 를 더해 재검증을 영구히 피할 수 있었다. 그래서 승인 뒤 `ENV:` 를 더하거나 지우면 그 게이트는 미충족이다(재확정).

### 실행 환경

| 축 | 규칙 | 이유 |
|---|---|---|
| stdin | `DEVNULL`로 닫는다 | 미지정이면 터미널·상위 파이프를 **상속**해 CHECK가 입력을 기다리면 게이트당 기본 120초를 잡아먹는다 |
| 프로세스 그룹 | `start_new_session=True` + 스폰 직후 pgid 확보 | 셸이 먼저 죽으면 `getpgid`가 실패해 손자를 못 죽인다 |
| 손자 잔존 | 저자가 선언한 `TIMEOUT`까지 기다리고, EXPECT가 매칭되면 즉시 끊는다 | 고정 grace는 정상적인 지연 출력을 자르고, 무한 대기는 orphan daemon에 매달린다. 구분 기준은 **더 기다려서 판정이 바뀔 수 있는가** 하나다 |
| 출력 수집 | `read1(n)` 으로 지금 있는 만큼만 읽는다 | `read(n)` 은 **n 바이트가 모이거나 EOF 까지 블록**한다 — 짧은 출력이 프로세스 종료 시 한꺼번에 도착해 EXPECT 조기 매칭도 출력 상한 감지도 실행 중에 발화하지 못했다 |
| 강제 종료 | 증거에 `killed=descendant`를 남긴다. **판정은 뒤집지 않는다** | CHECK 계약은 exit + EXPECT다. 서버를 띄우는 정당한 CHECK를 실패시키면 안 되지만, 프로세스 누수는 저자가 알아채야 한다 |

### ⛔ 게이트를 쓰기 전 self-check — 이 형태가 최선인가 (F-286)

CHECK 를 쓰기 전에 **한 줄 묻는다.**

> 이 게이트가 고정하는 형태보다 **더 단순한 등가 표현**이 있는가? 있으면 **그것을** 고정한다.

⛔ 반례 역검증은 **게이트의 민감도**만 잰다 — *대상의 적절성*은 안 잰다.
실측(F-286): `.opacity` 3개의 **순서열을 계약으로 박고** 반례 10/10 통과로 "게이트 유효" 판정했다.
그런데 세 항의 논리곱은 같은 커밋에서 도입한 계산 프로퍼티 하나와 **완전 등가**였다.
검증을 통과한 게이트가 **미검토 결정을 더 단단히 굳혔다** — 통합하면 FAIL 하도록 잠근 것이다.

부수 효과도 하나 더 있었다: 그 게이트는 계약이 아니라 **표면**에 묶여 있어 base 리베이스에서 깨졌다.
⭐ **표면을 잠그면 표면이 움직일 때마다 깨진다.** 잠글 것은 *무엇이 참이어야 하는가*지
*어떤 모양으로 쓰여 있는가*가 아니다.

⛔ **CHECK 안에서 다른 인터프리터로 넘기는 텍스트**(python · node · jq 프로그램)는 `<<'EOF'` 처럼 따옴표 친 heredoc 으로 쓴다 — 따옴표 없는 heredoc 은 백틱 · `$` 를 셸이 먼저 풀어 텍스트가 바뀐다. 셸 기능(배열 · `shopt`)에 기대면 `bash -c` 로 셸을 고정한다. 실패를 기대하는 CHECK 는 exit 코드만 보지 않고 실패 **사유** 문구까지 확인한다 — 다른 이유로 실패해도 통과하기 때문이다(F-298). 필터 · 루프로 행을 골라 검사하는 CHECK 는 읽는 산출물의 열 수와 검사한 행 집합(= 기대 집합)을 단언한다 — 0건 매칭은 통과가 아니다(F-304).

⛔ **TIMEOUT 은 기준선 실측 소요로 정한다**(F-546) — 주석에 적은 예상 수치가 아니다. 확정 전 `--baseline-probe` 가
게이트마다 소요를 재고, TIMEOUT 절반을 넘으면 WARN 한다. 같은 프로브가 **무변경 트리에서 이미 PASS** 인 게이트를
exit 1 로 드러낸다(F-245 — 변경을 재지 않는 게이트). 돌리는 것은 `SIDE_EFFECTS: none|tmp` 선언 게이트뿐이다. FAIL 행의 `reason=` 은 exit · 출력 끝 줄이고, exit 가 0 이 아니면 모든 게이트 뒤 남은 예산으로 돈 추적의 멈춘 명령 이름 · 순번(`TRACE` 줄)이 붙는다 —
`&&` 사슬이 앞 조각에서 멈췄으면 뒤 조각(깨진 명령일 수 있다)은 기준선이 재지 않았다(F-773).
제목 · CRITERION 이 '무변경 · 보호' 를 주장하는 게이트는 이 프로브로 보호 대상의 훼손을 재지 못하므로(무변경 트리 PASS 를 `--allow-pass` 로 넘기는 경우 포함), 지목한 함수 · 심볼에 결함을 넣은 사본에서 FAIL 하는 셀을 함께 둔다(F-245). 기준선 FAIL 은 시작 트리가 실패한다는 것만 증명한다 — 올바른 수정 모형 사본에서 그 셀이 GREEN 에 닿는지도 대조하고, 앞 Step 이 입력 문법을 바꾸면 뒤 Step 단언을 그 문법으로 다시 대조한다(F-621 · F-715 · F-681). 셸이 낸 명령 부재(경로 없는 이름)나 변수 미설정으로 실패한 CHECK 는 RED 가 아니라 UNRUN 으로 적는다 — 아직 만들지 않은 산출물(경로)을 부르는 CHECK 의 실패는 RED 다(F-656).
이 프로브는 본 실행 앞의 스모크이기도 하다 — 새 검증 도구 · 생성기가 만든 게이트 묶음은 본 실행 전에 이것(또는 항목마다 1회)을 먼저 돌린다. 첫 실행의 사용법 오류 · 기준 커밋 부재는 묶음 전부를 한꺼번에 막는다(F-689 · F-713).

| 선언 | 기준선 | 도장 |
|---|---|---|
| `SIDE_EFFECTS: none` · `tmp` | 돌린다 | 선언값이 해시 안 |
| `SIDE_EFFECTS: writes — <사유>` | EXCLUDED | 선언값이 해시 안 |
| 미선언 | UNRUN(WARN) | 키 없음(종전 도장) |
| `MANUAL` | EXCLUDED | 해당 없음 |

`--from-plan` 원장은 `BASELINE: required` 헤더를 단다. 그 원장의 전체 `--finalize` 는 `<원장>.baseline.json` 이
없거나 낡았거나(oracle 불일치), 허용 밖 PASS 나 UNRUN 이 있으면 exit 3 이다. 잴 수 없으면
`--finalize --no-baseline <사유>` 가 `BASELINE: skipped — 사유` 를 남긴다. 헤더 없는 기존 원장과 `--only` 보강은 종전 그대로다.

### `EXPECT:` 문법

부분 문자열 매칭이다. 정규식을 지원하지 않는다 — Python `re`에 타임아웃이 없어 백트래킹을 막을 수 없다.

| 형태 | 판정 | 이유 |
|---|---|---|
| `/tmp/result` | 리터럴 (통과) | 경로다. 닫는 슬래시가 없다 |
| `/var/log/` | 리터럴 + 경고 | 디렉토리 경로와 무플래그 정규식이 **같은 모양**이다. 판정 근거가 없다 |
| `/he(l+)o/i` | exit 3 | 플래그 문자만 뒤따라 정규식 의도가 분명하다 |

⛔ **알려진 오거부** — `/tmp/i` 처럼 마지막 구성요소가 플래그 문자만인 정당한 경로는 거부된다. `CWD:` 를 쓰거나 `EXPECT` 를 더 긴 문맥으로 잡는다. 완전한 경로/정규식 판별자는 존재하지 않으므로, 본문에 메타문자가 있으면 **경고**만 낸다(`/foo/g`·`/^ok$/`).

⛔ 애매하면 **거부가 아니라 리터럴 + 경고**다. 두 실패의 방향이 다르다 — 정규식을 리터럴로 취급하면 게이트가 빨갛게 실패해 저자가 알아채지만, 경로를 정규식으로 오인해 거부하면 정당한 게이트가 원장 검증 단계에서 통째로 막힌다. 드러나는 실패 쪽으로 기운다.

`EXPECT:`는 원장 한 줄이라 개행을 담을 수 없다. 그래서 stdout·stderr를 이어 붙일 때 경계에서 needle이 합성되거나 잘리지 않는다.

### 증거 레코드

`sig=…; exit=…; cwd=…; env=…; output=…` 형태다. `cwd` 와 `output` 은 `%`→`%25`, `;`→`%3B` 로 escape 한다.

`env=` 는 실행 환경 지문(`SHELL` + `PATH` + `claude --version` 첫 줄 — F-629)이고 **서명에 묶인다.** 재계산은 현재 환경이 아니라 **기록된** 값을 쓴다 — 현재 환경을 쓰면 통과한 게이트가 다른 세션에서 unmet 으로 읽힌다(실측).

⛔ 정상 출력이 `;` 를 담으면(예: `echo "done; cleanup=ok"`) 파싱이 잘려 재계산 서명이 어긋나고 **통과한 게이트가 나중에 unmet 으로 읽힌다**(fail-red, 2026-08-25 실측). 서명은 escape 된 값 위에서 계산하므로 양쪽이 같은 문자열을 본다.

## writeback CAS 범위

**대상 게이트 블록**만 본다 — 그 게이트의 `- [ ] id: 제목` 줄, 속성 전부, 그 게이트를 지목한 `ABANDON:`.

⛔ 전체 파일 해시를 쓰면 CHECK가 도는 동안 사용자가 **무관한 형제 게이트**를 편집하면 writeback이 exit 3으로 죽는다. 실행 결과를 잃는 것은 게이트가 만들려던 것과 반대다.

제목을 범위에 넣는 이유 — 제목이 바뀌면 **같은 증거가 다른 주장에 붙는다**. 제목은 승인 도장에도 들어간다(§ 승인 계약의 도장 범위 표).

⛔ **이 좁히기는 교환이다 — 단일 writer를 가정한다.** 전체 파일 CAS는 위양성(형제 편집)을 만드는 대신 *다른* 것을 막고 있었다: 게이트 A와 B의 writeback이 겹치면 `write_atomic`이 파일 전체를 replace하므로 나중 쓰기가 앞 쓰기를 **덮는다**(lost update). 블록 CAS는 그 충돌을 보지 못한다.

설계된 흐름에서는 창이 없다 — `evaluate()`는 한 프로세스의 순차 루프이고 배선 1~3은 Lead가 차례로 호출한다. 창이 열리는 것은 **Stop hook이 Lead 호출과 동시에 도는 경우**뿐이므로, 파일 lock은 2차 계층의 선행 조건으로 둔다.

lock을 지금 넣지 않는 이유는 설계가 필요하기 때문이다. `write_atomic`이 `os.replace`로 inode를 바꾸므로 대상 파일에 `flock`을 걸면 replace 후 lock이 옛 inode에 남는다 — 별도 lock 파일이 필요하고, 그 수명·정리·stale 처리를 정해야 한다. 2차 계층에서 hook과 함께 정한다.

## 스킬 배선 5지점

### 1. fz-plan — 생성

Phase 1 산출 시 `steps[].verify`를 읽어 `{WORK_DIR}/gates/plan.draft.md`를 만든다. `verify.kind`가 `command`면 `CHECK:`/`EXPECT:`, `manual`이면 `MANUAL:`+`CRITERION_HASH:`. `verify.tools`가 있으면 `TOOLS:`로, `verify.pin`(경로 문자열 배열 — 판정이 기대는 기대 표 · fixture)이 있으면 `PIN:`으로 옮긴다(수동 게이트는 거부 · F-622) — ⛔ VerifySpec이 `additionalProperties: false`라 스키마에 필드가 없으면 plan 저자가 채울 수 없다(`workflows/plan-collaborative.js`가 정의, `plan-lean2.js`도 같은 필드). `verify.timeout`(1..86400 정수 초) · `verify.side_effects`(none · tmp · `writes — <사유>`)가 있으면 `TIMEOUT:` · `SIDE_EFFECTS:`로 옮기고, 모르는 칸은 stderr 로 경고한다(F-579 — 버리면 TIMEOUT 은 기본 120초 · 기준선 프로브는 UNRUN 이었다). 두 칸은 Lead 가 쓰는 steps.json(light)에서 채운다 — Workflow VerifySpec 스키마에는 아직 없다.

Phase 2의 `verify-gates`가 **게이트마다 판정 1개**를 낸다 — "이 `CHECK:`가 제목이 말하는 것을 측정하는가" + noninteractive·rerunnable·side-effect·determinism. Phase 3에서 판정을 반영해 `plan.md`로 확정하고 `--set-state planned` 로 승인·미착수를 남긴다(계획만 하고 끝나는 세션이 Stop hook 에 막히지 않는다).

⛔ **`verify`를 대체하지 않고 추가한다.** `gpt_gate_verdict_schema`에는 `issues`·`verdict`가 없어서, 스키마를 바꿔치기하면 fz-plan의 Issue Tracker 기록·scope challenge·Gate 2 승인 입력이 사라진다. 두 호출은 관심사가 다르다 — 계획이 옳은가(`verify`)와 게이트가 그 계획을 측정하는가(`verify-gates`).

⛔ **스키마 선택만으로는 N/N이 보장되지 않는다.** 스키마는 `gates: []`(빈 배열)·중복 id·원장에 없는 id·거짓 `summary` 합계를 전부 통과시킨다.

대조는 **눈으로 하지 않는다** — `--verdict-check <응답.json>`이 게이트 수·id 집합·중복·summary 합계를 판정한다. exit 1이면 재호출 1회(`FZ_GPT_RECALL=post-check` — 그 라운드를 잇고 라운드를 쓰지 않는다 · 정본 `modules/cross-validation.md` § 재검증 라운드 상한) 후 **미판정으로 기록**한다. 이 계층이 없애려는 것이 산문 대조이므로 대조 자체를 산문에 두지 않는다.

⛔ 개수만 세면 안 되는 이유 — 중복 id가 누락을 가린다. `G1` 두 번 + `G3` 없음은 3개로 보인다.

**검증 기록과 범위(F-826).** `--verdict-check <응답> <원장> --record <검증 기록> --prompt-file <프롬프트>` 는 통과한 응답이고 원장 본문이 프롬프트에 글자 그대로 있을 때만 accept 게이트의 계약을 기록에 병합한다. 계약 = 검증 해시(승인 도장 원료에서 확정이 넣는 `PIN_DIGEST` 를 빼고 `TOOLS` 를 더한 값) · 그때의 PIN 내용 · 원장 머리 `RELEASE_PROCEDURE` 다. revise · demote_to_manual 은 그 id 의 앞 기록을 지운다. fz-review 5.5 는 `--verify-scope` 로 기록 없음 · 기록 ≠ 지금 · PIN 내용 변화 · 자기 Step 밖 바뀐 파일이 닿은 게이트만 담은 부분 원장(머리 + 고른 블록)을 만들어 그것만 verify-gates 에 싣는다. 닿음은 경로 전체, 또는 basename 과 바로 위 폴더 이름이 함께 있을 때다 — 부모 폴더 이름도 글자로 없는 CHECK(glob · 변수로 만든 폴더)는 basename 만으로 고르지 않는다(F-973). 고른 게이트가 0 이면 `VERIFY_SKIP: none` 이고 부분 원장을 쓰지 않는다. ⛔ 알려진 한계 — 응답과 프롬프트가 한 호출의 짝인지는 대조하지 않는다(F-971). 자기 Step 파일을 빼는 것은 사용자 결정의 잔여 위험이다 — 자기 Step 이 고친 파일이 자기 CHECK 를 약하게 만든 경우는 이 고르기가 싣지 않는다.

⛔ **draft가 Phase 2보다 먼저다.** Phase 2가 Phase 3보다 앞이므로, 원장을 Phase 3에서 만들면 평가자가 볼 `CHECK:`가 없다.

`--from-plan` 은 원장을 만든 뒤 사람이 읽는 제목 · 기준과 기계가 도는 command 의 어긋남을 **경고로만** 알린다(차단하지 않는다 — 토큰이 command 밖에서 재지는 정당한 경우를 가를 수 없다).

- 제목 · criterion 의 백틱 토큰이 command 에 없다(F-294). criterion 이 지목한 함수 · 심볼이면 `지목 심볼` 로 따로 낸다(F-245)
- `--out` 에 옛 원장이 있으면 옛 CHECK 가 재던 토큰을 새 command 가 빠뜨렸는데 제목 · 기준에 남은 것을 `역방향` 으로 낸다(F-294)
- 성공 토큰 echo 가 둘 이상이거나 `;` 로 이은 앞 명령에 `|| exit` 가 없다(F-295)
- command 가 읽는 `$FZ_WORK_DIR/…` 산출물을 앞선 Step(자기 포함)의 `files` 가 만들지 않는다(F-296)
- plan 의 `rtm[]` 요구가 어느 Step 에도 매핑되지 않았다(F-238)
- `[기본 off]` Step 의 command 가 작업 트리 부재(`! grep … "$R/…"`)를 단언한다(F-341)
- MANUAL 에 사유가 없다(F-417 — 아래 이탈 경로 절)

입력은 `{steps:[…]}` 객체 또는 steps 배열이다 — 다른 최상위 모양은 exit 2 다(F-346). 코드가 WORK_DIR 밖 형제 워크트리에 있으면 `--impl-root <트리>` 를 준다. 원장 헤더 `IMPL_ROOT:` 로 남고 CHECK 를 실행할 때 `FZ_IMPL_ROOT` 로 들어간다 — 환경에 비지 않은 값이 이미 있으면 환경이 이긴다(기준선을 무변경 트리로 돌릴 때 · F-347). 헤더는 승인 도장이 묶는다(아래 승인 계약 표).

ℹ️ **세션 바인딩은 만들지 않았다.** Stop hook 입력에 `session_id`가 오므로 `~/.fz/sessions/<id>.json` 바인딩이 가능하지만, 그러면 **쓰는 쪽 배선**이 필요하고 그 배선이 빠지면 hook이 원장을 못 찾아 조용히 무력화된다. `cwd` 하위 glob은 배선이 0이고 여러 원장을 전부 본다 — 배선 4 참조.
   ⛔ 단 **차단은 이 세션이 쓴 원장만** 한다(2026-09-11, F-188 2회 재관측). 발견은 glob 이지만 소유는 입력의 `transcript_path` 에서 그 원장을 `Write`/`Edit`/`--finalize`/`cp`/`>` 로 쓴 tool_use 가 있는지로 가른다 — 쓰는 쪽 배선 없이 세션 스코프가 된다. 남의 미충족 원장은 경고로만 인쇄하고, transcript 를 못 읽으면 전 원장을 판정한다(fail-closed).

light 모드도 원장을 만든다(모드 게이트 — `modules/mode-gate.md` · light 는 Workflow 만 뺀다). GPT 를 끈 세션이면 verify-gates 판정은 Gate 2 사용자 확인으로 대신한다(`modules/gpt-strategy.md` § GPT 미사용).

### 2. fz-code — Step 판정

Step 완료 선언 전 `--only {StepID}`로 **해당 Step 게이트만** 실행한다. 선택자 없이 전체를 돌리면 미래 Step 게이트가 실패해 첫 Step에서 영구 정지한다. 실패면 다음 Step으로 진행하지 않는다. 전 Step 충족 시 `--set-state ready_for_review`. 이번 Step 이 앞 Step 게이트의 근거 파일을 고쳤으면 그 게이트도 `--only` 에 넣고(F-668 · 레지스트리 파일을 옮기는 배출 · 분리 명령도 근거를 바꾼다 — 다시 돌린 단언만 통과로 적는다 · F-743), 전체 재실행은 편집이 다 끝난 뒤 한 번이다 — Step · 수정마다 전체를 다시 돌리지 않는다(F-609).

⛔ **전진은 인접 단계만** — `active → closed` 직행은 fz-review 재검증을 통째로 건너뛰므로 거부된다.

원장 부재·`STATE: closed`면 no-op이다. `STATE: planned` 면 exit 3 이다 — Phase 0.4 에서 `--set-state active` 로 연다. `ROOT:`는 **realpath 정규화 후 원장이 그 하위인지**로 판정한다 — 상대 경로·`..`·존재하지 않는 디렉토리·타 디렉토리 ROOT는 exit 3이다.

⛔ realpath **일치**를 요구하지는 않는다. macOS의 `/var → /private/var`처럼 정상 경로도 심볼릭을 거치므로, 정규형을 강요하면 정당한 원장이 거부된다(fixture 21건이 이것으로 깨졌다). 필요한 것은 정규형이 아니라 소유 판정이다.

### 3. fz-review — 재검증

Lead가 Workflow 반환을 통합할 때 워커 자기보고 대신 게이트를 재실행한다(`--reverify`). 통과 못 하면 `- [x]` → `- [ ]` + `EVIDENCE: pending`으로 **강등**한다 — 재실행 전에 진행 기록이 있던 게이트(met · `- [x]` · 증거 흔적)는 `EVIDENCE: pending; demoted` 로 남긴다(통과 기록이 사라진 게이트를 미착수와 가른다 — `planned` 전제의 진행 기록).

`/fz-gpt validate`(fz-guardian)가 각 게이트를 `resolved / partially_resolved / unresolved / regressed` 4축으로 분류한다. `regressed`가 0이 아니면 통합을 차단한다.

### 4. Stop hook — 차단 (2차 계층, 사용자 설치)

`scripts/gate_stop_hook.py`. 세션 종료 시 `cwd` 하위 확정 원장을 찾아, 그중 **이 세션의 transcript 가 쓴 원장**이 미충족이면 종료를 막는다(남의 원장은 경고만 — 병렬 세션이 같은 루트에 있어도 막지 않는다). '쓴' 은 `Write`/`Edit` · `cp`/`mv`/`tee` · `>` 와 원장을 쓰는 판정기 호출(`--finalize` · `--confirm` · `--set-state` · `--only` · `--reverify` · 플래그 없는 기본 실행)이다 — `--status`(`--only` 와 함께여도) · `--discover` 는 읽기라 소유가 아니다. 원장 인자가 변수면 같은 명령의 대입(명령 앞에 붙은 `L=값 명령 "$L"` 의 대입은 그 명령의 환경일 뿐이라 쓰지 않는다 — 셸은 인자를 대입 전 값으로 편다), 그 명령이 `source` 한 파일(훅이 도는 지금의 내용), 그리고 훅 프로세스의 환경(물려받은 `HOME` · 설정 env — F-458)으로 풀고, 상대 경로는 그 명령이 돌던 폴더(transcript 줄의 `cwd` — Bash 작업 폴더는 호출 사이에 이어진다 · F-554)로 푼다. 풀지 못한 쓰기는 '대상 미상 쓰기' 로 **그 쓰기가 돌던 폴더 아래** 원장과, 그 명령 글자에 적힌 원장 경로(`L=$(realpath ../w/gates/plan.md)` 의 `../w/gates/plan.md`)를 그 폴더 기준으로 푼 원장을 판정한다. 그 후보도 그 쓰기 시각 뒤에 고쳐진 원장만이다(그 쓰기가 적힌 transcript 줄의 `timestamp` 에서 2초를 뺀 뒤 · 시각이 없거나 못 읽으면 전부 — 그 뒤 한 번도 바뀌지 않은 원장은 그 쓰기가 쓴 원장일 수 없다). 그 후보 가운데 다른 세션의 쓰기 표지(원장 폴더 `index.md` 머리의 `세션:` 줄 · gate-events 의 `session` — `--finalize` 표지는 이 세션 것만 센다)만 있고 이 세션 표지가 없는 원장은 빼서 남의 원장으로 본다 — 표지를 모르면(없음 · 못 읽음) 후보 그대로다(F-890). 폴더는 같은 명령의 `cd` 를 반영하고(그 cd 대상을 못 풀거나 글롭이면 어디서 돌았는지 모르므로 전 원장), 명령에 적힌 폴더 경로(`..` · 절대 · `~/` — `$(find ../w -name plan.md)` 의 `../w`) 아래 원장도 후보다(fail-closed — 자기 원장을 놓치지 않는다 · 그 밖의 원장은 막지 않는다 · F-554 · 잔존: 폴더를 변수로만 넘긴 쓰기 — `$(find "$X" …)`). 판정기 옵션은 argparse 처럼 푼다 — 축약(`--set` → `--set-state`)은 유일한 접두 일치로 펴고, 어휘 밖 옵션이 하나라도 있으면 argparse 가 거부할 호출이라 쓰기가 아니다. `source` 경로의 `~` · `$HOME` 은 훅 환경으로 펴고, 그래도 못 읽은 source 뒤에서는 파일명 자리가 변수인 명령만, 쓰기 플래그나 `plan.md` 인자가 있을 때 판정기 후보로 본다(무관한 명령이 '대상 미상' 으로 남의 원장에 막히지 않게). `python3 -` · `-c` · `-m` 뒤의 판정기 경로는 그 프로그램의 인자라 호출이 아니다. ⛔ 잔존 위험(보지 않는 꼴): 서브셸 `( cd X && … )` 의 cd 는 닫는 괄호 뒤에도 같은 명령의 다음 세그먼트에 남는다 · 괄호에 붙은 인자(`plan.md)`) · `bash -c '…'` · `xargs` 로 넘긴 판정기 호출 · `~` 로 시작하는 원장 인자(펴지 않아 남의 원장으로 본다 — `$HOME/…` 는 훅 환경으로 푼다) · `if` · `while` · `until` 조건이나 `{ …; }` · `timeout` 같은 래퍼 뒤의 판정기 호출 · transcript 줄에 `cwd` 가 없는 세션의 호출 사이 cwd · 못 읽은 source 뒤의 플래그 없는 기본 실행(`python3 "$G" "$L"`). 그래서 `/fz-code` · `/fz-review` 처럼 판정기 호출만 한 세션도 자기 원장 미충족으로 막힌다. **1차 배선 1~3은 SKILL.md 산문이라 Lead가 건너뛰어도 신호가 없다 — 그 재귀를 끊는 것은 이 hook 하나뿐이다.** `STATE: planned`(승인·미착수)는 판정기 `--status` 가 no-op 으로 보므로 막지 않는다. 차단 사유는 '충족 · `ABANDON:`' 에 셋째 선택지 '착수 전이면 ABANDON 이 아니다 — `--set-state planned`' 를 함께 준다 — 2지선다는 계획만 승인한 원장에 거짓 포기 기록을 유도한다.

**종료 훅 훑기(워커 심볼 도구 사용 점검).** 플러그인이 `hooks/hooks.json` 으로 스스로 등록한 Stop 항목(`gate_stop_hook.py --audit-only`)이 설치만 한 머신에서도 `fz_wf_metrics.py --mcp-audit --sweep` 으로 이 세션의 끝난 워크플로 실행 · 직접 호출을 센다 — 스킬 문서의 점검 줄은 Lead 가 건너뛰면 돌지 않는다. 이 항목은 세고 · 기록하고 · 알릴 뿐 게이트를 판정하지 않는다(원장을 찾지도 판정하지도 않는다 · 막지 않는다 · `stop-hook-state.json` 을 읽지도 쓰지도 않는다 · 어떤 경로에서도 exit 0 · stderr 0바이트). 아래 차단 항목을 더한 머신에서는 같은 hook 이 게이트 판정 뒤 모든 정상 종료 경로(원장 없음 · 전부 충족 · 막음)에서 같은 훑기를 한다 — 두 항목이 같은 종료에 함께 돌아도 기록 폴더의 잠금(`mcp-sweep.lock` — 자리는 기록과 같은 실행 상태 폴더에서 온다)으로 실행마다 한 번만 판정 · 기록 · 알린다. 심볼 도구를 선언한 에이전트 종류의 워커만 세고(메모리 큐레이터 제외 · 그런 워커가 없는 실행은 해당 없음 · 이 플러그인이 설치되기 전에 끝난 실행도 해당 없음 — 설치 시각은 스크립트가 든 플러그인 루트의 `.claude-plugin/plugin.json` 수정 시각이라 방금 업데이트한 머신은 그 전에 끝난 실행을 판정하지 않는다: 이전 릴리스의 워커에는 심볼 도구 지시가 없었다), 상태 기록은 원장 찾기와 같은 방식으로 이 세션이 쓴 `evidence/tools.md` 를 찾아 넘긴다(하나가 아니거나 실행 뒤에 고쳐졌으면 0회 · 성공 0 은 미판정 — 상태 기록을 쓰지 않은 세션은 설계상 조용하다). 자기 예외 경계 안 · 남은 예산의 최대 5초 · 막지 않는다 — '의심' 이 있으면 알림 칸(`systemMessage`)에 한 줄, 막는 판정이면 기록만 하고 그 의심은 `mcp-sweep.held.json` 에 미뤄 같은 세션의 다음 막지 않는 종료가 한 번 알린다. 이 미룸은 차단 항목만 등록한 머신에서만 성립한다 — 두 항목이 같은 종료에 함께 돌면 서로의 판정을 모르고, 감사 항목은 막지 않으므로 어느 쪽이 먼저 잠금을 쥐든 차단 항목이 막는 그 종료에 알림이 실릴 수 있다(한 번 — 잠금과 열쇠가 두 번째 알림을 막는다). 상태 기록 찾기(폴더 걷기 · transcript 읽기)도 그 5초 안이다 — 남은 몫에서 0.5초를 뺀 마감까지 끝내지 못하거나 잠금을 쥔 뒤 남은 몫이 0.5초보다 작으면 이번 종료는 감사 프로세스를 띄우지 않는다(기록 · 열쇠 · 알림 없음 · 다음 종료가 다시 본다). 남는 한계: 디렉토리 하나의 열거(scandir 한 번)는 파이썬에서 끊을 수 없어 찾기가 그 한 번의 길이만큼 마감을 넘길 수 있다 — 바깥 상한은 훅 항목의 `timeout` 이다. 기록은 이 머신의 `${FZ_RUN_STATE:-~/.fz/runs}/mcp-sweep.jsonl` 에만 남는다(판정한 실행의 열쇠는 옆의 `mcp-sweep.keys.json` — 같은 실행을 다시 세지 않는다 · 전부 해당 없음이면 열쇠만 · 1MB 에서 `.1` 로 한 번 돌린다). 훑기만 끄려면 `FZ_MCP_SWEEP_OFF=1`(값이 정확히 `1` 일 때만 · 게이트 판정 · 종료 코드 · 사유는 그대로 · 감사 항목은 아무것도 하지 않고 exit 0), `FZ_GATES_OFF=1` 은 게이트 판정과 함께 끈다. 상세는 `docs/completion-gates.md`.

⛔ **차단은 자동 배선하지 않는다.** `examples/hooks.json.example`에 템플릿만 두고 사용자가 `.claude/settings.json`의 `hooks.Stop` **배열에 추가**한다 (통째 복사하면 기존 항목이 사라진다) — `modules/governance.md` "Claude는 훅 설치·설정 변경을 명시 합의 없이 지시·실행하지 않는다"와 같은 파일 `_note`의 "자동 배선 금지". 플러그인이 스스로 싣는 것은 위 감사 항목 하나뿐이고 그것은 누구의 설정도 고치지 않는다. 따라서 **기계적 차단은 차단 항목을 추가한 머신에만 존재한다.** 원장·판정기·1~3번 배선은 어디서나 동작한다.

#### 차단 계약 (실측 출처)

`~/.claude/plugins/marketplaces/claude-plugins-official/plugins/plugin-dev/skills/hook-development/` — 공식 plugin-dev 스킬. `references/advanced.md:262`의 command 타입 예시.

```
입력 (stdin JSON): {"session_id":…, "transcript_path":…, "cwd":…, "hook_event_name":"Stop"}
차단:              stderr ← {"decision":"block","reason":"…"}  +  exit 2
훑기 알림:          stdout ← {"systemMessage":"…"}  +  exit 0   (막지 않는 판정에서 '의심' 이 있을 때만)
```

⛔ `hookSpecificOutput.decision` 도 `{"continue": false}` 도 아니다 — **top-level `decision`** 이다. 세 후보 중 어느 것인지 문서로 확정했으므로 live 세션 probe가 필요하지 않았다.

#### 설계 결정 3가지

| 결정 | 이유 |
|---|---|
| 원장 발견 = `cwd` 하위 glob (깊이 0~3) | `session_id`가 입력에 오므로 세션 바인딩도 가능하지만 **쓰는 쪽 배선**이 필요하고, 그 배선이 빠지면 hook이 원장을 못 찾아 조용히 무력화된다. glob은 배선이 0이고 여러 원장을 전부 보므로 다른 미완 작업을 놓치지 않는다 |
| 판정 = `--status` (CHECK 재실행 없음) | 재실행은 게이트당 기본 120초여서 hook에 부적합하다. 기록된 증거는 서명으로 oracle에 묶여 있어 "안 돌리고 통과 텍스트만 쓴" 경로를 이미 막는다 |
| 전면 fail-open | exit 계약의 "세션 감금이 게이트 누락보다 나쁘다"가 가장 날카롭게 적용되는 자리다 — 여기서 실수하면 사용자가 세션을 끝낼 수 없다 |

⛔ **무한 루프 방어.** Stop을 막으면 Claude가 계속하고 다시 Stop에 도달한다. 원장 상태가 그대로면 같은 이유로 또 막혀 세션이 끝나지 않는다. 같은 상태(지문 = 막힌 원장 경로와 판정 종류 `path:unmet|invalid` — 원장 내용·사유 요약은 넣지 않는다. 옆 세션이 원장을 고쳐도 카운터가 리셋되지 않게)로 **1회**만 막고 이후 통과 + 진단한다(fz-guard Stop 의 지문당 1회와 같다). 상태 파일은 모든 세션이 함께 쓰므로 읽기부터 저장까지 잠금(`~/.fz/stop-hook-state.lock`) 안에서 한다. 상태를 쓸 수 없거나 잠금을 3초 안에 못 잡으면 즉시 통과 — 방어 없이 막으면 무한 block이 된다.

#### ⛔ 발견 한계와 탈출로

깊이는 0~3이다. `*/gates/plan.md` 하나만 보면 `{CWD}/gates/plan.md`(깊이 1)·`{CWD}/a/b/gates/plan.md`(깊이 3)를 놓치고 **조용히 통과한다** — 실측에서 4종 중 1종만 발견됐다.

⛔ **발견 수에는 상한이 없다.** 8개에서 자르던 구판은 사전순 뒤(대개 최신 티켓)의 소유 원장을 말없이 빼고 통과했다. hook 은 발견한 원장 전부에 소유 판정을 먼저 하고 소유 원장을 예산(45초) 안에서 **먼저** 판정한다. 상한(8)은 남의 원장 판정에만 두고, 넘거나 예산이 모자라 못 본 남의 원장은 수를 진단으로 남긴다. 예산이 다해 판정하지 못한 소유 원장이 남으면 통과하지 않고 '소유 원장 N개 미판정(예산 소진)' 으로 막는다(루프 방어 1회는 같다 · 시험용 `FZ_GATES_HOOK_BUDGET_S` 는 예산을 줄이기만 한다). `--discover` 도 자르지 않고 읽지 못한 원장을 `미판정 N` 으로 센다 — 종료 코드는 그대로다.

⛔ **`gates/` 아래 원장 이름은 `plan.md`(확정) · `plan.draft.md`(draft) 둘뿐이다.** 다른 이름(`plan-v2.md` 등)은 glob 이 찾지 못해 미충족이 남아도 세션 종료 판정에서 빠진다 — 판정기가 그런 원장을 읽을 때 `WARN 원장 이름` 을 stderr 로 낸다(F-384). 꼭 다른 이름을 써야 하면 `FZ_GATES_LEDGER` 로 지정한다. 원장을 백업할 때는 반대로 이 꼴을 피한다 — 탐색 깊이 안의 `gates/plan.md` 사본은 별개 원장으로 잡혀 종료 판정에 들어가므로 작업 폴더 밖에 두거나 이름을 바꾼다(F-639).

깊이 4 이상, 그리고 `cwd` **밖**은 어떤 glob으로도 찾지 못한다. 워크트리에서 작업하고 원장이 리포 루트에 있는 경우가 그렇다 — hook은 `cwd`만 받으므로 설계 한계다. `FZ_GATES_LEDGER`(경로 목록, `os.pathsep` 구분)로 명시 지정한다.

⛔ **"찾지 못함"은 조용하지 않다.** `gates/` 디렉토리가 아예 없으면 게이트 미사용 세션이므로 조용히 통과하지만, `gates/`는 있는데 확정 원장이 없으면(draft 단계이거나 `--finalize`가 빠졌으면) stderr로 남긴다. 미사용과 미발견이 같은 침묵이면 놓친 원장이 통과로 보인다.

`.git`·`node_modules`·`.venv`·`__pycache__`·`.build`는 건너뛴다.

⛔ **설치 주의 6항은 `docs/completion-gates.md`가 정본이다** — 배열 추가 · hook 병렬 실행 · 캐시 경로의 버전(하드코딩하면 업데이트 후 조용히 꺼진다) · `python3` 3.9+ 부재 시 fail-open · `~/.fz/stop-hook-state.json` · 잠금 `stop-hook-state.lock` 생성 · 탐색 깊이 3 한계.

검증: `python3 scripts/gate_stop_hook.py --self-test` (**107케이스** — 판정기 옵션 어휘 대조(gate-vocab — 훅의 옵션 집합 = 판정기 add_argument) · 검증 범위 쓰기 자리(verify-scope-write-sites — `--verify-scope` 의 위치 인자 원장은 읽기 · `--out` · `--record` 값만 쓰기 · F-826) · no-gates-dir · 깊이 1~4 · draft-only · skip-git · closed-passes · approved · planned-passes · planned-reason(셋째 선택지) · kill-switch · 오배선 · bad-cwd · env-missing · loop-guard ×2 · **소유 판정 17종**: foreign-ledger·foreign-heredoc-cite·foreign-status-only 통과 / owned-ledger·owned-redirect·owned-bash·owned-bash-cd·owned-bash-var·owned-py-heredoc·owned-py-c·named-py-c-read-candidate(읽기 표 밖 이름은 코드를 읽지 않는다)·owned-only·owned-default·owned-var-L·owned-sourced 차단 / transcript-missing·unknown-target fail-closed 차단 · multi-unmet 사유의 미충족 id 목록 · budget-undecided 예산 소진 차단 · w3-stale-candidate-budget(쓰기 뒤 바뀌지 않은 남의 원장은 예산을 먹지 않는다 — 예산 0 이어도 '다른 세션의 원장 미판정' 으로 통과) · 대상 미상 · 대입 판정 8종: unknown-literal-outside-cwd(명령 글자 속 폴더 밖 원장) · unknown-find-parent(`..` 폴더 아래) · unknown-find-abs(절대 경로 폴더 아래) · unknown-after-cd(같은 명령 cd 뒤 상대 경로) · unknown-cd-unresolved(못 푼 cd — 전 원장) · unknown-cd-glob(글롭 cd — 전 원장) · loop-env-prefix-owned(`VAR=값` 접두 루프 몸체) · temp-prefix-arg(접두 대입은 인자 풀이에 쓰지 않는다) 차단 · 대상 미상 쓰기 시각 다섯: w3-unknown-stale-foreign(줄 시각 뒤 바뀌지 않은 원장은 후보에서 뺀다 — 통과 · 뺀 수를 진단) · w3-unknown-fresh-owned(그 시각 뒤 고친 원장) · w3-unknown-ts-in-slack(여유 2초 안) · w3-unknown-ts-unparsed(못 읽는 시각) · w3-unknown-ts-naive(시간대 없는 시각) 차단 · 공용 토크나이저 아홉(F-458): r3-f554-dotdot-mid-unknown(`./../w` 도 폴더 밖) · r3-f554-find-var-unknown(`$(find "$X" …)` — 전 원장) · r3-unknown-final-stop-hook(표 밖 꼴은 원장 쓰기 후보) · r3-f458-heredoc-unknown-stop-hook(heredoc 본문의 표 밖 꼴) · r3-f458-heredoc-exec-stop-hook(따옴표 없는 heredoc 본문 치환의 쓰기) · r3-f458-ansi-hidden-stop-hook(`$'…'` 로 감춘 원장 경로) · r3-f458-quoted-ledger-stop-hook(따옴표가 낀 원장 경로) · r3-f458-heredoc-quote-marker-stop-hook(따옴표 안 `<<EOF` 가 뒤 명령을 삼키지 않는다) · r3-replaced-path-parity-stop-hook(수정 전 차단 케이스가 그대로 차단) · r3-s1-funcdef-stop-hook-unknown(함수 본문 안 쓰기는 대상 미상) · r3-s1-funcdef-body-write-later-def(본문 안 쓰기 명령은 본문보다 앞의 같은 이름 정의만 면제 — 뒤 정의는 외부 명령이라 쓰기다) · 구조 전환 여섯(읽기 표 밖 이름 = 이름 미상 쓰기 · fz-guard write_sites 공유): r3-s1-touch-ledger-owned(touch 대상) · r3-s1-dash-c-named(dash -c) · r3-s1-bash-c-cd-named(`bash -c 'cd 폴더; …'` 안 폴더 + 원장 글자) · r3-s1-funcdef-read-foreign(읽기만 하는 함수는 남의 원장) · r3-s1-named-no-literal-foreign(원장 글자 없는 이름 미상은 후보가 없다) · r3-s1-spliced-quote-named(따옴표를 이어 붙인 원장 글자도 후보) · 처분 닫기 여섯(F-582 · 셸이 실제로 하는 일): r3-s1-r6-006-cd-chain(이어진 상대 cd 를 쌓는다) · r3-s1-r6-006-subshell-cd-restored(서브셸 cd 는 괄호를 나오면 되돌린다) · r3-s1-r6-007-cd-redirect(cd 줄의 리다이렉트 대상) · r3-s1-r6-008-env-ledger(훅 환경 변수 값인 원장 경로) · r3-s1-r6-008-env-ledger-named(그 변수를 읽기 표 밖 이름에 넘기면 대상 미상) · r3-s1-r6-009-second-assign(두 번째 접두 대입) · 종료 훅 훑기 여섯: sweep-notice(원장 없는 세션 + 의심 → exit 0 과 알림) · sweep-quiet(상태 기록을 이 세션이 쓰지 않았다 → 미판정 → 조용) · sweep-off(`FZ_GATES_OFF=1` 이 함께 끈다 — 기록 폴더도 안 만든다) · sweep-budget(시간 상한에 걸려도 종료 코드 그대로 · 본 데까지 남고 다음 종료가 나머지를 본다) · sweep-error(훑기 안의 예외에도 막는 판정 · 사유 그대로) · sweep-block-kept(막는 판정 그대로 · 기록은 남고 알림은 없다) · 플러그인 등록 · 감사 전용 열: audit-only-notice(`sweep-notice` 의 입력 → 같은 알림 줄 · exit 0) · audit-only-no-block(차단 항목이 막는 원장 → exit 0 · 막는 결정 없음 · 상태 파일 그대로) · audit-only-quiet-errors(읽을 수 없는 입력 · JSON 아닌 입력 · 없는 transcript · 훑기 안 예외 → exit 0 · 출력 0바이트) · audit-only-off(`FZ_GATES_OFF=1` → 기록 없음) · audit-only-idle(실행 기록 없는 세션 → 잠금 · 기록 · 실행 상태 폴더 없음) · audit-only-one-record(두 항목 — 플러그인 루트 있음 · 없음 — 이 한 세션에 돈다: 잠금을 쥔 동안 조용 · 놓은 뒤 실행마다 기록 한 번 · 알림 한 번) · held-notice(막는 종료 → 알림 없음 · 다음 막지 않는 종료 → 한 번 · 그다음 → 없음 · 기록 줄 하나) · restored-notice(기록 줄은 썼는데 열쇠를 잃은 종료 뒤 — 열쇠를 되살린 훑기의 의심은 '이번에 끝난 실행 0개 중 의심 0 · 앞선 훑기가 판정한 의심 N' 으로 따로 센다 · 그다음 → 없음 · 기록 줄 하나) · plugin-hook-registration(`hooks/hooks.json` = 최상위 키 `hooks` 하나 · Stop 하나 · 명령 하나 · `--audit-only` · python3 가드 · 시간 상한 · 한 줄 · `exec` 없음 · `; exit 0` 끝 — `/bin/sh` 와 있으면 dash 로 돌려서 조용히 끝나는지) · plugin-hook-python-fails(PATH 맨 앞의 python3 가 stderr 를 쓰고 exit 1 · 신호로 죽음 · stdout 에 알림 줄 → 등록 명령은 exit 0 · stderr 0바이트 · stdout 그대로 — `/bin/sh` 와 있으면 bash 로 돌려서) · plugin-hook-macos-guard(개발자 도구 없는 macOS 흉내 — `/usr/bin/python3` 를 띄우지 않는다 · 선택 폴더가 지워진 macOS 도 띄우지 않는다 · 대조 셋: 도구 있음 · Linux · 다른 python3 는 띄운다 · `/usr/bin/python3` 가 없거나 이 머신이 그 macOS 면 미실행 — 통과로 세지 않는다) · 훑기 시간 경계 · 상태 기록 찾기 · 스위치 일곱: state-search-deadline(상태 기록 찾기 — 지난 마감 → 끝나지 않음 · 넉넉한 마감 → 지금과 같은 답 · 걷는 폴더마다 · transcript 256줄마다 마감을 본다) · state-search-unfinished(찾기가 마감을 넘기면 감사 프로세스 · 기록 · 열쇠 · 알림 · 실행 상태 폴더 · 잠금 없음 — 감사 전용 · 차단 항목 둘 다 · 차단 항목의 exit · 사유 그대로) · state-search-late(찾은 뒤 잠금을 쥐었는데 남은 몫 < 0.5초 → 감사 프로세스 없음) · mcp-off-audit-only(`FZ_MCP_SWEEP_OFF=1` → 감사 전용은 아무것도 하지 않는다 · 다른 값 · 없음 → 알림 — 그 줄이 스위치 이름을 적는다) · mcp-off-gate-kept(스위치가 있어도 차단 항목은 같은 원장을 같은 사유로 막는다 · 훑기 기록만 없다) · state-search-cd(Bash 쓰기 대상은 같은 명령의 cd · pushd 를 따라 푼다 — 이동 뒤 상대 대상은 옮겨 간 폴더 · 못 푼 cd(변수 미상 · 글롭) 뒤 상대 대상은 버린다 · 서브셸을 나오면 되돌린다) · state-search-pruned-walk(원장 찾기 · 상태 기록 찾기가 함께 쓰는 가지치기 걷기 — 옛 글롭과 같은 경로(깊이 0~3 · 숨김 폴더 · 폴더 링크 · 순환) · 건너뛸 폴더 안은 열거하지 않는다 · 걷는 중에도 마감에서 끊는다)). 동작 fixture: `tests/fixtures/gates/write-ownership`(쓰기·읽기 짝) · `tests/fixtures/gates/discover-limit`(원장 1·9·10·80 · 예산 소진). health-check 2.6에 배선돼 있다. ⛔ 차단 항목의 등록은 사용자 소관이므로 **계약까지가 우리가 닫을 수 있는 경계**다.

### 5. health-check — 노출 (차단 항목이 없는 머신)

`gate_check.py --discover <DIR>`. `/fz-manage check` 가 호출 CWD 하위 확정 원장을 찾아 상태를 요약한다.

⛔ **이것이 차단 항목이 없는 머신(플러그인만 설치한 머신 포함 — 감사 항목은 원장을 보지 않는다)의 유일한 노출 경로다.** 배선 1~3은 SKILL.md 산문이라 건너뛰어도 신호가 없고, `FZ_GATES_TRACE` 는 환경변수 opt-in 이다.

| 상태 | exit | 이유 |
|---|:---:|---|
| 미충족 있음 | **0** | 작업 중 원장이 미충족인 것은 **정상 상태**다. exit 에 반영하면 원장 있는 모든 세션에서 검사가 빨개져 사람이 health-check 를 안 돌리게 된다(`lint_doc_freshness` 선례 — findings 가 있어도 exit 0, 건수만 보고) |
| 원장 계약 위반 | **3** | fz 가 만든 원장이 자기 계약을 어긴 것은 plugin 자산 결함이고, 그것이 health-check 의 관심사다 |
| 탐색 루트 없음 | **2** | `<DIR>` 이 디렉터리가 아니면 탐색을 못 한 것이다 — '원장 0건 (게이트 미사용)' 으로 보고하지 않는다. 원장을 `FZ_GATES_LEDGER` 로 지정했으면 루트를 쓰지 않으므로 확인하지 않는다 |

⛔ **원장 발견은 판정기가 소유한다** — `find_ledgers()`. hook 과 health-check 가 **같은 함수**를 쓴다. 두 곳이 각자 찾으면 한쪽이 놓치는 배치가 생긴다(깊이 2만 보던 결함이 정확히 그것이었다). 린터의 선례와 같은 원칙이다(`lint_contracts.py` 의 `n6_ok()` — chk_N6 와 self-test 가 같은 함수를 쓴다).

`tests` 는 탐색에서 제외한다 — fixture 원장은 테스트 자산이고 작업 원장이 아니다.

## 이탈 경로

정당한 이탈은 둘뿐이고 **둘 다 흔적이 남는다.**

| 경로 | 범위 | 흔적 |
|------|------|------|
| `ABANDON: <id> <비어 있지 않은 이유>` | 게이트 1개 | 원장에 보존 + 최종 보고에 표면화 |
| `FZ_GATES_OFF=1` | 세션 전체 | 환경변수 (원장 불변) |

`DEFER:` 는 이탈이 아니다 — 수용 기준을 그대로 두고 **판정 시점만 뒤 릴리즈로 옮긴다.** 그래서 미룬 게이트가 남은 원장은 `closed` 로 전이할 수 없다(`ready_for_review` 는 된다). 닫으려면 그 릴리즈를 마치거나 `ABANDON:` 으로 포기를 기록한다.

⛔ **Stop hook 의 루프 방어는 이탈 경로가 아니다.** 같은 상태로 1회 막은 뒤 통과시키는 것(배선 4 '무한 루프 방어')은 세션 감금을 피하는 fail-open 이다 — 원장을 바꾸지 않고, 미충족은 `--discover` 와 다음 세션에 그대로 남는다. 진행 없는 블록을 **원장 상태 변경**으로 풀지는 않는다 — 우회는 사용자의 명시적 행위여야 한다. `planned` 도 이탈이 아니다 — 수용 기준을 그대로 두고 '착수 전' 을 기록할 뿐이며, 진행 기록이 있으면 판정기가 거부한다.

⛔ **MANUAL 게이트를 차단 대상에서 제외하지 않는다.** 제외하면 모델이 어려운 게이트를 MANUAL로 미는 우회로가 생긴다. MANUAL은 `--confirm`이 발급한 토큰이 있어야 충족이고, 그 명령은 사용자 stdin 응답을 요구한다.

⛔ **MANUAL 게이트는 사유를 criterion 에 적는다** — `자기 승인 금지`(모델이 스스로 통과시키면 안 되는 판단) · `사용자 결정`(사람만 고를 수 있는 선택) · `기계화 불가`(명령으로 잴 수 없는 관측) 중 하나다. 사유가 없으면 `--from-plan` 이 경고한다(F-417). 명령으로 잴 수 있는 점검표는 MANUAL 로 두지 않는다. 확인 요청은 판 끝에 몰지 않고 그 Step 이 끝난 자리에서 사유와 함께 한다.

## 원장 운용 규율

게이트가 PASS 해도 원장이 사실과 어긋나는 길이 다섯 있다. 판정기가 잡지 못하므로 Lead 가 지킨다.

1. **계획 이탈은 그 턴에 원장 문언을 고친다** — 이탈을 진행 기록 · 노트에만 적으면 CHECK 는 계속 PASS 하고 제목 · CRITERION 이 트리와 어긋난다(F-418). 문언을 고쳐 그 게이트를 다시 판정받고 `--finalize --only <id>` 로 재승인한다. 그 문언을 대조하는 개설 재판정(E{n}-0 류 — 원장과 판정 응답을 맞춘다)이 있으면 판정 응답도 새로 받는다. 응답 파일을 손으로 맞추지 않는다. 재승인을 사용자에게 넘긴 게이트는 그 게이트를 이름으로 가리킨 답이 올 때까지 사슬의 앞 단계(검사 표 · 지문 목록 · 원장 문언)도 쓰지 않는다 — '이어서 진행해' 같은 포괄 지시는 답 없이 할 수 있는 일만 잇는다는 뜻이고, 넘길 때는 실패하면 전부 되돌리는 한 묶음으로 넘긴다(F-639).
2. **'기본 흐름 변경 0' 류는 직접 지표로 잰다** — 기본값 스냅샷 · 기본 경로 argv golden 처럼 의도를 바로 재는 값을 쓴다. 파일 범위 diff 를 대리로 쓰면 생성 블록(레지스트리를 따라 다시 만드는 문서 블록)을 뺀다. 원장 확정 전 판정 분기(ROLLBACK 등)마다 그 분기가 요구하는 변경을 사본에 적용해 모든 항목을 판정해 본다 — 동시에 만족될 수 없는 항목이 여기서 드러난다(F-444).
3. **버그 수정 Step 은 변이 셀을 갖는다** — 수정의 핵심 호출을 지운 트리에서 그 테스트가 FAIL 해야 한다. 실패를 기대하는 `xcodebuild test`(변이 · 음성 대조)에는 `-collect-test-diagnostics never` 를 붙인다 — 실패 진단 수집이 실행 시간을 늘린다. 통과를 기대하는 게이트 명령에는 붙이지 않는다(F-827). 떼어 낸 판정 함수만 부르는 테스트는 본체를 지워도 통과한다. verify-gates 가 '동작을 재지 않는다'(measurement_fit 미달)고 판정하면 측정을 더하거나 사유와 함께 MANUAL 로 내린다 — ⛔ 게이트 제목을 좁혀 판정에 맞추지 않는다(F-447). 수정 diff 의 hunk 가 여럿이면 hunk 마다 따로 되돌려 실패하는 테스트나 재현 관측 차이가 있는지 보고, 둘 다 없는 hunk 는 커밋에서 빼거나 근거 경로 · 관측 여부를 붙여 사용자 선택지로 올린다(F-702). 수정의 핵심이 식(집합 연산 · 비교 · 경계 · 삼항)이면 그럴듯한 오구현 변이(다른 피연산자 반환 · 연산자 교체)도 1개 이상 돌려, 살아남는 변이가 있으면 그것을 죽이는 케이스를 더한다 — 외부(봇 · 리뷰어)가 제안한 케이스도 같은 변이로 효과를 확인한다(F-707). 판정 함수 · 술어 표의 입력 행은 잰 값만 쓰고(가정한 행이 통과하면 결함을 못 잡는다 · F-627), 기대 꼴에 소스 줄 번호를 박지 않는다 — 뒤 Step 이 위쪽에 줄을 더하면 깨진다(F-698). 변이 FAIL 은 같은 사본(워크트리 전체 — `.git` 만 뺀다)에서 변이 없는 대조 실행이 PASS 하고 실패한 셀이 그 수리 셀일 때만 센다 — 사본 환경이 깨지면 대조도 실패해 변이가 잡힌 것처럼 보인다(F-940).
4. **실행 오라클이 필요한 Step 은 미충족으로 남는다** — UI · 제스처 · 애니메이션 Step 처럼 화면을 봐야 판정되는 Step 은 명령 게이트로 재지 못한다. MANUAL(사유 `기계화 불가`)로 두고 사람이 확인하기 전까지 미충족이다. 빌드 · 정적 검사 PASS 로 그 Step 을 충족 처리하지 않는다(F-230).
5. **리뷰 처분은 위치를 가리킨다** — Step 기록에 리뷰 지적의 처분을 적을 때 '반영' 은 수정 위치(`파일:줄`)와 함께, '다른 Step 범위' 는 그 Step 의 대상 목록에서 그 항목을 가리킨다. Step 을 마칠 때 '반영' 행을 diff 와 한 번 대조한다(F-419 — 두 처분이 사실과 달랐다).
6. **오라클이 고정한 입력을 적고 실제 값으로 한 번 더 잰다** — 오라클이 실제 호출과 다르게 고정한 입력(호출 cwd · 띄우는 셸 · env · 시각 · 런타임 오라클이면 그 앱(샘플 · 테스트 호스트)의 렌더 관련 Info.plist · 빌드 설정)을 게이트 기록에 적는다. 판정하는 기제가 그 입력에 기대면 실제 값(다른 cwd 의 `sh -c` · 실제 호스트 앱 설정)으로 바꿔 한 번 더 잰다(F-918 — 고정한 cwd · PWD 가 캐시 miss 를 가렸다 · F-893 — 샘플 앱 설정이 실제 렌더 차이를 가렸다).
7. **writes 빌드 게이트는 확정 전에 HEAD 에서 그 빌드 명령만 한 번 돌린다** — 구현 grep 같은 RED 부분을 뺀 빌드 명령의 exit · 소요를 원장 옆에 남긴다. HEAD 에서 이미 실패하면 구현과 무관하게 통과할 수 없는 게이트다(F-808 — HEAD 가 visionOS 로 빌드되지 않는데 그 빌드를 요구했다).
8. **확정 뒤 FAIL 을 본 게이트를 스스로 고쳐 재도장하지 않는다** — CHECK · PIN · CRITERION 을 고치려면 바뀌기 전 · 후 문언과 근거를 그 게이트 이름으로 사용자에게 올린다. 답이 오기 전에는 그 게이트를 미충족으로 두고 다음 Step 으로 간다(F-828 — 승인 범위는 '전체 진행' 하나였다).
9. **수 선언 · 인벤토리 영향 행의 근거는 판정 도구의 실행 결과다** — 그 선언을 판정하는 도구(lint 등)를 바꾼 값으로 실제로 돌린 exit · 위반 줄을 적는다. 손으로 짠 grep 은 근거로 받지 않는다(F-837 — 괄호 꼴만 찾아 트리 꼴을 놓쳤다).
10. **픽스처 셀을 더하거나 빼는 수정은 그 출력을 읽는 확정 CHECK 를 찾는다** — 바꾼 픽스처 경로 · 셀 이름 접두로 `gates/plan.md` 를 grep 해 나온 게이트를 그 수정 안에서 재판정 · `--finalize --only` 대상으로 적는다(F-920 — `-eq 8` 로 박은 셀 수가 12 로 늘어 본 측정에 닿지 못했다).
11. **테스트 게이트는 총계가 아니라 묶음별로 잰다** — 결과 번들에서 묶음마다 '통과 1 이상 · 실패 0' 과 지정 테스트의 실행 · 통과를 본다. `-only-testing` 에 없는 묶음 이름은 rc 0 · 테스트 0 으로 끝나 총계(≥N)는 묶음 하나가 빠져도 통과한다. 총계가 계획 원문이면 원문은 두고 묶음별 게이트를 더한다(F-924).
12. **Step 기준의 일부를 뒤 Step 으로 옮기는 것은 기준 변경이다** — 사용자 확인 전에는 그 Step 을 충족이 아니라 partial 로 적고, 옮긴 항목을 받는 Step 의 기준에 원문 그대로 더한다(F-928).

## 시나리오 ID 규약

CRITERION 이 시나리오 여럿(복귀 경로 · 화면 상태 …)을 요구하는 Step 은 목록을 손으로 옮기지 않는다. 계획 → CRITERION → 작업자 지시서 → 검사기로 세 번 옮기다 한 경로가 조용히 빠졌다 — 지시서와 검사기를 같은 사람이 같은 턴에 써서 서로를 검증하지 못했다(F-526).

1. **기대 ID 는 지시서를 쓰기 전에 확정한다** — `{WORK_DIR}/<step>/scenarios.json` = `{"scenarios": [{"id", "title"}]}`. CRITERION 은 ID 로 시나리오를 부른다.
2. **검사기(producer)는 관측한 시나리오를 한 줄씩 낸다** — `SCENARIO <id> <산출 파일>`(산출 파일은 관측 파일 기준 상대 경로 · 비지 않은 파일).
3. **CHECK 는 manifest 해시를 인자로 고정한다** — `gate_check.py --scenario-check <관측 파일> --manifest-sha <sha256 앞 12자> <scenarios.json>`. 승인 뒤 manifest 를 바꾸면 해시가 달라 통과하지 못한다.
4. **미충족**: 기대 ≠ 관측 집합(누락 `SCENARIO-MISSING` · 유령 `SCENARIO-GHOST`) · 중복 ID · 빈 산출물 연결 · producer 형식 불일치 · `MANIFEST-CHANGED`. 자동화로 재지 못하는 시나리오는 manifest 에서 빼지 않고 사유와 함께 MANUAL 게이트로 사람에게 넘긴다.

## 릴리스 경계

판정기는 릴리스 사이의 **순서**를 모른다(F-359). `DEFER:` 는 `CURRENT_RELEASE:` 와 *다르면* 미룸으로 읽힐 뿐이라, 한 원장을 여러 판에 걸쳐 쓰면 두 곳이 깨진다. 헤더를 다음 판(R-B)으로 넘기는 순간 지난 판(R-A)으로 미뤄 두고 판정하던 게이트가 다시 `deferred` 가 되어 미충족 목록에서 빠진다(사용자 확인 대기도 가려진다). 출하 버전을 박아 둔 CHECK 는 다음 판이 버전을 올리면 `--reverify` 에서 강등된다. 그래서 규칙은 셋이다.

1. **릴리스마다 새 원장을 연다.** 한 원장은 한 릴리스만 담고 `CURRENT_RELEASE:` 를 다음 판으로 넘기지 않는다. 다음 판의 게이트는 다음 판 원장에 쓴다. [원장 문법 (요약)](#원장-문법-요약) 의 `DEFER:` 설명('헤더를 그 릴리즈로 바꾸면 평소처럼 판정한다')은 헤더를 바꿨을 때의 동작을 적은 것이고, 판을 넘길 때는 그 변경을 하지 않는다.
2. **판이 끝나면 `closed` 로 닫는다.** `closed` 원장은 `--status` · 기본 실행 · `--only` · `--reverify` 가 모두 no-op 이라, 다음 판의 변경(버전 올림 · 공유 파일 수정)이 지난 판의 증거를 강등하지 못한다. 미룬 게이트가 남으면 `closed` 가 거부되므로([이탈 경로](#이탈-경로)), 다음 판으로 넘길 게이트는 이 원장에 `ABANDON: <id> <다음 판으로 이월 — 사유>` 로 남기고 다음 판 원장에 새 게이트로 다시 쓴다.
3. **여러 판에 걸쳐 열려 있을 원장의 버전 CHECK 는 `>=` 로 쓴다.** 다음 버전이 올라간 뒤에도 닫히지 않을 원장에서 `version == "4.42.0"` · '최상단 CHANGELOG 절' 처럼 한 버전에 고정하면, 다음 버전이 올라오는 순간 `--reverify` 에서 떨어진다. '이 버전 이상' · '이 버전 절이 있다' 로 쓴다 — 버전을 올리지 않은 실수(4.44.0 그대로)는 `>=` 로도 잡힌다. ⛔ 예외: 판 하나만 담고 끝나면 `closed` 로 닫는 원장(규칙 1 · 2)의 릴리스 게이트는 그 판 버전을 환경변수로 받아 **등식**(`= "$V"`)으로 잰다 — 너무 높게 올린 버전도 잡고, 닫힌 뒤에는 규칙 2 가 다음 판의 강등을 막는다.

```markdown
- [ ] G9: 출하 버전이 4.45.0 이상이고 그 판의 CHANGELOG 절이 있다
  CHECK: python3 -c 'import json,sys;v=json.load(open(".claude-plugin/plugin.json"))["version"];sys.exit(0 if tuple(map(int,v.split(".")))>=(4,45,0) else 1)' && grep -q '^### v4\.45\.0 ' CHANGELOG.md && echo VERSION-OK
  EXPECT: VERSION-OK
```

## 승인 계약 (APPROVED_ORACLE_HASH)

`verify-gates` 판정을 반영한 뒤 `--finalize` 로 확정한다. 확정은 실행 게이트마다 `APPROVED_ORACLE_HASH` 를 찍고 헤더에 `APPROVED: yes` 를 남긴다.

도장 범위 — 이 표가 정본이다. 도장 안 필드가 하나라도 바뀌면 실행이 exit 3 으로 거부되고 `--status` 는 미충족이다(재승인 필요).

| 필드 | 도장 | 비고 |
|---|---|---|
| `CHECK` · `EXPECT` · `CWD` · `TIMEOUT` | ✅ | oracle 자체 |
| `CRITERION` · 제목 | ✅ | 무엇을 재는가 |
| `MANUAL` | 해시 필드 | 수동 게이트는 도장하지 않는다 — 문구는 `CRITERION_HASH` 가 묶는다 |
| `ENV` | 선언 시 | 이름 목록 |
| `SIDE_EFFECTS` | 선언 시 | 기준선 실행 여부(§ self-check 기준선 표) |
| `PIN` · `PIN_DIGEST` | 선언 시 | 경로 목록과 `--finalize` 가 기록한 내용 다이제스트 |
| `ONCE` | 선언 시 | `--reverify` 를 건너뛰는 선언(F-235) |
| `IMPL_ROOT:` 헤더 | 선언 시 | CHECK 가 도는 구현 트리(F-347) — 실행 때 환경의 비지 않은 `FZ_IMPL_ROOT` 가 이기는 것은 운영자의 명시 행위라 도장 밖이다 |
| `TOOLS` | ⛔ | 환경 전제 — 부재는 미판정 · 드리프트 |
| 환경(`SHELL` · `PATH`) | ⛔ | 증거 서명 쪽(아래 표) |
| `BASELINE:` 헤더 | ⛔ | 원장 헤더 — 전체 확정의 전제(기준선 대조)이지 게이트 도장이 아니다 |

**핀(`PIN: <경로>[, …]` · opt-in)** — 판정이 기대는 입력 파일(기대 표 · fixture)을 승인에 묶는다. 경로는 ROOT 기준 · 절대 · `${ENV 선언 변수}/…` 셋뿐이고 CHECK 에서 추론하지 않는다. `--finalize` 가 내용 다이제스트(부재 = absent)를 `PIN_DIGEST:` 로 쓰고 도장이 그 기록값을 묶는다. 실행 · `--reverify` 는 지금 내용이 기록과 다르면 exit 3, `--status` 는 미충족이다. ⛔ Stop 훅은 세션 export 를 못 물려받아 `${변수}/…` 핀을 다시 계산하지 못한다 — 그때는 `ENV:` 처럼 기록된 판정을 따르므로, 훅이 봐야 하는 핀은 ROOT 기준이나 절대 경로로 쓴다. 구현 대상 · 레지스트리 · 릴리스 선언 파일은 핀하지 않는다 — 구현이 바꾸는 파일을 묶으면 모든 Step 이 재승인을 요구한다.

⛔ **판 중 엔트리로 바뀌는 기대 표(F-401)** 는 표를 고친 뒤 그 게이트만 `--finalize --only <id>` 로 재도장한다(F-334) — 핀 기록과 그 게이트의 도장만 다시 쓰고, 다른 게이트의 바뀐 계약은 함께 재승인하지 않는다.

⛔ **환경(`SHELL`·`PATH`)은 도장에 넣지 않는다.** 승인 대상은 "무엇을 어떻게 재는가"이고 PATH 는 사람이 승인한 것이 아니다. 넣으면 fz-plan 이 세션 A 에서 찍고 fz-code 가 세션 B 에서 실행할 때 exit 3(차단)이 되고, 메시지는 "승인 후 oracle 이 바뀌었다"라며 원인을 잘못 지목한다. 별 세션인 것은 예외가 아니라 **설계된 흐름**이다(compact · 다음 날 · 다른 터미널 · direnv/nvm shim).

| 해시 | 무엇을 묶나 | 환경 |
|---|---|:---:|
| 승인 도장 | 승인한 oracle | ⛔ 제외 |
| 증거 서명 | 이 결과가 **어느 환경에서** 나왔나 | ✅ 포함 (단 **기록된** 값으로 재계산) |

⛔ **`CRITERION:` 을 원장에 남긴다.** VerifySpec 이 요구하는 필드인데 이전에는 command 게이트에서 버렸다. 그러면 승인받은 "무엇을 재는가"가 사라지고 `CHECK` 만 남아, CHECK 를 쉬운 것으로 바꿔도 대조할 원본이 없다. 실측(2026-08-25): 승인된 lint 실행을 `echo <기대문자열>` 로 바꿔도 PASS 였다.

⛔ **이 계약은 한 번도 발화하지 않았다.** 검사 코드는 3곳에 있었는데 **발급하는 곳이 없어** 필드가 원장에 들어가지 않았다. `verify-gates` 스키마가 실행 경로 0건이었던 것(011)과 같은 부류다 — 검사가 존재하는 것과 발화하는 것은 다르다.

| 상태 | 판정 |
|---|---|
| `APPROVED:` 헤더 없음 | draft — 경고만. 도장을 요구하면 순서가 뒤집힌다(Phase 2 평가자가 볼 CHECK 가 도장보다 먼저 있어야 한다) |
| `APPROVED: yes` + 전수 도장 | 확정본 — oracle 변경 시 exit 3 |
| `APPROVED: yes` + 일부 도장 | **exit 3** — 부분 도장은 무도장보다 위험하다. 안 찍힌 게이트는 CHECK 를 바꿔도 통과한다 |
| 확정 뒤 게이트를 더하거나 고침 | `--finalize --only <id,…>` — 지정한 게이트에만 도장. 다른 실행 게이트의 도장이 계약과 다르면 **거부**한다(F-334 — 전부 다시 찍는 우회가 남의 변경까지 재승인했다). 도장 뒤 기준선 `FZ_IMPL_ROOT=<기준 트리> --baseline-probe <원장> --only <id>`(그 행만 · F-964 — 전체 · `--only` 모두 원장 옆 잠금 안에서 앞 기록을 다시 읽어 병합하므로 같은 원장에 겹쳐 돌려도 재지 않은 행이 남는다). draft 에는 쓰지 않는다 |

**리뷰 뒤 기준 문장 대조**(F-568) — 리뷰가 틀렸다고 고친 옛 오라클 문구를 한 줄에 하나씩 파일로 두고 `--criterion-drift <파일> <원장>` 을 돌린다. CRITERION 에 그 문구가 남은 게이트를 `DRIFT <id>` 로 내고(읽기 전용 · 후보가 있으면 exit 1) 끝 줄 `CRITERION_DRIFT: <id,…>` 이 재도장 후보다. 기준 문장을 고친 뒤 그 게이트만 `--finalize --only` 로 재도장한다.

**실행 예산 NOTE** — 판정기는 이번 실행 대상 게이트의 TIMEOUT 합(그리고 `--budget` 중 작은 쪽)이 600초를 넘을 때만 `NOTE 예산 … > 600` 을 낸다(F-562). 기본 예산 바닥(960초)으로 판정하면 10초 게이트 하나짜리 원장에도 NOTE 가 떠 신호가 없었다.

## 관측 (FZ_GATES_TRACE)

`FZ_GATES_TRACE`가 파일 경로를 가리키면 호출마다 `{argv, cwd, exit, stamp}` 한 줄을 append한다.

⛔ **플래그가 아니라 환경변수인 이유.** 이 기록의 목적은 "스킬이 판정기를 **실제로 부르는가**"를 관측하는 것이다. 플래그로 만들면 SKILL.md의 호출 줄을 고쳐야 하고, 그러면 관측이 관측 대상(배선)에 의존해 순환한다.

기록 실패는 판정에 영향을 주지 않는다(`OSError` 무시). 관측 장치가 판정을 바꾸면 안 된다.

⛔ **이것이 확인해 주는 것과 아닌 것.** trace는 "명령이 불렸고 동작했다"를 보인다. "미래의 Lead가 그 산문 지시를 읽고 실행한다"는 보이지 못한다 — 배선 1~3은 여전히 SKILL.md 산문이고 건너뛰어도 신호가 없다. 그 재귀를 끊는 것은 4번(Stop hook)뿐이고, 그것은 사용자 설치다.

## 실행 사건 (gate-events.jsonl)

판정기는 운영 판정이 CHECK 를 실제로 돌릴 때마다 원장과 같은 폴더의 `gate-events.jsonl` 에 JSON 한 줄을 덧붙인다. `--finalize` 는 세지 않는 표지(`type: finalize` · 게이트 · 결과 칸 없음) 한 줄을 남긴다 — 종료 훅이 이 세션이 이어 쓴 원장을 남의 원장으로 빼지 않게 하는 세션 표지다 — 다른 세션의 확정 표지는 남의 원장 근거로 세지 않는다(F-890). 원장 본문은 건드리지 않는다 — 원장 꼴을 바꾸면 승인 도장 · 옛 판 파서 · 종료 훅이 함께 걸린다. 원장에는 시각이 없고(`STATE:` 는 값만 쓴다) 통과가 실패를 덮어쓰므로, 첫 시도 통과 · 재검증 강등 · 전이 시각은 원장만으로 잴 수 없다. `FZ_GATES_TRACE` 가 켤 때만 남는 호출 기록이라면 이것은 늘 남는 게이트 단위 기록이다.

| `type` | 언제 | 칸 |
|---|---|---|
| `check` | 기본 실행 · `--only` · `--reverify` 가 CHECK 를 돌린 뒤(원장 반영 뒤) | `gate` · `kind` · `result`(`PASS` · `FAIL` · `UNRUN`) · `contract` |
| `demote` | 그 판정에서 충족이던 게이트가 떨어졌을 때 — 짝 `check` 바로 뒤 · 같은 쓰기 | `gate` · `kind` · `contract` |
| `state` | `--set-state` 가 STATE 를 바꿨을 때 | `from` · `to` |

모든 줄에 `schema`(1) · `id`(사건 고유 ID) · `ledger`(원장 정규 경로의 sha256 앞 12자) · `at`(UTC 초)이 있다. 환경에 `CLAUDE_CODE_SESSION_ID` 가 있으면 `session` 이 붙고 없으면 키가 없다.

- `kind` 는 `step`(기본 실행 · `--only`) 또는 `reverify` 다. 판정기가 자기 실행 모드로 정한다 — 호출자가 넘기는 표지가 없다.
- `contract` 는 그 게이트의 `APPROVED_ORACLE_HASH` 다. 실행 전에 지금 계약과 대조를 마친 값이라 재승인(`--finalize --only`)하면 바뀐다. draft 원장에는 없다.
- `UNRUN` 은 CHECK 를 돌렸지만 출력에 셸 오류 흔적이 있어 원장을 고치지 않은 판정이다.
- `demote` 는 충족 → 미충족만이다. 이미 미충족인 게이트(강등 흔적 포함)가 다시 떨어진 것은 상태 변화가 아니라 `check` 한 줄뿐이다.
- 남기지 않는 것: `--status` · 도장으로 판정한 충족(`MET` · `ONCE` · `RELEASED`) · 건너뛴 게이트(`ABANDON` · `DEFER` · `BUDGET` · 도구 · 환경 변수 부재) · 측정 전 검토가 없어 CHECK 를 돌리지 않은 FAIL · 실행 함수를 함께 쓰는 `--baseline-probe` 와 그 진단 추적 · 거부되거나 이미 그 값인 전이.
- 포기는 사건이 아니다 — `ABANDON:` 줄은 판정기를 거치지 않고 원장에 붙으므로 포기 수는 원장의 현재 상태에서 센다.
- 경로 원문을 담지 않는다 — cwd · CHECK 출력 · 원장 경로는 줄에 없고 원장은 경로 해시로만 가리킨다.

⛔ **덧붙이기만 한다 — 읽고 고쳐 쓰지 않는다.** 같은 폴더의 원장 여럿 · 판정기 여럿이 함께 쓴다. 읽고 다시 쓰면 나중 쓰기가 앞 줄을 지운다(읽고 다시 쓰는 판으로 러너의 `concurrent-append` 를 네 번 돌리면 160줄 중 27~58줄이 사라졌다). `O_APPEND` 로 열고 게이트 하나의 줄을 `flock` 안에서 한 번에 쓴다. 원장처럼 `os.replace` 로 바꾸지 않으므로 잠금이 파일에 남는다(§ writeback CAS 범위의 lock 설계 문제가 여기는 없다). 같은 게이트의 정상 재시도는 서로 다른 사건이다 — 겹쳐 읽힌 줄의 중복 제거는 `id` 로 한다.

⛔ **기록 실패는 판정을 바꾸지 않는다.** 경고 한 줄(stderr)만 내고 판정 · 종료 코드 · 원장은 그대로다. 운영 판정은 원래 원장에 증거를 쓰므로 앞뒤 바이트 비교로는 이것을 잴 수 없다 — 회귀 러너 `tests/fixtures/gates/events/run.sh` 가 같은 원장 경로 · 같은 조작을 기록 함수만 비운 판정기 · 그대로인 판정기 · 기록이 실패하는 판정기로 돌려 원장 바이트 · 승인 도장 · 종료 코드 · stdout 이 같은지 본다(`ledger-same-as-uninstrumented`). 러너의 나머지 장면은 첫 시도 통과 · 실패 뒤 통과 · 강등 · 재검증 표지 · 계약 개정 · 사건 ID 유일 · 세션 표지 · 동시 기록 · 기준선과 읽기 제외 · 경로 미노출을 재생한다.

## 참조 스킬

| 스킬 | 참조 이유 |
|------|----------|
| /fz-plan | Phase 1 draft 생성 · Phase 2 게이트별 판정 · Phase 3 확정 (배선 1) |
| /fz-code | 절차 6.4에서 Step 게이트 실행 + STATE 전진 (배선 2) |
| /fz-review | Phase 5.5에서 `--reverify` 강등 + guardian 4축 (배선 3) |
| /fz-gpt | `verify-gates`(architect, plan 시점 — `verify`에 **추가**) · `validate`(guardian, 변경 후) — `schemas/gpt_gate_verdict_schema.json` |
| modules/context-artifacts.md | WORK_DIR 결정 — 원장 경로의 전제 |
| modules/governance.md | 이탈 경로 2종 (`ABANDON:` · `FZ_GATES_OFF`) |

## 설계 원칙

1. **협상 불가능성** — "Gate 통과"는 문장이고 exit 1은 사실이다. 모델은 산문 게이트와 협상할 수 있지만 프로세스 exit code와는 못 한다.

2. **신설이 아니라 승격** — `verify`는 이미 `workflows/plan-collaborative.js` PlanSchema의 required 필드이고 fz-code stepSpec으로 전달된다. 본 모듈은 그 자유 서술 문자열에 형식을 줄 뿐이다.

3. **정규식 미지원** — 파멸적 백트래킹은 체커 자신의 이벤트 루프를 막고 Python `re`에는 타임아웃이 없다. 원장을 fz가 생성하므로 정규식이 필요 없고, 지원하지 않으면 그 실패 유형이 통째로 사라진다.

4. **oracle 무결성** — `APPROVED_ORACLE_HASH`가 승인 시점의 oracle(§ 승인 계약의 도장 범위 표)을 묶는다 — 실행 환경(shell · PATH)은 묶지 않는다. 실행 *사이에* `CHECK:`를 더 쉬운 명령으로 바꾸면 재승인이 필요하다. 없으면 **모델이 자기 게이트를 완화하는 경로**가 열린다.

5. **게이트가 게이트를 검증한다** — BATCH shard 재검증처럼 반복되는 절차는 절차로 두지 않고 게이트로 만든다. 절차는 건너뛸 수 있고 건너뛴 것을 아무도 모르지만, 게이트는 건너뛰면 미충족으로 남는다.

6. **범위 밖 실패는 못 잡는다** — 게이트 원장은 **잘못된 전제 위에서도 전부 초록으로 통과한다.** "실측 대상이 틀린 것" 교훈이 그 축이며, 본 모듈은 그것을 방어하지 않는다.
