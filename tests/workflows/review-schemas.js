// 리뷰 워크플로 스키마 시험 기반 (round 2 S8 · S9) — 워크플로를 통째로 돌려 각 콜에 실제로 넘어간 opts.schema · 프롬프트 · 반환을 잡아 본다.
//   PURE 블록 · 소스 문자열 grep 이 아니라 런타임이 받는 스키마 그대로다(사본 · 옵션 분기를 지난 값).
// ⛔ 셀:
//   review-schemas-loaded      peer-review 의 Stage 1 세 콜 스키마를 잡았다(0 이면 아래 셀이 공허하게 통과한다)
//   f072-oracle-required       기본 args — Stage 1 세 콜 · craft 사본의 이슈 항목 required 에 oracle 이 있고 properties.oracle 이 문자열이다
//   f072-oracle-off-absent     oracleField:false — 이슈 항목에 oracle 이 없다(롤백 경로 · 기준 바이트 동일은 default-off-regression.js)
//   f775-evidence-form         기본 args — Stage 1 세 콜 · deep 교차 · counter 의 이슈 항목 evidence 설명이 근거 꼴(`path:line` · 원문 그대로)이고
//                              evidenceForm:false 면 원 설명 그대로(롤백 — 기준 바이트 동일은 default-off-regression.js)
//   f072-oracle-deep-all-calls deep — 교차 additions · counter missedIssues 의 이슈 항목에도 oracle 이 필수다(사본이 네 곳에 퍼져 있다)
//   f559-gap-in-enum           peer-review 기본의 arch axisCoverage status 에 gap 이 있고 craft 줄이 gap 을
//                              설명한다 · judgmentSlots:false 면 gap 이 없다(롤백)
//   f559-vocab-union-handled   Claude enum(peer-review 가 실제로 보낸 값) ∪ GPT axis_coverage enum ⊆ review_merge.AXIS_RANK 키
//                              (어휘는 통일하지 않는다 — 병합기가 둘 다 이름으로 안다. 모르는 값의 gap 대체로 통과하지 않는다)
//   f448-premises-peer-review  peer-review 기본 — Stage 1 세 콜 루트 required 에 unverifiedPremises(claim · why · howToMeasure) · 교차 · counter 루트엔 없다
//   f178-limits-slot-in-schema 이슈 항목(Stage 1 · 교차 additions · counter)에 limits(kind 세 값) — review_merge 가 그 kind 로 cap 한다
//   f117-dynamic-axis-prompt   Stage 1 렌즈 프롬프트에 동적 축(상태 × 이벤트) · 설계 대안 질문 블록 — 교차 · counter 프롬프트엔 없다
//   catalog-hits-counter-schema  (S19) counter 콜 — peer-review 기본(deep) 에서 스키마 사본에 catalogHits(catalogId ·
//                              target · verdict — severity · evidence 없음) · 프롬프트 [점검 카탈로그] · 반환 catalogHits. 끄면 셋 다 없다 · Stage 1 · 교차엔 없다
'use strict'
const fs = require('fs')
const path = require('path')
const { execFileSync } = require('child_process')
const { run } = require('../lib/wf_harness')

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')
const WF = name => path.join(ROOT, 'workflows', `${name}.js`)
const ARGS = { diffPath: '/tmp/diff.patch', intentContext: '합성 의도', structuralContext: '합성 구조 축 브리프' }
const S1P = ['stage1-arch', 'stage1-quality', 'stage1-correctness']
const LATER_P = ['stage2-arch-on-peers', 'stage2-quality-on-peers', 'stage3-counter']
let fail = 0
let total = 0
function check(name, cond, got) {
  total += 1
  if (cond) console.log(`PASS ${name}`)
  else { console.log(`FAIL ${name} — ${got}`); fail += 1 }
}

// 이슈 항목 = required 에 discoveryAxis 가 있고 properties.evidence 가 있는 객체(peer-review)
function issueItems(schema, out = []) {
  if (!schema || typeof schema !== 'object') return out
  if (Array.isArray(schema.required) && schema.required.includes('discoveryAxis') && schema.properties && schema.properties.evidence) out.push(schema)
  for (const v of Object.values(schema)) issueItems(v, out)
  return out
}
// 발견 항목 = properties 에 severity · evidence 가 있는 객체
function findingItems(schema, out = []) {
  if (!schema || typeof schema !== 'object') return out
  if (schema.properties && schema.properties.severity && schema.properties.evidence) out.push(schema)
  for (const v of Object.values(schema)) findingItems(v, out)
  return out
}
function statusEnums(schema, out = []) {
  if (!schema || typeof schema !== 'object') return out
  const p = schema.properties
  if (p && p.axis && p.status && Array.isArray(p.status.enum)) out.push(p.status.enum)
  for (const v of Object.values(schema)) statusEnums(v, out)
  return out
}
const hasOracle = it => it.required.includes('oracle') && it.properties.oracle && it.properties.oracle.type === 'string'
const hasPremises = s => !!s && s.required.includes('unverifiedPremises') && s.properties.unverifiedPremises &&
  ['claim', 'why', 'howToMeasure'].every(k => s.properties.unverifiedPremises.items.required.includes(k))
