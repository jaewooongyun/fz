// workflows/peer-review.js — fz-peer-review 깊은 실행(--deep) Analyze 코어
//
// [API 계약 — verified: guides/skill-authoring.md §12]
//   표준 패턴 3종 적용. 대형 입력(diff/evidence)은 args가 아닌 파일 경로 전달 (§12).
//   호출(Lead, SKILL.md Analyze Step): Lead가 Gather 산출물(diff/evidence/base-behavior)을 파일로 기록 후
//     Workflow({ scriptPath: '{WORK_DIR}/peer-review.js',   // 원본 {plugin_root}/workflows/ 를 §12 0단계 준비(cp → cmp -s)로 복사
//       args: { diffPath, intentContext, reviewSurfacePatchPath?, reviewSurfacePath?, evidencePaths?, basePath?, structuralContext?, projectRulesPath?, effort? } })
//   reviewSurfacePatchPath: gather 가 만든 `review-surface.patch`(중복 커밋 제외분). 있으면 **이것이 1차 리뷰 대상**이 되고
//     `diffPath` 는 부풀림 확인용 보조로 내려간다. ⛔ 렌즈는 Bash·git 이 없어 커밋 해시로 hunk 를 필터할 수 없다 —
//     진단 파일만 넘기면 무력하다(GPT 리뷰 지적, 2026-09-01).
//   reviewSurfacePath: `review-surface.md`(진단 산문). patch 와 함께 넘기면 렌즈가 부풀림 규모를 안다.
//   structuralContext: 구조 축 브리프(modules/review-structural-axes.md §3 · §4 · §6 을 Lead가 Read해 전달).
//     ⛔ arch 렌즈에만 주입된다 — quality/correctness는 결함 축 유지(회귀 방어) + A/B 검증 범위 일치.
//   projectRulesPath: 검증을 통과한 규칙 레코드(JSON — modules/project-rules.md) 경로. arch 렌즈에만 간다.
//   craft 6축 · 판별 방법 · 근거 꼴 · 판정 한계 칸 · 후보 보존 · 점검 카탈로그 · 교차 동의 id 는 인자 없이 늘 한다 — 이유와 시험은 각 정의 옆에 있다.
//   ⛔ 없어진 옵션 여덟(GONE_OPTS)에 켜는 값 밖의 것을 주면 fallback(args invalid) 이다 — 끄려던 사람이 켠 결과를 끈 결과로 읽지 않게 한다.
//   effort 계약: 전 agent() 호출 model+effort 명시 — effort 값은 args.effort(Lead 세션 effort · 미지정 'xhigh' — modules/mode-gate.md § effort). 특정 콜에서 effort 옵션 거부 회귀 시 그 콜의 effort 키만 제거(모델 유지).
//   흐름은 하나다: Stage1 3-병렬 → Stage2 교차(arch↔quality) → Stage3 counter DA. Confidence Matrix 는 Lead. 호출 수는 아래 budget 가드 줄.
//   반환: { mode:'workflow', tier, stage2Ran, stage3Ran, reviews:[...], issues, crossAdjustments:{archOnPeers,qualityOnPeers}, crossCoverage,
//                  strengthChallenges, catalogHits, distribution, inputEcho, metrics }  또는 { mode:'fallback', reason, metrics }.
//     ⛔ `counter` 키는 없다 — counter DA 산출은 `strengthChallenges`로 반환된다.
//   inputEcho: mode:'workflow' 반환에 { intentContext } — 받은 글 그대로(Workflow JS 엔 해시가 없다).
//     Lead 가 반환을 workflow-result.json 에 저장하면 깊은 실행의 Curate 검사기 · render 가 scripts/review_brief.py intent_echo_ok 로
//     intent-context.md 바이트와 대조한다(tests/workflows/target-arch-arch-lens.js). fallback 반환에는 없다.
//   Workflow 외부(Lead 책임 유지): Confidence Matrix 계산(독립성 가중=판단) / origin severity 보정 /
//     GPT DA(스크립트 밖 — Lead가 /fz-gpt, cross-provider 스폰 금지 — 마이그레이션 결정) / dedup+투표 / wall-clock.
//   base 원본은 Lead가 Gather에서 prefetch하여 basePath로 전달 (LB1 — 에이전트가 SendMessage로 요청하지 않음).
//   budget 가드: 해당 없음 — 6 call (가변 fan-out 없음). §12 거버넌스 단서.

export const meta = {
  name: 'peer-review',
  description: 'fz-peer-review 내부 — fz-peer-review 스킬이 인자를 준비해 부른다. 직접 실행하지 않는다',
}

// ── 스키마 조각 ── 파일에 적힌 꼴이 그대로 나간다. 키 순서도 콜 입력이다(tests/workflows/effort-arg.js ③ 이 기준과 바이트로 견준다).
// 근거 꼴 (F-775) — 병합기(scripts/review_merge.py 근거 재실측)가 글자 그대로 대조하는 꼴이다. 렌즈가 출처를 '이야기하는 파일' 로 적거나 코드를
//    줄여 적으면 병합기는 글자를 못 찾아 hold 한다(PR 사본 재생: 근거 hold 23/32).
const EVIDENCE_FORM = '실제 diff/파일 인용 — 추측 금지. 병합기가 글자 그대로 대조한다: 인용마다 바로 앞에 그 글자가 든 파일의 `path:line`' +
  '(diff 줄 번호나 이야기하는 다른 파일이 아니다) · 백틱 안은 그 파일 원문 그대로(한 줄이나 붙은 줄 — 줄이거나 합치거나 고치지 않는다 · ' +
  '떨어진 두 조각은 … 로 순서대로). 심볼 이름 · 검색 패턴 · 요약은 백틱 밖 맨 글로'
