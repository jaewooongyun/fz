#!/usr/bin/env python3
"""agent_concurrency.py — 한 세션에서 지금 도는 하위 에이전트 수를 모델별로 세고, 더 띄워도 세션 전역 상한 안인지 판정한다 (F-1204).

왜: `guides/model-guide.md` §5 의 동시 실행 상한은 세션 전역인데 띄우기 전 판정은 Workflow 개수를 세는 눈대중에 맡겨져 있었다 —
Workflow 하나가 opus 를 여럿 띄우고 백그라운드 Agent 도 같은 상한을 나눠 쓴다. 그래서 Workflow 개수가 아니라 세션 기록에서
에이전트 수를 센다.

원천 (세션 = `<root>/<프로젝트>/<세션>.jsonl` 메인 대화록과 같은 이름의 폴더):
  ① Workflow — `<세션>/subagents/workflows/<run>/journal.jsonl` 에서 끝나지 않은 agentId. agentId 마다 시작과 결과 · 실패를
     공용 fz_readers.journal_order 로 짝짓고 남은 시작이나 짝 결손(key 를 못 읽은 줄 등)이 있으면 돈다고 센다. 모델은 같은 폴더
     `agent-<id>.meta.json` 의 model 이다. agentId 를 못 읽은 시작 · 결과 · 실패 줄이 든 journal 이 --stale-min 안에 쓰였으면
     UNRUN 이다 — 어느 에이전트인지 몰라 세지 못한 0 을 통과로 내지 않는다.
  ② 직접 띄운 에이전트 — `<세션>/subagents/agent-<id>.meta.json`.
     requestShape 가 background 면 메인 대화록의 timestamp 가 있는 queue-operation · attachment 줄에서 완료 알림 블록 하나에
     `<task-id>{id}</task-id>` 와 `<status>` 가 함께 든 알림이 그 에이전트 기록(`agent-<id>.jsonl`)의 마지막 쓰기보다 늦으면 끝났다 —
     알림 뒤 다시 쓰였으면 재개로 보고 센다. 블록 밖의 task-id 는 알림이 아니다.
     background 가 아니면 대화록에 그 meta 의 toolUseId 를 tool_use_id 로 가진 tool_result 가 있으면 끝났다.
  에이전트 기록의 마지막 쓰기가 --stale-min 분보다 오래되면 세지 않고 STALE 로 따로 낸다.
  모델은 이름에 opus · fable 이 들었는지로 가르고 나머지(sonnet 등)는 other 다. meta 에 모델이 없으면 그 에이전트 기록의 응답에 적힌
  모델로 가르고, 아직 응답이 없으면 모른다 — 모르는 에이전트는 opus 와 fable 의 상한에 저마다 더하고 총에는 한 번 더한다(덜 세면 띄우기를
  허락한다 · 첫 응답이 적히면 풀린다). Lead 세션 자신은 subagents 밖이라 세지 않는다.

판정: 한꺼번에 함께 도는 묶음을 주면 (지금 수 + 묶음) 이 opus ≤3 · fable ≤1 · 총 ≤4 중 하나라도 넘을 때 exit 1.
  --stage opus=N,sonnet=N 은 묶음 하나다. 여러 번 주면 묶음마다 따로 견준다 — 차례로 도는 단계를 더하면 실제로 함께 도는 수보다 커진다.
  --add opus=N 은 여러 번 준 것을 모두 더해 묶음 하나로 본다.
  총 = Lead 를 뺀 하위 에이전트 전부다 — 모델을 가리지 않는다(정본 줄의 뜻 · check_global_budget 과 같은 셈 · F-1207).
  값의 정본은 `guides/model-guide.md` §5 '동시 실행 상한' 줄이다 — 아래 상수는 새 정의가 아니다. --add 로 판정할 때마다
  check_global_budget.read_limits 로 정본을 읽어 상수와 대조하고, 못 읽거나 다르면 UNRUN 이다(옛 값으로 판정하지 않는다).
  출력은 개수 · 원천 · 모델 · 나이만 낸다(경로 · 세션 ID 를 내지 않는다).

usage: agent_concurrency.py --session <id> [--root <세션 기록 루트>] [--stale-min 30] [--stage opus=N[,sonnet=N]]… [--add opus=N]… | --self-test
exit: 0 상한 안(묶음을 주지 않으면 보고만) · 1 더하면 상한을 넘는다(앞 것이 끝난 뒤 띄운다) ·
      2 UNRUN — 세션 기록 · 상한 정본을 못 찾거나 못 읽었다(stderr 첫 줄 'UNRUN:' · ⛔ 통과 아님)
Python 3.9 stdlib 전용.
"""
import argparse
import contextlib
import datetime
import glob
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import time

OK, OVER, UNRUN = 0, 1, 2
# ⛔ N6 루트 앵커 — lint_contracts ANCHOR_LINES 허용 형태와 정확히 일치
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import check_global_budget  # noqa: E402 — 형제 모듈(상한 정본 판독의 한 곳 · read_limits)
import fz_readers  # noqa: E402 — 형제 모듈(Workflow journal 시작 · 결과 · 실패 짝짓기의 한 곳)

# 정본 guides/model-guide.md §5 '동시 실행 상한' 줄의 세 값 — 새 정의가 아니다(--add 판정마다 canon_limits 가 정본과 대조한다)
MAX_OPUS, MAX_FABLE, MAX_TOTAL = 3, 1, 4
PLUGIN_ROOT = os.path.dirname(SCRIPT_DIR)
NOTICE_KINDS = ("queue-operation", "attachment")
# 완료 알림 블록 — 태그 이름을 나눠 적는다: 그 태그 글자를 그대로 실은 changeset 은 적용본에 역슬래시가 끼어 남는 일이 있다(F-551)
NOTICE_TAG = "task-" + "notification"
NOTICE_BLOCK = re.compile("<" + NOTICE_TAG + ">(.*?)</" + NOTICE_TAG + ">", re.S)
TASK_ID = re.compile(r"<task-id>([^<]+)</task-id>")


