#!/usr/bin/env python3
# lint:no-root-anchor — 인자로 받은 두 글만 읽는다
"""다듬기 앞뒤의 글에서 사실이 바뀌지 않았는지 본다. 말투와 어순은 보지 않는다.

  keep_facts.py <다듬기 전 글> <다듬은 글>

견주는 것: 숫자와 날짜, @이름, 링크, `코드 이름`, 아니라는 말의 수, 모른다는 말의 수.
종료 코드: 0 같음 · 1 다름(줄마다 무엇이 빠지고 생겼나) · 3 쓰는 법이 틀림. 1 이면 다듬기 전 글을 쓴다.
"""
import collections
import re
import sys

LINK = r"https?://[^\s<>|)]+"
CODE = r"`[^`\n]+`"
KINDS = (("링크", LINK), ("코드 이름", CODE), ("멘션", r"<[@#!][^>]+>|@[\w.가-힣-]+"),
         ("숫자", r"(?:(?:(?<![\w.%)\]~])|(?<=[가-힣])(?<!\d[가-힣])(?<!\d[가-힣]{2}))[-+])?(?<![A-Za-z0-9_.])[A-Za-z_]*\d+(?:[.,:/-]\d+)*(?:\s?(?:%|pt|px|ms|건|개|명|번|배|시간|시|분|초|일|월|년|주|원|만|천|차|판))?"))
NOT = re.compile(r"않|(?<!잘)못|없(?![애앤앱앴앨앰])|(?<=[이가]\s)아니면|아(?!니면)[니닌닙닐]|안\s(?=[가-힣])|말고|제외|불가|금지")
UNKNOWN = re.compile(r"모[르릅름른를]|몰[라랐]|확인\s?(?:필요|중|못|안)|미정|미확인|것\s?같|수도\s?있|아마|예상")


def facts(text):
    out = {}
    for name, pat in KINDS:   # 앞에서 센 것은 지우고 다음을 센다. 링크 안의 숫자를 두 번 세지 않는다
        text = text.replace("−", "-") if name == "숫자" else text   # 링크와 코드 이름은 글자 그대로 견준다
        out[name] = collections.Counter(re.sub(r"\s", "", m) for m in re.findall(pat, text))
        text = re.sub(pat, " ", text)
    out["아니라는 말"] = collections.Counter({"수": len(NOT.findall(text))})
    out["모른다는 말"] = collections.Counter({"수": len(UNKNOWN.findall(text))})
    return out


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 3
    try:
        a, b = (facts(open(p, encoding="utf-8").read()) for p in argv)
    except (OSError, UnicodeDecodeError) as e:
        print(f"글을 읽지 못했다({type(e).__name__})")
        return 3
    bad = 0
    for k in a:
        lost, new = a[k] - b[k], b[k] - a[k]
        if lost or new:
            bad = 1
            if "수" in a[k]:
                print(f"{k}: {a[k]['수']}번에서 {b[k]['수']}번")
            else:
                print(f"{k}: 빠짐 {sorted(lost.elements()) or '없음'}, 생김 {sorted(new.elements()) or '없음'}")
    print("다름. 다듬기 전 글을 쓴다" if bad else "같음")
    return bad


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
