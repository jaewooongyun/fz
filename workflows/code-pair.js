// workflows/code-pair.js — fz-code/fz-fix 구현 페어 (TEAM pair-programming 대체, Wave 3)
//
// [API 계약 — verified: guides/skill-authoring.md §12 + Wave 0-2 실측]
//   표준 패턴 3종 적용. Step당 1회 invoke — 빌드 oracle은 Lead 전용이므로 분할 invoke 구조.
//   호출(Lead, SKILL.md 절차 — Step 루프는 Lead 소유):
//     Workflow({ scriptPath: '{WORK_DIR}/code-pair.js',   // 원본 {plugin_root}/workflows/ 를 §12 0단계 준비(cp → cmp -s)로 복사
//   ⛔ verify 는 VerifySpec 객체다 ({kind:'command'|'manual', …} — plan-collaborative.js 정의).
//      본 스크립트는 stepSpec 을 **해석하지 않고** 프롬프트에 통째 전달하므로 형태 변경에 무관하다.
//       args: { mode: 'full'|'light', stepSpec: {id,title,goal,files,verify:VerifySpec, complexity, estimatedNewBodyLines?}, contextPath, buildFeedback?, changesetTarget, catalogHits?, symbolToolsOff? } })
//   catalogHits: ⛔ 기본 off. true 면 Stage 1 프롬프트에 [점검 카탈로그] 1줄 · changeset 스키마 사본에 catalogHits(catalogId · target · verdict) 필수 칸 —
//     카탈로그 본문은 templates/check-catalog-code.md(agents/impl-correctness.md 공용 블록). 반환 catalogHits 로 올리고 catalog_hits_report.py 가 센다
//     (round 3 S3 · tests/workflows/review-schemas.js r3-catalog-code-pair-switch-*)
//   symbolToolsOff: ⛔ 기본 off. true 면 모든 콜(stage1-impl · stage2 렌즈 · stage3-revise) 프롬프트 끝에 '[symbol tools: off — …]' 한 줄을 callAgent 한 곳이 붙인다 —
//     끄면 콜 입력이 기준과 바이트 같다. fz-code 는 이 작업 evidence/tools.md 첫 줄이 [Serena 미사용 — …] 일 때만 켠다(F-1198 · F-1233 · tests/workflows/symbol-off-suffix.js)
//       estimatedNewBodyLines?: Lead 추정 총 newBody 줄수 — SPLIT_THRESHOLD(600) 초과 시 pre-flight가 스폰 전 split_required 반환(H5). 미제공 시 가드 skip(하위호환).
//   effort 계약: 전 agent() 호출 model+effort 명시 — effort 값은 args.effort(Lead 세션 effort · 미지정 'xhigh' — modules/mode-gate.md § effort). 특정 콜에서 effort 옵션 거부 회귀 시 그 콜의 effort 키만 제거(모델 유지).
//   반환: { mode:'workflow', changeset, reviewVerdict, lensesExpected, lensesCompleted,
//            residualIssues, residualNote, metrics }
//   changeset.openQuestions(문자열 배열 · 필수 아님): 구현자의 설계 의문 · Redundant Import 신호 — Lead 가 적용 전에 읽는다(fz-code 절차 4 · 머리 표지의 뜻은 절차 6).
//     Stage 3 이 수정본을 돌려주면 반환 칸 = 수정본의 칸 그대로 뒤에 수정본이 다시 적지 않은 원 changeset 의 의문(앞에 '[1단계 의문 · 수정 단계가
//     다시 적지 않음] ' — 수정이 풀었는지 Lead 가 가른다 · 중복 없음)이다 — 둘 다 비거나 없으면 수정본 그대로다. 배열 아닌 값은 빈 목록으로 읽는다.
//   ⛔ reviewVerdict 는 'pass'|'issues'|'partial'|'skipped'. **'partial' 은 스크립트가 조립한다**
//      (ReviewSchema enum 은 워커 출력용이라 pass|issues 만 갖는다 — 두 층을 섞지 않는다).
//      partial = lensesCompleted < lensesExpected. 그 관점은 적용되지 않았으므로 pass 로 읽으면 안 된다.
//     | { mode:'fallback', reason, splitSuggested?, metrics } → Lead는 실패 복구 사다리(guides/skill-authoring.md §12 L1~L4) — ⛔ 즉시 SOLO 아님, L4는 사용자 승인 후
//     | { mode:'fallback', reason:'changeset-defect', defects, openQuestions, metrics } → 최종 changeset 에 결함이 남았다 — Lead 는 적용하지 않는다(fz-code 절차 4).
//       openQuestions = 위 changeset.openQuestions 와 같은 목록(없으면 빈 배열)
//     | { mode:'split_required', reason, metrics } → Lead는 Step 분할 후 재invoke.
//   ⛔ 책임 재배분 (S0, 사용자 승인 OQ1): 에이전트는 디스크를 수정하지 않는다 — changeset JSON만 반환.
//     Lead가 적용(replace_symbol_body/Edit) + 빌드 검증 + 다음 Step invoke. 부분 적용 후 빌드 실패 시
//     되돌리기/계속은 Lead 절차 (SKILL.md). 재시도 = buildFeedback 포함 새 invoke (resume 비의존 —
//     buildFeedback이 args를 바꿔 캐시 키 불일치 [선례: ts 제거 — resume 캐시 미스 유발]).
//
// [설계 — TEAM pair-programming 패턴 평탄화]
//   ⛔ 아키텍처 렌즈의 agentType 은 `fz:arch-lens` — review-arch 와 같은 본문에서 arch-critic 사전주입(19KB, 리뷰 전용)만 뺀 정의다(F-459).
//      라벨 · 프롬프트의 'review-arch' 는 렌즈 이름이라 그대로 둔다(fz_wf_metrics 가 프롬프트 문구로 단계를 추정한다).
//   full(fz-code): Stage1 impl(opus) changeset → Stage2 **병렬 2렌즈**(review-arch + impl-quality, opus) →
//     Stage3 impl(opus) 이슈 반영 수정 — **조건부**: review pass면 Stage3 생략 (3-call).
//     계획 표기 '고정 3-call'은 unresolved #2가 잠정 부정확 지적 — pass 경로 dead-call 제거가 정직
//     (plan-collaborative direction 조건부화 동형). 분기 상한 고정(3-4 call) → 가변 fan-out 아님.
//   light(fz-fix): Stage1 impl(opus) → Stage2 review-arch 단독은 stepSpec.complexity>=3만 → 이슈가 있으면 Stage3 수정 (1-3 call).
//     complexity 누락 시 review 포함 (안전 default) + log 명시. ⛔ light에 impl-quality 미추가 (비용 유지).
//   opus 동시 ≤2 (+Lead=3): Stage2 full만 parallel — Stage1↔2↔3은 의존 사슬이라 순차.
//   budget 가드: 해당 없음 — 분기 상한 고정 1-4 call (§12 단서).
//   ⚠️ **impl-quality 배선 복구 (2026-08-10)**: agent-team-guide §팀 구성이 code-* 실질 워커를
//     review-arch·impl-quality·review-correctness로 정의하나 Wave 3 전환 시 arch만 배선됐다
//     (구 주석 "S4 결정 — 미포함 기본값", 근거 문서 미추적). 대조군 plan-collaborative는 정의된 5개 전수 스폰.
//     impl-quality의 "Codebase Pattern Consistency" 부재로 형제 슬롯 비대칭이 무방비였다
//     [verified: OBS-24 R8 — promotion-ledger L-13]. review-correctness/memory-curator는 여전히 Lead 경로.

