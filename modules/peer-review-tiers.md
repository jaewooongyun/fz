# 피어 리뷰의 깊이 — 기본과 깊은 실행

깊이는 둘이다. 인자가 없으면 **기본**, 사용자가 `--deep` 을 주면 **깊은 실행**이다.

> 깊은 실행의 Analyze 는 `workflows/peer-review.js` Workflow 로 돈다. 기본은 Workflow 를 부르지 않는다. 실패하면 `guides/skill-authoring.md` §12 판별 표를 따른다 — 깊이를 스스로 낮추지 않는다. GPT는 out-of-band (Lead 가 래퍼로 부른다 — § GPT Analyze 호출, 스크립트 내 스폰 금지).

---

## 목차

- [구성](#구성)
- [깊이 선택](#깊이-선택)
- [기본 절차](#기본-절차)
- [DiscoveryContract — 무엇을 찾는가](#discoverycontract--무엇을-찾는가)
- [근거 표](#근거-표)
- [비용 · 소요 기록](#비용--소요-기록)
- [깊은 실행 절차](#깊은-실행-절차)
- [GPT Analyze 호출](#gpt-analyze-호출)

---

## 구성

| 깊이 | 누가 보나 | GPT | 교차 · 반론 | 기본 agent call |
|------|----------|-----|------------|-----------|
| **기본** | Lead 직접 · `eyes` 2 면 구조 눈 하나 | 독립 첫 패스 ×1 + Curate 교차 판정 peer-da ×1(`gpt-crossmodel-result.json`) · 못 쓰면 새 Claude 하나 | 없음 | 0~2 (+GPT 2) |
| **깊은 실행** (`--deep`) | peer-review.js Stage1 — review-arch · review-quality · review-correctness (**opus** ×3) | 독립 첫 패스 ×1 + DA ×1(Curate 교차 판정은 이 DA 로 채우고 뒤에 생긴 카드만 peer-da 1회 더) | Stage2 교차 + Stage3 counter DA | **6** (전부 opus) |

> 작업 폴더의 `tier.txt` 첫 줄은 숫자다 — 기본 `1` · 깊은 실행 `3`. 검사기의 `--tier` 도 이 숫자를 받는다. 옛 폴더에는 `0`(Lead 단독) · `2`(세 렌즈만)도 있다 — 근거 표는 0 을 기본 열 · 2 를 깊은 실행 열로 읽고, 새로 쓰지 않는다.
>
> ⊕ **Curate**(Synthesize 뒤 · Deliver 앞 · 기본 — `--no-curate` 로 끈다): 기본 = Lead 카드 · 깊은 실행 = swarm 1조각(카드 ≤ 8)마다 `fz:review-counter` — 절차 SKILL.md § Step: Curate · 계약 `scripts/check_comment_worthy.py`
>
> ⊕ **GPT 독립 첫 패스(기본 — `--gpt-independent` 생략 가능 · `--no-gpt-independent` 면 challenger)**: GPT 슬롯 1 = **독립 리뷰어** — kind `peer-independent-review`(`gpt-call.sh peer-independent-review` — 정문이 GPT 전에 `--evidence-root` 근거 폴더의 결속(tier.txt 숫자 · diff 바이트 · `--requirement` 바이트 == 폴더의 `review-perspective.md`)과 슬롯(브리프 결속 포함)을 본다) 를 Workflow 와 **병렬**로 띄우고 `review_merge.py` 로 합친다(기본 실행은 Lead 발견을 JSON 으로 써서 병합한다). 깊은 실행의 GPT DA(슬롯 2)는 **두 패스가 끝난 뒤**다. 순서 정본 `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서
>
> ⛔ **모델은 스크립트가 single source** — `peer-review.js`의 `label: 'stage1-arch'`·`'stage1-quality'`·`'stage1-correctness'`(Stage1) · `'stage2-arch-on-peers'`·`'stage2-quality-on-peers'`(Stage2) · `'stage3-counter'`(Stage3) 전 호출이 `model:'opus'`다. 에이전트 frontmatter(`review-quality`·`review-correctness`·`review-counter` = `sonnet`)와 `skills/code-auditor/SKILL.md` `main: sonnet`은 **스크립트에 의해 override된다** — 실행 경로는 스크립트다.
> ⛔ **재시도 포함 실제 호출 수는 더 클 수 있다** — `parallelWithRetry`(`peer-review.js`)가 Stage1 null 항목마다 1회 재호출하므로 최대 3 이 더해진다 — **9 까지**다. 부분 실패로 Stage2가 생략되면 6보다 적을 수도 있다. **권위 있는 수치는 반환값 `metrics.agentCalls`뿐이다.**
> 비용을 금액 추정으로 적지 않는다 — **검증 가능한 call 수**로 적고, 실제 비용은 `scripts/fz_telemetry_report.py`(usage × 단가) · 소요와 모드는 `run_metrics.py` 행이 남긴다.

## 깊이 선택

`--deep` 이면 깊은 실행, 없으면 기본이다. PR 크기나 위험으로 올리지 않고 묻지 않는다. `--explain` 뒤의 `--light` · `--deep` 은 해설 깊이라 보지 않는다.

```bash
# OPTS = 사용자가 준 옵션 줄 그대로(옵션이 없으면 OPTS='') — 넣지 않으면 여기서 멈춘다
: "${OPTS?사용자가 준 옵션 줄을 넣는다 — 없으면 빈 글}"
O=" $(printf '%s' "$OPTS" | tr -d "\"'" | tr -s '[:space:]' ' ' | sed -E 's/--tier[= ]*([0-9])/--tier \1/g') "; TIER=1; WHY="기본"
case "${O%%--explain*} " in *" --deep "*) TIER=3; WHY="--deep" ;; esac
case "$O" in *" --tier 2 "*|*" --tier 3 "*) TIER=3; WHY="--deep (없어진 --tier 인자를 깊은 실행으로 읽음)" ;; esac
case "$O" in *" --tier"*|*" --gpt "*) echo "⚠️ --tier · --gpt 는 없어졌다 — 깊이는 기본과 --deep 둘이고 GPT 는 기본으로 부른다" ;; esac
printf '%s\nrationale: %s\n' "$TIER" "$WHY" > "${WORK_DIR}/tier.txt" && echo "▶ $([ "$TIER" = 3 ] && echo "깊은 실행" || echo "기본") · tier.txt $TIER ($WHY)"
```

알림 줄이 나오면 사용자에게 그대로 전한다. Workflow 도구가 없는 세션에서 깊은 실행이 나오면 기본으로 하고 `tier.txt` 를 `1` · `rationale: --deep 요청 · Workflow 도구 없음` 으로 다시 쓴 뒤 보고에 한 줄 적는다.

### 리뷰 표면 진단 — stale merge-base

⛔ **diff 는 merge-base 기준이다.** base 가 분기 후 앞서 나가면 **이미 base 에 있는 변경**이
diff 에 다시 나타나고, 리뷰어는 이미 리뷰·머지된 코드를 다시 본다.

**실측**

| 축 | 값 |
|---|---|
| base 팁이 분기점보다 | **수십 커밋 앞** |
| head 커밋 | 3개 — 그중 **2개가 이미 base 에 있다**(patch-id 일치) |
| diff 가 보여준 것 | 이미 base 에 있는 커밋의 변경까지 포함 |
| 실제 리뷰 표면 | diff 가 보여준 것보다 훨씬 작다 (**2.9배 차이**) |

`gather.sh` 가 `review-surface.md` 에 `git cherry` 판정을 적는다. `-` 는 이미 base 에 있는 커밋,
`+` 는 신규다. Lead 는 `-` 커밋을 리뷰 대상에서 뺀다.

⚠️ **`git cherry` 의 한계**: patch-id 로 판정하며 **머지 커밋을 제외**한다. 스쿼시·리베이스로
해시가 바뀐 동일 패치는 잡지만, 내용이 조금이라도 다르면 `+` 로 남는다 — **놓침이 있는 도구다.**
`-` 가 0건인 것을 "중복 없음" 의 증명으로 쓰지 않는다.

⛔ **자동 보정하지 않는 이유**: 무엇이 리뷰 대상인지는 판단이다. GitHub 은 merge-base 기준 전체를
보여주므로 다른 리뷰어는 전체 diff 를 본다 — 스크립트가 조용히 범위를 줄이면 리뷰가 서로 어긋난다.
진단만 내고 범위 결정은 Lead 에게 남긴다.

### 위험 판정

`gather.sh` 가 `skills/fz-peer-review/scripts/risk_scan.py` 로 `risk.json` 을 쓴다. 추가된 코드 줄만 토큰 경계로 보고, 같은 위험이 여러 줄에 걸쳐도 카테고리 하나로 센다. 깊이를 바꾸지 않는다 — 무엇을 더 볼지를 고른다(`plugin_refs` · `launch_surface` · `pr_tests` · `runtime_axes`). 스크립트가 실패하면 위험이 없는 것이 아니라 재지 못한 것이다 — 리포트에 그렇게 적는다. 회귀 자료: `tests/fixtures/peer-review/risk-scan/`.

### effort

전 스테이지에 같은 effort 를 준다 — 값은 Lead 세션 effort 다(Workflow args `effort` · 미지정이면 `'xhigh'` · `modules/mode-gate.md` § effort). 차등하지 않는 실측 근거와 다시 볼 조건, 수집이나 effort 를 줄일 때 지킬 짝 비교 기준은 `docs/rationale/peer-review-tiers.rationale.md` 에 있다.

## 기본 절차

> Lead 가 끝까지 보고, 만들지 않은 눈 하나(GPT · 못 쓰면 새 Claude)가 따로 본다. 구조 신호면 구조 눈을 더한다. 인자가 없을 때다.

### Gather
- WORK_DIR 초기화 + diff 수집 (SKILL.md Gather Step 0-5 그대로)
- 상시 근거 4개 + gather 산출 형제 대조:
  - `${WORK_DIR}/requirements.md` (PR title/body, JIRA acceptance criteria)
  - `${WORK_DIR}/evidence/old-new-pairs.md` (변경 함수 페어)
  - `${WORK_DIR}/base-behavior.md` (base 코드, origin 판정 근거)
  - `${WORK_DIR}/evidence/base-patterns.md`
  - 형제 관례 대조: `${WORK_DIR}/evidence-convention.md` — gather 가 깊이를 정하기 전에 이미 쓴다(추가 수집 0 · `head/` 가 없으면 파일이 없다 · F-516)
- 나머지 근거는 § 근거 표의 조건이 맞을 때만 모은다
- Fact Verification Gate **전건 유지** (SKILL.md Gather Step 4)
  > ⛔ 경로가 가볍다고 약화하지 않는다. 렌즈 셋이 없어 **틀린 Fact 를 반박할 눈이 적다** — 오히려 더 필요하다. 부담도 작다: 상시 근거가 4종이라 Fact 수 자체가 적다.

### Analyze — Lead 가 본다
상시 5 + 조건부 3 + 형제 대조 1. 늘 답이 있는 관점은 상시, 답이 생기는 조건이 따로 있는 관점은 조건부다.

**상시 5**
- Architecture Decision
- Functional Decomposition
- Modern API
- Requirements Alignment — PR 이 같은 정책(멈춤 · 측정 · 노출 조건)을 화면 N 개에 새로 걸면 화면 × 덮는 상태 표를 만든다: 한 화면에서 센 상태 종류(스켈레톤 · 오류 · 패널 · 모달 · 백그라운드)를 다른 화면마다 있음 · 없음 · 처리로 채우고, 표를 review.json `axisCoverage` 에 화면마다 한 행 `{axis: "<정책> · <화면>", status, note: 상태별 칸}` 으로 병합본 행 뒤에 덧붙인다 — status 는 빠진 상태가 있으면 `finding` · 다 처리면 `none` · 못 본 화면은 `gap`(다른 값은 '판정 안 한 축' 으로 센다 · 병합본 행이 빠지면 검사기가 거부한다 · F-792 — risk.json `runtime_axes` 에 on_change 가 뜨면 같은 표)
- ⭐ **Concurrency Safety — Level 1(트리거 스캔)**

**조건부 3**
- Refactoring Completeness — 리팩토링·치환·제거가 diff 에 있을 때
- Dependency Impact — import·DI·초기화 경로가 바뀔 때 · 새로 주입한 의존성마다 같은 클래스가 이미 받는 의존성이 같은 사건을 내는지 묻는다(계약 주석 · 다른 자식 소비자 — F-786)
- Extensibility · Over-Engineering — 새 타입 · 추상화 · 공개 표면이 생겼을 때(`eyes` 2). 구조 눈을 띄웠으면 그 눈이 맡는다

**형제 대조 1** (늘 — F-516)
- Sibling Convention — `evidence-convention.md` 를 발견 입력으로 읽고 행마다 Gate 4.9 `[관례 이탈]` 로 판정한다(INCLUDE 이슈가 없어도). 빠진 guard 가 동작을 바꾸면 bug, 의도를 모르면 intent-question 이고 measure 에 형제 N:M 을 적는다. 파일이 없으면 review-report 에 `형제 대조 UNRUN — head/ 없음` 을 남긴다(0건으로 적지 않는다)

⛔ **형제 대조를 기본 실행에 두는 이유**: 형제가 모두 가진 guard 를 이번 변경만 빠뜨린 자리는 변경 크기와 무관하다. 한 기본 리뷰에서 다른 리뷰어가 짚은 형제 guard 누락이 Lead 단독 분석에서 나오지 않았다 — 수집기는 있었는데 이 절차가 그 파일을 가리키지 않았다. 수집은 gather 가 깊이를 정하기 전에 이미 하므로 더해지는 비용은 읽기뿐이다.

⛔ **Concurrency Safety 가 상시인 이유**: 작은 diff 라도 `Task {}` 하나로 data race 가 생기고 크래시로 이어진다. 그런데 위험 판정(`risk_scan.py`)은 동시성 토큰이 **순증할 때**와 역방향 신호 하나(`static let`/`static var shared` + 저장 `var` 가 같은 파일의 추가 행에 함께 — 들여쓰기 근사 · 삭제 행에도 같은 조합이 있으면 개명으로 보고 제외)만 본다. 그 밖의 키워드 없는 동시성 위험(예: `static let shared` 가 아닌 경로로 공유되는 가변 상태)은 여기서 보지 않으면 아무도 보지 않는다.

⛔ **Level 1 과 Level 2 를 나눈다** — Level 1 은 트리거 스캔이다(공유 가변 상태·비동기 진입점·콜백 스레드를 diff 에서 훑는다). **양성일 때만** Level 2 로 올라가 `modules/safety-audit.md` 의 참조 추적·API 확인까지 수행한다. Level 2 를 상시로 두면 Lead 순차 작업이 늘어 시간 목표와 충돌한다.

⛔ **구조 축은 Lead가 직접 적용한다** — `modules/review-structural-axes.md` §3(축 5개)+§4(경계 문구)를 Read해 위 perspectives 와 **함께** 검토한다. 기본은 Workflow를 호출하지 않으므로 `args.structuralContext` 경로가 **존재하지 않는다**. 여기서 직접 적용하지 않으면 기본 실행의 구조 판정이 0건이 된다. 기본으로(`craftAxes` — 이 스킬은 기본 on) 같은 모듈 §6(F~J)도 함께 적용하고, 규칙 레코드(`check_project_rules.py --check` 통과본)와 axisCoverage 표(6축 × finding · gap · none · not_applicable)를 산출물에 남긴다. gap 은 '판정 못 함'이다(근거 문서가 색인에 없다 · 입력이 모자란다) — none(봤는데 없다)과 다르다. arch 렌즈도 `judgmentSlots`(기본 on)로 gap 을 낸다. 렌더 경로면 review.json `axisCoverage` 에 병합 행을 두면 렌더러가 `## 축 판정` 표를 그린다 — 손으로 그리지 않는다(F-514). GPT 독립 첫 패스는 `axis_coverage` 에 found · none · gap 을 쓴다. `review_merge.py` 가 두 어휘를 finding ≡ found > gap > none > not_applicable 로 축마다 병합하고, 모르는 값은 gap 으로 센다.

### Analyze — 다른 눈 하나
- GPT 를 부르는 두 길 — 기본은 독립 첫 패스이고 `--no-gpt-independent` 면 challenger 다:
  - **독립 첫 패스**: `gpt-call.sh peer-independent-review` 를 SKILL.md § GPT 독립 첫 패스의 명령 그대로 `--tier 1` 로 쓴다(브리프는 Gather 5.5) — 허용 입력만 격리 폴더로 들어가 Lead 요약 · 가설이 GPT 에 닿지 않는다. Synthesize 에서 Lead 발견 · 기각 관찰을 `{"issues": […], "observations": […]}` 로 써서 합친다 — 명령은 `skills/fz-peer-review/SKILL.md` § GPT 독립 첫 패스의 병합 줄이다(모양 · 순서 정본 `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서 4)
  - **challenger** 1회 — 호출은 § GPT Analyze 호출 한 형태다(래퍼 exec · `gpt_peer_review_schema` · 산출 `${WORK_DIR}/gpt-challenger-result.json`). GPT prompt는 압축 형태 (~5K input). evidence를 *인라인 embed* (자율 read 방지)
- ⛔ 래퍼 exit 10~14 는 전부 측정 실패다(스키마 계약 위반 14 포함 — "이슈 0건" 아님). 선택 관련 실패(래퍼 stderr 의 `CHOICE-UNREADABLE` · `CHOICE-SCRIPT-ERROR` 태그, 모델·effort 거부 12)는 먼저 `modules/gpt-strategy.md` § 모델·effort 선택의 처방을 따른다. 그 밖이거나 처방 뒤에도 실패면 `skills/fz-peer-review/SKILL.md` § 에러 대응의 GPT 실패 규칙(새 Claude 눈이 대신한다)으로 간다 · ⛔ exit 18(`GPT-OFF` — 사용자 선택 · CLI 없음)은 실패가 아니다 — GPT 칸 `[GPT 미사용 — 사유]` · 병합 `--gpt-unavailable` · 새 Claude 눈(SKILL.md § 새 Claude 눈)
- ⛔ **다른 눈을 하나도 띄우지 못하면 강등이다** — 깊이가 바뀐 것이 아니다. `tier.txt` 는 `1` 그대로 두고 표지와 감쇠는 `modules/peer-review-gates.md` § MergeContract § 9 의 강등 행을 따른다. 투표 없이 아래 표로 적는다. 지적이 0건이면 마감 검사가 통과시키지 않는다

```markdown
| # | Issue | Severity | Origin | File:line | Suggestion |
|---|-------|----------|--------|-----------|------------|
```

### Analyze — 돌려 본다 (두 깊이 공통)
- ⛔ **실행 필요 표면 — launch smoke** (F-366: 루트 화면을 바꾼 PR 의 검은 화면을 정적 리뷰만으로 놓쳤다): `python3 "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/launch_smoke.py" --risk "${WORK_DIR}/risk.json" --rule "${WORK_DIR}/rules/rules.json" --repo {리뷰 대상 head 를 체크아웃한 트리} --expect-head {PR headRefOid · 브랜치면 그 팁} --out "${WORK_DIR}/launch-smoke.md"` — `risk.json` 의 `launch_surface.flag` 가 false 면 '대상 아님' 만 쓴다. 실행 방법(`launchSmoke` 레코드 — `modules/project-rules.md` §3)이 없거나 HEAD 가 다르면 실행하지 않고 '⛔ 실행 미검증' 배너다. 첫 줄이 리포트에 들어갈 요약 줄이다 — 기본(렌더) 경로면 `review.json` 의 `launchSmoke` 에 그 줄을 넣는다(`scripts/render_review.py` 가 리포트 · payload body 에 같이 싣는다)
- ⛔ **PR 테스트 실행** (F-580: PR 이 더한 테스트 17건 중 1건이 결정적으로 실패했는데 정적 렌즈 · GPT 독립 패스(격리 샌드박스라 실행 불가) · Curate 가 모두 통과시켰다): `risk.json` 의 `pr_tests`(diff 가 더하거나 고친 테스트 파일 · 스위트)가 비지 않으면 리뷰 대상 head 트리에서 그 스위트만 돌린다 — 패키지 스킴 `-only-testing` 부터(앱 타깃 테스트는 앱 전체 빌드라 비용 축이 다르다). 결과 한 줄(통과 · 실패 건수와 실패 이름 · 미실행 사유 — 어떤 스킴에서도 돌지 않는 테스트 포함)을 `review.json` 의 `testRun` 에 넣는다. 실패는 bug 카드 `repro.status = reproduced` 의 근거다. 돌리지 않으면 `evidence/skipped.md` 에 `- test-run: <사유>`. ⚠️ 렌더러는 아직 `testRun` 을 리포트에 싣지 않는다(launchSmoke 와 달리 미배선)

### Synthesize
⛔ 산출물이 전수/카운트/부정 주장을 포함하면 **Coverage Gate**·**Negative-Result Gate** 는 기본 실행에서도 **생략 불가**(검증 경계). GPT 를 불렀으면 **채택률**도 적는다(기록이고 판정에 쓰지 않는다). 목록: `modules/peer-review-gates.md` § 기본 실행의 게이트.

⛔ `${WORK_DIR}/evidence-move-drift.md` 가 있으면 **읽는다** — 이동 리팩토링이라는 뜻이고,
동등성 통과가 "이동 완료" 를 뜻하지 않는다(실측: 동등성 통과 후 단독 리뷰 0건 · 3렌즈 regression 3건).

⛔ **병합·판정 규칙은 `modules/peer-review-gates.md` § MergeContract 를 따른다** — 즉흥 판단을 허용하면
"무엇을 근거로 인정했는지"가 아무데도 남지 않는다. 특히 § 4 Lead 실측의 자격 · § 9 confidence. 아래는 그 계약의 적용 요약이며, 어긋나면 계약이 이긴다.

- Lead + 다른 눈의 결과 dedup — 키는 § 3 (`파일` + `line_range` 겹침 + `discoveryAxis`)
- 2-vote Confidence Matrix — § 9 기본 행
- GPT verdict 처리는 § 6 — ⛔ `reverse` 는 제거가 아니라 `question` 전환
- challenger 결과 소비: 결과(`gpt-challenger-result.json`)는 Lead 가 Synthesize 에서 `modules/peer-review-gates.md` § MergeContract § 6 을 적용한다 — `challenges[].action`(agree · challenge · supplement · reverse · abstain)이 § 6 verdict 어휘다(`issues[]` 는 위 § 3 dedup · § 9 투표). 이 결과는 `--no-gpt-independent` 로 challenger 를 고른 경로의 것이다 — 기본 경로(독립 첫 패스)는 `scripts/review_merge.py` 가 합친다
- Independence: GPT sandbox 독립 = HIGH
- Origin 보정(R/P/I), PR Intent Alignment Check는 그대로 적용 (SKILL.md Synthesize §2-§2.5 참조)

Lead 발견 · 기각 관찰(`issues` · `observations`)을 `${WORK_DIR}/review/lead-findings.json` 에 쓴다. GPT 를 못 썼어도 같은 병합 줄(SKILL.md § GPT 독립 첫 패스)을 `--gpt` 대신 `--gpt-unavailable` 로 부른다. 기존 스레드를 읽기 전에 병합해야 첫 병합본(`merged-prethread.json`)이 독립 발견을 가른다 (F-643)

### Deliver
- `${WORK_DIR}/review-report.md` 작성 (의무)
- `${WORK_DIR}/pr-comments.md` 작성 (선택)
- ⛔ `python3 "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/launch_smoke.py" --check-report "${WORK_DIR}/review-report.md" --smoke "${WORK_DIR}/launch-smoke.md"` — exit 1 이면 `launch-smoke.md` 첫 줄을 `review.json` 의 `launchSmoke` 에 넣고 렌더를 다시 돌린다(⛔ 렌더된 리포트를 손으로 고치지 않는다 — payload body 와 어긋난다 · `--render` 를 끈 경로만 리포트에 직접 쓴다). '대상 아님' 은 검사하지 않는다. 미실행을 적기만 하고 게이트로 쓰지 않은 것이 F-366 이다
- ⛔ `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" "${WORK_DIR}" --test-run --tier {tier.txt 숫자}` — exit 1 이면 `pr_tests` 를 돌린 기록이 없다(`review.json` `testRun` 또는 skipped `- test-run: <사유>` · F-580) · 2 는 판정 불가(risk.json 없음 · `pr_tests` 키 없음 — ⛔ 통과 아님 · gather 재수집). 기본 슬롯 검사(Gather 5.5)는 이것을 보지 않는다 — 그때는 review.json 이 없다
- ⛔ **축별 집계** — review-report.md 끝에 아래 표를 붙인다. 렌더 경로면 review.json 이슈마다 `axis` 를 적는다 — 렌더러가 이 표를 그린다(큐레이션 경로는 항상 · 손으로 붙이지 않는다 · F-212)

```markdown
## 발견 축 집계
| 축 | 건수 | 비고 |
|---|---:|---|
| code_quality | {n} | |
| structure | {n} | |
| correctness | {n} | |
| runtime_safety | {n} | |
| direction | {n} | |
| other | {n} | 어디에도 안 맞은 것 |
```

> 리뷰 집계 스키마(`PeerReviewSchema`)는 깊은 실행 전용이다 — 그 `discoveryAxis` 가 이 집계를 담는다. GPT challenger 호출은 `gpt_peer_review_schema` 를 쓴다(축 집계 필드 없음). 기본은 **이 표가 그 자리를 대신한다** — 축 이름을 그대로 써야 경로 간 비교가 성립한다.
> ⛔ 0건인 축도 행을 지우지 않는다. **0이 관측인지 미탐색인지** 구별하려면 자리가 남아 있어야 한다.

---

## DiscoveryContract — 무엇을 찾는가

**보장**: 축이 **모든 경로에서 같은 이름으로** 집계된다 — 경로에 따라 이름이 바뀌거나 사라지지 않는다.

⛔ **`direction` 은 아직 배선되지 않았다.** 다섯 축 중 넷(`code_quality`·`structure`·`correctness`·`runtime_safety`)만 owner 가 있다. `direction` 은 집계 자리만 있고 발화 경로가 없으므로 **0 건이 "탐색했으나 없음"이 아니라 "탐색 안 함"** 이다. 리포트에 그렇게 표기한다 — 미탐색을 0 으로 읽으면 커버리지를 과대평가한다.

### 축 정의

| 축 | 무엇을 묻는가 | 기본 | 깊은 실행 |
|---|---|---|---|
| `code_quality` | 품질·dead code·성능 | Functional Decomposition · Modern API | review-quality |
| `structure` | 설계·레이어·확장성 | Architecture Decision + 구조 축 5개 | review-arch + `structuralContext` |
| `correctness` | 로직·요구사항·엣지 | Requirements Alignment | review-correctness |
| `runtime_safety` | 동시성·메모리·크래시 | Concurrency Safety (Level 1 상시) | review-quality 역방향 트리거 + review-correctness race 검사 |
| `direction` | 접근 방향 자체의 대안 | 조건부 — 대안이 명백할 때 | 조건부 |

⛔ **`runtime_safety` 는 새 축이 아니라 배선이다.** owner 가 이미 있다 — `agents/review-quality.md` 가 *"동시성 코드 포함 시 **또는 역방향 감지 트리거 활성 시**"* 로 Concurrency Safety 를 소유하고, `agents/review-correctness.md` 도 race 를 검사한다. 부족한 것은 **발화 조건과 입력의 배선**이지 축 자체가 아니다.

### 9 perspectives → 5축 매핑

⛔ `perspective` 를 이 축으로 **대체하지 않는다**. 소비 스키마가 9관점 어휘를 쓴다. 두 필드는 목적이 다르다 — `perspective` 는 어느 렌즈가 봤나, `discoveryAxis` 는 어떤 축의 발견인가.

| perspective | discoveryAxis |
|---|---|
| Architecture Decision · Extensibility · Over-Engineering | `structure` |
| Functional Decomposition · Modern API | `code_quality` |
| Dependency Impact · Refactoring Completeness | `code_quality` (구조 결정이면 `structure`) |
| Requirements Alignment | `correctness` |
| Concurrency Safety | `runtime_safety` |

한 발견이 여러 축에 걸치면 **1차 원인** 쪽을 고른다. 어디에도 안 맞으면 `other` — 억지로 맞추면 집계가 오염된다.

### 축이 실제로 배선됐는지 검사

각 축은 아래 6개가 **전부** 있어야 한다. 표가 채워졌는지만 보면 placeholder 도 통과한다.

`trigger`(무엇이 발화시키나) · `owner`(누가 보나) · `input`(무엇을 읽나) · `output`(어느 필드로 나오나) · `fallback`(owner 부재 시) · `fixture`(발화를 증명하는 회귀 자료)

⛔ **조건부 발화를 유지한다.** 축을 늘리면 오탐이 는다 — 내부 관측에서 한 축을 11곳에 적용해 9곳이 발화했으나 진짜 결함은 1곳이었다. Lead 에게 20건 넘게 도착하는 문제도 별도로 기록돼 있다.

## 근거 표

> ⛔ **canonical set** — 수집 항목의 정본 목록이다. 행 수가 아니라 **ID 집합**으로 대조한다. 행만 세면 빠진 항목 대신 중복이 들어가도 통과한다.

**evidence 10종**

| ID | 기본 | 깊은 실행 | 조건부 발화 |
|---|:---:|:---:|---|
| `requirements` | ✓ | ✓ | 상시 |
| `old-new-pairs` | ✓ | ✓ | 상시 |
| `base-behavior` | ✓ | ✓ | 상시 |
| `base-patterns` | ✓ | ✓ | — |
| `producer-consumer` | — | ✓ | — |
| `convention-samples` | — | ✓ | — |
| `caller-analysis` | ⊕ | ✓ | init·DI·초기화 경로 · class init · willSet/didSet 변경 |
| `semantic-mapping` | ⊕ | ✓ | 리팩토링·치환·마이그레이션 |
| `deletion-verification` | ⊕ | ✓ | 심볼·함수 제거 |
| `open-observations` | ⊕ | ✓ | Lead 미판정 관찰 — Gather 중 눈으로 보고 그 자리에서 판정하지 못한 이상 신호를 **인용 + 관측**으로만 적는다(F-105 · 절차 `modules/evidence-collection.md` §g). 깊은 실행은 렌즈 입력이라 없으면 skipped 에 `- open-observations: 미판정 관찰 없음` |

`✓` 상시 · `⊕` 조건부 · `—` 미수집

⛔ **이 표는 기계가 읽는다** — `scripts/check_evidence_slots.py` 가 머리 줄의 `ID` · `기본` · `깊은 실행` 열과 `✓` 표기를 파싱해 요구 슬롯을 정한다(`tier.txt` 2 이상 = 깊은 실행). 열 이름이나 표기를 바꾸면 그 검사기의 self-test(`table-basic`)가 먼저 깨진다.

⛔ **기본의 상시 4종은 축소 대상이 아니다.** 이미 최소다 — 여기서 더 줄이면 origin 판정 근거가 사라진다.

⭐ **조건부는 기본에도 열려 있다.** 조건부 관점인 Refactoring Completeness · Dependency Impact 는 위 `⊕` 3종을 입력으로 요구한다. **관점만 켜고 입력을 막으면 부분 분석이 된다.**

⛔ **신호가 애매하면 켠다.** 과수집은 시간을 쓰고 누락은 판정을 망친다 — 비용이 대칭이 아니다.

⛔ **스킵은 기록한다.** 무엇을 건너뛰었는지 리포트에 남기지 않으면 "수집했는데 없었다"와 "안 봤다"를 구별할 수 없다.

> evidence 수집 절차 본문: `modules/evidence-collection.md` 참조. 깊이별 요구는 이 표 한 곳에만 있다.

---

## 비용 · 소요 기록

실행마다 모드 · 소요는 `scripts/run_metrics.py` 행(start · end — `modules/mode-gate.md` § 기록)이 남기고, 토큰 · 비용은 `scripts/fz_telemetry_report.py` 가 트랜스크립트 usage × 단가로 집계한다. Lead 가 손으로 쓰는 비용 파일은 없다.

---

## 깊은 실행 절차

`modules/peer-review-workflow.md` 한 곳에 있다 — Workflow 호출과 반환 처리 · 병합 · DA · Deliver 전 검사. launch smoke 와 PR 테스트는 위 § 기본 절차의 '돌려 본다' 를 함께 쓴다.

---

## GPT Analyze 호출

> 정문 `scripts/gpt-call.sh <kind>` 호출 계약 · 역할 스킬 3-Tier 디스커버리: `modules/cross-validation.md` 참조. 모델·effort 는 호출에 적지 않는다 — 정본 `modules/gpt-strategy.md` § 모델·effort 선택.

GPT challenger 프롬프트에 필수 포함:
- Origin Classification(regression/pre-existing/improvement)
- Inheritance Chain(base class init/willSet 변경 시 subclass 검색)
- `schemas/gpt_peer_review_schema.json` 스키마 사용
- 판정받을 발견 목록(id 포함 — 기본은 Lead 분석 결과) — `challenges[]` 의 `target_issue_id` 대상이다. 발견이 0건이면 목록 파일에 `(없음 — Lead 발견 0건)` 한 줄을 쓴다(빈 파일은 채움 누락으로 보고 멈춘다 — 빈 `challenges` 가 조용히 통과하지 않게)

호출 — 기본과 깊은 실행의 challenger 공통 한 형태다(kind `peer-challenger` — 정문이 부르는 래퍼가 stdin 을 닫고 git repo 밖 실행 플래그를 붙인다 — 래퍼 직접 호출 금지):

```bash
# --cd WORK_DIR: GPT 작업 디렉터리를 diff · evidence 가 있는 WORK_DIR 로 둔다 — 현재 브랜치 ≠ PR head 인 레포 작업 트리를 기준으로 읽지 않게.
#   cwd 에 레포 규칙 파일이 없으므로 규칙 원문 색인을 evidence 파일에 넣는다. 크기: 기본 ~5K · 깊은 실행은 modules/gpt-strategy.md § Diff 크기 적응 전략
# Lead 가 **파일로** 쓴다: challenger-findings.md(발견 목록 — id 포함) · challenger-evidence.md(evidence · 규칙 원문 색인)
# ⛔ 셸 변수로 옮기지 않는다 — 3자 코드(Swift 의 $0 · 백틱)가 따옴표 대입이나 인용 없는 heredoc 안에서 확장된다. 아래처럼 $(cat) 로만 넣는다(치환 결과는 다시 확장되지 않는다)
for f in "${WORK_DIR}/challenger-findings.md" "${WORK_DIR}/challenger-evidence.md"; do
  [ -s "$f" ] || { echo "채움 누락: $f — 0건이면 '(없음 — Lead 발견 0건)' 한 줄" >&2; exit 2; }
done
# challenger 본문은 정문이 래퍼로 주입한다 — 찾지 못하면 kind 의 폴백 지시("아래 인라인 규칙 색인과 evidence 로 …")를 앞에 붙인다
cat > "${WORK_DIR}/gpt-challenger-prompt.txt" <<EOF
아래 PR 변경을 검증하라. 파일을 수정하지 마라(읽기 전용 분석).
- issues[]: evidence 로 독립 발견 — 각 이슈에 Origin Classification(regression/pre-existing/improvement). base class init/willSet 변경이면 subclass 를 찾는다(Inheritance Chain)
- challenges[]: 아래 발견 목록의 각 id 에 agree|challenge|supplement|reverse|abstain 판정과 근거(반박 못 했다고 agree 를 고르지 않는다)
발견 목록(id 포함):
$(cat "${WORK_DIR}/challenger-findings.md")
Evidence(인라인 — 규칙 원문 색인 포함):
$(cat "${WORK_DIR}/challenger-evidence.md")
EOF
"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" peer-challenger --cd "${WORK_DIR}" --out "${WORK_DIR}/gpt-challenger-result.json" \
  --prompt-file "${WORK_DIR}/gpt-challenger-prompt.txt"
```

결과: `${WORK_DIR}/gpt-challenger-result.json` — ⛔ exit 10~17 은 측정 실패다("이슈 0건" 아님). 선택 관련 실패(`CHOICE-UNREADABLE` · `CHOICE-SCRIPT-ERROR` · 모델·effort 거부 12)는 정본 `modules/gpt-strategy.md` § 모델·effort 선택, 강등은 `skills/fz-peer-review/SKILL.md` § 에러 대응 의 GPT 실패 규칙이다 · ⛔ exit 18(`GPT-OFF` — 사용자 선택 · CLI 없음)은 실패가 아니다 — GPT 칸 `[GPT 미사용 — 사유]` · 병합 `--gpt-unavailable` · 강등 · 감쇠 없음(`modules/gpt-strategy.md` § GPT 미사용).

⛔ GPT CLI 를 background 로 직접 부르면 stdin lock — 정문이 부르는 래퍼 `scripts/gpt-exec.sh` 가 `< /dev/null` 로 닫는다(CLI · 래퍼 직접 호출 금지).
