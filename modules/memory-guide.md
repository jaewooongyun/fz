# L1 Auto Memory 관리 정책

> MEMORY.md + topic file 관리 정책과 영속 키(L2) 네이밍 · 수명. 모든 fz-* 스킬이 교훈 저장/회상 시 참조.

## 목차

- [MEMORY.md 구조 규칙](#memorymd-구조-규칙)
- [Topic File 네이밍 컨벤션](#topic-file-네이밍-컨벤션)
- [Write Policy](#write-policy)
- [Lesson Intake Decision Tree](#lesson-intake-decision-tree)
- [Tagging Convention](#tagging-convention)
- [Staleness Policy](#staleness-policy)
- [L1 ↔ L3 경계](#l1--l3-경계)
- [영속 키 (L2)](#영속-키-l2)
- [Claude Memory tool과의 관계](#claude-memory-tool과의-관계)

---

## MEMORY.md 구조 규칙

- **역할**: 인덱스 + 핵심 사실 요약 (상세는 topic file로 분리)
- **한도**: 200줄과 25KB 가운데 먼저 닿는 쪽 — 넘은 부분은 다음 세션에 실리지 않는다 [verified: https://code.claude.com/docs/en/memory 2026-12-23]. 문서는 KB 의 뜻을 적지 않는데, 관측으로는 글자 수로 세는 것으로 보인다(추론). 그래서 크기는 글자 수로 잰다: `python3 -c 'import sys; print(len(open(sys.argv[1], encoding="utf-8").read()))' MEMORY.md`. `wc -m` 은 로캘에 따라 바이트를 세므로 쓰지 않는다
- **형식**: 항목마다 한 줄 요약 + `[topic-file.md](topic-file.md)` 링크(공식 권고 — 위 페이지 · last audited: 2026-12-23 — 한도 · 형식 · ForgetEval · Memory tool 줄만)
- **금지**: 세션별 임시 상태, 미검증 추론, CLAUDE.md와 중복 정보

## Topic File 네이밍 컨벤션

```
{domain}.md — 예: peer-review-learnings.md, gpt-learnings.md
{domain}-{sub}.md — 예: prompt-optimization.md, skill-changelog.md
```

- 파일 위치: `~/.claude/projects/{project}/memory/`
- 메모리 하나에 사실 하나를 적고, 같은 주제는 색인의 한 줄로 묶는다.
- MEMORY.md에서 반드시 링크 참조.

## Write Policy

| 써야 할 것 | 쓰지 말아야 할 것 |
|-----------|----------------|
| 여러 세션에서 확인된 안정된 패턴 | 한 번의 관찰에서 나온 추측 |
| 아키텍처 결정과 그 근거 | 진행 중인 작업의 임시 상태 |
| 실전에서 검증된 교훈 (PR 리뷰 등) | CLAUDE.md에 이미 있는 정보 |
| 도구/CLI 버전 및 설정 | 일반적 프로그래밍 지식 |
| 사용자가 명시적으로 기억하라고 한 것 | 코드 스니펫 (파일 경로로 참조) |

**키잉 규칙 (교훈 서술 방식)**: 교훈은 도구·맥락 한정이 아닌 **실패 클래스**로 서술 — 같은 실패 클래스의 다른 발현에서 recall되도록. 예: "GPT 출력 head 금지" ✕ → "전수 주장 근거 수집 시 출력 잘림 금지" ○. (위 표의 도구/CLI 버전·설정 기록 항목과 무관 — 본 규칙은 교훈 제목·서술 방식만 대상)

## Lesson Intake Decision Tree

> 새 교훈 후보 발생 시 기존 principle에 manifestation 추가 vs 새 principle 분리 결정 트리.
> 목적: 단일 principle에 무관한 manifestation 강제 stuffing 차단 (GPT Q1).

| 신규 교훈 후보 | 판정 | 행동 |
|--------------|------|------|
| Same failure mode as existing principle | **merge** | manifestation row 추가 (예: `lead-action-default.md` Trigger Matrix) |
| Different mode + evidence ≥ 3 sessions | **new principle** | 별도 모듈 생성 |
| Different mode + evidence < 3 sessions | **candidate** | 5 sessions 관측 후 재판정. **활성 rule 등록 ❌** |

> ⛔ 승격(candidate→active) 임계 정본: `modules/promotion-ledger.md` § OBS-08 회고 후보(Track A · **5 sessions**). 위 ≥3은 별도 모듈 분리(new principle) 자격이지 active 임계가 아님 — 코드 태그 표기도 5세션으로 통일 (2026-07-09 D3).

**Evidence 출처**: `scripts/run_metrics.py` 행(`end --gate-issues` · `--findings`) → `scripts/fz_telemetry_report.py` 리포트의 `harness` 판정(§8 Gate 기여도). `experiment-log.md §5.4` 는 손으로 붙이던 시절의 과거 데이터로만 남는다(새 행을 붙이지 않는다). 동일 failure mode가 **별개 세션**에서 관찰돼야 1 count.

**예시**: 31/32/33 = same mode (Lead risk-aversion) → 단일 `lead-action-default.md` merge. 34차+ 후보 시 본 decision tree 먼저 실행.

## Tagging Convention

회상은 색인과 description 이 먼저이고 태그는 보조다. 태그를 쓰는 파일은 아래 꼴로 적는다.

```markdown
## 1. 교훈 제목
[skill: fz-plan, fz-code] [status: pending] [priority: P1]

교훈 내용...
```

| 태그 | 값 | 용도 |
|------|---|------|
| `[skill: ...]` | fz-plan, fz-code, fz-review 등 | 어느 스킬의 교훈인지 — 회상에서는 보조로만 본다 |
| `[status: ...]` | applied, pending, deferred | 개선 반영 여부 추적 |
| `[priority: ...]` | P0, P1, P2 | 우선순위 |

## Staleness Policy

- 30일+ 미참조 항목: `/fz-memory audit` 시 감사 대상으로 표시
- `[status: applied]` 항목: 적용 확인 후 6개월 지나면 아카이브 후보
- 아카이브/삭제는 사용자 확인 필수

### GC 평가축 (recall이 아니라 forgetting)

GC 품질은 recall/staleness만이 아니라 다음 2축으로 점검한다:
- (a) **intent-aware deletion 정확도**: 삭제해야 할 stale/모순 항목을 실제로 지웠는가
- (b) **contradiction persistence**: 모순 항목이 잔존하지 않는가

근거: *"Production failures are predominantly forgetting failures rather than recall failures, yet existing benchmarks measure only recall."* [arxiv preprint, 2026-06: 2606.15903v2 (ForgetEval) — 초록 대조 2026-12-23]

- fz 함의: `/fz-memory audit`에 "모순 탐지" 체크 1행 권고.
- MemClaw 4실패모드 중 leakage/provenance는 단일 사용자 환경이라 범위 밖 — forgetting/contradiction만 채택.

## L1 ↔ L3 경계

> **근거 — 왜 계층화가 필요한가**: 1M context window는 **safety net이지 strategy가 아니다**. Context Length Alone Hurts (EMNLP 2025 Findings) — 입력이 길어지기만 해도 LLM 5종의 성능이 13.9~85% 떨어졌다 [verified: https://arxiv.org/abs/2510.05381v1 2026-12-23 — 초록]. Intelligence Degradation in Long-Context LLMs 는 Qwen2.5-7B 한 모델의 임계(최대 길이의 40~50%)다 [verified: https://arxiv.org/abs/2601.15300v1 2026-12-23 — 초록]. 둘 다 현행 1M 모델에서 잰 값은 아니다. 따라서 L1/L3 분리는 "용량 부족 대응"이 아니라 "집중 > 분산" 원칙의 구조적 강제.

> **계층을 더 늘리지 않는 근거**: 단순한 검색 메모리가 기존 기억 벤치마크에서 복잡한 방식과 비슷했다. 기억한 규칙을 스스로 적용해야 하는 시험에서는 모두 이긴 구조가 없었다 [NeurIPS 2026 본회의(저자 표기) · arxiv 2611.22179v1]

| 계층 | 도구 | 저장 대상 | 수명 |
|------|------|----------|------|
| L1 (Auto Memory) | MEMORY.md + topic files | 영속적 사실, 교훈, 패턴 | 영구 (사용자 관리) |
| L2 (영속 키) | `fz:decision:*`, `fz:pattern:*` | 아키텍처 결정, 학습 패턴 | 영속 (기본 GC 미대상 — `/fz-memory gc --persistent` 만 사용자 확인 뒤 정리) |
| L3 (File Artifact) | 티켓 폴더 파일 | 구조화된 상세 산출물 | 세션 내 (Read로 복원) |

- L1은 **세션을 넘어 유지**되는 지식 (교훈, 패턴, 결정)
- L3는 **무제한 크기** 구조화 산출물 — L3=canonical, 위치는 `index.md` 가 가리킨다
- L2 persistent 키는 L1 승격 후보 (30일+ 유지 시 topic file로 승격 고려)
- 상세: `modules/context-artifacts.md` (L3 구조), 아래 § 영속 키 (L2)

## 영속 키 (L2)

영속 키(decision · pattern)와 임시 키(peer)의 이름과 수명이다. 세션 상태(checkpoint · session · artifact · rtm · consensus)는 키로 두지 않는다 — 복원은 티켓 폴더 파일로 한다(`modules/context-artifacts.md`). 옛 판이 쓴 그 계열 키는 `/fz-memory gc` 가 사용자 확인 뒤 지운다(그 스킬의 한 번 하는 정리 단계). 키를 저장하는 도구가 없으면 L2 없이 돈다 — 결정은 작업 폴더 `index.md` 의 결정 목록에 적고, 다음 세션까지 남길 것은 L1 의 topic file 로 올린다(`modules/tool-roles.md` 의 결정 저장)

### 키 네이밍

```
{namespace}:{category}:{identifier}
```

| 네임스페이스 | 카테고리 | 예시 | 용도 |
|------------|---------|------|------|
| `fz` | `decision` | `fz:decision:{topic}` | 아키텍처 결정사항 (영속) · 생산자 `/fz-discover` |
| `fz` | `pattern` | `fz:pattern:{name}` | 학습된 패턴 (영속) · ⛔ 생산자 없음(쓰는 절차 0) |
| `fz` | `peer` | `fz:peer:pr-{number}` | 피어 리뷰 결과 (임시) · ⛔ 생산자 없음(쓰는 절차 0) |

### 수명 (GC)

| 카테고리 | 수명 | GC 시점 |
|---------|------|---------|
| `decision` | 영속 | `/fz-memory gc --persistent` 시 30일+ 미참조 키 목록화 → 사용자 확인 후 삭제 |
| `pattern` | 영속 | `/fz-memory gc --persistent` 시 30일+ 미참조 키 목록화 → 사용자 확인 후 삭제 |
| `peer` | 임시 | 리뷰 완료 후 7일 내 삭제 권장 |

## Claude Memory tool과의 관계

**Claude Memory tool**은 API 도구다 — *"Claude requests file operations, and your application runs them."* 대화가 바뀌어도 메모리 파일이 남는다 [verified: https://platform.claude.com/docs/en/agents-and-tools/tool-use/memory-tool 2026-12-23].

**fz의 L1 (auto memory)와의 차이**:
- **Claude Memory tool**: 애플리케이션이 구현하고 저장소를 정하는 메모리(`/memories` 경로)
- **fz L1 (auto memory)**: `~/.claude/projects/*/memory/` 파일 시스템 + topic 태깅 + 세션 GC 정책 (fz 특화)
- 두 시스템은 **독립적으로 작동**하며, fz는 자체 메모리 정책을 우선한다
- 향후 Claude Memory tool 연계 어댑터 옵션 검토 가능 (현재는 별도 운영)

**현재 정책**: fz는 자체 L1/L3 (+ L2 영속 키) 유지. 이유 — (a) 명시적 정책/태깅 제어, (b) 영속 키는 있으면 쓰고 없으면 파일로 대신함, (c) fz 파이프라인 Gate 연계. **미래 전환 판단 기준**: Memory tool을 fz L2 수준 정책(태깅/GC/읽기 권한)으로 감싸는 어댑터를 만들 가치가 생기면 재검토. [미검증: 2026-04 시점 공식 문서 기반, 실사용 실측 부재]
