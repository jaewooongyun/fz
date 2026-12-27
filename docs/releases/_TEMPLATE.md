# vX.Y.Z (YYYY-MM-DD) — 한 줄로 무엇이 드러났나 [MAJOR|MINOR|PATCH]

> 제목은 결론이 아니라 **발견**을 적는다. 이 릴리즈에서 가장 값이 나간 것이 무엇인지가 제목이다.

요약 2~3문장 — 무엇이 문제였고 이 판이 무엇을 바꿨나. 기전을 적는다 — "왜 오류가 안 났나" 가 종종 항목의 핵심이다.

<!-- 닫은 finding 없음. — 공개 노트 표지(주석을 벗겨 줄 머리에 둔다). 닫은 것은 아래 규약대로 관리자 메모에 적는다 -->

## 무엇이 바뀌었나

| 영역 | 이전 | 이후 |
|---|---|---|

## 쓰는 쪽에서 달라지는 점

- 기본 동작 · 출력 · 종료 코드가 바뀐 곳을 한 줄씩 적는다.

## 하지 않은 것

⛔ 하지 않은 것과 그 이유를 적는다. 근거 없이 미룬 것과 측정으로 기각한 것을 구분한다.

## 새 도구 · 규칙 · 게이트

추가 N · 제거 M (이 판이 더하고 뺀 도구 · 규칙 · 게이트의 수)

| 항목 | 종류 | 무엇 | 유지 지표 | 재검토일 |
|---|---|---|---|---|

- 유지 지표는 그 항목을 남길지 가를 관측 하나다(예: 거부가 1회 이상 기록됨). 재검토일은 그 관측을 볼 날(YYYY-MM-DD)이다. 행이 있는데 두 칸 가운데 하나가 비면 출하 게이트가 거부한다(`check_release_notes.py --keep-metrics`). 표에 적지 않은 항목은 기계가 찾지 못한다 — 출하 전 리뷰가 본다

## 검증

self-test 결과 · 회귀 오라클 건수 · health-check exit.

---

## ⛔ `Closes:` 줄 규약 — 관리자 메모(공개 저장소 밖)

- ⛔ 공개 노트 · CHANGELOG 에는 내부 추적 번호(`F-` + 세 자리 이상)를 적지 않는다(v0.57.0) — 공개 노트는 `check_release_notes.py --findings-decl` 와 출하 게이트 ⑥ 이, CHANGELOG 그 판 절은 `--table-complete` 와 출하 게이트 ③-b 가 거부한다(두 모드 모두). 공개 노트는 '닫은 finding 없음.' 표지만 둔다
- `Closes:` 줄 · `Track-D-Review:` 줄 · 항목마다 엔트리 오라클의 충족 근거(명령과 결과)는 작업 폴더의 관리자 메모에 쓰고 아래 명령의 `--note` 로 그 메모를 넘긴다

배출 스크립트(`scripts/eject_findings.py`)가 이 줄을 읽어 `fz-findings/entries/` → `.archive/`
이동 + `APPLIED.md` 1행을 만든다. **이 줄이 없으면 릴리즈가 finding 을 닫아도 레지스트리는 모른다** —
노트에 `F-` 인용이 없으면 고친 finding 이 레지스트리에 열린 채 남고, 그것이 배출률이 낮아지는
직접 원인이다.

- **full slug 로 적는다**: `F-001-artifact-processing-state-assumed`
- ID 만 적어도 되지만 **같은 번호가 둘 이상이면 거부된다**(현재 중복 ID 11쌍) — 모호한 채 이동하지 않는다
- 쉼표·공백 구분, 여러 줄 허용
- 닫은 것이 없으면 **줄을 쓰지 않는다** — 빈 `Closes:` 는 UNRUN(exit 2)이며 통과가 아니다. 대신 본문에 표지 줄을 둔다 — 줄 머리(들여쓰기 3칸 · 목록 기호 하나까지)에서 '닫은 finding 없음 …' 이나 '닫은 finding 이 없어 …' 로 시작하는 줄이다. 문장 중간의 언급 · 코드 블록 안 · 표지를 설명하는 문장은 표지가 아니다. `TBD` · `-` 같은 자리표시 값만 적은 `Closes:` 줄도 선언이 아니다(`check_release_sync.sh --release` ⑥)
- ⛔ **Closes 줄에는 ID · slug 만 적는다** — 산문 · 괄호 주석 · '(부분)' 같은 표기는 노트 본문으로 옮긴다(`check_release_closes.py` (f) 가 거부)
- ⛔ 레지스트리 `applied: full` 엔트리는 **전부** 적고 `applied: partial` 은 적지 않는다 — 남은 축을 새 엔트리로 쪼갠 뒤 full 만 닫는다
- 원장 미등재 트랙 D 후보가 있으면 `Track-D-Review: <failure_class 또는 묶음 F-ID> — 판단` 줄을 둔다
- 발행 전 `python3 scripts/check_release_closes.py --findings-root <레지스트리> --note <이 노트> --expect-ref <출하할 커밋 SHA>` 가 exit 0 이어야 한다 — 출하할 저장소에서 돈다(그 HEAD 가 출하 커밋이 아니면 1 · 태그 · SHA 가 풀리지 않으면 2)

```bash
# dry-run 으로 먼저 본다
python3 scripts/eject_findings.py --root <레지스트리> \
  --note <관리자 메모> --version X.Y.Z --dry-run
# 실제 배출
python3 scripts/eject_findings.py --root <레지스트리> \
  --note <관리자 메모> --version X.Y.Z
# 사후 대조 (manifest ↔ APPLIED ↔ .archive) + 같은 루트의 위생 검사 기본 모드
python3 scripts/eject_findings.py --audit <레지스트리>
```

⛔ `--audit` 은 대장 대조 뒤 `check_findings_hygiene.py` 기본 모드를 같은 루트에 돌린다 — 등재율 미달(새 엔트리의 대기열 행 누락) · status 줄 부재 ·
고아 행 · 대기열 밖 행 · APPLIED/live 번호 충돌 · 중복 · 펜스 밖 덤프도 비0 이다(F-373). 검사 기본 동작을 바꾼 판은 그 변경을 '무엇이 바뀌었나' 표와 '쓰는 쪽에서 달라지는 점' 에 적는다.

⛔ 배출은 **이동과 기록만** 한다. 삭제하지 않고, 무엇을 닫았는지는 릴리즈 저자가 적는다.
