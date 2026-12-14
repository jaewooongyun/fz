# Peer Review — Tier 2/3 Workflow 실행

> ⛔ **Tier 2/3 전용.** Tier 0/1 은 **Workflow(sub-agent)를 쓰지 않는다** — Tier 0 은 GPT 호출도 없고, Tier 1 의 GPT 는 독립 첫 패스 또는 challenger 1회다(`skills/fz-peer-review/SKILL.md` Tier 1 · 실행 판정은 `modules/gpt-strategy.md` § 단계 실행 판정) —
> 여기 있는 것을 한 번도 쓰지 않는다. `SKILL.md` 에 두면 경량 경로가 매 리뷰마다 읽고 버린다.
>
> 추출 근거(2026-08-26): S8 파일럿에서 경량 경로 비용이 병목으로 지목됐고, Tier 0/1 필수 read-set 이
> 2,045줄까지 커진 상태였다. 이 파일은 **Tier 2/3 read-set 에만** 들어간다.
>
> ⚠️ **InputHygiene 계약 자체는 전 경로 적용**이다(`SKILL.md § Orchestrator Bias 방지 규칙`).
> 여기 옮긴 것은 그 계약의 **Tier 2/3 구현**(에이전트 브리프 조립)뿐이다 — 계약을 옮긴 것이 아니다.

### Tier 2/3 실행 시퀀스 (Workflow)

> TEAM(TeamCreate+SendMessage) → 네이티브 Workflow 전환 (Wave 4). Analyze 코어는 `workflows/peer-review.js`가 소유한다 (결정적 스크립트 — P2P SendMessage 없음). 규약: `guides/skill-authoring.md` §12.

