// peer-review.js 를 여섯 콜(Stage 1 셋 · 교차 둘 · counter) 끝까지 돌리는 공용 응답 — 시험마다 표를 베끼지 않는다.
//   RESPONSES 는 지금 스키마로 나올 수 있는 응답이다: 지적 하나(quality 의 단독 major) · 정상 판정 하나 · 교차가 그 지적에 동의하고 새 지적 하나.
//   시험이 다른 응답을 원하면 over 에 그 콜 라벨만 준다. 콜 입력은 반환 calls 에 있다(label · prompt · schema · model · effort · agentType).
//   ⛔ 응답은 사본으로 준다 — 워크플로가 이슈 id 에 렌즈 머리표를 붙여 원본을 고친다. 표를 그대로 주면 두 번째 실행의 입력이 달라진다.
'use strict'
const { run } = require('./wf_harness')

const ARGS = { diffPath: '/tmp/diff.patch', intentContext: '합성 의도' }
const ISSUE = { id: 'Q1', file: 'a.swift', line_range: '10-12', severity: 'major', perspective: 'p', discoveryAxis: 'code_quality',
  origin: 'regression', description: 'd', evidence: 'e', confidence: 90, oracle: 'code: a.swift:10' }
const lens = (issues = [], more = {}) => ({ issues, strengths: [], overall_assessment: 'o', unverifiedPremises: [], ...more })
const cross = (more = {}) => ({ reviewedIds: [], adjustments: [], rejections: [], additions: [], ...more })
const RESPONSES = {
  'stage1-arch': lens([], { strengths: ['s'], axisCoverage: [] }),
  'stage1-quality': lens([ISSUE]),
  'stage1-correctness': lens(),
  'stage2-arch-on-peers': cross({ reviewedIds: ['Q:Q1'], additions: [{ ...ISSUE, id: 'X1' }] }),
  'stage2-quality-on-peers': cross(),
  'stage3-counter': { challenges: [], missedIssues: [], catalogHits: [] },
}
const respond = (over = {}) => (prompt, opts) => {
  const r = opts.label in over ? over[opts.label] : RESPONSES[opts.label]   // null 을 주면 그 콜이 죽은 것으로 흉내 낸다
  return r ? JSON.parse(JSON.stringify(r)) : null
}
const runPeer = (file, args = {}, over = {}) => run(file, { args: { ...ARGS, ...args }, responder: respond(over) })

module.exports = { ISSUE, RESPONSES, lens, cross, respond, runPeer }
