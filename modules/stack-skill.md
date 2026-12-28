# 스택 스킬 — 부르기 · 읽을 참조 · 판정 칸

> fz-plan · fz-code · fz-review 의 `## 스택 스킬` 절이 가리키는 정본이다(F-1016). `## 언어 팩` 표는 모든 스킬 · 에이전트 · 스크립트가 쓴다. 스킬마다 다른 것은 워커 전달 통로 한 문장뿐이라 그 문장은 각 SKILL.md 에 남는다.

## 언어 팩

언어에 매인 지식은 `modules/domains/<언어>/` 에 둔다. 다른 문서와 스크립트는 그 파일을 직접 가리키지 않고 이 표의 역할 이름으로 가리킨다. 지금 다루는 파일의 언어가 표에 없으면 그 역할은 건너뛴다(막지 않는다).

| 역할 | 담은 것 | Swift(`.swift`) |
|---|---|---|
| 플러그인 참조 | 알려진 짝 · 최소 타겟 · 자동 감지 트리거 · 역방향 감지 트리거 | `modules/domains/swift/plugin-refs.md` |
| 계획 전 점검 | 계획에서 막을 안티패턴 — fz-plan Phase 1.5 | `modules/domains/swift/anti-pattern-preblock.md` |
| 구현 전 감지 | 계획에서 찾을 위험 token — fz-code Phase 0.5 | `modules/domains/swift/pattern-detection.md` |

언어를 더할 때는 폴더 하나와 이 표의 열 하나를 더하고, 아직 Swift 로 정해 둔 자리를 함께 고친다.

- 파일 확장자 `.swift` — `scripts/risk_scan.py` 의 `plugin_refs`(감지 표를 대는 파일) · `scripts/check_evidence_slots.py` 의 검증 5 판정(View 를 찾는 파일)
- 표지 `[Swift]` 와 그 조건 문구 — `scripts/check_gpt_skill_portability.py` · `scripts/measure_constraint_load.py`
- fz-plan Phase 1.5 · fz-code Phase 0.5 의 제목과 발동 조건

## 1. 부르기

상태 줄(`modules/tool-status.md`)의 `스택 스킬` 에 적힌 스킬이 지금 다루는 코드의 언어 · 프레임워크를 다루면, 그 코드를 다루기 전에 Skill 도구로 한 번 부른다. `없음` 이면 부르기 · 2 · 3 을 건너뛴다(막지 않는다). Swift 파일을 다루면 `스택 스킬` 이 `없음` 이어도 플러그인 참조 문서의 알려진 짝 · 최소 타겟 · 역방향 감지 트리거를 읽는다.

## 2. 읽을 참조 — 대상 토큰 × 감지 표

부른 스킬의 참조(주제 파일)는 지금 필요해 보이는 것만 고르지 않는다. 대상 토큰을 플러그인 참조 문서의 `## 자동 감지 트리거` 표에 대고, 맞은 행의 `참조 항목` 을 모두 읽는다(F-1016 — API · 애니메이션 참조만 골라 갱신 빈도 축이 한 번도 열리지 않았다).

| 스킬 | 대상 토큰 |
|---|---|
| fz-plan | 쓰기 범위 파일의 지금 코드와 계획이 더할 코드 |
| fz-code | Step 이 바꾼 줄(추가 줄) |
| fz-review | 리뷰 diff 의 추가 줄 — 검사기와 같은 판독(`scripts/risk_scan.py` 의 hunk 판독 · `plugin_refs`) |

## 3. 판정 칸 — `## 스택 스킬 판정`

읽은 참조의 점검 항목(요약 체크리스트 등)을 대상 코드에 대 보고, 그 스킬의 산출물에 칸을 남긴다 — fz-plan 은 계획(`plan-final.md`) · fz-code 는 Step 산출물(`code/step-N.md`) · fz-review 는 리뷰 산출물(`review/self-review.md`).

```markdown
## 스택 스킬 판정
- 호출: swiftui-expert:swiftui-expert-skill

| 참조 | 항목 | 판정 |
|---|---|---|
| performance-patterns | 제스처마다 바뀌는 상태를 화면 함수가 읽는가 | hit |
| state-management | 상태 소유자가 하나인가 | clear |
```

- 판정은 `hit`(걸림 — 이슈 · 계획 항목 · 고칠 것으로 옮긴다) · `clear`(대 봤고 걸리지 않음) 둘뿐이다. 감지 표가 고른 참조마다 한 행 이상 둔다
- `호출:` 줄은 실제로 부른 스킬 이름이다. 리뷰 지적을 고치며 새 주제가 들어오면(예: 화면 코드에 `@MainActor` 를 처음 더함) 그 주제의 스킬을 다시 고르고 부른다 — 검사기는 고친 줄(`review/fix.patch`)까지 읽는다(F-1324)
- 리뷰 칸은 검사기가 잰다 — fz-review 완료 절의 `check_evidence_slots.py --review-artifact`. 감지 표 토큰이 맞고 `스택 스킬` 이 `없음` 이 아니면, 칸이 없거나 · 걸린 스킬의 `호출:` 줄이 없거나 · 행의 판정이 둘 밖이거나 · 상태 줄에 이름이 있는 스킬(플러그인 참조 문서 각 절의 `**호출**`)이 맡는 참조가 행에서 빠지면 exit 1 이다. 계획 · 구현 칸은 검사기가 없다 — 같은 변경의 리뷰 칸이 검사기 아래에서 다시 판정된다
