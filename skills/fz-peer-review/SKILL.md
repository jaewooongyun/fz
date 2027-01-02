---
name: fz-peer-review
description: >-
  팀원 PR 코드 리뷰. Lead 와 다른 눈이 따로 읽고 합친다. --deep 이면 세 렌즈와 반론까지.
  예: 팀원 PR 리뷰해줘, 피어리뷰, PR 검토 (비사용: 자기 코드 →fz-review, PR 해설 →fz-pr-digest)
user-invocable: true
disable-model-invocation: true
argument-hint: "[PR번호 또는 브랜치명] [--deep] [--post] [--render | --no-render] [--no-curate | --curate-only] [--explain [--light|--deep]]"
allowed-tools: >-
  mcp__plugin_fz_serena__find_symbol,
  mcp__plugin_fz_serena__get_symbols_overview,
  mcp__plugin_fz_serena__find_referencing_symbols,
  mcp__plugin_fz_serena__find_implementations,
  mcp__plugin_fz_serena__activate_project,
  mcp__sequential-thinking__sequentialthinking,
  mcp__context7__resolve-library-id, mcp__plugin_context7_context7__resolve-library-id,
  mcp__context7__query-docs, mcp__plugin_context7_context7__query-docs,
  Bash(git diff *), Bash(git show *), Bash(git rev-parse *), Bash(gh auth status), Bash(gh pr view *), Bash(grep *), Bash(cp *), Bash(cmp *), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/gpt-call.sh*), Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/gpt-call.sh*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/gpt_independent.sh*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/gpt-exec.sh*), Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/gpt-choice.sh*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/skills/fz-peer-review/scripts/*), Read, Grep, Glob, Workflow, Write
metadata:
  provides: [peer-review]
  needs: [none]
  intent-triggers:
    - "피어리뷰|팀원|(?<![A-Za-z])PR(?![A-Za-z]).*리뷰|코멘트.*(가치|달 만한|달만한)|(가치|달 만한|달만한).*코멘트"
    - "peer.?review|teammate|(?<![A-Za-z])PR(?![A-Za-z]).*review|comment.?worth"
---

# /fz-peer-review - 팀원 코드 피어 리뷰

> **행동 원칙**: 팀원의 PR/브랜치를 Lead 와 독립된 다른 눈이 각자 읽고, 두 발견을 병합 규칙(`modules/peer-review-gates.md` § MergeContract)으로 합쳐 근거 있는 이슈만 남긴다. 칭찬할 건 칭찬하고, 지적할 건 근거와 대안을 함께 제시한다.

## 개요

> 기본: Gather → Analyze → Synthesize → Curate → Deliver · `--deep` 은 Analyze 뒤에 Challenge

- **9개 관점**: Architecture Decision, Extensibility, Over-Engineering, Functional Decomposition, Modern API, Dependency Impact, **Refactoring Completeness**, **Concurrency Safety** (동시성 코드 포함 시), **Requirements Alignment**
- **기본**: Lead + 다른 눈 하나. 다른 눈은 GPT 독립 리뷰어이고, 끈 세션 · CLI 없음 · 실행 실패면 새 Claude 다. diff 가 구조를 바꾸면 구조 눈을 하나 더 띄운다(`modules/mode-gate.md` § 몇 명이 보나)
- **깊은 실행(`--deep`)**: 3-렌즈 Workflow(review-arch + review-quality + review-correctness — 전부 opus · `peer-review.js` 가 모델 single source) + 상호 비판 + 반론. 요청할 때만 한다 — PR 이 크다고 권하거나 묻지 않는다
- **Confidence Matrix**: 투표로 편향을 줄인다 (산식은 `modules/peer-review-gates.md` § MergeContract § 9)

```bash
/fz-peer-review 123                   # PR #123 리뷰
/fz-peer-review feature/TKT-1234      # 브랜치 리뷰
/fz-peer-review 123 --deep            # 깊은 실행 — 3-렌즈 + 상호 비판 + 반론
/fz-peer-review 123 --post            # 인라인 라인 앵커로 리뷰 게시
/fz-peer-review 123 --no-render          # 렌더 끔 — 리포트·코멘트를 직접 쓴다 (기본은 켬 · --render 는 생략 가능) · Curate 도 끈다
/fz-peer-review 123 --no-curate          # Curate 끔 — 후보를 고르지 않고 렌더한다(옛 경로)
/fz-peer-review 123 --explain         # 리뷰 후 해설 — 기능 흐름 + 동작↔코드 1:1 (Tutor, ~20-30K)
/fz-peer-review 123 --explain --light # 리뷰 후 해설 — Before/After 중심 (Standard, ~5-8K)
/fz-peer-review 123 --explain --deep  # 리뷰 후 해설 — 기술 원리 + 학습 포인트 (Deep, ~10-15K)
```

### 플래그 해석 규칙 (--explain 동반 시)

`--explain` 뒤에 오는 `--light` · `--deep`은 **해설 티어**를 지정한다. 리뷰 깊이가 아니다. 리뷰는 끝에 표의 `/fz-pr-digest N` 플래그를 안내한다.

| 입력 | 리뷰 깊이 | 해설 티어 |
|------|----------|----------|
| `--explain` | 기본 | `--tutor` |
| `--explain --light` | 기본 | `--standard` |
| `--explain --deep` | 기본 | `--deep` |
| `--deep --explain --deep` | 깊은 실행 | `--deep` |
| `--deep` (explain 없음) | 깊은 실행 | 해설 없음 |
| `effort <값>` (깊이 인자가 아니다 — 워커 effort · F-1250) | 기본 | 해설 없음 |

## Prerequisites

- 깊은 실행은 네이티브 Workflow 도구 필요 (`workflows/peer-review.js`) — 미가용 시 기본으로 하고 알린다(`modules/peer-review-tiers.md` § 깊이 선택) (⛔ **도구 부재** — 실행 중 실패와 다른 축이다. 실행 중 실패는 `modules/workflow-contract.md` 판별 표)
- ⛔ **GPT 자리마다 직전**(독립 첫 패스 · 깊은 실행의 DA): `gpt-choice.sh decide` 한 줄로 분기한다(`modules/gpt-strategy.md` § 단계 실행 판정) — 갈래마다 할 일은 `modules/mode-gate.md` § 누가 보나다. 못 쓰면 `[GPT 미사용 — 사유]` 를 적고 새 Claude 가 대신한다(아래 § 새 Claude 눈). 호출에 모델·effort 를 적지 않는다

## 참조

| 참조 | 용도 |
|------|------|
| `modules/workflow-contract.md` | Workflow 를 부르는 경우에만(깊은 실행) — 규약 + **실패 복구 사다리 L1~L4** (정본) |
| `modules/cross-validation.md` | 역할 스킬 3-Tier 디스커버리(`scripts/gpt_kinds.py skill-path`), GIT_ROOT 추출 |
| `modules/lead-reasoning.md` | Speculation-to-Fact Fallacy (§1.5) — 리뷰 주장 시 [verified] 태그 |
| `modules/uncertainty-verification.md` | Default-Deny — 증거 없는 finding 차단 |
| `modules/peer-review-gates.md` | Synthesize 검증 게이트 4.4-4.10 전문 |
| `modules/peer-review-inline-anchoring.md` | Deliver `--post` 인라인 앵커 게시 7단계 + 확인 게이트 + 다지점 분할(SSOT). `Write` 선언이 여기서 쓰인다 — 게시 `gh api … -X POST` 는 사전 승인하지 않아 권한 프롬프트를 거친다 |
| `modules/peer-review-finding-anatomy.md` | 발견 서술 원칙 3 + 형태 예시 4종 (필드 위에 얹는 서술 계약) |
| `modules/team-facing-writing.md` | 팀원에게 가는 글(코멘트 · 답글 · PR 본문)의 어조 · 형태 — Comment Style Guide 정본 |
| `scripts/check_comment_worthy.py` | Curate 계약(카드 필드 · E1~E8 · 커버리지) — 렌더러가 `--require-curation` 으로 부른다 |
| `modules/evidence-collection.md` | Gather 2.6-2.8 Evidence Collection 수집 절차 상세 (a~h: old-new-pairs, producer-consumer, deletion, base-patterns, caller-analysis, convention-samples, open-observations, 목표 구조) |
| `modules/stack-skill.md` | 언어 팩 표 — gather 의 risk.json `plugin_refs`(플러그인 참조 문서의 `## 자동 감지 트리거` 표 전체를 조건으로 잰 값 · 그 언어의 팩이 맡는 파일 추가 행만 — 파일별)가 비지 않으면 그 참조 항목을 Read 하고 review.json `pluginRefsRead[{plugin, refs}]` 에 적는다(F-520 · Curate 검사기가 대조) |
| `modules/review-structural-axes.md` | 구조 판정 5축 (fz-review 공유). ⛔ Analyze 전 **Read 후** §3+§4(+§6 craft)를 `args.structuralContext`로 전달 — arch 렌즈에만 주입 |
| `skills/arch-critic/SKILL.md` | 관점 1(Architecture Decision) + 관점 2(Extensibility) |
| `skills/code-auditor/SKILL.md` | 관점 4(Decomposition) + 관점 5(Modern API) + 관점 6(Dependency) + 관점 7(Refactoring) |
| GPT challenger 스킬 | 깊은 실행의 DA · Curate 교차 판정(kind `peer-da`) |
| `schemas/gpt_peer_review_schema.json` | GPT 응답 JSON 구조 |

## Step: Gather (컨텍스트 수집)

오케스트레이터가 직접 수행. `WORK_DIR=${PROJECT_ROOT}/peer-review-{PR_NUMBER}` (현재 작업 디렉토리 기준, 쓰기 불가 시 `/tmp/fz-peer-review/` 폴백).

### WORK_DIR 초기화 (Gather 첫 번째 단계)

```bash
mkdir -p "${WORK_DIR}" && WORK_DIR="$(cd "${WORK_DIR}" && pwd)" && echo "${WORK_DIR}"   # ⛔ 절대경로로 확정 — cwd 는 도구 호출 사이에 리셋된다
```

확인: `WORK_DIR` 경로를 대화 컨텍스트에 명시적으로 기록한다. 이후 모든 파일 저장은 이 경로를 사용한다.

### 0. 사전 점검

```bash
gh auth status  # 성공→gh 사용, 실패→git 폴백 (python3 "${FZ_PLUGIN_ROOT}/scripts/git_prep.py" fetch --repo "$(git rev-parse --show-toplevel)" --remote upstream + git diff)
# --repo 는 절대 경로만 받는다(상대 경로는 exit 10) — 공유 유틸의 GIT_ROOT(지금 폴더에서 찾은 저장소라 리뷰 대상과 다를 수 있다)를 넘기지 않는다
```

### 0.5. PR 브랜치 fetch

`git show pr-{PR}:{FILE}` 직접 참조 및 GPT DA sandbox 제약 우회를 위해 필수. base(`baseRefName`) 원격 추적 ref 도 함께 받는다 — 로컬 base 가 뒤처져도 gather 가 원격 기준으로 모은다(F-253). ⛔ 네트워크 — 사용자가 요청한 리뷰 턴에서만. 원격 선택·계약: 스크립트 머리말
```bash
bash "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/fetch_pr_refs.sh" --target {PR_NUMBER}
```
exit 5 는 코드 호스트 도구가 없거나 인증이 안 돼 head 만 받은 것이다. base 브랜치를 사용자에게 묻고 `--base <브랜치>` 를 붙여 다시 부른다. 그러면 Step 1 은 번호 대신 `--target pr-{PR} --base <원격>/<브랜치> --pr {PR}` 로 부른다(원격은 `FETCH-OK` 줄에 있다). PR 제목 · 본문은 사용자가 준 글을 `requirements.md` 에 적고, 없으면 `[코드 호스트 미조회 — <사유>]` 를 적는다

### 1. 입력 파싱 + diff 수집 — ⛔ 스크립트 1회

```bash
bash "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/gather.sh" \
  --work-dir "${WORK_DIR}" --target {PR번호|브랜치} [--base BRANCH]
```

산출: `diff.patch` · `requirements.md` · `base-behavior.md` + `base/` · `head/`(GPT 독립 첫 패스 입력) · `base-manifest.tsv` · **`review-surface.md`** · `numstat.txt` · `risk.json` · PR 이면 `evidence/ci-status.md`(`skills/fz-peer-review/scripts/ci_status.py` — 첫 줄 `CI 신호: 미실행 N · 확인 불가 M · cross-repo …` · head 의 pull_request 워크플로 중 검사 목록에 없는 것 · 렌더가 리포트 판정 머리에 · F-766) · ⭐ 이동 리팩토링(신규 파일 + 그만큼의 삭제)이면 **`evidence-move-drift.md`** 도 — **동등성과 별개 축**이다(근거: `references/rationale.md` § 이동 드리프트)

⛔ **손으로 나눠 호출하지 않는다.** 병목은 fan-out 이 아니라 Lead 의 순차 도구 호출이다 — 결정론 구간을 한 번에 끝낸다. exit `2` 사용법 · `3` 대상 해석 실패 · `4` 수집 실패 · `6` 낡은 head(다시 fetch 하면 풀린다) — 넷 다 **산출물을 남기지 않는다**(staging 경유). ⛔ exit **`5`** 는 다르다: **base 원본 전건 실패**이고 **산출물을 남긴다**(diff 는 유효하고 origin 근거만 없다). 진행 여부는 Lead 판단, 진행하면 전 issue `origin` 을 `미지정` 으로 둔다 — 나머지 넷처럼 지우지 않는다.

⛔ **`review-surface.md` 를 먼저 읽는다** — `git cherry` 의 `-` 커밋은 대상에서 뺀다(`modules/peer-review-tiers.md` § 리뷰 표면 진단). **읽고 끝내지 않는다 — `review-surface.patch` 를 `reviewSurfacePatchPath` 로 넘긴다**(1차 리뷰 대상 · 전량 `diffPath` 는 부풀림 확인용 보조 — `modules/peer-review-workflow.md` 절차 1). 근거: `references/rationale.md` § 리뷰 표면

⛔ 스크립트는 **원재료까지만** 만든다. `old-new-pairs`·`producer-consumer`·`caller-analysis`·`convention-samples`·`semantic-mapping` 은 Lead 가 채운다 (`modules/peer-review-tiers.md` § canonical set). ⛔ **패턴·일관성 이슈를 낼 때 `convention-samples` 를 건너뛰지 않는다** — 관례를 위반으로 판정하는 것도, 관례 이탈을 지적하는 것도 같은 N:M 카운트를 요구한다.

### 1.5. 요구사항 수집 → `${WORK_DIR}/requirements.md`

PR title/body에서 트래커 티켓 ID 추출 + acceptance criteria 수집. 티켓 조회는 CLAUDE.md 가 선언한 트래커 MCP 가 연결돼 있을 때만(`modules/governance.md` § 팀 스킬 위임).

### 2.5. 판별 방법(oracle) 명시  ⛔ **Gather 2.5** — Synthesize 의 `2.5 PR Intent Alignment` 와 다른 절이다

코드로 확정할 수 없는 주장에는 "무엇을 보면 판별되는지"를 함께 적는다 — 방법을 모르면 그 지적은 판정 불가로 남는다. 깊은 실행의 렌즈는 이슈 스키마의 `oracle` 필수 칸에 쓴다(F-072).

⛔ 배선이 확정돼도 **증상**(사용자에게 무엇으로 보이는지)은 코드에 없을 수 있으므로(근거: `references/rationale.md` § 증상 미확정 · F-285) `severity` 가 `minor` 이상이면 **증상 관측 지점** 두 칸을 채운다. 비면 `suggestion` 강등 (Gate 4.7-S 가 기계 판정): `symptom_screen` = 증상이 보이는 구체 화면·뷰 이름 / `symptom_reach` = 그 화면이 그 상태로 떠 있게 되는 사용자 동작. `화면` 칸은 "값이 흐른다" 가 아니라 **"그 값을 그리는 뷰가 그 시점에 계층에 있는가"** 를 묻는다.

- View 변경 → 시뮬레이터/실기기(+review-quality 집중 지시) · 런타임 순서·타이밍 → DEBUG 로그 캡처 지점 · 서버 계약 → curl 재현

### 2.6. Code Evidence Collection → `${WORK_DIR}/evidence/`

> 참조: `modules/evidence-collection.md` — 수집 절차 상세 (a~d)

```bash
mkdir -p ${WORK_DIR}/evidence
```

무엇을 모으는지는 `modules/peer-review-tiers.md` § 근거 표가 정본이다(깊이마다 요구하는 ID — `requirements` · `base-behavior` 는 작업 폴더 바로 아래, 나머지는 `evidence/<ID>.md`).

### 2.7-2.8. Caller Analysis + Convention Sampling

> 참조: `modules/evidence-collection.md` — 섹션 e (Caller Analysis), 섹션 f (Convention Sampling)
> ⛔ init/DI 패턴 변경이 있는 PR에서 필수 — "선언부만 보고 판단" 방지 · convention 패턴을 위반으로 지적하지 않는다.

### 3. 원본 동작 수집 → `${WORK_DIR}/base-behavior.md`

`git show ${BASE_BRANCH}:${FILE_PATH}`로 변경 함수의 원본 코드를 추출. 에이전트가 origin(regression/pre-existing/improvement)을 판정하는 근거로 사용.
**⛔ 제네릭 설명이 아닌 실제 코드를 포함해야 한다.** 특히 enum throw site, factory method, DI 등 값의 생성 지점은 반드시 코드로 수집.

### 4. ⛔ Fact + Mapping Verification Gate (Gather 완료 검증)

Key Facts + **Mapping Facts** 를 Analyze 전달 전에 **수집과 다른 도구로 교차 확인**. 도구 출력 잘림(grep -A 등) → 검증 없이 전달 시 전 에이전트 동일 오탐.

```
절차:
1. Key Facts + Mapping Facts 작성 (refactoring 시 evidence/semantic-mapping.md atom decomposition 포함, v4.4.0)
2. 각 Fact를 다른 방법으로 재확인. Mapping Fact는 ground truth source 직접 read로 atom-level 재검증 (Mapping Layer SPOF 방어)
3. 불일치 발견 시 수정
4. ⛔ Fact 중 **"0건·부재·전부·~뿐"이 결론인 것**은 `modules/cross-validation.md` §Negative-Result Gate를 **Read 후 적용** — positive control(선언이 실재하는 ref에서 같은 패턴이 non-zero를 내는가) + exit code 판정 + 다중 대상이면 라벨. **0건은 「대상 부재」와 「도구 고장」을 구별하지 못한다.**
```


> 절차 4 를 따로 두는 근거: `references/rationale.md` § 절차 4 를 따로 두는 이유

### 4.5. ⛔ 패턴 변환 감지 (diff에 비동기/네트워크/UI 패턴 변경 포함 시)

diff에 `async/await`, `catch`, 비동기 블록 · 실행 문맥 표시 · 콜백→async 변환(언어별 토큰은 언어 팩의 코드 변환 문서)이 감지되면:
- 대조 규칙을 찍어 읽는다(막히면 Read): `cat "${FZ_PLUGIN_ROOT}/modules/code-transform-validation.md"`
- 변경 전 코드의 스레드/에러 특성 확인 (`git show` 또는 base branch)
- diff의 After 코드가 원본과 동등한 동작을 보장하는지 검증
- 불일치 시 리뷰 코멘트에 "transformation_deviation" 이슈 기록

### 5.5. 깊이 정하기

**명령**: `modules/peer-review-tiers.md` § 깊이 선택(SSOT) — `--options=` 에 사용자가 준 옵션 줄을 그대로 넣는다(없으면 빈 글). `tier.txt` 에 숫자(기본 1 · 깊은 실행 3)와 사유를 쓴다.

상세 절차 (깊이별 순서, evidence 범위): `modules/peer-review-tiers.md` 참조. 실행 기록의 시작은 아래 근거 슬롯 검사가 통과할 때 그 스크립트가 남긴다 — `run_metrics.py start` 를 따로 부르지 않는다(`modules/mode-gate.md` § 기록).

⛔ **브리프** — tier.txt 를 쓴 뒤 · 아래 슬롯 검사 **전에** Lead 가 쓰고 잰다. 목표 절이 있거나 깊은 실행이면 슬롯 검사가 `brief-check.json` 을 요구한다(목표 절 없는 기본 실행은 1 만 쓰고 2 ~ 4 를 건너뛴다). 파일에 넣는 것 · 명령 인자 · exit 뜻 · 저장소 · SHA 는 `modules/evidence-collection.md` § h 브리프 절차(Gather 2.6 에서 읽은 모듈):
1. `${WORK_DIR}/review-perspective.md` — 원문 복사 절만(GPT 독립 첫 패스면 깊이와 무관하게 필수). ⛔ Lead 요약 · 가설 · 발견 · `requirements.md` 전문은 넣지 않는다
2. (깊은 실행) `${WORK_DIR}/intent-context.md` — Workflow `args.intentContext` 로 바이트 그대로 넘길 글
3. `review_brief.py check` → `evidence/brief-check.json` — exit 2 = 판정 불가(⛔ 통과 아님) · 관점 · 의도 글을 고치면 다시 돈다
4. `review_brief.py recent` → `review_brief.py snapshot` → `target-ref/` — exit 2 = 얕은 이력 · git 실패(0건이 아니다)

⛔ 3 · 4 를 도는 실행은 아래 근거 슬롯 검사까지 한 Bash 로 부른다(인자는 `modules/evidence-collection.md` § h 브리프 절차). 앞이 실패하면 뒤는 돌지 않고, 멈춘 검사의 이름과 rc 를 찍는다: `P="${FZ_PLUGIN_ROOT}/scripts"; s=brief_check && python3 "$P/review_brief.py" check … && s=brief_recent && { python3 "$P/review_brief.py" recent … || [ $? -eq 2 ]; } && s=brief_snapshot && python3 "$P/review_brief.py" snapshot … && s=check_evidence_slots && python3 "$P/check_evidence_slots.py" "${WORK_DIR}" --tier {5.5 에서 정한 숫자} || { r=$?; echo "멈춘 검사: $s rc=$r"; (exit $r); }`

⛔ **근거 슬롯 검사** — tier.txt 를 쓴 뒤, Analyze · GPT 독립 패스를 띄우기 **전에** 한 번 부른다. `--tier` 는 방금 정한 값을 적는다(재개 실행의 옛 tier.txt 를 믿지 않는다):
```bash
python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" "${WORK_DIR}" --tier {5.5 에서 정한 숫자}
```
exit `1` 이면 찍힌 슬롯을 채우거나 `evidence/skipped.md` 에 `- <id>: <사유>` 를 적고 다시 부른다(다시 불러도 같은 실행이다) · `2` 는 판정 불가(⛔ 통과 아님). 요구 슬롯은 `modules/peer-review-tiers.md` § 근거 표의 ✓ 이고, `evidence/tools.md` 첫 줄(심볼 도구 상태 · 리뷰 대상 SHA · 선택 도구 상태 — 형식 `modules/tool-status.md`)과 `caller-analysis.md` 의 `## 호출` · `## 구현` 도 본다 — 절차 `modules/evidence-collection.md`

#### Few-shot
```
BAD: 1,500줄 PR → 크다는 이유로 깊은 실행을 권하거나 묻는다
GOOD: 1,500줄 PR → 기본(Lead + 다른 눈 · 구조 신호면 구조 눈 추가) → 사용자가 `--deep` 을 말하면 그때 깊은 실행
```

#### Gate 5.5: 깊이 정함
- [ ] 깊이 선택 명령이 exit 0 이고 `notice` 가 있으면 사용자에게 전했는가?
- [ ] 숫자와 사유를 tier.txt 에 기록?
- [ ] `check_evidence_slots.py --tier` exit 0?

## Step: Analyze (독립 리뷰, 병렬)

깊이에 따라 누가 보는지가 달라진다(`modules/peer-review-tiers.md` § 구성). 기본은 바로 아래 절이고, 깊은 실행은 그 뒤의 시퀀스를 따른다.

### 기본 — Lead 와 다른 눈
- `modules/peer-review-tiers.md` § 기본 절차로 간다 + 다른 눈 — GPT 독립 첫 패스(아래 절) 또는 새 Claude 눈. Gate 0 과 Workflow 시퀀스는 깊은 실행의 것이라 건너뛴다.
- lead-findings 쓰기 전에 `modules/review-structural-axes.md` §3 · §4 · §6 · `${WORK_DIR}/evidence-convention.md`(행마다 Gate 4.9 `[관례 이탈]` · F-516) · risk.json `plugin_refs` 가 가리키는 `modules/stack-skill.md` § 언어 팩의 플러그인 참조 항목(F-520)을 읽는다 — 읽지 않고 쓴 발견은 구조 축 · 형제 관례 · 플러그인 참조를 빠뜨린다
- ⊕ **Lead 기각 관찰**(기본 실행 · F-643) — Lead 발견 입력 `${WORK_DIR}/review/lead-findings.json` 에 `issues` 와 함께 `observations[{id, file, line_range, what, reason}]` · `axisCoverage[{axis, status, note}]`(craft 6축 + §3 A~E) · 확인하지 못하고 기댄 전제 `unverifiedPremises[{claim, why, howToMeasure}]` 를 적는다 — 검토했지만 후보로 올리지 않고 기각한 관찰이다(기존 스레드 `curate/existing-threads.json` 을 읽기 **전**에 쓴다 — gather 직후 스레드 본문을 열어 보고 쓰면 고정본은 '스레드 전' 판이 아니고, 파일 시각으로는 가려지지 않는다(F-776) · id 는 issues 와 겹치지 않게). "범위가 같다" · "~뿐이다" · 두 경로가 같다 · 프로브로 봤다로 기각하면 `scope{…}` 에 센 수 · 진입점 · 잰 대상을 적는다 — 없으면 병합기가 거부하고 칸 이름을 알려 준다(못 재면 기각하지 않고 질문으로 올린다). `review_merge.py` 가 disposition exclude 후보(`disposition_reason` = reason · `observation: true`)로 `merged.json` 에 싣고, Curate 커버리지가 그 후보의 처분을 요구해 제외 표(E1~E8)에 오른다. GPT 를 못 썼어도 아래 § GPT 독립 첫 패스의 병합 줄을 `--gpt` 대신 `--gpt-unavailable` 로 부른다. 병합 출력 이름이 `merged.json` 이면 첫 병합본이 옆 `merged-prethread.json` 에 고정된다(같은 diff 재병합은 덮지 않는다 · stderr `PRETHREAD 고정 | 유지 | 교체 | WARN`)

### Orchestrator Bias 방지 규칙 (InputHygiene 계약)

**보장**: Lead의 가설이 판정 근거로 되돌아오지 않는다.

에이전트에게 **가설이 아닌 데이터만** 전달한다. Orchestrator의 해석·추측은 렌즈의 독립성을 파괴한다.

```
⛔ 금지: "이 값은 원래 서버가 주던 것" / "X가 누락된 것 같습니다" / "A·B·C가 영향받을 것"
✅ 허용: "forceUpdate 에서 `_, _` destructuring. evidence/producer-consumer.md 참조"
```

> ⛔ **경로별 구현**(깊은 실행은 브리프 검사 · 기본은 탐지·표시 + 강등 결정식) + `intentContext` 허용/금지 표: `modules/evidence-collection.md` § InputHygiene 참조

**Self-Check**: 프롬프트에 "~인 것 같다" / 내 의견 / 사실 단정 포함 시 → 제거 후 데이터로 대체.

> ⛔ **깊은 실행 상세**(Workflow 시퀀스 · 에이전트 출력 스키마 · Evidence-Only Brief · 합치는 법):
> `modules/peer-review-workflow.md`. 기본 실행은 Workflow 가 없어 **읽지 않는다**(GPT 는 아래 절).

### GPT 독립 첫 패스 (두 깊이 공통)
- **Workflow 직전에** `"${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh peer-independent-review --evidence-root "${WORK_DIR}" --tier {5.5 에서 정한 숫자} --diff {review-surface.patch — 없으면 diff.patch} --base … --head … --deny "${WORK_DIR}" --repo {pr-tree.txt 경로} --deny {그 트리}/AI --deny {그 트리}/docs(있는 것만 · F-785) --requirement "${WORK_DIR}/review-perspective.md" --arm gpt --run-id peer --out-dir "${WORK_DIR}/gpt-independent" [--snapshot "${WORK_DIR}/target-ref"(있을 때)] [--pr-meta {pr-meta.json}] [--rules-index {원문 색인}]` 를 background 로 띄우고(정문이 GPT 전에 근거 폴더 결속(다르거나 없으면 10 · 못 읽으면 11)과 `check_evidence_slots.py --tier`(브리프 결속 포함)를 다시 본다 — 거부 10 · 11 이면 CLI 를 부르지 않았다 · 규칙 레코드 `projectRulesPath` 는 Workflow args 에만 — 런처에 넘기면 exit 11), 두 패스가 끝나면 `python3 "${FZ_PLUGIN_ROOT}/scripts/review_merge.py" --claude {깊은 실행 = "${WORK_DIR}/workflow-result.json"(Workflow 반환 그대로) · 기본 = "${WORK_DIR}/review/lead-findings.json"} {--gpt "${WORK_DIR}/gpt-independent/gpt-{run}.json"({run} = 위 `--run-id` 값) · 못 썼으면 --gpt-unavailable "<사유>"} --diff {런처 --diff 와 같은 파일} --repo {git 루트} --sha {target sha} --base-tree "${WORK_DIR}/base" --evidence-dir "${WORK_DIR}/evidence" --out "${WORK_DIR}/merged.json"` 으로 합친다 — 두 깊이와 GPT 를 못 쓴 실행이 모두 이 한 줄을 쓴다(사유 글 = 런처가 10 ~ 17 로 끝났으면 `exit {n} — {note}` · 18 이면 `GPT 미사용 — {사유}` · ⛔ 병합본은 이 고정 경로 — Curate 후보 원본 · 없으면 렌더가 판정 불가로 멈춘다 · `--base-tree` 는 base 사본의 인용을 base 원문에서 확인하고, `--evidence-dir` 는 근거 문서에만 있는 인용을 확인으로 치지 않고 `evidenceDocQuote` 로 따로 센다 — `base/` 가 없는 실행이면 `--base-tree` 를 뺀다 · F-778 · 저장소를 못 읽으면 `--repo` · `--sha` 대신 `--tree {swarm-tree-<sha>}` — 트리가 없으면 hunk 밖 인용을 head 에서 대조하지 못한다 · F-765). 경로는 **플러그인 루트 기준**이고, Workflow 스크립트는 세션 working directory 밖이면 **사전 복사**한 경로로 부른다
- ⛔ `review-perspective.md` 는 GPT 를 띄우기 전에 Lead 가 쓴다 — 원문 복사 절만(Gather 5.5 브리프 1 · `requirements.md` 전문 금지 · Claude 렌즈 `intentContext`(`intent-context.md`)와 같은 원천). 두 모델이 같은 관점을 받는다(입력 대칭 · F-762). ⛔ Claude 렌즈 발견 · Lead 가설 · 예상 결함은 넣지 않는다(InputHygiene 와 같은 금지 — 독립성). 규칙 원문이 없어도 구조 축(architecture · placement)은 판정한다 — 기준은 GPT 리뷰어 역할 스킬의 `When Project Guidelines Are Absent` 절과 `modules/project-rules.md` § 2
- 순서 · 거부(오염 · 실패 · stale) 규칙 정본: `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서. 깊은 실행의 GPT DA 는 병합 뒤다

### 새 Claude 눈 (기본 실행 · GPT 를 못 쓸 때 + 구조 신호)

`python3 "${FZ_PLUGIN_ROOT}/scripts/mode_gate.py" eyes --diff "${WORK_DIR}/review-surface.patch"`(없으면 `diff.patch`)로 수를 정하고, 필요한 눈을 Lead 분석과 **동시에** 띄운다. 브리프는 `modules/mode-gate.md` § 브리프 그대로다 — 저장소 = {pr-tree.txt 경로}, 요구 = `${WORK_DIR}/review-perspective.md`.

| 언제 | 눈 | 발견 id |
|---|---|---|
| GPT 를 쓰지 못한다 | 코드 눈 `fz:review-correctness` | `fresh:<n>` |
| `eyes` 2 | 구조 눈 `fz:arch-lens` — GPT 를 쓴 세션에서도 | `arch:<n>` |

- Lead 는 제 발견을 `lead-findings.json` 에 먼저 쓴 뒤 눈의 답을 읽는다. 눈의 발견은 위 id 로 같은 파일 `issues` 에 더한다 — `review_merge.py` 가 id 앞부분을 렌즈로 읽어 겹치면 합친다. 끝까지 본 눈은 같은 파일 `eyes` 배열에 적는다(`["fresh", "arch"]` 가운데 본 것만 · 워크플로로 띄웠으면 `"fresh wf_…"` 처럼 실행 번호까지 — 마감 검사가 읽는다). GPT 를 못 썼으면 병합 줄은 `--gpt-unavailable "{사유}"` 다
- 새 Claude 는 같은 계열 모델이다. 다른 모델의 확인으로 적지 않는다(표지 `[fresh-context: claude]`)

## Step: Challenge (상호 비판)

### Cross-Critique Anti-Sycophancy Rule + GPT Devil's Advocate

Anti-Sycophancy 규칙(코드 증거 없는 self-reverse 금지), reverse 판정 절차, DA 호출: `modules/peer-review-workflow.md` § 실행 시퀀스 4 · § Cross-Critique 참조.

---

## Step: Synthesize (종합)

단계 분해로 Confidence Matrix를 계산한다 (산식은 `modules/peer-review-gates.md` § MergeContract § 9). (seq 목록✗ 이면 같은 분해를 표로 직접 쓴다)

### 1. 결측 에이전트 처리

Lead 보정 **불필요** — 실패 에이전트는 `reviews` 에서 이미 빠져 있고 1-review 경로가 실재한다(근거: `references/rationale.md` § 결측 에이전트). ⛔ 셋 미만이면 먼저 `modules/workflow-contract.md` 판별 표 6행(렌즈 결손 — 완주로 세지 않는다)을 따르고, 아래 산식은 사용자가 그 결과를 그대로 쓰기로 한 뒤의 것이다. `reviews.length` 별: 3 → 3-vote / 2 → 3-vote 그대로(빠진 렌즈는 동의하지 않은 것으로 센다 — 둘 다 찾으면 2/3 행 · 하나만 찾으면 1/3 행) / **1 → 투표 불가. 단독 렌즈 결과이므로 Confidence Matrix를 만들지 않고 `[단일 렌즈 — 교차검증 없음]` 태그와 함께 보고하며, 이슈 confidence는 ×0.7 감쇠** / 0 → `mode:'fallback'`(`modules/workflow-contract.md` 판별 표) — 이 투표 산식은 깊은 실행 기준이다(`modules/peer-review-gates.md` § MergeContract § 9)

### 2. Origin 기반 Severity 보정

에이전트가 보고한 `origin` 필드를 기반으로 severity를 보정한다.

| origin | 처리 | 리포트 태그 |
|--------|------|------------|
| regression | severity 유지 (PR이 만든 문제) | — |
| pre-existing | severity cap → suggestion | `[기존 동작 동일]` |
| improvement | **cap 없음** — 에이전트 판정 유지. 보정한 값은 `severity`, 에이전트가 매긴 값은 `severity_lens` 에 **병기**하고 ⛔ **non-blocking**(verdict를 막지 않음) | `[개선 제안]` |
| 미지정 | base-behavior.md 교차 확인 후 Orchestrator 직접 판정 | — |

핵심 원칙: **PR 리뷰는 PR이 만든 변화를 평가한다.**
기존 코드에 이미 있던 패턴을 PR의 결함으로 지적하지 않는다.
개선 가능 여지는 suggestion으로 언급하되, 수정을 강제하지 않는다.

```
BAD: Interactor에서 guard 삭제 → "연결 상태 체크 누락 (regression)" 즉단
     (UseCase에 동일 guard 이동을 확인하지 않음)
GOOD: Interactor guard 삭제 발견 → PR diff 전체 Grep("trackingState")
     → UseCase.connect()에 동일 guard 이동 확인 → origin: relocated → 이슈 DROP
```

### 2.5. PR Intent Alignment Check  ⛔ **Synthesize 2.5** — Gather 의 `2.5 판별 방법(oracle)` 과 다른 절이다

PR title/body/requirements.md의 핵심 의도를 각 regression 이슈와 교차 확인한다. PR이 "기능 제거/전환"을 명시한 경우, 해당 기능의 부수효과(이벤트, 상태 초기화 등) 제거는 의도적일 수 있다.
- 의도적 제거 가능성이 있으면: severity 유지하되 `"[의도 확인 필요]"` 태그 추가
- 원칙: "삭제된 기능의 부수효과까지 PR의 결함으로 단정하지 않는다. 의도 확인이 우선."

### 3. Dedup + 투표

dedup 키는 `modules/peer-review-gates.md` § MergeContract § 3, 투표 산식은 같은 계약 § 9 다(깊이마다 다르다).

**독립성 원칙**: 에이전트가 Gather의 Key Facts를 기반으로 판단하면 독립성 LOW. 에이전트가 직접 파일을 Read하여 판단하면 독립성 HIGH. GPT가 sandbox에서 독립 분석하면 독립성 HIGH. 독립성 LOW 에이전트의 동의는 confidence를 증폭하지 않는다.

### 4. Confidence Matrix 출력

> ⛔ **적용 범위** — Confidence Matrix 를 만드는지는 `modules/peer-review-gates.md` § MergeContract § 9, 절 안 게이트가 기본 실행에도 도는지는 같은 파일 § 기본 실행의 게이트가 정본이다.

```markdown
| # | Issue | Origin | Sev | Arch | Auditor | GPT | DA | Votes | Basis | Final | Decision |
|---|-------|--------|-----|------|---------|-------|----|-------|-------|-------|----------|
```

> Origin 열: `R`(regression), `P`(pre-existing), `I`(improvement). pre-existing → severity cap: suggestion. **`I`는 cap 없음 — `Sev` 열에 `raw→adj` 병기(⛔ `Final` 열은 confidence이므로 어휘 구분), non-blocking**.
> Basis 열: `CV`(code-verified), `IO`(inference-only). IO + 3/3 → [correlated] 태그.
> 관찰 기각은 표가 아니다 · 대안만 겹치면 주장 표가 아니다
> ⛔ 이슈·리포트에 **전수·카운트·부정 주장**("N곳"·"사용처 0건"·"형제 5/5"·"나머지는")이 있으면 `modules/cross-validation.md` §Coverage Gate를 **Read 후 실행** — 전체 N / 분석 M 비율 보고. ⛔ 그중 **부정 주장(0건·부재)** 은 같은 파일 **§Negative-Result Gate**도 함께 적용한다 — Coverage Gate 는 *범위*(N 중 M)를 보고 Negative-Result Gate 가 *도구 유효성*을 본다. N 자체가 오측정이면 0/0 으로 통과한다. GPT 를 불렀으면 채택률(GPT 지적 가운데 최종 리포트에 실은 수 / N)을 함께 적는다 — 기록이고 판정에 쓰지 않는다. same-model 교차(Stage 2 arch↔quality)는 `guides/agent-team-guide.md` §Same-model Cross-Verify Reflection Rate 정책대로 headline 제외.

### 4.4-4.10. Verification Gates

⛔ 게이트마다 아래 조건을 보고, 조건이 맞은 게이트를 돌리기 직전에 `modules/peer-review-gates.md` 에서 그 절만(제목 줄부터 다음 `## ` 앞까지) Read 로 연다. 맞지 않은 게이트의 절은 열지 않는다. 조건의 정본은 그 절이고 아래는 고르기 위한 요지다.

| 조건 | 여는 절 제목 |
|---|---|
| Major 이상 INCLUDE 이슈 | `Gate 4.4: Factual Claim Verification` 과 `Gate 4.10: Implication Falsification` |
| API 이름 바꾸기 · 패턴 변환 · 타입 치환이 든 리팩토링 PR | `Gate 4.4-A: Mapping Fidelity Gate` |
| 리포트만이면 Major 이상, `--post` 면 게시할 코멘트 전부 | `Gate 4.5: Line Verification` |
| 컴파일러가 판정하는 주장(경고 · 타입 · 격리)이 있거나 perspective 가 concurrency · sendable 인 이슈 | `Gate 4.6: Compiler-Verifiable Claim Gate` |
| diff 에 class init · 속성 관찰자 변경이 있거나 DI · init · optional 이슈가 있음 | `Gate 4.6.5: Inheritance Chain Impact Gate` |
| guard 누락 · '기존 패턴이 새 코드에 없음' · '발생할 수 있다' 류의 주장이 있거나 perspective 가 architecture · state-management · guard 인 이슈, 그리고 minor 이상 이슈의 증상 관측(4.7-S) | `Gate 4.7: Behavior-Verifiable Claim Gate` |
| regression 이슈 · '있던 X 가 새 코드에 없다' 류의 주장이거나 모듈화 · 리팩토링 PR | `Gate 4.7-A: Deleted Logic Migration Check` |
| 스트림 종료 · onError · 에러 전파 주장이거나 perspective 가 rx-error-propagation · stream-lifecycle | `Gate 4.8: Reactive Error Path Gate` |
| init · DI · API 설계 이슈가 있거나 `evidence-convention.md` 에 행이 있음 | `Gate 4.9: Call-site & Convention Verification` |

마감은 열 게이트의 결과를 모두 받는다. 돌지 않은 게이트는 `-` 로 적는다. 게이트가 끝나면 같은 문서의 § Session-added Assets Application 과 § Checkpoint 를 연다.

> 게이트 실행 전: `synthesized-issues-partial.json` 중간 저장 필수 (compact 방지)

### 5. ⛔ CHECKPOINT — 산출물 저장 (Compact Recovery)

> **⛔ Synthesize 완료 직후, Deliver 단계로 넘어가기 전에 반드시 Write 도구로 저장하세요. 저장 전 대화 출력 금지.**

```
${WORK_DIR}/synthesized-issues.json  — 병합된 이슈 (Dedup+투표+검증 라인 — 투표 산식은 modules/peer-review-gates.md § MergeContract § 9) · Confidence Matrix 를 만들었으면 최상위 matrix(마크다운 문자열)를 함께 싣는다 — dict 모양 {issues, matrix}
${WORK_DIR}/review-index.md          — Compact Recovery 엔트리 포인트
```

⛔ 아래 두 검사는 한 Bash 로 부른다. 둘 다 돌고, 이름과 rc 를 찍고, 하나라도 실패하면 전체가 실패한다: `python3 "${FZ_PLUGIN_ROOT}/scripts/check_synthesized.py" "${WORK_DIR}/synthesized-issues.json"; a=$?; echo "check_synthesized rc=$a"; python3 "${FZ_PLUGIN_ROOT}/scripts/check_symptom_anchor.py" "${WORK_DIR}/synthesized-issues.json"; b=$?; echo "check_symptom_anchor rc=$b"; [ "$a$b" = 00 ]`

⛔ **저장 직후 계약 검사** (F-530 — 생산자 두 모양 · 0건 완결 증거): `python3 "${FZ_PLUGIN_ROOT}/scripts/check_synthesized.py" "${WORK_DIR}/synthesized-issues.json"` → exit 1(별칭 충돌 · id 없음 · 모르는 severity · Votes 2/2 인데 `merged.json` 귀속은 한쪽)이면 고쳐 다시 저장한다. exit 2 는 통과가 아니다 — 0건이면 병합본의 `inputs`(다른 눈 완료 · 입력 0 · 근거 대조)와 `summary`(후보 0→0)가 있어야 한다. 후보를 손으로 뺀 0건은 0건이 아니라 Curate 의 `excluded` 처분 대상이다.

⛔ **저장 직후 Gate 4.7-S 를 기계로 돌린다** (F-285): `python3 "${FZ_PLUGIN_ROOT}/scripts/check_symptom_anchor.py" "${WORK_DIR}/synthesized-issues.json"` → exit 1 이면 그 id 를 `suggestion` 으로 강등하거나 두 칸을 채운다. ⛔ exit 2 는 통과가 아니다(판정 불가). ⛔ `evidence_trace` 가 충실한 것은 통과 근거가 **아니다**.

> review-index.md: Phase + Artifacts 목록 기록. Compact 감지 시 이 파일 읽어 산출물 로드 → 중단 지점 재개.

---

## Step: Curate (코멘트 가치 선별)

> Synthesize CHECKPOINT(5) 뒤 · Deliver 앞에 **기본으로** 돈다. `--no-curate` 면 건너뛴다(렌더는 `--require-curation` 없이) · `--curate-only` 면 Curate 까지 하고 Deliver 앞에서 멈춘다.
> `--no-render` 는 `--no-curate` 를 강제한다 — 손으로 쓴 리포트 머리 줄에 `curate=off(no-render)` 를 남겨 건너뛴 사실이 보이게 한다.
> 계약 정본: `scripts/check_comment_worthy.py` 머리말(카드 필드 · E1~E8 · 커버리지 · covers) · 칸 · 형식 세부(swarm 브리프 · 교차 판정 프롬프트 · 판정 칸 · review.json 머리 · 판정 한계 칸): `modules/peer-review-curate.md` · 어조: `modules/team-facing-writing.md`

1. **카드** — 후보(`${WORK_DIR}/merged.json` 의 `candidates[]` ∪ `synthesized-issues.json` 의 이슈)마다 카드 1장: 카드 id(후보 id) · 한 줄 주장 · 근거(`path:line@<target.sha 접두>`) · kind(bug · structure · quality · intent-question) · 재현 상태 · 같은 path ±3줄의 기존 스레드(`curate/existing-threads.json` — 첫 카드보다 먼저 gather.sh `--threads-only` 로 다시 받는다 — 첫 병합보다 먼저 받은 스레드나 옮겨진 PR 머리는 검사기가 거부한다 · F-910) · 근거 hold 후보는 병합본 후보의 `holdReason`(집계 `summary.holdReasons` · 벗기지 못한 절대 경로 수 `summary.pathWarnings` — 뜻은 `scripts/review_merge.py` 머리말)을 읽고 그 사유를 재검증에서 푼다
2. **재검증** — 카드마다 반박을 시도한다
   - 기본: Lead 가 카드를 하나씩 반박해 보고 결과를 `refute` 에 적는다(Lead 카드)
   - 깊은 실행: 새 맥락 검증자 — `workflows/swarm.js` 를 `agentType: 'fz:review-counter'` 로 부른다(조각 · 브리프 · method · 반환 뒤 심볼 도구 점검 — 공용 읽기 전용 swarm 절: `modules/peer-review-curate.md` § 1). ⛔ 반환 JSON 은 고치지 않고 `${WORK_DIR}/curate/swarm-<n>.json` 에 저장하고 review.json `curate.swarmFiles` 에 그 경로(WORK_DIR 상대)를 적는다 — 검사기는 이 목록 파일의 대상 sha 행만 센다(F-764)
   - 교차 모델 판정(GPT 독립 패스 — 기본 · F-764 · 두 깊이 모두): include 후보 카드 중 GPT 가 찾지 않은 카드를 `gpt-call.sh peer-da --cd {pr-tree.txt 경로} --out "${WORK_DIR}/gpt-crossmodel-result.json" --prompt-file … > "${WORK_DIR}/gpt-crossmodel.wrapper.log" 2>&1` **1회**로 묶어 보낸다 — `gpt-choice.sh decide` 먼저 · 대상 카드 · 프롬프트 · skip 때 기록 · 결과 칸 `crossModel` 은 `modules/peer-review-curate.md` § 2. challenge · reverse · abstain 은 Lead 가 코드 근거로 처분해 `disposition` 에 적는다
   - ⛔ Lead 는 **카드 id 집합 = findings 의 id 집합**인지 대조한다 — 누락 · BLOCKED · 예산 부족 카드는 코멘트로 두지 않고 ③ 질문 또는 excluded(E1)로 보낸다. `refute` 칸에 swarm run id 를 인용한다
3. **판정** — 코멘트 문장을 쓰기 전에 서술 원칙과 어조를 찍어 읽는다(막히면 Read): `cat "${FZ_PLUGIN_ROOT}/modules/peer-review-finding-anatomy.md" "${FZ_PLUGIN_ROOT}/modules/team-facing-writing.md"` — 실제 PR 리뷰에서 얻은 규칙이다. 표와 줄 근거는 리포트 본문과 `evidence` 칸에 두고 코멘트는 코드 펜스 밖 산문 4줄 이하로 쓴다. 카드마다 코멘트 또는 제외. 코멘트는 review.json `issues[]`, 제외는 `excluded[]`(`{id, what, code, reason}`) — 칸 목록과 붙는 조건(`premiseCheck` · `judgedBy` · `cannotJudge` · `scope` · `targetFit` · `conventionBasis` · `suggestionVerdict` · `citeExpect` · `chain` · `severity_basis` · `base_quote` …)은 `modules/peer-review-curate.md` § 3. 같은 결함을 여러 후보가 말하면 `covers` 로 묶는다(한 후보는 소유자 하나) · 제외 코드 E1~E8 의 뜻은 검사기 머리말이 정본이다
4. **review.json 머리** — `target` · `meta.base_sha` · `candidates` · `gptPass` · `premiseChecks` · `runtimeAxes` · `pluginRefsRead` · `fileDispositions` · `matrix` · `strengthGaps` · 깊은 실행이면 `curate.swarmFiles` — 칸과 원천은 `modules/peer-review-curate.md` § 4
5. **검사** — `python3 "${FZ_PLUGIN_ROOT}/scripts/check_comment_worthy.py" "${WORK_DIR}/review.json"` 이 exit 0 이어야 Deliver 로 간다(렌더러가 `--require-curation` 으로 같은 검사를 한 번 더 한다). exit 1 은 고친다 · exit 2 는 판정 불가다(⛔ 통과 아님 — tier.txt · target · 후보 원본 · GPT 병합본을 확인한다)

#### Gate Curate
- [ ] (깊은 실행) 카드 id 집합 = 재검증 findings id 집합? 누락 · BLOCKED 는 ③ 또는 E1 로 보냈는가?
- [ ] (GPT 독립 패스) GPT 가 찾지 않은 include 카드마다 `crossModel` 이 있는가? challenge · reverse · abstain 은 `disposition` 까지?
- [ ] 코멘트 문장을 쓰기 전에 두 문서를 읽었는가?
- [ ] `check_comment_worthy.py` exit 0?

---

## Step: Deliver (전달)

⛔ 카드 검사 · 테스트 실행 검사 · 렌더는 한 Bash 로 부른다. 앞이 실패하면 뒤는 돌지 않고, 멈춘 검사의 이름과 rc 를 찍는다: `s=check_comment_worthy && python3 "${FZ_PLUGIN_ROOT}/scripts/check_comment_worthy.py" "${WORK_DIR}/review.json" && s=check_evidence_slots && python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" "${WORK_DIR}" --test-run --tier {tier.txt 숫자} && s=render_review && python3 "${FZ_PLUGIN_ROOT}/scripts/render_review.py" --review "${WORK_DIR}/review.json" --diff "${WORK_DIR}/diff.patch" --out-dir "${WORK_DIR}" --require-curation || { r=$?; echo "멈춘 검사: $s rc=$r"; (exit $r); }` 이 꼴은 기본 경로다. `--no-curate` 면 카드 검사와 `--require-curation` 을 빼고, `--no-render` 면 렌더와 카드 검사를 뺀다. 게시 직전 렌더에는 아래의 `--head-sha` 를, 프로젝트 응답 언어가 한국어면 `--lang ko` 를 붙인다.

⛔ 렌더 · 게시 전에 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" "${WORK_DIR}" --test-run --tier {tier.txt 숫자}` 가 exit 0 이어야 한다 — PR 이 더한 · 고친 테스트(`risk.json` `pr_tests`)를 돌린 결과 `review.json` `testRun` 또는 skipped `- test-run: <사유>` (F-580 · 절차 `modules/peer-review-tiers.md`)

### Comment Style Guide (PR 코멘트 톤)

정본: `modules/team-facing-writing.md` — 단정하지 않는다 · 코드 펜스 밖 산문 4줄 이하 · 왜 중요한지 한 줄 · 마무리는 확인 요청이나 질문. ⛔ 칭찬으로 지적을 감싸는 틀은 쓰지 않는다(실제 장점은 리포트 「긍정적 측면」에).

### 출력 전략: 대화 vs 문서 분리

#### 대화 출력 (항상)

Confidence Matrix(생성 경로는 `modules/peer-review-gates.md` § MergeContract § 9) → Major 이슈(file:line + What/Impact/Evidence/Suggestion) → Minor(2-3줄) → 긍정적 측면(3-5줄) → 최종 판정 + Severity 보정 근거

#### ⛔ CHECKPOINT — 문서 출력 (Deliver 완료 전 반드시 저장)

> **⛔ 대화 출력 전에 반드시 Write 도구로 아래 파일들을 저장하세요. 저장 완료 후 사용자에게 경로를 안내합니다.** ⛔ 쓰기 경로는 **항상 절대경로**다 — cwd 는 도구 호출 사이에 리셋되므로 상대경로는 그때의 cwd(팀 레포·PR 워크트리)에 착지한다. ⛔ **종료 전** 리뷰에 쓴 레포와 PR 워크트리 각각에 `python3 "${FZ_PLUGIN_ROOT}/scripts/git_prep.py" status --repo <절대경로>` 를 1회 실행한다(`git status --porcelain` 의 출력과 종료 코드를 그대로 낸다) — 경로는 `git rev-parse --show-toplevel` 로 얻은 절대값이어야 하고, ⛔ **이 검사에는** `${GIT_ROOT}` 를 쓰지 않는다(공유 유틸은 지금 폴더에서 저장소를 찾으므로 검사 자체가 cwd 의존이 된다). `??` 에 `review-report.md`·`pr-comments.md`·`*-result.json` 이 보이면 산출물 오착지다. ⛔ 출력이 비어도 **exit code 를 본다** — `fatal: not a git repository` 는 clean 이 아니라 측정 실패다(`modules/cross-validation.md` § Negative-Result Gate).
> ```
> 📁 산출물 저장: ${WORK_DIR}/
>    ├── review-report.md
>    └── pr-comments.md
> ```

- `${WORK_DIR}/review-report.md` — 통합 보고서. 이슈별 필수 필드: `File:line` | Origin | Confidence | Found-by | What(WHY 포함) | Suggestion
  서술 형태(인과가 한 문장으로 안 끝나는 결함): `modules/peer-review-finding-anatomy.md` — 필드 나열이 아니라 원칙. 결함마다 인과의 모양이 다르다

- `${WORK_DIR}/pr-comments.md` — 이슈별 부드러운 톤 PR 코멘트 모음 (복사/붙여넣기용)
- `${WORK_DIR}/*-result.json` — 에이전트/GPT 원본 결과
- ⊕ 기본으로(`--render` 생략 가능) 리포트·코멘트를 따로 쓰지 않는다 — 판정·문장만 `${WORK_DIR}/review.json` 에 쓰고 `python3 "${FZ_PLUGIN_ROOT}/scripts/render_review.py" --review "${WORK_DIR}/review.json" --diff "${WORK_DIR}/diff.patch" --out-dir "${WORK_DIR}" --require-curation` 가 위 두 문서와 `payload.json` · `render-preview.json` 을 만든다(`--require-curation` 은 기본 경로 — `--no-curate` 일 때만 뺀다 · Curate 계약 위반이면 렌더가 파일 없이 멈춘다)(줄 앵커는 `scripts/diff_anchors.py` · 입력 형식은 렌더러 머리말). ⛔ 위 두 문서를 손으로 다시 쓰지 않는다 — 렌더러 출력이 단일 출처다. `--no-render` 면 렌더러를 부르지 않고 두 문서를 직접 쓴다(옛 경로)
  - ⊕ 판정 한계 칸(렌더러가 절로 그린다 — 요약해 옮겨 쓰지 않는다): `unverifiedPremises` · `axisCoverage` · 외부 렌즈의 `alternatives` · `recommended` · `dismissed` — 원천과 규칙은 `modules/peer-review-curate.md` § 5
  - ⊕ 기존 스레드 대비 독립 발견(F-643): `curate/existing-threads.json` 에 diff 줄 스레드가 있으면 렌더러가 `merged-prethread.json`(스레드를 읽기 전 첫 병합본)과 대조해 `## 기존 스레드 대비 독립 발견`(스레드 id → 사전 후보 id | 관찰 id | 근접만 id | 없음 · 집계 줄)을 그린다 — 손으로 세지 않는다. 짝은 Curate 의 E5(duplicateOf = 그 스레드)다 — 같은 path ±3줄이어도 E5 짝이 없는 후보는 '근접만' 으로 따로 세고 독립 발견으로 치지 않는다(F-776). 고정본이 없거나 읽지 못하면 '셀 수 없음' 한 줄이다(없음으로 세지 않는다) · 이 절은 리포트(로컬)에만 있고 게시 body 에서는 빠진다(내부 측정)

#### --post 시 — 인라인 앵커 게시

발견을 PR 대화창이 아니라 **코드 라인 옆**(Files changed)에 붙인다. 7단계 절차·실패 대응·다지점 분할 전문: `modules/peer-review-inline-anchoring.md`

`앵커 계산(scripts/diff_anchors.py) → 구간 선택(Lead) → non_anchorable은 본문 인용 → payload(top-level body = **review-report.md 전문**) → ⛔확인 게이트 → gh api …/pulls/{N}/reviews → 착지 검증(skills/fz-peer-review/scripts/verify_landing.py — 판정만. ⛔UNVERIFIED 는 삭제·재게시 금지 · MISMATCH 삭제·재게시는 사용자 확인 뒤)`
> ⊕ 렌더(기본)와 함께면 앵커 계산부터 payload 조립까지 렌더러가 끝낸다 — 겹치는 hunk 는 review.json 의 site `pick` 으로 Lead 가 고르고(없으면 렌더러가 거부한다), `render-preview.json` 의 `reasons` 가 아래 확인 게이트 (a)(b)(c) 다. 게시·착지 검증은 그대로다
> ⛔ 게시 직전 렌더는 `--head-sha "$(gh pr view {N} --json headRefOid -q .headRefOid)"` 를 붙인다 — 리뷰 대상 sha 와 다르면 렌더러가 거부한다(F-068 · 리뷰 중 force-push). 인라인 코멘트 전건의 site 에 `expect` 가 있어야 한다(Gate 4.5 · F-069). 프로젝트 응답 언어가 한국어면 `--lang ko`(F-020 — 사용자 대면 산출물 언어)

> ⛔ **확인 게이트** — 미리보기는 항상 출력한다. 셋 중 하나면 `AskUserQuestion` 으로 승인받은 뒤 게시한다: (a) `event ≠ COMMENT` (b) `non_anchorable` 대체 발생 — 대체 형식은 `modules/peer-review-inline-anchoring.md` 5절(코드블록 인용 + `file:line`)을 Read 해 따른다 (c) 겹치는 hunk 복수로 Lead가 구간 선택 (F-073).
> ⛔ 게시 경로는 `gh api` 하나다 — `comments[]` 에 `start_line`·`start_side`·`side` 를 넣지 못하는 게시 도구로 바꾸면 범위 하이라이트·LEFT 앵커가 안 된다(근거: `modules/peer-review-inline-anchoring.md` § 6) 게시 실행). `allowed-tools` 는 gh 의 조회 꼴(`gh auth status` · `gh pr view`)만 사전 승인하고, 게시 POST 는 쓰기라 권한 프롬프트를 거친다. 고정 트리 · 원격 가져오기 · 종료 전 상태 조회는 인자를 검사하는 `scripts/git_prep.py` 를 거친다.

---

## Few-shot 예시

```
BAD (작업 컨텍스트 오염):
팀원 PR 리뷰에 PR 브랜치 체크아웃 / 브랜치 전환 → 사용자 미커밋 변경·빌드 캐시 손실.

GOOD:
git worktree add ../shop-app-pr-<N> pr-<N> → 격리 디렉토리에서 리뷰 → 현재 컨텍스트 보존.
```

## Boundaries

**Will**:
- 팀원 PR/브랜치 피어 리뷰
- Lead · GPT(또는 새 Claude) 교차 + Confidence Matrix 투표 (산식은 `modules/peer-review-gates.md` § MergeContract § 9)
- GPT Devil's Advocate로 편향 보정
- 인라인 라인 앵커 리뷰 게시 (`--post`)
**Will Not**:
- 코드를 직접 수정하지 않음 (리뷰만 수행)
- 자기 코드 리뷰 (→ `/fz-review`)
- GPT CLI 직접 호출 (→ 정문 `scripts/gpt-call.sh <kind>` 경유 — § GPT 독립 첫 패스)
- Safety/메모리/동시성 심층 분석 (→ CLAUDE.md `## Code Conventions` 위임)
- ⛔ **standalone Agent() 호출 금지** (예외 = § 새 Claude 눈의 두 눈) — Gather 의 evidence 수집과 깊은 실행의 Analyze는 `workflows/peer-review.js` Workflow로 실행 (결정적 스크립트, agentType `fz:`). Lead는 reviews/issues 반환을 Synthesize로 통합. 서로 독립인 조각 검사(발견 · 주장마다 PR head SHA 의 고정 트리로 판정 가능)를 따로 돌릴 때도(선택) standalone Agent() 가 아니라 peer-review.js 반환 **뒤에** `workflows/swarm.js` 를 부른다 — 준비 · 고정 트리 · 호출은 `modules/workflow-contract.md` 공용 읽기 전용 swarm 절 그대로다.
## 에러 대응

코드 호스트 도구 없음 · 인증 실패→git 폴백(§ 0.5 의 exit 5 갈래), 깊은 실행의 Workflow 실패→`modules/workflow-contract.md` 판별 표(깊이를 스스로 내리지 않는다), **GPT 실패→(깊은 실행) GPT 열을 빼고 렌즈 투표 진행 · (기본) 새 Claude 눈이 대신한다. ⛔ 그것도 띄우지 못하면 Lead 단독 = 강등이다(`modules/peer-review-gates.md` § MergeContract § 9 강등 행). ⛔`GATE-FAIL`/exit≠0 은 **측정 실패**이지 "이슈 0건" 이 아니다** — 단 exit 18(`GPT-OFF`)은 실패가 아니라 GPT 미사용이다 — `[GPT 미사용 — 사유]` 를 적고 새 Claude 눈으로 간다(`modules/gpt-strategy.md` § GPT 미사용), GPT timeout→재시도 1회 후 skip, 심볼 도구 없음 · 실패→호출자 분석의 호출 · 구현을 `git grep … pr-{PR}` 로만 하고 상태 첫 줄에 `[Serena 미사용 — 사유]`, diff 가 커도 크기로 묻지 않는다 — 열지 못한 파일은 줄 수와 상관없이 review.json `fileDispositions` 에 `skipped` 와 사유로 남긴다(`modules/peer-review-curate.md` § 4 · 리포트가 '열지 못한 파일' 로 그린다).

## Completion → Next
`--post`로 PR 게시. `--explain` 이면 보고 끝에 해설 명령을 안내한다(§ 플래그 해석 규칙). Deliver(문서 저장 · `--post` 게시와 착지 검증 포함)가 끝나면 마감한다 — `python3 "${FZ_PLUGIN_ROOT}/scripts/stage_close.py" peer --work-dir "${WORK_DIR}" -- --gate-issues 4.4=1 --gate-issues 4.4-A=- --gate-issues 4.5=0 --gate-issues 4.6=- --gate-issues 4.6.5=- --gate-issues 4.7=0 --gate-issues 4.7-A=- --gate-issues 4.8=- --gate-issues 4.9=0 --gate-issues 4.10=0`(플래그를 Gate 마다 반복한다) 가 산출물 검사를 모두 돌리고 통과하면 실행 기록을 닫는다(Gate 4.4~4.10 가운데 돈 Gate 마다 그 Gate 가 강등 · 기각한 이슈 수 — 0 은 돈 Gate 만 · 돌지 않은 Gate 는 `<Gate>=-` · 산출물에 Gate 별 수가 없어 손으로 넘긴다 · 시작을 남긴 근거 슬롯 검사와 같은 작업 폴더 — 다르면 열린 시도를 찾지 못한다 · `modules/mode-gate.md` § 기록).
