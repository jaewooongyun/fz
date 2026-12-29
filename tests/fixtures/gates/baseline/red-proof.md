# Gates: 기준선 RED — 깨진 명령과 구별되는 정상 실패(F-656 음성)
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] R1: CHECK 가 스스로 찍은 'not found' 줄
  CRITERION: 키가 아직 없다
  CHECK: grep -q zzz /dev/null || { echo "handler registry: not found"; exit 1; }; echo OK
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R2: 아직 만들지 않은 스크립트(경로)를 부른다
  CRITERION: 새 검사 스크립트가 통과한다
  CHECK: bash fz-not-yet-created-xyz/check.sh
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R3: 아직 만들지 않은 실행 파일(경로)을 부른다
  CRITERION: 새 도구가 판을 낸다
  CHECK: ./fz-not-yet-tool-xyz --version
  EXPECT: 1.0
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R4: grep 이 아직 만들지 않은 파일을 읽는다(exit 2 지만 사용법 오류가 아니다 · F-848 음성)
  CRITERION: 새 산출물에 키가 있다
  CHECK: grep -q key fz-not-yet-created-r4.txt && echo OK
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R5: 시험 대상 도구가 아직 없는 플래그를 거부한다(usage 줄 · exit 2 · F-848 음성)
  CRITERION: 새 플래그가 돈다
  CHECK: python3 -c "import argparse; argparse.ArgumentParser(prog='newtool').parse_args()" --strict && echo OK
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R6: CHECK 가 정하는 변수의 값이 아직 없는 산출물에서 온다(F-1386 음성)
  CRITERION: 산출물이 적은 폴더의 스크립트가 돈다
  CHECK: D=$(cat fz-not-yet-created-r6.txt 2>/dev/null); python3 -B "$D/fz-r6.py" && echo OK
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R7: 환경에 있는 변수 아래의 아직 없는 파일을 알림 글이 상대 꼴로 적는다(F-1386 음성)
  CRITERION: 홈 아래 새 파일이 있다
  CHECK: test -f "$HOME/fz-not-yet-created-r7.txt" || { echo "HOME 아래 /fz-not-yet-created-r7.txt 가 없다"; exit 1; }
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R8: awk 의 필드 변수를 나누는 꼴(F-1386 음성)
  CRITERION: 새 산출물의 끝 칸이 있다
  CHECK: awk '{print $NF/2}' /dev/null | grep . || { echo "값이 없다"; exit 1; }
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R9: 출력에 뿌리가 아닌 경로의 끝부분으로만 나온다(F-1386 음성)
  CRITERION: 새 폴더에 파일이 있다
  CHECK: awk '{print $NF/r9new}' /dev/null; echo "없다 out/r9new · /r9new.txt"; exit 1
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R10: 정하지 않은 변수로 시작한 경로를 알리기만 하고, 실패는 다른 검사에서 난다
  CRITERION: 새 산출물이 있다
  CHECK: echo "입력 뿌리 $FZ_BASELINE_R10_SURELY_UNSET/report.txt"; test -s out/r10-new || { echo "값이 비었다"; exit 1; }
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R11: 그 경로의 파일에서 기대한 글을 찾지 못한 단언의 실패다 — 못 연 것이 아니다
  CRITERION: 새 산출물이 있다
  CHECK: echo "expected text not found in $FZ_BASELINE_R11_SURELY_UNSET/report.txt"; test -s out/r11-new
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R12: 같은 줄에 다른 파일의 오류가 있다
  CRITERION: 새 산출물이 있다
  CHECK: echo "입력 $FZ_BASELINE_R12_SURELY_UNSET/report.txt · cat out/r12-new: No such file or directory"; test -s out/r12-new
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R13: 단언의 실패가 그 경로 바로 뒤에 not found 라고 적고, 다음 줄에 다른 오류가 있고, 대소문자만 다른 경로를 못 열었다
  CRITERION: 새 산출물이 있다
  CHECK: printf 'AssertionError: %s/report.txt not found in response\n%s/report.txt\npermission denied: out/r13-new\ncat: %s/REPORT.txt: No such file or directory\n' "$FZ_BASELINE_R13_SURELY_UNSET" "$FZ_BASELINE_R13_SURELY_UNSET" "$FZ_BASELINE_R13_SURELY_UNSET"; test -s "$FZ_BASELINE_R13_SURELY_UNSET/report.txt"
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R14: 경로를 찾는 단언의 실패 글(F-1386 음성)
  CRITERION: 새 응답에 경로가 있다
  CHECK: echo "can't find /checks/a.py in response"; python3 -c "import sys; sys.exit(1)" "$FZ_BASELINE_SURELY_UNSET/checks/a.py"
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R15: 경로를 찾는 단언의 실패 글(F-1386 음성)
  CRITERION: 새 응답에 경로가 있다
  CHECK: echo "AssertionError: cannot find '/checks/a.py'"; python3 -c "import sys; sys.exit(1)" "$FZ_BASELINE_SURELY_UNSET/checks/a.py"
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending

- [ ] R16: 단언의 실패 글이 못 연 오류의 낱말 뒤에 경로를 적고 말을 잇는다(F-1386 음성)
  CRITERION: 새 응답에 경로가 있다
  CHECK: echo "AssertionError: permission denied /checks/a.py is not in the response"; python3 -c "import sys; sys.exit(1)" "$FZ_BASELINE_SURELY_UNSET/checks/a.py"
  EXPECT: OK
  SIDE_EFFECTS: none
  TIMEOUT: 30
  EVIDENCE: pending
