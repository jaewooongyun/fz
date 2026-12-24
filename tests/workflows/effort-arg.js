// 워커 effort 전달 — 워크플로가 args.effort(Lead 세션 effort)를 모든 콜에 싣고, 미지정이면 'xhigh' 로 기준 트리와 같다.
//   셀(워크플로마다): ① effort 'high' → 실행된 전 콜 effort 'high' · 콜 구성(label)은 미지정과 같다
//                     ② 허용값 밖('turbo') → { mode: 'fallback' } · 콜 0
//                     ③ 미지정 → 전 콜 'xhigh' · 콜 입력(label · agentType · model · effort · schema · prompt)이 기준 트리와 바이트 동일
//                        (기본 on 옵션이 있는 워크플로는 그 옵션을 모두 끈 롤백 경로로 대조하고, 기본 경로는 ③b 미지정 == 'xhigh' 명시)
// ⛔ effort 는 품질 옵션 묶음(default-off-regression.js OPTIONS)이 아니라 **별도 축**이다 — 그 레지스트리에 넣으면
//    default-arms.js 가 옵션 on/off 섞임으로 판정한다. 이 파일이 축을 본다(modules/mode-gate.md § effort) — 단 swarm.js 는 tests/workflows/swarm-budget.js 가 본다
//    (sha-missing-respawn: 미지정 xhigh · opus-concurrency: high 전달 · args-fallback: turbo → 콜 0). ③ 기준 원문(고정본 · 그 유래 SHA)에 swarm.js 가 없어 MIN_ARGS 에 넣으면 UNRUN 이다.
// ⛔ 콜이 실제로 effort 식별자를 쓰는지(리터럴이 남지 않았는지)는 lint-model-explicit.sh --baseline 이 정적으로 본다 — 여기서는 런타임 전달을 본다.
// 기준 소스(앞이 이긴다 — 고르는 곳은 default-off-regression.js 의 resolveBase 하나다): env FZ_EFFORT_BASE_TREE 의 workflows/<wf>.js
//   → env FZ_EFFORT_BASE_SHA 의 ROOT 이력 `git show <sha>:workflows/<wf>.js` → 둘 다 없을 때만 저장소 고정본
//   tests/fixtures/workflow-base/effort-arg/workflows/<wf>.js.base(콜 입력 = 커밋 26c42d3 의 workflows/*.js 에 workflows/*.js 와 똑같이 적용한 문자열 치환을 더한 것 — 이력 없는 사본에서도 돈다).
//   고정본은 이 러너 옆에서 찾는다 — FZ_WF_ROOT 로 다른 트리를 대상으로 돌려도 기준 원문은 같다.
//   ⛔ 명시한 선택자(빈 값 포함)를 읽지 못하면 고정본으로 내려가지 않는다. 고정본이 없어도 그 대조는 UNRUN(exit 2)이고 줄에 사유가 붙는다 — 통과가 아니다.
//   ⛔ 고정본 편집 규칙은 default-off-regression.js 머리말과 같다 — 의도한 동작 변경은 고정본을 고쳐 맞추지 않고 비교 쪽(rollbackArgs)에 적는다.
//   ⛔ 고정본은 해시 목록 tests/fixtures/workflow-base/SHA256SUMS 에 묶여 있다 — 대조는 resolveBase 가 기준을 고르기 전에 한다(이 파일에 사본을 두지 않는다).
//      어긋나면 ③ 이 UNRUN 이다. 목록을 다시 쓰는 명령과 규칙은 그 머리말에 있다.
// ⛔ FZ_WF_ROOT 로 기준 트리를 대상으로 돌리면 ① · ② 가 FAIL 이어야 한다(기준은 effort 를 읽지 않는다).
'use strict'
const fs = require('fs')
const os = require('os')
const path = require('path')
const { run } = require('../lib/wf_harness')
const { SCENARIOS, BASE_ARGS, firstDiff, OPTIONS, resolveBase } = require('./default-off-regression')

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')
// 기준 선택자(resolveBase) — 고정본은 ROOT 가 아니라 이 러너 옆에서 찾는다. pinnedSha 는 고정본의 유래(검사 이름의 출처 표기)일 뿐 git 에서 읽지 않는다
const BASE_SEL = { tree: 'FZ_EFFORT_BASE_TREE', sha: 'FZ_EFFORT_BASE_SHA', gitRoot: ROOT,
  pinnedDir: path.join(__dirname, '..', 'fixtures', 'workflow-base', 'effort-arg', 'workflows'), pinnedSha: '26c42d3' }

// 최소 유효 args — 첫 단계 콜이 나갈 만큼만. 응답이 null 이면 그 워크플로는 첫 단계에서 멈춘다(그래도 첫 단계 콜의 effort 는 보인다)
const MIN_ARGS = {
  'discover-adversarial': { problem: '합성 문제', codeContextPath: '/tmp/code-context.md' },
  'peer-review': BASE_ARGS,
  'plan-lean': { requirement: '합성 요구', codeContextPath: '/tmp/code-context.md' },
  'search-cross-verify': { query: '합성 질의', codeContext: '/tmp' },
}
const WFS = Object.keys(MIN_ARGS)

