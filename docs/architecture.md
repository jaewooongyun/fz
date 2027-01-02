# 아키텍처

디렉토리 구조와 오케스트레이션 흐름, 멀티에이전트 실행 방식.

```
fz-plugin/
├── .claude-plugin/  plugin.json + marketplace.json
├── hooks/           hooks.json — 플러그인이 스스로 등록하는 Stop 항목 하나(gate_stop_hook.py --audit-only · 막지 않는다)
├── skills/          24개 — /fz, /fz-plan, /fz-code, /fz-review, /fz-fix, /fz-modernize ...
├── agents/          8개 — review-correctness, review-arch, plan-structure ...
├── workflows/       4개 — 네이티브 Workflow 결정적 스크립트 (discover-adversarial, peer-review, search-cross-verify, swarm)
├── modules/         59개 — gates(완료 게이트 SSOT), pipelines, cross-validation, lead-action-default, gpt-strategy, memory-guide, fz-gpt-bash-hygiene, fz-gpt-subcommands-core/aux ...
├── guides/          9개 — prompt-optimization, skill-authoring, harness-engineering, agent-team-guide, skill-testing, model-guide, model-migration, llm-references ...
├── gpt-skills/    6개 — GPT 네이티브 스킬 + Authority 인용 + Memory Lesson inline (fz-reviewer, fz-architect, fz-guardian, fz-challenger, fz-drift, fz-planner)
├── schemas/         7개 — JSON 스키마 (GPT 응답) + tool-inventory.json
├── scripts/         134개 — gate_check(완료 판정기) · gate_stop_hook(종료 차단) · fz_readers(공용 판독기) · lint 3 · gpt-exec · health-check ...
├── tests/           fixtures/gates/ — 판정기 회귀 445케이스 (22범주, 기대 exit·산출물·시간·stdout·stderr)
│                    fixtures/*/*/run.sh · fixtures/doc-freshness/run.sh 회귀 오라클(health-check 가 자동 실행) · lib/ 가짜 워크플로 런타임 ·
│                    workflows/ 완주·실패 주입 · ab/ A/B 원장 통합 · docs/ 문서 계약
├── mods/            선택형 하위 플러그인 1개(따로 설치) —
│                    fz-guard(Phase 4 승인 · 메모리만 쓴 교훈 · GPT 리뷰 없는 fz-review 턴을 훅으로 강제 · ad-hoc Agent · 셸 함정은 경고하되 반드시 실패할 명령은 첫 호출을 막음 · fail-open)
└── templates/       스킬/에이전트/CLAUDE.md 생성 템플릿
```

## 층

가이드 → 스킬(워크플로 포함) → 모듈 → 스크립트 순서로만 경로를 가리킨다. 아래 층이 위 층의 내용을 필요로 하면 그 내용을 아래로 내리고 위에서 가리킨다. 그래야 아래 층 하나를 고치거나 떼어 낼 때 위 층을 함께 열지 않아도 된다.

| 적는 꼴 | 뜻 |
|---|---|
| `정본: <경로> § <절>` | 인용이다. 지금 열지 않는다 |
| `소비자:` 뒤의 목록 | 이 내용을 쓰는 곳이다. 지금 열지 않는다 |
| `읽는다` · `따른다` · `Read` | 열어야 하면 이렇게 적는다 |

`scripts/lint_contracts.py` 의 #N18 이 거꾸로 가는 쌍을 잰다. 모듈이 스킬 · 가이드 · 하위 플러그인을, 스킬이 가이드 · 하위 플러그인을, 스크립트가 스킬 폴더의 코드 · 하위 플러그인을 경로로 가리키는 것이다. 지금 있는 쌍은 `tests/fixtures/docs/layer-allow.tsv` 에 있다. `debt` 는 줄일 것이고 `keep` 은 남길 까닭이 있는 것이다. 모듈끼리 서로 읽는 순환도 여기서 잰다. 순환은 `path` 칸에 그 순환의 길을 적은 행으로만 허용한다. 길은 `from>to>…>from` 꼴이고 이름이 가장 앞선 문서에서 시작한다. 행은 글자가 같은 순환 하나만 푼다. 다른 순환으로 바뀌면 그 행도 새 순환도 위반이다. `정본: <경로> § <절>` 과 `소비자:` 로 적은 언급은 출처를 대는 것이라 세지 않는다. 표에 없는 쌍과 순환도, 트리에서 사라졌는데 표에 남은 쌍도 위반이다. 이름만 적은 참조와 워크플로 · 에이전트의 참조는 재지 않는다.

언어에 매인 지식은 `modules/domains/<언어>/` 에 두고 `modules/stack-skill.md` 의 언어 팩 표로만 가리킨다. 그 폴더의 파일을 다른 곳에서 경로로 적으면 같은 #N18 이 막는다. 이력을 적는 문서와 시험은 뺀다.

## 오케스트레이션 플로우

```
자연어 요청
    ↓
Phase 0  Session Bootstrap ─── 인덱스, PRJ 폴더
Phase 1  Intent Analysis ───── 키워드 → intent-registry 대조
Phase 3  Pipeline ───────────── 사전 정의 파이프라인 매칭 + 검증 게이트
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
| /fz-peer-review --deep | peer-review.js | arch/quality/correctness 3-병렬 → 교차 → counter DA |
| /fz-peer-review · /fz-modernize (선택 — 독립 조각 검사) | swarm.js | 주 Workflow 반환 뒤 · 고정 트리(SHA 1개) 읽기 전용 워커 조각당 1 · 동시 ≤3 묶음 → sha/method 미기록 결과 폐기 · 1회 재스폰 → 조각당 표 1행 PASS/ISSUES/BLOCKED (≤ 2×maxFragments call · budget 가드 · 정본 사이트 `modules/workflow-contract.md` swarm 절) |

> 멀티에이전트 라운드는 각 `workflows/*.js` 가 구현한다 — 호출 수는 각 스크립트 머리 주석에 있다. 규약: `modules/workflow-contract.md`.
