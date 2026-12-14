# Gates: 출하 선검사 배선 — 로그 · 전체 검사 호출 수를 표지로 잰다
ROOT: /srv/fz-plugin/tests/fixtures/gates
STATE: active

- [ ] W3: 선검사 로그 실패면 전체 검사 0회
  CHECK: bash wiring/release-preflight.sh
  EXPECT: PREFLIGHT_WIRING_OK
  EVIDENCE: pending
