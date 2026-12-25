#!/usr/bin/env python3
"""floor_audit.py — 바닥 감사(읽기 전용): 목록에 실렸는데 쓰지 않은 플러그인 · MCP 서버 · 스킬을 설치자마다 대화록에서 찾는다.

'로드됨' 은 설정 키가 아니라 대화록의 목록 첨부(attachment)로 정한다 — 첨부 종류와 이름이 든 칸:
  skill_listing names(`<플러그인>:<스킬>` · 플러그인 밖 스킬은 콜론 없음) · agent_listing_delta addedTypes ·
  deferred_tools_delta addedNames(`mcp__<서버>__<도구>`) · mcp_instructions_delta addedNames(`plugin:<플러그인>:<서버>` · 서버 이름)
사용 = <--projects-root> 아래 모든 *.jsonl(메인 · <세션>/subagents/** 하위 대화록)과 agent-*.meta.json 에서
  · MCP 호출 — 도구 이름 머리 `mcp__plugin_<플러그인>_<서버>__` · `mcp__<서버>__`. 호출–결과 짝은 fz_telemetry_report.TranscriptAgg._scan_mcp
    (호출 id 먼저 · 첫 결과만)다. 그 함수는 메인 줄만 보므로 줄 사본의 isSidechain 만 꺼서 넣는다(하위에서만 쓴 플러그인이 UNUSED 로 나오지 않게)
  · Skill 호출(input.skill) · Agent · Task 호출(input.subagent_type) — 같은 규칙(호출 id 먼저 · 첫 결과만)으로 짝짓는다
  · 스킬 본문 주입 — user 글의 COMMAND_TAG 감싸개 안 `/<스킬>` · `Base directory for this skill: …` 의 폴더 이름(fz_readers.SKILL_BASE)
  · 귀속 — assistant 줄의 attributionSkill(그 스킬 아래서 낸 메시지 — message.id 마다 한 번)
  · agentType — agent-*.meta.json
  스킬 이름은 목록 이름과 같으면 그것, 아니면 `:<이름>` 으로 끝나는 목록 이름 전부로 센다(덜 세면 쓰는 스킬이 UNUSED 로 나온다)
성공 = 짝지은 결과의 분류(fz_telemetry_report.lead_mcp_kind — Serena 심볼 도구면 fz_wf_metrics.symbol_result_kind, 그 밖은
  mcp_result_kind)가 error 가 아닌 것(content · empty)이다. is_error 가 거짓이어도 'Error: No active project' 인 심볼 도구 결과는 실패다.
  주입 · 귀속 · agentType 은 성공으로 센다. 결과가 없는 호출은 missing 이다.
uses = 성공 신호 수(호출 성공 · 주입 · 귀속 메시지 · agentType 의 합)다 — 한 번 부른 스킬이 호출 · 주입 · 귀속으로 여러 번 잡힐 수 있어
  호출 횟수가 아니다. 판정은 1 이상인지만 본다.
판독 실패(parse_failed) = JSON 객체가 아닌 줄(UTF-8 아님 포함) · 판독기가 모르는 꼴의 줄(message · 본문이 dict · 글 · 목록이 아님).

판정(종류 plugin · mcp · skill — 위에서 먼저 맞는 것):
  USED        성공 1 이상
  ATTEMPTED   호출은 있는데 성공 0 — 끄기 후보 아님
  UNOBSERVED  목록 첨부에 한 번도 안 나옴(설정에만 있다) — 로드 근거가 없어 끄기 후보 아님
  UNSURE      목록에 있고 사용 0 이지만 끄기 후보로 넘길 수 없다 — reason: parse-failed · read-failed(대화록 판독 실패가 1건이라도
              있으면 그 줄에 쓰였을 수 있다) · plugin 만: no-install-record · install-path-missing · hooks(설치 폴더 hooks/ 또는
              plugin.json hooks — 훅 사용은 대화록으로 볼 수 없다) · hooks-unknown(plugin.json 을 읽지 못함) · 플러그인이 낸 스킬 · 서버만:
              owner-<주인 판정>(주인 plugin 줄이 UNUSED 가 아니다 — 그 토글은 쓰는 · 판정할 수 없는 플러그인을 끈다) ·
              owner-not-enabled(주인이 켜진 플러그인이 아니다 — 끌 대상이 없다)
  DEPENDED    plugin 만 — 사용 0 이지만 켜진 다른 플러그인(이 파일이 든 플러그인 포함)의 본문(BODY_DIRS)이 그 id · 이름 · 스킬 이름을 부른다.
              끄면 그 플러그인의 기능이 빠진다 — 끄기 후보 아님(F-1218). 이름은 낱말 단위로 찾는다: 한 글자 이름은 `<이름>:<스킬>` 꼴만 ·
              붙임표 없는 스킬 이름은 `<플러그인>:<스킬>` 이나 백틱 안 명령(`/<스킬>`)만 참조로 센다(보통 낱말과 겹친다)
  UNUSED      목록에 있고 사용 0 — 끄기 후보는 이 줄뿐이다(ATTEMPTED · UNSURE · DEPENDED · UNOBSERVED 는 넘기지 않는다). 플러그인이 낸 스킬 · 서버는
              주인 plugin 줄도 UNUSED 일 때만 UNUSED 다 — 그 토글은 주인 plugin 줄과 같은 대상이고 설치 범위는 plugin 줄의 scope 로 본다
꺼진 플러그인의 잔존(enabledPlugins false · 켜지지 않은 플러그인의 pluginConfigs)은 LEFTOVER 줄로 따로 보인다(끄기 후보 아님).

출력(stdout — 이름 · 개수 · 목록 종류 · 토글 위치 · 설치 범위만. ⛔ 경로 · 세션 ID · 도구 결과 본문을 내지 않는다):
  USED <kind> <name> uses=<n> failed=<n> missing=<n> listed=<첨부,…|-> [scope=<범위>]
  ATTEMPTED <kind> <name> failed=<n> missing=<n> listed=… toggle=<끄는 곳> [scope=…]
  UNUSED · UNOBSERVED <kind> <name> listed=… toggle=… [scope=…]  ·  UNSURE <kind> <name> listed=… reason=<사유,…> toggle=… [scope=…]
  DEPENDED plugin <name> listed=… reason=<부르는 플러그인,…> refs=<파일 수> toggle=… scope=…
  LEFTOVER plugin <name> enabledPlugins=<false|absent> pluginConfigs=<none|present|enabled:true>
  SUMMARY parse_failed=<n> read_failed=<n> skipped_old=<n> files=<n> install_record=<ok|missing|bad> deps_unread=<n>   ← 끝줄
          deps_unread = 켜졌는데 설치 폴더가 없어 본문을 대조하지 못한 플러그인 수 — 1 이상이면 UNUSED 를 끄기 전에 그 플러그인을 손으로 본다
  name: plugin = enabledPlugins 키(true) · mcp = 도구 이름 안의 서버 꼴(`plugin:fz:serena` → plugin_fz_serena) · skill = 목록 이름
  toggle: plugin → enabledPlugins · 플러그인이 낸 서버 · 스킬 → plugin:<이름@마켓>(플러그인 단위로만 끈다) · 켜지지 않은 플러그인의 것 →
          plugin[:<이름>] · 플러그인 밖 스킬 → skills-dir · 그 밖 서버 → claude_ai_ 로 시작하면 claude.ai-connector, 설정 파일 ·
          --claude-json 의 mcpServers(최상위 · projects.*) 키에 있으면 mcpServers, 어디에도 없으면 '-' 와 UNSURE reason=no-toggle
          (앱 · 다른 도구가 넣은 서버 — 사용자가 끌 곳을 모른다 · 프로젝트 .mcp.json 은 앱 저장소라 읽지 않아 여기로 떨어진다)
  scope = 설치 기록(<--plugins-root>/installed_plugins.json)의 scope — 여럿이면 쉼표 · 기록이 없으면 -

사용: floor_audit.py [--projects-root ~/.claude/projects] [--settings ~/.claude/settings.json] [--plugins-root ~/.claude/plugins] [--days 30]
      floor_audit.py --self-test
exit: 0 보고 · 2 UNRUN(기간 안 대화록 0개 · 설정을 읽지 못함 — ⛔ 통과 아님)
읽기 전용 — 설정 · 설치 기록 · 대화록 어디에도 쓰지 않는다. 기간은 파일 수정 시각으로 자른다(밖이면 skipped_old 로 세고 읽지 않는다).
Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
HOST_ROOT = os.path.dirname(SCRIPT_DIR)   # 이 파일이 든 플러그인 — 설정의 enabledPlugins 밖(--plugin-dir 등)으로 떠도 켜진 것이다
BODY_DIRS = ("skills", "modules", "scripts", "agents", "hooks", "workflows", "commands")   # 참조를 찾는 플러그인 본문 폴더
sys.path.insert(0, SCRIPT_DIR)
import fz_readers  # noqa: E402 — 형제 모듈(메시지 글 · 도구 결과 판별 · 스킬 본문 주입 머리말의 한 곳)
import fz_telemetry_report  # noqa: E402 — 형제 모듈(MCP 호출–결과 짝 TranscriptAgg._scan_mcp · 결과 분류 lead_mcp_kind)

OK, UNRUN = 0, 2
# 목록 첨부 종류 → (이름이 든 칸, 출력의 listed 이름)
LISTINGS = {"skill_listing": ("names", "skill_listing"), "agent_listing_delta": ("addedTypes", "agent_listing"),
            "deferred_tools_delta": ("addedNames", "deferred_tools"), "mcp_instructions_delta": ("addedNames", "mcp_instructions")}
AGENT_TOOLS = ("Agent", "Task")   # 하위 에이전트를 띄우는 도구 — input.subagent_type 이 `<플러그인>:<에이전트>` 면 그 플러그인의 사용이다
COMMAND_TAG = "command-name"   # 슬래시 명령 · 스킬 주입 감싸개(fz_readers.HARNESS_TAG 의 command- 계열) — 판독식과 self-test 가 이 이름으로 태그를 만든다
COMMAND_NAME = re.compile(r"<{0}>/?([^<>\s]+)</{0}>".format(COMMAND_TAG))
PLUGIN_TOOL = "mcp__plugin_"   # 플러그인이 띄운 MCP 서버의 도구 이름 머리 — 뒤에 `<플러그인>_<서버>__<도구>`


def norm(name: str) -> str:
    """서버 · 플러그인 이름 → MCP 도구 이름 안의 꼴(영숫자 · _ · - 밖은 _) — `plugin:fz:serena` → `plugin_fz_serena`."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", name)


