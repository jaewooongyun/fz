# Code Evidence Collection

> Gather Phase에서 에이전트에게 전달할 실제 코드를 수집하는 모듈.
> 에이전트는 Bash/git show 접근 불가이므로 Orchestrator가 사전 수집한다.
> 관측 사례: diff만으로는 producer site 와 삭제 심볼의 잔존 여부를 확인할 수 없어 추론이 환각으로 이어지고 오탐이 났다.

## 목차

- [Module Role (UC-12, v4.7.1)](#module-role-uc-12-v471)
- [산출물 경로](#산출물-경로)
- [수집 절차](#수집-절차)
- [참조 스킬](#참조-스킬)
- [설계 원칙](#설계-원칙)

---

## Module Role (UC-12, v4.7.1)

- **Role**: **Producer** (raw evidence 수집 정책)
- **Consumed by**: `modules/peer-review-gates.md` Gate 4.4-A, 4.7-A (evidence 파일 소비)
- **Direction**: producer → consumer
- **Note**: peer-review-gates의 Gate 4.4-A를 trigger 조건 인용은 procedure cross-reference (dependency edge 아님). acyclic 보장.

## 산출물 경로

```
${WORK_DIR}/evidence/
├── old-new-pairs.md         — 변경 함수의 before/after 코드
├── semantic-mapping.md      — API/condition mapping의 atom-level ground truth (v4.4.0 신규)
├── producer-consumer.md     — enum/struct의 생성-소비 매핑
├── deletion-verification.md — 삭제 심볼의 잔존 참조 확인
├── base-patterns.md         — regression 판정용 base 코드 패턴
├── caller-analysis.md       — 신규/변경 init의 호출자 코드 + 참조 타입
├── convention-samples.md    — 프로젝트 내 동일 패턴 샘플 (convention 판정)
└── open-observations.md     — Lead 미판정 관찰 (인용 + 관측만 · §g)
```

## 수집 절차

⛔ **evidence 의 기본 대상은 ref 다** — `git grep <pattern> ${HEAD_REF} -- <glob>`. **작업 트리는 PR이 아니다**: 리뷰어의 트리가 PR base 와 같을 이유가 없고, 트리에 파일 자체가 없으면 grep 은 조용히 0건을 돌려준다(0건 = "없다"가 아니라 **대상 불일치**). ⛔ **ref 이름을 하드코딩하지 않는다 — Gather 가 해석한 값을 쓴다**: `${HEAD_REF}` 는 PR 리뷰면 `skills/fz-peer-review/SKILL.md` §0.5 가 fetch 한 `pr-{PR}`, 브랜치 리뷰면 그 브랜치 자체다 — `skills/fz-peer-review/scripts/gather.sh` 는 `--target (PR번호|브랜치)` 를 받고 **브랜치 모드에는 `pr-{PR}` 이 없다**. ⛔ **head 해석값은 산출물에 기록되지 않는다** — `${WORK_DIR}/base-behavior.md` 는 **base 전용**이라 거기에 head 는 없다. head 는 **Lead 가 Gather 에 넘긴 target 그 자체**이므로 호출 시점에 이미 아는 값이다 — 산출물에서 읽는 것이 아니라 그 이름을 그대로 쓴다. `${BASE_REF}` 도 `upstream/` 고정이 아니다 — `--base` 인자·PR `baseRefName`·브랜치 폴백(`feature/*`→`develop`·`hotfix/*`→`main`)으로 정해지고, PR 경로에서 로컬에 없으면 `upstream`→`origin` 순 접두가 붙고, 해석되면 merge-base 로 대체된다. **base 해석값**은 `${WORK_DIR}/base-behavior.md` 첫머리(`대상 base: …`)에 남으니 추측하지 말고 거기서 읽는다 — **merge-base 가 병기돼 있으면 그쪽**이 diff 가 비교한 원본이다(팁을 읽으면 regression↔pre-existing 이 뒤집힌다). base 대조·관례 표본이 필요한 §a·§d·§f 는 `${BASE_REF}`, 잔존 참조·호출자를 보는 §c·§e 는 `${HEAD_REF}` 다 — 아래 블록의 `pr-${PR_NUMBER}`·`upstream/${BASE_BRANCH}` 표기는 그 **자리표시자**이지 문자 그대로 쓰는 이름이 아니다. ⛔ **`${HEAD_REF}`·`${BASE_REF}` 표기 자체도 글로 쓴 자리표시자다 — 셸 변수가 아니다**: Bash 도구는 호출 사이에 셸 상태를 유지하지 않으므로 그대로 붙여넣으면 **빈 문자열로 전개**된다. ⛔ **넣을 이름이 없으면 grep 하지 않는다(fail-closed)** — 빈 ref 는 fatal 이 아니라 **작업 트리를 grep 하고 exit 0** 을 내므로 exit code 로는 잡히지 않는다(Gather 스크립트도 빈 `HEAD_REF` 를 실재하는 상태로 다뤄 `[ -n "$HEAD_REF" ]` 가드를 세 곳에 둔다). 실제 이름으로 치환한 뒤 `git rev-parse --verify <ref>` 가 통과할 때만 돌리고, 통과 못 하면 §0.5 fetch 를 먼저 하거나 사용자 에스컬레이션(`guides/skill-authoring.md` §12 L4) — 미해석 ref 로 얻은 0건은 증거가 아니다. 치환한 뒤에도 미fetch 이름은 `git grep` 이 fatal 로 0건을 내므로 **exit code 도 함께 본다** — 어느 쪽이든 **ref** 이고 작업 트리가 아니다.

⛔ **glob 은 따옴표로 감싼다** — `git grep … -- '*.swift'` · GNU `grep -r … --include="*.swift"`. zsh 는 unquoted glob 을 셸이 먼저 확장하고, 매칭 파일이 없으면 `no matches found` 로 **명령 실행 전에 중단**한다 — 출력이 비어 "0건"으로 읽히지만 grep 은 돌지도 않았다. 함정 표 정본은 `modules/cross-validation.md` § Negative-Result Gate 다.

```bash
mkdir -p ${WORK_DIR}/evidence
```

### a. 변경 함수의 old/new 코드 페어 → `evidence/old-new-pairs.md`

diff hunk에서 변경된 함수/메서드 식별 (최대 20개, diff 크기 비례).
각 함수에 대해:

```
git show upstream/${BASE_BRANCH}:${FILE} | 해당 함수 추출  → ## OLD
git show pr-${PR_NUMBER}:${FILE} | 해당 함수 추출           → ## NEW
```

함수당 최대 50줄, 총 최대 1000줄 제한.

### a2. Semantic Mapping Ground Truth → `evidence/semantic-mapping.md` (v4.4.0)

> Mapping Layer SPOF 방어. old/new mapping claim을 단순 `OldAPI → NewAPI` 한 줄로 작성하지 않고 atom-level decomposition + ground truth source 인용 의무.
> 적용 조건: refactoring PR (API rename, 패턴 변환, type substitution 등) 감지 시 **의무 작성**. row 0건 또는 artifact 부재 시 fail-closed pre-trigger 발동 — `modules/peer-review-gates.md` Gate 4.4-A 참조.

각 mapping마다 atom-level table 작성:

| # | Old API | New API | old_definition (file:line) | new_definition / callsite | normalized_atoms (old) | normalized_atoms (new) | lossy_atoms | mapping_status |
|---|---------|---------|---------------------------|---------------------------|------------------------|------------------------|-------------|----------------|
| M-001 | `OldType.method()` | `NewType.method` | `[verified: source-file:line]` | `[verified: source-file:line]` | `[A, B]` | `[B]` | `[A]` | `lossy` |

**필드 정의**:
- `old_definition` / `new_definition`: ground truth source code 인용. `[verified: file:line]` 태그 의무.
- `normalized_atoms`: boolean/composed predicate를 atom 단위로 분해 (예: `Reachable && IsWWAN` → `[Reachable, IsWWAN]`).
- `lossy_atoms`: old에 있지만 new에 표현되지 않은 atom (있으면 lossy).
- `mapping_status`:
  - `verified` — atom 1:1 일치
  - `lossy` — atom 누락 (new가 old의 일부 component 표현 못함)
  - `over-mapped` — new가 old에 없는 atom 추가
  - `unverified` — source 인용 부재 또는 contract 불명

**Verify Discipline (의무)**:
- [ ] 각 mapping row에 `[verified: file:line]` 태그?
- [ ] normalized_atoms 분해 완료?
- [ ] lossy_atoms 산출 완료 (빈 list여도 명시)?
- [ ] mapping_status 분류 완료?

**효과**: refactoring PR에서 API 의미 component 누락 (e.g., `isReachableViaWWAN() = Reachable AND WWAN` → 매핑이 `→ Cellular`로 simplified되어 Reachable 게이트 누락) 을 atom-level로 즉시 catch.

**참조**: Gate 4.4-A Mapping Fidelity Gate (`modules/peer-review-gates.md`).

### b. Producer/Consumer 매핑 → `evidence/producer-consumer.md`

diff에서 아래 패턴 감지 시 producer site 수집:
- enum case destructuring에서 `_` 사용 → throw/init site의 실제 값 수집
- 파라미터 이름 변경/제거 → 생성 site에서 해당 값의 출처 확인
- 콜백/클로저 이동 (old: cancelCallback → new: onConfirm) → 1:1 매핑 기록

형식:

| Consumer (file:line) | Pattern | Producer (file:line) | Actual Value |
|---------------------|---------|---------------------|-------------|

### c. 삭제 대상 잔존 참조 확인 → `evidence/deletion-verification.md`

diff에서 삭제된 파일/심볼 목록 추출. 각 심볼에 대해:

```bash
git grep {symbol} pr-${PR_NUMBER} -- '*.swift' '*.m' '*.h'
```

형식:

| Symbol | Deleted In | Remaining References | 센 집합(호출 · 선언 · 요구사항) | Count |
|--------|-----------|---------------------|------|-------|

Count == 0이면 "✅ 완전 제거", > 0이면 "⚠️ 잔존 {N}건"

⛔ **grep 줄 수는 호출 수가 아니다(F-913)** — `git grep` · 개인 도구 결과를 옮길 때 `func <name>` 선언 · 프로토콜 요구사항 · extension 줄을 따로 세고, '호출 N곳' 에는 호출 줄만 넣는다. 센 집합 칸에 `호출 12 · 선언 1 · 요구사항 1` 처럼 나눠 적는다.

⛔ **경계를 건넌 rename 도 대상이다(F-034)** — 모듈 · 번들 경계를 건너 옮긴 파일은 `git diff -M` 이 `R`(rename)로 묶어 삭제 목록에 안 나온다. `git diff --no-renames --name-status` 로 `D` 로 잡히는지 한 번 더 뽑아 옛 경로 · 옛 모듈 이름의 잔존도 센다.

### d. regression 이슈 base 비교용 → `evidence/base-patterns.md`

에이전트가 regression으로 판정할 가능성이 높은 변경 패턴:
- guard/validation 제거 → base에서 동일 guard 존재 여부
- void return (silent failure) → base에서도 동일 패턴 존재 여부
- withCheckedContinuation + callback → base의 동일 함수 전체 코드

형식:

| Pattern | Base Code (file:line) | PR Code (file:line) | Same? |
|---------|---------------------|--------------------|----|

### e. Caller Analysis → `evidence/caller-analysis.md`

> 관측 사례: UseCase init 선언만 보고 "올바른 패턴" 판정. 실제 caller(ViewModel)가
> `DefaultShipmentUseCase(repository: DefaultShipmentRepository())` full chain을 하드코딩하는 것을 3개 모델 모두 놓침.

PR에서 새로 생성/변경된 init, protocol, public API의 **호출자 코드**를 수집한다.
에이전트는 "선언이 올바른가"만 판단하므로, "사용처에서 어떤 타입을 알아야 하는가"를
Orchestrator가 사전에 제공해야 한다.

대상:
- 새로 추가된 init/factory (UseCase, Repository, ViewModel, Builder)
- protocol 시그니처 변경
- public/internal API 시그니처 변경
- class init · willSet/didSet 변경 → 하위 클래스 전수(Gate 4.6.5 상속 체인 입력 · 수집 조건은 `modules/peer-review-tiers.md` § Tier-Adaptive Evidence 의 `caller-analysis` 행)

수집:
0. **도구 상태** → `evidence/tools.md` 첫 줄(`scripts/check_evidence_slots.py` 가 읽는다):
   - 리뷰 대상 SHA(`target.json` 의 `sha` — PR 이면 headRefOid)에 맞춘 워크트리(`git worktree add … pr-{PR}`)에서 `activate_project` 를 부르고 `Serena: active <그 경로> @<그 트리 HEAD sha> (languages: <언어 서버 목록>)` 로 적는다. 언어 목록이 비면 언어 서버가 안 뜬 것이다 — active 로 적지 않는다
   - 대상 트리에 맞추지 못하면 `[Serena 미사용 — 작업 트리 ≠ 대상]` 처럼 사유를 적고 아래 2·3 을 `git grep … pr-{PR}` 로만 한다(⛔ 다른 트리의 Serena 결과를 근거로 쓰지 않는다)
   - ⛔ **선택 도구 상태** — 형식 `modules/tool-status.md`. 검사기는 첫 줄만 읽고, 상태가 없거나 다른 표기이거나 빠지는 단계 규칙을 어긴 첫 줄과 둘째 줄에 적은 상태를 거부한다
   - ⚠️ 번들 Serena 는 git 저장소가 아닌 폴더에서 시작하면 프로젝트 없이 뜬다(`--project-from-cwd` 실패 — F-534) — 활성화를 명시한다
   - 피어 리뷰 밖에서 참조를 탐색하는 스킬(fz-plan · fz-discover · fz-fix)도 첫 단계에 같은 첫 줄을 쓰고 `check_evidence_slots.py --profile plan|discover|fix` 로 잰다 — 대상은 `target.json` 의 `root`(세션 대상 git root) · `sha`. 에러 전파 경로를 주장하면 `evidence/error-paths.md` 에 층마다 `파일:줄` 과 코드를 인용한다(catch 층은 본문까지 — 같은 검사 ⑤ · 승격 원장 D-1)
   - `activate_project` 의 `session` 값은 `initial_instructions` 결과에서 받는다 — v2.0.0 부터 Serena 가 세션을 직접 관리해 이 값 없이는 활성화를 거부한다
   - 신뢰하지 않은 프로젝트에서는 심볼릭 링크로 들어온 파일을 보지 않는다(v2.0.0) — 링크된 소스의 결과가 0건이면 "참조 없음" 으로 읽기 전에 신뢰 설정(`trusted_project_path_patterns`)부터 확인한다
1. diff에서 신규/변경 init · protocol 요구사항 식별 (함수 시그니처 추출)
2. **호출** = `find_referencing_symbols` ∪ `git grep "TypeName(" pr-{PR} -- '*.swift'` → 호출자 파일:라인 · 대상이 프로퍼티면 `<prop> *=` 직접 대입도 세고 함수 호출 집합과의 차집합(대입으로만 바뀌는 자리)을 적는다(F-197)
3. **구현** = `find_implementations` ∪ `git grep` 전수 — 프로토콜 메서드 · 오버라이드의 conformance 구현. 하위 클래스(`: Base` · override init)는 `super.init` 에 새 파라미터를 넘기는지도 적는다. `find_referencing_symbols` 는 호출 지점만 주고 구현은 주지 않는다(F-535). 해당 없으면 `해당 없음 — <사유>`
4. 각 호출자의 해당 라인 ±5줄 추출 (default param이 있으면 호출자의 default 값도 포함)
5. 호출자가 참조하는 concrete 타입 목록 추출
6. **주입 중복(F-786)** — PR 이 새로 주입한 의존성(Builder · Dependency 프로토콜 · init 파라미터 · 저장 프로퍼티)마다: 같은 클래스가 이미 받는 의존성 중 같은 사건을 내는 값이 있는가 — 그 의존성 프로토콜의 계약 주석(`///`)과 같은 상위 화면의 다른 자식 소비자를 본다. `## 주입 중복` 절에 `| 새 의존성 (file:line) | 이미 받는 의존성 · 같은 값 (file:line) | 근거 — 계약 주석 · 다른 소비자 (file:line) |` 로 적고, 없으면 `해당 없음 — <사유>`

⛔ 파일은 `## 호출` · `## 구현` 두 절로 쓴다 — 검사기가 두 절을 보고 `TODO` 자리표시를 거부한다. 구현 탐색은 **Lead 가 한다** — 리뷰 워커는 이 슬롯을 읽는다. 워커 tools 에 Serena 도구를 더 넣지 않는다 — 이미 가진 도구의 사용 규칙은 에이전트 본문 `## Symbol tools` 블록이 정한다(측정: 2026-11 감사 때 워커의 Serena 사용은 2/345 였다).

형식:

| Declaration (file:line) | Caller (file:line) | Caller Layer | Types Caller Must Know |
|------------------------|-------------------|-------------|----------------------|

### f. Convention Sampling → `evidence/convention-samples.md`

> 관측 사례: 3/3 모델이 "UseCase default param = DIP 위반"을 major로 판정.
> 실제: AppComponent 와 여러 Builder 등 프로젝트 전체에 같은 패턴.

PR의 핵심 패턴과 **같은 패턴의 다른 모듈** 코드를 수집한다.
"교과서적으로 틀렸다"보다 "이 프로젝트에서 어떻게 하고 있는가"가 리뷰의 기준이다.

대상 (diff에서 식별, 최대 3개):
- UseCase/Repository init 패턴 (default param 유무)
- Builder/Component DI 패턴
- 데이터 변환 위치 (Repository vs Interactor vs DTO.toEntity())
- 에러 처리 패턴 (try? vs do-catch vs Result)

수집:
1. PR의 핵심 아키텍처 패턴 식별 (max 3)
2. 각 패턴에 대해 `git grep <pattern> ${BASE_REF} -- '*.swift'` → 같은 프로젝트의 다른 모듈에서 동일 패턴 2-3개 수집 (⛔ PR head 가 아니라 **base** 다 — PR 이 바꾼 파일이 표본에 들어가면 PR 이 자기 관례의 증거가 된다. `${BASE_REF}` 는 Gather 가 해석한 base 이고 `upstream/` 접두를 고정하지 않는다)
3. 패턴 일관성 판정:
   - 3+ 모듈이 동일 → "Convention" (에이전트에 전달)
   - 1-2 모듈만 → "Minority"
   - 0 모듈 → "Novel"

형식:

| Pattern | PR Code | Module A | Module B | Module C | Convention? |
|---------|---------|----------|----------|----------|------------|

⛔ 목표 구조가 선언된 리뷰(`review-perspective.md` 의 `## 목표 구조` — § h)는 표본을 목표 · 최근 추가 · 레거시로 나눠 센다. 판정 기준 = `목표`(목표 절 닻이 가리킨 참조 모듈) · `최근 추가`(목표 참조가 그 패턴을 담지 않을 때 — `target-ref/recent-additions.tsv`) — 레거시 다수는 기록만 하고 기준으로 쓰지 않는다. 최근 창을 못 재면(`review_brief.py` recent 판정 불가) 판정 기준은 `목표` 만이고, 이슈 `conventionBasis` 는 `recent: "unavailable"` + `note` 에 그 도구 줄(`review_brief: 판정 불가 — …`) 원문이다. 이슈의 `conventionBasis` 가 이 행을 옮긴다(`scripts/check_comment_worthy.py` 머리말 '목표 구조'):

| Pattern | PR Code | 목표 N:M | 최근 추가 N:M | 레거시 N:M | 판정 기준 |
|---------|---------|----------|---------------|------------|-----------|

### g. Lead 미판정 관찰 → `evidence/open-observations.md`

> 관측 사례(F-105): Lead 가 Gather 중 `suspend()` 는 `pauseAd()` + `pause()` 둘 다, `resume()` 은 `resumeAd()` 만 부르는 비대칭을 직접 보고 "확인 필요" 로 자기 TODO 에 두었다. evidence 어디에도 적지 않아 렌즈 3개와 GPT challenger 가 모두 그 지점을 보고하지 않았다 — 관측 사실은 InputHygiene 이 허용하는데 수집 절차가 시키지 않았다.

Gather 중 Lead 가 눈으로 본 이상 신호 가운데 그 자리에서 판정하지 못한 것을 적는다.

- ⛔ 형식은 **인용 + 관측**까지만이다 — `파일:줄` 과 코드, 그리고 본 사실. "~인 것 같다" · "문제로 보인다" 는 쓰지 않는다(§ InputHygiene 그대로).
- 판정 요청 문장을 붙이지 않는다 — 렌즈가 스스로 보게 두고, 렌즈가 보지 않으면 Lead 가 직접 판정한다.
- 어느 Tier 에서 요구하는지와 skip 표기는 `modules/peer-review-tiers.md` § Tier-Adaptive Evidence 의 `open-observations` 행이 정한다.

### h. 목표 구조 → `evidence/brief-check.json` · `target-ref/`

사용자가 목표 구조 노트 파일을 지정하면 Lead 가 그 본문을 `review-perspective.md` 의 `## 목표 구조` 절로 **그대로** 복사한다(요약 · 보충 금지 — 두 모델이 같은 원천을 받는다). 절차 · 명령은 아래 **브리프 절차**다(SKILL Gather 5.5 가 순서만 두고 이 절을 가리킨다).

- 줄 꼴 — 글머리 한 줄 = 한 규칙: ``- <규칙> — 닻: `<저장소 상대 경로>[:줄]`[ · `…`]``(닻 키는 `닻:` 또는 `anchor:`). `레거시` · `legacy` 로 시작하는 줄은 레거시 목록이다(닻 = 레거시 예시 경로 — 선례로 쓰지 않는다)
- 닻 검사 — `scripts/review_brief.py` check 가 리뷰 대상 SHA 의 **전체 트리**에서 닻마다 실재를 본다(Gather 의 `head/` 는 부분 집합이라 쓰지 않는다)
- ⛔ 낡은 닻(그 SHA 에 없는 경로) · 닻 없는 줄은 stderr `NOTE-STALE` 이고 `brief-check.json` 의 `stale` · `unanchored` 에 남는다 — **그 줄을 판정 근거로 쓰지 않는다**. 렌더가 리포트 `## 목표 구조 노트` 에 낡은 닻 줄을 그린다(게시 body 에는 없다)
- 목표 절의 닻 코드와 최근 추가 본문은 `review_brief.py` snapshot 이 `target-ref/tree/` 로 꺼낸다(상한을 넘으면 `target-ref/TRUNCATED`) — 선례 순서 · 판정은 `modules/review-structural-axes.md` § E

---

**브리프 절차** (Gather 5.5 — tier.txt 뒤 · 근거 슬롯 검사 전 · SKILL 에서 옮긴 원문)

tier.txt 를 쓴 뒤 · 아래 슬롯 검사 **전에** Lead 가 쓰고 잰다. 목표 절이 있거나 Tier ≥ 2 면 슬롯 검사가 `brief-check.json` 을 요구한다(목표 절 없는 Tier 0/1 은 1 만 쓰고 2 ~ 4 를 건너뛴다 — 지금과 같다). 저장소 = 리뷰 대상 저장소의 git 루트(절대) · SHA = `target.json` 의 `sha` — 저장소를 못 읽으면 `scripts/git_prep.py` tree 산출 `swarm-tree-<sha>` 를 `--tree` 로:
1. `${WORK_DIR}/review-perspective.md` — GPT 독립 첫 패스면 Tier 와 무관하게 필수(정문 `--requirement` 결속 — 없으면 10) · 원문 복사 절만: `## 요청 원문` · `## 수용 기준`(티켓 · PR 본문 원문 · 선택) · `## 리뷰 요청 관점`(사용자가 지정한 축 원문 · 선택) · `## 목표 구조`(사용자가 지정한 목표 구조 노트 파일 복사 · 선택 · 줄 꼴 `modules/evidence-collection.md` § h). ⛔ Lead 요약 · 가설 · 발견 · 예상 결함 · `requirements.md` 전문은 넣지 않는다
2. (Tier ≥ 2) `${WORK_DIR}/intent-context.md` — Workflow `args.intentContext` 로 넘길 글을 먼저 이 파일에 쓰고, 넘길 때 파일 내용을 바이트 그대로 쓴다(목표 절이 있으면 그 절을 글자 그대로 포함 · 허용 · 금지는 `modules/evidence-collection.md` § InputHygiene)
3. `review_brief.py check` — `python3 "${FZ_PLUGIN_ROOT}/scripts/review_brief.py" check --perspective "${WORK_DIR}/review-perspective.md" [--intent "${WORK_DIR}/intent-context.md"(Tier ≥ 2 필수)] --repo {git 루트} --sha {target sha} --out "${WORK_DIR}/evidence/brief-check.json"` — exit 0 ok(stderr `NOTE-STALE` = 낡은 닻 · 닻 없는 줄 — 그 규칙은 근거로 쓰지 않는다) · 1 reject(의도 글의 저장소 밖 경로 · 목표 절 대칭 누락 — 고쳐 다시) · 2 판정 불가(⛔ 통과 아님). 관점 · 의도 글을 고치면 다시 돈다(해시 결속)
4. `review_brief.py recent --repo {git 루트} --base "$(cat "${WORK_DIR}/base-sha.txt")" --out "${WORK_DIR}/target-ref/recent-additions.tsv"`(base 커밋 시각 기준 6개월 창 · exit 2 = 얕은 이력 · git 실패 — 0건이 아니다) → `review_brief.py snapshot --perspective … --repo … --sha … [--recent …] --diff {review-surface.patch — 없으면 diff.patch} --out "${WORK_DIR}/target-ref"`(목표 절의 닻 · 최근 추가 본문 — 목표 절이 없으면 본문을 꺼내지 않는다). `target-ref/` 는 GPT `--snapshot` 과 Claude 렌즈 `evidencePaths` 가 함께 받는다(입력 대칭)

## 참조 스킬

| 스킬 | 참조 이유 |
|------|----------|
| /fz-peer-review | Gather Phase 2.6에서 호출 |
| modules/peer-review-gates.md | Gate 4.4, 4.7-A에서 evidence 파일 소비 |

## 설계 원칙

- Progressive Disclosure Level 3 (필요 시에만 로드)
- 500줄 이하 유지


---

## InputHygiene — 무엇을 전달하지 않는가

> `skills/fz-peer-review/SKILL.md` § Orchestrator Bias 방지 규칙의 상세. 수집한 것을 **어떻게 포장하는가**를 정한다.

**보장**: Lead 의 가설이 판정 근거로 되돌아오지 않는다.

### `intentContext` 허용/금지

| ✅ 넣는다 | ⛔ 넣지 않는다 |
|---|---|
| PR 제목·본문·티켓 수용 기준 | 결함 가설 ("~가 빠진 것 같다") |
| 변경 대상과 대체 관계 (무엇이 무엇을 대체하는가) | 예상 영향 파일·화면 목록 |
| 참조할 가이드·컨벤션 경로(리뷰 대상 저장소 안 경로만 — 밖의 개인 지침 경로는 `review_brief.py` check 가 거부 · F-768) | 심각도 예단 ("이건 major 일 것") |

⛔ **가운데 열이 가장 새기 쉽다.** 영향 범위를 목록으로 적어 주면 렌즈가 그 목록을 되돌려주고, Lead 는 그것을 합의로 읽는다. 관측에서 렌즈 둘이 브리프에 있던 후보를 그대로 반환했고 3렌즈 동의처럼 집계될 뻔했다.

### 경로별 구현

| 경로 | 무엇을 하는가 |
|---|---|
| **Tier 2/3** | 위 표로 브리프를 검사한다. 금지 항목이 있으면 다시 쓴다 |
| **Tier 0/1** | 렌즈가 없어 오염을 *막을* 수단이 없다 → **탐지·표시**로 낮춘다 |

### Tier 0/1 — 탐지·표시

Lead 혼자 분석하므로 파일을 나눠 적어도 **같은 사람이 기억한 채 본다**. 분리는 blind holdout 이 아니라 **출처 기록**이다. 막는 대신 표시한다.

1. 분석 **전** 자신의 가설을 `${WORK_DIR}/lead-hypotheses.md` 에 적는다
2. 분석 **후** 각 발견을 그 파일과 대조한다
3. ⛔ **강등 결정식** — 가설과 겹치는 발견은 **독립 코드 증거가 없으면** `include` 로 올리지 않는다. `question` 또는 `observation` 으로 내린다

> 독립 코드 증거 = 가설에 없던 파일·심볼을 직접 읽어 확인한 것. 가설이 지목한 자리를 확인한 것은 해당하지 않는다.

### 회귀 fixture 예외

`tests/fixtures/peer-review/tier2-merge/` 는 오염된 브리프로 실행된 자료다. 병합 계약 회귀 검증에 원본 입력이 필요하므로 **이 게이트의 명시적 예외**로 둔다.

⛔ 예외는 그 하나뿐이다. 늘면 게이트가 무력해진다. fixture 의 seed 파생 항목은 `include` 가 아니라 `question`/`observation` 이 기대값이다.
