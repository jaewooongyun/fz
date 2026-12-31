# fz 상세 — 예시 · 카탈로그 · 보고 형식

> SKILL.md 에서 옮긴 비지시 블록이다(사용 예시 · 모듈 카탈로그 · 자동 포함 정보 · 보고 형식 · 긴 근거). 실행 규칙(Phase 0~5 · Gate · 에러 대응 · Boundaries)은 SKILL.md 에 남아 있다 — 이 파일은 그 자리의 한 줄 포인터가 가리킬 때 연다.

## 사용 시점 예시

```bash
/fz "OrderDetail 크래시 버그 찾아줘"         # → bug-hunt
/fz "새 기능 계획 세워서 구현해줘"             # → plan-to-code
/fz "코드 리뷰하고 커밋해줘"                   # → review-to-ship
/fz "커밋하고 태그 푸시, 릴리즈 노트 발행해줘"  # → release (커밋 → 프로젝트의 릴리스 절차)
/fz "팀원이 코멘트를 달았어 분석해줘"           # → pr-comment-review (받은 코멘트 판정)
/fz "이걸 어떻게 구현하면 좋을까?"              # → discover
/fz "이 PR 리뷰해줘" --deep                    # → peer-review (깊은 실행)
/fz "모듈 12개 용어 통일 구현해줘"              # → fz-code (커도 에이전트를 늘리지 않고 Step 을 나눈다)
/fz "빌드 실패가 반복돼 고쳐줘"                 # → fz-fix (래더 한도까지 고치고 그래도 실패면 묻는다)
/fz "스킬 트리거 최적화해줘"                    # → skill-optimize
/fz "드리프트 체크해줘"                        # → drift-check (fz-gpt drift)
/fz "독립 플랜 만들어줘"                       # → plan-parallel (fz-gpt independent-plan)
/fz "메인 화면 찍어줘"                         # → fz-simulator
/fz "상세 화면 띄워서 시안이랑 비교해줘"        # → screen-compare (찍기 → 견주기)
/fz "시트 애니메이션 전후 GIF 로 만들어줘"        # → screen-compare (녹화 → 수치가 든 GIF)
/fz "아이콘 위치 바꾸고 전후 사진 만들어줘"     # → screen-fix (고치기 전에 먼저 찍는다)
/fz "시안과 어긋난 곳 고쳐줘"                  # → compare-fix (견주기 → 고치기 → 다시 견주기)
/fz "이 스레드대로 작업하게 정리해줘"          # → thread-to-work (fz-slack 옮기기 → fz-plan)
/fz "시뮬에서 결제 화면 확인하고 공유할 글 써줘" # → fz-simulator → fz-slack (동적 구성 · 올리기는 따로 묻는다)
/fz "주간 업무 정리해줘"                       # → fz-weekly
/fz "전체 봐줘"                               # → drift-check (짧아도 갈 곳이 하나면 묻지 않는다)
/fz "안됨"                                    # → fz-fix (무엇이 안 되는지 모르면 그것 하나만 묻는다)
```

## 모듈 참조

| 모듈 | 용도 |
|------|------|
| modules/mode-gate.md | 다른 눈 — 누가 몇 번 보나 · 지적 닫기 · 실행 기록 |
| modules/cross-validation.md | 검증 게이트 자동 삽입 |
| modules/context-artifacts.md | 티켓 폴더 기반 compact recovery + 산출물 전달 |
| modules/execution-modes.md | 게이트 반복 래더 · 스킬별 반복 한도 · /simplify |
| modules/governance.md | kill-switch |
| modules/pipelines.md | 사전 정의 파이프라인 (트리거 · 체인 · 게이트) |
| modules/memory-guide.md | L1 auto memory 관리 정책 + 태깅 규칙 |
| modules/stack-skill.md | 스택 스킬을 부르는 법 · 언어 팩 표(언어별 플러그인 참조) |
| modules/intent-registry.md | Phase 1 이 읽는 트리거 소스 — 스킬·파이프라인 트리거 + 구어체 보강 + Confidence 판정 |
| modules/lead-action-default.md | 행동 표(Trigger Matrix) · 신호어 (Phase 0 Step 2) |
| modules/fz-pipeline-proposal.md | 파이프라인 시각화 + AskUserQuestion 형식 (Phase 4) |
| modules/uncertainty-verification.md | Default-Deny — 미검증 주장 차단 (Phase 5 Brief) |
| modules/lead-reasoning.md | Speculation-to-Fact Fallacy 방어 (Phase 5 Brief) |
| modules/system-reminders.md | T6/T7 트리거 리마인더 (Phase 5 Brief) |

