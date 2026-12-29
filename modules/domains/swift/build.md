# Swift 빌드 · 프로젝트 파일

> `modules/build.md` · `modules/gates.md` · `modules/cross-validation.md` 와 구현 · 계획 · 리베이스 스킬이 Swift 저장소에서 쓰는 명령과 파일 이름이다.

## 목차

- [빌드 도구](#빌드-도구)
- [시험 명령의 깃발](#시험-명령의-깃발)
- [런타임 프로브](#런타임-프로브)
- [새 패키지의 딸린 일](#새-패키지의-딸린-일)
- [생성된 프로젝트 파일](#생성된-프로젝트-파일)

---

## 빌드 도구

앞의 것이 있으면 그것을 쓰고, 없거나 도구가 못 뜨면 다음으로 간다. 빌드 오류는 도구의 실패가 아니다.

1. 프로젝트 `CLAUDE.md` 가 정한 명령이나 도구
2. XcodeBuildMCP 의 `mcp__XcodeBuildMCP__build_sim`. 도구 목록에 없으면 한 번만 알린다: `[있으면 더 좋은 도구] XcodeBuildMCP(빌드 · 시험 결과를 구조로 받고 시뮬레이터 조작까지 한다) — 설치: docs/tools.md § 도구별 설치`
3. `xcodebuild`
4. 사용자가 Xcode 로 직접 빌드

clean build 를 하기로 정했을 때만 먼저 지운다: `mcp__XcodeBuildMCP__clean` 뒤에 빌드하거나 `xcodebuild clean build` 를 쓴다.

| 에러 | 신호 | 확인 | 고침 |
|---|---|---|---|
| 모듈 미발견 | `no such module` | Package.swift/pbxproj 대상 등록 확인 | SPM resolve (`swift package resolve`) |

## 시험 명령의 깃발

- 시뮬레이터 대상이면 `-destination 'platform=iOS Simulator,name=<기기>,OS=<판>'` 처럼 `OS=` 를 함께 적는다 — 빼면 OS:latest 로 찾아 최신 아닌 런타임 기기는 exit 70 (F-802)
- 실패를 기대하는 `xcodebuild test`(변이 · 음성 대조)에는 `-collect-test-diagnostics never` 를 붙인다 — 실패 진단 수집이 시험 시간보다 길 수 있다 (F-827 · F-1248)

## 런타임 프로브

- UI 프레임워크 동작은 격리 프로브 앱으로 잰다 — 대상 소스 사본과 측정 main 을 `swiftc` 로 묶어 `simctl install` · `launch` 한다
- '실행 불가' 는 `xcrun --find swiftc` · `xcrun simctl list runtimes` · `simctl create` 시험의 exit 로 정한다
- 저널의 `런타임 목록:` 에는 `xcrun simctl list runtimes` 와 그 결과를, `만들기 시험:` 에는 `xcrun simctl create …` 와 그 exit 를 적는다

## 새 패키지의 딸린 일

- .gitignore에 `Packages/{name}/.build` 등록 확인
- `Package.resolved` 커밋 여부 (외부 의존성 있으면 필수)
- pbxproj에 `XCLocalSwiftPackageReference` 등록 확인

## 생성된 프로젝트 파일

- Tuist 를 쓰는 저장소의 pbxproj 는 git 미추적 생성물이고 hook 이 `tuist generate` 를 자동 실행하기도 한다. 구브랜치 리베이스의 modify/delete 충돌에서 삭제 수용을 권고하는 파일은 pbxproj 와 Package.resolved 다
- 삭제 수용은 Tuist 생성물에 한정한다. xcstrings 는 내 추가와 다른 변경의 삭제가 라인 단위로 섞이므로 충돌 해결 후 중복 키 검사가 필요하다