class Audit(object):
    """대화록 판독 결과 — 목록 첨부 이름 · 호출 짝 · 주입 · 귀속 · agentType · 판독 실패 수. 도구 결과 본문은 담지 않는다(분류만)."""

    def __init__(self):
        self.mcp = fz_telemetry_report.TranscriptAgg()   # MCP 호출–결과 짝(mcp_calls · mcp_results)
        self.calls, self.results = {}, {}                 # Skill · Agent · Task 호출 id → (도구, skill|agent, 값) · 첫 결과 분류
        self.listed = collections.defaultdict(set)        # 목록 이름(LISTINGS 의 둘째 칸) → 실린 이름
        self.injected = collections.Counter()             # 본문 주입으로 본 스킬 이름(원문 꼴)
        self.attributed, self.attributed_ids = collections.Counter(), set()   # attributionSkill → 메시지 수 · 이미 센 message.id
        self.agent_types = collections.Counter()          # agent-*.meta.json 의 agentType
        self.files = self.parse_failed = self.read_failed = self.skipped_old = 0

    def read_transcript(self, path):
        self.files += 1
        try:
            with open(path, "rb") as fh:
                for raw in fh:
                    obj = self._parse(raw)
                    if obj is None:
                        continue
                    try:
                        self.scan(obj)
                    except (AttributeError, TypeError):   # 판독기가 모르는 꼴(message · 본문이 dict · 글 · 목록이 아님) — 그 줄의 쓰임을 못 읽었다
                        self.parse_failed += 1
        except OSError:
            self.read_failed += 1

    def read_meta(self, path):
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
        except OSError:
            self.read_failed += 1
            return
        meta = self._parse(raw)
        kind = meta.get("agentType") if meta is not None else None
        if isinstance(kind, str) and kind:
            self.agent_types[kind] += 1

    def _parse(self, raw):
        """한 줄(바이트) → dict. 빈 줄은 None · JSON 객체가 아니면(UTF-8 아님 포함) parse_failed 를 세고 None."""
        if not raw.strip():
            return None
        try:
            obj = json.loads(raw.decode("utf-8"))
        except ValueError:   # JSON 아님 · UTF-8 아님(UnicodeDecodeError 도 ValueError 다)
            obj = None
        if not isinstance(obj, dict):
            self.parse_failed += 1
            return None
        return obj

    def scan(self, obj):
        kind = obj.get("type")
        if kind == "attachment":
            att = obj.get("attachment")
            spec = LISTINGS.get(att.get("type")) if isinstance(att, dict) else None
            names = att.get(spec[0]) if spec else None
            if isinstance(names, list):
                self.listed[spec[1]].update(n for n in names if isinstance(n, str) and n)
            return
        if kind not in ("user", "assistant"):
            return
        msg = obj.get("message")
        if not isinstance(msg, dict) or not isinstance(msg.get("content"), (list, str)):
            raise TypeError("message 꼴")   # 판독기가 모르는 꼴 — 공용 판독기는 블록 0 으로 읽어 쓰임이 사라진다(read_transcript 가 센다)
        self.mcp._scan_mcp(dict(obj, isSidechain=False), None, True, "")   # 하위 대화록 줄도 넣는다 — 사본의 표지만 끈다(원본은 그대로)
        content = msg.get("content")
        blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
        if kind == "assistant":
            for b in blocks:
                cid, inp, name = b.get("id"), b.get("input"), b.get("name")
                if b.get("type") != "tool_use" or not isinstance(cid, str) or cid in self.calls or not isinstance(inp, dict):
                    continue
                if name == "Skill" and isinstance(inp.get("skill"), str):
                    self.calls[cid] = (name, "skill", inp["skill"])
                elif name in AGENT_TOOLS and isinstance(inp.get("subagent_type"), str):
                    self.calls[cid] = (name, "agent", inp["subagent_type"])
            skill, mid = obj.get("attributionSkill"), (msg.get("id") if isinstance(msg, dict) else None)
            if isinstance(skill, str) and skill and mid not in self.attributed_ids:   # 한 메시지가 블록마다 한 줄씩 기록된다 — message.id 로 한 번
                self.attributed[skill] += 1
                if mid is not None:
                    self.attributed_ids.add(mid)
            return
        if fz_readers.is_tool_result(content):
            for b in blocks:
                cid = b.get("tool_use_id")
                if b.get("type") == "tool_result" and isinstance(cid, str) and cid in self.calls and cid not in self.results:
                    self.results[cid] = fz_telemetry_report.lead_mcp_kind(self.calls[cid][0], b.get("is_error"), b.get("content"))
            return
        text = fz_readers.message_text(content)
        for m in COMMAND_NAME.finditer(text):
            self.injected[m.group(1)] += 1
        head = text.lstrip()
        if head.startswith(fz_readers.SKILL_BASE):
            folder = head[len(fz_readers.SKILL_BASE):].lstrip(": ").split("\n", 1)[0].strip().rstrip("/")
            if folder:
                self.injected[os.path.basename(folder)] += 1


def collect(root, days):
    """<루트> 아래 기간 안 *.jsonl(메인 · 하위 대화록) · agent-*.meta.json 을 읽는다 — 루트가 폴더가 아니면 None.
    기간은 파일 수정 시각으로 자른다. 읽지 못한 폴더 · 파일은 read_failed 로 센다(그 안에 쓰임이 있었을 수 있다)."""
    if not os.path.isdir(root):
        return None
    audit, cutoff = Audit(), time.time() - days * 86400

    def unreadable(_err):
        audit.read_failed += 1

    for folder, subdirs, files in os.walk(root, onerror=unreadable):
        subdirs.sort()
        for name in sorted(files):
            meta = name.startswith("agent-") and name.endswith(".meta.json")
            if not (meta or name.endswith(".jsonl")):
                continue
            path = os.path.join(folder, name)
            try:
                old = os.stat(path).st_mtime < cutoff
            except OSError:
                audit.read_failed += 1
                continue
            if old:
                audit.skipped_old += 0 if meta else 1
            elif meta:
                audit.read_meta(path)
            else:
                audit.read_transcript(path)
    return audit


def load_json(path):
    """JSON 파일 → (값, 상태 ok · missing · bad). 쓰지 않는다."""
    try:
        with open(path, "rb") as fh:
            return json.loads(fh.read().decode("utf-8")), "ok"
    except FileNotFoundError:
        return None, "missing"
    except (OSError, ValueError):
        return None, "bad"


def mcp_config_keys(settings, claude_json):
    """사용자가 끌 수 있는 MCP 서버 이름(norm 꼴) — 설정 · --claude-json 의 mcpServers 키(최상위 · projects.*). 값은 읽지 않는다.
    못 읽으면 빈 집합 — 그 서버들은 no-toggle UNSURE 로 떨어진다(끄기 후보가 줄어드는 쪽)."""
    keys = set()
    cj, _ = load_json(claude_json)
    for d in (settings, cj if isinstance(cj, dict) else {}):
        maps = [d.get("mcpServers")] + [v.get("mcpServers") for v in (d.get("projects") or {}).values() if isinstance(v, dict)] \
            if isinstance(d.get("projects"), dict) else [d.get("mcpServers")]
        keys.update(norm(k) for m in maps if isinstance(m, dict) for k in m)
    return keys


def install_records(plugins_root):
    """<plugins-root>/installed_plugins.json → ({이름@마켓: [기록 dict]}, 상태 ok · missing · bad)."""
    data, state = load_json(os.path.join(plugins_root, "installed_plugins.json"))
    table = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(table, dict):
        return {}, ("bad" if state == "ok" else state)
    return {k: [r for r in (v if isinstance(v, list) else [v]) if isinstance(r, dict)] for k, v in table.items()}, state


def install_facts(recs):
    """플러그인 설치 기록 → (scope, UNSURE 사유). 사유 = no-install-record · install-path-missing · hooks(설치 폴더 hooks/ 또는
    plugin.json hooks — 훅 사용은 대화록으로 볼 수 없다) · hooks-unknown(plugin.json 을 읽지 못함)."""
    scope = ",".join(sorted({r["scope"] for r in recs if isinstance(r.get("scope"), str)})) or "-"
    if not recs:
        return scope, ["no-install-record"]
    roots = [r["installPath"] for r in recs if isinstance(r.get("installPath"), str) and os.path.isdir(r["installPath"])]
    if not roots:
        return scope, ["install-path-missing"]
    why = {"install-path-missing"} if len(roots) < len(recs) else set()   # 기록 하나라도 폴더가 없으면 그 범위의 훅을 못 봤다
    for root in roots:
        if os.path.isdir(os.path.join(root, "hooks")):
            why.add("hooks")
        manifest = os.path.join(root, ".claude-plugin", "plugin.json")
        if os.path.exists(manifest):
            data, _ = load_json(manifest)
            if not isinstance(data, dict):
                why.add("hooks-unknown")
            elif "hooks" in data:
                why.add("hooks")
    return scope, sorted(why)


def reference_rx(key, listed):
    """플러그인 id 와 목록 이름들 → 그 플러그인을 부르는 글의 정규식(머리말 DEPENDED 의 이름 규칙)."""
    p = key.partition("@")[0]
    own = sorted(n for n in listed if plugin_of(n) == p)
    words = {key, *own} | ({p} if "-" in p else set())   # 한 낱말 이름(github)은 보통 글에도 나온다 — 아래처럼 부르는 꼴만 센다
    short = {n[len(p) + 1:] for n in own}
    words |= {s for s in short if "-" in s}
    pats = [r"(?<![\w-])(?:%s)(?![\w-])" % "|".join(map(re.escape, sorted(words))), re.escape(PLUGIN_TOOL + norm(p) + "_")]
    if "-" not in p:
        pats.append(r"(?<![\w/.-])%s(?::[a-z]|[`'\"*]*\s?(?:플러그인|plugin\b))" % re.escape(p))
    pats.append(r"`/(?:%s)`" % "|".join(map(re.escape, sorted(short | {p}))))
    return re.compile("|".join(pats))


def plugin_bodies(keys, records, host_root):
    """켜진 플러그인 본문 → ({플러그인 이름: [파일 글]}, 폴더를 못 읽은 켜진 플러그인 수). 이 파일이 든 플러그인(host_root)도 넣는다."""
    roots, unread = collections.defaultdict(set), 0
    for key in keys:
        found = {os.path.realpath(r["installPath"]) for r in records.get(key, [])
                 if isinstance(r.get("installPath"), str) and os.path.isdir(r["installPath"])}
        unread += 0 if found else 1
        roots[key.partition("@")[0]] |= found
    host, _ = load_json(os.path.join(host_root, ".claude-plugin", "plugin.json"))
    if isinstance(host, dict) and isinstance(host.get("name"), str):
        roots[host["name"]].add(os.path.realpath(host_root))
    bodies = {}
    for name, tops in roots.items():
        texts = bodies.setdefault(name, [])
        for folder, subdirs, files in (w for top in sorted(tops) for d in BODY_DIRS for w in os.walk(os.path.join(top, d))):
            subdirs[:] = [d for d in subdirs if d not in ("node_modules", "__pycache__")]
            for n in files:
                try:
                    with open(os.path.join(folder, n), "rb") as fh:
                        texts.append(fh.read().decode("utf-8", "replace"))
                except OSError:
                    continue
    return bodies, unread


def plugin_of(name):
    """`<플러그인>:<이름>` → 플러그인 · 콜론이 없으면 None."""
    head, sep, _ = name.partition(":")
    return head if sep and head else None


def server_of(tool):
    """`mcp__<서버>__<도구>` → 서버 키 · MCP 도구가 아니면 None."""
    if not tool.startswith("mcp__"):
        return None
    return tool[len("mcp__"):].split("__", 1)[0] or None


