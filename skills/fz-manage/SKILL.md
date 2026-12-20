---
name: fz-manage
description: >-
  fz 생태계 관리. 스킬 목록, 건강 체크, 벤치마크, 의존성 확인.
  예: 스킬 목록 보여줘, 건강 체크해줘, 벤치마크 돌려줘 (비사용: 개별 스킬 생성·수정 →fz-skill)
user-invocable: true
disable-model-invocation: true
argument-hint: "[list|info|deps|check|benchmark|reflect-to-module|findings] [대상]"
allowed-tools: >-
  Read, Grep, Glob, Bash, Edit, Write
metadata:
  provides: []
  needs: [none]
  intent-triggers:
    - "관리|스킬|의존성|체크|벤치마크|일괄.*평가"
    - "manage|skill|depend|check|benchmark|batch.*eval"
    - "메모리.*반영|교훈.*반영|reflect.*module|lessons.*module"
---

# /fz-manage - 스킬 시스템 관리

> **행동 원칙**: fz- 스킬 시스템의 상태를 투명하게 보여주고, 의존성 무결성을 보장한다.

## 개요

> 서브커맨드: list | info | deps | check | benchmark | reflect-to-module | findings (create · edit · delete 는 `/fz-skill`)

- fz- 스킬 인벤토리, 의존성, 건강 체크
- 전체 스킬 일괄 품질 평가 (benchmark)
- 스킬 CRUD (생성/편집/삭제)
- 거버넌스 (`modules/governance.md`)

## 사용 시점

```bash
/fz-manage                  # 전체 인벤토리
/fz-manage list             # 전체 인벤토리 (동일)
/fz-manage info fz-plan     # fz-plan 상세 정보
/fz-manage deps             # 의존성 그래프
/fz-manage check            # 건강 체크 (fz + Agent 통합)
/fz-manage benchmark        # 전체 스킬 일괄 품질 평가
/fz-manage benchmark --top3 # 하위 3개 스킬 개선 제안
/fz-manage benchmark --with-trigger  # 하위 3개에 실측 트리거율 추가
/fz-manage reflect-to-module <feedback_file>  # 메모리 → fz 모듈 자동 반영 (Lessons-to-Module)
/fz-manage findings         # 발견 레지스트리 명령 (위생 · 기한 · 새 엔트리 · 처분 · 배출 집계 · 후보)
```

### 다른 스킬로 라우팅

| 이전 서브커맨드 | 이동처 | 설명 |
|---------------|--------|------|
| `workflow` | `/fz` | 파이프라인 조합은 compositor가 담당 |
| `team <pattern>` | `workflows/*.js` + `guides/skill-authoring.md` §12 | 각 스킬이 자기 Workflow를 소유 |
| `governance` | `modules/governance.md` | 거버넌스 프레임워크 |

---

## list -- 전체 인벤토리

모든 fz- 스킬, 공유 모듈, 메모리를 조회합니다.

### 절차

1. `Glob("skills/*/SKILL.md")` → fz- 스킬 목록
2. 각 SKILL.md의 YAML frontmatter 파싱
3. `Glob("modules/*.md")` → 공유 모듈 목록

### 출력 형식

```markdown
## fz- 스킬 인벤토리

| 스킬 | 카테고리 | 상태 | 크기 |
|------|---------|------|------|
| fz-plan | workflow | OK | 220줄 |
| ... | ... | ... | ... |

## 공유 모듈
build.md, governance.md, session.md, skill-template.md, README.md
```

---

## info <name> -- 스킬 상세

### 절차

1. `Read("skills/fz-{name}/SKILL.md")` → YAML frontmatter + 본문
2. YAML에서 `allowed-tools`, `metadata.provides`, `metadata.needs`, `metadata.intent-triggers` 추출
2b. **실효 모델은 YAML이 아니라 스크립트에서 읽는다** — `Grep("agentType: 'fz:", "workflows/{skill}-*.js")` → `model`/`effort` 인자 표시. ⛔ `model-strategy` frontmatter는 2026-08-09 제거(런타임 효과 0). 정본: `modules/governance.md` § Truth-of-Source
3. `Grep("fz-{name}", "skills/")` → 역참조 (이 스킬을 참조하는 다른 스킬)
4. 파일 크기 (줄 수) 계산

### 출력 형식

```markdown
## fz-plan 상세

| 항목 | 값 |
|------|---|
| 크기 | 220줄 |
| allowed-tools | serena(7), context7(2), sequential-thinking(1) |
| provides | planning, architecture-analysis |
| needs | none |
| intent-triggers | 계획, 설계, 아키텍처, 요구사항 |
| 모델 전략 | Main: opus / Verifier: sonnet |
| 역참조 | fz-manage, fz-code |
```

---

## deps -- 의존성 그래프

### 절차

1. 모든 SKILL.md의 `allowed-tools`, `metadata.provides`, `metadata.needs` 파싱
2. provides/needs 체인 그래프 + MCP 의존성 생성

### provides/needs 체인 그래프

```
[entry] ─────┬── fz-plan ──planning──▶ fz-code ──code-changes──▶ fz-review
             │                                  └──code-changes──▶ fz-commit ──commit──▶ fz-pr
             │
             ├── fz-search ──search-results──▶ (컨텍스트 제공)
             ├── fz-fix ──code-changes──▶ fz-commit / fz-review
             ├── fz-peer-review ──peer-review──▶ (완료)
             └── (외부 도구 연동) ──verification──▶ (완료)

needs=none (진입점): fz-plan, fz-search, fz-fix
needs=planning:     fz-code
needs=code-changes: fz-review, fz-commit
needs=commit:       fz-pr
```

### MCP 의존성 매트릭스

> 출력 형식 예시다 — 괄호 숫자는 `deps` 를 돌릴 때 각 스킬 `allowed-tools` 에서 세는 값이고, 아래 숫자는 지금 값이 아니다.

```
fz-search      → serena(7), context7(2), lsp(4)
fz-plan        → serena(7), context7(2), sequential-thinking(1)
fz-code        → serena(10), context7(2), lsp(2)
fz-fix         → serena(7), sequential-thinking(1), context7(2), lsp(3)
fz-review      → serena(5), sequential-thinking(1), lsp(2)
fz-peer-review → serena(6), sequential-thinking(1), context7(2)
fz-manage      → serena(4)
```

---

## check -- 통합 건강 체크

fz- 스킬 + 에이전트를 일괄 검증합니다.

### 절차 (⛔ 스크립트 실행 — 언어 판정 아님)

```bash
{플러그인 루트}/scripts/health-check.sh                 # 전 검사 집계 (exit 0=전부 통과 / 1=실패 있음 / 2=사전조건)
{플러그인 루트}/scripts/health-check.sh --strict-freshness   # 최신성 findings 도 실패로 취급
{플러그인 루트}/scripts/health-check.sh --changed <경로>...   # 바뀐 경로로 검사를 고른다(--changed-from <파일> = 목록 파일) — 전부 문서면 부분 실행(출하 게이트 아님) · --ship 은 전체 · --select-only 는 선택 줄(HEALTH-SELECT)만 출력하고 exit 0 · --step 은 Step 경계(full 이면 정적 행 그대로 · 회귀 오라클만 좁힘 · 좁힐 것 0 · 간접 사슬이면 exit 2 = 전체 실행 필요)
python3 {플러그인 루트}/scripts/fz_telemetry_report.py   # (선택) 기간 계측 리포트 — 판정 아님, 관측용
python3 {플러그인 루트}/scripts/floor_audit.py   # (선택) 바닥 감사 — 목록에 실렸는데 대화록에서 안 쓴 플러그인 · MCP 서버 · 스킬(읽기 전용 · 끄기 후보는 UNUSED 줄만 · exit 2 = UNRUN: 기간 안 대화록 0 · 설정 못 읽음)
```

