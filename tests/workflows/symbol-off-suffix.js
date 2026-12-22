// plan-lean2 · code-pair 심볼 도구 꺼짐 접미 (F-1198 · F-1233) — symbolToolsOff 를 미지정 · false · true 로 각각 돌려 워커 콜 입력을 모은다.
// plan-lean2 구역 셀:
//   unset-four-workers      미지정 실행의 콜이 네 워커(edge · full · impact-arch · merge)이고 어느 프롬프트에도 꺼짐 줄이 없다
//   false-equals-unset      false 는 네 콜 입력(label · agentType · model · effort · schema · prompt)이 미지정과 바이트 같다
//   true-suffix-all-four    true 는 네 콜 모두 미지정판 프롬프트 끝에 줄바꿈 + 지정 문장 한 줄만 더한 것이다(다른 칸 · 다른 바이트 변화 0 · 콜 수 같음)
//   predicate-controls      판정식 대조 — 접미 없는 입력은 0 · 한 콜에만 붙인 입력은 1 이다(4 가 아니다)
// default-off-regression.js OPTIONS 의 '켬 != 기준' 은 콜 하나에만 붙여도 통과한다 — 네 콜 모두는 이 러너가 본다.
// ⛔ FZ_WF_ROOT 로 symbolToolsOff 도입 이전 트리를 같은 셀로 돌리면 true-suffix-all-four 가 FAIL 이어야 한다(옵션이 없어 접미 0).
// code-pair 구역 (F-1233) — 같은 옵션을 code-pair 에 준다. 검토 이슈가 있어 stage3-revise 까지 도는 full(4콜) · light(3콜) 두 경로를 정해진 순서(full → light)로 이어 본다:
//   cp-unset-no-line        미지정 실행이 두 경로 모두 stage3-revise 까지 돌고 어느 콜 프롬프트에도 꺼짐 줄이 없다
//   cp-false-equals-unset   false 는 모든 콜 입력(label · agentType · model · effort · schema · prompt)이 미지정과 바이트 같다
//   cp-true-suffix-all      true 는 모든 콜이 미지정판 프롬프트 끝에 줄바꿈 + 지정 문장 한 줄만 더한 것이다(다른 칸 · 다른 바이트 변화 0 · 콜 수 같음 ·
//                           접미 콜 수 = CP_PATHS 에서 낸 기대 콜 수 7)
//   cp-predicate-controls   판정식 대조 — 접미 없는 입력은 0 · 한 콜에만 붙인 입력은 1 이다
//   콜 수집은 stack-skill-channel.js 처럼 하네스를 직접 부른다(default-off-regression.js callsOf 의 응답 표에는 code-pair 가 없다).
//   ⛔ 같은 FZ_WF_ROOT 변이에서 cp-true-suffix-all 도 FAIL 이어야 한다(옵션이 없어 접미 0 — 러너 비0).
// exit: 0 전건 통과(plan-lean2 구역 끝 'SUFFIX_OK calls=4' · 끝 줄 'CP_SUFFIX_OK calls=7' — 두 구역 모두 통과할 때만) · 1 어느 구역이든 단언 실패
'use strict'
const path = require('path')
const { run } = require('../lib/wf_harness')
const { SCENARIOS, callsOf, firstDiff } = require('./default-off-regression')

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')
const WF = path.join(ROOT, 'workflows', 'plan-lean2.js')
// 기대 문장은 워크플로에서 읽지 않고 따로 적는다 — 워크플로 쪽 문장이 바뀌면 이 러너가 잡는다
const LINE = '[symbol tools: off — Lead 상태 기록이 Serena 미사용이다. Serena 도구를 부르지 말고 Grep · Read 로 확인한다]'
const WORKERS = 'lean2-edge,lean2-full,lean2-impact-arch,lean2-merge'   // 정렬한 label