// 판별 방법 (F-072) — 이슈 항목마다 필수다. 자리가 없으면 description 산문 끝에 섞이고 누락도 통과한다.
const ORACLE_PROP = { type: 'string', description: '판별 방법 — 무엇을 보면 이 주장이 참·거짓으로 갈리는가. 코드로 확정되면 그 path:line, 런타임·시각 관측이 필요하면 무엇을 어떻게 볼지(시뮬레이터 · 로그 · 스크린샷). 모르면 "판별 방법 미상" 이라 쓴다' }
// 판정 한계 칸 (F-559 · F-448 · F-178) — 렌즈가 '판정하지 못한 것' 과 '한정이 붙은 것' 을 버리지 않게 하는 칸이다.
//    axisCoverage status 의 gap(판정 못 함 — none 은 봤는데 없다) · Stage 1 결과 루트의 unverifiedPremises(재지 않은 전제) · 이슈의 limits(한정 —
//    review_merge 가 suggestion 으로 낮춘다). 문구는 프롬프트(slotsLine) 한 곳에만 길게 쓰고 여기 설명은 짧게 둔다 —
//    workflows 리터럴 상한(scripts/measure_constraint_load.py --ceiling). 시험: tests/workflows/review-schemas.js
const LIMITS_PROP = {
  type: 'array', description: '있으면 병합이 severity 를 suggestion 으로 낮춘다',
  items: {
    type: 'object', required: ['kind', 'note'],
    properties: { kind: { type: 'string', enum: ['final-state-ok', 'premise-island', 'weak-evidence'] }, note: { type: 'string' } },
  },
}
const PREMISES_PROP = {
  type: 'array', description: '코드로 확인하지 않고 기댄 전제 — 없으면 빈 배열',
  items: {
    type: 'object', required: ['claim', 'why', 'howToMeasure'],
    properties: { claim: { type: 'string' }, why: { type: 'string' }, howToMeasure: { type: 'string' }, affects: { type: 'array', items: { type: 'string' } } },
  },
}

// 이슈 목록 — extra 는 렌즈 전용 칸이다(arch 의 craftAxis · ruleRef). 교차 additions · counter missedIssues 도 이 꼴이다.
const issuesOf = (extra = {}) => ({
  type: 'array',
  items: {
    type: 'object', required: ['id', 'file', 'severity', 'perspective', 'discoveryAxis', 'origin', 'description', 'evidence', 'confidence', 'oracle'],
    properties: {
      id: { type: 'string', description: '리뷰어 내 고유 id (예: A1, Q3, C2)' },
      file: { type: 'string' },
      line_range: { type: 'string' },
      perspective: { type: 'string', description: '렌즈 고유 관점명 (자유 문자열 — owner 식별용)' },
      // 축별 집계 carrier. perspective 는 렌즈마다 표현이 달라 집계가 안 된다(실측: 24건에서 13종).
      // ⛔ perspective 를 이 enum 으로 대체하지 않는다 — 소비 스키마가 9관점 어휘를 쓴다(code-auditor 참조).
      //    두 필드는 목적이 다르다: perspective=무엇을 보는 렌즈인가 / discoveryAxis=어떤 축의 발견인가.
      discoveryAxis: {
        type: 'string',
        enum: ['code_quality', 'structure', 'correctness', 'runtime_safety', 'direction', 'other'],
        description: '발견 축. code_quality=품질·dead code·성능 / structure=설계·레이어·확장성 / correctness=로직·요구사항·엣지 / runtime_safety=동시성·메모리·크래시 / direction=접근 방향 대안 / other=위 어디에도 안 맞음',
      },
      severity: { type: 'string', enum: ['critical', 'major', 'minor', 'suggestion'] },
      origin: { type: 'string', enum: ['regression', 'pre-existing', 'improvement'], description: 'PR이 만든 문제(regression) vs 기존(pre-existing) vs 개선여지(improvement)' },
      description: { type: 'string', description: 'WHY 필수, ≤400chars' },
      evidence: { type: 'string', description: EVIDENCE_FORM },
      suggestion: { type: 'string', description: '≤300chars' },
      confidence: { type: 'number', description: '0-100 — 낮아도 보고한다(게시 등급은 병합이 정한다)' },
      ...extra,
      oracle: ORACLE_PROP,
      limits: LIMITS_PROP,
    },
  },
})
// Stage 1 렌즈 결과 — root 는 렌즈 전용 필수 칸이다(arch 의 axisCoverage).
const lensOf = (issueExtra = {}, root = {}) => ({
  type: 'object', required: ['issues', 'strengths', 'overall_assessment', ...Object.keys(root), 'unverifiedPremises'],
  properties: {
    issues: issuesOf(issueExtra),
    strengths: { type: 'array', items: { type: 'string' }, description: '정상/우수 판정 (max 3, counter 도전 입력)' },
    overall_assessment: { type: 'string' },
    ...root,
    unverifiedPremises: PREMISES_PROP,
  },
})

// 팀원 PR 리뷰 이슈 스키마 (fz-peer-review 출력 계약 — skills/fz-peer-review/SKILL.md + arch-critic/code-auditor)
const PeerReviewSchema = lensOf()

// Stage 2 교차 응답 (S19b) — 동의는 id 만(reviewedIds) 쓰고 조정 · 기각 · 신규만 적는다.
//    expandCrossDelta(PURE:cross-delta)가 판정 목록(id · verdict · newSeverity · note)으로 펴서 병합에 넘긴다.
const CrossDeltaSchema = {
  type: 'object', required: ['reviewedIds', 'adjustments', 'rejections', 'additions'],
  properties: {
    reviewedIds: { type: 'array', items: { type: 'string' }, description: '확인한 상대 id 전부 — 동의는 여기에만 둔다' },
    adjustments: {
      type: 'array',
      items: {
        type: 'object', required: ['id', 'newSeverity', 'note'],
        properties: {
          id: { type: 'string' },
          newSeverity: { type: 'string', enum: ['critical', 'major', 'minor', 'suggestion'] },
          note: { type: 'string', description: '조정 근거 — 실측 인용 필수' },
        },
      },
    },
    rejections: {
      type: 'array',
      items: {
        type: 'object', required: ['id', 'note'],
        properties: { id: { type: 'string' }, note: { type: 'string', description: 'false_positive 근거 — 실측 인용 필수' } },
      },
    },
    additions: issuesOf(),
  },
}