⛔ **인라인 블록으로 조립하지 말 것** (2026-08-09 감사 ISSUE-010, CRITICAL). 이전 판은 ①`FZ_ROOT`를 `$0`에서 유도했고 — **인라인 블록에서 `$0`은 셸**이라 `/` 또는 호출자 CWD로 해석됐다 ②세 명령을 status 캡처 없이 순차 실행해 **마지막 명령의 exit이 앞의 실패를 덮었다**. 특히 최신성 검사는 findings를 출력하며 exit 0을 내므로 **lint 실패가 사라졌다**. ⛔ 본 절이 바로 아래에서 "exit code를 판정에 포함한다"고 규정하면서 그 규칙을 위반하고 있었다.

`health-check.sh`가 보장하는 것:
- 루트를 **자기 위치**에서 해석 (`BASH_SOURCE[0]` — `$0`는 `source` 시 호출자를 가리킨다)
- 각 검사의 exit을 **개별 캡처**해 표로 보고 → 하나라도 실패면 **비0**
- lint `exit 2`(검사기 자체 고장)를 `exit 1`(위반 있음)과 **구별 표기**
- SKIP(THRESHOLD·SEMANTIC) 건수를 **따로** 출력 — ⛔ SKIP은 PASS가 아니다

⛔ **exit code를 판정에 포함한다** — `>/dev/null 2>&1`로 감싸지 않는다. `2`는 **PASS도 SKIP도 아니다**(configuration/parse error). 근거: `modules/cross-validation.md` §Negative-Result Gate.

### 검증 항목

⛔ **항목 목록의 SSOT는 `scripts/lint_contracts.py`다.** 여기서 재정의하지 않는다 — 두 곳에 쓰면 드리프트한다(플러그인 자기 감사에서 F-5·F-19로 실측된 실패 모드).

```bash
{플러그인 루트}/scripts/lint_contracts.py --list        # 항목 id · 판정자 · 설명
```

판정자 3분류 — **DETERMINISTIC**(스크립트 판정) / **THRESHOLD**(임계·문법 미정 → SKIP, 정하면 승격) / **SEMANTIC**(사람·모델 판정 → SKIP).
⛔ **SKIP은 PASS가 아니다.** SKIP 항목은 Lead가 별도 판정하고 그 사실을 보고에 남긴다.

### 출력 형식

⛔ **스크립트 출력을 그대로 인용한다** — 손으로 카운트를 옮겨 적지 않는다(하드코딩 카운트는 stale해진다. 실제로 이 자리에 `14/14`가 스킬 21개 시점까지 남아 있었다).

lint는 항목별로 `OK`/`FAIL(n)` + **`[검사 대상 N]`** 을 출력한다. `검사 대상 0`은 **⚠️ 별도 구획**으로 표시된다 — *대상 부재인지 패턴 고장인지 구별하라*(§Negative-Result Gate 요소1).

Lead가 보고에 추가할 것:
- `health-check.sh`의 **검사별 exit 표**를 그대로 인용 (⛔ 요약해 "전부 통과"로 합치지 말 것)
- **SKIP 항목별 별도 판정** (스크립트가 판정하지 않은 THRESHOLD·SEMANTIC — ⛔ PASS로 합산 금지)
- lint `exit 2` 이면 **검사기 고장**으로 보고 (위반 0건이 아니다)
- 최신성 findings 건수 (기본 모드에서는 exit에 미반영 — 경고)

---

## benchmark -- 전체 스킬 일괄 품질 평가

모든 fz-* 스킬에 대해 `/fz-skill eval`의 Static Analysis를 일괄 실행하고 종합 리포트를 생성합니다.

### 절차

