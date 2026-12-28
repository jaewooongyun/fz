# fz 근거 · 이력

> SKILL.md 에서 옮긴 근거 · 이력 · 사례 문단이다(B1 · 2026-11-01). 실행 규칙은 SKILL.md 에 남아 있다 — 이 파일은 왜 그 규칙인지를 설명한다.

## 출처 · 감사 기록

> **Sources (last audited: 2026-12-23 — effort 기본값 · sweep 문장과 2606.08878 초록 대조):** `platform.claude.com` prompting-claude-fable-5-2 · prompting-claude-opus-5-6 · arxiv 2606.08878 — 본문에 `[verified: …]` 인라인 표기.

## effort 이력과 공식 출발점

  > ℹ️ **effort (2026-07-25, Opus 5 / 2026-09-06 Fable 5.1 · 2026-11-16 Fable 5.2 갱신)**: 현행 배선은 전 호출 `effort: EFFORT` — Lead 세션 effort 를 args 로 전달(미지정 `xhigh` · 2026-10-19 · `modules/mode-gate.md` § effort). 공식 기본값: **Claude Code 모델 기본 `medium`(Fable 5.2 · Opus 5.6 · Sonnet 5.6 · Haiku 5.5) · Fable 5.2 API 기본 `high`** [verified: https://code.claude.com/docs/en/model-config · https://platform.claude.com/docs/en/models/overview 2026-12-23] 이고 `low`/`medium`이 비용·지연의 1차 레버 — `xhigh`는 여전히 유효 범위지만 **더 이상 문서상 출발점이 아니다**. 세대가 바뀌면 sweep 을 이월하지 않는다 — Fable 5.2 는 *"rerun your effort sweep rather than carrying over a setting you tuned on Claude Fable 5.1 or Claude Opus 5.5"* [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23], Opus 5.6 은 *"A level doesn’t produce the same amount of thinking as it does on Claude Opus 5.5, so test several on your own tasks, including `low`"* [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 2026-12-23]. ⛔ 상수 일괄 교체 금지, **fresh sweep 후** 스테이지별 차등 배정 (`modules/workflow-contract.md` § 배치·호출 규약).

## 트리거 소스

> ⛔ **Phase 1 이 읽는 트리거 소스는 `modules/intent-registry.md` 다.** 스킬 YAML 의
> `intent-triggers` 는 스킬 자체 문서이며 `fz-skill` eval 이 소비한다 — 두 곳이 어긋나면
> `/fz` 는 registry 만 보므로, **스킬을 추가·수정할 때 registry 도 함께 고쳐야 한다**.
> 담긴 것: 스킬 트리거 · 파이프라인 전용 트리거 · 구어체 보강 · Confidence 판정.
> `scripts/lint_contracts.py` #4 가 한 방향만 본다: user-invocable 스킬마다 registry 행이 있고 YAML 갈래가 그 행에 글자 그대로 있어야 한다.
> registry 에만 있는 갈래는 보지 않는다 — registry 는 구어체를 더 갖는 정본이라 양쪽 일치로 재면 맞는 차이까지 걸린다(2026-08-25 에 양쪽 일치 오라클이 부정확해 철회한 까닭).

## total-miss 에서 3.2 로 내려가지 않는 이유

⛔ **total-miss 에서 3.2 로 내려가지 않는다.** 목표 스킬 없이 `provides`/`needs` 역추적을
시작하면 임의 파이프라인이 구성된다 — `references/test-spec.md` 가 그것을 0건으로 못 박는다.

## 오케스트레이션 프롬프팅 취약성

> 워커 컨텍스트 전달 명세(무엇을 워커에 알릴지)를 팀 확정 시 재검토 — 오케스트레이션 프롬프팅은 코딩과 별개의 취약 능력 — *"average combined pass rate of only 17.2%"* [arxiv preprint, 2026-06, v2 — PerspectiveGap 2606.08878].

## 검증 게이트 용어

> **direction-challenge**: 접근 방향 자체를 도전 (PROCEED/RECONSIDER/REDIRECT 판정). fz-plan Phase 0.5.
> **stress-test**: fz-plan의 설계 스트레스 테스트(다중성/소비자/복잡도이동/경계/접근경계/이벤트스코프).
> **friction-detect**: fz-code의 구현 마찰 감지(분기폭증/코드반복/소비자판별/workaround/잔존패턴).
> **enforcement**: Plan의 Anti-Pattern Constraints 기반 금지 패턴 Grep + Module Boundary 검증. 리팩토링 파이프라인에서만 삽입.