def default_root():
    """세션 기록 루트 — Claude Code 설정 폴더(env CLAUDE_CONFIG_DIR · 없으면 ~/.claude)의 projects. check_loaded_version 의 설치 기록 경로와 같은 규약."""
    return os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"), "projects")


class Unrun(Exception):
    """세션 기록 · 상한 정본을 못 찾거나 못 읽었다 — 판정 불가(exit 2 · 통과 아님)."""


def _jsonl(path, what, keep=None, broken=None):
    """JSONL 파일 → dict 줄을 차례로. 못 읽으면 Unrun. `keep` 이 있으면 그 글자 중 하나가 든 줄만 파싱한다.
    `broken` 이 list 면 못 읽은 줄(JSON 아님 · dict 아님 · 줄바꿈 없는 끝 줄 · UTF-8 깨짐)마다 1 을 붙인다 — journal 은 이것으로 agentId 를
    못 읽은 줄처럼 다룬다(덜 세지 않는다 · 쓰는 중이던 끝 줄인지는 workflow_agents 가 한 번 다시 읽어 가른다).
    ponytail: 대화록의 깨진 줄(쓰는 중인 끝 줄 포함)은 건너뛴다 — 그 줄이 결과 · 알림이면 더 센다(띄우기를 막는 쪽)."""
    try:
        with open(path, encoding="utf-8", errors="replace" if broken is None else "surrogateescape") as fh:
            for line in fh:
                if keep and not any(k in line for k in keep):
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    ev = None
                if broken is not None and (not line.endswith("\n") or re.search("[\udc80-\udcff]", line)):   # 못 푼 바이트 — 글에 든 정상 문자 U+FFFD 는 깨진 것이 아니다
                    ev = None   # 쓰는 중인 끝 줄 · UTF-8 이 깨진 줄은 JSON 으로 읽혀도 온전한 기록이 아니다(F-1208)
                if isinstance(ev, dict):
                    yield ev
                elif broken is not None and line.strip():
                    broken.append(1)
    except OSError as e:
        raise Unrun(f"{what} 를 읽지 못했다 — {type(e).__name__}") from e


def _pause():
    """journal 에 깨진 줄이 있을 때 한 번 다시 읽기 전 기다림 — 쓰는 중이던 끝 줄이 온전해질 시간. self-test 가 바꿔 끼운다."""
    time.sleep(0.2)


def _meta(path):
    """agent-<id>.meta.json → dict. 없으면 {} · 있는데 못 읽으면 Unrun."""
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError) as e:
        raise Unrun(f"{os.path.basename(path)} 를 읽지 못했다 — {type(e).__name__}") from e
    return meta if isinstance(meta, dict) else {}


def _model(base, meta):
    """에이전트 하나의 모델 — meta 의 model. 비었거나 inherit 면 그 에이전트 기록(base.jsonl)의 응답에 적힌 첫 모델(`<synthetic>` 같은 표지는
    뺀다). 아직 응답이 없으면 None."""
    name = meta.get("model")
    if isinstance(name, str) and name not in ("", "inherit"):
        return name
    for ev in _jsonl(base + ".jsonl", "에이전트 기록", keep=('"model"',)) if os.path.isfile(base + ".jsonl") else ():
        msg = ev.get("message")
        name = msg.get("model") if isinstance(msg, dict) else None
        if isinstance(name, str) and name[:1] not in ("", "<"):
            return name
    return None


def _last_write(*paths):
    """에이전트 기록의 마지막 쓰기 — 앞에서부터 있는 첫 파일의 mtime(기록이 아직 없으면 meta · journal 로 갈음). 다 없으면 None."""
    for p in paths:
        try:
            return os.path.getmtime(p)
        except OSError:
            continue
    return None


def _epoch(ts):
    """ISO 8601 시각(끝 Z 허용) → epoch 초. 못 읽거나 시간대가 없으면 None — 그 알림은 없는 것으로 본다(세는 쪽)."""
    if not isinstance(ts, str):
        return None
    try:
        d = datetime.datetime.fromisoformat(ts[:-1] + "+00:00" if ts.endswith("Z") else ts)
    except ValueError:
        return None
    return d.timestamp() if d.tzinfo is not None else None


def _texts(v):
    """JSON 값 안의 문자열을 하나씩 — 알림이 어느 칸(content · attachment 의 prompt 등)에 실려도 찾는다."""
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _texts(x)
    elif isinstance(v, list):
        for x in v:
            yield from _texts(x)


def find_session(root, sid):
    """(메인 대화록, 세션 폴더). 못 찾으면 Unrun — 세지 못한 0 을 통과로 내지 않는다."""
    if not sid or sid in (".", "..") or "/" in sid or os.sep in sid:
        raise Unrun('세션 id 가 비었거나 경로 글자를 품는다 — --session "$CLAUDE_CODE_SESSION_ID" 를 준다')
    if not os.path.isdir(root):
        raise Unrun("세션 기록 루트(--root)가 없다")
    hits = sorted(glob.glob(os.path.join(glob.escape(root), "*", glob.escape(sid) + ".jsonl")))
    if len(hits) != 1:
        raise Unrun(f"세션 대화록 <프로젝트>/<세션>.jsonl 이 --root 아래 {len(hits)}곳이다(1곳이어야 한다)")
    return hits[0], hits[0][: -len(".jsonl")]