let fail = 0
function check(name, cond, got) {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${cond ? '' : ` — ${got}`}`)
  if (!cond) fail += 1
}

// 기준 콜과 같은 자리의 콜이 프롬프트 끝에 줄바꿈 + LINE 만 더하고 나머지 칸이 같은 수
const suffixed = (base, got) => base.filter((c, i) => {
  const g = got[i]
  return !!g && g.prompt === `${c.prompt}\n${LINE}` && ['label', 'agentType', 'model', 'effort', 'schema'].every(k => g[k] === c[k])
}).length
const labels = calls => calls.map(c => c.label).sort().join(',')

// ── code-pair 구역 (F-1233) — 검토 이슈가 있어 stage3-revise 까지 도는 응답 표. changeset 은 결함이 없다(앵커 1줄 = spanLines 1) ──
const CP = path.join(ROOT, 'workflows', 'code-pair.js')
const CP_CS = { files: [{ path: 'a.js', changeKind: 'modify', symbolEdits: [{ symbol: 'f', intent: 'i', newBody: 'x', oldAnchor: 'a', spanLines: 1 }], rationale: 'r' }],
  summary: 's', buildExpectation: 'b' }
const CP_ISSUES = { verdict: 'issues', issues: [{ id: 'R1', severity: 'minor', detail: 'd' }] }
const CP_TABLE = { 'stage1-impl': CP_CS, 'stage2-review-arch': CP_ISSUES, 'stage2-review-quality': { verdict: 'pass', issues: [] },
  'stage2-review': CP_ISSUES, 'stage3-revise': CP_CS }
// 경로마다 정렬한 label — full = 구현 → arch ∥ quality → 수정 · light(complexity 3) = 구현 → arch 단독 → 수정
const CP_PATHS = { full: 'stage1-impl,stage2-review-arch,stage2-review-quality,stage3-revise', light: 'stage1-impl,stage2-review,stage3-revise' }
// 기대 접미 콜 수 = 경로마다 콜 수의 합(full 4 + light 3) — 형제 셀 true-suffix-all-four 처럼 정확한 값으로 본다
const CP_WANT = Object.values(CP_PATHS).reduce((s, l) => s + l.split(',').length, 0)
// 하네스 calls 는 스키마를 불리언으로만 남긴다 — responder 가 콜 입력을 default-off-regression.js callsOf 와 같은 칸으로 모은다
async function cpCalls(mode, extra) {
  const calls = []
  await run(CP, {
    args: Object.assign({ mode, stepSpec: { id: 'S1', title: 't', goal: 'g', files: ['a.js'], verify: { kind: 'manual', criterion: 'c' }, complexity: 3 },
      contextPath: '/tmp/step-context.md', changesetTarget: 'repo' }, extra),
    responder: (prompt, opts) => {
      calls.push({ label: opts.label, agentType: opts.agentType, model: opts.model, effort: opts.effort,
                   schema: JSON.stringify(opts.schema || null), prompt })
      return CP_TABLE[opts.label] === undefined ? null : JSON.parse(JSON.stringify(CP_TABLE[opts.label]))
    },
  })
  return calls
}
// 경로별로 돌린다 — 이어 붙일 때는 늘 CP_PATHS 순서(full → light)라 같은 자리 대조(firstDiff · suffixed)가 경로를 섞지 않는다
const cpByPath = async extra => {
  const out = {}
  for (const mode of Object.keys(CP_PATHS)) out[mode] = await cpCalls(mode, extra)
  return out
}
const cpFlat = byPath => Object.keys(CP_PATHS).flatMap(m => byPath[m])

;(async () => {
  const sc = SCENARIOS['plan-lean2'][0]
  const unset = await callsOf(WF, 'plan-lean2', sc, {})
  const off = await callsOf(WF, 'plan-lean2', sc, { symbolToolsOff: false })
  const on = await callsOf(WF, 'plan-lean2', sc, { symbolToolsOff: true })
  check('unset-four-workers — 미지정 실행의 콜이 네 워커이고 꺼짐 줄이 없다',
    labels(unset) === WORKERS && !unset.some(c => c.prompt.includes('[symbol tools: off')), labels(unset))
  check('false-equals-unset — false 는 네 콜 입력이 미지정과 바이트 같다',
    off.length === unset.length && firstDiff(off, unset) === null, firstDiff(off, unset) || `콜 ${off.length}`)
  const n = suffixed(unset, on)
  check('true-suffix-all-four — true 는 네 콜 모두 미지정판 끝에 지정 문장 한 줄만 더했다(콜 수 같음)',
    on.length === unset.length && n === unset.length && n === 4, `접미 콜 ${n} · 콜 ${on.length}/${unset.length}`)
  const one = unset.map(c => (c.label === 'lean2-edge' ? Object.assign({}, c, { prompt: `${c.prompt}\n${LINE}` }) : c))
  check('predicate-controls — 판정식이 접미 없는 입력에 0 · 한 콜에만 붙인 입력에 1 을 낸다',
    suffixed(unset, unset) === 0 && suffixed(unset, one) === 1, `없음 ${suffixed(unset, unset)} · 한 콜 ${suffixed(unset, one)}`)
  console.log(`\nplan-lean2 symbolToolsOff 접미 ${fail ? '실패 ' + fail + '건' : '전건 통과'}`)
  if (!fail) console.log(`SUFFIX_OK calls=${n}`)
  // ── code-pair 구역 (F-1233) — 위 plan-lean2 구역과 그 끝 줄은 그대로 두고 이어 본다 ──
  const cpBefore = fail
  const cpUnsetBy = await cpByPath({})
  const cpUnset = cpFlat(cpUnsetBy)
  const cpOff = cpFlat(await cpByPath({ symbolToolsOff: false }))
  const cpOn = cpFlat(await cpByPath({ symbolToolsOff: true }))
  const astray = Object.keys(CP_PATHS).filter(m => labels(cpUnsetBy[m]) !== CP_PATHS[m])
  check('cp-unset-no-line — 미지정 실행이 full · light 모두 stage3-revise 까지 돌고 어느 콜 프롬프트에도 꺼짐 줄이 없다',
    astray.length === 0 && !cpUnset.some(c => c.prompt.includes('[symbol tools: off')),
    astray.map(m => `${m} ${labels(cpUnsetBy[m])}`).join(' · ') || '꺼짐 줄 있음')
  check('cp-false-equals-unset — false 는 모든 콜 입력이 미지정과 바이트 같다',
    cpOff.length === cpUnset.length && firstDiff(cpOff, cpUnset) === null, firstDiff(cpOff, cpUnset) || `콜 ${cpOff.length}`)
  const cpN = suffixed(cpUnset, cpOn)
  check('cp-true-suffix-all — true 는 모든 콜이 미지정판 끝에 지정 문장 한 줄만 더했다(콜 수 같음)',
    cpOn.length === cpUnset.length && cpN === cpUnset.length && cpN === CP_WANT, `접미 콜 ${cpN}/${CP_WANT} · 콜 ${cpOn.length}/${cpUnset.length}`)
  const cpOne = cpUnset.map((c, i) => (i === 0 ? Object.assign({}, c, { prompt: `${c.prompt}\n${LINE}` }) : c))
  check('cp-predicate-controls — 판정식이 접미 없는 입력에 0 · 한 콜에만 붙인 입력에 1 을 낸다',
    suffixed(cpUnset, cpUnset) === 0 && suffixed(cpUnset, cpOne) === 1, `없음 ${suffixed(cpUnset, cpUnset)} · 한 콜 ${suffixed(cpUnset, cpOne)}`)
  const cpFail = fail - cpBefore
  console.log(`\ncode-pair symbolToolsOff 접미 ${cpFail ? '실패 ' + cpFail + '건' : '전건 통과'}`)
  // 끝 줄은 두 구역 모두 통과할 때만 낸다 — 이 줄만 보는 검사가 plan-lean2 구역의 실패를 놓치지 않게
  if (!fail) console.log(`CP_SUFFIX_OK calls=${cpN}`)
  process.exit(fail ? 1 : 0)
})().catch(e => { console.log(`FAIL  실행 오류 — ${e.message}`); process.exit(1) })
