#!/usr/bin/env python3
# lint:no-root-anchor — 부르는 쪽이 넘긴 줄 · 글 · 경로만 읽는 판정 모음이다(플러그인 루트를 참조하지 않는다)
"""Swift 전용 판정 — 코어 스크립트가 `scripts/lang_packs.py` 를 거쳐 부른다. 직접 실행하지 않는다.

이름마다 무엇을 주는지는 lang_packs.py 머리의 목록이 정한다. 여기에 없는 이름은 코어가 건너뛴다.
시험은 부르는 쪽에 있다 — tests/fixtures/peer-review/risk-scan · check_evidence_slots.py · check_comment_worthy.py 의 자체 시험.
"""
from __future__ import annotations

import os
import re
from pathlib import PurePath

# 자동 커밋을 막을 팀 공유 파일(fz-commit) — grep -E 갈래
PROTECTED_FILES = (r"\.swiftlint\.yml", r"Package\.swift", r".*\.xcconfig", r".*Podfile")

# 위험 범주마다 코어 패턴에 더하는 갈래(risk_scan.py) — 코어에 갈래가 없는 범주(build_config)는 이것만으로 선다
RISK_TOKENS = {
    "auth": r"(?i:keychain)",
    "payment": r"(?i:InAppPurchase|StoreKit)",
    "data": r"CoreData",
    "public_api": r"\bpublic\s+(?:func|protocol|var|let)\b",
    "lifecycle": r"\b(?:deinit|removeFromSuperview)\b",
    "concurrency": r"@MainActor|\bTask\s*\{|\bwithCheckedContinuation\b|\bDispatchQueue\b",
    "build_config": r"\bxcconfig\b|Package\.swift|\bci_scripts\b",
}
AXIS_TOKENS = {
    "animation": r"\.animation\(|\bwithAnimation\b|\bAnimatable\b|\banimatableData\b|\bUIView\.animate\b|\bCABasicAnimation\b",
}
RUNTIME_AXES = {
    "on_change": re.compile(r"\.onChange\s*\(|\.onReceive\s*\(|\.task\s*\(\s*id:"),
    "state_capture": re.compile(r"@State\b|@Binding\b"),
    "gesture": re.compile(r"\bGesture\b|\w+Gesture\b|\.gesture\s*\(|GestureRecognizer\b"),
    "state_transition": re.compile(r"\.transition\s*\(|matchedGeometryEffect|\.sheet\s*\(|\.fullScreenCover\s*\(|navigationDestination"),
}

# 공유 가변 상태 — `static let shared` 와 가변 저장 프로퍼티가 한 파일에 있으면 동시성 낱말이 없어도 data race 를 만든다
SINGLETON = re.compile(r"\bstatic\s+(?:let|var)\s+shared\b")
# 저장 프로퍼티만 — 메서드 로컬 `var` 를 배제한다.
#   · 타입 본문 깊이(들여쓰기 1~4칸)를 요구해 함수 내부(8칸+)를 거른다
#   · `private(set)` 같은 괄호 modifier 를 허용한다
# ⛔ 한계: 들여쓰기는 근사다. 한 줄에 몰아쓴 코드나 비표준 포매팅은 놓친다 —
#    정확히 하려면 파싱이 필요하고, 이 스크립트의 목적(위험 신호)에는 과하다.
MUTABLE = re.compile(
    r"^[ \t]{1,4}(?:(?:private|internal|public|fileprivate|open)(?:\(set\))?[ \t]+)*"
    r"(?:static[ \t]+|class[ \t]+)?var[ \t]+\w"
)


def shared_mutable(lines) -> bool:
    return any(SINGLETON.search(ln) for ln in lines) and any(MUTABLE.match(ln) for ln in lines)


# 형제 관례 대조(F-516)의 재료 — 역할 블록(같은 콜백 이름)과 그 첫 guard 조건. 고차 함수(map · filter …)는 역할이 아니라 뺀다
ROLE_RE = re.compile(r"(?:\.(\w+)\s*(?:\([^)]*\))?\s*\{|\b(\w+)\s*=\s*\{|\b(\w+)\s*:\s*\{)")
GUARD_RE = re.compile(r"\bguard\s+(.*?)\s+else\b")
NOT_ROLES = frozenset("map filter compactMap flatMap forEach reduce sorted sort first contains allSatisfy sink receive "
                      "then catch async sync main if else switch case default do".split())
SELF_UNWRAP = re.compile(r"(?:let|var)\s+(\w+)(?:\s*=\s*\1)?")   # 조건 없는 자기 이름 풀기 — 형제 인자 타입의 성질이지 정책이 아니다(F-790)