export const meta = {
  name: 'code-pair',
  description: 'fz-code · fz-fix 내부 — fz-code · fz-fix 스킬이 인자를 준비해 부른다. 직접 실행하지 않는다',
}

const ChangesetSchema = {
  type: 'object', required: ['files', 'summary', 'buildExpectation'],
  properties: {
    files: {
      type: 'array', minItems: 1,
      items: {
        type: 'object', required: ['path', 'changeKind', 'symbolEdits', 'rationale'],
        properties: {
          path: { type: 'string' },
          changeKind: { type: 'string', enum: ['modify', 'create', 'delete'] },
          symbolEdits: {
            type: 'array',
            items: {
              type: 'object', required: ['symbol', 'intent', 'newBody', 'spanLines'],
              properties: {
                symbol: { type: 'string', description: '심볼명 또는 앵커(교체 대상 식별자). create면 "FILE"' },
                intent: { type: 'string' },
                newBody: { type: 'string', description: 'Lead가 replace_symbol_body/Edit에 직접 전달 가능한 exact syntax — 의사코드/skeleton/생략(...) 금지' },
                oldAnchor: { type: 'string', description: '교체할 원문 전체(Edit old_string) — 시작 줄만 주면 나머지가 남는다(F-120)' },
                spanLines: { type: 'integer', description: 'oldAnchor 가 있는 교체 편집에서 oldAnchor 의 줄 수, 없으면 0' },
              },
            },
          },
          rationale: { type: 'string' },
        },
      },
    },
    summary: { type: 'string' },
    buildExpectation: { type: 'string', description: 'Lead 빌드 검증 시 기대 결과 (검증 가능 형태)' },
    openQuestions: { type: 'array', items: { type: 'string' }, description: '설계 의문 · 마찰 신호(Redundant Import 등) — Lead 가 읽는다. 없으면 빈 배열' },
  },
}

