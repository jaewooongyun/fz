---
name: fz-memory
description: >-
  메모리 관리 + 교훈 회상. L1/L2 GC, topic file 관리.
  예: 메모리 정리해줘, 교훈 떠올려줘, 기억 정리 (비사용: 스킬 편집 →fz-skill, 문서 갱신 →fz-modernize)
user-invocable: true
argument-hint: "[audit|gc|recall|organize|remind] [--skill fz-plan] [--deep]"
allowed-tools: >-
  Read, Write, Edit, Grep, Glob,
  mcp__plugin_fz_serena__read_memory, mcp__plugin_fz_serena__write_memory,
  mcp__plugin_fz_serena__edit_memory, mcp__plugin_fz_serena__delete_memory,
  mcp__plugin_fz_serena__list_memories,
  mcp__plugin_fz_serena__find_symbol,
  mcp__context7__resolve-library-id, mcp__plugin_context7_context7__resolve-library-id, mcp__context7__query-docs, mcp__plugin_context7_context7__query-docs,
  mcp__sequential-thinking__sequentialthinking
metadata:
  provides: [memory-management, memory-recall]
  needs: [none]
  intent-triggers:
    - "메모리.*정리|메모리.*관리|메모리.*감사|교훈.*회상|기억.*떠올려"
    - "memory.*audit|memory.*gc|memory.*recall|memory.*organize|cleanup.*memory"
---

# /fz-memory - 메모리 관리 + 교훈 회상 스킬

> **행동 원칙**: L1/L2/L3 메모리를 체계적으로 관리하고, 작업 전 관련 교훈을 회상하여 같은 실수를 반복하지 않는다.

## 개요

> 서브커맨드 선택 → 실행 → 결과 보고

- 5개 서브커맨드: audit, gc, recall, organize, remind
- 3-Layer 메모리 관리: L1(Auto Memory) + L2(영속 키 — decision · pattern) + L3(티켓 폴더 파일)
- topic file 태그 기반 교훈 매칭
- 코드 유효성 검증 (심볼 조회 + Grep)
- ⛔ **선택 도구 상태**: 서브커맨드 첫 단계에 화면 한 줄로 알린다 — 형식 `modules/tool-status.md`

## 사용 시점

```bash
/fz-memory audit                    # 3-Layer 헬스체크
/fz-memory gc                       # stale 키/항목 정리
/fz-memory recall --skill fz-plan   # fz-plan 관련 교훈 회상
/fz-memory organize                 # MEMORY.md 재구성 + topic file 정리
/fz-memory remind                   # 미반영 교훈 알림
```

## 모듈 참조

| 모듈 | 용도 |
|------|------|
| modules/context-artifacts.md | L3 티켓 폴더 관리 |

---

## 서브커맨드 1: audit

3-Layer 메모리 헬스체크. 건강도를 정량 보고.

### 절차

**L1 검사**:
1. MEMORY.md 줄수 · 크기 확인 (200줄 · 25KB 가운데 먼저 닿는 쪽이 읽기 한도 vs 현재 — `modules/memory-guide.md` § MEMORY.md 구조 규칙). 크기는 글자 수로 잰다(재는 명령도 그 절에 있다)
2. topic file 목록 + 각 줄수 + 최종 수정일
3. MEMORY.md ↔ topic file **양방향** 정합성 — 끊어진 링크(MEMORY.md→없는 파일) + **orphan**(파일 존재 → MEMORY.md 미참조). orphan은 색인 추가 또는 archive 대상
4. 태그 통계: `[status: pending/applied/deferred]` 분포

**L2 검사 (영속 키 — 저장하는 도구가 없으면 건너뛰고 `[L2 건너뜀 — 도구 없음]` 을 보고에 적는다)**:
1. 영속 키 목록 조회 → 전체 키 수집
2. 영속 키(decision · pattern)를 수명 정책과 대조 (`modules/memory-guide.md` § 영속 키 (L2))
3. orphan 키 (정의에 없는 패턴) 감지 — 지난 판의 세션 상태 키(`fz:session:*` · `fz:checkpoint:*` · `fz:artifact:*` · `fz:rtm:*` · `fz:consensus:*`)는 gc 5단계(은퇴한 키 묶음 일회 정리)로 지운다
4. stale persistent 키 (30일+ 미참조) 목록