1. `Glob("skills/*/SKILL.md")` → 전체 fz-* 스킬 목록
2. 각 스킬에 대해 Static Analysis 8항목 실행:

   | 검증 항목 | 기준 | 판정 |
   |----------|------|------|
   | Description 품질 | what+when+when-not+한영키워드 | PASS/FAIL |
   | YAML 완전성 | name, description, allowed-tools, metadata.provides, metadata.needs | PASS/FAIL |
   | 크기 제한 | ≤500줄 | PASS/FAIL |
   | Few-shot 예시 | ≥3개 (BAD/GOOD 쌍 포함) | PASS/WARN |
   | Gate 체크리스트 | 각 Phase에 Gate 존재 | PASS/WARN |
   | Boundaries | Will/Will Not + 대안 명시 | PASS/FAIL |
   | 과격 표현 | CRITICAL/MUST ALWAYS 등 부재 | PASS/WARN |
   | 에러 대응 | 테이블 존재 | PASS/WARN |

3. 스킬별 점수 산출 (PASS=10점, WARN=5점, FAIL=0점 → 80점 만점)
4. 하위 3개 스킬 자동 식별 + 개선 제안 생성

### 출력 형식

```markdown
## Benchmark 결과

| 스킬 | Desc | YAML | Size | Few-shot | Gate | Bounds | Tone | Error | 점수 |
|------|------|------|------|----------|------|--------|------|-------|------|
| fz-plan | PASS | PASS | PASS | PASS | PASS | PASS | PASS | PASS | 80 |
| fz-code | PASS | PASS | PASS | WARN | PASS | PASS | PASS | PASS | 75 |
| ... | ... | ... | ... | ... | ... | ... | ... | ... | ... |

평균: 72/80
하위 3개: fz-X (55), fz-Y (60), fz-Z (65)

### 개선 제안
1. **fz-X** (55점): Few-shot 예시 부족 + Gate 누락 → `/fz-skill eval fz-X` 실행 권장
2. **fz-Y** (60점): Description에 when-not 누락 → `/fz-skill update fz-Y` 실행 권장
3. **fz-Z** (65점): 과격 표현 2건 → 문구 완화 필요
```

### `--top3` 옵션

하위 3개 스킬만 상세 분석 + 구체적 수정 가이드 출력.

### `--with-trigger` 옵션

하위 3개 스킬에 대해 skill-creator의 `run_eval.py` Quick Trigger Eval 추가 실행.
상세: `skills/fz-skill/references/skill-creator-integration.md` "Quick Trigger Eval" 섹션.

- 각 스킬: should-trigger 3개 + should-not-trigger 2개 자동 생성 → 1회 실행
- 출력 테이블에 "Trigger" 컬럼 추가 (해당 스킬만, 나머지는 "-")
- skill-creator 미설치 시: WARN 안내 후 Static Analysis만 실행
- 스킬당 ~30초, 하위 3개만 = ~90초

### 정기 Benchmark 사이클

| 시점 | 트리거 | 권장 행동 |
|------|--------|----------|
| L3 변경 후 | modules/, guides/, templates/ 수정 | `benchmark` 실행하여 영향 확인 |
| 스킬 3개+ 수정 후 | 일괄 업데이트 완료 | `benchmark --top3`로 품질 저하 확인 |
| 주기적 | 2주마다 또는 대규모 작업 사이클 완료 후 | `benchmark` + `check` 연속 실행 |

> /fz Completion에서 스킬/모듈 변경이 포함된 파이프라인 완료 시 `benchmark` 실행을 제안한다.

### Gate: Benchmark Complete
- [ ] 전체 fz-* 스킬 Static Analysis 실행?
- [ ] 스킬별 점수 산출 + 정렬?
- [ ] 하위 3개 개선 제안 포함?

---

## reflect-to-module — 메모리 교훈 → fz 모듈 자동 반영

> **도구화**: 메모리 17차(Reflection Gap) 해소 — 누적된 교훈을 *수동으로* fz 모듈에 반영하는 lag 제거.
> **Pilot 기원**: cargo-cult 방어 Pilot P3 (2026-05-06, 19차 메모리 회귀 테스트 PASS).
> **MUST 조건**: O3 (Generator ≠ Evaluator) + O9 (Cross-Model Verification) — GPT 를 켠 세션이면 GPT 외부 검증 필수(`modules/gpt-strategy.md` § 단계 실행 판정). 끈 세션 · CLI 없음이면 Step 4 를 `[GPT 미사용 — 사유]` 로 표기하고 Step 5 표의 GPT Verdict 칸에 남긴다.

