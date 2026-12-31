# 다른 눈 — 만들지 않은 쪽이 한 번 본다

> 계획 · 코드를 만든 뒤 누가 몇 번 보는지, 지적을 어떻게 닫는지, 그 실행을 어떻게 기록하는지의 정본이다. 눈의 수는 `scripts/mode_gate.py eyes` 가 정한다 — 문서에 판정 규칙을 다시 쓰지 않는다.

> **Sources (last audited: 2026-12-24):** code.claude.com/docs/en/env-vars · platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices(새 컨텍스트 검증자)

## 목차

- [흐름](#흐름)
- [몇 명이 보나](#몇-명이-보나)
- [브리프](#브리프)
- [지적 닫기](#지적-닫기)
- [깊은 실행](#깊은-실행)
- [기록](#기록)
- [effort](#effort)
- [사용자 결정](#사용자-결정)

## 흐름

1. 만드는 일은 Lead 가 끝까지 한다. 워커에게 나누지 않는다 — 사용자가 생산을 워커에 맡기라고 정했으면 그 지시가 먼저다(F-623)
2. 다 만들면 **만들지 않은 쪽이 한 번** 본다 — GPT 를 켰으면 GPT, 못 쓰면 새 컨텍스트 Claude 다(§ 누가 보나). 둘을 겹쳐 부르지 않는다
3. 코드가 새 타입 · 공개 표면 · 모듈 경계 · 동시성을 바꾸면 **구조 눈**을 하나 더, 2 와 동시에 띄운다
4. 지적마다 [닫는다](#지적-닫기)
5. 고친 줄만 한 번 더 본다 — 시험 · 문서만 바뀌었으면 다시 부르지 않는다. 새 Claude 의 재확인은 한 번이고, GPT 재확인은 정문이 exit 19 로 거부할 때까지다(정본: `modules/cross-validation.md` § 재검증 라운드 상한). 거부되면 다시 부르지 않고, 남은 지적은 미해결로 보고한다

이 흐름은 크기와 무관하게 같다. 작업이 크면 눈을 늘리지 않고 Step 을 나눈다. `light` · `full` · `--solo` · `--team`[옛 이름] 은 없어진 인자다 — 받으면 "없어진 인자 — 같은 방식으로 진행" 한 줄을 알리고 그대로 간다. `--no-gpt-independent` 도 없어진 인자다 — GPT 독립 첫 패스를 그대로 하고, GPT 를 끄려면 `gpt-choice.sh set --model off` 라고 함께 알린다.

⛔ 눈을 줄여도 검증은 줄이지 않는다 — 빌드 · 시험 · 원장 게이트, Coverage · Negative-Result · External Feedback Gate 는 늘 그대로다.

## 몇 명이 보나

fz-review · fz-code · fz-fix 가 같은 명령을 쓴다. 저장 없는 세션은 `{WORK_DIR}/review` 자리에 임시 폴더(`mktemp -d`)를 쓴다.

```bash
S="${FZ_PLUGIN_ROOT}/scripts"
# 첫 검토 — 커밋 범위를 보면 --end {끝 커밋} 을 더한다
python3 "$S/check_review_diff.py" --write --repo {GIT_ROOT} --base {BASE} --out {WORK_DIR}/review --work-dir {WORK_DIR}
python3 "$S/mode_gate.py" eyes --diff {WORK_DIR}/review/diff.patch
# 고친 뒤 — 고친 것만 담은 diff
python3 "$S/check_review_diff.py" --write-fix --repo {GIT_ROOT} --out {WORK_DIR}/review --work-dir {WORK_DIR}
python3 "$S/mode_gate.py" eyes --diff {WORK_DIR}/review/fix.patch --recheck
```

| `eyes` | 하는 일 |
|---|---|
| 0 | 재확인 불요(`--recheck` 만 낸다) — 시험과 게이트만 다시 돌린다 |
| 1 | 코드 눈 하나 |
| 2 | 코드 눈 + 구조 눈(동시에) |

- exit 2(측정 불가)는 2 로 낸다 — 못 잰 것을 작다고 읽지 않는다. exit 10 은 입력을 고쳐 다시 부른다. `--write-fix` 가 `files=0` 이면 고친 것이 없다 — `eyes` 를 부르지 않고 재확인을 생략한다
- 피어 리뷰는 gather 가 뜬 diff 를 쓴다 — `review-surface.patch`, 없으면 `diff.patch`
- 계획의 눈은 하나다(diff 가 없다). GPT 독립 플랜과 원장 검사(`verify-gates`)는 눈의 수에 넣지 않는다
- **적는 자리와 꼴** — `눈: {eyes} — {reasons}` 한 줄과 실제로 본 눈마다 한 줄이다. 값은 `GPT` · `새 Claude — 사유` · `[검증 불능 — 사유]` 셋뿐이다(예: `- 코드 눈: 새 Claude — GPT 끔`). 워크플로로 띄운 눈은 사유 뒤에 실행 번호(`wf_…`)를 적는다 — 단계 마감이 그 번호로 기록을 찾는다. fz-review · fz-code 는 `scripts/check_evidence_slots.py` 가 그 수를 같은 diff 로 다시 재서 대조한다. 그 밖은 수를 대조하지 않는다 — fz-plan 은 줄이 있는지, fz-peer-review 는 GPT 없이 지적이 0건일 때 코드 눈이 끝났는지만 보고, fz-fix 는 검사가 없다

| 스킬 | 자리 |
|---|---|
| fz-review | `review/self-review.md` |
| fz-code | 마지막 `code/step-{N}.md` — 넘겼으면 `눈: fz-review 로 넘김` |
| fz-fix | `fix/fix-analysis.md` |
| fz-plan | `plan/verify-result.md` — `눈: 1 — plan` · `- 계획 눈: …` |
| fz-peer-review | `review/lead-findings.json` 의 `eyes` 배열 — 끝난 눈만 `"fresh"`(코드 눈) · `"arch"`(구조 눈) · 워크플로로 띄웠으면 `"fresh wf_…"` |

### 누가 보나

부르기 직전에 `bash "${FZ_PLUGIN_ROOT}/scripts/gpt-choice.sh" decide` 한 줄로 가른다(줄의 뜻 정본: `modules/gpt-strategy.md` § 단계 실행 판정). 구조 눈은 늘 새 Claude 다 — 버그가 아니라 더 나은 구조를 보는 일이라 GPT 의 검토와 겹치지 않는다.

| 판정 | 코드 눈 · 계획 눈 |
|---|---|
| `run` · `config` | GPT — 하위 명령은 스킬이 정한다. 실패하면 한 번 더 부르고, 그래도 실패하면 새 Claude |
| `skip`(정문 exit 18 도 같다) | 새 Claude. 그 자리에 `[GPT 미사용 — 사유]` 를 적는다 |
| `ask` | 모델 · effort 를 묻고 `set` 한 뒤 다시 decide |
| 정문 exit 19(라운드 거부) | 다시 부르지 않는다. `same-input` 이면 stderr 가 가리킨 직전 판정을 쓰고, 그 밖에는 미해결로 보고한다 |

- 새 Claude 의 결과에는 `[외부: GPT]` 가 아니라 `[fresh-context: claude]` 를 적는다 — 같은 계열 모델이라 다른 모델의 안전망은 아니다
- 에이전트도 띄우지 못하면 `[검증 불능 — 사유]` 를 적고 사용자에게 알린다. 본 것으로 적지 않는다

## 브리프

GPT 는 `scripts/gpt-call.sh` 가 제 지시를 싣는다. 새 Claude 는 아래를 채워 `Agent` 로 띄운다 — `model` 은 `opus`, `effort` 는 [effort](#effort), 동시 opus 3 이하. 앞 검증의 결과와 Lead 의 의견은 넣지 않는다. 판정 · 도구 코드를 맡기거나 지적대로 고칠 때는 그 Step 게이트의 CHECK · EXPECT 원문을 함께 싣고, 바꾸는 CLI 계약(필수 인자 · 출력 낱말 · 종료 코드)을 그 문언과 대조한다(F-1280).

**코드 눈** — `subagent_type: "fz:review-correctness"`

```
이 변경을 만든 사람은 네가 아니다. 파일을 고치지 말고 발견만 보고하라.
입력: diff {경로} · 저장소 {경로} · 요구 {파일 경로 또는 원문} · {바뀌기 전 본문 경로 — 함수를 지우거나 부르기를 멈췄으면} · {스택 스킬 요구 사항 — 있으면} · {언어 팩: 품질 리뷰 · 리뷰 점검 문서 경로 — 있으면}
먼저 {플러그인 루트}/gpt-skills/fz-reviewer/SKILL.md 의 규칙과 점검 기준(Project Rules · Review Criteria · Check Catalog · Context Scope)을 읽고 그대로 적용하라. 그 파일의 출력 형식은 따르지 않는다.
언어 팩 문서가 있으면 읽고 그 기준도 댄다. 프로젝트 규칙은 절 제목이 아니라 내용으로 찾고, 찾지 못한 규칙은 `[규칙 미발견: {무엇}]` 으로 적는다.
요구를 빠뜨린 곳, 틀린 로직, 빠진 경계, 바뀐 심볼의 호출자에서 깨지는 곳을 찾아라. diff 밖의 호출자도 연다.
삼킨 오류(빈 catch · 기본값으로 덮은 실패 · 로그만 남기고 이어 가는 곳)와, 새로 받은 입력을 옛 경로가 무시하는 곳도 찾아라.
지우거나 느슨하게 고친 시험 · 단언 · 게이트가 있으면 이제 무엇을 보지 않게 되는지 적어라. 지운 시험 파일은 셀마다 어디로 옮겼는지 대라.
그다음 셋을 따로 본다 — 보안(입력 검증 · 비밀 노출 · 권한 경계), 성능(반복 안의 비싼 호출 · 불필요한 복사 · 화면 무효화 범위), 자원(닫지 않은 것 · 해제 누락 · 순환 참조 · 끝나지 않는 대기).
지적마다: 파일:줄 · 어떤 입력에서 무엇이 잘못되는가 · 심각도 · 고치는 방법. 확인하지 못한 것은 못 했다고 적는다.
```

**구조 눈** — `subagent_type: "fz:arch-lens"`

```
이 변경을 만든 사람은 네가 아니다. 파일을 고치지 말고 발견만 보고하라.
입력: diff {경로} · 저장소 {경로} · 요구 {파일 경로 또는 원문} · {스택 스킬 요구 사항 — 있으면} · {언어 팩: 구조 리뷰 · 품질 리뷰 문서 경로 — 있으면}
먼저 {플러그인 루트}/modules/review-structural-axes.md 의 § 3 · § 4 · § 6 을 읽어라.
버그는 다른 사람이 본다. 동작은 맞다고 보고 "이 코드가 취할 수 있는 더 나은 구조"만 본다.
새로 생긴 타입 · 인자 · 플래그 · 상태마다 하나씩 물어라:
- 없어도 되는가. 이미 있는 것(이 저장소 · 표준 라이브러리 · 프레임워크)으로 되는가
- 같은 일을 하는 코드가 옆에 있는가. 있으면 한 곳으로 모을 수 있는가
- 이 책임이 여기 있어야 하는가. 부르는 쪽이 알아야 할 것이 늘었는가
- 밖에 열린 것 가운데 안에 둘 수 있는 것이 있는가. 서로 어긋난 조합을 만들 수 있는 모양인가
- 이름이 하는 일과 맞는가
고치려면 변경이 커지거나 공개 표면을 건드려야 하는 지적도 빼지 말고, 그 크기를 적어라.
지적마다: 파일:줄 · 지금 모습 · 바꾼 모습(짧은 코드) · 줄어드는 줄 수 또는 번지는 범위 · 심각도.
```

**계획 눈** — `subagent_type: "fz:plan-structure"`

```
이 계획을 세운 사람은 네가 아니다. 파일을 고치지 말고 발견만 보고하라.
입력: 계획 {경로} · 요구 {원문 경로} · 저장소 {경로} · 읽은 범위 {plan/read-scope.txt}
계획이 말하는 파일 · 심볼 · 호출자를 직접 열어 확인하라. 계획의 문장을 근거로 쓰지 않는다.
1. 방향 — 요구를 만족하는 더 작은 길이 있는가. 있으면 무엇이 사라지는지 적어라
2. 영향 — 바꾸는 심볼의 소비자 가운데 계획에 없는 것은
3. 경계 — 실패 · 빈 값 · 순서 · 동시에 부를 때 계획이 답하지 않은 것은
4. 검증 — Step 의 완료 검사가 그 Step 을 되돌려도 통과하는가. 원장이 있으면 게이트마다 CHECK 가 제목이 말하는 것을 재는가
5. 요구 — 맡는 Step 이 없는 요구와, 요구에 없는 Step 은
6. 순서 — 앞 Step 만 끝난 상태에서 빌드와 뒤 Step 이 성립하는가
지적마다: 계획의 Step · 근거 파일:줄 · 무엇이 잘못되는가 · 고친 문장.
```

## 지적 닫기

지적은 규칙이 아니라 확인할 것이다 — 그 줄을 열어 맞는지 본 뒤 닫는다. 심각도와 상관없이 모든 지적을 셋 중 하나로 닫고, 눈을 적은 자리(fz-review 는 `## Lead 처분` 표)에 그 말로 적는다.

| 처분 | 조건 |
|---|---|
| 고침 | 고친 자리 |
| 닫음 | 지적이 틀렸다는 근거를 코드의 `파일:줄` 로 댄다 |
| 물음 | 사용자가 정할 일 — 피한 변경의 크기(파일 수 · 줄 수)를 함께 적어 묻는다 |

⛔ **"범위 밖" · "공개 표면이라서" · "변경이 커져서" 는 닫는 근거가 아니다 — 물음이다.** 지적이 맞는데 비용 때문에 안 고치는 것은 사용자의 선택이다. `scripts/check_evidence_slots.py` 가 이 사유로 닫은 행을 거부한다. 다른 티켓으로 이미 넘어간 일이면 그 티켓을 적은 `닫음` 이다. 재확인 뒤에도 못 고친 지적은 `물음` 으로 적고 보고에 미해결로 올린다.

비용이나 도달('드물다' · '부르는 곳이 없다')로 넘기기 전에 같은 입력을 이미 다루는 옆 경로를 찾고, 그 행의 재현 칸에 ``형제 경로: `명령` → 결과`` 를 적는다 — 어림은 떠올린 해법 하나만 센다(F-1436). `물음` 행 전부와 도달을 든 `닫음` 행이 대상이다. 비용이나 도달과 상관없는 `물음` 은 `형제 경로: 해당 없음 — 정할 것: <사용자가 고를 것>` 으로 답한다.

고칠 때 함께 하는 일이다. 지적된 꼴 하나만 막은 수리는 옆 꼴에서 다시 샌다.

| 무엇을 고치나 | 함께 하는 일 |
|---|---|
| 모든 지적 | 같은 기제를 다른 입력 꼴로 한 번 더 찔러 보고 산출물의 `## 같은 기제 · 다른 입력 꼴` 에 `- <id>: <꼴> → <결과>` 로 적는다. 다른 꼴이 없으면 `- <id>: 없음 — <사유>` |
| 감사 · 리뷰가 짚은 틀린 이름이나 값 | 그 이름이나 값으로 저장소 전체를 한 번 찾고 형제 수를 처분 줄에 적는다(`형제 7: 고침 5 · 맞음 2`) |
| 셸 · 마크다운 · 코드 글을 읽는 자리(판독기) | 같은 자리에 지적이 두 번 이어지면 꼴을 하나 더 막지 않는다. 그 언어의 판독기로 바꾸거나 만드는 쪽이 값을 칸으로 적게 한다 — 셸 `scripts/shell_tokens.py`, 마크다운 `scripts/fz_readers.py` 와 `scripts/md_section.py`, 파이썬 `ast` 와 `tokenize` |
| "호출부 X 경로" 로 낸 결함 | 회귀 시험이 그 호출부 코드 줄을 순서대로 옮겨 적고, 시험 본문과 호출부 줄을 나란히 대조한다. 수정이 기대는 계기를 시험이 대신 만들면 결함이 남은 채 통과한다 |
| 비동기로 미룬 처리의 입력 | 판정에 쓰는 값 전부를 '어느 순간의 값인가'(옮긴 순간 · 처리할 때) 표로 적는다. 순간이 섞이면 이유나 시험을 단다 — 절반만 옮기면 다음 회차가 같은 축을 다시 짚는다 |
| 코드에 "값이 같다 · 함께 바꾼다" 를 적는 해결 | 두 값의 정의(단위 · 뜻)를 나란히 인용한다. 숫자가 같아도 다른 양일 수 있다 |

재현하지 못해 닫을 때는 `재현 불가: <사유>` 뒤에 시도한 명령과 그 결과를 적는다. 사유 하나는 길 하나만 막는다 — 다른 입력 경로로는 바로 재현된 일이 있었다.

## 깊은 실행

여러 에이전트를 돌리는 실행은 사용자가 `--deep` 을 말할 때만 한다. 크기로 권하거나 묻지 않는다.

| 스킬 | `--deep` 이 부르는 것 |
|---|---|
| fz-discover | `workflows/discover-adversarial.js` |
| fz-peer-review | `workflows/peer-review.js`(정본: `modules/peer-review-tiers.md` § 깊은 실행 절차) |
| fz-search · fz-pr-digest | `workflows/search-cross-verify.js` |

`--deep` 이 없는 fz-plan · fz-code · fz-fix · fz-review 에서 받으면 "이 스킬에는 깊은 실행이 없다 — 같은 방식으로 진행" 을 알린다.

## 기록

실행 1회를 `scripts/run_metrics.py` 로 한 행 남긴다(저장 `${FZ_RUN_STATE:-~/.fz/runs}` · 스킬 · 방식 · 상태 · model · effort · 시각). 프롬프트 · 본문 · 토큰은 담지 않는다.

| 시점 | 명령 |
|---|---|
| 스킬 첫 단계 — WORK_DIR 이 정해진 직후 | `python3 "${FZ_PLUGIN_ROOT}/scripts/run_metrics.py" start --skill {스킬} [--deep] [--work-dir {WORK_DIR}]` |
| 완료 보고 직전 | `python3 "${FZ_PLUGIN_ROOT}/scripts/stage_close.py" {plan\|code\|review\|peer} --work-dir {WORK_DIR} [--root {GIT_ROOT}]` — 마감 검사를 모두 돌린 뒤 통과면 `end` 까지 한다. `--root` 는 peer 만 빼고 늘 준다 — 없으면 고친 줄을 다 떴는지 재지 않는다 |
| 끝내지 못했을 때 · 마감 묶음이 없는 스킬 | `python3 "${FZ_PLUGIN_ROOT}/scripts/run_metrics.py" end --skill {스킬} [--work-dir {WORK_DIR}] --status completed\|interrupted\|failed` |

- 마감 줄 끝의 `— 보고에 옮긴다` 는 마감을 막지 않지만 완료 보고에 옮긴다 — 사람이 볼 게이트(MANUAL)만 남은 원장과, 새 Claude 가 심볼 도구를 쓰지 않은 실행이다
- fz-peer-review 의 `start` 는 근거 슬롯 검사(`scripts/check_evidence_slots.py`)가 대신 부른다
- `--work-dir` 는 `start` 와 `end` 에 같은 값으로 준다. 같은 WORK_DIR 에서 다시 `start` 하면 다음 attempt 가 되고, 끝나지 않은 앞 시도는 `interrupted` 로 닫힌다
- 리뷰 계열은 `end` 에 `--gate-issues {Gate}={N}` · `--findings gpt={N},claude={N},convergent={N}` 을 더한다 — 돌지 않은 Gate 는 `=-` 로 적고(피어 리뷰는 게이트 이름을 모두 요구한다) 재지 않은 지적 수는 적지 않는다(0 이 아니다). `stage_close.py` 는 `--` 뒤의 인자를 그대로 넘긴다
- 기록 실패는 stderr `RUN_METRICS_UNAVAILABLE` 와 exit 0 이다 — 스킬을 막지 않는다. 행 키 · 집계 · 인계(`HANDOFF`)의 뜻은 스크립트 머리말과 `modules/stage-handoff.md` 가 정본이다

## effort

- 띄우는 콜마다 `effort` = `mode_gate.py lead-effort` 의 `effort.value` 를 넣는다(`eyes` 출력에도 있다). `value` 가 null 이면 넣지 않는다
- 출처 순서: 세션 transcript 의 최신 assistant `effort` → env `CLAUDE_EFFORT`. 둘이 다르면 transcript 다 — 그 턴에 실제로 기록된 값이기 때문이다. env 는 명령이 시작될 때의 설정값이다 [verified: https://code.claude.com/docs/en/env-vars 2026-12-23]
- ⛔ 늘 명시로 넘긴다 — 다른 모델의 워커는 세션 값을 물려받지 않는다. 직접 띄운 Agent 의 순서: `CLAUDE_CODE_EFFORT_LEVEL`(결과 `override`) → 호출 인자 → 정의 → 띄운 쪽 → `CLAUDE_CODE_SUBAGENT_EFFORT`. Workflow `opts.effort` 는 세션 값을 이긴다(실측 1회 — `guides/skill-testing.md`)
- 모델이 다르면 같은 수준 이름이 같은 사고량은 아니다(`guides/model-guide.md`)

## 사용자 결정

| 날짜 | 결정 | 갈음한 것 |
|---|---|---|
| 2026-12-24 | 방식을 하나로 한다 — light · full[옛 이름] 을 나누지 않고, 크기로 묻지 않는다 | 추천이 full 일 때만 묻는다(2026-11-12) |
| 2026-12-24 | GPT 를 끈 세션에서도 새 Claude 한 명이 본다 | 끈 세션은 대체 검증을 더하지 않는다(2026-10-19) |
| 2026-12-24 | fz-code 뒤에 fz-review 가 이어지면 검증은 fz-review 한 번이다 · 시험과 문서만 바뀐 수정은 다시 검증하지 않는다 | 구현 끝과 리뷰에서 각각 검증 |
| 2026-12-24 | 깊은 실행은 요청할 때만 한다 | 크기 · 위험으로 권한다 |
| 2026-12-24 | 피어 리뷰의 깊이는 기본과 `--deep` 둘이다 | 네 단계(Lead 단독 · 다른 눈 하나 · 세 렌즈 · 세 렌즈와 반론)를 번호로 고른다 |
| 2026-12-24 | 재확인의 통과는 남은 지적 0 이다 — 반영률은 기록으로만 둔다 | 반영률 문턱과 표본 수 문턱 |
| 2026-10-19 | 워커 effort = Lead 세션 effort · 사용자가 GPT 를 끌 수 있다 | 콜마다 `xhigh` 고정 |