// craft 6축 — ⛔ tests/fixtures/quality 의 AXES6(SC-4 채점 축)과 같은 목록·순서다. modules/review-structural-axes.md §6
//    과 함께 tests/workflows/craft-axes.js 가 일치를 단언한다. 한 줄 리터럴로 둔다(그 테스트가 이 줄을 추출한다).
const CRAFT_AXES = ['idiom', 'naming', 'architecture', 'ui_structure', 'placement', 'design_alternative']

// arch 렌즈 스키마 — craft 칸은 이 렌즈에만 둔다. 다른 렌즈는 결함 축을 유지한다(tests/workflows/craft-axes.js)
const ArchCraftSchema = lensOf({
  craftAxis: { type: 'string', enum: CRAFT_AXES, description: 'craft 축 발견이면 그 축 — 결함 발견이면 비운다' },
  ruleRef: { type: 'string', description: '인용한 프로젝트 규칙 레코드 id — 규칙 없이 낸 craft 지적이면 비운다' },
}, {
  axisCoverage: {
    type: 'array', minItems: CRAFT_AXES.length,
    description: '6축 각각의 판정 — 발견이 없어도 축마다 1행(none·not_applicable 는 note 에 이유)',
    items: {
      type: 'object', required: ['axis', 'status', 'note'],
      properties: {
        axis: { type: 'string', enum: CRAFT_AXES },
        status: { type: 'string', enum: ['finding', 'none', 'gap', 'not_applicable'] },
        note: { type: 'string' },
      },
    },
  },
})

// 점검 카탈로그 (round 2 S19) — 카탈로그 본문은 agents/review-counter.md(매 spawn 주입)에 있고 여기는 적용 결과 칸만 둔다. 항목에 severity · evidence 를 두지 않는다
const CATALOG_HITS = { type: 'array', description: '점검 카탈로그 중 해당한 항목', items: { type: 'object', required: ['catalogId', 'target', 'verdict'],
  properties: { catalogId: { type: 'string' }, target: { type: 'string' }, verdict: { type: 'string', enum: ['hit', 'clear', 'unchecked'] } } } }
const CounterSchema = {
  type: 'object', required: ['challenges', 'missedIssues', 'catalogHits'],
  properties: {
    challenges: {
      type: 'array',
      items: {
        type: 'object', required: ['target', 'verdict', 'note'],
        properties: {
          target: { type: 'string', description: 'issue id 또는 strength 문구' },
          verdict: { type: 'string', enum: ['uphold', 'refute'] },
          note: { type: 'string' },
        },
      },
    },
    missedIssues: issuesOf(),
    catalogHits: CATALOG_HITS,
  },
}

const OVERRIDE =
  '[Workflow 모드 오버라이드] P2P 통신 없음. ' +
  '에이전트 정의의 Phase 절차·티켓 폴더(WORK_DIR)·이전 세션·메모리 컨텍스트 로딩도 적용하지 않는다 — ' +
  '이 프롬프트의 [리뷰 대상]/[변경 의도]/[증거]가 이 콜의 과제 범위다 — 앞에 실린 사용자 요청은 이 콜을 부른 배경이다. 범위 밖 일은 하지 않고, 요청과 과제가 어긋나 보이면 반환의 자유 텍스트 칸에 그 사실을 적는다. ' +
  '무관한 작업 폴더(티켓 폴더·토픽 폴더 등)를 읽지 말 것. 파일 접근은 이 프롬프트가 나열한 경로만. ' +
  '원본 동작이 필요하면 [증거]의 base 경로를 Read (Lead가 prefetch함 — SendMessage로 요청하지 말 것). ' +
  '보고하는 모든 주장은 이 세션의 도구 결과 또는 프롬프트가 제공한 입력을 근거로 지목할 수 있어야 한다. [verified:] 태그는 해당 출력/입력을 확인한 경우에만. 외부 모델 판정 인용 시 원문 그대로 + [외부: name] 태그 — 재포장·재수치화 금지. 실행 제안 금지: git 상태변경(commit/push 등)·raw GPT CLI 호출은 직접 명령으로 제안하지 말고 사용자/스킬 경유로만 안내한다. ' +
  'Convention(3+ 모듈 동일)을 위반으로 판정하지 않는다(suggestion까지). [후보 보존] confidence 는 0-100 값으로 달되 낮다고 빼지 않는다 — 게시 여부는 병합이 정한다. ' +
  'issue 마다 discoveryAxis 를 판정한다 — 네 렌즈 이름이 아니라 발견의 성격으로 고른다. 품질·dead code·성능=code_quality / 설계·레이어·확장성=structure / 로직·요구사항·엣지=correctness / 동시성·메모리·크래시 위험=runtime_safety / 접근 방향 자체의 대안=direction. ⛔ 억지로 맞추지 말 것 — 어디에도 안 맞으면 other 다. 한 issue 가 여러 축에 걸치면 결함의 1차 원인 쪽을 고른다. ' +
  '최종 텍스트가 반환값. 멀티턴 없음 — 1-shot raw data. ⛔ advisor 도 호출하지 않는다(스톨 시 런타임이 6회 반복해 시간을 태우고, 비용이 워크플로 계측 밖으로 샌다). 출력은 schema 준수 JSON.'

// ── args 방어 파싱 + fail-fast (§12 표준 패턴 2) ──
const input = (() => {
  if (args && typeof args === 'object') return args
  if (typeof args === 'string') { try { return JSON.parse(args) } catch (e) { return null } }
  return null
})()