## Verification Discipline Brief (모든 agent() spawn에 자동 포함)

Workflow agent() 프롬프트(OVERRIDE 블록 일부)에는 아래 1 · 2 · 4 만 자동 포함된다. 3 · 5 · 6 은 Lead 몫이다:

1. 사실 주장 전 `[verified: source]` 또는 `[미검증: 이유]` 태그 필수
2. 외부 모델 판정 인용 시 원문 + `[외부: name]` 태그 (재포장·재수치화 금지)
3. T6/T7 트리거 발동 시 `git show`/`Read`/`grep` 실측 — **OVERRIDE 미포함(격리 워커의 파일접근 제한과 상충) → Lead 소관**
4. 진행/완료 보고 전 각 주장을 이 세션의 도구 결과와 대조 — 근거 지목 불가 항목은 `[미검증]` 명시
5. Lead 가 쓰는 넘김 문서(다른 세션 · 사람이 그대로 실행할 `prompts/*.md` 등)도 1 · 4 를 받는다 — 사실 주장마다 같은 턴에 잰 원문 위치를 적고, 줄 번호에서 추론한 ID 는 머리 줄을 읽어 매핑하며, 표시 폭으로 자른 출력(`cut -c`)은 완결 근거로 쓰지 않는다(F-884)
6. Lead 가 Workflow 밖에서 Agent 로 직접 맡기는 워커 프롬프트에는 네 칸을 적는다 — ① '기존 실패' 판정 기준 = 최신 출하 태그(워커 base 아님 · F-935) ② 검증 예산: 바꾼 파일의 self-test 와 소비자 러너만 — 전체 health-check 는 Lead 가 합친 최종 트리에서 1회 · 변이 배치와 러너 스윕은 동시에 돌리지 않는다(F-936) · 상한은 워커마다 통과해도 합치면 넘는다 — 같은 스킬 본문 · 무조건 로드 모듈을 여러 워커가 건드리면 Lead 가 여유를 나눠 몫을 적고, 합친 트리에서 다시 잰다(F-949) ③ 읽어도 되는 루트 목록 — 상위 폴더 glob · find 는 금지 영역을 prune 한다(F-938) · 엔트리 오라클이 이름으로 가리키는 작업 폴더는 Lead 가 절대 경로로 풀어 넣고, 못 풀면 그 오라클은 Lead 가 돌린다고 적는다(F-946) · 작업 폴더 밖 회사 자료를 임시 사본으로 쓰면 보고 전에 지우고 지운 경로 수를 보고한다(F-945) · 회사 자료에서 온 사건을 fixture 로 옮길 때는 합성 이름(Sample…)으로 쓴다 — 출하 게이트 교차 축이 원천 낱말을 잡는다(F-951) ④ 워커 결과를 보존할 때 워커 index 를 바꾸지 않는다(`git add -N` 대신 `git diff` + `git ls-files --others` · F-937)

참조: `modules/uncertainty-verification.md` (Default-Deny), `modules/system-reminders.md` (T6/T7), `modules/lead-reasoning.md §1.5` (Speculation-to-Fact Fallacy).

## 스킬별 통신 패턴

`--deep` 이 부르는 Workflow 스크립트는 `modules/mode-gate.md` § 깊은 실행 표에 있다. 공용 조각 검사는 `workflows/swarm.js`(fz-modernize · fz-peer-review).

## 단계 완료 보고 (각 단계)

사용자 보고에는 결과와 다음 행동만 적는다 — 실행 주체 · 모델 · 세션 · 반영률은 작업 폴더 기록(`run_metrics.py` · 산출물 파일)으로 보낸다(F-744). 하네스 비용과 시간은 파이프라인 완료 보고의 끝에 한 번만 적는다.

```markdown
**Step N 완료**: /fz-{skill}
**결과**: {요약}
**다음**: /fz-{next-skill} (Step N+1)
```

## 파이프라인 완료 보고