const noPremises = s => !!s && !s.required.includes('unverifiedPremises') && !s.properties.unverifiedPremises
const hasLimits = it => it.properties.limits && it.properties.limits.items.properties.kind.enum.join() === 'final-state-ok,premise-island,weak-evidence'
const DYN = ['[동적 축 질문]', '설계 대안']
const hasDyn = p => typeof p === 'string' && DYN.every(m => p.includes(m))

const major = { id: 'Q1', file: 'a.swift', line_range: '10-12', severity: 'major', perspective: 'p', discoveryAxis: 'code_quality',
  origin: 'regression', description: 'd', evidence: 'e', confidence: 90, oracle: 'code: a.swift:10' }
const PEER_RESP = {
  'stage1-arch': { issues: [], strengths: [], overall_assessment: 'o', axisCoverage: [] },
  'stage1-quality': { issues: [major], strengths: [], overall_assessment: 'o' },
  'stage1-correctness': { issues: [], strengths: [], overall_assessment: 'o' },
  'stage2-arch-on-peers': { reviewedIds: [], adjustments: [], rejections: [], additions: [] },
  'stage2-quality-on-peers': { reviewedIds: [], adjustments: [], rejections: [], additions: [] },
  'stage3-counter': { challenges: [], missedIssues: [] },
}
async function capture(wf, extra, resp) {
  const schemas = {}
  const prompts = {}
  const r = await run(WF(wf), { args: { ...ARGS, ...extra },
    responder: (p, opts) => { schemas[opts.label] = opts.schema; prompts[opts.label] = p; return resp[opts.label] || null } })
  return { schemas, prompts, result: r.result }
}