// >>> PURE:null-count — 아래 블록은 `tests/workflows/d6-null-count-semantics.js` 가 런타임 추출한다.
//     외부 의존은 주입 가능한 agent·log·parallel 셋뿐이다. 마커를 지우면 그 테스트가 죽는다.
let agentCalls = 0
let nullCalls = 0
let fallbackCount = 0
// ⛔ agent() 가 던져도 null 워커로 센다(swarm.js callAgent 와 같다) — 세지 않으면 parallel 이 null 로 돌려준 그 자리가 nullCount 에서
//    빠지고(재시도 취소가 있으면 음수가 된다), parallel 밖 호출은 null 가드에 닿기 전에 run 전체가 reject 한다. 던진 사유는 로그에 남긴다
async function callAgent(prompt, opts) {
  agentCalls += 1
  let out = null
  try { out = await agent(prompt, opts) } catch (e) { log(`WARN ${opts.label} 실패 — ${e && e.message}`) }
  if (!out) { nullCalls += 1; log(`WARN ${opts.label} null`) }
  return out
}
function metrics(stagesCompleted) {
  return { agentCalls, nullCount: nullCalls, fallbackCount, stagesCompleted }
}
// rate-limit/스폰 실패 폴백 (Stage 1 병렬 3콜 한정): parallel 결과의 null 항목만 동일 thunk로 1회 순차 재시도
// (parallel 경유 = barrier 실패→null 계약 재사용). 여전히 null이면 기존 all-null→fallback / 부분-null→WARN 경로 유지.
//
// ⛔ nullCount 의미 = **잔존 null** (재시도 후에도 남은 것). 시도 횟수가 아니다.
//   재시도 직전에 첫 시도분을 취소한다 — 취소하지 않으면 회복해도 카운터가 남아
//   사전등록 임계 `nullCount 0`(experiment-log.md §5.7)을 정상 복구가 위반한다.
//   재시도도 실패하면 callAgent 가 다시 +1 하므로 최종값은 1 (이중 계상 없음).
//   ⛔ agentCalls 는 취소하지 않는다 — 그쪽은 실제 호출 수다.
async function parallelWithRetry(thunks) {
  const out = await parallel(thunks)
  for (let i = 0; i < out.length; i += 1) {
    if (!out[i]) {
      log(`병렬 ${i}번 null — 순차 재시도 1회 (rate-limit/스폰 실패 폴백)`)
      nullCalls -= 1  // 첫 시도분 취소 — 재시도 결과가 최종 상태를 정한다
      out[i] = (await parallel([thunks[i]]))[0]
      if (out[i]) log(`병렬 ${i}번 재시도 성공 — 잔존 null 아님`)
    }
  }
  return out
}
// <<< PURE:null-count

// >>> PURE:cross-merge — ⛔ 이 마커 사이도 **순수 함수**다.
//     tests/workflows/s2-cross-merge.js 가 이 블록을 추출해 실행한다. 마커를 지우지 말 것.
const CROSS_SEVERITY_RANK = { critical: 3, major: 2, minor: 1, suggestion: 0 }

// ⛔ 한 finding 이 **두 렌즈에게** 판정받을 수 있다: correctness issue 는 arch·quality
//    양쪽 교차 입력에 들어간다(발화 원인이 검증을 받게 하려고). id 로 덮어쓰면
//    **뒤에 온 렌즈가 앞의 판정을 조용히 지운다** — concat 순서가 판정을 정하게 된다.
//    (correctness 를 넣기 전에는 두 렌즈가 서로 다른 id 만 봐서 충돌이 없었다.)
function crossIndex(sources) {
  const byId = {}
  for (const src of sources) {
    if (!src || !src.result) continue
    for (const a of src.result.adjustments) {
      if (!byId[a.id]) byId[a.id] = []
      byId[a.id].push({ by: src.by, verdict: a.verdict, newSeverity: a.newSeverity, note: a.note })
    }
  }
  return byId
}

// ⛔ 갈리면 **고르지 않는다.** 투표는 Lead 가 한다(modules/peer-review-gates.md § MergeContract § 9) —
//    여기서 승자를 정하면 계약 밖에서 투표하는 셈이다 — `contested` 로 표시해 Lead 에 넘긴다.
function crossFields(entries) {
  if (!entries || entries.length === 0) return { crossVerdict: 'unreviewed' }
  if (entries.length === 1) {
    const e = entries[0]
    return {
      crossVerdict: e.verdict,
      crossNote: e.note,
      crossSeverity: e.verdict === 'adjust' && e.newSeverity ? e.newSeverity : undefined,
    }
  }
  const verdicts = entries.map(e => e.verdict)
  const note = entries.map(e => `[${e.by}] ${e.verdict}${e.note ? ': ' + e.note : ''}`).join(' / ')
  if (verdicts.every(v => v === verdicts[0])) {
    // 판정이 같으면 제안 severity 중 **더 심한 쪽**을 싣는다. 낮은 쪽을 고르면
    // 두 렌즈가 동의했는데 결과가 완화되는 모순이 생긴다.
    const sev = entries.map(e => e.newSeverity).filter(Boolean)
      .sort((a, b) => (CROSS_SEVERITY_RANK[b] || 0) - (CROSS_SEVERITY_RANK[a] || 0))[0]
    return {
      crossVerdict: verdicts[0],
      crossNote: note,
      crossSeverity: verdicts[0] === 'adjust' && sev ? sev : undefined,
    }
  }
  return {
    crossVerdict: 'contested',
    crossNote: note,
    // ⛔ 원본 판정을 버리지 않는다. Lead 가 무엇과 무엇이 갈렸는지 봐야 판정할 수 있다.
    crossVerdicts: entries,
  }
}
// <<< PURE:cross-merge

