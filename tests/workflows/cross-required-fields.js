// 교차 스테이지 필수 필드 재고지 (S17) — Stage 2 교차 프롬프트가
// additions 항목의 required 키를 **전부** 적는다. 키 목록은 워크플로가 스키마에서 읽는다(하드코딩 금지).
//
// ⛔ 기대 키를 이 테스트도 박지 않는다 — Stage 2 콜이 실제로 받은 스키마에서 읽는다.
// ⛔ 하드코딩 금지는 출력만으로는 못 본다(오늘의 스키마와 같게 박으면 통과한다) — 소스가 스키마 경로를 참조하는지도 본다.
// ⛔ peer-review 한 경로를 본다. 기준 트리(FZ_WF_ROOT)는 FAIL 이 나와야 한다.
'use strict'
const fs = require('fs')
const path = require('path')
const { runPeer } = require('../lib/peer_review_calls')

const ROOT = process.env.FZ_WF_ROOT || path.join(__dirname, '..', '..')
const WF = path.join(ROOT, 'workflows', 'peer-review.js')
const LINE = /^\[필수 필드 — additions\] 새 항목마다 (.*?) 를 모두 채운다/m

let fail = 0
function check(name, cond, got) {
  console.log(`${cond ? 'PASS' : 'FAIL'}  ${name}${cond ? '' : ` — ${got}`}`)
  if (!cond) fail += 1
}

;(async () => {
  const src = fs.existsSync(WF) ? fs.readFileSync(WF, 'utf8') : ''
  const def = src.match(/const crossRequiredLine =[\s\S]*?\n\n?(?=\S)/)
  check('재고지 키를 스키마에서 읽는다(소스가 CrossDeltaSchema…additions.items.required 를 참조)',
    !!def && def[0].includes('CrossDeltaSchema.properties.additions.items.required'), def ? '스키마 경로 참조 없음 — 하드코딩 의심' : 'crossRequiredLine 정의 없음')

  const { calls } = await runPeer(WF)
  const stage2 = calls.filter(c => c.label.startsWith('stage2-'))
  check('Stage 2 교차 콜 2개', stage2.length === 2, `${stage2.length}개 — ${calls.map(c => c.label).join(',')}`)
  for (const c of stage2) {
    const req = c.schema && c.schema.properties.additions.items.required
    const m = c.prompt.match(LINE)
    const listed = m ? m[1].split(' · ') : null
    check(`${c.label}: 재고지 줄이 additions required 키를 전부·같은 순서로 적는다`,
      Array.isArray(req) && req.length > 0 && JSON.stringify(listed) === JSON.stringify(req), `적힌 ${JSON.stringify(listed)} · 스키마 ${JSON.stringify(req)}`)
  }
  const others = calls.filter(c => !c.label.startsWith('stage2-'))
  check('Stage 2 밖 프롬프트에는 재고지 줄이 없다', others.length > 0 && others.every(c => !LINE.test(c.prompt)),
    others.filter(c => LINE.test(c.prompt)).map(c => c.label).join(','))

  console.log(`\n교차 필수 필드 재고지 ${fail ? '실패 ' + fail + '건' : '전건 통과'} (대상 ${path.relative(process.cwd(), ROOT) || '.'})`)
  process.exit(fail ? 1 : 0)
})().catch(e => { console.log(`FAIL  실행 오류 — ${e.message}`); process.exit(1) })