**L3 검사**:
1. {TICKET_PREFIX}-*/index.md 존재 + 정합성 확인 (예: TKT-*)
2. 완료된 파이프라인의 잔존 티켓 폴더 감지

보고: 정량 보고서 생성.

### Gate: Audit Complete
- [ ] L1/L2/L3 각 레이어 검사 완료?
- [ ] 보고서에 조치 필요 항목 명시?

---

## 서브커맨드 2: gc

L1 stale 항목 정리 제안 + L3 잔존 티켓 폴더 정리 (+ `--persistent` 면 L2 영속 키).

### 절차

1. **L2 persistent 키 GC** (`--persistent` 옵션 시):
   - `fz:decision:*`, `fz:pattern:*` 중 30일+ 미참조 키 목록화
   - 사용자 확인 후 삭제

2. **L1 stale 항목 정리 제안**:
   - `[status: applied]` + 6개월+ → 아카이브 후보 표시
   - 끊어진 링크 보고
   - 삭제/아카이브는 사용자 확인 필수

3. **L3 잔존 티켓 폴더 정리**:
   - 완료된 파이프라인의 티켓 폴더 목록
   - 사용자 확인 후 삭제

4. **승격 원장 candidate 만료 점검** (보고만 — 원장을 쓰거나 지우지 않는다):
   - `python3 "${FZ_PLUGIN_ROOT}/scripts/candidate_expiry.py" --ledger "${FZ_PLUGIN_ROOT}/modules/promotion-ledger.md"`
   - 읽는 항목은 `### L-N:` · `### P2-C:` 꼴이다. `재평가필요` 는 종결 · 연장 · 승격 판단을, `판정불가`(관측 날짜 없음)는 날짜 보강을 사용자에게 묻는다 — 3개월 재평가 규칙(`modules/promotion-ledger.md`)의 실행 지점이다(F-477)

5. **은퇴한 키 묶음 일회 정리** (지난 판이 쓰던 세션 상태 키 — 이 판은 쓰지도 읽지도 않는다):
   - 영속 키 목록 조회로 `fz:session:*` · `fz:checkpoint:*` · `fz:artifact:*` · `fz:rtm:*` · `fz:consensus:*` 키를 모아 목록을 보여 주고, ⛔ 사용자 확인 뒤에만 지운다(확인 없이 지우지 않는다)
   - `fz:decision:*` · `fz:pattern:*` 는 이 정리에 들지 않는다

### Gate: GC Complete
- [ ] 사용자 확인 항목 처리?

---

## 서브커맨드 3: recall

현재 작업에 관련된 교훈 회상 + 코드 유효성 검증.

### 절차

1. **현재 컨텍스트 분석**: 어떤 스킬이 실행될 예정인지 파악
2. **MEMORY.md 스캔**: topic file 링크 수집
3. **색인과 description 으로 찾기**: 색인 줄과 description 을 이번 일의 낱말(하려는 동작 · 도구 이름 · 화면 · 오류 글)로 찾아 그 파일을 연다. 태그가 있으면 함께 본다. 스킬 이름만으로는 찾지 않는다
4. **매칭된 교훈의 유효성 검증**:
   a. 심볼 조회(도구가 없으면 선언 꼴 `Grep`) → 교훈에 언급된 심볼이 아직 존재하는지
   b. `Grep` → 교훈에 언급된 패턴이 유효한지
   c. 라이브러리 관련 → 문서 조회로 최신 API 확인(확인하지 못하면 그 교훈은 `unverified`)