const ReviewSchema = {
  type: 'object', required: ['verdict', 'issues'],
  properties: {
    verdict: { type: 'string', enum: ['pass', 'issues'] },
    issues: {
      type: 'array',
      items: {
        type: 'object', required: ['id', 'severity', 'detail'],
        properties: {
          id: { type: 'string' },
          severity: { type: 'string', enum: ['critical', 'major', 'minor'] },
          detail: { type: 'string', description: '실측 인용 — 아키 위반/패턴 불일치/changeset 결함' },
        },
      },
    },
  },
}

// ── changeset 적용 전 검사 (F-120 · F-551) — 순수 함수. ⛔ 워커 자기보고의 일관성까지만 잰다 —
//    잘린 앵커의 기계 증명은 하지 못한다(Lead 가 적용 뒤 오라클로 본다 — fz-code 절차 4 · fz-fix 절차 3).
//    ① spanLines ≠ oldAnchor 줄 수(없으면 0) — create · delete 면제  ② newBody 에만 늘어난 태그 모양 '<' + 역슬래시 + 이름 + 공백 · '>' · '/'
//    ('[^<\…' 문자 클래스 · '<<\EOF' heredoc 제외 · 정상 소스의 '<' + 역슬래시 + '/' — JS 문자열 · 정규식 — 도 세지 않는다 F-558)
//    ③ 읽는 필드 누락 — TypeError 대신 결함으로 센다. 적용 뒤 파일은 scripts/check_applied_escapes.py 가 같은 식으로 본다(F-551)
const ESCAPE_RE = /(?<![<^])<\\[A-Za-z][\w-]*(?=[\s>\/])/g
const lineCount = s => (s === '' ? 0 : s.replace(/\n$/, '').split('\n').length)
const escapes = s => (typeof s === 'string' ? (s.match(ESCAPE_RE) || []).length : 0)
function changesetDefects(cs) {
  if (!cs || typeof cs !== 'object' || !Array.isArray(cs.files) || cs.files.length === 0) return ['changeset.files 누락 또는 빈 배열']
  const out = []
  cs.files.forEach((f, i) => {
    const where = `files[${i}]${f && typeof f.path === 'string' ? ` ${f.path}` : ''}`
    if (!f || typeof f !== 'object' || typeof f.path !== 'string' || !Array.isArray(f.symbolEdits)) { out.push(`${where}: path · symbolEdits 누락`); return }
    if (f.symbolEdits.length && !['modify', 'create', 'delete'].includes(f.changeKind)) out.push(`${where}: changeKind 누락`)
    const exempt = f.changeKind === 'create' || f.changeKind === 'delete'
    f.symbolEdits.forEach((e, j) => {
      const at = `${where} symbolEdits[${j}]${e && typeof e.symbol === 'string' ? ` ${e.symbol}` : ''}`
      if (!e || typeof e !== 'object') { out.push(`${at}: 편집이 객체가 아니다`); return }
      const miss = ['symbol', 'intent', 'newBody'].filter(k => typeof e[k] !== 'string')
      if (!Number.isInteger(e.spanLines)) miss.push('spanLines')
      if (miss.length) { out.push(`${at}: 필수 필드 누락 ${miss.join(',')}`); return }
      const anchor = typeof e.oldAnchor === 'string' ? e.oldAnchor : ''
      if (!exempt && lineCount(anchor) !== e.spanLines) out.push(`${at}: spanLines ${e.spanLines} ≠ oldAnchor ${lineCount(anchor)}줄 — 시작 줄만 주면 나머지가 남는다(F-120)`)
      const added = escapes(e.newBody) - escapes(anchor)
      if (added > 0) out.push(`${at}: newBody 에만 있는 '<\\' 이스케이프 ${added}개 — JSON 이중 이스케이프 의심(F-551)`)
    })
  })
  return out
}

const SPLIT_THRESHOLD = 600 // 총 newBody 줄수 — C1 실측(≤500 안전)+H5 실사고(~800 실패) 사이 보수값. split_required=Lead 판단 요구(하드 차단 아님). 관측 실패에서 재조정.

