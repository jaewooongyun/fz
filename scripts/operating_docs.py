# lint:no-root-anchor — 경로 글롭과 정규식 상수만 갖는다(루트는 쓰는 쪽이 붙인다)
"""operating_docs.py — 운영 문서가 어디에 있고 무엇을 싣지 않는지 적는 한 곳. 검사기가 import 한다.

값은 저장소 루트 기준 글롭이고 `**` 는 `recursive=True` 로 읽는다. 폴더를 더 깊게 두거나 이름을 바꾸면 여기만 고친다 — 문서를 훑는 검사기는 폴더
이름을 따로 적지 않는다. 문서 글에 적힌 경로를 읽는 정규식(`modules/….md` 꼴)은 이 목록 밖이다.

Python 3.9 stdlib 전용. 실행 진입점 없음 — 동작은 소비자 self-test 가 잰다.
"""
from __future__ import annotations

import re

MODULES = "modules/**/*.md"
SKILL_DOCS = "skills/*/SKILL.md"
SKILL_REFS = "skills/*/references/**/*.md"
AGENTS = "agents/*.md"
GUIDES = "guides/*.md"
GPT_SKILLS = "gpt-skills/*/SKILL.md"
TEMPLATES = ("templates/**/*.md", "templates/**/*.md.template", "skills/*/templates/**/*.md")   # 새 스킬 · 에이전트 · 산출물이 베껴 쓰는 틀
OPERATIVE = (AGENTS, SKILL_DOCS, SKILL_REFS, MODULES)   # 실행 중에 읽는 문서
GUIDED = (SKILL_DOCS, SKILL_REFS, MODULES, GUIDES)      # 절차를 적는 문서와 그 가이드
DIRS = tuple(dict.fromkeys(g.split("/")[0] for g in (GUIDES, MODULES, SKILL_DOCS, AGENTS)))   # 위 글롭의 맨 위 폴더 — 폴더째 훑는 검사기용

# 한 저장소에만 있는 표지 — 코어 문서와 GPT 스킬이 싣지 않는다
# 경로 · 레이어 사슬의 낱말 경계도 ASCII 다 — `(?a:\b)` 는 그 경계 자리만 ASCII 로 본다(`지침은AI/…` · `Repository를` 을 잡는다).
#   패턴 전체에 re.ASCII 를 걸지 않는다 — 사이의 `\s`(NBSP · 전각 공백)와 경로 이름의 `\w`(한글 파일 이름)까지 좁혀 놓친다
AI_PATH_RE = re.compile(r"(?a:\b)AI/[\w.-]*guidelines", re.I)
LAYERS = r"(?a:\b)(?:Network|Repository|UseCase|Workflow)(?a:\b)"   # 단어 경계 — `OrderRepository → NetworkClient` 는 사슬이 아니다
LAYER_RE = re.compile(rf"{LAYERS}\s*(?:→|←|->|<-|>|<)\s*{LAYERS}")
AUTHOR_RE = re.compile(r"\{Feature\}|optional[\s-]?chaining|옵셔널[\s-]?체이닝", re.I)   # 한 프로젝트의 화면 단위 이름 · 호출 관례 — 언어 팩에서는 GPT 문서만 본다(다른 문서에서는 그 언어의 말이다)
