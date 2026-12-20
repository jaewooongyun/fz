# Changelog

### v0.67.0 (2026-12-20) — 줄이기 전에 잴 자를 둔다: 토큰 계측 · 바닥 감사 · 채택 기록, 줄이는 스위치는 기본 꺼짐 [MINOR]

A/B 원장이 토큰 · 캐시 · 비용을 재고, `floor_audit.py` 가 실렸는데 쓰지 않는 플러그인 · MCP 서버 · 스킬을 찾고, `adoption_record.py` 가 검증 층별 처분을 모은다. 단계 경계에서 다음 단계를 새 세션으로 넘기는 `FZ_STAGE_HANDOFF=fresh` 는 기본으로 꺼져 있고, 켜면 다음 명령을 인쇄한 뒤 멈춘다. 계획 모드 게이트는 저장소 밖 경로가 섞인 큰 범위를 full 추천으로 묻는다.

→ [릴리즈 노트](docs/releases/v0.67.0.md)

닫은 finding 없음.

### v0.66.1 (2026-12-16) — health-check 를 덜 자주, 덜 길게 돈다 [PATCH]

전체 health-check 는 하네스 자체를 시험하는 메타 러너 넷(러너 시간의 58%)을, 메타 러너까지 돈 마지막 전체 통과 이후 그 의존이 바뀌었을 때만 돈다. Step 경계 선택은 흔한 문서 이름(`SKILL.md` 등)을 폴더 · 변수 · 글롭 조각과 함께 적힌 경우에만 의존으로 세어, 스킬 문서 한 줄 변경에서 고르는 러너가 85개에서 38개로 줄었다. 출하 게이트는 커밋 · 누수 · findings 축을 health-check 앞에서 돌고, 출하 커밋의 버전 올림은 재사용 계획의 차이에서 뺀다.

→ [릴리즈 노트](docs/releases/v0.66.1.md)

닫은 finding 없음.

### v0.66.0 (2026-12-16) — 검증은 바뀐 곳만 다시 돌고, 리뷰 처분 · Step 산출물 · 인용을 검사기가 대조한다 [MINOR]

Step 경계 health-check 는 정적 검사를 그대로 두고 회귀 오라클만 그 Step 이 바꾼 파일로 고른 러너로 돈다. 게이트 원장은 같은 러너를 한 번만 돌리고 `--reverify` 는 같은 계약 · 같은 트리 지문 위 PASS 를 재사용한다. 간접 호출 사슬은 실제 호출만 세고 `--edge-diff` 가 옛 판과의 고리 차이를 낸다. 검사기가 리뷰 Lead 처분 표 · Step 산출물 · 검증 5 절을 대조하고, 읽지 않은 `경로:줄` 인용을 검출한다. 긴 빌드 · 테스트는 판정 줄 감시 실행기로 백그라운드가 기본이다. fz-guard 0.7.0 은 검사 뒤 이어 붙인 바깥 쓰기를 막고 지정 언어에서 벗어난 응답을 한 번 되돌린다.

→ [릴리즈 노트](docs/releases/v0.66.0.md)

닫은 finding 없음.

### v0.65.0 (2026-12-12) — 기록이 빠진 신호를 끝날 때 알리고, verify-gates 는 바뀐 게이트만 다시 싣고, 반영률은 근거 있는 미룸을 따로 센다 [MINOR]

종료 훅과 friction 후보가 대화록의 검사기 미측정 · GPT 지적 신호를 세어, 신호가 있는데 레지스트리 새 엔트리가 0 이면 알린다. 계수는 원본 사건의 명령 자리 플러그인 실행만 센다. verify-gates 는 검증 기록과 대조해 바뀐 게이트만 부분 원장으로 다시 싣고, 기록은 응답과 프롬프트가 한 GPT 호출의 짝일 때만 남긴다. 반영률은 레지스트리 근거가 있는 미룸을 따로 세어 `gate=deferred` 를 낸다. 출하 게이트는 긴 health-check 전에 수 초 선검사를 돌고 실패 출력을 로그로 남긴다. 기준선 기록은 원장별 잠금 안에서 병합하고, RTM reqId 의 중복 · null · 누락을 위반으로 낸다.

