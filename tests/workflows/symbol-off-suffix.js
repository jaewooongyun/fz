// plan-lean2 심볼 도구 꺼짐 접미 (F-1198) — symbolToolsOff 를 미지정 · false · true 로 각각 돌려 네 워커 콜의 입력을 모은다.
// 셀:
//   unset-four-workers      미지정 실행의 콜이 네 워커(edge · full · impact-arch · merge)이고 어느 프롬프트에도 꺼짐 줄이 없다
//   false-equals-unset      false 는 네 콜 입력(label · agentType · model · effort · schema · prompt)이 미지정과 바이트 같다
//   true-suffix-all-four    true 는 네 콜 모두 미지정판 프롬프트 끝에 줄바꿈 + 지정 문장 한 줄만 더한 것이다(다른 칸 · 다른 바이트 변화 0 · 콜 수 같음)
//   predicate-controls      판정식 대조 — 접미 없는 입력은 0 · 한 콜에만 붙인 입력은 1 이다(4 가 아니다)
// default-off-regression.js OPTIONS 의 '켬 != 기준' 은 콜 하나에만 붙여도 통과한다 — 네 콜 모두는 이 러너가 본다.
// ⛔ FZ_WF_ROOT 로 symbolToolsOff 도입 이전 트리를 같은 셀로 돌리면 true-suffix-all-four 가 FAIL 이어야 한다(옵션이 없어 접미 0).
// exit: 0 전건 통과(끝 줄 'SUFFIX_OK calls=4') · 1 단언 실패
'use strict'
const path = require('path')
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
  process.exit(fail ? 1 : 0)
})().catch(e => { console.log(`FAIL  실행 오류 — ${e.message}`); process.exit(1) })
