#!/usr/bin/env python3
"""로드 체크아웃 대조 — Claude Code 가 실제로 읽는 fz 체크아웃이 출하본보다 뒤처졌는가.

출하는 한 워크트리에서 하고 세션은 다른 체크아웃(`--plugin-dir`)을 읽으면, 로드 체크아웃을
앞으로 옮기지 않는 한 세션은 옛 fz 로 돈다(F-507: 4일간 옛 판이 모드 질문 없이 Workflow 를 띄웠다).
출하 저장소의 최신 `v*` 태그(또는 `--release-ref`)와 로드 체크아웃 HEAD 를 git 조상 관계로 비교한다.
하위 플러그인(marketplace 의 `./` 밖 source — fz-guard · fz-compact)은 따로 설치돼 marketplace 캐시 판으로 돈다 — 본체가 같아도
설치본이 옛 판이면 출하된 훅이 돌지 않는다(F-835: fz-guard 설치본 0.4.0 · 출하 0.6.1 인데 LOADED_OK). 설치 기록
installed_plugins.json 의 판을 출하 ref 의 하위 플러그인 plugin.json 판과 대조한다.

판정
  LOADED_OK        같은 커밋
  LOADED_AHEAD     로드 쪽이 출하 커밋을 포함하고 더 나아갔다(개발 체크아웃) — 경고 아님
  LOADED_BEHIND    로드 쪽이 출하 커밋의 조상이다 — ff 필요
  LOADED_DIVERGED  서로 조상이 아니다 — 사람이 판단
  LOADED_UNKNOWN   로드 루트 미지정·부재·git 아님·출하 ref 없음 — ⛔ 통과로 읽지 않는다
  LOADED_SUB_BEHIND   본체는 OK · AHEAD 인데 설치된 하위 플러그인 판이 출하 판보다 낮다 — `claude plugin update <이름>@<marketplace>`
  LOADED_SUB_UNKNOWN  본체는 OK · AHEAD 인데 하위 플러그인 판을 대조하지 못했다(설치 기록 · 판 표기 · 출하 매니페스트) — ⛔ 통과 아님
  본체 판정이 이미 경고(BEHIND · DIVERGED · UNKNOWN)면 그 판정을 두고 하위 플러그인 결과를 같은 줄 뒤에 붙인다

exit 0  경고 전용(기본) — 판정은 출력 첫 줄에 있다
exit 1  --strict 이고 BEHIND · DIVERGED · UNKNOWN · SUB_BEHIND · SUB_UNKNOWN
exit 2  인자 오류
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RELEASE_REPO = os.path.dirname(SCRIPT_DIR)   # 이 스크립트가 든 저장소 = 출하 저장소


def git(repo, *args):
    p = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def latest_tag(repo):
    rc, out, _ = git(repo, "tag", "--list", "v*", "--sort=-v:refname")
    return out.splitlines()[0] if rc == 0 and out else None


def version_of(root):
    try:
        with open(os.path.join(root, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            return json.load(f).get("version")
    except (OSError, ValueError):
        return None


def default_installed():
    """설치 기록 경로 — env FZ_INSTALLED_PLUGINS · CLAUDE_CONFIG_DIR(Claude Code 설정 폴더) · ~/.claude 순."""
    if os.environ.get("FZ_INSTALLED_PLUGINS"):
        return os.environ["FZ_INSTALLED_PLUGINS"]
    base = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    return os.path.join(base, "plugins", "installed_plugins.json")


def parse_version(v):
    """'0.10.2' → (0, 10, 2) — 문자열 비교는 '0.9.0' > '0.10.0' 으로 틀린다. 숫자 · 점 밖의 표기는 None(대조 불가)."""
    return tuple(int(x) for x in v.split(".")) if isinstance(v, str) and re.fullmatch(r"\d+(?:\.\d+)*", v) else None


def _lower(a, b):
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) < b + (0,) * (n - len(b))


def sub_plugins(installed_path, release_repo, ref):
    """(뒤처짐, 대조 불가, 요약) — 출하 ref 의 marketplace 하위 플러그인마다 설치 기록의 판을 대조한다.

    ⛔ 출하 판은 작업 트리가 아니라 출하 ref 의 plugin.json 이다 — 개발 중 올린 판은 아직 받을 수 없는 판이다.
    ⛔ 설치 기록이 없거나 그 하위 플러그인 항목이 없으면 미설치다(선택형 add-on) — 뒤처짐이 아니다.
       항목이 여럿(설치 범위마다)이면 하나라도 낮으면 뒤처짐이다."""
    behind, unknown, seen, keys = [], [], [], []
    rc, raw, _ = git(release_repo, "show", f"{ref}:.claude-plugin/marketplace.json")
    try:
        market = json.loads(raw) if rc == 0 else None
    except ValueError:
        market = None
    if not isinstance(market, dict):
        return [], [f"출하 ref {ref} 의 marketplace.json 을 읽지 못했다"], "", []
    mk = market.get("name")
    try:
        with open(installed_path, encoding="utf-8") as f:
            installed = json.load(f).get("plugins")
    except FileNotFoundError:
        installed = {}
    except (OSError, ValueError, AttributeError) as e:
        return [], [f"설치 기록을 읽지 못했다 — {type(e).__name__}"], "", []
    if not isinstance(installed, dict):
        return [], ["설치 기록 형식 오류 — plugins 가 없다"], "", []
    for p in market.get("plugins") or []:
        if not isinstance(p, dict) or not isinstance(p.get("source"), str):
            continue   # 이 저장소 밖 source(github 등)는 출하 판을 여기서 모른다
        src = os.path.normpath(p["source"].strip())
        if src == ".":
            continue   # 본체 — 로드 체크아웃 대조가 맡는다
        name, key = p.get("name"), f"{p.get('name')}@{mk}"
        rc, raw, _ = git(release_repo, "show", f"{ref}:{src}/.claude-plugin/plugin.json")
        try:
            shipped = json.loads(raw).get("version") if rc == 0 else None
        except (ValueError, AttributeError):
            shipped = None
        entries = installed.get(key)
        entries = [entries] if isinstance(entries, dict) else (entries or [])
        if not entries:
            seen.append(f"{name} 미설치")
            continue
        sv = parse_version(shipped)
        if sv is None:
            unknown.append(f"{key} 출하 판 {shipped!r} 대조 불가")
            continue
        vers = [e.get("version") if isinstance(e, dict) else None for e in entries]
        bad = [v for v in vers if parse_version(v) is None]
        low = [v for v in vers if parse_version(v) is not None and _lower(parse_version(v), sv)]
        if low:
            behind.append(f"{key} 설치 {min(low, key=parse_version)} < 출하 {shipped} — `claude plugin update {key}`")
            keys.append(key)
        elif bad:
            unknown.append(f"{key} 설치 판 {bad[0]!r} 대조 불가")
        else:
            seen.append(f"{name} {max(vers, key=parse_version)}≥{shipped}")
    return behind, unknown, " · ".join(seen), keys


def lagging_report(release_repo, ref, installed_path=None):
    """(exit, 줄) — 출하 뒤 9단계용. 설치본이 ref 의 판보다 낮은 하위 플러그인 키(`이름@마켓`)를 한 줄씩 낸다(F-967).
    0 = 완전한 목록(빈 목록 포함 — 설치 기록이 없으면 미설치다) · 2 = 불완전: 아는 이름 뒤에 `UNKNOWN <사유>` 줄(설치 기록 읽기 실패 ·
    일부 판정 불가 · ref 없음). ⛔ ref 를 최신 태그로 채우지 않는다 — 부르는 쪽이 검사한 커밋을 준다(더 높은 옛 태그가 있으면 다른 커밋을 읽는다)"""
    if not ref:
        return 2, ["UNKNOWN 출하 ref 없음 — --ref 로 검사한 커밋을 준다"]
    _, unknown, _, keys = sub_plugins(installed_path or default_installed(), release_repo, ref)
    return (2 if unknown else 0), keys + [f"UNKNOWN {u}" for u in unknown]


def overall(loaded_root, release_repo, release_ref=None, installed_path=None):
    """본체 판정(judge)에 하위 플러그인 설치본 대조를 얹는다 — 뒤처지면 본체가 같아도 LOADED_OK 를 내지 않는다(F-835)."""
    verdict, note = judge(loaded_root, release_repo, release_ref)
    ref = release_ref or latest_tag(release_repo)
    if not ref:
        return verdict, note
    behind, unknown, seen, _ = sub_plugins(installed_path or default_installed(), release_repo, ref)
    if behind:
        verdict = "LOADED_SUB_BEHIND" if verdict in ("LOADED_OK", "LOADED_AHEAD") else verdict
        note += " · 하위 플러그인 뒤처짐: " + " ; ".join(behind)
    if unknown:
        verdict = "LOADED_SUB_UNKNOWN" if verdict in ("LOADED_OK", "LOADED_AHEAD") else verdict
        note += " · 하위 플러그인 대조 불가: " + " ; ".join(unknown)
    if seen:
        note += " · 하위 플러그인: " + seen
    return verdict, note


def judge(loaded_root, release_repo, release_ref=None):
    """(판정, 설명) — 조상 관계는 로드 체크아웃의 객체 저장소에서 본다(워크트리면 같은 저장소)."""
    if not loaded_root:
        return "LOADED_UNKNOWN", "로드 루트 미지정 — --loaded-root 또는 FZ_LOADED_ROOT"
    if not os.path.isdir(loaded_root):
        return "LOADED_UNKNOWN", f"로드 루트 없음: {loaded_root}"
    rc, head, _ = git(loaded_root, "rev-parse", "HEAD")
    if rc != 0:
        return "LOADED_UNKNOWN", f"git 체크아웃이 아니다: {loaded_root}"
    ref = release_ref or latest_tag(release_repo)
    if not ref:
        return "LOADED_UNKNOWN", f"출하 ref 없음 — {release_repo} 에 v* 태그가 없고 --release-ref 도 없다"
    rc, rel, _ = git(release_repo, "rev-parse", f"{ref}^{{commit}}")
    if rc != 0:
        return "LOADED_UNKNOWN", f"출하 ref 해석 실패: {ref}"
    note = f"loaded {head[:7]} ({version_of(loaded_root)}) · release {ref} {rel[:7]} ({version_of(release_repo)})"
    if head == rel:
        return "LOADED_OK", note
    if git(loaded_root, "cat-file", "-e", f"{rel}^{{commit}}")[0] != 0:
        return "LOADED_UNKNOWN", f"로드 저장소에 출하 커밋이 없다(다른 clone · fetch 필요) — {note}"
    if git(loaded_root, "merge-base", "--is-ancestor", head, rel)[0] == 0:
        n = git(loaded_root, "rev-list", "--count", f"{head}..{rel}")[1]
        return "LOADED_BEHIND", f"{n} 커밋 뒤 — `git -C {loaded_root} merge --ff-only {ref}` · {note}"
    if git(loaded_root, "merge-base", "--is-ancestor", rel, head)[0] == 0:
        return "LOADED_AHEAD", note
    return "LOADED_DIVERGED", f"서로 조상이 아니다 — {note}"


def self_test():
    """임시 저장소 하나 — 커밋 2개 · 태그 · 갈래 · 워크트리로 다섯 판정을 재현한다.
    하위 플러그인 저장소 하나 — marketplace · 하위 plugin.json 을 태그로 출하하고 임시 설치 기록으로 대조한다(⛔ 실제 ~/.claude 는 읽지 않는다)."""
    fails, cases = [], []

    def case(name, got, want):
        ok = got == want
        cases.append(f"{name}: {'PASS' if ok else 'FAIL'}" + ("" if ok else f" got {got} want {want}"))
        if not ok:
            fails.append(name)

    with tempfile.TemporaryDirectory() as d:
        repo, wt = os.path.join(d, "repo"), os.path.join(d, "loaded")
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)

        def run(*a, cwd=repo):
            subprocess.run(list(a), cwd=cwd, env=env, check=True, capture_output=True)

        os.makedirs(repo)
        run("git", "init", "-q", "-b", "main")
        run("git", "commit", "-q", "--allow-empty", "-m", "c1")
        c1 = git(repo, "rev-parse", "HEAD")[1]
        run("git", "commit", "-q", "--allow-empty", "-m", "c2")
        run("git", "tag", "v1.1.0")
        run("git", "worktree", "add", "-q", "--detach", wt, c1)
        case("behind", judge(wt, repo)[0], "LOADED_BEHIND")
        run("git", "checkout", "-q", "--detach", "v1.1.0", cwd=wt)
        case("equal", judge(wt, repo)[0], "LOADED_OK")
        run("git", "commit", "-q", "--allow-empty", "-m", "dev", cwd=wt)
        case("ahead", judge(wt, repo)[0], "LOADED_AHEAD")
        run("git", "checkout", "-q", "--detach", c1, cwd=wt)
        run("git", "commit", "-q", "--allow-empty", "-m", "side", cwd=wt)
        case("diverged", judge(wt, repo)[0], "LOADED_DIVERGED")
        case("missing-root", judge(os.path.join(d, "nope"), repo)[0], "LOADED_UNKNOWN")
        case("unset-root", judge(None, repo)[0], "LOADED_UNKNOWN")

        # F-835 — 하위 플러그인 설치본 대조. 출하 ref: guard 0.10.0 · compact 0.1.2 · marketplace 이름 mk-test
        mrepo, mwt = os.path.join(d, "mrepo"), os.path.join(d, "mloaded")
        os.makedirs(mrepo)
        run("git", "init", "-q", "-b", "main", cwd=mrepo)
        run("git", "commit", "-q", "--allow-empty", "-m", "m0", cwd=mrepo)
        m0 = git(mrepo, "rev-parse", "HEAD")[1]

        def put(rel, obj):
            path = os.path.join(mrepo, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(obj if isinstance(obj, str) else json.dumps(obj))

        put(".claude-plugin/marketplace.json", {"name": "mk-test", "plugins": [
            {"name": "core", "source": "./"}, {"name": "guard", "source": "./mods/guard"},
            {"name": "compact", "source": "./mods/compact"}, {"name": "ext", "source": {"source": "github", "repo": "x/y"}}]})
        put("mods/guard/.claude-plugin/plugin.json", {"name": "guard", "version": "0.10.0"})
        put("mods/compact/.claude-plugin/plugin.json", {"name": "compact", "version": "0.1.2"})
        run("git", "add", "-A", cwd=mrepo)
        run("git", "commit", "-q", "-m", "m1", cwd=mrepo)
        run("git", "tag", "v2.0.0", cwd=mrepo)
        run("git", "worktree", "add", "-q", "--detach", mwt, "v2.0.0", cwd=mrepo)
        inst = os.path.join(d, "installed_plugins.json")

        def sub(plugins, root=mwt):
            put_inst = plugins if isinstance(plugins, str) else json.dumps({"version": 2, "plugins": plugins})
            with open(inst, "w", encoding="utf-8") as f:
                f.write(put_inst)
            return overall(root, mrepo, None, inst)

        def entry(*vers):
            return [{"scope": "user", "version": v} for v in vers]

        case("sub-behind", sub({"guard@mk-test": entry("0.4.0"), "compact@mk-test": entry("0.1.2")})[0], "LOADED_SUB_BEHIND")
        case("sub-numeric", sub({"guard@mk-test": entry("0.9.0")})[0], "LOADED_SUB_BEHIND")
        case("sub-equal", sub({"guard@mk-test": entry("0.10.0"), "compact@mk-test": entry("0.1.2")})[0], "LOADED_OK")
        case("sub-installed-ahead", sub({"guard@mk-test": entry("0.11.0")})[0], "LOADED_OK")
        case("sub-not-installed", sub({"core@mk-test": entry("9.9.9")})[0], "LOADED_OK")
        case("sub-multi-scope", sub({"guard@mk-test": entry("0.10.0", "0.4.0")})[0], "LOADED_SUB_BEHIND")
        case("sub-other-marketplace", sub({"guard@other": entry("0.1.0")})[0], "LOADED_OK")
        case("sub-unparseable", sub({"guard@mk-test": entry("abc")})[0], "LOADED_SUB_UNKNOWN")
        case("sub-broken-record", sub("{")[0], "LOADED_SUB_UNKNOWN")
        os.remove(inst)
        case("sub-no-record", overall(mwt, mrepo, None, inst)[0], "LOADED_OK")
        put("mods/guard/.claude-plugin/plugin.json", {"name": "guard", "version": "0.11.0"})   # 출하 전 작업 트리 판 올림
        case("sub-ref-not-worktree", sub({"guard@mk-test": entry("0.10.0")})[0], "LOADED_OK")
        run("git", "checkout", "-q", "--detach", m0, cwd=mwt)
        v, note = sub({"guard@mk-test": entry("0.4.0")})
        case("sub-with-main-behind", (v, "하위 플러그인 뒤처짐" in note), ("LOADED_BEHIND", True))

        # F-967 — 9단계용 이름 목록. 조회 ref 를 실제로 쓰는지: v2.0.0(guard 0.10.0)과 다음 커밋 m2(guard 0.11.0)에서 결과가 갈린다
        run("git", "add", "-A", cwd=mrepo)
        run("git", "commit", "-q", "-m", "m2", cwd=mrepo)
        m2 = git(mrepo, "rev-parse", "HEAD")[1]

        def lag(plugins, ref):
            with open(inst, "w", encoding="utf-8") as f:
                f.write(plugins if isinstance(plugins, str) else json.dumps({"version": 2, "plugins": plugins}))
            rc, lines = lagging_report(mrepo, ref, inst)
            return rc, ["UNKNOWN" if ln.startswith("UNKNOWN ") else ln for ln in lines]

        g10 = {"guard@mk-test": entry("0.10.0")}
        got = [lag(g10, "v2.0.0"), lag(g10, m2)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli = main(["--lagging-names", "--ref", m2, "--release-repo", mrepo, "--installed-plugins", inst])
        got.append((cli, buf.getvalue().splitlines()))
        got.append(lag("{", m2))
        got.append(lag({"guard@mk-test": entry("0.4.0"), "compact@mk-test": entry("abc")}, m2))
        got.append(lag(g10, None))
        os.remove(inst)
        got.append(lagging_report(mrepo, m2, inst))
        case("lagging-names", got, [(0, []), (0, ["guard@mk-test"]), (0, ["guard@mk-test"]), (2, ["UNKNOWN"]),
                                    (2, ["guard@mk-test", "UNKNOWN"]), (2, ["UNKNOWN"]), (0, [])])
    print("\n".join(cases))
    print(f"check_loaded_version self-test: {'PASS' if not fails else 'FAIL'} ({len(cases) - len(fails)}/{len(cases)})")
    return 0 if not fails else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="로드 체크아웃이 출하본보다 뒤처졌는지 대조 (경고 전용)")
    ap.add_argument("--loaded-root", default=os.environ.get("FZ_LOADED_ROOT"),
                    help="Claude Code 가 읽는 fz 체크아웃 (기본: env FZ_LOADED_ROOT)")
    ap.add_argument("--release-repo", default=RELEASE_REPO, help="출하 저장소 (기본: 이 스크립트의 저장소)")
    ap.add_argument("--release-ref", "--ref", default=None, help="출하 ref (기본: 출하 저장소의 최신 v* 태그 · --lagging-names 는 기본 없음)")
    ap.add_argument("--lagging-names", action="store_true",
                    help="설치본이 --ref 의 판보다 낮은 하위 플러그인 키만 한 줄씩(출하 뒤 9단계) — exit 0 완전 · 2 불완전(UNKNOWN 줄)")
    ap.add_argument("--installed-plugins", default=None,
                    help="하위 플러그인 설치 기록 (기본: env FZ_INSTALLED_PLUGINS · $CLAUDE_CONFIG_DIR · ~/.claude 의 plugins/installed_plugins.json)")
    ap.add_argument("--strict", action="store_true", help="BEHIND · DIVERGED · UNKNOWN · SUB_BEHIND · SUB_UNKNOWN 이면 exit 1")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if a.lagging_names:
        rc, lines = lagging_report(a.release_repo, a.release_ref, a.installed_plugins)
        if lines:
            print("\n".join(lines))
        return rc
    verdict, note = overall(a.loaded_root, a.release_repo, a.release_ref, a.installed_plugins)
    print(f"{verdict} — {note}")
    if a.strict and verdict not in ("LOADED_OK", "LOADED_AHEAD"):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
