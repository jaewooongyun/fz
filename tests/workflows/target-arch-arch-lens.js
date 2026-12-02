// 목표 구조 선례 줄 · inputEcho (G2 · C-11) — workflows/peer-review.js 를 가짜 런타임(tests/lib/wf_harness.js)에서 통째로 돌려
//   **실제 콜 입력과 반환**을 본다. 경로 셋(Tier 2 미발화 · Tier 2 교차 발화 · Tier 3)마다:
//   ① intentContext 에 `## 목표 구조` 제목 줄이 있으면 선례 우선순위 줄이 stage1-arch 프롬프트에만 한 번 들어간다
//   ② 그 밖 콜(Stage 1 quality · correctness · Stage 2 교차 · Stage 3 counter)은 의도 글만 바꿔 끼우면 절 없는 실행과 프롬프트 · 스키마가 바이트 같다
//   ③ stage1-arch 는 의도 글을 바꿔 끼우고 그 줄을 빼면 절 없는 실행과 바이트 같다 — 절이 없으면 어느 콜에도 줄이 없다
//   ④ mode:'workflow' 반환마다 inputEcho.intentContext == 받은 글(끝 줄바꿈까지 — scripts/review_brief.py intent_echo_ok 는 바이트 대조다)
// ⛔ 절 판정은 scripts/review_brief.py TARGET_H 와 같아야 한다 — 두 모델이 같은 원천에서 목표를 받는다(G1). 가까운 제목 · CRLF 를
//    python3 으로 TARGET_H 에 물어 워크플로 판정과 견준다.
// ⛔ 절이 없을 때 '이 줄을 넣기 전' 워크플로와 바이트 같은지는 tests/workflows/default-off-regression.js 가 고정본과 대조한다 — 여기는 상대 비교다.
// ⛔ FZ_WF_ROOT 로 다른 트리를 같은 셀로 돌린다 — 이 줄 · inputEcho 가 없는 트리에서는 FAIL 줄이 나와야 한다.
'use strict'
const path = require('path')
const { execFileSync } = require('child_process')
const { run } = require('../lib/wf_harness')

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')
const WF = path.join(ROOT, 'workflows', 'peer-review.js')
const TAG = '\n[목표 구조 — 이 렌즈 전용]'
// ⛔ 끝 줄바꿈을 둔다 — 반환이 글을 다듬으면(trim) 여기서 갈린다
const NO = '합성 의도 — 화면 하나를 더한다\n'
const SECTION = '\n## 목표 구조\n- 새 화면은 기능 모듈에 둔다 — 닻: `src/feature/`\n- 레거시: 평평한 `src/models/`\n'
const WITH = NO + SECTION
// 절 판정 표본 — 값 = 워크플로가 줄을 넣어야 하는가(TARGET_H 와 같아야 한다)
const SAMPLES = {
  '제목 줄': [WITH, true],
  '제목 끝 공백': [NO + '\n## 목표 구조  \n- 규칙\n', true],
  '제목 탭 구분': [NO + '\n##\t목표 구조\n- 규칙\n', true],
  '다른 절 `## 목표 구조 메모`': [NO + '\n## 목표 구조 메모\n- 규칙\n', false],
  '한 단계 아래 `### 목표 구조`': [NO + '\n### 목표 구조\n- 규칙\n', false],
  '줄 중간 언급': [NO + '본문에 ## 목표 구조 를 적는다\n', false],
  'CRLF 제목 줄': [NO + '\r\n## 목표 구조\r\n- 규칙\r\n', true],   // Python parse_target 이 CRLF 를 정규화한다(F-780 m4)
}

