# Model Migration Guide — 모델 세대가 바뀔 때

> **Sources (last audited: 2026-12-23 — 이행 절차 축):** Tier 1 only.
>
> - **Model configuration** (Anthropic, live) — https://code.claude.com/docs/en/model-config
> - **Prompting guide of the current Lead model · "Review prompts and harnesses designed for earlier models" · "Where to start"** (Anthropic, live) — https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2
> - **Migration guide of the current worker model** (Anthropic, live) — https://platform.claude.com/docs/en/models/opus-5-6/migration-guide
> - **Skills · Memory** (Anthropic, live) — https://code.claude.com/docs/en/skills · https://code.claude.com/docs/en/memory
>
> 이 문서는 **순서와 볼 자리**만 적는다. 모델 이름 · 가격 · effort 값은 적지 않는다 — 정본은 `llm-references.md`(모델 사실)와 `model-guide.md`(fz 운용)다. 값을 여기에도 적으면 다음 세대에 고칠 곳이 하나 는다.

## 언제 읽나

아래 중 하나가 일어났을 때만 읽는다. 평소 작업에는 필요 없다.

| 신호 | 알아채는 방법 |
|---|---|
| 새 모델 출시 | 공식 모델 개요(https://platform.claude.com/docs/en/models/overview)에 `llm-references.md` 가 모르는 모델이 있다 |
| Claude Code 의 기본 모델이 바뀜 | `python3 scripts/lint_doc_freshness.py --online` 이 `cc-new-default-model` 을 낸다 |
| 별칭이 다른 모델을 가리킴 | Claude Code 를 올린 뒤 `/model` 표시가 바뀐다 |
| GPT CLI 판이 바뀜 | 설치된 GPT CLI 판이 `scripts/gpt-autoload.json` 에 없다 |
| GPT 기본 모델이 바뀜 | 모델을 지정하지 않은 새 세션에서 실제로 돈 모델을 본다. CLI 판은 그대로일 수 있다 |

## 순서

### 1. 정책 줄부터 고친다

`llm-references.md` 머리의 `모델 정책: … only` 한 줄이 현행 모델의 정본이다. 이 줄을 먼저 고치면 `lint_doc_freshness.py` 가 구세대 이름만 남은 파일을 `stale-model-ref` 로 찾아 준다. 순서를 거꾸로 하면 lint 가 옛 이름을 현행으로 보고 지나간다.

⛔ lint 는 현행 이름이 하나라도 있는 파일의 본문을 보지 않는다. 직전 판의 표시 이름과 모델 ID 를 저장소에서 grep 해 문장마다 읽는다.

⛔ 같은 머리의 `대조 기준 Claude Code` 줄은 changelog 를 실제로 대조한 뒤에만 고친다. 대조하지 않고 올리면 하지 않은 감사를 적는 것이다.

### 2. 사실을 다시 확인한다

이어질 것 같지만 이어지지 않는 값이 있다. 아래는 세대마다 다시 확인한다.

| 확인할 것 | 왜 | 볼 곳 |
|---|---|---|
| 별칭이 가리키는 모델 | 제공자, 조직 제한, fast mode 에 따라 옛 판을 가리킨다 | model-config § aliases |
| 저장해 둔 effort | 모델별로 저장된다. 새 모델에는 저장값이 없어 기본값으로 시작한다 | `/effort` · model-config § Adjust effort level |
| 사용자 설정 최상위 `effortLevel` | 최근 모델에서는 사용자 설정 파일의 이 키를 무시한다 | 같은 절 |
| 모델 기본 effort | 직전 세대와 다를 수 있다 | 같은 절의 기본값 목록 |
| 가격 · 캐시 배수 · 창 크기 | 비용 계산과 압축 시점의 근거다. 계측 스크립트의 단가표에 행이 없으면 그 모델의 비용이 빠진다 | `llm-references.md` §1.2 · `scripts/fz_telemetry_report.py` 의 `PRICES` |
| 측정 도구가 고정한 모델 | A/B 원장은 정해 둔 모델과 다른 실행을 무효로 본다. 한 번만 재면 `judge --model` 로 덮는다. 세대의 기준선을 옮길 때는 세 곳을 함께 바꾸고, 같은 이름을 적은 자체 시험과 `tests/fixtures/ab/` 도 본다 | `scripts/ab_ledger_base.py` 의 `DEFAULT_MODEL` · `experiment-log.md` 의 A/B 원장 프로토콜 · `scripts/check_ab_protocol.py` |
| 없어진 요청 옵션 | API 를 직접 부르는 코드만 해당한다 | 그 모델의 migration guide § Breaking changes |
| 데이터 보존 조건 | 조직 계약에 따라 모델을 쓰지 못할 수 있다 | 같은 문서 § Breaking changes |

fz 의 운용 선택(Lead · worker 배정, effort)은 공식 기본값이 바뀌었다는 이유로 고치지 않는다. 4단계의 측정이 있어야 바꾼다.

### 3. 옛 모델에 맞춘 지시를 찾는다

낡은 지침은 남겨 두지 않고 고친다. 지침 파일과 코드가 어긋난 과제에서 에이전트 선택의 90.1% 가 낡은 파일을 따랐다 [arxiv preprint · 심사 중, 2026-10: 2610.30571v1]. '코드가 먼저' 라는 한 문장의 효과는 연구 둘이 엇갈린다 [arxiv preprint, 2026-12: 2612.33355v1].

공식 문서는 이행 전에 이어받는 지시를 모두 읽고, 해당하는 것을 지우거나 시험하라고 한다: "Read the system prompts, skills, agent files, memory files, notes, and harness text you carry over, and remove or test what [Review prompts and harnesses designed for earlier models] describes." [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23]

목록은 세대마다 바뀐다. 새 Lead 모델의 prompting 페이지에서 이 절을 다시 읽고 아래 표를 고친다.

| 공식 목록의 항목 | fz 에서 볼 자리 |
|---|---|
| 상시 위임 지시 | `model-guide.md` 의 이행 점검 절 1번 |
| 쌓인 주의 · 메모 · 메모리 | 같은 절 2번 (절대 규칙의 범위와 이유) |
| 덜 생각하라는 지시 | 같은 절 3번 |
| 글쓰기 문체 규칙 | 같은 절 5번 |
| 모델에게 보여 주는 토큰 예산 | 같은 절 6번. `context-artifacts.md` 의 Artifact Token Budget 은 읽을 파일의 크기를 정하는 규칙이라 해당하지 않는다 |
| 앞 턴을 고치는 하네스 코드 | API 메시지를 직접 만드는 코드. fz 는 Claude Code 위에서 돌아 이런 코드가 없다 |
| "앞의 답은 끝난 것으로 보라" 는 줄 | 같은 절 7번 |

표의 끝 세 항목은 2026-12-23 에 fz 0.67.1 의 네 폴더(`workflows` 포함)와 `CLAUDE.md` 에서 찾아 해당하는 줄이 없었다.

자동 점검 명령도 있다. 결과는 후보일 뿐이라 자리마다 근거를 보고 정한다. ⛔ Gate 체크리스트 · Few-shot · 절차 Step 을 묶어서 줄이지 않는다.

| 명령 | 보는 것 | 필요한 판 |
|---|---|---|
| `/doctor prompt-audit [경로]` | 지시 파일 · 규칙 · 스킬 · 명령 · 에이전트. 요청하기 전에는 파일을 고치지 않는다 | v2.1.283 |
| `/claude-api prompt-audit` | 프롬프트 · 스킬 · 도구 설명 | v2.1.221 |
| `/claude-api harness-audit` | 반복 상한 · 하위 에이전트 · 컨텍스트 관리 코드 | v2.1.335 |

세 명령 모두 번들 `/claude-api` 스킬로 돈다. 경로를 받는다고 적힌 것은 `/doctor prompt-audit` 뿐이다. 이 명령은 `skillOverrides` 나 `disableBundledSkills` 로 그 스킬을 끈 세션에서는 쓸 수 없다. 기본 범위는 `.claude/` 와 `~/.claude/` 라서 플러그인 저장소는 경로를 넘겨야 본다. [verified: https://code.claude.com/docs/en/memory · https://code.claude.com/docs/en/skills 2026-12-23]

### 4. 잰 뒤에 바꾼다

effort 단계의 이름이 같아도 생각하는 양은 모델마다 다르다. 그래서 공식 문서는 앞 세대의 값을 옮기지 말고 다시 재라고 한다: "rerun your effort sweep rather than carrying over a setting" [verified: https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2 2026-12-23]

1. 바꾼 뒤 첫 Workflow 실행에서 sweep 행을 만든다. 명령과 이어지는 두 명령은 `skills/fz/references/details.md` § 세대 교체 sweep 행에 있다
2. effort 를 바꾸려면 `guides/skill-testing.md` §8.1 의 절차로 잰다(재실행 항목 먼저 · 비교할 값은 세션 단위로 설정 · 실행마다 실제 effort 대조). 결과가 없으면 현행 값을 둔다
3. 가장 긴 작업을 돌려 일찍 멈추는지, 필요 없는 승인을 묻는지, 위임이 지나친지 본다
4. 고칠 것은 한 번에 하나씩 넣고 효과와 토큰을 잰다

### 5. GPT CLI 판을 올릴 때

기본 모델만 바뀌었으면 `llm-references.md` 의 GPT 행(라인업 · 받는 effort)만 다시 대조한다. 호출할 모델은 세션마다 고르므로 스크립트에는 고칠 이름이 없다(`modules/gpt-strategy.md` § 모델·effort 선택). 아래는 CLI 판이 바뀔 때 한다.

GPT 호출은 격리 설정 위에서 돈다. 새 판이 설정 키를 다르게 읽으면 격리가 조용히 풀릴 수 있으므로 올리기 전에 본다.

1. 새 판을 홈 밖의 새 폴더에 따로 받는다. 전역 설치판을 먼저 바꾸지 않는다
2. `gpt_iso.py` 의 `CLI_FIXED_ARGS` 를 새 판이 받는지 본다. 모르는 `-c` 키를 0.173.0 은 경고만 하고 넘기고 0.180.0 은 오류로 끝낸다(2026-12-23 실측)
3. env 거름과 읽기 차단이 실제로 듣는지 본다. 받아들인 것과 듣는 것은 다르다
4. 대상 저장소의 `.codex/config.toml` 이 격리 값을 덮지 못하는지 본다. 격리 설정에 신뢰 줄을 일부러 넣은 시험 칸도 둔다. 그래야 `-c` 고정이 필요한 이유가 드러난다. 그 칸에서는 설정 파일에만 있는 승인 정책이 0.180.0 의 `exec` 와 `resume` 에서 `on-request` 로 덮였고, 읽기와 쓰기 차단은 유지됐다(2026-12-23 실측). fz 는 신뢰 줄을 격리 설정에 쓰지 않으므로 실제 호출에서는 생기지 않는다
5. 자동 로드 시험을 통과하는지 본다. 두 표(출하 · 사용자 로컬)에 모두 행이 없는 판이면 래퍼(`gpt-exec.sh`)가 첫 호출 전에 `gpt_iso.py autoload-probe` 를 한 번 돌리고, 실패하면 보내지 않고 멈춘다

## 끝내는 조건

- [ ] 정책 줄과 `대조 기준 Claude Code` 줄이 실제로 대조한 값이다
- [ ] `lint_doc_freshness.py` 의 새 `stale-model-ref` · `stale-model-heading` 이 0건이고, 직전 판 이름을 grep 한 줄마다 처분(고침 · 이력이라 둠)이 있다
- [ ] 3단계 표의 모든 항목에 처분(지움 · 시험함 · 해당 없음)이 있다
- [ ] effort 를 바꿨다면 §8.1 절차로 잰 결과가 있고, 바꾸지 않았다면 그렇게 적었다
- [ ] GPT CLI 판이 바뀌었다면 5단계의 확인마다 결과가 있다. 기본 모델만 바뀌었다면 GPT 행을 다시 대조했다
- [ ] 대조하지 않은 파일에는 감사 날짜를 적지 않았다

## 참조

- 모델 사실과 정책 줄: `llm-references.md`
- fz 의 모델 · effort 운용: `model-guide.md`
- 규칙을 줄일지 판단하는 원칙: `harness-engineering.md`
- 가이드 전체를 다시 대조하는 절차: `/fz-modernize`
