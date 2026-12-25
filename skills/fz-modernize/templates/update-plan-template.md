# Update Plan v{N} Template (Phase 3)

> **사용법**: 본 템플릿을 `{WORK_DIR}/plan/update-plan.md` (v1) 또는 `update-plan-v{N}.md` (v2+)로 복사.
> **버전 패키징**: v1 → v2 (보강 + GPT risk 해소) → v3.1 (점 수정 inline)
> **승인 요건**: 사용자 Phase 4 합의 + GPT verify (횟수: `modules/cross-validation.md` § 재검증 라운드 상한).

## 0. 메타데이터 + 버전 진화

| 항목 | 값 |
|------|-----|
| 계획 일시 | YYYY-MM-DD |
| 버전 | v1 / v2 / v3.1 (GPT 정정 inline 반영본) |
| 변경 trigger | (probe + audit 결과 / 보강 / GPT risk 해소) |

### v{N-1} → v{N} 변경 요약 (해당 시)

| 항목 | v{N-1} | v{N} | 차이 |
|------|----|----|----|
| Step 1 LOC | ~ | ~ | + |
| Anti-Pattern 수 | | | |
| 출처 표기 규약 | | | |
| **합계 LOC** | | | |

## 1. Anti-Pattern Constraints (AC1-AC9)

| # | 금지 패턴 | 이유 | 검증 grep/스크립트 |
|---|----------|-----|------|
| AC1 | 본문 재구성 | 모듈 참조 깨짐 | git diff 변경 LOC > `min(200, 가이드 줄수 × 0.2)` → 알림 |
| AC2 | 기존 verified 태그 변경 | 사실 보호 | `grep -nE "verified: <protected>"` 비교 |
| AC3 | 임의 deprecation 추가 | 사용자 명시 신호 없음 | Deprecated 목록 변경 0 |
| AC4 | 출처 표기 통일성 위반 | 가독성 | 한 가이드 안 일관성 |
| AC5 | 미검증 임의 verified 처리 | 정확성 | (예: Korean tokenizer 보호) |
| AC6 | stable 가이드 본문 변경 | (예: 도서 기반) | 본문 변경 0 |
| AC7 | 새 원칙/섹션 추가 | 합의 깊이 제한 | 모든 변경 = 기존 항목 추가/교체 |
| AC8 | broken link 미감지 | 신뢰성 | xargs 병렬 스크립트 (§AC8) |
| AC9 | Tier 3 단독 verified | G 계열 과승격 | `/usr/bin/grep -nE` 스크립트 (§AC9) |

## 2. 출처 표기 규약

```
[verified: <Tier 1+2 source>]                 ← 단독 verified 가능
[verified: A1; supporting: G1]                 ← Tier 1 + Tier 3 보강
[partially-verified: G1; A1 직접 진술 없음]   ← Tier 3 only
[arxiv preprint, YYYY-MM]                      ← preprint 명시
[ICLR YYYY Oral / peer-reviewed]              ← peer-reviewed 명시
[official framework: <URL>]                    ← 회사 공식 도구
[community: <URL>]                             ← Tier 3 그대로 (verified 금지)
[미검증: <구체적 사유>]                        ← 검증 불가
```

### Tier 매핑

> **Single source**: `skills/fz-modernize/SKILL.md` §출처 표기 규약 §Tier 매핑 참조.
> 본 위치는 reference만 유지 (중복 정의 방지 — G7).

## 3. 미검증 태그 처리 분류 (audit 결과 기반)

| Line | 사실 | A1 직접 입증? | G1 supporting? | v{N} 처리 |
|------|------|-------|-------|---------|
| L{N} | "..." | ✓ / ✗ | ✓ | `[verified: A1; supporting: G1]` 등 |

## 4. Step 분해

### 변경 줄 예상 (Step 끝마다 `ac8-link-check.sh size` 가 이 표와 실제 변경 줄을 맞춘다 — 합의 1.5배를 넘으면 멈춘다)

| 파일 | 지금 | 추가 | 삭제 | 합 |
|---|---:|---:|---:|---:|
| `guides/{가이드}.md` | | | | |
| `modules/ skills/` | - | | | |

> `파일` 칸은 고치는 트리의 상대 경로(파일 · 폴더, 여럿은 공백)다. 표에 없는 파일이 바뀌면 `size` 가 exit 1 로 멈춘다 — 표에 더하거나 되돌린다.

### 약속 행 (승인본 보고서의 표 밖 산문 문장 · 목록 항목 — 한 행에 하나)