const OVERRIDE =
  '[Workflow 모드 오버라이드] P2P 통신 없음. ' +
  '에이전트 정의의 Phase 절차·티켓 폴더(WORK_DIR)·이전 세션·메모리 컨텍스트 로딩도 적용하지 않는다 — ' +
  '이 프롬프트의 [Step 명세]/[컨텍스트]가 이 콜의 과제 범위다 — 앞에 실린 사용자 요청은 이 콜을 부른 배경이다. 범위 밖 일은 하지 않고, 요청과 과제가 어긋나 보이면 반환의 자유 텍스트 칸에 그 사실을 적는다. ' +
  '⛔ 디스크 수정 금지: Edit/Write/replace_symbol 등 어떤 파일 변경 도구도 사용하지 않는다 — changeset JSON 반환만. ' +
  '무관한 작업 폴더(티켓 폴더·토픽 폴더 등)를 읽지 말 것. 파일 Read는 [Step 명세] files와 [컨텍스트] 경로만. ' +
  '보고하는 모든 주장은 이 세션의 도구 결과 또는 프롬프트가 제공한 입력 데이터를 근거로 지목할 수 있어야 한다. [verified:] 태그는 해당 출력/입력을 확인한 경우에만. 외부 모델 판정 인용 시 원문 그대로 + [외부: name] 태그 — 재포장·재수치화 금지. 실행 제안 금지: git 상태변경(commit/push 등)·raw GPT CLI 호출은 직접 명령으로 제안하지 말고 사용자/스킬 경유로만 안내한다. ' +
  '최종 텍스트가 반환값. 멀티턴 없음 — 1-shot raw data. ⛔ advisor 도 호출하지 않는다(스톨 시 런타임이 6회 반복해 시간을 태우고, 비용이 워크플로 계측 밖으로 샌다). 출력은 schema 준수 JSON.'

// ── args 방어 파싱 + fail-fast (§12 — 필수: mode/stepSpec/contextPath/changesetTarget) ──
const input = (() => {
  if (args && typeof args === 'object') return args
  if (typeof args === 'string') { try { return JSON.parse(args) } catch (e) { return null } }
  return null
})()

let agentCalls = 0
let nullCalls = 0
let fallbackCount = 0
let splitCount = 0 // H5 pre-flight split_required 발동 수 — 임계 재조정 관측용(§12 observation 축)
// ⛔ agent() 가 던져도 null 워커로 센다(swarm.js callAgent 와 같다) — 세지 않으면 parallel 이 null 로 돌려준 그 자리가 nullCount 에서
//    빠지고(재시도 취소가 있으면 음수가 된다), parallel 밖 호출은 null 가드에 닿기 전에 run 전체가 reject 한다. 던진 사유는 로그에 남긴다
// ⛔ 심볼 도구 꺼짐 접미(SYMBOL_OFF — 기본 '')도 여기 한 곳에서 붙인다 — 콜마다 붙이지 않아 새 콜이 생겨도 빠지지 않는다(F-1233).
//    SYMBOL_OFF 는 아래 input 검사 뒤에 선언한다 — 첫 콜(Stage 1)보다 앞이라 이 함수가 읽을 때는 늘 초기화돼 있다
async function callAgent(prompt, opts) {
  agentCalls += 1
  let out = null
  try { out = await agent(prompt + SYMBOL_OFF, opts) } catch (e) { log(`WARN ${opts.label} 실패 — ${e && e.message}`) }
  if (!out) { nullCalls += 1; log(`WARN ${opts.label} null`) }
  return out
}
function metrics(stagesCompleted) {
  return { agentCalls, nullCount: nullCalls, fallbackCount, splitCount, stagesCompleted }
}

if (!input || !input.mode || !input.stepSpec || !input.contextPath || !input.changesetTarget) {
  log(`FATAL args invalid (typeof=${typeof args}) — mode/stepSpec/contextPath/changesetTarget 필수. fallback`)
  fallbackCount += 1
  return { mode: 'fallback', reason: `args invalid: typeof=${typeof args}`, metrics: metrics(0) }
}
// effort = Lead 세션 effort(args.effort — modules/mode-gate.md § effort). 미지정이면 'xhigh'(기준선 불변), 허용값 밖이면 fallback
const EFFORT = input.effort === undefined ? 'xhigh' : input.effort
if (!['low', 'medium', 'high', 'xhigh', 'max'].includes(EFFORT)) {
  log(`FATAL args invalid — effort=${JSON.stringify(input.effort)}: low · medium · high · xhigh · max. fallback`)
  fallbackCount += 1
  return { mode: 'fallback', reason: `args invalid: effort=${JSON.stringify(input.effort)}`, metrics: metrics(0) }
}
// buildFeedback type guard: 빈 문자열('')은 "피드백 없음"이 아닌 유효 입력과 구분 (E:E15 계열)
const buildFeedback = (typeof input.buildFeedback === 'string' && input.buildFeedback.length > 0) ? input.buildFeedback : null
// 점검 카탈로그 — 기본 off(기본 스키마 · 반환 모양 불변 · effort-arg.js code-pair-schema-intended-only). Stage 1 스키마 사본에만 붙인다
const catalogOn = input.catalogHits === true
const CATALOG_HITS = { type: 'array', description: '점검 카탈로그 중 해당한 항목', items: { type: 'object', required: ['catalogId', 'target', 'verdict'],
  properties: { catalogId: { type: 'string' }, target: { type: 'string' }, verdict: { type: 'string', enum: ['hit', 'clear', 'unchecked'] } } } }