// >>> PURE:cross-delta — ⛔ 이 마커 사이는 **순수 함수**다 —
//     tests/workflows/cross-delta-arm.js 가 추출해 실행한다.
//     delta 응답(동의는 reviewedIds 에만 둔다)을 병합이 읽는 판정 목록 { adjustments, additions } 로 편다.
//     ⛔ 확인 목록(expectedIds)에 있는데 reviewedIds · adjustments · rejections 어디에도 없는 id 를 agree 로 채우지 않는다 —
//        unreviewed 로 남고 missing 으로 보고된다(전수 확인 보존).
//     ⛔ agree 에는 note 가 없다 — 출력을 줄이는 몫이 이것이다. adjust · false_positive 의 note 는 그대로 옮긴다.
function expandCrossDelta(delta, expectedIds) {
  if (!delta) return { result: null, missing: null }
  const list = k => (Array.isArray(delta[k]) ? delta[k] : [])
  const judged = new Set(list('adjustments').concat(list('rejections')).map(e => e.id))
  const agreed = [...new Set(list('reviewedIds'))].filter(id => !judged.has(id))
  const reviewed = new Set(agreed.concat([...judged]))
  return {
    result: {
      adjustments: agreed.map(id => ({ id, verdict: 'agree' }))
        .concat(list('adjustments').map(a => ({ id: a.id, verdict: 'adjust', newSeverity: a.newSeverity, note: a.note })))
        .concat(list('rejections').map(r => ({ id: r.id, verdict: 'false_positive', note: r.note }))),
      additions: list('additions'),
    },
    missing: (expectedIds || []).filter(id => !reviewed.has(id)),
  }
}
// <<< PURE:cross-delta

  // ⛔ 내용 게이트는 **의도적으로 없다** (2026-08-25 사용자 결정). C3 InputHygiene 는
  //    문서 규율(`SKILL.md § Orchestrator Bias 방지 규칙`)로만 지킨다 — 대상이 자연어라
  //    패턴 검사는 오탐이 나면 경고가 노이즈가 되고, 구조화 필드는 소비처 전부를 바꾼다.
  //    ⚠️ 잔여 위험: Lead 가설이 판정 근거로 되돌아오는 에코 챔버는 재현 가능하다.
  //    재발 관측 시 `intentContext` 구조화(title·body·acceptance·replaces)를 재검토한다.
const invalid = (why, text) => {
  log(`FATAL args invalid ${text}. fallback`)
  fallbackCount += 1
  return { mode: 'fallback', reason: `args invalid: ${why}`, metrics: metrics(0) }
}
if (!input || !input.diffPath || !input.intentContext) return invalid(`typeof=${typeof args}`, `(typeof=${typeof args}) — diffPath/intentContext 필수`)
// effort = Lead 세션 effort(args.effort — modules/mode-gate.md § effort). 미지정이면 'xhigh'(기준선 불변), 허용값 밖이면 fallback
const EFFORT = input.effort === undefined ? 'xhigh' : input.effort
const effortArg = `effort=${JSON.stringify(input.effort)}`
if (!['low', 'medium', 'high', 'xhigh', 'max'].includes(EFFORT)) return invalid(effortArg, `— ${effortArg}: low · medium · high · xhigh · max`)
// 아래 여덟은 늘 켜져 있다 — 켜는 값은 그대로 받고 그 밖(false · 'full' · 오타)은 콜을 내기 전에 멈춘다
const GONE_OPTS = ['craftAxes', 'crossRequiredFields', 'preserveLowConfidence', 'oracleField', 'judgmentSlots', 'catalogHits', 'evidenceForm', 'crossOutput']   // 없어진 옵션
const isOn = (k, v) => k === 'crossOutput' ? v === 'delta' : v === true || v === 'true'   // 없어진 옵션의 켜는 값
const badOpts = GONE_OPTS.filter(k => input[k] != null && !isOn(k, input[k])).map(k => `${k}=${JSON.stringify(input[k])}`).join(' · ')
if (badOpts) return invalid(badOpts, `— ${badOpts}: 없어진 옵션이다(늘 켜져 있다) — 빼고 다시 부른다`)

const evidenceLine = input.evidencePaths ? `\n[증거] ${input.evidencePaths}` : ''
const baseLine = input.basePath ? `\n[증거] base 원본(prefetch): ${input.basePath} (Read로 로드)` : ''
// 리뷰 범위 — ⛔ **판정이 아니라 필터된 patch 를 넘긴다.**
// base 가 분기점보다 앞서면 이미 머지된 커밋이 diff 에 다시 나타난다(실측 2.9배).
// ⛔ `review-surface.md`(진단)만 넘기면 무력하다 — 렌즈는 Bash·git 이 없어(아래 OVERRIDE)
//   커밋 해시로 hunk 를 필터할 수 없고, 그 파일의 조언("git show <+ 커밋>")도 실행 불가다.
//   그래서 gather 가 만든 `review-surface.patch`(중복 커밋 제외분)를 **1차 리뷰 대상**으로 쓴다.
// ⛔ diff.patch 를 버리지 않는다 — 부풀림 판정 자체가 정보이므로 보조로 병기한다.
const surfacePatch = input.reviewSurfacePatchPath
const primaryDiff = surfacePatch || input.diffPath
const surfaceLine = surfacePatch
  ? `\n[⛔ 리뷰 대상은 위 patch 다] 중복 커밋을 제외한 리뷰 표면이다. 전량 diff: ${input.diffPath} (부풀림 확인용 — 여기서 나온 발견은 이미 머지된 변경일 수 있다)`
    + (input.reviewSurfacePath ? `\n[리뷰 범위 진단] ${input.reviewSurfacePath}` : '')
  : input.reviewSurfacePath
    ? `\n[리뷰 범위 진단] ${input.reviewSurfacePath} (Read로 로드 — 중복 커밋 판정)`
      + '\n⚠️ 필터된 patch 가 없다 — 진단은 있으나 diff 는 전량이다. 이미 머지된 변경이 섞일 수 있다.'
    : '\n[리뷰 범위] ⚠️ 미제공 — diff 전체를 리뷰 대상으로 가정한다. base 가 stale 하면 이미 머지된 변경이 섞인다.'
