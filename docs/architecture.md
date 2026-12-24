# 아키텍처

디렉토리 구조와 오케스트레이션 흐름, 멀티에이전트 실행 방식.

```
fz-plugin/
├── .claude-plugin/  plugin.json + marketplace.json
├── hooks/           hooks.json — 플러그인이 스스로 등록하는 Stop 항목 하나(gate_stop_hook.py --audit-only · 막지 않는다)
├── skills/          22개 — /fz, /fz-plan, /fz-code, /fz-review, /fz-fix, /fz-modernize ...
├── agents/          8개 — review-correctness, review-arch, plan-structure ...
├── workflows/       4개 — 네이티브 Workflow 결정적 스크립트 (discover-adversarial, peer-review, search-cross-verify, swarm)
├── modules/         51개 — gates(완료 게이트 SSOT), pipelines, cross-validation, lead-action-default, gpt-strategy, memory-guide, fz-gpt-bash-hygiene, fz-gpt-subcommands-core/aux ...
├── guides/          10개 — prompt-optimization, skill-authoring, harness-engineering, agent-team-guide, skill-testing, model-guide, model-migration, llm-references ...
├── gpt-skills/    6개 — GPT 네이티브 스킬 + Authority 인용 + Memory Lesson inline (fz-reviewer, fz-architect, fz-guardian, fz-challenger, fz-drift, fz-planner)
├── schemas/         8개 — JSON 스키마 (GPT 응답 7 · Issue Tracker 1) + tool-inventory.json
├── scripts/         122개 — gate_check(완료 판정기) · gate_stop_hook(종료 차단) · fz_readers(공용 판독기) · lint 3 · gpt-exec · health-check ...
├── tests/           fixtures/gates/ — 판정기 회귀 326케이스 (21범주, 기대 exit·산출물·시간·stdout·stderr)
│                    fixtures/*/*/run.sh · fixtures/doc-freshness/run.sh 회귀 오라클(health-check 가 자동 실행) · lib/ 가짜 워크플로 런타임 ·
│                    workflows/ 완주·실패 주입 · ab/ A/B 원장 통합 · docs/ 문서 계약
├── mods/            선택형 하위 플러그인 2개(따로 설치) — fz-compact(bg 세션 로컬 마스킹 압축) ·
│                    fz-guard(Phase 4 승인 · 메모리만 쓴 교훈 · GPT 리뷰 없는 fz-review 턴을 훅으로 강제 · ad-hoc Agent 는 경고 · fail-open)
└── templates/       스킬/에이전트/CLAUDE.md 생성 템플릿
```

## 오케스트레이션 플로우

```
자연어 요청
    ↓
Phase 0  Session Bootstrap ─── 인덱스, PRJ 폴더
Phase 1  Intent Analysis ───── 키워드 → intent-triggers 매칭
Phase 2  실행 모드 ───────────── STANDARD / BATCH / LOOP
Phase 3  Pipeline ───────────── 19개 파이프라인 매칭 + 검증 게이트
Phase 4  User Confirmation ─── 시각화 → 승인
Phase 5  Execute ────────────── 스킬 체인 실행 + Gate 검증
    ↓
완료: GC → 다음 행동 안내
```

## 만드는 쪽과 보는 쪽

```
Lead ─── 계획 · 구현 · 수정을 끝까지 한다
    │
    ├── 코드 눈 1명 ─── GPT. 끄거나 못 쓰면 새 컨텍스트 Claude(fz:review-correctness)
    ├── 구조 눈 1명 ─── 구조 신호가 있을 때만(fz:arch-lens) · 코드 눈과 동시에
    └── 고친 줄만 한 번 더 ─── 시험 · 문서만 바뀌었으면 생략
```

정본은 `modules/mode-gate.md` 다. 계획도 같은 방식으로 한 명이 본다(GPT 또는 fz:plan-structure).

## 깊은 실행 — 네이티브 Workflow

```
Lead ─── Workflow({scriptPath}) 호출 + 반환 통합 + Gate 실행
    │
    └── workflows/*.js ─── 결정적 스크립트가 stage 오케스트레이션
        agent(agentType: 'fz:plan-structure', schema) → 스키마 강제 JSON 반환
        데이터는 스크립트 경유 (P2P 통신 유실·팀 정리 실패가 구조적으로 불가능)
```

| 스킬 | 스크립트 | 구조 |
|------|---------|------|
| /fz-discover --deep | discover-adversarial.js | 렌즈 3 fan-out → 병합 → 비용 평가 |
| /fz-search --deep · /fz-pr-digest | search-cross-verify.js | 심볼/패턴 독립 병렬 → 교차 FP 제거 → 병합 |
| /fz-peer-review | peer-review.js | arch/quality/correctness 3-병렬 → 교차(Tier 2 는 트리거가 발화할 때 · `--deep` 은 늘) → counter DA(`--deep` 만) |
| /fz-review · /fz-peer-review · /fz-modernize (선택 — 독립 조각 검사) | swarm.js | 주 Workflow 반환 뒤 · 고정 트리(SHA 1개) 읽기 전용 워커 조각당 1 · 동시 ≤3 묶음 → sha/method 미기록 결과 폐기 · 1회 재스폰 → 조각당 표 1행 PASS/ISSUES/BLOCKED (≤ 2×maxFragments call · budget 가드 · 정본 사이트 `guides/skill-authoring.md` §12 swarm 절) |

> 멀티에이전트 라운드는 각 `workflows/*.js` 가 구현한다 — 호출 수는 각 스크립트 머리 주석에 있다. 규약: `guides/skill-authoring.md` §12.