정본은 `plan/edit-table.json` 이다. 발견 행과 같은 표에 둬야 처분 대조가 함께 센다.

| 번호 | 보고서 글(그대로) | Step | 약속이 아니면 사유(`skip`) |
|---|---|---|---|
| P-1 | | | |

### Step 1: {가이드 1} 업데이트 (1순위, ~{LOC})

**작업**:
1. 미검증 태그 처리 (§3 표 기준)
2. 학술 표 보강 (Bx 추가)
3. 공식 표 보강 (Ax 추가)
4. 새 카테고리 신설 (필요 시)

**검증**: grep `\[미검증` → 의도된 N건만 남아야 함
**예상 LOC**: ~

### Step 2: {가이드 2} 업데이트 (1순위, ~{LOC})

(동일 형식)

### Step N: {기타 가이드}

(동일 형식)

### 출처 문장의 원문 조건 (Phase 5 에서 채운다 — 정본 `execute/conditions.json`)

| 번호 | 파일 | 문장 | 원문 | 원문의 조건(표본 · 난도 · 대상 · 횟수) → 문장 속 말 |
|---|---|---|---|---|
| C-1 | | | | |

## 5. 검증 게이트

### Phase 3 점검: Stress Test (Q1-Q5)

| Q | 질문 | 검증 |
|---|------|------|
| Q1 | 다중성 (N=1 vs N=많음 동일 동작?) | grep |
| Q2 | 소비자 영향 (모듈 깨짐?) | impact-scan |
| Q3 | 복잡도 이동 (다른 레이어 부담?) | LOC 비교 |
| Q4 | 경계 (Tier 1+2 합의 준수?) | Tier grep |
| Q5 | 접근 경계 (의도된 차단 실효성?) | enforcement grep |

### Phase 4 점검: GPT Verify

```
Plan v{N}을 GPT로 검증 (모델·effort: `modules/gpt-strategy.md` § 모델·effort 선택)
누적 라운드: `python3 "${FZ_PLUGIN_ROOT}/scripts/gpt_rounds.py" status --work-dir {WORK_DIR}` 출력을 적는다 (상한 도달 시 사용자 에스컬레이션)
```

### Phase 5 직전 점검: Impact Scan

```bash
python3 scripts/lint_contracts.py --only N3   # 고치는 트리의 루트에서 — Gate 6 과 같은 검사다(exit 0 이 0건이다)
# 참고 — 위 검사가 보지 않는 지난 기록(docs/)까지 훑을 때(판정에는 쓰지 않는다)
grep -rnE "guides/[^ :]+:L?[0-9]+" modules/ skills/ docs/ | grep -c . || true   # 총계 먼저 — 0 이 아니면 `| grep -c .` 를 떼고 목록을 본다
```

### Phase 6 점검: Build-Equivalent (link 검증)

`skills/fz-modernize/scripts/ac8-link-check.sh` 실행 → broken link 0건

### Phase 6 점검: 직접 근거 매트릭스

`verify/verify-evidence-matrix.md` 작성 → 25 row 자동 검증

## 6. 실행 순서 (Phase 5 · 6)

```
Phase 5-1: Step 1 → 사용자 검토 (GPT check 는 `/fz-gpt check` 로 명시할 때)
Phase 5-2: Step 2 → 사용자 검토
Phase 5-N: Step N → 가벼운 검토
Phase 6: AC8 link + Impact Scan + 최종 검토
```

## 7. 메타 안전 장치

| 장치 | 트리거 | 대응 |
|------|------|------|
| GPT 재검증 상한 (18차) | 정문 exit 19 `budget-exhausted`(횟수 정본 `modules/cross-validation.md` § 재검증 라운드 상한 — 판정과 무관하게 유효 라운드를 센다) | 사용자 에스컬레이션 |
| Scope Inflation (18차) | LOC > Plan 예상 1.5x(Step 끝 `size` exit 1) | 즉시 중단 |
| Speculation 감지 | "원본/기존/이전" | git show / Read 실측 |
| Reflection Gap (17차) | Plan stale | Phase 5 시작 전 plan 재검토 |
| Cross-model 안전망 (17차/16차) | self-review 사실 오류 | GPT 단독 발견 우선 적용 |

## 8. 다음 단계

→ Phase 4 (GPT Verify): `skills/fz-modernize/SKILL.md` Phase 4 § GPT 호출 (래퍼 exec · `gpt_review_schema`)
→ approved → Phase 5 (Execute)
→ needs_revision → v{N+1} 작성 (라운드는 정문이 센다)
→ rejected → 사용자 에스컬레이션 (v{N+1} 자동 작성 금지)
