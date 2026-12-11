# Peer Review 4-Tier Graceful Degradation

diff 크기에 따라 구성과 비용을 자동 조절하는 티어 시스템.

> ⛔ **TEAM 일몰 재매핑 (Wave 4)**: Tier 2/3 Analyze는 `workflows/peer-review.js` Workflow로 실행된다 (TeamCreate 아님). Tier 0/1은 이미 Lead-solo. 폴백 체인 Tier3→2→1→0은 `mode:'workflow'` → `mode:'fallback'` → Lead SOLO로 매핑. GPT는 out-of-band (Lead 가 래퍼로 부른다 — § GPT Analyze 호출, 스크립트 내 스폰 금지).

---

## 목차

- [Tier 구성](#tier-구성)
- [모드 선택 (측정 · 추천 · 질문)](#모드-선택-측정--추천--질문)
- [Tier 0 (Solo) 절차](#tier-0-solo-절차)
- [Tier 1 (Solo + GPT) 절차](#tier-1-solo--gpt-절차)
- [Tier-Adaptive Evidence](#tier-adaptive-evidence)
- [비용 · 소요 기록 (모든 Tier)](#비용--소요-기록-모든-tier)
- [Tier 2: Lite — 실행 시퀀스](#tier-2-lite--실행-시퀀스)
- [Tier 3: Full (--deep) — 추가 시퀀스](#tier-3-full---deep--추가-시퀀스)
- [GPT Analyze 호출](#gpt-analyze-호출)
- [Cross-Critique Anti-Sycophancy Rule](#cross-critique-anti-sycophancy-rule)
- [타임아웃 + 폴백](#타임아웃--폴백)

---

## Tier 구성

| Tier | review-arch | review-quality/correctness | GPT | Cross-Critique | 기본 agent call |
|------|------------|----------------|-------|---------------|-----------|
| **0 (Solo)** | Orchestrator 직접 | — | — | None | 0 |
| **1 (Solo+GPT)** | Orchestrator 직접 | — | Lead ×1 (§ GPT Analyze 호출) · 독립 첫 패스면 ×2(+ Curate 교차 판정 peer-da — `gpt-crossmodel-result.json`) | None | 0 (+GPT 1 · 독립 첫 패스면 2) |
| **2 (Lite)** | peer-review.js Stage1 (**opus**) | Stage1 (**opus** ×2) | Lead ×2 (독립 첫 패스 + Curate 교차 판정 peer-da — F-764) | 미투표 (Lead 병합) · **Stage2 조건부** | **3 또는 5** (트리거 발화 시 5) |
| **3 (Full)** | Stage1 + Stage2 (**opus**) | Stage1 (**opus** ×2) | Lead ×2 (§ GPT Analyze 호출 + DA — Curate 교차 판정은 이 DA 로 채우고 뒤에 생긴 카드만 peer-da 1회 더) | Workflow Stage2 교차 + Stage3 counter DA | **6** (전부 opus) |

> ⊕ **Curate**(Synthesize 뒤 · Deliver 앞 · 기본 — `--no-curate` 로 끈다): Tier 0/1 = Lead 카드 · Tier 2/3 = swarm 1조각(카드 ≤ 8)마다 `fz:review-counter` — 절차 SKILL.md § Step: Curate · 계약 `scripts/check_comment_worthy.py`
>
> ⛔ **모드 게이트**(2026-10-19): light = **Tier 1** · full = **Tier 2** · `--deep` = Tier 3. Tier 0(GPT 없음)은 `--tier 0` 을 명시할 때만이다 — 계약 `modules/mode-gate.md`
>
> ⊕ **GPT 독립 첫 패스(기본 — `--gpt-independent` 생략 가능 · `--no-gpt-independent` 면 challenger)**: GPT 슬롯 1 = **독립 리뷰어** — kind `peer-independent-review`(`gpt-call.sh peer-independent-review` — 정문이 GPT 전에 `--evidence-root` 근거 폴더의 결속(tier.txt Tier · diff 바이트 · `--requirement` 바이트 == 폴더의 `review-perspective.md`)과 슬롯(브리프 결속 포함)을 본다) 를 Workflow 와 **병렬**로 띄우고 `review_merge.py` 로 합친다(Tier 1 은 challenger 자리 — Lead 발견을 JSON 으로 써서 병합한다). Tier 3 의 GPT DA(슬롯 2)는 **두 패스가 끝난 뒤**다. 순서 정본 `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서
>
> ⛔ **모델은 스크립트가 single source** — `peer-review.js`의 `label: 'stage1-arch'`·`'stage1-quality'`·`'stage1-correctness'`(Stage1) · `'stage2-arch-on-quality'`·`'stage2-quality-on-arch'`(Stage2) · `'stage3-counter'`(Stage3) 전 호출이 `model:'opus'`다. 에이전트 frontmatter(`review-quality`·`review-correctness`·`review-counter` = `sonnet`)와 `skills/code-auditor/SKILL.md` `main: sonnet`은 **스크립트에 의해 override된다** — 실행 경로는 스크립트다.
> ⛔ **재시도 포함 실제 호출 수는 더 클 수 있다** — `parallelWithRetry`가 Stage1 null 항목마다 1회 재호출하므로 **Tier 2는 3~6, Tier 3는 6~9**다(`peer-review.js`의 `parallelWithRetry`). 부분 실패로 Stage2가 생략되면 Tier 3가 6보다 적을 수도 있다. **권위 있는 수치는 반환값 `metrics.agentCalls`뿐이다.**
> ⛔ **비용 상한 수치 열을 제거했다.** 기존 `~$2.00`/`~$3.50`은 "opus 1 + sonnet 1" 전제로 산정된 값이라 실제(opus 3 / opus 6)와 맞지 않았다. 추정치를 다른 추정치로 바꾸는 대신 **검증 가능한 call 수**로 대체한다 — 실제 비용은 `scripts/fz_telemetry_report.py`(usage × 단가) · 소요와 모드는 `run_metrics.py` 행이 남긴다. [참고 실측: PR Tier 2 = 448K tokens]

## 모드 선택 (측정 · 추천 · 질문)

> ⛔ 출처가 셋이다 — **측정**은 아래 bash(PR 스냅샷 · gh · 브랜치 diff · 판정 불가 처리) · **추천 임계**는 `scripts/mode_gate.py` · **언제 묻나 · 질문 형식**은 `modules/mode-gate.md`. SKILL.md 는 요약만 인용한다.

```
SIGNIFICANT_LINES = 추가 + 삭제 − 생성 파일 줄   (rename 은 차감하지 않는다 — 보수적)
CHANGED_FILES     = 변경 파일 수
위험 카테고리     = skills/fz-peer-review/scripts/risk_scan.py 의 risk

--tier N              → 그 Tier (재지 않는다)
--deep                → full = Tier 3 (명시 인자 — 재지 않는다)
모드 인자 · /fz 명시 선택 · 신호어 → light = Tier 1 · full = Tier 2 (묻지 않는다)
그 밖                 → mode_gate.py peer 로 잰다 — 추천 full 일 때만 묻는다(질문 전 자율 판정)
                        추천 light · 측정 불가 → 묻지 않고 light + 통보 → light = Tier 1 · full = Tier 2
```

> 이전에는 줄 수 경계(100/200/500)로 Tier 0/1/2 를 자동으로 정하고 위험 카테고리로 +1/+2 승격했다. 지금은 셋 다 **추천 근거**이고 Tier 를 직접 바꾸지 않는다(2026-10-19 사용자 결정 — `modules/mode-gate.md` § 사용자 결정). 추천 임계 숫자는 `scripts/mode_gate.py` 상수가 정본이다.

### 자동 선택 실행 bash (Gather Step 5.5)

```bash
# 1. Changed lines 측정 (PR 또는 branch). gh CLI는 .previous_filename (snake_case) 반환
# ⛔ **snapshot 우선** — `gather.sh` 가 이미 `pr-meta.json` 에 `additions,deletions,files` 를
#    한 번에 받아 저장한다(`gh pr view "$TARGET" --json baseRefName,headRefName,title,body,additions,deletions,files,url,baseRefOid`).
#    같은 값을 다시 받으면 네트워크 4회 + **드리프트 표면**이 늘어난다 — gather 시점과 Tier 시점
#    사이에 force-push 가 나면 두 값이 갈린다.
#    회귀 고정: `tests/fixtures/peer-review/tier-input-single-source/run.sh`
META="${WORK_DIR:-$STAGE_DIR}/pr-meta.json"
if [ -f "$META" ]; then
  ADDED=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('additions',0))" "$META" 2>/dev/null || echo 0)
  DELETED=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('deletions',0))" "$META" 2>/dev/null || echo 0)
  GENERATED_LINES=$(python3 -c "
import json,re,sys
d=json.load(open(sys.argv[1]))
pat=re.compile(r'(package-lock|pnpm-lock|yarn-lock|Package\\.resolved|Gemfile\\.lock|Cargo\\.lock|\\.pbxproj|\\.storyboard)$')
print(sum(f.get('additions',0)+f.get('deletions',0) for f in d.get('files',[]) if pat.search(f.get('path',''))))
" "$META" 2>/dev/null || echo 0)
  RENAMED_LINES=$(python3 -c "
import json,sys
d=json.load(open(sys.argv[1]))
print(sum(f.get('additions',0)+f.get('deletions',0) for f in d.get('files',[])
          if f.get('previous_filename') or f.get('previousFilename')))
" "$META" 2>/dev/null || echo 0)
  CHANGED_FILES=$(python3 -c "import json,sys;print(len(json.load(open(sys.argv[1])).get('files',[])))" "$META" 2>/dev/null || echo 0)
  echo "▶ Tier 입력 = gather snapshot (pr-meta.json) — gh 재조회 0회"
elif [[ "$INPUT" =~ ^[0-9]+$ ]]; then
  # ⚠️ snapshot 부재 폴백 — gather 를 거치지 않은 직접 호출 경로다
  ADDED=$(gh pr view "$INPUT" --json additions -q '.additions' 2>/dev/null || echo 0)
  DELETED=$(gh pr view "$INPUT" --json deletions -q '.deletions' 2>/dev/null || echo 0)
  GENERATED_LINES=$(gh pr view "$INPUT" --json files -q '[.files[] | select(.path | test("(package-lock|pnpm-lock|yarn-lock|Package\\.resolved|Gemfile\\.lock|Cargo\\.lock|\\.pbxproj|\\.storyboard)$")) | .additions + .deletions] | add // 0' 2>/dev/null || echo 0)
  # rename: gh CLI는 previous_filename (snake_case) 노출. 단, gh CLI 버전에 따라 다름 → fallback grep
  RENAMED_LINES=$(gh pr view "$INPUT" --json files 2>/dev/null | jq '[.files[] | select(.previous_filename != null or .previousFilename != null) | .additions + .deletions] | add // 0' 2>/dev/null || echo 0)
  CHANGED_FILES=$(gh pr view "$INPUT" --json files -q '.files | length' 2>/dev/null || echo 0)
else
  # branch input — BASE 존재 검증 · 로컬에 없으면 origin 에서 가져와 그 뒤로는 origin/$BASE 로 잰다(가져오기는 로컬 가지를 만들지 않는다)
  case "$INPUT" in
    feature/*) BASE="${BASE:-develop}";;
    hotfix/*)  BASE="${BASE:-main}";;
    *) BASE=$(AskUserQuestion "Base branch?");;
  esac
  git rev-parse --verify "$BASE" >/dev/null 2>&1 || { python3 "${FZ_PLUGIN_ROOT}/scripts/git_prep.py" fetch --repo "$(git rev-parse --show-toplevel)" --remote origin --ref "$BASE" 2>/dev/null && BASE="origin/$BASE"; } || { echo "⛔ BASE '$BASE' not found. Abort tier auto."; TIER=2; TIER_AUTO_BLOCKED=1; }
  # ⛔ numstat 을 한 번 떠 git 종료 코드를 먼저 받는다(F-385). `git diff … 2>/dev/null | awk … END{print a+0}` 는
  #    diff 실패(없는 INPUT 브랜치 등)를 변경량 0 으로 읽어 가장 낮은 Tier 로 기운다 — F-135 와 같은 클래스.
  #    실패면 위 BASE 부재와 같이 TIER=2. 회귀: tests/fixtures/peer-review/tier-input-single-source/run.sh --cells branch
  NUMSTAT=$(git diff --numstat "${BASE}...${INPUT}" 2>/dev/null); NUMSTAT_RC=$?
  NAMESTAT=$(git diff --name-status "${BASE}...${INPUT}" 2>/dev/null); NAMESTAT_RC=$?
  if [ "$NUMSTAT_RC" -ne 0 ] || [ "$NAMESTAT_RC" -ne 0 ]; then
    echo "⛔ diff 실패 — Tier 자동 판정 불가 (git diff ${BASE}...${INPUT} exit ${NUMSTAT_RC}/${NAMESTAT_RC})"; TIER=2; TIER_AUTO_BLOCKED=1
    ADDED=0; DELETED=0; GENERATED_LINES=0; RENAMED_LINES=0; CHANGED_FILES=0
  else
    ADDED=$(printf '%s\n' "$NUMSTAT" | awk '$1!="-"{a+=$1} END{print a+0}')
    DELETED=$(printf '%s\n' "$NUMSTAT" | awk '$2!="-"{d+=$2} END{print d+0}')
    GENERATED_LINES=$(printf '%s\n' "$NUMSTAT" | awk '/(package-lock|Package\.resolved|\.pbxproj|\.lock)/ {g+=$1+$2} END{print g+0}')
    RENAMED_LINES=$(printf '%s\n' "$NAMESTAT" | awk '/^R[0-9]/ {r++} END {print r*5+0}')  # rename 1건당 ~5줄 추정
    CHANGED_FILES=$(printf '%s\n' "$NUMSTAT" | awk 'NF>=3 {n++} END {print n+0}')
  fi
fi
CHANGED_LINES=$((ADDED + DELETED))
SIGNIFICANT_LINES=$((CHANGED_LINES - GENERATED_LINES))  # rename은 실 편집 가능성 있어 *차감 안 함* (보수적)
[ "$SIGNIFICANT_LINES" -lt 0 ] && SIGNIFICANT_LINES=0
# 2. 모드 — --tier 명시가 최우선(묻지 않는다). 그 밖은 추천 → 추천 full 일 때만 질문 → light = Tier 1 · full = Tier 2
#    MODE 는 Lead 가 미리 정할 수 있다: 모드 인자(light · full · --solo = light · --team = full) · /fz 명시 선택 · 신호어 — 그러면 묻지 않는다
#    정본: modules/mode-gate.md(언제 묻나 · 질문 형식) · scripts/mode_gate.py(추천 임계)
#    MODE_SRC = 선택 출처 enum(mode-gate.md § 기록 — 슬롯 검사기 --source 가 받는 값 그대로 · F-787) · MODE_WHY = 사람용 한글 사유(tier.txt 에만)
#    Lead 가 MODE 를 미리 정했으면 MODE_SRC 도 준다(/fz 경유 fz · 신호어 signal · 없으면 arg)
[[ "$OPTS" == *"--deep"* ]] && [ -z "${MODE:-}" ] && { MODE=full; MODE_SRC=arg; MODE_WHY="--deep"; }   # 명시 인자(§ 언제 묻나 1) — 묻지 않는다
if [ -n "$TIER_OPT" ]; then
  TIER=$TIER_OPT; MODE_SRC=arg; MODE_WHY="--tier"   # 사용자 명시 → 그대로. 위험 근거도 쓰지 않는다
else
  if [ -n "${TIER_AUTO_BLOCKED:-}" ]; then
    # ⛔ 판정 불가(BASE 부재 · diff 실패) — 변경량 0 으로 읽어 가볍게 기울지 않는다(F-385). 추천 없이 light + '측정 불가' 통보
    GATE_ARGS="peer --unmeasured"; RISK_CATS="측정 불가"   # risk.json 은 읽지 않는다(측정 못 한 diff · 지난 실행의 값일 수 있다) · 지우지도 않는다(launch smoke 등이 읽는다)
  else
    # 위험 카테고리는 추천 근거다(Tier 를 직접 올리지 않는다). ⛔ 인라인 grep 금지 — § 위험 판정. 경로는 절대경로로 해석한다
    #   --head 는 gather 와 같게 — 빼면 gather 가 쓴 risk.json 의 convention_deviations 가 사라진다(F-909 · 회귀 risk-scan run.sh 의 tier-rerun 셀)
    if ! python3 "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/risk_scan.py" "${WORK_DIR}/diff.patch" --json --head "${WORK_DIR}/head" > "${WORK_DIR}/risk.json"; then
      echo "⚠️ risk_scan 실패 — 위험 근거 없이 추천한다. tier.txt 에 기록"; rm -f "${WORK_DIR}/risk.json"
    fi
    GATE_ARGS="peer --lines $SIGNIFICANT_LINES --files $CHANGED_FILES"
    [ -f "${WORK_DIR}/risk.json" ] && GATE_ARGS="$GATE_ARGS --risk-json ${WORK_DIR}/risk.json"
    RISK_CATS=$(python3 -c "import json,sys;print(' · '.join(json.load(open(sys.argv[1])).get('categories') or []) or '없음')" "${WORK_DIR}/risk.json" 2>/dev/null || echo "측정 불가")
  fi
  python3 "${FZ_PLUGIN_ROOT}/scripts/mode_gate.py" $GATE_ARGS --estimate peer-review > "${WORK_DIR}/mode-gate.json"
  REC=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('recommend') or '')" "${WORK_DIR}/mode-gate.json" 2>/dev/null)
  if [ -z "${MODE:-}" ] && [ "$REC" = full ]; then
    # § 언제 묻나 6 — 질문 전에 자율인지 본다. exit 0(PROCEED)만 자율 → 묻지 않고 light(추천 full 은 tier.txt · 기록에 남는다)
    if python3 "${FZ_PLUGIN_ROOT}/scripts/autonomy_decide.py" --action mode_select --in-scope --reversible >/dev/null 2>&1; then
      MODE=light; MODE_SRC=autonomous; MODE_WHY="자율(추천 full)"
      echo "▶ light 로 진행 — 추천 full · 근거 mode-gate.json · 위험 $RISK_CATS · 질문 불가(자율 모드)"
    else
      # 질문에 보일 것: 근거(큼 · 복잡 두 절) · 위험 카테고리 · full 의 Workflow 구간 추정 · rename 위주(SIGNIFICANT 10 미만 + rename)면 그 사실
      MODE=$(AskUserQuestion "peer-review 를 full 로 할까요? — 추천 full · 근거 mode-gate.json · 위험 $RISK_CATS · rename 줄 $RENAMED_LINES" 2>/dev/null)
      MODE_SRC=gate; MODE_WHY="질문"
      # 답이 light · full 이 아니면(질문 도구 없음 · 거부 · 오류 · 빈 답) 질문할 사람이 없다 — light(§ 언제 묻나 4 · 추천 full 은 남긴다)
      case "$MODE" in light|full) ;; *) MODE=light; MODE_SRC=autonomous; MODE_WHY="질문 불가(추천 full)"; echo "▶ light 로 진행 — 추천 full · 위험 $RISK_CATS · 질문 불가(답 없음)";; esac
    fi
  elif [ -z "${MODE:-}" ]; then
    # § 언제 묻나 5 — 추천 light · 측정 불가는 묻지 않는다. 측정 불가를 '추천 light' 로 적지 않는다
    MODE=light; MODE_SRC=default; MODE_WHY="통보(추천 ${REC:-없음})"
    echo "▶ light 로 진행 — 추천 ${REC:-없음(측정 불가)} · 근거 mode-gate.json · 위험 $RISK_CATS"
  else
    MODE_SRC="${MODE_SRC:-arg}"; MODE_WHY="${MODE_WHY:-인자}"
  fi
  [ "$MODE" = full ] && TIER=2 || TIER=1
fi
case "${MODE_SRC:-}" in arg|fz|signal|autonomous|gate|default) ;; *) echo "⛔ MODE_SRC='${MODE_SRC:-}' 는 선택 출처 enum 이 아니다(arg · fz · signal · autonomous · gate · default)"; MODE_SRC=invalid;; esac

# 3. --deep 옵션 처리 (Tier 2/3에서만 Cross-Critique 활성화)
if [[ "$OPTS" == *"--deep"* ]]; then
  [ "$TIER" -ge 2 ] && TIER=3 || echo "⚠️ --deep + Tier $TIER → warning. Tier 2 강제"
  [ "$TIER" -lt 2 ] && TIER=2
fi

echo "$TIER" > ${WORK_DIR}/tier.txt
echo "rationale: SIGNIFICANT=$SIGNIFICANT_LINES (added=$ADDED+del=$DELETED-gen=$GENERATED_LINES) files=$CHANGED_FILES, recommend=${REC:-none}, mode=${MODE:-} via ${MODE_SRC} (${MODE_WHY:-}), deep=${OPTS}" >> ${WORK_DIR}/tier.txt
# 슬롯 검사 호출 줄 — 여기서 돌리지 않는다(브리프를 쓴 뒤 · SKILL.md Gather 5.5). 이 줄을 그대로 부른다(회귀: tier-input-single-source 의 slot 셀)
echo "▶ 슬롯 검사(브리프 뒤): python3 \"${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py\" \"${WORK_DIR}\" --tier $TIER --recommended ${REC:-none} --source $MODE_SRC"
```

### 리뷰 표면 진단 — stale merge-base

⛔ **diff 는 merge-base 기준이다.** base 가 분기 후 앞서 나가면 **이미 base 에 있는 변경**이
diff 에 다시 나타난다. 그러면 두 가지가 함께 틀린다 — Tier 판정이 위로 틀려 리뷰 예산이 낭비되고,
리뷰어는 이미 리뷰·머지된 코드를 다시 본다.

**실측**

| 축 | 값 |
|---|---|
| base 팁이 분기점보다 | **수십 커밋 앞** |
| head 커밋 | 3개 — 그중 **2개가 이미 base 에 있다**(patch-id 일치) |
| diff 가 보여준 것 | 이미 base 에 있는 커밋의 변경까지 포함 |
| 실제 리뷰 표면 | diff 가 보여준 것보다 훨씬 작다 (**2.9배 차이**) |
| Tier 오판 | Tier 1 크기인데 Tier 2 로 판정 = agent **0콜이 3콜**로 |

`gather.sh` 가 `review-surface.md` 에 `git cherry` 판정을 적는다. `-` 는 이미 base 에 있는 커밋,
`+` 는 신규다. Lead 는 `-` 커밋을 리뷰 대상에서 빼고 **Tier 를 재계산**한다.

⚠️ **`git cherry` 의 한계**: patch-id 로 판정하며 **머지 커밋을 제외**한다. 스쿼시·리베이스로
해시가 바뀐 동일 패치는 잡지만, 내용이 조금이라도 다르면 `+` 로 남는다 — **놓침이 있는 도구다.**
`-` 가 0건인 것을 "중복 없음" 의 증명으로 쓰지 않는다.

⛔ **자동 보정하지 않는 이유**: 무엇이 리뷰 대상인지는 판단이다. GitHub 은 merge-base 기준 전체를
보여주므로 다른 리뷰어는 전체 diff 를 본다 — 스크립트가 조용히 범위를 줄이면 리뷰가 서로 어긋난다.
진단만 내고 범위 결정은 Lead 에게 남긴다.

### 위험 판정 — 카테고리 단위

판정체는 `skills/fz-peer-review/scripts/risk_scan.py` 다. 인라인 `grep -cE` 를 대체했다.

**무엇이 달라졌나**

| 축 | 기존 | 현행 |
|---|---|---|
| 대상 | diff 전체 (hunk 헤더·context·삭제 라인 포함) | **추가된 코드 라인만** |
| 경계 | 없음 | 토큰 경계 — `actor` 가 `Interactor` 에 매칭되지 않는다 |
| 단위 | 매칭 **행 수** | **카테고리 수** (같은 위험이 20줄에 걸쳐도 1) |
| 역방향 | 없음 | `static let shared` + `var` 를 같은 파일에서 보면 동시성 위험 |

⛔ **카테고리 수는 추천 근거다** — 추천 임계는 `scripts/mode_gate.py`(`PEER_RISK_FULL`). Tier 를 직접 올리지 않는다(이전의 `≥2 → +2` · `==1 → +1` 승격은 2026-10-19 추천으로 옮겼다). 질문에 카테고리를 보인다.

**왜 바꿨나**: 한 리뷰에서 4건이 매칭됐는데 전부 오탐이었다. `Interactor` substring 매칭 + 전부 `@@` 헤더였고, Lead 가 수동으로 0 으로 내렸다. 자동 판정 그대로면 작은 PR 이 상위 Tier 로 올라가 3~6 agent call 을 유발한다 — **시간 목표를 직접 악화시킨다.**

⛔ **실패 시 위험 근거 없이 추천한다.** 스크립트가 비정상 종료하면 근거가 없는 것이므로 추천에 쓰지 않고, 그 사실을 `tier.txt` 에 남긴다. 조용히 넘어가면 판정이 있었던 것처럼 보인다.

회귀 자료: `tests/fixtures/peer-review/risk-scan/` — 음성 1(오탐 유발 형태) · 양성 2(직접 신호·역방향 신호).

### 옵션 precedence
1. `--tier N` (최우선 — 묻지 않는다). invalid 값 → 모드 질문 경로 + error log
2. `--deep` (= full + Cross-Critique → Tier 3)
3. 모드 인자 `light` · `full`(`--solo` = light · `--team` = full) · `/fz` 경유 · 신호어 → 그 모드(light = Tier 1 · full = Tier 2)
4. 그 밖 → 모드 게이트 질문(`modules/mode-gate.md`)
5. `--gpt` (`--tier 0` 명시 때 GPT challenger 1회 추가 — Tier 1 효과)

---

### effort 배정 — 전 스테이지에 같은 effort (Lead 세션 effort)

⛔ **차등하지 않는다.** 계획 단계의 가정("Stage 2 는 판정 출력이라 가볍다")이 실측으로 반증됐다.

**Tier 3 실행 1건 측정**

| Stage | 출력량 | 새 발견 |
|---|---:|---|
| Stage 1 (3렌즈) | 27,033자 | issues 14건 |
| **Stage 2 (교차)** | **18,758자 — Stage1 의 69%** | **additions 5건, 최종 리포트에 전부 생존** |
| Stage 3 (counter) | 2,017자 — 7% | missedIssues 4건 |

Stage 2 는 상대 렌즈 issue 에 `agree`/`adjust`/`false_positive` 를 매기는 **판정**만 하는 것이 아니라, 교차하며 **새 발견을 만든다**. 그 5건이 최종에 `XA:`·`XQ:` 로 남았다. Stage 3 도 출력은 작지만 `missedIssues` 4건을 냈다.

⭐ **어느 스테이지도 순수 판정이 아니다.** effort 차등의 전제(일부는 판정만 하니 낮춰도 된다)가 이 워크플로에서는 성립하지 않는다.

⛔ **값은 Lead 세션 effort 다**(2026-10-19 사용자 결정 — `modules/mode-gate.md` § effort): Workflow args `effort` 로 받아 전 스테이지에 같게 싣는다(미지정이면 `'xhigh'`). 위 표는 "스테이지마다 다르게 두지 않는다" 의 근거로 남는다 — 이전 기록: 2026-09 사용자가 `xhigh` 고정을 택했다(v4.14.0).

**언제 다시 볼 것인가**: 위 표는 **N=1** 이다. Tier 3 실행이 3건 누적되면 아래를 본다.

- Stage 2 의 `additions` 가 계속 최종에 생존하는가 → 생존하면 전 스테이지 같은 effort 가 정당
- 특정 스테이지의 출력량·기여가 일관되게 낮은가 → 그 스테이지만 `high` 로 ablation
- ⛔ 짝 비교로 잰다: 같은 입력에 `xhigh`/`high` 각 1회, **검증된 critical·major 손실 0** 이 통과 기준

### 수집 축소의 검증 계약 (ablation)

⛔ **켜짐/꺼짐만 확인하면 무엇을 잃었는지 모른다.** 게이팅이 트리거 표대로 동작해도 그 결과 발견이 줄었는지는 별개 질문이다.

**절차**: 같은 diff 를 **두 번** 돌린다 — 전량 수집 1회, 게이팅 1회. 두 산출을 짝으로 비교한다.

**사전등록 기준** (⛔ 사후 변경 금지)

| 축 | 허용 |
|---|---|
| 검증된 `critical`·`major` 고유 발견 | **손실 0** |
| `minor`·`suggestion` | 손실 허용 — 단 건수를 기록 |
| 축별 커버리지 (`discoveryAxis`) | 전량 대비 **빈 축이 늘지 않을 것** |

**위반 시**: 해당 수집 항목을 **즉시 상시로 되돌린다.** 조정이 아니라 원복이다 — 임계를 낮춰 통과시키면 기준이 사후 변경된다.

⚠️ 짝 비교는 비싸다(같은 입력 2회). 게이팅을 **랜딩하기 전에** 하고, 이후에는 `stage2Ran` 처럼 반환 필드로 관측한다.

> 2026-10-19 사용자 결정: **모드 게이트(Tier 1 · Tier 2 선택)** 는 이 짝 비교 대신 실행 스모크로 랜딩한다 — 품질은 현재 effort 로 담보하고 사용자가 매번 고른다(`modules/mode-gate.md` § 사용자 결정 · `experiment-log.md` 재등록 행). 이 계약은 Tier **안의** 수집 게이팅에는 그대로 적용된다.

## Tier 0 (Solo) 절차

> Orchestrator(Lead) 단독 분석. sub-agent + GPT 호출 없음. `--tier 0` 을 명시할 때만이다 — 모드 게이트의 light 는 Tier 1(GPT 포함)이다.

### Gather
- WORK_DIR 초기화 + diff 수집 (SKILL.md Gather Step 0-5 그대로)
- Tier-Adaptive evidence (3개 + gather 산출 형제 대조):
  - `${WORK_DIR}/requirements.md` (PR title/body, JIRA acceptance criteria)
  - `${WORK_DIR}/evidence/old-new-pairs.md` (변경 함수 페어)
  - `${WORK_DIR}/base-behavior.md` (base 코드, origin 판정 근거)
  - 형제 관례 대조: `${WORK_DIR}/evidence-convention.md` — gather 가 Tier 결정 전에 이미 쓴다(추가 수집 0 · `head/` 가 없으면 파일이 없다 · F-516)
- 생략: producer-consumer, base-patterns, convention-samples, caller-analysis, semantic-mapping
- Fact Verification Gate **전건 유지** (SKILL.md Gather Step 4)
  > ⛔ 경로가 가볍다고 약화하지 않는다. 렌즈가 없어 배포 반경은 작지만 **틀린 Fact 를 반박할 주체도 없다** — 교정 기회가 0 이라 오히려 더 필요하다. 부담도 작다: 상시 evidence 가 3~4종이라 Fact 수 자체가 적다.

### Analyze
Lead 단독으로 아래 perspectives 를 검토한다 (9 perspectives 중 선별 — 근거는 § DiscoveryContract).

**상시 5**
1. Architecture Decision
2. Functional Decomposition
3. Modern API
4. Requirements Alignment — PR 이 같은 정책(멈춤 · 측정 · 노출 조건)을 화면 N 개에 새로 걸면 화면 × 덮는 상태 표를 만든다: 한 화면에서 센 상태 종류(스켈레톤 · 오류 · 패널 · 모달 · 백그라운드)를 다른 화면마다 있음 · 없음 · 처리로 채우고, 표를 review.json `axisCoverage` 에 화면마다 한 행 `{axis: "<정책> · <화면>", status, note: 상태별 칸}` 으로 병합본 행 뒤에 덧붙인다 — status 는 빠진 상태가 있으면 `finding` · 다 처리면 `none` · 못 본 화면은 `gap`(다른 값은 '판정 안 한 축' 으로 센다 · 병합본 행이 빠지면 검사기가 거부한다 · F-792 — risk.json `runtime_axes` 에 on_change 가 뜨면 같은 표)
5. ⭐ **Concurrency Safety — Level 1(트리거 스캔)**

**조건부 2**
6. Refactoring Completeness — 리팩토링·치환·제거가 diff 에 있을 때
7. Dependency Impact — import·DI·초기화 경로가 바뀔 때 · 새로 주입한 의존성마다 같은 클래스가 이미 받는 의존성이 같은 사건을 내는지 묻는다(계약 주석 · 다른 자식 소비자 — F-786)

**형제 대조 1** (Tier 무관 — F-516)
8. Sibling Convention — `evidence-convention.md` 를 발견 입력으로 읽고 행마다 Gate 4.9 `[관례 이탈]` 로 판정한다(INCLUDE 이슈가 없어도). 빠진 guard 가 동작을 바꾸면 bug, 의도를 모르면 intent-question 이고 measure 에 형제 N:M 을 적는다. 파일이 없으면 review-report 에 `형제 대조 UNRUN — head/ 없음` 을 남긴다(0건으로 적지 않는다)

⛔ **형제 대조를 경량 경로에 두는 이유**: 형제가 모두 가진 guard 를 이번 변경만 빠뜨린 자리는 변경 크기와 무관하다. 한 Tier 1 PR 에서 다른 리뷰어가 짚은 형제 guard 누락이 Lead 단독 분석에서 나오지 않았다 — 수집기는 있었는데 이 절차가 그 파일을 가리키지 않았다. 수집은 gather 가 Tier 결정 전에 이미 하므로 더해지는 비용은 읽기뿐이다.

⛔ **Concurrency Safety 가 상시인 이유**: `<100줄` 이라도 `Task {}` 하나로 data race 가 생기고 크래시로 이어진다. 그런데 auto-tier 승격(`risk_scan.py`)은 동시성 토큰이 **순증할 때**와 역방향 신호 하나(`static let`/`static var shared` + 저장 `var` 가 같은 파일의 추가 행에 함께 — 들여쓰기 근사 · 삭제 행에도 같은 조합이 있으면 개명으로 보고 제외)만 본다. 그 밖의 키워드 없는 동시성 위험(예: `static let shared` 가 아닌 경로로 공유되는 가변 상태)은 승격 신호가 없고, `--tier` 를 명시하면 승격 자체가 돌지 않는다. 즉 그런 위험은 Tier 0 에 남고, 여기서 보지 않으면 아무도 보지 않는다.

⛔ **Level 1 과 Level 2 를 나눈다** — Level 1 은 트리거 스캔이다(공유 가변 상태·비동기 진입점·콜백 스레드를 diff 에서 훑는다). **양성일 때만** Level 2 로 올라가 `modules/safety-audit.md` 의 참조 추적·API 확인까지 수행한다. Level 2 를 상시로 두면 Lead 순차 작업이 늘어 시간 목표와 충돌한다.

⛔ **구조 축은 Lead가 직접 적용한다** — `modules/review-structural-axes.md` §3(축 5개)+§4(경계 문구)를 Read해 위 perspectives 와 **함께** 검토한다. Tier 0/1은 Workflow를 호출하지 않으므로 `args.structuralContext` 경로가 **존재하지 않는다**. 여기서 직접 적용하지 않으면 `<100줄` PR — 실무에서 가장 흔한 규모 — 은 구조 판정이 영구히 0건이다. (Tier 1도 Tier 0와 동일 perspectives 를 쓰므로 본 항목을 승계한다.) 기본으로(`craftAxes` — 이 스킬은 기본 on) 같은 모듈 §6(F~J)도 함께 적용하고, 규칙 레코드(`check_project_rules.py --check` 통과본)와 axisCoverage 표(6축 × finding · gap · none · not_applicable)를 산출물에 남긴다. gap 은 '판정 못 함'이다(근거 문서가 색인에 없다 · 입력이 모자란다) — none(봤는데 없다)과 다르다. arch 렌즈도 `judgmentSlots`(기본 on)로 gap 을 낸다. 렌더 경로면 review.json `axisCoverage` 에 병합 행을 두면 렌더러가 `## 축 판정` 표를 그린다 — 손으로 그리지 않는다(F-514). GPT 독립 첫 패스는 `axis_coverage` 에 found · none · gap 을 쓴다. `review_merge.py` 가 두 어휘를 finding ≡ found > gap > none > not_applicable 로 축마다 병합하고, 모르는 값은 gap 으로 센다.

sub-agent spawn 없음. GPT 호출 없음 (`--gpt` 옵션 시 Tier 1 절차로 자동 전환).

### Synthesize
⛔ 산출물이 전수/카운트/부정 주장을 포함하면 **Coverage Gate**·**Negative-Result Gate** 는 경량 경로에서도 **생략 불가**(검증 경계) — 목록: `modules/peer-review-gates.md` § 경량 경로.

⛔ `${WORK_DIR}/evidence-move-drift.md` 가 있으면 **읽는다** — 이동 리팩토링이라는 뜻이고,
동등성 통과가 "이동 완료" 를 뜻하지 않는다(실측: 동등성 통과 후 단독 리뷰 0건 · 3렌즈 regression 3건).

⛔ **병합·판정 규칙은 `modules/peer-review-gates.md` § MergeContract 를 따른다** — Tier 0 도 예외가 아니다.
경량 경로라고 즉흥 판단을 허용하면, 렌즈가 없어 Lead 실측이 유일한 입력원인 Tier 0 에서
"무엇을 근거로 인정했는지"가 아무데도 남지 않는다. 특히 § 4 Lead 실측의 자격 · § 9 confidence(Tier 0 = 투표 없음).

Single-reviewer mode. Confidence Matrix 대신 simple checklist:

```markdown
| # | Issue | Severity | Origin | File:line | Suggestion |
|---|-------|----------|--------|-----------|------------|
```

Origin 보정(R/P/I), PR Intent Alignment Check는 그대로 적용 (SKILL.md Synthesize §2-§2.5 참조).

Lead 발견 · 기각 관찰(`issues` · `observations`)을 `${WORK_DIR}/review/lead-findings.json` 에 쓰고 GPT 없이 병합한다 — `review_merge.py --claude … --gpt-unavailable "Tier 0 — GPT 없음" --repo {git 루트} --sha {target sha} --base-tree "${WORK_DIR}/base" --evidence-dir "${WORK_DIR}/evidence" --out "${WORK_DIR}/merged.json"`(저장소를 못 읽으면 `--tree` — SKILL.md § GPT 독립 첫 패스의 병합 줄 · base 쪽 두 인자는 F-778 — `modules/peer-review-workflow.md` 병합 줄과 같다). 기존 스레드를 읽기 전에 병합해야 첫 병합본(`merged-prethread.json`)이 독립 발견을 가른다 (F-643)

### Deliver
- `${WORK_DIR}/review-report.md` 작성 (의무)
- `${WORK_DIR}/pr-comments.md` 작성 (선택)
- ⛔ **축별 집계** — review-report.md 끝에 아래 표를 붙인다. 렌더 경로면 review.json 이슈마다 `axis` 를 적는다 — 렌더러가 이 표를 그린다(큐레이션 경로는 항상 · 손으로 붙이지 않는다 · F-212)

```markdown
## 발견 축 집계
| 축 | 건수 | 비고 |
|---|---:|---|
| code_quality | {n} | |
| structure | {n} | |
| correctness | {n} | |
| runtime_safety | {n} | |
| direction | {n} | |
| other | {n} | 어디에도 안 맞은 것 |
```

> 리뷰 집계 스키마(`PeerReviewSchema`)는 Tier 2/3 전용이다 — 그 `discoveryAxis` 가 이 집계를 담는다. Tier 1 GPT challenger 호출은 `gpt_peer_review_schema` 를 쓴다(축 집계 필드 없음). Tier 0/1 은 **이 표가 그 자리를 대신한다** — 축 이름을 그대로 써야 경로 간 비교가 성립한다.
> ⛔ 0건인 축도 행을 지우지 않는다. **0이 관측인지 미탐색인지** 구별하려면 자리가 남아 있어야 한다.

---

## Tier 1 (Solo + GPT) 절차

> Tier 0 + GPT challenger 1회. 100-200 changed lines 또는 `--gpt` 옵션.

### Gather
- Tier 0 + 추가 evidence 1개: `${WORK_DIR}/evidence/base-patterns.md`
- 합 4개 (requirements + old-new-pairs + base-behavior + base-patterns) + gather 산출 형제 대조 `evidence-convention.md`(Tier 0 과 같다)

### Analyze
- Lead 단독 분석 (Tier 0와 동일 — 상시 5 + 조건부 2 + 형제 대조 1)
- + GPT challenger 1회 — 호출은 § GPT Analyze 호출 한 형태다(래퍼 exec · `gpt_peer_review_schema` · 산출 `${WORK_DIR}/gpt-challenger-result.json`)
- ⛔ 래퍼 exit 10~14 는 전부 측정 실패다(스키마 계약 위반 14 포함 — "이슈 0건" 아님). 선택 관련 실패(래퍼 stderr 의 `CHOICE-UNREADABLE` · `CHOICE-SCRIPT-ERROR` 태그, 모델·effort 거부 12)는 먼저 `modules/gpt-strategy.md` § 모델·effort 선택의 처방을 따른다. 그 밖이거나 처방 뒤에도 실패면 `skills/fz-peer-review/SKILL.md` § 에러 대응의 Tier 1 GPT 실패 규칙(`solo (gpt 실패)` — 실질 Tier 0 강등)으로 간다 · ⛔ exit 18(`GPT-OFF` — 사용자 선택 · CLI 없음)은 실패가 아니다 — GPT 칸 `[GPT 미사용 — 사유]` · 병합 `--gpt-unavailable` · 강등 · 감쇠 없음(`modules/gpt-strategy.md` § GPT 미사용)
- ⊕ 기본으로(`--no-gpt-independent` 면 위 challenger) 위 challenger 대신 `"${FZ_PLUGIN_ROOT}"/scripts/gpt-call.sh peer-independent-review --evidence-root "${WORK_DIR}" --tier 1 --requirement "${WORK_DIR}/review-perspective.md" [--snapshot "${WORK_DIR}/target-ref"(있을 때)]` 을 쓴다(나머지 인자 · 브리프는 SKILL.md § GPT 독립 첫 패스 · Gather 5.5) — 허용 입력만 격리 폴더로 들어가 Lead 요약 · 가설이 GPT 에 닿지 않는다. Synthesize 에서 Lead 발견 · 기각 관찰을 `{"issues": […], "observations": […]}` 로 써서 `review_merge.py --claude … --repo {git 루트} --sha {target sha} --out "${WORK_DIR}/merged.json"` 로 합친다(병합본 고정 경로 — Curate 후보 원본 · 모양 · 순서 정본 `modules/fz-gpt-subcommands-aux.md` § review — Lead 순서 4)
- GPT prompt는 압축 형태 (~5K input). evidence를 *인라인 embed* (자율 read 방지)
- ⛔ **실행 필요 표면 — launch smoke** (F-366: 루트 화면을 바꾼 PR 의 검은 화면을 정적 리뷰만으로 놓쳤다): `python3 "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/launch_smoke.py" --risk "${WORK_DIR}/risk.json" --rule "${WORK_DIR}/rules/rules.json" --repo {리뷰 대상 head 를 체크아웃한 트리} --expect-head {PR headRefOid · 브랜치면 그 팁} --out "${WORK_DIR}/launch-smoke.md"` — `risk.json` 의 `launch_surface.flag` 가 false 면 '대상 아님' 만 쓴다. 실행 방법(`launchSmoke` 레코드 — `modules/project-rules.md` §3)이 없거나 HEAD 가 다르면 실행하지 않고 '⛔ 실행 미검증' 배너다. 첫 줄이 리포트에 들어갈 요약 줄이다 — 기본(렌더) 경로면 `review.json` 의 `launchSmoke` 에 그 줄을 넣는다(`scripts/render_review.py` 가 리포트 · payload body 에 같이 싣는다)
- ⛔ **PR 테스트 실행** (F-580: PR 이 더한 테스트 17건 중 1건이 결정적으로 실패했는데 정적 렌즈 · GPT 독립 패스(격리 샌드박스라 실행 불가) · Curate 가 모두 통과시켰다): `risk.json` 의 `pr_tests`(diff 가 더하거나 고친 테스트 파일 · 스위트)가 비지 않으면 리뷰 대상 head 트리에서 그 스위트만 돌린다 — 패키지 스킴 `-only-testing` 부터(앱 타깃 테스트는 앱 전체 빌드라 비용 축이 다르다). 결과 한 줄(통과 · 실패 건수와 실패 이름 · 미실행 사유 — 어떤 스킴에서도 돌지 않는 테스트 포함)을 `review.json` 의 `testRun` 에 넣는다. 실패는 bug 카드 `repro.status = reproduced` 의 근거다. 돌리지 않으면 `evidence/skipped.md` 에 `- test-run: <사유>`. ⚠️ 렌더러는 아직 `testRun` 을 리포트에 싣지 않는다(launchSmoke 와 달리 미배선)

### Synthesize
⛔ **Coverage Gate**·**Negative-Result Gate** 는 경량 경로에서도 **생략 불가**(검증 경계). GPT 호출이 있으므로 **Reflection Rate** 도 산출 — ⛔ `N<10` 은 preliminary, verdict 없음. 목록: `modules/peer-review-gates.md` § 경량 경로.

⛔ **병합·판정 규칙은 `modules/peer-review-gates.md` § MergeContract 를 따른다.**
아래는 그 계약의 Tier 1 적용 요약이며, 어긋나면 계약이 이긴다.

- Lead + GPT 결과 dedup — 키는 § 3 (`파일` + `line_range` 겹침 + `discoveryAxis`)
- 2-vote Confidence Matrix (3-vote 대비 단순화) — § 9 Tier 1 행
- GPT verdict 처리는 § 6 — ⛔ `reverse` 는 제거가 아니라 `question` 전환
- GPT 결과 소비: Tier 1 결과(`gpt-challenger-result.json`)는 Lead 가 Synthesize 에서 `modules/peer-review-gates.md` § MergeContract § 6 을 적용한다 — `challenges[].action`(agree · challenge · supplement · reverse · abstain)이 § 6 verdict 어휘다(`issues[]` 는 위 § 3 dedup · § 9 투표). 이 결과는 `--no-gpt-independent` 로 challenger 를 고른 경로의 것이다 — 기본 경로(독립 첫 패스)는 `scripts/review_merge.py` 가 합친다
- Independence: GPT sandbox 독립 = HIGH

### Deliver
- review-report.md + pr-comments.md
- ⛔ `python3 "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/launch_smoke.py" --check-report "${WORK_DIR}/review-report.md" --smoke "${WORK_DIR}/launch-smoke.md"` — exit 1 이면 `launch-smoke.md` 첫 줄을 `review.json` 의 `launchSmoke` 에 넣고 렌더를 다시 돌린다(⛔ 렌더된 리포트를 손으로 고치지 않는다 — payload body 와 어긋난다 · `--render` 를 끈 경로만 리포트에 직접 쓴다). '대상 아님' 은 검사하지 않는다. 미실행을 적기만 하고 게이트로 쓰지 않은 것이 F-366 이다
- ⛔ `python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" "${WORK_DIR}" --test-run --tier {Tier}` — exit 1 이면 `pr_tests` 를 돌린 기록이 없다(`review.json` `testRun` 또는 skipped `- test-run: <사유>` · F-580) · 2 는 판정 불가(risk.json 없음 · `pr_tests` 키 없음 — ⛔ 통과 아님 · gather 재수집). 기본 슬롯 검사(Gather 5.5)는 이것을 보지 않는다 — 그때는 review.json 이 없다
- **축별 집계** — Tier 0 Deliver 와 같다(렌더 경로면 렌더러가 그린다)

---

## DiscoveryContract — 무엇을 찾는가

**보장**: 축이 **모든 경로에서 같은 이름으로** 집계된다 — 경로에 따라 이름이 바뀌거나 사라지지 않는다.

⛔ **`direction` 은 아직 배선되지 않았다.** 다섯 축 중 넷(`code_quality`·`structure`·`correctness`·`runtime_safety`)만 owner 가 있다. `direction` 은 집계 자리만 있고 발화 경로가 없으므로 **0 건이 "탐색했으나 없음"이 아니라 "탐색 안 함"** 이다. 리포트에 그렇게 표기한다 — 미탐색을 0 으로 읽으면 커버리지를 과대평가한다.

### 축 정의

| 축 | 무엇을 묻는가 | Tier 0/1 | Tier 2/3 |
|---|---|---|---|
| `code_quality` | 품질·dead code·성능 | perspectives 2·3 | review-quality |
| `structure` | 설계·레이어·확장성 | perspective 1 + 구조 축 5개 | review-arch + `structuralContext` |
| `correctness` | 로직·요구사항·엣지 | perspective 4 | review-correctness |
| `runtime_safety` | 동시성·메모리·크래시 | perspective 5 (Level 1 상시) | review-quality 역방향 트리거 + review-correctness race 검사 |
| `direction` | 접근 방향 자체의 대안 | 조건부 — 대안이 명백할 때 | 조건부 |

⛔ **`runtime_safety` 는 새 축이 아니라 배선이다.** owner 가 이미 있다 — `agents/review-quality.md` 가 *"동시성 코드 포함 시 **또는 역방향 감지 트리거 활성 시**"* 로 Concurrency Safety 를 소유하고, `agents/review-correctness.md` 도 race 를 검사한다. 부족한 것은 **발화 조건과 입력의 배선**이지 축 자체가 아니다.

⚠️ **`direction` 은 그대로 붙일 수 없다.** `agents/review-direction.md` 는 *계획·구현 전* 전용이다. 코드 리뷰에 쓰려면 입력과 판정 스키마를 따로 정의하거나 arch 렌즈의 조건부 질문으로 넣는다. **미해결로 남긴다** — 과장하지 않는다.

### 9 perspectives → 5축 매핑

⛔ `perspective` 를 이 축으로 **대체하지 않는다**. 소비 스키마가 9관점 어휘를 쓴다. 두 필드는 목적이 다르다 — `perspective` 는 어느 렌즈가 봤나, `discoveryAxis` 는 어떤 축의 발견인가.

| perspective | discoveryAxis |
|---|---|
| Architecture Decision · Extensibility · Over-Engineering | `structure` |
| Functional Decomposition · Modern API | `code_quality` |
| Dependency Impact · Refactoring Completeness | `code_quality` (구조 결정이면 `structure`) |
| Requirements Alignment | `correctness` |
| Concurrency Safety | `runtime_safety` |

한 발견이 여러 축에 걸치면 **1차 원인** 쪽을 고른다. 어디에도 안 맞으면 `other` — 억지로 맞추면 집계가 오염된다.

### 관점 선별 근거 (Tier 0/1)

9개를 다 올리면 Tier 0 이 Tier 2 가 되어 계층이 무의미해진다. 손실과 Lead 비용 두 축으로 갈랐다.

| 관점 | 판정 | 근거 |
|---|---|---|
| Concurrency Safety | **상시 (Level 1)** | 작은 diff 에서도 손실이 크고, 트리거 스캔은 비용이 낮다 |
| Refactoring Completeness | 조건부 | diff 밖을 보는 유일한 축이나 리팩토링이 아니면 무의미 |
| Dependency Impact | 조건부 | import·DI 변경 시에만 의미 |
| Extensibility · Over-Engineering | **Tier 2 유지 ⚠️ provisional** | 작은 변경에서 우선순위가 낮고 판단 비용이 높다. ⛔ 단 `modules/review-structural-axes.md` 의 구조 축(대안 ≥2·스레드 가정·public API 모양)이 이미 일부를 커버한다 — **관점 이름을 세어 '빠졌다'고 한 것이지 질문 커버리지를 분석한 것이 아니다.** N 누적까지 잠정 |

### 축이 실제로 배선됐는지 검사

각 축은 아래 6개가 **전부** 있어야 한다. 표가 채워졌는지만 보면 placeholder 도 통과한다.

`trigger`(무엇이 발화시키나) · `owner`(누가 보나) · `input`(무엇을 읽나) · `output`(어느 필드로 나오나) · `fallback`(owner 부재 시) · `fixture`(발화를 증명하는 회귀 자료)

⛔ **조건부 발화를 유지한다.** 축을 늘리면 오탐이 는다 — 내부 관측에서 한 축을 11곳에 적용해 9곳이 발화했으나 진짜 결함은 1곳이었다. Lead 에게 20건 넘게 도착하는 문제도 별도로 기록돼 있다.

## Tier-Adaptive Evidence

> ⛔ **canonical set** — 수집 항목의 정본 목록이다. 행 수가 아니라 **ID 집합**으로 대조한다. 행만 세면 빠진 항목 대신 중복이 들어가도 통과한다.

**evidence 10종**

| ID | Tier 0 | Tier 1 | Tier 2 | Tier 3 | 조건부 발화 |
|---|:---:|:---:|:---:|:---:|---|
| `requirements` | ✓ | ✓ | ✓ | ✓ | 상시 |
| `old-new-pairs` | ✓ | ✓ | ✓ | ✓ | 상시 |
| `base-behavior` | ✓ | ✓ | ✓ | ✓ | 상시 |
| `base-patterns` | — | ✓ | ✓ | ✓ | — |
| `producer-consumer` | — | — | ✓ | ✓ | — |
| `convention-samples` | — | — | ✓ | ✓ | — |
| `caller-analysis` | ⊕ | ⊕ | ⊕ | ✓ | init·DI·초기화 경로 · class init · willSet/didSet 변경 |
| `semantic-mapping` | ⊕ | ⊕ | ⊕ | ✓ | 리팩토링·치환·마이그레이션 |
| `deletion-verification` | ⊕ | ⊕ | ⊕ | ✓ | 심볼·함수 제거 |
| `open-observations` | ⊕ | ⊕ | ✓ | ✓ | Lead 미판정 관찰 — Gather 중 눈으로 보고 그 자리에서 판정하지 못한 이상 신호를 **인용 + 관측**으로만 적는다(F-105 · 절차 `modules/evidence-collection.md` §g). Tier 2/3 은 렌즈 입력이라 없으면 skipped 에 `- open-observations: 미판정 관찰 없음` |

`✓` 상시 · `⊕` 조건부 · `—` 미수집

⛔ **이 표는 기계가 읽는다** — `scripts/check_evidence_slots.py` 가 머리 줄의 `ID` · `Tier N` 열과 `✓` 표기를 파싱해 요구 슬롯을 정한다. 열 이름이나 표기를 바꾸면 그 검사기의 self-test(`table-tier1`)가 먼저 깨진다.

⛔ **`deletion-verification` 은 이 표에 없었다** — `skills/fz-peer-review/SKILL.md` § Code Evidence Collection 에는 있는데 여기 열이 빠져 SSOT 가 갈라져 있었다. 두 곳의 ID 집합이 같아야 한다.

⛔ **Tier 0/1 의 상시 3종은 축소 대상이 아니다.** 이미 최소다 — 여기서 더 줄이면 origin 판정 근거가 사라진다.

⭐ **조건부는 Tier 0/1 에도 열려 있다.** C2 가 Refactoring Completeness · Dependency Impact 를 Tier 0/1 조건부 관점으로 올렸는데, 그 관점은 위 `⊕` 3종을 입력으로 요구한다. **관점만 켜고 입력을 막으면 부분 분석이 된다.**

⛔ **신호가 애매하면 켠다.** 과수집은 시간을 쓰고 누락은 판정을 망친다 — 비용이 대칭이 아니다.

⛔ **스킵은 기록한다.** 무엇을 건너뛰었는지 리포트에 남기지 않으면 "수집했는데 없었다"와 "안 봤다"를 구별할 수 없다.

> evidence 수집 절차 본문: `modules/evidence-collection.md` 참조. Tier-adaptive는 본 모듈 단일 정의.

---

## 비용 · 소요 기록 (모든 Tier)

실행마다 모드 · 소요는 `scripts/run_metrics.py` 행(start · end — `modules/mode-gate.md` § 기록)이 남기고, 토큰 · 비용은 `scripts/fz_telemetry_report.py` 가 트랜스크립트 usage × 단가로 집계한다. Lead 가 손으로 쓰는 비용 파일은 없다.

---

## Tier 2: Lite — 실행 시퀀스

> ⛔ **standalone Agent() 금지** — Gather 의 evidence 수집과 Analyze는 `workflows/peer-review.js` Workflow가 소유한다 (결정적 스크립트, P2P SendMessage 없음). `SKILL.md` Boundaries와 동일 지시.

```
0. Lead: 준비 — cp {플러그인 루트}/workflows/peer-review.js {WORK_DIR}/peer-review.js && cmp -s {플러그인 루트}/workflows/peer-review.js {WORK_DIR}/peer-review.js   // §12 0단계(매 호출 · 경로 판정과 self-contained 확인 포함) — exit 0 일 때만 1 · 비0 이면 L4
1. Lead: Workflow({ scriptPath: '{WORK_DIR}/peer-review.js',   // ⛔ 거부 시 정본 = guides/skill-authoring.md §12 우회 계약 (SOLO 폴백 아님)
                    args: { diffPath, intentContext, evidencePaths, basePath, deep: false,
                            structuralContext, effort } })   // ⛔ 누락 시 에러 없이 구조 축이 꺼진다 · effort = mode-gate.json 의 effort.value(lead-effort — null 이면 뺀다)
2. 스크립트: Stage1 3-병렬 (review-arch / review-quality / review-correctness — 전부 opus)
             → parallelWithRetry (null 항목 1회 순차 재시도 = rate-limit 폴백 계약)
3. Lead: GPT challenger ×1 — § GPT Analyze 호출  (out-of-band — ⛔ 스크립트 내 cross-provider 스폰 금지)
3.5 Lead: launch smoke (F-366 · Workflow 와 병렬 가능 · 인자는 Tier 1 Analyze 와 같다)
     python3 "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/launch_smoke.py" --risk "${WORK_DIR}/risk.json" --rule "${WORK_DIR}/rules/rules.json" --repo {head 트리} --expect-head {headRefOid} --out "${WORK_DIR}/launch-smoke.md"
3.6 Lead: PR 테스트 실행 (F-580 · Workflow 와 병렬 가능 · 방법은 Tier 1 Analyze 와 같다) — risk.json pr_tests 가 비지 않으면 그 스위트만 · 결과 한 줄을 review.json testRun
4. 반환 { mode:'workflow', tier:2, reviews, issues, metrics } → Lead 단순 병합 (Matrix 미투표)
4.5 Lead: 심볼 도구 점검 — python3 "${FZ_PLUGIN_ROOT}/scripts/fz_wf_metrics.py" --mcp-audit --wf {runId 폴더명} --tools-md "${WORK_DIR}/evidence/tools.md"   // exit 1 · 2 는 통과 아님 · 낱말마다 할 일 modules/symbol-tools-audit.md
5. Lead: Deliver 전 — python3 "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/launch_smoke.py" --check-report "${WORK_DIR}/review-report.md" --smoke "${WORK_DIR}/launch-smoke.md"   // exit 1 이면 요약 줄을 review.json launchSmoke 에 넣고 다시 렌더
   + python3 "${FZ_PLUGIN_ROOT}/scripts/check_evidence_slots.py" "${WORK_DIR}" --test-run --tier {Tier}   // exit 1 이면 testRun 또는 skipped test-run · 2 는 판정 불가(통과 아님)
```

⛔ **Tier 2 반환 계약 — 트리거 발화 여부로 필드가 달라진다** (D1):

| 필드 | 미발화 (3-call) | 발화 (5-call) | Tier 3 |
|---|:---:|:---:|:---:|
| `stage2Ran` | `false` | `true` | `true`/`false` |
| `stage2Trigger` | ✓ (판정 근거) | ✓ | ✓ |
| `crossVerdict`·`crossNote` | — | ✓ | ✓ |
| `crossSeverity` | — | ✓ (조정 제안) | — |
| `crossAdjustments` | — | ✓ | ✓ |
| `finalSeverity`·`counterVerdict` | — | — | ✓ (Stage 3) |

⛔ Tier 2 는 발화해도 **`finalSeverity` 를 만들지 않는다.** 교차 조정은 `crossSeverity` 에 **제안으로** 싣고 최종 판정은 Lead 병합 계약이 한다 — Tier 2 미투표(Wave 4 확정)를 스크립트가 지키는 방식이다.
⛔ `stage2Ran` 은 **조용한 off 방어**다. 필드가 없으면 트리거가 안 걸린 것인지 스크립트가 옛 버전인지 구별할 수 없다. 미발화 경로의 `severity`·교차·DA 열 표기와 병합 중단 규칙은 정본을 따른다 (정본: `modules/peer-review-gates.md` § MergeContract § 9 — Confidence Matrix 생성 여부 포함).

에이전트 브리프는 스크립트가 조립한다 (OVERRIDE 블록 + TARGET). Lead가 args로 넘길 것:
- `diffPath` / `basePath`(base 원본 prefetch — 에이전트가 요청하지 않는다) / `evidencePaths`
- `structuralContext` — `modules/review-structural-axes.md` §3(축 5개)+§4(경계 문구)+§6(craft 축 — 이 스킬 기본)을 Read해 담는다. **arch 렌즈에만 주입**되고 optional이므로, 빠뜨리면 `mode:'workflow'`가 정상 반환되면서 구조 판정만 0건이 된다
- [Mapping] `evidence/semantic-mapping.md` 존재 시 워커가 raw source + atom table을 직접 read (Lead 요약 금지, v4.4.0)

---

## Tier 3: Full (--deep) — 추가 시퀀스

같은 스크립트를 `deep: true`로 호출하면 Stage2·3이 이어진다 (총 6 call).

```
Stage 1: 3-병렬 독립 분석 (Round 1 독립성 — 피어 데이터 미주입)
Stage 2: arch ↔ quality id-기반 교차 severity 조정 (correctness 불참)
         false_positive 판정은 실측 인용 필수
Stage 3: review-counter DA — issues 반론 + strengths 도전
→ 반환 { …, crossAdjustments, strengthChallenges, distribution } → Lead가 Matrix에 반영
→ Lead: GPT DA ×1 추가 — kind `peer-da`(`gpt-call.sh peer-da --cd "$(cat "${WORK_DIR}/pr-tree.txt")" --out "${WORK_DIR}/gpt-da-result.json" --prompt-file …` — challenger 결과를 덮지 않는다). 프롬프트는 `modules/fz-gpt-subcommands-aux.md` § final 의 DA 모드 형태(이슈 목록 · agree|challenge|supplement|reverse), 역할 · `gpt_peer_review_schema` 는 kind 가 정한다
```

> SendMessage 실시간 멀티턴 수렴은 **고정 1-pass 교차로 대체**됐다 (충실도 trade-off — 은폐하지 않고 명시). 라운드 의미론은 `workflows/review-live.js` 가 구현한다.

---

## GPT Analyze 호출

> 정문 `scripts/gpt-call.sh <kind>` 호출 계약 · 역할 스킬 3-Tier 디스커버리: `modules/cross-validation.md` 참조. 모델·effort 는 호출에 적지 않는다 — 정본 `modules/gpt-strategy.md` § 모델·effort 선택.

GPT challenger 프롬프트에 필수 포함:
- Origin Classification(regression/pre-existing/improvement)
- Inheritance Chain(base class init/willSet 변경 시 subclass 검색)
- `schemas/gpt_peer_review_schema.json` 스키마 사용
- 판정받을 발견 목록(id 포함 — Tier 1 은 Lead 분석 결과) — `challenges[]` 의 `target_issue_id` 대상이다. 발견이 0건이면 목록 파일에 `(없음 — Lead 발견 0건)` 한 줄을 쓴다(빈 파일은 채움 누락으로 보고 멈춘다 — 빈 `challenges` 가 조용히 통과하지 않게)

호출 — Tier 1 · 2 · 3 challenger 공통 한 형태다(kind `peer-challenger` — 정문이 부르는 래퍼가 stdin 을 닫고 git repo 밖 실행 플래그를 붙인다 — 래퍼 직접 호출 금지):

```bash
# 옛 `--sandbox read-only` 는 래퍼가 모든 호출에 강제하는 `sandbox_mode="read-only"` 로 대체된다.
# --cd WORK_DIR(Tier 1·2·3 공통): GPT 작업 디렉터리를 diff · evidence 가 있는 WORK_DIR 로 둔다 — 현재 브랜치 ≠ PR head 인 레포 작업 트리를 기준으로 읽지 않게.
#   cwd 에 레포 규칙 파일이 없으므로 규칙 원문 색인을 evidence 파일에 넣는다. 크기: Tier 1 ~5K(Tier 1 Analyze) · Tier 2/3 는 modules/gpt-strategy.md § Diff 크기 적응 전략
# Lead 가 **파일로** 쓴다: challenger-findings.md(발견 목록 — id 포함) · challenger-evidence.md(evidence · 규칙 원문 색인)
# ⛔ 셸 변수로 옮기지 않는다 — 3자 코드(Swift 의 $0 · 백틱)가 따옴표 대입이나 인용 없는 heredoc 안에서 확장된다. 아래처럼 $(cat) 로만 넣는다(치환 결과는 다시 확장되지 않는다)
for f in "${WORK_DIR}/challenger-findings.md" "${WORK_DIR}/challenger-evidence.md"; do
  [ -s "$f" ] || { echo "채움 누락: $f — 0건이면 '(없음 — Lead 발견 0건)' 한 줄" >&2; exit 2; }
done
# challenger 본문은 정문이 래퍼로 주입한다 — 찾지 못하면 kind 의 폴백 지시("아래 인라인 규칙 색인과 evidence 로 …")를 앞에 붙인다
cat > "${WORK_DIR}/gpt-challenger-prompt.txt" <<EOF
아래 PR 변경을 검증하라. 파일을 수정하지 마라(읽기 전용 분석).
- issues[]: evidence 로 독립 발견 — 각 이슈에 Origin Classification(regression/pre-existing/improvement). base class init/willSet 변경이면 subclass 를 찾는다(Inheritance Chain)
- challenges[]: 아래 발견 목록의 각 id 에 agree|challenge|supplement|reverse|abstain 판정과 근거(반박 못 했다고 agree 를 고르지 않는다)
발견 목록(id 포함):
$(cat "${WORK_DIR}/challenger-findings.md")
Evidence(인라인 — 규칙 원문 색인 포함):
$(cat "${WORK_DIR}/challenger-evidence.md")
EOF
"${FZ_PLUGIN_ROOT}/scripts/gpt-call.sh" peer-challenger --cd "${WORK_DIR}" --out "${WORK_DIR}/gpt-challenger-result.json" \
  --prompt-file "${WORK_DIR}/gpt-challenger-prompt.txt"
```

결과: `${WORK_DIR}/gpt-challenger-result.json` — ⛔ exit 10~17 은 측정 실패다("이슈 0건" 아님). 선택 관련 실패(`CHOICE-UNREADABLE` · `CHOICE-SCRIPT-ERROR` · 모델·effort 거부 12)는 정본 `modules/gpt-strategy.md` § 모델·effort 선택, Tier 별 강등은 `skills/fz-peer-review/SKILL.md` § 에러 대응 의 GPT 실패 규칙이다 · ⛔ exit 18(`GPT-OFF` — 사용자 선택 · CLI 없음)은 실패가 아니다 — GPT 칸 `[GPT 미사용 — 사유]` · 병합 `--gpt-unavailable` · 강등 · 감쇠 없음(`modules/gpt-strategy.md` § GPT 미사용).

⛔ GPT CLI 를 background 로 직접 부르면 stdin lock — 정문이 부르는 래퍼 `scripts/gpt-exec.sh` 가 `< /dev/null` 로 닫는다(CLI · 래퍼 직접 호출 금지).

---

## Cross-Critique Anti-Sycophancy Rule

> PR 교훈: Sonnet(QUAL-4)이 코드 증거 있는 정답을 제시했으나, Opus(ARCH-1)의 "아키텍처 원칙상" 이론적 주장에 self-reverse. 유일하게 맞는 판단이 탈락.

⛔ **코드 증거 없이 피어의 이론적 주장에 self-reverse 금지.**

- challenge/reverse 시 **코드 증거** (file:line + 실제 코드) 필수
- 자신의 finding 철회는 피어가 **caller 코드 또는 convention 증거**를 제시한 경우에만
- "아키텍처 원칙상 X" (이론) vs "호출 구조를 보면 Y" (실증) → 실증 우선

```
BAD: ARCH-1 "DIP 위반" → QUAL-4 "맞습니다, 철회합니다" (증거 없는 동조)
GOOD: ARCH-1 "DIP 위반" → QUAL-4 "caller-analysis.md를 보면 default 없는 쪽이
      오히려 ViewModel에서 더 많은 concrete 타입을 참조합니다" (증거 기반 보완)
```

### GPT Devil's Advocate (공통, 1회 추가 호출)

DA 사전 검증: 현재 브랜치 ≠ PR head이면 "diff 기준" 경고 삽입. reverse 판정은 `git show pr-{PR}:{file}`로 교차 확인.

DA 판정:
- `agree` → flagged_by 추가
- `challenge` → confidence -20%
- `supplement` → 보완
- `reverse` → ⛔ **EXCLUDE 아님.** `question` 으로 전환하고 판별 oracle 을 적는다
  (정본: `modules/peer-review-gates.md` § MergeContract § 6). 이종 검증에 삭제 권한을 주면
  코드로 결판나지 않는 사안이 조용히 사라진다. reverse 시 PR 브랜치 코드로 교차 확인.

---

## 타임아웃 + 폴백

에이전트별 타임아웃 수치(review-arch/quality 5분, GPT 3분, 전체 15분)는 **운영 목표이지 배선이 아니다** — `workflows/peer-review.js`에 timeout 구현이 없다(grep 0건). 스톨은 Lead가 관측해 판단한다.
타임아웃 항목은 `parallelWithRetry`가 1회 순차 재시도하고, 그래도 null이면 `reviews`에서 제외된다 — ⛔ `agent_status` 필드는 `PeerReviewSchema`에 없으므로 Lead 보정 대상이 아니다.
폴백 체인: Tier 3→2→1→0 자동 전환.
