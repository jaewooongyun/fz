// 실패 주입 A — 기존 워크플로의 렌즈별 null 이 "완주" 로 보고되지 않는다 (S24a).
//
// 대상: peer-review(Tier 2·3). 나머지 워크플로는 throw 셀만 둔다.
// 셀마다 워커 하나를 죽이고(가짜 런타임에서 null 반환) 두 가지를 본다.
//   ① 완주로 계산되지 않는다 — metrics.stagesCompleted < 그 경로의 완주 기준, 또는 mode:'fallback'
//   ② 해당 신호가 나온다 — 워크플로가 결손을 알리는 필드(nullCount · reviews)
// 대조 셀(아무도 죽이지 않음)은 완주 기준에 도달해야 한다 — 그래야 ① 의 "미달" 이 주입 때문임을 안다.
// throw 셀: 같은 워커가 null 을 돌려주는 대신 **던진다**(스폰 예외). 워크플로는 그것을 null 워커로 접는다 —
//   run 이 reject 하지 않고 · nullCount ≥ 1(음수 아님) · 던진 사유가 로그에 남는다. 기존 묶음은 null 셀과 같은 미달 · 신호도 본다.
//   ⛔ 신호만 보면 접지 않아도 통과한다 — 하네스 parallel 이 던진 자리를 null 로 돌려줘 미달 신호는 그대로 나온다. 그래서 nullCount 를 본다.
//   discover-adversarial(lean · deep) · search-cross-verify 는 throw 셀만 둔다(throwOnly — null 셀은 이 묶음의 범위가 아니다).
// throw≡null 셀: throw 셀마다 같은 label 에 null 을 주입한 run 을 하나 더 돌려 반환 전체(JSON)가 같은지 본다 — §12 판별 표 5행
//   "반환은 같은 콜이 null 을 돌려준 때와 같다" 의 오라클이다. throwOnly 묶음도 이 비교용 null run 은 돈다(null 셀 단언은 두지 않는다).
//   덮는 label: workflows/*.js 의 정적 label 전부 + 템플릿 label 의 전개(cost:r1 · r2 · deep-0 · deep-lump, lens:세 렌즈) — 'throw≡null label 전수'
//   셀이 소스의 label 과 대조해 빠진 것이 있으면 FAIL 한다. 변형 묶음이 닿기 어려운 경로를 연다: 'discover-adversarial deep(예산<20%)' = cost:deep-lump(하네스 budgetTotal ·
//   budgetPerCall 로 잔여 예산을 20% 밑으로 내린다).
//   제외: swarm.js 의 swarm:<조각 id> — 입력 조각이 만드는 동적 label 이라 여기 묶음으로 닿지 않는다. tests/workflows/swarm-budget.js
//   throw-null-equivalence 가 조각 하나에 throw 와 null 을 나란히 주입해 같은 비교를 한다. 제외는 사유와 함께 출력에 찍고,
//   끝에 'throw≡null 동치 N쌍 · 워크플로 W개' 를 찍는다.
// 재시도 회복 셀: 병렬 재시도 래퍼(peer-review Stage 1)에서 같은 label 의 첫 호출만 null 이면
//   nullCount 0(잔존 null) · agentCalls = 대조 + 1 · 완주 기준 도달 · 재시도 성공 로그. 재시도도 null 이면 nullCount 1 · 완주 아님.
//   대상: peer-review Tier 2(Lite) 의 stage1-arch · stage1-quality · stage1-correctness.
// ⛔ 스크립트를 통째로 돌린다(tests/lib/wf_harness.js). 워커 응답은 label 로 고른 최소 객체다.
//   런처 · 병합 · divergence 가 실패한 GPT 산출로 판정을 만들지 않는지는 tests/fixtures/gpt/failure-injection/run.sh --scope launcher 가 본다.
// 응답 표(RESP · responder)는 tests/workflows/stack-skill-channel.js 가 재사용한다(require — 실행부는 직접 실행할 때만 돈다).
'use strict'
const fs = require('fs')
const path = require('path')
const { run } = require('../lib/wf_harness')

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')
const wf = name => path.join(ROOT, 'workflows', name)

