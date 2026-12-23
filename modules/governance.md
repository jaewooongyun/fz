# 거버넌스 프레임워크 (Governance)

> fz-* 생태계의 변경 통제, 품질 게이트, 긴급 정지 정책. (last audited: 2026-12-23 — 이 날짜 태그 줄만)

## 목차

- [참조 스킬](#참조-스킬)
- [Kill-Switch](#kill-switch)
- [자율 모드 (S18)](#자율-모드-s18)
- [적용 경로 (D2)](#적용-경로-d2)
- [팀 스킬 위임](#팀-스킬-위임)
- [Hook 최소 강제 권고](#hook-최소-강제-권고)
- [/fz 본문 운반 비용](#fz-본문-운반-비용)
- [변경 통제](#변경-통제)
- [품질 게이트](#품질-게이트)
- [Truth-of-Source 정책](#truth-of-source-정책)
- [모듈 분리 기준](#모듈-분리-기준)
- [설계 원칙](#설계-원칙)

---

## 참조 스킬

| 스킬 | 참조 이유 |
|------|----------|
| /fz | kill-switch 판단 |
| /fz-manage | 거버넌스 프레임워크 전체 참조 |

## Kill-Switch

파이프라인 실행 중 긴급 정지가 필요한 상황에서의 행동 규칙.

### 게이트 원장 이탈 (`modules/gates.md`)

완료 게이트가 활성인 상태에서 정당하게 빠져나오는 경로는 **둘뿐이고 둘 다 흔적이 남는다.**

| 경로 | 범위 | 흔적 |
|------|------|------|
| `ABANDON: <id> <비어 있지 않은 이유>` | 게이트 1개 | 원장에 보존 + 최종 보고에 표면화 |
| `FZ_GATES_OFF=1` | 세션 전체 | 환경변수 (⛔ 원장의 `STATE:`는 불변 — 세션 bypass가 후속 세션까지 지속되면 안 된다) |

⛔ **진행 없는 블록 N회 후 자동 해제를 두지 않는다.** 그것은 판정 fail-open이며 위 두 경로 밖의 세 번째 우회로다. 우회는 사용자의 명시적 행위여야 한다.

### 긴급 정지 조건

| 조건 | 판단 기준 | 행동 |
|------|----------|------|
| 무한 루프 감지 | 동일 Gate 3회 연속 실패 | LOOP 에스컬레이션 래더 L4 → 사용자 에스컬레이션 |
| 팀 교착 | 에이전트 간 3라운드 내 합의 불가 | Lead가 최종 판단 or 사용자 에스컬레이션 |
| 리소스 초과 | 에이전트 5개 이상 동시 실행 | 추가 스폰 차단 + 기존 작업 완료 대기 |
| 모델 비용 상한 초과 | fable 에이전트 동시 2개 이상 (Lead 세션 제외) 또는 opus 에이전트 동시 4개 이상 | 추가 스폰 차단 |
| 의도 이탈 | 실행 결과가 원래 요청과 무관 | 파이프라인 중단 + 사용자 확인 |

> 모델 비용 상한 근거: **정본 = `guides/model-guide.md` §5** — 동시 상한 수치(opus ≤3 · fable 1 · 총 ≤4)와 그 근거를 모두 그곳에서 읽는다. 값을 여기 복사하지 않는다.
> **rate-limit 폴백 계약**: 병렬 opus 스폰이 상한 미달로 실패/429 시 순차화 재시도 1회 → 재실패 시 `mode:'fallback'` 반환. 구현은 workflows 코드(plan-collaborative stage2 · peer-review stage1의 병렬 블록).
> **사용량 한도**: 조건(`guides/skill-authoring.md` §12 resume 계약)이 맞으면 run 이 멈췄다가 스스로 이어진다. 아니면 그 에이전트가 실패하니 한도가 풀린 뒤 재개한다. `Large workflow` 경고는 알림이다. 모델 · effort · 에이전트 종류 · 도구 · 스키마 · 작업 폴더가 같은 워커는 앞 워커의 프롬프트 캐시를 읽는다 [verified: https://code.claude.com/docs/en/workflows 2026-12-23].

### ⛔ 사각지대 — advisor 도구는 위 상한이 **전혀 보지 못한다**

**advisor 는 폐기 예정이다 — 종료 날짜의 정본은 이 표다** [verified: https://code.claude.com/docs/en/advisor · https://code.claude.com/docs/en/env-vars 2026-12-23].

| 계정 | 꺼지는 날(UTC) |
|---|---|
| Claude 구독 · Anthropic Console | 2027-01-05 |
| AWS Marketplace 로 청구되는 Enterprise 조직 | 2027-01-20 |
| Claude Platform on AWS · Claude Models on Google Cloud(Anthropic 관리) | 2027-01-20 (v2.1.353+ · 그 아래 판은 직접 끈다) |

공식 대안은 `/model` 로 고른 강한 모델 하나다. 종료 뒤에도 쓰려면 셸이나 사용자 설정에 `CLAUDE_CODE_ENABLE_DEPRECATED_ADVISOR=1` 을 두고 재시작한다(v2.1.353+ · 프로젝트와 로컬 설정은 무시). 아래 규칙과 억제 문구 검사를 종료 뒤에도 남길지는 소유자가 정한다(이 변수를 켜면 필요하다).

`advisorModel`이 설정된 세션에서 advisor는 **스폰된 에이전트가 아니라 서버사이드 tool call**이다. 따라서 이 문서의 모든 상한 밖에 있다.

| 방어선 | advisor를 보는가 | 이유 |
|--------|-----------------|------|
| 위 kill-switch (에이전트 5+ 동시 · opus 4+ 동시) | ❌ | 에이전트가 아니라 tool call |
| `scripts/lint-model-explicit.sh` · Workflow 런타임 캡(동시 16·총 1000) | ❌ | 대상 아님 |
| **트랜스크립트 계측** (`usage.iterations[]`) | ✅ | 호출은 `server_tool_use`(name=advisor) 블록, 사용량은 **usage.iterations[].advisor_message 로 잰다(2026-12 실측)** — `type` 이 `advisor_message` 인 항목(`usage.server_tool_use` 집계에는 없다) |
| `/usage` (대화형) | ✅ | 사람이 보는 관측 경로 |

⛔ **따라서 `opus 동시 ≤3` 비용 envelope은 advisor 지출을 전혀 bound하지 않는다.** 워커 3개가 각자 advisor를 호출할 수 있고, 공식 문서상 *"There is no setting to cap or force advisor calls"* 이며 *"the advisor model's own read of the conversation is **not cached**"* 다. 사후 추적은 `/usage` 와 대화록 계측(운용 규칙 5)으로 한다.

**운용 규칙**
1. advisor 사용량을 **늘리려는 변경 전**에는 `/usage`로 baseline을 먼저 기록한다 (`/usage` 값은 사후 복원 불가).
2. ad-hoc Workflow 프로브 등 일회성 실행은 advisor 호출을 유도하는 지시를 넣지 않는다 — 상한이 보지 못하는 지출이 된다.
3. ⚠️ 격리 워커의 advisor는 **워커 자신의 컨텍스트만** 읽는다(메인 세션 트랜스크립트 아님) → 회당 비용은 메인 세션보다 작다. 리스크는 회당 비용이 아니라 **상한 없는 호출 수**다.
4. 끄려면 `advisorModel` **unset** 또는 `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1`.
5. 워크플로 실행 뒤 `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --wf <runId>` 의 advisor 카운트와 `advisor_stalled` 를 확인하고, **advisor > 0 이거나 advisor_stalled > 0 이면 결과 보고에 적는다**(advisor 열은 결과가 온 호출만 세어 스톨 run 을 0 으로 읽는다). 워커 쪽을 끄는 네이티브 수단은 없다 — 공식: *"Subagents inherit the configured advisor and apply the same pairing check against their own model"*(code.claude.com/docs/en/advisor, 2026-09-22 대조). `advisorModel: "fable"` 이면 opus·sonnet 워커가 페어링을 통과해 상속하므로, 억제는 "advisor 도 호출하지 않는다" 문구뿐이다 — 각 워크플로 `OVERRIDE` 상수 · `guides/skill-authoring.md` §12 OVERRIDE 표준 · (2026-12 부터) Lead 가 직접 띄우는 에이전트 정의에 있고, `scripts/check_wf_advisor_ban.py` 는 세 곳의 문구 **누락**만 막는다. 효과 관측(2026-09-25, `fz_wf_metrics.py` 로 워크플로 125회 전수): 워크플로 `OVERRIDE` 문구가 실린 실행 20회·워커 87개 → advisor **0회** / 문구 없는 실행 102회(워커 기록 없는 3회는 측정 불가로 제외)·워커 519개 → advisor 403회(64회 실행, 63%). 비교한 것은 호출 수뿐이다 — 완료 시간·결과 품질은 비교하지 않았다. ⚠️ 무작위 대조가 아니다 — 워크플로 종류·advisor 설정 시점이 섞여 있다. 문구 실린 실행에서 advisor 가 다시 보이면 이 규칙의 보고 대상이다. 사용자가 settings 에 SubagentStart 훅을 두면 그 additionalContext 로 같은 지시를 하위 에이전트 전체(Workflow 워커 포함)에 실을 수 있다 — 플러그인은 이 훅을 설치하지 않고, 문맥 주입이지 호출 차단이 아니다(2026-12-19 실측: 주입받은 워커 4개 advisor 0).

### Kill-Switch 실행 절차

1. 조건 감지 → 현재 Step 완료 대기 (진행 중 작업 보호)
2. **Workflow 모드**: 실행 중 스크립트에는 Lead 가 지시를 보낼 채널이 없다(1-shot 스테이지) → **현재 스테이지 완주를 기다리고 반환값을 받은 뒤 다음 invoke를 하지 않는다**. 강제 종료는 Lead 의 `TaskStop` 이나 사용자의 `/workflows` 키 `x` 로 한다 — run 에 포커스를 두고 누른다(에이전트에 두면 그 하나만 멈춘다). 끝난 결과는 대체로 남는다. 작업 패널에 남은 run 은 다시 중지한다 [verified: https://code.claude.com/docs/en/workflows · https://code.claude.com/docs/en/tools-reference 2026-12-23]
3. 사용자에게 상황 보고 + 선택지 제시 (재시도/스킵/중단)
4. 중단 선택 시: **부분 산출물 보존**(티켓 폴더 기록 확인) + 다음 invoke 차단. 정리할 팀 리소스는 없다 — Workflow는 종료 핸드셰이크가 없고 자동 정리된다
   > ✅ **폴백 분기 확정 (2026-08-09)**: 중단이 아니라 *복구*를 시도할 때는 `guides/skill-authoring.md` §12 **실패 복구 사다리**(L1 분할 → L2 입력 수정 → L3 `resume` → L4 사용자 에스컬레이션)를 따른다. Kill-Switch는 **L4에서 사용자가 "중단"을 선택한 경우**의 절차다

## 자율 모드 (S18)

`FZ_AUTONOMY` 로 세션 모드를 받는다. 판정기는 `scripts/autonomy_decide.py` 다.

⛔ **플래그가 아니라 환경변수인 이유**: 모드는 **워커까지 전파돼야** 한다. 플래그는 `/fz` 호출 1회에만 붙고 하위 실행에 전달되지 않는다. kill-switch(`FZ_GATES_OFF`)가 이미 같은 이유로 환경변수다.

| 축 | 값 | 이유 |
|---|---|---|
| 아는 값 | `autonomous` · `interactive` | 그 외는 전부 미지로 다룬다 |
| 기본값(미설정·빈 값) | **`interactive`** | ⛔ 자율이 기본이면 **설정 누락이 승인을 없앤다** |
| 미지 값 | **묻는다** (fail-closed) | ⛔ 오타 하나가 승인을 없애지 않도록 |
| 전파 | 세션 전체 · 워커 상속 | 원장 `STATE:` 는 건드리지 않는다 (kill-switch 와 동일) |

판정은 세 값이다 — `PROCEED`(자동 진행) · `ASK`(묻는다) · `BLOCK`(모드 무관 차단).

⛔ **자율 모드가 금지 행동을 풀지 않는다.** `commit`·`push`·`external_send`·`delete`·`pr_create`·`pr_edit` 는 모드와 무관하게 `BLOCK` 이다 — 이름으로 고른 집합이 아니라 **되돌리는 비용**으로 고른 집합이다. 외부로 나간 것과 지운 것은 돌아오지 않는다.
  자율 버그 수정 run 이 커밋 0개로 끝나는 것은 결함이 아니라 이 규칙의 결과다 — 사용자 규칙 "명시 요청 없이 커밋 금지"와 맞춘 유지 결정이다(F-488).

⛔ *"자율이면 진행"* 만으로는 판정이 안 된다. 자율은 **범위 내 + 가역**까지만이다. 범위 밖이거나 비가역이면 자율에서도 묻는다 — 원래 요청 범위 안인지, 기존 승인과 충돌하는지는 모드가 답해주지 않는다.

복합 작업은 **가장 보수적인 판정이 이긴다**(`BLOCK` > `ASK` > `PROCEED`). 평균도 다수결도 아니다 — 한 부분이 금지면 묶음 전체가 금지다.

### 적용 경로 (D2)

⛔ **정책은 선언만으로 적용되지 않는다.** 실측(2026-09-22): `FZ_AUTONOMY` 보유 파일 **2개**(이 문서 + 판정기)이고 스킬·워크플로 **0건**이었다. 같은 성격의 kill-switch(`FZ_GATES_OFF`)는 **7파일**에 배선돼 있다 — 그 차이가 *적용되는 정책*과 *적어둔 정책*의 차이다.

| 진입 경로 | 적용 지점 | 상태 |
|---|---|---|
| `/fz` 오케스트레이터 | **Phase 4** 사용자 확인 — 모드를 먼저 판정하고, 범위 내 가역만 자동 진행 | **배선됨** |
| 개별 스킬 직접 진입 (`/fz-review` 등) | 각 스킬의 승인 지점 | ⛔ **미배선** — 아래 참조 (예외: 바로 아래 GPT 모델·effort 질문 행) |
| GPT 모델·effort 질문 (`/fz` Phase 4 · 개별 스킬의 첫 GPT 호출 직전) | `/fz` Phase 4 는 `scripts/gpt-choice.sh get` · 개별 스킬은 단계 직전 `gpt-choice.sh decide`(`ask` 면 묻고 `set` 뒤 다시 decide — `modules/gpt-strategy.md` § 단계 실행 판정). 두 길 모두 `get` 판독(`scripts/autonomy_decide.py` 판정 — 선택이 없고 자율이면 exit 4 로 묻지 않고 config · 선택이 있으면 모드와 무관하게 적용 · 대화 모드에서 GPT 를 켠 이전 선택(`.last`)이 있고 그 모델이 지금 목록에 있으면 묻지 않고 이어 쓴다 · off 는 그 세션에만) | **배선됨** — 사용자 지목 지점(2026-09-30) |
| 모드 게이트 (무거운 경로 light · full — `/fz-plan` · `/fz-review` · `/fz-peer-review` · `/fz-code` · `/fz-fix` · `/fz-discover`) | 각 스킬의 Workflow 기동 직전 — `modules/mode-gate.md` § 언제 묻나(추천 full 일 때만 묻는다 — 질문 전 `scripts/autonomy_decide.py --action mode_select --in-scope --reversible` · 자율 · 질문 불가면 light 로 진행하고 추천 full 을 기록에 보존) | **배선됨** — 사용자 지목 지점(2026-10-19 · 2026-11-12 full 만 질문) |
| 워커 실행 (Workflow agent) | `agent()` OVERRIDE 프롬프트 | ⛔ **미배선** — 환경변수는 모델 호출에 전달되지 않는다. 주입이 필요하다 |

⛔ **개별 스킬 경로의 배선은 열려 있다.** 승인 지점을 세려면 `AskUserQuestion` 호출부를 분류해야 하는데, 실측 **90건/31파일** 중 키워드 분류로 판정된 것이 37건뿐이다(unknown 42 · 복합 11). ⇒ 분류는 **기계로 닫히지 않는다**. 사람이 지점을 지목하기 전에는 이 경로를 자동 적용 대상으로 선언하지 않는다 — 잘못 적용하면 승인이 사라진다.

⛔ **워커 경로는 환경변수로 닿지 않는다.** `agent()` 는 모델 호출이고 프로세스가 아니다. 적용하려면 8개 워크플로의 OVERRIDE 블록에 모드를 실어야 하며, 그 전까지 워커는 **대화형으로 취급**한다(기본값이 그렇다 — fail-closed).

⚠️ **강제 지점의 한계**: 이 판정기는 도구 호출을 **가로채지 못한다**. fz 본체에는 PreToolUse 표면이 없다(`scripts/setup-hooks.sh` 는 git 훅만 등록한다) — 본체의 강제는 절차적이고, Lead 가 금지 행동 전에 판정기를 부르는 규율에 의존한다. 기계 강제는 선택형 하위 플러그인 `mods/fz-guard` 가 맡는다(설치한 머신에서만). Phase 4 승인(P4) · 메모리에만 쓴 fz 교훈(FR — `FZ_FINDINGS_ROOT` 를 준 머신만) · GPT 리뷰 없는 fz-review 턴과 옛 모델 호칭 쓰기(GP — Stop 1회 · 쓰기 deny)를 막고 fz 세션의 ad-hoc Agent(AG)는 경고만 내며, 자율 모드 판정은 이 판정기와 같은 입력(`FZ_AUTONOMY` — CLI 프로세스 env)을 읽는다. 판정할 수 없으면 경고만 낸다(fail-open · `mods/fz-guard/CLAUDE.md`). commit · push 차단은 fz-guard 범위 밖이다.

## 팀 스킬 위임

> 이 절이 정본이다 — `fz-commit` · `fz-pr` 은 여기를 가리킨다(F-486 · 트래커 규칙은 `fz-peer-review` 도).

- 프로젝트 CLAUDE.md 가 커밋 · PR 스킬을 선언하면(스킬 경로나 이름 — **절 제목과 무관**) 그 스킬의 절차 전체로 위임한다. `## Git Workflow` 같은 특정 제목에 묶지 않는다 — 실제 프로젝트는 다른 제목 아래 선언한다.
- 선언이 없으면 fz-commit 은 Conventional Commits 형식으로, fz-pr 은 `gh pr create` 로 진행한다.
- 프로젝트 CLAUDE.md 가 트래커(티켓 시스템)의 MCP 서버를 선언하면(**절 제목과 무관**) 티켓 조회는 그 서버가 연결돼 있을 때 그 도구로 한다. 선언이 없거나 연결돼 있지 않으면 티켓 ID · 제목 · 설명을 인자나 수동 입력으로 받는다. ⛔ 어떤 fz 스킬도 트래커 서버의 도구를 `allowed-tools` 로 사전 승인하지 않는다 — 공개 플러그인을 한 환경의 서버 이름에 묶지 않으려는 것이고, 호출은 보통의 권한 프롬프트를 거친다. PR 생성 뒤 티켓 상태 전환은 프로젝트 규칙이 요구할 때만 하고, 이것도 사전 승인 없이 한다.
- 어느 경우든 commit · push · PR 생성은 사용자가 그 턴에 요청했을 때만 한다 — 위 § 자율 모드의 BLOCK 집합이다. 위임은 형식과 절차를 정할 뿐 이 조건을 풀지 않는다.
- ⛔ 푸시된 커밋을 다시 쓰는 일(`reset` · force push)은 위임이나 커밋 요청과 **따로** 승인받고, 이력에서 사라지는 커밋을 먼저 알린다. '테스트 · 해보려고 · 확인해보고' 지시로 고친 것은 워킹 트리에만 두고 커밋하지 않는다(F-264 — 코드 방향 지시를 커밋 · force push 승인으로 읽어 실험 이력을 지웠다).

## Hook 최소 강제 권고

사용자 환경 `settings.json`에 빌드 검증 Hook 설정을 권장한다. "빼먹을 수 없는" 최소 게이트:
- PostToolUse(Write/Edit) → `xcodebuild build` 자동 트리거
- PreToolUse(Bash: git push) → 커밋 전 검증 확인
> Hook은 fz 파일 밖이므로 "권고"로만 제시. 참고: Carlini "환경 설계 > 직접 감독"

> **결정론적 안전 강제 원칙** (서베이 안전 테마, 2026-07 추가 — fz 트리거 ID T8과 무관): 거버넌스 제약(누가 인가·무엇이 제한·누구 지시 우선)은 결정론적 런타임 변수이므로 LLM 에만 맡기기보다 실행 훅으로 강제하는 편이 가장 낫다 — 다중 사용자 에이전트 연구 Harness-MU [arxiv preprint, 2026-06: 2606.21856v2 — 초록 대조 2026-12-23]. fz 고유 ⛔ 규칙(git 사용자 관리·팀 스킬 필수 등)은 현재 프롬프트 soft-enforcement에 의존한다. 신뢰성-필수 제약의 결정론적 훅 승격은 `settings.json` 소유자(사용자) 결정 사항이며, 훅 템플릿은 `examples/hooks.json.example` 참조. ⛔ Claude는 훅 설치·설정 변경을 명시 합의 없이 지시·실행하지 않는다(팀 공유 영역 규율).

## /fz 본문 운반 비용

`/fz` 본문(한 벌 약 1.3만 토큰)은 compact 뒤 앞 5,000 토큰만 다시 실린다(스킬 합계 25,000 토큰까지 · 최근 호출부터라 오래된 것은 빠질 수 있다). 같은 구간에서 인자를 바꿔 다시 부르면 한 벌이 겹쳐 실린다 [verified: https://code.claude.com/docs/en/skills 2026-12-23]. 30일 대화록(2026-12)에서 `/fz` 본문 첫 주입 211회 중 154회(73%)가 겹친 것이었다. 부르는 쪽은 거의 사용자다(최근 30일 `/fz` 호출 전체: 사용자 슬래시 376 · 모델 Skill 호출 11) — Skill 도구 훅이 닿는 몫은 작다. ⛔ Skill 재호출 거부 훅은 두지 않는다 — 거부된 호출에는 PostToolUse 가 오지 않아 fz-guard 의 Phase 4 창이 열리지 않고, compact 로 본문이 잘린 뒤에도 거부해 규칙을 잃는다. 사용자 슬래시를 막으면 그 메시지의 요청이 함께 사라진다. 하위 스킬은 지금처럼 Read 로 읽는다(`skills/fz/SKILL.md` § 5.1) — Skill 로 부른 본문은 compact 때 최근 호출부터 다시 실려 예산을 쓴다.

## 변경 통제

### 변경 영향 등급

| 등급 | 대상 | 예시 | 검증 |
|------|------|------|------|
| L1 (경미) | 단일 스킬 본문 | 오타 수정, 문구 개선 | 자체 검증 |
| L2 (중간) | YAML frontmatter, 에이전트 | description 변경, 도구 추가 | `/fz-skill eval` |
| L3 (중대) | 공유 모듈, 가이드, 템플릿 | gates.md 규칙 변경 | `/fz-manage check` + 영향 스킬 확인 |

### L3 변경 시 필수 절차

1. 영향 범위 분석: `Grep("{모듈명}", "./")` → 참조 파일 목록
2. 변경 전 상태 기록 (티켓 폴더(WORK_DIR) 활성 시)
3. 변경 실행
4. `/fz-manage check` → 전체 건강 체크
5. 영향받는 스킬 개별 확인

## 품질 게이트

### 스킬 최소 기준

| 항목 | 기준 | 근거 |
|------|------|------|
| YAML 필수 필드 (**정본** — 2층) | **L1 fz 정책**(최상위): `name` · `description` · `user-invocable` · `allowed-tools` / **L2 fz 정책**(`metadata:` 하위): `metadata.provides` · `metadata.needs` | L1은 Progressive Disclosure L1, L2는 `/fz` 동적 파이프라인(`skills/fz/SKILL.md` §3.2)이 실제 소비. 공식 사양에서는 모두 선택이고 `description` 만 권장이다 [verified: https://code.claude.com/docs/en/skills 2026-12-23]. `allowed-tools` 는 스킬을 부른 턴에만 유효한 사전 승인이고 사용자가 다음 메시지를 보내면 풀린다. 도구를 막는 제한이 아니며 제한은 `disallowed-tools` 다. fz 는 이 사전 승인을 정책으로 필수로 둔다 — 없으면(다른 허용 규칙도 없을 때) Workflow · Bash 준비 단계가 권한을 묻고, `-p` 실행 · `dontAsk` 모드에서는 거부된다 |
| Description 4요소 | what + when + when-not + 한영키워드 | 트리거 정확도 |
| 크기 제한 | ≤500줄 | Progressive Disclosure L2 |
| Boundaries | Will/Will Not + 대안 | 범위 명확화 |
| 에러 대응 | 테이블 존재 | 자율 복구 |

### Utility 스킬 예외

Query/Utility 스킬(fz-commit, fz-pr, fz-new-file 등)은 Phase/Gate/Few-shot 면제.
단, Description 4요소와 Boundaries는 필수.

### Agent-Payload 스킬 범주 (2026-08-09 신설)

**정의**: `user-invocable: false` + 에이전트 frontmatter `skills:` 로 **사전주입**되는 스킬. 현재 `arch-critic`(review-arch) · `code-auditor`(review-quality).

⛔ **면제가 아니라 대체 게이트다.** 이 스킬은 사용자가 선택하지 않으므로(선택 시점에 description·Boundaries가 노출되지 않는다) Utility 예외와 성격이 다르다. 범주가 없어 두 스킬이 6개 게이트를 **영구 미충족**했고, 2026-06-28 감사의 T9c(에러 대응표)가 1년 가까이 미해결로 남은 근본 원인이다.

| 항목 | 판정 |
|---|---|
| Phase · Gate · 에러 대응표 · 테스트 케이스 · description when-not · 한영 키워드 | **면제** — 선택 시점에 노출되지 않는다 |
| **(a) 관점 커버리지** | 선언한 관점 수 = 본문 관점 섹션 수 |
| **(b) 출력 필드 정합** | ⛔ **소비 스키마 집합 전체**와 정합. 단수 아님 — `arch-critic`은 `review-live.js`(`ReviewFindingsSchema.detail`) + `peer-review.js`(`PeerReviewSchema.description`) **2 계약**을 동시 지원한다 |
| **(c) 사전주입 실재** | 대상 에이전트 frontmatter `skills:` 에 실제 선언 |

- (a)(c)는 binary → `scripts/lint_contracts.py` 후속 항목
- ⚠️ **(b)는 OQ9(리뷰 이슈 3중 계약) 미해소 시 기준 확정 불가** → 그때까지 **관찰 기록**, 게이트는 (a)(c)만

> 근거: 2026-08-09 플러그인 자기 감사 F-6·F-17 (⛔ 개인 아티팩트 경로는 팀 코드에 남기지 않는다 — pre-commit 훅이 차단)

## Truth-of-Source 정책

생태계 내 동일 정보가 여러 파일에 존재할 때의 우선순위:

| 정보 | Truth-of-Source | 동기화 대상 |
|------|----------------|------------|
| **팀 구성 (에이전트 목록)** | **`workflows/*.js`의 `agentType` 인자** — ⛔ 단서: `workflows/swarm.js` 만 고정하지 않고 args 로 받는다(스크립트 `READ_ONLY_AGENTS` 안만 · 밖이면 콜 0 fallback — 그 호출의 팀 구성 정본은 그 목록과 args) | team-registry.md — ⛔ 스킬 YAML `team-agents`는 **2026-08-09 제거**(런타임 효과 0이었다) |
| **모델 배정** | **`workflows/*.js`의 `opts.model`** | agents/*.md(기본값 표기만), team-registry.md `promoted` 열. 감시 = `scripts/lint-model-explicit.sh` · ⛔ 스킬 YAML `model-strategy`는 **제거** |
| **opus 동시 상한** | **`guides/model-guide.md` §5** | governance.md kill-switch 행, agent-team-guide.md, skill-authoring.md §12 |
| **YAML 필수 필드** | **본 문서 § 스킬 최소 기준** (L1 fz 정책 4 + L2 fz 정책 2) | fz-manage check #1, skill-troubleshooting.md #1, templates/skill-template.md |
| 에이전트 도구 | 에이전트 YAML `tools` | 본문 설명 |
| 파이프라인 정의 | modules/pipelines.md | fz SKILL.md 인라인 |
| **light · full 추천 임계** | **`scripts/mode_gate.py` 상수** | modules/mode-gate.md(계약만 — 숫자 없음) · 스킬 모드 게이트 줄. 감시 = `scripts/check_single_source.py` |
| 모드 게이트 계약 · 신호어 목록 | `modules/mode-gate.md` | fz SKILL.md Phase 1 `simplified_keywords` · lead-action-default.md 40차 · 스킬 light 절 |
| 평가 기준 | guides/skill-testing.md | fz-skill eval, fz-manage benchmark |

동기화 불일치 발견 시: truth-of-source를 기준으로 나머지를 수정.

## 모듈 분리 기준

스킬/모듈이 아래 조건을 만족하면 분리를 검토한다.

| 기준 | 임계값 | 분리 방법 |
|------|--------|----------|
| 크기 | 500줄 초과 | 겹치거나 낡은 문장부터 지우고, 그래도 넘으면 독립 주제를 `modules/`로 추출 |
| 참조 빈도 | 3개+ 스킬에서 참조 | 공유 모듈로 승격 |
| 주제 독립성 | 스킬 본문과 다른 관심사 | 별도 모듈로 분리 |

### 분리 우선순위

1. **크기 초과 + 참조 빈도 높음** → 즉시 분리 (가장 높은 ROI)
2. **크기 초과 + 참조 빈도 낮음** → 스킬 내 섹션 축소 우선 시도
3. **크기 미초과 + 참조 빈도 높음** → 공유 모듈로 승격 검토
4. **크기 미초과 + 참조 빈도 낮음** → 현상 유지

## 설계 원칙

- Progressive Disclosure Level 3 (거버넌스 판단 시에만 로드)
- 500줄 이하 유지
