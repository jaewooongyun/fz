# 선택 도구 상태 — 알리는 형식

> 적용: frontmatter 의 allowed-tools 에 선택 도구(Serena · context7 · sequential-thinking)가 있는 스킬 — 첫 단계에 알린다. `## 워커 심볼 도구` 절은 워크플로를 부르거나 에이전트를 직접 띄우는 스킬 — 띄우기 전과 반환 뒤에 따른다.

- 스킬 본문은 도구 이름 대신 하는 일의 이름(심볼 조회 · 참조 조회 · 문서 조회 · 단계 분해 등)으로 적는다. 그 일을 어느 도구로 하는지 모르거나 도구가 없으면 `modules/tool-roles.md` 표를 보고 거기 적힌 차례로 대신한다
- 꼬리: ` · context7 목록✓|목록✗ · sc 목록✓|목록✗ · seq 목록✓|목록✗ · 스택 스킬 <이름, …>|없음` — 앞의 셋은 fz 가 이름으로 아는 고정 도구다. context7 · sc 에 ✗ 가 있으면 ` — 빠지는 단계: <그 도구로 하던 단계>` 를 붙인다(✓ 뿐이면 붙이지 않는다 · seq ✗ 는 표로 대신해 넣지 않는다 · `스택 스킬 없음` 은 ✗ 가 아니다). 어느 것이 없어도 막지 않는다
- 이 스킬이 부르지 않는 도구나 대체 경로로 도는 도구가 ✗ 이면 빠지는 단계 자리에 그 사실을 적는다: ` — 빠지는 단계: 없음 — <사유>` 또는 ` — 빠지는 단계: → <대체 경로>`. 일부만 부르지 않으면 단계 뒤에(빠지는 단계가 없으면 그것만) 그 칸(serena · context7 · sc · seq)마다 적는다: ` — 빠지는 단계: 라이브러리 문서 조회 · sc 안 씀 · seq 안 씀`. 그렇게 적은 도구는 설치를 알리지 않는다
- `목록✓` = Lead 의 도구 목록에 그 이름이 있다 — context7 은 MCP 도구, sc 는 `sc:sc-explain` · `sc:sc-research` 스킬이다. 연결됐다는 뜻이 아니다. 목록만 보고 적는다(확인용 호출 없음). 부르다가 한도 · 인증 오류가 나면 그 줄에 ` — 대체: <실제로 쓴 문서 경로>` 를 붙인다(대체하는 차례는 `modules/tool-roles.md` 의 문서 조회 줄 · F-1177)
- seq = sequential-thinking MCP 도구 — ✗ 이면 그 분해를 표로 쓴다(칸: 무엇을 · 근거 · 결론).
- `스택 스킬` 의 이름은 이 세션의 스킬 목록에서 고른다. 설명에 대상 트리의 언어나 프레임워크를 다룬다고 적힌 스킬이다. 이름이 여럿이면 `, ` 로 잇는다. fz 자신의 스킬과 범용 스킬은 적지 않는다. 판단이 서지 않으면 그 스킬은 뺀다. 하나도 없으면 `없음` 이라고 적는다
- 작업 폴더 프로필(peer-review · plan · discover · fix · code · review): `evidence/tools.md` 첫 줄의 Serena 부분 뒤 **같은 줄**에 꼬리를 붙인다. 예: `[Serena 미사용 — 비 git 작업 폴더] · context7 목록✗ · sc 목록✓ · seq 목록✓ · 스택 스킬 없음 — 빠지는 단계: 라이브러리 문서 조회`
- 계획의 언어 덮임 검사(`check_evidence_slots.py --lang-cover`)가 거부했는데 그 언어를 켜지 않으면: 첫 줄은 그대로 두고 둘째 줄 이후에 `[Serena 미덮임 <언어, …> — <사유>]` 한 줄을 적는다
- 나머지 스킬: 화면 한 줄 `[선택 도구] Serena 목록✓|목록✗` + 꼬리
- 없는 도구는 `[있으면 더 좋은 도구]` 로 시작하는 한 줄로 알린다. 작업 폴더가 있으면 상태 기록 검사가 찍은 줄을, 없으면 `python3 "${FZ_PLUGIN_ROOT}/scripts/tool_roles.py" --notice '<위 화면 한 줄>' [gh] [gpt]` 이 찍은 줄을 그대로 보인다. 그 밖의 것은 `modules/tool-roles.md` § 없는 도구 알리기를 따른다
- 작업 폴더가 없는 세션(plan · discover · fix · code · review 를 저장 없이 진행): 기록 파일과 검사를 건너뛰고 나머지 스킬과 같은 화면 한 줄로 알린다 — 그 줄 끝에 ` · 기록 · 검사 건너뜀(작업 폴더 없음)` 을 붙인다
- 오케스트레이터(`/fz`)는 승인(Phase 4) 전에는 화면에만 알린다(fz-guard 를 설치한 머신에서는 가드가 승인 전 쓰기를 막는다) — 파일 기록은 승인 뒤다

## 심볼 도구 활성 기록 (계획 · 수정 · 탐색의 첫 단계)