let fail = 0
function check(name, cond, got) {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${cond ? '' : ` — ${got}`}`)
  if (!cond) fail += 1
}
const count = (s, sub) => s.split(sub).length - 1
// 선례 줄 — TAG 부터 다음 줄바꿈 직전까지(없으면 '')
function lineOf(prompt) {
  const at = prompt.indexOf(TAG)
  if (at < 0) return ''
  const end = prompt.indexOf('\n', at + 1)
  return prompt.slice(at, end < 0 ? prompt.length : end)
}

const MAJOR = { id: 'A1', file: 'a.swift', line_range: '3', severity: 'major', perspective: 'p', discoveryAxis: 'structure',
  origin: 'regression', description: 'd', evidence: 'e', confidence: 90 }
function responder(calls, archIssues) {
  const table = {
    'stage1-arch': { issues: archIssues, strengths: [], overall_assessment: 'o' },
    'stage1-quality': { issues: [], strengths: [], overall_assessment: 'o' },
    'stage1-correctness': { issues: [], strengths: [], overall_assessment: 'o' },
    'stage2-arch-on-peers': { reviewedIds: [], adjustments: [], rejections: [], additions: [] },
    'stage2-quality-on-peers': { reviewedIds: [], adjustments: [], rejections: [], additions: [] },
    'stage3-counter': { challenges: [], missedIssues: [] },
  }
  return (prompt, opts) => {
    calls.push({ label: opts.label, prompt, schema: JSON.stringify(opts.schema || null), model: opts.model, effort: opts.effort, agentType: opts.agentType })
    return table[opts.label] ? JSON.parse(JSON.stringify(table[opts.label])) : null
  }
}
// 경로 셋 — 단독 major(위치 있음)가 Tier 2 교차를 발화시킨다(workflows/peer-review.js stage2Trigger)
const SCENARIOS = [
  { name: 'tier2-미발화', args: {}, archIssues: [], tier: 2, stage2: false, calls: 3 },
  { name: 'tier2-교차', args: {}, archIssues: [MAJOR], tier: 2, stage2: true, calls: 5 },
  { name: 'tier3', args: { deep: true }, archIssues: [], tier: 3, stage2: true, calls: 6 },
]
async function capture(sc, intent) {
  const calls = []
  const r = await run(WF, { args: Object.assign({ diffPath: '/tmp/diff.patch', intentContext: intent }, sc.args),
    responder: responder(calls, JSON.parse(JSON.stringify(sc.archIssues))) })
  return { calls, result: r.result }
}
const labels = calls => calls.map(c => c.label).sort().join(',')
const echoOf = r => (r && r.inputEcho && typeof r.inputEcho === 'object' ? r.inputEcho.intentContext : undefined)

// python3 으로 review_brief.parse_target 판정(정본 — CRLF 정규화 포함)을 묻는다 — 못 물으면 null(그 셀이 FAIL 을 찍는다)
function targetHVerdicts(texts) {
  const code = 'import json, sys\nsys.path.insert(0, sys.argv[1])\nimport review_brief\n' +
    'print(json.dumps([review_brief.parse_target(t)["declared"] for t in json.loads(sys.stdin.read())]))'
  try {
    return JSON.parse(execFileSync('python3', ['-B', '-c', code, path.join(ROOT, 'scripts')], { input: JSON.stringify(texts), encoding: 'utf8' }))
  } catch (e) { return null }
}

;(async () => {
  for (const sc of SCENARIOS) {
    const no = await capture(sc, NO)
    const yes = await capture(sc, WITH)
    // ── 경로 — 이 시나리오가 의도한 경로를 실제로 탔는가(빈 콜 목록의 every 는 참이다) ──
    const pathOk = r => r.result && r.result.mode === 'workflow' && r.result.tier === sc.tier && r.result.stage2Ran === sc.stage2 && r.calls.length === sc.calls
    check(`path-${sc.name} — tier ${sc.tier} · stage2Ran ${sc.stage2} · 콜 ${sc.calls}(절 있음 · 없음 둘 다)`, pathOk(no) && pathOk(yes) && labels(no.calls) === labels(yes.calls),
      JSON.stringify([no, yes].map(r => ({ mode: r.result && r.result.mode, tier: r.result && r.result.tier, stage2Ran: r.result && r.result.stage2Ran, calls: labels(r.calls) }))))
    // ── ① 목표 절 → stage1-arch 에만 한 번 ──
    const placed = yes.calls.map(c => `${c.label}:${count(c.prompt, TAG)}`)
    check(`arch-line-only-stage1-arch-${sc.name} — 목표 절이 있으면 선례 줄이 stage1-arch 에 한 번 · 다른 콜 0`,
      yes.calls.length > 0 && yes.calls.every(c => count(c.prompt, TAG) === (c.label === 'stage1-arch' ? 1 : 0)), placed.join(' '))
    check(`arch-line-absent-${sc.name} — 절이 없으면 어느 콜에도 선례 줄이 없다`,
      no.calls.length > 0 && no.calls.every(c => count(c.prompt, TAG) === 0), no.calls.filter(c => c.prompt.includes(TAG)).map(c => c.label).join(','))
    // ── ② · ③ 바꿔 끼우기 비교 — 전제: 의도 글이 콜마다 한 번(두 번이면 바꿔 끼우기가 다른 자리를 건드린다) ──
    check(`intent-once-${sc.name} — 의도 글이 콜마다 한 번(바꿔 끼우기 비교의 전제)`,
      yes.calls.length > 0 && yes.calls.every(c => count(c.prompt, WITH) === 1) && no.calls.every(c => count(c.prompt, NO) === 1),
      yes.calls.map(c => `${c.label}:${count(c.prompt, WITH)}`).join(' '))
    const byLabel = Object.fromEntries(no.calls.map(c => [c.label, c]))
    const diffs = []
    for (const c of yes.calls) {
      const base = byLabel[c.label]
      let p = c.prompt.split(WITH).join(NO)
      if (c.label === 'stage1-arch') p = p.split(lineOf(p) || '\u0000').join('')
      if (!base || p !== base.prompt) diffs.push(`${c.label} prompt`)
      if (!base || c.schema !== base.schema || c.model !== base.model || c.effort !== base.effort || c.agentType !== base.agentType) diffs.push(`${c.label} opts`)
    }
    check(`others-byte-identical-${sc.name} — 의도 글만 바꿔 끼우면 arch 밖 콜은 절 없는 실행과 바이트 같다 · stage1-arch 는 선례 줄을 빼면 같다 · 스키마 · 모델 · effort 같다`,
      yes.calls.length > 0 && diffs.length === 0, diffs.join(', '))
    // ── ④ inputEcho ──
    check(`input-echo-${sc.name} — 반환 inputEcho.intentContext == 받은 글(절 있음 · 없음 · 끝 줄바꿈 포함)`,
      echoOf(yes.result) === WITH && echoOf(no.result) === NO, JSON.stringify([echoOf(yes.result), echoOf(no.result)]))
  }

  // ── 선례 줄 내용 — ① 참조 모듈 → ② 최근 추가 → ③ 전체 다수는 기준 아님 순서 · 레거시는 선례 아님 ──
  const t2 = await capture(SCENARIOS[0], WITH)
  const line = lineOf((t2.calls.find(c => c.label === 'stage1-arch') || { prompt: '' }).prompt)
  const order = ['선례 우선순위', '참조 모듈', '최근 추가', '저장소 전체 다수는 기준이 아니다'].map(w => line.indexOf(w))
  check('arch-line-precedence-order — 선례 우선순위: 목표 닻 참조 모듈 → 최근 추가 → 전체 다수는 기준 아님 · 레거시 경로는 선례 아님',
    order.every(i => i >= 0) && order.every((i, k) => k === 0 || order[k - 1] < i) && line.includes('레거시') && line.includes('선례가 아니다'),
    `${JSON.stringify(order)} · ${line}`)

  // ── 절 판정 = review_brief.TARGET_H — 가까운 제목 · CRLF 표본 ──
  const names = Object.keys(SAMPLES)
  const py = targetHVerdicts(names.map(n => SAMPLES[n][0]))
  check('target-h-oracle-readable — python3 으로 scripts/review_brief.py TARGET_H 판정을 읽었다', Array.isArray(py) && py.length === names.length, String(py))
  for (let i = 0; i < names.length; i += 1) {
    const [text, want] = SAMPLES[names[i]]
    const r = await capture(SCENARIOS[0], text)
    const got = r.calls.some(c => c.prompt.includes(TAG))
    check(`section-detect-${i + 1} ${names[i]} — 선례 줄 ${want ? '있음' : '없음'} · review_brief parse_target 과 같다`,
      r.calls.length === 3 && got === want && Array.isArray(py) && py[i] === want, `워크플로 ${got} · TARGET_H ${Array.isArray(py) ? py[i] : '?'} · 기대 ${want}`)
  }

  console.log(`\n목표 구조 선례 줄 · inputEcho ${fail ? '실패 ' + fail + '건' : '전건 통과'} (대상 ${path.relative(process.cwd(), ROOT) || '.'})`)
  process.exit(fail ? 1 : 0)
})().catch(e => { console.log(`FAIL  실행 오류 — ${e.message}`); process.exit(1) })