→ [릴리즈 노트](docs/releases/v0.65.0.md)

닫은 finding 없음.

### v0.64.0 (2026-12-11) — 출하 뒤 단계를 게이트가 직접 내고, 비공개 원천 교차 누수 축 · 기준선 꼴 대조 · 색인 밖 표지를 더한다 [MINOR]

출하 동기 검사는 통과 때 검사한 SHA 와 합격 조건을 단 출하 뒤 단계를 내고, Closes 대조를 push 전 0단계로 둔다. 누수 검사는 비공개 원천의 식별자가 공개 트리에 새로 들어오는지 교차 축으로 재고 출하 게이트가 그 축을 돈다. 기준선 탐침은 FAIL 게이트의 통과 줄 꼴을 캡처 값과 대조하고 `--only` 로 게이트 하나만 잴 수 있으며, 증거 슬롯 검사는 언어 서버 색인 밖 swift 파일 수에 표지를 요구한다. GPT 라운드 원장은 계획 보강을 따로 센다. fz-guard 0.6.4 는 compact 뒤 이 세션 index 의 Active Phase 스킬을 다시 읽게 한다.

→ [릴리즈 노트](docs/releases/v0.64.0.md)

닫은 finding 없음.

### v0.63.0 (2026-12-11) — 쌓여 있던 개선 항목을 한 번에 고친다: 피어 리뷰 병합 · 수집, GPT 재라운드 정문, 게이트 · health 선택, 종료 훅 원장 판정, fz-guard 경고 [MINOR]

피어 리뷰 병합기 · 검사기 · 렌더가 인용 귀속 · Lead 발견 id · 결함 수를 바로 읽고, 수집이 PR head 고정 트리를 만들며 게시 전 head 변경을 대조한다. GPT 정문은 재라운드의 앞 라운드 반영 확인 지시를 경고하고 사용자 허용 라운드를 기록으로 연다. health-check 는 스크립트만 바뀐 변경에서 부르는 러너만 고르고, 출하 동기 검사는 상한 초과를 먼저 알린다. 종료 훅은 다른 세션 확정 표지만 있는 원장을 후보에서 뺀다. fz-guard 0.6.3 은 P4 창 시점과 경고 여섯 가지를 더한다.

→ [릴리즈 노트](docs/releases/v0.63.0.md)

닫은 finding 없음.

### v0.62.1 (2026-12-10) — 종료 훅이 큰 세션의 원장 소유 판정을 덧붙은 바이트만 읽어 예산 안에 끝내고, fz-guard 훅 기동을 줄인다 [PATCH]

종료 훅의 소유 판정은 원장마다 같은 명령을 다시 토큰화했고 Stop 마다 transcript 를 처음부터 읽어, 큰 세션에서 예산을 다 쓰고 자기 원장을 판정하지 못한 채 끝났다. 원장과 무관한 계산은 쓰기 한 건마다 한 번만 하고, 8MiB 이상 transcript 는 앞 Stop 의 해석을 이어받아 덧붙은 바이트만 읽는다. fz-guard 0.6.2 는 훅을 런처로 불러 바이트코드 캐시를 쓴다. 측정 규칙에는 빈도 · 기간 주장에 묶은 시계와 기록 날짜 범위를 함께 적는 줄을 더했다. 출하 검사를 `FZ_HEALTH_FRESH=1` 로 새로 돌리면 health-check 의 통과 기록 셀이 실패하던 것도 고쳤다.

→ [릴리즈 노트](docs/releases/v0.62.1.md)

닫은 finding 없음.

### v0.62.0 (2026-12-10) — fz 가 자기 효과를 잴 기록을 남기고, 밀린 결정에 기한을 둔다 [MINOR]

리포트가 질문(유형 · 대기 · 첫 선택지 · 실행 귀속 · 정지 발동) · 일의 크기 · Lead 심볼 도구 대조 · 결과 신호를 낸다. 원장 판정은 `gate-events.jsonl` 에 사건을 덧붙이고, 실행 기록은 계획 크기와 리뷰 Gate 표를 받는다. 등록 실험에 결정 기한을, 기한 지난 후보에 기본 처분 제안을 두고, 릴리스 노트는 새 항목마다 유지 지표와 재검토일을 적는다. 저장 여부는 묻지 않고 기본 저장한다.

