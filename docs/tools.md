# 함께 쓰는 도구

fz 가 번들하는 MCP 는 Serena 하나다. 나머지는 직접 등록한다. 빠진 도구가 있어도 fz 는 깨지지 않고 아래 표대로 대신한다. 하는 일마다의 자세한 차례와 남기는 표지는 `modules/tool-roles.md` 에 있고, 이 문서는 설치를 맡는다.

## 도구별 설치

| 도구 | 없으면 | 설치 |
|------|--------|------|
| **Claude Code** | 동작 불가 | 네이티브 설치(권장) [설치 문서](https://code.claude.com/docs/en/setup) 또는 `npm install -g @anthropic-ai/claude-code` |
| **SuperClaude** | 설명 · 조사 명령은 건너뛴다 | `/plugin marketplace add SuperClaude-Org/SuperClaude_Plugin` 다음 `/plugin install sc@superclaude` |
| **Serena MCP** | 심볼 탐색이 Grep 으로 | 자동 등록. `uv` 가 필요하다(`brew install uv`). 첫 기동 전에 캐시를 채운다(아래) |
| **GPT CLI** (`@openai/codex`) | `[GPT 미사용 — CLI 없음]` 표기가 남고, 만든 것을 보는 자리는 새 컨텍스트 Claude 한 명이 대신 본다. 켠 GPT 호출이 실패하면 교차 검증이 새 컨텍스트 Claude 검증자로 — 동종 검증 `[fresh-context: claude]` | `npm install -g @openai/codex` 뒤 CLI 로그인 1회 |
| **sequential-thinking** | 없으면 같은 분해를 표로 직접 쓴다 | `claude mcp add sequential-thinking -- npx -y @modelcontextprotocol/server-sequential-thinking` |
| **Context7 MCP** | 라이브러리 문서를 설치본의 소스와 공식 문서 페이지로 확인 | `claude plugin install context7@claude-plugins-official` |
| **gh** (GitHub CLI) | PR 은 `git` 으로 받은 ref 의 로컬 diff 로 읽고, 만들 PR 과 리뷰는 파일로 쓰고 올리는 법을 안내 | `brew install gh` 뒤 `gh auth login` |
| **pr-review-toolkit** | 사용자가 그 관점의 검토를 따로 요청해도 띄울 수 없다고 알린다(fz 절차는 스스로 부르지 않는다) | 공식 마켓플레이스에서 `/plugin` 으로 설치 |
| **빌드 · 이슈 · 디자인 도구** | 도구의 명령줄이나 사용자가 준 글 · 캡처로 한다 | 프로젝트 `CLAUDE.md` 가 고른 도구의 공식 설치 문서를 따른다. Swift 빌드는 [XcodeBuildMCP](https://github.com/getsentry/XcodeBuildMCP) |

선택 도구가 없으면 스킬이 첫 단계에 한 줄로 알린다: `[있으면 더 좋은 도구] <도구>(<나아지는 것>), … — 설치: docs/tools.md § 도구별 설치`. 정보일 뿐이라 막지 않고, 작업 폴더에 적힌 도구는 그 폴더에서 다시 알리지 않는다.

GitHub 는 MCP 서버 없이 `gh` CLI 로 다룬다. 조회 명령만 사전 승인하고 PR 생성과 리뷰 게시는 권한을 묻는다. 티켓 트래커는 프로젝트 `CLAUDE.md` 에 선언한 트래커 MCP 가 연결돼 있으면 그 도구로, 없으면 수동 입력으로 다룬다.

## 설치 뒤 확인

- ⛔ MCP 서버는 위 표의 이름 그대로 등록한다. 다른 이름이나 공식 마켓플레이스 플러그인으로 깔면 도구 이름이 `mcp__plugin_…` 으로 바뀌어 워커 에이전트에 오류 없이 전달되지 않는다. Context7 은 두 이름을 모두 받으므로 어느 쪽으로 깔아도 되고, 트래커 MCP 는 이름을 따지지 않는다
- ⛔ Serena 는 첫 기동에 약 300MB 를 받느라 MCP 연결 한도(30초)를 넘기기 쉽다. 한 번 실패하면 Claude Code 가 약 15분 동안 다시 띄우지 않으니 설치 직후 미리 받아 둔다
  ```bash
  uvx --from git+https://github.com/oraios/serena@v2.1.0 serena --help
  ```
- 번들 Serena 는 `--agent-interface tools` 로 띄운다(`.mcp.json`). 기본값이 REPL 이라 이 인자가 없으면 워커가 부르는 도구 이름이 보이지 않는다
- GPT CLI 는 설치만 하면 감지된다. CLI 홈에 인증 파일(`auth.json`)이 없으면 GPT 단계를 건너뛰고 `[GPT 미사용 — 격리 인증 파일 없음]` 을 남긴다(API 키 env · 자격 증명 저장소 로그인만으로는 돌리지 않는다)
- 선택 도구를 쓰는 스킬은 첫 단계에 Serena 상태 뒤에 꼬리 ` · context7 목록✓|목록✗ · sc 목록✓|목록✗ · seq 목록✓|목록✗ · 스택 스킬 <이름, …>|없음` 로 도구 상태를 알린다(형식 `modules/tool-status.md`). 이 표시는 도구 목록에 이름이 있는지만 보므로 연결 여부는 `/mcp` 에서 `plugin:fz:serena` 가 connected 인지로 확인한다
