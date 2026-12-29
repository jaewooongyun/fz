# lint:no-root-anchor — 경로 글롭 상수만 갖는다(루트는 쓰는 쪽이 붙인다)
"""operating_docs.py — 운영 문서가 어디에 있는지 적는 한 곳. 검사기가 import 한다.

값은 저장소 루트 기준 글롭이고 `**` 는 `recursive=True` 로 읽는다. 폴더를 더 깊게 두거나 이름을 바꾸면 여기만 고친다 — 문서를 훑는 검사기는 폴더
이름을 따로 적지 않는다. 문서 글에 적힌 경로를 읽는 정규식(`modules/….md` 꼴)은 이 목록 밖이다.

Python 3.9 stdlib 전용. 실행 진입점 없음 — 동작은 소비자 self-test 가 잰다.
"""
from __future__ import annotations

MODULES = "modules/**/*.md"
SKILL_DOCS = "skills/*/SKILL.md"
SKILL_REFS = "skills/*/references/**/*.md"
AGENTS = "agents/*.md"
GUIDES = "guides/*.md"
OPERATIVE = (AGENTS, SKILL_DOCS, SKILL_REFS, MODULES)   # 실행 중에 읽는 문서
GUIDED = (SKILL_DOCS, SKILL_REFS, MODULES, GUIDES)      # 절차를 적는 문서와 그 가이드
DIRS = tuple(dict.fromkeys(g.split("/")[0] for g in (GUIDES, MODULES, SKILL_DOCS, AGENTS)))   # 위 글롭의 맨 위 폴더 — 폴더째 훑는 검사기용
