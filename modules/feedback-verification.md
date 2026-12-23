# Feedback Verification — 역방향 피드백 검증 프로토콜

> **Scope of Applicability**: fz-review Phase 5.5 전용(§ 채택 기록은 Phase 5 검증 3 의 처분 줄도 담는다). 다른 스킬에서 재사용하려면 Reflection Rate 임계치와 verdict 매핑이 해당 스킬의 리뷰 단계에 부합하는지 먼저 검토해야 한다.
>
> **Purpose**: 이전 라운드의 이슈들이 실제로 해결되었는지 cross-model(GPT)로 독립 검증. Claude 자체 판단이 아닌 외부 관점으로 Reflection Rate를 산출.

---

## 절차

```bash
# 독립 스킬로 위임
/fz-gpt validate "피드백 반영 검증"
```

`/fz-gpt validate`가 수행하는 작업:
- 이전 이슈 목록 + Claude 수정 내용 + 근거를 갖춘 기각(`path:line` · 사유) → GPT에 전송
- 이슈별 해결 상태 검증 (`resolved` / `partially_resolved` / `unresolved` / `regressed` / `withdrawn` — withdrawn 은 기각 목록의 이슈를 GPT 가 거둔 것)
- Reflection Rate 계산 (계산식 canonical: `schemas/gpt_verification_schema.json`; 계산기: `scripts/reflection_rate.py`; threshold/gating 정책: `modules/cross-validation.md § Reflection Rate`):
  `(resolved × 1.0 + partially_resolved × 0.5) / (total_issues − withdrawn)`
- Issue Tracker 상태 업데이트

---

## Gate 4.5: Feedback Verified

- [ ] GPT가 이전 이슈들의 해결 상태를 검증했는가? (직전 GPT 리뷰 지적 0 · 적용 수정 0 이고 리뷰가 본 입력이 그대로면 N/A — validate 를 부르지 않는다 · 다섯 조건과 확인하지 못할 때의 실행은 `skills/fz-review/SKILL.md` Phase 5.5 생략 문단)
- [ ] Feedback Reflection Rate 판정 — `reflection_rate.py` 첫 줄의 `gate=` 칸을 먼저 읽는다(regressed 차단이 먼저 · `deferred` 는 아래 표 첫 행 · 참조: `modules/cross-validation.md § Reflection Rate threshold`)
- [ ] 새로 발견된 Critical 이슈가 없는가?
- [ ] Regressed 이슈가 없는가?

---

## 판정 기준

| `gate=` 칸 | 판정 | 다음 단계 |
|---------|------|----------|
| `gate=deferred` | 통과 아님(F-977) | N · 비율 행으로 가지 않는다 — 미룸 목록을 완료 보고와 출하 승인 질문에 싣고 묻는다 |
| `gate=vacuous` | 셀 이슈가 없다(N=0) | 비율로 판정하지 않는다 — 위 체크리스트의 나머지 칸으로 닫는다 |
| `gate=preliminary` | 판정 보류(표본 부족) | 임계로 가르지 않고 표본을 더 모은다 — `modules/cross-validation.md § Reflection Rate threshold` |
| `gate=pass` | 임계 이상 | Gate 5 통과 → Phase 7 완료 |
| `gate=fail` | 임계 미만 | Phase 6 (재수정 — 래더 한도 뒤 사용자 에스컬레이션) |

---

## 채택 기록

자료가 부족한 두 검증 층(셋째 검증 · 리뷰 단계 verify-gates)의 처분을 기계가 읽는 행으로 남긴다 — 기록기 `scripts/adoption_record.py`(작업 폴더 `adoption.jsonl` 에 처분당 한 행 · 칸 정의와 합산 규칙은 그 파일 머리). key(작업 폴더 · stage · layer · source · round)가 같으면 마지막 행만 센다 — 같은 처분을 다시 써도(복원 · 재실행 · 처분 변경) 두 번 세지 않는다. 합계는 `summary --root <폴더>` 이고 파일 0 · 유효 행 0 · 읽지 못한 폴더가 있으면 exit 2 다(통과 아님). 검증 3 의 줄도 이 절에 둔다 — `skills/fz-review/SKILL.md` 본문 상한 때문이며 검증 3 절이 이 절을 가리킨다.

- **셋째 검증 처분 뒤** (검증 3 — 지적마다 반영 · 일부 반영 · 반영 안 함을 정한 뒤 한 번 · 지적 0 이면 0 으로 쓴다 · `--round next` 가 그 작업 폴더의 다음 리뷰 회차를 센다 — 같은 처분을 다시 쓰면 add 가 찍은 그 회차 번호를 준다): `python3 "${FZ_PLUGIN_ROOT}/scripts/adoption_record.py" add --work-dir {WORK_DIR} --layer third-verification --raised {지적 수} --adopted {반영} --partial {일부 반영} --rejected {반영 안 함} --source review/self-review.md --round next`
- **리뷰 단계 verify-gates 처분 뒤** (Phase 5.5 게이트 재검증 — `--verdict-check` 를 통과한 판정을 처분한 뒤 · raised = accept 가 아닌 판정(revise · demote_to_manual) 수 · `--round` 는 그 판정이 든 GPT 라운드 번호다 — `python3 "${FZ_PLUGIN_ROOT}/scripts/gpt_rounds.py" status --artifact code --work-dir {WORK_DIR}` 의 `code/verify` → `rounds` 에서 `verify-gates:completed` 가 든 가장 큰 번호(재개 뒤에도 원장에서 다시 읽는다 · 사후 대조 재호출은 같은 라운드를 잇는다)): `python3 "${FZ_PLUGIN_ROOT}/scripts/adoption_record.py" add --work-dir {WORK_DIR} --layer review-verify-gates --raised {판정 수} --adopted {반영} --partial {일부 반영} --rejected {반영 안 함} --source gates/plan.md --round {GPT 라운드}`
- ⛔ 건너뛴 검증(`[검증 불능 — 사유]` · `[GPT 미사용 — 사유]` · `VERIFY_SKIP: none` · 미판정)은 처분이 아니다 — 쓰지 않는다. 작업 폴더가 없는 세션도 쓰지 않고 그 사실을 보고한다
- exit 1(REJECT)이면 행을 쓰지 않은 것이다 — stage 는 층이 정하고(independent-plan → plan · 나머지 둘 → review) source 는 작업 폴더 상대 경로다(절대 · `..` 거부) · stderr 사유대로 고쳐 다시 부른다

---

## 관련 모듈

- `modules/cross-validation.md` — cross-model 검증 원칙
- `modules/peer-review-tiers.md` — 피어 리뷰의 4단계 티어(구성 · 비용)
- `modules/fz-gpt-subcommands-core.md` — `validate` 서브커맨드 상세 (2026-05-27 모듈 분리로 경로 갱신)
