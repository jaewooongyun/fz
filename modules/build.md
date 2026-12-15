# 빌드 검증

> fz- 스킬의 빌드 검증 공통 모듈. 프로젝트 무관 범용.

## 빌드 명령 결정

1. CLAUDE.md `## Build` 섹션에 정의된 빌드 도구/명령 (최우선)
2. CLAUDE.md 도구 매칭:
   - XcodeBuildMCP 명시 → `mcp__XcodeBuildMCP__build_sim` 우선
   - xcodebuild 명시 → `xcodebuild` 직접 실행
   - npm/yarn 명시 → `npm run build` / `yarn build`
   - cargo 명시 → `cargo build`
   - gradle 명시 → `./gradlew build`
3. 도구 미명시 → AskUserQuestion("빌드 명령을 알려주세요")

## 빌드 검증 절차

1. 빌드 명령 결정 (위 우선순위)
2. Clean Build 판단: 메서드/함수 시그니처 변경(파라미터 추가/제거/타입 변경)이 포함된 경우 → clean build 실행. 이유: incremental build 캐시가 변경되지 않은 파일의 적합성 검사를 생략할 수 있음
   - xcodebuild: `mcp__XcodeBuildMCP__clean` 후 빌드, 또는 `xcodebuild clean build`
   - npm/yarn: `rm -rf node_modules/.cache && npm run build`
   - cargo: `cargo clean && cargo build`
   - 기타: CLAUDE.md에 clean 명령이 있으면 사용
3. 빌드 실행 — 예상 30초를 넘으면 `## 긴 실행 — 백그라운드 · 판정 줄 감시` 대로 띄운다
4. 에러 분석 → 수정 → 재빌드 (최대 3회)
5. 3회 실패 시 사용자 에스컬레이션

## 에러 유형별 대응

| 에러 유형 | 증상 | 1차 대응 | 2차 대응 |
|----------|------|---------|---------|
| 컴파일 에러 | `cannot find type`, `undeclared` | Serena `find_symbol` → 누락 import/타입 확인 | Grep으로 해당 심볼 위치 탐색 |
| 링크 에러 | `undefined symbol`, `duplicate symbol` | Serena `find_referencing_symbols` → 중복/누락 확인 | 빌드 설정(pbxproj) 확인 |
| 시그니처 불일치 | `missing argument`, `extra argument` | Serena → 프로토콜 요구사항 확인 | clean build |
| 모듈 미발견 | `no such module` | Package.swift/pbxproj 대상 등록 확인 | SPM resolve (`swift package resolve`) |
| 타입 불일치 | `cannot convert`, `type mismatch` | Read → 원본/변환 타입 비교 | Context7 → API 시그니처 확인 |
| 접근 제어 | `inaccessible`, `internal` | access modifier 확인 → public/internal 조정 | 모듈 경계 설계 재검토 |

> Serena 불가 시: Edit + Grep으로 폴백

## 빌드-수정 반복 패턴

점진적 에스컬레이션: 직접 수정 → 진단 → 사용자 에스컬레이션 (최대 3회)

## 조건부 테스트 게이트

코드 변경과 관련된 테스트가 존재하는 경우, 빌드 성공 후 테스트도 실행한다.

| 조건 | 행동 |
|------|------|
| 변경 파일에 대응하는 테스트 파일 존재 | 해당 테스트 실행 |
| 테스트 파일 자체를 수정 | 해당 테스트 실행 |
| 테스트 파일 없음 | 빌드 검증만 (테스트 스킵) |

테스트 실행 명령: CLAUDE.md `## Build` 섹션의 테스트 명령 우선. 미정의 시 빌드 도구에 따라 자동 결정. 띄우는 방식은 `## 긴 실행` 절을 따른다.

## 긴 실행 — 백그라운드 · 판정 줄 감시

적용 범위: Bash 로 직접 띄우는 빌드 · 테스트 실행만이다. MCP 빌드 도구(`mcp__XcodeBuildMCP__*` 류) 호출은 Bash 를 거치지 않으므로 이 절 밖이다.