### 사용법

```bash
/fz-manage reflect-to-module <feedback_file_path>     # 단일 메모리 처리
/fz-manage reflect-to-module --batch <directory>       # 여러 메모리 일괄
/fz-manage reflect-to-module --threshold 0.65          # threshold 조정 (기본 0.70)
/fz-manage reflect-to-module --skip-gpt              # GPT 검증 건너뛰기 (DRY-RUN, 위험)
```

### 5-Step 절차

> 표기 규약: `<FZ_ROOT>` = fz-plugin 루트 (예: `claude plugin path fz` 결과). `<MEMORY_DIR>` = 메모리 파일 디렉토리. 사용자가 본인 설치 경로로 치환.

#### Step 1: Memory Parser (D+2 component)

```bash
python3 <FZ_ROOT>/skills/fz-manage/scripts/parse_memory.py <feedback_file> > parsed.json
```

산출 (12 필드): `id`, `frontmatter` (4 필드), `core_lesson`, `applied_location_explicit`, `applied_location_implicit`, `meta_family`, `meta_pattern`, `trigger_case`, `severity`, `signals` (compiler_gap_signal, symmetry_candidate, self_review_blind_spot, fan_out_count_estimate)

#### Step 2: Relevance Scorer (D+3 component)

```bash
python3 <FZ_ROOT>/skills/fz-manage/scripts/score_relevance.py parsed.json \
    --candidates <FZ_ROOT> --threshold 0.70 --output-json scored.json
```

알고리즘 (v2.1 calibrated):
- Pass 1: trigger skill 식별 (direct mention + symmetry-extended)
- Pass 2: 모듈별 5 component 점수 (trigger_match 0.55 / cascade_match 0.65 / lint_tool 0.70 / semantic 0~0.25 / symmetry_bonus 0.20)
- threshold 0.70 필터 → selected 모듈

#### Step 3: Suggestion Generator (D+4 component, LLM)

`Read("<FZ_ROOT>/skills/fz-manage/prompts/generate_suggestion.md")` 템플릿 로드 후 Claude prompt:
- 입력: parsed + scored + 각 모듈 *현재 내용* (Read 결과)
- 출력: 모듈별 yaml diff (5 type 분류: catalog_addition / section_add+procedural_call / bidirectional_extension / perspective_addition / file_creation)
- 자기 검증 (5 체크리스트) 통과한 제안만 출력

#### Step 4: Reviewer (D+5 component, GPT 외부 검증) ⛔ MUST

각 제안에 대해 — 직전에 `bash <FZ_ROOT>/scripts/gpt-choice.sh decide` 한 줄로 분기한다(`run` · `config` → `/fz-gpt` 호출 · `skip` → 부르지 않고 GPT Verdict 칸에 `[GPT 미사용 — 사유]` · `ask` → 질문 → `set` → 다시 decide):

```
이 제안이 다음 두 출처에 부합하는가?
1. 메모리 [id] 전문 (parsed lesson + 본문)
2. 모듈의 *현재 내용* (Read 결과)

verdict: agree / disagree / partial / needs_verification
근거: <원문 인용>

추가 검증:
- 트리밍 비저하 위반 여부 (기존 항목 변경/제거 있는가?)
- 원본 메모리에 없는 *추가 정당화* 추가 여부
- 제안된 type 분류의 정확성
```

`--skip-gpt`로 건너뛰면 메모리 23차 (self-review blind spot) 재현 위험 — DRY-RUN 한정. GPT 미사용 세션의 decide `skip` 은 `--skip-gpt` 가 아니다 — 표기만 하고 Step 5 로 간다.

#### Step 5: 사용자 승인 + 적용

