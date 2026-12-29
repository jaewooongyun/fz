# Gates: 기준선 미실행 — 도구 · 환경 부재
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] U1: 도구 부재
  CRITERION: 도구 부재
  CHECK: echo t
  EXPECT: never-t
  SIDE_EFFECTS: none
  TOOLS: fz-no-such-tool-xyz
  EVIDENCE: pending

- [ ] U2: 환경 부재
  CRITERION: 환경 부재
  CHECK: echo e
  EXPECT: never-e
  SIDE_EFFECTS: none
  ENV: FZ_BASELINE_SURELY_UNSET
  EVIDENCE: pending

- [ ] U3: 명령이 깨진 CHECK — 실패가 RED 증명이 아니다(F-656)
  CRITERION: 명령 부재로 실패한다
  CHECK: fz-no-such-cmd-xyz --version
  EXPECT: never-u3
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] U4: ENV 를 선언하지 않은 변수 미설정 — 실패가 RED 증명이 아니다(F-656)
  CRITERION: 변수가 없어 셸이 멈춘다
  CHECK: echo "${FZ_BASELINE_U4_SURELY_UNSET:?}"
  EXPECT: never-u4
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] U5: 정하지 않은 변수로 시작한 경로 — 셸이 빈 값을 펴 뿌리 경로를 연다(F-1386)
  CRITERION: 판정 스크립트를 열지 못해 실패한다
  CHECK: python3 -B "$FZ_BASELINE_U5_SURELY_UNSET/checks/u5.py"
  EXPECT: never-u5
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] U6: 못 연 경로를 도구가 자기 말로 알린다
  CRITERION: 입력을 읽지 못해 실패한다
  CHECK: echo "입력이 없다 — $FZ_BASELINE_U6_SURELY_UNSET/report.txt"; exit 2
  EXPECT: never-u6
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] U7: 못 연 경로가 오류 글 뒤에 온다(node 의 꼴)
  CRITERION: 입력을 읽지 못해 실패한다
  CHECK: echo "Error: ENOENT: no such file or directory, open '$FZ_BASELINE_U7_SURELY_UNSET/report.txt'"; exit 1
  EXPECT: never-u7
  SIDE_EFFECTS: none
  EVIDENCE: pending

- [ ] U8: node 시험 파일을 정하지 않은 변수로 부른다 (F-1386)
  CRITERION: 시험이 통과한다
  CHECK: printf "Could not find '%s'\n" "$FZ_BASELINE_U8_SURELY_UNSET/checks/test.js"; exit 1
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 20
  EVIDENCE: pending