def tool_owners(tool, plugins):
    """`mcp__plugin_<플러그인>_<서버>__…` → 이름이 맞는 plugins 전부. 이름에 _ 가 든 플러그인끼리는 둘 이상일 수 있다
    (`demo` 의 서버 `tools_search` 와 `demo_tools` 의 서버 `search` 는 같은 도구 이름이다)."""
    if not tool.startswith(PLUGIN_TOOL):
        return []
    rest = tool[len(PLUGIN_TOOL):]
    return sorted(p for p in plugins if rest.startswith(norm(p) + "_"))


def resolve(raw, skills):
    """호출 · 주입 · 귀속에 적힌 스킬 이름 → 목록 이름들. 같은 이름이면 그것 · 아니면 `:<이름>` 으로 끝나는 목록 이름 전부 · 없으면 원문."""
    s = raw.strip().lstrip("/")
    if s in skills:
        return [s]
    return sorted(n for n in skills if n.endswith(":" + s)) or [s]


def outcome(kind):
    """짝지은 결과 분류 → ok(content · empty — 성공) · failed(error) · missing(결과 없음)."""
    if kind is None:
        return "missing"
    return "failed" if kind == "error" else "ok"


def tallies(audit, plugins):
    """→ (플러그인 이름별, MCP 도구 이름별, 스킬 목록 이름별) {이름: Counter(ok · failed · missing)}. 플러그인은 plugins 안의 이름만 센다."""
    by_plugin, by_tool, by_skill = (collections.defaultdict(collections.Counter) for _ in range(3))
    skills = audit.listed["skill_listing"]
    for cid, call in audit.mcp.mcp_calls.items():
        out = outcome(audit.mcp.mcp_results.get(cid))
        by_tool[call["name"]][out] += 1
        owners = tool_owners(call["name"], plugins)
        if len(owners) == 1:
            by_plugin[owners[0]][out] += 1
        for p in owners if len(owners) > 1 else ():   # 이름으로 어느 플러그인 호출인지 못 가린다 — 어느 쪽도 UNUSED 로 내지 않는다
            by_plugin[p]["ambiguous"] += 1
    signals = [(outcome(audit.results.get(cid)), kind, value, 1) for cid, (_, kind, value) in audit.calls.items()]
    signals += [("ok", "skill", raw, n) for raw, n in audit.injected.items()]
    signals += [("ok", "skill", raw, n) for raw, n in audit.attributed.items()]
    signals += [("ok", "agent", raw, n) for raw, n in audit.agent_types.items()]
    for out, kind, value, n in signals:
        names = resolve(value, skills) if kind == "skill" else [value]
        for name in names:
            if kind == "skill" and name in skills:
                by_skill[name][out] += n
        for owner in {plugin_of(name) for name in names} & plugins:
            by_plugin[owner][out] += n
    return by_plugin, by_tool, by_skill


def plugin_listed(audit, p, plugins):
    """플러그인 p 가 실린 목록 첨부 이름 집합."""
    seen, where = audit.listed, set()
    if any(plugin_of(n) == p for n in seen["skill_listing"]):
        where.add("skill_listing")
    if any(plugin_of(n) == p for n in seen["agent_listing"]):
        where.add("agent_listing")
    if any(p in tool_owners(n, plugins) for n in seen["deferred_tools"]):   # 이름이 모호하면 후보 모두 — 판정은 owner-ambiguous 로 UNSURE
        where.add("deferred_tools")
    if any(n.startswith("plugin:") and plugin_of(n[len("plugin:"):]) == p for n in seen["mcp_instructions"]):
        where.add("mcp_instructions")
    return where


def server_listing(audit):
    """MCP 서버 키 → 실린 목록 첨부 이름 집합(mcp_instructions 의 서버 이름은 도구 이름 꼴로 접는다)."""
    out = collections.defaultdict(set)
    for n in audit.listed["mcp_instructions"]:
        out[norm(n)].add("mcp_instructions")
    for n in audit.listed["deferred_tools"]:
        server = server_of(n)
        if server:
            out[server].add("deferred_tools")
    return out


def owned_by(owner, keys_of, verdicts):
    """플러그인이 낸 스킬 · 서버 → (끄는 곳, 끄기를 막는 주인 사유). 구성요소는 주인 플러그인 단위로만 꺼지므로 주인 plugin 줄이 전부
    UNUSED 일 때만 사유가 없다 — 주인이 USED · ATTEMPTED · UNSURE 면 그 토글은 쓰는 · 판정할 수 없는 플러그인을 끈다(owner-<판정>).
    주인이 켜진 플러그인이 아니면 끌 대상이 없다(owner-not-enabled · owner \"\" = 플러그인 꼴 서버인데 켜진 플러그인과 맞지 않음)."""
    if owner not in keys_of:
        return "plugin" + (":" + owner if owner else ""), ["owner-not-enabled"]
    return "plugin:" + ",".join(keys_of[owner]), sorted({"owner-" + verdicts[k].lower() for k in keys_of[owner] if verdicts[k] != "UNUSED"})


def config_state(configs, key):
    """pluginConfigs 칸 — none(없음) · enabled:true(값 또는 한 단계 아래 dict 에 enabled true) · present."""
    if key not in configs:
        return "none"
    v = configs[key]
    inner = [v] + [x for x in v.values() if isinstance(x, dict)] if isinstance(v, dict) else []
    return "enabled:true" if any(d.get("enabled") is True for d in inner) else "present"


def judge(t, listed, reasons):
    """USED(성공 1 이상) → ATTEMPTED(호출만) → UNOBSERVED(목록에 없음) → UNSURE(사유 있음) → UNUSED 순서로 먼저 맞는 것."""
    if t["ok"]:
        return "USED"
    if t["failed"] or t["missing"]:
        return "ATTEMPTED"
    if not listed:
        return "UNOBSERVED"
    return "UNSURE" if reasons else "UNUSED"


def render(status, kind, name, t, listed, toggle, reasons, scope=None):
    """출력 한 줄 — 이름 · 개수 · 목록 종류 · 토글 위치 · 설치 범위만(⛔ 경로 · 세션 ID · 본문 없음)."""
    parts = [status, kind, name]
    if status == "USED":
        parts.append(f"uses={t['ok']}")
    if status in ("USED", "ATTEMPTED"):
        parts += [f"failed={t['failed']}", f"missing={t['missing']}"]
    parts.append("listed=" + (",".join(sorted(listed)) or "-"))
    if status in ("UNSURE", "DEPENDED"):
        parts.append("reason=" + ",".join(reasons))
    if status == "DEPENDED":
        parts.append(f"refs={t['refs']}")
    if status != "USED":
        parts.append("toggle=" + toggle)
    if scope is not None:
        parts.append("scope=" + scope)
    return " ".join(parts)


