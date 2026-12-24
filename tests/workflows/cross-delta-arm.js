// 교차 delta 응답 (S19b) — 교차 워커가 동의를 id 로만 내도 판정 하나하나가 병합 결과에 그대로 닿는다.
//
// ⛔ 이 테스트는 두 층을 본다.
//    ① 펴기 함수 단위 판정(peer-review 의 PURE:cross-delta 블록을 추출해 실행)
//    ② 워크플로를 harness 로 돌린 병합 판정 == 손으로 적은 기대표(peer-review)
// ⛔ 보는 범위: 판정 필드(finalSeverity · crossVerdict · crossSeverity · 갈린 판정 목록 · counterVerdict)와 adjust · false_positive 의 note.
//    agree 의 note 는 응답에 없다(출력을 줄이는 몫).
// ⛔ reviewedIds 에서 빠진 id 는 agree 가 되면 안 된다 — unreviewed 로 남고 crossCoverage 에 보고된다(전수 확인 보존).
// ⛔ FZ_WF_ROOT 로 기준 트리를 같은 셀로 돌리면 FAIL 줄이 나와야 한다(기준에는 이 응답 꼴이 없다).
'use strict'
const fs = require('fs')
const path = require('path')
const { ISSUE, lens, cross, runPeer } = require('../lib/peer_review_calls')

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')
const BEGIN = '>>> PURE:cross-delta'
const END = '<<< PURE:cross-delta'

