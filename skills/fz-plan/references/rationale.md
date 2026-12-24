# fz-plan 근거 · 이력

> SKILL.md 에서 옮긴 근거 · 이력 · 사례 문단이다(B1 · 2026-11-01). 실행 규칙은 SKILL.md 에 남아 있다 — 이 파일은 왜 그 규칙인지를 설명한다.

## 계획을 Lead 가 혼자 세우는 이유 (2026-12-24 사용자 결정)

- 계획 렌즈 셋과 병합 콜(`plan-lean2` 워크플로 `[옛 이름]`)을 걷었다. 그 렌즈만 묻던 질문은 `modules/plan-deep-planning.md` 절차 2 표 · 5c · 7 로 옮겼다 — 질문은 남고 콜만 사라졌다
- 대신 다 세운 계획을 만들지 않은 쪽이 한 번 본다(`modules/mode-gate.md`). 독립성은 여러 렌즈가 아니라 새 컨텍스트에서 나온다

## Gate 1 을 SKILL 에 남기는 이유

> 각 절차 상세는 `modules/plan-deep-planning.md` 참조. 트리밍 비저하 원칙(single source: `guides/prompt-optimization.md` §1 보충 3a)으로 Gate 1 + Why(H1)는 본 SKILL에 보존.

## verify 내부 동작

검증이 수행하는 작업:
- 계획 전송 (cross-model 검증)
- 응답 파싱
- Issue Tracker에 이슈 자동 기록
- 이슈 요약 반환

## plan-final 하나만 남기는 이유

     이유: `/fz-code` Phase 0.4 는 `plan-final.md` **하나만** 복원하고 RTM 도 그 문서 안에서 갱신된다(`modules/rtm.md`). 이전 본문과 수정 delta 를 나란히 남기면 폐기된 Step·verify 가 함께 복원돼 구현이 무엇을 따라야 할지 갈린다.

## 요약만 저장하면 안 되는 이유

     (요약만 저장하면 `/fz-code` Phase 0.4의 구조 검사가 판정 불가)

## Sprint Contract 자리 (F-468)

- Contract 는 잠정 플랜을 입력으로 받고 그 결과를 반영해 계획과 원장을 다시 만든다. 그래서 Phase 1 · 1.5 뒤, Phase 2 바로 앞이다 — Phase 2 가 합의본을 반영한 계획을 읽는다
- 2026-12-24 부터 요청할 때만 연다. 앞선 조건은 full 실행 전용이었고 그 실행 방식이 없어졌다

## 독립 플랜 기본 on (사용자 결정 Q3 · F-508 · F-577)

- 계획의 첫 GPT 호출은 독립 플랜(SKILL 1a)이고 플래그 없이 돈다 — 독립 계획이 먼저 서고 계획 대조(Phase 2)는 그 뒤의 보조다. 이것을 빼면 GPT 가 Claude 의 계획을 읽은 뒤에만 의견을 내게 된다
- 끄기는 플래그 하나다 — `--no-gpt-independent` 면 1a · 1b 가 빠지고 Phase 2 는 기본 `verify` 다
- '기본' 의 단위는 티켓이다 — 독립 계열 상한이 1 이고 1a 호출 줄의 `FZ_GPT_ARTIFACT=plan FZ_WORK_DIR={WORK_DIR}` 가 이 호출을 티켓 작업 폴더 원장에 센다. 같은 티켓에서 다시 부르면 정문 exit 19 다 — 입력이 같으면(`same-input`) 직전 독립 플랜이 답이고, 바뀌었으면(`budget-exhausted`) 1b 를 건너뛰고 기본 `verify` 로 간다
- 독립 첫 패스는 검증이 아니다 — 그 거부를 통과로도 계획의 미해결로도 적지 않고 `[독립 플랜 없음 — GPT-ROUNDS: <사유>]` 만 남긴다(`gpt_rounds.py status` 의 `plan/independent` `unresolved` 는 검증 공백이 아니다)
- 상한 · 세지 않는 실패 · 정문 거부(exit 19)의 정본은 `modules/cross-validation.md` § 재검증 라운드 상한 이다