def report(a, host_root) -> int:
    audit = collect(os.path.expanduser(a.projects_root), a.days)
    if audit is None or not audit.files:
        print("UNRUN: --projects-root 아래 기간 안 대화록(*.jsonl) 0개 — 목록 · 사용을 볼 근거가 없다 (⛔ 통과 아님)", file=sys.stderr)
        return UNRUN
    settings, state = load_json(os.path.expanduser(a.settings))
    if not isinstance(settings, dict):
        print(f"UNRUN: --settings 를 읽지 못했다({state}) — 켜진 플러그인 목록이 없다 (⛔ 통과 아님)", file=sys.stderr)
        return UNRUN
    enabled = settings.get("enabledPlugins") if isinstance(settings.get("enabledPlugins"), dict) else {}
    configs = settings.get("pluginConfigs") if isinstance(settings.get("pluginConfigs"), dict) else {}
    keys = sorted(k for k, v in enabled.items() if v is True)
    keys_of = {}
    for key in keys:
        keys_of.setdefault(key.partition("@")[0], []).append(key)
    plugins = set(keys_of)
    records, rec_state = install_records(os.path.expanduser(a.plugins_root))
    mcp_keys = mcp_config_keys(settings, os.path.expanduser(a.claude_json))
    read_why = (["parse-failed"] if audit.parse_failed else []) + (["read-failed"] if audit.read_failed else [])
    by_plugin, by_tool, by_skill = tallies(audit, plugins)
    lines, verdicts = [], {}
    amb_listed = set()   # 목록의 MCP 도구 이름이 둘 이상의 켜진 플러그인에 맞는다 — 어느 쪽 목록인지 몰라 어느 쪽도 UNUSED 로 내지 않는다
    for n in audit.listed["deferred_tools"]:
        owners = tool_owners(n, plugins)
        if len(owners) > 1:
            amb_listed.update(owners)
    bodies, unread = plugin_bodies(keys, records, host_root)
    for key in keys:
        p = key.partition("@")[0]
        scope, why = install_facts(records.get(key, []))
        listed, t = plugin_listed(audit, p, plugins), by_plugin[p]
        why = why + (["owner-ambiguous"] if t["ambiguous"] or p in amb_listed else [])
        why = read_why + why
        verdicts[key] = judge(t, listed, why)
        if verdicts[key] == "UNUSED":
            rx = reference_rx(key, audit.listed["skill_listing"] | audit.listed["agent_listing"])
            refs = {o: sum(1 for text in texts if rx.search(text)) for o, texts in bodies.items() if o != p}
            why = sorted(o for o, n in refs.items() if n)
            if why:
                verdicts[key], t = "DEPENDED", collections.Counter(refs=sum(refs.values()))
        lines.append(render(verdicts[key], "plugin", key, t, listed, "enabledPlugins", why, scope))
    servers = server_listing(audit)
    for key in sorted(set(servers) | ({server_of(n) for n in by_tool} - {None})):
        t = collections.Counter()
        for name, c in by_tool.items():
            if name.startswith("mcp__" + key + "__"):
                t.update(c)
        owners = tool_owners("mcp__" + key + "__", plugins)
        owner = owners[0] if len(owners) == 1 else ("" if key.startswith("plugin_") and not owners else None)
        if len(owners) > 1:   # 어느 플러그인의 서버인지 못 가린다 — 가장 긴 이름을 고르면 남의 토글을 끄라고 낸다
            toggle, why = "plugin:" + ",".join(k for o in owners for k in keys_of[o]), ["owner-ambiguous"]
        elif owner is None:
            toggle, why = (("claude.ai-connector", []) if key.startswith("claude_ai_") else
                           ("mcpServers", []) if key in mcp_keys else ("-", ["no-toggle"]))
        else:
            toggle, why = owned_by(owner, keys_of, verdicts)
        listed = servers.get(key, set())
        lines.append(render(judge(t, listed, read_why + why), "mcp", key, t, listed, toggle, read_why + why))
    for name in sorted(audit.listed["skill_listing"]):
        owner = plugin_of(name)
        toggle, why = owned_by(owner, keys_of, verdicts) if owner else ("skills-dir", [])
        t, listed = by_skill[name], {"skill_listing"}
        lines.append(render(judge(t, listed, read_why + why), "skill", name, t, listed, toggle, read_why + why))
    for key in sorted({k for k, v in enabled.items() if v is False} | {k for k in configs if enabled.get(k) is not True}):
        lines.append(f"LEFTOVER plugin {key} enabledPlugins={'false' if enabled.get(key) is False else 'absent'} "
                     f"pluginConfigs={config_state(configs, key)}")
    lines.append(f"SUMMARY parse_failed={audit.parse_failed} read_failed={audit.read_failed} skipped_old={audit.skipped_old} "
                 f"files={audit.files} install_record={rec_state} deps_unread={unread}")
    print("\n".join(lines))
    return OK


