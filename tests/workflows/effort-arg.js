// 워커 effort 전달 — 워크플로가 args.effort(Lead 세션 effort)를 모든 콜에 싣고, 미지정이면 'xhigh' 로 기준 트리와 같다.
//   셀(워크플로마다): ① effort 'high' → 실행된 전 콜 effort 'high' · 콜 구성(label)은 미지정과 같다
//                     ② 허용값 밖('turbo') → { mode: 'fallback' } · 콜 0
//                     ③ 미지정 → 전 콜 'xhigh' · 콜 입력(label · agentType · model · effort · schema 내용 · prompt)이 기준 트리와 바이트 동일
//                     ③b 미지정 == effort 'xhigh' 명시
//   peer-review 는 응답 표로 여섯 콜(Stage 1 셋 · 교차 둘 · counter)을 끝까지 돌린다 — 첫 단계만 보면 교차 · counter 의 회귀가 안 보인다.
//   나머지 셋은 응답 null 로 첫 단계 콜만 본다.
// ⛔ swarm.js 의 effort 는 tests/workflows/swarm-budget.js 가 본다(sha-missing-respawn: 미지정 xhigh · opus-concurrency: high 전달 ·
//    args-fallback: turbo → 콜 0). 기준 원문(고정본 · 그 유래 SHA)에 swarm.js 가 없어 MIN_ARGS 에 넣으면 UNRUN 이다.
// ⛔ 콜이 실제로 effort 식별자를 쓰는지(리터럴이 남지 않았는지)는 lint-model-explicit.sh --baseline 이 정적으로 본다 — 여기서는 런타임 전달을 본다.
// 기준 원문은 pinned-base.js 의 resolveBase 가 고른다 — env FZ_EFFORT_BASE_TREE → FZ_EFFORT_BASE_SHA(ROOT 이력) → 저장소 고정본. 고르는 순서 · 고정본
//   편집 규칙 · 해시 목록은 그 머리말에 있다. 고정본은 그 파일 옆에서 찾는다 — FZ_WF_ROOT 로 다른 트리를 대상으로 돌려도 기준 원문은 같다.
//   ⛔ 기준을 얻지 못하면 그 대조는 UNRUN(exit 2)이고 줄에 사유가 붙는다 — 통과가 아니다.
// ⛔ FZ_WF_ROOT 로 effort 를 읽지 않던 옛 트리(26c42d3)를 대상으로 돌리면 ① · ② 가 FAIL 이어야 한다.
'use strict'
const fs = require('fs')
const os = require('os')
const path = require('path')
const { run } = require('../lib/wf_harness')
const { RESPONSES, respond } = require('../lib/peer_review_calls')
const { resolveBase } = require('./pinned-base')

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')

// 최소 유효 args — 첫 단계 콜이 나갈 만큼만. 응답이 null 이면 그 워크플로는 첫 단계에서 멈춘다(그래도 첫 단계 콜의 effort 는 보인다)
const MIN_ARGS = {
  'discover-adversarial': { problem: '합성 문제', codeContextPath: '/tmp/code-context.md' },
  'peer-review': { diffPath: '/tmp/diff.patch', intentContext: '합성 의도', structuralContext: '합성 구조 축 브리프' },
  'plan-lean': { requirement: '합성 요구', codeContextPath: '/tmp/code-context.md' },
  'search-cross-verify': { query: '합성 질의', codeContext: '/tmp' },
}
const WFS = Object.keys(MIN_ARGS)

