#!/usr/bin/env node
// scripts/check_wf_text.js — 스킬 문서의 지정된 절에 계약 문구가 있는가(정적).
//
// ⛔ 재는 것: 등록된 절 안에 문구가 모두 있는가. 재지 못하는 것: 그 배선이 실행에서 효과를 냈는가.
// ⛔ 절마다 토큰이 다르다 — 등록하지 않은 절은 실패한다(다른 절의 게이트를 대신 통과시키지 않게).
'use strict'
const fs = require('fs')

const SECTION_TOKENS = {
  'Phase 2: Plan Validation': 'PARALLEL_OK',          // S9b — verify∥verify-gates 병렬 계약
}

function die(msg) { console.error(`FAIL: ${msg}`); process.exit(1) }
function read(p) { try { return fs.readFileSync(p, 'utf8') } catch (e) { die(`읽을 수 없다: ${p} (${e.code})`) } }

// 마크다운 섹션 추출 — 헤딩 줄부터 같은 레벨 이상의 다음 헤딩 직전까지.
function mdSection(text, title) {
  const lines = text.split('\n')
  let start = -1, level = 0
  for (let i = 0; i < lines.length; i += 1) {
    const m = lines[i].match(/^(#{1,6})\s+(.*)$/)
    if (m && m[2].trim().includes(title)) { start = i; level = m[1].length; break }
  }
  if (start < 0) return null
  let end = lines.length
  for (let i = start + 1; i < lines.length; i += 1) {
    const m = lines[i].match(/^(#{1,6})\s+/)
    if (m && m[1].length <= level) { end = i; break }
  }
  return lines.slice(start, end).join('\n')
}

const argv = process.argv.slice(2)
const mode = argv[0]

if (mode === '--section-has') {
  // usage: --section-has '<섹션 제목>' <needle>... <file>
  const title = argv[1]
  const file = argv[argv.length - 1]
  const needles = argv.slice(2, argv.length - 1)
  if (!needles.length) die('검사할 문구가 없다')
  const token = SECTION_TOKENS[title]
  if (!token) die(`토큰 미등록 섹션: '${title}' — SECTION_TOKENS 에 추가하라 (조용한 통과 금지)`)
  const sec = mdSection(read(file), title)
  if (!sec) die(`섹션을 찾지 못했다: ${title}`)
  const missing = needles.filter(n => !sec.includes(n))
  if (missing.length) die(`섹션 '${title}' 에 누락: ${missing.join(' · ')}`)
  console.log(`${token} (${needles.length}문구 확인)`)
  process.exit(0)
}

if (mode === '--self-test') {
  // 양성·음성 self-test — 검사기 자신이 통과/실패를 실제로 가르는지 본다.
  const os = require('os'), path = require('path')
  const d = fs.mkdtempSync(path.join(os.tmpdir(), 'cwt-'))
  const { execFileSync } = require('child_process')
  let pass = 0; const fails = []
  const run = (args, wantExit) => {
    let code = 0
    try { execFileSync(process.execPath, [__filename, '--section-has', ...args], { stdio: 'pipe' }) } catch (e) { code = e.status }
    if (code === wantExit) pass += 1; else fails.push(`${args.slice(0, 2).join(' ')} → exit ${code} (기대 ${wantExit})`)
  }
  const md = path.join(d, 'a.md')
  fs.writeFileSync(md, '## Phase 2: Plan Validation\n불변 입력 · 별도 출력 · 양쪽 완료 · schema 검증\n\n## Other\n다른 절 문구\n')
  run(['Phase 2: Plan Validation', '불변 입력', '별도 출력', '양쪽 완료', 'schema', md], 0)
  run(['Phase 2: Plan Validation', '없는문구', md], 1)
  run(['Phase 2: Plan Validation', '다른 절 문구', md], 1)      // 다른 절에만 있는 문구는 세지 않는다
  run(['Unregistered Section', 'x', md], 1)
  run(['Phase 2: Plan Validation', 'x', path.join(d, 'nope.md')], 1)   // 파일 부재 = 측정 실패
  fs.rmSync(d, { recursive: true, force: true })
  for (const f of fails) console.error(`  FAIL ${f}`)
  console.log(`check_wf_text self-test ${pass}/${pass + fails.length} passed`)
  process.exit(fails.length ? 1 : 0)
}

die(`모드는 --section-has|--self-test — 받은 값: '${mode}'`)
