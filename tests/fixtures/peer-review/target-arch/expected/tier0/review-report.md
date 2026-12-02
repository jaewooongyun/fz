# PR #1 리뷰

**판정**: 제안 1건 — 머지를 막을 결함은 없다

## 코멘트 1건 — ① 0 · ② 1 · ③ 0

### ② 구조·품질 제안 (non-blocking)

<!-- fz-review:B1 -->
#### [minor] B1

| File:line | Origin | Confidence | Found-by |
|---|---|---|---|
| `src/feature/ListView.swift:4-5` | improvement | 85 | claude |

**What** — 새 화면이 목록 상태를 @State 로 직접 들고 있다(WHY — 저장소의 items 와 두 벌이 된다)

**Suggestion** — 목록 상태를 저장소로 옮기고 화면은 저장소를 읽기만 한다

**측정** — 관례 표본 2:1 — 저장소를 읽는 화면 2 : 상태를 든 화면 1

**반박 시도** — 반박 시도 — 이 화면만 쓰는 임시 상태인지 보았다 · 저장소에도 같은 items 가 있어 반박 실패

## 제외 후보 1건

| id | 한 줄 | 코드 | 근거 |
|---|---|---|---|
| `claude:C2` | isLoading 전이를 두 메서드가 나눠 맡는다 | E3 | 호출부가 하나뿐이라 동작 차이가 없다 |

## 기존 스레드 대조

기존 스레드 대조 불가 — existing-threads.json 없음

## 발견 축 집계

| 축 | 건수 | 비고 |
|---|---:|---|
| code_quality | 0 |  |
| structure | 1 |  |
| correctness | 0 |  |
| runtime_safety | 0 |  |
| direction | 0 |  |
| other | 0 | 어디에도 안 맞은 것 · axis 없음 포함 |