→ [릴리즈 노트](docs/releases/v0.62.0.md)

닫은 finding 없음.

### v0.61.0 (2026-12-10) — finding 레지스트리가 하네스 비용 · 빠진 자산 · 낡을 지침도 세고, 흩어진 판독을 한 모듈로 모은다 [MINOR]

finding 레지스트리가 class 세 값(drag · affordance · obsolescence)을 받고, 생성기 · 집계 · 기한 검사가 그 값을 다룬다. 하네스 비용 후보를 꺼내는 읽기 전용 `findings_candidates.py` 를 더했다. frontmatter · 코드 울타리 · 사람이 친 프롬프트 · journal 판독은 공용 `fz_readers.py` 한 곳으로 모았고, 손으로 짠 판독은 `lint_readers.py` 가 health-check 에서 막는다. A/B 계측기 지문이 바뀌고, 에이전트 `tools:` 는 키 줄에 적어야 계약 lint 를 통과한다.

→ [릴리즈 노트](docs/releases/v0.61.0.md)

닫은 finding 없음.

### v0.60.1 (2026-12-02) — 독립 발견 표 · 기준선 · 출하 게이트가 잘못 세거나 말없이 넘기던 자리를 고친다 [PATCH]

피어 리뷰의 독립 발견 표는 Curate 의 중복 판정(E5)으로 짝을 짓고, 근처 줄만 맞은 후보는 `근접만` 으로 따로 센다. 원장 기준선은 FAIL 행에 멈춘 명령과 출력 끝 줄을 적고, 출하 게이트는 커밋 · push 훅의 비공개 규칙 설정을 확인한다. fz-guard 0.6.1 은 하위 에이전트의 스킬 문서 읽기를 리뷰 턴으로 세지 않고 셸 함정 세 꼴을 더 경고한다.

→ [릴리즈 노트](docs/releases/v0.60.1.md)

닫은 finding 없음.

### v0.60.0 (2026-12-02) — 피어 리뷰의 두 모델이 서로 다른 관점과 다른 근거로 판정하고 있었다 [MINOR]

피어 리뷰의 GPT 첫 패스가 Claude 렌즈와 같은 요청 관점 · 목표 구조를 받고, 병합기가 근거를 base · head 트리와 근거 문서까지 다시 잰다. GPT 가 찾지 않은 카드는 GPT 가 다시 판정하고, PR 리뷰는 CI 신호를 싣는다. Reflection Rate 는 판정 칸으로 다시 세고, 측정 게이트는 첫 측정 전 검토를 요구한다.

→ [릴리즈 노트](docs/releases/v0.60.0.md)

닫은 finding 없음.

### v0.59.0 (2026-11-26) — 쌓인 finding 을 이 판에서 고쳐 내보내고, 남는 엔트리에는 조건 · 기한 · 소유자를 둔다 [MINOR]

위생 검사가 출구(조건 · 기한 · 소유자)가 없는 엔트리를 위반으로 세고, 기한 계산을 한 함수로 모았다. 기한 출구 처분 `expired` 와 새 엔트리의 출구 검사를 더했다. fz-compact 0.1.2 는 훅이 답하지 못한 세션에 더 줄 세우지 않는다. 쌓여 있던 관측은 검사기 · 가드 · 훅 · 문서에서 고쳤다 — fz-guard 0.6.0 은 PR 코멘트를 읽고 기록 없이 끝난 fz 턴을 (세션, PR) 마다 한 번 막는다.

→ [릴리즈 노트](docs/releases/v0.59.0.md)

닫은 finding 없음.

### v0.58.0 (2026-11-23) — 알던 셸 함정을 가드가 경고하고, 검사기가 수 · 인용 · 출하 대상을 확인한다 [MINOR]

fz-guard 가 검색 명령 뒤 `| head` · 빈 글롭 · `cd X &&` 를 경고한다(막지 않음). 계획 · 리뷰 검사와 출하 대조가 대조값 · 인용 줄 · 출하 커밋을 직접 잰다.

→ [릴리즈 노트](docs/releases/v0.58.0.md)