const TARGET = `[리뷰 대상] diff 파일: ${primaryDiff} (Read로 로드)\n[변경 의도] ${input.intentContext}${surfaceLine}${evidenceLine}${baseLine}`
// 구조 축 브리프 — arch 렌즈에만 주입 (modules/review-structural-axes.md §2).
// quality/correctness는 결함 축을 유지해야 하고, A/B 검증도 review-arch 1개로만 이뤄졌다.
const structuralLine = input.structuralContext ? `\n[구조 축 — 이 렌즈 전용] ${input.structuralContext}` : ''
// 목표 구조 선례 우선순위 (G2) — intentContext 에 `## 목표 구조` 절이 있을 때만 arch 렌즈(Stage 1)에 한 줄. 절 판정은 제목 줄 전체 일치로
//    scripts/review_brief.py parse_target 과 같은 꼴이다(`## 목표 구조 메모` · `### 목표 구조` 는 다른 절). CRLF 를 LF 로 바꾼 뒤 '\n' 로만 나눈다 —
//    JS m 플래그는 '\r' 도 줄 끝으로 봐서 Python re.M 과 갈리고, CRLF 관점 파일은 Python 이 정규화한다(F-780 m4). ⛔ 절이 없으면 빈 문자열 — 모든 콜의 프롬프트가 이 줄을 넣기 전과 바이트 같다
//    (tests/workflows/target-arch-arch-lens.js). 판정 규칙(G4)은 이 줄에 싣지 않는다.
const TARGET_ARCH_H = /^##[ \t]+목표 구조[ \t]*$/
const targetArchLine = typeof input.intentContext === 'string' && input.intentContext.replace(/\r\n/g, '\n').split('\n').some(l => TARGET_ARCH_H.test(l))
  ? '\n[목표 구조 — 이 렌즈 전용] architecture · placement 축과 관례 판단의 선례 우선순위: ① [변경 의도] `## 목표 구조` 절의 닻이 가리키는 참조 모듈 → ' +
    '② 그 패턴을 목표가 말하지 않으면 최근 추가 파일 → ③ 목표가 선언된 저장소에서 저장소 전체 다수는 기준이 아니다(기록만). 레거시 줄의 경로는 선례가 아니다.'
  : ''
// 판정 한계 칸 안내와 동적 축 · 설계 대안 질문(F-117) — Stage 1 프롬프트에만 붙는다
const slotsLine =
  `\n[판정 한계 칸] 확인하지 않은 전제(주석 · SDK · 런타임 상태 · 다른 SDK 버전)에 기댄 판정은 이슈든 정상 판정이든 unverifiedPremises(claim · why · howToMeasure)에, ` +
  `발견의 한정은 그 이슈 limits 에 kind(final-state-ok=최종 상태 정상 · premise-island=확인 안 한 전제 위 · weak-evidence=근거 약함)로 적는다 — 산문에만 쓰면 병합에서 사라진다.` +
  `\n[동적 축 질문] 값의 수명(저장소 · set/consume · 상태 플래그)을 다루면 상태 × 사용자 이벤트(재진입 · 뒤로 가기 · 백그라운드 복귀 · 두 번 호출) 조합의 귀결을 따진다 — ` +
  `깨지면 재현 절차와 함께 이슈로, 못 따지면 unverifiedPremises 로. 설계 대안: 더 단순하거나 기존 패턴인 구현이 있으면 그 이슈 suggestion 에 적는다.`
// craft 축 — arch 렌즈에만(structuralLine 과 같은 이유 — modules/review-structural-axes.md §2·§6)
const craftLine =
  `\n[craft 축 — 이 렌즈 전용] ${CRAFT_AXES.join(' · ')} — 축마다 axisCoverage 에 1행(finding · none · gap · not_applicable, note 에 근거)을 쓴다. gap=판정 못 함(근거 · 입력 부족) — none(봤는데 없음)과 다르다. ` +
  `craft 발견에는 craftAxis 를 단다. severity: ruleRef 가 프로젝트 규칙을 인용할 때만 minor 이상, 그 밖 craft 지적은 suggestion 까지.` +
  (input.projectRulesPath
    ? `\n[프로젝트 규칙 — 이 렌즈 전용] ${input.projectRulesPath} (Read — 검증을 통과한 규칙 레코드. ruleRef 는 그 레코드 id)`
    : `\n[프로젝트 규칙] 없음 — 규칙 인용 지적 금지 — 코드 근거만`)
function craftSummary(issueList, archResult) {
  const rows = archResult && Array.isArray(archResult.axisCoverage) ? archResult.axisCoverage : null
  const seen = new Set((rows || []).map(r => r && r.axis))
  return {
    counts: Object.fromEntries(CRAFT_AXES.map(ax => [ax, issueList.filter(f => f.craftAxis === ax).length])),
    axisCoverage: rows,
    // ⛔ 행 수가 아니라 축으로 센다 — 같은 축을 여섯 번 적어도 스키마 minItems 6 은 통과한다
    missingAxes: CRAFT_AXES.filter(ax => !seen.has(ax)),
  }
}
// 교차 스테이지 필수 필드 재고지 (S17) — Stage 2 프롬프트에 additions 항목의 required 키를 **스키마에서 읽어** 적는다.
//    키 목록을 여기 박지 않는다 — 스키마가 바뀌면 재고지 문구가 저절로 따라간다(tests/workflows/cross-required-fields.js).
//    교차 워커가 additions 에 required 필드를 빠뜨려 스키마 재출력이 났다(4/18 run).
const crossRequiredLine =
  `\n[필수 필드 — additions] 새 항목마다 ${CrossDeltaSchema.properties.additions.items.required.join(' · ')} 를 모두 채운다(스키마 required — 하나라도 빠지면 출력이 거부돼 다시 쓰게 된다)`
const crossDeltaLine =
  `\n[응답 모양 — delta] 위 목록에서 확인한 id 를 전부 reviewedIds 에 적는다. 동의는 reviewedIds 에만 두고 따로 쓰지 않는다. ` +
  `조정은 adjustments(id · newSeverity · note), 기각(false_positive)은 rejections(id · note — 실측 인용 필수)에 쓴다. 동의한 항목을 다시 서술하지 않는다.`
const catalogLine =
  '\n[점검 카탈로그] 에이전트 정의의 점검 카탈로그를 이 diff 에 대 보고 해당 항목마다 catalogHits(catalogId · target · verdict)에 적는다 — hit 는 반론 · 누락 발견으로도 낸다.'