def guard_atoms(cond):
    parts = [" ".join(x.split()) for x in re.split(r",|&&", cond)]
    return [x for x in parts if x and not SELF_UNWRAP.fullmatch(x)]


def guard_roles(lines) -> list:
    """[(역할 이름, 줄, guard 조건들 | None, guard 줄 | None)] — 여는 줄부터 여섯 줄 안의 첫 guard 를 본다."""
    out = []
    for i, ln in enumerate(lines):
        m = ROLE_RE.search(ln)
        role = next((g for g in m.groups() if g), None) if m else None
        if not role or role in NOT_ROLES:
            continue
        atoms, gline = None, None
        for j in range(i, min(i + 6, len(lines))):
            g = GUARD_RE.search(lines[j])
            if g:
                atoms, gline = guard_atoms(g.group(1)), j + 1
                break
        out.append((role, i + 1, atoms, gline))
    return out


XCTEST_CLASS = re.compile(r"\b(?:class|struct)\s+(\w+)\s*:\s*(?:XCTest\.)?XCTestCase\b")
# Swift Testing 스위트 — `@Suite` 가 붙은 선언(특성 줄이 끼어도) · 이름이 `…Tests` 인 선언. 한 파일에 스위트가 여럿이라 파일 이름 줄기로 대신하지 못한다(F-1080)
SWIFT_SUITE = re.compile(r"@Suite\b(?:\"[^\"\n]*\"|(?!\b(?:struct|class|actor|enum)[ \t]+\w)[^\n\"])*(?:\n[ \t]*@(?:\"[^\"\n]*\"|(?!\b(?:struct|class|actor|enum)[ \t]+\w)[^\n\"])*)*\s*(?:[a-z@][\w()]*[ \t]+)*?(?:struct|class|actor|enum)[ \t]+(\w+)"
                         r"|^[^\n/\"]*?\b(?:struct|class|actor|enum)[ \t]+(\w+Tests)\b", re.M)


def test_suites(text) -> set:
    return set(XCTEST_CLASS.findall(text)) | {a or b for a, b in SWIFT_SUITE.findall(text)}


# 검증 5 발동(F-1017) — 파일 이름이 아니라 추가 줄의 View 준수 · body 토큰 · 검증 5 항목이 이름을 대는 상태 래퍼
VIEW_TOKEN = re.compile(r"\b(?:struct|class|enum|extension|actor)\s+[\w.]+(?:<[^>{]*>)?\s*:[^{]*?\b\w*(?:View|ViewController|ViewModifier|Cell)\b"
                        r"|\bvar\s+body\s*:|\bfunc\s+body\s*\(|\bsome\s+View\b|@(?:State|Binding)\b")


def is_view(line) -> bool:
    return bool(VIEW_TOKEN.search(line))


# 게시 대안이 코드인가(F-1124) — 선언 · 제어 · 속성 · 대입 · 꼬리 클로저
CODE_RE = re.compile(r"\b(?:let|var|func|static|guard|await|struct|class|enum|extension|protocol|init)\b|@[A-Z]\w+|\w\.\w+\s*=(?!=)|\.\w+(?:\([^()]*\))?\s*\{")


def is_code(text) -> bool:
    return bool(CODE_RE.search(text))


# 색인 밖 파일(F-854) — 언어 서버는 SwiftPM 타깃만 색인한다
SPM_CALL = re.compile(r"\.(target|testTarget|executableTarget|macro|plugin)\s*\(")
SPM_DEFAULT_DIR = {"testTarget": "Tests", "plugin": "Plugins"}   # 그 밖 = Sources


def _skip_str(code: str, i: int) -> int:
    """code[i] 가 `"` 일 때 문자열이 끝난 다음 자리(같은 줄 안 · 역슬래시 이스케이프)."""
    j = i + 1
    while j < len(code) and code[j] not in '"\n':
        j += 2 if code[j] == "\\" else 1
    return j + 1


