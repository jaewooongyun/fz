# Gates: 기준선 프로브 — 통과 줄 꼴 대 러너 출력 꼴(F-958)
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] K1: 러너 꼴과 다른 통과 줄
  CRITERION: 러너는 '<셀>: PASS' 꼴인데 CHECK 는 'PASS <셀>' 을 찾는다 — 구현 뒤에도 영영 실패한다
  CHECK: O=$(printf 'old-cell: PASS\nself-test 1/1 passed\n' 2>&1) && printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K2: 꼴은 맞고 셀만 아직 없다
  CRITERION: 구현 전이라 셀이 없을 뿐 — 정상 RED
  CHECK: O=$(printf 'PASS old-cell\n' 2>&1) && printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K3: 러너가 필수 인자 없이 비0
  CRITERION: 러너 호출이 깨졌다 — 셀 유무와 무관하게 실패한다
  CHECK: O=$(sh -c 'echo "usage: runner DIR" >&2; exit 2' 2>&1) && printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K4: 셀 이름이 변수인 루프
  CRITERION: 변수 자리가 셀 자리다
  CHECK: O=$(printf 'PASS a-cell\n') && for c in new-one new-two; do printf '%s\n' "$O" | grep -Fxq "PASS $c" || exit 1; done && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K5: 패턴 전체가 변수
  CRITERION: 리터럴 낱말이 없으면 대조하지 못했다고 적는다
  CHECK: P='PASS new-cell'; O=$(printf 'PASS a\n') && printf '%s\n' "$O" | grep -Fxq "$P" && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K6: 앞선 대입이 러너의 모드를 정한다
  CRITERION: 캡처 앞의 대입이 살아 있어야 러너가 성공한다 — 러너만 떼어 돌리면 거짓 비0
  CHECK: M=fast; O=$(sh -c '[ "$1" = fast ] && echo "old-cell: PASS"' _ "$M") && printf '%s\n' "$O" | grep -Fxq 'new-cell: PASS' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K7: 기본 grep 방언의 괄호
  CRITERION: 기본 grep 의 `(` 는 글자다 — 파이썬 정규식으로 옮기지 않고 미대조로 적는다(탐침이 멈추지 않는다)
  CHECK: O=$(printf 'PASS (a)\n') && printf '%s\n' "$O" | grep -q 'PASS (new' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K8: 닿지 않는 캡처
  CRITERION: 앞 조건이 막아 CHECK 가 캡처에 닿지 않으면 러너를 돌리지 않고 미대조로 적는다
  CHECK: [ -e /fz-shape-no-such-path ] && O=$(printf 'PASS a\n'); printf '%s\n' "$O" | grep -Fxq 'PASS new' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K9: 따옴표 캡처
  CRITERION: `O="$(…)"` 도 캡처로 보고 꼴을 잰다 — 가장 흔한 꼴이 조용히 빠지지 않는다
  CHECK: O="$(printf 'old-cell: PASS\n')" && printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K10: 같은 변수 재대입
  CRITERION: 같은 변수에 대입이 둘이면 grep 이 받는 값을 정하지 못한다 — 첫 값으로 잰 거짓 일치를 내지 않고 미대조로 적는다
  CHECK: O=$(printf 'PASS old-cell\n'); O=$(printf 'old-cell: PASS\n') && printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K11: 대소문자 무시 옵션
  CRITERION: `grep -i` 는 파이썬 대조가 뜻을 지키지 못한다 — 거짓 불일치 대신 미대조
  CHECK: O=$(printf 'PASS old-cell\n') && printf '%s\n' "$O" | grep -iq 'pass new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K12: here-string 로 넘긴 캡처
  CRITERION: 파이프 꼴이 아닌 grep 은 조용히 빠지지 않고 미대조 한 줄을 낸다
  CHECK: O=$(printf 'PASS old-cell\n') && grep -Fxq 'PASS new-cell' <<< "$O" && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K13: 따옴표 밖 이스케이프 괄호가 든 캡처
  CRITERION: 캡처 경계를 셸 문법으로 확정하지 못하면 잘린 명령을 돌리지 않고 미대조로 적는다 — bash · dash 가 모두 파싱해 끝까지 도는 CHECK 다
  CHECK: O=$(printf 'PASS old-cell%s\n' \)) && printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K14: POSIX 문자 클래스
  CRITERION: `[[:digit:]]` 는 파이썬 정규식이 다르게 읽는다 — 거짓 불일치 대신 미대조
  CHECK: O=$(printf '3 passed\n') && printf '%s\n' "$O" | grep -Eq '^[[:digit:]]+ passed new' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K15: 캡처와 grep 사이에서 값을 바꾸는 명령
  CRITERION: 사이의 `read` 가 값을 비운다 — 첫 캡처 값으로 꼴 일치를 내지 않고 미대조
  CHECK: O=$(printf 'PASS old-cell\n') && { read O < /dev/null || :; } && printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K16: grep 파일 피연산자
  CRITERION: grep 이 캡처 대신 파일을 읽는다 — 꼴 일치를 내지 않고 미대조
  CHECK: O=$(printf 'PASS old-cell\n') && printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' /dev/null && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K17: 둘째 -e 패턴
  CRITERION: 둘째 패턴이 꼴에 맞는데 첫 패턴만 보고 거짓 WARN 을 내지 않고 미대조
  CHECK: O=$(printf 'ALIVE old-cell\n') && printf '%s\n' "$O" | grep -Fxq -e 'PASS new-cell' -e 'ALIVE new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K18: 셸이 파싱하지 못하는 CHECK
  CRITERION: 어느 명령도 돌지 않은 FAIL 은 RED 증명이 아니다 — 기준선 UNRUN(broken:shell-syntax)
  CHECK: O=$(printf 'PASS old-cell\n') && if then; fi && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K19: 루프 변수가 캡처 변수를 가린다
  CRITERION: `for O in …` 이 값을 바꾼다 — 첫 캡처 값으로 꼴 일치를 내지 않고 미대조
  CHECK: O=$(printf 'PASS old-cell\n') && for O in other; do printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' || exit 1; done && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] K20: 부정 grep 뒤 통과 줄 grep
  CRITERION: `! … | grep` 은 통과 줄이 아니라 재지 않는다 — 뒤 grep 만 꼴 대조
  CHECK: O=$(printf 'PASS old-cell\n') && ! printf '%s\n' "$O" | grep -Fxq 'FAIL x' && printf '%s\n' "$O" | grep -Fxq 'PASS new-cell' && echo k-ok
  EXPECT: k-ok
  SIDE_EFFECTS: none
  EVIDENCE: pending