// ════════ Stage 1: 독립 병렬 리뷰 (3-Model — Round 1 독립성) ════════
phase('Stage 1: arch/quality/correctness 독립 리뷰')
const [arch, quality, correctness] = await parallelWithRetry([
  () => callAgent(
    `${OVERRIDE}\n[역할] 아키텍처 리뷰어(review-arch 렌즈) — 설계 결정·레이어 위반·확장성\n${TARGET}${structuralLine}${craftLine}${targetArchLine}\n` +
    `[목표] 아키텍처 관점 issues (id는 A1, A2...) + strengths(max3) + overall_assessment. 각 issue에 evidence 인용 + origin.${slotsLine}`,
    { label: 'stage1-arch', agentType: 'fz:review-arch', model: 'opus', effort: EFFORT, schema: ArchCraftSchema }),
  () => callAgent(
    `${OVERRIDE}\n[역할] 품질 리뷰어(review-quality 렌즈) — 코드 품질·dead code·성능·일관성\n${TARGET}\n` +
    `[목표] 품질 관점 issues (id는 Q1, Q2...) + strengths(max3) + overall_assessment. 각 issue에 evidence 인용 + origin.${slotsLine}`,
    { label: 'stage1-quality', agentType: 'fz:review-quality', model: 'opus', effort: EFFORT, schema: PeerReviewSchema }),
  () => callAgent(
    `${OVERRIDE}\n[역할] 정확성 리뷰어(review-correctness 렌즈) — 요구사항 충족·로직 정확성·엣지 케이스\n${TARGET}\n` +
    `[목표] 정확성 관점 issues (id는 C1, C2...) + strengths(max3) + overall_assessment. 각 issue에 evidence 인용 + origin. ` +
    `함수 제거/책임 이전 감지 시 base 원본(prefetch)과 대조 — 원본 책임이 어디로 이전됐는지 추적.${slotsLine}`,
    { label: 'stage1-correctness', agentType: 'fz:review-correctness', model: 'opus', effort: EFFORT, schema: PeerReviewSchema }),
])
if (!arch && !quality && !correctness) { fallbackCount += 1; return { mode: 'fallback', reason: 'stage1 all null', metrics: metrics(0) } }
if (!arch || !quality || !correctness) log('WARN stage1 일부 null — 단독 진행 (해당 렌즈 결측)')

// id 네임스페이스 강제 — 리뷰어 간 id 충돌 방지 (스크립트 보장)
if (arch) arch.issues = arch.issues.map(f => ({ ...f, id: `A:${f.id}` }))
if (quality) quality.issues = quality.issues.map(f => ({ ...f, id: `Q:${f.id}` }))
if (correctness) correctness.issues = correctness.issues.map(f => ({ ...f, id: `C:${f.id}` }))

const reviews = [
  arch ? { agent: 'review-arch', ...arch } : null,
  quality ? { agent: 'review-quality', ...quality } : null,
  correctness ? { agent: 'review-correctness', ...correctness } : null,
].filter(Boolean)

// ════════ Stage 2: 교차 조정 ════════
// ⛔ correctness 는 교차 **입력**에 포함된다(리뷰어로는 불참 — 6-call 고정).
//    빼면 correctness 의 단독 major 가 `crossVerdict: unreviewed` 로 남는다. 입력만 늘리므로 call 수는 그대로다.
phase('Stage 2: 교차 severity 조정 (arch·quality 가 서로 + correctness 를 본다)')
let archOnPeers = null
let qualityOnPeers = null
let crossCoverage = null   // 렌즈별 reviewedIds 누락 id(null = 렌즈 결손)
if (arch && quality) {
  const correctnessIssues = correctness ? correctness.issues : []
  const peersOf = (own) => [].concat(own === 'arch' ? quality.issues : arch.issues, correctnessIssues)
  const peerFor = (own) => JSON.stringify(peersOf(own))
  const cnote = correctnessIssues.length
    ? `\n⛔ 위 목록에는 정확성 렌즈(id \`C:\`) issue 가 포함돼 있다 — 그것도 같은 기준으로 판정한다.`
    : ''
  const cross = await parallel([
    () => callAgent(
      `${OVERRIDE}\n[역할] 아키텍처 리뷰어 — 교차 조정\n${TARGET}\n[상대 issues] ${peerFor('arch')}${cnote}\n` +
      `[목표] 각 issue의 아키텍처 함의로 severity 조정(adjust+newSeverity)/동의(agree)/기각(false_positive — 실측 인용 필수). 놓친 아키텍처 issue는 additions(id A-X)로.${crossRequiredLine}${crossDeltaLine}`,
      { label: 'stage2-arch-on-peers', agentType: 'fz:review-arch', model: 'opus', effort: EFFORT, schema: CrossDeltaSchema }),
    () => callAgent(
      `${OVERRIDE}\n[역할] 품질 리뷰어 — 교차 보충\n${TARGET}\n[상대 issues] ${peerFor('quality')}${cnote}\n` +
      `[목표] 각 issue의 품질/성능 영향 보충으로 verdict 반환. 놓친 품질 issue는 additions(id Q-X)로.${crossRequiredLine}${crossDeltaLine}`,
      { label: 'stage2-quality-on-peers', agentType: 'fz:review-quality', model: 'opus', effort: EFFORT, schema: CrossDeltaSchema }),
  ])
  archOnPeers = cross[0]
  qualityOnPeers = cross[1]
  const a = expandCrossDelta(archOnPeers, peersOf('arch').map(f => f.id))
  const q = expandCrossDelta(qualityOnPeers, peersOf('quality').map(f => f.id))
  archOnPeers = a.result
  qualityOnPeers = q.result
  crossCoverage = { arch: a.missing, quality: q.missing }
  const lost = [a.missing, q.missing].filter(Boolean).reduce((n, m) => n + m.length, 0)
  if (lost) log(`WARN 교차 delta — reviewedIds 에 없는 상대 id ${lost}건 (unreviewed 로 남긴다)`)
  if (archOnPeers) archOnPeers.additions = archOnPeers.additions.map(f => ({ ...f, id: `XA:${f.id}` }))
  if (qualityOnPeers) qualityOnPeers.additions = qualityOnPeers.additions.map(f => ({ ...f, id: `XQ:${f.id}` }))
  if (!archOnPeers || !qualityOnPeers) log('WARN stage2 부분 null — 해당 측 조정 미반영')
}