;(async () => {
  // ── S8 · F-072 ──
  const def = (await capture('peer-review', {}, PEER_RESP)).schemas
  const s1 = S1P.filter(k => def[k])
  check('review-schemas-loaded', s1.length === 3 && s1.every(k => issueItems(def[k]).length > 0), `Stage 1 스키마 ${s1.length}/3`)
  check('f072-oracle-required', s1.length === 3 && s1.every(k => issueItems(def[k]).every(hasOracle)),
    s1.map(k => `${k}:${issueItems(def[k]).map(hasOracle)}`).join(' '))
  const off = (await capture('peer-review', { oracleField: false }, PEER_RESP)).schemas
  check('f072-oracle-off-absent', S1P.every(k => off[k] && issueItems(off[k]).every(it => !it.required.includes('oracle') && !it.properties.oracle)),
    'oracleField:false 인데 oracle 이 남았다')
  const deep = (await capture('peer-review', { deep: true }, PEER_RESP)).schemas
  const later = LATER_P.filter(k => deep[k])
  check('f072-oracle-deep-all-calls', later.length === 3 && later.every(k => issueItems(deep[k]).length > 0 && issueItems(deep[k]).every(hasOracle)),
    later.map(k => `${k}:${issueItems(deep[k]).map(hasOracle)}`).join(' ') || '교차 · counter 콜 0')

  // ── F-775 · 근거 꼴 ──
  const evOff = (await capture('peer-review', { evidenceForm: false }, PEER_RESP)).schemas
  const formed = it => /`path:line`/.test(it.properties.evidence.description) && /원문 그대로/.test(it.properties.evidence.description)
  check('f775-evidence-form', s1.length === 3 && s1.every(k => issueItems(def[k]).every(formed)) && later.length === 3
    && later.every(k => issueItems(deep[k]).every(formed)) && S1P.every(k => evOff[k] && issueItems(evOff[k]).every(it => !formed(it))),
    s1.map(k => `${k}:${issueItems(def[k]).map(formed)}`).join(' ') + ' · off ' + S1P.map(k => evOff[k] && issueItems(evOff[k]).map(formed)).join(' '))

  // ── S9 · 판정 한계 칸 ──
  const peerDef = await capture('peer-review', {}, PEER_RESP)
  const peerOff = await capture('peer-review', { judgmentSlots: false }, PEER_RESP)
  const peerDeep = await capture('peer-review', { deep: true }, PEER_RESP)
  const gapIn = c => statusEnums(c.schemas['stage1-arch']).some(e => e.includes('gap'))
  const gapLine = c => (c.prompts['stage1-arch'] || '').includes('finding · none · gap · not_applicable') && c.prompts['stage1-arch'].includes('gap=판정 못 함')
  check('f559-gap-in-enum', gapIn(peerDef) && gapLine(peerDef) && !gapIn(peerOff) && !gapLine(peerOff),
    `peer 기본 ${gapIn(peerDef)}/${gapLine(peerDef)} · peer 끔 ${gapIn(peerOff)}/${gapLine(peerOff)}`)

  let rankKeys = null
  try {
    rankKeys = JSON.parse(execFileSync('python3', ['-c',
      'import json, sys; sys.path.insert(0, sys.argv[1]); import review_merge as m; print(json.dumps(sorted(m.AXIS_RANK)))',
      path.join(ROOT, 'scripts')], { encoding: 'utf8' }))
  } catch (e) { console.log(`UNRUN: review_merge.AXIS_RANK 를 읽지 못했다 — ${e.message}`); process.exit(2) }
  const gptEnum = JSON.parse(fs.readFileSync(path.join(ROOT, 'schemas', 'gpt_independent_review_schema.json'), 'utf8'))
    .properties.axis_coverage.items.properties.status.enum
  const claudeEnum = [...new Set(statusEnums(peerDef.schemas['stage1-arch']).flat())]
  const union = [...new Set([...claudeEnum, ...gptEnum])]
  const missing = union.filter(v => !rankKeys.includes(v))
  check('f559-vocab-union-handled', claudeEnum.length > 0 && gptEnum.length > 0 && missing.length === 0,
    `Claude ${claudeEnum} ∪ GPT ${gptEnum} 중 AXIS_RANK(${rankKeys}) 밖: ${missing}`)

  check('f448-premises-peer-review', S1P.every(k => hasPremises(peerDef.schemas[k])) && LATER_P.every(k => noPremises(peerDeep.schemas[k]))
    && S1P.every(k => noPremises(peerOff.schemas[k])),
    `기본 ${S1P.map(k => hasPremises(peerDef.schemas[k]))} · 뒤 콜 ${LATER_P.map(k => noPremises(peerDeep.schemas[k]))} · 끔 ${S1P.map(k => noPremises(peerOff.schemas[k]))}`)
  const peerItems = [...S1P.flatMap(k => findingItems(peerDef.schemas[k])), ...LATER_P.flatMap(k => findingItems(peerDeep.schemas[k]))]
  const offItems = S1P.flatMap(k => findingItems(peerOff.schemas[k]))
  check('f178-limits-slot-in-schema', peerItems.length >= 6 && peerItems.every(hasLimits)
    && offItems.length >= 3 && offItems.every(it => !it.properties.limits),
    `peer ${peerItems.map(hasLimits)} · 끔 ${offItems.map(it => !it.properties.limits)}`)

  check('f117-dynamic-axis-prompt', S1P.every(k => hasDyn(peerDef.prompts[k])) && LATER_P.every(k => !hasDyn(peerDeep.prompts[k]))
    && S1P.every(k => !hasDyn(peerOff.prompts[k])),
    `peer ${S1P.map(k => hasDyn(peerDef.prompts[k]))} · 끔 ${S1P.map(k => hasDyn(peerOff.prompts[k]))}`)

  // ── S19 · 점검 카탈로그 적용 결과 칸 ──
  const hasCatalog = s => !!s && s.required.includes('catalogHits') && !!s.properties.catalogHits &&
    ['catalogId', 'target', 'verdict'].every(k => s.properties.catalogHits.items.required.includes(k)) &&
    s.properties.catalogHits.items.properties.verdict.enum.join() === 'hit,clear,unchecked' &&
    !s.properties.catalogHits.items.properties.severity && !s.properties.catalogHits.items.properties.evidence
  const noCatalog = s => !!s && !s.required.includes('catalogHits') && !s.properties.catalogHits
  const MARK = '[점검 카탈로그]'
  const HIT = { catalogId: 'F-556', target: 'a.swift:10', verdict: 'hit' }
  const peerCat = await capture('peer-review', { deep: true }, { ...PEER_RESP, 'stage3-counter': { challenges: [], missedIssues: [], catalogHits: [HIT] } })
  const peerCatOff = await capture('peer-review', { deep: true, catalogHits: false }, PEER_RESP)
  const ctr = c => c.schemas['stage3-counter']
  const ctrP = c => c.prompts['stage3-counter'] || ''
  check('catalog-hits-counter-schema',
    hasCatalog(ctr(peerCat)) && ctrP(peerCat).includes(MARK) && JSON.stringify(peerCat.result.catalogHits) === JSON.stringify([HIT])
    && noCatalog(ctr(peerCatOff)) && !ctrP(peerCatOff).includes(MARK) && !('catalogHits' in peerCatOff.result)
    && [...S1P, ...LATER_P.slice(0, 2)].every(k => noCatalog(peerCat.schemas[k])),
    `peer deep ${hasCatalog(ctr(peerCat))}/${JSON.stringify(peerCat.result && peerCat.result.catalogHits)} · peer 끔 ${noCatalog(ctr(peerCatOff))}`)

  console.log(`review-schemas: ${fail ? 'FAIL' : 'OK'} (${total - fail}/${total})`)
  process.exit(fail ? 1 : 0)
})().catch(e => { console.log(`UNRUN: 워크플로 실행 실패 — ${e && e.message}`); process.exit(2) })
