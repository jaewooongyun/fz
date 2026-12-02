// VerifySpec 칸 운반(F-779) — plan-lean2 · plan-collaborative 가 계획 콜에 넘기는 스키마의 VerifySpec(pin 칸을 가진 노드)에
//   instrument_review(type string) 칸이 있다. default-off-regression 은 plan-lean2 만 돌린다 — plan-collaborative 의 칸을 지워도 그쪽은 통과한다.
//   셀: verifyspec-instrument-review-<워크플로> — 그 콜이 나갔고(스키마 1개 이상 · 0 개면 FAIL — 빈 목록의 every 는 참이다) 모든 VerifySpec 에 칸이 있다
//   ⛔ 워크플로 VerifySpec 에서 instrument_review 를 지우면 그 워크플로 셀이 FAIL 이어야 한다
'use strict'
const path = require('path')
const { run } = require('../lib/wf_harness')
const { responder } = require('./failure-injection')   // plan-collaborative 를 끝까지 돌리는 응답 표(선례: stack-skill-channel.js)

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')
const ARGS = { requirement: '합성 요구', codeContextPath: '/tmp/code-context.md' }
const TARGETS = [['plan-lean2', 'lean2-full'], ['plan-collaborative', 'stage4-integrate']]   // [워크플로, VerifySpec 이 실리는 콜 — collaborative 는 PlanSchema]

function specs(node, out = []) {
  if (node && typeof node === 'object') {
    if (node.properties && node.properties.pin) out.push(node)
    for (const v of Object.values(node)) specs(v, out)
  }
  return out
}

;(async () => {
  let fail = 0
  for (const [wf, label] of TARGETS) {
    const seen = [], base = responder([])
    await run(path.join(ROOT, 'workflows', `${wf}.js`), {
      args: ARGS,
      responder: (prompt, opts) => {
        if (opts.label === label) seen.push(opts.schema)
        return base(prompt, opts)
      },
    })
    const vs = seen.flatMap(s => specs(s))
    const ok = vs.length > 0 && vs.every(v => v.properties.instrument_review && v.properties.instrument_review.type === 'string')
    console.log(`${ok ? 'PASS' : 'FAIL'}  verifyspec-instrument-review-${wf} — ${label} 콜 ${seen.length} · VerifySpec ${vs.length}${ok ? '' : ' · 칸 없음 또는 콜 미도달'}`)
    if (!ok) fail += 1
  }
  console.log(fail ? `${fail} 건 실패` : 'VERIFYSPEC_INSTRUMENT_REVIEW_OK')
  process.exit(fail ? 1 : 0)
})().catch(e => { console.log(`UNRUN — ${e && e.message}`); process.exit(2) })