let fail = 0, unrun = 0
function check(name, cond, got) {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${cond ? '' : ` — ${got}`}`)
  if (!cond) fail += 1
}

// 시나리오가 있는 워크플로는 default-off-regression 의 첫 시나리오 args 를 얹는다(응답 표는 쓰지 않는다 — 전 콜 null 로 첫 단계만)
// ③ 기준 대조는 그 워크플로의 기본 on 옵션을 모두 끈 **롤백 경로**에서 한다 — 기본 on 옵션이 바꾼 프롬프트(round 2 S9 judgmentSlots 등)는
//    그 옵션의 시험(default-off-regression.js · 옵션 전용 테스트)이 본다. 미지정 기본 경로는 ③b(미지정 == effort 'xhigh' 명시)가 effort 축만 본다.
//    ⛔ 기준 트리가 모르는 옵션 이름은 기준 쪽에서 무시된다 — 양쪽에 같은 인자를 넘긴다(F-559 동결 해제: 기본 경로 프롬프트를 이 SHA 에 묶지 않는다).
function rollbackArgs(wf) {
  return Object.assign({}, ...Object.values(OPTIONS).filter(o => (o.defaultOn || []).includes(wf)).map(o => o.off))
}

function argsOf(wf, extra) {
  const sc = (SCENARIOS[wf] || [])[0]
  return Object.assign({}, MIN_ARGS[wf], sc ? sc.args : {}, extra)
}

async function callsAt(file, wf, extra) {
  const r = await run(file, {
    args: argsOf(wf, extra),
    responder: () => null,
  })
  return { result: r.result, calls: r.calls.map(c => ({ label: c.label, agentType: c.agentType, model: c.model, effort: c.effort,
    schema: String(c.schema), prompt: c.prompt })) }
}

function baseFile(wf, tmp) { return resolveBase(wf, tmp, BASE_SEL) }   // { file, from } — 읽지 못하면 던진다(호출자가 사유와 함께 UNRUN)

;(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'fz-effort-arg-'))
  try {
    for (const wf of WFS) {
      // plan-lean 은 노출을 거두고 tests/fixtures/workflows/ 로 옮겼다(H1-9) — 기준 쪽(트리 · SHA · 고정본)은 옛 이름 plan-lean 그대로 읽는다
      const file = wf === 'plan-lean' ? path.join(ROOT, 'tests', 'fixtures', 'workflows', 'plan-lean.js') : path.join(ROOT, 'workflows', `${wf}.js`)
      const unset = await callsAt(file, wf, {})
      const high = await callsAt(file, wf, { effort: 'high' })
      const bad = await callsAt(file, wf, { effort: 'turbo' })

      check(`${wf}: 미지정 실행이 콜을 낸다`, unset.calls.length > 0, `콜 ${unset.calls.length}`)
      check(`${wf}: ① effort 'high' → 전 콜 high`, high.calls.length > 0 && high.calls.every(c => c.effort === 'high'),
        high.calls.map(c => `${c.label}=${c.effort}`).join(','))
      check(`${wf}: ① 콜 구성은 미지정과 같다`, high.calls.map(c => c.label).join(',') === unset.calls.map(c => c.label).join(','),
        `${high.calls.map(c => c.label)} vs ${unset.calls.map(c => c.label)}`)
      check(`${wf}: ② effort 'turbo' → fallback · 콜 0`, bad.calls.length === 0 && bad.result && bad.result.mode === 'fallback',
        `콜 ${bad.calls.length} · mode ${bad.result && bad.result.mode}`)
      check(`${wf}: ③ 미지정 → 전 콜 xhigh`, unset.calls.every(c => c.effort === 'xhigh'), unset.calls.map(c => `${c.label}=${c.effort}`).join(','))

      let bf
      try { bf = baseFile(wf, tmp) } catch (e) { console.log(`UNRUN  ${wf}: ③ 기준 트리 대조 — 기준 소스를 얻지 못했다 — ${e.message.split('\n')[0]} (⛔ 통과 아님)`); unrun += 1; continue }
      const roll = rollbackArgs(wf)
      const rolled = Object.keys(roll).length > 0
      const base = await callsAt(bf.file, wf, roll)
      const d = firstDiff((rolled ? await callsAt(file, wf, roll) : unset).calls, base.calls)
      check(`${wf}: ③ 미지정 콜 입력 == 기준(${bf.from})${rolled ? ' — 기본 on 옵션 롤백 경로' : ''}`, d === null, d)
      if (rolled) {
        const x = await callsAt(file, wf, { effort: 'xhigh' })
        const dx = firstDiff(unset.calls, x.calls)
        check(`${wf}: ③b 기본 경로 — 미지정 콜 입력 == effort 'xhigh' 명시`, dx === null, dx)
      }
    }
  } finally { fs.rmSync(tmp, { recursive: true, force: true }) }
  console.log(`\neffort 인자 전달 ${fail ? '실패 ' + fail + '건' : unrun ? '미실행 ' + unrun + '건' : '전건 통과'} (워크플로 ${WFS.length} · 대상 ${path.relative(process.cwd(), ROOT) || '.'})`)
  process.exit(fail ? 1 : unrun ? 2 : 0)
})().catch(e => { console.log(`FAIL  실행 오류 — ${e.message}`); process.exit(1) })
