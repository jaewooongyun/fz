# Feedback Verification — 역방향 피드백 검증 프로토콜

> **Scope of Applicability**: fz-review Phase 5.5 전용. 다른 스킬에서 재사용하려면 Reflection Rate 임계치와 verdict 매핑이 해당 스킬의 리뷰 단계에 부합하는지 먼저 검토해야 한다.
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

| Reflection Rate | Verdict | 다음 단계 |
|-----------------|---------|----------|
| `gate=deferred` | 통과 아님(F-977) | N · 비율 행으로 가지 않는다 — 미룸 목록을 완료 보고와 출하 승인 질문에 싣고 묻는다 |
| N < 10 | `preliminary`(판정 보류) | 임계로 가르지 않고 표본을 더 모은다 — `modules/cross-validation.md § Reflection Rate threshold` |
| >= 80% | `pass` | Gate 5 통과 → Phase 7 완료 |
| 60% - 79% | `needs_work` | Phase 6 (재수정) |
| < 60% | `fail` | Phase 6 (재수정, 2회 후 에스컬레이션) |

---

## 관련 모듈

- `modules/cross-validation.md` — cross-model 검증 원칙
- `modules/peer-review-tiers.md` — 이슈 severity 티어
- `modules/fz-gpt-subcommands-core.md` — `validate` 서브커맨드 상세 (2026-05-27 모듈 분리로 경로 갱신)
