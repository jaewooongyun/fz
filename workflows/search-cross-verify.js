// workflows/search-cross-verify.js — fz-search 교차 검증 탐색
//
// [API 계약 — verified: modules/workflow-contract.md + pilot 실측 (discover-adversarial.js)]
//   표준 패턴 3종 적용: OVERRIDE / args 방어 파싱 + fail-fast / agentType fz: prefix.
//   호출(Lead, SKILL.md 절차 — workflow-contract 0단계 준비 cp → cmp -s 뒤 복사본): Workflow({ scriptPath: '{WORK_DIR}/search-cross-verify.js',
//     args: { query, codeContext } })
//   effort 계약: 전 agent() 호출 model+effort 명시 — effort 값은 args.effort(Lead 세션 effort · 미지정 'xhigh' — modules/mode-gate.md § effort). 특정 콜에서 effort 옵션 거부 회귀 시 그 콜의 effort 키만 제거(모델 유지).
//   반환: { mode:'workflow', results:[{file,line,symbol,kind,note,sources,confidence}], metrics }
//     또는 { mode:'fallback', reason, metrics } → Lead는 실패 복구 사다리(modules/workflow-contract.md L1~L4) — ⛔ 즉시 SOLO 아님, L4는 사용자 승인 후. wall-clock은 Lead 측정.
//
// [설계]
//   Stage1 독립 병렬: search-symbolic(심볼) + search-pattern(텍스트) — Round 1 독립성 구조 보장.
//   Stage2 교차: 각자 상대 결과를 받아 FP 판정/보완 (cross-verify Round 2 동형).
//   Stage3 병합: plan-structure 렌즈 + fable (동일성 판정 = 해석 작업 — skill-authoring §11 · workflow-contract 분류). 3-Tier 수렴 merge 판단 지점.
//   등급 부여: 스크립트 binary 규칙 — ★★★ 양쪽 발견 / ★★ 단독+교차확인 / ★ 단독+교차미확인
//     병합자의 sources · crossVerified 는 주장이다 — 스크립트가 이 실행의 렌즈 · 교차 결손으로 걸러 등급을 매긴다(렌즈 결손 = 전 항목 ★ · 교차 결손 = 교차 확인 불인정).
//   budget 가드: 해당 없음 — 고정 5-call(가변 fan-out 없음). workflow-contract 거버넌스 단서 참조.

export const meta = {
  name: 'search-cross-verify',
  description: 'fz-search --deep · fz-pr-digest 내부 — 두 스킬이 인자를 준비해 부른다. 직접 실행하지 않는다',
}

const FindingsSchema = {
  type: 'object', required: ['findings'],
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object', required: ['id', 'kind', 'file', 'note'],
        properties: {
          id: { type: 'string', description: '탐색자 내 고유 id (예: S1, P3)' },
          kind: { type: 'string', enum: ['definition', 'reference', 'usage', 'config', 'doc'] },
          file: { type: 'string' },
          line: { type: 'number' },
          symbol: { type: 'string' },
          note: { type: 'string', description: '발견 근거 — 실제 Read/Grep 출력 인용' },
        },
      },
    },
  },
}

const CrossSchema = {
  type: 'object', required: ['reviewed', 'additions'],
  properties: {
    reviewed: {
      type: 'array',
      items: {
        type: 'object', required: ['id', 'verdict', 'note'],
        properties: {
          id: { type: 'string', description: '상대 탐색자의 finding id' },
          verdict: { type: 'string', enum: ['confirmed', 'false_positive'] },
          note: { type: 'string', description: '판정 근거 — false_positive는 교차 실측 인용 필수' },
        },
      },
    },
    additions: FindingsSchema.properties.findings,
  },
}

const MergeSchema = {
  type: 'object', required: ['merged'],
  properties: {
    merged: {
      type: 'array',
      items: {
        type: 'object', required: ['file', 'kind', 'note', 'sources', 'crossVerified'],
        properties: {
          file: { type: 'string' },
          line: { type: 'number' },
          symbol: { type: 'string' },
          kind: { type: 'string', enum: ['definition', 'reference', 'usage', 'config', 'doc'] },
          note: { type: 'string' },
          sources: { type: 'array', items: { type: 'string', enum: ['symbolic', 'pattern'] }, minItems: 1 },
          crossVerified: { type: 'boolean', description: '교차 단계에서 confirmed 판정을 받았는가' },
        },
      },
    },
  },
}

