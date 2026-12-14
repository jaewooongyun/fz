# fz 상세 — 예시 · 카탈로그 · 보고 형식

> SKILL.md 에서 옮긴 비지시 블록이다(이력 · 사용 예시 · 모듈 카탈로그 · 자동 포함 정보 · 보고 형식 · 긴 근거). 실행 규칙(Phase 0~5 · Gate · 에러 대응 · Boundaries)은 SKILL.md 에 남아 있다 — 이 파일은 그 자리의 한 줄 포인터가 가리킬 때 연다.

## 이력

- 개별 스킬 팀 강화 — Wave 4 전환 완료, P2P SendMessage 없음(plan/code/review/search/discover/peer-review 모두 `workflows/*.js` 결정적 Workflow · P2P 시절 통신 패턴: `references/rationale.md` § 스킬별 통신 패턴)

## 사용 시점 예시

```bash
/fz "OrderDetail 크래시 버그 찾아줘"         # → bug-hunt (SOLO)
/fz "새 기능 계획 세워줘" --team               # → plan-to-code (TEAM)
/fz "코드 리뷰하고 커밋해줘"                   # → review-to-ship (TEAM)
/fz "기능 구현하고 리뷰" --deep                # → code-to-review (TEAM+deep)
/fz "타임아웃 30초로 변경" --solo              # → quick-fix (강제 SOLO)
/fz "이걸 어떻게 구현하면 좋을까?"              # → discover (SOLO)
/fz "모듈 12개 용어 통일" --batch              # → BATCH (worktree 병렬)
/fz "빌드 실패 반복" --loop                    # → LOOP (자동 반복)
/fz "스킬 트리거 최적화해줘"                    # → skill-optimize (SOLO)
/fz "드리프트 체크해줘"                        # → drift-check (SOLO, fz-gpt drift)
/fz "독립 플랜 만들어줘"                       # → plan-parallel (SOLO, fz-gpt independent-plan)
/fz "전체 봐줘"                               # → 짧은 요청(10글자 미만) → AskUserQuestion 먼저
/fz "안됨"                                    # → 짧은 요청(10글자 미만) → AskUserQuestion 먼저
```

## 모듈 참조

| 모듈 | 용도 |
|------|------|
| modules/complexity.md | 5차원 복잡도 → 모드 결정 |
| modules/team-registry.md | 에이전트 + 모델 자동 결정 |
| modules/cross-validation.md | 검증 게이트 자동 삽입 |
| modules/context-artifacts.md | 티켓 폴더 기반 compact recovery + 산출물 전달 |
| modules/execution-modes.md | BATCH/LOOP/SIMPLIFY 실행 모드 |
| modules/governance.md | kill-switch |
| modules/pipelines.md | 19개 사전 정의 파이프라인 (트리거+체인+게이트+TEAM) |
| modules/memory-guide.md | L1 auto memory 관리 정책 + 태깅 규칙 |
| modules/plugin-refs.md | SwiftUI + Concurrency 플러그인 참조 가이드 |
| modules/intent-registry.md | Phase 1 이 읽는 트리거 소스 — 스킬·파이프라인 트리거 + 구어체 보강 + Confidence 판정 |
| modules/lead-action-default.md | 교훈 사전 로드 Trigger Matrix (Phase 0 Step 4) |
| modules/fz-pipeline-proposal.md | 파이프라인 시각화 + AskUserQuestion 형식 (Phase 4) |
| modules/uncertainty-verification.md | Default-Deny — 미검증 주장 차단 (Phase 5 Brief) |
| modules/lead-reasoning.md | Speculation-to-Fact Fallacy 방어 (Phase 5 Brief) |
| modules/system-reminders.md | T6/T7 트리거 리마인더 (Phase 5 Brief) |

## Verification Discipline Brief (모든 agent() spawn에 자동 포함)

Workflow agent() spawn 프롬프트(OVERRIDE 블록 일부)에 규약 ①②④가 자동 포함된다 (2026-07-09 D2 정합 — 6개 워크플로 전수):

1. 사실 주장 전 `[verified: source]` 또는 `[미검증: 이유]` 태그 필수
2. 외부 모델 판정 인용 시 원문 + `[외부: name]` 태그 (재포장·재수치화 금지)
3. T6/T7 트리거 발동 시 `git show`/`Read`/`grep` 실측 — **OVERRIDE 미포함(격리 워커의 파일접근 제한과 상충) → Lead 소관**
4. 진행/완료 보고 전 각 주장을 이 세션의 도구 결과와 대조 — 근거 지목 불가 항목은 `[미검증]` 명시
5. Lead 가 쓰는 넘김 문서(다른 세션 · 사람이 그대로 실행할 `prompts/*.md` 등)도 1 · 4 를 받는다 — 사실 주장마다 같은 턴에 잰 원문 위치를 적고, 줄 번호에서 추론한 ID 는 머리 줄을 읽어 매핑하며, 표시 폭으로 자른 출력(`cut -c`)은 완결 근거로 쓰지 않는다(F-884)
6. Lead 가 Workflow 밖에서 Agent 로 직접 맡기는 워커 프롬프트에는 네 칸을 적는다 — ① '기존 실패' 판정 기준 = 최신 출하 태그(워커 base 아님 · F-935) ② 검증 예산: 바꾼 파일의 self-test 와 소비자 러너만 — 전체 health-check 는 Lead 가 합친 최종 트리에서 1회 · 변이 배치와 러너 스윕은 동시에 돌리지 않는다(F-936) · 상한은 워커마다 통과해도 합치면 넘는다 — 같은 스킬 본문 · 무조건 로드 모듈을 여러 워커가 건드리면 Lead 가 여유를 나눠 몫을 적고, 합친 트리에서 다시 잰다(F-949) ③ 읽어도 되는 루트 목록 — 상위 폴더 glob · find 는 금지 영역을 prune 한다(F-938) · 엔트리 오라클이 이름으로 가리키는 작업 폴더는 Lead 가 절대 경로로 풀어 넣고, 못 풀면 그 오라클은 Lead 가 돌린다고 적는다(F-946) · 작업 폴더 밖 회사 자료를 임시 사본으로 쓰면 보고 전에 지우고 지운 경로 수를 보고한다(F-945) · 회사 자료에서 온 사건을 fixture 로 옮길 때는 합성 이름(Sample…)으로 쓴다 — 출하 게이트 교차 축이 원천 낱말을 잡는다(F-951) ④ 워커 결과를 보존할 때 워커 index 를 바꾸지 않는다(`git add -N` 대신 `git diff` + `git ls-files --others` · F-937)

