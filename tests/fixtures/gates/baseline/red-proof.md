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