def self_test() -> int:
    cases = []

    def case(name, ok, got=""):
        cases.append(bool(ok))
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f" — {got}"))

    def run(*argv, host="no-host"):   # 합성 플러그인 이름을 이 저장소 본문에서 찾지 않는다
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = main(list(argv), host)
        return rc, out.getvalue()

    def use(i, name, inp=None, side=False):
        return {"type": "assistant", "isSidechain": side, "sessionId": "SIDMARK7f3",
                "message": {"id": "m" + i, "role": "assistant", "content": [{"type": "tool_use", "id": "t" + i, "name": name, "input": inp or {}}]}}

    def result(i, err=False, body="BODYMARK9q2", side=False):
        return {"type": "user", "isSidechain": side, "sessionId": "SIDMARK7f3",
                "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t" + i, "content": body, "is_error": err}]}}

    def said(text):
        return {"type": "user", "isSidechain": False, "sessionId": "SIDMARK7f3", "message": {"role": "user", "content": text}}

    def attributed(mid, skill):
        return {"type": "assistant", "isSidechain": False, "sessionId": "SIDMARK7f3", "attributionSkill": skill,
                "message": {"id": mid, "role": "assistant", "content": [{"type": "text", "text": "BODYMARK9q2"}]}}

    def listing(kind, field, names):
        return {"type": "attachment", "isSidechain": False, "attachment": {"type": kind, field: names}}

    def write(path, rows, tail=""):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(r) + "\n" for r in rows) + tail)

    def digest(top):
        h = hashlib.sha256()
        for folder, subdirs, files in os.walk(top):
            subdirs.sort()
            for n in sorted(files):
                p = os.path.join(folder, n)
                with open(p, "rb") as fh:
                    h.update(p.encode("utf-8") + b"\0" + fh.read() + b"\0")
        return h.hexdigest()

    def no_unused(lines):
        return not any(ln.startswith("UNUSED ") for ln in lines)

    def toggle_of(ln):
        return next((w[len("toggle="):] for w in ln.split(" ") if w.startswith("toggle=")), "")

    def owned_unused(lines):
        """UNUSED 스킬 · 서버 줄의 plugin 토글 목록 · 그 토글이 가리키는 플러그인이 모두 UNUSED plugin 줄인가."""
        plugs = {ln.split(" ")[2] for ln in lines if ln.startswith("UNUSED plugin ")}
        owned = [toggle_of(ln) for ln in lines if ln.startswith(("UNUSED skill ", "UNUSED mcp ")) and toggle_of(ln).startswith("plugin")]
        return owned, all(x.startswith("plugin:") and set(x[len("plugin:"):].split(",")) <= plugs for x in owned)

    plugins = ["a", "b", "c", "d", "e", "f", "fz", "g", "h", "j", "n"]
    with tempfile.TemporaryDirectory() as t:
        proj, cfg, plug = os.path.join(t, "projects"), os.path.join(t, "settings.json"), os.path.join(t, "plugins")
        enabled = {k + "@m": True for k in plugins}
        enabled["off@m"] = False
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump({"enabledPlugins": enabled, "pluginConfigs": {"off@m": {}, "cfg@m": {"options": {"enabled": True}}}}, fh)
        recs = {}
        for k in plugins:
            if k in ("c", "n"):   # c: 설치 기록 · 목록 둘 다 없음(UNOBSERVED) · n: 목록에만 있고 설치 기록 없음(UNSURE no-install-record)
                continue
            root = os.path.join(t, "plug", k)
            os.makedirs(os.path.join(root, "hooks" if k == "g" else ".claude-plugin"))
            recs[k + "@m"] = [{"scope": "user", "installPath": root}]
        with open(os.path.join(t, "plug", "g", "hooks", "hooks.json"), "w", encoding="utf-8") as fh:
            fh.write("{}")
        os.makedirs(plug)
        with open(os.path.join(plug, "installed_plugins.json"), "w", encoding="utf-8") as fh:
            json.dump({"version": 2, "plugins": recs}, fh)
        write(os.path.join(proj, "p", "SIDMARK7f3.jsonl"), [
            listing("skill_listing", "names", ["a:x", "b:y", "d:z", "e:w", "f:v", "fz:u", "g:h", "j:t", "n:z", "zz:q", "solo", "kit", "idle"]),
            listing("agent_listing_delta", "addedTypes", ["h:worker", "general-purpose"]),
            listing("deferred_tools_delta", "addedNames", ["mcp__context7__query-docs", "mcp__other__t", "mcp__plugin_a_srv__q",
                                                          "mcp__plugin_a_idle__t", "mcp__plugin_zz_srv__t", "mcp__proj_srv__t"]),
            listing("mcp_instructions_delta", "addedNames", ["plugin:a:srv", "context7", "idle srv"]),
            use("1", "mcp__plugin_a_srv__q"), result("1"),
            use("2", "mcp__plugin_d_srv__q"), result("2", err=True),
            use("3", "mcp__plugin_e_srv__q"),
            use("5", "mcp__plugin_fz_serena__find_symbol"), result("5", body="Error: No active project. BODYMARK9q2"),
            use("6", "mcp__context7__query-docs"), result("6"),
            use("7", "Skill", {"skill": "x"}), result("7", body="Launching skill: a:x"),
            attributed("mj", "j:t"), attributed("mj", "j:t"),
            said(f"<{COMMAND_TAG}>/solo</{COMMAND_TAG}>"),
            said("Base directory for this skill: " + os.path.join(t, "skills", "kit") + "\n\nBODYMARK9q2")])
        sub = os.path.join(proj, "p", "SIDMARK7f3", "subagents")
        write(os.path.join(sub, "agent-1.jsonl"), [use("4", "mcp__plugin_f_srv__q", side=True), result("4", side=True)])
        write(os.path.join(sub, "workflows", "wf_x", "agent-9.jsonl"), [said("work")])
        with open(os.path.join(sub, "workflows", "wf_x", "agent-9.meta.json"), "w", encoding="utf-8") as fh:
            json.dump({"agentType": "h:worker"}, fh)
        old = os.path.join(proj, "p", "old.jsonl")
        write(old, [use("8", "mcp__plugin_b_srv__q"), result("8")])
        past = time.time() - 400 * 86400
        os.utime(old, (past, past))
        cj = os.path.join(t, "claude.json")   # 기대값 출처: 손 판정 — 설정에 있는 서버만 mcpServers 로 끌 수 있다(no-toggle 규칙 · docstring)
        with open(cj, "w", encoding="utf-8") as fh:
            json.dump({"mcpServers": {"idle srv": {}}, "projects": {"/x": {"mcpServers": {"proj_srv": {}}}}}, fh)
        args = ["--projects-root", proj, "--settings", cfg, "--plugins-root", plug, "--claude-json", cj]
        before = digest(t)
        rc, out = run(*args, "--days", "30")
        after = digest(t)
        got = out.splitlines()
        want = ["USED plugin a@m uses=2 failed=0 missing=0 listed=deferred_tools,mcp_instructions,skill_listing scope=user",
                "UNUSED plugin b@m listed=skill_listing toggle=enabledPlugins scope=user",
                "UNOBSERVED plugin c@m listed=- toggle=enabledPlugins scope=-",
                "ATTEMPTED plugin d@m failed=1 missing=0 listed=skill_listing toggle=enabledPlugins scope=user",
                "ATTEMPTED plugin e@m failed=0 missing=1 listed=skill_listing toggle=enabledPlugins scope=user",
                "USED plugin f@m uses=1 failed=0 missing=0 listed=skill_listing scope=user",
                "ATTEMPTED plugin fz@m failed=1 missing=0 listed=skill_listing toggle=enabledPlugins scope=user",
                "UNSURE plugin g@m listed=skill_listing reason=hooks toggle=enabledPlugins scope=user",
                "USED plugin h@m uses=1 failed=0 missing=0 listed=agent_listing scope=user",
                "USED plugin j@m uses=1 failed=0 missing=0 listed=skill_listing scope=user",
                "UNSURE plugin n@m listed=skill_listing reason=no-install-record toggle=enabledPlugins scope=-"]
        case("plugin-verdicts — 성공 결과 = USED(하위 대화록 isSidechain 줄 · agentType · attributionSkill 포함) · 오류 · 결과 없음 = ATTEMPTED · "
             "'Error: No active project' 심볼 결과 = 실패 · 목록에 없음 = UNOBSERVED(설치 기록 없음보다 먼저) · 훅 · 설치 기록 없음 = UNSURE",
             rc == OK and [ln for ln in got if ln.startswith(("USED plugin", "UNUSED plugin", "UNOBSERVED plugin", "ATTEMPTED plugin",
                                                                "UNSURE plugin"))] == want, out)
        want = ["USED mcp context7 uses=1 failed=0 missing=0 listed=deferred_tools,mcp_instructions",
                "UNUSED mcp idle_srv listed=mcp_instructions toggle=mcpServers",
                "UNSURE mcp other listed=deferred_tools reason=no-toggle toggle=-",
                "UNSURE mcp plugin_a_idle listed=deferred_tools reason=owner-used toggle=plugin:a@m",
                "USED mcp plugin_a_srv uses=1 failed=0 missing=0 listed=deferred_tools,mcp_instructions",
                "ATTEMPTED mcp plugin_d_srv failed=1 missing=0 listed=- toggle=plugin:d@m",
                "ATTEMPTED mcp plugin_e_srv failed=0 missing=1 listed=- toggle=plugin:e@m",
                "USED mcp plugin_f_srv uses=1 failed=0 missing=0 listed=-",
                "ATTEMPTED mcp plugin_fz_serena failed=1 missing=0 listed=- toggle=plugin:fz@m",
                "UNSURE mcp plugin_zz_srv listed=deferred_tools reason=owner-not-enabled toggle=plugin",
                "UNUSED mcp proj_srv listed=deferred_tools toggle=mcpServers"]
        case("mcp-server-verdicts — 서버 단위: mcp_instructions 이름(공백 → _) · deferred_tools 이름으로 실린 서버 · 도구 이름 머리로 센 사용 · "
             "플러그인 서버는 plugin:<이름@마켓> 으로만 끄고 주인이 UNUSED 가 아니면 UNSURE owner-<판정> · 켜지지 않은 플러그인 꼴은 owner-not-enabled",
             [ln for ln in got if ln.split(" ", 2)[1:2] == ["mcp"]] == want, out)
        want = ["USED skill a:x uses=1 failed=0 missing=0 listed=skill_listing",
                "UNUSED skill b:y listed=skill_listing toggle=plugin:b@m",
                "UNSURE skill d:z listed=skill_listing reason=owner-attempted toggle=plugin:d@m",
                "UNSURE skill e:w listed=skill_listing reason=owner-attempted toggle=plugin:e@m",
                "UNSURE skill f:v listed=skill_listing reason=owner-used toggle=plugin:f@m",
                "UNSURE skill fz:u listed=skill_listing reason=owner-attempted toggle=plugin:fz@m",
                "UNSURE skill g:h listed=skill_listing reason=owner-unsure toggle=plugin:g@m",
                "UNUSED skill idle listed=skill_listing toggle=skills-dir",
                "USED skill j:t uses=1 failed=0 missing=0 listed=skill_listing",
                "USED skill kit uses=1 failed=0 missing=0 listed=skill_listing",
                "UNSURE skill n:z listed=skill_listing reason=owner-unsure toggle=plugin:n@m",
                "USED skill solo uses=1 failed=0 missing=0 listed=skill_listing",
                "UNSURE skill zz:q listed=skill_listing reason=owner-not-enabled toggle=plugin:zz"]
        case("skill-verdicts — 스킬 단위: Skill 호출(짧은 이름 → `:<이름>` 으로 끝나는 목록 이름 전부) · COMMAND_TAG 감싸개 · 본문 주입 머리말의 폴더 이름 · "
             "attributionSkill(같은 message.id 두 줄 = 한 번) = USED · 안 쓴 스킬 = UNUSED(플러그인 밖 = skills-dir) · 주인 판정이 UNUSED 가 아니면 "
             "UNSURE owner-<판정> · 켜지지 않은 주인은 owner-not-enabled",
             [ln for ln in got if ln.split(" ", 2)[1:2] == ["skill"]] == want, out)
        case("leftover — 꺼진 플러그인(enabledPlugins false)과 켜지지 않은 플러그인의 pluginConfigs(enabled:true)를 LEFTOVER 로 따로 보인다",
             [ln for ln in got if ln.startswith("LEFTOVER ")] == ["LEFTOVER plugin cfg@m enabledPlugins=absent pluginConfigs=enabled:true",
                                                                   "LEFTOVER plugin off@m enabledPlugins=false pluginConfigs=present"], out)
        case("summary-privacy-readonly — SUMMARY 가 끝줄 · 경로 · 세션 ID · 도구 결과 본문 표식 · 대화록 파일 이름 없음 · 입력 트리 해시 전후 같음",
             got[-1:] == ["SUMMARY parse_failed=0 read_failed=0 skipped_old=1 files=3 install_record=ok deps_unread=2"] and t not in out
             and os.path.realpath(t) not in out and "SIDMARK7f3" not in out and "BODYMARK9q2" not in out and ".jsonl" not in out
             and before == after, out)
        rc2, out2 = run(*args, "--days", "36500")
        got2 = out2.splitlines()
        case("skipped-old — 기간 밖 파일은 읽지 않는다(skipped_old=1 · b 는 UNUSED) · 기간을 넓히면 같은 파일의 성공 호출로 USED",
             "UNUSED plugin b@m listed=skill_listing toggle=enabledPlugins scope=user" in got and rc2 == OK
             and "USED plugin b@m uses=1 failed=0 missing=0 listed=skill_listing scope=user" in got2
             and got2[-1:] == ["SUMMARY parse_failed=0 read_failed=0 skipped_old=0 files=4 install_record=ok deps_unread=2"], out2)
        case("component-owner — UNUSED 스킬 · 서버 줄의 plugin 토글은 UNUSED plugin 줄만 가리킨다 · 기간을 넓혀 주인 b 가 USED 가 되면 "
             "b:y 는 UNSURE owner-used(그 토글이 쓰는 플러그인을 끈다)",
             owned_unused(got) == (["plugin:b@m"], True) and owned_unused(got2) == ([], True)
             and "UNSURE skill b:y listed=skill_listing reason=owner-used toggle=plugin:b@m" in got2, out2)
        broken = os.path.join(proj, "p", "broken.jsonl")
        write(broken, [{"type": "assistant", "message": "BODYMARK9q2"}, {"type": "assistant", "message": []},
                       {"type": "user", "message": {"content": {"x": 1}}}], tail='{"broken\n')
        rc, out = run(*args, "--days", "30")
        os.remove(broken)
        got = out.splitlines()
        case("parse-failed — 판독 실패 줄(JSON 아님 · message 꼴이 다른 줄 — 감사를 멈추지 않고 센다)이 1건이라도 있으면 UNUSED 를 내지 않고 "
             "같은 후보(플러그인 · 서버 · 스킬)를 UNSURE reason=parse-failed 로",
             rc == OK and no_unused(got) and "UNSURE plugin b@m listed=skill_listing reason=parse-failed toggle=enabledPlugins scope=user" in got
             and "UNSURE mcp idle_srv listed=mcp_instructions reason=parse-failed toggle=mcpServers" in got
             and "UNSURE skill idle listed=skill_listing reason=parse-failed toggle=skills-dir" in got and "BODYMARK9q2" not in out
             and got[-1:] == ["SUMMARY parse_failed=4 read_failed=0 skipped_old=1 files=4 install_record=ok deps_unread=2"], out)
        scope2, why2 = install_facts([{"scope": "user", "installPath": os.path.join(t, "plug", "a")},
                                      {"scope": "project", "installPath": os.path.join(t, "plug", "gone")}])
        case("install-path-missing — 설치 기록 중 하나라도 폴더가 없으면(다른 범위) 읽은 폴더가 있어도 그 사유를 남긴다",
             scope2 == "project,user" and "install-path-missing" in why2, str((scope2, why2)))
        amb = os.path.join(t, "amb")   # GPT review P2 — demo 서버 tools_search 호출과 demo_tools 서버 search 호출은 같은 이름이다
        amb_recs = {}
        for k in ("demo", "demo_tools"):
            os.makedirs(os.path.join(amb, "plug", k, ".claude-plugin"))
            amb_recs[k + "@m"] = [{"scope": "user", "installPath": os.path.join(amb, "plug", k)}]
        os.makedirs(os.path.join(amb, "plugins"))
        with open(os.path.join(amb, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as fh:
            json.dump({"version": 2, "plugins": amb_recs}, fh)
        with open(os.path.join(amb, "settings.json"), "w", encoding="utf-8") as fh:
            json.dump({"enabledPlugins": {"demo@m": True, "demo_tools@m": True}}, fh)
        write(os.path.join(amb, "projects", "p", "SIDMARK7f3.jsonl"), [
            listing("mcp_instructions_delta", "addedNames", ["plugin:demo:tools_search"]),
            use("a1", "mcp__plugin_demo_tools_search__x"), result("a1")])
        rc, out = run("--projects-root", os.path.join(amb, "projects"), "--settings", os.path.join(amb, "settings.json"),
                      "--plugins-root", os.path.join(amb, "plugins"), "--claude-json", os.path.join(amb, "absent.json"), "--days", "30")
        got = out.splitlines()
        case("owner-ambiguous — 이름이 둘 이상의 켜진 플러그인에 맞는 MCP 호출은 어느 쪽에도 세지 않고, 목록에 오른 쪽을 UNUSED 대신 "
             "UNSURE reason=owner-ambiguous 로",
             rc == OK and no_unused(got)
             and "UNSURE plugin demo@m listed=mcp_instructions reason=owner-ambiguous toggle=enabledPlugins scope=user" in got, out)
        write(os.path.join(amb, "projects2", "p", "SIDMARK7f3.jsonl"), [   # GPT validate ISSUE-003 — 호출 0 · 서버만 목록 · demo 는 스킬로 씀
            listing("mcp_instructions_delta", "addedNames", ["plugin:demo:tools_search"]),
            listing("deferred_tools_delta", "addedNames", ["mcp__plugin_demo_tools_search__x"]),
            listing("skill_listing", "addedNames", ["demo:foo"]),
            use("s1", "Skill", {"skill": "demo:foo"}), result("s1", body="Launching skill: demo:foo")])
        rc, out = run("--projects-root", os.path.join(amb, "projects2"), "--settings", os.path.join(amb, "settings.json"),
                      "--plugins-root", os.path.join(amb, "plugins"), "--claude-json", os.path.join(amb, "absent.json"), "--days", "30")
        got = out.splitlines()
        case("owner-ambiguous-server — 호출 0 인 모호한 서버 줄과 목록만 모호한 플러그인 줄도 가장 긴 이름의 토글로 UNUSED 를 내지 않고 "
             "UNSURE reason=owner-ambiguous(토글은 후보 모두)",
             rc == OK and no_unused(got)
             and "UNSURE mcp plugin_demo_tools_search listed=deferred_tools,mcp_instructions reason=owner-ambiguous "
                 "toggle=plugin:demo@m,demo_tools@m" in got
             and "UNSURE plugin demo_tools@m listed=deferred_tools reason=owner-ambiguous toggle=enabledPlugins scope=user" in got, out)
        dep = os.path.join(t, "dep")
        body = {"caller": ("skills/x/SKILL.md", "eval 은 `tool-maker` 의 run_loop.py 를 쓴다. release notes 는 `notes` 칸에 쓴다 · https://quiet.com/quiet 의 quiet 모드"), "tool-maker": ("skills/x/SKILL.md", "x"),
                "quiet": ("skills/x/SKILL.md", "quiet · quiet:notes 자기 이름은 참조가 아니다"), "host": ("scripts/x.py", "# /quiet:notes 를 부른다")}
        for k, (rel, text) in body.items():
            os.makedirs(os.path.dirname(os.path.join(dep, "plug", k, rel)))
            os.makedirs(os.path.join(dep, "plug", k, ".claude-plugin"))
            for path, value in ((rel, text), (".claude-plugin/plugin.json", json.dumps({"name": k}))):
                with open(os.path.join(dep, "plug", k, path), "w", encoding="utf-8") as fh:
                    fh.write(value)
        on = ["caller", "tool-maker", "quiet"]
        write(os.path.join(dep, "plugins", "installed_plugins.json"), [
            {"plugins": {k + "@m": [{"scope": "user", "installPath": os.path.join(dep, "plug", k)}] for k in on}}])
        write(os.path.join(dep, "settings.json"), [{"enabledPlugins": {k + "@m": True for k in on}}])
        write(os.path.join(dep, "projects", "p", "SIDMARK7f3.jsonl"), [
            listing("skill_listing", "names", ["caller:x", "tool-maker:tool-maker", "quiet:notes"]), use("d1", "Skill", {"skill": "caller:x"}), result("d1")])
        dep_args = ("--projects-root", os.path.join(dep, "projects"), "--settings", os.path.join(dep, "settings.json"),
                    "--plugins-root", os.path.join(dep, "plugins"), "--claude-json", os.path.join(dep, "absent.json"), "--days", "30")
        rc, out = run(*dep_args)
        got = out.splitlines()
        case("f1218-depended — 켜진 다른 플러그인 본문이 이름을 부르면 끄기 후보(UNUSED)가 아니라 DEPENDED reason=<부르는 플러그인> · 그 스킬도 후보가 아니다 · "
             "보통 낱말(notes · quiet.com)과 자기 본문은 참조가 아니라 quiet 는 UNUSED 그대로",
             rc == OK and "DEPENDED plugin tool-maker@m listed=skill_listing reason=caller refs=1 toggle=enabledPlugins scope=user" in got
             and "UNSURE skill tool-maker:tool-maker listed=skill_listing reason=owner-depended toggle=plugin:tool-maker@m" in got
             and "UNUSED plugin quiet@m listed=skill_listing toggle=enabledPlugins scope=user" in got, out)
        rc, out = run(*dep_args, host=os.path.join(dep, "plug", "host"))
        case("f1218-host-counts — 이 파일이 든 플러그인은 설정에 없어도 켜진 것으로 대조한다",
             rc == OK and "DEPENDED plugin quiet@m listed=skill_listing reason=host refs=1 toggle=enabledPlugins scope=user" in out.splitlines(), out)
        rx = reference_rx("quiet@m", set())
        named = [bool(rx.search(x)) for x in ("`quiet` 플러그인을 켠다", "**quiet** plugin", "quiet 플러그인", "`quiet` 상태로 둔다")]
        case("f1218-quoted-plugin-name — 백틱 · 굵은 글씨로 감싼 플러그인 이름도 부르는 말이다 · 보통 낱말은 아니다", named == [True, True, True, False], named)
        if os.geteuid() == 0:   # root 는 권한 000 파일도 읽는다 — 이 경우를 만들 수 없다
            print("SKIP  read-failed — root 는 권한 000 파일도 읽어 이 경우를 만들 수 없다")
        else:
            locked = os.path.join(proj, "p", "locked.jsonl")
            write(locked, [said("x")])
            os.chmod(locked, 0)
            try:
                rc, out = run(*args, "--days", "30")
            finally:
                os.chmod(locked, 0o600)
                os.remove(locked)
            got = out.splitlines()
            case("read-failed — 읽지 못한 대화록(권한 000)이 있으면 SUMMARY read_failed=1 · UNUSED 없이 UNSURE reason=read-failed",
                 rc == OK and no_unused(got) and "UNSURE plugin b@m listed=skill_listing reason=read-failed toggle=enabledPlugins scope=user" in got
                 and got[-1:] == ["SUMMARY parse_failed=0 read_failed=1 skipped_old=1 files=4 install_record=ok deps_unread=2"], out)
        empty = os.path.join(t, "empty")
        os.makedirs(empty)
        stale = os.path.join(t, "stale", "p", "x.jsonl")
        write(stale, [said("x")])
        os.utime(stale, (past, past))
        rcs = [run("--projects-root", os.path.join(t, "absent"), "--settings", cfg, "--plugins-root", plug)[0],
               run("--projects-root", empty, "--settings", cfg, "--plugins-root", plug)[0],
               run("--projects-root", os.path.join(t, "stale"), "--settings", cfg, "--plugins-root", plug, "--days", "30")[0],
               run("--projects-root", proj, "--settings", os.path.join(t, "absent.json"), "--plugins-root", plug)[0]]
        cli = subprocess.run([sys.executable, os.path.abspath(__file__), "--projects-root", os.path.join(t, "absent"), "--settings", cfg],
                             capture_output=True, text=True)
        case("unrun — 대화록 0개(루트 없음 · 빈 폴더 · 전부 기간 밖) · 설정을 읽지 못함은 exit 2 · 진입점 exit 도 2 · stdout 없음",
             rcs == [UNRUN] * 4 and cli.returncode == UNRUN and cli.stdout == "", (rcs, cli.returncode))
    print(f"self-test {sum(cases)}/{len(cases)} passed")
    return OK if all(cases) else 1


def main(argv=None, host_root=HOST_ROOT) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--projects-root", default="~/.claude/projects", help="대화록 루트 — 아래 모든 *.jsonl(하위 대화록 포함)을 읽는다")
    ap.add_argument("--settings", default="~/.claude/settings.json", help="enabledPlugins · pluginConfigs 를 읽는 설정(쓰지 않는다)")
    ap.add_argument("--plugins-root", default="~/.claude/plugins", help="설치 기록 installed_plugins.json 이 든 폴더")
    ap.add_argument("--claude-json", default="~/.claude.json", help="mcpServers 키(최상위 · projects.*)만 읽는 사용자 설정 — 서버를 끌 곳 판정(쓰지 않는다)")
    ap.add_argument("--days", type=float, default=30.0, help="이 날 수 안에 고친 대화록만 읽는다(밖은 skipped_old)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    return self_test() if a.self_test else report(a, host_root)


if __name__ == "__main__":
    sys.exit(main())