const OVERRIDE =
  '[Workflow 모드 오버라이드] P2P 통신 없음. ' +
  '에이전트 정의의 Phase 절차·티켓 폴더(WORK_DIR)·이전 세션·메모리 컨텍스트 로딩도 적용하지 않는다 — ' +
  '이 프롬프트의 [질의]/[탐색 범위]가 이 콜의 과제 범위다 — 앞에 실린 사용자 요청은 이 콜을 부른 배경이다. 범위 밖 일은 하지 않고, 요청과 과제가 어긋나 보이면 반환의 자유 텍스트 칸에 그 사실을 적는다. ' +
  '무관한 작업 폴더(티켓 폴더·토픽 폴더 등)를 읽지 말 것. 탐색은 [탐색 범위]가 지시한 경로만. ' +
  '보고하는 모든 주장은 이 세션의 도구 결과 또는 프롬프트가 제공한 입력 데이터를 근거로 지목할 수 있어야 한다. [verified:] 태그는 해당 출력/입력을 확인한 경우에만. 외부 모델 판정 인용 시 원문 그대로 + [외부: name] 태그 — 재포장·재수치화 금지. 실행 제안 금지: git 상태변경(commit/push 등)·raw GPT CLI 호출은 직접 명령으로 제안하지 말고 사용자/스킬 경유로만 안내한다. ' +
  '최종 텍스트가 반환값. 멀티턴 없음 — 1-shot raw data. ⛔ advisor 도 호출하지 않는다(스톨 시 런타임이 6회 반복해 시간을 태우고, 비용이 워크플로 계측 밖으로 샌다). 출력은 schema 준수 JSON.'

// ── args 방어 파싱 (workflow-contract 표준 패턴 2 — scriptPath 호출 시 args는 JSON 문자열 도착) ──
const input = (() => {
  if (args && typeof args === 'object') return args
  if (typeof args === 'string') { try { return JSON.parse(args) } catch (e) { return null } }
  return null
})()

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

// fail-fast (workflow-contract 표준 패턴 2)
if (!input || !input.query || !input.codeContext) {
  log(`FATAL args invalid (typeof=${typeof args}) — query/codeContext 필수. fallback`)
  fallbackCount += 1
  return { mode: 'fallback', reason: `args invalid: typeof=${typeof args}`, metrics: metrics(0) }
}
// effort = Lead 세션 effort(args.effort — modules/mode-gate.md § effort). 미지정이면 'xhigh'(기준선 불변), 허용값 밖이면 fallback
const EFFORT = input.effort === undefined ? 'xhigh' : input.effort
if (!['low', 'medium', 'high', 'xhigh', 'max'].includes(EFFORT)) {
  log(`FATAL args invalid — effort=${JSON.stringify(input.effort)}: low · medium · high · xhigh · max. fallback`)
  fallbackCount += 1
  return { mode: 'fallback', reason: `args invalid: effort=${JSON.stringify(input.effort)}`, metrics: metrics(0) }
}

// 질문과 범위 — 1단계 프롬프트의 두 줄과 같은 글이다. 교차 · 병합 단계에도 싣는다(OVERRIDE 가 이 두 칸을 과제 범위로 가리킨다)
const TASK_CTX = `\n[질의] ${input.query}\n[탐색 범위] ${input.codeContext}`

// ════════ Stage 1: 독립 병렬 탐색 (Round 1 독립성 — 피어 데이터 미주입) ════════
phase('Stage 1: 심볼/패턴 독립 탐색')
const [sym, pat] = await parallel([
  () => callAgent(
    `${OVERRIDE}\n[역할] 심볼 탐색자(search-symbolic 렌즈) — 정의/참조/타입 관계 중심\n` +
    `[질의] ${input.query}\n[탐색 범위] ${input.codeContext}\n` +
    `[목표] 질의 대상의 정의·참조·사용처를 심볼 관점으로 전수 수집. 각 발견에 근거 인용.`,
    { label: 'stage1-symbolic', agentType: 'fz:search-symbolic', model: 'sonnet', effort: EFFORT, schema: FindingsSchema }),
  () => callAgent(
    `${OVERRIDE}\n[역할] 패턴 탐색자(search-pattern 렌즈) — Grep/Glob 텍스트·파일 패턴 중심\n` +
    `[질의] ${input.query}\n[탐색 범위] ${input.codeContext}\n` +
    `[목표] 질의 대상을 텍스트 패턴으로 전수 수집 (주석/문서/설정 포함). 각 발견에 근거 인용.`,
    { label: 'stage1-pattern', agentType: 'fz:search-pattern', model: 'sonnet', effort: EFFORT, schema: FindingsSchema }),
])
if (!sym && !pat) { fallbackCount += 1; return { mode: 'fallback', reason: 'stage1 both null', metrics: metrics(0) } }
if (!sym || !pat) log('WARN stage1 한쪽 null — 단독 진행 (등급 상한 ★)')

// id 네임스페이스 강제 (리뷰 C-3 동형 교정)
if (sym) sym.findings = sym.findings.map(f => ({ ...f, id: `S:${f.id}` }))
if (pat) pat.findings = pat.findings.map(f => ({ ...f, id: `P:${f.id}` }))