def _swift_code(text: str) -> str:
    """주석을 뺀 Package.swift — 문자열 안의 `//` 는 남긴다. ponytail: `\"\"\"` 여러 줄 문자열은 보지 않는다(매니페스트에 드물다)."""
    out, i = [], 0
    while i < len(text):
        if text[i] == '"':
            j = _skip_str(text, i)
            out.append(text[i:j])
            i = j
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = len(text) if j < 0 else j
        elif text.startswith("/*", i):   # Swift 블록 주석은 중첩한다 — 첫 `*/` 에서 끊으면 바깥 주석 속 선언이 코드로 남는다
            depth, i = 1, i + 2
            while i < len(text) and depth:
                two = text[i:i + 2]
                depth += {"/*": 1, "*/": -1}.get(two, 0)
                i += 2 if two in ("/*", "*/") else 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def _close(code: str, i: int) -> int:
    """code[i] 가 여는 괄호(`(` · `[`)일 때 짝이 닫힌 다음 자리 — 문자열 속 괄호는 건너뛴다. 짝이 없으면 len(code)."""
    depth = 0
    while i < len(code):
        c = code[i]
        if c == '"':
            i = _skip_str(code, i)
            continue
        depth += {"(": 1, "[": 1, ")": -1, "]": -1}.get(c, 0)
        i += 1
        if depth == 0:
            return i
    return len(code)


def spm_targets(pkg: str):
    """Package.swift → [(타깃 폴더(패키지 기준), 제한 있음)] · 읽지 못하거나 `targets: [` 배열이 없으면 None(확인 못 함으로 센다).
    선언 = `targets: [` 배열의 **직계 원소**인 `.target(…)` 류뿐이다(F-961) — 주석 · 의존 참조 · 따로 둔 `[Target.Dependency]` 배열 속
    `.target(name:)` 을 하나씩 빼는 대신 선언 자리를 양으로 정한다. 폴더 = `path:` 값, 없으면 기본(Sources · Tests · Plugins)/<name>.
    `exclude:` · `sources:` 가 있으면 제한 있음 — 그 안의 파일도 색인 여부를 확인하지 못한 것으로 센다."""
    try:
        code = _swift_code(open(pkg, encoding="utf-8").read())
    except (OSError, UnicodeDecodeError):
        return None
    out, found = [], False
    for a in re.finditer(r"\btargets:\s*\[", code):   # 제품의 `targets: ["X"]` 도 잡히지만 문자열뿐이라 선언이 없다
        found, end = True, _close(code, a.end() - 1)
        if not re.match(r"\s*[,)]", code[end:]):   # `].filter {…}` · `+ […]` — 패키지가 받는 배열이 이 배열인지 모른다
            return None
        i = a.end()
        while i < end - 1:
            m = SPM_CALL.match(code, i)
            if m:
                close = _close(code, m.end() - 1)
                body = code[m.end():close - 1]
                name = re.search(r'\bname:\s*"([^"]+)"', body)
                if name:
                    path = re.search(r'\bpath:\s*"([^"]+)"', body)
                    d = os.path.normpath(path.group(1)) if path else f"{SPM_DEFAULT_DIR.get(m.group(1), 'Sources')}/{name.group(1)}"
                    out.append((d, bool(re.search(r"\b(?:exclude|sources):", body))))
                i = close
            elif code[i] in "([":
                i = _close(code, i)   # 직계가 아닌 괄호 · 배열은 통째로 건너뛴다
            elif code[i] == '"':
                i = _skip_str(code, i)
            else:
                i += 1
    return out if found else None


def index_outside(root, paths) -> int:
    """범위의 `.swift` 중 가장 가까운 Package.swift 의 제한 없는 타깃 폴더 안이라고 확인되지 않은 파일 수(F-854 — 언어 서버는 SwiftPM
    타깃만 색인한다). 루트를 모르면 · 패키지를 읽지 못하면 확인 못 함으로 센다(통과로 새지 않는다)."""
    def key(x):   # 같은 파일의 절대 · 상대 표기를 하나로 — 루트 안은 상대 · 밖은 절대. 읽기 · 쓰기 범위에 함께 있어도 한 번 센다
        if not root:
            return os.path.normpath(x)
        a = os.path.abspath(os.path.join(root, x))
        r = os.path.relpath(a, root)
        return a if r.split(os.sep)[0] == ".." else r
    n, cache = 0, {}
    for p in dict.fromkeys(map(key, paths)):
        if not p.lower().endswith(".swift"):
            continue
        ok = False
        if root:
            # 조상 폴더 목록을 한 번에 만든다 — 상대 경로는 '.'(루트) · 절대 경로는 '/' 에서 끝나 반복이 유한하다
            for d in map(str, (PurePath(p).parent, *PurePath(p).parent.parents)):
                pkg = os.path.join(root, d, "Package.swift")
                if os.path.isfile(pkg):
                    if pkg not in cache:
                        cache[pkg] = spm_targets(pkg) or []
                    rel = os.path.relpath(p, d)
                    ok = any(not lim and (t == "." or (rel + "/").startswith(t + "/")) and rel != t for t, lim in cache[pkg])
                    break
        n += not ok
    return n