def read_transcript(path):
    """메인 대화록 → (tool_result 로 끝난 tool_use_id 집합, task-id → 가장 늦은 완료 알림 시각).
    알림 = 완료 알림 블록 하나 안에 `<task-id>` 와 `<status>` 가 함께 든 것 — 블록 밖의 task-id(인용 · 다른 알림 뒤의 글)는 알림이 아니다."""
    done, notices = set(), {}
    for ev in _jsonl(path, "메인 대화록", keep=("tool_result", "task-id")):
        msg = ev.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        for b in content if isinstance(content, list) else ():
            if isinstance(b, dict) and b.get("type") == "tool_result" and isinstance(b.get("tool_use_id"), str):
                done.add(b["tool_use_id"])
        at = _epoch(ev.get("timestamp")) if ev.get("type") in NOTICE_KINDS else None
        for text in _texts(ev) if at is not None else ():
            for block in NOTICE_BLOCK.findall(text):
                if "<status>" in block:
                    for tid in TASK_ID.findall(block):
                        notices[tid] = max(at, notices.get(tid, at))
    return done, notices


def workflow_agents(sess):
    """Workflow 에이전트 → (끝나지 않은 행 [(원천, 모델, 마지막 쓰기)], agentId 를 못 읽은 줄 [(줄 수, journal 마지막 쓰기)])."""
    rows, unread = [], []
    for jp in sorted(glob.glob(os.path.join(glob.escape(sess), "subagents", "workflows", "*", "journal.jsonl"))):
        run = os.path.dirname(jp)
        for again in (False, True):   # 깨진 줄이 있으면 한 번만 다시 읽는다 — 쓰는 중이던 끝 줄은 온전해지고, 깨진 채 남은 줄은 그대로 센다
            broken = []
            events = [(ev.get("type"), ev.get("key"), ev.get("agentId")) for ev in _jsonl(jp, "Workflow journal", broken=broken)]
            if not broken or again:
                break
            _pause()
        # 빈 agentId 도 어느 에이전트인지 모른다 — 하나로 세면 opus · fable 상한을 넘겨 띄운다
        _, lost = fz_readers.journal_order([(t, k, None) for t, k, a in events if not (isinstance(a, str) and a)])   # agentId 를 None 으로 — 시작 · 결과 · 실패가 전부 결손으로 나온다
        if lost or broken:   # 깨진 줄도 어느 에이전트의 시작인지 모른다 — 건너뛰면 도는 에이전트를 덜 센다
            unread.append((len(lost) + len(broken), _last_write(jp)))
        for aid in sorted({a for _, _, a in events if isinstance(a, str) and a}):
            left, bad = fz_readers.journal_order([e for e in events if e[2] == aid])   # agentId 마다 짝짓는다
            if left or bad:   # 남은 시작 · 짝 결손(key 를 못 읽은 줄 · 시작 없는 결과)은 도는 쪽으로 센다 — 덜 세면 띄우기를 허락한다
                base = os.path.join(run, f"agent-{aid}")
                rows.append(("wf", _model(base, _meta(base + ".meta.json")), _last_write(base + ".jsonl", base + ".meta.json", jp)))
    return rows, unread


def direct_agents(sess, done, notices):
    """끝나지 않은 직접 호출 에이전트 [(원천, 모델, 마지막 쓰기)]."""
    rows = []
    for mp in sorted(glob.glob(os.path.join(glob.escape(sess), "subagents", "agent-*.meta.json"))):
        aid = os.path.basename(mp)[len("agent-"): -len(".meta.json")]
        meta = _meta(mp)
        last = _last_write(mp[: -len(".meta.json")] + ".jsonl", mp)
        if meta.get("requestShape") == "background":
            at = notices.get(aid)   # 띄운 직후의 tool_result 는 끝이 아니다 — 알림과 기록의 마지막 쓰기로 가른다
            if at is not None and last is not None and at > last:
                continue
        elif isinstance(meta.get("toolUseId"), str) and meta["toolUseId"] in done:
            continue
        rows.append(("direct", _model(mp[: -len(".meta.json")], meta), last))
    return rows


def count(root, sid, stale_min, now=None):
    """세션 하나 → (센 수 {opus · fable · other · unknown}, 센 행, STALE 행). 행 = (분류, 원천, 모델, 마지막 쓰기 나이(분) 또는 None)."""
    transcript, sess = find_session(root, sid)
    done, notices = read_transcript(transcript)
    now = time.time() if now is None else now
    wf, unread = workflow_agents(sess)
    lost = sum(n for n, last in unread if last is None or (now - last) / 60 <= stale_min)
    if lost:
        raise Unrun(f"Workflow journal 에 agentId 를 못 읽은 줄(깨진 줄 포함)이 {lost}개 있다"
                    f"(마지막 쓰기 {stale_min:g}분 안) — 어느 에이전트인지 몰라 셀 수 없다")
    tally, running, stale = {"opus": 0, "fable": 0, "other": 0, "unknown": 0}, [], []
    for src, model, last in wf + direct_agents(sess, done, notices):
        name = (model or "").lower()
        kind = "unknown" if not name else "fable" if "fable" in name else "opus" if "opus" in name else "other"
        age = None if last is None else (now - last) / 60
        # ponytail: STALE 은 기록 파일 mtime 휴리스틱이다 — --stale-min 보다 오래 쓰지 않고 도는 에이전트는 빠지고(과소),
        #   재개로 버려진 옛 agentId(같은 key 에 새 agentId 가 다시 시작 · 옛 시작은 결과 없이 남는다)는 --stale-min 안이면 센다(과대 — 띄우기를 막는 쪽)
        if age is not None and age > stale_min:
            stale.append((kind, src, model, age))
            continue
        tally[kind] += 1
        running.append((kind, src, model, age))
    return tally, running, stale


def parse_add(items):
    """묶음 하나의 `KIND=N` 값들 → {opus, fable, other} — sonnet · haiku 는 other 다(총에만 든다). 꼴이 틀리면 Unrun(판정 불가)."""
    add = {"opus": 0, "fable": 0, "other": 0}
    for it in items:
        k, _, v = it.partition("=")
        k = "other" if k in ("sonnet", "haiku") else k
        if k not in add or not re.fullmatch(r"[0-9]+", v):
            raise Unrun(f"묶음은 opus=N · fable=N · sonnet=N 꼴이다 — {it!r}")
        add[k] += int(v)
    return add