const LENS = { issues: [], strengths: ['s'], overall_assessment: 'ok' }
const MAJOR = { id: 'A1', severity: 'major', file: 'a.swift', line_range: '10-12', title: 't', evidence: 'e', origin: 'introduced' }
const CROSS = { adjustments: [], additions: [] }
const RESP = {
  'stage1-arch': { ...LENS, findings: [], okAreas: [] },
  'stage1-quality': { ...LENS, findings: [], okAreas: [] },
  'stage1-correctness': { ...LENS },
  'stage2-arch-on-peers': CROSS, 'stage2-quality-on-peers': CROSS,
  'stage3-counter': { challenges: [], missedFindings: [], missedIssues: [] },
  // search-cross-verify
  'stage1-symbolic': { findings: [] }, 'stage1-pattern': { findings: [] },
  'stage2-sym-on-pat': { verdicts: [], additions: [] }, 'stage2-pat-on-sym': { verdicts: [], additions: [] },
  'stage3-merge': { merged: [] },
  // discover-adversarial (lean · deep)
  'r1-paths': { paths: [{ id: 'P1' }] }, 'cost:r1': { costs: [] }, 'r2-paths': { paths: [{ id: 'P2' }] }, 'cost:r2': { costs: [] },
  'lens:reuse-first': { paths: [{ id: 'L1' }] }, 'lens:greenfield': { paths: [{ id: 'L2' }] }, 'lens:hybrid': { paths: [{ id: 'L3' }] },
  'merge': { paths: [{ id: 'M1' }] }, 'cost:deep-0': { costs: [] }, 'cost:deep-lump': { costs: [] },
  'landscape': { tradeoffs: [], openQuestions: [] },
}
const THROWN = 'injected spawn failure'
const responder = (dead, extra = {}, thrown = []) => (prompt, opts) => {
  if (thrown.includes(opts.label)) throw new Error(THROWN)
  return dead.includes(opts.label) ? null : JSON.parse(JSON.stringify(Object.assign({}, RESP[opts.label], extra[opts.label] || {})))
}
// 재시도 회복 셀 — 같은 label 의 앞 n 번 호출만 null(n 1 = 첫 시도만 · n 2 = 재시도도)
const flaky = (lab, n, extra) => {
  let k = 0
  const base = responder([], extra)
  return (prompt, opts) => (opts.label === lab && k++ < n ? null : base(prompt, opts))
}
module.exports = { RESP, responder }

// 워크플로별 경로 · 완주 기준 · 결손 신호
const SUITES = [
  { name: 'peer-review Tier 3', file: 'peer-review.js', full: 3,
    args: { diffPath: '/tmp/d.diff', intentContext: 'i', deep: true },
    dead: ['stage1-arch', 'stage1-quality', 'stage1-correctness', 'stage2-arch-on-peers', 'stage2-quality-on-peers', 'stage3-counter'],
    first: ['stage1-arch', 'stage1-quality', 'stage1-correctness'],
    signal: (r, lab) => r.metrics && r.metrics.nullCount >= 1 && (!lab.startsWith('stage1-') || r.reviews.length < 3), signalName: 'nullCount·reviews' },
  { name: 'peer-review Tier 2(교차 발화)', file: 'peer-review.js', full: 2,
    args: { diffPath: '/tmp/d.diff', intentContext: 'i' }, extra: { 'stage1-arch': { issues: [MAJOR] } },
    dead: ['stage1-quality', 'stage1-correctness', 'stage2-arch-on-peers', 'stage2-quality-on-peers'],
    first: ['stage1-arch', 'stage1-quality', 'stage1-correctness'],
    signal: (r, lab) => r.metrics && r.metrics.nullCount >= 1 && (!lab.startsWith('stage1-') || r.reviews.length < 3), signalName: 'nullCount·reviews' },
  { name: 'peer-review Tier 2(Lite)', file: 'peer-review.js', full: 1,
    args: { diffPath: '/tmp/d.diff', intentContext: 'i' },
    dead: ['stage1-arch', 'stage1-quality', 'stage1-correctness'], first: ['stage1-arch', 'stage1-quality', 'stage1-correctness'],
    retry: ['stage1-arch', 'stage1-quality', 'stage1-correctness'],
    signal: r => r.metrics && r.metrics.nullCount >= 1 && r.reviews.length < 3, signalName: 'nullCount·reviews' },
  // throw 셀만 두는 묶음 — done 은 그 워크플로의 완주 수(대조 셀용)
  { name: 'search-cross-verify', file: 'search-cross-verify.js', full: 3, throwOnly: true,
    args: { query: 'q', codeContext: '/tmp' }, dead: ['stage1-symbolic', 'stage1-pattern', 'stage2-sym-on-pat', 'stage2-pat-on-sym', 'stage3-merge'] },
  { name: 'discover-adversarial lean', file: 'discover-adversarial.js', full: 2, throwOnly: true, done: r => r.metrics.roundsCompleted,
    args: { problem: 'p', codeContextPath: '/tmp/c.md' }, dead: ['r1-paths', 'cost:r1', 'r2-paths', 'cost:r2', 'landscape'] },
  { name: 'discover-adversarial deep', file: 'discover-adversarial.js', full: 2, throwOnly: true, done: r => r.metrics.roundsCompleted,
    args: { problem: 'p', codeContextPath: '/tmp/c.md', deep: true }, dead: ['lens:reuse-first', 'lens:greenfield', 'lens:hybrid', 'merge', 'cost:deep-0', 'landscape'] },
  // 변형 — 렌즈 3 + 병합 4콜 × 21 = 84 를 쓰면 잔여 16 < 20% 라 경로별 평가가 일괄 1콜(cost:deep-lump)로 줄어든다(시작 때 잔여 100 ≥ 40% 라 deep 은 돈다)
  { name: 'discover-adversarial deep(예산<20%)', file: 'discover-adversarial.js', full: 2, throwOnly: true, done: r => r.metrics.roundsCompleted,
    args: { problem: 'p', codeContextPath: '/tmp/c.md', deep: true }, harness: { budgetTotal: 100, budgetPerCall: 21 }, dead: ['cost:deep-lump'] },
]
// throw≡null label 전수 — 소스의 템플릿 label 은 이 묶음들이 실제로 내는 값으로 전개한다(cost:deep-<i> 는 병합 경로마다 하나 — 여기 병합 응답은 경로 1개)
const EXPAND = {
  'discover-adversarial.js': { 'cost:${lensLabel}': ['cost:r1', 'cost:r2', 'cost:deep-0', 'cost:deep-lump'], 'lens:${lens}': ['lens:reuse-first', 'lens:greenfield', 'lens:hybrid'] },
}
// 동치에서 빼는 label 과 사유 — 출력에 찍는다
const EXCLUDE = {
  'swarm.js': { 'swarm:${f.id}': '입력 조각 id 로 만드는 동적 label — tests/workflows/swarm-budget.js throw-null-equivalence 가 조각 하나에 throw 와 null 을 나란히 주입해 반환 전체를 비교한다' },
}