const Stage1Schema = catalogOn
  ? (c => { c.required = [...c.required, 'catalogHits']; c.properties.catalogHits = CATALOG_HITS; return c })(JSON.parse(JSON.stringify(ChangesetSchema)))
  : ChangesetSchema
// 심볼 도구 꺼짐 (F-1198 · F-1233) — ⛔ 기본 off. 켜면 모든 콜 프롬프트 **끝에** 한 줄을 붙인다 — 맥락 파일 끝의 꺼짐 줄은 워커가 맥락 파일 Read 와
//    첫 Serena 호출을 같은 메시지에서 병렬로 내면 늦다. 문장 · 판정식은 plan-lean2 와 같다. 끄면 콜 입력이 기준과 바이트 같다(tests/workflows/symbol-off-suffix.js)
//    붙이는 자리는 plan-lean2 와 다르다 — plan-lean2 는 프롬프트를 만드는 콜마다 `+ SYMBOL_OFF` 를 쓰고, 여기는 callAgent 한 곳이 붙인다.
//    같은 옵션을 다른 워크플로에 넣을 때는 두 꼴 가운데 하나를 골라 그 워크플로 안에서는 한 꼴만 쓴다
//    ⛔ 자리: input 검사(fail-fast) 뒤 · Stage 1 callAgent 앞 — 앞이면 input 이 null 일 때 던지고, 뒤면 TDZ 오류를 callAgent 의 catch 가 null 워커로 삼킨다
const SYMBOL_OFF = input.symbolToolsOff === true ? '\n[symbol tools: off — Lead 상태 기록이 Serena 미사용이다. Serena 도구를 부르지 말고 Grep · Read 로 확인한다]' : ''

const STEP = `[Step 명세] ${JSON.stringify(input.stepSpec)}\n[컨텍스트] 요약 파일: ${input.contextPath} (Read로 로드)\n[변경 대상 레포] ${input.changesetTarget}` +
  (buildFeedback ? `\n[이전 적용 빌드 피드백] ${buildFeedback}` : '')

// ── H5 pre-flight 크기 가드 (스폰 전): Lead 제공 estimatedNewBodyLines가 임계 초과면 즉시 반환 ──
// estimatedNewBodyLines 미제공(null)이면 스킵 — 전량 진행(하위호환). split_required는 Lead 판단 요구(하드 차단 아님).
const est = (typeof input.stepSpec.estimatedNewBodyLines === 'number') ? input.stepSpec.estimatedNewBodyLines : null
if (est !== null && est > SPLIT_THRESHOLD) {
  splitCount += 1
  log(`split_required — 예상 ${est}줄 > 임계 ${SPLIT_THRESHOLD} (스폰 전 차단)`)
  return { mode: 'split_required', reason: `예상 changeset ~${est}줄 > 임계 ${SPLIT_THRESHOLD} — Step 분할 후 재invoke 권고 (scaffold collapse 방지)`, metrics: metrics(0) }
}

// ════════ Stage 1: 구현 changeset (opus) ════════
phase('Stage 1: 구현 changeset')
const changeset = await callAgent(
  `${OVERRIDE}\n[역할] 구현자(impl-correctness 렌즈)\n${STEP}\n` +
  `[목표] Step 목표를 달성하는 changeset 생산. 각 symbolEdit의 newBody는 Lead가 그대로 적용 가능한 exact syntax ` +
  `(의사코드·생략 금지). 대상 파일을 Read해 현재 상태 기준으로 작성. buildExpectation은 검증 가능 형태로.` +
  (buildFeedback ? ' 이전 빌드 피드백의 오류를 우선 해소.' : '') +
  (catalogOn ? '\n[점검 카탈로그] 에이전트 정의의 점검 카탈로그를 이 Step 에 대 보고 해당 항목마다 catalogHits(catalogId · target · verdict)에 적는다 — hit 는 changeset 에 반영하거나 summary 에 사유를 적는다.' : ''),
  { label: 'stage1-impl', agentType: 'fz:impl-correctness', model: 'opus', effort: EFFORT, schema: Stage1Schema })