5. **유효한 교훈만 요약** (3-5줄) — 교훈마다 상태와 출처를 붙인다: `verified`(지금 코드에서 확인) · `unverified`(확인하지 못함) · `stale`(심볼 · 패턴이 없어짐)
6. **결과 주입**: 대화 컨텍스트에 적는다. 에이전트를 띄우면 그 프롬프트에 넣는다

### Gate: Recall Complete
- [ ] 관련 교훈 검색 완료?
- [ ] 유효성 검증 완료?
- [ ] 결과 전달 완료?

---

## 서브커맨드 4: organize

MEMORY.md 재구성 + topic file 분리/병합.

### 절차

1. 단계 분해 → 현재 구조 분석 + 재구성 계획 (seq 목록✗ 이면 같은 분해를 표로 직접 쓴다)
2. MEMORY.md 200줄 · 25KB(크기는 글자 수로 잰다) 한도 확인 → 초과 시 상세 내용을 topic file로 분리
3. topic file 간 중복 검사 → 병합 대상 식별
4. description 이 없는 파일과 색인에 없는 파일을 찾는다(태그는 쓰던 파일만 본다)

### Gate: Organize Complete
- [ ] MEMORY.md 200줄 · 25KB(크기는 글자 수로 잰다) 이하?
- [ ] 모든 topic file에 MEMORY.md 링크?
- [ ] 태그 정합성 확인?

---

## 서브커맨드 5: remind

이전 교훈 중 미개선 항목을 사용자에게 알림.

### 절차

1. **topic file 전체 스캔**: Grep으로 `[status: pending]` 검색 — 태그가 없는 메모는 이 목록에 들지 않는다고 결과에 적는다
2. **현재 상태 검증**:
   a. 심볼 조회 / `Grep` → 이미 수정되었는지 확인
   b. 이미 적용됨 → `[status: applied]`로 자동 업데이트
   c. 미적용 → 유지
3. **미적용 항목 스킬별 그룹핑**
4. **사용자에게 AskUserQuestion으로 보고**:
   ```
   이전 교훈에서 발견된 미반영 개선점 N건:
   - fz-plan: {설명} (peer-review-learnings.md)
   - fz-code: {설명} (peer-review-learnings.md)
   처리하시겠습니까?
   ```

### Gate: Remind Complete
- [ ] pending 항목 전수 검색?
- [ ] 자동 업데이트 완료 (이미 적용된 항목)?
- [ ] 사용자에게 미반영 항목 보고?

---

> 테스트 케이스 · 시나리오: `references/test-spec.md` (§ SKILL.md 에서 옮긴 테스트 케이스)

## Boundaries

**Will**:
- L1/L2/L3 메모리 헬스체크 및 정리
- topic file 태그 기반 교훈 회상
- 코드 유효성 검증 (심볼/패턴)
- MEMORY.md 재구성 + topic file 정리

**Will Not**:
- 코드 구현 (→ /fz-code)
- 코드 리뷰 (→ /fz-review)
- 계획 수립 (→ /fz-plan)
- 영속 키 스키마 변경 (→ memory-guide.md § 영속 키 (L2) 수정)

## 에러 대응

| 에러 | 대응 | 폴백 |
|------|------|------|
| 영속 키 도구 없음 · 연결 실패 | L1만 검사 (L2 건너뛰기) | 수동 관리 안내 |
| topic file 없음 | MEMORY.md만 검사 | organize 제안 |
| 심볼 조회 없음 · 실패 | 선언 꼴 `Grep` 으로 유효성 검증 | 교훈을 `unverified` 로 표시해 전달 |

## Completion -> Next

- audit → gc 제안 (stale 항목 발견 시) + **organize 제안 (MEMORY.md 200줄 근접/초과 또는 orphan 발견 시)** — 제안만, auto-force ❌(40차)
- gc → 완료 보고
- recall → 현재 파이프라인 계속 진행
- organize → audit 제안 (결과 검증)
- remind → 개선 작업 제안 (fz-plan/fz-code)