0. **(기본 — `--gpt-independent` 생략 가능 · `--no-gpt-independent` 로 끈다) GPT 독립 첫 패스 — Workflow 와 동시**(직전 `gpt-choice.sh decide` — `skip` 이면 띄우지 않고 병합은 `--gpt-unavailable` · `modules/gpt-strategy.md` § 단계 실행 판정): `"${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh peer-independent-review --evidence-root "${WORK_DIR}" --tier {5.5 에서 정한 Tier} --diff {review-surface.patch — 없으면 diff.patch} --base … --head … --deny "${WORK_DIR}" --requirement "${WORK_DIR}/review-perspective.md" --arm gpt --run-id peer --out-dir "${WORK_DIR}/gpt-independent" [--snapshot "${WORK_DIR}/target-ref"(있을 때)] [--pr-meta {pr-meta.json}] [--rules-index {원문 색인}]` 를 **Workflow 호출 전에** background 로 띄운다(정문이 GPT 전에 근거 폴더 결속(`--requirement` 바이트 == 폴더의 `review-perspective.md` 포함) · 슬롯 검사(브리프 결속 포함) — 거부면 CLI 호출 0 · 관점 · 의도 글 · `brief-check.json` · `target-ref/` 는 Gather 5.5 브리프가 슬롯 검사 전에 만든다 — `skills/fz-peer-review/SKILL.md`). 규칙 레코드(`projectRulesPath`)는 Workflow args 에만 준다 — 런처 `--rules-index` 는 지침 원문 색인이다(같은 파일을 넘기면 exit 11). 순서 정본: `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서
0.5. **준비** (Lead · `guides/skill-authoring.md` §12 0단계 — 매 호출 · 경로 판정과 self-contained 확인 포함): `cp {플러그인 루트}/workflows/peer-review.js {WORK_DIR}/peer-review.js && cmp -s {플러그인 루트}/workflows/peer-review.js {WORK_DIR}/peer-review.js` 가 exit 0 일 때만 1 을 부른다 — 비0 이면 L4(⛔ 원본 직접 호출·SOLO 아님)
1. **Workflow 호출** (Lead): `Workflow({ scriptPath: '{WORK_DIR}/peer-review.js', args: { diffPath, intentContext, reviewSurfacePatchPath, reviewSurfacePath, evidencePaths, basePath, deep, structuralContext, effort } })` — `intentContext` 는 `${WORK_DIR}/intent-context.md` 내용을 바이트 그대로(반환 `inputEcho.intentContext` 를 Curate 검사기 · 렌더가 그 파일과 대조한다) · `effort` 는 Gather 5.5 `mode-gate.json` 의 `effort.value`(lead-effort — null 이면 뺀다 · `modules/mode-gate.md` § effort) · `structuralContext`는 `modules/review-structural-axes.md`를 Read해 §3 축 + §4 경계 문구 + §6 craft 축(이 스킬 기본 · 롤백 때는 §3+§4 만)을 담는다 (미전달 시 구조 축 미적용) ⛔ 거부 시 SOLO 폴백 아님: `guides/skill-authoring.md` §12 우회 계약
   - `deep=false` → **Tier 2 (Lite)**: Stage1 3-병렬(arch+quality+correctness) → **트리거 발화 시에만 Stage2 교차**. **3 또는 5-call**(null 재시도 시 최대 6/10). 발화 여부는 반환 `stage2Ran`·`stage2Trigger`. Confidence Matrix 미투표(Lead 단순 병합)
   - `deep=true` → **Tier 3 (Full)**: +Stage2 교차(arch↔quality) +Stage3 counter DA, **기본 6-call**(부분 실패로 Stage2 생략 시 5, 재시도 시 최대 9). 권위 수치는 `metrics.agentCalls`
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
     `base-behavior.md`(base 동작 요약) · `old-new-pairs.md` · `convention-samples.md` · `caller-analysis.md` · `open-observations.md`(판정하지 않은 관찰 — Tier 2 · 3 필수 슬롯 · F-105) · 있으면 `target-ref/`(목표 구조 닻 · 최근 추가 본문 — GPT `--snapshot` 과 같은 폴더 · 입력 대칭).
     gather 가 쓰는 산출물 이름은 이 목록에 있어야 한다 — `tests/fixtures/peer-review/gather-evidence-wiring/run.sh` 가 대조한다(F-055).
     만들고 안 넘기면 무력하다 (실측: `evidence-brief/` 를 넘기니 렌즈들이 인용했다).
     ⚠️ 파일명을 하나만 열거하면 같은 스크립트가 만드는 **형제 산출물이 조용히 빠진다** — `review-surface.md`
     가 정확히 그렇게 누락돼 있었다.
   - base 원본은 Gather에서 prefetch하여 `basePath`로 전달 — 에이전트가 SendMessage로 요청하지 않는다 (채널 우선순위 원칙, `agent-team-guide.md` §2)
2. **반환 처리**: `mode:'workflow'` → 반환 JSON 을 고치지 않고 `${WORK_DIR}/workflow-result.json` 에 저장한다(병합 `--claude` 입력 · `inputEcho.intentContext` 포함) → reviews/issues를 Synthesize Step 입력으로. `mode:'fallback'` → Lead SOLO 리뷰 폴백.
2.5. **심볼 도구 점검** (Lead · `mode:'workflow'` 반환 뒤): `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --wf {runId 폴더명} --tools-md "${WORK_DIR}/evidence/tools.md"` — exit 1 · 2 는 통과가 아니다 · 낱말마다 할 일은 `modules/symbol-tools-audit.md`
3. **GPT Analyze** (out-of-band, `--gpt`/Tier3): Lead가 `modules/peer-review-tiers.md` § GPT Analyze 호출 한 형태(래퍼 exec · `gpt_peer_review_schema`)로 challenger 를 부른다 (⛔ 스크립트 내 cross-provider 스폰 금지 — 마이그레이션 결정). 결과(`gpt-challenger-result.json`)는 Synthesize Confidence Matrix의 GPT 열로 주입 — Matrix 생성 경로는 `modules/peer-review-gates.md` § MergeContract § 9.
   - ⊕ 기본으로 이 단계는 **병합**이다 — `python3 "${FZ_PLUGIN_ROOT}/scripts/review_merge.py" --claude "${WORK_DIR}/workflow-result.json" --gpt … --diff … --repo {git 루트} --sha {target sha} --base-tree "${WORK_DIR}/base" --evidence-dir "${WORK_DIR}/evidence" --out "${WORK_DIR}/merged.json"`(저장소를 못 읽으면 `--tree {swarm-tree-<sha>}` · 트리가 없으면 hunk 만 대조 — F-765 · base 사본 출처 인용은 base 원문으로 · 근거 문서에만 있는 인용은 `evidenceDocQuote` 로 따로 센다 — F-778 · gather 가 `base/` 를 만들지 않은 실행이면 `--base-tree` 를 뺀다 · 오염 · 실패 · stale 거부 · ⛔ 병합본은 고정 경로에 남긴다 — Curate 가 후보 원본으로 읽고, 없으면 렌더가 판정 불가로 멈춘다). challenger 를 따로 부르지 않고, Tier 3 GPT DA 는 병합 뒤 한 번이다

> 산출물 계약(Confidence Matrix, origin severity 보정, confidence<80 미보고, dedup+투표)은 Synthesize Step에 보존 — Matrix·투표의 적용 Tier 는 `modules/peer-review-gates.md` § MergeContract § 9. metrics는 Lead가 저장소 밖 로그 `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md` §5.7 fz-peer-review 테이블에 기록(규약: `experiment-log.md` 머리 문단).
> ⊕ `args.preserveLowConfidence`(기본 on — `false` 로 끈다)가 켜진 호출은 위 계약의 확신도 미달 항목을 버리지 않고 hold 로 둔다(`[후보 보존]` — `modules/peer-review-gates.md` §10).
> ⚠️ **§5.7에 fz-peer-review 테이블이 아직 없다** (Wave 4가 `[Unreleased]` + 실 invoke 캘리브레이션 pending). 확산 임계 사전등록과 테이블 생성은 **별건** — 실 invoke 전에 처리해야 `확증 편향 방어`가 유지된다.

### 에이전트 출력 스키마

`{issues[], strengths[], overall_assessment}` — `workflows/peer-review.js`의 `PeerReviewSchema` required와 동일. 상세 필드는 arch-critic/code-auditor SKILL.md 참조.
스크립트가 반환 시 `agent` 키를 주입하므로 Lead가 받는 형태는 `{agent, issues[], strengths[], overall_assessment}`이다.

**Per-Agent 품질 원칙**: 시니어 엔지니어가 PR 코멘트로 달 만한 이슈만 보고한다. 이슈 0개도 유효한 결과다.
자체 confidence 80% 미만이면 보고하지 않는다. description ≤400chars (WHY 필수), suggestion ≤300chars, strengths ≤3. `challenges` 키는 GPT DA 전용 (기본값 `[]`).
WHY: 이슈 수가 많으면 리뷰어 피로가 증가하고, 진짜 문제가 marginal finding에 묻힌다.
> ⊕ `args.preserveLowConfidence`(기본 on — `false` 로 끈다)가 켜져 있으면 워크플로가 렌즈 프롬프트의 이 임계를 `[후보 보존]` 문장으로 바꾼다 — 렌즈는 confidence 를 값으로 달아 보고하고, 게시 여부는 병합이 정한다(`modules/peer-review-gates.md` §10).

### 방법 A — 기본 (Orchestrator 합성)

```
├─ 3개 결과 JSON 로드 (review-arch + review-quality + gpt-challenger)
├─ 이슈 중복 제거 (파일 + line_range overlap + perspective fuzzy match)
├─ 이슈 간 충돌 식별 ("확장성 부족" vs "오버엔지니어링")
└─ (Tier 3) 초기 Confidence Matrix 생성 / (Tier 2) modules/peer-review-gates.md § MergeContract § 9 Tier 2 행 대로 Lead 병합
```

### 방법 B — `--deep` Cross-Critique (Tier 3 Workflow)

> ⚠️ 추가 ~$0.5-1.5, 시간 2-5분. `--deep`(=Tier 3) 시 사전 비용/시간 경고 표시.

`deep=true`로 `peer-review.js` 호출 → Stage2(arch↔quality id-기반 교차 severity 조정 — correctness 불참, false_positive는 실측 인용 필수) + Stage3(review-counter DA — issues 반론 + strengths 도전)이 실행된다. SendMessage 실시간 멀티턴 수렴은 고정 1-pass 교차로 대체됨(충실도 trade-off — 은폐 말고 명시).

**반환 소비 (Tier 3)**: `{ tier, reviews, issues, crossAdjustments, strengthChallenges, distribution, metrics }` — ⛔ `counter` 키는 **없다**(`peer-review.js` 상단 API 계약 주석). DA 산출은 `strengthChallenges`로 온다
- `crossAdjustments{archOnPeers,qualityOnPeers}` → 교차 severity 조정을 Confidence Matrix에 반영. ⛔ `crossVerdict: contested`(두 렌즈 판정 갈림) 처리는 `modules/peer-review-gates.md` § MergeContract § 9
- **`strengthChallenges`** → counter의 strengths 반례. `target`이 가리키는 "정상 판정"을 재검토 → 유효하면 신규 이슈 승격(confidence 70) 또는 해당 strength 제거. ⛔ 생략하면 `--deep`이 청구한 ~$0.5-1.5의 Stage3 산출이 버려진다

### Evidence-Only Brief (Tier 2/3 에이전트 브리핑)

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
