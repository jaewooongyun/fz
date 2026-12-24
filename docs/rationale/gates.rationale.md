# modules/gates.md — 옮긴 근거 · 이력

> 아래는 2026-12-24 에 `modules/gates.md` 에서 옮겼다. 규칙은 원문에 그대로 있다.

## writeback CAS 범위 — 파일 잠금을 넣지 않은 이유

설계된 흐름에서는 창이 없다 — `evaluate()`는 한 프로세스의 순차 루프이고 배선 1~3은 Lead가 차례로 호출한다. 창이 열리는 것은 **Stop hook이 Lead 호출과 동시에 도는 경우**뿐이므로, 파일 lock은 2차 계층의 선행 조건으로 둔다.

lock을 지금 넣지 않는 이유는 설계가 필요하기 때문이다. `write_atomic`이 `os.replace`로 inode를 바꾸므로 대상 파일에 `flock`을 걸면 replace 후 lock이 옛 inode에 남는다 — 별도 lock 파일이 필요하고, 그 수명·정리·stale 처리를 정해야 한다. 2차 계층에서 hook과 함께 정한다.