def canon_limits(root=PLUGIN_ROOT):
    """상한 정본(guides/model-guide.md §5)을 check_global_budget.read_limits 로 읽어 상수와 대조한다 — 못 읽거나 다르면 Unrun.
    상수만 믿고 판정하면 정본이 바뀐 뒤 self-test 를 다시 돌리기 전까지 옛 값으로 판정한다."""
    got, err = check_global_budget.read_limits(pathlib.Path(root))
    if err:
        raise Unrun(f"상한 정본을 읽지 못했다 — {err}")
    want = {"opus": MAX_OPUS, "fable": MAX_FABLE, "total": MAX_TOTAL}
    if got != want:
        raise Unrun(f"정본 상한 {got} 이 이 스크립트의 상수 {want} 와 다르다 — 상수를 정본에 맞춘다")


def judge(tally, add):
    """(지금 수 + 더할 수) → (합계 글, 넘는 상한 목록) — 목록이 비면 상한 안.
    총은 모델을 가리지 않는다(check_global_budget 이 같은 정본 줄을 읽는 뜻 · F-1207). 모델을 모르는 것은 두 상한에 저마다 든다."""
    o, f = (tally[k] + tally["unknown"] + add[k] for k in ("opus", "fable"))
    n = sum(tally.values()) + sum(add.values())
    over = [f"opus {o}>{MAX_OPUS}"] if o > MAX_OPUS else []
    over += [f"fable {f}>{MAX_FABLE}"] if f > MAX_FABLE else []
    over += [f"총 {n}>{MAX_TOTAL}"] if n > MAX_TOTAL else []
    return f"opus {o} · fable {f} · 총 {n}", over


def report(tally, running, stale, stale_min):
    """보고 — 개수 · 원천 · 모델 · 나이만(경로 · 세션 ID 없음)."""
    print(f"agent_concurrency: 지금 도는 에이전트 opus {tally['opus']} · fable {tally['fable']} · other {tally['other']}"
          f" · STALE {len(stale)}(마지막 쓰기 {stale_min:g}분 초과 — 세지 않음)")
    for tag, rows in (("RUN  ", running), ("STALE", stale)):
        for kind, src, model, age in rows:
            when = "?" if age is None else f"{age:.0f}분 전"
            print(f"  {tag} {kind:<7} {src:<6} {model or '모델 미상'} · 마지막 쓰기 {when}")
    if tally["unknown"]:
        print(f"  모델을 모르는 에이전트 {tally['unknown']} — 아직 응답이 없다. opus 와 fable 의 상한에 저마다 더한다(첫 응답이 적히면 풀린다)")
    print(f"상한(정본 guides/model-guide.md §5): opus ≤{MAX_OPUS} · fable ≤{MAX_FABLE} · 총 ≤{MAX_TOTAL}(모델 무관 · Lead 제외)")