let fail = 0
function check(name, cond, got) {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${cond ? '' : ` — ${got}`}`)
  if (!cond) fail += 1
}
const brief = r => JSON.stringify({ mode: r.mode, stages: r.metrics && r.metrics.stagesCompleted, nullCount: r.metrics && r.metrics.nullCount,
  degraded: r.degraded, missingLenses: r.missingLenses, reviews: r.reviews && r.reviews.length, verdict: r.reviewVerdict, lenses: r.lensesCompleted })

if (require.main === module) (async () => {
  const go = (s, resp) => run(wf(s.file), Object.assign({ args: s.args, responder: resp }, s.harness))
  const covered = new Set(), files = new Set()
  let pairs = 0
  for (const s of SUITES) {
    const done = s.done || (r => r.metrics.stagesCompleted)
    const ctl = (await go(s, responder([], s.extra))).result
    check(`${s.name} · 대조(주입 없음) → 완주 ${s.full}`, ctl.mode === 'workflow' && done(ctl) === s.full, brief(ctl))
    // 재시도 회복 셀 — 잔존 null 규칙(§12 반환 metrics): 성공한 재시도는 첫 시도의 null 을 세지 않고, agentCalls 는 실제 호출 수다
    for (const lab of s.retry || []) {
      const tries = x => x.calls.filter(c => c.label === lab).length
      const once = await go(s, flaky(lab, 1, s.extra)), r1 = once.result
      check(`${s.name} · ${lab} 첫 시도 null → 재시도 회복 · nullCount 0 · agentCalls 대조+1 · 완주 ${s.full} · 재시도 성공 로그`,
        r1.mode === 'workflow' && r1.metrics.nullCount === 0 && r1.metrics.agentCalls === ctl.metrics.agentCalls + 1 && tries(once) === 2 && done(r1) === s.full
          && once.logs.some(l => l.includes('재시도 성공')),
        `${brief(r1)} · agentCalls ${r1.metrics.agentCalls}(대조 ${ctl.metrics.agentCalls}) · ${lab} 콜 ${tries(once)}`)
      // 재시도도 null 이면 그 렌즈 없이 진행한다 — 뒤 단계가 줄 수 있어 agentCalls 대신 그 label 의 콜 수(첫 시도 + 재시도 1회)를 본다
      const twice = await go(s, flaky(lab, 2, s.extra)), r2 = twice.result
      check(`${s.name} · ${lab} 재시도도 null → nullCount 1(잔존 — 0 · 2 아님) · 재시도 1회 · 완주 아님`,
        r2.metrics.nullCount === 1 && tries(twice) === 2 && (r2.mode === 'fallback' || done(r2) < s.full),
        `${brief(r2)} · ${lab} 콜 ${tries(twice)}`)
    }
    // throw 셀 — 셀마다 따로 잡는다: run 이 reject 하면 그 셀만 FAIL 이고 나머지는 계속 돈다
    for (const lab of [...new Set(s.dead.concat(s.throwOnly ? [] : s.first))]) {
      let out = null, err = null
      try { out = await go(s, responder([], s.extra, [lab])) } catch (e) { err = e }
      const r = out && out.result, m = (r && r.metrics) || {}
      const short = !!r && (s.throwOnly || r.mode === 'fallback' || (done(r) < s.full && s.signal(r, lab)))
      check(`${s.name} · ${lab} throw → reject 없이 반환 · nullCount ≥ 1 · 사유가 로그에${s.throwOnly ? '' : ' · null 셀과 같은 미달 · 신호'}`,
        !err && short && m.nullCount >= 1 && m.agentCalls >= 1 && out.logs.some(l => l.includes(THROWN)),
        err ? `reject — ${err.message}` : brief(r))
      // throw≡null — 같은 label 에 null 을 주입한 run 과 반환 전체가 같다(metrics · 렌즈 원문 · 신호 필드까지)
      const nul = (await go(s, responder([lab], s.extra))).result
      check(`${s.name} · ${lab} throw≡null → 반환 전체가 null 주입 run 과 같다`, !err && JSON.stringify(r) === JSON.stringify(nul),
        err ? `reject — ${err.message}` : `throw ${brief(r)} · null ${brief(nul)}`)
      pairs += 1
      covered.add(`${s.file}:${lab}`)
      files.add(s.file)
    }
    if (s.throwOnly) continue
    for (const lab of s.dead) {
      const r = (await go(s, responder([lab], s.extra))).result
      check(`${s.name} · ${lab} null → 완주 아님(<${s.full})`, r.mode === 'fallback' || r.metrics.stagesCompleted < s.full, brief(r))
      check(`${s.name} · ${lab} null → 신호(${s.signalName})`, r.mode === 'fallback' || s.signal(r, lab), brief(r))
    }
    const firstDead = [].concat(s.first)
    const f = (await go(s, responder(firstDead, s.extra))).result
    check(`${s.name} · 첫 단계 전부 null(${firstDead.join('·')}) → fallback`, f.mode === 'fallback', brief(f))
  }
  // throw≡null label 전수 — workflows/*.js 의 label 리터럴(템플릿은 EXPAND 로 전개)이 전부 동치 셀에 있거나 EXCLUDE 에 사유와 함께 있다
  const want = [], unknown = []
  let excluded = 0
  for (const name of fs.readdirSync(path.join(ROOT, 'workflows')).filter(n => n.endsWith('.js')).sort()) {
    for (const m of fs.readFileSync(wf(name), 'utf8').matchAll(/label:\s*(['`])([^'`]+)\1/g)) {
      const lab = m[2]
      const why = (EXCLUDE[name] || {})[lab]
      if (why) { excluded += 1; console.log(`NOTE  throw≡null 제외 — ${name} ${lab}: ${why}`); continue }
      if (!lab.includes('${')) { want.push(`${name}:${lab}`); continue }
      const ex = (EXPAND[name] || {})[lab]
      if (ex) want.push(...ex.map(x => `${name}:${x}`))
      else unknown.push(`${name}:${lab}(전개 목록 없음)`)
    }
  }
  const missing = want.filter(k => !covered.has(k)).concat(unknown)
  check(`throw≡null label 전수 — workflows/*.js 정적 label · 템플릿 전개 ${want.length}개가 전부 동치 셀에 있다(제외 ${excluded}건 — 사유는 위 NOTE)`,
    want.length > 0 && !missing.length, `빠짐 ${missing.join(' · ')}`)
  console.log(`throw≡null 동치 ${pairs}쌍 · 워크플로 ${files.size}개`)
  console.log(`\n실패 주입 ${fail ? '실패 ' + fail + '건' : '전건 통과'}`)
  process.exit(fail ? 1 : 0)
})().catch(e => { console.log(`FAIL  실행 오류 — ${e.message}`); process.exit(1) })
