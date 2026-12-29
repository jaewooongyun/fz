#!/usr/bin/env python3
# lint:no-root-anchor — 글을 받아 이름을 내는 함수뿐이라 루트를 읽지 않는다
"""modules/native-agents.md 의 두 표(채택 · Lead 직접)에서 에이전트 이름을 읽는다 — fz-guard 의 `--check-allowlist` 와 check_wf_advisor_ban.py 가 부른다.

판독기가 둘이면 한쪽 이름 정규식만 넓어졌을 때 다른 쪽 검사가 이름 일부를 조용히 놓친다.
⛔ mods/fz-guard/hooks/agent_tables.py 와 바이트까지 같아야 한다 — 설치본은 하위 플러그인 폴더만 복사된다(health-check 가 cmp 로 잰다).
"""
import re

LEAD_TABLE_HEADER = "Lead 가 띄우는 때"


def allowlist_from(md: str, header: str = "스폰 방식") -> list:
    """헤더 줄에 header 가 든 첫 표의 **굵은** 이름만 — 채택 표('스폰 방식') · Lead 직접 표(LEAD_TABLE_HEADER). 같은 문서의 불채택 표는 읽지 않는다."""
    names, inside = [], False
    for line in md.splitlines():
        if not inside:
            inside = line.startswith("|") and header in line
            continue
        if not line.startswith("|"):
            break
        m = re.match(r"^\|\s*\*\*([^*|]+)\*\*\s*\|", line)
        if m:
            names.append(m.group(1).strip())
    return names