이 순서로 적는다. 전문 용어는 쉬운 말을 먼저 쓰고 이름은 괄호에 둔다.

1. 첫 문장이 전체 결과를 말한다 — 이것만 읽어도 무엇이 끝났고 무엇이 남았는지 안다. 앞서 알린 결정이 뒤집혔으면 정정도 이 맨 위 단락에 넣는다(F-638)
2. Phase 4 시각화와 같은 꼴로 각 스텝의 상태(OK/FAIL)
3. 사용자가 정할 것에는 번호를 붙여 권장안과 함께 적는다 — 번호로 답할 수 있다. 묻지 않고 정한 것 가운데 요구 문장과 다르거나 '그대로 둠' 으로 처분했거나 되돌리기 어려운 것은 이 자리에 모아 적는다 — 무엇을 · 왜 · 되돌리는 법. 계획의 위험 표를 옮길 때 범위를 좁히지 않는다
4. 확인하지 못한 것
5. 다음 행동 제안
6. 하네스 묶음 — 아래 칸은 모두 여기에 모은다

모든 파이프라인은 하네스 묶음에 `하네스 비용 후보` 칸을 더한다(`FZ_PLUGIN_ROOT` 가 비어 있으면 먼저 `scripts/resolve-plugin-root.sh` 로 해석한다) — `python3 "${FZ_PLUGIN_ROOT}/scripts/findings_candidates.py" friction --session "$CLAUDE_CODE_SESSION_ID" --since-phase4 [--wf <runId>…]`(이 파이프라인이 띄운 run 마다 `--wf`)의 후보 줄 수와 트리거(T11 · T12 · T14 · T12+T14), 그리고 `RECORD_GAP` 줄(`⚠️` 경고 수 · `0` · `미측정`). 시간 한 줄도 더한다 — friction 의 `구간 시간` 줄(이 시도 경계 뒤 벽시계 · 모델 · 도구 · 사용자 · 기타 분)을 그대로 옮기고, `전경 한도 걸림` · `조회 직렬 묶음` 이 0 이 아니면 그 수를 함께 적는다(손으로 재지 않는다 · F-1031 · F-1033). `기록 처분 필요` 줄이 나왔으면 `적음 F-<번호>` 나 `안 적음 — <사유>` 한 줄을 적는다(F-1275). 후보가 없으면 `후보 0`, exit 2 면 `미판정`(⛔ 후보 0 이 아니다). 읽기 전용이다 — 엔트리는 Lead 가 C1 · C2 를 채울 수 있을 때만 쓴다(레지스트리 README §3).

## 세대 교체 sweep 행

⛔ **모델 세대가 바뀐 뒤 첫 Workflow 실행이면** `scripts/fz_wf_metrics.py --sweep-row --wf {runId}` 로 저장소 밖 로그 `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md` §5.8 ⑥ 행을 만든다(규약: `experiment-log.md` 머리 문단 · 그 절의 실험은 재던 워크플로가 없어져 2026-12-24 에 중단됐다. 행은 다음 세대와 견줄 값으로 만들고, 채택 판정에 쓰려면 새 실험을 등록한다) — 공식 문서가 세대 간 effort 이월을 금지하고 fresh sweep 을 요구한다. 손으로 옮기지 않는다(이 표가 두 달 비어 있던 원인이 **재는 주체 부재**였다)

`--sweep-row` 다음에 두 명령을 잇는다 — 둘 다 읽기 전용이다:
- `python3 "${FZ_PLUGIN_ROOT}/scripts/findings_candidates.py" sweep --ledger <규칙 원장.md> --current-gen <모델 id> --rules-file <규칙 파일>` — 규칙 원장에서 제거 시험 후보(출처 미상 · 관측 세대 미상 또는 현 세대와 다름 · 상태 '잘못된 하네스 의심' · 그 줄의 강한 말투)를 행마다 사유를 모아 낸다. 원장 머리 칸이 고정 열과 다르면 exit 2(판정 불가)
- `python3 "${FZ_PLUGIN_ROOT}/scripts/report_stale_findings.py" --root <레지스트리 루트> --current-model <공급자>/<모델 id>` — 세대 시계(`recheck_on`)를 단 obsolescence 엔트리 중 기준 세대가 현 모델과 다른 것을 '재측정 검토' 로 낸다