let fail = 0
function check(name, cond, got) {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${cond ? '' : ` — ${got}`}`)
  if (!cond) fail += 1
}

function blockOf(file) {
  const src = fs.readFileSync(file, 'utf8')
  const i = src.indexOf(BEGIN), j = src.indexOf(END)
  if (i < 0 || j < 0 || j < i) return null
  return src.slice(src.lastIndexOf('\n', i) + 1, src.indexOf('\n', j))
}

// ── ① 펴기 함수 ──
const orig = blockOf(path.join(ROOT, 'workflows', 'peer-review.js'))
check('peer-review 에 PURE:cross-delta 블록이 있다', orig !== null, '마커 없음')
if (orig) {
  const scope = {}
  new Function('exports', `${orig}\nexports.expandCrossDelta = expandCrossDelta`)(scope)
  const X = scope.expandCrossDelta
  const e1 = X({ reviewedIds: ['a', 'b', 'c'], adjustments: [{ id: 'b', newSeverity: 'critical', note: 'nb' }],
    rejections: [{ id: 'c', note: 'nc' }], additions: [{ id: 'n' }] }, ['a', 'b', 'c'])
  check('펴기: 동의 · 조정 · 기각 → agree · adjust · false_positive',
    JSON.stringify(e1.result.adjustments) === JSON.stringify([{ id: 'a', verdict: 'agree' },
      { id: 'b', verdict: 'adjust', newSeverity: 'critical', note: 'nb' }, { id: 'c', verdict: 'false_positive', note: 'nc' }])
    && e1.missing.length === 0 && e1.result.additions.length === 1, JSON.stringify(e1))
  const e2 = X({ reviewedIds: ['a'], adjustments: [{ id: 'b', newSeverity: 'minor', note: 'n' }], rejections: [], additions: [] }, ['a', 'b', 'd'])
  check('펴기: reviewedIds 에 없는 id 는 missing — agree 로 채우지 않는다',
    JSON.stringify(e2.missing) === '["d"]' && !e2.result.adjustments.some(x => x.id === 'd'), JSON.stringify(e2))
  check('펴기: 조정한 id 는 reviewedIds 에 없어도 확인한 것이다', !e2.missing.includes('b'), JSON.stringify(e2.missing))
  const e3 = X({ reviewedIds: ['a', 'a', 'b'], adjustments: [], rejections: [{ id: 'b', note: 'n' }], additions: [] }, ['a', 'b'])
  check('펴기: 중복 id 는 한 번 · 기각한 id 는 agree 와 겹치지 않는다',
    e3.result.adjustments.filter(x => x.id === 'a').length === 1
    && e3.result.adjustments.filter(x => x.id === 'b').map(x => x.verdict).join() === 'false_positive', JSON.stringify(e3.result.adjustments))
  const e4 = X(null, ['a'])
  check('펴기: 렌즈 결손(null) → result null · missing null', e4.result === null && e4.missing === null, JSON.stringify(e4))
  let e5
  try { e5 = X({ adjustments: [] }, ['a']) } catch (err) { e5 = { threw: err.message } }
  check('펴기: 필드가 빠져도 throw 없이 편다(전부 missing)', !!e5 && !e5.threw && JSON.stringify(e5.missing) === '["a"]', JSON.stringify(e5))
}

// ── ② harness 병합 판정 ──
const at = (id, severity, file, line_range) => ({ ...ISSUE, id, severity, file, line_range, discoveryAxis: 'structure' })
// 교차 입력: arch 는 Q:Q1 · Q:Q2 · C:C1, quality 는 A:A1 · C:C1 을 본다. C:C1 은 두 렌즈가 갈린다(contested)
const RESP = {
  'stage1-arch': lens([at('A1', 'major', 'F.swift', '10-20')]),
  'stage1-quality': lens([at('Q1', 'minor', 'F.swift', '15-25'), at('Q2', 'minor', 'G.swift', '5')]),
  'stage1-correctness': lens([at('C1', 'major', 'H.swift', '1')]),
  'stage2-arch-on-peers': cross({ reviewedIds: ['Q:Q1', 'Q:Q2', 'C:C1'], adjustments: [{ id: 'Q:Q2', newSeverity: 'major', note: 'arch 조정' }],
    rejections: [{ id: 'C:C1', note: 'arch 기각' }], additions: [at('X1', 'minor', 'K.swift', '3')] }),
  'stage2-quality-on-peers': cross({ reviewedIds: ['A:A1', 'C:C1'], adjustments: [{ id: 'A:A1', newSeverity: 'critical', note: 'quality 조정' }] }),
}
// 위 응답에서 나와야 하는 판정 — 손으로 적었다(옛 전체 응답 경로로 돌린 결과와도 같음을 그 경로를 걷기 전에 확인했다 · 0.69.0)
const WANT = [
  { id: 'A:A1', severity: 'major', finalSeverity: 'critical', crossVerdict: 'adjust', crossSeverity: 'critical', counterVerdict: 'unchallenged', note: 'quality 조정' },
  { id: 'C:C1', severity: 'major', finalSeverity: 'major', crossVerdict: 'contested', crossVerdicts: ['arch:false_positive:', 'quality:agree:'], counterVerdict: 'unchallenged' },
  { id: 'Q:Q1', severity: 'minor', finalSeverity: 'minor', crossVerdict: 'agree', counterVerdict: 'unchallenged' },
  { id: 'Q:Q2', severity: 'minor', finalSeverity: 'major', crossVerdict: 'adjust', crossSeverity: 'major', counterVerdict: 'unchallenged', note: 'arch 조정' },
  { id: 'XA:X1', severity: 'minor', finalSeverity: 'minor', crossVerdict: 'unreviewed', counterVerdict: 'unchallenged' },
]
async function go(over) {
  const { result, calls } = await runPeer(path.join(ROOT, 'workflows', 'peer-review.js'), {}, { ...RESP, ...over })
  return { result: result || {}, cross: calls.filter(c => /^stage2-/.test(c.label)), items: (result && result.issues) || [] }
}
const byId = (a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0)
const decide = items => JSON.stringify(items.map(f => ({
  id: f.id, severity: f.severity, finalSeverity: f.finalSeverity, crossVerdict: f.crossVerdict, crossSeverity: f.crossSeverity,
  crossVerdicts: f.crossVerdicts && f.crossVerdicts.map(v => `${v.by}:${v.verdict}:${v.newSeverity || ''}`),
  counterVerdict: f.counterVerdict,
  note: f.crossVerdict === 'adjust' || f.crossVerdict === 'false_positive' ? f.crossNote : undefined,
})).sort(byId))
const verdictOf = (o, id) => (o.items.find(f => f.id === id) || {}).crossVerdict
const usesDelta = o => o.cross.length === 2 && o.cross.every(c => c.schema && c.schema.properties && c.schema.properties.reviewedIds && /\[응답 모양 — delta\]/.test(c.prompt))

;(async () => {
  const delta = await go()
  check('delta 는 교차 두 콜에 delta 스키마 · 응답 모양 줄을 쓴다', usesDelta(delta), `교차 ${delta.cross.length}콜`)
  check(`병합 판정 == 손으로 적은 기대 ${WANT.length}건`, decide(delta.items) === JSON.stringify(WANT), `\n    기대 ${JSON.stringify(WANT)}\n    실제 ${decide(delta.items)}`)
  check('delta crossCoverage 누락 0', !!delta.result.crossCoverage && delta.result.crossCoverage.arch.length === 0
    && delta.result.crossCoverage.quality.length === 0, JSON.stringify(delta.result.crossCoverage))

  // 전수 확인 보존 — arch 가 reviewedIds 에서 id 하나를 빠뜨린다
  const label = 'stage2-arch-on-peers', gone = 'Q:Q1'
  const miss = await go({ [label]: { ...RESP[label], reviewedIds: RESP[label].reviewedIds.filter(id => id !== gone) } })
  check(`reviewedIds 에서 빠진 ${gone} 은 agree 가 아니라 unreviewed · crossCoverage 에 보고`,
    verdictOf(miss, gone) === 'unreviewed' && !!miss.result.crossCoverage && JSON.stringify(miss.result.crossCoverage.arch) === JSON.stringify([gone]),
    JSON.stringify({ verdict: verdictOf(miss, gone), coverage: miss.result.crossCoverage }))
  console.log(`\n교차 delta arm ${fail ? '실패 ' + fail + '건' : '전건 통과'} (대상 ${path.relative(process.cwd(), ROOT) || '.'})`)
  process.exit(fail ? 1 : 0)
})().catch(e => { console.log(`FAIL  실행 오류 — ${e.message}`); process.exit(1) })