```markdown
## 제안 요약

| Module | Type | Confidence | GPT Verdict |
|--------|------|:----------:|:-------------:|
| skills/fz-code/SKILL.md | catalog_addition | 0.95 | agree |
| agents/impl-correctness.md | section_add+procedural_call | 0.92 | agree |
| ... |
```

⛔ **자동 적용 금지** — 사용자 명시 승인 (각 제안별 yes/no/modify) 후만 Edit.

적용 후 *grep 검증 의무*: 각 변경의 grep 패턴 0건이 아닌지 확인 (false positive 차단).

### Gate (절차 강제)

- [ ] Memory Parser 출력 12 필드 모두 추출?
- [ ] Relevance Scorer threshold 명시 + ≥ 0.70 모듈 < 5개면 사용자 확인 ("threshold 낮춰서 재실행?")
- [ ] Suggestion Generator self-check 5 체크리스트 통과?
- [ ] GPT 외부 검증 *모든 제안*에 적용? (O3+O9 MUST — GPT 켬일 때 · decide `skip` 이면 `[GPT 미사용 — 사유]` 표기)
- [ ] meta_family ≥ 3 메모리 → A4 P5 후보로 분리 (개별 모듈 변경 보류)
- [ ] 사용자 명시 승인 후만 적용?

### 19차 회귀 테스트 (Pilot 검증)

본 서브커맨드를 19차 메모리(`형제 import 답습 금지 교훈`) 입력 시:

| 단계 | 결과 |
|------|------|
| Parser | 12 필드 모두 추출 (id slug, meta_family 4건, signals 4건 모두 정확) |
| Scorer trigger skills | `["fz-code", "fz-review"]` (direct + symmetry-extended) |
| Scorer selected ≥ 0.70 | 5 modules: fz-code/SKILL.md (0.86), review-quality.md (0.925), fz-review/SKILL.md (0.805), impl-correctness.md (0.77), .swiftlint.yml (0.725) |
| Generator | 5 type 분류 정확 (Phase 1 결과와 1:1 매핑) |
| Reviewer (GPT) | 5/5 agree (사용자 검증 시) |
| **Pilot recall** | **100%** (Phase 1 변경 5건 모두 catch) |
| **Pilot precision** | **100%** (false positive 0) |

→ Gate 3 PASS 기준 (precision ≥ 80% AND recall = 100%)

### 위험

- ⛔ **Self-review blind spot 메타 재현**: Generator(Claude)가 자기 제안 self-eval하면 Pilot 자체가 cargo-cult. *반드시 GPT 외부 검증* (Step 4).
- ⛔ **Threshold 임의**: 19차 외 메모리 적용 시 0.70이 안 맞으면 P4 확장에서 튜닝.
- ⛔ **Score weight 임의**: calibration 19차 e2e 결과 기반. P4 확장 시 다른 메모리로 재검증 (overfit 방지).
- ⛔ **자동 적용 금지**: 23차 재현 방지 — 사용자 Final Authority 의무.

### 산출물

```
{CWD}/<작업폴더>/  (또는 사용자 티켓 폴더)
├── parsed/          ← parse_memory.py 출력 JSON
├── scored/          ← score_relevance.py 출력 JSON
├── suggestions/     ← Generator yaml diff
├── gpt-verdicts/  ← GPT 검증 결과
└── applied/         ← 적용된 변경 + grep 검증
```

---

## findings

발견 레지스트리(fz-findings)를 다루는 명령을 모은다. 이 절은 명령만 가리킨다 — 형식(class · gap_type · 처분 규칙)의 정본은 레지스트리 README 다.