if (!changeset) {
  fallbackCount += 1
  // 크기 프록시(files>=4 OR complexity===5)면 split 힌트. ⚠️ null=무조건 split 아님 —
  // B1 프로브 null은 세션한도(일시 장애)였음. Lead가 일시 장애 vs 과대 changeset 구분 (SKILL 사다리).
  // ⚠️ est는 프록시에서 제외: est>임계면 pre-flight가 이미 조기 반환하므로 여기 도달한 est는 항상 ≤임계(작은 Step) —
  //   est 존재만으로 split 제안하면 작은 Step의 일시 장애를 오분류(GPT C3 지적).
  const splitSuggested = (Array.isArray(input.stepSpec.files) && input.stepSpec.files.length >= 4) || input.stepSpec.complexity === 5
  return {
    mode: 'fallback',
    reason: 'impl null — changeset 없이는 적용 불가. 재시도 소진 — 과대 changeset 의심 시 Step 분할 우선(H5), 일시 장애(세션/rate limit)면 재시도. ⛔ Lead=fable SOLO 직접 구현은 사용자 승인 후',
    splitSuggested,
    metrics: metrics(0),
  }
}

// ── H5 post-Stage-1 soft 경고: 실제 changeset 크기가 위험 구간 근접 시 경고 (반환 불변, 성공 유지) ──
const actualNewBodyLines = (Array.isArray(changeset.files) ? changeset.files : []).reduce((sum, f) =>
  sum + (Array.isArray(f.symbolEdits)
    ? f.symbolEdits.reduce((s, e) => s + (typeof e.newBody === 'string' ? e.newBody.split('\n').length : 0), 0)
    : 0), 0)
if (actualNewBodyLines > SPLIT_THRESHOLD) log(`WARN changeset ~${actualNewBodyLines}줄 > ${SPLIT_THRESHOLD} — 위험 구간 근접, 차기 Step 분할 고려`)
// Stage 1 결함은 검토 이슈(D…)로 Stage 3 에 넘긴다 — 검토를 생략하는 light 도 같다
const defectIssues = changesetDefects(changeset).map((d, i) => ({ id: `D${i + 1}`, severity: 'major', detail: `[changeset 검사] ${d}` }))
if (defectIssues.length) log(`WARN changeset 결함 ${defectIssues.length}건 — Stage 3 재입력`)