def self_test():
    """합성 세션 폴더로 판정을 잰다 — 실제 세션 기록은 읽지 않는다. 셀마다 기대값의 출처를 주석으로 단다."""
    now = time.time()
    opus, sonnet, fable = "claude-opus-5-5", "claude-sonnet-5-5", "fable"

    def put(path, text, age_min=None):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        if age_min is not None:
            os.utime(path, (now - age_min * 60, now - age_min * 60))

    def jl(rows):
        return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)

    def ev(kind, key, aid):
        return {"type": kind, "key": key, "agentId": aid}

    def tool_result(tu):
        return {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": tu, "content": "ok"}]}}

    def notice(kind, aid, age_min, tail=""):
        d = datetime.datetime.fromtimestamp(now - age_min * 60, datetime.timezone.utc)
        at = d.strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond // 1000:03d}Z"   # 대화록 시각 꼴(밀리초 · Z)
        body = f"<{NOTICE_TAG}><task-id>{aid}</task-id><status>completed</status></{NOTICE_TAG}>{tail}"
        return dict({"type": kind, "timestamp": at}, **({"content": body} if kind == "queue-operation" else {"attachment": {"prompt": body}}))

    def session(td, wf=(), direct=None, transcript=()):
        """td/p/s.jsonl 과 td/p/s/subagents/… — wf = [(run, journal 줄, {aid: (모델, 나이분)})] · direct = {aid: (모델, requestShape, toolUseId, 나이분)}.
        journal · meta 의 마지막 쓰기는 90분 전이다 — 나이는 에이전트 기록에만 준다."""
        s = os.path.join(td, "p", "s")
        put(s + ".jsonl", jl(transcript))
        for run_name, journal, agents in wf:
            d = os.path.join(s, "subagents", "workflows", run_name)
            put(os.path.join(d, "journal.jsonl"), jl(journal), 90)
            for aid, (model, age) in agents.items():
                put(os.path.join(d, f"agent-{aid}.meta.json"), json.dumps({"model": model}), 90)
                put(os.path.join(d, f"agent-{aid}.jsonl"), "{}", age)
        for aid, (model, shape, tu, age) in (direct or {}).items():
            d = os.path.join(s, "subagents")
            put(os.path.join(d, f"agent-{aid}.meta.json"), json.dumps({"model": model, "requestShape": shape, "toolUseId": tu}), 90)
            put(os.path.join(d, f"agent-{aid}.jsonl"), "{}", age)

    def run(td, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(["--session", "s", "--root", td, *argv])
        return rc, out.getvalue(), err.getvalue()

    def tally(td):
        return count(td, "s", 30, now)[0]

    def one_opus(td):   # opus 1 이 도는 세션 — --add 셀의 바탕
        session(td, wf=[("wf_a", [ev("started", "k1", "a1")], {"a1": (opus, 1)})])

    def c_wf_pair(td):
        # 출처: 머리말 원천 ① — 시작이 결과와 짝지어진 agentId 는 끝났다(세지 않는다)
        session(td, wf=[("wf_a", [ev("started", "k1", "a1"), ev("result", "k1", "a1")], {"a1": (opus, 1)})])
        assert tally(td)["opus"] == 0, tally(td)

    def c_wf_open(td):
        # 출처: 머리말 원천 ① — 시작만 있는 agentId 는 지금 돈다
        one_opus(td)
        assert tally(td)["opus"] == 1, tally(td)

    def c_wf_stale(td):
        # 출처: 머리말 원천 — 기록의 마지막 쓰기가 --stale-min(기본 30)분보다 오래되면 세지 않고 STALE 로 따로 낸다
        session(td, wf=[("wf_a", [ev("started", "k1", "a1")], {"a1": (opus, 45)})])
        t, _, stale = count(td, "s", 30, now)
        assert t["opus"] == 0 and len(stale) == 1, (t, stale)
        rc, out, _ = run(td)
        assert rc == OK and "STALE 1" in out, (rc, out)

    def c_bg_no_notice(td):
        # 출처: 머리말 원천 ② — background 는 알림으로만 끝을 가른다(띄운 직후의 tool_result 는 끝이 아니다) · 알림이 없으면 돈다
        session(td, direct={"d1": (opus, "background", "tu1", 1)}, transcript=[tool_result("tu1")])
        assert tally(td)["opus"] == 1, tally(td)

    def c_bg_notice_after(td):
        # 출처: 머리말 원천 ② — 알림(queue-operation)이 에이전트 기록의 마지막 쓰기보다 늦으면 끝났다
        session(td, direct={"d1": (opus, "background", "tu1", 2)}, transcript=[notice("queue-operation", "d1", 1)])
        assert tally(td)["opus"] == 0, tally(td)

    def c_bg_rewritten(td):
        # 출처: 머리말 원천 ② — 알림(attachment) 뒤 기록이 다시 쓰였으면 재개로 보고 센다
        session(td, direct={"d1": (opus, "background", "tu1", 1)}, transcript=[notice("attachment", "d1", 2)])
        assert tally(td)["opus"] == 1, tally(td)

    def c_bg_outside_block(td):
        # 출처: 머리말 원천 ② — 알림은 완료 알림 블록 하나 안에 task-id 와 status 가 함께 든 것이다 ·
        #   다른 에이전트(d2) 알림 블록 뒤에 적힌 d1 의 task-id 는 끝이 아니다(블록 경계 없이 읽으면 d1 을 끝났다고 덜 센다)
        session(td, direct={"d1": (opus, "background", "tu1", 2)}, transcript=[notice("attachment", "d2", 1, tail=" <task-id>d1</task-id>")])
        assert tally(td)["opus"] == 1, tally(td)

    def c_fg_result(td):
        # 출처: 머리말 원천 ② — background 가 아니면 toolUseId 의 tool_result 가 있으면 끝났다(d1) · 없으면 돈다(d2)
        session(td, direct={"d1": (opus, None, "tu1", 1), "d2": (opus, None, "tu2", 1)}, transcript=[tool_result("tu1")])
        assert tally(td)["opus"] == 1, tally(td)

    def c_sonnet_other(td):
        # 출처: 머리말 원천 — 이름에 opus · fable 이 없는 모델은 other 다(opus 로 세지 않는다)
        session(td, wf=[("wf_a", [ev("started", "k1", "a1")], {"a1": (sonnet, 1)})])
        t = tally(td)
        assert t["opus"] == 0 and t["other"] == 1, t

    def c_add_opus_3(td):
        # 출처: guides/model-guide.md §5 — opus 동시 ≤3: 지금 1 + 2 = 3 은 상한 안(exit 0)
        one_opus(td)
        rc, out, err = run(td, "--add", "opus=2")
        assert rc == OK, (rc, out, err)

    def c_add_opus_4(td):
        # 출처: guides/model-guide.md §5 — opus 동시 ≤3: 지금 1 + 3 = 4 는 넘는다(exit 1)
        one_opus(td)
        rc, out, err = run(td, "--add", "opus=3")
        assert rc == OVER and "opus 4>3" in out, (rc, out, err)

    def c_add_fable_2(td):
        # 출처: guides/model-guide.md §5 — fable 에이전트 동시 1개: 지금 1 + 1 = 2 는 넘는다(exit 1)
        session(td, direct={"d1": (fable, "background", "tu1", 1)})
        rc, out, err = run(td, "--add", "fable=1")
        assert rc == OVER and "fable 2>1" in out, (rc, out, err)

    def c_total(td):
        # 출처: guides/model-guide.md §5 — 총 ≤4: opus 3 + fable 1 은 통과(exit 0) · 합 5 는 exit 1
        #   (합 5 입력 opus 4 · fable 1 은 opus 상한도 넘는다 — judge 머리말)
        one_opus(td)
        rc, out, err = run(td, "--add", "opus=2", "--add", "fable=1")
        assert rc == OK, (rc, out, err)
        rc, out, err = run(td, "--add", "opus=3", "--add", "fable=1")
        assert rc == OVER and "총 5>4" in out, (rc, out, err)

    def c_f1207_total_any_model(td):
        # 출처: guides/model-guide.md §5 — 총은 모델을 가리지 않는다: opus 3 + sonnet 2 는 넘고(check_global_budget 의 f1207 셀과 같은 입력 ·
        #   같은 판정) opus 3 + sonnet 1 은 상한 안이다 · 지금 도는 sonnet 도 총에 든다
        one_opus(td)
        rc, out, err = run(td, "--add", "opus=2", "--add", "sonnet=2")
        assert rc == OVER and "총 5>4" in out and "opus 3>" not in out, (rc, out, err)
        rc, out, err = run(td, "--add", "opus=2", "--add", "sonnet=1")
        assert rc == OK, (rc, out, err)
        busy = os.path.join(td, "busy")
        session(busy, wf=[("wf_a", [ev("started", f"k{i}", f"a{i}") for i in range(3)], {f"a{i}": (sonnet, 1) for i in range(3)})])
        rc, out, err = run(busy, "--add", "opus=2")
        assert rc == OVER and "총 5>4" in out, (rc, out, err)

    def c_no_session(td):
        # 출처: 머리말 exit — 세션 기록을 못 찾으면 stderr 첫 줄이 'UNRUN:' 으로 시작하고 exit 2(통과 아님)
        rc, _, err = run(td)
        assert rc == UNRUN and err.startswith("UNRUN:"), (rc, err)

    def c_report_only(td):
        # 출처: 머리말 exit — --add 가 없으면 보고만 하고 exit 0(지금 수가 상한을 넘어도)
        session(td, wf=[("wf_a", [ev("started", f"k{i}", f"a{i}") for i in range(5)], {f"a{i}": (opus, 1) for i in range(5)})])
        rc, out, _ = run(td)
        assert rc == OK and "opus 5" in out, (rc, out)

    def c_resume(td):
        # 출처: Workflow journal 실측(2026-12-19) — resumeFromRunId 재개는 같은 key 에 새 agentId 로 다시 시작하고 옛 agentId 의 시작은
        #   결과 없이 남는다. 옛 기록이 --stale-min 안이면 센다(과대 — 띄우기를 막는 쪽 · count 의 ponytail) · 밖이면 STALE 이다
        journal = [ev("started", "k1", "a1"), ev("started", "k1", "a2"), ev("result", "k1", "a2")]
        session(td, wf=[("wf_a", journal, {"a1": (opus, 5), "a2": (opus, 1)})])
        assert tally(td)["opus"] == 1, tally(td)
        old = os.path.join(td, "old")
        session(old, wf=[("wf_a", journal, {"a1": (opus, 45), "a2": (opus, 1)})])
        t, _, stale = count(old, "s", 30, now)
        assert t["opus"] == 0 and len(stale) == 1, (t, stale)

    def c_wf_bad_key(td):
        # 출처: fz_readers.journal_order — key 를 못 읽은 줄은 짝짓지 않고 결손으로 남긴다 · 머리말 원천 ① — 결손이 있는
        #   agentId 는 돈다고 센다(결손을 버리면 이 시작이 조용히 0 이 되어 띄우기를 허락한다)
        session(td, wf=[("wf_a", [ev("started", None, "a1")], {"a1": (opus, 1)})])
        assert tally(td)["opus"] == 1, tally(td)

    def c_wf_bad_agent(td):
        # 출처: 머리말 원천 ① — agentId 를 못 읽은 줄은 어느 에이전트인지 몰라 세지 못한다 · 그 journal 이 --stale-min 안에
        #   쓰였으면 UNRUN(세지 못한 0 을 통과로 내지 않는다) · 밖이면 보지 않는다
        session(td, wf=[("wf_a", [{"type": "started", "key": "k1"}], {})])
        rc, _, err = run(td)   # journal 마지막 쓰기 90분 전
        assert rc == OK, (rc, err)
        os.utime(os.path.join(td, "p", "s", "subagents", "workflows", "wf_a", "journal.jsonl"), None)
        rc, _, err = run(td)
        assert rc == UNRUN and err.startswith("UNRUN:") and "agentId" in err, (rc, err)

    def c_wf_broken_line(td):
        # 출처: GPT review P2 — 깨진 journal 줄(쓰다 만 started 줄)은 agentId 를 못 읽은 줄과 같다 · --stale-min 안이면 UNRUN(덜 세지 않는다)
        # 출처: GPT validate ISSUE-002 — 줄바꿈 없는 끝 조각도 다시 읽은 뒤 깨져 있으면 UNRUN(세지 않으면 상한에서 exit 0 이 재현됐다)
        session(td, wf=[("wf_a", [ev("started", "k1", "a1"), ev("result", "k1", "a1")], {})])
        jp = os.path.join(td, "p", "s", "subagents", "workflows", "wf_a", "journal.jsonl")
        with open(jp, "a", encoding="utf-8") as fh:
            fh.write('{"type": "started", "key": "k2", "agen')   # 끝 조각(줄바꿈 없음) — 다시 읽어도 그대로다
        os.utime(jp, None)
        rc, _, err = run(td)
        assert rc == UNRUN and "깨진 줄" in err, ("끝 조각", rc, err)
        with open(jp, "a", encoding="utf-8") as fh:
            fh.write("\n")   # 줄바꿈으로 끝난 깨진 줄
        os.utime(jp, (now - 90 * 60, now - 90 * 60))
        rc, _, err = run(td)
        assert rc == OK, ("90분 전", rc, err)
        os.utime(jp, None)
        rc, _, err = run(td)
        assert rc == UNRUN and "깨진 줄" in err, (rc, err)

    def c_wf_unfinished_tail(td):
        # 출처: GPT validate 2라운드 — 줄바꿈 없이 끝난 유효 JSON 끝 줄 · UTF-8 이 깨진 시작 줄도 다시 읽은 뒤 그대로면 UNRUN(F-1208)
        session(td, wf=[("wf_a", [], {})])
        jp = os.path.join(td, "p", "s", "subagents", "workflows", "wf_a", "journal.jsonl")
        good = json.dumps(ev("started", "k1", "a1")).encode()
        for name, raw in (("줄바꿈 없음", good), ("UTF-8 깨짐", good.replace(b"a1", b"a\xff1") + b"\n")):
            with open(jp, "wb") as fh:
                fh.write(raw)
            rc, _, err = run(td)
            assert rc == UNRUN and "깨진 줄" in err, (name, rc, err)
        with open(jp, "wb") as fh:   # 결과 글에 정상 문자 U+FFFD 가 든 줄은 온전하다 — 끝난 워크플로가 띄우기를 막지 않는다
            fh.write(good + b"\n" + (json.dumps(dict(ev("result", "k1", "a1"), result="앞\ufffd뒤"), ensure_ascii=False) + "\n").encode())
        rc, _, err = run(td)
        assert rc == OK, (rc, err)

    def c_wf_tail_completed(td):
        # 출처: GPT validate ISSUE-002 — 쓰는 중이던 끝 줄은 한 번 다시 읽은 뒤 온전하면 그 시작을 센다(UNRUN 으로 막지 않는다)
        session(td, wf=[("wf_a", [], {"a1": (opus, 1)})])
        jp = os.path.join(td, "p", "s", "subagents", "workflows", "wf_a", "journal.jsonl")
        put(jp, '{"type": "started", "key": "k1", "agentId": "a1"')

        def finish():   # 기다리는 사이 쓰기가 끝난다
            with open(jp, "a", encoding="utf-8") as fh:
                fh.write("}\n")
        old = globals()["_pause"]
        globals()["_pause"] = finish
        try:
            got = tally(td)
        finally:
            globals()["_pause"] = old
        assert got["opus"] == 1, got

    def c_wf_empty_agent(td):
        # 출처: GPT validate ISSUE-002 — 빈 agentId 시작은 어느 에이전트인지 모른다 · agentId 를 못 읽은 줄과 같이 --stale-min 안이면 UNRUN
        session(td, wf=[("wf_a", [ev("started", "k1", "")], {})])
        os.utime(os.path.join(td, "p", "s", "subagents", "workflows", "wf_a", "journal.jsonl"), None)
        rc, _, err = run(td)
        assert rc == UNRUN and "agentId" in err, (rc, err)

    def c_config_dir_root(td):
        # 출처: GPT review P1 — --root 없이 부르면(workflow-contract 0단계) 설정 폴더 env CLAUDE_CONFIG_DIR 의 projects 를 본다
        session(os.path.join(td, "cfg", "projects"))
        old = os.environ.get("CLAUDE_CONFIG_DIR")
        os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(td, "cfg")
        try:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = main(["--session", "s"])
        finally:
            os.environ.pop("CLAUDE_CONFIG_DIR") if old is None else os.environ.__setitem__("CLAUDE_CONFIG_DIR", old)
        assert rc == OK, (rc, err.getvalue())

    def c_model_guide(td):
        # 출처: guides/model-guide.md §5 '동시 실행 상한' 줄 — 상수의 정본. 판독은 check_global_budget.read_limits 한 곳이다:
        #   그 줄만 담은 정본으로 읽은 값과 실제 정본(파일의 첫 일치)으로 읽은 값이 모두 상수와 같아야 한다
        with open(os.path.join(PLUGIN_ROOT, "guides", "model-guide.md"), encoding="utf-8") as fh:
            line = next((ln for ln in fh if "동시 실행 상한" in ln), "")
        assert line, "model-guide.md 에 '동시 실행 상한' 줄이 없다"
        put(os.path.join(td, "guides", "model-guide.md"), line)
        canon_limits(td)
        canon_limits()

    def c_canon_mismatch(td):
        # 출처: 머리말 판정 — 정본 상한이 상수와 다르거나 정본을 못 읽으면 옛 값으로 판정하지 않고 UNRUN 이다
        for text, why in (("- opus 동시 ≤2 · fable 에이전트 **동시 1개** · 총 ≤4", "다르다"), ("- 상한 없음", "읽지 못했다")):
            put(os.path.join(td, "guides", "model-guide.md"), text)
            try:
                canon_limits(td)
            except Unrun as e:
                assert why in str(e), e
            else:
                raise AssertionError(f"UNRUN 이 아니다: {text!r}")

    def c_f1204_stages(td):
        # 출처: 머리말 판정 — 묶음마다 따로 견준다: 다른 sonnet 둘이 돌 때 sonnet 2 다음 fable 1 은 상한 안이고, 한 묶음으로 더하면 총 5 다 ·
        #   어느 묶음이든 넘으면 1 · 쉼표는 한 묶음이다 · 꼴이 틀리면 2
        session(td, direct={f"d{i}": (sonnet, None, None, 1) for i in range(2)})
        rc, out, err = run(td, "--stage", "sonnet=2", "--stage", "fable=1")
        assert rc == OK and out.count("OK:") == 2, (rc, out, err)
        for argv in (["--add", "sonnet=2", "--add", "fable=1"], ["--stage", "sonnet=2,fable=1"], ["--stage", "sonnet=3", "--stage", "fable=1"]):
            rc, out, err = run(td, *argv)
            assert rc == OVER and "총 5>4" in out, (argv, rc, out, err)
        rc, _, err = run(td, "--stage", "opus")
        assert rc == UNRUN, (rc, err)
        globals()["MAX_OPUS"] = 9   # 정본과 다른 상수로 묶음을 판정하지 않는다
        try:
            rc, _, err = run(td, "--stage", "opus=1")
        finally:
            globals()["MAX_OPUS"] = 3
        assert rc == UNRUN and "다르다" in err, (rc, err)

    def answered(td, aid, *models):
        """td 세션의 직접 에이전트 기록에 응답 줄을 쓴다."""
        put(os.path.join(td, "p", "s", "subagents", f"agent-{aid}.jsonl"),
            jl([{"type": "user", "message": {"role": "user"}}] + [{"type": "assistant", "message": {"model": m}} for m in models]), 1)

    def c_f1204_from_transcript(td):
        # 출처: 머리말 원천 — meta 에 모델이 없거나 inherit 면 그 에이전트 기록의 응답에 적힌 모델이다(표지 <synthetic> 은 뺀다)
        session(td, direct={"d1": (None, None, None, 1), "d2": ("inherit", None, None, 1), "d3": (sonnet, None, None, 1)},
                wf=[("wf_a", [ev("started", "k1", "a1")], {"a1": (None, 1)})])
        answered(td, "d1", "<synthetic>", opus)
        answered(td, "d2", opus)
        answered(td, "d3", opus)   # meta 에 모델이 있으면 그것이다
        put(os.path.join(td, "p", "s", "subagents", "workflows", "wf_a", "agent-a1.jsonl"), jl([{"message": {"model": "claude-fable-5-2"}}]), 1)
        assert tally(td) == {"opus": 2, "fable": 1, "other": 1, "unknown": 0}, tally(td)

    def c_f1204_unknown(td):
        # 출처: 머리말 원천 — 모르는 에이전트는 opus 와 fable 의 상한에 저마다, 총에는 한 번 든다
        session(td, direct={"d1": (None, None, None, 1), "d2": (None, None, None, 1)}, transcript=[])
        os.remove(os.path.join(td, "p", "s", "subagents", "agent-d1.jsonl"))   # 막 뜬 에이전트 — 기록 파일이 아직 없다
        put(os.path.join(td, "p", "s", "subagents", "agent-d1.meta.json"), "{}", 1)
        os.remove(os.path.join(td, "p", "s", "subagents", "agent-d2.meta.json"))
        for stage, want, word in (("opus=2", OK, "총 3"), ("opus=3", OVER, "opus 4>3"), ("fable=1", OVER, "fable 2>1"), ("sonnet=3", OK, "총 4"), ("sonnet=4", OVER, "총 5>4")):
            rc, out, err = run(td, "--stage", stage)
            assert rc == want and word in out and "모델을 모르는 에이전트 1" in out, (stage, rc, out, err)

    cells = [("f1204-stages-judged-apart", c_f1204_stages), ("f1204-model-from-transcript", c_f1204_from_transcript),
             ("f1204-model-unknown-counts-to-caps", c_f1204_unknown), ("wf-started-result-pair-not-counted", c_wf_pair), ("wf-started-only-counted", c_wf_open),
             ("wf-stale-reported-not-counted", c_wf_stale), ("bg-no-notice-counted", c_bg_no_notice),
             ("bg-notice-after-last-write-not-counted", c_bg_notice_after), ("bg-rewritten-after-notice-counted", c_bg_rewritten),
             ("bg-task-id-outside-notice-block-counted", c_bg_outside_block),
             ("fg-tool-result-not-counted", c_fg_result), ("sonnet-is-other-not-opus", c_sonnet_other),
             ("add-opus-exactly-3-exit0", c_add_opus_3), ("add-opus-4-exit1", c_add_opus_4), ("add-fable-2-exit1", c_add_fable_2),
             ("opus3-fable1-ok-sum5-exit1", c_total), ("f1207-opus3-sonnet2-total-exit1", c_f1207_total_any_model), ("no-session-unrun-exit2", c_no_session),
             ("no-add-report-only-exit0", c_report_only), ("resume-old-agent-counted-or-stale", c_resume),
             ("wf-unreadable-key-counted", c_wf_bad_key), ("wf-unreadable-agentid-unrun", c_wf_bad_agent),
             ("wf-broken-line-unrun", c_wf_broken_line), ("wf-tail-completed-on-reread", c_wf_tail_completed), ("f1208-wf-unfinished-tail-unrun", c_wf_unfinished_tail),
             ("wf-empty-agentid-unrun", c_wf_empty_agent), ("config-dir-root", c_config_dir_root),
             ("model-guide-limits", c_model_guide), ("canon-mismatch-unrun", c_canon_mismatch)]
    passed = 0
    for name, fn in cells:
        with tempfile.TemporaryDirectory(prefix="agent-concurrency-") as td:
            try:
                fn(td)
            except AssertionError as e:
                print(f"  FAIL {name}: {e}")
                continue
            except Exception as e:  # noqa: BLE001 — 셀 안의 예외를 그 셀의 FAIL 로 남긴다(삼키지 않는다)
                print(f"  FAIL {name}: 예외 {type(e).__name__}: {e}")
                continue
        passed += 1
        print(f"  ok   {name}")
    print(f"agent_concurrency self-test {passed}/{len(cells)} passed")
    return OK if passed == len(cells) else OVER


def main(argv=None):
    ap = argparse.ArgumentParser(description="세션 전역 하위 에이전트 동시 수 판정 — 띄우기 전에 부른다 (F-1204)")
    ap.add_argument("--session", help='세션 id — 보통 "$CLAUDE_CODE_SESSION_ID"')
    ap.add_argument("--root", help="세션 기록 루트 (기본 $CLAUDE_CONFIG_DIR/projects · 없으면 ~/.claude/projects)")
    ap.add_argument("--stale-min", type=float, default=30.0, help="에이전트 기록의 마지막 쓰기가 이 분보다 오래되면 세지 않는다(STALE)")
    ap.add_argument("--stage", action="append", default=[], metavar="KIND=N[,KIND=N]", help="함께 도는 묶음 하나 — 여러 번 주면 묶음마다 따로 상한을 판정한다")
    ap.add_argument("--add", action="append", default=[], metavar="KIND=N", help="더 띄울 수 opus=N · fable=N · sonnet=N — 모두 더해 묶음 하나로 판정한다")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    try:
        stages = ([parse_add(a.add)] if a.add else []) + [parse_add(s.split(",")) for s in a.stage]
        if stages:
            canon_limits()
        tally, running, stale = count(a.root or default_root(), a.session or "", a.stale_min)
    except Unrun as e:
        print(f"UNRUN: {e} (⛔ 통과 아님)", file=sys.stderr)
        return UNRUN
    report(tally, running, stale, a.stale_min)
    if not stages:
        print("판정 없음 — 묶음(--stage · --add)이 없어 보고만 한다")
    rc = OK
    for add in stages:
        total, over = judge(tally, add)
        print(f"OVER: 더하면 {total} — {' · '.join(over)} (앞 것이 끝난 뒤 띄운다)" if over else f"OK: 더해도 {total} — 상한 안")
        rc = OVER if over else rc
    return rc


if __name__ == "__main__":
    sys.exit(main())
