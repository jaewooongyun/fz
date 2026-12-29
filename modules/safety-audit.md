# Concurrency Safety Audit (검증 4-J)

> fz-review Phase 5에서 참조. diff에 동시성 키워드가 **없어도** 실행하는 역방향 안전성 감사.
> 언어별 트리거와 꼴: `modules/stack-skill.md` 언어 팩의 플러그인 참조 문서(역방향 감지 트리거 Level 1 + Level 2)와 리뷰 점검 문서(동시성 감사의 꼴). 팩이 없으면 아래를 그 언어의 동기화 수단으로 읽는다.

## 절차

1. diff에서 수정된 모든 타입 식별
2. 각 타입: 프로세스 전역으로 하나만 두는 공유 인스턴스인지 확인 (싱글톤 여부)
3. **싱글톤이면 (Level 1 — 필수)**:
   a. 바뀌는 저장 프로퍼티 전부에 동기화 보호 확인 (격리된 타입 · lock · 직렬 큐 등 그 언어의 수단)
   b. 보호 없으면 → 참조 조회와 이름 `Grep` 으로 읽기 사이트 추적 → 다른 스레드에서 읽는지 확인 → **"data_race_risk" (severity: Critical)**

   > ⛔ 판단 기준 (Inherent Safety 원칙 — 정본: `modules/lead-reasoning.md` § 1.5):
   > "현재 호출부 N곳이라 안전" 금지. public 싱글톤 메서드 = 미래에 누구든 호출 가능 → 호출부 수와 무관하게 본질적으로 thread-safe한 구조 필수.

   > ⛔ 비대칭 동기화 검사: 싱글톤 타입 내에 lock으로 보호된 프로퍼티와 보호되지 않은 프로퍼티가 공존하면 → **"asymmetric_synchronization" (severity: Major)**. 일부 프로퍼티의 lock이 "전체가 thread-safe"라는 인상을 주어 나머지의 위험을 가림.

   c. 소멸 시점 정리 로직 존재(전역 인스턴스는 프로세스가 끝날 때까지 해제되지 않아 실행되지 않는다) → **"singleton_deinit_dead_code" (severity: Minor)**
4. **콜백/클로저 패턴이면 (Level 2 — 권장)**:
   a. 콜백 내부 property 쓰기의 실행 스레드 분석
   b. 문서 조회로 API 콜백 스레드 확인(도구가 없으면 헤더 · 소스 · 공식 문서, 그래도 모르면 `[미검증: 콜백 스레드]` 로 남기고 c 를 빼지 않는다)
   c. 쓰기 스레드 ≠ 주 소비자 읽기 스레드 → **"thread_mismatch" (severity: Major)**
5. **화면에 알리는 상태이면 (Level 2 — 권장)**:
   a. 쓰기 경로가 main thread인지 확인
   b. background 쓰기 → **"published_background_mutation" (severity: Major)**
6. **비동기 기본값이면 (Level 2 — 권장)**:
   a. 소비자 guard/if 패턴 샘플링 (참조 조회 → 2~3개)
   b. 기본값으로 잘못된 분기 진입 가능 → **"default_value_impact" (severity: Major)**
7. **API 내부 retention (Level 2 — 권장)**:
   a. 문서 조회로 API 파라미터 내부 retention 확인(도구가 없으면 위 4-b 와 같은 차례)
   b. 중복 멤버변수 → **"redundant_state" (severity: Minor)**
8. **SDK 래퍼 전수 분석 (Level 2 — 권장)** (Conclusion Scope 원칙 — 정본: `modules/lead-reasoning.md` § 1.5):
   a. 외부 SDK 객체를 `?.` optional chaining으로 호출하는 패턴 식별
   b. 한 메서드의 nil 동작만 분석하고 나머지를 건너뛰지 않았는지 확인 — 같은 객체의 **모든** `?.` 메서드 nil 동작 전수 분석
   c. 각 nil fallback이 **서버/대시보드에서도 유효한지** 분석 (클라이언트 안전 ≠ 서버 데이터 유효성)
   d. 위반 시 → **"sdk_partial_analysis" (severity: Major)**
9. **비동기 블록 안 프로퍼티 쓰기 (Level 2 — 권장)** (Operation Classification 원칙 — 정본: `modules/lead-reasoning.md` § 1.5):
   a. 비동기로 띄운 블록 안에서 인스턴스 프로퍼티에 쓰는 패턴 식별 (싱글톤 여부 불문)
   b. 해당 프로퍼티의 소비자(읽기 사이트)가 Main thread인지 확인
   c. Main thread 소비자 존재 + 주 스레드로 옮기지 않은 쓰기 → **"task_property_write_race" (severity: Major)**
   d. 특히 "리뷰어 조언으로 주 스레드 블록의 범위를 줄이는" 상황에서 발생 — 순수 연산만 밖으로, side effect는 안에 유지
10. **Check-then-act 비원자적 (Level 2 — 권장)**:
    a. lock 보호된 컬렉션/캐시에 대한 "읽기 → 없으면 생성 → 쓰기" 패턴에서, 읽기와 쓰기가 **별도 lock 구간**인지 확인
    b. 별도 구간이면 동시 2스레드가 둘 다 miss → 중복 생성 가능 → **"check_then_act_race" (severity: Minor)**
    c. 특히 flush/removeAll 직후 이전 결과가 재주입되는 시나리오 확인 — 캐시 무효화와 캐시 쓰기의 순서 경합
    d. 기능상 무해(같은 값 중복 쓰기)더라도 "사용자 전환 시 이전 사용자 데이터 재주입" 가능성 → severity 승격(Major)

## 체크리스트

- [ ] 싱글톤 타입의 모든 가변 상태에 동기화 보호 확인?
- [ ] 싱글톤에 소멸 시점 정리 로직이 있으면 dead code 확인?
- [ ] 콜백 쓰기 스레드와 소비자 읽기 스레드 일치?
- [ ] 화면에 알리는 상태의 쓰기가 main thread에서 발생?
- [ ] 비동기 기본값의 소비자 영향 평가?
- [ ] API 내부 retention으로 인한 중복 멤버변수 확인?
- [ ] SDK 래퍼의 모든 `?.` 메서드 nil 동작을 전수 분석했는가? (서버 관점 포함)
- [ ] "현재 호출부 N곳이라 안전" 판단을 하지 않았는가?
- [ ] 싱글톤 내 lock 보호 프로퍼티와 비보호 프로퍼티가 공존하지 않는가? (비대칭 동기화)
- [ ] 비동기 블록 안의 프로퍼티 쓰기가 주 스레드 밖에 있지 않은가? (소비자가 Main thread인 경우)
- [ ] 캐시/컬렉션의 check-then-act가 원자적인가? (특히 flush 직후 재주입 가능성)

## 참조

| 모듈 | 용도 |
|------|------|
| `modules/stack-skill.md` 언어 팩의 '역방향 감지 트리거' | L1/L2 트리거 테이블 |
| review-quality.md Library Semantics | 공유 인스턴스의 가변 상태, 비동기 기본값 판정 기준 |
| 언어 팩의 구조 리뷰 · 품질 리뷰 문서 § 라이브러리 시맨틱 | 싱글톤 lifecycle, 콜백 스레드 |
