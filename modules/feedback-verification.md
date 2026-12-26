# Feedback Verification — 역방향 피드백 검증 프로토콜

> fz-review Phase 5.5 가 쓴다. 고친 줄을 만들지 않은 쪽이 다시 보고, 남은 지적이 0 이면 통과다(`modules/cross-validation.md` § Reflection Rate). 새 Claude 가 본 재확인에는 `gate=` 칸이 없다 — 아래 Gate 4.5 의 나머지 칸으로 닫는다.

---

## 절차

```bash
# 독립 스킬로 위임
/fz-gpt validate "피드백 반영 검증"
```

`/fz-gpt validate`가 수행하는 작업:
- 이전 이슈 목록 + Claude 수정 내용 + 근거를 갖춘 기각(`path:line` · 사유) → GPT에 전송
- 이슈별 해결 상태 검증 (`resolved` / `partially_resolved` / `unresolved` / `regressed` / `withdrawn` — withdrawn 은 기각 목록의 이슈를 GPT 가 거둔 것)
- Reflection Rate 계산 (계산식 canonical: `schemas/gpt_verification_schema.json`; 계산기: `scripts/reflection_rate.py`; 통과 조건: `modules/cross-validation.md § Reflection Rate`):
  `(resolved × 1.0 + partially_resolved × 0.5) / (total_issues − withdrawn)`
- 이슈별 상태를 `review/self-review.md` 의 `## Lead 처분` 표에 반영(Lead)

---

## Gate 4.5: Feedback Verified

- [ ] GPT가 이전 이슈들의 해결 상태를 검증했는가? (고친 것이 없거나 시험 · 문서만 고쳤으면 N/A — 재확인을 부르지 않는다. GPT 를 끈 세션은 새 Claude 의 재확인이 이 칸이다 — `skills/fz-review/SKILL.md` Phase 5.5)
- [ ] 남은 지적이 0 인가(다시 생긴 것도 남은 지적이다)? — GPT 재확인이면 `reflection_rate.py` 첫 줄의 `gate=` 칸(뜻: `modules/cross-validation.md` § Reflection Rate · `deferred` 는 통과가 아니다 — F-977), 새 Claude 면 닫은 목록마다 해결로 답했는가
- [ ] 재확인이 새로 낸 지적도 닫았는가(고침 · 닫음 · 물음)? 새 Critical 은 없는가?

---

## 채택 기록

자료가 부족한 두 검증 층(구조 눈 · 리뷰 단계 verify-gates)의 처분을 기계가 읽는 행으로 남긴다 — 기록기 `scripts/adoption_record.py`(작업 폴더 `adoption.jsonl` 에 처분당 한 행 · 칸 정의와 합산 규칙은 그 파일 머리). key(작업 폴더 · stage · layer · source · round)가 같으면 마지막 행만 센다 — 같은 처분을 다시 써도(복원 · 재실행 · 처분 변경) 두 번 세지 않는다. 합계는 `summary --root <폴더>` 이고 파일 0 · 유효 행 0 · 읽지 못한 폴더가 있으면 exit 2 다(통과 아님).

- **구조 눈**: Lead 가 적지 않는다 — `scripts/stage_close.py review` 가 `## Lead 처분` 표의 S 행을 세어 남긴다(고침 → adopted · 물음 → partial · 닫음 → rejected)
- **리뷰 단계 verify-gates 처분 뒤** (Phase 5.5 게이트 재검증 — `--verdict-check` 를 통과한 판정을 처분한 뒤 · raised = accept 가 아닌 판정(revise · demote_to_manual) 수 · `--round` 는 그 판정이 든 GPT 라운드 번호다 — `python3 "${FZ_PLUGIN_ROOT}/scripts/gpt_rounds.py" status --artifact code --work-dir {WORK_DIR}` 의 `code/verify` → `rounds` 에서 `verify-gates:completed` 가 든 가장 큰 번호(재개 뒤에도 원장에서 다시 읽는다 · 사후 대조 재호출은 같은 라운드를 잇는다)): `python3 "${FZ_PLUGIN_ROOT}/scripts/adoption_record.py" add --work-dir {WORK_DIR} --layer review-verify-gates --raised {판정 수} --adopted {반영} --partial {일부 반영} --rejected {반영 안 함} --source gates/plan.md --round {GPT 라운드}`
- ⛔ 건너뛴 검증(`[검증 불능 — 사유]` · `[GPT 미사용 — 사유]` · `VERIFY_SKIP: none` · 미판정)은 처분이 아니다 — 쓰지 않는다. 작업 폴더가 없는 세션도 쓰지 않고 그 사실을 보고한다
- exit 1(REJECT)이면 행을 쓰지 않은 것이다 — stage 는 층이 정하고(independent-plan → plan · 나머지 → review) source 는 작업 폴더 상대 경로다(절대 · `..` 거부) · stderr 사유대로 고쳐 다시 부른다

---

## 관련 모듈

- `modules/cross-validation.md` — cross-model 검증 원칙
- `modules/peer-review-tiers.md` — 피어 리뷰의 기본 · 깊은 실행 절차
- `modules/fz-gpt-subcommands-core.md` — `validate` 서브커맨드 상세 (2026-05-27 모듈 분리로 경로 갱신)