// ════════ Stage 2: 검토 (조건부 — full: arch+quality 병렬 2렌즈 / light: complexity>=3일 때 arch 단독) ════════
// ⚠️ 배선 복구 (2026-08-10): agent-team-guide §팀 구성이 code-* 실질 워커를 review-arch·impl-quality·review-correctness로
//   정의하나 Wave 3 전환 시 arch만 배선됐다("S4 결정 — 미포함 기본값", 근거 문서 미추적). 대조군 plan-collaborative는
//   정의된 5개를 전수 스폰. impl-quality의 "Codebase Pattern Consistency"(기존 구현과 비교·패턴 충돌 확인)가
//   부재해 형제 슬롯 비대칭이 무방비였다 [verified: OBS-24 R8 — promotion-ledger L-13].
//   full만 추가(light는 비용 유지). opus 동시 ≤2 (+Lead=3) — governance 상한 내.
let review = null
// ⛔ 렌즈 회계 (F-216 N1) — 완주 판정이 '객체가 있나' 가 아니라 '기대한 렌즈가 다 돌았나' 를 보게 한다.
let lensesCompleted = 0
const deadLenses = []
const c = input.stepSpec.complexity
const needReview = input.mode === 'full' || (typeof c === 'number' ? c >= 3 : (log('NOTE complexity 누락 — 안전 default로 review 포함'), true))
// full=2렌즈(review-arch + impl-quality) · light=1렌즈(arch 단독) · 검토 생략=0
const lensesExpected = needReview ? (input.mode === 'full' ? 2 : 1) : 0
if (needReview) {
  phase('Stage 2: 검토')
  const archPrompt =
    `${OVERRIDE}\n[역할] 아키텍처 검토자(review-arch 렌즈)\n${STEP}\n[changeset] ${JSON.stringify(changeset)}\n` +
    `[목표] changeset의 아키 위반·패턴 불일치·exact syntax 결함(의사코드 잔존 등) 검토. 이슈는 id(R1...) + 실측 인용.`

  if (input.mode === 'full') {
    // 병렬 2렌즈 — 서로 다른 질문(아키 적합성 vs 코드베이스 패턴 일관성). 같은 질문 중복 금지.
    const [archReview, qualityReview] = await parallel([
      () => callAgent(archPrompt,
        { label: 'stage2-review-arch', agentType: 'fz:arch-lens', model: 'opus', effort: EFFORT, schema: ReviewSchema }),
      () => callAgent(
        `${OVERRIDE}\n[역할] 구현 품질 검토자(impl-quality 렌즈)\n${STEP}\n[changeset] ${JSON.stringify(changeset)}\n` +
        `[목표] Codebase Pattern Consistency — 이 편집이 **놓인 자리**가 일관적인지 본다.\n` +
        ` (a) 편집 라인이 동종 슬롯(같은 switch case 절·리터럴 컬렉션·연속 동종 프로퍼티)에 속하면 형제를 읽고 표현 방식 대조\n` +
        `     — 상수 vs 리터럴 / 헬퍼 vs 인라인 / 네이밍. ⛔ 형제가 애초에 불균일하면 보고 금지(오탐).\n` +
        `     ⛔ 접근수준·소유권은 소비처가 결정 → 이 렌즈에서 제외.\n` +
        ` (b) 기존 코드베이스의 유사 구현과 비교, 새 패턴 도입 시 기존 패턴과의 충돌.\n` +
        `이슈는 id(Q1...) + 실측 인용. 표현 차이가 **의미 차이**를 반영하면 이슈 아님.`,
        { label: 'stage2-review-quality', agentType: 'fz:impl-quality', model: 'opus', effort: EFFORT, schema: ReviewSchema }),
    ])
    // 하류 계약 보존: review는 단일 객체로 병합 (s2 완주 판정 / Stage3 조건 / residualIssues가 참조)
    // ⛔ F-216 N1: 이전 판은 렌즈 하나가 null 이어도 verdict:'pass' 를 만들고 완주 3/3 을 인쇄했다.
    //    full 모드의 차별점이 **두 렌즈**인데 절반이 죽은 것을 Lead 가 반환값만 보고는 알 수 없었다.
    lensesCompleted = (archReview ? 1 : 0) + (qualityReview ? 1 : 0)
    if (archReview || qualityReview) {
      const issues = [...(archReview?.issues ?? []), ...(qualityReview?.issues ?? [])]
      const partial = lensesCompleted < lensesExpected
      // ⛔ partial 에 'pass' 를 쓰지 않는다 — 하류가 pass 를 "검토가 끝났고 문제 없음" 으로 읽는다.
      review = { verdict: partial ? 'partial' : (issues.length > 0 ? 'issues' : 'pass'), issues }
      if (!archReview) { deadLenses.push('review-arch'); log('WARN stage2 arch null — quality 단독 결과로 진행') }
      if (!qualityReview) { deadLenses.push('impl-quality'); log('WARN stage2 quality null — arch 단독 결과로 진행') }
    } else {
      // ⛔ 가장 나쁜 경우(둘 다 죽음)에 residualNote 가 null 이면 새 채널이 무효다 — 여기서도 채운다.
      deadLenses.push('review-arch', 'impl-quality')
      log('WARN stage2 양 렌즈 null — 검토 미수행 (changeset 원안 반환, residualIssues에 명시)')
    }
  } else {
    review = await callAgent(archPrompt,
      { label: 'stage2-review', agentType: 'fz:arch-lens', model: 'opus', effort: EFFORT, schema: ReviewSchema })
    // ⛔ light 도 렌즈 회계에 넣는다 — 빠뜨리면 검토가 성공해도 lensesCompleted 가 0 이라 s2 가 항상 false 다.
    lensesCompleted = review ? 1 : 0
    if (!review) { deadLenses.push('review-arch'); log('WARN stage2 null — 검토 미수행 (changeset 원안 반환, residualIssues에 명시)') }
  }
} else {
  log(`light + complexity ${c} < 3 — review 생략`)
}