// ════════ Stage 3: Counter DA (strengths 도전 + issues 반론) ════════
phase('Stage 3: counter DA')
const allIssues = []
  .concat(arch ? arch.issues : [], quality ? quality.issues : [], correctness ? correctness.issues : [])
  .concat(archOnPeers ? archOnPeers.additions : [], qualityOnPeers ? qualityOnPeers.additions : [])
const allStrengths = [].concat(arch ? arch.strengths : [], quality ? quality.strengths : [], correctness ? correctness.strengths : [])
const counter = await callAgent(
  `${OVERRIDE}\n[역할] 반론자(review-counter 렌즈) — Devil's Advocate\n${TARGET}\n` +
  `[issues] ${JSON.stringify(allIssues)}\n[strengths(정상/우수 판정)] ${JSON.stringify(allStrengths)}\n` +
  `[목표] (1) 각 issue를 실측 재검증 — 과장/오독이면 refute + 인용. (2) strengths에 "정말 문제 없나?" 반례 탐색 — 반례 발견 시 missedIssues(id CT-X)로. 라인 인용 오류를 특히 의심.${catalogLine}`,
  { label: 'stage3-counter', agentType: 'fz:review-counter', model: 'opus', effort: EFFORT, schema: CounterSchema })
if (!counter) log('WARN counter null — DA 패스 미수행 (issues 원판정 유지)')

// ════════ 병합 — 스크립트 binary 규칙 (id-기반 verdict 반영. Confidence Matrix/투표는 Lead) ════════
const crossById = crossIndex([
  { by: 'arch', result: archOnPeers }, { by: 'quality', result: qualityOnPeers },
])
const counterMap = {}
if (counter) for (const ch of counter.challenges) counterMap[ch.target] = ch

const mergedIssues = allIssues.map((f) => {
  const cross = crossFields(crossById[f.id])
  const ctr = counterMap[f.id]
  return {
    ...f,
    ...cross,
    // ⛔ `contested` 는 crossSeverity 가 없다 → 원본 severity 를 유지한다. 갈린 판정을
    //    조정으로 접으면 Lead 가 못 본 사이에 완화·강화가 확정된다.
    finalSeverity: cross.crossSeverity || f.severity,
    counterVerdict: ctr ? ctr.verdict : 'unchallenged',
    counterNote: ctr ? ctr.note : undefined,
    // false_positive/refute여도 제거하지 않음 — 최종 기각은 Lead 판정
  }
}).concat(counter ? counter.missedIssues.map(f => ({ ...f, id: `CT:${f.id}`, finalSeverity: f.severity, crossVerdict: 'counter_found', counterVerdict: 'uphold' })) : [])

// strength 도전 보존 (finding id에 매칭되지 않는 challenge는 strength 도전)
const issueIds = new Set(mergedIssues.map(f => f.id))
const strengthChallenges = counter ? counter.challenges.filter(ch => !issueIds.has(ch.target)) : []

const dist = {
  critical: mergedIssues.filter(f => f.finalSeverity === 'critical').length,
  major: mergedIssues.filter(f => f.finalSeverity === 'major').length,
  minor: mergedIssues.filter(f => f.finalSeverity === 'minor').length,
  suggestion: mergedIssues.filter(f => f.finalSeverity === 'suggestion').length,
  fpFlagged: mergedIssues.filter(f => f.crossVerdict === 'false_positive' || f.counterVerdict === 'refute').length,
  // ⛔ `contested` 는 fpFlagged 에 안 들어간다 — 한 렌즈가 false_positive 라 해도 다른
  //    렌즈가 갈렸으면 깨끗한 오탐이 아니다. 대신 별도로 세어 **보이게** 한다.
  //    (이 수치가 0 이 아니면 Lead 가 crossVerdicts 를 읽어야 한다.)
  contested: mergedIssues.filter(f => f.crossVerdict === 'contested').length,
  // 구조 축 주입 여부 — structuralContext는 optional이라 누락 시 에러 없이 꺼진다. 반환값으로 판별 가능하게 남긴다.
  structuralAxes: !!input.structuralContext,
}
dist.craftAxes = craftSummary(mergedIssues, arch)
log(`craft 축 — ${CRAFT_AXES.map(ax => `${ax} ${dist.craftAxes.counts[ax]}`).join(' / ')} · axisCoverage ${dist.craftAxes.axisCoverage ? dist.craftAxes.axisCoverage.length + '행' : '⛔없음'}${dist.craftAxes.missingAxes.length ? ` · ⛔빠진 축 ${dist.craftAxes.missingAxes.join('·')}` : ''}`)
log(`issues ${mergedIssues.length}건 — critical ${dist.critical} / major ${dist.major} / minor ${dist.minor} / suggestion ${dist.suggestion} / FP·refute 플래그 ${dist.fpFlagged} / 판정갈림 ${dist.contested} / 구조축 ${dist.structuralAxes ? 'ON' : '⛔OFF'} (최종 투표·Matrix는 Lead)`)

// stagesCompleted = 완전 완주 stage 수 (stage2 미완주+stage3 완주 시 오보고 방지)
const s1full = !!(arch && quality && correctness)
const s2full = !!(archOnPeers && qualityOnPeers)
const s3full = !!counter
const stagesCompleted = [s1full, s2full, s3full].filter(Boolean).length
return {
  mode: 'workflow',
  tier: 3,
  stage2Ran: !!(archOnPeers || qualityOnPeers),
  stage3Ran: !!counter,
  reviews,          // 원본 per-agent (strengths/overall_assessment 포함)
  issues: mergedIssues,
  crossAdjustments: { archOnPeers, qualityOnPeers },
  crossCoverage,
  strengthChallenges,  // counter의 strength 반례 (Lead 판정 입력)
  catalogHits: counter && Array.isArray(counter.catalogHits) ? counter.catalogHits : [],
  distribution: dist,
  inputEcho: { intentContext: input.intentContext },   // 받은 글 그대로 — 깊은 실행 Curate · render 의 intent_echo_ok 입력
  metrics: metrics(stagesCompleted),  // Lead가 experiment-log §5.7 fz-peer-review 테이블 기록
}
