# lint:no-root-anchor — 글자만 바꾼다
"""한글을 두벌식 자판에서 누르는 글쇠로 바꾼다. 다른 언어의 자판은 이 파일 옆에 같은 꼴(needs · keys)로 더한다."""
CHO = "r R s e E f a q Q t T d w W c z x v g".split()
JUNG = "k o i O j p u P h hk ho hl y n nj np nl b m ml l".split()
JONG = [""] + "r R rt s sw sg e f fr fa fq ft fx fv fg a q qt t T d w c z x v g".split()
JAMO = dict(zip("ㄱㄲㄳㄴㄵㄶㄷㄸㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅃㅄㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ", "r R rt s sw sg e E f fr fa fq ft fx fv fg a q Q qt t T d w W c z x v g".split()))
JAMO.update(zip("ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ", JUNG))


def needs(text):
    return any("가" <= c <= "힣" or c in JAMO for c in text)


def keys(text):
    out = ""
    for c in text:
        n = ord(c) - 0xAC00
        out += CHO[n // 588] + JUNG[n % 588 // 28] + JONG[n % 28] if 0 <= n < 11172 else JAMO.get(c, c)
    return out
