# 함께 쓰는 도구

fz 가 번들하는 MCP 는 Serena 하나다. 나머지는 직접 등록한다. 빠진 도구가 있어도 fz 는 깨지지 않는다. 이 문서는 설치를 맡고, 하는 일마다 무엇으로 대신하고 어떤 표지를 남기는지는 `modules/tool-roles.md` 에 있다.

## 도구별 설치

없을 때 대신하는 일과 깔면 나아지는 것: `modules/tool-roles.md` 의 표

Claude Code 는 꼭 있어야 하고 나머지는 없어도 fz 가 끝까지 돈다.

| 도구 | 설치 |
|------|------|
| **Claude Code** | 네이티브 설치(권장) [설치 문서](https://code.claude.com/docs/en/setup) 또는 `npm install -g @anthropic-ai/claude-code` |
| **SuperClaude** | `/plugin marketplace add SuperClaude-Org/SuperClaude_Plugin` 다음 `/plugin install sc@superclaude` |
| **Serena MCP** | 자동 등록. `uv` 가 필요하다(`brew install uv`). 첫 기동 전에 캐시를 채운다(아래) |
| **GPT CLI** (`@openai/codex`) | `npm install -g @openai/codex` 뒤 CLI 로그인 1회 |
| **sequential-thinking** | `claude mcp add sequential-thinking -- npx -y @modelcontextprotocol/server-sequential-thinking` |
| **Context7 MCP** | `claude plugin install context7@claude-plugins-official` |
| **gh** (GitHub CLI) | `brew install gh` 뒤 `gh auth login` |
| **pr-review-toolkit** | 공식 마켓플레이스에서 `/plugin` 으로 설치 |
| **빌드 · 이슈 · 디자인 · 위키 도구** | 프로젝트 `CLAUDE.md` 가 고른 도구의 공식 설치 문서를 따른다. Swift 빌드는 [XcodeBuildMCP](https://github.com/getsentry/XcodeBuildMCP) |
| **AXe** (시뮬레이터 조작) | `brew install cameroncooke/axe/axe` |
| **Pillow** (비교 그림 · 움직임 GIF) | `python3 -m pip install pillow`. Homebrew 파이썬은 이 명령을 거절하므로 `brew install pillow` |
| **koreanizer** (문장 다듬기) | 그 플러그인의 마켓플레이스를 더한 뒤 `/plugin` 으로 설치 |
| **대화 커넥터** (Slack 등) | Claude 설정의 커넥터에서 연결 |

pr-review-toolkit 은 fz 절차가 스스로 부르지 않는다. 사용자가 그 관점의 검토를 따로 요청했는데 없으면 띄울 수 없다고 알린다.

Pillow 와 한글 글꼴은 비교 그림과 움직임 GIF 의 시험에도 쓴다. 없으면 비교 그림 대신 값 표와 설명을 글로 내고 움직임 GIF 는 만들지 못한다. 출하 전 전체 점검을 돌리는 컴퓨터에는 있어야 하고, 움직임 GIF 의 시험에는 맥의 개발 도구(`xcode-select --install`)도 있어야 한다. 없으면 그 시험이 `UNRUN` 으로 남아 출하가 멈춘다. 맥과 한국어 윈도우에는 한글 글꼴이 처음부터 있다. 데비안과 우분투는 `sudo apt install fonts-nanum` 으로 깐다. 그 밖에는 가진 한글 글꼴 파일을 `sheet.py` 와 `motion.py` 의 `--font` 로 준다.

선택 도구가 없으면 스킬이 첫 단계에 `[있으면 더 좋은 도구]` 로 시작하는 한 줄로 알린다. 꼴과 내는 조건은 `modules/tool-roles.md` § 없는 도구 알리기에 있다.

GitHub 는 MCP 서버 없이 `gh` CLI 로 다룬다. 조회 명령만 사전 승인하고 PR 생성과 리뷰 게시는 권한을 묻는다. 티켓 트래커는 프로젝트 `CLAUDE.md` 에 선언한 트래커 MCP 가 연결돼 있으면 그 도구로, 없으면 수동 입력으로 다룬다.

## 설치 뒤 확인

- ⛔ MCP 서버는 위 표의 이름 그대로 등록한다. 다른 이름이나 공식 마켓플레이스 플러그인으로 깔면 도구 이름이 `mcp__plugin_…` 으로 바뀌어 워커 에이전트에 오류 없이 전달되지 않는다. Context7 은 두 이름을 모두 받으므로 어느 쪽으로 깔아도 되고, 트래커 MCP 는 이름을 따지지 않는다
- ⛔ Serena 는 첫 기동에 약 300MB 를 받느라 MCP 연결 한도(30초)를 넘기기 쉽다. 한 번 실패하면 Claude Code 가 약 15분 동안 다시 띄우지 않으니 설치 직후 미리 받아 둔다
  ```bash
  uvx --from git+https://github.com/oraios/serena@v2.1.0 serena --help
  ```
- 번들 Serena 는 `--agent-interface tools` 로 띄운다(`.mcp.json`). 기본값이 REPL 이라 이 인자가 없으면 워커가 부르는 도구 이름이 보이지 않는다
- Serena 가 읽는 언어는 대상 저장소의 `.serena/project.yml` 이 정한다. 그 파일이 없으면 Serena 가 파일이 가장 많은 언어 하나만 넣어 만든다. 언어가 둘 이상인 저장소면 처음 켜기 전에 아래 두 칸을 적어 둔다. `.serena/project.local.yml` 이 언어를 정했으면 그 값이 이긴다(옛 칸 이름 `language` · `languages` 도 같다). 그 파일에 옛 칸만 있으면 `language_servers` 로 옮기면서 있던 언어도 함께 적는다. 이미 켰으면 `language_servers` 를 고친 뒤 `/mcp` 에서 `plugin:fz:serena` 를 다시 연결한다
  ```yaml
  project_name: my-app
  language_servers:
  - python
  - bash
  ```
- 프로젝트에 더 맞는 조회 명령이 있으면 그 프로젝트의 `CLAUDE.md` 에 적어 둔다. 예: `참조 조회와 구현 조회는 ~/tools/find-callers.sh <트리> <심볼> 을 먼저 쓴다`. 명령은 저장소 밖에 둔다. 리뷰하는 PR 의 코드를 실행하게 되는 명령은 돌리지 않기 때문이다. 계획의 영향 스캔과 리뷰의 호출자 분석이 그 명령을 먼저 쓰고, 실패하면 표의 차례로 간다. 적지 않으면 달라지는 것이 없다
- GPT CLI 는 설치만 하면 감지된다. CLI 홈에 인증 파일(`auth.json`)이 없으면 GPT 단계를 건너뛰고 `[GPT 미사용 — 격리 인증 파일 없음]` 을 남긴다(API 키 env · 자격 증명 저장소 로그인만으로는 돌리지 않는다)
- 선택 도구를 쓰는 스킬은 첫 단계에 Serena 상태 뒤에 꼬리 ` · context7 목록✓|목록✗ · sc 목록✓|목록✗ · seq 목록✓|목록✗ · 스택 스킬 <이름, …>|없음` 로 도구 상태를 알린다(형식 `modules/tool-status.md`). 이 표시는 도구 목록에 이름이 있는지만 보므로 연결 여부는 `/mcp` 에서 `plugin:fz:serena` 가 connected 인지로 확인한다
