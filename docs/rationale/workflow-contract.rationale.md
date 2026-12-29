# modules/workflow-contract.md — 옮긴 근거 · 이력

> 아래는 2026-12-29 에 `modules/workflow-contract.md` 에서 옮겼다. 규칙은 원문에 그대로 있다.

## ⛔ scriptPath 거부 우회 계약

신설 정당화 (DELETE/MERGE-default): 위 배치·호출 규약 bullet 들은 *스크립트가 어디에 사는가*(플러그인 루트 절대경로)를 정한다 — 표기가 옳은데도 **도구가 그 경로 읽기를 거부하는** 경우는 다루지 않아 기존 bullet 흡수 불가.

## 공용 읽기 전용 swarm — `workflows/swarm.js`

신설 정당화 (DELETE/MERGE-default): 소비자 SKILL.md 2곳(fz-peer-review Will Not · fz-modernize Phase 2 절차 3)은 한 줄 포인터만 둔다 — 준비 줄과 호출 줄을 둘에 베끼면 한 곳만 고쳐진다. 실행할 줄은 여기 한 곳에 두고 `tests/fixtures/workflow-prep/copy-cmp/run.sh --cells sites` 가 이 사이트를 두 소비자의 권한과 함께 돌린다.

## resume 계약 + advisor 상속

신설 정당화 (DELETE/MERGE-default): 이 문서는 배치·호출·model/effort·산출물·intentContext를 이미 소유하나 **중단 후 재개**와 **워커가 상속하는 세션 설정**을 다루지 않았다 — 기존 하위절 흡수 불가. 둘 다 실측으로 확인된 계약만 수록.
