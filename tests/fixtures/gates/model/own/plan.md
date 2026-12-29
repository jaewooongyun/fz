# Gates: 판정 스크립트가 구현 트리 안에 있는 게이트 (F-1393)
ROOT: /srv/fz-plugin/tests/fixtures/gates
IMPL_ROOT: /srv/fz-plugin/tests/fixtures/gates/model/own/old
STATE: active

- [ ] J1: 구현 트리 안의 판정 스크립트를 상대 경로로 부른다
  CRITERION: 새 글이 있다
  CHECK: bash judge.sh && echo J1-OK
  EXPECT: J1-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  PIN: model/own/old/judge.sh
  EVIDENCE: pending

- [ ] J2: 측정 전에 검토가 있어야 하는 게이트
  CRITERION: 새 글이 있다
  CHECK: grep -q new f.txt && echo J2-OK
  EXPECT: J2-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  INSTRUMENT_REVIEW: review.md before runs/*.txt
  EVIDENCE: pending

- [ ] J3: 이 기기에 없는 도구를 쓰는 게이트
  CRITERION: 새 글이 있다
  CHECK: grep -q new f.txt && echo J3-OK
  EXPECT: J3-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  TOOLS: fz-no-such-tool
  EVIDENCE: pending

- [ ] J4: 작업 폴더에 쓰는 게이트
  CRITERION: 새 글이 있다
  CHECK: grep -q new f.txt && echo J4-OK
  EXPECT: J4-OK
  SIDE_EFFECTS: writes — 구현 트리의 f.txt 를 고친다
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  EVIDENCE: pending

- [ ] J5: 구현 트리 안의 판정 스크립트를 환경 변수로 부른다
  CRITERION: 새 글이 있다
  CHECK: bash "${FZ_IMPL_ROOT}/judge.sh" && echo J5-OK
  EXPECT: J5-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  PIN: model/own/old/judge.sh
  EVIDENCE: pending

- [ ] J6: 판정 스크립트의 이름을 역슬래시로 적었다
  CRITERION: 새 글이 있다
  CHECK: bash ./judge\.sh && echo J6-OK
  EXPECT: J6-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  PIN: model/own/old/judge.sh
  EVIDENCE: pending

- [ ] J7: 앞선 cd 뒤에 판정 스크립트를 부른다
  CRITERION: 새 글이 있다
  CHECK: cd .. && bash */judge.sh && echo J7-OK
  EXPECT: J7-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  PIN: model/own/old/judge.sh
  EVIDENCE: pending

- [ ] J8: 판정 스크립트의 이름을 변수로 이어 붙였다
  CRITERION: 새 글이 있다
  CHECK: j=judge; bash "$j.sh" && echo J8-OK
  EXPECT: J8-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  PIN: model/own/old/judge.sh
  EVIDENCE: pending

- [ ] J9: 판정 스크립트가 부르는 도우미도 PIN 이다
  CRITERION: 새 글이 있다
  CHECK: bash call.sh && echo J9-OK
  EXPECT: J9-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  PIN: model/own/old/call.sh, model/own/old/judge.sh
  EVIDENCE: pending

- [ ] J10: PIN 한 스크립트를 부르지 않고 종료 코드를 본다
  CRITERION: 새 글이 있다
  CHECK: grep -q new f.txt; test "$?" -eq 0 && echo J10-OK
  EXPECT: J10-OK
  SIDE_EFFECTS: tmp
  TIMEOUT: 20
  CWD: /srv/fz-plugin/tests/fixtures/gates/model/own/old
  PIN: model/own/old/judge.sh
  EVIDENCE: pending