참조: `modules/uncertainty-verification.md` (Default-Deny), `modules/system-reminders.md` (T6/T7), `modules/lead-reasoning.md §1.5` (Speculation-to-Fact Fallacy).

## 스킬별 통신 패턴

스킬별 Workflow 스크립트 — fz-discover `workflows/discover-adversarial.js` · fz-plan `workflows/plan-lean2.js`(롤백 `workflows/plan-collaborative.js`) · fz-code `workflows/code-pair.js` · fz-review `workflows/review-live.js` · fz-search --deep `workflows/search-cross-verify.js` · fz-fix(복잡) `workflows/code-pair.js` mode=light (P2P 시절 통신 패턴 이력: `references/rationale.md` § 스킬별 통신 패턴)

### 개별 스킬 TEAM 모드 (핵심 패턴)

> 각 스킬 SKILL.md의 "팀 에이전트 모드" 섹션 참조.

## 단계 완료 보고 (각 단계)

사용자 보고에는 결과와 다음 행동만 적는다 — 실행 주체 · 모델 · 세션 · 하네스 지표는 작업 폴더 기록(`run_metrics.py` · 산출물 파일)으로 보낸다(F-744).

```markdown
**Step N 완료**: /fz-{skill}
**결과**: {요약}
**다음**: /fz-{next-skill} (Step N+1)
```

## 파이프라인 완료 보고

Phase 4 시각화와 동일 형식 + 각 스텝의 상태(OK/FAIL) + 다음 행동 제안.

모든 파이프라인은 `하네스 비용 후보` 칸을 더한다(`FZ_PLUGIN_ROOT` 가 비어 있으면 먼저 `scripts/resolve-plugin-root.sh` 로 해석한다) — `python3 "${FZ_PLUGIN_ROOT}/scripts/findings_candidates.py" friction --session "$CLAUDE_CODE_SESSION_ID" --since-phase4 [--wf <runId>…]`(이 파이프라인이 띄운 run 마다 `--wf`)의 후보 줄 수와 트리거(T11 · T12 · T14 · T12+T14), 그리고 `RECORD_GAP` 줄(`⚠️` 경고 수 · `0` · `미측정`). 시간 한 줄도 더한다 — friction 의 `구간 시간` 줄(이 시도 경계 뒤 벽시계 · 모델 · 도구 · 사용자 · 기타 분)을 그대로 옮기고, `전경 한도 걸림` · `조회 직렬 묶음` 이 0 이 아니면 그 수를 함께 적는다(손으로 재지 않는다 · F-1031 · F-1033). 후보가 없으면 `후보 0`, exit 2 면 `미판정`(⛔ 후보 0 이 아니다). 읽기 전용이다 — 엔트리는 Lead 가 C1 · C2 를 채울 수 있을 때만 쓴다(레지스트리 README §3).

## 세대 교체 sweep 행

⛔ **모델 세대가 바뀐 뒤 첫 Workflow 실행이면** `scripts/fz_wf_metrics.py --sweep-row --wf {runId}` 로 저장소 밖 로그 `${FZ_RUN_STATE:-~/.fz/runs}/experiment-log.md` §5.8 ⑥ 행을 만든다(규약: `experiment-log.md` 머리 문단) — 공식 문서가 세대 간 effort 이월을 금지하고 fresh sweep 을 요구한다. 손으로 옮기지 않는다(이 표가 두 달 비어 있던 원인이 **재는 주체 부재**였다)

`--sweep-row` 다음에 두 명령을 잇는다 — 둘 다 읽기 전용이다:
- `python3 "${FZ_PLUGIN_ROOT}/scripts/findings_candidates.py" sweep --ledger <규칙 원장.md> --current-gen <모델 id> --rules-file <규칙 파일>` — 규칙 원장에서 제거 시험 후보(출처 미상 · 관측 세대 미상 또는 현 세대와 다름 · 상태 '잘못된 하네스 의심' · 그 줄의 강한 말투)를 행마다 사유를 모아 낸다. 원장 머리 칸이 고정 열과 다르면 exit 2(판정 불가)
- `python3 "${FZ_PLUGIN_ROOT}/scripts/report_stale_findings.py" --root <레지스트리 루트> --current-model <공급자>/<모델 id>` — 세대 시계(`recheck_on`)를 단 obsolescence 엔트리 중 기준 세대가 현 모델과 다른 것을 '재측정 검토' 로 낸다