⛔ **심볼 도구 활성 기록 (F-534 — 첫 단계)**: 순서 = 세션 대상 트리(작업할 git root) 확인 → `mcp__plugin_fz_serena__activate_project(<대상 git root>)` → 기록 → 검사. 기록은 `{WORK_DIR}/evidence/tools.md` 첫 줄 — 성공이면 `Serena: active <git root> @<HEAD sha> (languages: <목록>)`, 못 쓰면 `[Serena 미사용 — <사유>]`(도구 목록에 심볼 도구가 하나도 없으면 사유는 `도구 없음` — 이 글자일 때만 설치를 알린다) · 대상은 `{WORK_DIR}/target.json` = `{"root": "<git root>", "sha": "<HEAD sha>"}`. 검사 = `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" --profile <그 스킬의 프로필 — plan · fix · discover · code · review> {WORK_DIR}` — exit 1(기록 없음 · 다른 트리 활성 · 빈 언어 목록)이면 기록을 고친다 — 빈 언어 목록은 아래처럼 다시 재서 고친다. 에러 전파 경로를 주장하면 `{WORK_DIR}/evidence/error-paths.md` 에 층마다 `파일:줄` 과 코드를 인용한다(catch 층은 본문까지 — F-009 · 같은 검사가 잰다). 앞 단계가 남긴 기록의 트리 · `@sha` 가 지금 대상과 같으면 다시 쓰지 않는다 — ⛔ 기록이 있다고 활성화를 건너뛰지 않는다: 활성 프로젝트는 세션마다 따로라, 이 세션에서 아직 부르지 않았으면 `activate_project` 를 부른다(실패하면 기록을 `[Serena 미사용 — <사유>]` 로 다시 적는다). 도구 목록에 Serena 심볼 도구는 있는데 `activate_project` 가 없으면 서버가 세션을 연 폴더의 프로젝트를 이미 켠 것이다: 그 폴더가 대상 git root 면 부르지 않고 `Serena: active …` 로 적고(언어 목록 = 그 폴더의 `.serena/project.local.yml` 의 언어 칸 · 없으면 `project.yml` · 그것도 없으면 심볼 조회 1회가 답한 파일의 언어 · `javascript` 는 `typescript` 로), 다르면 `[Serena 미사용 — 서버가 다른 트리를 켬]` 으로 적는다. 언어 목록이 비어 오면 그 값으로 굳히지 않는다: `get_current_config` 의 서버 상태나 심볼 조회 1회로 다시 재고, 그 결과가 비어 있거나 오류일 때만 `[Serena 미사용 — <사유>]` 를 적는다 — 새 프로젝트를 만든 응답은 목록이 비어도 서버는 곧 쓸 수 있었다(F-1325). WORK_DIR 이 없는 세션(저장 없이 진행)은 기록 · 검사를 건너뛰고 그 사실을 보고한다. 이유: 비 git 작업 폴더에서 Serena 가 프로젝트 없이 떠 심볼 도구가 조용히 0회가 되고 Grep 으로 흡수됐다

- 언어가 둘 이상인 트리: 활성화를 부르기 전에 `.serena/project.yml` 에 `project_name` 과 `language_servers`(범위의 언어 모두)를 적는다. 없으면 하나만 켜진다
- 켠 뒤에 찾은 언어는 언어 덮임 거부가 말한 파일에 더하고 심볼 서버를 다시 연결한 뒤(`/mcp` — 사용자에게 부탁) 위 순서를 처음부터 한다. 첫 줄은 트리와 `@sha` 가 같아도 다시 적는다

## 워커 심볼 도구 — 쓰였는지 재는 법

- 워커를 띄우기 전: 이 세션에서 `activate_project` 를 아직 부르지 않았으면 먼저 부른다 — 워커에게는 그 도구가 없어 `No active project` 오류를 스스로 풀지 못한다. 부르지 못하면 상태 기록 첫 줄을 `[Serena 미사용 — <사유>]` 로 적는다. 그 첫 줄이 `[Serena 미사용 — <사유>]` 면 `[symbol tools: off — <사유>]` 한 줄을 그 호출에서 워커가 받는 글의 끝에 붙인다 — 프롬프트에 그대로 실리는 인자가 먼저고, 그런 인자가 없는 콜만 맥락 파일의 끝 줄이다(워커가 그 파일 읽기와 첫 심볼 호출을 함께 내기도 한다 · F-1233)
- 도구 목록에 `activate_project` 가 없는 세션은 부르지 못한 것이 아니다. 위 활성 기록 절의 '이미 켠 것' 갈래로 판정한다
- 점검 명령 셋 — 워크플로가 반환한 뒤 · 직접 띄운 에이전트가 끝난 뒤에 돌린다(작업 폴더가 없으면 세션의 상태를 상태 기록 꼴 한 줄로 임시 파일에 적어 넘긴다 — `modules/symbol-tools-audit.md` § exit 2 일 때 볼 것):
  - 워크플로: `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --wf {runId 폴더명} --tools-md {WORK_DIR}/evidence/tools.md`
  - 탐색 팔(교차 탐색의 첫 탐색 단계 — 보고 모드): `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --wf {runId 폴더명} --only-label stage1-symbolic`
  - 직접 호출(워크플로 밖에서 띄운 에이전트): `python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --direct --only-agent <종류> --session '{세션 id 앞 8자}*' --tools-md {WORK_DIR}/evidence/tools.md`
- 출력 낱말마다 할 일 · exit 1 일 때 볼 것 · exit 2 일 때 볼 것은 점검을 돌린 뒤 `modules/symbol-tools-audit.md` 에서 읽는다
