# Gates: 기준선 — grep 사용법 오류는 RED 증명이 아니다(F-848)
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] G1: 긍정 단언 — '-' 로 시작한 패턴이 옵션으로 읽혀 늘 실패한다
  CRITERION: 필수 문구가 있다
  CHECK: printf 'a --envs\n' | grep -q "--envs" && echo G1_OK
  EXPECT: G1_OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] G2: 부정 단언 — 앞의 ! 가 grep 의 exit 2 를 뒤집어 사슬이 계속 돌고 뒤 조각에서 실패한다
  CRITERION: 금지 문구가 없고 새 산출물이 있다
  CHECK: ! printf 'a --ids\n' | grep -q "--ids" && test -f fz-not-yet-created-g2.txt && echo G2_OK
  EXPECT: G2_OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] G3: GNU grep 문구(이 판의 grep 이 BSD 여도 문구 검출을 잰다)
  CRITERION: GNU 사용법 줄을 사용법 오류로 읽는다
  CHECK: { echo "grep: invalid option -- 'z'"; echo "Usage: grep [OPTION]... PATTERNS [FILE]..."; } >&2; exit 2
  EXPECT: never-g3
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending
