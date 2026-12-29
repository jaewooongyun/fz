# 언어 팩

> 언어에 매인 지식은 이 폴더 아래 `<언어>/` 에만 둔다. 팩은 없어도 되고, 없으면 그 언어의 추가 점검만 빠진다. 역할마다의 파일 이름은 `modules/stack-skill.md` § 언어 팩이 정한다.

## 팩 목록

| 언어 | 적용 조건 | 폴더 |
|---|---|---|
| swift | Swift 파일을 다루거나 CLAUDE.md 아키텍처 절이 Swift/iOS 프로젝트를 지정하는 경우 | `modules/domains/swift/` |

## 언어를 더할 때

새로 만드는 것은 아래뿐이다. 있던 스킬 · 모듈 · 에이전트 · 스크립트는 고치지 않는다.

1. `modules/domains/<언어>/pack.json` — 칸 다섯의 뜻은 `scripts/lang_packs.py` 머리에 있다. `words` 에는 코어 문서에 나오면 안 되는 그 언어의 낱말을 적는다
2. 역할 문서 — 필요한 것만 만든다. 없는 역할은 건너뛴다
3. 위 표의 행 하나 — `scripts/check_core_neutral.py` 가 폴더와 행을 맞춰 본다
4. (전용 판정이 있을 때) `scripts/pack_<언어>.py`
5. (GPT 눈에도 실을 때) `gpt-skills/<역할>/references/domain-<이름>.md` — 첫머리에 적용 조건(`> Read only when …`)과 등급 상한(`ruleSource=plugin-default` · suggestion)을 적는다. 꼴은 `scripts/check_gpt_skill_portability.py` 가 본다
