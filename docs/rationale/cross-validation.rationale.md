# modules/cross-validation.md — 옮긴 근거 · 이력

> 아래는 2026-12-24 에 `modules/cross-validation.md` 에서 옮겼다. 규칙은 원문에 그대로 있다.

## 외부 모델 포함 원칙 · 다관점 반성 — 논문 근거

> - X-MAS(arxiv 2505.16997) — **이종 모델 조합이 동종보다 우수** (MATH 최대 +8.4% — chatbot 전용 구성 · AIME +47% — chatbot 과 reasoner 를 섞은 구성) [verified: https://arxiv.org/abs/2505.16997v1 2026-12-23 — 초록]
> - VeriGuard(arxiv 2510.05156) — **dual-stage verification** — 오프라인에서 정책을 검증하고, 실행 전에 행동마다 감시하는 두 단계 구조(단일 검증과 견준 결과는 초록에 없다) [verified: https://arxiv.org/abs/2510.05156v1 2026-12-23 — 초록]. fz의 ✓ stress-test + ✓ gpt check 2단계와 구조적 정합
> 이론 근거: MAR — 여러 페르소나 토론자가 만든 반성이 단일 LLM 의 반성보다 정확도가 높았다(HotPotQA 47% EM · HumanEval 82.7%) [verified: https://arxiv.org/abs/2512.20845v2 2026-12-23 — 초록].

## 이론 근거 — Heterogeneity + Blind-spot Complementarity (T1-E)

> fz의 GPT 교차 검증은 "debate / adversarial review" 프레임이 아닌 **"Self-preference bias 상쇄 + 이종 blind spot 보완 + Generator≠Evaluator 강제"** 프레임으로 이해.

### 4 메커니즘

| 메커니즘 | 출처 | fz 적용 |
|---------|------|--------|
| **Self-preference bias 상쇄** | 2025 LLM-as-Judge 연구 다수 — 같은 모델이 자기 출력을 우호적으로 평가 | Generator (Claude) ≠ Evaluator (GPT) 강제. fz-gpt `verify`/`check`가 이 분리의 구체화 |
| **이종 blind spot 보완** | MoA "collaborativeness" (Wang 2024, ICLR 2025 Spotlight, +7.6pp AlpacaEval) | Claude family blind spot을 GPT family가 catch |
| **Generator≠Evaluator 강제** | Anthropic, Harness Design for Long-Running Apps — 자기 채점은 후하게 기운다(*"agents reliably skew positive when grading their own work"*) · 생성과 판정을 나누는 것이 강한 지렛대(*"proves to be a strong lever"*) [verified: https://www.anthropic.com/research/harness-design-long-running-apps 2026-11-16]; fresh-context 검증자는 self-critique 보다 나은 경향(*"tend to outperform self-critique"*) [verified: platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5 2026-11-16] | 만들지 않은 쪽이 한 번 본다 — GPT, 못 쓰면 fresh-context Claude(self-review blind spot(23차)을 부분 보강 — 동종 한계 명시 · `modules/mode-gate.md`). 결정론적 도구 호출(Q-OBSERVE 경량)은 늘 한다 |
| **Position bias 회피** | Order effect on judgment (LLM-Judge 연구) | T1-G ensemble: 출력 randomize + Source label anonymize (CP-1 Step 3 규칙 5/6/7) |

### "Debate 프레임" 회의론 (X-3 기각 근거)

ICLR 2025 Blogposts: Debate 효과 대부분이 **majority voting**으로 환원됨. "Adversarial debate"가 아닌 **"이종 모델 다관점 + Lead 종합"** 프레임이 학술적으로 더 정확. fz는 X-3 ("Debate 확장")을 기각하고 본 프레임 채택.

### 적용 가이드

- **fz-gpt 모든 서브커맨드** = Generator≠Evaluator 분리 구현체
- **T1-G ensemble** = MoA-Lite 2-layer 를 **설계 목표**로 둔다 — 기본 흐름은 GPT 를 한 번 부르므로 구현돼 있지 않다. 질문 틀이 다른 GPT 호출(다각도)은 실험 kind(`scripts/gpt-kinds.json` · `--experimental`)로만 돌며 측정(E1) 뒤에 기본값을 정한다
- **η-1** = Position bias 회피의 prompt-level 강화
- **Reflection Rate 측정** = 이종 blind spot 보완 효과 정량화 (T1-B §5.5 schema)
