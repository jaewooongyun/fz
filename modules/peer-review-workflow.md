# Peer Review — 깊은 실행 (Workflow)

> ⛔ **깊은 실행(`--deep`) 전용.** 기본은 Workflow 를 쓰지 않는다(`modules/peer-review-tiers.md` § 기본 절차) — 여기 있는 것을 `SKILL.md` 에 두면 기본 실행이 매번 읽고 버린다.
>
> ⚠️ **InputHygiene 계약 자체는 전 경로 적용**이다(`SKILL.md § Orchestrator Bias 방지 규칙`). 여기에는 그 계약의 깊은 실행 구현(에이전트 브리프 조립)만 있다.

### 실행 시퀀스 (Workflow)

> Analyze 코어는 `workflows/peer-review.js`가 소유한다 (결정적 스크립트). 규약: `guides/skill-authoring.md` §12.

0. **(기본 — `--gpt-independent` 생략 가능 · `--no-gpt-independent` 로 끈다) GPT 독립 첫 패스 — Workflow 와 동시**(직전 `gpt-choice.sh decide` — `skip` 이면 띄우지 않고 병합은 `--gpt-unavailable` · `modules/gpt-strategy.md` § 단계 실행 판정): `gpt-call.sh peer-independent-review` 를 `skills/fz-peer-review/SKILL.md` § GPT 독립 첫 패스 의 호출 줄 그대로(PR head 고정 트리 `--repo` 포함) **Workflow 호출 전에** background 로 띄운다(정문이 GPT 전에 근거 폴더 결속(`--requirement` 바이트 == 폴더의 `review-perspective.md` 포함) · 슬롯 검사(브리프 결속 포함) — 거부면 CLI 호출 0 · 관점 · 의도 글 · `brief-check.json` · `target-ref/` 는 Gather 5.5 브리프가 슬롯 검사 전에 만든다 — `skills/fz-peer-review/SKILL.md`). 규칙 레코드(`projectRulesPath`)는 Workflow args 에만 준다 — 런처 `--rules-index` 는 지침 원문 색인이다(같은 파일을 넘기면 exit 11). 순서 정본: `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서
0.5. **준비** (Lead · `guides/skill-authoring.md` §12 0단계 — 매 호출 · 경로 판정과 self-contained 확인 포함): `cp {플러그인 루트}/workflows/peer-review.js {WORK_DIR}/peer-review.js && cmp -s {플러그인 루트}/workflows/peer-review.js {WORK_DIR}/peer-review.js` 가 exit 0 일 때만 1 을 부른다 — 비0 이면 L4(⛔ 원본 직접 호출·SOLO 아님)
1. **Workflow 호출** (Lead): `Workflow({ scriptPath: '{WORK_DIR}/peer-review.js', args: { diffPath, intentContext, reviewSurfacePatchPath, reviewSurfacePath, evidencePaths, basePath, structuralContext, effort } })` — `intentContext` 는 `${WORK_DIR}/intent-context.md` 내용을 바이트 그대로(반환 `inputEcho.intentContext` 를 Curate 검사기 · 렌더가 그 파일과 대조한다) · `effort` 는 `mode_gate.py lead-effort` 의 `effort.value`(null 이면 뺀다 · `modules/mode-gate.md` § effort) · `structuralContext`는 `modules/review-structural-axes.md`를 Read해 §3 축 + §4 경계 문구 + §6 craft 축(이 스킬 기본 · 롤백 때는 §3+§4 만)을 담는다 (arch 렌즈에만 들어간다 · 빠뜨리면 오류 없이 구조 판정만 0건이 된다) ⛔ 거부 시 SOLO 폴백 아님: `guides/skill-authoring.md` §12 우회 계약
   - Stage1 3-병렬(arch+quality+correctness) → Stage2 교차(arch↔quality) → Stage3 counter DA — 늘 끝까지 돈다. 호출 수와 재시도 상한은 `modules/peer-review-tiers.md` § 구성 표와 그 아래 줄 · 권위 수치는 `metrics.agentCalls`
   - ⛔ **`reviewSurfacePatchPath` 가 1차다.** `review-surface.patch`(gather 가 만드는 중복 커밋 제외분)가
     있으면 그것을 넘긴다 — 스크립트가 이를 **리뷰 대상**으로 쓰고 `diffPath` 를 부풀림 확인용 보조로 내린다.
     ⛔ **진단 파일만 넘기면 무력하다** — 렌즈는 Bash·git 이 없어 커밋 해시로 hunk 를 필터할 수 없고,
     `review-surface.md` 의 조언("`git show <+ 커밋>`")도 실행할 수 없다 [외부: GPT 리뷰 2026-09-01].
   - `reviewSurfacePath`(`review-surface.md`)는 patch 와 **함께** 넘긴다 — 부풀림 규모를 렌즈가 알면
     전량 diff 에서 나온 발견을 스스로 걸러낼 수 있다. patch 없이 이것만 넘기면 스크립트가 경고를 붙이지만
     그것은 대체물이 아니다.
   - ⛔ **`evidencePaths` 는 파일명 하나가 아니라 gather 산출물 목록에서 조달한다** — 존재하는 것을 전부 넘긴다.
     최소 `evidence-move-drift.md`(이동 리팩토링에서 동등성 데이터 `old-new-pairs.md` 와 **다른 축**) ·
     `evidence-convention.md`(형제 관례 대조 — 바뀐 클로저가 형제가 모두 가진 guard 조건을 빠뜨린 자리 · F-516) ·
     `base-behavior.md`(base 동작 요약) · `old-new-pairs.md` · `convention-samples.md` · `caller-analysis.md` · `open-observations.md`(판정하지 않은 관찰 — 깊은 실행 필수 슬롯 · F-105) · 있으면 `target-ref/`(목표 구조 닻 · 최근 추가 본문 — GPT `--snapshot` 과 같은 폴더 · 입력 대칭).
     gather 가 쓰는 산출물 이름은 이 목록에 있어야 한다 — `tests/fixtures/peer-review/gather-evidence-wiring/run.sh` 가 대조한다(F-055).
     만들고 안 넘기면 무력하다 (실측: `evidence-brief/` 를 넘기니 렌즈들이 인용했다).
     ⚠️ 파일명을 하나만 열거하면 같은 스크립트가 만드는 **형제 산출물이 조용히 빠진다** — `review-surface.md`
     가 정확히 그렇게 누락돼 있었다.
   - base 원본은 Gather에서 prefetch하여 `basePath`로 전달 — 에이전트가 SendMessage로 요청하지 않는다 (채널 우선순위 원칙, `agent-team-guide.md` §2)
2. **반환 처리**: `mode:'workflow'` → 반환 JSON 을 고치지 않고 `${WORK_DIR}/workflow-result.json` 에 저장한다(병합 `--claude` 입력 · `inputEcho.intentContext` 포함) → reviews/issues를 Synthesize Step 입력으로. `metrics.nullCount` 가 1 이상이거나 `stagesCompleted` 가 3 미만이면 렌즈가 빠진 것이다 — 완주로 세지 않고 `guides/skill-authoring.md` §12 판별 표 6행을 따른다. `mode:'fallback'` 이거나 실패했으면 `guides/skill-authoring.md` §12 판별 표를 따른다.
2.5. **심볼 도구 점검** (Lead · `mode:'workflow'` 반환 뒤): `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --wf {runId 폴더명} --tools-md "${WORK_DIR}/evidence/tools.md"` — exit 1 · 2 는 통과가 아니다 · 낱말마다 할 일은 `modules/symbol-tools-audit.md`
3. **병합** (Lead · 두 패스가 끝난 뒤): `scripts/review_merge.py` 를 `skills/fz-peer-review/SKILL.md` § GPT 독립 첫 패스의 병합 줄 그대로 부른다(`--claude "${WORK_DIR}/workflow-result.json"`). challenger 를 따로 부르지 않는다. `--no-gpt-independent` 면 병합 대신 `modules/peer-review-tiers.md` § GPT Analyze 호출로 challenger 를 부르고 결과(`gpt-challenger-result.json`)를 Confidence Matrix 의 GPT 열에 쓴다. GPT 는 늘 Lead 가 부른다(⛔ 스크립트 안에서 다른 공급자를 띄우지 않는다)
3.5. **돌려 본다** (Lead · Workflow 와 병렬 가능): launch smoke 와 PR 테스트 — `modules/peer-review-tiers.md` § 기본 절차 '돌려 본다' 의 두 줄 그대로
4. **GPT DA ×1** (Lead · 병합 뒤): kind `peer-da` — `gpt-call.sh peer-da --cd "$(cat "${WORK_DIR}/pr-tree.txt")" --out "${WORK_DIR}/gpt-da-result.json" --prompt-file …`(challenger 결과를 덮지 않는다). 프롬프트는 `modules/fz-gpt-subcommands-aux.md` § final 의 DA 모드 형태(이슈 목록 · agree|challenge|supplement|reverse), 역할과 스키마는 kind 가 정한다. 현재 브랜치가 PR head 가 아니면 프롬프트에 "diff 기준" 경고를 넣고, reverse 는 `git show pr-{PR}:{file}` 로 다시 확인한다. 판정마다 할 일은 `modules/peer-review-gates.md` § MergeContract § 6 이다
5. **Deliver 전** (Lead): `modules/peer-review-tiers.md` § 기본 절차 Deliver 의 `launch_smoke.py --check-report` 와 `check_evidence_slots.py --test-run --tier 3` — 둘 다 exit 0 이어야 한다

> 산출물 계약(Confidence Matrix, origin severity 보정, confidence<80 미보고, dedup+투표)은 Synthesize Step에 보존 — Matrix·투표 산식은 `modules/peer-review-gates.md` § MergeContract § 9. metrics는 Lead가 저장소 밖 로그 `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md` §5.7 fz-peer-review 테이블에 기록(규약: `experiment-log.md` 머리 문단).
> ⊕ `args.preserveLowConfidence`(기본 on — `false` 로 끈다)가 켜진 호출은 위 계약의 확신도 미달 항목을 버리지 않고 hold 로 둔다(`[후보 보존]` — `modules/peer-review-gates.md` §10).

### 에이전트 출력 스키마

`{issues[], strengths[], overall_assessment}` — `workflows/peer-review.js`의 `PeerReviewSchema` required와 동일. 상세 필드는 arch-critic/code-auditor SKILL.md 참조.
스크립트가 반환 시 `agent` 키를 주입하므로 Lead가 받는 형태는 `{agent, issues[], strengths[], overall_assessment}`이다.

**Per-Agent 품질 원칙**: 시니어 엔지니어가 PR 코멘트로 달 만한 이슈만 보고한다. 이슈 0개도 유효한 결과다.
자체 confidence 80% 미만이면 보고하지 않는다. description ≤400chars (WHY 필수), suggestion ≤300chars, strengths ≤3. `challenges` 키는 GPT DA 전용 (기본값 `[]`).
WHY: 이슈 수가 많으면 리뷰어 피로가 증가하고, 진짜 문제가 marginal finding에 묻힌다.
> ⊕ `args.preserveLowConfidence`(기본 on — `false` 로 끈다)가 켜져 있으면 워크플로가 렌즈 프롬프트의 이 임계를 `[후보 보존]` 문장으로 바꾼다 — 렌즈는 confidence 를 값으로 달아 보고하고, 게시 여부는 병합이 정한다(`modules/peer-review-gates.md` §10).

### 교차 · 반론 결과

Stage2 는 arch↔quality 가 id 로 서로의 severity 를 조정한다(correctness 불참 · false_positive 는 실측 인용 필수). Stage3 은 review-counter 가 issues 에 반론하고 strengths 에 도전한다. 교차는 고정 1-pass 다. 시작할 때 agent call 6 이 더 든다고 한 줄로 알린다.

**반환 소비**: `{ mode, tier, stage2Ran, stage3Ran, reviews, issues, crossAdjustments, crossCoverage, strengthChallenges, catalogHits, distribution, inputEcho, metrics }` — ⛔ `counter` 키는 **없다**(`peer-review.js` 상단 API 계약 주석). DA 산출은 `strengthChallenges`로 온다
- `stage2Ran` · `stage3Ran` → `false` 면 교차 · 반론이 돌지 않은 것이다. 그 열을 "미수행" 으로 적는다(`modules/peer-review-gates.md` § MergeContract § 9). 필드가 없으면 스크립트가 옛 버전이다
- `crossAdjustments{archOnPeers,qualityOnPeers}` → 교차 severity 조정을 Confidence Matrix에 반영. ⛔ `crossVerdict: contested`(두 렌즈 판정 갈림) 처리는 `modules/peer-review-gates.md` § MergeContract § 9
- **`strengthChallenges`** → counter의 strengths 반례. `target`이 가리키는 "정상 판정"을 재검토 → 유효하면 신규 이슈 승격(confidence 70) 또는 해당 strength 제거. ⛔ 생략하면 Stage3 산출이 버려진다

### Evidence-Only Brief (에이전트 브리핑)

**Evidence-Only Brief Template**:
```
[Goal] {관점}에서 독립 이슈 발굴
[Data] diff.patch + evidence/*.md + requirements.md + base-behavior.md
[Constraints]
- 피어 참조 금지, max 10, origin 필수, 추론 아닌 코드 증거 기반만
- ⛔ init/DI 이슈 시: evidence/caller-analysis.md 필수 확인 — "호출자가 어떤 타입을 알아야 하는가?"
- ⛔ 패턴 이슈 시: evidence/convention-samples.md 필수 확인 — "프로젝트 convention과 일치하는가?"
- ⛔ mapping/equivalence claim (v4.4.0): evidence/semantic-mapping.md 필수 입력 — Lead 요약 문장이 아닌 raw source + atom table을 직접 read. mapping_status가 lossy/unverified인 항목은 별도 highlight
- Convention 패턴(3+ 모듈 동일)을 위반으로 판정하지 않는다 (suggestion까지만 허용)
```

### Cross-Critique Anti-Sycophancy Rule

> PR 교훈: Sonnet(QUAL-4)이 코드 증거 있는 정답을 제시했으나, Opus(ARCH-1)의 "아키텍처 원칙상" 이론적 주장에 self-reverse. 유일하게 맞는 판단이 탈락.

⛔ **코드 증거 없이 피어의 이론적 주장에 self-reverse 금지.**

- challenge/reverse 시 **코드 증거** (file:line + 실제 코드) 필수
- 자신의 finding 철회는 피어가 **caller 코드 또는 convention 증거**를 제시한 경우에만
- "아키텍처 원칙상 X" (이론) vs "호출 구조를 보면 Y" (실증) → 실증 우선

```
BAD: ARCH-1 "DIP 위반" → QUAL-4 "맞습니다, 철회합니다" (증거 없는 동조)
GOOD: ARCH-1 "DIP 위반" → QUAL-4 "caller-analysis.md를 보면 default 없는 쪽이
      오히려 ViewModel에서 더 많은 concrete 타입을 참조합니다" (증거 기반 보완)
```

### 타임아웃

에이전트별 타임아웃 수치(review-arch/quality 5분, GPT 3분, 전체 15분)는 **운영 목표이지 배선이 아니다** — `workflows/peer-review.js`에 timeout 구현이 없다(grep 0건). 스톨은 Lead가 관측해 판단한다.
타임아웃 항목은 `parallelWithRetry`가 1회 순차 재시도하고, 그래도 null이면 `reviews`에서 제외된다 — ⛔ `agent_status` 필드는 `PeerReviewSchema`에 없으므로 Lead 보정 대상이 아니다.