닫은 finding 없음.

### v0.57.0 (2026-11-22) — 누수 검사를 커밋 · 태그 · 릴리스 본문 · push 까지 넓히고, 쓰이지 않던 하네스를 걷었다 [MINOR]

누수 검사 규칙을 정본 모듈 하나(`scripts/leak_rules.py`)로 모았고, 커밋 훅 · 새 push 훅 · 출하 게이트 · 릴리스 본문 검사가 같은 규칙으로 커밋 신원 · 메시지 · 태그까지 본다. 가드 · 종료 게이트 · GPT 격리의 빈틈을 고치고, 불린 적 없는 기능을 걷고, 사전 승인을 조회 명령으로 좁혔다. 공개 저장소의 이력과 판 번호는 이 판에서 새로 시작한다(4.x → 0.57.0) — 마켓플레이스를 먼저 갱신한 뒤 플러그인을 갱신한다.

→ [릴리즈 노트](docs/releases/v0.57.0.md)

닫은 finding 없음 — 내부 추적 번호는 공개 문서에 적지 않는다.

### v4.56.0 (2026-11-12) — full 은 크고 복잡할 때만 묻고, 그 밖은 묻지 않고 light 로 간다 [MINOR]

### v4.55.0 (2026-11-11) — 다시 관측된 구멍을 도구로 닫고 남은 finding 을 다시 판정했다 [MINOR]

### v4.54.0 (2026-11-09) — 검사 장치의 오판을 고치고 쌓인 finding 을 모두 판정했다 [MINOR]

### v4.53.0 (2026-11-09) — 고친 finding 이 닫히지 않던 출구를 대조기로 막고 기계 강제 fz-guard 를 더했다 [MINOR]

### v4.52.0 (2026-11-07) — 식은 bg 세션을 모델 호출 없이 줄이는 fz-compact 를 더하고 비용 집계를 바로잡았다 [MINOR]

### v4.51.0 (2026-11-05) — 피어 리뷰가 코멘트할 것을 고르고, 근거 · 검사 등록 · 라우팅을 기계가 잰다 [MINOR]

### v4.50.0 (2026-11-02) — GPT 단계를 한 줄로 판정하고, 재검증 라운드에 상한을 두고, 쓰이지 않는 하네스를 걷었다 [MINOR]

### v4.49.0 (2026-11-01) — 차단 목록으로 지은 근사기는 리뷰마다 새 구멍이 났다 — Stop 훅 소유 판정을 허용 목록으로 바꾸고, 원장 · 레지스트리의 '모르면 통과' 를 닫는다 [MINOR]

### v4.48.0 (2026-10-19) — 무거운 경로 앞에서 light · full 을 묻고, Workflow 워커는 Lead 의 effort 로 돈다 [MINOR]

### v4.47.0 (2026-10-15) — 질문 틀을 바꿔 GPT 를 한 번 더 부르는 것은 같은 질문을 반복한 것과 같았다 — 반증 틀 리뷰를 뺐다 [MINOR]

### v4.46.0 (2026-10-13) — GPT 호출을 정문 하나로 모으고, 여러 각도로 부르는 실험을 잴 계기를 넣었다 [MINOR]

### v4.45.0 (2026-10-10) — 원장 · Stop 훅 · 계측기가 한데 뭉쳐 읽던 상태를 나눴다 [MINOR]

### v4.44.0 (2026-10-10) — 측정 실패를 0건 · 통과 · 불일치로 읽던 자리를 고쳤다 [MINOR]

### v4.43.0 (2026-10-07) — fz-plan 병합 콜은 도구를 빼야 입력만 접었고, GPT effort 는 config 에 닿지 않았다 — 놓친 계획 항목은 렌즈 질문을 더해도 잡히지 않았다 [MINOR]

### v4.42.0 (2026-10-01) — GPT 는 Lead 가 요약한 가설을 받아 검증했고, 리뷰는 확신 없는 후보를 발견 단계에서 지웠다 [MINOR]

### v4.41.0 (2026-09-27) — 원장은 미룸을 포기로만 적을 수 있었고, 확정 원장을 고치는 길은 자기 거부 문구에 막혀 있었다 [MINOR]