- **기본값 — 예상 30초를 넘는 실행은 `run_in_background`** 로 띄우고, Monitor 의 until 루프가 상태 줄(`verdict-watch status=`)이나 로그의 판정 줄을 기다린다. 그동안 그 실행의 입력과 겹치지 않는 다음 일(커밋 메시지 · 보고 뼈대 · 다음 Step 읽기)을 한다 — 전경으로 기다리지 않는다 (F-1032)
- **판정 줄을 내는 테스트 실행은 감시기로 감싼다**: `python3 "${FZ_PLUGIN_ROOT}/scripts/verdict_watch.py" -- <테스트 명령>`. 판정 줄 뒤 유예(기본 30초 · `--grace` · 새 출력이 오면 다시 잰다) 안에 끝나면 자식 exit 그대로, 지나면 자기가 띄운 프로세스 그룹만 끝내고 판정 줄 결과(통과 0 · 실패 1)로 exit 하며 상태 줄에 `killed-after-verdict` 를 쓴다. 판정 줄 없이 끝나면 자식 exit, 시간 한도(기본 3600초 · `--timeout`) 초과는 124. 판정은 상태 줄 · 로그의 판정 줄로 읽는다 — 강제 종료 rc(143 류)는 판정이 아니다 (F-957)
- 기본 판정 줄은 통과 = 명령 전체의 끝 줄 `** TEST SUCCEEDED **` 하나(줄 전체가 그 표지일 때만 — 줄 중간 인용은 아니다 · 시험 명령을 잇는 `a && b` 는 앞 명령 끝 줄에서 통과로 끝나니 따로 감싼다) · 실패 = `** TEST FAILED **` · `Test run with N tests … failed` 다. `Test run with … passed` 는 시험 실행(묶음 · 대상)마다 나와 뒤에 시험이 남을 수 있어 판정으로 쓰지 않는다 — 통과 뒤 멈춤은 `--timeout` 까지 간다(F-957 의 멈춤은 모두 실패한 실행이었다). 다른 러너는 `--pass` · `--fail` 정규식을 준다
- **워크트리를 읽는 변형 빌드 · 시험은 복제본에서**: `--clone <폴더>` 는 복제본(판별이 되면 `cp -c` APFS 복제 · 안 되면 `cp -R` 일반 복사 — 상태 줄 `clone=apfs|copy`)을 cwd 로 쓰고, 명령 속 `{derived_data}` 를 이 실행 고유의 빌드 산출 폴더로 바꾼다(예: `-derivedDataPath {derived_data}`). 그동안 원본 파일을 고쳐도 실행 입력은 그대로다. 복제는 `/bin/cp` 고정이다(PATH 앞 다른 cp 무관 · F-1055). 링크된 워크트리(`.git` 이 파일)는 복제본 `.git` 을 그 워크트리 상태(HEAD · 스테이징 · HEAD reflog)를 담은 독립 저장소로 만들고 자식 환경의 git 위치 변수(`GIT_DIR` 등)를 지운다 — 복제본 안 git 쓰기는 원본 index · HEAD · ref 에 닿지 않는다(F-1052). 작업 폴더(복제본 · 산출 · 로그)는 남기므로 다 쓰면 지운다 (F-1032)

## Gate 체크리스트

- [ ] 빌드 성공?
- [ ] 빌드 경고 최소화?
- [ ] UI/제스처/애니 변경 Step이면 visual oracle 충족? — 범위는 이 변경이 닿는 화면 전부, 최소 세로 · 가로 둘 다 (F-125: 가로에서만 그려지는 자식이 세로 확인을 통과했다) (launch_app_sim+screenshot 또는 실기기 — build-pass≠완료, skills/fz-review/SKILL.md 의 '완료기준 (UI/제스처/애니메이션 동작 변경 시)' 과 동일 기준) [verified: llm-references — UI는 shell 검사 불가] · 여러 기기 · 시뮬로 확인하거나 사용자에게 확인을 맡기면 기기마다 설치된 빌드(이번 Step · 이전 Step)를 요청 문장에 적는다 (F-131)
- [ ] 특정 build configuration(예: Release) 검증을 주장하면 그 configuration 산출물(`Build/Products/<Configuration>` 류)이 생겼는가? — 스킴 이름은 configuration 을 보장하지 않는다. 성공 status 만으로 판정하지 않는다 (F-112)
- [ ] 관련 테스트 통과? (테스트 존재 시)
- [ ] 하위 Step · PR 이 상위 계획의 내부 값(치수 · 인셋 · 상수)을 샘플 · 테스트 상수로 복제했으면 상위 계약 항목으로 올렸는가? (F-882)
- [ ] 커밋을 사용자가 하는 마감이면 레포 커밋 훅(`core.hooksPath` · `.githooks/pre-commit`)이 부르는 포맷터 · 린터를 변경 파일에 lint 모드로 돌렸는가? 못 돌렸으면 마감 보고에 `훅 통과 여부: 미확인` 칸을 둔다 (F-875)

## 참조 스킬

| 스킬 | 참조 이유 |
|------|----------|
| /fz-code | 매 Step 구현 후 빌드 검증 |
| /fz-fix | 수정 후 빌드 검증 |
| /fz-review | 리뷰 전 빌드 상태 확인 |

## 설계 원칙

- Progressive Disclosure Level 3 (필요 시에만 로드)
- 500줄 이하 유지
