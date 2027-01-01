# Gates: 재는 동안의 표지(F-1421)
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active
Scope: 재는 동안에만 표지가 있고, 죽은 실행이 남긴 것은 치운다

- [ ] G1: 재는 동안 표지는 제 것과 살아 있는 남의 것 둘이다
  CRITERION: 표지가 둘이고 죽은 실행의 것은 없다
  CHECK: echo "marks=$(ls lastrun/mark.md.running.* | wc -l | tr -d ' ') left=$(ls lastrun/mark.md.running.99999999 2>/dev/null | wc -l | tr -d ' ')"
  EXPECT: marks=2 left=0
  EVIDENCE: pending