### v4.40.1 (2026-09-27) — 검증이 자기 정의를 되풀이하면 빈칸을 보지 못한다 [PATCH]

### v4.40.0 (2026-09-27) — 게이트는 초록이었고, 그 아래에서 아무것도 재지 않았다 [MINOR]

### v4.39.1 (2026-09-25) — 마지막 검증이 마지막 편집보다 앞섰다 [PATCH]

### v4.39.0 (2026-09-25) — 별칭은 새 모델을 따라갔고 단가표는 따라가지 않았다 [MINOR]

### v4.38.0 (2026-09-22) — 검사기는 있었고 부르는 곳이 없었다 [MINOR]

### v4.37.0 (2026-09-15) — 참조 탐색이 프로토콜 구현체를 놓치고 있었다 [MINOR]

### v4.36.0 (2026-09-13) — 참조는 있는데 부를 이름이 없었다 [MINOR]

### v4.35.0 (2026-09-13) — 자체 검사가 전부 초록인데 통합 배선이 죽어 있었다 [MINOR]

### v4.34.0 (2026-09-13) — 사전등록 표가 비어 있었다: 재는 주체가 없었다 [MINOR]

### v4.33.1 (2026-09-11) — Stop 훅이 남의 세션 원장으로 내 종료를 막았다 [PATCH]

### v4.33.0 (2026-09-11) — 적용은 했는데 커밋하지 않았고, 같은 실패가 다시 왔다 [MINOR]

### v4.32.1 (2026-09-08) — 모델은 gpt 인데 문서는 실행 파일 이름을 부르고 있었고, 게이트는 조용히 통과했다 [PATCH]

### v4.32.0 (2026-09-07) — 배포물이 특정 티켓 접두를 알고 있었고, 자작 키는 공식 표 밖에 서 있었다 [MINOR]

### v4.31.0 (2026-09-06) — 정본이 자기 Lead 모델을 몰랐고, 하네스는 자기 무게를 재는 눈이 없었다 [MINOR]

### v4.30.0 (2026-09-06) — codex 라는 이름이 두 가지를 가리키고 있었다 [MINOR]

### v4.29.0 (2026-09-03) — 승인 도장이 남의 줄에 박혔다 [MINOR]

### v4.28.0 (2026-09-01) — 게이트가 헛돌고 있었다 [MINOR]

### v4.27.1 (2026-08-31) — 리베이스 스킬은 플러그인 밖에서 게이트 없이 돌고 있었다 [PATCH]

### v4.27.0 (2026-08-31) — 설명이 "바뀐 부분" 만 다루던 것은 지시받은 대로였다 [MINOR]

### v4.26.0 (2026-08-26) — peer-review 의 병목은 fan-out 이 아니었다 [MINOR]

### v4.25.1 (2026-08-25) — fixture 가 클론 위치에 묶여 있었다 [PATCH]

### v4.25.0 (2026-08-25) — 완료 판정을 산문에서 exit code 로 [MINOR]

### v4.24.0 (2026-08-24) — 게이트가 조용히 꺼져 있던 자리를 닫았다 [MINOR]

### v4.23.1 (2026-08-10) — 배선 복구: 정의된 팀 일부가 돌지 않고 있었다 [PATCH]

### v4.23.0 (2026-08-10) — 누적 통합: 계약 lint 결정화 · 리뷰 구조 판정 축 · llm-references §1.1b [MINOR]

### v4.22.0 (2026-08-08) — 누적 릴리즈: fz-rebase 신설 · peer-review 인라인 게시 · Opus 5 대응 · 계측 도구 [MINOR]

### v4.21.0 (2026-07-09) — 하네스 서베이 Wave C: code-pair pre-flight 크기 가드 (H5 scaffold collapse) [MINOR]

### v4.20.0 (2026-07-09) — 하네스 서베이 Wave B: 메커니즘/모듈 정합 + Governance Decay 실측 [MINOR]

### v4.19.0 (2026-07-09) — 하네스 서베이 2026 반영 Wave A: 가이드 개정 + 워커 3-tier 재배선 확정 [MINOR]

### v4.18.0 (2026-07-06) — Fable 5 재배선: 판단=Fable / 수행=Opus·Sonnet [MINOR]

