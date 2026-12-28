# 워크플로 호출 계약 — Workflow 를 부르고 실패를 되살리는 규칙

> 네이티브 Workflow 도구로 여러 에이전트를 돌릴 때의 준비 · 호출 · 반환 · 복구 규약이다. 스킬과 `workflows/*.js` 가 이 문서를 따른다.

네이티브 Workflow 도구(결정적 JS 스크립트가 에이전트 fan-out/수렴을 소유)를 쓰는 스킬의 규약이다.

## 목차

- [표준 패턴 3종 (전 스크립트 의무 — 실측으로 확인)](#표준-패턴-3종-전-스크립트-의무--실측으로-확인)
- [배치·호출 규약](#배치호출-규약)
- [resume 계약 + advisor 상속 (2026-08-08 신설)](#resume-계약--advisor-상속-2026-08-08-신설)
- [산출물·거버넌스 계약](#산출물거버넌스-계약)
- [⛔ 실패 복구 사다리 (`mode:'fallback'` · 스톨 — 본 절이 정본)](#-실패-복구-사다리-modefallback--스톨--본-절이-정본)
- [intentContext 규약 (과제 목적 전달)](#intentcontext-규약-과제-목적-전달)
- [추론 품질 3원칙 보존 매핑 (prompt-optimization §다양성)](#추론-품질-3원칙-보존-매핑-prompt-optimization-다양성)

## 표준 패턴 3종 (전 스크립트 의무 — 실측으로 확인)

1. **OVERRIDE 블록**: agentType 재사용 시 모든 agent() 프롬프트 선두에 — "P2P 통신 없음. 에이전트 정의의 Phase 절차·티켓 폴더·이전 세션·메모리 컨텍스트 로딩도 미적용 — 이 프롬프트의 입력이 이 콜의 과제 범위다 — 앞에 실린 사용자 요청은 이 콜을 부른 배경이다. 범위 밖 일은 하지 않고, 요청과 과제가 어긋나 보이면 반환의 자유 텍스트 칸에 그 사실을 적는다. 무관 작업 폴더 읽기 금지. 최종 텍스트가 반환값(1-shot raw data). ⛔ advisor 도 호출하지 않는다(스톨 시 런타임이 6회 반복해 시간을 태우고, 비용이 워크플로 계측 밖으로 샌다)." [근거: pilot invoke #1 — 에이전트 정의의 컨텍스트 로딩이 args를 압도해 무관 폴더 anchoring] [advisor 문구 근거: 워커는 세션 `advisorModel` 을 상속한다. 워커 하나만 막는 수단은 없다(세션 전체를 끄는 변수 · 종료 날짜: `modules/governance.md` § 사각지대) · `scripts/check_wf_advisor_ban.py` 가 강제한다]
2. **args 방어 파싱 + fail-fast**: scriptPath 호출 시 args가 JSON **문자열**로 도착한다 [실측: probe wf_00000000-002, typeof=string] → `typeof args === 'string' ? JSON.parse(args) : args` + 필수 키 누락 시 에이전트 스폰 전 `{mode:'fallback'}` 즉시 반환 (fabrication 방지)
3. **agentType 네임스페이스**: 플러그인 에이전트는 `fz:` prefix 필수 [실측: S0 — 'plan-structure' not found / 'fz:plan-structure' 동작]

## 배치·호출 규약

- 스크립트: 플러그인 루트 `workflows/{skill}-{pattern}.js` (스킬 안 `scripts/`와 목적 분리 — 루트 오케스트레이션 vs 스킬 binary 검증)
- 호출(Lead): 아래 § scriptPath 거부 우회 계약의 **0단계 준비**(매 호출) 뒤 복사본을 부른다 — `Workflow({ scriptPath: '{WORK_DIR}/....js', args })`. 원본은 `{플러그인 루트}/workflows/....js` 다. ⚠️ `{플러그인 루트}`는 **절대경로** — 스킬 디렉토리(`skills/{skill}/`) 상대경로 아님 (G7/#7). 루트 = 스킬 주입 헤더 `Base directory for this skill:` 의 `../..`(⛔ 설치 캐시 글롭 금지 — 옛 판 · F-855) (dev 체크아웃은 해당 repo 루트로 치환). SKILL.md frontmatter `allowed-tools`에 **Workflow 추가 의무** (fz 정책 — 누락 시 다른 허용 규칙이 없으면 Workflow 호출이 권한을 묻고, `-p` 실행 · `dontAsk` 모드에서는 거부된다). ⚠️ `allowed-tools` 는 공식 사양에서 선택 필드이고 도구를 막는 제한이 아니라 사전 승인이다 — 스킬을 부른 턴에만 유효하고 사용자가 다음 메시지를 보내면 풀린다. 다중 턴 파이프라인에서 승인 게이트(예: Phase 4)의 답을 받은 뒤 이어지는 단계는 이 사전 승인 밖이다
  - 공식 치환자 `${CLAUDE_PLUGIN_ROOT}` 는 플러그인 스킬 본문과 `allowed-tools` 의 Bash 규칙에서 바뀐다 [verified: https://code.claude.com/docs/en/skills 2026-12-23]. Read 로 여는 `modules/*.md` 안은 [미검증]
- ⛔ **반환 뒤 심볼 도구 점검** (Workflow 를 부르는 문서마다 한 줄 — 재발 방지 lint `audit-wiring` 이 센다 · 아래 공용 swarm 도 같다): `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --wf {runId 폴더명} --tools-md {WORK_DIR}/evidence/tools.md`(작업 폴더가 없으면 세션의 상태를 상태 기록 꼴 한 줄로 임시 파일에 적어 넘긴다 — `modules/symbol-tools-audit.md` § exit 2 일 때 볼 것). 탐색 팔 · 직접 호출 꼴과 끔 신호는 `modules/tool-status.md` § 워커 심볼 도구 — 낱말마다 할 일은 점검을 돌린 뒤 `modules/symbol-tools-audit.md`
- 대형 입력(diff 등)은 args가 아닌 **파일 경로 전달** — Lead가 파일 기록 후 경로+요약만 args로, 에이전트가 Read (args 직렬화 한계 미검증 regime 회피)
- ⛔ Lead 가 만든 워커 입력(항목 표 · 과제 문장)은 워커가 명세로 믿는다 — 항목마다 원문 위치(파일:줄)를 함께 싣고, 항목 문장은 그 Step 절 안에서만 뽑는다(`scripts/md_section.py` `section()` · 키워드 첫 일치는 같은 ID 를 먼저 언급한 앞 절을 고른다). 고정 단언이 있으면 보내기 전에 과제 문장과 대조한다(F-730). 과제에 덧붙이는 Lead 메모는 설계 메모를 요약하지 않고 설계 기록에 없는 사실만 적는다(경계는 설계 기록의 줄을 가리킨다 · F-670). 문서 값 · 외부 사실은 출처 표의 행을 열어 '행에서 가져오라' 로 쓴다(F-631). 뒤 조각의 과제문은 앞 조각이 착지한 뒤 쓰고, '하지 않는다' 범위 문장이 같은 경로의 다른 일까지 끄는지 본다(F-671). 자원은 이름 조건이 아니라 확인한 식별자(UDID · 절대 경로)로 넘긴다(F-709). 다시 묻는 리뷰 라운드의 '이미 내린 결정' 목록에는 앞 라운드 판정표의 낮춤 · 미룸 행을 전부 옮긴다(F-696). 셸을 쓰는 워커의 과제에는 셸 함정 줄(변수 뒤 글자는 `${…}` · 경로 변수는 따옴표 · 있을지 모르는 경로는 `find`)을 싣는다(F-745 ②)
  - ⛔ **비ASCII 본문은 손으로 이스케이프하지 않는다** — MCP 도구 파라미터는 UTF-8 문자열을 그대로 받는다. `\uXXXX` 수동 변환은 안전장치가 아니라 **오류원**이다: 5천 자 한국어를 이스케이프해 보낸 호출이 **200 성공 + 본문 11곳 손상**으로 끝난 실측이 있다. 짧은 본문에서는 재현되지 않아 길이가 늘수록 위험하다.
  - ⛔ 외부 시스템(JIRA·GitHub·Slack)에 비ASCII 본문을 기록한 직후 **반환 본문을 1회 스캔**한다. 이 층에는 빌드도 린트도 없어 *성공 응답이 정확한 산출물을 뜻하지 않는다* — 유일한 오라클이 반환값 확인이다. 파일로 먼저 쓴 뒤 그 내용을 보내는 경로가 있으면 그쪽이 안전하다.
- ⛔ 러너(run.sh)를 고치는 동안 그 러너가 든 배치는 멈추고 고친 뒤 다시 돈다 — bash 는 스크립트를 읽어 가며 실행해서 도는 러너를 고치면 거짓 문법 오류(rc 2)가 난다. 러너 실행기는 실행 중 바뀐 러너를 `UNRUN:` 으로 남긴다(F-948)
- ⛔ **반환 배열 최소 길이는 스크립트가 잰다**(F-146) — StructuredOutput 스키마는 항목 수를 재지 못해 출력 상한에 걸린 부분 제출(항목 3/19)이 통과한다. 요구 수를 아는 호출은 args 로 넘기고스크립트가 반환 직후 `length < 요구 수` 면 `{mode:'fallback', reason:'partial-submit: …'}` 로 돌려준다 — 받은 쪽은 분할(L1 — 판별 표 2행) 뒤 다시 부른다
- ⛔ **`schema` 는 설명을 뺀 4,096자 이하** — 2027-02-16 부터 auto mode 에서 넘으면 그 콜이 `null` 이 된다. 모순인 스키마는 시작 전에 실패하고, 다섯 번 시도해도 맞지 않으면 그 콜이 실패한다(횟수는 `MAX_STRUCTURED_OUTPUT_RETRIES`) [verified: https://code.claude.com/docs/en/workflows 2026-12-23]. 지금 최대는 2,626자다 [fz 실측 2026-12-23]
- agent() 호출 시 `opts.model` + `opts.effort` **모두 명시 의무** — model 을 생략하고 `agentType` 을 준 호출은 에이전트 정의 `model:` 로 돌고(fz 에서는 sonnet 으로 강등), `agentType` 도 없으면 세션 모델로 돈다(`guides/model-guide.md` § 서브에이전트 · 워크플로), effort 를 생략한 워커는 메인과 같은 모델일 때만 세션 값을 따른다 [verified: https://code.claude.com/docs/en/sub-agents 2026-12-23]. 전체 순서는 `modules/mode-gate.md` § effort. 특정 콜이 effort를 거부하면 그 콜만 effort 제거(model 유지) — 폴백 계약. 제거한 콜은 모델 기본 effort 로 돈다는 점을 결과 보고에 적는다. `scripts/lint-model-explicit.sh`가 model·effort 둘 다 기계 검증 — ⛔ **차단이 아니라 "요청 시 검출"이다.** `/fz-manage check`가 호출할 때만 돌고, 실제 차단은 훅 설치 시에만 성립한다(훅은 `settings.json` = 사용자 소관, `modules/governance.md` § Hook 최소 강제 권고)
- **effort 값 선택**: 현행 워크플로는 전 호출 `effort: EFFORT` — 값은 args.effort 로 받은 **Lead 세션 effort**(미지정 `'xhigh'` · 2026-10-19 사용자 결정 — `modules/mode-gate.md` § effort). 공식 기본값은 이와 다르다(`guides/llm-references.md` §1).
  - ⚠️ **Lead 를 Opus 5.6 · Sonnet 5.6 으로 바꾸면 `/effort` 로 다시 정한다** — 5.5 에 저장한 값은 넘어오지 않고 [verified: https://code.claude.com/docs/en/changelog 2026-12-23], 워커 전부가 Lead 값을 따른다
  - ⛔ **상수 일괄 교체 금지**: 이전 모델의 값은 옮기지 않고 다시 잰다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23] `experiment-log.md` §5.8 ⑥ 의 sweep 실험은 2026-12-24 에 중단됐다(재던 워크플로가 없어졌다). 그 절의 임계와 arm 은 새 실험을 등록할 때 참고로 읽는다. 세대가 바뀔 때 만드는 sweep 행과 남기는 자리는 `skills/fz/references/details.md` § 세대 교체 sweep 행이 정한다(①(frontmatter)은 대상이 아니다). 측정 주체는 `scripts/fz_wf_metrics.py`(stage별 wall·out_tok·thinking·advisor·so_retries) + `scripts/fz_telemetry_report.py --plan-segments`(Lead·GPT 층 분리)다. **워크로드별 sweep 후** 스테이지 성격(생산/판정/탐색)에 맞춰 차등 배정. 미측정 상태의 기본값 = **현행 유지**(2026-10-19 부터 워커 값은 Lead 세션 effort 이므로 이 규칙은 Lead 세션 effort 를 바꿀 때 적용된다).
  - ⚠️ **세션 레벨과 한 세트**: per-call `opts.effort` 를 바꿀 때는 `CLAUDE_CODE_EFFORT_LEVEL` 과 Lead 세션 값을 정하는 `modelSettings` 를 함께 본다. 사용자 설정의 최상위 `effortLevel` 은 현행 모델에서 무시된다 [verified: https://code.claude.com/docs/en/model-config 2026-12-23]. [실측 2026-10-19 1회: per-call `opts.effort` 가 세션 값을 이긴다 — Lead `xhigh` 세션에서 `'high'` 로 부른 워커 transcript effort 6/6 = `high`. env · frontmatter 대비는 미측정이다. 결정 순서의 정본은 `modules/mode-gate.md` § effort]
  - ⛔ **effort로 응답 길이를 줄이려 하지 말 것** — Opus 5에서 effort는 사고량을 조절할 뿐 가시 응답 길이를 신뢰성 있게 줄이지 못한다. 길이는 프롬프트로. [verified: 동 effort 문서]

### ⛔ scriptPath 거부 우회 계약 (도구 경로 게이트)

> 신설 정당화 (DELETE/MERGE-default): 위 배치·호출 규약 bullet 들은 *스크립트가 어디에 사는가*(플러그인 루트 절대경로)를 정한다 — 표기가 옳은데도 **도구가 그 경로 읽기를 거부하는** 경우는 다루지 않아 기존 bullet 흡수 불가.
> ⛔ **근본 해결이 아니다.** fz 가 고칠 수 있는 결함이 아니라 **도구별 경로 게이트**다 — 같은 경로를 `Bash`·`Read` 는 읽는다. 플러그인 루트가 세션 working directory 이거나 additional directory 면 애초에 발생하지 않는다. 아래는 그 조건이 아닐 때의 **세션 한정 우회**이며, 조건이 사라지면 이 블록도 함께 삭제한다.
> ⛔ **해소 오라클은 '직접 호출 거부 0' 이 아니다**(F-199 — 설정을 바꾸지 않기로 정했다): 이 블록의 해소 오라클은 **소비자 전부가 0단계 복사 + `cmp` 를 거치는가**다(`tests/fixtures/workflow-prep/copy-cmp/run.sh --cells sites`). 설정 파일에 경로가 있다는 사실은 대리 지표라 판정에 쓰지 않는다(F-376 — 설정을 넣은 뒤에도 직접 호출은 10/10 거부됐다). 설정으로 풀기로 하면 새 세션의 실호출 거부 0 을 잰 뒤에만 이 블록을 지운다.
> ℹ️ 공식이 적은 다른 길은 `/add-dir` · Read 허용 규칙과 플러그인 워크플로 이름 호출이다 [verified: https://code.claude.com/docs/en/workflows 2026-12-23]. [미검증: 거부 수와 args 전달을 재기 전에는 0단계를 바꾸지 않는다]

**0단계 — 준비** (⛔ 매 호출 · 거부를 기다리지 않는다). 플러그인 루트 직접 호출은 실사용 세션(대상 레포가 working directory)에서 매번 거부됐다 — 우회가 통한 3회는 1차 경로가 3회 틀렸다는 뜻이다. 그래서 소비자 전부(목록과 수의 정본은 `tests/fixtures/workflow-prep/copy-cmp/run.sh` 의 SITES)는 원본이 아니라 **준비한 복사본**을 부른다. ⛔ 띄우기 전 `python3 "{플러그인 루트}/scripts/agent_concurrency.py" --session "$CLAUDE_CODE_SESSION_ID" --add opus=<수> --add fable=<수> --add sonnet=<수>` 가 exit 0 이면 간다(1 = 끝난 뒤 다시 · L4 아님 · 2 = 통과 아님). 수는 **함께 도는 워커가 가장 많은 한 단계**의 구성이다 — 도구가 준 수를 모두 더하므로 다른 단계의 수를 섞으면 아무것도 돌지 않아도 막힌다(예: discover 깊은 실행 = `--add sonnet=4`). 0 인 모델은 뺀다 · 단계 구성을 모르면 `--add opus=3 --add fable=1` 만 준다. 아래 블록이 **exit 0** 일 때만 `Workflow({ scriptPath: '{WORK_DIR}/{파일}.js', args })` 를 부른다:

```bash
S=$(cd "{세션 디렉터리}" && pwd -P) && D=$(cd "{WORK_DIR}" && pwd -P) &&
  case "$D/" in "${S%/}"/*) ;; *) false ;; esac &&
  test "$(grep -c '^import\|require(' "{플러그인 루트}/workflows/{파일}.js")" = 0 &&
  M=$(grep -oE "['\`]fz:[a-z0-9-]+" "{플러그인 루트}/workflows/{파일}.js" | sort -u | while read -r a; do
        [ -f "{로드된 플러그인 루트}/agents/${a#*fz:}.md" ] || echo "${a#*fz:}"; done) &&
  { [ -z "$M" ] || { echo "agentType 미등록(로드된 플러그인 agents/ 에 없다): $M" >&2; false; }; } &&
  cp "{플러그인 루트}/workflows/{파일}.js" "$D/{파일}.js" &&
  cmp -s "{플러그인 루트}/workflows/{파일}.js" "$D/{파일}.js"
```

- **경로 판정** — `{세션 디렉터리}` 는 세션 working directory 또는 additional directory 중 `{WORK_DIR}` 를 품는 쪽이다. 두 경로를 `pwd -P` 로 편 **실제 경로**(realpath)로, **경로 세그먼트 경계**에서 비교한다(`"$D/"` 가 `"$S/"` 로 시작). ⛔ 문자열 접두사 비교 금지 — `/a/work-x` 는 `/a/work` 를 문자열 접두사로 갖지만 하위가 아니고(형제 접두사), `{WORK_DIR}` 가 범위 밖을 가리키는 symlink 면 실제 경로가 밖으로 나온다. 같은 판정의 코드 선례는 `scripts/gate_check.py` 의 `os.path.commonpath` 다.
- **self-contained 확인** — 아래 2단계의 식 그대로다. 무출력(경로 오류)은 `0` 이 아니라서 `test` 가 거짓이 된다.
- **agentType 등록 대조**(F-511) — 사본이 부르는 `fz:` agentType 마다 `{로드된 플러그인 루트}/agents/{이름}.md` 가 있어야 한다. `{로드된 플러그인 루트}` 는 지금 읽고 있는 SKILL.md 가 속한 플러그인의 루트다(스킬 Base directory 의 두 단계 위 — 에이전트 정의가 등록된 곳). 보통 `{플러그인 루트}` 와 같다. 다를 때가 문제다 — 개발 워크트리의 워크플로를 옛 설치본을 불러온 세션에서 부르면 새 agentType 의 렌즈는 시작도 못 하고 죽는데 워크플로는 partial 로 Stage 3 까지 돈다. 빠진 이름을 stderr 에 찍고 비0 → L4.
- ⛔ **agents 편집은 같은 세션에 반영되지 않는다**(F-228 · F-233) — `agents/*.md` 를 고친 효과는 CLI 를 다시 띄운 새 프로세스에서만 잰다. 같은 세션에서 렌즈 동작으로 편집 효과를 판정하면 미판정이다. `/clear` 는 새 세션이 아니다 — 같은 프로세스라 에이전트 정의를 다시 읽지 않는다. 공식은 `/reload-plugins`(경고가 나오면 `--force`)로 반영한다고 적는다 [verified: https://code.claude.com/docs/en/skills · https://code.claude.com/docs/en/prompt-caching 2026-12-23]. `--plugin-dir` 로 읽은 fz 에서는 [미검증]이라 판정은 새 프로세스에서 한다.
- **cp 덮어쓰기 · 종료 코드** — 매 호출 원본을 **같은 basename** 으로 `{WORK_DIR}` 루트에 덮어쓴다. stale 복사본이 남지 않고, 텔레메트리(`scripts/fz_telemetry_report.py` 의 `norm_wf_name`)가 basename 으로 워크플로를 센다. `&&` 사슬이라 `cp` 가 비0 이면 뒤가 돌지 않는다.
- **`cmp -s`** — 호출 직전 원본과 복사본이 바이트 단위로 같아야 한다. 같지 않으면 부르지 않는다.
- ⛔ **비0 이면 어느 단계든 복사본을 부르지 않는다 — L4**(사용자 에스컬레이션). 원본 경로 직접 호출로 되돌리거나 Lead 단독으로 바꾸지 않는다 — 스크립트가 시작조차 안 한 실패라 사다리 L1~L3 도 아니다.
- 이 블록은 `tests/fixtures/workflow-prep/copy-cmp/run.sh` 가 셀(없음 · stale · 정상 · 형제 접두사 · symlink · import · agentType 미등록 · 실워크플로 · cp 실패)로 실행하고, `--cells sites` 가 소비자 전부(목록과 수의 정본은 `tests/fixtures/workflow-prep/copy-cmp/run.sh` 의 SITES)의 준비 줄을 실제로 돌린다. ⛔ 블록이나 소비자 준비 줄을 고치면 그 fixture 를 함께 돈다.

준비(0단계) 없이 원본 경로를 부르면 `Workflow` 호출이 스크립트를 실행하지 못하고 이렇게 거부될 수 있다:

```
scriptPath must be a script path this tool returned, or a file you can already read
  (the working directory or a directory you have added): {플러그인 루트}/workflows/peer-review.js
```

> 콜론 뒤에는 실제 절대경로가 온다 — 여기서는 이식성 때문에 치환했다(스킬 작성 가이드의 이식성 절).

⛔ **이 거부는 `mode:'fallback'` 이 아니다.** 스크립트가 시작조차 못 한 상태라 **반환에 `mode` 필드 자체가 없다**(에이전트 0 · 산출 0). `fallback` 으로 읽어 Lead 단독으로 바꾸면 멀티에이전트 경로가 조용히 사라진다 — 아래 실패 복구 사다리 L1~L4 어디에도 해당하지 않는다.

**우회 4단계** (⛔ 순서 고정 — 2를 건너뛰면 의존이 끊긴 복사본을 실행한다 · ⛔ 거부된 경로가 이미 0단계의 `{WORK_DIR}` 복사본이면 1~4 를 반복하지 않고 L4(사용자 에스컬레이션) — 같은 복사를 다시 해도 같은 게이트에 걸린다):

1. **판별** — 에러가 `scriptPath must be a script path this tool returned, or a file you can already read` 로 시작하면 이 케이스다. 표기 문제가 아니므로 경로 표기를 고쳐 쓰는 것으로는 통과하지 않는다.
2. **self-contained 확인** — `grep -c '^import\|require(' {플러그인 루트}/workflows/{파일}.js` 가 `0` 이어야 복사가 안전하다. ⛔ 이 식이 보는 것은 **모듈 import 부재 하나**다 — `__dirname` 기준 경로·상대 파일 읽기는 걸리지 않으니 눈으로 함께 본다. ⛔ 무출력은 `0` 이 아니라 경로 오류(측정 실패)다. 0 이 아니거나 상대 접근이 보이면 **복사하지 말고** L4(사용자 에스컬레이션)로 간다.
3. **검증 후 복사** — 먼저 목적지를 본다: 0단계의 **경로 판정**이다 — `{WORK_DIR}` 의 실제 경로가 세션 working directory(또는 additional directory)의 실제 경로 **안**(경로 세그먼트 경계)에 있어야 한다. 위 거부 메시지가 읽을 수 있다고 말하는 범위가 그 둘뿐이다. ⛔ 문자열 접두사로 비교하지 않는다(형제 접두사 · 범위 밖 symlink). ⛔ 둘 중 하나라도 확정하지 못하면 **'하위 아님' 으로 처리한다** — 미확정을 '하위' 로 읽으면 어차피 거부될 복사를 그대로 진행한다(측정 실패는 통과가 아니다). `/tmp/fz-peer-review/` 같은 폴백 WORK_DIR [실측: `skills/fz-peer-review/SKILL.md` § Step: Gather "쓰기 불가 시 `/tmp/fz-peer-review/` 폴백"]은 그 밖이라 **복사본도 같은 게이트에 걸린다** — 복사하지 말고 L4(사용자 에스컬레이션)로 간다. 판정을 통과했을 때만 0단계 블록의 `cp` → `cmp -s` 로 `{WORK_DIR}/{파일}.js` 를 만든다 — 그 목적지라야 도구가 읽는다. ⛔ **목적지는 `{WORK_DIR}` 루트다 — 하위 디렉터리를 만들지 않는다.** `cp` 는 부모 디렉터리를 만들지 못하는데 아래 권한 bullet 이 요구하는 것은 `Bash(grep *)`·`Bash(cp *)`·`Bash(cmp *)` 뿐이라 `mkdir` 을 가정할 수 없다 — 없는 하위 경로로 복사하면 4단계 재시도 **전에** `No such file or directory` 로 죽는다. 평탄화의 이름 충돌 위험은 워크플로 스크립트명이 고유해 낮다.
4. **재시도** — `Workflow({ scriptPath: '{WORK_DIR}/{파일}.js', args })`. 복사본이 원본과 같으면 resume·캐시도 그대로 동작한다.

[실측: 2026-09-03 세션 — 플러그인 루트 경로는 거부되고 `{WORK_DIR}/code/` 아래의 복사본 경로는 **6 invoke 전부 성공**(agent 17 · error 0 · resume 정상)] ⛔ 그 경로의 `code/` 는 복사 **이전에 이미 존재했다** — `cp` 가 부모를 만든 증거가 아니다. 계약이 `{WORK_DIR}` 루트를 쓰는 이유다.

- ⛔ **복사본은 산출물이 아니다** — 원본이 바뀌면 stale 이 된다. WORK_DIR 밖으로 옮기거나 커밋하지 않는다. 0단계가 매 호출 덮어쓰고 `cmp -s` 로 확인하므로 원본을 고쳐도 다음 호출은 새 본을 부른다.
- ⛔ **소비자 SKILL.md `allowed-tools` 에 사전 승인이 없으면 0단계와 2·3 단계가 권한을 묻고, `-p` 실행 · `dontAsk` 모드에서는 거부된다** — `allowed-tools` 에 `Bash(grep *)`·`Bash(cp *)`·`Bash(cmp *)` 를 둔다(`cmp` 는 `schemas/tool-inventory.json` 에도 선언한다). 위 배치·호출 규약의 `Workflow` 추가 의무와 같은 계약이며, 없으면 준비는 정확히 그것이 필요한 상황에서 권한 질문에 멈추거나 거부된다. 경로 판정의 `cd`·`pwd -P` 는 셸 내장이다 [미검증: 권한 규칙이 명령 치환 안의 내장을 따로 묻는지 — 실세션 관측 전]. [실측: 2026-09-03 — `Workflow` 를 가진 소비자 9곳 전부에 두 권한이 0이었다]

### 공용 읽기 전용 swarm — `workflows/swarm.js` (정본 호출 사이트)

> 신설 정당화 (DELETE/MERGE-default): 소비자 SKILL.md 2곳(fz-peer-review Will Not · fz-modernize Phase 2 절차 3)은 한 줄 포인터만 둔다 — 준비 줄과 호출 줄을 둘에 베끼면 한 곳만 고쳐진다. 실행할 줄은 여기 한 곳에 두고 `tests/fixtures/workflow-prep/copy-cmp/run.sh --cells sites` 가 이 사이트를 두 소비자의 권한과 함께 돌린다.

- **언제 (선택)**: 서로 독립인 조각(발견 · 주장 · stale 항목 · diff 조각)을 조각마다 **한 SHA 의 고정 트리**만 읽어 판정할 수 있을 때. 조각 = `{ id, brief, sha, method }` — `sha` 는 브리프가 **주는** 입력이고 워커는 그것을 결과에 기록한다(워커는 git 을 돌리지 않는다). 기록이 빠진 결과는 스크립트가 버리고 그 조각을 한 번만 다시 띄운다
- ⛔ **순서 — 주 Workflow(peer-review 등)가 반환한 뒤에 띄운다.** opus 동시 ≤3 은 세션 전역이다(정본 `guides/model-guide.md` §5) — swarm 의 concurrency 상한 3 은 swarm 안만 막는다. 다른 Workflow 가 도는 동안 띄우면 합이 상한을 넘는다

1. **준비** (위 0단계 — 매 호출 · 경로 판정과 self-contained 확인 포함): `cp {플러그인 루트}/workflows/swarm.js {WORK_DIR}/swarm.js && cmp -s {플러그인 루트}/workflows/swarm.js {WORK_DIR}/swarm.js` 가 exit 0 일 때만 이어간다 — 비0 이면 L4(⛔ 원본 직접 호출·Lead 단독 아님)
2. **고정 트리**: `python3 {플러그인 루트}/scripts/git_prep.py tree --repo {GIT_ROOT} --sha {sha} --into {WORK_DIR}` 가 exit 0 이고 경로 한 줄을 낼 때만 이어간다(래퍼가 git archive · tar 의 종료 코드를 둘 다 본다 — 셸 파이프의 종료 코드는 tar 의 것이라 git 실패를 가린다 · `{sha}` 는 16진 SHA 이고 리비전 식은 exit 10 · `{GIT_ROOT}` 는 `git rev-parse --show-toplevel` 의 절대 경로 — 공유 유틸의 상대 값도 exit 10). args `tree` = 그 경로(`{WORK_DIR}/swarm-tree-{sha}`) — 한 번 부를 때 SHA 하나, SHA 가 여럿이면 트리마다 따로 부른다. 권한: 소비자 `allowed-tools` 의 `Bash(python3 */scripts/*)`(무제한 `Bash` 면 그것) · `tar` 는 `schemas/tool-inventory.json` 에 선언돼 있다
3. **호출**: `Workflow({ scriptPath: '{WORK_DIR}/swarm.js', args: { fragments, tree, effort } })` — `effort` = Lead 세션 effort(lead-effort · null 이면 넣지 않는다 — `modules/mode-gate.md` § effort). 선택 인자 `maxFragments`(기본 12) · `maxAgents`(기본 = 상한 2 × 돌릴 조각) · `concurrency`(기본 = 상한 3) · `agentType`(스크립트 `READ_ONLY_AGENTS` 안만 — 기본 `fz:review-correctness`)
4. **반환**: `table` = 입력 조각마다 정확히 1행(`PASS` · `ISSUES` · `BLOCKED` — BLOCKED `reason` 은 budget · no-sha-method · worker-null · bad-status · worker-blocked). `mode:'fallback'` 이면 아래 § 실패 복구 사다리의 판별 표 — ⛔ Lead 단독 직행 아님 · 반환 뒤 심볼 도구 점검은 위 배치·호출 규약의 줄 그대로다(기본 워커 `fz:review-correctness` 는 심볼 도구를 가진다)

## resume 계약 + advisor 상속 (2026-08-08 신설)

> 신설 정당화 (DELETE/MERGE-default): 이 문서는 배치·호출·model/effort·산출물·intentContext를 이미 소유하나 **중단 후 재개**와 **워커가 상속하는 세션 설정**을 다루지 않았다 — 기존 하위절 흡수 불가. 둘 다 실측으로 확인된 계약만 수록.

**resume** [verified: code.claude.com/docs/en/workflows]
- `Workflow({ scriptPath, resumeFromRunId })` — 끝난 에이전트는 **저장된 결과를 돌려준다**. 이전 실행과 프롬프트가 다른 첫 에이전트(스크립트를 고쳤거나 앞 에이전트가 다른 결과를 돌려준 경우)부터 다시 돌고, 그 뒤 에이전트도 끝났던 것까지 모두 다시 돈다 — *"The first agent whose prompt differs from the previous run … runs again, and so does every agent after it, even ones that completed."*
- **사용량 한도**: 사용량 과금 없는 구독의 대화형 터미널(2.1.271+)과 데스크톱 로컬 세션(2.1.319+)은 멈췄다가 한도가 풀리면 스스로 이어진다. `claude -p` · SDK · 백그라운드 · Remote Control · 팀원 세션, `autoContinueAtUsageLimit` 꺼짐, 24시간 안에 풀리지 않는 한도, 이미 두 번 기다린 실행은 그 에이전트가 **실패한다**(`parallel()` · `pipeline()` 안이면 `null`, 직접 `await` 면 run 이 끝나는데 fz 는 null 로 접는다)
  - 실패했으면 한도가 풀린 뒤 재개한다(2.1.318 미만은 끝난 에이전트까지 다시 돌린다). 실패한 에이전트와, 그보다 **뒤에 시작한 에이전트는 끝났어도** 다시 돌 수 있다
- **경계**: Claude Code 를 종료했으면 셸에서 `claude --resume` 으로 세션을 되살린 뒤 워크플로를 다시 띄우라고 요청한다. `--resume` 없이 연 새 세션에는 다시 띄울 이전 실행이 없어 워크플로를 처음부터 시작한다 → 세션을 되살릴 수 없으면 티켓 폴더 아티팩트로 복원한다.
  - ⛔ **백그라운드로 넘긴 세션에서는 fz 실행을 재개할 수 없다** — `{WORK_DIR}` 사본처럼 `~/.claude/projects/` 밖의 스크립트는 다시 띄우지 못한다. `nothing to resume` 이면 새로 실행한다 [verified: https://code.claude.com/docs/en/workflows 2026-12-23 — 위 두 줄도 · 2.1.318 은 changelog]
- **진단**: `<transcriptDir>/journal.jsonl`이 agent별 **실제 반환값**을 1줄씩 기록한다. ⛔ 빈 결과·이상 결과 원인 규명 시 **추측 금지, journal 먼저 Read**.
- ⛔ 스크립트 결정성 요구와 한 세트다 — `Date.now()`/`Math.random()`/무인자 `new Date()`는 **throw**된다(resume을 깨뜨리므로).

**세션 설정 상속** [verified: 프로브 `wf_00000000-001`, 2026-08-08]
- ⛔ **워커는 세션 `advisorModel`을 상속한다.** 1-agent 프로브(`model:'opus'`)가 advisor를 실제 호출해 응답을 받았다 — `{"advisor_tool_available":true,"call_succeeded":true}`. 즉 fz의 opus 워커 전부가 advisor를 호출할 수 있다.
  - **비용 계측**: advisor 지출은 `usage.iterations[]` 로만 보이고 `opus 동시 ≤3` 은 이것을 묶지 못한다(`modules/governance.md` § 사각지대)
    - 공식 문서상 advisor 호출은 advisor 모델 단가로 과금되는 별도 하위 추론이고 `usage.iterations[]` 의 `type: "advisor_message"` 항목으로 보고된다(top-level `usage` 에는 합산되지 않는다) — "Advisor calls run as a separate sub-inference billed at the advisor model's rates. Usage is reported in the `usage.iterations[]` array" [verified: https://platform.claude.com/docs/en/agents-and-tools/tool-use/advisor-tool]. 단 fz 트랜스크립트에는 `iterations` 가 없는 세션이 있어 그것으로 세면 과소 집계된다 — `scripts/fz_wf_metrics.py` 는 호출 수를 `advisor_tool_result`·`server_tool_use`(name=advisor) 블록으로 센다(그 스크립트의 측정 규약).
  - ⛔ **ad-hoc 프로브 작성 시 advisor 호출을 유도하는 지시를 넣지 말 것** — 계측되지 않는 지출이 된다(도구 가용성 실증 같은 명시적 목적 제외).
  - ⛔ **워커로 무엇을 잴 때는 워커가 받은 첫 레코드를 읽는다** — 하네스가 이 세션의 사용자 요청을 `[Workflow harness — user request]` 로 워커에게 그대로 전달한다. 그 글이 재는 대상을 말하면 그 워커는 대조군이 아니다. `fz_wf_metrics.py --wf` 상세가 워커마다 `전달 요청:` 앞부분을 찍는다 (F-660)
- ⛔ **워커 모델이 예상과 다르면 1순위로 `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` 를 확인한다**(`CLAUDE_CODE_WORKFLOW_SUBAGENT_MODEL` 은 현행 공식 문서에 없다) — 결정 순서는 `guides/model-guide.md` § 서브에이전트 · 워크플로가 정본이다. FORCE 가 있으면 정의에 `inherit` 를 적어도 풀리지 않는다. 두 변수는 `scripts/lint-model-explicit.sh` 가 경고한다.

## 산출물·거버넌스 계약

- 반환: `{ mode: 'workflow'|'fallback', ..., metrics: { agentCalls, nullCount, fallbackCount, 완주지표 } }` — 완주지표는 구조에 맞는 명칭(`roundsCompleted` 라운드형 / `stagesCompleted` 스테이지형 = **완전 완주 stage 수**), experiment-log §5.7 해당 스킬 칼럼명과 일치 의무 — ⛔ `mode='fallback'` 이면 **아래 § 실패 복구 사다리의 판별 표로 분기**한다(Lead 단독 직행 아님 — `fallback` 하나에 분할 요구·입력 오류·실행 실패가 함께 담긴다). wall-clock은 Lead 측정 (스크립트 내 시각 API 불가)
  - ⛔ `nullCount` 는 **잔존 null** 이다 — 성공한 재시도는 앞 시도의 null 을 세지 않고(재시도도 실패하면 1), `agentCalls` 는 실제 호출 수다(재시도 래퍼 peer-review · swarm 공통)
- 거버넌스: 동시 실행 ≤4 chunk (governance.md "5개+ 동시 차단" 정합) / **opus 동시 ≤3** (워커 기준 — Lead는 fable, fan-out은 sonnet. **정본 = `guides/model-guide.md` §5** — ⛔ 여기서 값을 재정의하지 않는다) · fable 동시 1 (Lead 제외) · 런타임 상한은 따로다 — 기본 동시 16(`CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS`) · 한 호출 4,096항목 · 실행당 1,000콜, 25개나 150만 토큰을 넘으면 경고만 [verified: https://code.claude.com/docs/en/workflows 2026-12-23] / budget 가드는 prose 금지·코드 배선 (`budget.total && budget.remaining() < ...`) — **가변 fan-out 스크립트 의무**, 고정-call 스크립트는 '해당 없음' 헤더 명시로 갈음
- 해석 작업(병합·동일성 판정)은 **agent 언어 지시**, binary 규칙(등급 부여·집계)은 **스크립트 코드** — 이 기준을 단계별로 적용
- 검증 oracle: `node scripts/check_wf_syntax.js --root {플러그인 루트}`(AsyncFunction 컴파일 + `export const meta` 첫 문장 + agentType 리터럴의 이름 규칙(`[a-z0-9-]+`)과 `agents/<이름>.md` 실재 — health-check 가 같은 검사를 돈다. ⛔ 직접 `node --check` 는 판별력 0 이고, 함수로 감싼 파싱은 본문이 `})` 로 탈출하면 통과할 수 있어 판정에 쓰지 않는다) + **실 invoke ≥1**

## ⛔ 실패 복구 사다리 (`mode:'fallback'` · 스톨 — **본 절이 정본**)

> 근거: 실측상 실패 2회가 두 번 다 아래 사다리로 복구됐다(`experiment-log.md` §5.7 fz-code #1 · fz-review #8).

### ⛔ 먼저 상태를 판별한다 — 7종 (2026-09-18 · degraded 행 2026-09-27)

> 판별은 처방을 새로 만들지 않는다 — 상태를 가른 뒤 기존 L1~L4 로 보낸다. `fallback` 을 'Lead 단독으로 하라' 로 읽지 않는다.

| # | 상태 | 판별 근거 (반환·에러의 관측 가능한 형태) | 처방 |
|---|---|---|:--:|
| 1 | **scriptPath 거부** | 에러가 `scriptPath must be a script path this tool returned…` 로 시작 · ⛔ **반환에 `mode` 필드 자체가 없다**(스크립트 미실행 · 에이전트 0 · 산출 0) | § scriptPath 거부 우회 계약 — **사다리 아님** |
| 2 | **분할 요구** | `mode:'split_required'` · 또는 `mode:'fallback'` + `splitSuggested:true` · 또는 `mode:'fallback'` + `reason` 이 `partial-submit:` 로 시작(출력 상한에 걸린 부분 제출) | **L1** |
| 3 | **입력 오류** | `mode:'fallback'` + args 파싱 실패·필수 키 누락 (설계된 fail-fast) | **L2** |
| 4 | **일시 장애** | 스테이지 스톨(`agent stalled` · `agent lost its reply` · `agent abandoned` 로 시작하는 오류 — 다섯 번 재시작한 뒤다) · 세션/rate limit · 타임아웃. 멈춘 시도가 바꾼 파일은 남는다 [verified: https://code.claude.com/docs/en/workflows 2026-12-23] | **L3** |
| 5 | **스폰 실패** · 예외 없이 `null` 을 돌려준 콜 | agent 스폰 예외, 또는 예외 없이 `null` 을 돌려준 콜 — 워크플로는 던진 콜을 null 워커로 접는다: run 이 reject 하지 않고, 반환은 **같은 콜이 null 을 돌려준 때와 같다**(그래서 둘은 이 행 하나다). 꼴은 병렬 아래냐 직접 호출이냐가 아니라 그 콜 없이 진행하느냐로 갈린다 — 없으면 못 가는 콜이면 `mode:'fallback'`(`reason` 이 `args invalid` 로 시작하지 않고 `null` 이 든다, 예: `'merge null'` · `'stage1 both null'` · 함께 온 `splitSuggested:true` 는 2행), 아니면 `mode:'workflow'` 에 `metrics.nullCount` ≥ 1 · 완주 수 미달(직접 호출도 그렇다 · 6행 신호가 함께 나올 수 있다). `metrics.agentCalls` 는 콜을 내기 전에 세므로 실패한 콜도 들어 있다. ⛔ 반환만으로는 null 워커와 가를 수 없다 — 가르는 것은 로그다: 던진 콜은 `WARN <label> 실패 — <사유>` 와 `WARN <label> null` 을, 예외 없는 null 은 `WARN <label> null` 만 남긴다(재시도로 회복한 콜은 이 줄들만 남고 `nullCount` 에서 빠진다) | **L3** 우선(일시 장애 의심) → 미해소 시 **L4**. 사유가 스키마 크기 · 모순이면 스크립트부터 고친다 |
| 6 | **렌즈 결손 (degraded)** | `mode:'workflow'` 인데 렌즈가 빠졌다 — 반환 형태가 정상이라 놓치기 쉽다. 알리는 필드는 워크플로마다 다르다(`metrics.nullCount` ≥ 1 · 완주 수 미달 · 로그의 `WARN <label> null`) — 부르는 스킬의 반환 처리 절차가 그 필드를 이름으로 읽는다 | ⛔ **완주로 세지 않는다.** **L3** 1회(죽은 렌즈의 null 이 캐시로 재생되면 즉시 같은 결과 — 비용이 거의 없다) → 여전히 degraded 면 **L4**(선택지: 새 invoke 재실행 — 워크플로 1회 전체 비용 · 범위 축소 · 중단) |
| 7 | **알 수 없는 반환** | 위 여섯 중 어느 판별에도 걸리지 않음 (`mode` 값이 예상 밖이거나 metrics 부재) | **L4 직행** — ⛔ 판정 불가를 추측으로 메우지 않는다 |

⛔ **일곱 중 어느 것도 Lead 단독 직행이 아니다.** 깊은 실행을 Lead 혼자 하는 것으로 바꾸는 일은 **L4 에서 사용자 승인 후에만**
성립한다. 소비자 문서가 이 표와 다르게 적으면 **이 표가 이긴다**.

| 단계 | 조건 | 행동 | 실측 선례 |
|:--:|---|---|---|
| **L1** | `mode:'split_required'` 또는 `mode:'fallback'`+`splitSuggested:true` · `mode:'fallback'`+`reason:'partial-submit: …'` | **Step 분할 후 재invoke** (과대 changeset scaffold collapse 방어 — H5) | — |
| **L2** | `mode:'fallback'` + 입력 오류 (args 파싱·필수 키 누락) | **입력 수정 후 재invoke.** ⛔ 워크플로 실패가 아니라 **설계된 fail-fast**다 | §5.7 fz-code #1 (2026-07-10, args 유니코드 이스케이프 깨짐 → 수정 후 회복) |
| **L3** | 스테이지 스톨·일시 장애(세션/rate limit) | **`resume` 우선** — `Workflow({ scriptPath, resumeFromRunId })`. 무엇이 다시 도는지 · 사용량 한도 · `nothing to resume` 은 § resume 계약에 있다. 되풀이되면 `stalled` 는 `CLAUDE_ASYNC_AGENT_STALL_TIMEOUT_MS`, `lost its reply` 는 `CLAUDE_STREAM_IDLE_TIMEOUT_MS` 를 늘린다. CC 를 종료했으면 `claude --resume` 으로 세션을 되살린 뒤 재개한다 | §5.7 fz-review #8 (2026-07-20, 초회 7287s 스톨 → resume 부분 재시도 성공) |
| **L4** | L1~L3 미해소 | **사용자 에스컬레이션** — 선택지(재시도/범위축소/중단) 제시. ⛔ **Lead 단독으로 바꾸는 것은 사용자 승인 후에만** | — |

- ⛔ **호출 자체가 거부된 경우는 이 사다리가 아니다** — 반환에 `mode` 가 없다(스크립트 미실행). § scriptPath 거부 우회 계약으로 간다. `mode:'fallback'` 으로 읽어 Lead 단독으로 바꾸는 것이 정확히 막으려는 실패다
- ⛔ **세션이 끝났으면 셸에서 `claude --resume` 으로 세션을 되살린 뒤 L3 를 시도한다** — 되살릴 수 없을 때만 티켓 폴더 아티팩트로 복원한다(`--resume` 없이 연 새 세션은 워크플로를 처음부터 시작한다)
- ⛔ **재시도는 `buildFeedback` 등을 args에 넣어 캐시 키를 바꾼다** (resume 비의존 경로)
- ⛔ **진단은 추측 금지** — `<transcriptDir>/journal.jsonl`이 agent별 실제 반환값을 기록한다. 빈 결과·이상 결과는 journal을 먼저 Read
- ⛔ **L3 의 처방 보강 — 트랜스크립트 회수**(F-732 · 새 단계가 아니다): `resume` 이 같은 실패로 돌아오거나 세션을 되살릴 수 없으면 L4 전에 `python3 "${FZ_PLUGIN_ROOT}/scripts/wf_recover.py" <wf_* 폴더>` 로 journal 에 반환이 없는 워커의 마지막 StructuredOutput 입력을 회수한다. 회수분은 반환이 아니다 — Lead 가 스키마 · 근거를 다시 대조한 뒤에만 쓰고, 무엇을 회수했는지 보고에 적는다
- 폴백 실행 절차는 위 사다리뿐이다

## intentContext 규약 (과제 목적 전달)

워커 프롬프트/args에 과제 목적 3요소를 전달하는 것을 권장한다 — 목적을 알면 워커가 관련 정보를 스스로 연결하고 의도를 오추론하지 않는다 (공식 Fable 5 Intent context: "Give the reason, not only the request" — 이 문장은 Fable 5(Legacy) 페이지에만 있다 [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5#give-the-reason-not-only-the-request]. 전 모델 공통 근거는 best-practices 페이지의 같은 취지 문장이다: "Providing context or motivation behind your instructions, such as explaining to Claude why such behavior is important, can give Claude more information about your goals and help it deliver more targeted responses." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices#add-context-to-improve-performance]).

- **3요소**: (1) larger task — 지금 과제가 속한 상위 작업 · (2) 누구를 위한 것 — 수요자 · (3) 산출물이 가능하게 하는 것 — 이 산출물로 다음에 무엇을 하는가
- **구현 선례**: peer-review는 `intentContext`를 **필수 args**로 받아(누락 시 fail-fast `mode:'fallback'`) TARGET 문자열에 주입한다. 선택 args 로 받는 스크립트는 값이 있을 때만 붙인다
- **OVERRIDE 오염 방어와의 관계**: intentContext는 **프롬프트 내부에 포함되는 정보**이지 외부 컨텍스트 pull이 아니다. OVERRIDE 블록(§ 표준 패턴 3종 1)이 금지하는 것은 에이전트 정의의 티켓 폴더·이전 세션·메모리 자동 로딩이며, Lead가 args로 명시 전달한 목적은 이에 해당하지 않는다 — 오염원이 아니라 과제 정의의 일부

## 추론 품질 3원칙 보존 매핑 (prompt-optimization §다양성)

| 원칙 | Workflow 보존 |
|------|--------------|
| Round 1 독립성 | 초기 생성 호출에 피어 데이터 미주입 (구조적 보장) |
| Task Brief 5요소 | [역할][문제/컨텍스트][목표] + schema(=Deliverable) + OVERRIDE(=Constraints) |
| 합의/불합의 명시 | schema 필드로 표현 (예: mutability/severity + evidence) |
