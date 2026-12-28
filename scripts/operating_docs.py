# lint:no-root-anchor — 경로 글롭 상수만 갖는다(루트는 쓰는 쪽이 붙인다)
"""operating_docs.py — 운영 문서가 어디에 있는지 적는 한 곳. 검사기가 import 한다.

값은 저장소 루트 기준 글롭이고 `**` 는 `recursive=True` 로 읽는다. 폴더를 한 단계 더 깊게 두는 것은 여기만 고친다. 폴더 이름을 바꾸거나
옮기면 폴더를 직접 훑는 다섯도 함께 고친다 — fz_snapshot(`collect`) · lint_contracts(`MODULES`) · lint_doc_freshness(`SCAN_DIRS`) ·
health_select(`DOC_DIRS`) · measure_constraint_load(`modules` · `guides` 를 훑는 자리).

Python 3.9 stdlib 전용. 실행 진입점 없음 — 동작은 소비자 self-test 가 잰다.
"""
from __future__ import annotations

MODULES = "modules/**/*.md"
SKILL_REFS = "skills/*/references/**/*.md"
OPERATIVE = ("agents/*.md", "skills/*/SKILL.md", SKILL_REFS, MODULES)   # 실행 중에 읽는 문서