### v4.17.0 (2026-06-29) — 가이드 모더나이제이션 + 가이드 준수 remediation [MINOR]

### v4.16.0 (2026-06-27) — SKILL.md 분리 + visual oracle 강화 [MINOR]

### v4.15.0 (2026-06-18) — 외부 리뷰어 catch 환류 회로 (promotion-ledger 트랙 C) [MINOR]

### v4.14.2 (2026-06-16) — fz-code 구조 평가 convention 면제 [PATCH]

### v4.14.1 (2026-06-14) — Fable 5 제재 대응 롤백 [PATCH]

### v4.14.0 (2026-06-13) — Claude Fable 5 대응 + 전수 주장 오판 방어 [MINOR]

### v4.13.0 (2026-06-11) — Template Authority Bias 방어 + 구조 결정 옵션 사용자 배선 [MINOR]

### v4.12.1 (2026-06-08) — Serena MCP 플러그인 번들 + 미노출 도구 참조 정리 [PATCH]

### v4.12.0 (2026-06-06) — TEAM → 네이티브 Workflow 전환 (Wave 0-3) [MINOR]

### v4.11.0 (2026-06-04) — Opus 4.8 정합 + 인용 위생 + 하네스 구조 개선 [MINOR]

### v4.10.1 (2026-06-02) — 하네스 self-maintenance + figma candidate 신호 [PATCH]

### v4.10.0 (2026-05-27) — Sycophancy 방어 + Active Recall + Reflection Pipeline Active [MINOR]

### v4.9.0 (2026-05-17) — Authority Network + Codex Ecosystem Hardening + fz-modernize 신규 [MINOR]

### v4.8.0 (2026-05-06) — Cargo-Cult Defense + Lessons-to-Module Pipeline 도구화 [MINOR]

### v4.7.1 (2026-05-04) — Implicit→Explicit Enforce (3-Phase 통합) [MINOR]

### v4.6.0 (2026-04-26) — Cleanup: fz-plan slim + plugin-refs 정정 + pre-commit hook [MINOR]

### v4.5.1 (2026-04-26) — docs fix: remove local work dir references [PATCH]

### v4.5.0 (2026-04-26) — Swift/iOS Quality Framework (3-Layer Evidence) [MINOR]

### v4.4.0 (2026-04-26) — Mapping Layer SPOF Defense [MINOR]

### v4.3.0 (2026-04-25) — fz GPT/Codex Tier 1+2 완성 [MINOR]

### v4.2.0 (2026-04-24) — Scope Challenge + fz Guide Compliance [MINOR]

### v4.1.0 (2026-04-21) — Call-Site Deprecation Audit + Function Responsibility Audit [MINOR]

### v4.0.0 (2026-04-21) — V.D. 4-way Chain 아키텍처 + 생태계 정합성 [MAJOR]

### v3.11.0 (2026-04-21) — Opus 4.7 Adaptation + Verification Discipline

### v3.10.0 (2026-04-15) — Scope Minimality

### v3.9.0 (2026-04-14) — Harness Engineering Enhancement

### v3.8.0 (2026-04-12) — Uncertainty-Aware Harness

### v3.7.0 (2026-04-12) — Code Transformation Validation

### v3.6.0 (2026-04-11) — iOS/Swift Reverse Diagnostic Triggers

### v3.2.2 (2026-04-05) — Agent Role Optimization

### v3.2.1 (2026-04-05) — Dependency Decoupling

### v3.2 (2026-04-05) — Lead Implication Gate + Harness Engineering + System Reminders

### v3.1 (2026-04-02) — RTM + Teams v2 + Scope Expansion + L3 에이전트

### v3.0 (2026-03-30) — 3-Model Triad + 6-Agent Team + Landscape Discover

### v2.5 (2026-03-20) — skill-creator Integration + Description Overhaul + Clean Architecture

### v2.4 (2026-03-18) — Remove GitButler + Git Workflow Simplification

### v2.3 (2026-03-15) — 1M Context Optimization + Ecosystem Health Fix

### v2.2 (2026-03-12) — Agent Teams + Context Budget + Peer Review Gate