- **레지스트리 루트**: 셸 환경 변수 `FZ_FINDINGS_ROOT` 또는 각 명령의 루트 인자(`--root` · `--new-entry <루트>` · `--findings-dir <루트>/entries`)로만 준다. ⛔ 개인 경로를 문서 · 명령에 박지 않는다 — 비어 있으면 사용자에게 묻는다
- 위생 · 기한 · 새 엔트리 · 처분의 판정은 exit 로 한다 — `2` 는 판정 불가다(⛔ 통과 아님) · 기한(`report_stale_findings.py`)은 `--strict` 를 줄 때만 기한 넘김 · 재측정 검토를 exit 1 로 낸다(없으면 exit 0 이고 출력 줄로 본다)
- **플러그인 루트**: 아래 명령의 `FZ_PLUGIN_ROOT` 는 먼저 `scripts/resolve-plugin-root.sh` 로 해석한다(usage 는 그 파일 머리) — ⛔ 비어 있으면 `/scripts/…` 를 불러 명령이 시작도 못 한다

```bash
# 위생 — 레지스트리 불변식 (0 충족 · 1 위반 · 2 판정 불가) · --strict 는 frontmatter id 와 파일 이름 번호 어긋남도 위반으로 센다
python3 "${FZ_PLUGIN_ROOT}/scripts/check_findings_hygiene.py" --root "$FZ_FINDINGS_ROOT" [--strict]
# 기한과 세대 — 기본 출력에 recheck-on N · 세대 교체 때 --current-model 이 기준과 다른 엔트리를 '재측정 검토' 로 낸다
python3 "${FZ_PLUGIN_ROOT}/scripts/report_stale_findings.py" --root "$FZ_FINDINGS_ROOT" [--current-model <공급자>/<모델 id>] [--strict]
# 새 엔트리 — 잠금 아래 다음 ID · id 줄과 첫 H1 의 F-NNN 자리표시만 번호로 · observed_with 자동 · INDEX 대기열 · 유형 표 행까지(F-1035)
#   유형 표 · 배출된 유형과 겹치면 --recur F-x(같은 유형에 붙임) 나 --new-class 를 요구한다 · INDEX 쓰기가 실패하면 엔트리를 지운다(재실행 = 같은 번호)
#   쓴 뒤 위생 검사 세 축(중복 ID · INDEX 미등재 · recurs_of 유형 불일치)이 0 이 아니면 exit 1 — 엔트리는 남아 있다 · 그 축을 고친다
python3 "${FZ_PLUGIN_ROOT}/scripts/new_finding.py" "$FZ_FINDINGS_ROOT" --slug <kebab-slug> --from <초안 파일> [--line <한 줄>] [--recur F-x | --new-class]
# 재관측 — 엔트리 끝에 `## 재관측 <k> — 날짜` 절 + last_observed
python3 "${FZ_PLUGIN_ROOT}/scripts/new_finding.py" --reobserve F-x --root "$FZ_FINDINGS_ROOT" --from <관측 글 파일>
# 배출 집계 — 보고서의 findings 절(처분 흐름 · 대기열 · class · cost) · --findings-dir 는 entries/ 폴더를 받는다 · 레지스트리는 쓰지 않는다
python3 "${FZ_PLUGIN_ROOT}/scripts/fz_telemetry_report.py" --findings-dir "$FZ_FINDINGS_ROOT/entries" [--since YYYY-MM-DD] [--until YYYY-MM-DD]
# 후보 — 읽기 전용(파일을 쓰지 않는다) · friction = 세션의 하네스 비용(T11 · T12 · T14) · sweep = 규칙 원장의 제거 시험 후보
# 세션 id = 환경 변수 CLAUDE_CODE_SESSION_ID(지금 세션) 또는 대화록 파일 이름 · --wf 가 없으면 T14 순차는 미측정 줄로 낸다
python3 "${FZ_PLUGIN_ROOT}/scripts/findings_candidates.py" friction --session "$CLAUDE_CODE_SESSION_ID" [--wf <runId>]…
python3 "${FZ_PLUGIN_ROOT}/scripts/findings_candidates.py" sweep --ledger <원장> [--current-gen <모델 id>] [--rules-file <규칙 파일>]
```

**처분** — ⛔ archive 이동 · APPLIED 행 · INDEX 대기열 행 정리를 **바로 쓰는** 명령이다(dry-run 없음). 대상 엔트리를 먼저 읽고 **사용자 확인 뒤** 부른다.

```bash
python3 "${FZ_PLUGIN_ROOT}/scripts/eject_findings.py" --dispose <works|subsumed|rejected|expired|applied-outside> --root "$FZ_FINDINGS_ROOT" --id F-NNN --reason "<사유>"
```

- `applied-outside` — 고칠 곳이 CLAUDE.md · 메모리처럼 플러그인 밖이라 사용자가 반영한 것. 배출 집계는 `applied`(플러그인 반영)와 따로 센다
- 후보(`friction` · `sweep`) 출력은 엔트리가 아니다 — C1 · C2(레지스트리 README §3)를 채울 수 있을 때만 `--new-entry` 로 쓴다
- ⛔ 사용자 결정 목록 · 처분 묶음을 내기 전에 `check_findings_hygiene.py --root "$FZ_FINDINGS_ROOT" --drain` 미수리 줄의 `반영 상태:` 꼬리(applied · applied_ref · 반영 절 수 · 마지막 절)를 보고, 반영 절이 있는 엔트리는 본문을 읽어 이미 반영됐는지 먼저 가른다. 앞 계획의 처분 표 묶음으로 대신하지 않는다(F-968)
- ⛔ 선택 · 절감을 약속하는 권장안은 앞 판 산출물에 한 번 돌려 고르는 수 · 줄어드는 수를 함께 적는다. 재지 않은 절감은 권장안의 근거가 아니다(F-969)

---

## create / edit / delete — `/fz-skill`로 이관

> 스킬/에이전트 CRUD 기능은 `/fz-skill`로 이관되었습니다.
> `/fz-skill`은 `templates/` + `guides/` 기반의 지능형 생성/수정/삭제를 제공합니다.

```bash
/fz-skill create fz-test "테스트 자동화 스킬"       # 새 스킬 생성
/fz-skill update fz-plan "description 개선"          # 기존 스킬 수정
/fz-skill delete fz-old                              # 스킬 삭제
/fz-skill new-agent test-runner "테스트 실행 에이전트" # 새 에이전트 생성
```

---

## 세션 관리

세션 데이터 경로: `$HOME/.claude/sessions`

---

> 테스트 케이스 · 시나리오: `references/test-spec.md` (§ SKILL.md 에서 옮긴 테스트 케이스)

## Boundaries

**Will**:
- fz- 스킬 인벤토리 조회 및 CRUD
- 의존성 그래프 및 통합 건강 체크 (fz + Agent)
- 전체 스킬 일괄 품질 평가 (benchmark)
- 거버넌스 프레임워크 (`modules/governance.md`)
- 메모리 교훈 → fz 모듈 자동 반영 (`reflect-to-module`, Lessons-to-Module Pipeline)
- 발견 레지스트리 명령 안내 (`findings` — 처분처럼 바로 쓰는 명령은 사용자 확인 뒤)

**Will Not**:
- 개별 스킬 품질 평가 (→ `/fz-skill eval`)
- 워크플로우 가이드 (→ `/fz`)
- 팀 에이전트 생성 (→ 각 스킬의 `workflows/*.js`, 규약은 `guides/skill-authoring.md` §12)
- 코드 수정 (→ 각 워크플로우 스킬)
- 자동 적용 (`reflect-to-module`도 사용자 승인 필수, GPT 외부 검증 의무)

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| 스킬 파일 손상 | YAML 파싱 실패 보고 | 수동 확인 |
| 모듈 누락 | check에서 경고 | 생성 안내 |

## Completion → Next

- `check` → 문제 발견 시 `/fz-skill update` 안내
- `deps` → 의존성 이상 시 `/fz-skill update` 안내
- `benchmark` → 하위 스킬에 `/fz-skill eval` + `/fz-skill optimize` 안내
- `benchmark --with-trigger` → 하위 3개에 실측 트리거율 추가, 낮으면 `/fz-skill optimize` 권장
- `create` → 생성 완료 후 `check` 권장
