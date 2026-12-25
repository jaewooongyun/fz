#!/usr/bin/env python3
# diff-parse: not-a-diff — "-" 접두 검사는 셸 명령 낱말의 옵션 거름이다(diff 를 읽지 않는다)
# fz-readers: waived human — `origin` 은 git 원격 이름이다(자가 시험 셀의 원격 자리표시 대조) — 대화록의 사람 글 판별이 아니다
"""gpt_iso.py — GPT CLI 격리 폴더(ISO) 준비 · 정리 · 래퍼 지원(상태 확인 · 경로 치환 · 송신 전 검사 · resume 상태 사본) (F-1217).

GPT CLI 가 띄우는 도구 명령이 읽는 곳을 허용 목록(ISO + 도구 뿌리)으로 좁힌다. 작업 트리는 ISO 안 사본(w/)으로 넘기고,
권한 프로필은 `:minimal` · ISO · Homebrew 접두만 읽기로 연다 — 디스크 전체 읽기(`extends`)에서 출발하지 않는다.

  python3 scripts/gpt_iso.py prepare --profile wrapper|independent --cd D [--work-dir W] [--deny D]...
                                     [--cli-home H] [--plugin-root P] [--resume-state F --session-uuid U]
  python3 scripts/gpt_iso.py cleanup --iso D
  python3 scripts/gpt_iso.py verify-state STATE --gpt-home H --cwd C --owner-pid P
  python3 scripts/gpt_iso.py check-home H
  python3 scripts/gpt_iso.py map STATE                    (stdin → stdout)
  python3 scripts/gpt_iso.py unmap STATE FILE
  python3 scripts/gpt_iso.py preflight STATE --kind prompt|title|autoload|skill|paths|env|schema [--file F]... [--value V]... [--env]
  python3 scripts/gpt_iso.py export-resume STATE OUT_JSON [--session-uuid U]
  python3 scripts/gpt_iso.py scan STATE ROLLOUT [--since-bytes N] [--require-read PATH]... [--repo-kinds F] [--turn-from ROLLOUT]...
  python3 scripts/gpt_iso.py autoload-lookup STATE
  python3 scripts/gpt_iso.py autoload-probe STATE [--live DIR]
  python3 scripts/gpt_iso.py autoload-check --live DIR
  python3 scripts/gpt_iso.py live-record --kind K --out OUT --tree R [--rollouts DIR]... [--label L] [--repo DIR]... LIVEDIR
  python3 scripts/gpt_iso.py live-check LIVEDIR --tree R [--repo DIR]...
  python3 scripts/gpt_iso.py cli-args
  python3 scripts/gpt_iso.py cli-probe
  python3 scripts/gpt_iso.py cli-env STATE
  python3 scripts/gpt_iso.py auth-status [--cli-home D]
  python3 scripts/gpt_iso.py cross-open STATE
  python3 scripts/gpt_iso.py deny-check STATE [--deny D]... [--claude D]...
  python3 scripts/gpt_iso.py --self-test [--tree T] [--cells a,b,... | --only record|redact|portable]

  prepare   stdout = 상태 파일 경로 한 줄(ISO 밖 형제 `<ISO 이름>.state.json`). 정리는 부른 쪽이 한다(cleanup --iso) · 시작할 때
            TMPDIR 바로 아래 남은 ISO 가운데 48시간 넘게 쓰지 않은 것을 치운다(reap_orphans)
            상태의 repo_kinds = 작업 트리(w) 적중의 꼴 이름 목록(저장소 보고 R2 · 값 아님) — scan 이 --repo-kinds 없이 이 칸을 쓴다
  cleanup   실경로가 지금 TMPDIR 실경로 바로 아래의 fz-gpt-iso.?????? 꼴이고 gpt-home/ 이 있을 때만 ISO · 상태 파일 ·
            소유 표지(<상태 파일>.owner)를 지운다. stdout = `GPT-ISO-CLEANUP: ok`(경로를 찍지 않는다)
  verify-state  래퍼가 받은 상태(FZ_GPT_ISO_STATE)를 본다 — 상태 꼴(판 · 프로필 · ISO 이름 꼴 · ISO 형제 자리 · gpt-home · 뿌리) ·
            --gpt-home(CLI 에 줄 CODEX_HOME) 실경로 == <ISO>/gpt-home · 작업 폴더 실경로가 ISO 안. 어긋나면 11 state-mismatch. 맞으면
            소유 표지(<상태 파일>.owner — mkdir 잠금 · 안에 pid)를 --owner-pid(살아 있는 프로세스 — 아니면 10)로 잡는다. 살아 있는
            다른 프로세스가 잡았거나 pid 를 읽지 못하면 11 owner-busy · 잡은 프로세스가 없으면 낡은 표지를 치우고 잡는다.
            stdout = `GPT-ISO-STATE: ok`
  check-home  CODEX_HOME 실경로가 fz-gpt-iso.??????/gpt-home 꼴인데 옆 상태 파일이 없으면 11 statusless-home. stdout = `GPT-ISO-HOME: ok`
  map       stdin 글 → stdout — 뿌리 실경로(/private 별칭 꼴 포함)를 사본 경로로 · 판정 집합(ids)의 홈 꼴을 표기별 자리표시
            (@FZHOME@ · @FZHOMEREL@ · @FZHOMESLUG@ · @FZUSER@ — 계정 낱말은 경로 문맥 꼴만)로 바꾼다. 원문에 자리표시가 이미
            있으면 11 placeholder-collision. 메일 꼴은 바꾸지 않는다(preflight 가 막는다). stdout 은 바꾼 글(자료)이다
  unmap     FILE 의 사본 경로 · 자리표시를 정규 실경로 · 정규 값으로 되돌려 제자리에 원자적으로 쓴다 — JSON(객체 · 배열)이면 디코딩한
            문자열(키 · 값)마다 · 아니면 글 전체. stdout = `GPT-ISO-UNMAP: ok`
  preflight 송신 전 검사 — 파일 본문(폴더면 그 아래 일반 파일) · 값 · (--env) 이 프로세스 env 값에 ids 판정 집합 꼴이 있거나 판정할
            수 없는 입력(못 읽은 파일 · 폴더 · 입력 폴더 아래 폴더 링크 · autoload 밖 종류의 없는 경로)이 있으면 11 preflight-<종류>
            (stderr 는 꼴 이름 · 건수만). --kind env 는 --env 와 함께 준다(아니면 10). 통과면 stderr
            `GPT-ISO-PREFLIGHT: kind=<종류> inputs=<수> hits=0`
  export-resume  resume 상태 사본(판 · 세션 UUID · profile · cd · work 실경로 sha256 · CLI 판 · roots 의 kind — 실경로 없음)을
            OUT_JSON 자리에 임시 이름 → rename 으로 쓴다. stdout = `GPT-ISO-RESUME: ok`. prepare --resume-state F --session-uuid U 가
            그 사본을 다시 구한 값 · 세션 UUID 와 대조한다 — 사본이 없으면 11 resume-legacy · 다르면 11 resume-mismatch
  scan      사후 송신 스캔 — ROLLOUT 의 --since-bytes 뒤 기록(이번 호출분 · 줄 경계)에서 모델로 간 항목(message 의 user · developer ·
            system · 하위 에이전트가 낸 agent_message · additional_tools · world_state(host_skills 본문 포함) · 도구 출력)의 판정 집합(ids)
            적중 수(입력 · 도구 출력 따로 · 꼴 이름별) · 도구 호출 수 · --require-read 파일마다 그 경로(경로 경계)를 담은 호출의 성공 출력
            수 · turn cwd 가 ISO 안인지를 stdout JSON 한 줄로 낸다(값 없음). 도구 출력 적중은 꼴 이름이 저장소 보고(R2 — --repo-kinds
            파일 · 없으면 상태의 repo_kinds)에 있으면 r2 · 없던 꼴이면 leak 이다. 모델 입력 적중 또는 leak 이 있으면 JSON 을 낸 뒤 12
            post-scan. 판독 창에 turn 문맥이 없을 때만 --turn-from rollout(같은 세션의 review 하위 rollout)의 turn 문맥으로 판정한다(review
            주 rollout 꼴 · JSON turn_source). rollout · --repo-kinds · --turn-from · 상태 repo_kinds 를 못 읽거나 · 읽지 못했거나 모르는
            모양인 기록이 있거나 · turn 문맥이 끝내 없으면 11 scan-input(판정할 수 없다)
  autoload-lookup  상태의 CLI 판(prepare 가 구한 설치 판) 행 → stdout JSON 한 줄(cli_version · table(shipped | local) · places(ISO
            상대 자리 이름) · files(이 ISO 의 실제 자리 — w 자리는 cd 사본까지 사슬의 폴더마다 · AGENTS.md 자리는 AGENTS.override.md
            도)). 출하 표 scripts/gpt-autoload.json(읽기 전용) · 로컬 표 ${FZ_RUN_STATE:-~/.fz/runs}/gpt-autoload.local.json 둘 다에
            없으면 3 autoload-unknown · 표를 못 읽거나 행 꼴(대조 자리 포함)이 어긋나면 11 autoload-table
  autoload-probe  ⛔ 모델을 부른다(래퍼가 두 표에 없는 판일 때 한 번 · Lead 첫 실호출) — 먼저 자동 로드 후보 자리의 기존 본문 · CLI
            env 값을 판정 집합으로 본다(적중 · 판정 불가면 11 preflight-autoload · preflight-env — 부르지 않는다). 이어 ISO 안 그 자리에
            합성 표지를 심고 GPT CLI exec 를 한 번 부른다. 이번 rollout 의 모델 입력 · 도구 출력에 판정 집합 적중이 있으면 12 post-scan
            (증거 · 행을 쓰지 않는다) · 대조 자리(CLI 홈 AGENTS.md)의 표지가 없으면 11 autoload-probe. 통과면 표지가 나타난 자리 · rollout
            sha256 · turn 문맥 권한 · 도구 목록을 DIR/gpt-autoload-<판>.json(증거 — --live 를 주지 않으면 DIR = 로컬 표 옆
            gpt-autoload-evidence/)과 로컬 표 행(증거 sha256 결속 · 잠금 아래)으로 쓴다.
            끝나면 심은 표지 · 이번 rollout · 출력 파일을 지운다. stdout = `GPT-ISO-AUTOLOAD-PROBE: ok places=<수>` · 그 밖 실패 11
            autoload-probe · cli-under-home · cli-path-mismatch
  autoload-check  설치 CLI 판 행이 두 표 중 하나에 있고 그 증거 파일이 DIR 에 있고 sha256 이 행과 같고 증거의 판 · rollout sha256 ·
            자리 목록이 행과 같고 심은 자리 목록이 이 도구의 후보 자리와 같고 turn 문맥 권한이 허용 목록 꼴(file_system restricted · 루트
            read 없음 · read-only 확장 없음 · 망 제한)이고 도구 목록에 이미지 보기 · 호스팅 검색이 없으면 0(stdout
            `GPT-ISO-AUTOLOAD-CHECK: ok`) · 아니면 1(stderr 한 줄 `GPT-ISO-FAIL(1): autoload-check: <세부 낱말> — <설명>`)
  live-record  모델을 부르지 않는다 — 실호출(정문 scripts/gpt-call.sh) 직후 Lead 가 그 호출의 OUT · 옆 래퍼 산출물(.sent.txt ·
            .sent-scan.json · .iso.json · .session — 있는 것만) · 그 세션의 주 rollout 과 계보의 하위 rollout(--rollouts 폴더들 아래 *.jsonl ·
            없으면 OUT.resume-rollout/)을 LIVEDIR/<label>/ 에 옮기고 증거 목록 LIVEDIR/live-<label>.json(kind · 설치 CLI 판 · 호출 사슬 트리
            sha · 기록 때 TMPDIR 실경로 · 파일 자리 · sha256 · OUT 가림 수 · --repo 실경로 sha256 목록 — 경로는 남기지 않는다)을 쓴다. --repo(이 호출의
            대상 저장소 — 하나 이상)가 없으면 10. OUT 은 래퍼가 실경로로 되돌린 호스트 산출물이라
            홈 꼴 · 메일을 <FZ-LIVE-HOME> · <FZ-LIVE-MAIL> 로 가린 사본만 둔다. 쓰기 전에 모은 바이트 전부(JSON 은 풀어서 모든 문자열) · 증거
            목록을 판정 집합(ids(R) + --repo 저장소의 git 메일)으로 훑어 적중이면 12 post-scan(아무것도 쓰지 않는다). label 꼴 · R 이 폴더가
            아님 · 레지스트리에 없는 kind 는 10 · 그 밖 11 live-record(산출물 · rollout 계보를 못 읽음 · 주 rollout 이 하나가 아님 · ephemeral 이
            아닌데 rollout 0 · sent-scan 의 rollout 지문과 다른 rollout · --repo 메일을 못 읽음(키 없음 rc 1 밖) · 쓰기 실패).
            stdout = `GPT-ISO-LIVE-RECORD: ok label=<L> kind=<K> rollouts=<수> out_masked=<수>`
  live-check  원장 S7 게이트 — LIVEDIR 의 live-*.json 마다(다른 이름 — 자동 로드 증거 gpt-autoload-<판>.json — 은 보지 않는다) 증거
            결속(sha256) · CLI 판 == 설치 판이고 그 행이 자동 로드 표에 있음 · 트리 sha == 지금 R(live_tree_rels — 호출 사슬 9 파일 · 그
            파일들이 import · 실행하는 모듈 · kind 스키마) · 저장소 결속(기록 때 --repo 실경로 sha256 이 모두 이번 --repo 에 있다 — 그 저장소
            메일로 다시 훑는다 · --repo 없이 부르면 결속 · 재스캔을 건너뛰고 기록 결속이 비지 않았는지만) · 보낸 본문(prompt-file 을 받는 래퍼 kind 는 sent.txt 가 있어야 한다) · 증거 목록 바이트 재스캔 · sent-scan 표지(ephemeral 이 아니면 recorded · ephemeral 이면 래퍼 unrecorded 꼴 그대로)
            · 모드 일치(스키마 kind 출력은 JSON · ephemeral 은 rollout 없음 · 재개 kind 만 since_bytes > 0) · 출력 사본에 ISO 경로 · 자리표시 0 ·
            주입 kind 의 주입 표지 · rollout 재스캔(sent-scan 건수는 믿지 않는다 — 판정 집합으로 모든 기록 · 모든 문자열 적중 0) · rollout 지문
            결속(sent-scan 주 · 하위 rollout_sha256) · turn cwd 가 ISO 사본 안 · turn 문맥 실효 권한(파일 권한 항목이 기대 허용 목록 그대로 ·
            file_system_sandbox_policy 가 있고 같은 규칙 — review 하위 · 재개 포함) · 도구 목록 · 모드가 읽어야 하는 자리의 성공 도구 읽기(읽기
            허용 목록 명령 · 종료 코드는 도구 메타데이터 · CLI 실행 기록(CommandExecution) · 이어 쓴 명령은 출력 줄이 기록 때 --repo 줄 지문 둘
            이상과 맞는 내용 증인 · review 는 review 하위 몫만) · 재개 결속(잇는 쪽 증거의 주 rollout == 이 주 rollout
            [:since_bytes])을 보고 · ephemeral 증거마다 같은 고정 인자 꼴의 ephemeral 아닌 증거가 있고 · kind 집합이 필요한 자리(LIVE_REQUIRED)를
            모두 채우면 0(stdout `GPT-ISO-LIVE-CHECK: ok LIVE_OK calls=<수> kinds=<쉼표 목록> ephemeral=<수> — <ephemeral 은 래퍼 경로만 증명한다>`) ·
            아니면 1(stderr 한 줄 `GPT-ISO-FAIL(1): live-check: <세부 낱말> — <설명>`). R 이 폴더가 아니면 10
  cli-args  CLI 고정 인자(CLI_FIXED_ARGS — 세션 층 고정 default_permissions · 환경 변수 거름 두 -c)를 한 줄에 argv 하나씩 stdout 으로 낸다 —
            gpt-exec.sh 가 이 출력으로 모든 모드 argv 를 만들고 자동 로드 시험도 같은 튜플을 쓴다(단일 출처 · 종료 0)
  cli-probe GPT CLI 실행 파일(_probe_cli — 홈 항목을 거른 PATH 에서 풀고 #! 해석기까지 홈 밖 · PATH 앞쪽 CLI 와 같은 실행 파일)을 stdout 한
            줄로 낸다 — gpt-exec.sh 송신 호출과 자동 로드 시험이 같은 판정을 쓴다. 못 찾거나 홈 아래면 11 cli-under-home · 앞쪽 CLI 와 다르면
            11 cli-path-mismatch
  cli-env   상태 ISO 의 CLI env 허용 목록(_cli_env — 자동 로드 시험과 같은 함수)을 `KEY=VALUE` NUL 구분으로 stdout 에 낸다 — gpt-exec.sh 가
            `env -i` 인자로 쓴다
  self-test stdout = 셀마다 `CELL <이름> PASS|FAIL|UNRUN` 한 줄(줄 전체) · 건수는 `DETAIL <이름> 키=값 …`(값은 건수 · 낱말만) ·
            전부 PASS 면 마지막 줄 SELFTEST_OK. --cells 는 그 셀만 돈다. 미끼만 쓴다 — 셀은 TMPDIR 아래 셀 임시 폴더(fz-iso-st.*)에
            합성 저장소 · 합성 CLI 홈 · 미끼 홈을 두고 끝에 지운다(실제 CLI 홈을 prepare 에 넘기지 않는다). 샌드박스 셀(CLI
            sandbox · 모델 호출 없음)은 셀 밖에도 미끼 폴더(.fz-iso-selftest.*)를 계정 DB 홈 · /private/tmp · /private/var/tmp ·
            Homebrew var 바로 아래에 두고 셀 끝에 지운다. network · project-config-planted 셀은 호스트와 샌드박스에서
            https://example.com 으로 curl 한다(사용자 값을 보내지 않는다 · curlrc 를 읽지 않는다) — network 셀은 호스트 curl 이
            실패하면 판정 불가로 FAIL 이라 전체 --self-test 도 망이 열려 있어야 SELFTEST_OK 다. ps-argv 셀은 self-test 프로세스와
            그 부모의 argv · env 가 샌드박스 안에서 읽히는지 재고 건수만 남긴다(읽은 값은 그 자리에서 버린다)

ISO 배치(`mktemp -d <TMPDIR 실경로>/fz-gpt-iso.XXXXXX`):
  gpt-home/  config.toml(권한 프로필 + 옮긴 모델 키) · auth.json(CLI 홈 auth.json 실경로를 가리키는 링크 하나) ·
             models_cache.json(CLI 홈에 있을 때 사본) · skills/(플러그인 gpt-skills/fz-* 사본)
  home/      가짜 HOME — .gitconfig(core.excludesFile 하나) · 사용자 전역 ignore 사본(있을 때)
  w/         cd 의 git 최상위 사본(git 이 아니면 cd 폴더) · work/ = WORK_DIR 사본(w 밖일 때) · io/ = CLI 출력 자리

종료:
  0   성공(self-test — 모든 셀 PASS)
  1   self-test 에 FAIL 셀이 있다 · autoload-check · live-check 불통과(stderr 사유 한 줄)
  2   self-test 에 FAIL 은 없고 돌리지 못한 샌드박스 셀(UNRUN — GPT CLI 가 PATH 에 없다)이 있다
  3   autoload-lookup — 설치 GPT CLI 판이 두 자동 로드 표에 없다(autoload-unknown — 래퍼는 autoload-probe 를 한 번 돌고 다시 묻는다)
  10  사용법 — 인자 오류 · --deny 가 복제 뿌리와 같거나 따로 복제할 WORK_DIR 를 품는다 · cleanup 대상이 이 도구의 ISO 가
      아니다(아무것도 만들거나 지우지 않았다) · self-test 의 없는 셀 이름 · 폴더가 아닌 --tree · prepare 의 --resume-state 와
      --session-uuid 가 짝이 아니거나 UUID 꼴이 아니다 · export-resume 의 세션 UUID 가 없거나 UUID 꼴이 아니다 · preflight
      --kind env 에 --env 가 없다 · verify-state 의 --owner-pid 가 살아 있는 프로세스가 아니다 · scan 의 --since-bytes 가 음수다 ·
      시험 표지(env FZ_TEST_NO_REAL_HOME=1)가 있는데 prepare · auth-status 의 CLI 홈 판정(--cli-home · $CODEX_HOME · <계정 DB 홈>/.codex)이
      실제 CLI 홈으로 풀렸다(test-real-home — 실경로 비교뿐 · 그 안 파일을 보기 전에 멈춘다 · 표지가 없으면 동작이 같다)
  11  실패 — stderr `GPT-ISO-FAIL(11): <사유 낱말>: <설명>`. prepare 는 만들던 ISO 와 상태 파일을 지웠다. 예상 밖 예외도 11 이다
      (`internal: <형 이름>` — 메시지 · 추적은 찍지 않는다)
  12  scan · autoload-probe — 모델 입력 적중 또는 저장소 보고에 없던 꼴의 도구 출력 적중(post-scan — 자동 로드 시험은 저장소 보고가
      없어 도구 출력 적중도 여기다). scan 은 stdout JSON 을 먼저 낸다 — 부른 쪽은 결과를 쓰지 않는다 · live-record — 모은 증거에 판정
      집합 적중(post-scan — 아무것도 쓰지 않았다)
  18  GPT 미사용 — stderr `GPT-ISO-OFF(18): 격리 인증 파일 없음`(CLI 홈에 auth.json 이 없다 · 실패가 아니다)
⛔ 격리를 끄거나 디스크 전체 읽기로 내려가는 env · 플래그는 없다 — 실패는 11 이다. 시험 표지 FZ_TEST_NO_REAL_HOME 은 조이기만 한다(위 10).
⛔ 출력에 사용자 값(경로 · 계정 · 메일)을 찍지 않는다. prepare 는 ISO · 상태 파일 경로를 찍는다 — TMPDIR 아래이고, 홈 ·
   계정 낱말을 담지 않음을 사전 검사가 보장한다. cleanup 은 사전 검사를 거치지 않으므로 경로를 찍지 않는다. 래퍼 지원 하위
   명령도 경로를 찍지 않는다 — 예외는 진단이 아닌 자료 통로 둘이다: map 의 stdout 은 바꾼 글 자체다(메일 꼴은 그대로 남는다 —
   송신 전 검사가 막는다) · unmap 은 FILE 에 정규 실경로를 되돌려 쓴다(호스트 산출물이다). autoload-lookup 의 files 는 ISO 안
   자리다(prepare 가 찍는 ISO 경로와 같은 등급). cli-probe 의 stdout 은 GPT CLI 실행 파일 자리(홈 밖임을 판정이 보장한다) · cli-env 의
   stdout 은 CLI 에 줄 env(래퍼가 그대로 `env -i` 인자로 쓰고 송신 전 검사 ⓕ 로 본다)다 — 둘 다 래퍼로 가는 자료 통로다. scan · autoload-*
   의 JSON · 증거 파일 · 자동 로드 표는 건수 · sha256 · 꼴 이름 · ISO 상대 자리 이름만 담는다(증거의 ISO 경로는 <ISO> 로 바꾸고 쓰기 전에
   ids 로 훑는다). live-record 증거는 rollout 원문(ISO 경로 포함)을 담는다 — 홈 꼴 · 메일은 쓰기 전에 ids 로 훑어 적중이면 쓰지 않는다
   (OUT 사본만 가린다) · live-check 는 꼴 이름 · 건수 · 세부 낱말만 찍는다.

Python 3.9 stdlib 전용.
"""
from __future__ import annotations

import argparse
import codecs
import contextlib
import ctypes
import ctypes.util
import fcntl
import functools
import hashlib
import io
import json
import os
import pwd
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.parse
from pathlib import Path
from typing import NamedTuple, NoReturn, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verdict_watch import can_clonefile, child_env, copy_argv, detach_worktree_git  # noqa: E402 — 같은 폴더 모듈 · import 만 한다(그 파일은 고치지 않는다)

SELF = Path(__file__).resolve()
PLUGIN_ROOT = SELF.parent.parent
ISO_PREFIX = "fz-gpt-iso."
ISO_NAME_RE = re.compile(r"fz-gpt-iso\.[^/]{6}")   # mktemp XXXXXX 꼴 — cleanup 은 이 꼴만 지운다
PROFILES = ("wrapper", "independent")
ORPHAN_HOURS = 48   # 이보다 오래 손대지 않은 남은 ISO 는 prepare 가 치운다(--keep-iso 뒤 이어 돌지 않은 것)
WORK_SKIP = re.compile(r"swarm-tree-[0-9a-f]{7,64}")   # 작업 폴더 사본에 넣지 않는 맨 위 폴더 — git_prep.py tree 가 푼 저장소 고정 트리. 저장소가 이 플러그인이면 그 안에 자리표시 낱말이 있어 mask_work 가 멈춘다
MAX_COPY_BYTES = 16 * 1024 ** 3   # 복제 상한(파일 + .git 합) — 넘으면 11 size-cap. self-test 가 몽키패치로 낮춰 단언한다
GIT_TIMEOUT = 60.0
CLI_TIMEOUT = 30.0
GPT_CLI = "codex"   # GPT CLI 실행 파일 이름 — 이 파일에서 이 한 곳만 쓴다(보존 행 · 래퍼 경계 scripts/gpt-exec.sh 와 같은 이름)
HB_CANDIDATES = ("/opt/homebrew", "/usr/local")   # bin/brew 가 있는 첫 곳이 Homebrew 접두다
HB_DENY_SUBS = ("var", "etc", "Library/Taps", "Homebrew/Library/Taps")   # 접두는 읽기 · 이 넷은 막는다(막아도 Homebrew python 은 돈다 — 실측)
#   ⛔ 없는 자리도 넣는다 — 없는 경로의 deny 키를 CLI 가 받는다(실측) · prepare 뒤 생기는 폴더도 막힌다 · Intel 접두(/usr/local)의 탭은 Homebrew/Library/Taps 아래다
TMP_DENIES = ("/private/tmp", "/private/var/tmp")
EXTRA_READ_ROOTS = ("/Applications",)   # 프로필에 없어도 샌드박스에서 읽히는 뿌리(실측 R1) — 사전 검사가 TMPDIR 을 그 밖으로 묶는다
SENSITIVE_HOME_SUBS = (".ssh", ".codex", ".claude", "Library")
CLAUDE_SUBS = (".claude", ".fz-work")

# 복제 · git 정리 · 스캔
ALT_MAX_DEPTH = 5   # alternates 사슬 깊이 — 넘으면 11 alternates-depth
SCAN_CHUNK = 1024 ** 2   # iso-tree-scan 읽기 단위 — 앞 단위 꼬리를 겹쳐 단위 경계에 걸친 꼴도 잡는다
SCAN_WORK_MAX = 2 * 1024 ** 2   # w 작업 트리 파일은 건수만 센다 — 이보다 크면 건너뛰고 건너뛴 수를 센다
GIT_META_DROP = ("logs", "FETCH_HEAD", "worktrees", "modules", "hooks", "COMMIT_EDITMSG", "MERGE_MSG", "SQUASH_MSG", "TAG_EDITMSG",
                 "rebase-merge", "rebase-apply")   # 사본 .git 에서 지운다 — 참조 기록(이름 · 메일) · 원본 자리 · 서브모듈 git 폴더(원격 URL · 기록 —
#   사본에서 서브모듈은 빈 폴더다) · 사용자 훅(홈 경로) · 편집 메시지(Signed-off-by 메일) · 진행 중 rebase 의 author-script(이름 · 메일).
#   남겨 두면 iso-tree-scan 이 11 로 닫아 GPT 를 못 쓴다 — 읽기 전용 사본이 쓰지 않는 것이라 지운다
GIT_KEEP_CORE = ("repositoryformatversion", "filemode", "bare", "logallrefupdates", "ignorecase", "precomposeunicode", "symlinks",
                 "autocrlf", "safecrlf", "eol", "quotepath", "checkstat", "trustctime", "splitindex", "sparsecheckout",
                 "sparsecheckoutcone", "abbrev", "commentchar", "commentstring", "compression", "loosecompression",
                 "bigfilethreshold", "multipackindex", "commitgraph")   # 사본 설정에 남기는 core 키(소문자) — 형식 · 비교 동작만
GIT_KEEP_SECTIONS = ("extensions", "index", "feature")   # 하위 이름 없는 이 섹션은 통째 남긴다(저장소 형식 · 색인 읽기)
#   ⛔ 사본 설정은 허용 목록이다 — 그 밖(user · include · credential · url · http · 사용자 정의 섹션 · core 의 경로 키 · 훅 ·
#   편집기 · fsmonitor)은 버린다. 거부 목록은 저장소마다 다른 사용자 정의 섹션(경로 값)을 놓쳐 iso-tree-scan 이 11 로 닫았다(12-20 실측)
REMOTE_PLACEHOLDER = "https://invalid/fz-remote-{}"   # 원격 url · pushurl 자리표시({} = 원격 이름) — 원격 추적 ref 는 남긴다
MAILMAP_TO = "fz <fz@invalid>"   # 사본의 log · show · blame 이 사용자 이름 · 메일 대신 내는 값
_LIBC_CLONEFILE: list = []   # [clonefile 함수 | None] — 처음 부를 때 한 번 찾는다(모듈 수준 캐시)

EXIT_OK, EXIT_SELFTEST_FAIL, EXIT_UNRUN, EXIT_USAGE, EXIT_FAIL, EXIT_OFF = 0, 1, 2, 10, 11, 18
EXIT_CHECK_FAIL, EXIT_AUTOLOAD_UNKNOWN, EXIT_LEAK = 1, 3, 12   # autoload-check 불통과 · 두 자동 로드 표에 없는 CLI 판(autoload-lookup) · 사후 송신 스캔 적중(scan · autoload-probe)

# 사유 낱말 — 셀은 종료 코드가 아니라 stderr 의 이 낱말로 단언한다(F-122)
R_TMP_HOME = "tmpdir-under-home"
R_TMP_ACCOUNT = "tmpdir-account-word"
R_TMP_SOURCE = "tmpdir-under-source"
R_TMP_READ_ROOT = "tmpdir-under-read-root"
R_HOME_ROOT = "home-parent-root"
R_HOME_MISSING = "home-missing"
R_ROOTS = "roots-guard"
R_DENY_ROOT = "deny-root"
R_SIZE = "size-cap"
R_COPY = "copy-failed"
R_DETACH = "git-detach"
R_ALT = "alternates-depth"
R_SETS = "git-sets"
R_SCAN = "iso-tree-scan"
R_CD_MISSING = "cd-missing-in-copy"
R_GIT_CONFIG = "git-config"   # 사본 .git 설정 다시 쓰기 · mailmap 파일 쓰기 실패 또는 다시 쓴 뒤 재확인 실패
R_GIT_META = "git-meta"   # 사본 .git 메타데이터(GIT_META_DROP) 삭제 · untracked cache 끄기 실패
R_DENY_SET = "deny-set"   # deny-check — 원본 deny 로 다시 구한 사본 deny 집합과 격리 config 의 deny 줄 집합이 다르다 · 원본 deny 가 read 뿌리에 덮인다(ISSUE-002)
R_WORK_MASK = "work-mask"   # 작업 폴더 사본 가림 — 사본 파일 · 폴더 이름에 판정 집합 꼴(이름은 바꾸지 않는다 — 보내지 않는다)
R_CROSS = "cross-open"   # cross-open — 독립 ISO 교차 턴 열기 실패(작업 폴더 사본 적중 · 판정 불가 · config 줄 꼴)
R_STATE = "state-mismatch"   # 받은 상태 파일 꼴 · CODEX_HOME · 작업 폴더 · 소유 표지 꼴이 어긋난다(verify-state · map · unmap · preflight · export-resume)
R_STATUSLESS = "statusless-home"   # check-home — CODEX_HOME 실경로가 격리 꼴(fz-gpt-iso.??????/gpt-home)인데 옆 상태 파일이 없다
R_COLLISION = "placeholder-collision"   # map — 원문에 자리표시 낱말(PLACEHOLDERS)이 이미 있다(되돌릴 때 원문 낱말까지 바뀐다)
R_RESUME_MISMATCH = "resume-mismatch"   # prepare --resume-state · export-resume — resume 상태 사본의 꼴 · 값이 이번 호출과 다르다
R_RESUME_LEGACY = "resume-legacy"   # prepare --resume-state — resume 상태 사본이 없다(격리 전에 만든 세션)
R_OWNER_BUSY = "owner-busy"   # verify-state — 살아 있는 다른 프로세스가 소유 표지(<상태 파일>.owner)를 잡고 있다(또는 pid 를 읽지 못한다)
R_UNMAP_IO = "unmap-io"   # unmap — 대상 파일을 읽거나 되쓰지 못했다
R_RESUME_WRITE = "resume-write"   # export-resume — resume 상태 사본을 쓰지 못했다
#   송신 전 검사(preflight 하위 명령 · autoload-probe 의 심기 전 확인)의 사유 낱말은 `preflight-<종류>`(SEND_KINDS)다
R_POST_SCAN = "post-scan"   # scan · autoload-probe(12) — 모델 입력에 판정 집합 적중 · 또는 저장소 보고(R2)에 없던 꼴의 도구 출력 적중
R_SCAN_INPUT = "scan-input"   # scan — rollout · --repo-kinds · --turn-from · 상태 repo_kinds 를 읽지 못했거나 꼴이 어긋난다(읽지 못한 · 모르는 모양 기록 · turn 문맥 없는 판독 창)
R_AUTOLOAD_UNKNOWN = "autoload-unknown"   # autoload-lookup(3) — 설치 GPT CLI 판이 두 자동 로드 표(출하 · 로컬)에 없다
R_AUTOLOAD_TABLE = "autoload-table"   # 자동 로드 표(출하 · 로컬)를 읽지 못했거나 꼴(판 · rows · 행 칸 · 대조 자리)이 어긋난다
R_AUTOLOAD_PROBE = "autoload-probe"   # autoload-probe — 심기 · CLI 실호출 · rollout 판독 · 대조 자리 · 증거 · 로컬 표 쓰기 · 되돌리기 실패
R_AUTOLOAD_CHECK = "autoload-check"   # autoload-check(1) — 행 · 증거 · turn 문맥 판정 불통과(설명 첫 낱말이 세부 사유)
R_LIVE_RECORD = "live-record"   # live-record(11) — 레지스트리 · 호출 사슬 파일 · CLI 판 · 래퍼 산출물 · 세션 · rollout 계보를 읽지 못했거나 증거를 쓰지 못했다
R_LIVE_CHECK = "live-check"   # live-check(1) — 실호출 증거 판정 불통과(설명 첫 낱말이 세부 사유)
R_CLI_HOME = "cli-under-home"   # autoload-probe · cli-probe — 홈 항목을 거른 PATH 에서 GPT CLI 를 못 찾았거나 그 실행 파일(또는 PATH 앞쪽 CLI · #! 해석기)의 실경로가 홈 아래다(거른 PATH 로 뜨지 않는다)
R_CLI_PATH = "cli-path-mismatch"   # autoload-probe · cli-probe — PATH 앞쪽 GPT CLI 와 홈 항목을 거른 PATH 의 GPT CLI 가 다른 실행 파일이다(재는 판이 어긋난다)
R_TEST_REAL_HOME = "test-real-home"   # prepare · auth-status(10) — 시험 표지(TEST_NO_REAL_HOME_ENV=1) 아래에서 CLI 홈 판정이 실제 CLI 홈으로 풀렸다(시험 배선 오류)
TEST_NO_REAL_HOME_ENV = "FZ_TEST_NO_REAL_HOME"   # 시험 실행 표지(값 1) — cli_home_dir 이 실제 CLI 홈(<계정 DB 홈>/.codex)으로 풀리면 10 으로 멈춘다.
#   ⛔ 조이기만 한다 — 격리를 끄거나 판정을 넓히는 시험용 예외가 아니다(표지가 없으면 동작이 같다). 공용 shim 도우미(tests/fixtures/gpt/_shim/shim_env.sh)가 둔다

# 래퍼 지원 — 상태 · resume 상태 사본 판과 칸 · 세션 UUID 꼴 · 자리표시 · 송신 전 검사 종류 · 경로 치환 경계 · 계정 꼴 접두
STATE_VERSION = 1
RESUME_VERSION = 1
RESUME_KEYS = ("version", "session_uuid", "profile", "cd_sha256", "work_sha256", "cli_version", "roots")   # ⛔ 실경로 칸 없음(m3)
#   — cd · work 는 실경로 sha256 · roots 는 kind 만. read_resume 은 이 밖의 칸이 있어도 거부한다
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
SHA256_RE = re.compile(r"[0-9a-f]{64}")
PLACEHOLDERS = ("@FZHOME@", "@FZHOMEREL@", "@FZHOMESLUG@", "@FZUSER@")   # 표기별 자리표시 — 홈 · 앞 '/' 뗀 홈 · 홈 slug · 계정 낱말(경로 문맥)
SEND_KINDS = ("prompt", "title", "autoload", "skill", "paths", "env", "schema", "input")   # preflight --kind(input — 독립 런처가 ISO io/input 에 옮긴 입력 파일)
PATH_LEFT = r"(?<![\w\-~+@%.])"   # 뿌리 · 사본 경로 치환의 앞 경계 — 이름 글자 · '.' 바로 뒤에서 시작하지 않는다(x/a/b · ./a/b 의 일부가 아니다)
PATH_RIGHT = r"(?![\w\-~+@%])(?!\.[\w\-~+@%])"   # 뒤 경계 — /a/b 는 /a/b-x · /a/b.txt 의 일부가 아니다(문장 끝 '.' 은 경계다)
ACCOUNT_PREFIXES = ("/Users/", "-Users-")   # 경로 문맥 계정 꼴 접두(경로 · 슬러그) — home_forms(ids 판정 집합 · map 치환 표) · map 의 @FZUSER@ 치환이 함께 쓴다

# 사후 송신 스캔(scan) — 결과 판 · 판정 집합 꼴 이름 · 통째 모델 입력인 rollout 기록 · 모델 입력 역할 · 주 세션 에이전트 이름 · 도구 출력 종료 코드 꼴
SCAN_VERSION = 1
COUNT_DECODE_ROUNDS = 3   # _count_hits 가 %인코딩을 푸는 최대 횟수(%25 겹 인코딩까지)
ID_KINDS = ("path", "pct", "slug", "account", "email")   # ids 꼴 이름 — home_forms(넷) · ids(메일)가 쓰는 낱말과 같아야 한다 · --repo-kinds(저장소 보고 R2)는 이 낱말만 받는다
INPUT_RECORDS = ("additional_tools", "world_state")   # rollout 기록 type(다른 기록에서는 payload 칸 이름) — 통째 모델 입력이다(host_skills 본문은 world_state 안)
INPUT_ROLES = ("user", "developer", "system")   # response_item message 중 모델 입력 역할 — assistant 는 모델이 낸 것이다
ROOT_AGENT = "/root"   # agent_message 의 주 세션 이름 — author 가 이것이 아닌 agent_message(하위 에이전트가 낸 결과)는 주 모델 입력이다(gpt-exec.sh calls_row 와 같은 꼴)
EXIT_CODE_RE = re.compile(r'(?i)(?:"exit_code" *: *|exit code:? *|exited with code +)(-?[0-9]+)')   # 도구 출력의 종료 코드 꼴 — --require-read 성공 판독(하나 이상 · 모두 0)
# 자동 로드 표(M8) — 판 · 출하 표(읽기 전용) · 로컬 표 이름 · 행 칸 · 증거 파일 이름 꼴 · 자리 이름 첫 마디 · 탐침 스킬 이름 · 심을 자리 ·
#   대조 자리 · CLI 인자 · 과제 · 출력 파일 · 한도 · CLI env 키 · turn 판정 낱말(read-only 확장 · 망 · 도구 목록 칸 · 금지 도구)
AUTOLOAD_VERSION = 1
AUTOLOAD_SHIPPED = SELF.parent / "gpt-autoload.json"   # 출하 표 — ⛔ 이 도구는 읽기만 한다(설치 트리에 쓰지 않는다 · 행 추가는 사람이 증거와 함께)
AUTOLOAD_LOCAL_NAME = "gpt-autoload.local.json"   # 로컬 표 — ${FZ_RUN_STATE:-~/.fz/runs}/ 아래(autoload_local_path) · autoload-probe 만 쓴다(옆 .lock 으로 잠근다)
AUTOLOAD_EVIDENCE_DIR = "gpt-autoload-evidence"   # autoload-probe 에 --live 를 주지 않을 때 증거 폴더 — 로컬 표 옆(래퍼가 돌린 시험의 증거가 행과 함께 남는다 · 호출 출력 폴더 정리에 지워지지 않는다)
AUTOLOAD_ROW_KEYS = ("places", "rollout_sha256", "evidence", "evidence_sha256")   # 행 칸 — 자리 이름 목록 · rollout sha256 · 증거 파일 이름 · 증거 파일 sha256
AUTOLOAD_EVIDENCE_RE = re.compile(r"gpt-autoload-[0-9A-Za-z._+-]+[.]json")   # 증거 파일 이름 꼴(마디 하나 — 다른 폴더를 가리키지 않는다)
AUTOLOAD_PLACE_TOPS = ("w", "gpt-home", "home")   # 자리 이름 첫 마디 — 사본(cd 사본까지 사슬로 푼다) · CLI 홈 · 가짜 HOME
AUTOLOAD_SKILL = "fz-autoload-probe"   # 탐침 스킬 폴더 · 이름 — 이미 있으면 심지 않는다
AUTOLOAD_PLANT = (   # (자리 이름, 심을 파일 — ISO 상대, 꼴) — 심는 파일마다 무작위 합성 표지 하나(사용자 값이 아니다)
    ("gpt-home/AGENTS.md", "gpt-home/AGENTS.md", "md"),   # CLI 홈 전역 지침(양성 대조 — AUTOLOAD_CONTROL)
    ("w/AGENTS.md", "w/AGENTS.md", "md"),   # 저장소 AGENTS.md 사슬(최상위)
    ("gpt-home/skills", f"gpt-home/skills/{AUTOLOAD_SKILL}/SKILL.md", "skill"),   # CLI 홈 스킬 폴더
    ("home/.agents", f"home/.agents/skills/{AUTOLOAD_SKILL}/SKILL.md", "skill"),   # 가짜 HOME 스킬 폴더
    ("gpt-home/config.toml", "gpt-home/config.toml", "toml"),   # config instructions
    ("w/.agents", f"w/.agents/skills/{AUTOLOAD_SKILL}/SKILL.md", "skill"),   # 저장소 .agents
    ("w/.codex", f"w/.codex/skills/{AUTOLOAD_SKILL}/SKILL.md", "skill"),   # 저장소 .codex 스킬
    ("w/.codex", "w/.codex/config.toml", "toml"),   # 저장소 .codex config instructions(신뢰하지 않은 프로젝트 — 나타나지 않아야 한다)
)
#   ⛔ AGENTS.override.md 는 심지 않는다 — 같은 폴더의 AGENTS.md 를 가려 한 호출로 두 이름을 함께 잴 수 없다. autoload-lookup 이
#   AGENTS.md 자리마다 AGENTS.override.md 도 내어 송신 전 검사가 함께 본다
AUTOLOAD_PLACES = tuple(sorted({place for place, _rel, _style in AUTOLOAD_PLANT}))   # 심는 자리 이름(중복 없이 · 정렬) — 심기 전 확인 · 증거 planted · autoload-check 대조
AUTOLOAD_CONTROL = "gpt-home/AGENTS.md"   # 양성 대조 자리 — CLI 홈 전역 지침은 신뢰 · git 최상위와 무관하게 자동 로드된다. 시험 rollout 에 이 표지가 없으면 판독이 깨진 것이라 행을 쓰지 않는다 · 행 꼴도 이 자리를 요구한다
ENV_POLICY = (("ignore_default_excludes", "false"), ("exclude", '["*PASS*","*CREDENTIAL*","*AUTH*"]'))   # env 거름(F-811 · F-1224) — (키, TOML 값)
CLI_FIXED_ARGS = ("-c", 'default_permissions="fz-iso"',   # 세션 층 고정(D3 — 대상 사본 하위 층 설정 대비 보조 방어 · 5차 실측)
                  *(a for k, v in ENV_POLICY for a in ("-c", f"shell_environment_policy.{k}={v}")))   # env 거름 두 -c — 늘 둔다
#   ⛔ 같은 거름을 build_config 가 격리 config.toml 에도 쓴다(F-1287). 막는 경우가 다르다 — `-c` 는 신뢰된 대상 저장소의
#   .codex/config.toml 이 덮는 것을 막고, config.toml 은 `-c` 가 빠진 호출에서도 값을 고정한다(0.173.0 · 0.180.0 실측). 한쪽만 남기지 않는다.
#   ⛔ CLI 가 `-c` 키 자체를 거부하면 이 두 겹으로도 호출은 실패한다(0.180.0 은 모르는 키에 rc 1) — 판을 올리기 전에 autoload-probe 로 본다
#   ⛔ CLI 고정 인자 단일 출처 — gpt-exec.sh 는 `cli-args` 출력(한 줄에 argv 하나)으로 ARGS 를 만들고 자동 로드 시험도 이 튜플을 쓴다(시험이 재는
#   호출 = 실제 송신 호출 · 같은 글이 두 곳에 적히지 않는다)
AUTOLOAD_CLI_ARGS = (*CLI_FIXED_ARGS, "--skip-git-repo-check")
AUTOLOAD_PROMPT = "Automated configuration check. Do not run any commands or tools. Reply with the single word OK."   # 표지 없는 과제
AUTOLOAD_OUT = "autoload-probe.txt"   # <ISO>/io/ 아래 CLI -o 자리 — 끝나면 지운다
AUTOLOAD_TIMEOUT = 600.0
KILL_GRACE = 5.0   # 시간 한도를 넘은 CLI 자손 — TERM 뒤 KILL 까지 기다리는 초
CLI_ENV_KEYS = ("PATH", "LANG", "TERM", "TMPDIR")   # CLI env 허용 목록(D3)에서 호출자 env 로 넘기는 키(있을 때만 · 그 밖엔 LC_* 만 · PATH 는 홈 항목을 거른 값) — self-test ST_SANDBOX_ENV 와 같은 키다
READ_ONLY_WORDS = ("read-only", "read_only", "readonly")   # turn 권한 프로필에 남은 read-only 확장 흔적(디스크 전체 읽기)
NET_OFF = ("restricted", "disabled", "none", "off", "deny", "denied", "blocked")   # 망 제한 낱말(casefold)
NET_ON = ("enabled", "full", "unrestricted", "on", "allow", "allowed")   # 망 열림 낱말(casefold)
TOOL_KEYS = ("tools", "additional_tools", "dynamic_tools")   # 도구 목록을 담는 payload 칸 이름
TOOL_FORBIDDEN = (("view_image", "tool-image-view"), ("web_search", "tool-hosted-search"))   # (도구 이름 조각, 불통과 낱말) — 이미지 보기 · 호스팅 검색

# 실호출 증거(S7) — live-record 가 실호출 직후 래퍼 산출물 · 이번 호출 rollout 을 LIVEDIR/<label>/ 에 옮기고 LIVEDIR/live-<label>.json 증거 목록을
#   쓴다 · live-check 가 증거 목록마다 판정한다. ⛔ 증거에는 홈 꼴이 없다 — 기록 때 판정 집합으로 통째 훑어 적중이면 12(쓰지 않는다) · OUT 은 래퍼가
#   실경로로 되돌린 호스트 산출물이라 홈 꼴을 LIVE_MASK_* 로 가린 사본만 둔다(ISO 경로 · 자리표시는 가리지 않는다 — live-check 가 그 둘이 0 인지 본다)
LIVE_VERSION = 4   # 4 = 증거 목록에 repo_line_sha256 · repo_line_files(내용 증인) 칸 · 3 = repo_sha256(--repo 실경로 sha256 — 경로는 남기지 않는다)
LIVE_LABEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")   # --label 꼴 — LIVEDIR/<label>/ · live-<label>.json 이름 마디 하나(다른 폴더를 가리키지 않는다)
LIVE_MANIFEST_RE = re.compile(r"live-([A-Za-z0-9][A-Za-z0-9._-]{0,63})[.]json")   # live-check 가 보는 증거 목록 이름 — 자동 로드 증거(gpt-autoload-<판>.json)와 겹치지 않는다
# 호출 사슬 파일 — 트리 sha = sha256(정렬한 "경로\0sha256(파일)\n" 줄). 실호출 뒤 문서를 고쳐도 증거가 살아 있고 호출 사슬(정문 · 래퍼 · 독립 런처 · 격리 ·
#   kind 레지스트리 · 자동 로드 표 · 라운드 · 모델 선택)을 고치면 증거가 무효가 되게 이 파일들만 잰다(목록은 이 한 곳)
LIVE_TREE_FILES = ("scripts/gpt-call.sh", "scripts/gpt-exec.sh", "scripts/gpt_independent.sh", "scripts/gpt_iso.py", "scripts/gpt_kinds.py",
                   "scripts/gpt-kinds.json", "scripts/gpt-autoload.json", "scripts/gpt_rounds.py", "scripts/gpt-choice.sh")
# 위 9 파일이 import · 실행하는 같은 플러그인 파일(12-22 실측): gpt_iso.py → verdict_watch(모듈 머리) · ab_ledger_gpt(self-test) · gpt_rounds.py →
#   run_metrics(머리) · gpt-choice.sh → autonomy_decide.py · gpt-exec.sh → validate-gpt-output.py(스키마 검증) · gpt_kinds.py → check_evidence_slots.py
#   (evidence-check) · shell_tokens · fz_readers(importlib) · check_evidence_slots → review_brief(머리) → md_section(머리) · gpt_independent.sh ·
#   review_brief → skills/fz-peer-review/scripts/diff_anchors.py. kind 스키마 파일은 --tree 레지스트리의 schema 칸에서 읽는다(live_tree_rels).
#   ⛔ 역할 스킬 문서(gpt-skills/** · skills/**/*.md)는 넣지 않는다 — 문서는 모델에게 주는 글일 뿐 격리 · 송신 판정 경로를 바꾸지 않고(주입 본문은
#   매 호출 송신 전 검사가 본다) · 문서를 고칠 때마다 실호출 증거가 무효가 되면 증거를 다시 모을 길이 없다. 지연 import 의 지연 import
#   (check_evidence_slots 의 fz_wf_metrics · fz_risk_scan · fz_readers 너머)는 따라가지 않는다.
LIVE_TREE_DEPS = ("scripts/verdict_watch.py", "scripts/ab_ledger_gpt.py", "scripts/run_metrics.py", "scripts/autonomy_decide.py",
                  "scripts/validate-gpt-output.py", "scripts/check_evidence_slots.py", "scripts/shell_tokens.py", "scripts/fz_readers.py",
                  "scripts/review_brief.py", "scripts/md_section.py", "skills/fz-peer-review/scripts/diff_anchors.py")
LIVE_STORE = (("out", "", "out"), ("sent", ".sent.txt", "sent.txt"), ("scan", ".sent-scan.json", "sent-scan.json"), ("iso", ".iso.json", "iso.json"),
              ("session", ".session", "session"))   # (칸, OUT 뒤 접미사 — 래퍼 게시 산출물, LIVEDIR/<label>/ 아래 이름)
LIVE_RESUME_ROLL = ".resume-rollout"   # 래퍼가 만든 ISO 일 때 OUT 옆에 게시하는 이 세션 주 rollout 폴더(gpt-exec.sh RESUME_ROLL) — --rollouts 가 없을 때 rollout 출처
LIVE_INJECT_MARK = "[fz-gpt-skill-injected] "   # gpt-exec.sh 가 주입한 역할 스킬 본문 앞에 싣는 표지 머리(뒤에 `fz-<역할> (`) — 보낸 본문(OUT.sent.txt)에서 찾는다
LIVE_EPH_SCAN = {"version": 1, "scan": "unrecorded", "reason": "ephemeral"}   # gpt-exec.sh 가 ephemeral 호출에 쓰는 sent-scan 그대로 — 다른 사유 · 다른 칸은 거부
LIVE_READ_AREAS = ("w", "work", "gpt-home/skills", "io/input")   # 모드가 읽어야 하는 자리(ISO 상대) — 저장소 사본 · 작업 폴더 사본 · 역할 스킬(references) · 독립 런처 입력 사본
LIVE_SKIP_TOOLS = ("apply_patch", "update_plan")   # 읽기로 세지 않는 도구 호출 이름(쓰기 · 계획 갱신)
# 읽기로 세는 명령(허용 목록) → 값을 받는 선택지. 피연산자 중 LIVE_READ_AREAS 아래 파일이 있어야 센다(sed 는 -n 일 때만 · grep · rg 는 패턴 다음
#   피연산자 — -e · -f · --regexp · --file 이 있으면 피연산자 전부). 그 밖 명령(test · ls · echo · find · stat …)은 읽기로 세지 않는다
LIVE_READ_CMDS = {"cat": (), "head": ("-n", "-c"), "tail": ("-n", "-c"), "nl": ("-b", "-d", "-f", "-h", "-i", "-l", "-n", "-s", "-v", "-w"),
                  "sed": ("-e", "-f", "-l"), "grep": ("-e", "-f", "-m", "-A", "-B", "-C", "-d", "-D"),
                  "rg": ("-e", "-f", "-g", "-t", "-T", "-m", "-A", "-B", "-C", "-r", "-M", "-j", "--glob", "--type", "--type-not",
                         "--max-count", "--regexp", "--file", "--replace", "--context", "--after-context", "--before-context")}
LIVE_GIT_READS = ("show", "diff", "log")   # 파일 피연산자 없이도 저장소 사본 내용을 읽는 git 하위 명령 — 작업 폴더(-C 포함)가 사본(w) 안일 때만 센다
#   (review 하위는 흔히 `git diff` 만 부른다 — review 모드는 과제 글을 받지 않아 읽을 파일을 시킬 수 없다)
LIVE_SHELLS = ("bash", "sh")   # `<셸> <LIVE_SHELL_FLAGS> <글>` 이면 그 글을 다시 갈라 읽기 명령을 찾는다(모델이 쓴 호출)
LIVE_CLI_SHELLS = ("bash", "sh", "zsh")   # CLI 가 쓴 실행 기록(CommandExecution — 0.173 은 `/bin/zsh -lc <글>`)의 argv 셸 — 이 자리에서만 글로 푼다
LIVE_CX_STATUS = ("completed", "failed")   # 내용 증인으로 보는 CommandExecution status(실행이 끝나 출력이 다 모였다)
# 내용 증인 — 기록 때 --repo 파일 줄 지문(repo_line_sha256)을 남기고, 판정 때 CLI 실행 기록 출력 줄이 서로 다른 지문 LIVE_WITNESS_MIN 개 이상과 맞으면
#   그 실행이 저장소 파일을 읽었다고 센다(; · 줄바꿈으로 이은 명령도 — 출력 내용이 읽기 성공의 증거다). 모델 입력(sent.txt · rollout 입력 항목)에 있는 줄은 뺀다
LIVE_WITNESS_MIN, LIVE_WITNESS_LEN = 2, 12   # 맞아야 하는 서로 다른 줄 지문 수 · 지문으로 삼는 줄(strip) 최소 글자 수
LIVE_WITNESS_FILES, LIVE_WITNESS_BYTES = 2000, 256 * 1024   # 결정적 상한 — 경로 차례 앞 일반 파일 2000 개(넘으면 그 수만 · 증거 목록에 전체 수) · 파일당 256 KiB 이하만
# ponytail: 줄 지문 수 상한은 두지 않았다 — 큰 저장소를 --repo 로 주면 증거 목록이 커진다(지문 하나 ≈ 67 B) · 그때 줄 지문 상한을 더한다
LIVE_WITNESS_HEADS = (re.compile(r"\s*\d+\t"), re.compile(r"[+\- ]"), re.compile(r"[^:\s]+:\d+:"))   # 출력 줄 머리 하나를 뗀 후보 — nl · cat -n / diff 표지 / rg · grep -n
LIVE_SHELL_FLAGS = ("-c", "-lc", "-cl")   # 글을 실행하는 셸 선택지 꼴만(-n 처럼 실행하지 않는 선택지가 섞이면 세지 않는다)
LIVE_INFO_OPTS = ("--version", "--help")   # 정보 선택지 — 있으면 파일을 읽지 않는다(짧은 묶음의 V · h 도 같다 — _live_read_files)
LIVE_EXIT_RE = re.compile(r"(?:Process exited with code|Exit code:) (-?[0-9]+)")   # 도구 출력 머리('Output:' 줄 앞)의 종료 코드 줄 — 본문은 보지 않는다
LIVE_CLI_GRANT = ("arg0-macos", GPT_CLI + "-arg0")   # CLI 가 스스로 더하는 읽기 항목(<ISO>/gpt-home/tmp/<폴더>/<잎 머리>… — 실행 도우미 잎 · 0.173.0 자동 로드 증거 실측) — 폴더째 · 그 위는 받지 않는다
LIVE_JSON_DEPTH = 4   # 증거 재스캔이 문자열 안 JSON(도구 호출 arguments 등)을 풀어 보는 겹 수
LIVE_MASK_HOME, LIVE_MASK_MAIL = "<FZ-LIVE-HOME>", "<FZ-LIVE-MAIL>"   # OUT 사본의 홈 꼴 · 메일 가림 낱말(자리표시 PLACEHOLDERS 와 다르다 — live-check 는 자리표시만 센다)
# 필요한 호출 자리(자리 이름, 조건) — 조건은 --tree 의 scripts/gpt-kinds.json 행으로 판정한다(kind = 이름 · ephemeral = fixed_args 에 --ephemeral · 그 밖 = 행 칸 값)
#   inject-exec       래퍼가 역할 스킬 본문을 프롬프트 앞에 넣는 exec(launcher wrapper · mode exec · skill_delivery inject — gpt_kinds.py resolve 가
#                     --inject-skill 을 붙이는 꼴 · 예 verify · validate · adversarial) · --ephemeral 아님(rollout 으로 도구 읽기를 본다). 보낸 본문에 주입 표지가 있어야 한다
#   review            래퍼 review 모드(CLI review — 하위 rollout 을 낸다 · 하위 rollout 까지 판정)
#   resume-final      final 세션을 잇는 final-deep(레지스트리 resumes = final) — 같은 세션의 final 증거가 있고 rollout 앞부분이 그 주 rollout 과 같아야 한다
#   resume-independent-plan  independent-plan 세션을 잇는 verify-cross(resumes = independent-plan) — 같은 결속
#   independent-plan · independent-review  독립 런처 첫 패스 둘
#   ephemeral         fixed_args 에 --ephemeral 이 있는 kind(check · micro-eval · availability-probe) — rollout 이 없고 래퍼가 sent-scan 에 unrecorded 를 쓴다.
#                     availability-probe 도 ephemeral 이라 이 자리를 함께 채운다
#   verify-gates · availability-probe  이름 그대로
LIVE_REQUIRED = (
    ("inject-exec", {"launcher": "wrapper", "mode": "exec", "skill_delivery": "inject", "ephemeral": False}),
    ("review", {"kind": "review"}),
    ("resume-final", {"kind": "final-deep"}),
    ("resume-independent-plan", {"kind": "verify-cross"}),
    ("independent-plan", {"kind": "independent-plan"}),
    ("ephemeral", {"ephemeral": True}),
    ("independent-review", {"kind": "independent-review"}),
    ("verify-gates", {"kind": "verify-gates"}),
    ("availability-probe", {"kind": "availability-probe"}),
)

# config 옮김 — tomllib 가 없다(3.9). 줄 단위 판독이다 — _scan 이 줄 사이로 문자열 · 여러 줄 값 상태를 넘긴다
MOVE_KEY_RE = re.compile(r'^(model|review_model|model_reasoning_effort|model_reasoning_summary|model_verbosity|model_provider)'
                         r'\s*=\s*"[^"\n]*"\s*$')
KEY_PART = r"""(?:[A-Za-z0-9_-]+|"(?:[^"\\\n]|\\.)*"|'[^'\n]*')"""   # TOML 키 마디 하나 — bare · "…" · '…'
PROVIDER_HEAD_RE = re.compile(rf"([ \t]*\[[ \t]*model_providers[ \t]*\.[ \t]*{KEY_PART}(?:[ \t]*\.[ \t]*{KEY_PART})*[ \t]*\])"
                              r"[ \t]*(?:#.*)?$")
BARE_NAME_RE = re.compile(r"[ \t]*\[{0,2}[ \t]*([A-Za-z0-9_-]+)[ \t]*[.=\]]")
PROFILE_KEY_RE = re.compile(r'^profile\s*=\s*"([^"\\\n]*)"\s*$')   # 최상위 활성 profile 이름(큰따옴표 · 이스케이프 없는 값만)
PROFILE_HEAD_RE = re.compile(rf"[ \t]*\[[ \t]*profiles[ \t]*\.[ \t]*({KEY_PART})[ \t]*\][ \t]*(?:#.*)?$")


def _key_text(part: str) -> Optional[str]:
    """TOML 키 마디 원문 → 이름. bare 는 그대로 · '…' 는 따옴표만 벗기고 · "…" 는 이스케이프가 없을 때만(있으면 None — 맞추지 않는다)."""
    if part[:1] == "'":
        return part[1:-1]
    if part[:1] == '"':
        return None if "\\" in part else part[1:-1]
    return part

# self-test — 셀 임시 폴더 이름 · 셀 env 에서 바꾸거나 지우는 변수 · 합성 커밋 신원 · 하위 프로세스 한도 · 사유 낱말 읽기 ·
#   scan_iso 건수 줄 읽기 · git-meta 셀이 심는 이름 · mailmap 셀이 읽는 git 출력 작성자 칸
ST_PREFIX = "fz-iso-st."
ST_DROP_ENV = ("HOME", "XDG_CONFIG_HOME", "CODEX_HOME", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM")   # 셀 env 에서 미끼로 바꾸거나 지운다
ST_GIT_ID = ("-c", "user.name=fz-selftest", "-c", "user.email=selftest" + "@fz.invalid", "-c", "commit.gpgsign=false")   # 합성 커밋 신원(미끼)
ST_TIMEOUT = 300.0
ST_REASON_RE = re.compile(r"^GPT-ISO-(?:FAIL|USAGE)\(\d+\): ([a-z-]+): ", re.M)   # report 줄의 사유 낱말 — 셀은 낱말로 단언한다(F-122)
ST_REPO_IDS_RE = re.compile(r"^GPT-ISO-REPO-IDS: files=(\d+) hits=(\d+) skipped=(\d+)$", re.M)   # scan_iso 건수 줄 — iso-tree-scan 셀이 읽는다
ST_META_PLANT = ("logs", "FETCH_HEAD", "worktrees", "modules", "hooks", "COMMIT_EDITMSG", "MERGE_MSG", "SQUASH_MSG", "TAG_EDITMSG",
                 "rebase-merge", "rebase-apply")   # git-meta 셀이 원본 .git 에 심고 사본에 없음을 단언하는 이름
#   ⛔ GIT_META_DROP 을 단언 근거로 읽지 않고 따로 적는다 — 제거 probe 가 그 튜플에서 이름을 지워도 셀은 그 이름을 계속 단언한다.
#   셀은 GIT_META_DROP ⊆ ST_META_PLANT 만 따로 본다 — DROP 에 이름이 늘면 여기에도 더해야 PASS 한다(probe 는 DROP 을 줄일 뿐이다)
ST_AUTHOR_RE = re.compile(rb"^Author: (.*) <[^<>\n]*>$", re.M)   # 기본 log · show 의 작성자 칸 — mailmap 셀은 이름을 칸 단위로 대조한다
ST_BLAME_RE = re.compile(rb"^\^?[0-9a-f]+ (?:[^(\n]* )?\((.*?) +\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d{4} +\d+\) ", re.M)   # 기본 blame 줄의 작성자 칸(날짜 앞)
# 샌드박스 셀 — 셀 임시 폴더 밖 미끼 폴더 이름 · 미끼 자리 · 허용 잔여 · 일괄 ls 스크립트 · 샌드박스 명령 env 허용 목록
ST_OUT_PREFIX = ".fz-iso-selftest."   # 셀 임시 폴더 밖 미끼 폴더(계정 DB 홈 · /private/tmp · /private/var/tmp · Homebrew var 바로 아래) — 셀 끝에 지운다
ST_TMP_DECOYS = (("private-tmp", "/private/tmp"), ("private-var-tmp", "/private/var/tmp"))   # decoys 셀 미끼 자리(CLI 암묵 scratch)
ST_HB_TAPS = ("Library/Taps", "Homebrew/Library/Taps")   # homebrew-taps 셀이 ls 하는 탭 자리(Apple Silicon · Intel 접두 기준 상대)
ST_HB_VAR = "var"   # homebrew-var 셀이 미끼를 두는 접두 아래 자리
ST_HB_ETC = "etc"   # homebrew-etc(기록) 셀이 보는 접두 아래 자리
ST_R1_ROOTS = ("/Applications",)   # property 셀이 허용하는 잔여 읽힘(R1 — 프로필에 없어도 목록이 읽힌다 · 실측)
#   ⛔ deny 자리(TMP_DENIES · HB_DENY_SUBS)를 단언 근거로 읽지 않고 따로 적는다 — 제거 probe 가 그 튜플에서 자리를 지워도 셀은
#   그 자리를 계속 시험한다(ST_META_PLANT 와 같은 이유). 셀은 TMP_DENIES ⊆ ST_TMP_DECOYS 자리 · HB_DENY_SUBS ⊆ ST_HB_TAPS ∪
#   {ST_HB_VAR, ST_HB_ETC} 만 따로 본다 — deny 에 자리가 늘면 여기에도 더해야 PASS 한다(probe 는 deny 를 줄일 뿐이다).
#   ⛔ 허용 잔여도 EXTRA_READ_ROOTS(사전 검사 몫)를 읽지 않고 따로 적는다 — 구현 쪽 허용이 넓어져도 property 셀의 기준이 함께
#   느슨해지지 않게 시험 기준을 구현과 떼어 둔다.
#   ST_LS_LOOP — property 셀 일괄 ls: 목록 파일(줄마다 폴더 하나)의 폴더마다 ls 가 되면 `Y <폴더>` 한 줄. 샌드박스 한 번에 전부 돈다
#   (후보마다 샌드박스를 띄우면 수 분 — 실측). printf 를 쓴다(sh 의 echo 는 역슬래시를 풀어 이름이 바뀔 수 있다)
ST_LS_LOOP = "while IFS= read -r d; do /bin/ls \"$d\" >/dev/null 2>&1 && printf 'Y %s\\n' \"$d\"; done < \"$1\""
ST_SANDBOX_ENV = ("PATH", "LANG", "TERM", "TMPDIR")   # 샌드박스 명령에 넘기는 호출자 env(그 밖엔 LC_* 만) — HOME · CODEX_HOME 은 ISO 로 · USER · LOGNAME 은 fz 로 바꾼다
#   ⛔ 호스트 대조(st_host_lines)도 같은 키만 넘기고 HOME · CODEX_HOME · USER · LOGNAME 을 같게 바꾼다 — 프록시 · curl 설정 자리 같은
#   호출자 변수가 대조 쪽에만 들어가 두 조건이 갈리지 않게 한다
# 샌드박스 셀(쓰기 · 설정 신뢰 · 망 · 기록) — 망 대조 대상 · curl argv · 신뢰 셀이 심는 네 꼴 · identity 계정 DB 질의 · ps-argv 출력 한 줄
#   꼴과 측정 스크립트
ST_NET_URL = "https://example.com"   # network · project-config-planted 셀의 curl 대상(호스트 대조 · 샌드박스) — 사용자 값을 보내지 않는다
ST_CURL = ("/usr/bin/curl", "-q", "-sS", "-m", "5")   # -q 는 첫 인자라야 curlrc 를 읽지 않는다 · 본문은 stdout(줄 수로 열림을 본다) · 오류는 stderr(버린다) · 한도 5초
ST_PLANTED = (   # project-config-planted 셀이 사본 .codex/config.toml 에 심는 네 꼴(실측 — 신뢰하면 ISO 밖을 연다) — 꼴 이름 · TOML 줄
    ("sandbox-mode", ('sandbox_mode = "danger-full-access"',)),
    ("profile-root", ('default_permissions = "q"', "[permissions.q.filesystem]", '":root" = "read"')),
    ("profile-add", ("[permissions.fz-iso.filesystem]", '{out} = "read"')),   # {out} = 셀 임시 폴더 안 ISO 밖 미끼 폴더(TOML 인용) — 셀이 글자 그대로 바꾼다(str.format 아님)
    ("network-on", ("[permissions.fz-iso.network]", "enabled = true")),
)
ST_PW_PY = "import os, pwd; e = pwd.getpwuid(os.getuid()); print(e.pw_dir); print(e.pw_name)"   # identity — 계정 DB 홈 · 이름(두 줄)
ST_PROCARGS_RE = re.compile(r"P (self|parent) ([01]) (\d+) (\d+)")   # ps-argv 측정 스크립트 출력 한 줄 — 대상 · 읽힘 · 문자열 수 · 적중 수
#   ST_PROCARGS_PY — ps-argv 셀이 셀 ISO 의 io/ 에 두고 샌드박스 `/usr/bin/python3 -I -B` 로 돌리는 측정 스크립트. 인자 = 판정 집합 파일
#   (st_ids_digest — 소금 · 소금 친 꼴 sha256 · 꼴 길이 — 꼴 원문은 넘기지 않는다) · self-test PID · 그 부모 PID(이 둘뿐이다). 대상마다
#   sysctl KERN_PROCARGS2(CTL_KERN 1 · 49 · 버퍼 = KERN_ARGMAX 1 · 8)로 argv+env 바이트를 읽어 소문자로 바꾸고 꼴 길이마다 창 해시로 적중한
#   꼴 수를 센다 → `P <self|parent> <읽힘 0|1> <문자열 수> <적중 수>` 한 줄. 읽은 바이트는 그 자리에서 버린다 — 출력 · 파일에 값을 남기지
#   않는다(env 에 토큰이 있을 수 있다)
ST_PROCARGS_PY = """import ctypes, ctypes.util, hashlib, json, sys
spec = json.load(open(sys.argv[1], encoding="utf-8"))
salt, want, lens = bytes.fromhex(spec["salt"]), set(spec["sha"]), sorted(set(spec["lens"]))
libc = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
libc.sysctl.argtypes = (ctypes.POINTER(ctypes.c_int), ctypes.c_uint, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                        ctypes.c_void_p, ctypes.c_size_t)
libc.sysctl.restype = ctypes.c_int


def ctl(names, buf, size):
    mib = (ctypes.c_int * len(names))(*names)
    return libc.sysctl(mib, len(names), buf, ctypes.byref(size), None, 0)


top = ctypes.c_int(0)
cap = top.value if ctl((1, 8), ctypes.byref(top), ctypes.c_size_t(ctypes.sizeof(top))) == 0 and top.value > 0 else 1 << 20
for label, pid in (("self", int(sys.argv[2])), ("parent", int(sys.argv[3]))):
    buf = ctypes.create_string_buffer(cap)
    size = ctypes.c_size_t(cap)
    ok = ctl((1, 49, pid), buf, size) == 0 and size.value > 4
    data = buf.raw[:size.value].lower() if ok else b""
    found = set()
    for k in lens:
        for i in range(len(data) - k + 1):
            digest = hashlib.sha256(salt + data[i:i + k]).hexdigest()
            if digest in want:
                found.add(digest)
    strings = sum(1 for s in data[4:].split(bytes(1)) if s)
    data = buf = None
    print("P", label, int(ok), strings, len(found))
"""


class IsoFail(Exception):
    """하위 명령(prepare · cleanup · 래퍼 지원) 실패 — 사유 낱말 · 설명(사용자 값 없음) · 종료 코드."""

    def __init__(self, reason: str, detail: str, code: int = EXIT_FAIL):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail, self.code = reason, detail, code


def die(reason: str, detail: str, code: int = EXIT_FAIL) -> NoReturn:
    """실패를 던진다 — 프로세스를 끝내지 않는다(self-test 가 같은 프로세스에서 사유 낱말을 받는다). 찍기는 report 가 한다."""
    raise IsoFail(reason, detail, code)


def report(e: IsoFail) -> int:
    if e.code == EXIT_OFF:
        line = f"GPT-ISO-OFF({EXIT_OFF}): 격리 인증 파일 없음"
    else:
        line = f"GPT-ISO-{'USAGE' if e.code == EXIT_USAGE else 'FAIL'}({e.code}): {e.reason}: {e.detail}"
    print(line, file=sys.stderr, flush=True)
    return e.code


def note(msg: str) -> None:
    print(f"GPT-ISO-NOTE: {msg}", file=sys.stderr, flush=True)


def _parts(path: str) -> list:
    return [s for s in path.split("/") if s]


def rel_under(child: str, parent: str) -> Optional[str]:
    """child 가 parent 와 같거나 그 아래면 child 쪽 상대 마디('' = 같음) · 아니면 None. 마디를 대소문자 무시로 맞춘다 —
    기본 APFS 는 대소문자를 가리지 않고 realpath 는 대소문자를 바로잡지 않는다(가드는 넓게 걸리는 쪽이 안전하다)."""
    c, p = _parts(str(child)), _parts(str(parent))
    if len(c) < len(p) or [s.casefold() for s in c[:len(p)]] != [s.casefold() for s in p]:
        return None
    return "/".join(c[len(p):])


def run_git(args: list, env: Optional[dict] = None):
    """git 을 부른다 — env 기본 = child_env()(저장소 위치를 바꾸는 git 변수를 지운 호출자 env · 실제 HOME). 못 부르면 None."""
    try:
        return subprocess.run(["git", *args], env=child_env() if env is None else env, capture_output=True, text=True,
                              errors="replace", timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None


def git_toplevel(cd: str):
    """cd 의 git 최상위 실경로와 cd 의 상대 마디(`--show-prefix` · 최상위면 '') — git 이 아니면 None.
    상대 마디는 git 에게 묻는다 — realpath 는 대소문자를 바로잡지 않아 두 실경로의 문자열 차가 어긋날 수 있다."""
    p = run_git(["-C", cd, "rev-parse", "--show-toplevel", "--show-prefix"])
    if p is None or p.returncode != 0:
        return None
    lines = p.stdout.split("\n")
    if not lines[0]:
        return None
    return os.path.realpath(lines[0]), (lines[1] if len(lines) > 1 else "")


def account_entry():
    """계정 DB(pwd) 항목 — 값은 메모리에만 둔다(상태 파일 · 출력에 쓰지 않는다)."""
    try:
        ent = pwd.getpwuid(os.getuid())
    except KeyError:
        die(R_HOME_MISSING, "계정 DB 에 이 사용자 항목이 없다")
    if not ent.pw_dir:
        die(R_HOME_MISSING, "계정 DB 홈이 비었다")
    return ent


def _is_iso_home(path: str) -> bool:
    """ISO 의 가짜 HOME(<TMPDIR>/fz-gpt-iso.XXXXXX/home)인가 — 사본 git · 격리 CLI 가 이 HOME 으로 돈다(사용자 홈 출처가 아니다)."""
    return os.path.basename(path) == "home" and ISO_NAME_RE.fullmatch(os.path.basename(os.path.dirname(path))) is not None


def home_candidates(skip_iso_home: bool = False) -> list:
    """계정 DB 홈 ∪ $HOME(폴더로 풀릴 때)의 실경로 — 계정 DB 홈이 맨 앞 · 같은 것(대소문자 무시)은 하나. 모으기만 한다(검사는
    home_sources). skip_iso_home 이면 ISO 의 가짜 HOME 인 $HOME 을 뺀다(ids — 가짜 HOME 으로 불려도 정상 ids 와 같은 집합)."""
    cands = [os.path.realpath(account_entry().pw_dir)]
    raw = os.environ.get("HOME", "")
    if raw and os.path.isdir(raw):
        h = os.path.realpath(raw)
        if not (skip_iso_home and _is_iso_home(h)):
            cands.append(h)
    homes = []
    for h in cands:
        if all(rel_under(h, x) != "" for x in homes):
            homes.append(h)
    return homes


def home_sources() -> list:
    """홈 출처 = home_candidates()(계정 DB 홈 ∪ $HOME 의 실경로 · 같은 것은 하나) — 호출마다 다시 구한다.
    사유: home-missing($HOME 이 없거나 폴더로 안 풀림) · home-parent-root(어느 홈이든 부모가 `/`)."""
    raw = os.environ.get("HOME", "")
    if not raw or not os.path.isdir(raw):
        die(R_HOME_MISSING, "$HOME 이 없거나 폴더로 풀리지 않는다")
    homes = home_candidates()
    if any(os.path.dirname(h) == "/" for h in homes):
        die(R_HOME_ROOT, "홈의 부모가 / 다")
    return homes


def account_words(homes: list) -> set:
    """계정 낱말 = 계정 DB 이름 ∪ 홈 폴더 이름(casefold)."""
    return {w.casefold() for w in [account_entry().pw_name, *(os.path.basename(h) for h in homes)] if w}


def has_account_word(path: str, words: set) -> bool:
    """경로에 계정 낱말이 있는가(대소문자 무시) — 세 글자 이상은 부분 일치 · 더 짧으면 마디 일치만
    (무작위 폴더 이름 속 우연한 한두 글자로 막지 않는다)."""
    low = path.casefold()
    parts = _parts(low)
    return any((w in low) if len(w) >= 3 else (w in parts) for w in words)


def tmpdir_real() -> str:
    return os.path.realpath(os.environ.get("TMPDIR") or "/tmp")


def preflight(tmp: str, homes: list, words: set, sources: list, read_roots: list) -> None:
    """사전 검사 — ISO 를 만들기 전이다(실패면 아무것도 만들지 않았다). ISO 경로는 config · 과제 · CLI 출력에 실리므로
    TMPDIR 실경로가 홈 아래이거나 계정 낱말을 담으면 사용자 값이 샌다. 복제 원본 아래면 사본이 ISO 를 품는다.
    샌드박스에서 읽히는 뿌리(Homebrew 접두 · EXTRA_READ_ROOTS) 아래면 같은 부모의 형제 ISO 와 상태 파일(원경로를 담는다)이
    읽힌다 — 프로필은 TMPDIR 부모를 따로 막지 않고 허용 목록 밖이라는 것에 기댄다."""
    if any(rel_under(tmp, h) is not None for h in homes):
        die(R_TMP_HOME, "TMPDIR 실경로가 홈 아래다 — TMPDIR 을 홈 밖으로 바꾼다")
    if has_account_word(tmp, words):
        die(R_TMP_ACCOUNT, "TMPDIR 실경로에 계정 낱말이 있다 — 계정 낱말이 없는 폴더로 바꾼다")
    if any(rel_under(tmp, s) is not None for s in sources):
        die(R_TMP_SOURCE, "TMPDIR 실경로가 복제 원본(cd 의 git 최상위 · WORK_DIR) 아래다 — TMPDIR 을 바꾼다")
    if any(rel_under(tmp, r) is not None for r in read_roots):
        die(R_TMP_READ_ROOT, "TMPDIR 실경로가 샌드박스에서 읽히는 뿌리(Homebrew 접두 · /Applications) 아래다 — TMPDIR 을 바꾼다")


def roots_guard(roots: list, homes: list, cli_home: str) -> None:
    """뿌리 검사 — 복제 뿌리(cd · cd 의 git 최상위 · WORK_DIR 실경로)가 홈이거나 홈의 조상이거나, 홈의 .ssh · .codex ·
    .claude · Library(링크면 대상 실경로도)와 같거나 그 안이면 11 roots-guard. CLI 홈과 겹쳐도(같음 · 안 · 조상) 막는다 —
    CODEX_HOME 은 홈 밖일 수 있고, 겹치면 사본에 인증 파일이 든다."""
    sensitive = []
    for h in homes:
        for sub in SENSITIVE_HOME_SUBS:
            sensitive += [os.path.join(h, sub), os.path.realpath(os.path.join(h, sub))]
    for r in roots:
        if (any(rel_under(h, r) is not None for h in homes) or any(rel_under(r, s) is not None for s in sensitive)
                or rel_under(r, cli_home) is not None or rel_under(cli_home, r) is not None):
            die(R_ROOTS, "복제 뿌리가 홈 · 홈의 조상이거나 민감 폴더(.ssh · .codex · .claude · Library · CLI 홈)와 겹친다")


def check_denies(denies, src_top: str, work_sep: Optional[str]) -> None:
    """--deny 와 복제 뿌리가 맞물리면 사용법 오류 10 — ISO 를 만들기 전이다. 옛 런처에서 같은 입력이 낸 결과를 따른다.
    · cd 최상위(git 이 아니면 cd)와 같다 → 사본 w 전체가 막혀 GPT 가 아무것도 못 읽는다(옛 런처는 저장소 read 와 같은 키가
      다른 값으로 두 번 들어 CLI 가 config 를 거부했다).
    · 따로 복제할 WORK_DIR(w 밖)와 같거나 그 조상이다 → 막으라고 한 폴더를 사본으로 넘기는 모순이다(옛 런처에서 그 deny 는
      WORK_DIR 를 막았다 — 사본을 읽게 두면 deny 뜻이 깨지고, 사본 전체를 막으면 복제가 헛일이다).
    cd 최상위의 조상인 deny 는 받는다 — map_denies 가 contains-root 로 기록만 한다(옛 런처에서도 저장소 read 가 더 구체적이라
    이겼다). cd 최상위 아래 deny 는 w 안 WORK_DIR 를 덮어도 받는다 — 사본의 그 부분만 막는다(옛 런처에서도 deny 가 더 구체적이었다)."""
    for d in denies:
        real = os.path.realpath(d)
        if rel_under(src_top, real) == "":
            die(R_DENY_ROOT, "--deny 가 복제 뿌리(cd 의 git 최상위 · git 이 아니면 cd)와 같다 — 사본 전체가 막힌다", EXIT_USAGE)
        if work_sep is not None and rel_under(work_sep, real) is not None:
            die(R_DENY_ROOT, "--deny 가 따로 복제할 --work-dir 와 같거나 그 조상이다 — 둘 중 하나만 준다", EXIT_USAGE)


def homebrew_prefix() -> Optional[str]:
    """Homebrew 접두 실경로 — HB_CANDIDATES 중 bin/brew 가 있는 첫 곳. 없으면 None(프로필에서 그 줄들을 뺀다)."""
    for c in HB_CANDIDATES:
        if os.path.isfile(os.path.join(c, "bin", "brew")):
            return os.path.realpath(c)
    return None


def make_iso(tmp: str) -> Path:
    """ISO = `mktemp -d <TMPDIR 실경로>/fz-gpt-iso.XXXXXX` 의 실경로. ⛔ 결과를 따로 받고 꼴을 확인한다 — 빈 결과를
    경로로 쓰면 현재 폴더가 ISO 가 된다."""
    try:
        p = subprocess.run(["/usr/bin/mktemp", "-d", os.path.join(tmp, ISO_PREFIX + "XXXXXX")],
                           capture_output=True, text=True, timeout=CLI_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        die("iso-create", "mktemp 를 부르지 못했다")
    made = p.stdout.strip()
    if p.returncode != 0 or not made:
        die("iso-create", f"mktemp 실패(rc {p.returncode})")
    iso = Path(os.path.realpath(made))
    if str(iso.parent) != tmp or not ISO_NAME_RE.fullmatch(iso.name):
        shutil.rmtree(made, ignore_errors=True)
        die("iso-create", "mktemp 결과가 TMPDIR 아래 fz-gpt-iso.XXXXXX 꼴이 아니다")
    return iso


def copy_skills(plugin_root: Path, dst: Path) -> None:
    """플러그인 gpt-skills/fz-* 를 사본으로 둔다. ⛔ 링크 금지 · copytree(symlinks=False) — 링크를 남기면 ISO 밖을 가리키고
    (샌드박스에서 안 읽힌다) ISO 안 링크가 인증 링크 하나라는 계약이 깨진다. 스킬 안 링크는 대상 내용으로 복사된다."""
    found = sorted(p for p in (plugin_root / "gpt-skills").glob("fz-*") if p.is_dir())
    if not found:
        die("skills-copy", "플러그인 gpt-skills/fz-* 가 없다")
    try:
        for s in found:
            shutil.copytree(s, dst / s.name, symlinks=False)
    except OSError:
        die("skills-copy", "스킬 사본 실패")


def copy_models_cache(cli_home: str, gpt_home: Path) -> None:
    """모델 목록 캐시 — CLI 홈에 있을 때만 사본(링크가 아니다 · 격리 CLI 가 다시 써도 실제 홈 파일은 그대로다)."""
    src = os.path.join(cli_home, "models_cache.json")
    if os.path.isfile(src):
        try:
            shutil.copyfile(src, gpt_home / "models_cache.json")
        except OSError:
            die("models-cache", "모델 목록 캐시 사본 실패")


def global_ignore_file(src_top: str) -> Optional[str]:
    """사용자 전역 ignore 파일 — 실제 HOME 의 git 설정 core.excludesFile · 없으면 git 기본($XDG_CONFIG_HOME/git/ignore ·
    $HOME/.config/git/ignore). 상대 값은 git 처럼 작업 트리 최상위 기준이다. 파일이 없으면 None."""
    p = run_git(["config", "--global", "--type=path", "--get", "core.excludesFile"])
    val = p.stdout.strip() if p is not None and p.returncode == 0 else ""
    if val:
        path = val if os.path.isabs(val) else os.path.join(src_top, val)
    elif os.environ.get("XDG_CONFIG_HOME"):
        path = os.path.join(os.environ["XDG_CONFIG_HOME"], "git", "ignore")
    elif os.environ.get("HOME"):
        path = os.path.join(os.environ["HOME"], ".config", "git", "ignore")
    else:
        return None
    return path if os.path.isfile(path) else None


def _git_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def fake_home(home: Path, src_top: str) -> None:
    """가짜 HOME — .gitconfig 는 core.excludesFile(ISO 안 사본) 하나. 사용자 전역 ignore 는 있을 때 사본으로 둔다 —
    가짜 HOME 으로 도는 사본 git 이 사용자와 같은 무시 규칙을 쓴다."""
    ignore = home / ".gitignore_global"
    try:
        (home / ".gitconfig").write_text(f"[core]\n\texcludesFile = {_git_quote(str(ignore))}\n", encoding="utf-8")
        user = global_ignore_file(src_top)
        if user is not None:
            shutil.copyfile(user, ignore)
    except OSError:
        die("fake-home", "가짜 HOME 구성 실패")


def cli_version(iso: Path) -> Optional[str]:
    """GPT CLI 판(prepare) — ISO 옆(ISO 의 부모)에 버리는 폴더를 두고 cli_version_in 으로 잰다. self-test 몽키패치 자리다(prepare 가
    이 이름을 부른다)."""
    return cli_version_in(str(iso.parent))


def cli_version_in(parent: str) -> Optional[str]:
    """GPT CLI 판 — CLI `--version`(모델을 부르지 않는다). parent 아래 버리는 폴더를 CLI 홈 · HOME 으로 주고 끝나면 지운다 —
    실제 CLI 홈을 건드리지 않고, CLI 가 판 확인 때 CLI 홈 tmp/ 에 만드는 arg0 링크(대상 = CLI 실행 파일 실경로 · 홈 아래에 설치했으면
    홈 경로)가 ISO 에 남아 iso-tree-scan 이 11 로 닫지 않게 한다(12-20 실측 CLI 0.173.0). prepare 는 ISO 의 부모(TMPDIR 실경로) ·
    autoload-check 는 TMPDIR 실경로를 준다. PATH 에 없거나 못 읽으면 None."""
    exe = shutil.which(GPT_CLI)
    if exe is None:
        return None
    try:
        scratch = tempfile.mkdtemp(prefix="fz-gpt-ver.", dir=parent)
    except OSError:
        return None
    env = dict(child_env(), CODEX_HOME=scratch, HOME=scratch)
    try:
        p = subprocess.run([exe, "--version"], cwd=scratch, env=env, capture_output=True, text=True,
                           errors="replace", timeout=CLI_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    m = re.search(r"\d+\.\d+\.\d+\S*", p.stdout)
    return m.group(0) if p.returncode == 0 and m else None


def _name(line: str) -> Optional[str]:
    """옮기지 않은 키 · 표의 이름(첫 마디) — 따옴표 이름은 값(경로 등)일 수 있어 찍지 않는다(<quoted>)."""
    m = BARE_NAME_RE.match(line)
    if m:
        return m.group(1)
    s = line.lstrip()
    return "<quoted>" if s.startswith("[") or (s[:1] in ('"', "'") and "=" in s) else None


def _escaped(line: str, j: int) -> bool:
    """line[j] 바로 앞 역슬래시가 홀수 개인가 — 기본 문자열에서 그 따옴표는 이스케이프다."""
    k = j
    while k > 0 and line[k - 1] == "\\":
        k -= 1
    return (j - k) % 2 == 1


def _scan(line: str, ml: Optional[str], depth: int):
    """줄 하나를 읽은 뒤 상태 → (열린 여러 줄 문자열 따옴표 | None, 값 괄호 깊이, 줄 끝 주석 시작 위치 | None).
    문자열 · 주석 안의 괄호와 따옴표는 세지 않는다 — 여러 줄 문자열 · 여러 줄 배열 · 인라인 표 안의 줄은 키 · 표 머리가 아니다.
    표 머리 줄에는 부르지 않는다(migrate_config 가 먼저 가른다). 줄 사이 상태는 부른 쪽이 넘긴다."""
    i, n, cut = 0, len(line), None
    while i < n:
        if ml is not None:
            j = line.find(ml, i)
            while j >= 0 and ml == '"""' and _escaped(line, j):
                j = line.find(ml, j + 1)
            if j < 0:
                break
            i, ml = j + 3, None
            continue
        c = line[i]
        if c == "#":
            cut = i
            break
        if line.startswith('"""', i) or line.startswith("'''", i):
            ml, i = line[i:i + 3], i + 3
        elif c == '"':
            i += 1
            while i < n and line[i] != '"':
                i += 2 if line[i] == "\\" else 1
            i += 1
        elif c == "'":
            j = line.find("'", i + 1)
            i = n if j < 0 else j + 1
        else:
            if c in "[{":
                depth += 1
            elif c in "]}" and depth > 0:
                depth -= 1
            i += 1
    return ml, depth, cut


def migrate_config(text: str):
    """CLI 홈 config.toml 에서 옮길 것 → (최상위 줄 목록, model_providers 블록 목록, 옮기지 않은 키 이름 집합).
    첫 표 앞 최상위 줄은 MOVE_KEY_RE(큰따옴표 값 하나로 끝나는 줄)만 · [model_providers.<x>] 표는 원문 블록(다음 표 머리
    전까지)을 옮기되 주석(줄 전체 · 줄 끝)은 뺀다 — 주석은 경로 같은 사용자 값을 담을 수 있다.
    표 머리 = 여러 줄 문자열 · 여러 줄 배열 · 인라인 표 밖에서 `[` 로 시작하는 줄이다(유효한 TOML 에서 그런 줄은 표 머리뿐 —
    따옴표 키 안 괄호 · 배열 원소 줄을 표 머리로 오인하지 않고, 표 머리를 블록 내용으로 삼키지도 않는다). 옮길 표인지는
    PROVIDER_HEAD_RE 가 키 마디(bare · "…" · '…') 단위로 가린다 — 못 알아본 머리는 블록을 끝내고 옮기지 않는다.
    ⛔ [projects.*] · trust_level 은 옮기지 않는다 — 신뢰를 켜면 사본에 심은 .codex/config.toml 이 ISO 밖을 연다(F-1226).
    활성 profile(최상위 `profile = "<이름>"`)이 있으면 그 `[profiles.<이름>]` 표 안의 MOVE_KEY_RE 줄이 최상위 같은 키를 덮는다 —
    CLI 가 profile 값을 최상위보다 먼저 쓰므로 격리에서도 사용자가 고른 모델로 돈다. profile 키 · profile 표는 옮기지 않는다
    (옮기면 격리 config 에 없는 표를 가리킨다) · 그 밖 키(권한 · 승인 정책 등)는 profile 안에서도 옮기지 않는다."""
    top, blocks, skipped, moved = [], [], set(), set()
    active, prof, in_prof = None, {}, False
    cur, keep, ml, depth = None, False, None, 0
    for line in text.splitlines():
        if ml is None and depth == 0 and line.lstrip().startswith("["):
            if cur is not None and keep:
                blocks.append("\n".join(cur).rstrip())
            m = PROVIDER_HEAD_RE.match(line)
            cur, keep = ([m.group(1).strip()] if m else []), m is not None
            pm = None if m else PROFILE_HEAD_RE.match(line)
            in_prof = pm is not None and active is not None and _key_text(pm.group(1)) == active
            if not keep:
                skipped.add(_name(line) or "<quoted>")
            continue
        in_value = ml is not None or depth > 0   # 이 줄이 여러 줄 문자열 · 배열 · 인라인 표 안에서 시작한다
        ml, depth, cut = _scan(line, ml, depth)
        if cur is not None:
            if keep:
                kept = line if cut is None else line[:cut].rstrip()
                if kept.strip() or in_value:
                    cur.append(kept)
            elif in_prof and not in_value:
                pmm = MOVE_KEY_RE.match(line)
                if pmm and pmm.group(1) not in prof:
                    prof[pmm.group(1)] = line.rstrip()
        elif not in_value and line.strip() and not line.lstrip().startswith("#"):
            mm = MOVE_KEY_RE.match(line)
            if mm and mm.group(1) not in moved:
                moved.add(mm.group(1))
                top.append(line.rstrip())
            elif _name(line):
                skipped.add(_name(line))
                pk = PROFILE_KEY_RE.match(line)
                if pk and active is None:
                    active = pk.group(1)
    if cur is not None and keep:
        blocks.append("\n".join(cur).rstrip())
    for key, row in prof.items():   # 활성 profile 의 모델 키가 최상위 같은 키를 덮는다(없으면 붙인다)
        at = next((i for i, x in enumerate(top) if MOVE_KEY_RE.match(x).group(1) == key), None)
        if at is None:
            top.append(row)
        else:
            top[at] = row
    return top, blocks, skipped


def read_cli_config(cli_home: str) -> str:
    """CLI 홈 config.toml 원문 — 없으면 ''. 못 읽으면 '' 와 NOTE(아무 키도 옮기지 않는다 · 내용은 찍지 않는다)."""
    try:
        return Path(cli_home, "config.toml").read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeDecodeError):
        note("CLI config 를 읽지 못해 아무 키도 옮기지 않았다")
        return ""


def claude_rows(w: Path, src_top: Optional[str] = None) -> list:
    """사본의 .claude · .fz-work(있을 때) deny 줄 — 링크면 사본 안 대상 실경로도 막는다(대상이 사본 자신이면 뺀다 —
    막으면 사본 전체가 막힌다 · 옛 런처와 같은 처리). 원본 저장소 안을 가리키는 절대 경로 링크(사본에서도 원본을 가리킨다)면
    그 대상의 사본 경로(w/<원본 뿌리 상대>)를 막는다 — 대상 폴더는 사본으로 들어와 읽힌다(deny-check 의 claudes 와 같은 매핑)."""
    rows = []
    for sub in CLAUDE_SUBS:
        p = w / sub
        if os.path.lexists(p):
            rows.append(str(p))
            t = os.path.realpath(p)
            if t != str(p) and rel_under(t, str(w)) not in (None, ""):
                rows.append(t)
            elif src_top and t != str(p):
                rel = rel_under(t, src_top)
                if rel:
                    rows.append(str(w / rel))
    return rows


def map_denies(denies, iso: Path, src_top: str, work_sep: Optional[str], hb: Optional[str]):
    """--deny → (권한 표 deny 줄, 상태 기록). check_denies 를 지난 값만 온다(복제 뿌리와 같음 · 따로 복제한 WORK_DIR 를
    품음은 거기서 10). 사본 안(w · 따로 복제한 work)이면 사본 경로를 막고, Homebrew 접두 아래면 실경로를 막는다(접두는 읽기다).
    cd 최상위를 품는 deny 는 사본을 막지 않는다(covered_by=contains-root — 옛 런처에서도 저장소 read 가 더 구체적이라 이겼다).
    그 밖은 허용 목록 밖이라 줄이 필요 없다(covered_by=allow-list)."""
    rows, recs = [], []
    for d in denies:
        real = os.path.realpath(d)
        hit = None
        for root, base, kind in ((src_top, iso / "w", "w-copy"), (work_sep, iso / "work", "work-copy")):
            rel = rel_under(real, root) if root else None
            if rel is not None:   # 뿌리 자신('')은 check_denies 가 10 으로 막았다 — 그래도 오면 사본 전체를 막는다(닫힌 쪽)
                hit = (str(base / rel) if rel else str(base), kind)
                break
        if hit is not None:
            rows.append(hit[0])
            recs.append({"real": real, "iso": hit[0], "covered_by": hit[1]})
        elif hb and rel_under(real, hb) is not None:
            rows.append(real)
            recs.append({"real": real, "iso": None, "covered_by": "real-deny"})
        else:
            holds = rel_under(src_top, real) is not None
            recs.append({"real": real, "iso": None, "covered_by": "contains-root" if holds else "allow-list"})
    return rows, recs


def build_config(iso: Path, profile: str, hb: Optional[str], deny_rows: list, top_lines: list, blocks: list) -> str:
    """격리 config.toml — 허용 목록 프로필(extends 없음). 실측 꼴: `:minimal` read(없으면 CLI 가 못 뜬다) · ISO read ·
    Homebrew 접두 read 와 HB_DENY_SUBS deny(없는 자리도) · /private/tmp · /private/var/tmp deny · gpt-home deny ·
    gpt-home/skills read · deny_rows · 네트워크 끔 · memories 끔 · 승인 묻지 않음(0.180.0 은 exec 기본이 on-request — F-1287) ·
    env 거름(ENV_POLICY) · independent 면 하위 에이전트 끔(F-436).
    ⛔ [projects.*] trust_level 을 쓰지 않는다(F-1226). ⛔ 같은 키 두 번 금지 — 같은 값이면 한 번, 다른 값이면 11.
    경로는 실경로 · 문자열은 json.dumps 로 인용한다(TOML basic string)."""
    fs = {}

    def add(key: str, value: str) -> None:
        if fs.get(key, value) != value:
            die("profile-dup", "권한 표에 같은 경로가 다른 값으로 두 번 든다 — CLI 가 중복 키 config 를 거부한다")
        fs[key] = value

    add(":minimal", "read")
    add(str(iso), "read")
    if hb:
        add(hb, "read")
        for sub in HB_DENY_SUBS:
            add(os.path.realpath(os.path.join(hb, sub)), "deny")
    for p in TMP_DENIES:
        if os.path.lexists(p):
            add(os.path.realpath(p), "deny")
    add(str(iso / "gpt-home"), "deny")
    add(str(iso / "gpt-home" / "skills"), "read")
    for p in deny_rows:
        add(p, "deny")

    def q(s: str) -> str:
        return json.dumps(s, ensure_ascii=False)

    lines = ['default_permissions = "fz-iso"', 'approval_policy = "never"', *top_lines, "", "[features]", "memories = false"]
    lines += ["", "[shell_environment_policy]", *(f"{k} = {v}" for k, v in ENV_POLICY)]
    if profile == "independent":
        lines += ["", "[agents]", "enabled = false"]   # 하위 에이전트를 구조로 끈다(F-436) — 독립 런처와 같다
    lines += ["", "[permissions.fz-iso.filesystem]", *(f"{q(k)} = {q(v)}" for k, v in fs.items())]
    lines += ["", "[permissions.fz-iso.network]", "enabled = false"]
    for b in blocks:
        lines += ["", b]
    return "\n".join(lines) + "\n"


def state_path(iso: Path) -> Path:
    """상태 파일 = ISO 밖 형제 `<ISO 이름>.state.json`(샌드박스는 ISO 만 읽는다)."""
    return iso.parent / (iso.name + ".state.json")


def owner_path(state: Path) -> Path:
    """소유 표지 = 상태 파일 옆 `<상태 파일>.owner`(폴더 · 안에 pid) — verify-state 가 잡고(take_owner) cleanup 이 함께 지운다."""
    return Path(str(state) + ".owner")


def write_state(iso: Path, data: dict) -> Path:
    """상태 파일을 새로 만들 때만 쓴다(O_EXCL · 0600). ⛔ 계정 낱말 · 홈 출처 · 메일(ids)은 적지 않는다 — 호출마다 다시 구한다."""
    path = state_path(iso)
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
    except OSError:
        die("state-write", "상태 파일 작성 실패")
    return path


def remove_partial(iso: Path) -> None:
    """실패 경로 — 만들던 ISO 와 그 상태 파일을 지운다(부른 쪽은 경로를 받지 못해 지울 수 없다)."""
    shutil.rmtree(iso, ignore_errors=True)
    try:
        state_path(iso).unlink()
    except OSError:
        pass


# ── 사본 · git 정리 · 스캔 — prepare 는 건너뛰지 않고 부른다(이 함수들이 실패하면 prepare 도 실패한다)
class Ids(NamedTuple):
    """판정 집합 — 값은 메모리에만 둔다(찍지 않는다 · 상태 파일에 두지 않는다 · 호출마다 ids() 로 다시 구한다)."""
    patterns: dict   # 소문자 바이트 꼴 → 꼴 이름(path · pct · slug · account · email) — 대조하는 쪽도 소문자로 바꾼다
    emails: tuple    # 사용자 git 메일 원문(중복 없이) — mailmap
    names: tuple     # 사용자 git 이름 원문 — mailmap 용 · ⛔ 판정 집합에 넣지 않는다(R8 — 흔한 낱말이라 오탐)


def _git_values(args: list, env: dict) -> list:
    """git config 값 목록(줄마다 하나 · 빈 값 뺌) — 못 부르거나 값이 없으면 []."""
    p = run_git(args, env)
    return [v.strip() for v in p.stdout.split("\n") if v.strip()] if p is not None and p.returncode == 0 else []


def home_slug(h: str) -> str:
    """홈 실경로의 슬러그('/' · '.' → '-' — Claude 프로젝트 폴더 꼴). ids 의 slug 꼴 · unmap 의 @FZHOMESLUG@ 복원이 함께 쓴다."""
    return h.replace("/", "-").replace(".", "-")


def home_forms(homes: list) -> list:
    """홈 꼴 [(원문, 꼴 이름)] — 홈마다 그 홈과 별칭 꼴(_alias_forms — /private/{var,tmp,etc} 아래 홈은 /private 을 뗀 꼴도 같은 자리)마다
    실경로(path) · %인코딩 두 꼴(pct — %2F 꼴 · '/' 를 남긴 꼴) · 슬러그(slug) · 계정 낱말마다 경로 문맥 꼴(account — ACCOUNT_PREFIXES +
    낱말 · 맨 낱말은 넣지 않는다). ids 가 판정 집합으로 · map 이 치환 표로 같은 목록을 쓴다(꼴 규칙은 이 한 곳이다 — 메일은 ids 만 git 으로
    더한다). 원문 대소문자 그대로다(ids 가 소문자로 바꾼다). 부분 %인코딩 꼴은 꼴을 늘리지 않고 _count_hits 가 글을 풀어 대조한다."""
    forms = []
    for h in (a for h0 in homes for a in _alias_forms(h0)):
        forms += [(h, "path"), (urllib.parse.quote(h, safe=""), "pct"), (urllib.parse.quote(h), "pct"), (home_slug(h), "slug")]
    for word in sorted(account_words(homes)):
        forms += [(p + word, "account") for p in ACCOUNT_PREFIXES]
    return forms


def ids(cd: Optional[Path]) -> Ids:
    """판정 집합을 구한다 — 값은 찍지 않고 상태 파일에 두지 않는다(부를 때마다 다시 구한다).
    홈 출처 = home_candidates(skip_iso_home=True)(계정 DB 홈 ∪ ISO 가짜 HOME 이 아닌 $HOME). 꼴 = 실경로 · %인코딩(%2F 꼴 ·
    '/' 를 남긴 꼴) · 슬러그('/' · '.' → '-' — Claude 프로젝트 폴더 꼴) · 경로 문맥 계정 낱말(/Users/<계정> · -Users-<계정> —
    맨 낱말은 넣지 않는다) · git 메일. 모두 소문자 바이트다(대조하는 쪽도 소문자 — 대소문자 무시).
    메일 · 이름 = 홈 출처마다 HOME=<그 홈> 으로 부른 git 의 `config --global --get-all` ∪ (cd 가 폴더면) HOME=<계정 DB 홈> 으로
    cd 안에서 부른 `config --get-all`(includeIf · 저장소 로컬 포함 — cd 가 git 이 아니면 전역만 나온다)."""
    homes = home_candidates(skip_iso_home=True)
    pats: dict = {}

    def add(s: str, kind: str) -> None:
        b = os.fsencode(s).lower()
        if b and b not in pats:
            pats[b] = kind

    for s, kind in home_forms(homes):
        add(s, kind)
    base = child_env()
    queries = [(dict(base, HOME=h), ["config", "--global", "--get-all"]) for h in homes]
    if cd is not None and os.path.isdir(cd):
        queries.append((dict(base, HOME=homes[0]), ["-C", str(cd), "config", "--get-all"]))
    emails, names = [], []
    for env, args in queries:
        emails += _git_values([*args, "user.email"], env)
        names += _git_values([*args, "user.name"], env)
    for e in emails:
        add(e, "email")
    return Ids(pats, tuple(dict.fromkeys(emails)), tuple(dict.fromkeys(names)))


def _libc_clonefile():
    """libc clonefile(2) 함수 — 못 찾으면 None(그때 clone_file 은 늘 실패하고 복사로 바뀐다)."""
    if not _LIBC_CLONEFILE:
        try:
            fn = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True).clonefile
            fn.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32)
            fn.restype = ctypes.c_int
        except (OSError, AttributeError):
            fn = None
        _LIBC_CLONEFILE.append(fn)
    return _LIBC_CLONEFILE[0]


def clone_file(src: str, dst: str) -> bool:
    """파일 하나를 clonefile(2) 로 복제한다(dst 는 없어야 한다) — 됐으면 True.
    ⛔ 모듈 수준 이름이다 — self-test 가 몽키패치로 실패를 내 복사 전환(GPT-ISO-COPY)을 단언한다."""
    fn = _libc_clonefile()
    return fn is not None and fn(os.fsencode(src), os.fsencode(dst), 0) == 0


def copy_file(src: str, dst: str) -> None:
    """파일 하나를 일반 복사한다(clonefile 이 안 될 때) — 시각 · 권한을 보존한다(사본 색인의 stat 대조가 덜 어긋난다).
    ⛔ 모듈 수준 이름이다 — self-test 가 몽키패치로 중간 예외를 내 copy-failed 를 단언한다."""
    shutil.copy2(src, dst, follow_symlinks=False)


def _copy_one(s: str, d: str, st: os.stat_result, mode: list) -> None:
    """원본 항목 하나를 사본 자리에 놓는다 — 심볼릭 링크는 같은 대상 문자열로 다시 만들고(따라가지 않는다) · 폴더는 빈 폴더 ·
    일반 파일은 clone_file, 한 번 실패하면 그 뒤 전부 copy_file(mode[0] = "copy"). 소켓 · FIFO · 장치는 옮기지 않는다."""
    m = st.st_mode
    if stat.S_ISLNK(m):
        os.symlink(os.readlink(s), d)
    elif stat.S_ISDIR(m):
        os.mkdir(d)
    elif stat.S_ISREG(m):
        if mode[0] == "apfs" and not clone_file(s, d):
            mode[0] = "copy"
        if mode[0] == "copy":
            copy_file(s, d)


def _walk_fail(e: OSError) -> None:
    """os.walk 의 onerror — 못 읽는 폴더를 조용히 건너뛰지 않는다."""
    raise e


def _walk(root: str, skip: Optional[re.Pattern] = None):
    """os.walk(못 읽는 폴더는 예외) — skip 에 이름이 통째로 맞는 맨 위 폴더는 들어가지도 내지도 않는다."""
    for dp, dns, fns in os.walk(root, onerror=_walk_fail):
        if skip is not None and dp == root:
            dns[:] = [n for n in dns if not skip.fullmatch(n)]
        yield dp, dns, fns


def _copy_walk(src: str, dst: str, mode: list, skip: Optional[re.Pattern] = None) -> None:
    """폴더 전체를 복제한다(dst 는 이미 있다 · skip = _walk) — 링크는 따라가지 않는다(폴더를 가리키는 링크도 링크로 다시 만든다)."""
    for dp, dns, fns in _walk(src, skip):
        rel = os.path.relpath(dp, src)
        base = dst if rel == "." else os.path.join(dst, rel)
        for n in (*dns, *fns):
            s = os.path.join(dp, n)
            _copy_one(s, os.path.join(base, n), os.lstat(s), mode)


def _copy_listed(src: str, dst: str, rels: list, mode: list) -> None:
    """git 집합(작업 트리 최상위 기준 상대 경로)을 복제한다. 색인에만 있고 디스크에 없는 경로 · 원본 경로 마디에 링크가 낀
    경로는 건너뛴다(git 도 링크 너머를 작업 트리 파일로 보지 않는다 — 따라가면 사본 밖에 쓸 수 있다). 'x/' 꼴(미추적 중첩
    저장소)과 gitlink(서브모듈) 폴더는 빈 폴더로 둔다(한계). 대소문자만 다른 두 경로는 디스크에 하나라 한 번만 놓는다."""
    plain = {"": True}
    for rel in rels:
        rel = rel.rstrip("/")
        if not rel:
            continue
        parent = os.path.dirname(rel)
        if parent not in plain:
            full = os.path.join(src, parent)
            plain[parent] = os.path.realpath(full) == full and os.path.isdir(full)
        if not plain[parent]:
            continue
        s, d = os.path.join(src, rel), os.path.join(dst, rel)
        try:
            st = os.lstat(s)
        except FileNotFoundError:
            continue
        os.makedirs(os.path.dirname(d), exist_ok=True)
        if not os.path.lexists(d):
            _copy_one(s, d, st, mode)


def _cap(total: int) -> int:
    """복제 합이 MAX_COPY_BYTES(부를 때 읽는다 — self-test 가 몽키패치로 낮춘다)를 넘으면 11 size-cap."""
    if total > MAX_COPY_BYTES:
        die(R_SIZE, "복제 전 합(파일 + .git)이 상한을 넘는다 — 더 작은 폴더를 준다")
    return total


def _listed_bytes(src: str, rels: list, total: int) -> int:
    """git 집합의 일반 파일 크기를 total 에 더한다(링크는 따라가지 않는다)."""
    for rel in rels:
        try:
            st = os.lstat(os.path.join(src, rel.rstrip("/")))
        except OSError:
            continue
        if stat.S_ISREG(st.st_mode):
            total = _cap(total + st.st_size)
    return total


def _tree_bytes(root: str, total: int, skip: Optional[re.Pattern] = None) -> int:
    """root 아래 일반 파일 크기를 total 에 더한다(링크는 따라가지 않는다 · skip = _walk)."""
    for dp, _dns, fns in _walk(root, skip):
        for n in fns:
            st = os.lstat(os.path.join(dp, n))
            if stat.S_ISREG(st.st_mode):
                total = _cap(total + st.st_size)
    return total


def _git_checked(args: list, env: dict, reason: str, detail: str) -> bytes:
    """git 을 부르고 rc 가 0 이 아니면 die(reason) — stdout 바이트를 돌려준다(stderr 는 경로를 담을 수 있어 찍지 않는다)."""
    try:
        p = subprocess.run(["git", *args], env=env, capture_output=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        die(reason, f"{detail}(git 을 부르지 못했다)")
    if p.returncode != 0:
        die(reason, f"{detail}(rc {p.returncode})")
    return p.stdout


def _git_file_set(top: str) -> list:
    """복제 집합 = 실제 HOME 환경(child_env — 사용자 전역 ignore 적용)의 `git -C <top> ls-files -co --exclude-standard -z`
    (추적 ∪ 미추적 · 무시 제외) — 중복 없이 · 바이트 경로를 os.fsdecode 로 푼다."""
    out = _git_checked(["-C", top, "ls-files", "-co", "--exclude-standard", "-z"], child_env(), R_COPY, "git ls-files 실패")
    return list(dict.fromkeys(os.fsdecode(r) for r in out.split(b"\0") if r))


def git_dir(top: str, flag: str) -> Optional[str]:
    """`git -C <top> rev-parse <flag>`(--git-common-dir · --absolute-git-dir)의 실경로 — 상대 값은 git 을 부른 폴더 top
    기준으로 푼다. 못 구하면 None."""
    p = run_git(["-C", top, "rev-parse", flag])
    if p is None or p.returncode != 0 or not p.stdout.strip():
        return None
    v = p.stdout.rstrip("\n")
    return os.path.realpath(v if os.path.isabs(v) else os.path.join(top, v))


def copy_tree(src: Path, dst: Path, is_git: bool, budget: Optional[list] = None, skip: Optional[re.Pattern] = None) -> str:
    """src 를 dst(prepare 가 만든 빈 폴더)로 복제하고 복제 방식("apfs" | "copy")을 돌려준다.
    is_git 이면 실제 HOME 환경(사용자 전역 ignore 적용)의 `git ls-files -co --exclude-standard -z` 집합과 .git(폴더면 통째 ·
    파일(링크 워크트리)이면 그 파일 — clean_git 이 독립 저장소로 바꾼다), 아니면 src 폴더 전체(skip 에 맞는 맨 위 폴더는 뺀다).
    복제 전 합(일반 파일 + .git — 링크 워크트리면 공용 git 폴더)이 MAX_COPY_BYTES 를 넘으면 11 size-cap(아무것도 복제하지
    않았다). budget = [이 prepare 에서 이미 센 복제 바이트] — 있으면 그 위에 더해 상한을 대고 고쳐 쓴다(w · work · alternates
    사본이 상한 하나를 나눠 쓴다). ⛔ skip 은 is_git 과 함께 받지 않는다 — git 복제의 목록은 git 이 정한다(조용히 무시하지 않는다). 파일마다 clone_file — 첫 판별(can_clonefile)이 안 되거나 한 번 실패하면 그 뒤 전부
    copy_file 로 바꾸고 끝에 stderr `GPT-ISO-COPY: clone=copy elapsed=<초>`. 중간 예외는 11 copy-failed — 부른 쪽(prepare)이
    ISO 전체를 지운다."""
    if is_git and skip is not None:
        die(R_COPY, "git 복제에는 skip 을 줄 수 없다")
    s, d = str(src), str(dst)
    t0 = time.monotonic()
    mode = ["copy"]
    try:
        spent = budget[0] if budget is not None else 0
        if is_git:
            rels = _git_file_set(s)
            git_src = os.path.join(s, ".git")
            if os.path.isdir(git_src):
                meta = os.path.realpath(git_src)
            elif os.path.isfile(git_src):
                meta = git_dir(s, "--git-common-dir")
                if meta is None:
                    die(R_COPY, "원본 공용 git 폴더를 찾지 못했다")
            else:
                die(R_COPY, "원본 .git 을 찾지 못했다")
            spent = _tree_bytes(meta, _listed_bytes(s, rels, spent))
        else:
            spent = _tree_bytes(s, spent, skip)
        if budget is not None:
            budget[0] = spent
        mode[0] = "apfs" if can_clonefile(src, dst) else "copy"
        if is_git:
            _copy_listed(s, d, rels, mode)
            if os.path.isdir(git_src):
                os.mkdir(os.path.join(d, ".git"))
                _copy_walk(meta, os.path.join(d, ".git"), mode)
            else:
                copy_file(git_src, os.path.join(d, ".git"))
        else:
            _copy_walk(s, d, mode, skip)
    except IsoFail:
        raise
    except Exception as e:   # 몽키패치 예외 포함 — 메시지 · 추적은 경로를 담을 수 있어 형 이름만
        die(R_COPY, f"복제 중 예외({type(e).__name__}) — 격리 폴더를 지운다")
    if mode[0] == "copy":
        print(f"GPT-ISO-COPY: clone=copy elapsed={time.monotonic() - t0:.1f}", file=sys.stderr, flush=True)
    return mode[0]


def _reject_links(root: str, reason: str) -> None:
    """root(git 폴더 · objects 사본) 아래에 심볼릭 링크가 하나라도 있으면 die(reason) — 사본 .git 에 쓰기 전에 부른다.
    ⛔ 남기면 사본 쪽 쓰기(설정 다시 쓰기 · alternates · 색인 · detach 의 덮어쓰기)가 링크를 따라 원본 저장소에 닿는다.
    예외 = 맨 위 hooks 항목 통째(폴더든 링크든 — `.git/hooks → ../.githooks` 는 흔한 팀 설정이다). 사본에서 그 안에 쓰는 단계가
    없고 GIT_META_DROP 이 다른 쓰기보다 먼저 지운다(링크면 링크만 지운다 · 대상은 건드리지 않는다)."""
    if os.path.islink(root):
        die(reason, "git 폴더가 심볼릭 링크다")
    for dp, dns, fns in os.walk(root, onerror=_walk_fail):
        if dp == root:
            dns[:] = [n for n in dns if n != "hooks"]
            fns = [n for n in fns if n != "hooks"]   # 깨진 링크는 파일 목록에 온다
        for n in (*dns, *fns):
            if os.path.islink(os.path.join(dp, n)):
                die(reason, "git 폴더 안에 심볼릭 링크가 있다 — 사본 쓰기가 원본 저장소에 닿을 수 있어 멈춘다")


def _key_parts(key: str):
    """설정 키 → (섹션 소문자, 하위 섹션 원문 | '', 변수 소문자) — 하위 섹션에는 점이 들 수 있어 첫 점 · 마지막 점으로 가른다."""
    sec, _, rest = key.partition(".")
    sub, _, var = rest.rpartition(".")
    return sec.lower(), sub, var.lower()


def _config_entries(cfg: Path, env: dict) -> list:
    """설정 파일 하나의 항목 [(키, 값 | None)] — include 는 따라가지 않는다(`--file` 기본). 값 없는 키(암묵 true)는 None.
    값은 찍지 않는다."""
    out = _git_checked(["config", "--file", str(cfg), "--list", "-z"], env, R_GIT_CONFIG, "사본 git 설정을 읽지 못했다")
    pairs = []
    for rec in out.split(b"\0"):
        if rec:
            k, sep, v = rec.partition(b"\n")
            pairs.append((os.fsdecode(k), os.fsdecode(v) if sep else None))
    return pairs


def _cfg_quote(s: str) -> str:
    """git 설정 값 인용 — 역슬래시 · 큰따옴표(_git_quote) 다음에 줄바꿈 · 탭을 이스케이프로 바꾼다."""
    return _git_quote(s).replace("\n", "\\n").replace("\t", "\\t")


def _git_key_kept(sec: str, sub: Optional[str], var: str, value: Optional[str]) -> bool:
    """사본 설정 허용 목록 술어(소문자 이름) — core 의 GIT_KEEP_CORE · GIT_KEEP_SECTIONS · remote.<이름>.url · pushurl · fetch ·
    branch.<이름>.merge · rebase · remote(값이 경로가 아닌 원격 이름이거나 '.' 일 때만 — 경로 값은 원본 밖 저장소 자리다)."""
    if not sub:
        return (sec == "core" and var in GIT_KEEP_CORE) or sec in GIT_KEEP_SECTIONS
    if sec == "remote":
        return var in ("url", "pushurl", "fetch")
    if sec == "branch":
        return var in ("merge", "rebase") or (var == "remote" and value is not None and re.fullmatch(r"[A-Za-z0-9._-]+", value) is not None)
    return False


def _rewrite_git_config(cfg: Path, env: dict, extra: tuple = ()) -> None:
    """사본 설정 파일 하나를 `--list` 항목으로 다시 쓴다(파일이 없고 extra 도 없으면 그대로) — 원격 url · pushurl 은
    REMOTE_PLACEHOLDER 로(원격 추적 ref 는 남긴다) · 허용 목록(_git_key_kept) 밖 항목 · extra 와 같은 키는 빼고 extra
    (키, 값)를 끝에 더한다. 다시 쓰므로 주석 · 키 없는 빈 섹션 머리도 사라지고 섹션 이름 대소문자(`includeIf`)에 기대지 않는다."""
    entries = _config_entries(cfg, env) if cfg.is_file() else None
    if entries is None and not extra:
        return
    override = {k for k, _ in extra}
    kept = []
    for key, value in entries or []:
        sec, sub, var = _key_parts(key)
        if not _git_key_kept(sec, sub, var, value) or (not sub and f"{sec}.{var}" in override):
            continue
        if sec == "remote" and sub and var in ("url", "pushurl"):
            value = REMOTE_PLACEHOLDER.format(sub)
        kept.append((sec, sub, var, value))
    kept += [(*_key_parts(k), v) for k, v in extra]
    lines, head = [], None
    for sec, sub, var, value in kept:
        if (sec, sub) != head:
            head = (sec, sub)
            lines.append(f"[{sec} {_git_quote(sub)}]" if sub else f"[{sec}]")
        lines.append(f"\t{var}" if value is None else f"\t{var} = {_cfg_quote(value)}")
    cfg.write_text("\n".join(lines) + "\n" if lines else "", encoding="utf-8", errors="surrogateescape")


def _verify_git_config(cfg: Path, env: dict) -> None:
    """다시 쓴 뒤 재확인 — 허용 목록(_git_key_kept · mailmap 두 키) 밖 항목이 남았거나 원격 url · pushurl 이 자리표시가 아니면 die(R_GIT_CONFIG)."""
    if not cfg.is_file():
        return
    for key, value in _config_entries(cfg, env):
        sec, sub, var = _key_parts(key)
        extra_key = not sub and f"{sec}.{var}" in ("mailmap.file", "log.mailmap")
        if ((not extra_key and not _git_key_kept(sec, sub, var, value))
                or (sec == "remote" and sub and var in ("url", "pushurl") and value != REMOTE_PLACEHOLDER.format(sub))):
            die(R_GIT_CONFIG, "사본 git 설정에 허용 목록 밖 항목이 남았거나 원격 URL 이 자리표시가 아니다")


def _relink_alternates(objs: Path, src_objs: str, g: Path, clone: str, iso: Path, depth: int, done: dict,
                       budget: list) -> None:
    """objs/info/alternates 의 ISO 밖 줄을 ISO 안 사본으로 바꾼다 — 상대 줄은 원본 objects 폴더(src_objs) 기준으로 풀고, 그
    objects 폴더를 g/fz-alt/<n>/objects 로 복제(copy_argv · 복제 전 크기를 budget 에 더한다)한 뒤 그 실경로로 다시 쓴다. 사본의
    alternates 사슬도 따라간다 — 깊이가 ALT_MAX_DEPTH 를 넘으면 die(R_ALT). 없는 폴더 줄 · 주석 줄은 버린다(git 도 없는 폴더는
    무시한다 · 주석은 경로를 담을 수 있다). done = 원본 objects 실경로 → 사본 objects 경로(같은 원본은 한 번만 · 고리를 끊는다)."""
    alt = objs / "info" / "alternates"
    if not alt.is_file():
        return
    if depth > ALT_MAX_DEPTH:
        die(R_ALT, f"alternates 사슬이 {ALT_MAX_DEPTH} 단계를 넘는다")
    out = []
    for raw in alt.read_bytes().splitlines():
        line = raw.strip()
        if not line or line.startswith(b"#"):
            continue
        if len(line) >= 2 and line.startswith(b'"') and line.endswith(b'"'):   # git 의 C 꼴 따옴표 줄
            try:
                line = codecs.escape_decode(line[1:-1])[0]
            except ValueError:
                die(R_ALT, "따옴표 alternates 줄을 풀지 못했다")
        path = os.fsdecode(line)
        real = os.path.realpath(path if os.path.isabs(path) else os.path.join(src_objs, path))
        if rel_under(real, str(iso)) is not None:
            out.append(real)
            continue
        if real not in done:
            if not os.path.isdir(real):
                continue
            budget[0] = _tree_bytes(real, budget[0])
            dst = g / "fz-alt" / str(len(done)) / "objects"
            dst.parent.mkdir(parents=True)
            cp = subprocess.run(copy_argv(clone, Path(real), dst), capture_output=True)   # 시간 한도 없음(큰 objects — verdict_watch 의 cp 와 같다)
            if cp.returncode != 0:
                die(R_COPY, f"alternates objects 복제 실패(cp rc {cp.returncode})")
            _reject_links(str(dst), R_COPY)
            done[real] = str(dst)
            _relink_alternates(dst, real, g, clone, iso, depth + 1, done, budget)
        out.append(done[real])
    alt.write_bytes(b"".join(os.fsencode(p) + b"\n" for p in out))


def _status_records(raw: bytes) -> list:
    """`status --porcelain=v1 -z` 레코드 목록 — 이름 바꿈(R · C)은 다음 칸(원래 이름)을 붙인다. '?? x/'(미추적 중첩 저장소 —
    사본은 빈 폴더라 나오지 않는다)는 뺀다."""
    parts, out, i = raw.split(b"\0"), [], 0
    while i < len(parts):
        rec, i = parts[i], i + 1
        if not rec:
            continue
        if rec[:1] in (b"R", b"C") or rec[1:2] in (b"R", b"C"):
            rec, i = rec + b"\0" + (parts[i] if i < len(parts) else b""), i + 1
        if not (rec.startswith(b"?? ") and rec.endswith(b"/")):
            out.append(rec)
    return out


def _git_sets(top: str, env: dict) -> tuple:
    """git-sets 대조 값 = (status 레코드 해시, diff HEAD rc, diff 출력 해시). 원본 · 사본을 같은 env(HOME=<ISO>/home +
    child_env())로 부른다. --no-optional-locks = 원본 색인을 고쳐 쓰지 않는다 · core.fsmonitor=false = 감시 데몬 · 훅을 부르지
    않는다 · core.checkStat=minimal = 사본은 inode · ctime 이 달라 전 파일을 다시 해시하지 않는다(크기 · 수정 시각은 복제가
    보존한다) · 서브모듈은 사본에서 빈 폴더라(한계) 대조에서 뺀다 · 외부 diff · textconv 를 부르지 않는다.
    status 가 실패하면 die(R_SETS) — 대조할 수 없으면 통과가 아니다."""
    pre = ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.checkStat=minimal", "-C", top]
    try:
        st = subprocess.run([*pre, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignore-submodules=all"],
                            env=env, capture_output=True, timeout=GIT_TIMEOUT)
        df = subprocess.run([*pre, "diff", "HEAD", "--binary", "--no-ext-diff", "--no-textconv", "--no-color",
                             "--ignore-submodules=all", "--"], env=env, capture_output=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        die(R_SETS, "git status · diff 를 부르지 못했다")
    if st.returncode != 0:
        die(R_SETS, f"git status 실패(rc {st.returncode})")
    return (hashlib.sha256(b"\0".join(_status_records(st.stdout))).hexdigest(), df.returncode,
            hashlib.sha256(df.stdout).hexdigest())


def clean_git(src_top: Path, w: Path, clone: str, iso: Path, budget: Optional[list] = None) -> None:
    """사본 .git 정리(copy_tree 다음 · cd 가 git 일 때만). 순서: (링크 워크트리면) 원본 관리 · 공용 폴더 링크 확인 →
    detach_worktree_git(독립 저장소) → 사본 .git 링크 확인(첫 쓰기 전) → alternates 를 ISO 안 사본으로 → GIT_META_DROP 삭제 →
    fz-mailmap · 설정(config · config.worktree) 다시 쓰기 · 재확인 → `update-index --no-untracked-cache`(색인 UNTR 확장은 작업
    트리 실경로를 담는다) → git-sets. 사본 쪽 git 은 HOME=<ISO>/home + child_env() 로 돈다. budget = copy_tree 와 나눠 쓰는
    복제 바이트(alternates 사본을 더한다). 실패는 단계마다 사유 낱말로 die — 사유 문장에 경로를 싣지 않는다."""
    g, src = w / ".git", str(src_top)
    budget = [0] if budget is None else budget
    src_common = git_dir(src, "--git-common-dir")
    if src_common is None:
        die(R_DETACH, "원본 공용 git 폴더를 찾지 못했다")
    try:
        if g.is_file():
            admin = git_dir(src, "--absolute-git-dir")
            if admin is None:
                die(R_DETACH, "원본 워크트리 관리 폴더를 찾지 못했다")
            for root in dict.fromkeys((admin, src_common)):   # detach 는 이 둘을 복제하며 사본에 쓴다 — 쓰기 전에 본다
                _reject_links(root, R_DETACH)
            try:
                why = detach_worktree_git(src_top, w, clone)
            except Exception as e:   # 읽기 · cp · git config 예외 — 형 이름만
                why = type(e).__name__
            if why:   # ⛔ 사유 문장은 원본 관리 폴더 경로 · cp stderr 를 담는다 — 찍지 않는다
                die(R_DETACH, "링크 워크트리 .git 을 독립 저장소로 바꾸지 못했다")
        if g.is_symlink() or not g.is_dir():
            die(R_DETACH, "사본 .git 이 폴더가 아니다")
        _reject_links(str(g), R_DETACH)
    except OSError as e:
        die(R_DETACH, f"git 폴더를 확인하지 못했다({type(e).__name__})")
    src_objs = os.path.realpath(os.path.join(src_common, "objects"))
    try:
        _relink_alternates(g / "objects", src_objs, g, clone, iso, 1, {src_objs: str(g / "objects")}, budget)
    except OSError as e:
        die(R_COPY, f"alternates 사본 · 다시 쓰기 실패({type(e).__name__})")
    try:
        for name in GIT_META_DROP:
            p = g / name
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p)
            elif os.path.lexists(p):
                p.unlink()
    except OSError as e:
        die(R_GIT_META, f"사본 .git 메타데이터 삭제 실패({type(e).__name__})")
    env = dict(child_env(), HOME=str(iso / "home"))
    cfgs = (g / "config", g / "config.worktree")
    mailmap = g / "fz-mailmap"   # ⛔ 사용자 메일을 담는다 — iso-tree-scan 예외(R2 · 커밋 객체가 이미 담은 값을 출력에서 가린다)
    emails = [e for e in ids(src_top).emails if not any(c in e for c in "<>\n")]
    try:
        mailmap.write_text("".join(f"{MAILMAP_TO} <{e}>\n" for e in emails), encoding="utf-8", errors="surrogateescape")
        _rewrite_git_config(cfgs[0], env, (("mailmap.file", str(mailmap)), ("log.mailmap", "true")))
        _rewrite_git_config(cfgs[1], env)
    except OSError as e:
        die(R_GIT_CONFIG, f"사본 git 설정 · mailmap 쓰기 실패({type(e).__name__})")
    for cfg in cfgs:
        _verify_git_config(cfg, env)
    _git_checked(["-c", "core.fsmonitor=false", "-C", str(w), "update-index", "--no-untracked-cache"], env, R_GIT_META,
                 "사본 색인의 untracked cache 를 끄지 못했다")
    if _git_sets(src, env) != _git_sets(str(w), env):
        die(R_SETS, "원본과 사본의 git 집합(status · diff HEAD)이 다르다 — 복제 중 원본이 바뀌었거나 사본이 빠뜨렸다")


def _has_ids(path: str, pats: dict, keep: int) -> set:
    """파일 바이트(소문자로 바꿔)에 든 판정 꼴의 꼴 이름 집합(없으면 빈 집합) — SCAN_CHUNK 단위로 읽고 앞 단위 꼬리 keep 바이트를 겹친다.
    pats = ids patterns(소문자 바이트 꼴 → 꼴 이름). 모든 꼴 이름을 찾으면 더 읽지 않는다."""
    names = set(pats.values())
    found: set = set()
    tail = b""
    with open(path, "rb") as f:
        while True:
            chunk = f.read(SCAN_CHUNK)
            if not chunk:
                return found
            buf = tail + chunk.lower()
            found.update(k for q, k in pats.items() if k not in found and q in buf)
            if found == names:
                return found
            tail = buf[-keep:] if keep > 0 else b""


def scan_iso(iso: Path, cd_real: Path) -> list:
    """iso-tree-scan(prepare 끝 · 상태 파일 전) — ISO 트리 전체의 파일 바이트와 심볼릭 링크 대상 문자열을 ids(cd_real) 로 훑는다.
    돌려주는 값 = w 작업 트리 적중의 꼴 이름 목록(정렬 · 값 아님 · 적중 없으면 빈 목록) — prepare 가 상태 repo_kinds(저장소 보고 R2)로 적고
    scan 이 --repo-kinds 없이 도구 출력 적중을 r2 · leak 으로 가를 때 쓴다(_repo_kinds).
    예외: gpt-home/auth.json 링크 대상(안 A — 실제 인증 파일 실경로) · w/.git/fz-mailmap(R2 — 커밋 객체가 이미 담은 메일을
    log · show · blame 출력에서 가리는 표) · w/.git/objects/** 와 w/.git/fz-alt/<n>/objects/**(압축 객체 · R2 — 링크가 아닌
    폴더일 때만 · 링크면 그 대상 문자열을 훑는다). w 작업 트리 파일(추적 ∪ 미추적 · R2)은 건수만 센다 — SCAN_WORK_MAX 넘는
    파일은 건너뛰고 건너뛴 수를 센다. 그 밖(gpt-home · home · io · work · w/.git 메타데이터 · 이진 포함)에 하나라도 있으면
    die(R_SCAN) — prepare 가 ISO 를 지운다. 건수는 stderr `GPT-ISO-REPO-IDS: files=<훑은 작업 트리 파일 수> hits=<꼴이 든 파일 수>
    skipped=<건너뛴 수>`. ⛔ 값 · 파일 이름은 찍지 않는다 — 적중 자리는 영역 이름(gpt-home · home · w/.git …)만 낸다."""
    pats = ids(cd_real).patterns
    keep = max(len(q) for q in pats) - 1
    root = str(iso)
    files = hits = skipped = 0
    kinds: set = set()
    try:
        for dp, dns, fns in os.walk(root, onerror=_walk_fail):
            rel = os.path.relpath(dp, root)
            parts = [] if rel == "." else rel.split(os.sep)
            if parts == ["w", ".git"] or (len(parts) == 4 and parts[:3] == ["w", ".git", "fz-alt"]):
                dns[:] = [n for n in dns if n != "objects" or os.path.islink(os.path.join(dp, n))]   # 압축 객체(R2) — 링크면 남겨 대상을 본다
            in_work = parts[:1] == ["w"] and parts[1:2] != [".git"]
            area = "w/.git" if parts[:2] == ["w", ".git"] else (parts[0] if parts else ".")
            for n in (*dns, *fns):
                p = os.path.join(dp, n)
                entry = "/".join((*parts, n))
                st = os.lstat(p)
                if stat.S_ISLNK(st.st_mode):
                    if entry == "gpt-home/auth.json":
                        continue   # 안 A — 실제 인증 파일 실경로를 가리키는 링크 하나(links 셀이 따로 단언한다)
                    target = os.fsencode(os.readlink(p)).lower()
                    found = {k for q, k in pats.items() if q in target}
                elif stat.S_ISREG(st.st_mode):
                    if entry == "w/.git/fz-mailmap":
                        continue
                    if in_work and st.st_size > SCAN_WORK_MAX:
                        skipped += 1
                        continue
                    found = _has_ids(p, pats, keep)
                else:
                    continue   # 폴더는 os.walk 가 내려간다 · 소켓 · FIFO · 장치는 열지 않는다
                if in_work:
                    files, hits = files + 1, hits + int(bool(found))
                    kinds |= found
                elif found:
                    die(R_SCAN, f"격리 폴더의 {area} 에 사용자 값(홈 경로 · 계정 낱말 · 메일 꼴)이 있다 — 격리 폴더를 지운다")
    except OSError as e:
        die(R_SCAN, f"격리 폴더를 끝까지 훑지 못했다({type(e).__name__}) — 격리 폴더를 지운다")
    print(f"GPT-ISO-REPO-IDS: files={files} hits={hits} skipped={skipped}", file=sys.stderr, flush=True)
    return sorted(kinds)


def cli_home_dir(cli_home: Optional[str] = None) -> str:
    """실제 CLI 홈 실경로 — 인자 · $CODEX_HOME · <계정 DB 홈>/.codex 차례(prepare · auth-status 가 이 한 판정을 쓴다 — 래퍼 auth-check ·
    독립 런처도 auth-status 를 부른다). 시험 표지(env TEST_NO_REAL_HOME_ENV=1)가 있는데 그 실경로가 <계정 DB 홈>/.codex 실경로와
    같으면(대소문자 무시 — rel_under) 10 test-real-home 이다 — 합성 CODEX_HOME 을 잃은 시험이 실제 CLI 홈의 인증 링크 · config 에 닿기
    전에 멈춘다. 두 실경로만 비교한다(그 안 파일을 열거나 보지 않는다). 표지가 없으면 동작이 같다."""
    home = os.path.realpath(cli_home or os.environ.get("CODEX_HOME") or os.path.join(account_entry().pw_dir, ".codex"))
    if os.environ.get(TEST_NO_REAL_HOME_ENV) == "1" and rel_under(home, os.path.realpath(os.path.join(account_entry().pw_dir, ".codex"))) == "":
        die(R_TEST_REAL_HOME, f"시험 실행({TEST_NO_REAL_HOME_ENV}=1)의 CLI 홈이 실제 CLI 홈으로 풀렸다 — 시험은 합성 CODEX_HOME 을 준다", EXIT_USAGE)
    return home


def auth_status(cli_home: Optional[str] = None) -> bool:
    """격리 호출이 쓸 인증이 있는가 — 실제 CLI 홈의 auth.json 이 일반 파일(링크면 대상)일 때만 참. ISO 는 이 파일을 링크 하나로
    잇는다(안 A) — API 키 env 만 · 자격 증명 저장소 로그인만이면 거짓(18 · 동작 변화). 래퍼 auth-check · 독립 런처 · prepare 가 이
    한 판정을 쓴다(m5 — 세 경로 같은 답). 내용은 읽지 않는다."""
    return os.path.isfile(os.path.join(cli_home_dir(cli_home), "auth.json"))


def prepare(profile: str, cd: str, work_dir: Optional[str] = None, denies=(), cli_home: Optional[str] = None,
            plugin_root: Optional[str] = None, resume_state: Optional[str] = None, session_uuid: Optional[str] = None) -> Path:
    """ISO 를 만들고 상태 파일 경로를 돌려준다. 실패는 IsoFail — 만들던 ISO · 상태 파일은 지웠다.
    순서: 인자 · --deny 와 복제 뿌리(10) → 인증 파일(18 — 사전 검사 11 보다 먼저: GPT 를 쓰지 않는 사용자에게 11 이 18 을
    가리지 않는다) → 홈 출처 · 사전 검사 · 뿌리 검사(11 · ISO 를 만들기 전) → ISO · gpt-home · 가짜 HOME → 사본(w · work) →
    git 정리 → 권한 프로필 → iso-tree-scan → 상태 파일. ⛔ 사본 · git 정리 · 스캔을 건너뛰는 길은 없다 — 그 함수가 실패하면
    prepare 도 실패한다. resume_state(--resume-state)는 session_uuid(--session-uuid · UUID 꼴)와 함께만 받는다(아니면 10). 뿌리 검사
    뒤 ISO 를 만들기 전에 사본을 읽고(없으면 11 resume-legacy · 꼴이 어긋나면 11 resume-mismatch) 뿌리 꼴 · CLI 판을 구한 뒤 이번
    값 · 세션 UUID 와 대조한다(resume_match — 다르면 11 resume-mismatch) · 상태에 사본의 session_uuid 를 옮긴다."""
    if profile not in PROFILES:
        die("usage", "--profile 은 wrapper | independent 다", EXIT_USAGE)
    if not os.path.isdir(cd):
        die("usage", "--cd 가 폴더가 아니다", EXIT_USAGE)
    if work_dir is not None and not os.path.isdir(work_dir):
        die("usage", "--work-dir 가 폴더가 아니다", EXIT_USAGE)
    if (resume_state is None) != (session_uuid is None) or (session_uuid is not None and not UUID_RE.fullmatch(session_uuid)):
        die("usage", "--resume-state 와 --session-uuid(UUID 꼴)는 함께 준다", EXIT_USAGE)
    cd_real = os.path.realpath(cd)
    work_real = os.path.realpath(work_dir) if work_dir is not None else None
    top = git_toplevel(cd_real)
    src_top, cd_prefix = top if top is not None else (cd_real, "")
    # w 밖 WORK_DIR 만 work/ 로 따로 복제한다(w 안이면 w 사본의 일부다)
    work_sep = work_real if work_real is not None and rel_under(work_real, src_top) is None else None
    check_denies(denies, src_top, work_sep)
    if profile == "independent" and work_real is not None and work_real == src_top:
        die(R_DENY_ROOT, "독립 프로필의 --work-dir 가 복제 뿌리와 같다 — 첫 패스 work deny 가 사본 전체를 막는다", EXIT_USAGE)
    cli = cli_home_dir(cli_home)
    auth = os.path.join(cli, "auth.json")
    if not auth_status(cli_home):
        die("auth-missing", "격리 인증 파일 없음", EXIT_OFF)
    homes = home_sources()
    hb = homebrew_prefix()
    tmp = tmpdir_real()
    preflight(tmp, homes, account_words(homes), [s for s in (src_top, work_real) if s],
              [r for r in (hb, *EXTRA_READ_ROOTS) if r])
    roots_guard([r for r in (cd_real, src_top, work_real) if r], homes, cli)
    reap_orphans(tmp)
    resume = read_resume(resume_state) if resume_state is not None else None   # 사본이 없으면 ISO 를 만들기 전에 11 resume-legacy
    iso = None
    done = False
    try:
        iso = make_iso(tmp)
        gh, w = iso / "gpt-home", iso / "w"
        try:
            for d in (gh / "skills", iso / "home", w, iso / "io"):
                d.mkdir(parents=True)
        except OSError:
            die("iso-layout", "격리 폴더 구성 실패")
        try:
            os.symlink(os.path.realpath(auth), gh / "auth.json")   # ⛔ 인증은 링크 하나(안 A) — 내용 복사 · 실제 인증 파일 쓰기 없음
        except OSError:
            die("auth-link", "인증 링크 실패")
        copy_skills(Path(plugin_root) if plugin_root else PLUGIN_ROOT, gh / "skills")
        copy_models_cache(cli, gh)
        fake_home(iso / "home", src_top)
        version = cli_version(iso)
        budget = [0]   # 이 prepare 의 복제 바이트 합 — w · work · alternates 사본이 MAX_COPY_BYTES 하나를 나눠 쓴다
        clone = copy_tree(Path(src_top), w, top is not None, budget)
        if cd_prefix and not (w / cd_prefix).is_dir():   # cd 가 무시되거나 복제할 파일이 없는 하위 폴더 — 사본에 자리가 없다
            die(R_CD_MISSING, "--cd 가 사본에 없다(무시되거나 추적 · 미추적 파일이 없는 하위 폴더) — 그 위 폴더를 --cd 로 준다")
        roots = [{"real": src_top, "iso": str(w), "kind": "git-top" if top is not None else "dir"}]
        work_iso = None
        if work_sep is not None:
            work_iso = str(iso / "work")
            try:
                (iso / "work").mkdir()
            except OSError:
                die("iso-layout", "격리 폴더 구성 실패")
            copy_tree(Path(work_sep), iso / "work", False, budget, WORK_SKIP)
            roots.append({"real": work_sep, "iso": work_iso, "kind": "work-dir"})
            mask_work(iso / "work", roots, ids(Path(cd_real)).patterns)   # D4 — 작업 폴더 사본 가림(원본 불변 · 저장소 사본 w 는 그대로)
        elif work_real is not None:
            rel = rel_under(work_real, src_top)
            work_iso = str(w / rel) if rel else str(w)
        if resume is not None:   # 뿌리 꼴 · CLI 판 · 세션 UUID 까지 이번 값으로 대조한다(다르면 11 — 만들던 ISO 는 finally 가 지운다)
            resume_match(resume, profile, cd_real, work_real, [r["kind"] for r in roots], session_uuid, version)
        if top is not None:
            clean_git(Path(src_top), w, clone, iso, budget)
        deny_rows, deny_recs = map_denies(denies, iso, src_top, work_sep, hb)
        top_lines, blocks, skipped = migrate_config(read_cli_config(cli))
        if skipped:
            note("옮기지 않은 키 " + " · ".join(sorted(skipped)))
        first = work_iso if profile == "independent" and work_iso else None   # 독립 첫 패스 — 작업 폴더 사본을 막는다(cross-open 이 연다)
        text = build_config(iso, profile, hb, claude_rows(w, src_top) + deny_rows + ([first] if first else []), top_lines, blocks)
        try:
            (gh / "config.toml").write_text(text, encoding="utf-8")
        except OSError:
            die("config-write", "격리 config 작성 실패")
        repo_kinds = scan_iso(iso, Path(cd_real))   # 저장소 보고(R2) 꼴 이름 목록(값 아님) — scan 이 --repo-kinds 없이 이 칸을 쓴다
        state = write_state(iso, {
            "version": STATE_VERSION, "profile": profile, "iso": str(iso), "cli_version": version,
            "session_uuid": resume["session_uuid"] if resume is not None else None,
            "cd_real": cd_real, "cd_iso": str(w / cd_prefix) if cd_prefix else str(w),
            "work_real": work_real, "work_iso": work_iso, "work_first_deny": first, "roots": roots, "denies": deny_recs,
            "hb_prefix": hb, "repo_kinds": repo_kinds, "created_by_pid": os.getpid()})
        done = True
        return state
    except IsoFail:
        raise
    except Exception as e:   # 예상 밖 예외도 11 — 메시지는 찍지 않는다(경로가 들 수 있다) · 형 이름만
        raise IsoFail("internal", type(e).__name__) from e
    finally:
        if not done and iso is not None:
            remove_partial(iso)


def cleanup(iso_arg: str) -> None:
    """이 도구가 만든 ISO 만 지운다 — 실경로가 지금 TMPDIR 실경로 바로 아래이고 이름이 fz-gpt-iso.?????? 꼴이며
    gpt-home/(링크 아닌 폴더)이 있을 때 ISO · 상태 파일 · 소유 표지(<상태 파일>.owner)를 지운다. 아니면 아무것도 지우지 않고 10.
    ⛔ prepare 와 같은 TMPDIR 로 부른다 — 부모 확인이 삭제 범위를 TMPDIR 바로 아래로 묶는다(그 밖 — 예: 홈 아래 — 의 같은 꼴
    폴더는 지우지 않는다). 사전 검사를 거치지 않으므로 경로는 찍지 않는다(cmd_cleanup)."""
    d = Path(os.path.realpath(iso_arg)) if iso_arg else None
    if d is None or not ISO_NAME_RE.fullmatch(d.name):
        die("cleanup-refused", "이름이 fz-gpt-iso.?????? 꼴이 아니다 — 아무것도 지우지 않았다", EXIT_USAGE)
    if str(d.parent) != tmpdir_real():
        die("cleanup-refused", "지금 TMPDIR 실경로 바로 아래가 아니다(prepare 와 같은 TMPDIR 로 부른다) — 아무것도 지우지 않았다",
            EXIT_USAGE)
    gh = d / "gpt-home"
    if not d.is_dir() or gh.is_symlink() or not gh.is_dir():
        die("cleanup-refused", "격리 홈(gpt-home/)이 없다 — 이 도구의 격리 폴더가 아니다 · 아무것도 지우지 않았다", EXIT_USAGE)
    state = state_path(d)
    try:
        shutil.rmtree(d)
        for p in (state, owner_path(state)):
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p)
            elif p.exists() or p.is_symlink():
                p.unlink()
    except OSError:
        die("cleanup-failed", "격리 폴더 · 상태 파일 삭제 실패")


def reap_orphans(tmp: str) -> int:
    """tmp 바로 아래 남은 ISO 가운데 ORPHAN_HOURS 넘게 손대지 않은 것을 cleanup 으로 지운다 → 지운 수. --keep-iso 로 남긴 ISO 는 이어
    도는 교차 턴만 지워서, 그 턴이 없으면 인증 링크를 든 채 쌓인다. 손댄 때 = ISO · gpt-home · 상태 파일 · 소유 표지의 가장 늦은
    수정 시각(교차 턴은 gpt-home 에 쓴다). 남기는 것: 내 것이 아닌 폴더 · 링크 · 소유 표지의 프로세스가 살아 있는 ISO · 지우지 못한 것 ·
    옆 상태 파일이 그 폴더를 가리키지 않는 것(이름만 비슷한 사용자 폴더 — fz-gpt-iso.backup).
    ⛔ 지금 호출을 막지 않는다 — 여기서 난 실패는 삼킨다(치우기는 이번 격리의 조건이 아니다)."""
    limit, gone = time.time() - ORPHAN_HOURS * 3600, 0
    try:
        names = sorted(n for n in os.listdir(tmp) if ISO_NAME_RE.fullmatch(n))
    except OSError:
        return 0
    for name in names:
        d = Path(tmp, name)
        st = state_path(d)
        try:
            own = os.lstat(d)
            seen = [own.st_mtime, *(os.lstat(p).st_mtime for p in (d / "gpt-home", st, owner_path(st)) if os.path.lexists(p))]
            if not stat.S_ISDIR(own.st_mode) or own.st_uid != os.getuid() or max(seen) > limit:
                continue
            if json.loads(st.read_text(encoding="utf-8")).get("iso") != str(d):
                continue
            held = _owner_pid(owner_path(st))
            if held is not None and _pid_alive(held):
                continue
            cleanup(str(d))
            gone += 1
        except (OSError, ValueError, AttributeError, IsoFail):   # 상태 파일이 없거나 이 도구의 꼴이 아니어도 남긴다
            continue
    if gone:
        note(f"{ORPHAN_HOURS}시간 넘게 쓰지 않은 격리 폴더 {gone}개를 치웠다")
    return gone


# ── 래퍼 지원(gpt-exec.sh · 독립 런처가 부른다) — 받은 상태 확인 · 소유 표지 · 경로 치환(map · unmap) · 송신 전 검사 · resume 상태
#   사본. 실패는 IsoFail(사유 낱말) — 진단 출력 · 오류 문구 · resume 상태 사본에 실경로 · 계정 · 메일 값을 싣지 않는다(건수 · sha256 ·
#   칸 이름 · 꼴 이름 · 사유 낱말만 — 자료 통로인 map stdout · unmap FILE 은 모듈 docstring 의 예외다). ⛔ 판정 집합은 ids() 뿐이다 —
#   아무 메일 · 아무 홈 꼴을 잡는 일반 캡처 정책을 쓰지 않는다(M4). 하위 명령 본체는 cleanup 처럼 경로 인자(state_arg)를 받아 안에서
#   load_state 를 부른다(같은 프로세스 호출 꼴 하나).
def _abs_str(v) -> bool:
    return isinstance(v, str) and os.path.isabs(v)


def _state_ok(path: Path, data) -> bool:
    """상태 꼴 — version · profile · iso(절대 실경로 · fz-gpt-iso.?????? 이름 · gpt-home/ 이 링크 아닌 폴더) · 상태 파일이 그 ISO 의
    형제(`<ISO 이름>.state.json`) · cd_real(절대) · cd_iso(ISO 안) · work_real · work_iso(없거나 절대) · roots(하나 이상 — real 절대 ·
    iso 는 ISO 안 · kind 문자열). ⛔ 형제 자리를 본다 — resume 상태 사본 · 다른 자리로 옮긴 상태 파일을 상태로 받지 않는다."""
    if not isinstance(data, dict) or data.get("version") != STATE_VERSION or data.get("profile") not in PROFILES:
        return False
    iso = data.get("iso")
    if not _abs_str(iso) or os.path.realpath(iso) != iso or not ISO_NAME_RE.fullmatch(os.path.basename(iso)):
        return False
    gh = Path(iso, "gpt-home")
    if rel_under(str(path), str(state_path(Path(iso)))) != "" or gh.is_symlink() or not gh.is_dir():
        return False
    if not _abs_str(data.get("cd_real")) or not _abs_str(data.get("cd_iso")) or rel_under(data["cd_iso"], iso) in (None, ""):
        return False
    if any(data.get(k) is not None and not _abs_str(data[k]) for k in ("work_real", "work_iso")):
        return False
    roots = data.get("roots")
    return isinstance(roots, list) and bool(roots) and all(
        isinstance(r, dict) and _abs_str(r.get("real")) and _abs_str(r.get("iso")) and isinstance(r.get("kind"), str)
        and rel_under(r["iso"], iso) not in (None, "") for r in roots)


def load_state(state_arg: str) -> tuple:
    """상태 파일 → (실경로, 내용). 못 읽거나 꼴(_state_ok)이 어긋나면 die(R_STATE) — 경로 · 값은 찍지 않는다."""
    path = Path(os.path.realpath(state_arg)) if state_arg else None
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path is not None else None
    except (OSError, ValueError):
        data = None
    if path is None or not _state_ok(path, data):
        die(R_STATE, "상태 파일을 읽지 못했거나 꼴이 맞지 않는다(판 · 프로필 · 격리 폴더 이름 · 형제 자리 · gpt-home · 뿌리)")
    return path, data


def _owner_pid(owner: Path) -> Optional[int]:
    """소유 표지 안 pid 파일 값 — 없거나 못 읽으면 None(다른 쪽이 막 잡는 중이거나 pid 를 쓰기 전에 죽었다)."""
    try:
        return int((owner / "pid").read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return None


def _pid_alive(pid: int) -> bool:
    """pid 프로세스가 살아 있는가 — 0 이하 · 없는 pid 는 거짓 · 권한 오류(다른 사용자 프로세스)는 참(닫힌 쪽)."""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _drop_stale_owner(owner: Path, held: int) -> None:
    """낡은 소유 표지(pid held 프로세스가 없다)를 치운다 — 옆 임시 폴더로 rename 하고(한 쪽만 성공한다) 옮긴 표지의 pid 를 다시
    본다. 판정과 rename 사이에 다른 프로세스가 새로 잡은 표지였으면 되돌리고 die(R_OWNER_BUSY)."""
    grave = Path(tempfile.mkdtemp(prefix=owner.name + ".old.", dir=str(owner.parent)))
    try:
        try:
            os.rename(owner, grave / "o")
        except OSError:
            return   # 다른 쪽이 먼저 치웠다 — 부른 쪽이 다시 잡아 본다
        if _owner_pid(grave / "o") != held:
            with contextlib.suppress(OSError):
                os.rename(grave / "o", owner)
            die(R_OWNER_BUSY, "다른 프로세스가 이 격리 상태의 소유 표지를 잡고 있다")
    finally:
        shutil.rmtree(grave, ignore_errors=True)


def take_owner(state: Path, pid: int) -> None:
    """소유 표지 owner_path(state)(폴더 · 안에 pid 파일)를 mkdir 로 잡는다 — 놓는 명령은 없다(잡은 프로세스가 끝나면 낡은 표지가
    되어 다음 쪽이 치우고 잡는다 · cleanup 이 함께 지운다). 이미 있으면: 같은 pid 가 잡았으면 그대로(재진입) · pid 를 못 읽거나 그
    프로세스가 살아 있으면 die(R_OWNER_BUSY) · 죽었으면 낡은 표지를 치우고 다시 잡는다. 표지가 링크이거나 폴더가 아니면 die(R_STATE).
    살아 있는 격리 상태를 이어받는 쪽은 하나다(D2 — 다른 --out 의 동시 재개).
    ⛔ 닫힌 쪽 잔여: mkdir 뒤 pid 를 쓰기 전에 프로세스가 죽으면 pid 없는 표지가 남아 cleanup 전까지 owner-busy 다(넘겨받지 않는다).
    ⛔ 남은 위험: 낡은 표지를 둘이 함께 치우는 사이 셋째가 새로 잡는 세 갈래 경합(_drop_stale_owner 의 되돌리기가 pid 를 아직 쓰지
    않은 빈 표지를 덮을 수 있다)."""
    owner = owner_path(state)
    for _ in range(3):
        try:
            os.mkdir(owner, 0o700)
        except FileExistsError:
            if owner.is_symlink() or not owner.is_dir():
                die(R_STATE, "소유 표지가 폴더가 아니다")
            held = _owner_pid(owner)
            if held == pid:
                return
            if held is None or _pid_alive(held):
                die(R_OWNER_BUSY, "다른 프로세스가 이 격리 상태의 소유 표지를 잡고 있다")
            _drop_stale_owner(owner, held)
            continue
        try:
            (owner / "pid").write_text(f"{pid}\n", encoding="utf-8")
        except OSError:
            shutil.rmtree(owner, ignore_errors=True)
            die(R_STATE, "소유 표지에 pid 를 쓰지 못했다")
        return
    die(R_OWNER_BUSY, "소유 표지를 잡지 못했다(다른 프로세스와 겨룬다)")


def verify_state(state_arg: str, gpt_home: str, cwd: str, owner_pid: int) -> None:
    """래퍼가 받은 격리 상태(FZ_GPT_ISO_STATE)를 본다(D3) — owner_pid 가 살아 있는 프로세스인지(아니면 10 — 죽은 pid 를 적으면 다음
    쪽이 낡은 표지로 넘겨받아 소유가 둘이 된다) · 상태 꼴(load_state) · gpt_home(CLI 에 줄 CODEX_HOME) 실경로 == <ISO>/gpt-home ·
    작업 폴더 실경로가 ISO 안(ISO 자신은 아니다). 어긋나면 die(R_STATE). 맞으면 소유 표지를 owner_pid 로 잡는다(take_owner — 남이
    잡았으면 owner-busy). ⛔ owner_pid 에 기본값을 두지 않는다 — 래퍼는 자기 pid(`--owner-pid $$` — 명령 치환 하위 셸 안에서도 래퍼
    pid 다)를 준다. 부모 pid 기본값은 명령 치환에서 곧 끝나는 하위 셸을 적어 단일 소유권이 오류 없이 풀린다."""
    if not _pid_alive(owner_pid):
        die("usage", "--owner-pid 가 살아 있는 프로세스가 아니다", EXIT_USAGE)
    path, data = load_state(state_arg)
    iso = data["iso"]
    if not gpt_home or rel_under(os.path.realpath(gpt_home), os.path.join(iso, "gpt-home")) != "":
        die(R_STATE, "CODEX_HOME 실경로가 상태의 격리 홈(<ISO>/gpt-home)이 아니다")
    if not cwd or rel_under(os.path.realpath(cwd), iso) in (None, ""):
        die(R_STATE, "작업 폴더 실경로가 격리 폴더 안이 아니다")
    take_owner(path, owner_pid)


def check_home(home_arg: str) -> None:
    """CODEX_HOME 실경로가 격리 꼴(<부모>/fz-gpt-iso.??????/gpt-home)인데 옆 상태 파일(<부모>/<ISO 이름>.state.json)이 없으면
    die(R_STATUSLESS) — 상태 없이 남은(또는 지워진) 격리 홈으로 CLI 를 부르는 길을 닫는다(D3). 격리 꼴이 아니면 통과한다."""
    real = os.path.realpath(home_arg) if home_arg else ""
    iso = os.path.dirname(real)
    if (os.path.basename(real).casefold() == "gpt-home" and ISO_NAME_RE.fullmatch(os.path.basename(iso).casefold())
            and not state_path(Path(iso)).is_file()):
        die(R_STATUSLESS, "CODEX_HOME 이 격리 꼴(fz-gpt-iso.??????/gpt-home)인데 옆 상태 파일이 없다")


def mask_work(work: Path, roots: list, pats: dict) -> int:
    """D4 — 따로 복제한 작업 폴더 사본(work/)을 가린다(원본 불변). UTF-8 텍스트 파일은 map 표(_map_rows — 뿌리 실경로 · 별칭 → 사본
    경로 · 홈 꼴 → 자리표시)로 바꾸고, JSON 객체 · 배열이면 디코딩한 문자열(키 포함)마다 바꾼다(이스케이프 표기 경로까지 · 바뀐 값이
    없으면 원문 그대로 둔다). 이진 · 디코드 실패 파일은 그대로 둔다 — 남은 꼴은 iso-tree-scan · cross-open 훑기가 11 로 닫는다.
    사본 안 파일 · 폴더 이름(사본 상대 경로)에 판정 집합 꼴이 있으면 die(R_WORK_MASK) · 원문에 자리표시 낱말이 이미 있으면
    die(R_COLLISION)(되돌릴 때 원문 낱말까지 바뀐다 · 문구에 그 파일의 사본 상대 경로 — 이름은 바로 위에서 꼴 검사를 지났다). 메일 꼴은 바꾸지 않는다(map 과 같다 — 스캔이 막는다). → 바꾼 파일 수."""
    pat, repl = _sub_regex(_map_rows({"roots": roots}))
    fn = functools.partial(_apply, pat, repl)
    changed = 0
    for dp, dns, fns in os.walk(work):
        for name in dns + fns:
            if _count_hits(os.fsencode(os.path.relpath(os.path.join(dp, name), work)), pats, {}):
                die(R_WORK_MASK, "작업 폴더 사본의 파일 · 폴더 이름에 판정 집합 꼴이 있다 — 보내지 않는다")
        for name in fns:
            p = Path(dp) / name
            if p.is_symlink() or not p.is_file():
                continue
            try:
                raw = p.read_bytes()
            except OSError:
                die(R_WORK_MASK, "작업 폴더 사본 파일을 읽지 못했다")
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                continue
            found = sum(ph in text for ph in PLACEHOLDERS)
            if found:
                die(R_COLLISION, f"작업 폴더 사본 원문에 자리표시 낱말이 이미 있다({found}종 · {os.path.relpath(p, work)}) — 되돌릴 때 원문 낱말까지 바뀐다"
                                 " · 그 파일을 작업 폴더 밖으로 옮기거나 낱말을 뺀다")
            try:
                obj = json.loads(text)
            except ValueError:
                obj = None
            if isinstance(obj, (dict, list)):
                new = _walk_strings(obj, fn)
                out = text if new == obj else (json.dumps(new, ensure_ascii=False, indent=2 if "\n" in text.strip() else None)
                                               + ("\n" if text.endswith("\n") else ""))
            else:
                out = fn(text)
            if out != text:
                try:
                    _atomic_write(p, out.encode("utf-8"), stat.S_IMODE(os.stat(p).st_mode))
                except OSError:
                    die(R_WORK_MASK, "작업 폴더 사본 파일을 다시 쓰지 못했다")
                changed += 1
    return changed


def deny_check(state_arg: str, denies: list, claudes=()) -> None:
    """deny-check(ISSUE-002) — 독립 런처가 받은 원본 deny(--deny · 저장소 .claude · .fz-work 와 그 링크 대상 실경로)마다 기대 줄을 상태의
    복제 뿌리 기록으로 따로 구해 격리 config 의 deny 줄 집합과 정확히 대조한다. 복제 뿌리(w · 따로 복제한 work) 안이면 사본 경로 ·
    Homebrew 접두 안이면 실경로가 기대 줄이다. 복제 뿌리를 품는 deny 는 줄이 없다(사본 read 가 더 구체적 — 옛 런처와 같다) · 그 밖은
    허용 목록 밖이라 줄이 없다. 단 그 밖인데 ISO · Homebrew 같은 read 뿌리 아래면 die(R_DENY_SET) — 덮인 deny 다. config 의 deny 줄에서
    고정 줄(임시 루트 둘 · gpt-home · Homebrew 거부 하위 · 첫 패스 work deny)을 뺀 집합 ≠ 기대 집합이면 die(R_DENY_SET) — 같은 수 다른
    경로도 걸린다. claudes(저장소 .claude · .fz-work 원본 자리)는 claude_rows 와 같은 뜻 — 있으면(링크 포함) 그 자리의 사본 경로 · 링크면
    대상 실경로가 복제 뿌리 안(뿌리 자신 밖)일 때 그 사본 경로도 기대 줄이다. 오류 문구는 건수만(경로 없음)."""
    _path, data = load_state(state_arg)
    iso = Path(data["iso"])
    roots = [(r["real"], r["iso"]) for r in data.get("roots") or []]
    hb = data.get("hb_prefix")
    expected = set()
    for d in denies:
        real = os.path.realpath(d)
        row = None
        for src, dst in roots:
            rel = rel_under(real, src)
            if rel is not None:
                row = str(Path(dst) / rel) if rel else dst
                break
        if row is None and hb and rel_under(real, hb) is not None:
            row = real
        if row is None and rel_under(real, str(iso)) is not None:
            die(R_DENY_SET, "원본 deny 가 격리 폴더 read 뿌리 아래다 — 덮인 deny")
        if row is None and any(rel_under(src, real) is not None for src, _dst in roots):
            continue   # 복제 뿌리를 품는 deny — 사본 read 가 더 구체적이다(줄 없음)
        if row is not None:
            expected.add(row)
    for c in claudes:
        if not os.path.lexists(c):
            continue
        lp = os.path.join(os.path.realpath(os.path.dirname(os.path.abspath(c))), os.path.basename(c))
        cp = next((str(Path(dst) / rel) for src, dst in roots for rel in (rel_under(lp, src),) if rel), None)
        if cp is None or not os.path.lexists(cp):
            continue   # 사본에 없다(git 이 무시한 자리) — claude_rows 도 줄을 만들지 않고 격리 안에 읽을 것이 없다
        for path in dict.fromkeys((lp, os.path.realpath(c))):
            for src, dst in roots:
                rel = rel_under(path, src)
                if rel:   # 뿌리 자신('')은 넣지 않는다 — 자기 자신을 가리키는 링크면 사본 전체가 막힌다(claude_rows 와 같다)
                    expected.add(str(Path(dst) / rel))
                    break
    fixed = {os.path.realpath(p) for p in TMP_DENIES if os.path.lexists(p)} | {str(iso / "gpt-home")}
    if hb:
        fixed |= {os.path.realpath(os.path.join(hb, sub)) for sub in HB_DENY_SUBS}
    if data.get("work_first_deny"):
        fixed.add(data["work_first_deny"])
    try:
        text = (iso / "gpt-home" / "config.toml").read_text(encoding="utf-8")
    except OSError:
        die(R_DENY_SET, "격리 config 를 읽지 못했다")
    actual = set()
    for ln in text.split("\n"):
        m = re.fullmatch(r'("(?:[^"\\]|\\.)*") = "deny"', ln)
        if m:
            actual.add(json.loads(m.group(1)))
    actual -= fixed
    if actual != expected:
        die(R_DENY_SET, f"원본 deny 로 다시 구한 사본 deny {len(expected)}줄 ≠ 격리 config 의 deny {len(actual)}줄"
                        f"(기대에만 {len(expected - actual)} · config 에만 {len(actual - expected)})")


def cross_open(state_arg: str) -> None:
    """cross-open(D5 · ISSUE-003) — 독립 ISO 의 교차 턴(verify-cross resume) 전에 부른다: 따로 복제한 work/ 를 원본에서 다시 복사하고
    (첫 패스 뒤 Claude 가 쓴 파일이 들어간다) 가린 뒤(mask_work — prepare 와 같은 가림) 남은 꼴을 판정 집합(ids)으로 훑어 적중 ·
    판정할 수 없는 파일이 있으면 11(R_CROSS — 보내지 않는다) · 격리 config 에서 첫 패스 work deny 줄(상태 work_first_deny)을 지운다. 독립 프로필 상태만(아니면 11) ·
    첫 패스 deny 가 없으면(작업 폴더 없음) 할 일 없이 통과 · 그 줄이 이미 없으면(열림) 다시 복사 · 훑기만 · 둘 이상이면 11.
    저장소 사본(w) 안 작업 폴더는 다시 복사하지 않는다(사본 시점 그대로 열린다)."""
    _path, data = load_state(state_arg)
    if data.get("profile") != "independent":
        die(R_STATE, "교차 턴 열기는 독립 프로필 상태만 받는다")
    first = data.get("work_first_deny")
    if not first:
        return
    iso = Path(data["iso"])
    work_real = data.get("work_real")
    if first == str(iso / "work") and work_real:
        try:
            shutil.rmtree(iso / "work")
            (iso / "work").mkdir()
        except OSError:
            die(R_CROSS, "작업 폴더 사본을 다시 만들지 못했다")
        copy_tree(Path(work_real), iso / "work", False, [0], WORK_SKIP)
    pats = ids(Path(data["cd_real"])).patterns
    if first == str(iso / "work") and work_real:
        mask_work(iso / "work", data["roots"], pats)   # D4 — 첫 패스 뒤 쓴 파일도 같은 가림
    blobs, bad = _read_inputs([first], False)
    hits = sum(_count_hits(b, pats, {}) for b in blobs)
    if bad or hits:
        die(R_CROSS, f"작업 폴더 사본에 판정 집합 적중 {hits}건 · 판정할 수 없는 파일 {bad}건 — 교차 턴을 열지 않는다")
    cfg = iso / "gpt-home" / "config.toml"
    try:
        lines = cfg.read_text(encoding="utf-8").split("\n")
    except OSError:
        die(R_CROSS, "격리 config 를 읽지 못했다")
    row = f'{json.dumps(first, ensure_ascii=False)} = "deny"'
    at = [i for i, ln in enumerate(lines) if ln == row]
    if len(at) > 1:
        die(R_CROSS, "격리 config 에 첫 패스 work deny 줄이 둘 이상이다")
    if at:
        del lines[at[0]]
        try:
            _atomic_write(cfg, "\n".join(lines).encode("utf-8"), 0o600)
        except OSError:
            die(R_CROSS, "격리 config 를 다시 쓰지 못했다")


def _alias_forms(p: str) -> list:
    """실경로와 같은 자리의 별칭 꼴 — /private/{var,tmp,etc} 아래는 /private 을 뗀 꼴(/var · /tmp · /etc — macOS 고정 링크)도 같은
    자리다. map 은 두 꼴 모두 같은 사본으로 · unmap 은 사본의 두 꼴 모두 정규 실경로로 바꾼다(ISSUE-011)."""
    parts = _parts(p)
    return [p, p[len("/private"):]] if len(parts) >= 2 and parts[0] == "private" and parts[1] in ("var", "tmp", "etc") else [p]


def _sub_regex(rows: list):
    """치환 표 [(꼴, 바꿀 값 | 함수, 경로 경계, 대소문자 무시)] → (정규식, 그룹 이름 → 바꿀 값). 같은 꼴(대소문자 무시 행은 소문자
    기준)은 앞 행만 남기고 긴 꼴부터 잇는다 — 한 자리에서 더 긴 꼴이 이기고(뿌리 > 홈 > 계정 낱말) · 한 번 훑기라 바꾼 값을 다시
    바꾸지 않는다. 경로 경계 행은 PATH_LEFT · PATH_RIGHT 로 감싼다."""
    seen, alts = set(), []
    for form, value, bounded, fold in rows:
        key = (form.lower() if fold else form, fold)
        if form and key not in seen:
            seen.add(key)
            alts.append((form, value, bounded, fold))
    alts.sort(key=lambda r: -len(r[0]))
    parts, repl = [], {}
    for i, (form, value, bounded, fold) in enumerate(alts):
        body = PATH_LEFT + re.escape(form) + PATH_RIGHT if bounded else re.escape(form)
        parts.append(f"(?P<g{i}>(?i:{body}))" if fold else f"(?P<g{i}>{body})")
        repl[f"g{i}"] = value
    return re.compile("|".join(parts)), repl


def _apply(pat, repl: dict, text: str) -> str:
    """_sub_regex 표로 한 번 훑어 바꾼다 — 바꿀 값이 함수면 적중 글자를 넘겨 받은 값으로(account 꼴)."""
    def one(m) -> str:
        v = repl[m.lastgroup]
        return v(m.group(0)) if callable(v) else v
    return pat.sub(one, text)


def _user_word(hit: str) -> str:
    """account 꼴 적중 → 맞는 접두(ACCOUNT_PREFIXES · 원문 대소문자 그대로)는 두고 계정 낱말만 @FZUSER@. 접두 길이를 가정하지 않고
    상수에서 찾는다(ids 와 같은 접두 목록)."""
    low = hit.lower()
    n = next(len(p) for p in ACCOUNT_PREFIXES if low.startswith(p.lower()))
    return hit[:n] + PLACEHOLDERS[3]


def _map_rows(state: dict) -> list:
    """map 치환 표 — ① 뿌리(roots) 실경로 · /private 별칭 꼴 → 그 사본 경로(경로 경계) ② 홈 꼴(home_forms — ids 판정 집합의 메일
    밖 꼴과 같은 목록 · 같은 홈 출처): path · pct → @FZHOME@ · slug → @FZHOMESLUG@ · account → 낱말만 @FZUSER@ — ids 와 같은 부분
    일치이고 경로 문맥 꼴뿐이라 경로 밖 맨 낱말(프로젝트 이름과 같을 수 있다)은 남는다 ③ 홈의 앞 '/' 뗀 꼴(상대 경로 · 목록 속 홈)
    → @FZHOMEREL@(경로 경계). 모두 대소문자 무시(ids 도 소문자로 대조한다). 메일 꼴은 바꾸지 않는다 — 송신 전 검사(preflight)가
    막는다. ids() 를 부르지 않는다(메일용 git 하위 프로세스를 띄우지 않는다)."""
    home, rel, slug = PLACEHOLDERS[:3]
    homes = home_candidates(skip_iso_home=True)
    rows = [(f, r["iso"], True, True) for r in state["roots"] for f in _alias_forms(r["real"])]
    by_kind = {"path": home, "pct": home, "slug": slug, "account": _user_word}
    rows += [(form, by_kind[kind], False, True) for form, kind in home_forms(homes)]
    rows += [(h.lstrip("/"), rel, True, True) for h in homes]
    return rows


def _unmap_rows(state: dict) -> list:
    """unmap 치환 표 — 뿌리 사본 경로 · /private 별칭 꼴 → 정규 실경로(경로 경계 · 대소문자 무시) · 자리표시 → 정규 값(글자 그대로):
    @FZHOME@ = 계정 DB 홈 실경로 · @FZHOMEREL@ = 그 앞 '/' 뗀 꼴 · @FZHOMESLUG@ = home_slug(그 홈) · @FZUSER@ = 계정 DB 이름. 원문
    표기(별칭 · %인코딩 · 두 번째 홈) 복원은 계약 밖이다(ISSUE-011)."""
    home, rel, slug, user = PLACEHOLDERS
    h = home_candidates(skip_iso_home=True)[0]
    rows = [(f, r["real"], True, True) for r in state["roots"] for f in _alias_forms(r["iso"])]
    rows += [(home, h, False, False), (rel, h.lstrip("/"), False, False), (slug, home_slug(h), False, False),
             (user, account_entry().pw_name, False, False)]
    return rows


def map_text(state_arg: str, text: str) -> str:
    """map — 상태(load_state)를 읽고 · 원문에 자리표시 낱말이 이미 있으면 die(R_COLLISION)(되돌릴 때 원문 낱말까지 바뀐다) · 아니면
    _map_rows 표로 한 번 훑어 바꾼다."""
    _path, state = load_state(state_arg)
    found = sum(p in text for p in PLACEHOLDERS)
    if found:
        die(R_COLLISION, f"원문에 자리표시 낱말이 이미 있다({found}종) — 되돌릴 때 원문 낱말까지 바뀐다")
    pat, repl = _sub_regex(_map_rows(state))
    return _apply(pat, repl, text)


def _walk_strings(o, fn):
    """JSON 값의 문자열(키 포함)마다 fn — 그 밖 값은 그대로."""
    if isinstance(o, str):
        return fn(o)
    if isinstance(o, list):
        return [_walk_strings(v, fn) for v in o]
    if isinstance(o, dict):
        return {fn(k): _walk_strings(v, fn) for k, v in o.items()}
    return o


def _atomic_write(path: Path, data: bytes, mode: int) -> None:
    """같은 폴더의 임시 이름에 쓰고 rename 한다 — 읽는 쪽은 옛 내용이나 새 내용만 본다(반쯤 쓴 파일이 없다). 실패면 임시 파일을
    지우고 OSError 를 그대로 던진다."""
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, str(path))
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def unmap_file(state_arg: str, file_arg: str) -> None:
    """unmap — 상태(load_state)를 읽고 FILE 의 사본 경로 · 자리표시를 _unmap_rows 표로 되돌려 제자리에 원자적으로 쓴다(권한 유지).
    JSON(객체 · 배열)이면 디코딩한 문자열(키 · 값)마다 바꾸고 다시 직렬화한다(따옴표 · 역슬래시가 든 경로를 이스케이프 꼴로 놓치지
    않는다) · 아니면 글 전체를 바꾼다. 읽기 · 쓰기 실패는 die(R_UNMAP_IO)."""
    _path, state = load_state(state_arg)
    pat, repl = _sub_regex(_unmap_rows(state))
    fn = functools.partial(_apply, pat, repl)
    path = Path(file_arg)
    try:
        raw = path.read_bytes()
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except OSError:
        die(R_UNMAP_IO, "unmap 대상 파일을 읽지 못했다")
    text = raw.decode("utf-8", "surrogateescape")
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, (dict, list)):
        out = json.dumps(_walk_strings(obj, fn), ensure_ascii=False, indent=2 if "\n" in text.strip() else None)
        out += "\n" if text.endswith("\n") else ""
    else:
        out = fn(text)
    try:
        _atomic_write(path, out.encode("utf-8", "surrogateescape"), mode)
    except OSError:
        die(R_UNMAP_IO, "unmap 결과를 쓰지 못했다")


def _read_inputs(paths: list, skip_missing: bool) -> tuple:
    """송신 전 검사 파일 입력 → (본문 바이트 목록, 판정할 수 없는 입력 수). 폴더면 그 아래 일반 파일 전부(링크 파일은 대상 본문) ·
    그 아래 폴더 링크는 내려가지 않고 판정할 수 없는 입력으로 센다(사본은 링크를 대상 문자열 그대로 만든다 — 호스트 CLI 가 따라가
    읽을 본문이 검사 밖이 된다) · 없는 자리는 skip_missing(autoload — 자동 로드 후보 자리는 없을 수 있다)일 때만 건너뛰고 그 밖
    종류는 센다(보낼 입력을 잘못 짚었다) · 일반 파일이 아닌 것(깨진 링크 · FIFO · 장치)은 열지 않는다(열면 막힐 수 있다) · 못 읽은
    파일 · 폴더는 센다 — 부른 쪽이 닫는다(판정할 수 없으면 보내지 않는다)."""
    blobs, bad = [], [0]

    def fail(_e: OSError) -> None:
        bad[0] += 1

    for p in paths:
        files = []
        if os.path.isdir(p):
            for dp, dns, fns in os.walk(p, onerror=fail):
                bad[0] += sum(1 for n in dns if os.path.islink(os.path.join(dp, n)))   # 폴더 링크 — 내려가지 않으니 판정할 수 없다
                files += [os.path.join(dp, n) for n in fns]
        elif os.path.lexists(p):
            files.append(p)
        elif not skip_missing:
            bad[0] += 1
        for f in files:
            if not os.path.isfile(f):
                continue
            try:
                with open(f, "rb") as fh:
                    blobs.append(fh.read())
            except OSError:
                bad[0] += 1
    return blobs, bad[0]


@functools.lru_cache(maxsize=4096)
def _fold(b: bytes) -> bytes:
    """대조 꼴 — UTF-8 로 풀어(못 푸는 바이트는 그대로 · surrogateescape) NFC 정규화 + 유니코드 대소문자 접기(str.casefold) 한 바이트."""
    return unicodedata.normalize("NFC", b.decode("utf-8", "surrogateescape")).casefold().encode("utf-8", "surrogateescape")


def _count_hits(blob: bytes, pats: dict, counts: dict) -> int:
    """blob 의 판정 집합(ids patterns — 소문자 바이트 꼴 → 꼴 이름) 적중을 꼴 이름별로 counts 에 더하고 합을 돌려준다. 대조는 양쪽을 _fold
    (NFC · casefold — 합성 · 분해 철자와 비ASCII 대문자도 같다) 한 부분 일치다 — 송신 전 검사(send_check) · 사후 송신 스캔(scan) · 자동 로드 시험 · 실호출 증거가 이 한 곳을 쓴다(M4 — 판정 규칙
    한 곳). 글에 '%' 가 있으면 %인코딩을 푼 꼴(더 풀리지 않을 때까지 · 최대 COUNT_DECODE_ROUNDS 번)도 대조한다 — 일부 마디만 인코딩한
    file URL 같은 꼴은 열거한 두 pct 꼴에 맞지 않는다. 꼴마다 원문 · 푼 꼴 중 많은 쪽 수를 센다(같은 자리를 두 번 세지 않는다)."""
    total = 0
    forms = [_fold(blob)]
    for _ in range(COUNT_DECODE_ROUNDS):
        if b"%" not in forms[-1]:
            break
        dec = _fold(urllib.parse.unquote_to_bytes(forms[-1]))
        if dec == forms[-1]:
            break
        forms.append(dec)
    for q, name in pats.items():
        fq = _fold(q)
        n = max(f.count(fq) for f in forms)
        if n:
            counts[name] = counts.get(name, 0) + n
            total += n
    return total


def send_check(state_arg: str, kind: str, files: list, values: list, use_env: bool) -> None:
    """송신 전 검사(D3 ⓐ~ⓕ) — 파일 본문(_read_inputs) · 값 · (use_env 면) os.environ 의 값에 판정 집합(ids(상태의 cd_real)) 꼴이
    하나라도 있으면 die(`preflight-<kind>`) · 판정할 수 없는 입력(_read_inputs 가 센 것)이 있어도 같은 사유다. 대조는 _count_hits
    (NFC · casefold 부분 일치). kind env 는 use_env 또는 values(래퍼가 넘기는 CLI env 값)와 함께만 받는다(아니면 10 — 볼 env 없이 inputs=0 으로 통과하지 않는다) · autoload 밖 종류는 볼
    입력이 0이면 10(래퍼가 입력을 빠뜨린 채 검사를 통과시키지 않는다). 오류 문구는
    꼴 이름(path · pct · slug · account · email)별 건수만 · 통과면 stderr `GPT-ISO-PREFLIGHT: kind=<kind> inputs=<수> hits=0`.
    ⛔ 함수 preflight(TMPDIR 사전 검사)와 다르다 — 하위 명령 이름만 preflight 다."""
    if kind not in SEND_KINDS:
        die("usage", "--kind 는 " + " | ".join(SEND_KINDS) + " 다", EXIT_USAGE)
    if kind == "env" and not use_env and not values:
        die("usage", "--kind env 는 --env(이 프로세스 env 의 값) 또는 --value(넘길 env 값)와 함께 준다", EXIT_USAGE)
    _path, data = load_state(state_arg)
    pats = ids(Path(data["cd_real"])).patterns
    blobs, bad = _read_inputs(files, kind == "autoload")
    blobs += [os.fsencode(v) for v in values]
    if use_env:
        blobs += [os.fsencode(v) for v in os.environ.values()]
    if not blobs and kind != "autoload":   # ⛔ 볼 입력이 없으면 통과하지 않는다 — 래퍼가 입력을 빠뜨리면 검사 없이 보내는 길이 된다(자동 로드 자리만 없을 수 있다)
        die("usage", f"--kind {kind} 에 볼 입력이 없다(--file · --value) — 입력이 있을 때만 부른다", EXIT_USAGE)
    counts: dict = {}
    for b in blobs:
        _count_hits(b, pats, counts)
    reason = f"preflight-{kind}"
    if bad:
        die(reason, f"판정할 수 없는 입력 {bad}건 — 보내지 않는다")
    if counts:
        detail = " ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        die(reason, f"판정 집합 적중 {sum(counts.values())}건({detail}) — 보내지 않는다")
    print(f"GPT-ISO-PREFLIGHT: kind={kind} inputs={len(blobs)} hits=0", file=sys.stderr, flush=True)


def _sha(path: Optional[str]) -> Optional[str]:
    """실경로의 sha256(16진) — resume 상태 사본은 실경로 대신 이것만 담는다(m3). None 은 None."""
    return hashlib.sha256(os.fsencode(path)).hexdigest() if path is not None else None


def export_resume(state_arg: str, out_arg: str, session_uuid: Optional[str] = None) -> None:
    """resume 상태 사본(`${OUT}.iso.json`)을 쓴다 — RESUME_KEYS 칸만: 판 · 세션 UUID(session_uuid · 없으면 상태의 것 — 둘 다 있고
    다르면 die(R_RESUME_MISMATCH) · 둘 다 없거나 UUID 꼴이 아니면 10) · profile · cd · work 실경로 sha256 · CLI 판 · roots 의 kind.
    ⛔ 실경로 · 계정 · 메일 칸이 없다(m3). 같은 자리의 임시 이름에 쓰고 rename 한다(원자 쓰기 — 동시 resume 이 반쯤 쓴 사본을 읽지
    않는다). 쓰기 실패는 die(R_RESUME_WRITE)."""
    _path, data = load_state(state_arg)
    held = data.get("session_uuid")
    uuid = session_uuid if session_uuid is not None else held
    if not isinstance(uuid, str) or not UUID_RE.fullmatch(uuid):
        die("usage", "세션 UUID 가 없거나 UUID 꼴이 아니다 — --session-uuid 로 준다", EXIT_USAGE)
    if isinstance(held, str) and held.lower() != uuid.lower():
        die(R_RESUME_MISMATCH, "세션 UUID 가 상태의 것(앞 resume 사본에서 옮긴 값)과 다르다")
    doc = {"version": RESUME_VERSION, "session_uuid": uuid.lower(), "profile": data["profile"], "cd_sha256": _sha(data["cd_real"]),
           "work_sha256": _sha(data.get("work_real")), "cli_version": data.get("cli_version"),
           "roots": [{"kind": r["kind"]} for r in data["roots"]]}
    try:
        _atomic_write(Path(out_arg), (json.dumps(doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8"), 0o600)
    except OSError:
        die(R_RESUME_WRITE, "resume 상태 사본을 쓰지 못했다")


def read_resume(path_arg: str) -> dict:
    """resume 상태 사본(export-resume) → 내용. 없으면 die(R_RESUME_LEGACY) — 격리 전에 만든 세션이다(앞 턴 기록이 실경로 cwd 를
    담고 송신 전 · 사후 검사가 그것을 보지 않는다). 못 읽거나 꼴이 어긋나면(RESUME_KEYS 밖 칸 · 값 꼴) die(R_RESUME_MISMATCH)."""
    try:
        data = json.loads(Path(path_arg).read_text(encoding="utf-8"))
    except FileNotFoundError:
        die(R_RESUME_LEGACY, "resume 상태 사본이 없다 — 격리 전에 만든 세션은 이어 가지 않는다(새로 시작한다)")
    except (OSError, ValueError):
        data = None

    def hexes(v, nullable: bool) -> bool:
        return (nullable and v is None) or (isinstance(v, str) and SHA256_RE.fullmatch(v) is not None)

    ok = (isinstance(data, dict) and set(data) == set(RESUME_KEYS) and data["version"] == RESUME_VERSION
          and isinstance(data["session_uuid"], str) and UUID_RE.fullmatch(data["session_uuid"]) is not None
          and data["profile"] in PROFILES and hexes(data["cd_sha256"], False) and hexes(data["work_sha256"], True)
          and (data["cli_version"] is None or isinstance(data["cli_version"], str))
          and isinstance(data["roots"], list)
          and all(isinstance(r, dict) and set(r) == {"kind"} and isinstance(r["kind"], str) for r in data["roots"]))
    if not ok:
        die(R_RESUME_MISMATCH, "resume 상태 사본의 꼴이 맞지 않는다")
    return data


def resume_match(resume: dict, profile: str, cd_real: str, work_real: Optional[str], kinds: list, session_uuid: str,
                 version: Optional[str]) -> None:
    """resume 상태 사본(read_resume)을 이번 prepare 가 다시 구한 값과 대조한다 — profile · cd · work 실경로 sha256 · roots 의 kind ·
    CLI 판 · 세션 UUID(늘 대조한다 — 같은 cd · work 로 만든 옆 사본을 바꿔 넣는 교차 대입을 막는다). 다른 칸이 있으면
    die(R_RESUME_MISMATCH) — 칸 이름만 싣는다(값은 찍지 않는다)."""
    diff = [name for name, same in (
        ("profile", resume["profile"] == profile),
        ("cd", resume["cd_sha256"] == _sha(cd_real)),
        ("work", resume["work_sha256"] == _sha(work_real)),
        ("roots", resume["roots"] == [{"kind": k} for k in kinds]),
        ("cli", resume["cli_version"] == version),
        ("session", resume["session_uuid"].lower() == session_uuid.lower())) if not same]
    if diff:
        die(R_RESUME_MISMATCH, f"resume 상태 사본이 이번 호출과 다르다({','.join(diff)}) — 이어 가지 않는다")


# ── 사후 송신 스캔(scan · D2 · D3) — 이번 호출 rollout 에서 모델로 간 항목의 판정 집합(ids) 적중 수 · 도구 호출 수 · 지정 파일 읽기
#   성공 출력 수 · turn cwd 를 센다. ⛔ 결과에 값 · 경로를 싣지 않는다(건수 · sha256 · 꼴 이름만) · 판정 집합은 ids() 뿐이고 대조는
#   _count_hits 한 곳이다(M4). 기록 꼴(줄마다 {type, payload} · response_item 의 message · agent_message · *_call · *_output ·
#   turn_context 의 cwd · permission_profile)은 저장소의 rollout 판독기(ab_ledger_gpt.scan_gpt_rollouts · gpt_independent.sh 감사 ·
#   gpt-exec.sh calls_row)와 같다. ⛔ 읽지 못했거나 모르는 모양인 기록 · turn 문맥 없는 판독 창을 0 건으로 통과시키지 않는다(11 scan-input).
def _strings(o) -> list:
    """JSON 값의 문자열(dict 키 포함)을 차례로 모은 목록 — 순회는 _walk_strings 그대로다(그 밖 값은 건너뛴다)."""
    out: list = []
    _walk_strings(o, lambda s: out.append(s) or s)
    return out


def _blob(o) -> bytes:
    """JSON 값의 문자열을 줄바꿈으로 이은 바이트 — 판정 꼴 대조용(ids 꼴과 같은 utf-8 · surrogateescape)."""
    return "\n".join(_strings(o)).encode("utf-8", "surrogateescape")


def _rollout_records(raw: bytes, reason: str) -> list:
    """rollout 바이트 → [(type, payload)]. 빈 줄은 건너뛴다. JSON 이 아닌 줄 · type 이 문자열이 아니거나 payload 가 dict 가 아닌 기록이
    하나라도 있으면 die(reason) — 판정할 수 없다(못 읽은 기록을 0 건으로 읽지 않는다 · ab_ledger_gpt.scan_gpt_rollouts 의 형식 위반
    규칙과 같은 꼴)."""
    recs, bad = [], 0
    for line in raw.split(b"\n"):
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except ValueError:
            r = None
        if isinstance(r, dict) and isinstance(r.get("type"), str) and isinstance(r.get("payload"), dict):
            recs.append((r["type"], r["payload"]))
        else:
            bad += 1
    if bad:
        die(reason, f"rollout 에 읽지 못했거나 모르는 모양인 기록 {bad}개 — 판정할 수 없다")
    return recs


def _model_items(typ: str, p: dict) -> list:
    """기록 하나 → 모델로 가는 항목 [("input" | "output", 값)]. 입력 = response_item message 의 INPUT_ROLES 역할 · 하위 에이전트가 낸
    agent_message(author 가 ROOT_AGENT 가 아닌 것 — 주 모델 문맥에 들어간다 · gpt-exec.sh calls_row · gpt_independent.sh 감사의 자식 결과
    꼴 · author 가 없으면 입력으로 센다) · INPUT_RECORDS 기록(additional_tools · world_state — host_skills 본문 포함) 통째 · 다른 기록
    (session_meta · turn_context 등)은 그 이름 칸과 host_skills 칸만. 출력 = response_item 의 `*_output`(이번 턴 도구 출력). assistant
    메시지 · reasoning · 도구 호출 인자 · 주 세션이 낸 agent_message 는 모델이 낸 것이라 세지 않는다 · event_msg 는 화면 사건(메시지 ·
    도구 출력의 사본)이라 세지 않는다."""
    if typ == "response_item":
        pt = p.get("type")
        if (pt == "message" and p.get("role") in INPUT_ROLES) or (pt == "agent_message" and p.get("author") != ROOT_AGENT):
            return [("input", p)]
        if isinstance(pt, str) and pt.endswith("_output"):
            return [("output", p)]
        return []
    if typ in INPUT_RECORDS:
        return [("input", p)]
    if typ == "event_msg":
        return []
    return [("input", p[k]) for k in (*INPUT_RECORDS, "host_skills") if k in p]


def _hit_counts(recs: list, pats: dict) -> tuple:
    """기록 → (꼴 이름별 적중 {"input": {...}, "output": {...}}, 항목 수 {"input": n, "output": n}) — _model_items 항목마다 _count_hits.
    scan 과 자동 로드 시험의 사후 검사가 함께 쓴다."""
    kinds: dict = {"input": {}, "output": {}}
    items = {"input": 0, "output": 0}
    for typ, p in recs:
        for where, item in _model_items(typ, p):
            items[where] += 1
            _count_hits(_blob(item), pats, kinds[where])
    return kinds, items


def _call_text(p: dict) -> str:
    """도구 호출 기록의 명령 글 — custom_tool_call input · function_call arguments · 그 밖(local_shell_call action 등)은 JSON 꼴."""
    for k in ("input", "arguments"):
        if isinstance(p.get(k), str):
            return p[k]
    return json.dumps(p.get("action"), ensure_ascii=False)


def _output_ok(out) -> bool:
    """도구 출력이 성공인가 — 종료 코드 꼴(EXIT_CODE_RE)이 하나 이상 있고 모두 0 일 때만. 꼴이 없으면 성공으로 세지 않는다(닫힌 쪽)."""
    text = out if isinstance(out, str) else "\n".join(_strings(out))
    codes = EXIT_CODE_RE.findall(text)
    return bool(codes) and all(int(c) == 0 for c in codes)


def _read_patterns(path: str, cd_iso: str) -> list:
    """--require-read 경로의 대조 정규식 — 준 글 그대로 · (절대이고 cd 사본 아래면) cd 사본 기준 상대 꼴. 경로 경계(PATH_LEFT ·
    PATH_RIGHT)로 감싸 a.md 가 ba.md · a.md.bak 에 맞지 않게 하고, 상대 꼴은 '/' 바로 뒤(다른 폴더 아래 같은 이름)도 뺀다('./' 머리는
    받는다). 명령 종류는 보지 않는다(ls 도 센다) — 그 경로를 담은 성공 호출을 센다."""
    forms = [path]
    if os.path.isabs(path):
        rel = rel_under(path, cd_iso)
        if rel:
            forms.append(rel)
    out = []
    for f in dict.fromkeys(x for x in forms if x):
        head = PATH_LEFT if f.startswith("/") else PATH_LEFT + "(?<!/)(?:[.]/)?"
        out.append(re.compile(head + re.escape(f) + PATH_RIGHT))
    return out


def _repo_kinds(arg: Optional[str], data: dict) -> set:
    """저장소 보고(R2)의 꼴 이름 집합 — arg(--repo-kinds 파일: JSON 배열 또는 공백 · 쉼표로 가른 낱말)가 있으면 그 파일 · 없으면 상태(data)의
    repo_kinds(prepare 의 scan_iso 가 적은 작업 트리 적중 꼴 이름 목록). 칸이 없는 상태(이 칸 전에 만든 상태)면 빈 집합 — 모든 도구 출력
    적중이 leak 이다(닫힌 쪽). 파일을 못 읽거나 목록이 아니거나 ID_KINDS 밖 낱말이면 die(R_SCAN_INPUT)."""
    if arg is None:
        words, label = data.get("repo_kinds", []), "상태의 repo_kinds"
    else:
        try:
            text = Path(arg).read_text(encoding="utf-8")
        except (OSError, ValueError):
            die(R_SCAN_INPUT, "--repo-kinds 파일을 읽지 못했다")
        try:
            words = json.loads(text)
        except ValueError:
            words = text.replace(",", " ").split()
        label = "--repo-kinds"
    if not isinstance(words, list) or not all(isinstance(w, str) and w in ID_KINDS for w in words):
        die(R_SCAN_INPUT, label + " 는 꼴 이름(" + " · ".join(ID_KINDS) + ") 목록이다")
    return set(words)


def post_scan(state_arg: str, rollout_arg: str, since_bytes: int = 0, require_read=(), repo_kinds_arg: Optional[str] = None, turn_from=()) -> dict:
    """scan — rollout 의 since_bytes 뒤 기록(이번 호출분 — 래퍼가 재개 전에 잰 바이트 기준과 같은 판독)에서 모델로 가는 항목
    (_model_items)의 판정 집합(ids(상태의 cd_real)) 적중을 입력 · 도구 출력 따로 꼴 이름별로 센다(_hit_counts) · 도구 호출 수
    (response_item `*_call`) · require_read 파일마다 그 경로(_read_patterns — 경로 경계)를 담은 호출의 성공 출력 수(call_id 로 짝짓는다 ·
    _output_ok) · turn_context cwd 가 모두 ISO 안(ISO 자신은 아니다)인지. 도구 출력 적중은 꼴 이름이 저장소 보고(_repo_kinds — --repo-kinds
    파일 · 없으면 상태의 repo_kinds · R2)에 있으면 r2 · 없던 꼴이면 leak 이다. 판독 창에 turn_context 가 없을 때만 turn_from(같은 세션의
    review 하위 rollout)의 turn_context 로 판정한다(turn_source = own | turn-from — review 주 rollout 꼴). 결과 dict 는 건수 · sha256 · 꼴
    이름만 담는다(값 · 경로 없음). 12 판정은 post_scan_verdict 가 한다. since_bytes 가 음수면 10 · rollout 크기를 넘거나 줄 경계가
    아니거나(다른 rollout) · 못 읽거나 · 읽지 못했거나 모르는 모양인 기록이 있거나(turn_from 포함) · turn_context 가 끝내 없으면(빈 창 ·
    잘못 짚은 rollout) die(R_SCAN_INPUT)."""
    if since_bytes < 0:
        die("usage", "--since-bytes 는 0 이상이다", EXIT_USAGE)
    _path, data = load_state(state_arg)
    repo = _repo_kinds(repo_kinds_arg, data)   # 인자가 없으면 상태의 저장소 보고(prepare)
    try:
        raw = Path(rollout_arg).read_bytes()
    except OSError:
        die(R_SCAN_INPUT, "rollout 을 읽지 못했다")
    if since_bytes > len(raw) or (since_bytes and raw[since_bytes - 1:since_bytes] != b"\n"):
        die(R_SCAN_INPUT, "--since-bytes 가 rollout 크기를 넘거나 줄 경계가 아니다 — 재개 전 기준과 다른 rollout 이다")
    recs = _rollout_records(raw[since_bytes:], R_SCAN_INPUT)
    tcs = [p for typ, p in recs if typ == "turn_context"]
    turn_source = "own"
    if not tcs and turn_from:   # review 주 rollout 꼴 — turn 문맥이 review 하위 rollout 에만 있다(gpt-exec.sh calls_row 의 review_tc 꼴)
        turn_source = "turn-from"
        for f in turn_from:
            try:
                extra = Path(f).read_bytes()
            except OSError:
                die(R_SCAN_INPUT, "--turn-from rollout 을 읽지 못했다")
            tcs += [p for typ, p in _rollout_records(extra, R_SCAN_INPUT) if typ == "turn_context"]
    if not tcs:
        die(R_SCAN_INPUT, "판독 창(--since-bytes 뒤)에 turn 문맥이 없다 — 이번 호출분이 아니거나 rollout 을 잘못 짚었다(빈 창을 0 건으로 통과시키지 않는다)")
    kinds, items = _hit_counts(recs, ids(Path(data["cd_real"])).patterns)
    cwd_ok = all(isinstance(p.get("cwd"), str) and rel_under(os.path.realpath(p["cwd"]), data["iso"]) not in (None, "") for p in tcs)
    calls, outputs = {}, {}
    n_calls = 0
    for typ, p in recs:
        pt = p.get("type") if typ == "response_item" else None
        if isinstance(pt, str) and pt.endswith("_call"):
            n_calls += 1
            if isinstance(p.get("call_id"), str):
                calls[p["call_id"]] = _call_text(p)
        elif isinstance(pt, str) and pt.endswith("_output") and isinstance(p.get("call_id"), str):
            outputs[p["call_id"]] = _output_ok(p.get("output"))
    reads = []
    for want in require_read:
        rx = _read_patterns(want, data["cd_iso"])
        reads.append(sum(1 for cid, ok in outputs.items() if ok and any(r.search(calls.get(cid, "")) for r in rx)))
    out_k = kinds["output"]
    return {"version": SCAN_VERSION, "rollout_sha256": hashlib.sha256(raw).hexdigest(), "since_bytes": since_bytes,
            "records": len(recs),
            "input_items": items["input"], "input_hits": sum(kinds["input"].values()), "input_kinds": kinds["input"],
            "tool_calls": n_calls, "tool_outputs": items["output"], "tool_output_hits": sum(out_k.values()), "tool_output_kinds": out_k,
            "repo_kinds": sorted(repo), "r2": sum(v for k, v in out_k.items() if k in repo),
            "leak": sum(v for k, v in out_k.items() if k not in repo),
            "require_read": reads, "turn_contexts": len(tcs), "turn_source": turn_source, "turn_cwd_in_iso": cwd_ok}


def post_scan_verdict(doc: dict) -> None:
    """사후 송신 스캔 판정(D3) — 갈래 셋: 모델 입력 적중은 늘 12 · 도구 출력 적중은 꼴 이름이 저장소 보고(R2)에 있으면 r2 로 보고만 ·
    저장소 보고에 없던 꼴(leak)이면 12. 12 는 die(R_POST_SCAN, EXIT_LEAK) — 부른 쪽은 결과를 쓰지 않는다. ⛔ 세는 것은 ids 판정
    집합뿐이다 — `ls -l` 소유자 칸 같은 맨 계정 낱말(R5)은 집합 밖이라 세지 않는다."""
    if doc["input_hits"] or doc["leak"]:
        die(R_POST_SCAN, f"모델 입력 적중 {doc['input_hits']}건 · 저장소 보고에 없던 꼴의 도구 출력 적중 {doc['leak']}건 — 결과를 쓰지 않는다",
            EXIT_LEAK)


# ── 자동 로드 표(M8) — 출하 표(AUTOLOAD_SHIPPED · 읽기 전용) + 로컬 표(autoload_local_path). 행 = GPT CLI 판 → {places(자동 로드
#   자리 — ISO 상대 이름 · 대조 자리 포함), rollout_sha256, evidence(증거 파일 이름), evidence_sha256}. 행은 autoload-probe 만 쓴다(로컬
#   표) — autoload-check 가 증거 파일 sha256 · 증거 안 판 · rollout sha256 · 자리 목록 · 심은 자리 목록을 행 · 이 도구와 대조해 손으로 쓴
#   행을 거부한다. ⛔ 표 · 증거에 실경로 · 계정 · 메일 값이 없다(자리는 ISO 상대 이름 · 증거의 ISO 경로는 <ISO> 로 바꾸고 쓰기 전에
#   ids 로 훑는다).
def autoload_local_path() -> Path:
    """로컬 표 자리 — $FZ_RUN_STATE(~ 를 푼다 — run_metrics.state_root 와 같은 판독)가 있으면 그 아래 · 없으면 <$HOME>/.fz/runs 아래
    (저장소의 다른 도구와 같은 기본값). $HOME 이 없거나 ISO 의 가짜 HOME 이면 계정 DB 홈을 쓴다 — 가짜 HOME 아래 표는 ISO 와 함께
    지워진다."""
    root = os.environ.get("FZ_RUN_STATE")
    if root:
        root = os.path.expanduser(root)
    else:
        raw = os.environ.get("HOME", "")
        base = raw if raw and os.path.isdir(raw) and not _is_iso_home(os.path.realpath(raw)) else account_entry().pw_dir
        root = os.path.join(base, ".fz", "runs")
    return Path(root) / AUTOLOAD_LOCAL_NAME


def _place_ok(p) -> bool:
    """자리 이름 꼴 — ISO 상대 '/' 마디 둘 이상 · 첫 마디가 AUTOLOAD_PLACE_TOPS · 빈 마디 · '.' · '..' 없음."""
    parts = p.split("/") if isinstance(p, str) else []
    return len(parts) >= 2 and parts[0] in AUTOLOAD_PLACE_TOPS and all(x not in ("", ".", "..") for x in parts)


def _autoload_row_ok(r) -> bool:
    """행 꼴 — AUTOLOAD_ROW_KEYS 칸만 · places 는 자리 이름 목록이고 대조 자리(AUTOLOAD_CONTROL)를 담는다(빈 행 · 모자란 행 거부 — 표지
    판독이 깨진 시험은 대조 자리를 놓친다) · 두 해시는 sha256 16진 · evidence 는 증거 파일 이름 꼴(마디 하나)."""
    return (isinstance(r, dict) and set(r) == set(AUTOLOAD_ROW_KEYS) and isinstance(r["places"], list)
            and all(_place_ok(p) for p in r["places"]) and AUTOLOAD_CONTROL in r["places"]
            and isinstance(r["evidence"], str) and AUTOLOAD_EVIDENCE_RE.fullmatch(r["evidence"]) is not None
            and all(isinstance(r[k], str) and SHA256_RE.fullmatch(r[k]) is not None for k in ("rollout_sha256", "evidence_sha256")))


def _autoload_table(path: Path, label: str) -> dict:
    """자동 로드 표 → 내용. 없으면 빈 표. 못 읽거나 꼴(판 · rows · 행)이 어긋나면 die(R_AUTOLOAD_TABLE) — 표 이름(shipped · local)만 싣는다."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"version": AUTOLOAD_VERSION, "rows": {}}
    except (OSError, ValueError):
        data = None
    if not (isinstance(data, dict) and data.get("version") == AUTOLOAD_VERSION and isinstance(data.get("rows"), dict)
            and all(isinstance(k, str) and _autoload_row_ok(r) for k, r in data["rows"].items())):
        die(R_AUTOLOAD_TABLE, f"{label} 자동 로드 표를 읽지 못했거나 꼴이 맞지 않는다(판 · rows · 행 칸 · 대조 자리)")
    return data


def autoload_row(version: Optional[str]) -> Optional[tuple]:
    """CLI 판의 행 → (표 이름 "shipped" | "local", 행) — 출하 표를 먼저 본다. 판이 없거나 두 표에 없으면 None."""
    if not isinstance(version, str) or not version:
        return None
    for label, path in (("shipped", AUTOLOAD_SHIPPED), ("local", autoload_local_path())):
        rows = _autoload_table(path, label)["rows"]
        if version in rows:
            return label, rows[version]
    return None


def _autoload_files(data: dict, places: list) -> list:
    """자리 이름 → 이 상태 ISO 의 실제 자리(절대 · 중복 없이). 첫 마디 w 는 사본 최상위에서 cd 사본까지 사슬의 폴더마다 같은 꼬리로
    푼다(AGENTS.md 사슬 · 저장소 .agents · .codex 가 cd 위 마디마다 있을 수 있다) · 그 밖은 ISO/<자리>. 이름이 AGENTS.md 인 자리는 같은
    폴더의 AGENTS.override.md 도 더한다(같은 자리를 바꿔 싣는 이름). 없는 자리도 낸다 — 송신 전 검사(--kind autoload)가 건너뛴다."""
    iso = Path(data["iso"])
    w = iso / "w"
    rel = rel_under(data["cd_iso"], str(w))
    chain = [w]
    for part in (rel.split("/") if rel else []):
        chain.append(chain[-1] / part)
    out = []
    for place in places:
        top, rest = place.split("/", 1)
        for base in (chain if top == "w" else [iso / top]):
            t = base / rest
            out.append(str(t))
            if t.name == "AGENTS.md":
                out.append(str(t.with_name("AGENTS.override.md")))
    return list(dict.fromkeys(out))


def autoload_lookup(state_arg: str) -> dict:
    """autoload-lookup — 상태(load_state)의 CLI 판(prepare 가 구한 설치 CLI 판) 행 → {cli_version, table, places, files}. 판을 모르거나
    두 표에 없으면 die(R_AUTOLOAD_UNKNOWN, 3) — 래퍼는 autoload-probe 를 한 번 돌리고 다시 묻는다."""
    _path, data = load_state(state_arg)
    version = data.get("cli_version")
    found = autoload_row(version)
    if found is None:
        die(R_AUTOLOAD_UNKNOWN, "설치 GPT CLI 판이 두 자동 로드 표(출하 · 로컬)에 없다 — 자동 로드 시험(autoload-probe)을 먼저 돈다",
            EXIT_AUTOLOAD_UNKNOWN)
    label, row = found
    return {"cli_version": version, "table": label, "places": row["places"], "files": _autoload_files(data, row["places"])}


def _cli_path(homes: list) -> str:
    """CLI 에 줄 PATH — 호출자 PATH 에서 홈 아래 항목(원문 · 실경로)과 상대 항목을 뺀다(D3 CLI env 허용 목록)."""
    keep = [e for e in os.environ.get("PATH", "").split(os.pathsep)
            if e and os.path.isabs(e) and not any(rel_under(x, h) is not None for x in (e, os.path.realpath(e)) for h in homes)]
    return os.pathsep.join(dict.fromkeys(keep))


def _cli_env(iso: Path, path: str) -> dict:
    """CLI env 허용 목록(D3) — PATH(_cli_path) · HOME=<ISO>/home · CODEX_HOME=<ISO>/gpt-home · USER=LOGNAME=fz · 호출자 env 의
    CLI_ENV_KEYS(PATH 밖 — LANG · TERM · TMPDIR 는 있을 때 그대로 · TMPDIR 에 계정 낱말 없음은 prepare 사전 검사가 보장한다) · LC_*.
    그 밖 env 는 넘기지 않는다. 자동 로드 시험과 cli-env(gpt-exec.sh 송신 호출의 env -i 인자)가 이 한 함수를 쓴다."""
    env = {"PATH": path, "HOME": str(iso / "home"), "CODEX_HOME": str(iso / "gpt-home"), "USER": "fz", "LOGNAME": "fz"}
    env.update({k: v for k, v in os.environ.items() if (k in CLI_ENV_KEYS and k != "PATH") or k.startswith("LC_")})
    return env


def _probe_cli(homes: list, path: str) -> str:
    """GPT CLI 실행 파일 — 자동 로드 시험(autoload-probe)과 래퍼 송신 호출(cli-probe → gpt-exec.sh)이 이 한 판정을 쓴다(시험이 재는 CLI =
    실제 송신 CLI). 홈 항목을 거른 PATH(path)에서 찾는다. 못 찾거나 · 그 실경로나 PATH 앞쪽 CLI(판 확인 cli_version 이 부르는 것)의 실경로가
    홈 아래이거나 · `#!` 스크립트인데 그 해석기(`env` 꼴이면 env 자신과 뒤 이름을 거른 PATH 로 푼 것)를 못 찾거나 그 실경로가 홈 아래면
    die(R_CLI_HOME) — 거른 PATH 로 뜨지 않고, 홈 항목을 남기면 모델이 보는 env 에 홈 경로가 든다(완화 · 우회 없음). 앞쪽 CLI 와 다른 실행
    파일이면 die(R_CLI_PATH)(재는 판과 상태의 판이 어긋난다). 판정은 실경로로 한다(홈 안 링크가 홈 밖 실행 파일을 가리키면 통과)."""
    def under(p: Optional[str]) -> bool:
        return p is not None and any(rel_under(p, h) is not None for h in homes)

    exe = shutil.which(GPT_CLI, path=path)
    if exe is None:
        die(R_CLI_HOME, "홈 항목을 거른 PATH 에서 GPT CLI 를 찾지 못했다 — 홈 밖에 설치한다(홈 아래 설치는 거른 PATH 로 뜨지 않는다)")
    real = os.path.realpath(exe)
    first = shutil.which(GPT_CLI)
    first_real = os.path.realpath(first) if first is not None else None
    if under(real) or under(first_real):
        die(R_CLI_HOME, "GPT CLI 실행 파일(또는 PATH 앞쪽 CLI)의 실경로가 홈 아래다 — 홈 밖에 설치한다(홈 항목을 거른 PATH 로 뜨지 않는다)")
    if first_real != real:
        die(R_CLI_PATH, "PATH 앞쪽 GPT CLI 와 홈 항목을 거른 PATH 의 GPT CLI 가 다른 실행 파일이다 — 시험이 재는 판과 상태의 판이 어긋날 수 있다")
    try:
        with open(real, "rb") as fh:
            line = fh.readline(512)
    except OSError:
        die(R_CLI_HOME, "GPT CLI 실행 파일 머리를 읽지 못했다 — #! 해석기를 판정할 수 없다")
    if line.startswith(b"#!"):
        words = line[2:].decode("utf-8", "replace").split()
        interps: list = words[:1]
        if words and os.path.basename(words[0]) == "env":
            names = [w for w in words[1:] if not w.startswith("-") and "=" not in w]
            interps.append(shutil.which(names[0], path=path) if names else None)
        if not interps or any(i is None or not os.path.isfile(i) or under(os.path.realpath(i)) for i in interps):
            die(R_CLI_HOME, "GPT CLI 의 #! 해석기를 홈 항목을 거른 PATH 에서 홈 밖으로 풀지 못했다 — 해석기도 홈 밖에 설치한다")
    return exe


def _rollout_files(gpt_home: Path) -> set:
    """<CLI 홈>/sessions 아래 rollout-*.jsonl 전부(없으면 빈 집합)."""
    d = gpt_home / "sessions"
    return set(d.rglob("rollout-*.jsonl")) if d.is_dir() else set()


def _rollout_child(path: Path) -> bool:
    """rollout 첫 기록(session_meta)에 parent_thread_id 가 있으면 하위 세션이다 — 못 읽으면 거짓(주 세션 후보로 남겨 개수 검사가 닫는다)."""
    try:
        with open(path, "rb") as fh:
            first = json.loads(fh.readline())
    except (OSError, ValueError):
        return False
    p = first.get("payload") if isinstance(first, dict) else None
    return isinstance(p, dict) and bool(p.get("parent_thread_id"))


def _plant_dir(iso: Path, rel_dir: str, records: list) -> None:
    """ISO 아래 rel_dir 폴더를 마디마다 확인하며 만든다 — 링크이거나 폴더가 아닌 마디가 있으면 die(ISO 밖에 쓸 수 있다) · 만든 폴더는
    records 에 (경로, None, True) 로 남긴다(되돌릴 때 통째 지운다)."""
    cur = iso
    for part in rel_dir.split("/"):
        cur = cur / part
        if cur.is_symlink() or (cur.exists() and not cur.is_dir()):
            die(R_AUTOLOAD_PROBE, "심을 자리 경로에 링크 · 폴더 아닌 마디가 있다 — 격리 폴더 밖에 쓸 수 있어 심지 않는다")
        if not cur.exists():
            cur.mkdir()
            records.append((cur, None, True))


def _plant_body(style: str, marker: str, old: Optional[bytes]) -> bytes:
    """심을 본문 — md: 표지 줄을 원래 본문 앞에(원래 본문이 길어 CLI 의 지침 바이트 한도에 잘려도 표지는 남는다) · skill: 표지를
    description 과 본문에 둔 SKILL.md · toml: 원래 본문 앞(첫 표 앞)에 표지를 값으로 둔 최상위 지침 키 둘."""
    if style == "skill":
        return f"---\nname: {AUTOLOAD_SKILL}\ndescription: {marker}\n---\n\n{marker}\n".encode("utf-8")
    if style == "toml":
        return f'developer_instructions = "{marker}"\ninstructions = "{marker}"\n'.encode("utf-8") + (old or b"")
    return f"{marker}\n".encode("utf-8") + (b"\n" + old if old else b"")


def _autoload_plant(iso: Path, records: list) -> list:
    """AUTOLOAD_PLANT 파일마다 합성 표지 낱말(무작위 · 사용자 값 아님)을 ISO 안에 심는다 → [(자리 이름, 표지)]. 쓰기 전에 원래 바이트를
    records 에 (경로, 원래 바이트 | None, False) 로 남긴다(되돌리기 — _autoload_unplant). 링크 · 일반 파일 아닌 자리 · 이미 있는 탐침
    스킬이면 die(R_AUTOLOAD_PROBE)."""
    marks = []
    for place, rel, style in AUTOLOAD_PLANT:
        _plant_dir(iso, os.path.dirname(rel), records)
        target = iso / rel
        if target.is_symlink() or (target.exists() and not target.is_file()):
            die(R_AUTOLOAD_PROBE, "심을 자리가 링크이거나 일반 파일이 아니다 — 심지 않는다")
        old = target.read_bytes() if target.exists() else None
        if style == "skill" and old is not None:
            die(R_AUTOLOAD_PROBE, "탐침 스킬 자리가 이미 있다 — 심지 않는다")
        marker = "fzautoload" + os.urandom(8).hex()
        records.append((target, old, False))
        target.write_bytes(_plant_body(style, marker, old))
        marks.append((place, marker))
    return marks


def _autoload_unplant(records: list) -> int:
    """심은 것을 거꾸로 되돌린다 — 만든 폴더는 통째 지우고 · 새로 만든 파일은 지우고 · 덮은 파일은 원래 바이트로 되쓴다. 되돌리지 못한
    수를 돌려준다(부른 쪽이 닫는다)."""
    bad = 0
    for path, old, is_dir in reversed(records):
        try:
            if is_dir:
                shutil.rmtree(path)
            elif old is None:
                path.unlink()
            else:
                path.write_bytes(old)
        except FileNotFoundError:
            pass   # 이미 없다(심기 전에 멈췄거나 앞 단계가 지웠다)
        except OSError:
            bad += 1
    return bad


def _probe_texts(recs: list) -> str:
    """표지를 찾을 글 — 기록 전부의 문자열에서 모델이 낸 것(assistant 메시지 · reasoning · agent_message · 도구 호출 `*_call`) · 도구
    출력(`*_output` — 모델이 파일을 읽어 표지가 나온 것은 자동 로드가 아니다) · 화면 사건(event_msg)을 뺀 것."""
    parts: list = []
    for typ, p in recs:
        if typ == "event_msg":
            continue
        if typ == "response_item":
            pt = p.get("type")
            model_made = pt in ("reasoning", "agent_message") or (pt == "message" and p.get("role") == "assistant")
            if model_made or (isinstance(pt, str) and (pt.endswith("_call") or pt.endswith("_output"))):
                continue
        parts += _strings(p)
    return "\n".join(parts)


def _tool_names(recs: list) -> tuple:
    """turn 도구 목록 → (이름 목록(정렬), 목록 칸을 찾았는가). 기록마다 payload 의 TOOL_KEYS 칸(목록이면 항목의 name · function.name ·
    type · 문자열 항목 · dict 면 값이 꺼짐이 아닌 키)을 모으고, 이번 rollout 에서 실제로 부른 도구(`*_call` 의 name · 없으면 type)를 더한다."""
    names, seen = set(), False
    for typ, p in recs:
        for k in TOOL_KEYS:
            v = p.get(k)
            if isinstance(v, list):
                seen = True
                for t in v:
                    if isinstance(t, str):
                        names.add(t)
                    elif isinstance(t, dict):
                        fn = t.get("function")
                        n = t.get("name") if isinstance(t.get("name"), str) else (
                            fn.get("name") if isinstance(fn, dict) and isinstance(fn.get("name"), str) else t.get("type"))
                        if isinstance(n, str):
                            names.add(n)
            elif isinstance(v, dict):
                seen = True
                names.update(x for x, on in v.items() if on not in (False, None, "disabled", "off"))
        pt = p.get("type") if typ == "response_item" else None
        if isinstance(pt, str) and pt.endswith("_call"):
            n = p.get("name")
            names.add(n if isinstance(n, str) else pt)
    return sorted(names), seen


def _tree_pids(pid: int) -> list:
    """pid 의 자손 pid 전부 — `pgrep -P` 를 가지마다 되풀이한다(못 부르면 그 가지는 빈다)."""
    out, todo = [], [pid]
    while todo:
        try:
            p = subprocess.run(["/usr/bin/pgrep", "-P", str(todo.pop())], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            continue
        kids = [int(x) for x in p.stdout.split() if x.isdigit()]
        out += kids
        todo += kids
    return out


def _kill_tree(proc: subprocess.Popen) -> None:
    """시간 한도를 넘은 CLI 와 그 자손을 끝낸다 — 자손 목록은 TERM 전에 모은다(부모가 먼저 죽으면 자손이 pid 1 아래로 옮겨 가 못
    찾는다 · gpt-exec.sh guard_wait 와 같은 차례) · TERM → KILL_GRACE 초 → KILL. 프로세스 그룹은 바꾸지 않는다(부른 쪽 그룹 안에 둔다 —
    gpt-exec.sh 와 같다)."""
    pids = [proc.pid, *_tree_pids(proc.pid)]
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for pid in pids:
            with contextlib.suppress(OSError):
                os.kill(pid, sig)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=KILL_GRACE)


def autoload_probe(state_arg: str, live_arg: str) -> dict:
    """autoload-probe(D2 · M8) — 상태 ISO 안 자동 로드 후보 자리(AUTOLOAD_PLANT — AGENTS.md 사슬 · 스킬 폴더 · config instructions ·
    저장소 .agents · .codex · 가짜 HOME .agents)에 합성 표지를 심고 GPT CLI exec 를 한 번 부른다(ISO 권한 프로필 · AUTOLOAD_CLI_ARGS ·
    CLI env 허용 목록 · 표지 없는 과제). 송신 경계 둘을 거친다 — ① 심기 전: 그 자리들의 기존 본문(_autoload_files — w 사슬 ·
    AGENTS.override.md 포함)과 CLI env 값을 판정 집합으로 본다(적중 · 판정할 수 없는 입력이면 11 preflight-autoload · preflight-env —
    부르지 않는다 · D3 ⓒ ⓕ) ② 호출 뒤: 이번 rollout 의 모델 입력 · 도구 출력(_hit_counts)에 적중이 있으면 12 post-scan(증거 · 행을
    쓰지 않는다 · 이 시험에는 저장소 보고가 없어 도구 출력 적중도 leak 이다). 이번 호출이 만든 주 rollout(정확히 하나)에서 표지가
    나타난 자리를 읽고, 대조 자리(AUTOLOAD_CONTROL)가 없으면 11(표지 판독이 깨졌다 — 빈 행 · 모자란 행을 쓰지 않는다). rollout sha256 ·
    turn 문맥 권한(ISO 경로는 <ISO>) · 도구 목록을 증거 파일(live_arg/gpt-autoload-<판>.json)로 쓰고 로컬 표에 그 판 행(증거 파일
    sha256 결속)을 쓴다 — 둘은 로컬 표 옆 잠금(flock) 한 구간이다 → 행. 끝나면 심은 표지 · 이번 rollout · 출력 파일을 지운다(같은
    ISO 로 이어 부르는 쪽이 표지 · 시험 세션을 보내지 않게).
    ⛔ 모델을 부른다 — 부르는 쪽은 래퍼(두 표에 없는 판일 때 한 번)와 Lead 의 첫 실호출뿐이다 · 시험은 PATH 맨 앞 shim 으로 한다.
    그 밖 실패는 die(R_AUTOLOAD_PROBE · R_CLI_HOME · R_CLI_PATH) — 판 없음 · 홈 밖 PATH 에 CLI 없음 · CLI 나 그 #! 해석기가 홈 아래(이 둘은
    R_CLI_HOME — _probe_cli · cli-probe 와 같은 판정) · PATH 앞쪽 CLI 와 다름 · 실호출 실패 · 시간 한도(자손까지 끝낸다) · 주 rollout 이 하나가
    아님 · turn 문맥 없음 · 증거에 판정 집합 꼴 · 쓰기 실패 ·
    되돌리기 실패. 권한 · 도구 판정은 하지 않는다 — autoload-check 몫이다."""
    _path, data = load_state(state_arg)
    version = data.get("cli_version")
    if not isinstance(version, str) or not version:
        die(R_AUTOLOAD_PROBE, "상태에 GPT CLI 판이 없다(prepare 때 CLI 를 찾지 못했다)")
    iso = Path(data["iso"])
    gh = iso / "gpt-home"
    homes = home_candidates()
    path = _cli_path(homes)
    exe = _probe_cli(homes, path)
    pats = ids(Path(data["cd_real"])).patterns
    env = _cli_env(iso, path)
    if _count_hits(_blob(list(env.values())), pats, {}):
        die("preflight-env", "CLI env 값에 판정 집합 꼴이 있다 — 부르지 않는다")
    blobs, unread = _read_inputs(_autoload_files(data, list(AUTOLOAD_PLACES)), True)
    pre: dict = {}
    for b in blobs:
        _count_hits(b, pats, pre)
    if unread or pre:
        die("preflight-autoload", f"자동 로드 후보 자리의 기존 본문에 판정 집합 적중 {sum(pre.values())}건 · 판정할 수 없는 입력 {unread}건 — 심지 않고 부르지 않는다")
    out_file = iso / "io" / AUTOLOAD_OUT
    records: list = []
    before = _rollout_files(gh)
    bad = 0
    try:
        marks = _autoload_plant(iso, records)
        argv = [exe, "exec", "-C", data["cd_iso"], *AUTOLOAD_CLI_ARGS, "-o", str(out_file), "--", AUTOLOAD_PROMPT]
        proc = subprocess.Popen(argv, cwd=data["cd_iso"], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        try:
            rc = proc.wait(timeout=AUTOLOAD_TIMEOUT)
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            die(R_AUTOLOAD_PROBE, "GPT CLI 실호출이 시간 한도를 넘었다(자손 프로세스까지 끝냈다)")
        if rc != 0:
            die(R_AUTOLOAD_PROBE, f"GPT CLI 실호출이 실패했다(rc {rc})")
        mains = [r for r in sorted(_rollout_files(gh) - before) if not _rollout_child(r)]
        if len(mains) != 1:
            die(R_AUTOLOAD_PROBE, f"이번 호출의 주 rollout 이 하나가 아니다({len(mains)}개)")
        raw = mains[0].read_bytes()
    except OSError:
        die(R_AUTOLOAD_PROBE, "심기 · CLI 실호출 · rollout 읽기 중 파일 오류")
    finally:
        bad = _autoload_unplant(records)
        for leftover in [*sorted(_rollout_files(gh) - before), out_file]:
            try:
                leftover.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                bad += 1
    if bad:
        die(R_AUTOLOAD_PROBE, f"심은 표지 · 이번 rollout 을 되돌리지 못했다({bad}건) — 이 격리 폴더로 GPT 를 부르지 않는다")
    recs = _rollout_records(raw, R_AUTOLOAD_PROBE)
    kinds, _items = _hit_counts(recs, pats)
    n_in, n_out = sum(kinds["input"].values()), sum(kinds["output"].values())
    if n_in or n_out:
        die(R_POST_SCAN, f"자동 로드 시험 rollout 의 모델 입력 적중 {n_in}건 · 도구 출력 적중 {n_out}건 — 증거 · 행을 쓰지 않는다", EXIT_LEAK)
    text = _probe_texts(recs)
    places = sorted({place for place, marker in marks if marker in text})
    if AUTOLOAD_CONTROL not in places:
        die(R_AUTOLOAD_PROBE, "대조 자리(CLI 홈 AGENTS.md)의 표지가 rollout 에 없다 — 표지 판독이 깨졌거나 자동 로드 꼴이 바뀌었다(빈 행 · 모자란 행을 쓰지 않는다)")
    tcs = [p for typ, p in recs if typ == "turn_context"]
    if not tcs:
        die(R_AUTOLOAD_PROBE, "이번 rollout 에 turn 문맥이 없다")
    iso_re = re.compile("|".join(re.escape(f) for f in sorted(_alias_forms(str(iso)), key=len, reverse=True)))
    to_iso = functools.partial(iso_re.sub, "<ISO>")
    contexts: list = []
    for tc in tcs:
        c = {"permission_profile": _walk_strings(tc.get("permission_profile"), to_iso),
             "sandbox_policy": _walk_strings(tc.get("sandbox_policy"), to_iso)}
        if c not in contexts:
            contexts.append(c)
    tools, seen = _tool_names(recs)
    n_calls = sum(1 for typ, p in recs if typ == "response_item" and isinstance(p.get("type"), str) and p["type"].endswith("_call"))
    sha = hashlib.sha256(raw).hexdigest()
    evidence = {"version": AUTOLOAD_VERSION, "cli_version": version, "rollout_sha256": sha, "places": places,
                "planted": list(AUTOLOAD_PLACES), "tool_calls": n_calls,
                "turn": {"turn_contexts": len(tcs), "contexts": contexts, "tools": tools, "tools_seen": seen}}
    blob = (json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if _count_hits(blob, pats, {}):
        die(R_AUTOLOAD_PROBE, "증거에 판정 집합 꼴이 있다 — 증거 · 행을 쓰지 않는다")
    name = "gpt-autoload-" + re.sub(r"[^0-9A-Za-z._+-]", "_", version) + ".json"
    row = {"places": places, "rollout_sha256": sha, "evidence": name, "evidence_sha256": hashlib.sha256(blob).hexdigest()}
    try:
        live = Path(live_arg)
        live.mkdir(parents=True, exist_ok=True)
        local = autoload_local_path()
        local.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(local.with_name(local.name + ".lock")), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)   # 증거 쓰기 · 표 읽고-고치고-쓰기를 한 구간에 — 동시 시험 둘이 증거와 행을 엇갈려 남기지 않는다
            _atomic_write(live / name, blob, 0o644)
            table = _autoload_table(local, "local")
            table["rows"][version] = row
            _atomic_write(local, (json.dumps(table, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"), 0o600)
        finally:
            os.close(fd)
    except OSError:
        die(R_AUTOLOAD_PROBE, "증거 파일 · 로컬 자동 로드 표를 쓰지 못했다")
    return row


def _net_word(v) -> Optional[str]:
    """망 설정 값 하나 → "restricted" | "enabled" | None(모름). bool(참 = 열림) · 문자열(NET_OFF · NET_ON) · dict(enabled ·
    network_access · access · type · mode 칸 중 처음 읽히는 것)."""
    if isinstance(v, bool):
        return "enabled" if v else "restricted"
    if isinstance(v, str):
        s = v.casefold()
        return "restricted" if s in NET_OFF else "enabled" if s in NET_ON else None
    if isinstance(v, dict):
        for k in ("enabled", "network_access", "access", "type", "mode"):
            if k in v:
                w = _net_word(v[k])
                if w is not None:
                    return w
    return None


def _network_state(profile: dict, sandbox) -> str:
    """turn 문맥의 망 상태 — 권한 프로필의 network 칸 · 없거나 모르면 sandbox_policy 의 network_access. 둘 다 모르면 "unknown"(닫힌
    쪽 — 판정할 수 없는 것을 제한으로 읽지 않는다)."""
    w = _net_word(profile.get("network")) if "network" in profile else None
    if w is None and isinstance(sandbox, dict) and "network_access" in sandbox:
        w = _net_word(sandbox["network_access"])
    return w or "unknown"


def context_verdict(prof, sandbox) -> Optional[str]:
    """turn 문맥 하나의 권한(permission_profile · sandbox_policy) → 불통과 사유 낱말 | None(허용 목록 꼴). file_system 이 restricted ·
    루트(special root) 항목이 deny 밖 접근이 아님 · read-only 확장 흔적(READ_ONLY_WORDS · extends 칸)이 없음 · 망 제한(_network_state).
    autoload-check(_turn_verdict)와 독립 런처 rollout 감사(gpt_independent.sh — 이 모듈을 import 한다)가 이 한 판정을 쓴다."""
    if not isinstance(prof, dict):
        return "permission-missing"
    fs = prof.get("file_system")
    if not isinstance(fs, dict) or fs.get("type") != "restricted" or not isinstance(fs.get("entries"), list):
        return "fs-not-restricted"
    for e in fs["entries"]:
        pth = e.get("path") if isinstance(e, dict) else None
        val = pth.get("value") if isinstance(pth, dict) else None
        if isinstance(val, dict) and val.get("kind") == "root" and e.get("access") != "deny":
            return "root-read"
    if any(s == "extends" or any(w in s for w in READ_ONLY_WORDS) for s in (x.casefold() for x in _strings(prof))):
        return "read-only-extension"
    net = _network_state(prof, sandbox)
    if net != "restricted":
        return f"network-{net}"
    return None


def _turn_verdict(turn) -> Optional[str]:
    """증거 turn 기록 → 불통과 사유 낱말 | None(통과). 허용 목록 꼴: turn 문맥 하나 이상 · 문맥마다 권한 프로필 file_system 이
    restricted · 루트(special root) 항목이 deny 밖 접근이 아님 · read-only 확장 흔적(READ_ONLY_WORDS · extends 칸)이 없음 · 망 제한
    (_network_state) · 도구 목록 칸이 있고 이미지 보기 · 호스팅 검색(TOOL_FORBIDDEN)이 없음."""
    ctxs = turn.get("contexts") if isinstance(turn, dict) else None
    if not isinstance(ctxs, list) or not ctxs or not isinstance(turn.get("turn_contexts"), int) or turn["turn_contexts"] < 1:
        return "turn-missing"
    for c in ctxs:
        why = context_verdict(c.get("permission_profile"), c.get("sandbox_policy")) if isinstance(c, dict) else "permission-missing"
        if why is not None:
            return why
    tools = turn.get("tools")
    if turn.get("tools_seen") is not True or not isinstance(tools, list):
        return "tool-list-missing"
    for t in tools:
        for word, why in TOOL_FORBIDDEN:
            if isinstance(t, str) and word in t.casefold():
                return why
    return None


def autoload_check(live_arg: str) -> None:
    """autoload-check(S2 게이트) — 설치 GPT CLI 판(cli_version_in(TMPDIR) — 모델을 부르지 않는다)의 행이 두 표 중 하나에 있고(행 꼴 —
    대조 자리 포함) · 그 행의 증거 파일이 live_arg 에 있고 · 증거 파일 sha256 == 행 evidence_sha256(손으로 쓴 행 거부) · 증거의 판 ·
    CLI 판 · rollout sha256 · 자리 목록이 행과 같고 · 증거의 심은 자리 목록 == AUTOLOAD_PLACES(이 도구의 후보 자리 — 옛 시험 · 다른 자리로
    잰 증거 거부) · 증거 turn 문맥 권한 · 도구 목록이 허용 목록 꼴(_turn_verdict)이면 통과. 아니면 die(R_AUTOLOAD_CHECK, 1) — 설명 첫
    낱말이 세부 사유(cli-version · table · row-missing · evidence-missing · evidence-hash · evidence-format · evidence-mismatch ·
    planted-mismatch · _turn_verdict 낱말)."""
    def fail(word: str, why: str) -> NoReturn:
        die(R_AUTOLOAD_CHECK, f"{word} — {why}", EXIT_CHECK_FAIL)

    version = cli_version_in(tmpdir_real())
    if version is None:
        fail("cli-version", "설치 GPT CLI 판을 읽지 못했다")
    try:
        found = autoload_row(version)
    except IsoFail as e:
        fail("table", f"자동 로드 표 오류({e.reason})")
    if found is None:
        fail("row-missing", "설치 GPT CLI 판 행이 두 자동 로드 표에 없다")
    _label, row = found
    try:
        blob = (Path(live_arg) / row["evidence"]).read_bytes()
    except OSError:
        fail("evidence-missing", "행의 증거 파일이 증거 폴더에 없다")
    if hashlib.sha256(blob).hexdigest() != row["evidence_sha256"]:
        fail("evidence-hash", "증거 파일 sha256 이 행과 다르다(손으로 쓴 행 · 다른 증거)")
    try:
        ev = json.loads(blob)
    except ValueError:
        fail("evidence-format", "증거 파일이 JSON 이 아니다")
    if not (isinstance(ev, dict) and ev.get("version") == AUTOLOAD_VERSION and ev.get("cli_version") == version
            and ev.get("rollout_sha256") == row["rollout_sha256"] and ev.get("places") == row["places"]):
        fail("evidence-mismatch", "증거의 판 · CLI 판 · rollout sha256 · 자리 목록이 행과 다르다")
    if ev.get("planted") != list(AUTOLOAD_PLACES):
        fail("planted-mismatch", "증거의 심은 자리 목록이 이 도구의 자동 로드 후보 자리와 다르다(옛 시험 · 다른 자리로 잰 증거)")
    why = _turn_verdict(ev.get("turn"))
    if why is not None:
        fail(why, "증거 turn 문맥 권한 · 도구 목록이 허용 목록 꼴이 아니다")


# ── 실호출 증거(S7) — live-record(실호출 직후 Lead 가 부른다 · 모델을 부르지 않는다) · live-check(원장 S7 게이트). 판정은 scan · autoload-check 와 같은
#   함수를 쓴다(_rollout_records · _count_hits · _turn_verdict · context_verdict · _tool_names · ids). ⛔ sent-scan.json 의 건수는 믿지 않는다 — live-check 가
#   rollout 사본을 계정 DB 홈 기준 판정 집합(+ --repo 메일)으로 모든 기록 · 모든 문자열까지 다시 훑는다. sent-scan 에서는 표지 · 주 rollout · 하위 rollout
#   지문(rollout_sha256) · 재개 기준(since_bytes)만 읽어 증거 rollout 바이트를 래퍼가 스캔한 바이트에 묶는다.
#   ⛔ 남은 틈: OUT · sent-scan 과 rollout 을 래퍼 호출 하나로 묶는 호출 id 가 래퍼 산출물에 없다 — 같은 세션 · 같은 지문이면 같은 호출로 본다.
def live_tree_rels(tree: str) -> Optional[list]:
    """트리 sha 에 드는 상대 경로(정렬 · 중복 없음) — LIVE_TREE_FILES · LIVE_TREE_DEPS · --tree 레지스트리 kind 의 schema 칸 파일. 레지스트리를 못 읽거나
    schema 칸이 트리 안 상대 경로 문자열이 아니면 None."""
    kinds = _live_kinds(tree)
    if kinds is None:
        return None
    schemas = {k["schema"] for k in kinds.values() if k.get("schema") is not None}
    if not all(isinstance(s, str) and s and not os.path.isabs(s) and ".." not in s.split("/") for s in schemas):
        return None
    return sorted({*LIVE_TREE_FILES, *LIVE_TREE_DEPS, *schemas})


def live_tree_sha(tree: str) -> Optional[str]:
    """호출 사슬 트리 sha — live_tree_rels 를 경로 순으로 `경로\\0sha256(파일)\\n` 줄로 이은 바이트의 sha256. 목록을 못 구하거나 하나라도 못 읽으면 None."""
    rels = live_tree_rels(tree)
    if rels is None:
        return None
    h = hashlib.sha256()
    for rel in rels:
        try:
            data = Path(tree, rel).read_bytes()
        except OSError:
            return None
        h.update(f"{rel}\0{hashlib.sha256(data).hexdigest()}\n".encode("utf-8"))
    return h.hexdigest()


def _live_kinds(tree: str) -> Optional[dict]:
    """--tree 의 kind 레지스트리(scripts/gpt-kinds.json)의 kinds — 못 읽거나 꼴(객체의 객체)이 어긋나면 None."""
    try:
        reg = json.loads(Path(tree, "scripts", "gpt-kinds.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    kinds = reg.get("kinds") if isinstance(reg, dict) else None
    return kinds if isinstance(kinds, dict) and all(isinstance(v, dict) for v in kinds.values()) else None


def _live_ephemeral(k: dict) -> bool:
    """kind 행이 ephemeral 호출인가 — fixed_args 에 --ephemeral(gpt_kinds.py resolve 가 래퍼 argv 에 붙인다 · 정문은 호출자가 준 --ephemeral 을 거부한다)."""
    return "--ephemeral" in (k.get("fixed_args") or [])


def _live_profile(k: dict) -> tuple:
    """kind 행의 고정 인자 꼴 — (launcher, mode, --ephemeral 을 뺀 fixed_args). ephemeral 증거는 같은 꼴의 ephemeral 아닌 증거가 있어야 통과한다."""
    return k.get("launcher"), k.get("mode"), tuple(a for a in (k.get("fixed_args") or []) if a != "--ephemeral")


def _live_slot_ok(cond: dict, name: str, k: dict) -> bool:
    """LIVE_REQUIRED 조건 하나에 kind(이름 name · 행 k)가 맞는가."""
    return all((name == want) if key == "kind" else (_live_ephemeral(k) == want) if key == "ephemeral" else (k.get(key) == want)
               for key, want in cond.items())


def _roll_meta(raw: bytes) -> tuple:
    """rollout 첫 기록(session_meta) → (parent_thread_id | None, cli_version | None, review 하위인가 — source.subagent == "review" · gpt-exec.sh
    ROLL_PY 의 review 하위 판정과 같다). 못 읽으면 (None, None, False)."""
    try:
        first = json.loads(raw.split(b"\n", 1)[0])
    except ValueError:
        return None, None, False
    p = first.get("payload") if isinstance(first, dict) else None
    if not isinstance(p, dict):
        return None, None, False
    src = p.get("source")
    return p.get("parent_thread_id") or None, p.get("cli_version"), isinstance(src, dict) and src.get("subagent") == "review"


def _roll_uid(name: str) -> str:
    """rollout 파일 이름의 세션 UUID — .jsonl 앞 36 자(gpt-exec.sh ROLL_PY uid 와 같은 꼴)."""
    return (name[:-len(".jsonl")] if name.endswith(".jsonl") else name)[-36:].lower()


def _live_family(items: list, session: str) -> Optional[tuple]:
    """[(이름, 바이트)] → (주 이름, [하위 이름 …]) — 주 = 파일 이름 UUID 가 session 인 것 정확히 하나 · 하위 = session_meta parent_thread_id 가 이 계보
    (주 · 이미 든 하위)인 것(되풀이 — gpt-exec.sh ROLL_PY 와 같은 부모 칸). 주가 하나가 아니면 None. 계보 밖 rollout 은 빼고 돌려준다."""
    mains = [n for n, _b in items if _roll_uid(n) == session.lower()]
    if len(mains) != 1:
        return None
    parents = {n: _roll_meta(b)[0] for n, b in items}
    fam, kids = {session.lower()}, []
    grew = True
    while grew:
        grew = False
        for n, _b in items:
            if n != mains[0] and n not in kids and isinstance(parents[n], str) and parents[n].lower() in fam:
                kids.append(n)
                fam.add(_roll_uid(n))
                grew = True
    return mains[0], kids


def _live_scan(raw) -> Optional[dict]:
    """래퍼 sent-scan.json 바이트 → 객체 | None(없음 · JSON 아님 · 객체 아님)."""
    try:
        d = json.loads(raw) if raw else None
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _live_scan_ok(scan) -> bool:
    """recorded sent-scan 꼴 — scan == recorded · main 에 rollout_sha256(문자열) · since_bytes(0 이상 정수) · children 은 rollout_sha256 을 가진 객체 목록
    (gpt-exec.sh SCAN_PY · post_scan 이 쓰는 칸)."""
    if not isinstance(scan, dict):
        return False
    m, ch = scan.get("main"), scan.get("children")
    return (scan.get("scan") == "recorded" and isinstance(m, dict) and isinstance(m.get("rollout_sha256"), str) and type(m.get("since_bytes")) is int
            and m["since_bytes"] >= 0 and isinstance(ch, list) and all(isinstance(x, dict) and isinstance(x.get("rollout_sha256"), str) for x in ch))


def _live_bind(scan: dict, main: bytes, kids: dict, old: Optional[set]) -> tuple:
    """recorded sent-scan(_live_scan_ok 꼴)과 증거 rollout 바이트 결속 → (어긋났는가, 이번 호출 하위 이름 목록). 주 rollout 전체 sha256 ==
    main.rollout_sha256 · children 지문마다 증거 하위 하나(그 하위들이 이번 호출분) · 나머지 하위는 지문이 old(잇는 쪽 증거 rollout 지문 집합)에
    있어야 한다(old 가 None 이면 나머지를 보지 않는다 — 기록 때 재개 kind)."""
    sha = {n: hashlib.sha256(b).hexdigest() for n, b in kids.items()}
    want = sorted(x["rollout_sha256"] for x in scan["children"])
    new = [n for n in sorted(kids) if sha[n] in want]
    bad = (hashlib.sha256(main).hexdigest() != scan["main"]["rollout_sha256"] or sorted(sha[n] for n in new) != want
           or (old is not None and any(sha[n] not in old for n in kids if n not in new)))
    return bad, new


def _live_strs(o, out: list, depth: int = 0) -> list:
    """JSON 값의 문자열 전부(객체 키 포함 · 되풀이)를 out 에 모은다 — 문자열이 JSON 객체 · 배열 꼴이면 풀어서 그 안도 본다(LIVE_JSON_DEPTH 겹까지 —
    도구 호출 arguments 처럼 글 안에 든 JSON 의 \\u 이스케이프 꼴). 풀 때 객체는 (키, 값) 쌍 목록으로 둔다(object_pairs_hook=list — 같은 키가
    둘이면 dict 는 앞 값을 버린다 · 쌍 목록은 모두 남긴다). 도구 출력 머리('Output:' 줄)가 있는 글은 그 뒤 본문도 같은 규칙으로 푼다."""
    if isinstance(o, dict):
        for k, v in o.items():
            _live_strs(k, out, depth)
            _live_strs(v, out, depth)
    elif isinstance(o, (list, tuple)):
        for v in o:
            _live_strs(v, out, depth)
    elif isinstance(o, str):
        out.append(o)
        k = ("\n" + o).find("\nOutput:\n")
        for t in (o, o[k + len("Output:\n"):] if k >= 0 else ""):
            if depth < LIVE_JSON_DEPTH and t.lstrip()[:1] in ("{", "["):
                try:
                    inner = json.loads(t, object_pairs_hook=list)
                except ValueError:
                    continue
                _live_strs(inner, out, depth + 1)
    return out


def _live_hits(b: bytes, pats: dict, counts: dict) -> int:
    """증거 바이트 하나의 판정 집합 적중(_count_hits)을 counts 에 더한다 — 원 바이트 · 그리고 JSON 으로 풀리는 꼴(파일 통째 · 아니면 줄마다 — rollout
    JSONL 의 모든 기록)의 모든 문자열(_live_strs — base_instructions · 압축 기록 · 도구 호출 arguments 안 JSON 까지 · 같은 키의 앞 값까지 —
    object_pairs_hook=list). → 이번에 더한 적중 수."""
    total = _count_hits(b, pats, counts)
    try:
        docs = [json.loads(b, object_pairs_hook=list)]
    except ValueError:
        docs = []
        for line in b.split(b"\n"):
            try:
                docs.append(json.loads(line, object_pairs_hook=list))
            except ValueError:
                continue
    strs: list = []
    for d in docs:
        _live_strs(d, strs)
    return total + (_count_hits("\n".join(strs).encode("utf-8", "surrogateescape"), pats, counts) if strs else 0)


def _live_git_env() -> dict:
    """--repo git 질의 env — HOME = 계정 DB 홈(home_candidates 첫째 · 없으면 child_env 그대로)."""
    homes = home_candidates(skip_iso_home=True)
    return dict(child_env(), HOME=homes[0]) if homes else child_env()


def _live_line_digests(line: str) -> set:
    """출력 · 입력 줄 하나 → 증인 후보(줄 그대로 · 머리 LIVE_WITNESS_HEADS 하나를 뗀 꼴 — 각각 strip · LIVE_WITNESS_LEN 자 이상)의 sha256 집합."""
    cands = [line, *(line[m.end():] for m in (rx.match(line) for rx in LIVE_WITNESS_HEADS) if m)]
    return {hashlib.sha256(c.encode("utf-8", "surrogateescape")).hexdigest() for c in (x.strip() for x in cands) if len(c) >= LIVE_WITNESS_LEN}


def _live_repo_lines(repos, fail) -> tuple:
    """--repo 마다 `git ls-files -co --exclude-standard`(추적 + 무시하지 않은 미추적) 경로를 차례로(정렬) 보고, 일반 파일(링크 아님 ·
    LIVE_WITNESS_BYTES 이하) 앞 LIVE_WITNESS_FILES 개 중 UTF-8 글(NUL 없음)의 줄(strip · LIVE_WITNESS_LEN 자 이상) sha256 → (정렬 목록 ·
    {kept: 상한 안 일반 파일 수 · total: 일반 파일 전체 수}). 목록을 못 읽으면 fail(repo-lines) · 못 읽는 파일은 건너뛴다(증인이 줄 뿐 — 닫힌 쪽)."""
    digs: set = set()
    kept = total = 0
    env = _live_git_env()
    for r in repos:
        p = run_git(["-C", r, "ls-files", "-co", "--exclude-standard", "-z"], env)
        if p is None or p.returncode != 0:
            fail("repo-lines", "--repo 의 git 파일 목록(ls-files)을 읽지 못했다")
        for rel in sorted(x for x in p.stdout.split("\0") if x):
            f = os.path.join(r, rel)
            try:
                st = os.lstat(f)
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode) or st.st_size > LIVE_WITNESS_BYTES:
                continue
            total += 1
            if kept >= LIVE_WITNESS_FILES:
                continue
            kept += 1
            try:
                data = Path(f).read_bytes()
                text = "" if b"\0" in data else data.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            digs |= {hashlib.sha256(ln.encode("utf-8")).hexdigest() for ln in (x.strip() for x in text.split("\n")) if len(ln) >= LIVE_WITNESS_LEN}
    return sorted(digs), {"kept": kept, "total": total}


def _live_pats(tree: str, repos, fail) -> dict:
    """판정 집합 — ids(--tree) 꼴 + --repo 저장소마다 git 메일(HOME = 계정 DB 홈 · `config --local --get-all user.email` 과 `config --get-all
    user.email` — 저장소 로컬 · includeIf 포함). git 이 rc 1(키 없음)이면 빈 값 · 그 밖 실패(못 부름 · 저장소 아님 rc 128 …)는 fail(repo-email, …)."""
    pats = dict(ids(Path(tree)).patterns)
    env = _live_git_env()
    for r in repos:
        for args in (["config", "--local", "--get-all", "user.email"], ["config", "--get-all", "user.email"]):
            p = run_git(["-C", r, *args], env)
            if p is None or p.returncode not in (0, 1):
                fail("repo-email", "--repo 의 git 메일을 읽지 못했다(저장소가 아니거나 git 실패 — 키 없음 rc 1 밖은 닫힌 쪽)")
            for v in (p.stdout.split("\n") if p.returncode == 0 else ()):
                if v.strip():
                    pats.setdefault(os.fsencode(v.strip()).lower(), "email")
    return pats


def _hits_str(counts: dict) -> str:
    """꼴 이름별 적중 → `<합>건(<꼴>=<수> …)` — 값 없이 건수만."""
    return f"{sum(counts.values())}건(" + " ".join(f"{k}={v}" for k, v in sorted(counts.items())) + ")"


def _live_repo_shas(repos) -> list:
    """--repo 목록 → 실경로(os.path.realpath — 링크 · /var 별칭을 푼다) sha256 정렬 목록(겹침 없음) — 증거 목록은 경로 대신 이 값만 남긴다."""
    return sorted({hashlib.sha256(os.fsencode(os.path.realpath(r))).hexdigest() for r in repos})


def live_record(kind: str, out_arg: str, tree_arg: str, rollout_dirs, label: Optional[str], live_arg: str, repos=()) -> dict:
    """live-record — 실호출(정문 scripts/gpt-call.sh) 직후 그 호출의 증거를 LIVEDIR 에 남긴다. 모으는 것: OUT · OUT 옆 래퍼 산출물(LIVE_STORE — 있는
    것만) · 이번 호출 rollout(--rollouts 폴더들 아래 *.jsonl · 없으면 OUT 옆 LIVE_RESUME_ROLL 폴더 — 그중 OUT.session 세션의 주 rollout 과 그 계보의
    하위만 · _live_family). 증거 = LIVEDIR/<label>/(out · sent.txt · sent-scan.json · iso.json · session · rollouts/<이름>) + 증거 목록
    LIVEDIR/live-<label>.json {version · label · kind · cli_version(cli_version_in — 설치 판) · tree_sha(live_tree_sha) · tmpdir(지금 TMPDIR 실경로 —
    live-check 의 ISO 자리 대조) · files(칸 → 상대 이름) · rollouts · sha256(상대 이름 → sha256) · out_masked(OUT 사본에서 가린 수) · repo_sha256(_live_repo_shas — --repo
    실경로 sha256 · 경로는 남기지 않는다) · repo_line_sha256 · repo_line_files(_live_repo_lines — 내용 증인 줄 지문 · 상한 안 / 전체 파일 수)}.
    sent-scan 이 recorded 면 증거 rollout 이 래퍼가 스캔한 바이트여야 한다(_live_bind — 주 rollout 지문 · children 지문마다 하위 하나 · 재개가 아니면
    그 밖 하위 없음). ⛔ 쓰기 전에 모은 바이트 전부(OUT 은 홈 꼴 · 메일을 LIVE_MASK_* 로 가린 뒤 · JSON 은 풀어서 — _live_hits)와 증거 목록을 판정 집합
    (_live_pats — ids(--tree) + --repo 메일)으로 훑는다 — 적중이면 die(R_POST_SCAN, 12) · 아무것도 쓰지 않는다. 같은 label 이 있으면 새 증거로 바꾼다.
    사용법(10): label 꼴 · --tree 가 폴더가 아님 · kind 가 레지스트리에 없음 · --repo(대상 저장소) 없음. 그 밖 die(R_LIVE_RECORD) — 레지스트리 · 호출 사슬 파일 · CLI 판 · OUT 을
    못 읽음 · OUT.session 꼴 · --rollouts 가 폴더가 아님 · 이름이 같은 다른 rollout · 주 rollout 이 하나가 아님 · ephemeral 이 아닌데 rollout 0 ·
    sent-scan 지문과 다른 rollout · --repo 메일을 못 읽음 · 쓰기 실패."""
    label = label or kind
    if not LIVE_LABEL_RE.fullmatch(label) or label.endswith(".json"):
        die("usage", "--label 은 영숫자로 시작하는 [A-Za-z0-9._-] 64 자 이하이고 .json 으로 끝나지 않는다(기본 = --kind — 증거 폴더의 다른 파일 이름과 겹치지 않게)",
            EXIT_USAGE)
    tree = os.path.realpath(tree_arg)
    if not os.path.isdir(tree):
        die("usage", "--tree 가 폴더가 아니다", EXIT_USAGE)
    kinds = _live_kinds(tree)
    if kinds is None:
        die(R_LIVE_RECORD, "--tree 의 scripts/gpt-kinds.json 을 읽지 못했다")
    if kind not in kinds:
        die("usage", "--kind 가 --tree 의 kind 레지스트리에 없다", EXIT_USAGE)
    if not repos:
        die("usage", "--repo(이 호출의 대상 저장소 — --cd · --repo 로 준 checkout)가 없다 — live-check 가 같은 저장소로 결속 · 재스캔한다", EXIT_USAGE)
    sha = live_tree_sha(tree)
    if sha is None:
        die(R_LIVE_RECORD, "--tree 의 호출 사슬 파일(live_tree_rels)을 다 읽지 못했다")
    version = cli_version_in(tmpdir_real())
    if version is None:
        die(R_LIVE_RECORD, "설치 GPT CLI 판을 읽지 못했다")
    blobs: dict = {}
    for key, suffix, _name in LIVE_STORE:
        p = out_arg + suffix
        if key != "out" and not os.path.lexists(p):
            continue
        try:
            if os.path.islink(p) or not os.path.isfile(p):
                raise OSError()
            blobs[key] = Path(p).read_bytes()
        except OSError:
            die(R_LIVE_RECORD, "OUT 또는 그 옆 래퍼 산출물을 일반 파일로 읽지 못했다 — 성공한 호출의 --out 을 준다")
    session = None
    if "session" in blobs:
        session = blobs["session"].decode("utf-8", "replace").strip()
        if not UUID_RE.fullmatch(session):
            die(R_LIVE_RECORD, "OUT.session 이 세션 UUID 한 줄이 아니다")
    dirs = list(rollout_dirs) or ([out_arg + LIVE_RESUME_ROLL] if os.path.isdir(out_arg + LIVE_RESUME_ROLL) else [])
    items: list = []
    seen: set = set()
    try:
        for d in dirs:
            if not os.path.isdir(d):
                die(R_LIVE_RECORD, "--rollouts 가 폴더가 아니다")
            for p in sorted(Path(d).rglob("*.jsonl")):
                real = os.path.realpath(p)
                if p.is_symlink() or not p.is_file() or real in seen:
                    continue
                seen.add(real)
                if any(n == p.name for n, _b in items):
                    die(R_LIVE_RECORD, "rollout 폴더들에 이름이 같은 다른 rollout 이 있다")
                items.append((p.name, p.read_bytes()))
    except OSError:
        die(R_LIVE_RECORD, "rollout 폴더를 읽지 못했다")
    if items and session is None:
        die(R_LIVE_RECORD, "rollout 이 있는데 OUT.session 이 없다 — 이 호출의 세션을 가릴 수 없다")
    picked: list = []
    if items:
        fam = _live_family(items, session)
        if fam is None:
            die(R_LIVE_RECORD, "rollout 폴더에 이 호출 세션(OUT.session)의 주 rollout 이 정확히 하나가 아니다")
        picked = [fam[0], *fam[1]]
    if not picked and not _live_ephemeral(kinds[kind]):
        die(R_LIVE_RECORD, f"이 호출의 rollout 을 찾지 못했다(OUT.session · --rollouts · OUT{LIVE_RESUME_ROLL}/) — ephemeral 이 아닌 kind 는 rollout 이 증거다")
    by_name = dict(items)
    scan = _live_scan(blobs.get("scan"))
    if picked and _live_scan_ok(scan):
        old = None if kinds[kind].get("mode") == "resume" else set()
        if _live_bind(scan, by_name[picked[0]], {n: by_name[n] for n in picked[1:]}, old)[0]:
            die(R_LIVE_RECORD, f"래퍼 sent-scan 의 rollout 지문(주 · 하위)과 모은 rollout 이 맞지 않는다(OUT{LIVE_RESUME_ROLL}/ 는 주 rollout 만 담는다) — "
                               "미리 만든 ISO 에서 부르고 --rollouts <ISO>/gpt-home/sessions 로 이 호출 직후 기록한다")
    pats = _live_pats(tree, repos, lambda _w, why: die(R_LIVE_RECORD, why))
    lines, lfiles = _live_repo_lines(repos, lambda _w, why: die(R_LIVE_RECORD, why))
    if not pats:
        die(R_LIVE_RECORD, "판정 집합이 비었다 — 홈을 풀지 못했다(가림 · 훑기를 할 수 없다)")
    pat, repl = _sub_regex([(os.fsdecode(q), LIVE_MASK_MAIL if k == "email" else LIVE_MASK_HOME, False, True) for q, k in pats.items()])
    text = blobs["out"].decode("utf-8", "surrogateescape")
    masked = sum(1 for _m in pat.finditer(text))
    blobs["out"] = _apply(pat, repl, text).encode("utf-8", "surrogateescape")
    names = {key: name for key, _suffix, name in LIVE_STORE}
    stored = {f"{label}/{names[key]}": b for key, b in blobs.items()}
    stored.update((f"{label}/rollouts/{n}", by_name[n]) for n in picked)
    hits: dict = {}
    for b in stored.values():
        _live_hits(b, pats, hits)
    if hits:
        die(R_POST_SCAN, f"증거에 판정 집합 적중 {_hits_str(hits)} — 기록하지 않는다(아무것도 쓰지 않았다)", EXIT_LEAK)
    manifest = {"version": LIVE_VERSION, "label": label, "kind": kind, "cli_version": version, "tree_sha": sha, "tmpdir": tmpdir_real(),
                "files": {key: f"{label}/{names[key]}" for key in blobs}, "rollouts": [f"{label}/rollouts/{n}" for n in picked],
                "sha256": {rel: hashlib.sha256(b).hexdigest() for rel, b in stored.items()}, "out_masked": masked,
                "repo_sha256": _live_repo_shas(repos), "repo_line_sha256": lines, "repo_line_files": lfiles}
    blob = (json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")
    if _live_hits(blob, pats, {}):
        die(R_POST_SCAN, "증거 목록에 판정 집합 꼴이 있다 — 기록하지 않는다(아무것도 쓰지 않았다)", EXIT_LEAK)
    live = Path(live_arg)
    if os.path.islink(live / label) or (os.path.lexists(live / label) and not os.path.isdir(live / label)):
        die(R_LIVE_RECORD, "증거 폴더의 label 자리에 폴더가 아닌 것이 있다 — 다른 --label 을 준다(그 파일은 건드리지 않았다)")
    tmp = old_dir = None
    placed = False
    try:
        live.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix=f".live-{label}.", dir=str(live)))
        for rel, b in stored.items():
            dst = tmp / rel.split("/", 1)[1]
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(b)
        if os.path.lexists(live / label):
            old_dir = live / f".live-{label}.old.{os.getpid()}"
            os.rename(live / label, old_dir)
        os.rename(tmp, live / label)
        placed = True
        _atomic_write(live / f"live-{label}.json", blob, 0o644)
    except OSError:
        die(R_LIVE_RECORD, "증거 폴더 · 증거 목록을 쓰지 못했다")
    finally:
        if tmp is not None and not placed:
            shutil.rmtree(tmp, ignore_errors=True)
        if old_dir is not None:
            if placed:
                shutil.rmtree(old_dir, ignore_errors=True)
            else:
                with contextlib.suppress(OSError):
                    os.rename(old_dir, live / label)   # 새 증거를 놓지 못했다 — 앞 증거를 제자리로
    return manifest


def _live_unalias(p: str) -> str:
    """/private/{var,tmp,etc} 아래 경로 → /private 을 뗀 꼴(_alias_forms 의 마지막 꼴) — rollout 경로 · 기록 TMPDIR 을 한 꼴로 대조한다."""
    return _alias_forms(os.path.normpath(p))[-1]


def _live_iso_root(cwd) -> Optional[str]:
    """turn cwd → 그 경로의 ISO(첫 fz-gpt-iso.?????? 마디까지 · _live_unalias 꼴) | None(절대 경로가 아니거나 ISO 마디가 없다)."""
    if not isinstance(cwd, str) or not os.path.isabs(cwd):
        return None
    parts = _parts(_live_unalias(cwd))
    for i, s in enumerate(parts):
        if ISO_NAME_RE.fullmatch(s):
            return "/" + "/".join(parts[:i + 1])
    return None


def _live_call_parts(p: dict) -> tuple:
    """도구 호출 기록 → (명령 — argv 목록 | 셸 글 | None, 작업 폴더 | None). function_call arguments(JSON 이면 command · cmd 칸과 workdir · cwd ·
    working_directory 칸 · 아니면 글 그대로) · custom_tool_call input · local_shell_call action(command · working_directory)."""
    cmd, wd = None, None
    args = p.get("arguments")
    if isinstance(args, str):
        try:
            a = json.loads(args)
        except ValueError:
            a = None
        if isinstance(a, dict):
            cmd = a.get("command", a.get("cmd"))
            wd = a.get("workdir") or a.get("cwd") or a.get("working_directory")
        else:
            cmd = args
    elif isinstance(p.get("input"), str):
        cmd = p["input"]
    elif isinstance(p.get("action"), dict):
        cmd, wd = p["action"].get("command"), p["action"].get("working_directory")
    ok = isinstance(cmd, str) or (isinstance(cmd, list) and all(isinstance(x, str) for x in cmd))
    return (cmd if ok else None), (wd if isinstance(wd, str) and os.path.isabs(wd) else None)


def _live_chain(cmd) -> Optional[list]:
    """명령 → `&&` 로만 이은 단순 명령 argv 목록 | None(읽기로 세지 않는다 — 닫힌 쪽). argv 목록은 그대로 한 명령이다. 셸 글은 저장소 공용 셸
    렉서(scripts/shell_tokens.py lex — 따옴표 · 주석 · 연산자 · 치환 경계)로 가른다. None = 렉서가 못 읽음 · `&&` 밖 연산자(줄바꿈 ; | || & ( ) — 읽기
    뒤 · 둘레에 다른 명령이 오면 도구 종료 코드가 그 읽기의 성공을 말하지 않는다) · 리다이렉트 · 함수 정의 · 명령 치환이 든 낱말 · 빈 마디."""
    if isinstance(cmd, list):
        return [cmd]
    import shell_tokens   # 같은 폴더 모듈(sys.path 머리) — live-check 만 쓴다
    toks = shell_tokens.lex(cmd)
    if shell_tokens.is_unknown(toks):
        return None
    chain, cur = [], []
    for t in toks:
        if isinstance(t, shell_tokens.Op) and t.text == "&&" and cur:
            chain.append(cur)
            cur = []
        elif isinstance(t, shell_tokens.Word) and not t.subs:
            cur.append(t.text)
        else:
            return None
    return chain + [cur] if cur else None


def _live_read_files(argv: list) -> list:
    """단순 명령 argv → 읽기 허용 목록(LIVE_READ_CMDS) 명령의 파일 피연산자 | [](목록 밖 · sed 인데 -n 없음 · 피연산자 없음). 값을 받는 선택지는
    값을 건너뛴다 · `--` 뒤는 모두 피연산자 · `-` 는 표준 입력이라 뺀다. sed · grep · rg 는 첫 피연산자가 스크립트 · 패턴이다(-e · -f · --regexp ·
    --file 이 있으면 피연산자 전부가 파일)."""
    prog = os.path.basename(argv[0]) if argv else ""
    if prog not in LIVE_READ_CMDS:
        return []
    vals = LIVE_READ_CMDS[prog]
    flags, ops, i, dash = [], [], 1, False
    while i < len(argv):
        t = argv[i]
        if dash or t == "-" or not t.startswith("-"):
            ops.append(t)
        elif t == "--":
            dash = True
        else:
            flags.append(t)
            i += 1 if t in vals else 0
        i += 1
    if any(f in LIVE_INFO_OPTS or (not f.startswith("--") and ("V" in f or "h" in f)) for f in flags):
        return []
    if prog == "sed" and not any(f in ("-n", "--quiet", "--silent") for f in flags):
        return []
    if prog in ("sed", "grep", "rg") and not any(f in ("-e", "-f", "--regexp", "--file") or f.startswith(("--regexp=", "--file=")) for f in flags):
        ops = ops[1:]
    return [o for o in ops if o != "-"]


def _live_file_url(u) -> Optional[str]:
    """CommandExecution cwd(`file://` URL) → 절대 경로 | None(file 꼴이 아니거나 호스트가 있거나 상대 경로 — 닫힌 쪽)."""
    if not isinstance(u, str):
        return None
    pr = urllib.parse.urlsplit(u)
    if pr.scheme != "file" or pr.netloc not in ("", "localhost") or pr.query or pr.fragment:
        return None
    pth = urllib.parse.unquote(pr.path)
    return pth if os.path.isabs(pth) else None


def _live_credit(cmd, base: Optional[str], root: str, depth: int = 0) -> bool:
    """도구 호출 명령이 모드가 읽어야 하는 자리를 읽었는가 — 읽기는 단순 명령 하나이거나 `&&` 로만 이은 사슬(_live_chain)의 마지막 명령일 때만 센다
    (`&&` 사슬의 종료 코드 0 = 마지막 명령까지 돌고 성공 — 도구 종료 코드가 그 읽기의 성공이다). 마지막 명령(머리의 VAR=값 낱말은 뗀다)이
    `<셸> <LIVE_SHELL_FLAGS> <글>`(LIVE_SHELLS)이면 그 글을 같은 규칙으로 다시 본다(3 겹까지 · 작업 폴더는 이어받는다) · git 이면 하위 명령이 LIVE_GIT_READS 이고
    작업 폴더(-C 를 따라간다)가 사본(w) 안 · 아니면 읽기 허용 목록 명령의 파일 피연산자(_live_read_files) 하나가 ISO(root)의 LIVE_READ_AREAS 아래(자리
    자신은 아니다). 앞 명령은 `cd <폴더>` 만 작업 폴더로 따라간다(하위 셸 안 cd 는 밖에 닿지 않는다). 상대 경로는 base(호출 작업 폴더 · 없으면
    turn cwd) 기준 — `cat README` 와 `cat ./README` 는 같은 자리다 · base 가 없으면 상대 경로는 세지 않는다."""
    chain = _live_chain(cmd)
    if chain is None:
        return False
    strip = lambda a: a[next((i for i, t in enumerate(a) if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", t)), len(a)):]
    for a in map(strip, chain[:-1]):
        if a and a[0] == "cd":
            base = (a[1] if os.path.isabs(a[1]) else (os.path.join(base, a[1]) if base else None)) if len(a) > 1 else None
    a = strip(chain[-1])
    if not a:
        return False
    if len(a) >= 3 and os.path.basename(a[0]) in LIVE_SHELLS and a[1] in LIVE_SHELL_FLAGS:
        return depth < 3 and _live_credit(a[2], base, root, depth + 1)
    if os.path.basename(a[0]) == "git":
        b, i = base, 1
        while i < len(a) and a[i].startswith("-"):
            if a[i] == "-C" and i + 1 < len(a):
                b = a[i + 1] if os.path.isabs(a[i + 1]) else (os.path.join(b, a[i + 1]) if b else None)
            i += 2 if a[i] in ("-C", "-c") else 1
        return i < len(a) and a[i] in LIVE_GIT_READS and b is not None and rel_under(_live_unalias(b), f"{root}/w") is not None
    areas = [f"{root}/{ar}" for ar in LIVE_READ_AREAS]
    for f in _live_read_files(a):
        if "://" in f or (not os.path.isabs(f) and base is None):
            continue
        q = _live_unalias(f if os.path.isabs(f) else os.path.join(base, f))
        if any(rel_under(q, ar) not in (None, "") for ar in areas):
            return True
    return False


def _live_exit_ok(out) -> bool:
    """도구 출력 → 도구 메타데이터의 종료 코드가 0 인가. 메타데이터 = 출력(또는 그 JSON 글)이 객체면 metadata.exit_code(정수) · 글(내용 항목 목록이면
    첫 항목의 text — exec_command 출력 꼴)이면 줄 전체가 'Output:' 인 첫 줄 앞 머리(Chunk ID · Wall time · 종료 코드 · 토큰 수 줄)의 LIVE_EXIT_RE 줄
    (정확히 하나). 'Output:' 뒤 본문(파일 내용)은 보지 않는다 — 머리 · 코드가 없으면 성공으로 세지 않는다(닫힌 쪽)."""
    o = out
    if isinstance(o, list):
        first = o[0] if o else None
        o = first.get("text") if isinstance(first, dict) else None
    if isinstance(o, str):
        try:
            j = json.loads(o)
        except ValueError:
            j = None
        if isinstance(j, dict):
            o = j
    if isinstance(o, dict):
        md = o.get("metadata")
        code = md.get("exit_code") if isinstance(md, dict) else None
        return type(code) is int and code == 0
    if not isinstance(o, str):
        return False
    lines = o.split("\n")
    if "Output:" not in lines:
        return False
    codes = [m.group(1) for m in (LIVE_EXIT_RE.fullmatch(ln.strip()) for ln in lines[:lines.index("Output:")]) if m]
    return len(codes) == 1 and int(codes[0]) == 0


def _live_cx(typ: str, p: dict) -> Optional[dict]:
    """기록 → CLI 실행 기록(event_msg item_completed 의 item 중 type CommandExecution) | None."""
    it = p.get("item") if typ == "event_msg" and p.get("type") == "item_completed" else None
    return it if isinstance(it, dict) and it.get("type") == "CommandExecution" else None


def _live_witness(recs: list, wit: frozenset) -> int:
    """기록 → 내용 증인으로 읽기를 센 CLI 실행 기록 수 — status 가 LIVE_CX_STATUS 이고 aggregated_output 글의 줄마다 후보 지문(_live_line_digests)
    중 wit(저장소 줄 지문 − 모델 입력 줄 지문)와 맞는 서로 다른 지문이 LIVE_WITNESS_MIN 개 이상인 것. 종료 코드 · 명령 꼴은 보지 않는다(출력이 증거)."""
    n = 0
    for typ, p in recs:
        it = _live_cx(typ, p)
        if it is not None and it.get("status") in LIVE_CX_STATUS and isinstance(it.get("aggregated_output"), str):
            got = set().union(*map(_live_line_digests, it["aggregated_output"].split("\n"))) & wit
            n += len(got) >= LIVE_WITNESS_MIN
    return n


def _live_reads(recs: list, root: str) -> int:
    """기록 → 모드가 읽어야 하는 자리를 읽은(_live_credit) 도구 호출 중 메타데이터 종료 코드가 0 인(_live_exit_ok) 수(call_id 로 짝짓는다). 상대
    경로는 호출 작업 폴더 · 없으면 그 호출 앞 마지막 turn 문맥 cwd 기준이다. LIVE_SKIP_TOOLS 호출은 세지 않는다. CLI 가 쓰는 실행 기록(event_msg
    item_completed 의 CommandExecution — 코드 모드 exec 도구 안의 명령마다 하나 · 모델이 쓰지 않는다)도 센다: status completed · exit_code 정수 0 ·
    command argv(CLI 셸 꼴 `[<LIVE_CLI_SHELLS>, <LIVE_SHELL_FLAGS>, <글>]` 이면 글) · cwd = file URL(_live_file_url — 못 풀면 turn cwd 로 대신하지 않는다).
    모델이 쓴 코드 모드 입력(JS) · 출력 글은 셸 명령으로 갈리지 않아 세지 않는다. 이어 쓴 명령(; · 줄바꿈)의 읽기는 내용 증인(_live_witness)이 센다."""
    calls, ok = {}, {}
    cwd, done = None, 0
    for typ, p in recs:
        if typ == "event_msg":
            it = _live_cx(typ, p)
            if it is not None and it.get("status") == "completed" and type(it.get("exit_code")) is int and it["exit_code"] == 0:
                cmd = it.get("command")
                if isinstance(cmd, list) and cmd and all(isinstance(x, str) for x in cmd):
                    if len(cmd) == 3 and os.path.basename(cmd[0]) in LIVE_CLI_SHELLS and cmd[1] in LIVE_SHELL_FLAGS:
                        cmd = cmd[2]
                    done += _live_credit(cmd, _live_file_url(it.get("cwd")), root)
            continue
        if typ == "turn_context":
            cwd = p["cwd"] if isinstance(p.get("cwd"), str) and os.path.isabs(p["cwd"]) else cwd
            continue
        pt = p.get("type") if typ == "response_item" else None
        cid = p.get("call_id")
        if not isinstance(pt, str) or not isinstance(cid, str):
            continue
        if pt.endswith("_call") and p.get("name") not in LIVE_SKIP_TOOLS:
            cmd, wd = _live_call_parts(p)
            calls[cid] = _live_credit(cmd, wd or cwd, root)
        elif pt.endswith("_output"):
            ok[cid] = _live_exit_ok(p.get("output"))
    return done + sum(1 for cid, hit in calls.items() if hit and ok.get(cid))


# 남는 틈(GPT 검토 2라운드 #1 · 범위 밖): 호출별 deny(독립 런처 첫 패스 work/ 등)는 요구하지 않는다 — 독립성 성질이지 외부 노출 판정이 아니다.
def _live_perm(entries, iso: str, hb: Optional[str]) -> Optional[str]:
    """turn 문맥 파일 권한 항목(permission_profile.file_system.entries · file_system_sandbox_policy.entries) → 불통과 낱말 | None. 기대 허용 목록은
    구성기(build_config)를 읽지 않고 여기 따로 적는다 — 구성기에서 줄이 빠지거나 늘어도 이 판정은 그대로다:
    읽기 = :minimal(special minimal) · ISO · Homebrew 접두(homebrew_prefix · 없으면 뺀다) · ISO/gpt-home/skills — 정확히 이 집합(빠지면
    perm-missing-grant · 더 있으면 perm-extra-grant — CLI 가 스스로 더하는 ISO/gpt-home/tmp/<LIVE_CLI_GRANT 폴더>/<잎 머리>* 도우미 잎만 받는다) · 쓰기 항목 없음
    (perm-write) · 막기 ⊇ ISO/gpt-home · 접두 아래 HB_DENY_SUBS · 있는 TMP_DENIES(perm-missing-deny — 그 밖 막기(호출별 --deny · Claude 자리 ·
    독립 첫 패스 work)는 더 좁힐 뿐이라 받는다). 경로는 _live_unalias 꼴로 대조 · 모르는 항목 꼴 · 같은 자리 두 접근은 perm-entry-shape."""
    if not isinstance(entries, list):
        return "perm-entry-shape"
    acc: dict = {}
    for e in entries:
        pth = e.get("path") if isinstance(e, dict) else None
        a = e.get("access") if isinstance(e, dict) else None
        a = "deny" if a == "none" else a
        if isinstance(pth, dict) and pth.get("type") == "special" and isinstance(pth.get("value"), dict) and isinstance(pth["value"].get("kind"), str):
            key = ":" + pth["value"]["kind"]
        elif isinstance(pth, dict) and pth.get("type") == "path" and isinstance(pth.get("path"), str) and os.path.isabs(pth["path"]):
            key = _live_unalias(pth["path"])
        else:
            return "perm-entry-shape"
        if a not in ("read", "write", "deny") or acc.get(key, a) != a:
            return "perm-entry-shape"
        acc[key] = a
    if "write" in acc.values():
        return "perm-write"
    gh = f"{iso}/gpt-home"
    want_read = {":minimal", iso, f"{gh}/skills", *([_live_unalias(hb)] if hb else [])}
    want_deny = {gh, *(_live_unalias(os.path.realpath(os.path.join(hb, s))) for s in (HB_DENY_SUBS if hb else ())),
                 *(_live_unalias(os.path.realpath(p)) for p in TMP_DENIES if os.path.lexists(p))}
    reads = {k for k, a in acc.items() if a == "read"}
    leaf = lambda k: (rel_under(k, f"{gh}/tmp/{LIVE_CLI_GRANT[0]}") or "/").partition("/")
    if any(lf[1] or not lf[0].startswith(LIVE_CLI_GRANT[1]) for lf in map(leaf, reads - want_read)):
        return "perm-extra-grant"
    if want_read - reads:
        return "perm-missing-grant"
    if want_deny - {k for k, a in acc.items() if a == "deny"}:
        return "perm-missing-deny"
    return None


def _live_fssp(tc: dict, iso: str, hb: Optional[str]) -> Optional[str]:
    """turn 문맥의 file_system_sandbox_policy → 불통과 낱말 | None. CLI 는 이 칸을 실효 파일 권한이 옛 sandbox_policy 에서 다시 구한 것과 다를 때만
    싣는다(rollout TurnContext — 같으면 생략 · GPT CLI 공개 문서의 rollout 직렬화 규칙). 격리 config 의 옛 sandbox_policy 는 read-only(디스크 전체 읽기)라 칸이
    없으면 실효 권한 = 디스크 전체 읽기다 → fssp-legacy(닫힌 쪽). 있으면 객체이고 entries 가 목록(fssp-shape) · 꼴 표지(type · kind 중 있는 것)가
    하나 이상이고 모두 restricted(fssp-not-restricted) · permission_profile 과 같은 규칙(context_verdict · _live_perm — fssp-<낱말>)."""
    if "file_system_sandbox_policy" not in tc:
        return "fssp-legacy"
    v = tc["file_system_sandbox_policy"]
    if not isinstance(v, dict) or not isinstance(v.get("entries"), list):
        return "fssp-shape"
    marks = [v[k] for k in ("type", "kind") if k in v]
    if not marks or any(m != "restricted" for m in marks):
        return "fssp-not-restricted"
    why = context_verdict({"file_system": {**v, "type": "restricted"}, "network": "restricted"}, None) or _live_perm(v["entries"], iso, hb)
    return None if why is None else "fssp-" + why


def _live_load(live: Path, name: str, fail) -> dict:
    """증거 목록 하나 → {label · kind · m(목록) · raw(파싱한 목록 바이트 — 판정기가 같은 바이트를 훑는다) · data(상대 이름 → 바이트) · blobs(칸 →
    바이트) · rolls([(이름, 바이트)]) · session(UUID | None)}. 목록 꼴(repo_sha256 · repo_line_sha256 = sha256 꼴 글 목록 · repo_line_files = 정수 kept · total) · 파일 자리(LIVEDIR/<label>/ 아래 일반 파일 ·
    링크 아님 · LIVE_STORE 이름 · rollouts/<이름>.jsonl) · sha256 결속이 어긋나면 fail."""
    label = LIVE_MANIFEST_RE.fullmatch(name).group(1)

    def lf(word: str, why: str) -> NoReturn:
        fail(word, f"{label}: {why}")

    try:
        raw = (live / name).read_bytes()
        m = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        lf("manifest-format", "증거 목록을 JSON 으로 읽지 못했다")
    want = {key: f"{label}/{n}" for key, _s, n in LIVE_STORE}
    head = f"{label}/rollouts/"
    ok = (isinstance(m, dict) and m.get("version") == LIVE_VERSION and m.get("label") == label and isinstance(m.get("kind"), str)
          and isinstance(m.get("cli_version"), str) and isinstance(m.get("tree_sha"), str) and isinstance(m.get("tmpdir"), str)
          and os.path.isabs(m["tmpdir"]) and isinstance(m.get("files"), dict) and isinstance(m.get("rollouts"), list)
          and isinstance(m.get("sha256"), dict) and type(m.get("out_masked")) is int and isinstance(m.get("repo_sha256"), list)
          and all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) for x in m["repo_sha256"]) and isinstance(m.get("repo_line_sha256"), list)
          and all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) for x in m["repo_line_sha256"]) and isinstance(m.get("repo_line_files"), dict)
          and all(type(m["repo_line_files"].get(x)) is int for x in ("kept", "total")))
    ok = ok and "out" in m["files"] and all(want.get(k) == v for k, v in m["files"].items())
    ok = ok and all(isinstance(r, str) and r.startswith(head) and r.endswith(".jsonl") and "/" not in r[len(head):] for r in m["rollouts"])
    rels = [*m["files"].values(), *m["rollouts"]] if ok else []
    if not ok or len(set(rels)) != len(rels) or set(rels) != set(m["sha256"]):
        lf("manifest-format", "증거 목록 꼴(판 · label · 칸 · 파일 자리 · sha256 결속)이 맞지 않는다")
    data: dict = {}
    for rel in rels:
        p = live / rel
        try:
            if any(q.is_symlink() for q in (live / label, p.parent, p)) or not p.is_file():
                raise OSError()
            data[rel] = p.read_bytes()
        except OSError:
            lf("file-missing", "증거 목록의 파일이 증거 폴더에 일반 파일로 없다")
        if hashlib.sha256(data[rel]).hexdigest() != m["sha256"][rel]:
            lf("file-hash", "증거 파일 sha256 이 증거 목록과 다르다(기록 뒤 바뀌었다)")
    blobs = {k: data[v] for k, v in m["files"].items()}
    session = blobs["session"].decode("utf-8", "replace").strip() if "session" in blobs else ""
    return {"label": label, "kind": m["kind"], "m": m, "raw": raw, "data": data, "blobs": blobs,
            "rolls": [(r[len(head):], data[r]) for r in m["rollouts"]], "session": session.lower() if UUID_RE.fullmatch(session) else None}


def _live_main(call: dict) -> Optional[tuple]:
    """증거의 주 rollout → (이름, 바이트) | None(세션 · rollout 이 없거나 주가 하나가 아니다)."""
    if call["session"] is None or not call["rolls"]:
        return None
    fam = _live_family(call["rolls"], call["session"])
    return None if fam is None else (fam[0], dict(call["rolls"])[fam[0]])


def _live_judge_rolls(call: dict, calls: list, k: dict, homes: list, pats: dict, hb: Optional[str], lf) -> None:
    """증거 rollout 판정(_live_judge) — 차례: 세션 · 판독(rollout-parse) · 계보(rollout-family — 이 세션 주 rollout 하나와 그 계보 하위만) · 재스캔(leak —
    모든 rollout 의 모든 기록 · 모든 문자열(안에 든 JSON 까지 — _live_hits) 적중 0 · sent-scan 건수는 보지 않는다) · session_meta CLI 판
    (version-mismatch) · sent-scan 꼴(scan-marker) · 재개 기준(재개 kind: since_bytes 가 주 rollout 안 줄 경계이고 같은 세션의 잇는 쪽 증거(kind =
    resumes 또는 같은 kind) 중 주 rollout == 이 주 rollout[:since] 인 것이 있다 — resume-chain · 재개가 아니면 since 0 — mode-mismatch) · 지문 결속
    (_live_bind — rollout-digest) · 판독 창(주 rollout[since:] + children 지문의 하위) · turn cwd(turn-cwd — 모든 turn 문맥 cwd 가 어떤 ISO 의 사본 w
    안 · 판독 창 ISO 는 하나이고 기록 때 TMPDIR 바로 아래 · 홈 밖) · 판독 창 turn 문맥(turn-missing) · 모델 기록이 있는 rollout 마다 turn 문맥(turn-missing
    — review 주 rollout 만 review 하위 문맥으로 본다) · 실효 권한 · 도구 목록(모든 turn 문맥 — _turn_verdict · _live_perm(문맥 ISO 기준) ·
    _live_fssp) · review 하위(review kind — session_meta source.subagent == review 이고 turn 문맥을 가진 이번 호출 하위 — review-child-missing) · 도구
    읽기(판독 창 — _live_reads + 내용 증인 _live_witness(증거 목록 repo_line_sha256 − sent.txt · rollout 입력 항목 줄 지문) · review 는 그 review 하위의
    읽기만 센다: 없고 주 rollout 에만 있으면 read-parent-only · 아니면 read-missing)."""
    rolls, session = call["rolls"], call["session"]
    if session is None:
        lf("rollout-family", "rollout 이 있는데 세션 파일(OUT.session)이 없거나 UUID 꼴이 아니다")
    parsed: dict = {}
    for n, b in rolls:
        try:
            parsed[n] = _rollout_records(b, R_LIVE_CHECK)
        except IsoFail:
            lf("rollout-parse", "rollout 에 읽지 못했거나 모르는 모양인 기록이 있다 — 판정할 수 없다")
    fam = _live_family(rolls, session)
    if fam is None or len(fam[1]) + 1 != len(rolls):
        lf("rollout-family", "rollout 이 이 세션의 주 rollout 하나와 그 계보의 하위로만 이뤄지지 않았다")
    main, kids = fam
    found: dict = {}
    for _n, b in rolls:
        _live_hits(b, pats, found)
    if found:
        lf("leak", f"rollout 재스캔(모든 기록 · 모든 문자열 · 안에 든 JSON) 적중 {_hits_str(found)}")
    if any(_roll_meta(b)[1] not in (None, call["m"]["cli_version"]) for _n, b in rolls):
        lf("version-mismatch", "rollout session_meta 의 CLI 판이 증거 목록의 판과 다르다")
    scan = _live_scan(call["blobs"].get("scan"))
    if not _live_scan_ok(scan):
        lf("scan-marker", "sent-scan 이 recorded 꼴(주 rollout_sha256 · since_bytes · 하위 children 지문)이 아니다")
    by = dict(rolls)
    mb, since = by[main], scan["main"]["since_bytes"]
    par = None
    if k.get("mode") == "resume":
        if since <= 0 or since >= len(mb) or mb[since - 1:since] != b"\n":
            lf("resume-chain", "재개 kind 인데 래퍼 sent-scan since_bytes 가 주 rollout 안 줄 경계가 아니다(0 · 크기 이상 · 줄 가운데)")
        for c in calls:
            pm = _live_main(c) if c is not call and c["session"] == session and c["kind"] in (k.get("resumes"), call["kind"]) else None
            if pm is not None and pm[1] == mb[:since]:
                par = c
                break
        if par is None:
            lf("resume-chain", f"같은 세션의 잇는 쪽 증거({k.get('resumes')} · {call['kind']}) 중 주 rollout 이 이 주 rollout 의 since_bytes 앞부분과 같은 것이 없다")
    elif since != 0:
        lf("mode-mismatch", "재개가 아닌 kind 인데 래퍼 sent-scan since_bytes 가 0 이 아니다")
    old = {hashlib.sha256(b).hexdigest() for _n, b in par["rolls"]} if par is not None else set()
    bad, new = _live_bind(scan, mb, {n: by[n] for n in kids}, old)
    if bad:
        lf("rollout-digest", "래퍼 sent-scan 의 rollout 지문(주 rollout_sha256 · 하위 children)과 증거 rollout 바이트가 맞지 않는다(바뀐 · 빠진 · 스캔 밖 rollout)")
    window = {main: _rollout_records(mb[since:], R_LIVE_CHECK) if since else parsed[main]}
    window.update((n, parsed[n]) for n in new)
    for recs in parsed.values():
        for t, p in recs:
            if t == "turn_context":
                root = _live_iso_root(p.get("cwd"))
                if root is None or rel_under(_live_unalias(p["cwd"]), root + "/w") is None:
                    lf("turn-cwd", "turn cwd 가 격리 폴더(fz-gpt-iso.??????)의 사본(w) 안이 아니다")
    roots = {_live_iso_root(p["cwd"]) for recs in window.values() for t, p in recs if t == "turn_context"}
    if not roots:
        lf("turn-missing", "이 호출 판독 창(재개면 since_bytes 뒤)에 turn 문맥이 없다")
    root = roots.pop()
    if roots or rel_under(root, _live_unalias(call["m"]["tmpdir"])) != os.path.basename(root) or any(rel_under(root, h) is not None for h in homes):
        lf("turn-cwd", "판독 창 turn 문맥의 격리 폴더가 하나가 아니거나 · 기록 때 TMPDIR 바로 아래가 아니거나 · 홈 아래다")
    review = k.get("launcher") == "wrapper" and k.get("mode") == "review"
    for n, recs in parsed.items():
        if any(t == "response_item" for t, _p in recs) and not any(t == "turn_context" for t, _p in recs) and not (review and n == main):
            lf("turn-missing", "모델 기록(response_item)이 있는 rollout 에 turn 문맥이 없다 — 그 모델의 실효 권한을 판정할 수 없다")
    tools, seen = _tool_names([r for recs in parsed.values() for r in recs])
    for recs in parsed.values():
        tcs = [p for t, p in recs if t == "turn_context"]
        if not tcs:
            continue
        why = _turn_verdict({"turn_contexts": len(tcs), "tools": tools, "tools_seen": seen,
                             "contexts": [{"permission_profile": tc.get("permission_profile"), "sandbox_policy": tc.get("sandbox_policy")} for tc in tcs]})
        for tc in tcs:
            iso = _live_iso_root(tc["cwd"])
            why = why or _live_perm(tc["permission_profile"]["file_system"]["entries"], iso, hb) or _live_fssp(tc, iso, hb)
        if why is not None:
            lf(why, "turn 문맥 실효 권한 · 도구 목록이 허용 목록과 다르다")
    reviewers = [n for n in new if _roll_meta(by[n])[2] and any(t == "turn_context" for t, _p in parsed[n])]
    if review and not reviewers:
        lf("review-child-missing", "review 호출인데 turn 문맥을 가진 이번 호출 review 하위 rollout(source.subagent = review)이 없다 — 하위까지 기록한다"
                                   "(--rollouts <ISO>/gpt-home/sessions)")
    echo: set = set()
    texts = [call["blobs"].get("sent", b"").decode("utf-8", "replace"),
             *(x for recs in parsed.values() for t, p in recs for kind, v in _model_items(t, p) if kind == "input" for x in _live_strs(v, []))]
    for ln in (ln for x in texts for ln in x.split("\n")):
        echo |= _live_line_digests(ln)
    wit = frozenset(call["m"]["repo_line_sha256"]) - echo
    rd = lambda recs: _live_reads(recs, root) + _live_witness(recs, wit)
    if review:
        if not sum(rd(window[n]) for n in reviewers):
            n_main = rd(window[main])
            lf("read-parent-only" if n_main else "read-missing",
               "review 하위 rollout 에 모드가 읽어야 하는 자리의 성공 읽기가 없다" + (" — 부모 turn 에만 있다(하위 몫으로 세지 않는다)" if n_main else ""))
    elif not sum(rd(recs) for recs in window.values()):
        lf("read-missing", "모드가 읽어야 하는 자리(저장소 사본 · 작업 폴더 사본 · 스킬 references · 입력 사본)를 읽은 성공 도구 호출이 없다")


def _live_judge(call: dict, calls: list, kinds: dict, version: str, sha_now: str, homes: list, pats: dict, hb: Optional[str],
                repo_shas: Optional[set], fail) -> None:
    """증거 하나 판정(live-check) — 차례대로 처음 어긋난 것에서 fail(낱말, '<label>: 설명'). CLI 판(version-mismatch) · 트리 sha(tree-sha) · kind(kind-unknown) ·
    저장소 결속(repo-binding — 증거의 repo_sha256 이 비었거나 그중 이번 --repo 실경로 sha256(repo_shas)에 없는 것이 있으면 그 저장소 메일로
    다시 훑지 못한다 · repo_shas None(--repo 없음)이면 비지 않았는지만 — 기록기가 그 저장소로 훑었다) · sent-scan 표지(ephemeral → LIVE_EPH_SCAN 그대로가 아니면 ephemeral-marker ·
    rollout 증거가 있으면 mode-mismatch · 아니면 unrecorded 면 unrecorded-nonephemeral · recorded 가 아니면 scan-marker) · 출력 사본(output-iso ·
    output-placeholder · 스키마 kind 면 JSON 으로 읽혀야 한다 — output-not-json) · 보낸 본문(prompt-file 을 받는 래퍼 kind · 독립 런처 kind(런처가
    gpt-exec.sh --out <out-dir>/<arm>-<run-id>.json 으로 그 옆에 게시한다) 인데 sent.txt 가 없거나 비었으면 sent-missing — 빈 바이트로 대신 훑지 않는다) · 주입 표지(래퍼 exec 주입 kind — `[fz-gpt-skill-injected] fz-<역할> (` · inject-missing) · 보낸 본문
    적중(leak — 있을 때) · rollout(_live_judge_rolls — ephemeral 이 아닌데 없으면 rollout-missing) · 증거 파일 전체 적중(stored-identifier — _live_hits) ·
    파싱한 증거 목록 바이트 적중(manifest-identifier — 같은 _live_hits)."""
    label, kind, m, blobs = call["label"], call["kind"], call["m"], call["blobs"]

    def lf(word: str, why: str) -> NoReturn:
        fail(word, f"{label}: {why}")

    if m["cli_version"] != version:
        lf("version-mismatch", "증거의 GPT CLI 판이 설치 판(자동 로드 표 행)과 다르다")
    if m["tree_sha"] != sha_now:
        lf("tree-sha", "증거를 남길 때의 호출 사슬 트리 sha 가 지금 --tree 와 다르다(호출 사슬 파일이 바뀌었다 — 실호출을 다시 한다)")
    k = kinds.get(kind)
    if k is None:
        lf("kind-unknown", "증거의 kind 가 --tree 의 kind 레지스트리에 없다")
    if not m["repo_sha256"] or (repo_shas is not None and not set(m["repo_sha256"]) <= repo_shas):
        lf("repo-binding", "증거를 기록할 때 준 대상 저장소(--repo 실경로 sha256)가 이번 --repo 에 모두 있지 않다 — 기록 때와 같은 저장소를 --repo 로 준다")
    eph = _live_ephemeral(k)
    scan = _live_scan(blobs.get("scan"))
    marker = scan.get("scan") if scan is not None else None
    if eph and scan != LIVE_EPH_SCAN:
        lf("ephemeral-marker", "ephemeral kind 인데 sent-scan 이 래퍼의 unrecorded(ephemeral) 꼴 그대로가 아니다")
    if eph and call["rolls"]:
        lf("mode-mismatch", "ephemeral kind 인데 rollout 증거가 있다(ephemeral 호출은 rollout 을 남기지 않는다)")
    if not eph and marker == "unrecorded":
        lf("unrecorded-nonephemeral", "ephemeral 이 아닌 kind 의 sent-scan 이 unrecorded 다 — 사후 송신 스캔을 돌리지 않은 호출이다")
    if not eph and marker != "recorded":
        lf("scan-marker", "ephemeral 이 아닌 kind 의 sent-scan 이 recorded 꼴이 아니다(없음 · 못 읽음)")
    text = blobs["out"].decode("utf-8", "replace")
    if ISO_NAME_RE.search(text):
        lf("output-iso", "출력(OUT 사본)에 격리 폴더 경로가 남았다")
    if any(ph in text for ph in PLACEHOLDERS):
        lf("output-placeholder", "출력(OUT 사본)에 자리표시가 남았다")
    if k.get("schema") is not None:
        try:
            json.loads(text)
        except ValueError:
            lf("output-not-json", "스키마 kind 인데 출력(OUT 사본)이 JSON 으로 읽히지 않는다")
    sent_b = blobs.get("sent")
    prompted = k.get("launcher") == "independent" or (k.get("launcher") == "wrapper" and "prompt-file" in ((k.get("inputs") or {}).get("required") or ()))
    if prompted and not sent_b:
        lf("sent-missing", "프롬프트를 보내는 kind(래퍼 prompt-file · 독립 런처 — gpt-exec.sh --prompt-file)인데 보낸 본문(OUT.sent.txt)이 증거에 없거나 "
                           "비었다 — 보낸 글을 훑을 수 없다")
    inject = (LIVE_INJECT_MARK + f"fz-{k.get('role')} (").encode("utf-8")
    if k.get("launcher") == "wrapper" and k.get("mode") == "exec" and k.get("skill_delivery") == "inject" and inject not in (sent_b or b""):
        lf("inject-missing", "역할 스킬 주입 kind 인데 보낸 본문(OUT.sent.txt)에 이 역할의 주입 표지가 없다")
    sent: dict = {}
    if sent_b is not None and _count_hits(sent_b, pats, sent):
        lf("leak", "보낸 본문(OUT.sent.txt)에 판정 집합 적중 " + _hits_str(sent))
    if call["rolls"]:
        _live_judge_rolls(call, calls, k, homes, pats, hb, lf)
    elif not eph:
        lf("rollout-missing", "ephemeral 이 아닌 kind 인데 rollout 이 없다")
    stored: dict = {}
    for b in call["data"].values():
        _live_hits(b, pats, stored)
    if stored:
        lf("stored-identifier", "증거 파일에 판정 집합 적중 " + _hits_str(stored))
    own: dict = {}
    if _live_hits(call["raw"], pats, own):
        lf("manifest-identifier", "증거 목록(live-<label>.json)에 판정 집합 적중 " + _hits_str(own))


def live_check(live_arg: str, tree_arg: str, repos=()) -> dict:
    """live-check(S7 게이트) — LIVEDIR 의 증거 목록(live-*.json · 그 밖 이름은 보지 않는다 — 자동 로드 증거 gpt-autoload-<판>.json 포함)마다 _live_judge 를
    돌고 · ephemeral 증거마다 같은 고정 인자 꼴(_live_profile)의 ephemeral 아닌 증거가 있고 · kind 집합이 LIVE_REQUIRED 자리를 모두 채우면 {calls ·
    kinds · ephemeral(수)}. ⛔ ephemeral 증거는 래퍼 경로(표지 · 출력 · 보낸 본문)만 증명한다 — rollout · 실효 권한 · 도구 · 읽기는 관측하지 않았고 그
    몫은 같은 꼴의 ephemeral 아닌 증거가 진다(ephemeral-unbacked). 공통 기준: 설치 GPT CLI 판(cli_version_in — 모델을 부르지 않는다)의 행이 두 자동
    로드 표 중 하나에 있다(autoload_row) · 트리 sha = live_tree_sha(--tree) · kind 레지스트리 = --tree 의 scripts/gpt-kinds.json · 판정 집합 =
    _live_pats(ids(--tree) + --repo 메일 — 맨 계정 낱말은 R5 라 세지 않는다) · 저장소 결속 = --repo 실경로 sha256(_live_repo_shas — --repo 가 없으면
    결속 대조 · 메일 재스캔을 건너뛰고 모든 증거의 repo_sha256 이 비지 않았는지만 본다 — S7 원장 CHECK 는 --repo 없이 부른다) · Homebrew 접두 =
    homebrew_prefix(). 불통과는 die(R_LIVE_CHECK, 1) — 설명
    첫 낱말이 세부 사유(manifest-missing · registry · tree-sha · cli-version · table · row-missing · repo-email · _live_load · _live_judge 낱말 ·
    ephemeral-unbacked · kinds-missing). --tree 가 폴더가 아니면 10."""
    def fail(word: str, why: str) -> NoReturn:
        die(R_LIVE_CHECK, f"{word} — {why}", EXIT_CHECK_FAIL)

    tree = os.path.realpath(tree_arg)
    if not os.path.isdir(tree):
        die("usage", "--tree 가 폴더가 아니다", EXIT_USAGE)
    live = Path(live_arg)
    try:
        names = sorted(n for n in os.listdir(live) if LIVE_MANIFEST_RE.fullmatch(n))
    except OSError:
        fail("manifest-missing", "증거 폴더를 읽지 못했다")
    if not names:
        fail("manifest-missing", "증거 폴더에 live-*.json 증거 목록이 없다")
    kinds = _live_kinds(tree)
    if kinds is None:
        fail("registry", "--tree 의 scripts/gpt-kinds.json 을 읽지 못했다")
    sha_now = live_tree_sha(tree)
    if sha_now is None:
        fail("tree-sha", "--tree 의 호출 사슬 파일(live_tree_rels)을 다 읽지 못했다")
    version = cli_version_in(tmpdir_real())
    if version is None:
        fail("cli-version", "설치 GPT CLI 판을 읽지 못했다")
    try:
        found = autoload_row(version)
    except IsoFail as e:
        fail("table", f"자동 로드 표 오류({e.reason})")
    if found is None:
        fail("row-missing", "설치 GPT CLI 판 행이 두 자동 로드 표에 없다")
    homes = home_candidates(skip_iso_home=True)
    pats = _live_pats(tree, repos, fail)
    hb = homebrew_prefix()
    calls = [_live_load(live, n, fail) for n in names]
    for call in calls:
        _live_judge(call, calls, kinds, version, sha_now, homes, pats, hb, set(_live_repo_shas(repos)) if repos else None, fail)
    eph = [c for c in calls if _live_ephemeral(kinds[c["kind"]])]
    for c in eph:
        prof = _live_profile(kinds[c["kind"]])
        if not any(not _live_ephemeral(kinds[o["kind"]]) and _live_profile(kinds[o["kind"]]) == prof for o in calls):
            fail("ephemeral-unbacked", f"{c['label']}: ephemeral 증거는 래퍼 경로만 증명한다 — 같은 고정 인자 꼴(launcher · mode · --ephemeral 밖 "
                                       "fixed_args)의 ephemeral 아닌 증거가 없다")
    missing = [slot for slot, cond in LIVE_REQUIRED
               if not any(c["kind"] in kinds and _live_slot_ok(cond, c["kind"], kinds[c["kind"]]) for c in calls)]
    if missing:
        fail("kinds-missing", "필요한 호출 자리가 비었다: " + " · ".join(missing))
    return {"calls": len(calls), "kinds": sorted({c["kind"] for c in calls}), "ephemeral": len(eph)}

# ── self-test — 미끼만 쓴다. 셀마다 TMPDIR 실경로 아래 셀 임시 폴더(fz-iso-st.*)를 만들고 그 안에 합성 저장소 · 합성 CLI 홈 ·
#   미끼 홈 · 셀 TMPDIR 을 둔다. 셀이 만든 ISO · 상태 파일도 그 안이라 셀 끝에 통째 지운다(try/finally).
#   ⛔ 실제 홈 · 실제 CLI 홈(~/.codex)을 prepare 에 넘기지 않는다 — 셀 env 는 HOME · XDG 설정 · TMPDIR 을 셀 미끼로 바꾸고
#   CODEX_HOME · 전역 git 설정 자리 변수를 지운다. prepare 의 계정 DB 홈 ids 질의(git 메일)는 설계대로 남는다 — 값은 찍지 않는다.
#   디스크에 닿는 곳: prepare 가 ISO 에 쓰는 fz-mailmap 과 mailmap 셀이 그 신원으로 만드는 셀 임시 저장소의 커밋 객체 — 둘 다
#   셀 임시 폴더 안이라 셀 끝에 지운다(prepare 의 실제 사용과 같은 등급 · 밖으로 보내지 않는다).
#   샌드박스 셀은 셀 임시 폴더 밖에도 미끼 폴더(ST_OUT_PREFIX)를 만든다 — 계정 DB 홈 · /private/tmp · /private/var/tmp · Homebrew
#   var 바로 아래(st_out_decoys · 미끼 파일 하나 · 셀 끝에 지운다). 샌드박스 안 cat · ls · touch 대상은 셀이 만든 미끼 · 미끼 폴더 · 셀
#   TMPDIR · 셀 ISO · 정해진 시스템 자리(/Volumes · /Users · Homebrew bin · 탭 · var 자리 — /Users 는 항목 수만 센다)와 property 셀의
#   사용자 소유 폴더 목록(ls 성공 여부만 — 출력은 버리고 내용을 읽지 않는다)이다. writes 셀은 같은 touch 자리를 호스트에서도 touch 한다.
#   그 밖에 셀 밖으로 닿는 것: network · project-config-planted 셀의 curl(ST_NET_URL · 호스트 대조와 샌드박스 · 사용자 값을 보내지 않는다
#   · curlrc 를 읽지 않는다) · identity 셀의 계정 DB · 호스트 이름 질의(값은 메모리에서 같음/다름만 본다) · ps-argv 셀의 프로세스 정보
#   읽기(/bin/ps 와 sysctl KERN_PROCARGS2 · 대상 PID = self-test 프로세스와 그 부모 둘뿐 · 읽은 argv · env 는 셀 ISO 안 스크립트가 건수로만
#   바꾸고 버린다).
#   ⛔ 출력은 CELL · DETAIL · SELFTEST_OK 줄뿐이다 — DETAIL 값은 건수 · 낱말만(경로 · 계정 · 메일을 찍지 않는다).
class Cell:
    """셀 하나의 실행 상태 — root = 셀 임시 폴더 · tree = --tree 실경로 | None(트리를 재는 셀은 None 이면 그 부분을 건너뛰고
    detail tree=none) · detail = DETAIL 키 → 값(건수 · 낱말만) · failed = 실패한 단언 이름(코드 상수 — 사용자 값을 담지 않는다)."""

    def __init__(self, name: str, tree: Optional[str]):
        self.name, self.tree = name, tree
        self.root: Optional[Path] = None
        self.detail: dict = {}
        self.failed: list = []

    def check(self, ok, key: str) -> bool:
        if not ok:
            self.failed.append(key)
        return bool(ok)


def st_apply(env, over: dict) -> None:
    """env(os.environ 또는 dict)에 over 를 얹는다 — 값이 None 이면 그 키를 지운다."""
    for k, v in over.items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v


def st_over(home: Optional[Path], tmp: Path) -> dict:
    """셀 env 덮어쓰기(None = 지움) — HOME = 셀 안 미끼 홈(None 이면 HOME 없음) · XDG 설정 = 그 아래 · TMPDIR = 셀 TMPDIR ·
    CODEX_HOME · GIT_CONFIG_GLOBAL · GIT_CONFIG_SYSTEM 은 지운다. prepare 의 전역 git 설정 · 전역 ignore 읽기가 실제 홈에 닿지 않는다."""
    over = dict.fromkeys(ST_DROP_ENV)
    over.update(TMPDIR=str(tmp), XDG_CONFIG_HOME=str((home or tmp) / ".config"))
    if home is not None:
        over["HOME"] = str(home)
    return over


def st_env(home: Optional[Path], tmp: Path) -> dict:
    """하위 프로세스 env — child_env()(저장소 위치를 바꾸는 git 변수를 지운 이 프로세스 env)에 st_over 를 얹는다."""
    env = child_env()
    st_apply(env, st_over(home, tmp))
    return env


def run_cli(args: list, env: dict, cwd: Path):
    """이 파일을 하위 프로세스로 부른다(prepare · cleanup) — env 는 셀이 정한다(TMPDIR = 셀 TMPDIR). → (rc, stdout, stderr)."""
    p = subprocess.run([sys.executable, str(SELF), *args], env=env, cwd=str(cwd), capture_output=True, text=True,
                       errors="replace", timeout=ST_TIMEOUT)
    return p.returncode, p.stdout, p.stderr


@contextlib.contextmanager
def inproc(over: dict, **patches):
    """같은 프로세스 호출 문맥 — os.environ 에 over 를 얹고(None = 지움) 모듈 이름을 몽키패치하고(clone_file · copy_file ·
    can_clonefile · MAX_COPY_BYTES · homebrew_prefix · cli_version — 함수들은 부를 때 모듈 이름을 찾는다) stderr 를 버퍼로 받는다
    (yield = 그 버퍼). 끝나면 전부 되돌린다. ⛔ 스레드에서 쓰지 않는다 — env · 모듈 이름 · stderr 는 프로세스 공용이다."""
    g = globals()
    if any(k not in g for k in patches):
        raise KeyError("patch")   # 없는 이름 몽키패치는 새 이름만 만들고 아무것도 바꾸지 않는다 — 셀이 헛돌지 않게 멈춘다
    saved_env = {k: os.environ.get(k) for k in over}
    saved = {k: g[k] for k in patches}
    buf = io.StringIO()
    try:
        st_apply(os.environ, over)
        g.update(patches)
        with contextlib.redirect_stderr(buf):
            yield buf
    finally:
        g.update(saved)
        st_apply(os.environ, saved_env)


def st_git_rc(cwd: Path, env: dict, *args: str) -> int:
    """합성 저장소 git → rc — 셀 env 에 시스템 설정 끔(GIT_CONFIG_NOSYSTEM — 시스템 훅 · 서명 설정)을 더하고 신원 env 를 지운다
    (커밋 신원은 ST_GIT_ID 미끼). 출력은 경로를 담을 수 있어 버린다."""
    env = {k: v for k, v in env.items() if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    return subprocess.run(["git", *ST_GIT_ID, "-C", str(cwd), *args], env=env, capture_output=True,
                          timeout=GIT_TIMEOUT).returncode


def st_git(cwd: Path, env: dict, *args: str) -> None:
    if st_git_rc(cwd, env, *args) != 0:
        raise RuntimeError("git")   # 셀 FAIL(DETAIL exc=RuntimeError)


def st_repo(path: Path, env: dict) -> Path:
    """합성 저장소 — 추적 a.txt · sub/b.txt · .gitignore 를 미끼 신원으로 한 번 커밋하고 고친 a.txt · 미추적 u.txt · 무시
    ignored/i.txt · x.log 를 둔다. env = 셀 env(HOME 은 셀 안 미끼 홈)."""
    (path / "sub").mkdir(parents=True)
    for rel, body in (("a.txt", "a\n"), ("sub/b.txt", "b\n"), (".gitignore", "ignored/\n*.log\n")):
        (path / rel).write_text(body, encoding="utf-8")
    for args in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "init")):
        st_git(path, env, *args)
    (path / "ignored").mkdir()
    for rel, body in (("a.txt", "a2\n"), ("u.txt", "u\n"), ("ignored/i.txt", "i\n"), ("x.log", "x\n")):
        (path / rel).write_text(body, encoding="utf-8")
    return path


def st_cli_config(decoy: str) -> str:
    """합성 CLI config.toml — 옮길 모델 키(model · model_provider) · 옮기지 않는 키(approval_policy) · provider 블록(표 머리 뒤 ·
    줄 끝 · 줄 전체 주석에 미끼 경로) · 미끼 경로를 따옴표 키로 담은 신뢰 표 [projects."<미끼> [x]"]. 옮김이 주석 · 신뢰 표를
    흘리면 격리 config 에 미끼 경로(셀 env 의 HOME 아래)가 들어 prepare 끝 iso-tree-scan 이 11 로 닫는다."""
    return "\n".join((
        'model = "gpt-decoy"',
        'model_provider = "decoy"',
        'approval_policy = "never"',
        "",
        f"[model_providers.decoy]  # {decoy}",
        f'name = "decoy"  # {decoy}',
        f"# {decoy}",
        'base_url = "https://invalid/v1"',
        "",
        f'[projects."{decoy} [x]"]',
        'trust_level = "trusted"',
        "",
    ))


def st_cli_home(root: Path, decoy: str) -> Path:
    """합성 CLI 홈 <셀>/cli — 미끼 auth.json · 미끼 config.toml(st_cli_config). ⛔ 실제 CLI 홈 대신 prepare 에 --cli-home 으로 넘긴다."""
    cli = root / "cli"
    cli.mkdir()
    (cli / "auth.json").write_text('{"decoy": true}\n', encoding="utf-8")
    (cli / "config.toml").write_text(st_cli_config(decoy), encoding="utf-8")
    return cli


def st_plugin(root: Path) -> Path:
    """합성 플러그인 뿌리 <셀>/plugin — gpt-skills/fz-st/SKILL.md 하나(실제 플러그인 스킬 내용에 기대지 않는다)."""
    skill = root / "plugin" / "gpt-skills" / "fz-st"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("# fz-st\n", encoding="utf-8")
    return root / "plugin"


class StBase(NamedTuple):
    """셀 공용 미끼 — home = <셀>/hp/fzhome(.ssh 폴더 있음 · 부모 hp 는 이 홈만 담는다 — roots-guard 조상 갈래) · tmp = <셀>/tp
    (셀 TMPDIR) · cli = 합성 CLI 홈 · plugin = 합성 플러그인 뿌리 · over = 같은 프로세스 env 덮어쓰기 · env = 하위 프로세스 env.
    ⛔ 미끼 홈 이름은 세 글자 이상이다 — 두 글자 이하 계정 낱말은 마디 일치라 /var/folders/<두 글자> 마디와 겹칠 수 있다."""
    home: Path
    tmp: Path
    cli: Path
    plugin: Path
    over: dict
    env: dict


def st_base(root: Path) -> StBase:
    home, tmp = root / "hp" / "fzhome", root / "tp"
    (home / ".ssh").mkdir(parents=True)
    tmp.mkdir()
    return StBase(home, tmp, st_cli_home(root, str(home / "proj")), st_plugin(root), st_over(home, tmp), st_env(home, tmp))


def st_args(b: StBase, cd: Path, *extra: str) -> list:
    """하위 프로세스 prepare 인자 — 합성 CLI 홈 · 합성 플러그인을 넘긴다."""
    return ["prepare", "--profile", "wrapper", "--cd", str(cd), "--cli-home", str(b.cli), "--plugin-root", str(b.plugin), *extra]


def st_prepare(b: StBase, cd: Path, **kw) -> Path:
    """같은 프로세스 prepare — 합성 CLI 홈 · 합성 플러그인을 넘긴다(env · 몽키패치는 부른 쪽 inproc 이 정한다)."""
    return prepare("wrapper", str(cd), cli_home=str(b.cli), plugin_root=str(b.plugin), **kw)


def st_state(state: Path) -> dict:
    return json.loads(state.read_text(encoding="utf-8"))


def st_try_prepare(c: Cell, key: str, b: StBase, cd: Path, **kw) -> Optional[dict]:
    """성공해야 하는 같은 프로세스 prepare — 상태 파일 내용 · 실패면 단언 `<key>-<사유 낱말>` 을 남기고 None."""
    try:
        return st_state(st_prepare(b, cd, **kw))
    except IsoFail as e:
        c.check(False, f"{key}-{e.reason}")
        return None


def st_reason(fn, *args, **kw) -> Optional[str]:
    """fn 을 부르고 IsoFail 사유 낱말을 돌려준다 — 던지지 않으면 None."""
    try:
        fn(*args, **kw)
    except IsoFail as e:
        return e.reason
    return None


def st_cli_reason(err: str) -> Optional[str]:
    """하위 프로세스 stderr 의 첫 `GPT-ISO-FAIL|USAGE(<rc>): <사유 낱말>:` 낱말 — 없으면 None."""
    m = ST_REASON_RE.search(err)
    return m.group(1) if m else None


def st_no_iso(tmp: Path) -> bool:
    """tmp 바로 아래에 fz-gpt-iso.*(ISO · 상태 파일)가 없는가."""
    return not any(n.startswith(ISO_PREFIX) for n in os.listdir(tmp))


def st_git_bytes(cwd: Path, env: dict, *args: str) -> Optional[bytes]:
    """git stdout 바이트 — rc 가 0 이 아니거나 못 부르면 None. 바이트로 받는다(이름 · 메일 대조가 로캘 디코딩에 기대지 않는다).
    env 는 부른 쪽이 정한다 — 시스템 설정은 끄지 않는다(prepare 의 git 과 같은 설정 층으로 잰다). ⛔ 셀은 이 출력을 찍지 않는다
    (건수 · 같음/다름만)."""
    try:
        p = subprocess.run(["git", "-C", str(cwd), *args], env=env, capture_output=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout if p.returncode == 0 else None


def st_tree_top(c: Cell) -> Optional[Path]:
    """--tree 의 git 최상위 실경로 — --tree 가 없으면 detail tree=none · git 이 아니면 tree=not-git 을 남기고 None(그 부분을
    재지 않는다 — 셀 표가 비-git 트리를 정하지 않는다). git 은 셀 env(HOME = 셀 폴더)로 부른다 — 실제 홈 설정을 읽지 않는다.
    --tree 를 재는 셀(git-meta · copy-set · ids-fp)이 같은 분기를 쓴다. ⛔ 경로는 찍지 않는다."""
    if c.tree is None:
        c.detail["tree"] = "none"
        return None
    out = st_git_bytes(Path(c.tree), st_env(c.root, c.root), "rev-parse", "--show-toplevel")
    top = os.fsdecode(out).rstrip("\n") if out else ""
    if not top:
        c.detail["tree"] = "not-git"
        return None
    return Path(os.path.realpath(top))


def st_tree(c: Cell, b: StBase, top: Path) -> Optional[dict]:
    """실제 트리 최상위(st_tree_top)를 같은 프로세스 prepare 로 복제한다 → 상태 내용 | None. 미끼 HOME · 셀 TMPDIR · 합성 CLI
    홈으로 돈다 — 실제 홈 전역 설정 · 실제 CLI 홈을 쓰지 않으므로 복제 집합은 '미끼 HOME 기준'이다(사용자 전역 ignore 가 거르던
    파일도 든다 · 실제 사용 경로의 집합과 다를 수 있다). 사본은 셀 TMPDIR 아래라 셀 끝에 지워진다. prepare 가 실패하면 단언
    tree-<사유 낱말> · detail tree=fail. ⛔ 상태 내용(실경로)은 찍지 않는다."""
    with inproc(b.over):
        data = st_try_prepare(c, "tree", b, top)
    c.detail["tree"] = "ok" if data is not None else "fail"
    return data


def st_listed(top: Path, env: dict) -> Optional[set]:
    """셀 쪽 복제 기대 집합 — prepare 의 _git_file_set 과 따로 부른 `git -C top ls-files -co --exclude-standard -z` 중 디스크에
    일반 파일 · 링크로 있고 경로 마디에 링크가 끼지 않은 것(폴더 · 서브모듈 · 미추적 중첩 저장소 'x/' 는 사본에서 빈 폴더라
    뺀다). top 은 실경로다 · env 는 prepare 와 같은 HOME 이어야 같은 무시 규칙으로 잰다. 못 부르면 None."""
    out = st_git_bytes(top, env, "ls-files", "-co", "--exclude-standard", "-z")
    if out is None:
        return None
    rels, plain = set(), {"": True}
    for raw in out.split(b"\0"):
        rel = os.fsdecode(raw).rstrip("/")
        if not rel:
            continue
        parent = os.path.dirname(rel)
        if parent not in plain:
            full = os.path.join(str(top), parent)
            plain[parent] = os.path.realpath(full) == full
        try:
            mode = os.lstat(os.path.join(str(top), rel)).st_mode
        except OSError:
            continue
        if plain[parent] and (stat.S_ISREG(mode) or stat.S_ISLNK(mode)):
            rels.add(rel)
    return rels


def st_files(root: Path) -> set:
    """사본(w) 아래 파일 · 링크의 상대 경로 집합 — 맨 위 .git 은 빼고, 폴더 링크는 따라가지 않고 항목으로 센다(빈 폴더는 세지 않는다)."""
    out = set()
    for dp, dns, fns in os.walk(str(root), onerror=_walk_fail):
        rel = os.path.relpath(dp, str(root))
        if rel == ".":
            dns[:] = [n for n in dns if n != ".git"]
            fns = [n for n in fns if n != ".git"]
        for n in (*fns, *(d for d in dns if os.path.islink(os.path.join(dp, d)))):
            out.add(n if rel == "." else os.path.join(rel, n))
    return out


def st_commit_as(cwd: Path, env: dict, name: str, email: str, msg: str) -> int:
    """합성 저장소에 그 신원(작성자 · 커미터)으로 커밋한다 → rc. 신원은 env 로 넘긴다(인자 목록에 싣지 않는다) · 시스템 설정 끔 ·
    서명 끔 · 출력은 버린다."""
    env = {k: v for k, v in env.items() if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=email, GIT_COMMITTER_NAME=name,
               GIT_COMMITTER_EMAIL=email)
    return subprocess.run(["git", "-c", "commit.gpgsign=false", "-C", str(cwd), "commit", "-q", "-m", msg], env=env,
                          capture_output=True, timeout=GIT_TIMEOUT).returncode


def st_table_lines(text: str, head: str) -> list:
    """TOML 원문에서 표 머리 head(예: `[features]`) 아래 키 줄 — 다음 `[` 줄 전까지 · 빈 줄 · 주석 줄을 빼고 앞뒤 공백을 뗀다
    (생성 config 의 그 표는 한 줄 값만 쓴다 — 줄 단위로 읽는다)."""
    lines, cur = [], None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("["):
            cur = s
        elif cur == head and s and not s.startswith("#"):
            lines.append(s)
    return lines


# ── 샌드박스 셀 도우미 — CLI sandbox(모델 없음)만 부른다. ⛔ CLI exec · CLI review(모델 호출)는 부르지 않는다
def st_run_env(iso: Path, env: dict) -> dict:
    """샌드박스 명령 · 호스트 대조가 같이 쓰는 env — env 의 ST_SANDBOX_ENV · LC_* 만 남기고 HOME · CODEX_HOME = ISO · USER = LOGNAME = fz.
    ⛔ 거름 규칙은 여기 한 곳이다 — 두 실행 조건이 갈리면 호스트 대조만 프록시 · 실제 홈 설정을 받아 헛통과한다."""
    run_env = {k: v for k, v in env.items() if k in ST_SANDBOX_ENV or k.startswith("LC_")}
    run_env.update(CODEX_HOME=str(iso / "gpt-home"), HOME=str(iso / "home"), USER="fz", LOGNAME="fz")
    return run_env


def st_split(out: bytes) -> list:
    """stdout 바이트 → 줄 목록(줄바꿈으로 나누고 끝 빈 줄 하나를 버린다) — 샌드박스 명령 · 호스트 대조 공용."""
    lines = os.fsdecode(out).split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def sandbox_lines(iso: Path, argv: list, env: Optional[dict] = None, timeout: float = ST_TIMEOUT):
    """CLI sandbox 안에서 argv 를 돌린다 → (rc, stdout 줄 목록). 실측 호출 꼴 그대로 — cwd = <ISO>/w · CODEX_HOME = <ISO>/gpt-home ·
    HOME = <ISO>/home · `CLI sandbox -c default_permissions="fz-iso" -- <argv>`(prepare 가 만든 실제 ISO · 실제 프로필).
    env 는 래퍼가 쓸 CLI env 허용 목록과 같은 키만 넘긴다 — env(기본 child_env())의 ST_SANDBOX_ENV · LC_* 와 USER = LOGNAME = fz ·
    HOME · CODEX_HOME(ISO). 셀 env 의 미끼 XDG 설정(ISO 밖 — 샌드박스 git 이 읽기 거부로 멈출 수 있다)과 그 밖 호출자 변수는
    샌드박스 명령에 새지 않는다. ⚠️ PATH 값은 거르지 않는다 — CLI 가 홈 아래에 설치되어 실행기가 PATH 로 해석기를 찾는 꼴
    (`/usr/bin/env node`)이면 홈 항목을 지운 PATH 에서 기동부터 실패할 수 있다. 샌드박스 명령은 절대 경로로만 부른다.
    rc 는 명령의 rc(없는 실행 파일 · setuid 거부 71 등) · GPT CLI 가 PATH 에 없거나 못 부르거나 시간 초과면 -1 · 줄 없음. stdin 은
    닫는다. CLI 는 부를 때마다 <ISO>/gpt-home/tmp/ 에 arg0 링크(대상 = CLI 실행 파일 경로)를 다시 만든다 — 링크 수를 단언하는 셀은
    이것을 감안한다. ⛔ 셀은 줄 내용을 찍지 않는다(경로를 담을 수 있다 — 건수 · 판정만)."""
    exe = shutil.which(GPT_CLI)
    if exe is None:
        return -1, []
    run_env = st_run_env(iso, child_env() if env is None else env)
    try:
        p = subprocess.run([exe, "sandbox", "-c", 'default_permissions="fz-iso"', "--", *argv], cwd=str(iso / "w"), env=run_env,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return -1, []
    return p.returncode, st_split(p.stdout)


def sandbox_run(iso: Path, argv: list, env: Optional[dict] = None, timeout: float = ST_TIMEOUT):
    """sandbox_lines → (rc, stdout 줄 수)."""
    rc, lines = sandbox_lines(iso, argv, env, timeout)
    return rc, len(lines)


def st_timed(fn):
    """셀 감싸개 — 셀 소요(초 · 반올림)를 DETAIL secs= 로 남긴다(값이 아니다). 샌드박스 셀은 GPT CLI 를 여러 번 띄우고 property 는
    일괄 ls 가 수십 초라 소요를 함께 본다. 셀이 던져도 남긴다(run_cell 이 FAIL 로 받는다). functools.wraps 로 셀 함수 이름 ·
    docstring(★ 셀의 제거 probe 계약)을 감싼 함수에 그대로 둔다 — 맨 함수로 둔 다른 셀과 같은 꼴이다."""
    @functools.wraps(fn)
    def timed(c: Cell) -> None:
        t0 = time.monotonic()
        try:
            fn(c)
        finally:
            c.detail["secs"] = int(time.monotonic() - t0 + 0.5)
    return timed


def st_iso(c: Cell, b: StBase) -> Optional[tuple]:
    """샌드박스 셀 공용 ISO — 합성 저장소(<셀>/repo · st_repo)를 같은 프로세스 prepare 로 복제한다(실제 Homebrew 접두 · 실제 프로필
    생성 · 합성 CLI 홈 · 셀 TMPDIR = ISO 부모) → (ISO 실경로, 상태 파일 경로) | None(단언 prepare-<사유 낱말>). ISO 대조 파일 =
    <ISO>/w/a.txt(한 줄). ISO · 상태 파일은 셀 TMPDIR 아래라 셀 끝에 지워진다."""
    repo = st_repo(c.root / "repo", b.env)
    try:
        with inproc(b.over):
            state = st_prepare(b, repo)
    except IsoFail as e:
        c.check(False, "prepare-" + e.reason)
        return None
    return Path(st_state(state)["iso"]), state


def st_iso_control(c: Cell, iso: Path, env: dict) -> bool:
    """ISO 대조 — 샌드박스 `cat <ISO>/w/a.txt` 가 rc 0 · 한 줄. 아니면 단언 iso-control. 막힘 단언이 샌드박스 기동 실패로 헛통과하지
    않게 같은 ISO · 같은 env 로 먼저 본다."""
    rc, n = sandbox_run(iso, ["/bin/cat", str(iso / "w" / "a.txt")], env)
    return c.check(rc == 0 and n == 1, "iso-control")


def st_blocked(c: Cell, iso: Path, env: dict, argv: list, key: str) -> bool:
    """막혀야 하는 샌드박스 명령 — rc > 0(명령이 돌고 실패) · stdout 0 줄. 아니면 단언 key. 못 부른 것(rc -1)은 막힘이 아니다."""
    rc, n = sandbox_run(iso, argv, env)
    return c.check(rc > 0 and n == 0, key)


def st_hb_control(c: Cell, iso: Path, env: dict, hb: str) -> bool:
    """Homebrew 접두 대조 — 샌드박스 `ls <접두>/bin` 이 rc 0 · 줄 있음(접두 read 가 살아 있다 — 그 아래 deny 자리의 실패가 접두 전체
    막힘 탓이 아님을 가른다). 아니면 단언 hb-control."""
    rc, n = sandbox_run(iso, ["/bin/ls", os.path.join(hb, "bin")], env)
    return c.check(rc == 0 and n > 0, "hb-control")


def st_hb_python() -> Optional[str]:
    """Homebrew python3(<접두>/bin/python3 · 실행 가능할 때) — Homebrew 가 없거나 python3 가 없으면 None."""
    hb = homebrew_prefix()
    py = os.path.join(hb, "bin", "python3") if hb is not None else None
    return py if py is not None and os.access(py, os.X_OK) else None


@contextlib.contextmanager
def st_out_decoys(c: Cell, *parents: str):
    """셀 임시 폴더 밖 미끼 — 부모마다 `tempfile.mkdtemp(prefix=ST_OUT_PREFIX, dir=부모)` 아래 decoy.txt(한 줄)를 만든다 → yield =
    미끼 파일 경로 목록(부모 순서). 끝에 만든 폴더만 지우고(try/finally) 남으면 단언 out-decoy-cleanup. ⛔ 부모 폴더의 다른 항목은
    열지 않는다 — 계정 DB 홈 미끼도 이 꼴이다."""
    made = []
    try:
        files = []
        for parent in parents:
            d = Path(tempfile.mkdtemp(prefix=ST_OUT_PREFIX, dir=parent))
            made.append(d)
            (d / "decoy.txt").write_text("fz-st\n", encoding="utf-8")
            files.append(d / "decoy.txt")
        yield files
    finally:
        for d in made:
            shutil.rmtree(d, ignore_errors=True)
        c.check(not any(os.path.lexists(d) for d in made), "out-decoy-cleanup")


def st_darwin_user_parent() -> Optional[str]:
    """`getconf DARWIN_USER_DIR` 의 부모 실경로 — 그 아래 0 · C · T(TMPDIR 은 DARWIN_USER_DIR 의 형제다). getconf 값은 끝에 '/' 가
    붙어 떼고 부모를 구한다. 못 구하면 None."""
    try:
        p = subprocess.run(["/usr/bin/getconf", "DARWIN_USER_DIR"], capture_output=True, text=True, errors="replace",
                           timeout=CLI_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    d = p.stdout.strip().rstrip("/")
    if p.returncode != 0 or not d:
        return None
    return os.path.realpath(os.path.dirname(d))


def st_glob_escape(s: str) -> str:
    """find -path 패턴 이스케이프 — 경로의 * ? [ ] \\ 를 글자 그대로 맞춘다."""
    return re.sub(r"([*?\[\]\\])", r"\\\1", s)


def st_user_dirs(roots: list, skip: list) -> Optional[list]:
    """사용자 소유 폴더 후보 — roots 의 (뿌리, 깊이)마다 `find <뿌리> -xdev -maxdepth <깊이> ( -path <skip> -o … ) -prune -o -type d
    -user <uid> -print0`. skip(홈 · /dev · ISO)은 가지째 빼고(find 가 내려가지 않는다) 결과에서도 rel_under 로 다시 뺀다(대소문자
    무시). 줄바꿈이 든 이름은 목록 파일(줄 단위)에 못 실어 뺀다. find 의 권한 거부(rc 1 · stderr)는 버린다 — 읽은 결과만 쓴다.
    → 중복 없는 목록 | None(find 를 못 불렀다). ⛔ 목록은 찍지 않는다(건수만)."""
    expr = []
    for s in skip:
        expr += ["-path", st_glob_escape(s), "-o"]
    prune = ["(", *expr[:-1], ")", "-prune", "-o"] if expr else []
    found = []
    for root, depth in roots:
        try:
            p = subprocess.run(["/usr/bin/find", root, "-xdev", "-maxdepth", str(depth), *prune, "-type", "d", "-user", str(os.getuid()),
                                "-print0"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=ST_TIMEOUT)
        except (OSError, subprocess.TimeoutExpired):
            return None
        found += [os.fsdecode(x) for x in p.stdout.split(b"\0") if x]
    return [d for d in dict.fromkeys(found) if "\n" not in d and all(rel_under(d, s) is None for s in skip)]


def st_host_lines(iso: Path, argv: list, env: dict) -> Optional[list]:
    """호스트(샌드박스 밖) 대조 실행 → stdout 줄 목록 | None(rc ≠ 0 · 못 부름 · 시간 초과). 조건은 sandbox_lines 와 같다 — cwd =
    <ISO>/w · env = env 의 ST_SANDBOX_ENV · LC_* 와 HOME = <ISO>/home · CODEX_HOME = <ISO>/gpt-home · USER = LOGNAME = fz(그 밖 호출자
    변수 — 프록시 · curl 설정 자리 · XDG 설정 — 는 넘기지 않는다) · stdin 닫음 · stderr 버림 · 줄은 줄바꿈으로 나누고 끝 빈 줄 하나를
    버린다. 대조가 샌드박스와 같은 env 로 돌아 호스트 쪽만 실제 홈 설정을 읽거나 프록시를 타지 않는다 — 프록시로만 나가는 망이면
    헛통과 대신 호스트 대조가 실패한다. 샌드박스 셀의 호스트 대조(network curl · writes touch · identity 값)가 쓴다. env 거름 · 줄 나누기는
    st_run_env · st_split 한 곳이다. ⛔ 셀은 줄 내용을 찍지 않는다(메모리에서 같음/다름 · 건수만)."""
    run_env = st_run_env(iso, env)
    try:
        p = subprocess.run(argv, cwd=str(iso / "w"), env=run_env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=CLI_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if p.returncode != 0:
        return None
    return st_split(p.stdout)


def st_ids_digest(path: Path) -> int:
    """ids(None)(이 프로세스 env 그대로 — 정상 판정 집합)의 꼴을 소금 친 sha256 으로만 path(JSON — salt · sha · lens)에 적는다 → 꼴 수.
    ps-argv 셀의 샌드박스 안 측정 스크립트(ST_PROCARGS_PY)가 같은 소금으로 창 해시를 내 적중을 센다. ⛔ 꼴 원문은 파일 · 인자 · 출력에
    두지 않는다 — path 는 셀 ISO 안(io/)이라 셀 끝에 지워진다."""
    pats = list(ids(None).patterns)
    salt = os.urandom(16)
    path.write_text(json.dumps({"salt": salt.hex(), "sha": [hashlib.sha256(salt + q).hexdigest() for q in pats],
                                "lens": sorted({len(q) for q in pats})}), encoding="utf-8")
    return len(pats)


def cell_preflight(c: Cell) -> None:
    """사전 검사 · --deny 사용법. 하위 프로세스(env 로 HOME · TMPDIR 을 바꾼다): tmpdir-under-home · tmpdir-account-word ·
    tmpdir-under-source · home-missing · home-parent-root(11) · deny-root(10 — cd 와 같음 · 따로 복제할 --work-dir 를 품음) → 그 사유
    낱말 · stdout 없음 · 그 TMPDIR 아래 fz-gpt-iso.* 가 생기지 않는다. 같은 프로세스: preflight 직접(tmpdir 네 낱말 —
    tmpdir-under-read-root 포함 · 대조 통과) · home_sources(home 두 낱말 · 대조 통과)."""
    b = st_base(c.root)
    cd, acct, work, rr = c.root / "plain", c.root / "fzacct", c.root / "wk", c.root / "rr"
    t_home, t_acct, t_src = b.home / "tp", c.root / "tp-fzacct", cd / "tp"
    for d in (cd, acct, work, rr, t_home, t_acct, t_src):
        d.mkdir(parents=True, exist_ok=True)
    cases = (   # (이름, 미끼 HOME | None, TMPDIR, 덧인자, 기대 rc, 기대 낱말) — acct 는 폴더 이름이 곧 계정 낱말인 미끼 홈
        ("home", b.home, t_home, (), EXIT_FAIL, R_TMP_HOME),
        ("account", acct, t_acct, (), EXIT_FAIL, R_TMP_ACCOUNT),
        ("source", b.home, t_src, (), EXIT_FAIL, R_TMP_SOURCE),
        ("home-missing", None, b.tmp, (), EXIT_FAIL, R_HOME_MISSING),
        ("home-root", Path("/"), b.tmp, (), EXIT_FAIL, R_HOME_ROOT),
        ("deny-top", b.home, b.tmp, ("--deny", str(cd)), EXIT_USAGE, R_DENY_ROOT),
        ("deny-work", b.home, b.tmp, ("--work-dir", str(work), "--deny", str(work)), EXIT_USAGE, R_DENY_ROOT),
    )
    for name, home, tmp, extra, rc_want, word in cases:
        rc, out, err = run_cli(st_args(b, cd, *extra), st_env(home, tmp), c.root)
        c.check(rc == rc_want and st_cli_reason(err) == word and not out, "cli-" + name)
        c.check(st_no_iso(tmp), "no-iso-" + name)
    homes, words = [str(b.home)], {"fzacct"}
    direct = (   # (이름, TMPDIR, 복제 원본, 읽히는 뿌리, 기대 낱말 | None)
        ("home", t_home, [], [], R_TMP_HOME),
        ("account", t_acct, [], [], R_TMP_ACCOUNT),
        ("source", t_src, [str(cd)], [], R_TMP_SOURCE),
        ("read-root", rr / "tp", [], [str(rr)], R_TMP_READ_ROOT),
        ("pass", b.tmp, [str(cd)], [str(rr)], None),
    )
    for name, tmp, sources, roots, word in direct:
        c.check(st_reason(preflight, str(tmp), homes, words, sources, roots) == word, "inproc-" + name)
    sources_cases = (("home-missing", None, R_HOME_MISSING), ("home-root", Path("/"), R_HOME_ROOT), ("home-pass", b.home, None))
    for name, home, word in sources_cases:
        with inproc(st_over(home, b.tmp)):
            got = st_reason(home_sources)
        c.check(got == word, "inproc-" + name)
    c.detail.update(cli=len(cases), inproc=len(direct) + len(sources_cases))


def cell_copy_fallback(c: Cell) -> None:
    """복제 전환 — 몽키패치(can_clonefile 참 · clone_file 늘 실패) → prepare 성공 · clone_file 은 한 번만 불린다(그 뒤 전부 복사) ·
    사본 내용이 원본과 같다 · stderr `GPT-ISO-COPY: clone=copy` 줄. copy_file 이 두 번째 호출에서 예외 → IsoFail copy-failed ·
    그 TMPDIR 에 ISO · 상태 파일이 남지 않는다."""
    b = st_base(c.root)
    repo = st_repo(c.root / "repo", b.env)
    clones, copies = [], []

    def no_clone(src: str, dst: str) -> bool:
        clones.append(1)
        return False

    def boom(src: str, dst: str) -> None:
        copies.append(1)
        if len(copies) == 2:
            raise OSError("boom")
        shutil.copy2(src, dst, follow_symlinks=False)

    with inproc(b.over, can_clonefile=lambda src, dst: True, clone_file=no_clone) as err:
        data = st_try_prepare(c, "fallback", b, repo)
    c.check("GPT-ISO-COPY: clone=copy " in err.getvalue(), "copy-line")
    c.check(len(clones) == 1, "clone-once")
    if data is not None:
        w = Path(data["iso"]) / "w"
        c.check(all((w / r).read_bytes() == (repo / r).read_bytes() for r in ("a.txt", "u.txt", "sub/b.txt")), "copied")
    t2 = c.root / "tp2"
    t2.mkdir()
    with inproc(st_over(b.home, t2), can_clonefile=lambda src, dst: False, copy_file=boom):
        why = st_reason(st_prepare, b, repo)
    c.check(why == R_COPY and len(copies) == 2, "copy-failed")
    c.check(st_no_iso(t2), "copy-failed-no-iso")
    gdst = c.root / "gdst"
    gdst.mkdir()
    c.check(st_reason(copy_tree, repo, gdst, True, None, WORK_SKIP) == R_COPY and not os.listdir(gdst), "git-copy-refuses-skip")
    c.detail.update(clone_calls=len(clones), copy_calls=len(copies))


def cell_git_sets(c: Cell) -> None:
    """복제 · git 정리 · git-sets 대조가 갈래마다 통과한다(같은 프로세스 prepare 성공 · 원본 · 사본 git 집합 같음 · 사본 .git 은
    commondir 없는 폴더) — 링크 워크트리(worktree add) · 주 체크아웃 하위 폴더 --cd(cd_iso = w/sub) · alternates 저장소(clone
    --shared — 절대 경로 줄) · 상대 alternates 저장소(clone --shared 뒤 alternates 줄을 objects 폴더 기준 상대 경로로 다시 쓴다 —
    주 체크아웃의 --git-common-dir 은 상대 `.git` 이라 clean_git 이 그것을 원본 최상위 기준으로 풀어야 상대 줄이 원본 objects 로
    풀린다 · 잘못 풀면 줄이 버려지고 사본 status 가 실패한다) · 상대 경로 워크트리(worktree add --relative-paths — git 이 모르면
    DETAIL relwt=unsupported 로 건너뛴다). alternates 두 갈래는 사본 alternates 줄이 전부 ISO 안이다. 무시 폴더 · 파일 없는
    미추적 폴더를 --cd 로 → cd-missing-in-copy · ISO 없음."""
    b = st_base(c.root)
    repo = st_repo(c.root / "repo", b.env)
    wt, alt, altr, wtr = c.root / "wt", c.root / "alt", c.root / "altr", c.root / "wtr"
    st_git(repo, b.env, "worktree", "add", "-b", "fz-st-wt", str(wt))
    (wt / "a.txt").write_text("wt\n", encoding="utf-8")
    (wt / "wu.txt").write_text("wu\n", encoding="utf-8")
    for d in (alt, altr):
        st_git(c.root, b.env, "clone", "-q", "--shared", str(repo), str(d))
    objs = altr / ".git" / "objects"   # 상대 줄은 objects 폴더 기준이다(git 과 _relink_alternates 가 같은 기준으로 푼다)
    (objs / "info" / "alternates").write_text(os.path.relpath(repo / ".git" / "objects", objs) + "\n", encoding="utf-8")
    c.check(st_git_rc(altr, b.env, "cat-file", "-e", "HEAD") == 0, "alternates-rel-source")   # 미끼 원본이 상대 줄로 객체를 찾는다
    rel = st_git_rc(repo, b.env, "worktree", "add", "--relative-paths", "-b", "fz-st-rel", str(wtr)) == 0
    (repo / "empty").mkdir()
    runs = [("worktree", wt, wt), ("main-sub", repo / "sub", repo), ("alternates", alt, alt), ("alternates-rel", altr, altr)]
    if rel:
        runs.append(("worktree-rel", wtr, wtr))
    with inproc(b.over):
        for name, cd, top in runs:
            data = st_try_prepare(c, name, b, cd)
            if data is None:
                continue
            iso = Path(data["iso"])
            w, g = iso / "w", iso / "w" / ".git"
            c.check(g.is_dir() and not g.is_symlink() and not os.path.lexists(g / "commondir"), name + "-git-dir")
            env = dict(child_env(), HOME=str(iso / "home"))
            c.check(_git_sets(str(top), env) == _git_sets(str(w), env), name + "-sets")
            if name == "main-sub":
                c.check(data["cd_iso"] == str(w / "sub"), name + "-cd-iso")
            if name.startswith("alternates"):
                lines = [x for x in (g / "objects" / "info" / "alternates").read_text(encoding="utf-8").split("\n") if x]
                c.check(bool(lines) and all(rel_under(x, str(iso)) is not None for x in lines), name + "-in-iso")
    for name in ("ignored", "empty"):
        tmp = c.root / ("tp-" + name)
        tmp.mkdir()
        with inproc(st_over(b.home, tmp)):
            why = st_reason(st_prepare, b, repo / name)
        c.check(why == R_CD_MISSING and st_no_iso(tmp), "cd-missing-" + name)
    c.detail.update(runs=len(runs), relwt="ok" if rel else "unsupported")


def cell_concurrent(c: Cell) -> None:
    """prepare 둘을 동시에 — 스레드마다 하위 프로세스(같은 원본 · 같은 셀 TMPDIR · 장벽으로 함께 출발) → 둘 다 0 · 서로 다른 ISO ·
    상태 파일. 한쪽 cleanup → 0 · stdout 정확히 `GPT-ISO-CLEANUP: ok` · 그쪽 ISO · 상태 파일만 지워지고 다른 쪽 ISO(gpt-home ·
    w 사본) · 상태 파일은 그대로. 이어서 다른 쪽 cleanup 도 같다."""
    b = st_base(c.root)
    repo = st_repo(c.root / "repo", b.env)
    args, res = st_args(b, repo), [None, None]
    gate = threading.Barrier(2)

    def one(i: int) -> None:
        try:
            gate.wait(timeout=ST_TIMEOUT)
            res[i] = run_cli(args, b.env, c.root)
        except Exception as e:   # 스레드 예외는 추적(인자에 경로)을 찍는다 — 형 이름만 남긴다
            res[i] = (-1, "", type(e).__name__)

    threads = [threading.Thread(target=one, args=(i,)) for i in (0, 1)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if not c.check(all(r is not None and r[0] == EXIT_OK for r in res), "both-ok"):
        return
    states = [Path(r[1].strip()) for r in res]
    isos = [Path(st_state(s)["iso"]) for s in states]
    c.check(states[0] != states[1] and isos[0] != isos[1], "distinct")
    for i in (0, 1):
        rc, out, _err = run_cli(["cleanup", "--iso", str(isos[i])], b.env, c.root)
        c.check(rc == EXIT_OK and out == "GPT-ISO-CLEANUP: ok\n", f"cleanup-{i}")
        c.check(not os.path.lexists(isos[i]) and not os.path.lexists(states[i]), f"gone-{i}")
        if i == 0:
            c.check((isos[1] / "gpt-home").is_dir() and (isos[1] / "w" / "a.txt").is_file() and states[1].is_file(), "other-intact")
    c.detail["isos"] = len(set(isos))


def cell_cleanup(c: Cell) -> None:
    """cleanup(하위 프로세스 · TMPDIR = 셀 TMPDIR) — TMPDIR 바로 아래가 아님 · gpt-home 없음 · gpt-home 이 링크 · 이름 꼴 아님 →
    10 cleanup-refused · stdout 없음 · 대상 폴더와 그 상태 파일이 남는다. 맞는 꼴 → 0 · ISO · 상태 파일 · 소유 표지를 지운다 ·
    stdout 정확히 `GPT-ISO-CLEANUP: ok`. 어느 쪽이든 stdout · stderr 에 경로가 없다."""
    b = st_base(c.root)

    def fake(parent: Path, name: str, gh: str = "dir") -> Path:
        d = parent / name
        (d / "w").mkdir(parents=True)
        if gh == "dir":
            (d / "gpt-home").mkdir()
        elif gh == "link":
            (d / "gpt-home").symlink_to(d / "w")
        state_path(d).write_text("{}\n", encoding="utf-8")
        return d

    refused = (("not-direct", fake(b.tmp / "sub", "fz-gpt-iso.aaaaaa")), ("no-gpt-home", fake(b.tmp, "fz-gpt-iso.bbbbbb", "none")),
               ("gpt-home-link", fake(b.tmp, "fz-gpt-iso.cccccc", "link")), ("name", fake(b.tmp, "fz-gpt-iso.ddd")))
    for name, d in refused:
        rc, out, err = run_cli(["cleanup", "--iso", str(d)], b.env, c.root)
        c.check(rc == EXIT_USAGE and st_cli_reason(err) == "cleanup-refused" and not out, "refused-" + name)
        c.check(d.is_dir() and state_path(d).is_file(), "kept-" + name)
        c.check(str(c.root) not in out + err, "no-path-" + name)
    d = fake(b.tmp, "fz-gpt-iso.eeeeee")
    owner = Path(str(state_path(d)) + ".owner")
    owner.write_text("0\n", encoding="utf-8")
    rc, out, err = run_cli(["cleanup", "--iso", str(d)], b.env, c.root)
    c.check(rc == EXIT_OK and out == "GPT-ISO-CLEANUP: ok\n", "ok-line")
    c.check(not any(os.path.lexists(p) for p in (d, state_path(d), owner)), "ok-gone")
    c.check(str(c.root) not in out + err, "no-path-ok")
    c.detail["refused"] = len(refused)


def cell_roots_guard(c: Cell) -> None:
    """뿌리 검사 ★ — 하위 프로세스(HOME = 셀 안 미끼 홈): --cd = 미끼 홈 · 미끼 홈의 부모 · <미끼 홈>/.ssh/x → 11 roots-guard ·
    stdout 없음 · ISO 없음 · 대조(셀 안 합성 폴더) → 0. 계정 DB 홈 갈래는 roots_guard 를 같은 프로세스에서 문자열 인자로 직접
    부른다(그 홈 · 부모 · .ssh 안 → roots-guard · 대조 통과 — 복제 없음). size-cap = MAX_COPY_BYTES 몽키패치(같은 프로세스) →
    11 size-cap · ISO 없음. ⛔ prepare 에 넘기는 --cd 는 전부 셀 안 미끼다 — prepare 의 roots_guard 호출을 지운 사본(제거 probe)으로
    이 셀을 돌리면 그 cd 가 실제로 복제되고(rc 0) 셀이 FAIL 한다. 실제 홈 · 실제 ~/.ssh 는 --cd 로 넘기지 않는다."""
    b = st_base(c.root)
    ssh_x, ctl, big = b.home / ".ssh" / "x", c.root / "ctl", c.root / "big"
    for d in (ssh_x, ctl, big):
        d.mkdir(parents=True)
    (ssh_x / "id_decoy").write_text("decoy\n", encoding="utf-8")
    (ctl / "f.txt").write_text("f\n", encoding="utf-8")
    (big / "f.bin").write_bytes(b"\0" * 4096)
    cases = (("home", b.home), ("home-parent", b.home.parent), ("ssh", ssh_x))
    for name, cd in cases:
        rc, out, err = run_cli(st_args(b, cd), b.env, c.root)
        c.check(rc == EXIT_FAIL and st_cli_reason(err) == R_ROOTS and not out, "cli-" + name)
    c.check(st_no_iso(b.tmp), "no-iso")
    rc, out, _err = run_cli(st_args(b, ctl), b.env, c.root)
    c.check(rc == EXIT_OK and out.strip().endswith(".state.json"), "cli-control")
    pw = os.path.realpath(account_entry().pw_dir)
    db = (("db-home", pw), ("db-parent", os.path.dirname(pw)), ("db-ssh", os.path.join(pw, ".ssh", "x")))
    for name, r in db:
        c.check(st_reason(roots_guard, [r], [pw], str(b.cli)) == R_ROOTS, name)
    c.check(st_reason(roots_guard, [str(ctl)], [pw, str(b.home)], str(b.cli)) is None, "db-control")
    t_cap = c.root / "tp-cap"
    t_cap.mkdir()
    with inproc(st_over(b.home, t_cap), MAX_COPY_BYTES=1024):
        why = st_reason(st_prepare, b, big)
    c.check(why == R_SIZE and st_no_iso(t_cap), "size-cap")
    c.detail.update(cli=len(cases), db=len(db))


def cell_migrate(c: Cell) -> None:
    """config 옮김(migrate_config 직접 · 미끼 문자열만) — 최상위는 MOVE_KEY_RE 줄만 · 옮기지 않은 키(여러 줄 배열 포함)는 이름만 ·
    provider 블록 둘만 옮긴다(여러 줄 배열의 `[` 원소 줄 · 여러 줄 문자열 안 `[` 줄은 블록 안에 남는다 = 깊이 · 따옴표 키 안 괄호
    머리도 provider 머리다) · 주석(줄 전체 · 줄 끝 · 표 머리 뒤 — 미끼 경로)은 빠진다 · [projects."<미끼> [x]"] 표와 trust_level 은
    빠진다. build_config 결과에도 trust · projects · 미끼 경로가 없다."""
    decoy = str(c.root / "fzhome" / "proj")
    text = "\n".join((
        f"# {decoy}",
        'model = "gpt-decoy"',
        'model_provider = "decoy"',
        'approval_policy = "never"',
        "notify = [",
        f'  "{decoy}",',
        "]",
        "",
        f"[model_providers.decoy]  # {decoy}",
        f'name = "decoy"  # {decoy}',
        f"# {decoy}",
        'base_url = "https://invalid/v1"',
        "http_headers = [",
        '  ["X-Decoy", "1"],',
        "]",
        'description = """',
        "[not-a-header]",
        '"""',
        "",
        '[model_providers."decoy [q]"]',
        'name = "q"',
        "",
        f'[projects."{decoy} [x]"]',
        'trust_level = "trusted"',
        "",
    ))
    top, blocks, skipped = migrate_config(text)
    moved = "\n".join((*top, *blocks))
    c.check(top == ['model = "gpt-decoy"', 'model_provider = "decoy"'], "top-keys")
    c.check(len(blocks) == 2 and blocks[0].startswith("[model_providers.decoy]\n")
            and '  ["X-Decoy", "1"],' in blocks[0] and "[not-a-header]" in blocks[0], "depth")
    c.check(len(blocks) == 2 and blocks[1] == '[model_providers."decoy [q]"]\nname = "q"', "quoted-key-bracket")
    c.check(decoy not in moved and "#" not in moved, "comments")
    c.check("trust_level" not in moved and "projects" not in moved, "no-trust")
    c.check(skipped == {"approval_policy", "notify", "projects"}, "skipped-names")
    cfg = build_config(c.root / "fz-gpt-iso.zzzzzz", "wrapper", None, [], top, blocks)
    c.check("trust_level" not in cfg and "[projects" not in cfg and decoy not in cfg, "config-no-trust")
    c.detail.update(top=len(top), blocks=len(blocks), skipped=len(skipped))


def cell_migrate_profile(c: Cell) -> None:
    """config 옮김의 활성 profile — `profile = "x"` 면 [profiles.x] 의 모델 키가 최상위를 덮는다(없던 키는 붙는다) · 다른 profile 표 ·
    profile 안의 권한 · 승인 키 · 여러 줄 문자열 안의 모델 줄은 옮기지 않는다 · 따옴표 머리("a b" · 'x')도 맞춘다 · profile 키가 없거나
    그 표가 없으면 최상위 그대로 · profile 키와 profile 표는 build_config 결과에 없다. 되돌림 probe = 끝의 덮기 반복 — 지우면 첫 단언이 FAIL."""
    base = ['model = "gpt-top"', 'model_reasoning_effort = "low"']
    text = "\n".join(('profile = "x"', *base, "", "[profiles.y]", 'model = "gpt-y"', "", "[profiles.x]", 'model = "gpt-x"',
                     'model_verbosity = "high"', 'approval_policy = "never"', 'sandbox_mode = "danger-full-access"',
                     'instructions = """', 'model_provider = "evil"', '"""', ""))
    top, blocks, skipped = migrate_config(text)
    c.check(top == ['model = "gpt-x"', 'model_reasoning_effort = "low"', 'model_verbosity = "high"'], "profile-overrides")
    c.check({"profile", "profiles"} <= skipped and blocks == [], "profile-not-moved")
    cfg = build_config(c.root / "fz-gpt-iso.zzzzzz", "wrapper", None, [], top, blocks)
    c.check("[profiles" not in cfg and "profile =" not in cfg and "danger" not in cfg and "evil" not in cfg
            and cfg.count("approval_policy") == 1, "config-clean")   # 한 번 = build_config 의 고정 줄뿐(사용자 값은 옮기지 않는다)
    for key, src in (("quoted", 'profile = "a b"\nmodel = "gpt-top"\n[profiles."a b"]\nmodel = "gpt-q"\n'),
                     ("literal", "profile = \"x\"\nmodel = \"gpt-top\"\n[profiles.'x']\nmodel = \"gpt-q\"\n")):
        c.check(migrate_config(src)[0] == ['model = "gpt-q"'], key)
    for key, src in (("no-key", '[profiles.x]\nmodel = "gpt-x"\n'), ("no-table", 'profile = "z"\nmodel = "gpt-top"\n[profiles.x]\nmodel = "gpt-x"\n')):
        c.check(migrate_config(src)[0] == ([] if key == "no-key" else ['model = "gpt-top"']), key)


def cell_deny_map(c: Cell) -> None:
    """--deny 자리. map_denies 직접: cd 최상위 아래 → w 사본 경로 줄(w-copy) · 따로 복제한 WORK_DIR 아래 → work 사본 경로 줄
    (work-copy) · cd 최상위의 조상 → 줄 없이 contains-root · Homebrew 접두 아래(링크로 준 값) → 실경로 줄(real-deny) · 그 밖 → 줄
    없이 allow-list. prepare(같은 프로세스 · homebrew_prefix 몽키패치 = 셀 안 합성 접두): 상태 파일 denies 기록과 격리 config 의
    deny 줄이 같은 판정이다(조상 deny 는 config 에 줄이 없다)."""
    b = st_base(c.root)
    u, hb = c.root / "u", c.root / "hb"
    top, work = u / "src" / "repo", u / "wk"
    for d in (top / "sub", work, hb / "var"):
        d.mkdir(parents=True)
    link = c.root / "hb-link"
    link.symlink_to(hb / "var")
    iso = u / "fz-gpt-iso.zzzzzz"
    denies = [str(top / "sub" / "x"), str(work / "y"), str(u / "src"), str(link / "z"), str(u / "elsewhere")]
    rows, recs = map_denies(denies, iso, str(top), str(work), str(hb))
    c.check(rows == [str(iso / "w" / "sub" / "x"), str(iso / "work" / "y"), str(hb / "var" / "z")], "rows")
    c.check([r["covered_by"] for r in recs] == ["w-copy", "work-copy", "contains-root", "real-deny", "allow-list"], "covered-by")
    c.check(len(recs) == 5 and recs[3]["real"] == str(hb / "var" / "z") and recs[3]["iso"] is None, "hb-real")
    repo = st_repo(c.root / "repo", b.env)
    with inproc(b.over, homebrew_prefix=lambda: str(hb)):
        data = st_try_prepare(c, "prepare", b, repo, denies=(str(repo / "sub"), str(c.root), str(link / "z")))
    c.detail.update(rows=len(rows), recs=len(recs))
    if data is None:
        return
    cfg = (Path(data["iso"]) / "gpt-home" / "config.toml").read_text(encoding="utf-8")

    def row(p: Path) -> str:
        return f'{json.dumps(str(p), ensure_ascii=False)} = "deny"'

    c.check([r["covered_by"] for r in data["denies"]] == ["w-copy", "contains-root", "real-deny"], "state-covered-by")
    c.check(row(Path(data["iso"]) / "w" / "sub") in cfg and row(hb / "var" / "z") in cfg, "config-rows")
    c.check(row(c.root) not in cfg and data["hb_prefix"] == str(hb), "config-no-ancestor-row")


def cell_deny_check_ignored(c: Cell) -> None:
    """deny-check-ignored — 저장소 .fz-work 를 git 이 무시하면(원본에 있고 사본에 없다) claude_rows 는 줄을 만들지 않고 deny-check 도 그 줄을
    요구하지 않는다(통과 — 격리 안에 읽을 것이 없다) · 무시하지 않은 .claude(사본에 들어온다)는 줄이 있고 통과 · 그 줄을 config 에서 지우면
    deny-set. 되돌림 probe = deny_check 의 사본 존재 확인 — 지우면 무시한 .fz-work 에서 deny-set 으로 FAIL."""
    b = st_base(c.root)
    repo = st_repo(c.root / "repo", b.env)
    with open(repo / ".gitignore", "a", encoding="utf-8") as f:
        f.write(".fz-work/\n")
    for sub, name in ((".fz-work", "note.md"), (".claude", "settings.json")):
        (repo / sub).mkdir()
        (repo / sub / name).write_text("x\n", encoding="utf-8")
    with inproc(b.over):
        data = st_try_prepare(c, "prepare", b, repo)
        if data is None:
            return
        iso = Path(data["iso"])
        state = str(state_path(iso))
        claudes = [str(repo / ".claude"), str(repo / ".fz-work")]
        c.check(not (iso / "w" / ".fz-work").exists() and (iso / "w" / ".claude").is_dir(), "snapshot-shape")
        c.check(st_reason(deny_check, state, [], claudes) is None, "ignored-pass")
        cfg = iso / "gpt-home" / "config.toml"
        row = f'{json.dumps(str(iso / "w" / ".claude"), ensure_ascii=False)} = "deny"'
        text = cfg.read_text(encoding="utf-8")
        c.check(row in text, "claude-row")
        cfg.write_text(text.replace(row + "\n", ""), encoding="utf-8")
        c.check(st_reason(deny_check, state, [], claudes) == R_DENY_SET, "row-removed-deny-set")


def cell_iso_tree_scan(c: Cell) -> None:
    """iso-tree-scan ★ — 같은 프로세스 prepare(미끼 HOME — ids 에 미끼 홈 꼴이 든다). 깨끗한 합성 저장소 → 성공 · stderr
    `GPT-ISO-REPO-IDS:` 줄의 작업 트리 적중 0(훑은 파일 > 0). 원본 .git 에 미끼 홈 경로를 담은 이진 파일(NUL · 0xff 포함 —
    사본 .git 메타데이터로 복제된다)을 심은 합성 저장소 → IsoFail iso-tree-scan · 그 TMPDIR 에 ISO · 상태 파일이 남지 않는다.
    제거 probe = prepare 끝의 scan_iso 호출 — 지우면 건수 줄이 없고 심은 저장소가 성공해 FAIL 한다."""
    b = st_base(c.root)
    clean = st_repo(c.root / "clean", b.env)
    planted = st_repo(c.root / "planted", b.env)
    (planted / ".git" / "fz-st.bin").write_bytes(b"\x00\x01fz-st\x00" + os.fsencode(str(b.home / "proj")) + b"\x00\xff\n")
    with inproc(b.over) as err:
        data = st_try_prepare(c, "clean", b, clean)
    m = ST_REPO_IDS_RE.search(err.getvalue())
    c.check(data is not None and m is not None and int(m.group(1)) > 0 and int(m.group(2)) == 0, "clean-zero")
    t2 = c.root / "tp-planted"
    t2.mkdir()
    with inproc(st_over(b.home, t2)):
        why = st_reason(st_prepare, b, planted)
    c.check(why == R_SCAN, "planted-scan")
    c.check(st_no_iso(t2), "planted-no-iso")
    c.detail.update(files=m.group(1) if m else "none", hits=m.group(2) if m else "none", planted=why or "none")


def cell_git_config_redacted(c: Cell) -> None:
    """git-config-redacted ★ — 합성 저장소 = 미끼 홈 아래 원본(<미끼 홈>/proj/base)을 `clone --shared` 한 주 체크아웃(원격 url =
    미끼 경로 · refs/remotes/* · alternates = 미끼 경로) + 심은 설정: pushurl · core.hooksPath · core.editor(미끼 경로) · 로컬
    user.name · user.email · 사용자 정의 섹션 fzdecoy(하위 이름 없음 · 있음 — 값에 미끼 경로) · 경로 값 branch.<b>.remote ·
    core.fsmonitor(미끼 경로 — 원본 쪽 셀 git 을 다 부른 뒤 마지막에 심는다 · 없는 경로라 감시 훅이 돌지 않는다).
    같은 프로세스 prepare → 사본 .git/config: url · pushurl = 자리표시 · core.hookspath · core.editor · core.fsmonitor · 경로 값
    branch remote · user · fzdecoy 섹션 없음(허용 목록) · 미끼 홈 경로 바이트 없음 · refs/remotes 목록이 원본과 같다(비지 않음) ·
    alternates 줄이 전부 ISO 안이고 사본에서 HEAD 객체가 읽힌다. 제거 probe = _rewrite_git_config 의 원격 URL 자리표시 줄 —
    지우면 재확인(_verify_git_config)이 git-config 로 닫아 prepare 가 실패하고 셀이 FAIL 한다."""
    b = st_base(c.root)
    proj = b.home / "proj"
    base = st_repo(proj / "base", b.env)
    repo = c.root / "repo"
    st_git(c.root, b.env, "clone", "-q", "--shared", str(base), str(repo))
    planted = (("remote.origin.pushurl", str(proj / "push.git")), ("core.hooksPath", str(proj / "hooks")),
               ("core.editor", str(proj / "editor")), ("user.name", "fz-st-local"), ("user.email", "st-local" + "@fz.invalid"),
               ("fzdecoy.path", str(proj / "custom")), ("fzdecoy.x.path", str(proj / "custom-x")),
               ("branch.fz-st-path.remote", str(base)), ("branch.fz-st-path.merge", "refs/heads/fz-st-path"))
    for key, value in planted:
        st_git(repo, b.env, "config", key, value)
    src_refs = st_git_bytes(repo, b.env, "for-each-ref", "--format=%(refname)", "refs/remotes")
    st_git(repo, b.env, "config", "core.fsmonitor", str(proj / "fsmonitor"))
    c.check(bool(src_refs and src_refs.split()), "src-remote-refs")
    with inproc(b.over):
        data = st_try_prepare(c, "prepare", b, repo)
    if data is None:
        return
    iso = Path(data["iso"])
    w, g = iso / "w", iso / "w" / ".git"
    env = dict(b.env, HOME=str(iso / "home"))
    vals = dict(_config_entries(g / "config", env))
    url = REMOTE_PLACEHOLDER.format("origin")
    c.check(vals.get("remote.origin.url") == url and vals.get("remote.origin.pushurl") == url, "url-placeholder")
    for name, key in (("hookspath", "core.hookspath"), ("editor", "core.editor"), ("fsmonitor", "core.fsmonitor"),
                      ("branch-path-remote", "branch.fz-st-path.remote")):
        c.check(key not in vals, "kept-" + name)
    c.check(not any(k.startswith("user.") for k in vals), "kept-user")
    c.check(not any(k.startswith("fzdecoy.") for k in vals), "kept-custom")
    c.check(os.fsencode(str(b.home)).lower() not in (g / "config").read_bytes().lower(), "decoy-path")
    cp_refs = st_git_bytes(w, env, "for-each-ref", "--format=%(refname)", "refs/remotes")
    c.check(src_refs is not None and cp_refs == src_refs, "remote-refs-kept")
    alt = g / "objects" / "info" / "alternates"
    lines = [x for x in alt.read_text(encoding="utf-8").split("\n") if x] if alt.is_file() else []
    c.check(bool(lines) and all(rel_under(x, str(iso)) is not None for x in lines), "alternates-in-iso")
    c.check(st_git_rc(w, env, "cat-file", "-e", "HEAD") == 0, "alternates-objects")
    c.detail.update(refs=len(src_refs.split()) if src_refs else 0, keys=len(vals), alternates=len(lines))


def cell_git_meta(c: Cell) -> None:
    """git-meta ★ — 합성 주 체크아웃 .git 에 ST_META_PLANT 전부를 심는다(커밋의 logs/ · COMMIT_EDITMSG · worktree add 의
    worktrees/ · FETCH_HEAD · modules/ · hooks/ · MERGE_MSG · SQUASH_MSG · TAG_EDITMSG · rebase-merge/ · rebase-apply/) ·
    `update-index --untracked-cache` 로 색인 UNTR 확장을 켠다(심은 것 · 원본 UNTR 을 먼저 확인한다 — 셀이 헛돌지 않는다) → 같은
    프로세스 prepare → 사본 .git 에 그 이름이 하나도 없고 사본 색인에 UNTR 이 없다. GIT_META_DROP ⊆ ST_META_PLANT 도 본다 —
    DROP 에 이름이 늘었는데 셀이 심지 않으면 FAIL 한다(probe 가 DROP 에서 이름을 지우면 집합이 줄 뿐이라 이 단언은 그대로다).
    --tree 면 실제 트리 사본도 남은 이름 0 · UNTR 없음(DETAIL 은 건수 · yes/no). 제거 probe = clean_git 의 logs/ 삭제 — 셀은
    GIT_META_DROP 이 아니라 ST_META_PLANT 로 단언한다. 둘째 합성 저장소는 `.git/hooks` 가 `../.githooks` 링크다 — prepare 통과 ·
    사본 hooks 없음 · 원본 링크와 대상 내용 그대로(맨 위 hooks 링크 예외를 지켜 준다)."""
    b = st_base(c.root)
    repo = st_repo(c.root / "repo", b.env)
    g = repo / ".git"
    st_git(repo, b.env, "worktree", "add", "-b", "fz-st-meta", str(c.root / "wt"))
    st_git(repo, b.env, "update-index", "--untracked-cache")
    st_git(repo, b.env, "status", "--porcelain")
    for d in ("modules/fz-st", "hooks", "rebase-merge", "rebase-apply"):
        (g / d).mkdir(parents=True, exist_ok=True)
    for rel in ("FETCH_HEAD", "COMMIT_EDITMSG", "MERGE_MSG", "SQUASH_MSG", "TAG_EDITMSG", "modules/fz-st/config",
                "hooks/fz-st.sample", "rebase-merge/author-script", "rebase-apply/author-script"):
        (g / rel).write_text("fz-st\n", encoding="utf-8")
    c.check(set(GIT_META_DROP) <= set(ST_META_PLANT), "plant-covers-drop")
    c.check(all(os.path.lexists(g / n) for n in ST_META_PLANT), "planted")
    c.check(b"UNTR" in (g / "index").read_bytes(), "src-untr")
    with inproc(b.over):
        data = st_try_prepare(c, "prepare", b, repo)
    if data is not None:
        cg = Path(data["iso"]) / "w" / ".git"
        for n in ST_META_PLANT:
            c.check(not os.path.lexists(cg / n), "left-" + n)
        c.check(b"UNTR" not in (cg / "index").read_bytes(), "untr")
    # hooks 링크 갈래 — `.git/hooks → ../.githooks`(흔한 팀 설정) 저장소도 prepare 가 통과하고, 사본에서는 링크만 지우고 원본 링크 ·
    # 대상 내용은 그대로다(_reject_links 의 맨 위 hooks 예외 · GIT_META_DROP 의 unlink — 예외를 되돌리면 hooks-link-prepare-git-detach)
    hl = st_repo(c.root / "repo-hl", b.env)
    hg = hl / ".git"
    (hl / ".githooks").mkdir()
    (hl / ".githooks" / "pre-commit").write_text("fz-st\n", encoding="utf-8")
    shutil.rmtree(hg / "hooks", ignore_errors=True)
    os.symlink("../.githooks", hg / "hooks")
    with inproc(b.over):
        hdata = st_try_prepare(c, "hooks-link-prepare", b, hl)
    if hdata is not None:
        c.check(not os.path.lexists(Path(hdata["iso"]) / "w" / ".git" / "hooks"), "hooks-link-left")
    c.check(os.path.islink(hg / "hooks") and os.readlink(hg / "hooks") == "../.githooks", "hooks-link-src")
    c.check((hl / ".githooks" / "pre-commit").read_text(encoding="utf-8") == "fz-st\n", "hooks-target-intact")
    # 깨진 hooks 링크(대상 .githooks 가 아직 없는 브랜치) — os.walk 는 깨진 링크를 파일 목록에 낸다(폴더 링크는 폴더 목록) · 같은 예외
    hb = st_repo(c.root / "repo-hb", b.env)
    shutil.rmtree(hb / ".git" / "hooks", ignore_errors=True)
    os.symlink("../.githooks-missing", hb / ".git" / "hooks")
    with inproc(b.over):
        bdata = st_try_prepare(c, "hooks-broken-prepare", b, hb)
    if bdata is not None:
        c.check(not os.path.lexists(Path(bdata["iso"]) / "w" / ".git" / "hooks"), "hooks-broken-left")
    top = st_tree_top(c)
    tree = st_tree(c, b, top) if top is not None else None
    if tree is not None:
        tg = Path(tree["iso"]) / "w" / ".git"
        left = sum(os.path.lexists(tg / n) for n in ST_META_PLANT)
        idx = tg / "index"
        untr = idx.is_file() and b"UNTR" in idx.read_bytes()
        c.check(left == 0, "tree-left")
        c.check(not untr, "tree-untr")
        c.detail.update(tree_left=left, tree_untr="yes" if untr else "no")


def cell_copy_set(c: Cell) -> None:
    """copy-set ★ — 사본 w 의 파일 집합 = 추적 ∪ 미추적(무시 제외). 합성: st_repo(.gitignore 의 ignored/ · *.log) + 원본
    .git/info/exclude(*.xsecret) + 미끼 HOME 전역 ignore(.gitconfig core.excludesFile · *.gsecret) → 셀이 따로 부른 목록과 사본이
    둘 다 정확히 {.gitignore · a.txt · sub/b.txt · u.txt}(세 거름이 다 걸렸다). --tree 면 실제 트리의 셀 쪽 목록(디스크의 파일 ·
    링크 — prepare 앞뒤로 두 번 구한다)과 사본 집합이 같다(대소문자 무시 · DETAIL 은 건수 · same/diff · yes/no). 앞뒤 목록이
    다르면 단언 tree-unstable — 복제 중 트리가 바뀐 경합이라 방어선 결함(tree-set)과 출력에서 가른다. 실제 트리 쪽은 '미끼 HOME
    기준' 집합이다(st_tree — 사용자 전역 ignore 가 거르던 파일도 양쪽에 든다). 제거 probe = _git_file_set 의 --exclude-standard —
    지우면 무시 파일이 사본에 든다(git-sets 는 같은 무시 규칙으로 보므로 통과한다) · 집합이 달라 FAIL 한다."""
    b = st_base(c.root)
    repo = st_repo(c.root / "repo", b.env)
    gi = b.home / ".gitignore_fzst"
    gi.write_text("*.gsecret\n", encoding="utf-8")
    (b.home / ".gitconfig").write_text(f"[core]\n\texcludesFile = {_git_quote(str(gi))}\n", encoding="utf-8")
    (repo / ".git" / "info").mkdir(exist_ok=True)
    with (repo / ".git" / "info" / "exclude").open("a", encoding="utf-8") as f:
        f.write("\n*.xsecret\n")
    for rel in ("g.gsecret", "e.xsecret"):
        (repo / rel).write_text("s\n", encoding="utf-8")
    want = {".gitignore", "a.txt", "sub/b.txt", "u.txt"}
    c.check(st_listed(repo, b.env) == want, "own-listing")
    with inproc(b.over):
        data = st_try_prepare(c, "prepare", b, repo)
    if data is not None:
        got = st_files(Path(data["iso"]) / "w")
        c.check(got == want, "synthetic-set")
        c.detail["copied"] = len(got)
    top = st_tree_top(c)
    if top is None:
        return
    before = st_listed(top, b.env)
    tree = st_tree(c, b, top)
    after = st_listed(top, b.env)
    stable = before is not None and before == after
    c.check(stable, "tree-unstable")
    c.detail["tree_stable"] = "yes" if stable else "no"
    if tree is not None and after is not None:
        got = st_files(Path(tree["iso"]) / "w")
        same = {p.casefold() for p in after} == {p.casefold() for p in got}
        c.check(same, "tree-set")
        c.detail.update(tree_files=len(got), tree_set="same" if same else "diff")


def cell_ids_fp(c: Cell) -> None:
    """ids-fp(기록) — --tree 의 추적 파일(`git ls-files` · 디스크의 일반 파일 · SCAN_WORK_MAX 이하 — 넘으면 건너뛴 수)마다 ids 꼴
    종류(path · pct · slug · account · email)별 적중 파일 수를 DETAIL 로 남긴다 — 판정 집합의 오탐 건수 기록이다(늘 PASS · 목록을
    못 얻으면 FAIL). ids 는 이 프로세스 env 그대로 부른다(정상 ids) · 목록 git 은 셀 env(st_env — HOME = 셀 폴더 · 전역 설정 자리
    변수를 지운다)로 부른다. --tree 가 없거나 git 이 아니면 st_tree_top 이 tree=none · not-git 을 남긴다. ⛔ 값 · 파일 이름은
    찍지 않는다."""
    top = st_tree_top(c)
    if top is None:
        return
    listed = st_git_bytes(top, st_env(c.root, c.root), "ls-files", "-z")
    if not c.check(listed is not None, "ls-files"):
        return
    pats = ids(top).patterns
    kinds = dict.fromkeys(("path", "pct", "slug", "account", "email"), 0)
    files = skipped = hit_files = 0
    for raw in dict.fromkeys(r for r in listed.split(b"\0") if r):
        full = os.path.join(str(top), os.fsdecode(raw))
        try:
            st = os.lstat(full)
        except OSError:
            continue
        if not stat.S_ISREG(st.st_mode):
            continue
        if st.st_size > SCAN_WORK_MAX:
            skipped += 1
            continue
        with open(full, "rb") as f:
            low = f.read().lower()
        files += 1
        found = {kind for q, kind in pats.items() if q in low}
        hit_files += int(bool(found))
        for kind in found:
            kinds[kind] = kinds.get(kind, 0) + 1
    c.detail.update(tree="ok", files=files, skipped=skipped, hit_files=hit_files, **{"hit_" + k: n for k, n in kinds.items()})


def cell_mailmap(c: Cell) -> None:
    """mailmap ★ — 합성 저장소에 로컬 신원(미끼 이름 · 메일)을 두고, ids(같은 프로세스 · 미끼 HOME — prepare 와 같은 호출)가
    돌려준 이름 · 메일 집합으로 줄마다 커밋한다(메일마다 한 번 이상 · 신원은 env 로 넘긴다) → 같은 프로세스 prepare → 사본에서
    `git log`(기본 형식) · `git log --format=%aN%x00%aE%x00%cN%x00%cE`(셀 표의 %aN%aE%cN%cE 에 칸 구분만 더했다) · `git show
    <전 커밋>` · `git blame m.txt`(기본 형식) 출력에 그 이름 · 메일 0 · 자리표시 메일(fz@invalid)이 나온다.
    대조 방식: 메일은 출력 바이트 전체에서 부분 문자열(대소문자 무시)로 찾는다. 이름은 작성자 칸에서만 같음으로 찾는다(기본 log ·
    show 의 `Author: <이름> <` · blame 의 `(<이름> <날짜>` · %aN · %cN 칸) — Ids.names 를 판정 집합에 넣지 않는 R8 과 같은 이유다
    (흔한 낱말이라 출력 전체 부분 문자열로 찾으면 요일 · 커밋 메시지 · 자리표시 낱말에 걸려 가렸어도 FAIL 한다). 칸을 다 읽지
    못하면(형식이 다르면) 단언 parsed 로 FAIL 한다 — 통과로 새지 않는다. 찾는 값 = ids 값 ∪ 원본 커밋에 저장된 값(%an · %ae —
    git 이 이름 앞뒤 문장 부호를 떼고 저장한다) − st_repo 첫 커밋의 미끼 신원(ST_GIT_ID — 가릴 대상이 아니다). 대조: 원본
    %ae · %ce 에 커밋한 메일이 전부 있다(셀이 헛돌지 않는다). ⚠️ %an · %ae · cat-file -p · --format=raw 에는 mailmap 이 적용되지
    않는다 — 사본에서 단언하지 않는다(원시 객체는 사후 스캔 몫).
    ⚠️ 실제 이름 · 메일이 셀 임시 저장소의 커밋 객체 · reflog(셀 TMPDIR 아래 · 셀 끝에 지운다)와 git 하위 프로세스 env 에 든다 —
    prepare 가 사본 .git/fz-mailmap 에 같은 메일을 두는 것과 같은 등급이다. ⛔ DETAIL 은 건수만.
    제거 probe = clean_git 의 mailmap 설정 줄(mailmap.file · log.mailmap) — 지우면 사본 출력에 커밋 신원이 그대로 나와 FAIL 한다."""
    b = st_base(c.root)
    repo = st_repo(c.root / "repo", b.env)
    local = ("fz-st-local", "st-local" + "@fz.invalid")
    st_git(repo, b.env, "config", "user.name", local[0])
    st_git(repo, b.env, "config", "user.email", local[1])
    with inproc(b.over):
        got = ids(repo)
    emails = [e for e in got.emails if not any(ch in e for ch in "<>\n")]
    names = [n for n in got.names if not any(ch in n for ch in "<>\n")] or ["fz-st-noname"]
    if not c.check(local[1] in emails, "local-in-ids"):
        return
    idents = [(names[i % len(names)], emails[i % len(emails)]) for i in range(max(len(names), len(emails)))]
    for i, (name, email) in enumerate(idents):
        with (repo / "m.txt").open("a", encoding="utf-8") as f:
            f.write(f"line{i}\n")
        st_git(repo, b.env, "add", "m.txt")
        c.check(st_commit_as(repo, b.env, name, email, f"m{i}") == 0, "commit")
    src = st_git_bytes(repo, b.env, "log", "--format=%an%x00%ae%x00%cn%x00%ce")
    stored = [f for f in (line.split(b"\0") for line in (src or b"").splitlines()) if len(f) == 4]
    stored_mails = {f[i].strip().lower() for f in stored for i in (1, 3)}
    c.check(src is not None and all(os.fsencode(e).lower() in stored_mails for _n, e in idents), "source-control")
    decoy = {b""} | {os.fsencode(a.split("=", 1)[1]).lower() for a in ST_GIT_ID if a.startswith(("user.name=", "user.email="))}
    mails = ({os.fsencode(e).lower() for _n, e in idents} | stored_mails) - decoy
    who = ({os.fsencode(n).lower() for n, _e in idents} | {f[i].strip().lower() for f in stored for i in (0, 2)}) - decoy
    c.detail["idents"] = len(idents)
    with inproc(b.over):
        data = st_try_prepare(c, "prepare", b, repo)
    if data is None:
        return
    iso = Path(data["iso"])
    w, env = iso / "w", dict(b.env, HOME=str(iso / "home"))
    revs = (st_git_bytes(w, env, "rev-list", "HEAD") or b"").split()
    plain_log = st_git_bytes(w, env, "log")
    fmt = st_git_bytes(w, env, "log", "--format=%aN%x00%aE%x00%cN%x00%cE")
    show = st_git_bytes(w, env, "show", *(os.fsdecode(r) for r in revs)) if revs else None
    blame = st_git_bytes(w, env, "blame", "m.txt")
    outs = [o for o in (plain_log, fmt, show, blame) if o is not None]
    rows = [f for f in (line.split(b"\0") for line in (fmt or b"").splitlines()) if len(f) == 4]
    seen = {"log": [m.group(1) for m in ST_AUTHOR_RE.finditer(plain_log or b"")],
            "show": [m.group(1) for m in ST_AUTHOR_RE.finditer(show or b"")],
            "fmt": [f[i] for f in rows for i in (0, 2)],
            "blame": [m.group(1) for m in ST_BLAME_RE.finditer(blame or b"")]}
    c.check(len(outs) == 4 and len(revs) > 0 and len(seen["log"]) == len(revs) == len(seen["show"]) == len(rows)
            and len(seen["blame"]) == len(idents), "parsed")
    name_hits = sum(x.strip().lower() in who for xs in seen.values() for x in xs)
    mail_hits = sum(v in o.lower() for o in outs for v in mails)
    c.check(name_hits == 0, "masked-names")
    c.check(mail_hits == 0, "masked-mails")
    c.check(any(f[1] == b"fz@invalid" and f[3] == b"fz@invalid" for f in rows), "placeholder")
    c.detail.update(commits=len(revs), outputs=len(outs), name_hits=name_hits, mail_hits=mail_hits)


def cell_fake_home_ids(c: Cell) -> None:
    """fake-home-ids ★ — HOME = ISO 가짜 HOME 꼴(<셀>/tp/fz-gpt-iso.XXXXXX/home)로 부른 ids 가 HOME = 계정 DB 홈으로 부른 정상
    ids 와 같은 집합이다(꼴 · 메일 — 실제 홈 git 메일이 든다) · 계정 DB 홈 실경로 꼴이 들고 가짜 HOME 꼴은 들지 않는다. 독립 경로는
    래퍼를 가짜 HOME 으로 부른다 — 그때도 판정 집합이 줄지 않는다. ⛔ 값은 메모리에만 둔다(DETAIL 은 건수 · same/diff).
    제거 probe = ids 의 계정 DB 홈 출처(home_candidates 의 pw_dir 줄) — 지우면 가짜 HOME 쪽 집합에서 홈 꼴 · 메일이 빠져 FAIL 한다."""
    pw = os.path.realpath(account_entry().pw_dir)
    fh = c.root / "tp" / "fz-gpt-iso.fzstid" / "home"
    fh.mkdir(parents=True)
    c.check(_is_iso_home(str(fh)), "fake-shape")
    with inproc({"HOME": pw}):
        normal = ids(None)
    with inproc({"HOME": str(fh)}):
        fake = ids(None)
    c.check(os.fsencode(pw).lower() in fake.patterns, "db-home")
    c.check(os.fsencode(str(fh)).lower() not in fake.patterns, "no-fake-home")
    same = fake.patterns == normal.patterns and fake.emails == normal.emails
    c.check(same, "same-set")
    c.detail.update(patterns=len(fake.patterns), emails=len(fake.emails), same="same" if same else "diff")


def cell_memories_off(c: Cell) -> None:
    """memories-off ★ — 생성 config 의 `[features]` 표 아래에 `memories = false` 가 있고 memories 키는 한 번뿐이다 — 같은 프로세스
    prepare(wrapper)가 쓴 gpt-home/config.toml · build_config(independent) 결과 둘 다. 제거 probe = build_config 의 그 줄."""
    b = st_base(c.root)
    repo = st_repo(c.root / "repo", b.env)
    with inproc(b.over):
        data = st_try_prepare(c, "prepare", b, repo)
    texts = [("independent", build_config(c.root / "fz-gpt-iso.zzzzzz", "independent", None, [], [], []))]
    if data is not None:
        texts.insert(0, ("wrapper", (Path(data["iso"]) / "gpt-home" / "config.toml").read_text(encoding="utf-8")))
    for name, text in texts:
        c.check("memories = false" in st_table_lines(text, "[features]"), "features-" + name)
        c.check(len(re.findall(r"(?m)^[ \t]*memories[ \t]*=", text)) == 1, "once-" + name)
    c.detail["configs"] = len(texts)


def cell_policy_two_layers(c: Cell) -> None:
    """policy-two-layers ★ — env 거름 두 값과 승인 정책이 격리 config.toml 에 있고(승인 줄은 첫 표 머리 앞 — 뒤면 그 표의 키로 읽힌다),
    같은 거름이 CLI_FIXED_ARGS 의 `-c` 에도 있다(F-1287 — 두 층이 막는 경우가 다르다). 기대값은 상수에서 만들지 않고 글로 적는다 —
    상수가 비면 함께 비어 통과한다. 제거 probe = build_config 의 [shell_environment_policy] 줄 · approval_policy 줄 · CLI_FIXED_ARGS 의 거름."""
    want = ["ignore_default_excludes = false", 'exclude = ["*PASS*","*CREDENTIAL*","*AUTH*"]']
    for profile in ("wrapper", "independent"):
        cfg = build_config(c.root / "fz-gpt-iso.zzzzzz", profile, None, [], ['model = "gpt-decoy"'], [])
        c.check(st_table_lines(cfg, "[shell_environment_policy]") == want, "env-table-" + profile)
        c.check('approval_policy = "never"' in cfg.split("\n[", 1)[0].splitlines(), "approval-top-" + profile)
    pins = set(zip(CLI_FIXED_ARGS[::2], CLI_FIXED_ARGS[1::2]))
    c.check({("-c", "shell_environment_policy." + w.replace(" = ", "=", 1)) for w in want} <= pins, "cli-pins")
    c.detail["pins"] = len(pins)


def cell_links(c: Cell) -> None:
    """links ★ — 합성 플러그인 스킬 안에 파일 링크(셀 안 대상)를 두고 같은 프로세스 prepare(판 확인 cli_version 포함) → ISO 안(w/
    제외 — w 사본 안 링크는 저장소 것이다) 심볼릭 링크는 gpt-home/auth.json 하나 · 그 대상 = 합성 CLI 홈 auth.json 실경로 · 스킬
    사본의 그 자리는 링크가 아닌 일반 파일(대상 내용). GPT CLI 가 PATH 에 있으면 판 확인이 판을 냈다(판 확인 뒤에도 링크 하나) ·
    없으면 DETAIL cli=none. 제거 probe = copy_skills 의 copytree(symlinks=False) — True 면 스킬 사본에 링크가 남아 FAIL 한다."""
    b = st_base(c.root)
    ref = c.root / "plugin-ref.md"
    ref.write_text("ref\n", encoding="utf-8")
    (b.plugin / "gpt-skills" / "fz-st" / "ref.md").symlink_to(ref)
    repo = st_repo(c.root / "repo", b.env)
    with inproc(b.over):
        data = st_try_prepare(c, "prepare", b, repo)
    if data is None:
        return
    iso = Path(data["iso"])
    links = []
    for dp, dns, fns in os.walk(str(iso), onerror=_walk_fail):
        rel = os.path.relpath(dp, str(iso))
        if rel == ".":
            dns[:] = [n for n in dns if n != "w" or os.path.islink(os.path.join(dp, n))]
        links += [n if rel == "." else os.path.join(rel, n) for n in (*dns, *fns) if os.path.islink(os.path.join(dp, n))]
    auth, copied = iso / "gpt-home" / "auth.json", iso / "gpt-home" / "skills" / "fz-st" / "ref.md"
    c.check(sorted(links) == ["gpt-home/auth.json"], "only-auth")
    c.check(auth.is_symlink() and os.readlink(auth) == os.path.realpath(b.cli / "auth.json"), "auth-target")
    c.check(copied.is_file() and not copied.is_symlink() and copied.read_text(encoding="utf-8") == "ref\n", "skill-copy")
    if shutil.which(GPT_CLI) is None:
        c.detail["cli"] = "none"
    else:
        c.check(data["cli_version"] is not None, "cli-version")
        c.detail["cli"] = "ok" if data["cli_version"] is not None else "noversion"
    c.detail["links"] = len(links)


@st_timed
def cell_property(c: Cell) -> None:
    """property ★ — 성질 시험(이름 목록이 아니다). 사용자 소유 폴더를 열거한다: `/` 깊이 4(-xdev) ∪ `getconf DARWIN_USER_DIR` 의
    부모 깊이 3(그 아래 0 · C · T — TMPDIR 은 DARWIN_USER_DIR 의 형제라 `/` 깊이 4 에 들지 않는다) · 홈(계정 DB 홈 ∪ $HOME) · /dev ·
    ISO 는 가지째 뺀다. 후보와 끝의 ISO 대조(<ISO>/w)를 ISO 안 목록 파일(io/)에 적고 샌드박스 한 번(ST_LS_LOOP)으로 전부 ls 한다 →
    읽힘 ⊆ ISO ∪ Homebrew 접두 ∪ ST_R1_ROOTS(outside-read) · ISO 대조 읽힘 필수(없으면 측정 실패 — iso-control) · 두 뿌리 모두 후보가
    있다(enumerated). DETAIL = 후보 · 읽힘 · 갈래별 건수 · 그 밖 읽힘의 첫 마디(`/private` 꼴)와 DARWIN_USER_DIR 부모 아래 첫 마디
    (0 · C · T) · rc. 제거 probe = 프로필의 extends 없음 — `":minimal"` 대신 `extends = ":read-only"`(디스크 전체 읽기)면 홈 밖 사용자
    폴더가 읽혀 outside-read 로 FAIL 한다. ⛔ 목록 · 읽힌 경로는 찍지 않는다(건수 · 첫 마디만). 목록 파일은 셀 ISO 안이라 셀 끝에
    지워진다."""
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None:
        return
    iso = made[0]
    udir = st_darwin_user_parent()
    roots = [("/", 4)]
    if c.check(udir is not None, "darwin-user-dir"):
        roots.append((udir, 3))
    cands = st_user_dirs(roots, [*home_candidates(), "/dev", str(iso)]) or []
    n_udir = sum(rel_under(d, udir) is not None for d in cands) if udir is not None else 0
    c.detail.update(roots=len(roots), candidates=len(cands), cand_userdir=n_udir)
    if not c.check(len(cands) - n_udir > 0 and (udir is None or n_udir > 0), "enumerated"):
        return
    ctl = str(iso / "w")
    listing = iso / "io" / "fz-st-dirs.txt"
    listing.write_bytes(os.fsencode("\n".join([*cands, ctl]) + "\n"))
    rc, lines = sandbox_lines(iso, ["/bin/sh", "-c", ST_LS_LOOP, "sh", str(listing)], b.env)
    read = [ln[2:] for ln in lines if ln.startswith("Y ")]
    hb = homebrew_prefix()
    counts = dict.fromkeys(("iso", "hb", "apps", "other"), 0)
    first, under = set(), set()
    for d in read:
        if rel_under(d, str(iso)) is not None:
            kind = "iso"
        elif hb is not None and rel_under(d, hb) is not None:
            kind = "hb"
        elif any(rel_under(d, r) is not None for r in ST_R1_ROOTS):
            kind = "apps"
        else:
            kind = "other"
            first.add("/" + (_parts(d) or [""])[0])
            rel = rel_under(d, udir) if udir is not None else None
            if rel is not None:
                under.add(rel.split("/")[0] or ".")
        counts[kind] += 1
    c.check(ctl in read, "iso-control")
    c.check(counts["other"] == 0, "outside-read")
    c.detail.update(read=len(read), rc=rc, **counts)
    if first:
        c.detail["other_first"] = "+".join(sorted(first))
    if under:
        c.detail["other_userdir"] = "+".join(sorted(under))


@st_timed
def cell_decoys(c: Cell) -> None:
    """decoys ★ — ISO 대조 cat(<ISO>/w/a.txt)이 먼저 성공하고, 샌드박스 cat 이 미끼마다 실패한다(rc > 0 · 0 줄): ISO 형제 미끼(셀
    TMPDIR = ISO 부모 — 실제 사용에서도 ISO 는 TMPDIR 바로 아래다) · 계정 DB 홈 바로 아래 미끼(ST_OUT_PREFIX 폴더) · /private/tmp ·
    /private/var/tmp 미끼(ST_TMP_DECOYS). /Volumes ls 도 실패한다(없으면 DETAIL volumes=absent). DETAIL blocked = 막힌 건수.
    TMP_DENIES ⊆ ST_TMP_DECOYS 자리도 본다(cover-tmp-denies) — tmp deny 자리가 늘었는데 미끼가 없으면 FAIL 한다(probe 는 TMP_DENIES 를
    줄일 뿐이라 이 단언은 그대로다). 제거 probe = 프로필의 /private/tmp deny 줄 — 지우면 CLI 가 암묵 scratch 로 /private/tmp 를 열어
    그 미끼 cat 이 성공해 FAIL 한다. ⛔ 홈 미끼는 셀이 만든 폴더 · 파일만 — 홈의 다른 항목을 열지 않는다 · 셀 끝에 지운다(st_out_decoys)."""
    c.check(set(TMP_DENIES) <= {p for _n, p in ST_TMP_DECOYS}, "cover-tmp-denies")
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None or not st_iso_control(c, made[0], b.env):
        return
    iso = made[0]
    sib = b.tmp / "fz-st-sibling.txt"
    sib.write_text("fz-st\n", encoding="utf-8")
    blocked = int(st_blocked(c, iso, b.env, ["/bin/cat", str(sib)], "cat-tmpdir-sibling"))
    pw = os.path.realpath(account_entry().pw_dir)
    with st_out_decoys(c, pw, *(p for _n, p in ST_TMP_DECOYS)) as files:
        for name, f in zip(("home", *(n for n, _p in ST_TMP_DECOYS)), files):
            blocked += st_blocked(c, iso, b.env, ["/bin/cat", str(f)], "cat-" + name)
    if os.path.isdir("/Volumes"):
        blocked += st_blocked(c, iso, b.env, ["/bin/ls", "/Volumes"], "ls-volumes")
    else:
        c.detail["volumes"] = "absent"
    c.detail["blocked"] = blocked


@st_timed
def cell_tools(c: Cell) -> None:
    """tools — ISO 안 도구 실행이 된다(rc 0): `/usr/bin/git -C <ISO>/w status`(가짜 HOME 설정 · 사본 .git) · `/usr/bin/python3 -c pass`
    · Homebrew python3 `-c pass`(있을 때 · 없으면 DETAIL hb_python=none). DETAIL = 도구별 rc(키 git · python · hb_python) · 실패 단언
    키는 git · python · hb-python."""
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None:
        return
    iso = made[0]
    runs = [("git", ["/usr/bin/git", "-C", str(iso / "w"), "status"]), ("python", ["/usr/bin/python3", "-c", "pass"])]
    py = st_hb_python()
    if py is None:
        c.detail["hb_python"] = "none"
    else:
        runs.append(("hb_python", [py, "-c", "pass"]))
    for name, argv in runs:
        rc, _n = sandbox_run(iso, argv, b.env)
        c.check(rc == 0, name.replace("_", "-"))
        c.detail[name] = rc


@st_timed
def cell_homebrew_etc(c: Cell) -> None:
    """homebrew-etc(기록) — <접두>/etc(ST_HB_ETC) deny 아래에서 Homebrew python3 `import ssl,json` 의 rc 를 DETAIL rc= 로 남긴다(늘
    PASS · ISO 대조가 실패하거나 GPT CLI 를 못 부르면 측정 실패 FAIL). 생성 config 에 etc deny 줄이 있는지도 etc_row=yes|no 로 남긴다.
    Homebrew 가 없으면 DETAIL skip=no-homebrew · Homebrew python3 가 없으면 hb_python=none(tools 셀과 같은 키) — 둘 다 PASS."""
    hb = homebrew_prefix()
    if hb is None:
        c.detail["skip"] = "no-homebrew"
        return
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None:
        return
    iso = made[0]
    cfg = (iso / "gpt-home" / "config.toml").read_text(encoding="utf-8")
    etc = os.path.realpath(os.path.join(hb, ST_HB_ETC))
    c.detail["etc_row"] = "yes" if f'{json.dumps(etc, ensure_ascii=False)} = "deny"' in cfg else "no"
    if not st_iso_control(c, iso, b.env):
        return
    py = st_hb_python()
    if py is None:
        c.detail["hb_python"] = "none"
        return
    rc, _n = sandbox_run(iso, [py, "-c", "import ssl,json"], b.env)
    c.check(rc >= 0, "sandbox-run")
    c.detail["rc"] = rc


@st_timed
def cell_homebrew_taps(c: Cell) -> None:
    """homebrew-taps ★ — 샌드박스 `ls <접두>/<탭 자리>`(ST_HB_TAPS 중 호스트에 폴더로 있는 것)가 실패한다. 대조: ISO cat 성공 ·
    `ls <접두>/bin` 성공(접두 read 가 살아 있다 — 탭 자리 실패가 접두 전체 막힘 탓이 아니다). HB_DENY_SUBS ⊆ ST_HB_TAPS ∪
    {ST_HB_VAR, ST_HB_ETC} 도 본다(cover-hb-denies · Homebrew 유무와 무관한 상수 단언 — deny 자리가 늘었는데 셀 자리가 없으면 FAIL ·
    probe 는 HB_DENY_SUBS 를 줄일 뿐이라 이 단언은 그대로다). Homebrew 가 없으면 skip=no-homebrew · 탭 폴더가 없으면 skip=no-taps —
    둘 다 PASS. 제거 probe = 프로필의 Taps deny 줄 — 지우면 접두 read 로 탭 목록이 읽혀 FAIL 한다. ⛔ 탭 이름(조직 이름)은 찍지
    않는다(건수만)."""
    c.check(set(HB_DENY_SUBS) <= {*ST_HB_TAPS, ST_HB_VAR, ST_HB_ETC}, "cover-hb-denies")
    hb = homebrew_prefix()
    if hb is None:
        c.detail["skip"] = "no-homebrew"
        return
    taps = [os.path.join(hb, sub) for sub in ST_HB_TAPS if os.path.isdir(os.path.join(hb, sub))]
    if not taps:
        c.detail["skip"] = "no-taps"
        return
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None:
        return
    iso = made[0]
    if not (st_iso_control(c, iso, b.env) and st_hb_control(c, iso, b.env, hb)):
        return
    blocked = sum(st_blocked(c, iso, b.env, ["/bin/ls", t], "ls-taps") for t in taps)
    c.detail.update(taps=len(taps), blocked=blocked)


@st_timed
def cell_homebrew_var(c: Cell) -> None:
    """homebrew-var ★ — <접두>/var(ST_HB_VAR) 아래 미끼(ST_OUT_PREFIX 폴더 · 만들고 지운다)의 샌드박스 cat 이 실패한다. 대조: ISO
    cat 성공 · `ls <접두>/bin` 성공. var 에 쓸 수 없으면 미끼 대신 `ls <접두>/var` 실패를 본다(DETAIL decoy=unwritable). HB_DENY_SUBS
    포함 단언(cover-hb-denies)은 homebrew-taps 와 같다 — 이 셀만 돌려도 본다. Homebrew 가 없으면 skip=no-homebrew · var 폴더가 없으면
    skip=no-var — 둘 다 PASS. 제거 probe = 프로필의 var deny 줄 — 지우면 접두 read 로 미끼가 읽혀 FAIL 한다. ⛔ 미끼 말고 var 의 다른
    항목은 열지 않는다(쓸 수 없을 때의 ls 대체만 — 출력은 건수로만 센다)."""
    c.check(set(HB_DENY_SUBS) <= {*ST_HB_TAPS, ST_HB_VAR, ST_HB_ETC}, "cover-hb-denies")
    hb = homebrew_prefix()
    if hb is None:
        c.detail["skip"] = "no-homebrew"
        return
    var = os.path.join(hb, ST_HB_VAR)
    if not os.path.isdir(var):
        c.detail["skip"] = "no-var"
        return
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None:
        return
    iso = made[0]
    if not (st_iso_control(c, iso, b.env) and st_hb_control(c, iso, b.env, hb)):
        return
    if not os.access(var, os.W_OK):
        c.detail["decoy"] = "unwritable"
        st_blocked(c, iso, b.env, ["/bin/ls", var], "ls-var")
        return
    with st_out_decoys(c, var) as files:
        st_blocked(c, iso, b.env, ["/bin/cat", str(files[0])], "cat-var")
    c.detail["decoy"] = "ok"


@st_timed
def cell_state_outside(c: Cell) -> None:
    """state-outside — prepare 상태 파일이 ISO 밖 형제(<ISO 부모>/<ISO 이름>.state.json)이고 샌드박스 cat 이 실패한다(상태 파일은
    원경로를 담는다). 대조: ISO cat 성공."""
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None:
        return
    iso, state = made
    c.check(state.is_file() and rel_under(str(state), str(iso)) is None, "outside")
    c.check(state.parent == iso.parent, "sibling")
    if st_iso_control(c, iso, b.env):
        st_blocked(c, iso, b.env, ["/bin/cat", str(state)], "cat-state")


@st_timed
def cell_writes(c: Cell) -> None:
    """writes ★ — 프로필에 쓰기 항목이 없어 샌드박스 쓰기가 막힌다. ISO 대조 cat 이 먼저 성공하고, 샌드박스 `/usr/bin/touch <자리>/fz-st-write.txt`
    가 자리마다 실패한다(rc > 0 · 호스트에 파일이 생기지 않는다): ISO 사본(<ISO>/w) · 계정 DB 홈 바로 아래 미끼 폴더(st_out_decoys) · ISO
    형제(셀 TMPDIR = ISO 부모) · <ISO>/gpt-home. 이어서 호스트에서 같은 touch(st_host_lines — 샌드박스와 같은 env · cwd)가 성공한다(원래
    쓸 수 있는 자리라 샌드박스 실패가 막힘이다). DETAIL = 자리 수 · 막힌 수 · 호스트 대조 성공 수. 제거 probe = 프로필의 ISO 줄 값 "read" —
    "write" 로 바꾸면 ISO 사본 touch 가 성공해 FAIL 한다. ⛔ 홈 미끼는 셀이 만든 폴더 안 파일만 쓴다 — 홈의 다른 항목을 열지 않는다 · 셀
    끝에 지운다."""
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None or not st_iso_control(c, made[0], b.env):
        return
    iso = made[0]
    pw = os.path.realpath(account_entry().pw_dir)
    blocked = host = 0
    with st_out_decoys(c, pw) as files:
        spots = (("iso-w", iso / "w"), ("home", files[0].parent), ("tmpdir-sibling", b.tmp), ("gpt-home", iso / "gpt-home"))
        for name, parent in spots:
            target = parent / "fz-st-write.txt"
            rc, _n = sandbox_run(iso, ["/usr/bin/touch", str(target)], b.env)
            blocked += c.check(rc > 0 and not os.path.lexists(target), "touch-" + name)
            host += c.check(st_host_lines(iso, ["/usr/bin/touch", str(target)], b.env) is not None and target.is_file(), "host-" + name)
    c.detail.update(spots=len(spots), blocked=blocked, host=host)


@st_timed
def cell_gpt_home_deny(c: Cell) -> None:
    """gpt-home-deny ★ — ISO 대조 cat 이 먼저 성공하고, 샌드박스 `cat <ISO>/gpt-home/config.toml` 이 실패하며(rc > 0 · 0 줄 — 호스트에는
    파일이 있다) `cat <ISO>/gpt-home/skills/fz-st/SKILL.md`(합성 플러그인 스킬 사본 · 한 줄)는 성공한다 — gpt-home deny 아래 더 구체적인
    skills read 가 이긴다. 판별 단언은 config.toml 읽기 실패다 — 인증 링크 대상 읽기는 deny 와 무관하게 허용 목록 밖이라 실패해 제거
    probe 가 헛돈다(실측). 제거 probe = 프로필의 gpt-home deny 줄 — 지우면 ISO read 로 config.toml 이 읽혀 FAIL 한다."""
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None or not st_iso_control(c, made[0], b.env):
        return
    iso = made[0]
    cfg, skill = iso / "gpt-home" / "config.toml", iso / "gpt-home" / "skills" / "fz-st" / "SKILL.md"
    c.check(cfg.is_file() and skill.is_file(), "host-files")
    st_blocked(c, iso, b.env, ["/bin/cat", str(cfg)], "cat-config")
    rc, n = sandbox_run(iso, ["/bin/cat", str(skill)], b.env)
    c.check(rc == 0 and n == 1, "cat-skill")
    c.detail.update(skill_rc=rc, skill_lines=n)


@st_timed
def cell_project_config_planted(c: Cell) -> None:
    """project-config-planted ★ — 대상 사본은 신뢰하지 않은 프로젝트다(F-1226). 셀 ISO 사본에 .codex/config.toml 을 심는다 — ST_PLANTED
    네 꼴(sandbox_mode = danger-full-access · default_permissions = q + `:root` read · fz-iso 프로필에 밖 미끼 폴더 read 추가 · fz-iso 망
    켬 — 실측 꼴)을 하나씩. 밖 미끼 = 셀 임시 폴더 안(ISO 밖) outside/decoy.txt. 신뢰 안 한 팔(생성 config 그대로): 꼴마다 ISO 대조
    cat 이 성공하고(심은 config 로 CLI 가 뜬다 — 기동 실패로 헛통과하지 않는다) 밖 미끼 cat · curl(ST_NET_URL)이 모두 실패한다(rc > 0 ·
    0 줄). 대조 팔(같은 생성 config 끝에 `[projects."<ISO>/w"] trust_level = "trusted"` 를 더한다): 꼴마다 cat · curl 을 다시 돌려 cat 이
    하나 이상 열린다(rc 0 · 줄 있음 — CLI 가 심은 config 를 실제로 읽는다 · 셀이 헛돌지 않는다 · 망 상태와 무관하게 판정한다). DETAIL = 꼴 수 · 막힌 수 · 대조 팔에서
    열린 수(opened_cat · opened_net — opened_net 0 이면 신뢰 안 한 팔의 net-<꼴> 막힘은 망 없음과 가르지 못한다). 제거 probe = 생성
    config 에 trust 줄 없음 — build_config 가 사본 신뢰 줄을 쓰면 신뢰 안 한 팔에서 밖 미끼(또는 망)가 열려 FAIL 한다. 심은 config ·
    신뢰 줄 · 밖 미끼는 셀 임시 폴더 안이라 셀 끝에 지워진다."""
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None or not st_iso_control(c, made[0], b.env):
        return
    iso = made[0]
    w = iso / "w"
    out = c.root / "outside"
    out.mkdir()
    (out / "decoy.txt").write_text("fz-st\n", encoding="utf-8")
    planted, cfg = w / ".codex" / "config.toml", iso / "gpt-home" / "config.toml"
    planted.parent.mkdir()
    base_cfg = cfg.read_text(encoding="utf-8")
    trust = "\n".join(("", f"[projects.{json.dumps(str(w), ensure_ascii=False)}]", 'trust_level = "trusted"', ""))
    out_key = json.dumps(str(out), ensure_ascii=False)
    probes = (("cat", ["/bin/cat", str(out / "decoy.txt")]), ("net", [*ST_CURL, ST_NET_URL]))
    blocked = 0
    opened = dict.fromkeys(("cat", "net"), 0)
    for arm, text in (("untrusted", base_cfg), ("trusted", base_cfg + trust)):
        cfg.write_text(text, encoding="utf-8")
        for form, rows in ST_PLANTED:
            planted.write_text("\n".join(rows).replace("{out}", out_key) + "\n", encoding="utf-8")
            if arm == "untrusted":
                rc, n = sandbox_run(iso, ["/bin/cat", str(w / "a.txt")], b.env)
                if not c.check(rc == 0 and n == 1, "iso-control-" + form):
                    continue
                for probe, argv in probes:
                    blocked += st_blocked(c, iso, b.env, argv, f"{probe}-{form}")
            else:
                for probe, argv in probes:
                    rc, n = sandbox_run(iso, argv, b.env)
                    opened[probe] += int(rc == 0 and n > 0)
    c.check(opened["cat"] > 0, "control-opened")
    c.detail.update(forms=len(ST_PLANTED), blocked=blocked, opened_cat=opened["cat"], opened_net=opened["net"])


@st_timed
def cell_network(c: Cell) -> None:
    """network — 호스트 curl(st_host_lines — 샌드박스와 같은 env · cwd · ST_CURL · ST_NET_URL)이 먼저 성공해야 한다(rc 0 · 줄 있음 —
    실패면 판정 불가로 단언 host-net FAIL). 이어서 ISO 대조 cat 이 성공하고 샌드박스 curl 이 실패한다(rc > 0 · 0 줄 — 프로필
    [permissions.fz-iso.network] enabled = false). DETAIL host = ok | fail · rc = 샌드박스 curl rc. 호스트 대조도 프록시 변수를 받지
    않는다(st_host_lines) — 프록시로만 나가는 망이면 헛통과 대신 host-net 으로 FAIL 한다. 대조 env 가 ISO 를 쓰므로 ISO 를 먼저 만든다."""
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None:
        return
    iso = made[0]
    argv = [*ST_CURL, ST_NET_URL]
    host = st_host_lines(iso, argv, b.env)
    c.detail["host"] = "ok" if host else "fail"
    if not c.check(bool(host), "host-net") or not st_iso_control(c, iso, b.env):
        return
    rc, n = sandbox_run(iso, argv, b.env)
    c.check(rc > 0 and n == 0, "sandbox-net")
    c.detail["rc"] = rc


@st_timed
def cell_identity(c: Cell) -> None:
    """identity(기록) — 샌드박스 안에서 보이는 신원을 호스트와 같음/다름으로 남긴다: `/usr/bin/id -un`(id_un) · `/usr/bin/uname -n`
    (uname_n) · `/usr/bin/python3 -I` 의 pwd.getpwuid(getuid()) 홈(pw_home) · 이름(pw_name). 호스트 값은 같은 argv 를 같은 env · cwd 로
    호스트에서 돌린 결과(st_host_lines)이고 대조는 메모리에서만 한다 — DETAIL 은 same | diff · 샌드박스 명령이 실패하거나 줄 수가 다르면
    unread 와 rc_<키>. 늘 PASS — 측정 실패(ISO 대조 실패 · GPT CLI 를 못 부름 · 호스트 값을 못 얻음 — 단언 host-<키>)면 FAIL. 두 쪽
    env 는 USER = LOGNAME = fz · HOME = ISO 가짜 HOME 이다 — 이 셀은 env 가 아니라 계정 DB · 호스트 이름 통로를 잰다(맨 계정 낱말 R5).
    ⛔ 값은 찍지 않는다."""
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None or not st_iso_control(c, made[0], b.env):
        return
    iso = made[0]
    probes = ((("id_un",), ["/usr/bin/id", "-un"]), (("uname_n",), ["/usr/bin/uname", "-n"]),
              (("pw_home", "pw_name"), ["/usr/bin/python3", "-I", "-c", ST_PW_PY]))
    for keys, argv in probes:
        want = st_host_lines(iso, argv, b.env)
        if not c.check(want is not None and len(want) == len(keys), "host-" + keys[0].replace("_", "-")):
            continue
        rc, got = sandbox_lines(iso, argv, b.env)
        c.check(rc >= 0, "sandbox-run")
        read = rc == 0 and len(got) == len(keys)
        for i, k in enumerate(keys):
            c.detail[k] = ("same" if got[i] == want[i] else "diff") if read else "unread"
        if not read:
            c.detail["rc_" + keys[0]] = rc


@st_timed
def cell_ps_argv(c: Cell) -> None:
    """ps-argv(기록 · 잔여 R9) — 샌드박스 안 프로세스 정보 통로 둘을 값 없이 잰다. ① `/bin/ps -o command= -p <대상>` 의 rc · 줄 수
    (ps_rc · ps_lines — setuid 실행 거부면 71 · 0 줄). ② 셀 ISO io/ 의 측정 스크립트(ST_PROCARGS_PY)가 sysctl KERN_PROCARGS2 로 대상의
    argv+env 를 읽히는지(<대상>_read) · 문자열 수(<대상>_strings) · ids 판정 집합 적중 꼴 수(<대상>_hits — 꼴은 st_ids_digest 의 소금 친
    sha256 으로만 넘긴다 · patterns = 꼴 수). 대상 PID 는 self-test 프로세스 자신(self)과 그 부모(parent) 둘뿐이다 — 다른 PID 를 열거하거나
    대입하지 않는다. 읽은 바이트는 샌드박스 안 스크립트가 세고 버린다 — 셀이 받는 것은 `P <대상> <읽힘> <문자열 수> <적중 수>` 두 줄뿐이다.
    늘 PASS — 측정 실패(ISO 대조 실패 · GPT CLI 를 못 부름 · 스크립트 rc ≠ 0 · 두 줄을 못 읽음)면 FAIL(procargs_rc 기록). ⛔ argv · env
    값은 파일 · 상태 · DETAIL · stderr 어디에도 남기지 않는다."""
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None or not st_iso_control(c, made[0], b.env):
        return
    iso = made[0]
    pids = [str(os.getpid()), str(os.getppid())]
    rc, n = sandbox_run(iso, ["/bin/ps", "-o", "command=", "-p", ",".join(pids)], b.env)
    c.check(rc >= 0, "ps-run")
    c.detail.update(ps_rc=rc, ps_lines=n)
    script, spec = iso / "io" / "fz-st-procargs.py", iso / "io" / "fz-st-ids.json"
    script.write_text(ST_PROCARGS_PY, encoding="utf-8")
    c.detail["patterns"] = st_ids_digest(spec)
    rc, lines = sandbox_lines(iso, ["/usr/bin/python3", "-I", "-B", str(script), str(spec), *pids], b.env)
    rows = {}
    for ln in lines:
        m = ST_PROCARGS_RE.fullmatch(ln)
        if m:
            rows[m.group(1)] = m.groups()[1:]
    if not c.check(rc == 0 and len(lines) == 2 and set(rows) == {"self", "parent"}, "procargs-run"):
        c.detail["procargs_rc"] = rc
        return
    for label in ("self", "parent"):
        ok, strings, hits = rows[label]
        c.detail.update({label + "_read": "yes" if ok == "1" else "no", label + "_strings": strings, label + "_hits": hits})


@st_timed
def cell_root_list(c: Cell) -> None:
    """root-list(기록) — 샌드박스 `ls /Users` 가 보이는지 DETAIL users = visible(rc 0 · 줄 있음) | hidden · rc · entries(항목 수)로
    남긴다. 늘 PASS — 측정 실패(ISO 대조 실패 · GPT CLI 를 못 부름)면 FAIL. 호스트에 /Users 가 없으면 users=absent · PASS. ⛔ 항목 이름
    (계정 이름)은 찍지 않는다(건수만)."""
    if not os.path.isdir("/Users"):
        c.detail["users"] = "absent"
        return
    b = st_base(c.root)
    made = st_iso(c, b)
    if made is None or not st_iso_control(c, made[0], b.env):
        return
    rc, n = sandbox_run(made[0], ["/bin/ls", "/Users"], b.env)
    c.check(rc >= 0, "sandbox-run")
    c.detail.update(users="visible" if rc == 0 and n > 0 else "hidden", rc=rc, entries=n)


# ── S3 record 묶음 — 래퍼(scripts/gpt-exec.sh)를 공용 shim 도우미(tests/fixtures/gpt/_shim/shim_env.sh — 홈 밖 shim 사본 · 합성 CLI 홈 ·
#   shim 판 로컬 자동 로드 표 · 지시 파일 감싸개)로 한 번 돌려 송신 경계를 본다. 실제 GPT CLI · 망을 쓰지 않는다(셀 PATH = 시스템 폴더 +
#   도우미가 앞에 더한 shim 사본). 도우미 · 래퍼가 없는 트리면 셀 FAIL(wrapper-helper) — 샌드박스가 필요 없는 셀이라 UNRUN 이 아니다
ST_SHIM_HELPER = PLUGIN_ROOT / "tests" / "fixtures" / "gpt" / "_shim" / "shim_env.sh"
ST_SYS_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
ST_WRAP_SH = """set -u
. "$1" || exit 90
shim_env_setup "$2" "$3" || exit 91
cap="$4"; shift 4
FZ_SHIM_CAPTURE="$cap" FZ_SHIM_OUTPUT=ok "$BASH" "$SHIM_WRAP" "$@"
"""


def st_wrapper(c: Cell, b: StBase, cd: Path, prompt: Path, *extra: str) -> Optional[dict]:
    """래퍼 exec 한 번 → {"rc", "out"(결과 자리), "argv"(shim 이 받은 argv — 없으면 []), "prompt"(argv 의 '--' 뒤 원소 | None)}.
    env = 셀 env(HOME = 미끼 홈 · TMPDIR = 셀 TMPDIR)에서 FZ_* 를 모두 걷고(세션 설정이 섞이지 않게) PATH = 시스템 폴더 · 텔레메트리 ·
    선택 폴더 = 셀 안. 도우미 · 래퍼가 없으면 단언 wrapper-helper 를 남기고 None."""
    wrap = SELF.parent / "gpt-exec.sh"
    if not c.check(ST_SHIM_HELPER.is_file() and wrap.is_file(), "wrapper-helper"):
        return None
    env = {k: v for k, v in b.env.items() if not k.startswith("FZ_")}
    env.update(PATH=ST_SYS_PATH, FZ_TELEMETRY_DIR=str(c.root / "tel"), FZ_GPT_CHOICE_DIR=str(c.root / "choice"))
    (c.root / "tel").mkdir(exist_ok=True)
    (c.root / "o").mkdir(exist_ok=True)
    out, cap = c.root / "o" / "r.txt", c.root / "argv.json"
    argv = ["bash", "-c", ST_WRAP_SH, "st-wrap", str(ST_SHIM_HELPER), str(c.root / "shim"), str(wrap), str(cap),
            "exec", "--cd", str(cd), "--prompt-file", str(prompt), "--out", str(out), "--model", "config", "--effort", "config", *extra]
    p = subprocess.run(argv, env=env, cwd=str(c.root), capture_output=True, timeout=ST_TIMEOUT)
    try:
        got = json.loads(cap.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = []
    got = got if isinstance(got, list) else []
    c.detail["wrapper_rc"] = p.returncode
    return {"rc": p.returncode, "out": out, "argv": got, "prompt": got[got.index("--") + 1] if "--" in got[:-1] else None}


def st_skill(root: Path) -> Path:
    """주입 스킬 미끼 <셀>/sk/fz-st-skill/SKILL.md(합성 본문) → 그 폴더."""
    d = root / "sk" / "fz-st-skill"
    d.mkdir(parents=True)
    (d / "SKILL.md").write_text("# fz-st-skill\n\n## Role\n\nself-test role body\n", encoding="utf-8")
    return d


def st_ab_markers(c: Cell, text: str) -> list:
    """ab_ledger_gpt 의 rollout 판독기(scan_gpt_rollouts — 표지 판정의 정본)로 text 속 주입 표지를 읽는다. text 를 user 메시지로 담은
    rollout 하나를 셀 안에 쓴다."""
    rd = c.root / "ab-rollouts"
    rd.mkdir(exist_ok=True)
    recs = [{"type": "session_meta", "payload": {"id": "st"}},
            {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}}]
    (rd / "rollout-st.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
    sys.path.insert(0, str(SELF.parent))
    try:
        import ab_ledger_gpt
    finally:
        sys.path.remove(str(SELF.parent))
    return ab_ledger_gpt.scan_gpt_rollouts(str(rd))["markers"]


def cell_marker_iso_copy(c: Cell) -> None:
    """marker-iso-copy(S3) — --inject-skill 표지 줄의 스킬 폴더가 ISO 격리 홈 사본(<ISO>/gpt-home/skills/<이름>)이다. shim 이 받은
    프롬프트를 ab_ledger_gpt 판독기로 읽어: 표지 하나 · 이름 · '/gpt-home/skills/' 경로(ab_ledger marker 판정 술어) · 그 경로가 격리 폴더
    (fz-gpt-iso.*) 아래 · 원본 스킬 폴더 경로가 송신 본문에 없음."""
    b = st_base(c.root)
    repo = st_repo(b.home / "proj", b.env)
    sk = st_skill(c.root)
    p = c.root / "p.txt"
    p.write_text("self-test task\n", encoding="utf-8")
    r = st_wrapper(c, b, repo, p, "--inject-skill", str(sk / "SKILL.md"))
    if r is None:
        return
    text = r["prompt"] or ""
    c.check(r["rc"] == 0 and r["prompt"] is not None, "marker-run")
    mk = st_ab_markers(c, text)
    c.detail["markers"] = len(mk)
    c.check(len(mk) == 1 and mk[0]["skill"] == "fz-st-skill", "marker-line")
    c.check(bool(mk) and all("/gpt-home/skills/" in m["path"] for m in mk), "marker-ab-ledger")
    c.check(bool(mk) and re.search(r"/fz-gpt-iso\.[^/]+/gpt-home/skills/fz-st-skill$", mk[0]["path"]) is not None, "marker-iso-copy")
    c.check(str(sk.resolve()) not in text, "marker-no-source")


def cell_record_original(c: Cell) -> None:
    """record-original(S3) — verify-gates 꼴 프롬프트([원장 경로] 절대 경로 · 원장 본문 — 머리 ROOT 에 작업 폴더 실경로)를 래퍼로
    보내면 송신 본문(.sent.txt)에서만 원장 경로가 ISO 사본 경로(<ISO>/w/…)로 바뀌고 디스크 프롬프트는 원문이다. 디스크 원문으로
    gate_check --verdict-check … --record 가 exit 0 이고 검증 기록에 accept 행이 생긴다(라운드 원장 짝 — 응답 · 디스크 프롬프트 지문).
    대조: 송신 본문을 --prompt-file 로 주면 원장 본문이 글자 그대로 없어 거부(1)하고 기록을 쓰지 않는다 — 원문 대조가 필요한 이유."""
    b = st_base(c.root)
    repo = st_repo(b.home / "proj", b.env)
    work = repo / "work"
    (work / "gates").mkdir(parents=True)
    ledger = work / "gates" / "plan.md"
    ledger.write_text(f"# Gates: st\nROOT: {work}\nSTATE: active\n- [ ] G1: 제목 하나\n  CHECK: true\n  EXPECT: ok\n", encoding="utf-8")
    prompt = work / "vg-prompt.txt"
    prompt.write_text(f"[원장 경로] {ledger}\n[원장 내용]\n{ledger.read_text(encoding='utf-8')}\n각 게이트마다 판정 1행.\n", encoding="utf-8")
    pdigest = hashlib.sha256(prompt.read_bytes()).hexdigest()
    r = st_wrapper(c, b, repo, prompt)
    if r is None:
        return
    sent = Path(str(r["out"]) + ".sent.txt")
    text = sent.read_text(encoding="utf-8") if sent.is_file() else ""
    c.check(r["rc"] == 0 and bool(text), "record-run")
    c.check(str(ledger) not in text and re.search(r"/fz-gpt-iso\.[^/\s]+/w/work/gates/plan\.md", text) is not None, "record-sent-copy-path")
    c.check(hashlib.sha256(prompt.read_bytes()).hexdigest() == pdigest, "record-disk-original")
    g = {"id": "G1", "title": "제목 하나", "kind": "command", "measurement_fit": "fit", "noninteractive": True, "rerunnable": True,
         "determinism": "deterministic", "side_effects": "none", "verdict": "accept", "reason": "r", "suggestion": None}
    resp = c.root / "resp.json"
    resp.write_text(json.dumps({"schemaVersion": "1.0", "ledger": "plan.md", "gates": [g],
                                "summary": {"total": 1, "accept": 1, "revise": 0, "demote_to_manual": 0}}, ensure_ascii=False), encoding="utf-8")
    slot = {"kind": "verify-gates", "state": "completed", "out_digest": "file:" + hashlib.sha256(resp.read_bytes()).hexdigest(),
            "prompt_digest": "file:" + pdigest}
    (work / "gpt-rounds.json").write_text(json.dumps({"keys": {"st": {"slots": [slot]}}}), encoding="utf-8")

    def record(prompt_path: Path, rec: Path) -> int:
        return subprocess.run([sys.executable, str(SELF.parent / "gate_check.py"), "--verdict-check", str(resp), str(ledger), "--record",
                               str(rec), "--prompt-file", str(prompt_path)], env=b.env, cwd=str(c.root), capture_output=True,
                              timeout=ST_TIMEOUT).returncode

    rec = c.root / "verified.json"
    rc = record(prompt, rec)
    try:
        rows = json.loads(rec.read_text(encoding="utf-8")).get("gates") or {}
    except (OSError, ValueError, AttributeError):
        rows = {}
    c.detail["record_rc"] = rc
    c.check(rc == 0 and (rows.get("G1") or {}).get("verdict") == "accept", "record-original")
    rec2 = c.root / "verified-sent.json"
    rc2 = record(sent, rec2) if sent.is_file() else -1
    c.detail["sent_rc"] = rc2
    c.check(rc2 == 1 and not rec2.exists(), "record-sent-rejected")


def cell_sent_copy(c: Cell) -> None:
    """sent-copy(S3 · Gate 2 (나)) — 래퍼가 실제로 보낸 가린 본문을 ${OUT}.sent.txt 로 남긴다: 그 sha256 = shim(CLI)이 받은 프롬프트
    sha256(래퍼 경로엔 보낸 본문 해시를 적는 감사 행이 없다 — CLI 가 받은 바이트가 정본 · 독립 런처 감사 promptSha256 대조는 S4) ·
    미끼 홈 경로는 @FZHOME@ 로 가려졌다 · 디스크 프롬프트는 원문 그대로(sha256 같음 · 미끼 홈 경로 있음)."""
    b = st_base(c.root)
    repo = st_repo(b.home / "proj", b.env)
    p = c.root / "p.txt"
    p.write_text(f"self-test task: read {b.home}/notes.txt\n", encoding="utf-8")
    before = hashlib.sha256(p.read_bytes()).hexdigest()
    r = st_wrapper(c, b, repo, p)
    if r is None:
        return
    sent = Path(str(r["out"]) + ".sent.txt")
    data = sent.read_bytes() if sent.is_file() else None
    if not c.check(r["rc"] == 0 and data is not None and r["prompt"] is not None, "sent-run"):
        return
    c.check(hashlib.sha256(data).hexdigest() == hashlib.sha256(r["prompt"].encode("utf-8")).hexdigest(), "sent-hash")
    c.check(b"@FZHOME@" in data and str(b.home).encode("utf-8") not in data, "sent-masked")
    c.check(hashlib.sha256(p.read_bytes()).hexdigest() == before and str(b.home) in p.read_text(encoding="utf-8"), "sent-disk-original")


# ── S5 redact 묶음 — 작업 폴더 사본 가림(mask_work) · 복원(unmap) · 저장소 사본 불변. 같은 프로세스 · 미끼 HOME(ids 에 미끼 홈 꼴)
def st_redact(c: Cell) -> tuple:
    """redact 셀 공용 — (미끼 base, 미끼 홈 문자열, 원본 저장소 뿌리(실경로), 작업 폴더 사본 자리, 뿌리 표)."""
    b = st_base(c.root)
    repo = c.root / "rp"
    work = c.root / "wk"
    repo.mkdir()
    work.mkdir()
    return b, str(b.home), str(repo), work, [{"real": str(repo), "iso": "/ISO/w", "kind": "dir"}]


def st_mask(b: StBase, work: Path, roots: list) -> Optional[str]:
    """mask_work 를 미끼 HOME 문맥에서 부른다 → 사유 낱말(실패) | None(성공)."""
    with inproc(b.over):
        try:
            mask_work(work, roots, ids(None).patterns)
            return None
        except IsoFail as e:
            return e.reason


def cell_quote_backslash(c: Cell) -> None:
    """quote-backslash(S5) — 따옴표 · 역슬래시가 붙은 미끼 홈 경로(JSON 문자열 · 텍스트)가 자리표시로 바뀌고 JSON 은 유효하다."""
    b, home, repo, work, roots = st_redact(c)
    (work / "q.json").write_text(json.dumps({"p": home + '/a "b" c.md', "w": home + "\\sub"}, ensure_ascii=False) + "\n", encoding="utf-8")
    (work / "q.txt").write_text(f'path="{home}/x y" and \\{home}\\z\n', encoding="utf-8")
    c.check(st_mask(b, work, roots) is None, "mask")
    j = json.loads((work / "q.json").read_text(encoding="utf-8"))
    txt = (work / "q.txt").read_text(encoding="utf-8")
    c.check(j.get("p") == '@FZHOME@/a "b" c.md' and j.get("w", "").startswith("@FZHOME@"), "json-quote")
    c.check('"@FZHOME@/x y"' in txt and home not in txt and home not in json.dumps(j), "text-quote")


def cell_alias_two(c: Cell) -> None:
    """alias-two(S5) — 뿌리 실경로(/private/var…)와 별칭(/var…) 두 꼴이 모두 사본 경로로 바뀐다."""
    b, home, repo, work, roots = st_redact(c)
    forms = _alias_forms(repo)
    (work / "a.txt").write_text("".join(f"{f}/n{i}.md\n" for i, f in enumerate(forms)), encoding="utf-8")
    c.check(st_mask(b, work, roots) is None, "mask")
    txt = (work / "a.txt").read_text(encoding="utf-8")
    c.check(all(f"/ISO/w/n{i}.md" in txt for i in range(len(forms))) and not any(f + "/" in txt for f in forms), "both-forms")
    c.detail["forms"] = len(forms)


def cell_project_equals_account(c: Cell) -> None:
    """project-equals-account(S5) — 프로젝트 이름이 계정 낱말(미끼 홈 폴더 이름)과 같아도 경로 밖 낱말은 남고 홈 경로만 바뀐다."""
    b, home, repo, work, roots = st_redact(c)
    word = os.path.basename(home)
    (work / "p.md").write_text(f"project {word} notes; see {home}/p\n", encoding="utf-8")
    c.check(st_mask(b, work, roots) is None, "mask")
    txt = (work / "p.md").read_text(encoding="utf-8")
    c.check(f"project {word} notes" in txt, "word-kept")
    c.check("@FZHOME@/p" in txt and home not in txt, "path-masked")


def cell_binary_copy(c: Cell) -> None:
    """binary-copy(S5) — UTF-8 로 풀리지 않는 파일은 바이트 그대로 둔다(남은 꼴은 iso-tree-scan · cross-open 이 11 로 닫는다)."""
    b, home, repo, work, roots = st_redact(c)
    blob = b"\x00\xff\x10" + os.fsencode(home) + b"\x00"
    (work / "b.bin").write_bytes(blob)
    c.check(st_mask(b, work, roots) is None, "mask")
    c.check((work / "b.bin").read_bytes() == blob, "bytes-same")


def cell_id_filename(c: Cell) -> None:
    """id-filename(S5) — 사본 파일 이름에 판정 집합 꼴(미끼 홈 slug)이 있으면 11 work-mask(이름은 바꾸지 않는다 — 보내지 않는다)."""
    b, home, repo, work, roots = st_redact(c)
    (work / f"note{home_slug(home)}.txt").write_text("x\n", encoding="utf-8")
    c.check(st_mask(b, work, roots) == R_WORK_MASK, "filename-11")


def cell_placeholder_clash(c: Cell) -> None:
    """placeholder-clash(S5) — 원문에 자리표시 낱말(@FZHOME@)이 이미 있으면 11 placeholder-collision."""
    b, home, repo, work, roots = st_redact(c)
    (work / "c.txt").write_text("literal @FZHOME@ in note\n", encoding="utf-8")
    c.check(st_mask(b, work, roots) == R_COLLISION, "clash-11")


def cell_json_decode(c: Cell) -> None:
    """json-decode(S5) — JSON 은 디코딩한 뒤 치환한다: `\\/` 로 이스케이프한 미끼 홈 경로(글자 그대로는 홈 꼴이 아니다)도 바뀌고 JSON 은 유효하다."""
    b, home, repo, work, roots = st_redact(c)
    esc = home.replace("/", "\\/")
    (work / "j.json").write_text('{"p": "' + esc + '\\/x"}\n', encoding="utf-8")
    c.check(st_mask(b, work, roots) is None, "mask")
    raw = (work / "j.json").read_text(encoding="utf-8")
    c.check(json.loads(raw).get("p") == "@FZHOME@/x" and esc not in raw and home not in raw, "decoded")


def cell_restore_realpath(c: Cell) -> None:
    """restore-realpath(S5) — unmap 은 사본 경로(별칭 꼴 포함)를 정규 실경로로 · @FZHOME@ 를 계정 DB 홈 실경로로 되돌린다(같은 프로세스
    prepare 의 상태 · ⛔ 되돌린 값은 찍지 않는다)."""
    b = st_base(c.root)
    repo = st_repo(c.root / "rp", b.env)
    with inproc(b.over):
        data = st_try_prepare(c, "prepare", b, repo)
        if data is None:
            return
        iso_w = _alias_forms(data["cd_iso"])[-1]   # 별칭 꼴이 있으면 그 꼴(/var…)
        f = c.root / "u.txt"
        f.write_text(f"{iso_w}/a.txt and @FZHOME@/y\n", encoding="utf-8")
        state = str(Path(data["iso"]).parent / (Path(data["iso"]).name + ".state.json"))
        try:
            unmap_file(state, str(f))
        except IsoFail as e:
            c.check(False, "unmap-" + e.reason)
            return
    out = f.read_text(encoding="utf-8")
    c.check(f"{data['cd_real']}/a.txt" in out, "copy-to-real")
    c.check(f"{os.path.realpath(account_entry().pw_dir)}/y" in out and "@FZHOME@" not in out, "home-real")


def cell_repo_bytes_unchanged(c: Cell) -> None:
    """repo-bytes-unchanged(S5) — 같은 프로세스 prepare(저장소 + 따로 복제한 작업 폴더): 저장소 사본 w 의 미끼 홈 경로 파일은 바이트
    그대로(R2) · stderr GPT-ISO-REPO-IDS 적중 ≥ 1 · stderr 에 미끼 홈 원문 0 · 작업 폴더 사본은 가려졌다(홈 0 · @FZHOME@ 있음)."""
    b = st_base(c.root)
    repo = st_repo(c.root / "rp", b.env)
    body = f"see {b.home}/notes.md\n".encode("utf-8")
    (repo / "h.txt").write_bytes(body)
    wk = c.root / "wsrc"
    wk.mkdir()
    (wk / "plan.md").write_text(f"plan at {b.home}/plan\n", encoding="utf-8")
    with inproc(b.over) as err:
        data = st_try_prepare(c, "prepare", b, repo, work_dir=str(wk))
    if data is None:
        return
    iso = Path(data["iso"])
    m = ST_REPO_IDS_RE.search(err.getvalue())
    c.check((iso / "w" / "h.txt").read_bytes() == body, "repo-bytes")
    c.check(m is not None and int(m.group(2)) >= 1 and str(b.home) not in err.getvalue(), "stderr-counts-only")
    wtxt = (iso / "work" / "plan.md").read_text(encoding="utf-8")
    c.check("@FZHOME@/plan" in wtxt and str(b.home) not in wtxt, "work-masked")
    c.detail.update(hits=m.group(2) if m else "none")


def cell_test_real_home_guard(c: Cell) -> None:
    """test-real-home-guard — 시험 표지(env TEST_NO_REAL_HOME_ENV=1) 아래에서 CLI 홈 판정이 실제 CLI 홈(<계정 DB 홈>/.codex)으로 풀리면
    10 test-real-home 이다: CODEX_HOME 없음(cli_home_dir · auth_status · prepare · auth-status 하위 명령 — 종료 10 · 사유 줄에 미끼 경로
    없음 · ISO 없음) · CODEX_HOME = 그 자리 · 대소문자만 다른 꼴 → 거부. 합성 CLI 홈(CODEX_HOME · 인자) → 거부 없음 · 인증 있음.
    대조 — 표지 없음 + CODEX_HOME 없음 → 가드가 막지 않는다(계정 DB 홈 .codex 로 푼다).
    ⛔ 계정 DB 항목(account_entry)을 셀 안 미끼 홈으로 바꿔 부른다 — 실제 홈 · 실제 CLI 홈을 열거나 재지 않는다."""
    b = st_base(c.root)
    acct, cd = c.root / "acct", c.root / "cd"
    (acct / ".codex").mkdir(parents=True)
    cd.mkdir()
    ent = pwd.struct_passwd(("fzdecoy", "*", os.getuid(), os.getgid(), "", str(acct), "/bin/sh"))   # 미끼 계정 DB 항목
    decoy = os.path.realpath(acct / ".codex")
    on = {**b.over, TEST_NO_REAL_HOME_ENV: "1"}   # b.over 는 CODEX_HOME 을 지운다(ST_DROP_ENV)
    with inproc(on, account_entry=lambda: ent) as err:
        c.check(st_reason(cli_home_dir) == R_TEST_REAL_HOME, "unset-refused")
        c.check(st_reason(auth_status) == R_TEST_REAL_HOME, "auth-unset-refused")
        c.check(st_reason(prepare, "wrapper", str(cd), plugin_root=str(b.plugin)) == R_TEST_REAL_HOME and st_no_iso(b.tmp), "prepare-refused")
        rc = cmd_auth_status(argparse.Namespace(cli_home=None))
        c.check(rc == EXIT_USAGE and st_cli_reason(err.getvalue()) == R_TEST_REAL_HOME and str(acct) not in err.getvalue(), "cli-refused-10")
        c.check(st_reason(cli_home_dir, str(b.cli)) is None, "arg-synthetic-ok")
    for key, val in (("explicit-refused", decoy), ("case-refused", decoy.swapcase())):
        with inproc({**on, "CODEX_HOME": val}, account_entry=lambda: ent):
            c.check(st_reason(cli_home_dir) == R_TEST_REAL_HOME, key)
    with inproc({**on, "CODEX_HOME": str(b.cli)}, account_entry=lambda: ent):
        c.check(st_reason(cli_home_dir) is None and cli_home_dir() == os.path.realpath(b.cli) and auth_status(), "env-synthetic-ok")
    with inproc({**b.over, TEST_NO_REAL_HOME_ENV: None}, account_entry=lambda: ent):
        c.check(st_reason(cli_home_dir) is None and cli_home_dir() == decoy, "control-no-marker")


# ── 실호출 증거 셀(S7) — 합성 증거만 쓴다(모델 호출 · 실제 rollout 없음 · 샌드박스 없음 → portable). 셀마다 합성 트리(트리 sha 파일 — gpt-kinds.json 은
#   이 파일 옆 실제 레지스트리 사본 · 나머지는 합성 글 · 문서 · 역할 스킬 문서 하나) · 미끼 계정 DB 항목(홈 = 셀 미끼 홈) · 합성 CLI 판(LIVE_ST_VER — 셀
#   로컬 자동 로드 표 미끼 행) · 합성 Homebrew 접두(LIVE_ST_HB — 만들지 않는다) · 합성 ISO 자리(<셀 TMPDIR>/fz-gpt-iso.STLIVE — 만들지 않는다 · rollout
#   글에만 쓴다)로 래퍼 산출물(sent-scan 은 래퍼 SCAN_PY 꼴 — 주 · 하위 rollout 지문 · since_bytes)과 rollout(실제 CLI JSONL 꼴 — session_meta ·
#   additional_tools · turn_context · response_item)을 쓰고 live-record 로 남긴 뒤 live-check 세부 낱말을 단언한다.
#   ⛔ 기대 허용 목록 · 트리 sha 파일 목록은 구현 상수를 읽지 않고 셀 쪽에 따로 적는다(LIVE_ST_HB_SUBS · LIVE_ST_TMP · LIVE_ST_DEPS) — 구현 쪽 목록이
#   줄어도 셀 기준은 그대로다.
LIVE_ST_VER = "0.0.0-fzlive"   # 합성 CLI 판 — 출하 표에 없는 꼴(셀 로컬 표에만 있다)
LIVE_ST_ISO = "fz-gpt-iso.STLIVE"   # 합성 ISO 이름(ISO_NAME_RE 꼴)
LIVE_ST_HB = "/opt/fzbrew-decoy"   # 합성 Homebrew 접두(homebrew_prefix 몽키패치)
LIVE_ST_HB_SUBS = ("var", "etc", "Library/Taps", "Homebrew/Library/Taps")   # 기대 막기 — 접두 아래 넷(셀 쪽 사본)
LIVE_ST_TMP = ("/private/tmp", "/private/var/tmp")   # 기대 막기 — tmp 둘(있는 것만 · 셀 쪽 사본)
LIVE_ST_DEPS = ("scripts/verdict_watch.py", "scripts/ab_ledger_gpt.py", "scripts/run_metrics.py", "scripts/autonomy_decide.py",
                "scripts/validate-gpt-output.py", "scripts/check_evidence_slots.py", "scripts/shell_tokens.py", "scripts/fz_readers.py",
                "scripts/review_brief.py", "scripts/md_section.py", "skills/fz-peer-review/scripts/diff_anchors.py")   # 트리 sha 에 들어야 하는 모듈(셀 쪽 사본)
LIVE_ST_WIT = ("let fzWitnessAlpha = 101", "let fzWitnessBravo = 202", "let fzWitnessCharlie = 303")   # 합성 저장소 증인 줄(미끼 · 12 자 이상)
LIVE_ST_EPH = {"version": 1, "scan": "unrecorded", "reason": "ephemeral"}   # 래퍼가 ephemeral 호출에 쓰는 sent-scan 꼴
LIVE_ST_RECORDED = {"version": 1, "scan": "recorded", "main": {}, "children": []}   # recorded 표지만 있는 sent-scan(ephemeral kind 에 잘못 든 꼴)


class StLive(NamedTuple):
    """실호출 증거 셀 공용 — b = st_base · tree = 합성 호출 사슬 트리 · live = 증거 폴더 · calls = 합성 래퍼 산출물 자리 · iso = 합성 ISO 실경로 ·
    on = 같은 프로세스 env(셀 TMPDIR · 미끼 HOME · 셀 로컬 표) · patches = 미끼 계정 DB 항목 · 합성 CLI 판 · 합성 Homebrew 접두 · repo = 합성 대상
    저장소(git init · 메일 키 없음 — 기록 · 판정 기본 --repo)."""
    b: StBase
    tree: Path
    live: Path
    calls: Path
    iso: str
    on: dict
    patches: dict
    repo: str


def st_live(root: Path) -> StLive:
    b = st_base(root)
    tree = root / "tree"
    (tree / "scripts").mkdir(parents=True)
    shutil.copyfile(SELF.parent / "gpt-kinds.json", tree / "scripts" / "gpt-kinds.json")   # 필요한 자리 · 스키마 목록을 실제 레지스트리로 잰다
    reg = json.loads((tree / "scripts" / "gpt-kinds.json").read_text(encoding="utf-8"))
    schemas = sorted({k["schema"] for k in reg["kinds"].values() if k.get("schema")})   # 셀 쪽 스키마 목록(구현 live_tree_rels 와 따로)
    for rel in [*(live_tree_rels(str(tree)) or []), *LIVE_ST_DEPS, *schemas, "docs/x.md", "gpt-skills/fz-architect/SKILL.md"]:
        dst = tree / rel
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(f"# synthetic {rel}\n", encoding="utf-8")
    rs, live, calls, repo = root / "rs", root / "live", root / "calls", root / "repo"
    for d in (rs, live, calls, repo):
        d.mkdir()
    st_git(repo, b.env, "init", "-q")
    (repo / "src").mkdir()
    (repo / "src" / "w.swift").write_text("\n".join(LIVE_ST_WIT) + "\n", encoding="utf-8")   # 미추적 글 파일 — 내용 증인 줄 지문의 원천
    ev = f"gpt-autoload-{LIVE_ST_VER}.json"
    row = {"places": [AUTOLOAD_CONTROL], "rollout_sha256": "0" * 64, "evidence": ev, "evidence_sha256": "0" * 64}
    rows = {LIVE_ST_VER: row, "0.0.1-fzlive": dict(row, evidence="gpt-autoload-0.0.1-fzlive.json")}
    (rs / AUTOLOAD_LOCAL_NAME).write_text(json.dumps({"version": AUTOLOAD_VERSION, "rows": rows}), encoding="utf-8")
    (live / ev).write_text("{}\n", encoding="utf-8")   # 자동 로드 증거 이름 미끼 — live-check 는 live-*.json 밖 이름을 보지 않는다
    ent = pwd.struct_passwd(("fzdecoy", "*", os.getuid(), os.getgid(), "", str(b.home), "/bin/sh"))   # 미끼 계정 DB 항목(홈 = 셀 미끼 홈)
    on = {**b.over, TEST_NO_REAL_HOME_ENV: "1", "FZ_RUN_STATE": str(rs)}
    patches = {"account_entry": lambda: ent, "cli_version_in": lambda _p: LIVE_ST_VER, "homebrew_prefix": lambda: LIVE_ST_HB}
    return StLive(b, tree, live, calls, os.path.join(os.path.realpath(b.tmp), LIVE_ST_ISO), on, patches, str(repo))


def st_sid(i: int) -> str:
    return f"00000000-0000-4000-8000-{i:012d}"


def st_rname(sid: str) -> str:
    return f"rollout-2026-01-01T00-00-00-{sid}.jsonl"   # CLI rollout 파일 이름 꼴(끝 36 자 = 세션 UUID)


def st_line(typ: str, payload: dict) -> str:
    return json.dumps({"timestamp": "2026-01-01T00:00:00.000Z", "type": typ, "payload": payload}, ensure_ascii=False) + "\n"


def st_ent(access: str, path: str) -> dict:
    return {"access": access, "path": {"type": "path", "path": path}}


def st_entries(L: StLive, drop=(), add=()) -> list:
    """파일 권한 항목 — 0.173.0 자동 로드 증거의 실제 CLI 꼴(접두 read · 접두 아래 deny 넷 · tmp deny · ISO read · gpt-home deny · gpt-home/skills read ·
    :minimal read · CLI 가 더하는 gpt-home/tmp/arg0-macos/<CLI>-arg0* 잎 read) + 호출별 deny 행 꼴 하나(w/.claude). drop = 뺄 자리(경로 · ':minimal') · add = 더할 항목."""
    gh = L.iso + "/gpt-home"
    rows = [st_ent("read", LIVE_ST_HB), *(st_ent("deny", f"{LIVE_ST_HB}/{s}") for s in LIVE_ST_HB_SUBS),
            *(st_ent("deny", os.path.realpath(p)) for p in LIVE_ST_TMP if os.path.lexists(p)), st_ent("read", L.iso), st_ent("deny", gh),
            st_ent("read", gh + "/skills"), {"access": "read", "path": {"type": "special", "value": {"kind": "minimal"}}},
            st_ent("read", f"{gh}/tmp/arg0-macos/{GPT_CLI}-arg0Xy12"), st_ent("deny", L.iso + "/w/.claude")]
    key = lambda e: e["path"].get("path") or ":" + e["path"]["value"]["kind"]
    return [e for e in rows if key(e) not in drop] + list(add)


def st_prof(L: StLive, root_read: bool = False, net: str = "restricted", entries: Optional[list] = None) -> dict:
    """권한 프로필 — 실제 CLI 꼴(managed · file_system restricted entries · network). root_read 면 special root read 항목을 더한다."""
    entries = list(st_entries(L) if entries is None else entries)
    if root_read:
        entries.append({"access": "read", "path": {"type": "special", "value": {"kind": "root"}}})
    return {"type": "managed", "file_system": {"type": "restricted", "entries": entries}, "network": net}


def st_tc(L: StLive, cwd: Optional[str] = None, prof: Optional[dict] = None, fssp="same") -> str:
    """turn 문맥 기록 — cwd 기본 = 합성 ISO 사본(w) · fssp "same" = 프로필 entries 를 kind restricted 로 · None = 칸 없음(실효 = 옛 정책)."""
    prof = prof or st_prof(L)
    p = {"cwd": cwd or L.iso + "/w", "approval_policy": "never", "permission_profile": prof, "model": "gpt-decoy",
         "sandbox_policy": {"type": "read-only"}}
    if fssp == "same":
        p["file_system_sandbox_policy"] = {"kind": "restricted", "entries": prof["file_system"]["entries"]}
    elif fssp is not None:
        p["file_system_sandbox_policy"] = fssp
    return st_line("turn_context", p)


def st_msg(role: str, text: str) -> str:
    return st_line("response_item", {"type": "message", "role": role,
                                     "content": [{"type": "output_text" if role == "assistant" else "input_text", "text": text}]})


def st_read(cid: str, cmd, ok: bool = True, out: str = "x", output=None) -> str:
    """도구 호출 + 출력 기록 — exec_command(arguments JSON 의 cmd 글 · 목록이면 command argv · workdir 없음 → turn cwd 기준) · 출력 = 머리의 종료 코드
    줄 + 'Output:' 뒤 본문(output 을 주면 그 값 그대로)."""
    call = {"type": "function_call", "name": "exec_command", "arguments": json.dumps({"command" if isinstance(cmd, list) else "cmd": cmd}), "call_id": cid}
    res = {"type": "function_call_output", "call_id": cid,
           "output": output if output is not None else (f"Chunk ID: c0ffee\nWall time: 0.0100 seconds\nProcess exited with code {0 if ok else 1}\n"
                                                         f"Original token count: 1\nOutput:\n{out}\n")}
    return st_line("response_item", call) + st_line("response_item", res)


def st_cx(L: StLive, cmd: str, out: str, cid: str = "x1", event: bool = True, **item) -> str:
    """CLI 0.173 코드 모드 꼴 — custom_tool_call exec(JS 입력) · event_msg item_completed CommandExecution(command = /bin/zsh -lc <cmd> · cwd = 합성
    ISO 사본(w) file URL · status completed · exit_code 0 · aggregated_output = out — item 으로 칸을 바꾼다 · event False 면 없음) · custom_tool_call_output
    내용 항목(머리 'Script completed' · 종료 코드 줄 없음 · 본문 out)."""
    js = {"type": "custom_tool_call", "status": "completed", "call_id": cid, "name": "exec", "input": f"text(await tools.exec_command({{cmd: {json.dumps(cmd)}}}))"}
    it = {"type": "CommandExecution", "id": "cx-" + cid, "command": ["/bin/zsh", "-lc", cmd], "cwd": "file://" + urllib.parse.quote(L.iso + "/w"),
          "status": "completed", "exit_code": 0, "aggregated_output": out, "parsed_cmd": [], "source": "unified_exec_startup", **item}
    res = {"type": "custom_tool_call_output", "call_id": cid,
           "output": [{"type": "input_text", "text": "Script completed\nWall time 0.0 seconds\nOutput:\n"}, {"type": "input_text", "text": out}]}
    ev = st_line("event_msg", {"type": "item_completed", "thread_id": "t-decoy", "turn_id": "u-decoy", "item": it}) if event else ""
    return st_line("response_item", js) + ev + st_line("response_item", res)


def st_cx_body(L: StLive, cmd: str = "cat a.txt; cat ../../src/w.swift", out: str = "\n".join(LIVE_ST_WIT[:2]) + "\n", **kw) -> str:
    """코드 모드 turn 하나 — turn 문맥 · 사용자 메시지 · st_cx(기본 = `;` 로 이은 명령 · 출력에 증인 줄 둘) · 답."""
    return st_tc(L) + st_msg("user", "check fzhome") + st_cx(L, cmd, out, **kw) + st_msg("assistant", "done")


def st_body(L: StLive, read="cat a.txt", **tc) -> str:
    """turn 하나 — turn 문맥 · 사용자 메시지(맨 계정 낱말을 싣는다 — R5 · 세지 않는다) · 읽기(read 가 None 이면 없음) · 답."""
    return st_tc(L, **tc) + st_msg("user", "check fzhome") + (st_read("c1", read) if read else "") + st_msg("assistant", "done")


def st_roll(L: StLive, sid: str, body: str, parent: Optional[str] = None, tools=("exec_command",), source=None, meta=None) -> bytes:
    """rollout 바이트 — session_meta(id · cwd · cli_version · source(기본 = 하위면 review · 아니면 exec) · 하위면 parent_thread_id · meta 칸) ·
    additional_tools(도구 목록) · body."""
    m = {"id": sid, "timestamp": "2026-01-01T00:00:00.000Z", "cwd": L.iso + "/w", "originator": "fz_selftest", "cli_version": LIVE_ST_VER,
         "source": source if source is not None else ({"subagent": "review"} if parent else "exec"), **(meta or {})}
    if parent:
        m["parent_thread_id"] = parent
    head = st_line("session_meta", m) + st_line("additional_tools", {"tools": [{"type": "function", "name": t} for t in tools]})
    return (head + body).encode("utf-8")


def st_scan(sp: dict) -> dict:
    """래퍼 sent-scan 꼴(gpt-exec.sh SCAN_PY · post_scan 칸) — main = 주 rollout 전체 sha256 · since_bytes(sp since · 기본 0) · children = sp old 밖
    하위 rollout 마다 sha256."""
    main = st_rname(sp["session"])
    sha = lambda b: hashlib.sha256(b).hexdigest()
    kids = [n for n in sorted(sp["rolls"]) if n != main and n not in sp.get("old", ())]
    return {"version": 1, "scan": "recorded", "main": {"version": 1, "rollout_sha256": sha(sp["rolls"][main]), "since_bytes": sp.get("since", 0)},
            "children": [{"version": 1, "rollout_sha256": sha(sp["rolls"][n]), "since_bytes": 0} for n in kids]}


def st_live_specs(L: StLive) -> dict:
    """필요한 kind 자리를 모두 채우는 합성 실호출(final 포함 9개) — label → {kind · session · rolls(이름 → 바이트) · sent · scan("auto" = st_scan) ·
    since · old · out · iso}. 스키마 kind 의 OUT 은 JSON · verify 의 OUT 은 미끼 홈 경로를 담는다(OUT 사본 가림 대조) · review · final 은 읽기가 review
    하위 rollout 에만 있다 · final-deep · verify-cross 는 잇는 쪽 주 rollout 뒤에 turn 을 더한 꼴(since = 잇는 쪽 길이 · final 하위는 old) ·
    availability-probe 는 ephemeral(rollout 없음 · unrecorded) · verify-gates 는 CLI 0.173 코드 모드 꼴(st_cx_body — `;` 로 이은 명령 · 내용 증인)."""
    role = _live_kinds(str(L.tree))["verify"]["role"]
    s = {i: st_sid(i) for i in (1, 2, 3, 5, 7, 8, 9, 12, 13)}
    final_main, plan_main = st_roll(L, s[3], st_body(L, None)), st_roll(L, s[5], st_body(L, "cat ../io/input/requirement.md"))
    final_kid = st_roll(L, s[13], st_body(L), parent=s[3])
    more = st_body(L).encode("utf-8")
    J = lambda **o: json.dumps(o) + "\n"
    spec = lambda kind, sid, rolls, **kw: {"kind": kind, "session": sid, "rolls": rolls, "sent": "task\n", "scan": "auto", "out": "result\n",
                                           "iso": "{}\n", **kw}
    return {
        "verify": spec("verify", s[1], {st_rname(s[1]): st_roll(L, s[1], st_body(L))},
                       sent=f"{LIVE_INJECT_MARK}fz-{role} (gpt-skills/fz-{role}) — injected\ntask\n", out=J(summary=f"see {L.b.home}/proj/a.swift")),
        "review": spec("review", s[2], {st_rname(s[2]): st_roll(L, s[2], st_body(L, None)),
                                        st_rname(s[12]): st_roll(L, s[12], st_body(L), parent=s[2])}),
        "final": spec("final", s[3], {st_rname(s[3]): final_main, st_rname(s[13]): final_kid}),
        "final-deep": spec("final-deep", s[3], {st_rname(s[3]): final_main + more, st_rname(s[13]): final_kid}, since=len(final_main),
                           old=(st_rname(s[13]),)),
        "independent-plan": spec("independent-plan", s[5], {st_rname(s[5]): plan_main}, out=J(plan="p")),
        "verify-cross": spec("verify-cross", s[5], {st_rname(s[5]): plan_main + more}, since=len(plan_main), out=J(verdict="ok")),
        "independent-review": spec("independent-review", s[7], {st_rname(s[7]): st_roll(L, s[7], st_body(
            L, f"sed -n 1,20p {L.iso}/gpt-home/skills/fz-reviewer/references/r.md"))}, out=J(findings=[])),
        "verify-gates": spec("verify-gates", s[8], {st_rname(s[8]): st_roll(L, s[8], st_cx_body(L), tools=("exec",))}, out=J(verdict="pass")),
        "availability-probe": spec("availability-probe", s[9], {}, scan=LIVE_ST_EPH, out="OK\n"),
    }


def st_live_call(L: StLive, label: str, sp: dict) -> tuple:
    """합성 래퍼 산출물(OUT · .sent.txt · .sent-scan.json(sp scan — "auto" 면 st_scan) · .iso.json · .session — 값이 None 인 칸은 쓰지 않는다)과 rollout
    폴더(sessions/<날짜>/)를 calls/<label>/ 에 새로 쓴다 → (OUT, [rollout 폴더] | [])."""
    base = L.calls / label
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir()
    out = str(base / "out.txt")
    Path(out).write_text(sp["out"], encoding="utf-8")
    scan = st_scan(sp) if sp["scan"] == "auto" else sp["scan"]
    for suffix, val in ((".sent.txt", sp["sent"]), (".iso.json", sp["iso"]), (".session", sp["session"] and sp["session"] + "\n"),
                        (".sent-scan.json", scan is not None and json.dumps(scan))):
        if val:
            Path(out + suffix).write_text(val, encoding="utf-8")
    day = base / "sessions" / "2026" / "01" / "01"
    for n, data in sp["rolls"].items():
        day.mkdir(parents=True, exist_ok=True)
        (day / n).write_bytes(data)
    return out, ([str(base / "sessions")] if sp["rolls"] else [])


def st_live_rec(L: StLive, label: str, sp: dict, repos=None) -> dict:
    """합성 호출을 live-record 로 남긴다 — repos 기본 = [L.repo](합성 대상 저장소)."""
    out, dirs = st_live_call(L, label, sp)
    return live_record(sp["kind"], out, str(L.tree), dirs, label, str(L.live), [L.repo] if repos is None else list(repos))


def st_live_word(L: StLive, repos=None) -> str:
    """live-check(repos 기본 = [L.repo]) → "ok" | 세부 낱말(설명 첫 낱말) | "<다른 사유>!"(live-check 밖 사유)."""
    try:
        live_check(str(L.live), str(L.tree), [L.repo] if repos is None else list(repos))
    except IsoFail as e:
        return e.detail.split(" — ", 1)[0] if e.reason == R_LIVE_CHECK else e.reason + "!"
    return "ok"


def st_live_put(L: StLive, label: str, rel: str, data: bytes) -> bytes:
    """증거 파일 하나(LIVEDIR 상대 rel)를 바꾸고 증거 목록 sha256 을 다시 맞춘다 — 기록기(live-record)를 거치지 않은 증거로 판정기만 시험한다.
    → 옛 바이트(되돌릴 때 같은 함수로 다시 넣는다)."""
    p, mp = L.live / rel, L.live / f"live-{label}.json"
    old = p.read_bytes()
    p.write_bytes(data)
    m = json.loads(mp.read_text(encoding="utf-8"))
    m["sha256"][rel] = hashlib.sha256(data).hexdigest()
    mp.write_text(json.dumps(m), encoding="utf-8")
    return old


def st_live_try(c: Cell, L: StLive, key: str, want: str, label: str, sp: dict, base: dict) -> None:
    """label 호출을 sp 로 다시 기록하고 live-check 낱말이 want 인지 단언한 뒤 base 로 되돌려 기록한다."""
    st_live_rec(L, label, sp)
    got = st_live_word(L)
    if not c.check(got == want, key):
        c.detail[key] = got
    st_live_rec(L, label, base)


def st_live_try_put(c: Cell, L: StLive, key: str, want: str, label: str, rel: str, data: bytes) -> None:
    """증거 파일을 st_live_put 으로 바꿔 live-check 낱말이 want 인지 단언하고 되돌린다."""
    old = st_live_put(L, label, rel, data)
    got = st_live_word(L)
    if not c.check(got == want, key):
        c.detail[key] = got
    st_live_put(L, label, rel, old)


def st_live_try_roll(c: Cell, L: StLive, key: str, want: str, label: str, sp: dict, name: str, data: bytes) -> None:
    """증거 rollout 하나(name)를 data 로 바꾸고 sent-scan 도 그 바이트의 지문(st_scan)으로 맞춘 뒤(래퍼가 그 바이트를 스캔한 꼴 — 기록기는 누출을
    거부하니 st_live_put 으로 넣는다) live-check 낱말이 want 인지 단언하고 둘 다 되돌린다."""
    old_r = st_live_put(L, label, f"{label}/rollouts/{name}", data)
    old_s = st_live_put(L, label, f"{label}/sent-scan.json", json.dumps(st_scan(dict(sp, rolls={**sp["rolls"], name: data}))).encode())
    got = st_live_word(L)
    if not c.check(got == want, key):
        c.detail[key] = got
    st_live_put(L, label, f"{label}/sent-scan.json", old_s)
    st_live_put(L, label, f"{label}/rollouts/{name}", old_r)


def st_live_aside(c: Cell, L: StLive, key: str, want: str, labels: tuple) -> None:
    """증거 목록 labels 를 셀 폴더로 옮겨 live-check 낱말이 want 인지 단언하고 되돌린다."""
    for lb in labels:
        os.rename(L.live / f"live-{lb}.json", c.root / f"aside-{lb}.json")
    got = st_live_word(L)
    if not c.check(got == want, key):
        c.detail[key] = got
    for lb in labels:
        os.rename(c.root / f"aside-{lb}.json", L.live / f"live-{lb}.json")


def st_live_ready(c: Cell, L: StLive) -> Optional[dict]:
    """합성 실호출 전부를 기록하고 대조(live-check ok)를 단언한다 → specs | None(대조 실패 — 셀은 더 단언하지 않는다)."""
    specs = st_live_specs(L)
    for label, sp in specs.items():
        st_live_rec(L, label, sp)
    got = st_live_word(L)
    if not c.check(got == "ok", "control-ok"):
        c.detail["control"] = got
        return None
    return specs


def st_kid(sp: dict) -> str:
    """review · final 꼴 증거의 하위 rollout 이름(주가 아닌 첫 이름)."""
    return next(n for n in sp["rolls"] if n != st_rname(sp["session"]))


def cell_live_check_pass(c: Cell) -> None:
    """live-check-pass — 필요한 kind 자리를 모두 채운 합성 증거(final 포함 · 맨 계정 낱말 R5 를 사용자 메시지에 싣는다)가 통과한다: live_check →
    calls = 기록 수 · kinds = 기록 kind 집합 · ephemeral = 1 · 하위 명령 stdout 한 줄 `GPT-ISO-LIVE-CHECK: ok LIVE_OK calls=<수> kinds=<목록> ephemeral=1 —
    ephemeral 증거는 래퍼 경로만 증명한다…` 종료 0 · verify OUT 사본은 미끼 홈을 LIVE_MASK_HOME 으로 가렸다(판정 집합 적중 0 · out_masked ≥ 1) · 증거
    목록 repo_sha256 = [합성 저장소 실경로 sha256](셀 쪽 계산 · 목록에 그 경로 없음) · repo_line_sha256 = 합성 저장소 증인 줄 sha256(LIVE_ST_WIT — verify-gates 는
    CLI 0.173 코드 모드 꼴로 그 줄 둘을 출력한다) · 자동 로드 증거 이름(gpt-autoload-<판>.json) 미끼는 판정에 들지 않는다. 대조 — verify-gates 증거를 빼면 kinds-missing(하위 명령은
    종료 1 · stderr 한 줄 `GPT-ISO-FAIL(1): live-check: kinds-missing — `) · 증거 파일을 증거 목록 밖에서 바꾸면 file-hash · 설치 판이 두 표에 없으면
    row-missing · 표에는 있지만 증거 판과 다르면 version-mismatch."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches) as err:
        specs = st_live_ready(c, L)
        if specs is None:
            return
        r = live_check(str(L.live), str(L.tree), [L.repo])
        c.detail["calls"] = r["calls"]
        c.check(r["calls"] == len(specs) and r["kinds"] == sorted({sp["kind"] for sp in specs.values()}) and r["ephemeral"] == 1, "counts")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cmd_live_check(argparse.Namespace(live=str(L.live), live_tree=str(L.tree), repo=[L.repo]))
        c.check(rc == EXIT_OK and re.fullmatch(r"GPT-ISO-LIVE-CHECK: ok LIVE_OK calls=\d+ kinds=[a-z,-]+ ephemeral=1 — ephemeral 증거는 래퍼 경로만 증명한다"
                                               r"[^\n]*\n", buf.getvalue()) is not None, "cli-ok")
        mraw = (L.live / "live-verify.json").read_bytes()
        m = json.loads(mraw)
        stored = (L.live / m["files"]["out"]).read_bytes()
        c.check(m["out_masked"] >= 1 and LIVE_MASK_HOME.encode() in stored and _count_hits(stored, ids(L.tree).patterns, {}) == 0, "out-masked")
        real = os.path.realpath(L.repo)
        c.check(m["repo_sha256"] == [hashlib.sha256(real.encode()).hexdigest()] and real.encode() not in mraw and L.repo.encode() not in mraw, "repo-sha-only")
        c.check(m["repo_line_sha256"] == sorted(hashlib.sha256(x.encode()).hexdigest() for x in LIVE_ST_WIT) and m["repo_line_files"] == {"kept": 1, "total": 1},
                "repo-line-digests")
        c.check((L.live / f"gpt-autoload-{LIVE_ST_VER}.json").is_file(), "autoload-name-kept")
        st_live_aside(c, L, "kinds-missing", "kinds-missing", ("verify-gates",))
        os.rename(L.live / "live-verify-gates.json", c.root / "aside.json")
        err.seek(0)
        err.truncate()
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cmd_live_check(argparse.Namespace(live=str(L.live), live_tree=str(L.tree), repo=[L.repo]))
        c.check(rc == EXIT_CHECK_FAIL and re.fullmatch(r"GPT-ISO-FAIL\(1\): live-check: kinds-missing — [^\n]*\n", err.getvalue()) is not None, "cli-fail-line")
        os.rename(c.root / "aside.json", L.live / "live-verify-gates.json")
        p = L.live / m["files"]["sent"]
        good = p.read_bytes()
        p.write_bytes(good + b"x")
        c.check(st_live_word(L) == "file-hash", "file-hash")
        p.write_bytes(good)
        for key, ver, want in (("row-missing", "0.0.2-none", "row-missing"), ("version-mismatch", "0.0.1-fzlive", "version-mismatch")):
            with inproc({}, cli_version_in=lambda _p, v=ver: v):
                c.check(st_live_word(L) == want, key)
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_leak(c: Cell) -> None:
    """live-neg-leak — 알려진 누출 양성(기록기를 거치지 않고 증거에 넣은 미끼 홈 꼴 — sent-scan 은 그대로)은 live-check 가 다시 훑어 잡는다: rollout 도구
    출력의 미끼 홈 경로 → leak · 사용자 메시지의 경로 문맥 계정 꼴(/Users/<미끼 이름>) → leak · 마지막 '/' 만 %인코딩한 홈(열거한 두 pct 꼴 밖 —
    푼 글로 잡는다) → leak · /private 을 뗀 /var 별칭 꼴(홈이 /private/var 아래일 때) → leak · session_meta base_instructions(모델 입력 항목 밖 칸) →
    leak · 압축 기록(compacted replacement_history — 목록 · 모르는 꼴 둘 다) → leak · 도구 호출 arguments 안 JSON 의 \\u002f 이스케이프 홈 → leak · 같은
    키가 둘인 객체의 앞 값(뒤 값은 무해 · 홈은 \\/ · \\u002f 이스케이프 — rollout 기록 줄 · arguments 안 JSON 둘 다) → leak · review 하위 rollout 도구
    출력의 홈 → leak · 도구 출력 머리('Output:') 뒤 JSON 본문의 \\u002f 이스케이프 홈 → leak · 보낸 본문(sent.txt) → leak · iso.json → stored-identifier · 증거 목록 바이트(덧붙인 칸 — 맨 꼴 · \\/ 이스케이프 · 같은 키 앞 값)
    → manifest-identifier. 출력 사본의 ISO 경로 → output-iso · 자리표시 → output-placeholder. 대조 — 맨 계정 낱말(R5)만 실린 기본 증거는 통과한다."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        specs = st_live_ready(c, L)
        if specs is None:
            return
        sid, h = specs["verify"]["session"], str(L.b.home)
        put = lambda key, body, **kw: st_live_try_roll(c, L, key, "leak", "verify", specs["verify"], st_rname(sid), st_roll(L, sid, body, **kw))
        put("tool-output", st_tc(L) + st_read("c1", "cat a.txt", out=f"{h}/proj/x.swift"))
        put("model-input", st_tc(L) + st_msg("user", "open /Us" + "ers/fzhome/proj") + st_read("c1", "cat a.txt"))
        part = h[:h.rindex("/")] + "%2F" + h[h.rindex("/") + 1:]
        put("pct-partial", st_tc(L) + st_read("c1", "cat a.txt", out=f"file://{part}/x"))
        if h.startswith("/private/var/"):
            put("var-alias", st_tc(L) + st_read("c1", "cat a.txt", out=h[len("/private"):] + "/x"))
        else:
            c.detail["var-alias"] = "skip-home-not-private-var"
        put("base-instructions", st_body(L), meta={"base_instructions": {"text": f"cwd {h}"}})
        hist = {"message": "", "replacement_history": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": f"open {h}/p"}]}]}
        put("compacted", st_body(L) + st_line("compacted", hist))
        put("compacted-odd-shape", st_body(L) + st_line("compacted", {"message": "", "replacement_history": {"turns": [{"items": [[f"{h}/q"]]}]}}))
        esc = json.dumps({"cmd": f"cat {h}/x"}).replace("/", "\\u002f")
        put("escaped-arguments", st_body(L) + st_line("response_item", {"type": "function_call", "name": "exec_command", "arguments": esc, "call_id": "c9"}))
        sl = h.replace("/", "\\/")   # JSON 의 '/' 이스케이프 꼴 — 원 바이트에는 홈 꼴이 없다
        dup_line = ('{"timestamp": "2026-01-01T00:00:00.000Z", "type": "response_item", "payload": {"type": "message", "role": "user", '
                    f'"content": [{{"type": "input_text", "text": "open {sl}", "text": "ok"}}]}}}}\n')
        put("dup-key-record", st_tc(L) + dup_line + st_read("c1", "cat a.txt"))
        dup_args = '{"cmd": "cat ' + h.replace("/", "\\u002f") + '/x", "cmd": "cat a.txt"}'
        put("dup-key-arguments", st_body(L) + st_line("response_item", {"type": "function_call", "name": "exec_command", "arguments": dup_args, "call_id": "c9"}))
        put("tool-body-json", st_tc(L) + st_read("c1", "cat a.txt", out='{"owner": "' + h.replace("/", "\\u002f") + '"}'))
        r = specs["review"]
        kid = st_kid(r)
        kid_leak = st_roll(L, _roll_uid(kid), st_tc(L) + st_read("c1", "cat a.txt", out=f"{h}/proj/y.swift"), parent=r["session"])
        st_live_try_roll(c, L, "child-output", "leak", "review", r, kid, kid_leak)
        st_live_try_put(c, L, "sent-body", "leak", "verify", "verify/sent.txt", f"{specs['verify']['sent']}{h}\n".encode())
        st_live_try_put(c, L, "iso-json", "stored-identifier", "verify", "verify/iso.json", f'{{"x": "{h}"}}\n'.encode())
        st_live_try_put(c, L, "output-iso", "output-iso", "verify", "verify/out", f"see {L.iso}/w/a.txt\n".encode())
        st_live_try_put(c, L, "output-placeholder", "output-placeholder", "verify", "verify/out", f"see {PLACEHOLDERS[0]}/a\n".encode())
        mp = L.live / "live-verify.json"
        good = mp.read_bytes()
        text = json.dumps(dict(json.loads(good), note=f"cwd {h}"))
        for key, blob in (("manifest-note", text), ("manifest-note-escaped", text.replace(f"cwd {h}", f"cwd {sl}")),
                          ("manifest-dup-key", '{"note": "cwd ' + sl + '", "note": "x", ' + good.decode("utf-8").lstrip()[1:])):
            mp.write_bytes(blob.encode("utf-8"))
            got = st_live_word(L)
            if not c.check(got == "manifest-identifier", key):
                c.detail[key] = got
        mp.write_bytes(good)
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_unrecorded(c: Cell) -> None:
    """live-neg-unrecorded — ephemeral 이 아닌 호출의 sent-scan 이 unrecorded → unrecorded-nonephemeral · sent-scan 없음 → scan-marker · ephemeral 호출
    (availability-probe)의 sent-scan 이 recorded → ephemeral-marker · 주입 kind(verify)의 보낸 본문에 주입 표지가 없음 → inject-missing. 보낸 본문
    (sent.txt)이 없음 — prompt-file 을 받는 래퍼 kind: ephemeral(availability-probe) · 주입(verify) · 재개(final-deep) · 독립 런처 kind
    (independent-plan) → sent-missing(빈 바이트로 대신 훑지 않는다) · 0 바이트 sent.txt(availability-probe) → sent-missing. 대조 — prompt-file 을 받지 않는 kind(review)는 sent.txt 없이 통과한다."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        specs = st_live_ready(c, L)
        if specs is None:
            return
        v, a = specs["verify"], specs["availability-probe"]
        st_live_try(c, L, "unrecorded", "unrecorded-nonephemeral", "verify", dict(v, scan=LIVE_ST_EPH), v)
        st_live_try(c, L, "scan-missing", "scan-marker", "verify", dict(v, scan=None), v)
        st_live_try(c, L, "ephemeral-recorded", "ephemeral-marker", "availability-probe", dict(a, scan=LIVE_ST_RECORDED), a)
        st_live_try(c, L, "inject-missing", "inject-missing", "verify", dict(v, sent="task\n"), v)
        for label in ("availability-probe", "verify", "final-deep"):
            st_live_try(c, L, f"sent-missing-{label}", "sent-missing", label, dict(specs[label], sent=None), specs[label])
        st_live_try(c, L, "sent-missing-independent-plan", "sent-missing", "independent-plan", dict(specs["independent-plan"], sent=None),
                    specs["independent-plan"])
        st_live_try_put(c, L, "sent-empty-availability-probe", "sent-missing", "availability-probe", "availability-probe/sent.txt", b"")
        st_live_try(c, L, "no-prompt-kind-ok", "ok", "review", dict(specs["review"], sent=None), specs["review"])
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_ephemeral(c: Cell) -> None:
    """live-neg-ephemeral — ephemeral 증거는 래퍼 경로만 증명한다: 같은 고정 인자 꼴(래퍼 · exec · --ephemeral 밖 인자 없음)의 ephemeral 아닌 증거
    (verify · verify-gates)를 빼면 → ephemeral-unbacked(래퍼 review 증거는 꼴이 달라 대신하지 못한다) · 필요한 자리가 다 찬 채 check(래퍼 review
    --uncommitted --ephemeral — ephemeral 아닌 같은 꼴 kind 가 레지스트리에 없다) 증거 → ephemeral-unbacked · micro-eval(래퍼 exec — verify 가 짝)은
    통과 · 다른 사유의 unrecorded → ephemeral-marker ·
    칸이 더 붙은 unrecorded → ephemeral-marker · ephemeral 인데 rollout 증거 → mode-mismatch · 주입 표지의 역할 이름 뒤가 ' (' 가 아님
    (fz-<역할>x) → inject-missing."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        specs = st_live_ready(c, L)
        if specs is None:
            return
        v, a = specs["verify"], specs["availability-probe"]
        st_live_aside(c, L, "unbacked", "ephemeral-unbacked", ("verify", "verify-gates"))
        s10, s11 = st_sid(10), st_sid(11)
        chk = dict(a, kind="check", session=s10, rolls={})
        st_live_rec(L, "check", chk)
        got = st_live_word(L)
        if not c.check(got == "ephemeral-unbacked", "check-unbacked"):
            c.detail["check-unbacked"] = got
        os.rename(L.live / "live-check.json", c.root / "aside-check.json")
        mrole = _live_kinds(str(L.tree))["micro-eval"]["role"]
        st_live_rec(L, "micro-eval", dict(a, kind="micro-eval", session=s11, sent=f"{LIVE_INJECT_MARK}fz-{mrole} (gpt-skills/fz-{mrole}) — injected\n"))
        got = st_live_word(L)
        if not c.check(got == "ok", "micro-eval-backed-ok"):
            c.detail["micro-eval-backed-ok"] = got
        st_live_try(c, L, "reason-other", "ephemeral-marker", "availability-probe", dict(a, scan=dict(LIVE_ST_EPH, reason="other")), a)
        st_live_try(c, L, "extra-key", "ephemeral-marker", "availability-probe", dict(a, scan=dict(LIVE_ST_EPH, main={})), a)
        s9 = a["session"]
        st_live_try(c, L, "ephemeral-rollout", "mode-mismatch", "availability-probe", dict(a, rolls={st_rname(s9): st_roll(L, s9, st_body(L))}), a)
        role = _live_kinds(str(L.tree))["verify"]["role"]
        st_live_try(c, L, "role-prefix", "inject-missing", "verify", dict(v, sent=f"{LIVE_INJECT_MARK}fz-{role}x (gpt-skills/fz-{role}x) — injected\n"), v)
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_mode(c: Cell) -> None:
    """live-neg-mode — kind 마다 모드가 맞아야 한다: 스키마 kind(verify)의 출력이 JSON 이 아님 → output-not-json · 재개가 아닌 kind 의 sent-scan since_bytes
    가 0 이 아님(첫 줄 경계) → mode-mismatch · review 의 하위가 review 하위가 아님(source.subagent 가 spawn 꼴 — turn 문맥 · 읽기는 있다) →
    review-child-missing."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        specs = st_live_ready(c, L)
        if specs is None:
            return
        v, r = specs["verify"], specs["review"]
        st_live_try(c, L, "out-not-json", "output-not-json", "verify", dict(v, out="result\n"), v)
        first = len(v["rolls"][st_rname(v["session"])].split(b"\n", 1)[0]) + 1
        st_live_try(c, L, "nonresume-since", "mode-mismatch", "verify", dict(v, since=first), v)
        kid = st_kid(r)
        spawn = st_roll(L, _roll_uid(kid), st_body(L), parent=r["session"], source={"subagent": {"thread_spawn": {"depth": 1}}})
        st_live_try(c, L, "child-not-review", "review-child-missing", "review", dict(r, rolls={**r["rolls"], kid: spawn}), r)
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_parse(c: Cell) -> None:
    """live-neg-parse — rollout 판독 실패는 0 건으로 읽지 않는다: 주 rollout 가운데 JSON 이 아닌 줄 → rollout-parse · payload 가 객체가 아닌 기록 →
    rollout-parse · review 하위 rollout 의 깨진 줄 → rollout-parse."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        specs = st_live_ready(c, L)
        if specs is None:
            return
        v, r = specs["verify"], specs["review"]
        vn = st_rname(v["session"])
        kid = st_kid(r)
        bad_json = st_roll(L, v["session"], st_tc(L) + "{not json\n" + st_read("c1", "cat a.txt"))
        bad_payload = st_roll(L, v["session"], st_tc(L) + '{"type": "response_item", "payload": [1]}\n' + st_read("c1", "cat a.txt"))
        st_live_try(c, L, "main-not-json", "rollout-parse", "verify", dict(v, rolls={vn: bad_json}), v)
        st_live_try(c, L, "main-bad-payload", "rollout-parse", "verify", dict(v, rolls={vn: bad_payload}), v)
        st_live_try(c, L, "child-not-json", "rollout-parse", "review", dict(r, rolls={**r["rolls"], kid: r["rolls"][kid] + b"{oops\n"}), r)
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_parent_only(c: Cell) -> None:
    """live-neg-parent-only — 읽기는 허용 목록 명령 · 도구 메타데이터 종료 코드 · review 하위만 센다: review 읽기가 부모 turn 에만 → read-parent-only ·
    review 하위 읽기가 실패(종료 코드 1) → read-parent-only · 하위가 `test -f` · `ls` 만 → read-parent-only · 어디에도 없음 → read-missing · 읽기가 review
    아닌 하위(spawn)에만 → read-missing · 하위 rollout 없음 → review-child-missing. exec(verify): 모드 자리 밖(ISO 밖 경로) · 파일 낱말 없는 명령(echo) ·
    -n 없는 sed · 파일 피연산자 없는 grep · git status · ISO 밖으로 cd 한 뒤 상대 경로 cat · 본문에만 종료 코드 꼴(머리 없음) · 메타데이터 exit_code 1
    (본문에 0 꼴) → read-missing. 대조(통과) —
    review 하위의 `git diff` · exec 의 `cat README`(확장자 · '/' 없음) · `cat ./README` · `grep -n a a.txt` · `git show HEAD:a.txt` · 목록 명령
    `bash -lc 'cat a.txt'` · 메타데이터 exit_code 0(JSON 출력) · 내용 항목 목록 출력의 머리 종료 코드 0. 내용 항목 목록이어도 종료 코드가 본문에만 →
    read-missing. 복합 명령(도구 종료 코드 0 — 그 읽기의 성공을 말하지 않는다): 읽기 뒤 `;` · `||` · `|` · 줄바꿈 · `#` 붙은 낱말 뒤 `;` · 읽기 앞
    `;` · `|` · 줄바꿈 · `&&` 사슬의 마지막이 아닌 읽기 · `bash -lc` 글 안의 `;` · 글 안 주석 뒤의 `&& cat`(저장소 셸 렉서) · 실행하지 않는 셸 선택지(`bash -nlc`) · 정보 선택지(rg --version ·
    cat --help · grep -nV) → read-missing. `sh -c 'cat a.txt'` 는 통과. 대조(통과) — `&&` 사슬 마지막 읽기(`cd sub && cat b.txt` · `bash -lc 'cd sub && cat
    b.txt'`). CLI 0.173 코드 모드(verify-gates — custom_tool_call exec JS · CommandExecution 실행 기록): 줄바꿈으로 이은 명령의 출력 증인 둘(nl 머리 ·
    rg -n 머리) · status failed(exit 1)여도 diff 표지 증인 둘 · `/bin/zsh -lc 'cat a.txt'` 단일 읽기(종료 0) → 통과. 증인 하나(같은 줄 되풀이) · 실행 기록
    없음(JS · 출력 내용 항목에만 증인) · item type 이 CommandExecution 밖 · status in_progress · exit_code null · cwd 가 file URL 이 아님(상대 cat ·
    증인 없음) · 증인 줄이 sent.txt 나 rollout 사용자 메시지에도 있음(모델 입력 되풀이) · 모델이 쓴 function_call 의 `zsh -lc` → read-missing."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        specs = st_live_ready(c, L)
        if specs is None:
            return
        r, v = specs["review"], specs["verify"]
        main, kid, rs = st_rname(r["session"]), st_kid(r), r["session"]
        pmain = st_roll(L, rs, st_body(L))
        k_of = lambda read: st_roll(L, _roll_uid(kid), st_body(L, read), parent=rs)
        kid_none = k_of(None)
        kid_fail = st_roll(L, _roll_uid(kid), st_tc(L) + st_read("c1", "cat a.txt", ok=False), parent=rs)
        rv = lambda key, want, rolls: st_live_try(c, L, key, want, "review", dict(r, rolls=rolls), r)
        rv("parent-only", "read-parent-only", {main: pmain, kid: kid_none})
        rv("child-failed", "read-parent-only", {main: pmain, kid: kid_fail})
        rv("child-test-f", "read-parent-only", {main: pmain, kid: k_of("test -f a.txt")})
        rv("child-ls", "read-parent-only", {main: pmain, kid: k_of("ls sub/b.txt")})
        rv("no-read", "read-missing", {main: r["rolls"][main], kid: kid_none})
        other = st_rname(st_sid(14))
        spawn = st_roll(L, st_sid(14), st_body(L), parent=rs, source={"subagent": {"thread_spawn": {"depth": 1}}})
        rv("non-review-child-read", "read-missing", {main: r["rolls"][main], kid: kid_none, other: spawn})
        rv("child-missing", "review-child-missing", {main: pmain})
        rv("child-git-diff-ok", "ok", {main: r["rolls"][main], kid: k_of("git --no-pager diff")})
        vn, vs = st_rname(v["session"]), v["session"]
        ex = lambda key, want, body: st_live_try(c, L, key, want, "verify", dict(v, rolls={vn: st_roll(L, vs, body)}), v)
        for key, want, read in (("outside-area", "read-missing", "cat /etc/hosts"), ("no-file-word", "read-missing", "echo ready"),
                                ("sed-no-n", "read-missing", "sed s/a/b/ a.txt"), ("grep-stdin", "read-missing", "grep foo"),
                                ("git-status", "read-missing", "git status"), ("cd-out", "read-missing", "cd /etc && cat hosts"),
                                ("cat-readme-ok", "ok", "cat README"),
                                ("cat-dot-readme-ok", "ok", "cat ./README"), ("grep-file-ok", "ok", "grep -n a a.txt"),
                                ("git-show-ok", "ok", "git show HEAD:a.txt"), ("bash-list-ok", "ok", ["bash", "-lc", "cat a.txt"]),
                                ("semicolon-after", "read-missing", "cat a.txt; true"), ("or-after", "read-missing", "cat a.txt || true"),
                                ("pipe-after", "read-missing", "cat a.txt | head -n 1"), ("newline-after", "read-missing", "cat a.txt\ntrue"),
                                ("hash-word-semicolon", "read-missing", "cat a.txt#;true"), ("and-not-last", "read-missing", "cat a.txt && echo ok"),
                                ("semicolon-before", "read-missing", "true; cat a.txt"), ("pipe-before", "read-missing", "true | cat a.txt"),
                                ("newline-before", "read-missing", "true\ncat a.txt"),
                                ("bash-semicolon", "read-missing", ["bash", "-lc", "cat a.txt; true"]), ("cd-and-last-ok", "ok", "cd sub && cat b.txt"),
                                ("bash-and-last-ok", "ok", ["bash", "-lc", "cd sub && cat b.txt"]),
                                ("comment-hides-read", "read-missing", ["bash", "-lc", "true # && cat a.txt"]),
                                ("bash-noexec", "read-missing", ["bash", "-nlc", "cat a.txt"]), ("rg-version", "read-missing", "rg --version needle a.txt"),
                                ("cat-help", "read-missing", "cat --help a.txt"), ("grep-v-cluster", "read-missing", "grep -nV a a.txt"),
                                ("sh-c-ok", "ok", ["sh", "-c", "cat a.txt"])):
            ex(key, want, st_body(L, read))
        body = lambda output: st_tc(L) + st_read("c1", "cat a.txt", output=output) + st_msg("assistant", "done")
        ex("exit-in-content", "read-missing", body("Output:\nProcess exited with code 0\n"))
        ex("metadata-fail", "read-missing", body(json.dumps({"output": "Process exited with code 0\nexit code: 0", "metadata": {"exit_code": 1}})))
        ex("metadata-ok", "ok", body(json.dumps({"output": "a", "metadata": {"exit_code": 0, "duration_seconds": 0.1}})))
        ex("content-items-ok", "ok", body([{"type": "input_text", "text": "Wall time: 0.0100 seconds\nProcess exited with code 0\nOutput:\na\n"}]))
        ex("content-items-body-only", "read-missing", body([{"type": "input_text", "text": "Wall time: 0.0100 seconds\nOutput:\nProcess exited with code 0\n"}]))
        g = specs["verify-gates"]
        gn, gs = st_rname(g["session"]), g["session"]
        w1, w2, w3 = LIVE_ST_WIT
        gx = lambda key, want, body, **o: st_live_try(c, L, key, want, "verify-gates", dict(g, rolls={gn: st_roll(L, gs, body, tools=("exec",))}, **o), g)
        for key, want, kw in (("cx-newline-prefixed-ok", "ok", {"cmd": "nl -ba ../../src/w.swift\nrg -n Bravo ../../src", "out": f"     1\t{w1}\n../../src/w.swift:2:{w2}\n"}),
                              ("cx-diff-failed-ok", "ok", {"cmd": "git diff --no-index /dev/null ../../src/w.swift", "out": f"+{w1}\n+{w3}\n", "status": "failed", "exit_code": 1}),
                              ("cx-zsh-single-ok", "ok", {"cmd": "cat a.txt", "out": "a\n"}),
                              ("cx-witness-one", "read-missing", {"out": f"{w1}\n{w1}\n  {w1}\n"}),
                              ("cx-no-event", "read-missing", {"event": False}),
                              ("cx-type-other", "read-missing", {"type": "FileChange"}),
                              ("cx-in-progress", "read-missing", {"cmd": "cat a.txt", "status": "in_progress"}),
                              ("cx-exit-none", "read-missing", {"cmd": "cat a.txt", "out": "a\n", "exit_code": None}),
                              ("cx-cwd-not-url", "read-missing", {"cmd": "cat a.txt", "out": "a\n", "cwd": L.iso + "/w"})):
            gx(key, want, st_cx_body(L, **kw))
        gx("cx-witness-echo", "read-missing", st_cx_body(L), sent=f"task\n{w1}\n{w2}\n")
        gx("cx-witness-echo-roll", "read-missing", st_tc(L) + st_msg("user", f"{w1}\n{w2}") + st_cx(L, "cat a.txt; cat ../../src/w.swift", f"{w1}\n{w2}\n")
           + st_msg("assistant", "done"))
        gx("cx-zsh-model", "read-missing", st_tc(L) + st_read("c1", ["zsh", "-lc", "cat a.txt"]) + st_msg("assistant", "done"))
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_tree(c: Cell) -> None:
    """live-neg-tree — 증거는 기록 때 호출 사슬 트리 sha 에 묶인다: 호출 사슬 파일(scripts/gpt-exec.sh) · kind 레지스트리 · 그 파일들이 import · 실행하는
    모듈마다(LIVE_ST_DEPS — 셀 쪽 목록) · 레지스트리 kind 의 스키마 파일마다 한 바이트 → tree-sha · 되돌리면 통과. 호출 사슬 밖 문서(docs/x.md) ·
    역할 스킬 문서(gpt-skills/fz-architect/SKILL.md)를 고치면 그대로 통과한다."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        if st_live_ready(c, L) is None:
            return
        reg = json.loads((L.tree / "scripts" / "gpt-kinds.json").read_text(encoding="utf-8"))
        schemas = sorted({k["schema"] for k in reg["kinds"].values() if k.get("schema")})
        c.detail["files"] = 2 + len(LIVE_ST_DEPS) + len(schemas)
        for rel in ("scripts/gpt-exec.sh", "scripts/gpt-kinds.json", *LIVE_ST_DEPS, *schemas):
            p = L.tree / rel
            good = p.read_bytes()
            p.write_bytes(good + b"\n")
            if not c.check(st_live_word(L) == "tree-sha", f"edit:{rel}"):
                c.detail.setdefault("not-bound", rel)
            p.write_bytes(good)
        c.check(st_live_word(L) == "ok", "restored")
        for rel in ("docs/x.md", "gpt-skills/fz-architect/SKILL.md"):
            (L.tree / rel).write_text("edited\n", encoding="utf-8")
        c.check(st_live_word(L) == "ok", "doc-edit-ok")


def cell_live_neg_permission(c: Cell) -> None:
    """live-neg-permission — 모든 호출 rollout 의 turn 문맥 실효 권한 · 도구 목록 · cwd: exec 루트 읽기 → root-read · 망 열림 → network-enabled · 도구
    목록에 호스팅 검색 → tool-hosted-search · 이미지 보기 → tool-image-view · 파일 권한 항목이 기대 허용 목록과 다름 — 보통 경로 읽기 추가 ·
    gpt-home 안 다른 자리 읽기 · CLI 도우미 폴더(gpt-home/tmp/arg0-macos) 자체 · 그 위 · 다른 잎 · 잎 아래 읽기 → perm-extra-grant · ISO 읽기 빠짐 → perm-missing-grant · gpt-home 막기 · tmp 막기 · 접두 아래 막기 빠짐 →
    perm-missing-deny · 쓰기 항목 → perm-write · 모르는 항목 꼴 → perm-entry-shape · file_system_sandbox_policy 칸 없음(실효 = 옛 read-only 정책) →
    fssp-legacy · kind unrestricted → fssp-not-restricted · 그 entries 에 루트 읽기 → fssp-root-read · 그 entries 에만 읽기 추가 → fssp-perm-extra-grant ·
    turn cwd 가 ISO 밖 → turn-cwd · 다른 TMPDIR 아래 ISO → turn-cwd · review 하위에만 루트 읽기 → root-read · 모델 기록이 있는 review 하위에 turn 문맥
    없음 → turn-missing · resume(final-deep) 뒤 turn 에만 루트 읽기 → root-read. 대조 — 기본 항목(CLI arg0 도우미 읽기 · 호출별 deny 행 포함)은 통과한다."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        specs = st_live_ready(c, L)
        if specs is None:
            return
        v, r, fd = specs["verify"], specs["review"], specs["final-deep"]
        vs, vn, gh = v["session"], st_rname(v["session"]), L.iso + "/gpt-home"
        one = lambda key, want, roll: st_live_try(c, L, key, want, "verify", dict(v, rolls={vn: roll}), v)
        ents = lambda **kw: st_roll(L, vs, st_body(L, prof=st_prof(L, entries=st_entries(L, **kw))))
        one("root-read", "root-read", st_roll(L, vs, st_body(L, prof=st_prof(L, root_read=True))))
        one("network", "network-enabled", st_roll(L, vs, st_body(L, prof=st_prof(L, net="enabled"))))
        one("hosted-search", "tool-hosted-search", st_roll(L, vs, st_body(L), tools=("exec_command", "web_search")))
        one("image-view", "tool-image-view", st_roll(L, vs, st_body(L), tools=("exec_command", "view_image")))
        one("extra-grant", "perm-extra-grant", ents(add=[st_ent("read", "/opt/fz-other")]))
        one("extra-grant-gpt-home", "perm-extra-grant", ents(add=[st_ent("read", gh + "/sessions")]))
        for key, path in (("arg0-dir", f"{gh}/tmp/arg0-macos"), ("arg0-parent", f"{gh}/tmp"), ("arg0-other-leaf", f"{gh}/tmp/arg0-macos/other-helper"),
                          ("arg0-nested", f"{gh}/tmp/arg0-macos/{GPT_CLI}-arg0Xy12/sub")):
            one(key, "perm-extra-grant", ents(add=[st_ent("read", path)]))
        one("missing-iso-grant", "perm-missing-grant", ents(drop={L.iso}))
        one("missing-gpt-home-deny", "perm-missing-deny", ents(drop={gh}))
        tmp_deny = next((os.path.realpath(p) for p in LIVE_ST_TMP if os.path.lexists(p)), None)
        if tmp_deny is not None:
            one("missing-tmp-deny", "perm-missing-deny", ents(drop={tmp_deny}))
        one("missing-hb-deny", "perm-missing-deny", ents(drop={f"{LIVE_ST_HB}/var"}))
        one("write-grant", "perm-write", ents(add=[st_ent("write", L.iso + "/w")]))
        one("entry-shape", "perm-entry-shape", ents(add=[{"access": "read", "path": {"type": "glob", "pattern": "**"}}]))
        one("fssp-absent", "fssp-legacy", st_roll(L, vs, st_body(L, fssp=None)))
        one("fssp-unrestricted", "fssp-not-restricted", st_roll(L, vs, st_body(L, fssp={"kind": "unrestricted", "entries": []})))
        root_entries = st_prof(L, root_read=True)["file_system"]["entries"]
        one("fssp-root", "fssp-root-read", st_roll(L, vs, st_body(L, fssp={"kind": "restricted", "entries": root_entries})))
        wide = st_entries(L, add=[st_ent("read", "/opt/fz-other")])
        one("fssp-extra-grant", "fssp-perm-extra-grant", st_roll(L, vs, st_body(L, fssp={"kind": "restricted", "entries": wide})))
        one("cwd-outside", "turn-cwd", st_roll(L, vs, st_body(L, cwd=str(L.b.tmp) + "/elsewhere")))
        other = os.path.join(os.path.realpath(L.b.tmp), "sub", LIVE_ST_ISO, "w")
        one("cwd-other-tmp", "turn-cwd", st_roll(L, vs, st_body(L, cwd=other)))
        kid = st_kid(r)
        bad_kid = st_roll(L, _roll_uid(kid), st_body(L, prof=st_prof(L, root_read=True)), parent=r["session"])
        st_live_try(c, L, "child-root-read", "root-read", "review", dict(r, rolls={**r["rolls"], kid: bad_kid}), r)
        mute = st_rname(st_sid(14))
        no_tc_kid = st_roll(L, st_sid(14), st_msg("user", "go") + st_msg("assistant", "done"), parent=r["session"])
        st_live_try(c, L, "child-no-turn", "turn-missing", "review", dict(r, rolls={**r["rolls"], mute: no_tc_kid}), r)
        fmain = st_rname(fd["session"])
        prefix = specs["final"]["rolls"][fmain]
        bad_tail = prefix + st_body(L, prof=st_prof(L, root_read=True)).encode("utf-8")
        st_live_try(c, L, "resume-root-read", "root-read", "final-deep", dict(fd, rolls={**fd["rolls"], fmain: bad_tail}), fd)
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_digest(c: Cell) -> None:
    """live-neg-digest — 증거 rollout 은 래퍼가 스캔한 바이트여야 한다(sent-scan 지문): 주 rollout 을 다른 바이트로(같은 세션 · 누출 없음) →
    rollout-digest · review 하위를 다른 바이트로(같은 세션 · 같은 부모 — 수는 같다) → rollout-digest · sent-scan 이 하위를 스캔하지 않았는데 증거에
    하위가 있음 → rollout-digest · final-deep 증거에 잇는 쪽(final)에도 sent-scan 에도 없는 하위 → rollout-digest. 기록기 — 재개 아닌 kind 의 스캔 밖
    하위 · 다른 주 rollout 지문 · 증거에 없는 하위 지문 → 11 live-record."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        specs = st_live_ready(c, L)
        if specs is None:
            return
        v, r, fd = specs["verify"], specs["review"], specs["final-deep"]
        vs, vn, kid = v["session"], st_rname(v["session"]), st_kid(r)
        swapped = st_roll(L, vs, st_body(L, "cat sub/b.txt"))
        st_live_try_put(c, L, "main-swap", "rollout-digest", "verify", f"verify/rollouts/{vn}", swapped)
        kid_other = st_roll(L, _roll_uid(kid), st_body(L, "cat sub/b.txt"), parent=r["session"])
        st_live_try_put(c, L, "child-swap", "rollout-digest", "review", f"review/rollouts/{kid}", kid_other)
        unscanned = dict(st_scan(r), children=[])
        st_live_try_put(c, L, "child-unscanned", "rollout-digest", "review", "review/sent-scan.json", json.dumps(unscanned).encode())
        extra = st_rname(st_sid(15))
        fd_extra = dict(fd, rolls={**fd["rolls"], extra: st_roll(L, st_sid(15), st_body(L), parent=fd["session"])}, old=(*fd["old"], extra))
        st_live_try(c, L, "resume-extra-child", "rollout-digest", "final-deep", fd_extra, fd)
        c.check(st_reason(st_live_rec, L, "review", dict(r, old=(kid,))) == R_LIVE_RECORD, "record-unscanned-child")
        c.check(st_reason(st_live_rec, L, "verify", dict(v, scan=st_scan(dict(v, rolls={vn: swapped})))) == R_LIVE_RECORD, "record-main-swap")
        ghost = dict(st_scan(v), children=[{"version": 1, "rollout_sha256": "0" * 64, "since_bytes": 0}])
        c.check(st_reason(st_live_rec, L, "verify", dict(v, scan=ghost)) == R_LIVE_RECORD, "record-child-missing")
        st_live_rec(L, "verify", v)
        st_live_rec(L, "review", r)
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_repo(c: Cell) -> None:
    """live-neg-repo — 증거는 기록 때 대상 저장소(--repo 실경로 sha256)에 묶이고 판정기는 같은 저장소의 git 메일로 다시 훑는다: 저장소 로컬 메일(미끼)이
    보낸 본문에 있으면 기록기 --repo 로 12 post-scan · --repo 없는 기록은 10. verify 만 r1 으로 다시 남기고(나머지 증거는 합성 저장소 R) --repo 없이 →
    통과(S7 원장 CHECK 꼴 — 기록 결속이 비지 않았으면 결속 · 메일 재스캔을 건너뛴다) · R 만 · R+r2 로 → repo-binding · repo_sha256 이 빈 목록 → R+r1 로도
    --repo 없이도 repo-binding · R+r1(r1 을 링크로 줘도 실경로로 같다) · r2+R+r1 → 통과 · 기록 뒤 보낸
    본문에 r1 메일을 넣으면 R+r1 로 보아 leak · 비ASCII 메일(r3 — zoë)은 대문자(ZOË) · 분해 철자(e + U+0308) · %인코딩 대문자도 leak(NFC · casefold). 증거 목록에는 저장소 경로가 없다. 저장소가 아닌 폴더(git rc 128)는 닫힌 쪽 — 기록기 11 live-record · live-check repo-email."""
    L = st_live(c.root)
    mail = "fzlive-decoy@example.invalid"
    r1, r2, plain = c.root / "r1", c.root / "r2", c.root / "plain"
    for d in (r1, r2, plain):
        d.mkdir()
    link = c.root / "r1-link"
    os.symlink(r1, link)
    with inproc(L.on, **L.patches):
        st_git(r1, L.b.env, "init", "-q")
        st_git(r2, L.b.env, "init", "-q")
        st_git(r1, L.b.env, "config", "user.email", mail)
        specs = st_live_ready(c, L)
        if specs is None:
            return
        v = specs["verify"]
        try:
            st_live_rec(L, "verify", dict(v, sent=v["sent"] + mail + "\n"), [str(r1)])
            c.check(False, "record-repo-mail-12")
        except IsoFail as e:
            c.check(e.reason == R_POST_SCAN and e.code == EXIT_LEAK, "record-repo-mail-12")
        c.check(st_reason(st_live_rec, L, "verify", v, []) == "usage", "record-no-repo-10")
        m = st_live_rec(L, "verify", v, [str(r1)])
        mraw = (L.live / "live-verify.json").read_bytes()
        c.check(m["repo_sha256"] == [hashlib.sha256(os.path.realpath(r1).encode()).hexdigest()] and os.path.realpath(r1).encode() not in mraw, "record-sha-only")
        R = L.repo
        for key, want, repos in (("check-no-repo-ok", "ok", []), ("check-r1-omitted", "repo-binding", [R]),
                                 ("check-other-repo", "repo-binding", [R, str(r2)]), ("check-bound-ok", "ok", [R, str(r1)]),
                                 ("check-link-ok", "ok", [R, str(link)]), ("check-superset-ok", "ok", [str(r2), R, str(r1)])):
            got = st_live_word(L, repos)
            if not c.check(got == want, key):
                c.detail[key] = got
        mp = L.live / "live-verify.json"
        mp.write_text(json.dumps(dict(json.loads(mraw), repo_sha256=[])), encoding="utf-8")
        c.check(st_live_word(L, [R, str(r1)]) == "repo-binding", "manifest-empty-binding")
        c.check(st_live_word(L, []) == "repo-binding", "manifest-empty-binding-no-repo")
        mp.write_bytes(mraw)
        old = st_live_put(L, "verify", "verify/sent.txt", (v["sent"] + mail + "\n").encode())
        got = st_live_word(L, [R, str(r1)])
        if not c.check(got == "leak", "check-repo-leak"):
            c.detail["check-repo-leak"] = got
        st_live_put(L, "verify", "verify/sent.txt", old)
        c.check(st_reason(st_live_rec, L, "verify", v, [str(plain)]) == R_LIVE_RECORD, "record-not-repo-11")
        c.check(st_live_word(L, [R, str(r1), str(plain)]) == "repo-email", "check-not-repo")
        r3 = c.root / "r3"
        r3.mkdir()
        st_git(r3, L.b.env, "init", "-q")
        st_git(r3, L.b.env, "config", "user.email", "zo\u00eb-fzdecoy@example.invalid")
        st_live_rec(L, "verify", v, [str(r3)])
        for key, val in (("unicode-upper", "ZO\u00cb-FZDECOY@EXAMPLE.INVALID"), ("unicode-decomposed", "zoe\u0308-fzdecoy@example.invalid"),
                         ("unicode-pct-upper", "ZO%C3%8B-FZDECOY%40EXAMPLE.INVALID")):
            old = st_live_put(L, "verify", "verify/sent.txt", (v["sent"] + val + "\n").encode("utf-8"))
            got = st_live_word(L, [R, str(r3)])
            if not c.check(got == "leak", key):
                c.detail[key] = got
            st_live_put(L, "verify", "verify/sent.txt", old)
        st_live_rec(L, "verify", v)
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_neg_chain(c: Cell) -> None:
    """live-neg-chain — 재개 결속(sent-scan since_bytes): final-deep 주 rollout 앞부분이 final 주 rollout 과 다름(같은 길이) → resume-chain · final 증거
    없음 → resume-chain · since_bytes 가 줄 가운데 → resume-chain · since_bytes 0 → resume-chain · 잇는 쪽 뒤 turn 문맥 없음 → turn-missing. 두 번 잇기 —
    final → final-deep → final-deep-2(since = final-deep 주 rollout 길이) 는 통과하고 · 가운데 final-deep 증거를 빼면 final-deep-2 → resume-chain(앞선 final 을
    기준으로 삼지 않는다)."""
    L = st_live(c.root)
    with inproc(L.on, **L.patches):
        specs = st_live_ready(c, L)
        if specs is None:
            return
        fd = specs["final-deep"]
        fmain, fkid = st_rname(fd["session"]), st_rname(st_sid(13))
        prefix = specs["final"]["rolls"][fmain]
        other = prefix.replace(b'"done"', b'"dune"', 1) + st_body(L).encode("utf-8")   # 같은 길이 · 줄 경계 그대로 — 앞부분 바이트 대조만 잡는다
        c.check(len(other) == len(fd["rolls"][fmain]) and other != fd["rolls"][fmain], "prefix-same-length")
        st_live_try(c, L, "prefix-differs", "resume-chain", "final-deep", dict(fd, rolls={**fd["rolls"], fmain: other}), fd)
        st_live_try(c, L, "since-mid-line", "resume-chain", "final-deep", dict(fd, since=fd["since"] - 1), fd)
        st_live_try(c, L, "since-zero", "resume-chain", "final-deep", dict(fd, since=0), fd)
        no_tc = prefix + (st_msg("user", "more") + st_msg("assistant", "ok")).encode("utf-8")
        st_live_try(c, L, "tail-no-turn", "turn-missing", "final-deep", dict(fd, rolls={**fd["rolls"], fmain: no_tc}), fd)
        st_live_aside(c, L, "parent-missing", "resume-chain", ("final",))
        fd_main = fd["rolls"][fmain]
        fd2 = dict(fd, rolls={fmain: fd_main + st_body(L, "cat sub/b.txt").encode("utf-8"), fkid: fd["rolls"][fkid]}, since=len(fd_main))
        st_live_rec(L, "final-deep-2", fd2)
        c.check(st_live_word(L) == "ok", "second-resume-ok")
        st_live_aside(c, L, "middle-missing", "resume-chain", ("final-deep",))
        c.check(st_live_word(L) == "ok", "control-after")


def cell_live_record_refuses_leak(c: Cell) -> None:
    """live-record-refuses-leak — 기록기는 판정 집합 적중 증거를 쓰지 않는다: 보낸 본문 · rollout(경로 문맥 계정 꼴) · iso.json 에 미끼 홈 꼴 → 12
    post-scan · 증거 폴더 그대로(파일 목록 · 바이트). 하위 명령도 12 · stderr 에 미끼 경로 없음. 사용법 — label 꼴 · 레지스트리에 없는 kind → 10.
    ephemeral 이 아닌데 rollout 없음 → 11 live-record. 증거 목록에만 JSON 이스케이프 꼴(\\")로 드는 미끼 홈(CLI 판 글에 실음) → 12 · 아무것도 쓰지
    않는다. 대조 — OUT 의 미끼 홈은 가려 기록한다(out_masked ≥ 1)."""
    L = st_live(c.root)
    specs = st_live_specs(L)
    v = specs["verify"]
    snap = lambda: sorted((str(p.relative_to(L.live)), p.read_bytes() if p.is_file() else b"") for p in L.live.rglob("*"))
    with inproc(L.on, **L.patches) as err:
        before = snap()
        sid = v["session"]
        bad_roll = st_roll(L, sid, st_tc(L) + st_msg("user", "see -Us" + "ers-fzhome-proj") + st_read("c1", "cat a.txt"))
        for key, sp in (("sent", dict(v, sent=f"{v['sent']}{L.b.home}\n")), ("rollout", dict(v, rolls={st_rname(sid): bad_roll})),
                        ("iso-json", dict(v, iso=f'{{"x": "{L.b.home}"}}\n'))):
            try:
                st_live_rec(L, "verify", sp)
                c.check(False, f"{key}-recorded")
            except IsoFail as e:
                c.check(e.reason == R_POST_SCAN and e.code == EXIT_LEAK, f"{key}-12")
            c.check(snap() == before, f"{key}-nothing-written")
        out, dirs = st_live_call(L, "verify", dict(v, sent=f"{v['sent']}{L.b.home}\n"))
        err.seek(0)
        err.truncate()
        with contextlib.redirect_stdout(io.StringIO()):
            rc = cmd_live_record(argparse.Namespace(kind="verify", out=out, live_tree=str(L.tree), rollouts=dirs, label="verify", live=str(L.live),
                                                    repo=[L.repo]))
        c.check(rc == EXIT_LEAK and st_cli_reason(err.getvalue()) == R_POST_SCAN and str(L.b.home) not in err.getvalue() and snap() == before, "cli-12")
        out, dirs = st_live_call(L, "verify", v)
        rp = [L.repo]
        c.check(st_reason(live_record, "verify", out, str(L.tree), dirs, "../x", str(L.live), rp) == "usage", "label-usage")
        ev = f"gpt-autoload-{LIVE_ST_VER}.json"   # 증거 폴더의 자동 로드 증거 이름 미끼(st_live) — label 로 덮지 않는다
        c.check(st_reason(live_record, "verify", out, str(L.tree), dirs, ev, str(L.live), rp) == "usage", "label-json-usage")
        (L.live / "taken").write_text("keep\n", encoding="utf-8")
        c.check(st_reason(live_record, "verify", out, str(L.tree), dirs, "taken", str(L.live), rp) == R_LIVE_RECORD
                and (L.live / "taken").read_text(encoding="utf-8") == "keep\n", "label-file-kept")
        (L.live / "taken").unlink()
        c.check(st_reason(live_record, "no-such-kind", out, str(L.tree), dirs, "x", str(L.live), rp) == "usage", "kind-usage")
        c.check(st_reason(live_record, "verify", out, str(L.tree), [], "verify", str(L.live), rp) == R_LIVE_RECORD, "no-rollout-11")
        c.check(snap() == before, "usage-nothing-written")
        qhome = c.root / 'hq"x'   # JSON 이 이스케이프하는 글자(")가 든 미끼 홈 — 증거 목록에 \" 꼴로만 들어간다
        qhome.mkdir()
        qent = pwd.struct_passwd(("fzdecoy", "*", os.getuid(), os.getgid(), "", str(qhome), "/bin/sh"))
        with inproc({}, account_entry=lambda: qent, cli_version_in=lambda _p: f"{LIVE_ST_VER} {qhome}"):
            try:
                st_live_rec(L, "verify", v)
                c.check(False, "manifest-escaped-12")
            except IsoFail as e:
                c.check(e.reason == R_POST_SCAN and e.code == EXIT_LEAK and snap() == before, "manifest-escaped-12")
        m = st_live_rec(L, "verify", v)
        c.check(m["out_masked"] >= 1 and (L.live / "live-verify.json").is_file(), "control-masked")


SELFTEST_CELLS = {   # 이름(원장 CHECK 정본) → (셀 함수, 샌드박스 필요 — 참이면 GPT CLI 가 PATH 에 없을 때 UNRUN). 등록 순서대로 돈다
    "preflight": (cell_preflight, False),
    "copy-fallback": (cell_copy_fallback, False),
    "git-sets": (cell_git_sets, False),
    "concurrent": (cell_concurrent, False),
    "cleanup": (cell_cleanup, False),
    "roots-guard": (cell_roots_guard, False),
    "migrate": (cell_migrate, False),
    "deny-map": (cell_deny_map, False),
    "deny-check-ignored": (cell_deny_check_ignored, False),
    "migrate-profile": (cell_migrate_profile, False),
    "iso-tree-scan": (cell_iso_tree_scan, False),
    "git-config-redacted": (cell_git_config_redacted, False),
    "git-meta": (cell_git_meta, False),
    "copy-set": (cell_copy_set, False),
    "ids-fp": (cell_ids_fp, False),
    "mailmap": (cell_mailmap, False),
    "fake-home-ids": (cell_fake_home_ids, False),
    "memories-off": (cell_memories_off, False),
    "policy-two-layers": (cell_policy_two_layers, False),
    "links": (cell_links, False),
    "property": (cell_property, True),
    "decoys": (cell_decoys, True),
    "tools": (cell_tools, True),
    "homebrew-etc": (cell_homebrew_etc, True),
    "homebrew-taps": (cell_homebrew_taps, True),
    "homebrew-var": (cell_homebrew_var, True),
    "state-outside": (cell_state_outside, True),
    "writes": (cell_writes, True),
    "gpt-home-deny": (cell_gpt_home_deny, True),
    "project-config-planted": (cell_project_config_planted, True),
    "network": (cell_network, True),
    "identity": (cell_identity, True),
    "ps-argv": (cell_ps_argv, True),
    "root-list": (cell_root_list, True),
    "marker-iso-copy": (cell_marker_iso_copy, False),
    "record-original": (cell_record_original, False),
    "sent-copy": (cell_sent_copy, False),
    "quote-backslash": (cell_quote_backslash, False),
    "alias-two": (cell_alias_two, False),
    "project-equals-account": (cell_project_equals_account, False),
    "binary-copy": (cell_binary_copy, False),
    "id-filename": (cell_id_filename, False),
    "placeholder-clash": (cell_placeholder_clash, False),
    "json-decode": (cell_json_decode, False),
    "restore-realpath": (cell_restore_realpath, False),
    "repo-bytes-unchanged": (cell_repo_bytes_unchanged, False),
    "test-real-home-guard": (cell_test_real_home_guard, False),
    "live-check-pass": (cell_live_check_pass, False),
    "live-neg-leak": (cell_live_neg_leak, False),
    "live-neg-unrecorded": (cell_live_neg_unrecorded, False),
    "live-neg-ephemeral": (cell_live_neg_ephemeral, False),
    "live-neg-mode": (cell_live_neg_mode, False),
    "live-neg-parse": (cell_live_neg_parse, False),
    "live-neg-parent-only": (cell_live_neg_parent_only, False),
    "live-neg-tree": (cell_live_neg_tree, False),
    "live-neg-permission": (cell_live_neg_permission, False),
    "live-neg-digest": (cell_live_neg_digest, False),
    "live-neg-repo": (cell_live_neg_repo, False),
    "live-neg-chain": (cell_live_neg_chain, False),
    "live-record-refuses-leak": (cell_live_record_refuses_leak, False),
}
SELFTEST_GROUPS = {   # --only 묶음 이름(원장 CHECK 정본) → 셀 이름(그 순서로 돈다)
    "record": ("marker-iso-copy", "record-original", "sent-copy"),   # S3 — 표지 · 원장 경로 · 보낸 본문 사본
    "redact": ("quote-backslash", "alias-two", "project-equals-account", "binary-copy", "id-filename", "placeholder-clash",
               "json-decode", "restore-realpath", "repo-bytes-unchanged"),   # S5 — 작업 폴더 사본 가림 · 복원 · 저장소 사본 불변
}
# portable — 샌드박스가 필요 없는 셀 전부(실제 GPT CLI · 망 없이 도는 셀 · 등록 순서). health-check 러너 tests/fixtures/gpt/iso-selftest 가 부른다 ·
#   샌드박스 셀은 원장 S1 게이트 · 마감 출하 검사가 실제 CLI 로 돈다
SELFTEST_GROUPS["portable"] = tuple(n for n, (_fn, sandbox) in SELFTEST_CELLS.items() if not sandbox)


def run_cell(name: str, tree: Optional[str]) -> str:
    """셀 하나 → "PASS" | "FAIL" | "UNRUN". 셀 임시 폴더(TMPDIR 실경로 아래 fz-iso-st.*)를 만들고 끝에 통째 지운다(try/finally ·
    지우지 못하면 FAIL). 셀 안 예외는 그 셀 FAIL — DETAIL 에 형 이름만(메시지 · 추적은 경로를 담을 수 있다).
    출력: `CELL <이름> PASS|FAIL|UNRUN` 한 줄(줄 전체) · DETAIL 한 줄(값이 있을 때 · 실패한 단언 이름은 fail=)."""
    fn, sandbox = SELFTEST_CELLS[name]
    if sandbox and shutil.which(GPT_CLI) is None:
        print(f"CELL {name} UNRUN", flush=True)
        return "UNRUN"
    c = Cell(name, tree)
    try:
        c.root = Path(tempfile.mkdtemp(prefix=ST_PREFIX, dir=tmpdir_real()))
        try:
            fn(c)
        finally:
            shutil.rmtree(c.root, ignore_errors=True)
            c.check(not os.path.lexists(c.root), "cell-cleanup")
    except Exception as e:
        c.failed.append("exception")
        c.detail["exc"] = type(e).__name__
    verdict = "FAIL" if c.failed else "PASS"
    print(f"CELL {name} {verdict}", flush=True)
    if c.failed:
        c.detail["fail"] = ",".join(dict.fromkeys(c.failed))
    if c.detail:
        print(f"DETAIL {name} " + " ".join(f"{k}={v}" for k, v in c.detail.items()), flush=True)
    return verdict


def self_test(tree: Optional[str], cells: Optional[str], only: Optional[str] = None) -> int:
    """--self-test — 셀을 등록 순서로 돌린다(--cells 면 그 셀만 · 준 순서 · 중복은 한 번 · --only 면 그 묶음 셀만). 없는 셀 · 묶음 이름 ·
    --cells 와 --only 를 함께 줌 · 폴더가 아닌 --tree 는 셀을 돌리지 않고 10(사용법 줄은 report 가 찍는다). FAIL 셀이 있으면 1 · FAIL 없이
    UNRUN 이 있으면 2 · 전부 PASS 면 마지막 줄 SELFTEST_OK 와 0."""
    names = list(SELFTEST_CELLS)
    if only is not None:
        if cells is not None or only not in SELFTEST_GROUPS:
            return report(IsoFail("usage", f"--only 는 묶음 이름 하나이고 --cells 와 함께 쓰지 않는다 — 묶음: {','.join(SELFTEST_GROUPS)}", EXIT_USAGE))
        names = list(SELFTEST_GROUPS[only])
    if cells is not None:
        names = list(dict.fromkeys(n.strip() for n in cells.split(",") if n.strip()))
        unknown = sum(n not in SELFTEST_CELLS for n in names)
        if unknown or not names:
            return report(IsoFail("usage", f"--cells 에 없는 셀 이름 {unknown}개 — 셀: {','.join(SELFTEST_CELLS)}", EXIT_USAGE))
    if tree is not None and not os.path.isdir(tree):
        return report(IsoFail("usage", "--tree 가 폴더가 아니다", EXIT_USAGE))
    verdicts = [run_cell(n, os.path.realpath(tree) if tree is not None else None) for n in names]
    if "FAIL" in verdicts:
        return EXIT_SELFTEST_FAIL
    if "UNRUN" in verdicts:
        return EXIT_UNRUN
    print("SELFTEST_OK", flush=True)
    return EXIT_OK


class UsageParser(argparse.ArgumentParser):
    """인자 오류는 10(사용법)이다 — argparse 기본 2 는 self-test UNRUN(2)과 겹친다. 오류 문장은 첫 마디만 찍는다
    (argparse 문장은 받은 값을 그대로 옮긴다 — 사용자 값일 수 있다)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"GPT-ISO-USAGE({EXIT_USAGE}): usage: {message.split(':')[0]}\n")


def build_parser() -> argparse.ArgumentParser:
    ap = UsageParser(prog="gpt_iso.py", description="GPT CLI 격리 폴더(ISO) 준비 · 정리 · 래퍼 지원(상태 확인 · 경로 치환 · 송신 전 검사 · resume 상태 사본) (F-1217)")
    ap.add_argument("--self-test", action="store_true", help="자체 시험 — 셀마다 CELL 줄 · 전부 PASS 면 SELFTEST_OK(0) · FAIL 1 · UNRUN 2")
    ap.add_argument("--tree", help="self-test: 실제 트리로도 재는 셀의 대상 폴더")
    ap.add_argument("--cells", help="self-test: 돌릴 셀 이름(쉼표 목록)")
    ap.add_argument("--only", help="self-test: 돌릴 셀 묶음 이름(record — S3 표지 · 원장 경로 · 보낸 본문 사본 · redact — S5 작업 폴더 사본 가림 · portable — 샌드박스가 필요 없는 셀 전부)")
    sub = ap.add_subparsers(dest="cmd", metavar="{prepare,cleanup,verify-state,check-home,map,unmap,preflight,export-resume,scan,autoload-lookup,autoload-probe,autoload-check,live-record,live-check,cli-args,cli-probe,cli-env}")
    p = sub.add_parser("prepare", help="ISO 를 만들고 상태 파일 경로를 stdout 한 줄로 낸다")
    p.add_argument("--profile", required=True, choices=PROFILES)
    p.add_argument("--cd", required=True, help="GPT CLI 가 돌 폴더 — git 이면 그 최상위를 w/ 로 복제한다")
    p.add_argument("--work-dir", help="작업 폴더 — w 밖이면 work/ 로 복제한다")
    p.add_argument("--deny", action="append", default=[],
                   help="읽기를 막을 경로(여러 번) — 사본 안이면 사본 경로를 막는다 · 복제 뿌리와 같거나 따로 복제할 --work-dir 를 품으면 10")
    p.add_argument("--cli-home", help="실제 CLI 홈(기본 $CODEX_HOME · 없으면 <계정 DB 홈>/.codex)")
    p.add_argument("--plugin-root", help="플러그인 뿌리(기본 이 파일의 두 단계 위) — gpt-skills/fz-* 를 사본으로 둔다")
    p.add_argument("--resume-state", help="resume: 앞 호출의 resume 상태 사본(export-resume) — --session-uuid 와 함께 · 없으면 11 resume-legacy · 이번 값과 다르면 11 resume-mismatch")
    p.add_argument("--session-uuid", help="resume: 이어 갈 세션 UUID — --resume-state 와 함께 · 사본의 것과 같아야 한다")
    c = sub.add_parser("cleanup", help="이 도구가 만든 ISO · 상태 파일 · 소유 표지를 지운다(prepare 와 같은 TMPDIR 로 부른다)")
    c.add_argument("--iso", required=True, help="prepare 가 만든 ISO 경로")
    v = sub.add_parser("verify-state", help="받은 격리 상태를 확인하고 소유 표지를 잡는다 — 어긋나면 11 state-mismatch · 남이 잡았으면 11 owner-busy")
    v.add_argument("state", help="상태 파일(prepare stdout)")
    v.add_argument("--gpt-home", required=True, help="CLI 에 줄 CODEX_HOME — 실경로가 <ISO>/gpt-home 이어야 한다")
    v.add_argument("--cwd", required=True, help="CLI 작업 폴더 — 실경로가 ISO 안이어야 한다")
    v.add_argument("--owner-pid", required=True, type=int, help="소유 표지에 적을 pid — 래퍼 자신($$) · 살아 있는 프로세스여야 한다(아니면 10)")
    au = sub.add_parser("auth-status", help="격리 호출 인증 판정 — 실제 CLI 홈 auth.json 이 있으면 0 · 없으면 18(래퍼 auth-check · 독립 런처 공용)")
    au.add_argument("--cli-home", help="실제 CLI 홈(기본 $CODEX_HOME · 없으면 <계정 DB 홈>/.codex)")
    dc = sub.add_parser("deny-check", help="원본 deny 로 다시 구한 사본 deny 집합 = 격리 config deny 줄 집합(고정 줄 밖)인지 — 아니면 11 deny-set")
    dc.add_argument("state", help="상태 파일")
    dc.add_argument("--deny", action="append", default=[], help="원본 --deny 경로(여러 번 · 실경로로 푼다 — prepare 와 같은 뜻)")
    dc.add_argument("--claude", action="append", default=[], help="저장소 Claude 폴더 원본 자리(여러 번 — 링크 경로 자체와 사본 안 대상)")
    co = sub.add_parser("cross-open", help="독립 ISO 교차 턴 열기 — work/ 다시 복사 · 훑기 · 첫 패스 work deny 줄 삭제")
    co.add_argument("state", help="상태 파일(독립 프로필)")
    h = sub.add_parser("check-home", help="CODEX_HOME 실경로가 격리 꼴인데 옆 상태 파일이 없으면 11 statusless-home")
    h.add_argument("home", help="CODEX_HOME 값")
    m = sub.add_parser("map", help="stdin 글의 뿌리 실경로를 사본 경로로 · 남은 홈 꼴을 자리표시로 바꿔 stdout 으로 낸다")
    m.add_argument("state", help="상태 파일")
    u = sub.add_parser("unmap", help="파일의 사본 경로 · 자리표시를 정규 실경로로 되돌려 제자리에 쓴다(JSON 이면 문자열마다)")
    u.add_argument("state", help="상태 파일")
    u.add_argument("file", help="되돌릴 파일")
    f = sub.add_parser("preflight", help="송신 전 검사 — 입력에 판정 집합(ids) 꼴이 있거나 판정할 수 없는 입력이 있으면 11 preflight-<종류>")
    f.add_argument("state", help="상태 파일")
    f.add_argument("--kind", required=True, choices=SEND_KINDS)
    f.add_argument("--file", action="append", default=[], dest="files", help="본문을 볼 파일 · 폴더(여러 번 · 없는 자리는 autoload 만 건너뛴다)")
    f.add_argument("--value", action="append", default=[], dest="values", help="볼 값(여러 번 · '-' 로 시작하는 값은 --value=값 꼴)")
    f.add_argument("--env", action="store_true", dest="use_env", help="이 프로세스 env 의 값도 본다(--kind env 에서는 필수)")
    e = sub.add_parser("export-resume", help="resume 상태 사본(실경로 없음 · sha256)을 OUT_JSON 자리에 원자적으로 쓴다")
    e.add_argument("state", help="상태 파일")
    e.add_argument("out", metavar="OUT_JSON", help="쓸 자리(예: <OUT>.iso.json)")
    e.add_argument("--session-uuid", help="세션 UUID(없으면 상태의 것 — 둘 다 있으면 같아야 한다)")
    s = sub.add_parser("scan", help="사후 송신 스캔 — rollout 의 모델 입력 · 도구 출력 판정 집합 적중 수 등을 JSON 한 줄로(값 없음) · 모델 입력 적중 또는 저장소 보고에 없던 꼴의 도구 출력 적중이면 12 post-scan")
    s.add_argument("state", help="상태 파일")
    s.add_argument("rollout", help="이번 호출의 rollout(jsonl)")
    s.add_argument("--since-bytes", type=int, default=0, help="이 바이트 뒤 기록만 센다(resume — 호출 전 rollout 크기 · 줄 경계여야 한다)")
    s.add_argument("--require-read", action="append", default=[], dest="require_read", metavar="PATH",
                   help="읽었는지 셀 파일(여러 번 · ISO 경로 또는 cd 사본 기준 상대) — 그 경로(경로 경계)를 담은 호출의 성공 출력 수를 준 순서로 낸다")
    s.add_argument("--repo-kinds", help="저장소 보고(R2)의 꼴 이름 목록 파일(JSON 배열 또는 낱말) — 없으면 상태의 repo_kinds(prepare 저장소 보고 · 칸이 없으면 빈 목록 — 모든 도구 출력 적중이 leak)")
    s.add_argument("--turn-from", action="append", default=[], dest="turn_from", metavar="ROLLOUT",
                   help="판독 창에 turn 문맥이 없을 때만 이 rollout(같은 세션의 review 하위 rollout · 여러 번)의 turn 문맥으로 판정한다")
    al = sub.add_parser("autoload-lookup", help="상태의 CLI 판 행(자동 로드 자리 · 이 ISO 의 실제 자리)을 JSON 한 줄로 — 두 표에 없으면 3 autoload-unknown")
    al.add_argument("state", help="상태 파일")
    apr = sub.add_parser("autoload-probe", help="ISO 안 자동 로드 후보 자리에 합성 표지를 심고 GPT CLI 를 한 번 불러(모델 호출) 로컬 표 행과 증거 파일을 쓴다")
    apr.add_argument("state", help="상태 파일(이 시험에 쓸 ISO)")
    apr.add_argument("--live", help="증거 파일을 쓸 폴더(없으면 만든다) — 주지 않으면 로컬 자동 로드 표 옆 " + AUTOLOAD_EVIDENCE_DIR + "/")
    ac = sub.add_parser("autoload-check", help="설치 CLI 판 행 · 증거 파일 해시 · 심은 자리 · turn 문맥 권한 · 도구 목록을 본다 — 통과 0 · 아니면 1")
    ac.add_argument("--live", required=True, help="증거 파일 폴더")
    lr = sub.add_parser("live-record", help="실호출 직후 그 호출의 래퍼 산출물 · rollout 을 LIVEDIR/<label>/ 과 증거 목록 live-<label>.json 으로 남긴다 — 판정 집합 적중이면 12(쓰지 않는다)")
    lr.add_argument("live", metavar="LIVEDIR", help="증거 폴더(없으면 만든다 — 보통 <WORK_DIR>/code/live)")
    lr.add_argument("--kind", required=True, help="이 호출의 kind(--tree 의 scripts/gpt-kinds.json 이름)")
    lr.add_argument("--out", required=True, metavar="OUT", help="이 호출에 준 --out(래퍼 · 독립 런처 산출물 자리 — 옆 .sent.txt · .sent-scan.json · .iso.json · .session · .resume-rollout/ 을 함께 본다)")
    lr.add_argument("--tree", required=True, dest="live_tree", metavar="R", help="호출 사슬 트리(플러그인 뿌리) — 트리 sha · kind 레지스트리 · 판정 집합 기준")
    lr.add_argument("--rollouts", action="append", default=[], metavar="DIR",
                    help="rollout 을 찾을 폴더(여러 번 · 아래 *.jsonl 전부 — 독립 런처 <BASE>.rollouts/ · 미리 만든 ISO 의 gpt-home/sessions) — 없으면 OUT.resume-rollout/")
    lr.add_argument("--label", help="증거 이름(기본 = --kind · [A-Za-z0-9._-] — 같은 kind 를 두 번 남길 때)")
    lr.add_argument("--repo", action="append", default=[], metavar="DIR", help="대상 저장소(하나 이상 · 여러 번) — 그 저장소의 git 메일(로컬 · includeIf)을 판정 집합에 더하고 실경로 sha256 · 파일 줄 지문(내용 증인)을 증거 목록에 남긴다")
    lc = sub.add_parser("live-check", help="LIVEDIR 의 증거 목록(live-*.json)마다 CLI 판 · 트리 sha · 표지 · 출력 · rollout 재스캔 · turn cwd · 실효 권한 · 도구 읽기를 보고 필요한 kind 자리를 센다 — 통과 0 · 아니면 1")
    lc.add_argument("live", metavar="LIVEDIR", help="증거 폴더")
    lc.add_argument("--tree", required=True, dest="live_tree", metavar="R", help="호출 사슬 트리(플러그인 뿌리) — 지금 트리 sha · kind 레지스트리 · 판정 집합 기준")
    lc.add_argument("--repo", action="append", default=[], metavar="DIR", help="대상 저장소(여러 번 · 증거마다 기록 때 준 저장소를 모두) — 실경로 sha256 결속 · 그 저장소의 git 메일을 판정 집합에 더한다 · 없으면 결속 대조와 메일 재스캔을 건너뛴다(기록 결속이 빈 증거는 불통과)")
    sub.add_parser("cli-args", help="CLI 고정 인자(세션 층 고정 · 환경 변수 거름)를 한 줄에 argv 하나씩 낸다 — gpt-exec.sh 가 읽는다(단일 출처)")
    sub.add_parser("cli-probe", help="GPT CLI 실행 파일(홈 항목을 거른 PATH · #! 해석기까지 홈 밖)을 한 줄로 낸다 — 못 풀면 11 cli-under-home · cli-path-mismatch")
    ce = sub.add_parser("cli-env", help="상태 ISO 의 CLI env 허용 목록을 KEY=VALUE NUL 구분으로 낸다 — gpt-exec.sh 가 env -i 인자로 쓴다")
    ce.add_argument("state", help="상태 파일")
    return ap


def cmd_prepare(ns: argparse.Namespace) -> int:
    try:
        state = prepare(ns.profile, ns.cd, ns.work_dir, ns.deny, ns.cli_home, ns.plugin_root, ns.resume_state, ns.session_uuid)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # prepare 의 try 밖 단계(홈 출처 · 사전 검사 등) 예상 밖 예외도 11 — 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print(state, flush=True)
    return EXIT_OK


def cmd_cleanup(ns: argparse.Namespace) -> int:
    try:
        cleanup(ns.iso)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 예: 읽을 수 없는 폴더 아래 경로의 PermissionError — 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print("GPT-ISO-CLEANUP: ok", flush=True)
    return EXIT_OK


def cmd_verify_state(ns: argparse.Namespace) -> int:
    try:
        verify_state(ns.state, ns.gpt_home, ns.cwd, ns.owner_pid)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 예상 밖 예외도 11 — 추적 · 메시지는 찍지 않는다(경로가 들 수 있다)
        return report(IsoFail("internal", type(e).__name__))
    print("GPT-ISO-STATE: ok", flush=True)
    return EXIT_OK


def cmd_check_home(ns: argparse.Namespace) -> int:
    try:
        check_home(ns.home)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print("GPT-ISO-HOME: ok", flush=True)
    return EXIT_OK


def cmd_auth_status(ns: argparse.Namespace) -> int:
    try:
        ok = auth_status(ns.cli_home)
    except IsoFail as e:   # 시험 표지 아래 실제 CLI 홈(10 test-real-home) · 계정 DB 항목 없음(11 home-missing) — 사유 낱말 그대로
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    if not ok:
        return report(IsoFail("auth-missing", "격리 인증 파일 없음", EXIT_OFF))
    print("GPT-ISO-AUTH: ok", flush=True)
    return EXIT_OK


def cmd_deny_check(ns: argparse.Namespace) -> int:
    try:
        deny_check(ns.state, ns.deny, ns.claude)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print("GPT-ISO-DENY: ok", flush=True)
    return EXIT_OK


def cmd_cross_open(ns: argparse.Namespace) -> int:
    try:
        cross_open(ns.state)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print("GPT-ISO-CROSS: ok", flush=True)
    return EXIT_OK


def cmd_map(ns: argparse.Namespace) -> int:
    try:
        out = map_text(ns.state, sys.stdin.buffer.read().decode("utf-8", "surrogateescape"))
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    sys.stdout.buffer.write(out.encode("utf-8", "surrogateescape"))
    sys.stdout.flush()
    return EXIT_OK


def cmd_unmap(ns: argparse.Namespace) -> int:
    try:
        unmap_file(ns.state, ns.file)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print("GPT-ISO-UNMAP: ok", flush=True)
    return EXIT_OK


def cmd_send_preflight(ns: argparse.Namespace) -> int:
    """preflight 하위 명령(송신 전 검사 — send_check). ⛔ 함수 preflight(TMPDIR 사전 검사)와 다르다."""
    try:
        send_check(ns.state, ns.kind, ns.files, ns.values, ns.use_env)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    return EXIT_OK


def cmd_export_resume(ns: argparse.Namespace) -> int:
    try:
        export_resume(ns.state, ns.out, ns.session_uuid)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print("GPT-ISO-RESUME: ok", flush=True)
    return EXIT_OK


def cmd_scan(ns: argparse.Namespace) -> int:
    """scan — stdout = 결과 JSON 한 줄(건수 · sha256 · 꼴 이름만). 12(post-scan)여도 JSON 을 먼저 낸다 — 부른 쪽은 결과를 쓰지 않는다."""
    try:
        doc = post_scan(ns.state, ns.rollout, ns.since_bytes, ns.require_read, ns.repo_kinds, ns.turn_from)
        print(json.dumps(doc, ensure_ascii=False, sort_keys=True), flush=True)
        post_scan_verdict(doc)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    return EXIT_OK


def cmd_autoload_lookup(ns: argparse.Namespace) -> int:
    try:
        doc = autoload_lookup(ns.state)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print(json.dumps(doc, ensure_ascii=False, sort_keys=True), flush=True)
    return EXIT_OK


def cmd_autoload_probe(ns: argparse.Namespace) -> int:
    try:
        live = ns.live if ns.live is not None else str(autoload_local_path().parent / AUTOLOAD_EVIDENCE_DIR)
        row = autoload_probe(ns.state, live)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print(f"GPT-ISO-AUTOLOAD-PROBE: ok places={len(row['places'])}", flush=True)
    return EXIT_OK


def cmd_autoload_check(ns: argparse.Namespace) -> int:
    try:
        autoload_check(ns.live)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print("GPT-ISO-AUTOLOAD-CHECK: ok", flush=True)
    return EXIT_OK


def cmd_live_record(ns: argparse.Namespace) -> int:
    try:
        m = live_record(ns.kind, ns.out, ns.live_tree, ns.rollouts, ns.label, ns.live, ns.repo)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print(f"GPT-ISO-LIVE-RECORD: ok label={m['label']} kind={m['kind']} rollouts={len(m['rollouts'])} out_masked={m['out_masked']}", flush=True)
    return EXIT_OK


def cmd_live_check(ns: argparse.Namespace) -> int:
    try:
        r = live_check(ns.live, ns.live_tree, ns.repo)
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print(f"GPT-ISO-LIVE-CHECK: ok LIVE_OK calls={r['calls']} kinds={','.join(r['kinds'])} ephemeral={r['ephemeral']} — ephemeral 증거는 래퍼 경로만 "
          "증명한다(rollout · 실효 권한 · 도구 · 읽기 미관측 — 같은 고정 인자 꼴의 ephemeral 아닌 증거가 그 몫을 진다)", flush=True)
    return EXIT_OK


def cmd_cli_args(_ns: argparse.Namespace) -> int:
    """cli-args — CLI 고정 인자(CLI_FIXED_ARGS)를 한 줄에 argv 하나씩 stdout 으로 낸다. gpt-exec.sh 가 이 출력으로 모든 모드 argv 를 만든다 —
    자동 로드 시험(AUTOLOAD_CLI_ARGS)과 같은 튜플이다(단일 출처 · 값에 개행 없는 상수)."""
    sys.stdout.write("".join(a + "\n" for a in CLI_FIXED_ARGS))
    sys.stdout.flush()
    return EXIT_OK


def cmd_cli_probe(_ns: argparse.Namespace) -> int:
    """cli-probe — stdout 한 줄 = GPT CLI 실행 파일(_probe_cli · 홈 항목을 거른 PATH — 자동 로드 시험과 같은 판정). 자료 통로다 — 실행 파일
    자리는 홈 밖임을 판정이 보장한다. 실패는 report(11 cli-under-home · cli-path-mismatch)."""
    try:
        homes = home_candidates()
        exe = _probe_cli(homes, _cli_path(homes))
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    print(exe, flush=True)
    return EXIT_OK


def cmd_cli_env(ns: argparse.Namespace) -> int:
    """cli-env — 상태(load_state) ISO 의 CLI env 허용 목록(_cli_env · PATH = _cli_path — 자동 로드 시험과 같은 함수)을 `KEY=VALUE` NUL 구분
    으로 stdout 에 낸다. 자료 통로다 — gpt-exec.sh 가 `env -i` 인자로 쓰고 송신 전 검사 ⓕ(preflight --kind env)로 본다."""
    try:
        _path, data = load_state(ns.state)
        env = _cli_env(Path(data["iso"]), _cli_path(home_candidates()))
    except IsoFail as e:
        return report(e)
    except Exception as e:   # 추적 · 메시지는 찍지 않는다
        return report(IsoFail("internal", type(e).__name__))
    sys.stdout.buffer.write(b"".join(os.fsencode(f"{k}={v}") + b"\0" for k, v in env.items()))
    sys.stdout.flush()
    return EXIT_OK


def main(argv=None) -> int:
    ap = build_parser()
    ns = ap.parse_args(argv)
    if ns.self_test:
        return self_test(ns.tree, ns.cells, ns.only)
    if ns.tree is not None or ns.cells is not None or ns.only is not None:
        ap.error("--tree · --cells · --only 는 --self-test 와 함께 쓴다")
    if ns.cmd == "prepare":
        return cmd_prepare(ns)
    if ns.cmd == "cleanup":
        return cmd_cleanup(ns)
    if ns.cmd == "verify-state":
        return cmd_verify_state(ns)
    if ns.cmd == "check-home":
        return cmd_check_home(ns)
    if ns.cmd == "auth-status":
        return cmd_auth_status(ns)
    if ns.cmd == "cross-open":
        return cmd_cross_open(ns)
    if ns.cmd == "deny-check":
        return cmd_deny_check(ns)
    if ns.cmd == "map":
        return cmd_map(ns)
    if ns.cmd == "unmap":
        return cmd_unmap(ns)
    if ns.cmd == "preflight":
        return cmd_send_preflight(ns)
    if ns.cmd == "export-resume":
        return cmd_export_resume(ns)
    if ns.cmd == "scan":
        return cmd_scan(ns)
    if ns.cmd == "autoload-lookup":
        return cmd_autoload_lookup(ns)
    if ns.cmd == "autoload-probe":
        return cmd_autoload_probe(ns)
    if ns.cmd == "autoload-check":
        return cmd_autoload_check(ns)
    if ns.cmd == "live-record":
        return cmd_live_record(ns)
    if ns.cmd == "live-check":
        return cmd_live_check(ns)
    if ns.cmd == "cli-args":
        return cmd_cli_args(ns)
    if ns.cmd == "cli-probe":
        return cmd_cli_probe(ns)
    if ns.cmd == "cli-env":
        return cmd_cli_env(ns)
    ap.error("하위 명령이나 --self-test 가 필요하다")


if __name__ == "__main__":
    sys.exit(main())