let fail = 0, unrun = 0
function check(name, cond, got) {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${cond ? '' : ` — ${got}`}`)
  if (!cond) fail += 1
}

// 끝까지 돌리는 워크플로의 콜 라벨 = 응답 표의 라벨. 어긋나면 그 콜은 응답이 비고, 뒤 콜의 프롬프트가 짧아진 채로 ③ 이 통과한다
const LABELS = { 'peer-review': Object.keys(RESPONSES).sort().join(',') }

async function callsAt(file, wf, extra) {
  const { result, calls } = await run(file, { args: { ...MIN_ARGS[wf], ...extra }, responder: wf === 'peer-review' ? respond() : () => null })
  return { result, calls: calls.map(c => ({ ...c, schema: JSON.stringify(c.schema) })) }
}

function firstDiff(a, b) {
  for (let i = 0; i < Math.max(a.length, b.length); i += 1) {
    const x = a[i], y = b[i]
    if (!x || !y) return `콜 수 ${a.length} ≠ ${b.length}`
    for (const k of ['label', 'agentType', 'model', 'effort', 'schema', 'prompt']) if (x[k] !== y[k]) return `${i}번 콜(${x.label}) ${k} 다름`
  }
  return null
}

;(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'fz-effort-arg-'))
  try {
    for (const wf of WFS) {
      // plan-lean 은 노출을 거두고 tests/fixtures/workflows/ 로 옮겼다(H1-9) — 기준 쪽(트리 · SHA · 고정본)은 옛 이름 plan-lean 그대로 읽는다
      const file = wf === 'plan-lean' ? path.join(ROOT, 'tests', 'fixtures', 'workflows', 'plan-lean.js') : path.join(ROOT, 'workflows', `${wf}.js`)
      const unset = await callsAt(file, wf, {})
      const high = await callsAt(file, wf, { effort: 'high' })
      const bad = await callsAt(file, wf, { effort: 'turbo' })

      const got = unset.calls.map(c => c.label).sort().join(',')
      check(`${wf}: 미지정 실행이 ${LABELS[wf] ? '응답 표의 콜을 모두' : '콜을'} 낸다`, LABELS[wf] ? got === LABELS[wf] : unset.calls.length > 0, got || '콜 0')
      check(`${wf}: ① effort 'high' → 전 콜 high`, high.calls.length > 0 && high.calls.every(c => c.effort === 'high'),
        high.calls.map(c => `${c.label}=${c.effort}`).join(','))
      check(`${wf}: ① 콜 구성은 미지정과 같다`, high.calls.map(c => c.label).join(',') === unset.calls.map(c => c.label).join(','),
        `${high.calls.map(c => c.label)} vs ${unset.calls.map(c => c.label)}`)
      check(`${wf}: ② effort 'turbo' → fallback · 콜 0`, bad.calls.length === 0 && bad.result && bad.result.mode === 'fallback',
        `콜 ${bad.calls.length} · mode ${bad.result && bad.result.mode}`)
      check(`${wf}: ③ 미지정 → 전 콜 xhigh`, unset.calls.every(c => c.effort === 'xhigh'), unset.calls.map(c => `${c.label}=${c.effort}`).join(','))

      const x = await callsAt(file, wf, { effort: 'xhigh' })
      check(`${wf}: ③b 미지정 콜 입력 == effort 'xhigh' 명시`, firstDiff(unset.calls, x.calls) === null, firstDiff(unset.calls, x.calls))

      let bf
      try { bf = resolveBase(wf, tmp, { gitRoot: ROOT }) } catch (e) { console.log(`UNRUN  ${wf}: ③ 기준 트리 대조 — 기준 소스를 얻지 못했다 — ${e.message.split('\n')[0]} (⛔ 통과 아님)`); unrun += 1; continue }
      const d = firstDiff(unset.calls, (await callsAt(bf.file, wf, {})).calls)
      check(`${wf}: ③ 미지정 콜 입력 == 기준(${bf.from}) — 콜 ${unset.calls.length}개`, d === null, d)
    }
  } finally { fs.rmSync(tmp, { recursive: true, force: true }) }
  console.log(`\neffort 인자 전달 ${fail ? '실패 ' + fail + '건' : unrun ? '미실행 ' + unrun + '건' : '전건 통과'} (워크플로 ${WFS.length} · 대상 ${path.relative(process.cwd(), ROOT) || '.'})`)
  process.exit(fail ? 1 : unrun ? 2 : 0)
})().catch(e => { console.log(`FAIL  실행 오류 — ${e.message}`); process.exit(1) })
