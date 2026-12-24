# Feedback Verification — 역방향 피드백 검증 프로토콜

> fz-review Phase 5.5 가 쓴다. 고친 줄을 만들지 않은 쪽이 다시 보고, GPT 를 켠 세션이면 Reflection Rate 로 판정한다. 새 Claude 가 본 재확인에는 Rate 가 없다(N/A) — 아래 Gate 4.5 의 첫 칸과 마지막 두 칸으로 닫는다.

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

- [ ] GPT가 이전 이슈들의 해결 상태를 검증했는가? (고친 것이 없거나 시험 · 문서만 고쳤으면 N/A — 재확인을 부르지 않는다. GPT 를 끈 세션은 새 Claude 의 재확인이 이 칸이다 — `skills/fz-review/SKILL.md` Phase 5.5)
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

자료가 부족한 두 검증 층(구조 눈 · 리뷰 단계 verify-gates)의 처분을 기계가 읽는 행으로 남긴다 — 기록기 `scripts/adoption_record.py`(작업 폴더 `adoption.jsonl` 에 처분당 한 행 · 칸 정의와 합산 규칙은 그 파일 머리). key(작업 폴더 · stage · layer · source · round)가 같으면 마지막 행만 센다 — 같은 처분을 다시 써도(복원 · 재실행 · 처분 변경) 두 번 세지 않는다. 합계는 `summary --root <폴더>` 이고 파일 0 · 유효 행 0 · 읽지 못한 폴더가 있으면 exit 2 다(통과 아님).

- **구조 눈**: Lead 가 적지 않는다 — `scripts/stage_close.py review` 가 `## Lead 처분` 표의 S 행을 세어 남긴다(고침 → adopted · 물음 → partial · 닫음 → rejected)
- **리뷰 단계 verify-gates 처분 뒤** (Phase 5.5 게이트 재검증 — `--verdict-check` 를 통과한 판정을 처분한 뒤 · raised = accept 가 아닌 판정(revise · demote_to_manual) 수 · `--round` 는 그 판정이 든 GPT 라운드 번호다 — `python3 "${FZ_PLUGIN_ROOT}/scripts/gpt_rounds.py" status --artifact code --work-dir {WORK_DIR}` 의 `code/verify` → `rounds` 에서 `verify-gates:completed` 가 든 가장 큰 번호(재개 뒤에도 원장에서 다시 읽는다 · 사후 대조 재호출은 같은 라운드를 잇는다)): `python3 "${FZ_PLUGIN_ROOT}/scripts/adoption_record.py" add --work-dir {WORK_DIR} --layer review-verify-gates --raised {판정 수} --adopted {반영} --partial {일부 반영} --rejected {반영 안 함} --source gates/plan.md --round {GPT 라운드}`
- ⛔ 건너뛴 검증(`[검증 불능 — 사유]` · `[GPT 미사용 — 사유]` · `VERIFY_SKIP: none` · 미판정)은 처분이 아니다 — 쓰지 않는다. 작업 폴더가 없는 세션도 쓰지 않고 그 사실을 보고한다
- exit 1(REJECT)이면 행을 쓰지 않은 것이다 — stage 는 층이 정하고(independent-plan → plan · 나머지 → review) source 는 작업 폴더 상대 경로다(절대 · `..` 거부) · stderr 사유대로 고쳐 다시 부른다

---

## 관련 모듈

- `modules/cross-validation.md` — cross-model 검증 원칙
- `modules/peer-review-tiers.md` — 피어 리뷰의 4단계 티어(구성 · 비용)
- `modules/fz-gpt-subcommands-core.md` — `validate` 서브커맨드 상세 (2026-05-27 모듈 분리로 경로 갱신)
