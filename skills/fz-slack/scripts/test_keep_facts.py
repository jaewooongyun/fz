#!/usr/bin/env python3
"""글을 다듬기 앞뒤의 사실 견주기 시험. 글은 지어낸 것이고 기대값은 손으로 정했다. 사례마다 `OK` · `FAIL` 한 줄."""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import keep_facts  # noqa: E402

TOOL = os.path.join(os.path.dirname(os.path.realpath(__file__)), "keep_facts.py")
BASE = "@mina 3월 4일 배포에 2건이 들어갑니다. 정렬은 바뀌지 않습니다. `sortKey` 와 `n−1` 은 https://example.com/a?v=2 에 적었습니다. 서버 값은 모릅니다."
SOFT = BASE.replace("들어갑니다", "들어가요").replace("바뀌지 않습니다", "그대로 두고 바꾸지 않아요").replace("적었습니다", "적어 뒀어요").replace("모릅니다", "몰라요")
# 이름: (다듬은 글, 종료 코드, 알림에 있어야 할 낱말)
CASES = {
    "그대로": (BASE, 0, "같음"),
    "숫자": (BASE.replace("2건", "3건"), 1, "숫자"),
    "날짜": (BASE.replace("3월 4일", "3월 5일"), 1, "숫자"),
    "멘션": (BASE.replace("@mina ", ""), 1, "멘션"),
    "링크": (BASE.replace("v=2", "v=3"), 1, "링크"),
    "코드-안의-빼기": (BASE.replace("`n−1`", "`n-1`"), 1, "n-1"),
    "코드-이름": (BASE.replace("`sortKey`", "정렬 기준"), 1, "코드 이름"),
    "부정어": (BASE.replace("바뀌지 않습니다", "바뀝니다"), 1, "아니라는 말"),
    "모름의-말": (BASE.replace("모릅니다", "같습니다"), 1, "모른다는 말"),
    "말투만-바뀜": (SOFT, 0, "같음"),
}

# 세는 말마다 그 말 하나만 든 문장과, 그 말이 빠져 뜻이 바뀐 문장
WORDS = {"아니라는 말": (("값을 쓰지 않습니다", "값을 씁니다"), ("값을 못 씁니다", "값을 씁니다"), ("값을 쓰지 못했습니다", "값을 썼습니다"), ("값이 없습니다", "값이 있습니다"),
                 ("값이 없지만 둡니다", "값이 있지만 둡니다"), ("버그가 아니며 둡니다", "버그이며 둡니다"), ("버그가 아닌 일", "버그인 일"), ("버그가 아니면 둡니다", "버그이면 둡니다"), ("버그가 아닙니다", "버그입니다"), ("버그가 아닐 때", "버그일 때"),
                 ("화면이 안 바뀝니다", "화면이 바뀝니다"), ("이 값 말고 저 값", "이 값과 저 값"), ("세 줄 제외", "세 줄 포함"), ("수정 불가", "수정 가능"), ("수정 금지", "수정 가능")),
         "모른다는 말": (("값을 모르고 둡니다", "값을 알고 둡니다"), ("값을 모릅니다", "값을 압니다"), ("값은 모름", "값은 앎"), ("값을 모른 채", "값을 안 채"), ("값을 모를 때", "값을 알 때"), ("값을 몰라요", "값을 알아요"),
                 ("값을 몰랐습니다", "값을 알았습니다"), ("확인 필요", "확인 끝"), ("확인 중", "확인 끝"), ("확인 못 함", "확인함"), ("확인 안 됨", "확인됨"), ("날짜는 미정", "날짜는 정함"), ("날짜는 미확인", "날짜는 확인"),
                 ("맞는 것 같습니다", "맞습니다"), ("바뀔 수도 있습니다", "바뀝니다"), ("아마 바뀝니다", "바로 바뀝니다"), ("바뀔 예상입니다", "바뀔 일입니다"))}
SAME = ("줄을 없애고 둡니다", "줄을 없앤 뒤", "줄을 없앱니다", "줄을 없앴습니다", "줄을 없앨 때", "잘못 적은 글", "안내 글", "이걸로 할까요, 아니면 저걸로 할까요")   # 아니라는 말로 세면 안 되는 말


def words():
    """세지 못한 말의 목록. 도구의 갈래를 하나라도 지우면 여기에 나온다."""
    count = lambda kind, text: keep_facts.facts(text)[kind]["수"]
    return [f"{kind}: {a}" for kind, rows in WORDS.items() for a, b in rows if count(kind, a) <= count(kind, b)] + [f"잘못 셈: {s}" for s in SAME if count("아니라는 말", s)]


def signs():
    """부호가 뒤집힌 것은 다르고, 이음표는 부호가 아니다."""
    nums = lambda t: sorted(keep_facts.facts(t)["숫자"].elements())
    want = {"왼쪽 -5pt": ["-5pt"], "왼쪽 −5pt": ["-5pt"], "왼쪽 5pt": ["5pt"], "+3건": ["+3건"], "3-5일": ["3-5일"], "10~12": ["10", "12"], "iOS-18": ["18"], "3월-5월": ["3월", "5월"], "3시간-5시간": ["3시간", "5시간"], "오프셋-5pt": ["-5pt"], "오프셋+5pt": ["+5pt"], "오프셋−5pt": ["-5pt"], "총5건": ["5건"], "v0.72.1": ["v0.72.1"], "iPhone17": ["iPhone17"], "A5용지": ["A5"]}
    return [f"{t}: {nums(t)}" for t, n in want.items() if nums(t) != n]


def main():
    miss = words() + signs()
    bad = bool(miss)
    print(f"FAIL 세는-말 {miss}" if miss else "OK 세는-말")
    with tempfile.TemporaryDirectory(prefix="fz-facts-test.") as d:
        def put(name, body):
            with open(f"{d}/{name}", "w", encoding="utf-8") as f:
                f.write(body)
            return f"{d}/{name}"
        a = put("a.txt", BASE)
        alone = subprocess.run([sys.executable, "-B", TOOL, a], capture_output=True, text=True, timeout=30).returncode
        bad += alone != 3
        print("OK 글-하나만" if alone == 3 else f"FAIL 글-하나만 rc={alone}")
        with open(f"{d}/bin.txt", "wb") as f:
            f.write(b"\x89PNG\xff\xfe")
        for name, pair in (("글이-아닌-파일", (a, f"{d}/bin.txt")), ("없는-파일", (f"{d}/none.txt", a))):
            r = subprocess.run([sys.executable, "-B", TOOL, *pair], capture_output=True, text=True, timeout=30)
            good = (r.returncode, "글을 읽지 못했다" in r.stdout, r.stderr) == (3, True, "")
            bad += not good
            print(f"OK {name}" if good else f"FAIL {name} rc={r.returncode} {r.stderr[-200:]!r}")
        for name, (body, want, word) in CASES.items():
            r = subprocess.run([sys.executable, "-B", TOOL, a, put("b.txt", body)], capture_output=True, text=True, timeout=30)
            good = r.returncode == want and word in r.stdout
            bad += not good
            print(f"OK {name}" if good else f"FAIL {name} rc={r.returncode} {r.stdout[:200]!r}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