// ════════ Stage 2: 교차 검증 (상대 결과 주입 — FP 제거 + 보완) ════════
phase('Stage 2: 교차 검증')
let crossOnPattern = null // symbolic이 pattern 결과를 심볼 레벨로 검증
let crossOnSymbolic = null // pattern이 symbolic 결과를 텍스트로 보완
if (sym && pat) {
  const crossResults = await parallel([
    () => callAgent(
      `${OVERRIDE}\n[역할] 심볼 탐색자 — 교차 검증${TASK_CTX}\n[상대(패턴) 발견] ${JSON.stringify(pat.findings)}\n` +
      `[목표] 각 발견을 심볼 레벨로 확인 — false_positive 판정은 교차 실측 인용 시만. 패턴이 놓친 심볼 발견은 additions로.`,
      { label: 'stage2-sym-on-pat', agentType: 'fz:search-symbolic', model: 'sonnet', effort: EFFORT, schema: CrossSchema }),
    () => callAgent(
      `${OVERRIDE}\n[역할] 패턴 탐색자 — 교차 보완${TASK_CTX}\n[상대(심볼) 발견] ${JSON.stringify(sym.findings)}\n` +
      `[목표] 각 발견을 텍스트 레벨로 확인 + 추가 사용처(주석/문서/설정) additions로. false_positive는 실측 인용 시만.`,
      { label: 'stage2-pat-on-sym', agentType: 'fz:search-pattern', model: 'sonnet', effort: EFFORT, schema: CrossSchema }),
  ])
  crossOnPattern = crossResults[0]
  crossOnSymbolic = crossResults[1]
  if (!crossOnPattern || !crossOnSymbolic) log('WARN stage2 부분 null — 교차 확인을 인정하지 않는다(단독 출처 항목은 등급 ★)')
}

// ════════ Stage 3: 병합 (fable 언어 지시 — 동일성 판정은 해석 작업) ════════
phase('Stage 3: 병합 + 등급')
const merged = await callAgent(
  `${OVERRIDE}\n[역할] 검색 결과 병합자${TASK_CTX}\n` +
  `[심볼 발견] ${JSON.stringify(sym ? sym.findings : [])}\n[패턴 발견] ${JSON.stringify(pat ? pat.findings : [])}\n` +
  `[교차 판정(패턴측에 대한)] ${JSON.stringify(crossOnPattern)}\n[교차 판정(심볼측에 대한)] ${JSON.stringify(crossOnSymbolic)}\n` +
  `[목표] 동일 발견을 병합하고 sources에 출처(symbolic/pattern) 전부 표기. ` +
  `crossVerified는 교차 단계 confirmed 판정 여부. false_positive 판정 항목만 제외(근거 인용 항목 한정) — 그 외 무근거 탈락 금지.`,
  { label: 'stage3-merge', agentType: 'fz:plan-structure', model: 'fable', effort: EFFORT, schema: MergeSchema }) // fable 명시 = 검색 에이전트(sonnet) 대비 synthesis 우위 유지 (model 생략 시 agent 정의 model:sonnet 강등 위험)
if (!merged) {
  fallbackCount += 1
  const doneStages = (sym && pat) ? ((crossOnPattern && crossOnSymbolic) ? 2 : 1) : 1 // 리뷰 C-2 교정: 하드코딩 제거
  return { mode: 'fallback', reason: 'merge null', metrics: metrics(doneStages) }
}

// 등급 부여 — 스크립트 binary 규칙(정본 · workflow-contract 분류)
// ⛔ 병합자의 sources · crossVerified 는 주장이다 — 이 실행에서 실제로 일어난 일로 거른다:
//    출처는 중복을 걷어 센다 · 렌즈 하나라도 null 이면 전 항목 ★(위 '등급 상한 ★' 로그) · 교차 확인은 교차 판정 둘이 다 있을 때만 인정한다.
//    항목은 버리지 않는다(등급만 낮춘다). 콜이 전부 성공한 뒤 병합자가 지어낸 출처 · 교차 확인은 여기서 걸러지지 않는다 —
//    병합 스키마에 원본 finding id 연결이 없다.
const bothLenses = !!(sym && pat)
const bothCross = !!(crossOnPattern && crossOnSymbolic)
const results = merged.merged.map((m) => {
  const distinct = new Set(m.sources.filter(s => s === 'symbolic' || s === 'pattern')).size
  return { ...m, confidence: !bothLenses ? '★' : (distinct === 2 ? '★★★' : (m.crossVerified && bothCross ? '★★' : '★')) }
})
const dist = { three: results.filter(r => r.confidence === '★★★').length, two: results.filter(r => r.confidence === '★★').length, one: results.filter(r => r.confidence === '★').length }
log(`등급 분포: ★★★ ${dist.three} / ★★ ${dist.two} / ★ ${dist.one}`)

// stagesCompleted = 완전 완주한 stage 수 (리뷰 Q2 동형 교정)
const stagesCompleted = [!!(sym && pat), !!(crossOnPattern && crossOnSymbolic), !!merged].filter(Boolean).length
return {
  mode: 'workflow',
  query: input.query,
  results,
  gradeDistribution: dist,
  metrics: metrics(stagesCompleted),
}
