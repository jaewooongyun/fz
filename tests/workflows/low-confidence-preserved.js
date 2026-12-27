// 발견 단계 후보 보존 (S16b) — peer-review 의 여섯 콜 어디에도 조기 필터가 없고,
// 확신도 낮은 후보가 반환에 값 그대로 남는다. 렌즈 스킬·모듈의 조기 필터 문장은 모두 `[후보 보존]` 조건부 절 아래 있다.
// swarm-candidate-kept — swarm 의 조각 워커도 같은 스킬을 미리 싣는 렌즈일 수 있다(review-quality). 재스폰을 포함한 모든 콜에 표지 줄이 목표 줄 앞에 있어야 한다.
//
// ⛔ 조기 필터 문구는 원장 CHECK 의 리터럴 넷으로 본다(문구 변형은 early-exclusion-semantics.js 가 본다). 표지 문장이 있는지만 보면
//    옛 문장이 되돌아온 채 표지도 남은 경우를 못 잡는다 — 옛 문구의 **부재**를 본다.
// ⛔ 하네스는 에이전트 frontmatter 가 미리 올리는 스킬 본문(review-arch → arch-critic · review-quality → code-auditor)을 볼 수 없다.
//    그래서 스킬 쪽은 문서 검사다 — 검사기가 잡은 조기 배제 문장마다 같은 절(제목과 제목 사이)에 `[후보 보존]` 조건부 절이 있어야 한다.
// ⛔ 기준 트리(FZ_WF_ROOT)에는 조기 필터가 있어 FAIL 이다.
'use strict'
const fs = require('fs')
const path = require('path')
const { run } = require('../lib/wf_harness')
const { ISSUE, lens, runPeer } = require('../lib/peer_review_calls')
const { earlyExclusions } = require('./early-exclusion-semantics')

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')
const WF = path.join(ROOT, 'workflows', 'peer-review.js')
const FILTER = /80 미만 미보고|confidence 80 미만은 보고하지|confidence < 80 → 보고하지|confidence 80% 미만이면 보고하지/
const MARK = '[후보 보존]'
// 렌즈가 읽는 문서 — 미리 올라가는 스킬 둘 · Lead 절차 모듈 · 렌즈 에이전트 정의. min 은 검사기가 적어도 잡아야 하는 수(0건은 측정 실패) · max 는 넘으면 안 되는 수
const DOCS = [
  { file: 'skills/arch-critic/SKILL.md', min: 2 },
  { file: 'skills/code-auditor/SKILL.md', min: 2 },
  { file: 'modules/peer-review-workflow.md', min: 0, max: 0 },   // 조기 배제 두 문장을 걷었다(0.69.0) — 같은 절에 표지가 있어 bare 로는 되돌아온 문장이 안 보인다
  ...['review-arch', 'review-quality', 'review-correctness', 'review-counter'].map(a => ({ file: `agents/${a}.md`, min: 0 })),
]

// 조기 배제 문장이 있는 절마다 표지 조건부 절이 함께 있는가 — 절은 제목 줄로 가른다
function scope(text) {
  let hits = 0
  const bare = []
  for (const section of text.split(/\n(?=#{1,6} )/)) {
    const h = earlyExclusions(section)
    hits += h.length
    if (h.length && !section.includes(MARK)) bare.push(...h)
  }
  return { hits, bare }
}

let fail = 0
function check(name, cond, got) {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${cond ? '' : ` — ${got}`}`)
  if (!cond) fail += 1
}

;(async () => {
  const on = await runPeer(WF, {}, { 'stage1-quality': lens([ISSUE, { ...ISSUE, id: 'Q7', file: 'b.swift', severity: 'minor', confidence: 40 }]) })
  const leaked = on.calls.filter(c => FILTER.test(c.prompt) || FILTER.test(JSON.stringify(c.schema)))
  check(`콜 ${on.calls.length}개(여섯 기대) 프롬프트·스키마에 조기 필터 문구가 없다`, on.calls.length === 6 && leaked.length === 0,
    leaked.map(c => c.label).join(',') || `콜 ${on.calls.length}개`)
  const unmarked = on.calls.filter(c => !c.prompt.includes(MARK))
  check(`모든 콜 프롬프트에 ${MARK} 문장이 있다`, on.calls.length > 0 && unmarked.length === 0, unmarked.map(c => c.label).join(','))
  const kept = on.result && Array.isArray(on.result.issues) ? on.result.issues.find(f => f.id === 'Q:Q7') : null
  check(`confidence 40 후보가 반환 issues 에 값 그대로 남는다`, !!kept && kept.confidence === 40,
    kept ? `confidence ${kept.confidence}` : '반환에 없다')

  const frag = id => ({ id, brief: '합성 질문', sha: 'f8eb56f', method: 'read once' })
  let n = 0   // 첫 콜만 죽인다 — 재스폰 콜의 프롬프트도 본다
  const swarm = await run(path.join(ROOT, 'workflows', 'swarm.js'), { args: { fragments: [frag('A'), frag('B')], tree: '/tmp/tree' },
    responder: () => (n++ ? { sha: 'f8eb56f', method: 'read once', status: 'PASS', findings: [], evidence: '' } : null) })
  const lacks = swarm.calls.filter(c => !/\n\[후보 보존\] [^\n]+\n\[목표\] /.test(c.prompt))
  check('swarm-candidate-kept', swarm.calls.length === 3 && lacks.length === 0, `콜 ${swarm.calls.length}(기대 3) · 줄 없는 콜 ${lacks.length}`)

  for (const d of DOCS) {
    const f = path.join(ROOT, d.file)
    if (!fs.existsSync(f)) { check(`${d.file}: 파일이 있다`, false, '없다'); continue }
    const { hits, bare } = scope(fs.readFileSync(f, 'utf8'))
    check(`${d.file}: 조기 배제 문장 ${hits}건 — ${d.min}건 이상(0건은 측정 실패)${d.max === undefined ? '' : ` · ${d.max}건 이하`}`,
      hits >= d.min && (d.max === undefined || hits <= d.max), `${hits}건`)
    check(`${d.file}: 조기 배제 문장마다 같은 절에 ${MARK} 조건부 절이 있다`, bare.length === 0, bare.join(' | '))
  }

  console.log(`\n후보 보존 ${fail ? '실패 ' + fail + '건' : '전건 통과'} (대상 ${path.relative(process.cwd(), ROOT) || '.'})`)
  process.exit(fail ? 1 : 0)
})().catch(e => { console.log(`FAIL  실행 오류 — ${e.message}`); process.exit(1) })