// ════════ Stage 3: 이슈 반영 수정 (조건부 — issues일 때만. pass면 dead-call 제거) ════════
// 수정본이 다시 적지 않은 Stage 1 의문의 표지 — 반환 changeset.openQuestions 에만 붙는다(워커 입력 아님)
const STAGE1_ONLY = '[1단계 의문 · 수정 단계가 다시 적지 않음] '
let finalChangeset = changeset
// ⛔ verdict 문자열이 아니라 **이슈 존재**로 건다 — partial(렌즈 일부 실패)에서도 나온 이슈는 반영한다.
const s3Issues = [...(review ? review.issues : []), ...defectIssues]
if (s3Issues.length > 0) {
  phase('Stage 3: 이슈 반영 수정')
  const revised = await callAgent(
    `${OVERRIDE}\n[역할] 구현자 — 검토 반영\n${STEP}\n[원 changeset] ${JSON.stringify(changeset)}\n[검토 이슈] ${JSON.stringify(s3Issues)}\n` +
    `[목표] 이슈를 반영한 수정 changeset. 동의하지 않는 이슈는 그대로 두되 summary에 사유 명시.`,
    { label: 'stage3-revise', agentType: 'fz:impl-correctness', model: 'opus', effort: EFFORT, schema: ChangesetSchema })
  if (revised) {
    // 수정본이 changeset 을 갈아 끼워도 Stage 1 의 의문은 남긴다 — 검토가 이슈를 낸 바로 그때 사라지면 Lead 가 못 읽는다.
    //   수정본 목록이 앞이고, 수정본이 다시 적지 않은 Stage 1 의문은 표지를 붙여 뒤에 둔다 — 수정이 풀었는지 Lead 가 가른다(버리지 않는다)
    const listed = cs => (Array.isArray(cs.openQuestions) ? cs.openQuestions : [])
    const fixQs = listed(revised)
    const qs = [...new Set([...fixQs, ...listed(changeset).filter(q => !fixQs.includes(q)).map(q => `${STAGE1_ONLY}${q}`)])]
    finalChangeset = qs.length ? { ...revised, openQuestions: qs } : revised
  } else log('WARN stage3 null — 원 changeset 반환 (이슈 미반영, residualIssues 유지)')
}

const s1 = !!changeset
// ⛔ 완주 판정은 객체 존재가 아니라 **렌즈 수**로 한다 (F-216 N1). 의도적 생략은 lensesExpected=0 으로 표현한다.
const s2 = lensesExpected === 0 ? true : (lensesCompleted === lensesExpected)
const s3 = s3Issues.length > 0 ? (finalChangeset !== changeset) : true // 이슈 없음/생략 = 해당 없음 완주
const stagesCompleted = [s1, s2, s3].filter(Boolean).length
// ⛔ 최종 changeset 에 결함이 남으면 적용하지 않는다 — Lead 는 적용을 멈추고 사다리로(§12)
const defects = changesetDefects(finalChangeset)
if (defects.length) {
  fallbackCount += 1
  log(`FATAL changeset 결함 ${defects.length}건 잔존 — 적용 중단`)
  // 의문은 이 반환에도 싣는다 — Lead 가 Step 을 다시 부르는 바로 이 경로에서 사라지면 못 읽는다(없으면 빈 배열)
  const openQuestions = Array.isArray(finalChangeset.openQuestions) ? finalChangeset.openQuestions : []
  return { mode: 'fallback', reason: 'changeset-defect', defects, openQuestions, metrics: metrics(stagesCompleted) }
}
log(`완주 ${stagesCompleted}/3 — changeset 파일 ${finalChangeset.files.length}개 / 검토 ${review ? review.verdict : 'skipped'}`)

return {
  mode: 'workflow',
  changeset: finalChangeset,
  reviewVerdict: review ? review.verdict : 'skipped',
  // ⛔ 렌즈 회계를 반환에 싣는다 (F-216 N1) — log() 로만 남기면 Lead 가 transcript 를 열지 않는 한 모른다.
  lensesExpected,
  lensesCompleted,
  residualNote: deadLenses.length ? `검토 렌즈 ${deadLenses.join('·')} 미완주 — 그 관점은 적용되지 않았다` : null,
  // ⛔ verdict 문자열에 걸지 않는다 — F-216 수리가 만든 회귀(이종 검증이 적발).
  //    'partial' 에서도 살아 있는 렌즈가 낸 이슈는 **반영되지 않았으면 잔존**이다.
  //    이전 술어는 verdict==='issues' 를 요구해 partial + stage3 실패에서 이슈를 통째로 버렸다.
  //    ⛔ Stage3 트리거(`review.issues.length > 0`)와 **같은 식**이어야 한다 — 두 곳이 갈린 것이 이 결함의 형태였다.
  residualIssues: (s3Issues.length > 0 && finalChangeset === changeset) ? s3Issues : [], // 미반영분 — Lead 판정
  ...(catalogOn ? { catalogHits: Array.isArray(changeset.catalogHits) ? changeset.catalogHits : [] } : {}),   // ⛔ 기본 반환 모양 불변
  metrics: metrics(stagesCompleted), // Lead: 적용 → 빌드 → §5.7 세션당 1행 집계 (invoke당 N행 발산 방지)
}
