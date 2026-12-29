---
name: fz-pr
description: >-
  PR 생성. origin 푸시(fork 규칙이 있으면 fork) + 티켓 연동 + 리뷰어 자동 지정.
  예: PR 만들어, 풀리퀘스트, PR 생성 (비사용: 커밋만 →fz-commit)
user-invocable: true
disable-model-invocation: true
argument-hint: "[TICKET-ID]"
allowed-tools: >-
  Bash(git status *), Bash(git log *), Bash(git diff *), Bash(git rev-parse *), Bash(git branch -r), Bash(git remote -v), Bash(gh auth status *), Bash(gh pr view *), Bash(gh pr list *),
  Bash(python3 */scripts/*)
metadata:
  provides: [pr]
  needs: [commit]
  intent-triggers:
    - "(?<![A-Za-z])PR(?![A-Za-z])|풀리퀘스트"
    - "(?<![A-Za-z])PR(?![A-Za-z])|pull.?request"
---

# PR Creation Skill

## 규칙 참조

**팀 PR 스킬**: CLAUDE.md 에 팀 PR 스킬이 선언되어 있으면(절 제목과 무관 — 스킬 경로나 이름) 그 스킬의 워크플로우 전체를 실행한다 (리뷰어 자동 지정 포함).
선언이 없으면 아래 기본 워크플로우를 사용한다. 정본: `modules/governance.md` § 팀 스킬 위임.

---

## 사용법

```bash
/fz-pr              # 브랜치 목록에서 선택
/fz-pr develop      # develop 브랜치로 PR
/fz-pr main         # main 브랜치로 PR (명시적 지정 필요)
```

---

## 사용 도구

`git push` 로 푸시하고 `gh pr create` 로 PR 을 생성합니다.

---

## 워크플로우 요약

| Step | 설명 |
|------|------|
| 0 | 현재 상태 감지 (`gh auth status` · PR 존재 여부 · unpushed 커밋 확인) |
| 1 | Target Branch 결정 (인자 또는 선택) |
| 2 | Push |
| 3 | PR 생성 (템플릿 기반 — 본문 어조 `modules/team-facing-writing.md`) · ⛔ 생성 **직전** 템플릿 섹션 대조(아래) |
| 4 | Assignee 설정 |
| 5 | Reviewer 설정 (프로젝트가 정한 리뷰어 매핑 기반) |

### 템플릿 섹션 대조 (Step 3 · F-397)

템플릿은 읽는 자료가 아니라 **채우는 틀**이다. 저장소에 PR 템플릿(`.github/pull_request_template.md` 등)이 있으면 — 팀 PR 스킬에 위임했어도 —
생성 직전에 본문을 stdin 으로 넘겨 섹션 구조를 대조한다:

```bash
python3 "${FZ_PLUGIN_ROOT}/scripts/check_pr_template.py" --template .github/pull_request_template.md --body - \
  [--allow-missing "<'해당 없으면 지우라' 는 지시가 있는 섹션>"]... [--allow-extra "<의도해 더한 섹션>"]... \
  [--risks {WORK_DIR}/code/step-N.md]... <<'EOF'
<PR 본문>
EOF
```

- exit 0 일 때만 PR 을 만든다. exit 1(`MISSING` · `EXTRA`)이면 본문을 템플릿 틀로 고친다 — 섹션을 지우거나 새 계층(`### 리뷰 포인트` 등)을 신설하지 않는다
- 허용 목록에는 **템플릿이 지시한 삭제** · 사용자가 요청한 추가만 넣는다. 결과 줄(`pr-template: … missing=0 extra=0`)을 완료 보고에 싣는다
- exit 2 는 대조 불가(템플릿 · 본문을 못 읽음 · 템플릿에 섹션 0개)다 — 통과로 적지 않는다
- 게시 직전 `--body {초안 파일} --evidence {WORK_DIR}/review` 로 한 번 더 — `STALE-BODY` 는 초안 뒤에 끝난 검증이다. 그 판정 · 처분을 본문과 대조해 초안을 고친다 · 대조했는데 고칠 것이 없으면 그 줄이 찍은 지문을 `--seen` 으로 준다(F-1027)
- ⛔ **구현 단계 기각 위험 이송 (F-523)**: fz-code Step 산출물(`{WORK_DIR}/code/step-*.md`)이 있으면 전부 `--risks` 로 넘긴다. 각 `## 기각한 위험` 행의 ID 와 **기제 이름**을 본문에 그대로 옮긴다 — 템플릿에 확인 못 한 항목을 적는 절이 있으면 그 절, 없으면 변경 사항 절. 이웃 시나리오 이름만 적으면 리뷰어가 같은 기제를 다시 찾는다. 빠지면 exit 1 `RISK-MISSING`. 템플릿이 없는 저장소는 `--template` 없이 `--risks` 로 이송만 잰다

---

## 주의사항

- **PR 대상과 견줘 커밋이 없으면** PR 생성 불가 → `/fz-commit` 먼저 실행
- ⛔ 리뷰 · 검증 보고에 `[미측정: 자동화 불가]` 시나리오가 있으면 PR 을 만들기 전에 `python3 "${FZ_PLUGIN_ROOT}/scripts/check_unmeasured_handoff.py" {보고}` 가 exit 0 이어야 한다 — 항목마다 `수동 이관: 요청 · 결과 · 거절` 줄(F-524). 요청 상태면 PR 본문 확인 사항에 그 시나리오를 적는다
- ⛔ **남은 사람 확인 (F-1160)**: `{WORK_DIR}/gates/plan.md` 에 미충족 MANUAL 이 있으면 PR 을 만들기 직전에 **한 번에** 묻는다 — 절차 `modules/gates.md` § 사람 확인 2
- **PR이 이미 존재하면** 기존 PR URL 안내 후 종료

---

## Git Remote 안전 규칙

CLAUDE.md 에 fork 기반 워크플로우가 정의되어 있으면(절 제목 무관):
- `origin`(fork)에만 push
- `upstream`에 직접 push 절대 금지 (PR 리뷰 프로세스 스킵됨)

해당 규칙이 없으면 기본 `origin`에 push.

---

> 테스트 케이스 · 시나리오: `references/test-spec.md` (§ SKILL.md 에서 옮긴 테스트 케이스)

## Boundaries

**Will**:
- origin 에 push 후 PR 생성 — fork 규칙이 있으면 origin(fork) → upstream PR
- 트래커 티켓 ID 기반 PR 제목 및 설명 자동 생성 — 트래커 도구는 사전 승인하지 않는다(티켓 조회 · 상태 전환 규칙은 위 '규칙 참조' 의 팀 스킬 위임 정본)
- PR 중복 여부 확인 후 기존 PR URL 안내
- Assignee 자동 설정

**Will Not**:
- fork 규칙이 있을 때 upstream 에 직접 push
- 코드 수정 → `/fz-code` 또는 `/fz-fix` 사용
- 커밋 생성 → `/fz-commit` 먼저 실행
- PR 머지 또는 PR 승인

---

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| PR 대상과 견줘 커밋 없음 | 커밋 없음 안내 | `/fz-commit` 먼저 실행하도록 안내 |
| 이미 push 됐고 열린 PR 없음 | Step 3 부터 | 앞 실행이 쓴 글을 쓴다 |
| PR 이미 존재 | 기존 PR URL 출력 후 종료 | 사용자에게 기존 PR 확인 요청 |
| gh 부재 · 미인증(`gh auth status` 실패) | 푸시까지 하고 PR 제목 · 본문을 파일로 쓴다(`[게시 안 함 — <파일>]`) | 웹에서 그 글로 생성 · `gh auth login` 뒤 재실행 |
| 트래커 티켓 조회 실패 · 불가 (호출 오류 · 선언한 트래커 MCP 미연결 · 선언 없음 · 권한 거절) | 티켓 정보 없이 PR 생성 | 사용자에게 제목/설명 직접 입력 요청 |
| Target 브랜치 선택 불명확 | 브랜치 목록 출력 후 사용자 선택 | 기본 develop 브랜치 제안 |

---

## Completion → Next

- PR 생성 성공 시: PR URL 출력 + 템플릿 섹션 대조 결과 줄(템플릿이 있을 때) → 트래커 티켓 상태 전환은 프로젝트 규칙이 요구할 때만, 사전 승인 없이(권한 프롬프트를 거쳐) 한다 — 규칙이 없으면 전환하지 않는다(`modules/governance.md` § 팀 스킬 위임)
- PR 이미 존재 시: 기존 PR URL 안내 → 필요 시 내용 업데이트 여부 확인
- 실패 시: 원인 분석 안내 → 수동 PR 생성 방법 제시
