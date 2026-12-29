# Uncertainty-Aware Verification

> 기술적 주장의 확실성을 평가하고, 불확실하면 검증 도구로 확인하는 하네스 원칙.
> 참조: guides/harness-engineering.md — Adapters, Guardrails, State Semantics
> 적용: 모든 워커 · Lead 의 기술적 주장(Default-Deny) — 에이전트 Verification 절 · 스킬 Brief 가 이 모듈을 근거로 인용한다. v3.8 에 Transformation Spec 경로에서 시작해 확장됐다(F-484).

## 목차

- [Default-Deny 원칙](#default-deny-원칙)
- [Verification Cost Tiers](#verification-cost-tiers)
- [언어별 추가 근거 (언어 팩)](#언어별-추가-근거-언어-팩)
- [Evidence Source Priority](#evidence-source-priority)
- [주장과 측정의 대조](#주장과-측정의-대조-p2-i--f-292--f-293)
- [Verification Protocol (Heavy)](#verification-protocol-heavy)
- [문서 조회 활용 (확장)](#문서-조회-활용-확장)
- [Memory Feedback Loop](#memory-feedback-loop)
- [설계 원칙](#설계-원칙)

---

## Default-Deny 원칙

다음 영역의 기술적 주장에 `[verified: source]` 태그가 **없으면 자동 unverified**:

1. **Transformation Spec 기술적 주장** (v3.8 도입)
2. **Peer-review mapping/equivalence claim** (v4.4.0 도입 — 좁은 확장)
   - 적용 대상 문장 패턴: `"A는 B와 동일"`, `"X가 Y로 대체됨"`, `"기존 조건 보존"`, `"behavior equivalent"`
   - 태그 형식: `[verified: semantic-mapping.md M-XXX + source lines]`
   - 적용 범위: `${WORK_DIR}/evidence/semantic-mapping.md`의 mapping row + agent finding의 동등성 주장
   - 전역 확대 금지 — 본 좁은 영역에만 적용

fz-code BEC에서 [verified] 없는 주장은 구현 전 검증 강제 (fail-closed).
fz-review 4-K에서 "기술적 주장인데 근거 태그 없음" = violation.
fz-peer-review Gate 4.4-A에서 mapping claim의 [verified] 부재 = `mapping_status=unverified` (v4.4.0).

> "모르면 보수적으로. 알면 증거와 함께."
> LLM이 "확실하다"고 주장하는 것은 증거가 아님. 검증 도구의 출력만이 증거.

## Verification Cost Tiers

| 등급 | 적용 대상 | 검증 요구 |
|------|----------|----------|
| **Heavy** | 스레드 모델 변경, API 계약 변경 (omit vs default) | 3단계: API 문서 근거 + downstream 전수 + 해당 언어 문서 |
| **Light** | 일반 기술적 주장 (비동기 여부, 스레드 안전성 등) | 코드 확인 + 1개 신뢰 소스 |
| **Skip** | 코드에서 직접 확인 가능한 사실 | Read/Grep 결과만 |

Heavy 트리거: Transformation Spec의 "실행 스레드" 또는 "요청 파라미터" 항목.

## 언어별 추가 근거 (언어 팩)

> 발동: 지금 다루는 언어의 팩에 `기술 주장의 필수 근거` 절이 있을 때(`modules/stack-skill.md` § 언어 팩의 플러그인 참조 문서), 그 언어 · 프레임워크의 기술 주장 시. 일반 Heavy/Light/Skip Tier 위에 더하는 층이다.
>
> ⛔ **일반 Tier 를 약화하지 않는다(additive)**: 일반 Heavy Tier(스레드 모델/API 계약)의 3단계는 그대로 모두 충족하고, 그 절이 주장 유형마다 정한 근거의 인용을 더한다 (택1이 아님).

그 절이 정한 근거 중 하나라도 `[verified: ...]` 태그로 인용하지 않은 주장에는 Default-Deny 를 적용한다 (unverified로 간주, 구현/리뷰 차단). 팩이 없으면 일반 Tier 만 쓴다.

**Heavy** = `[verified: 공식 문서]` 또는 `[verified: 빌드]` 또는 `[verified: 코드 L{N}]` 태그 의무.
**Light** = 1개 신뢰 소스 인용.
**태그 없음** = Default-Deny → 해당 주장 unverified, fz-code BEC에서 차단.

## Evidence Source Priority

| 우선순위 | 소스 | 태그 | 신뢰도 |
|:--------:|------|------|:------:|
| 1 | 실제 코드 (`Read` · `Grep` · 심볼 도구) | `[verified: 코드 L{N}]` | 최고 |
| 2 | 테스트/빌드 결과 | `[verified: 빌드]` | 높음 |
| 2.5 | 런타임 아티팩트 (로컬 캐시 · `--help` · 서버 응답 · 설치본 파일) | `[verified: runtime]` | 높음 |
| 3 | 공식 문서 (문서 조회 도구 · 문서 페이지 · 플러그인) | `[verified: 공식 문서]` | 중간 |
| 4 | 훈련 데이터 | **태그 없음 = unverified** | 최저 |

> 우선순위 1-2는 직접 인정. 3은 문서 내용에 따라 판단. 4는 항상 unverified.

- **런타임 > 문서(F-141)** — enum · 플래그 값을 코드 가드에 넣을 때는 runtime 이 doc 을 이긴다. 문서가 '없다' 고 한 것은 확인 실패이지 부재가 아니다 — 로컬 런타임(캐시 · `--help`)을 한 번 본다
- **획득 경로 축(F-138)** — 출처의 권위와 별개로 그 내용을 어떻게 얻었는지 적는다: raw(원문 · 실행 출력을 직접 읽음) 또는 summary(요약 계층 — 웹 페치 요약 · 에이전트 보고 · 검색 스니펫). 태그는 `[verified: official · raw]` 꼴이다. ⛔ 규칙 · 수치 · 행동 지침을 바꾸는 인용은 raw 대조 필수다 — summary 만으로는 `[미검증: 요약 계층]` 으로 둔다

## 주장과 측정의 대조 (P2-I · F-292 · F-293)

- **주어 대조(F-292)** — 측정을 인용하기 전에 주장의 주어와 측정의 주어가 같은지 맞춘다. '완료됐다' 를 '0건 · 파일 존재' 같은 대리 오라클로 재면 대리값은 참인데 주장은 거짓일 수 있다
- **계정 상태 셋(F-1305)** — 외부 저장소를 읽는 안내 명령을 시험할 때는 계정 상태 셋(볼 수 있음 · 로그인 안 함 · 로그인했지만 안 보임)을 모두 채운다. 로그인 검사는 권한을 보지 않는다. 앞 검사는 뒤 명령과 같은 자원을 묻는다
- **술어 대조(F-293)** — 큰 수가 나와도 표본을 열어 본다. 걸려서는 안 되는 대조 셀(일반 문장 · 무관한 파일)을 함께 돌려 술어가 과매칭하지 않는지 본다 — 대조 심볼은 거짓 음성 방향뿐 아니라 거짓 양성 방향에도 둔다

## Verification Protocol (Heavy)

예외를 주장하려면 3가지 모두 충족:

1. **API 문서 근거**: "{프레임워크} {API} observer thread" 로 문서를 조회해 스레드 보장을 확인한다. 문서 조회 도구가 없으면 설치본의 헤더 · 소스, 공식 문서 페이지, 작은 실행 시험의 차례로 대신한다(`modules/tool-roles.md`). ⛔ 대신하는 것은 이 1번뿐이다 — 2번과 3번은 그대로 요구한다
2. **Downstream 전수 확인**: Grep → subscriber/observer 수집 → 모든 consumer thread-independent
3. **해당 언어 문서 참조**: 해당 언어의 공식 동시성 문서 또는 그 언어의 플러그인(있을 때)에서 패턴 스레드 특성 확인

하나라도 미확인 → Zero-Exception 기본값 유지.

## 문서 조회 활용 (확장)

| 상황 | 조회 | 목적 |
|------|------|------|
| (기존) 원본 API 확인 | "{라이브러리} {API} callback thread" | 원본 동작 |
| ⛔ (신규) After API 예외 주장 | "{라이브러리} {API} observer thread" | downstream 스레드 |
| ⛔ (신규) 파라미터 omit 의미 | "{API} optional parameter omit behavior" | omit vs default |

## Memory Feedback Loop

검증에서 [disproved] 발견 시:
1. topic file 기록 (태그 값의 정본: `modules/memory-guide.md` § Tagging Convention): `[skill: {X}] [status: pending] [priority: P1]`
2. 다음 세션: Claude Code 의 자동 메모리가 관련 항목을 불러온다
3. 규칙 승격은 트랙 A 기준(5 sessions)으로 검토(정본: `modules/promotion-ledger.md` § OBS-08 회고 후보)

## 설계 원칙

- 적용 범위는 머리의 '적용' 줄이 정한다 — 모든 워커 · Lead 의 기술적 주장이다
- Default-Deny > Self-tagging: LLM의 자기 인식에 의존하지 않음
