# Peer Review — 인라인 앵커 게시

> `skills/fz-peer-review/SKILL.md` Deliver 단계에서 참조. `--post` 시 발동.
> 발견을 PR 대화창이 아니라 **코드 라인 옆**(Files changed 탭)에 붙여, 리뷰어가 코드를 보면서 지적을 읽게 한다.

## 목차

- [1. 왜 인라인인가](#1-왜-인라인인가)
- [2. 사전 조건](#2-사전-조건)
- [3. 게시 7단계](#3-게시-7단계)
- [4. 게시 전 확인 게이트](#4-게시-전-확인-게이트)
- [5. 앵커 불가 항목 처리](#5-앵커-불가-항목-처리)
- [6. 다지점 결함 분할](#6-다지점-결함-분할-ssot)
- [7. 실패 대응](#7-실패-대응)
- [8. Few-shot](#8-few-shot)

---

## 1. 왜 인라인인가

GitHub에는 코멘트를 다는 자리가 둘이다.

```
① PR 대화창 (Conversation)     — gh pr comment. 한 덩어리. 코드가 안 보인다
② 코드 라인 옆 (Files changed) — 그 줄이 하이라이트되고 코드와 나란히 보인다
```

①만 쓰면 리포트에 `CheckoutEngine.swift:172-198`이라 적어도 리뷰어가 **직접 파일을 열어 그 줄을 찾아가야** 한다. 지적의 근거가 코드인데 코드에서 멀어지면 확인 비용이 리뷰어에게 전가된다.

## 2. 사전 조건

| 항목 | 확인 |
|------|------|
| `gh auth status` | 실패 시 게시 불가 — 리포트 파일 산출까지만 하고 사용자에게 안내 |
| PR head SHA · 상태 | 게시 직전 `gh pr view {N} --json state,reviewDecision,headRefOid` → `headRefOid` 가 payload `commit_id` |
| diff 파일 | Gather에서 만든 `${WORK_DIR}/diff.patch` |
| PR 상태 · 새 리뷰 (F-905) | 위 `state` 와 `bash "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/gather.sh" --work-dir "${WORK_DIR}" --target {N} --threads-only`(앞 수집 뒤 새 리뷰 · 스레드 · 진행 중 봇을 줄로 낸다). `state` 가 MERGED · CLOSED 이거나 새 리뷰 · 스레드가 있으면 게시하지 않고 AskUserQuestion 으로 묻는다 — 머지된 PR 에 APPROVE · '이번에 함께 다룰지' 문구가 나가지 않게. 재수집 실패(exit 4)도 묻는다 |
| head ≠ 리뷰 대상 (F-798) | `headRefOid` ≠ review.json `target.sha` 면 render `--head-sha` 가 거부한다(F-068). ① `gh pr diff {N} > "${WORK_DIR}/diff-<새 head 7자>.patch"` 뒤 `python3 "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/retarget_review.py" --review "${WORK_DIR}/review.json" --old "${WORK_DIR}/diff.patch" --new <새 diff>`(부모 PR 이 머지돼 base 가 움직였으면 `--repo · --old-head · --new-head · --old-base · --new-base` 를 더한다) — 코멘트 파일의 diff(`index` · `@@` 줄 제외)와 hunk 머리를 대조한다 ② exit 1 이면 리뷰를 새 head 로 다시 돈다 · exit 0 이면 '새 변경분' 파일을 Lead 가 읽고 사용자에게 '새 head 로 게시' 를 묻는다 ③ `fetch_pr_refs.sh` → `review_merge.py --diff <GPT 가 본 diff> --sha <새 head>`(근거 트리만 새 head — diff 를 바꾸면 stale 거부) → review.json `target` · 근거 `@sha` 를 새 head 로 → `render_review.py --diff <새 diff> --head-sha <새 head>` → 게시 |

## 3. 게시 7단계

```
1. 앵커 계산   skills/fz-peer-review/scripts/diff_anchors.py 실행
2. 구간 선택   겹치는 hunk가 복수면 Lead가 논지 구간을 고른다 (의미 판단)
3. 대체 처리   non_anchorable → 본문 코드 인용 (5절)
4. payload 조립
5. 확인 게이트 (4절 — 조건 해당 시에만 차단)
6. 게시 실행
7. 착지 검증
```

### 1) 앵커 계산

```bash
python3 skills/fz-peer-review/scripts/diff_anchors.py \
  --diff "${WORK_DIR}/diff.patch" \
  --targets '[{"path":"CheckoutEngine.swift","start":172,"end":198,"side":"RIGHT"},
              {"path":"Old.swift","start":40,"end":52,"side":"LEFT"}]'
```

반환은 `anchorable[]`(각 항목에 `side` 포함) + `non_anchorable[]`.

- `side`는 target마다 지정한다. **생략 시 `RIGHT`**(변경 후 코드). 삭제된 코드를 지적하려면 `LEFT`
- `non_anchorable[].reason`: `outside_diff`(해당 side에 hunk는 있으나 구간이 밖) · `no_hunks_on_side`(그 side에 hunk 자체가 없음 — 예: 신규 파일의 LEFT) · `path_not_in_diff` · `ambiguous_path`

계약과 테스트 케이스: `skills/fz-peer-review/references/test-spec.md` "인라인 앵커 계산"

### 2) 구간 선택 — 스크립트가 고르지 않는 이유

GitHub는 `start_line`~`line`이 **같은 hunk 안**일 것을 요구한다. 지적 구간이 hunk 경계를 넘으면 스크립트는 겹치는 후보를 **모두** 돌려준다.

```
지적:  CartSummaryView.swift 92-105
hunk:  89-96 / 101-109          ← 97-100이 미변경이라 갈라짐
반환:  [92-96, 101-105]          ← 둘 다
```

어느 쪽이 논지인지는 코드 의미 판단이라 Lead가 고른다. 스크립트가 임의로 첫 구간을 고르면 논지와 다른 줄에 코멘트가 달린다.

### 4) payload 조립

> ⊕ 큐레이션한 리뷰(review.json 에 `excluded`)면 payload 의 `comments` 는 `issues[]` 뿐이다 — E5 답글 초안은 payload 밖(pr-comments.md 끝)이고 기존 스레드에 따로 단다.

```json
{
  "commit_id": "<PR head SHA>",
  "event": "COMMENT",
  "body": "<review-report.md 전문>",
  "comments": [
    { "path": "Packages/.../CheckoutEngine.swift",
      "start_line": 172, "start_side": "RIGHT",
      "line": 198,       "side": "RIGHT",
      "body": "<이슈 본문 — pr-comments.md 톤>" },

    { "path": "Packages/.../CheckoutEngine.swift",
      "line": 44, "side": "RIGHT",
      "body": "<단일 줄은 start_* 생략>" }
  ]
}
```

⛔ **다중 라인은 `start_side`가 짝으로 필요하다.** `start_line`만 넣고 `start_side`를 빠뜨리면 HTTP 422로 **리뷰 전체가 게시되지 않는다**.

| 형태 | 넣을 필드 |
|------|----------|
| 다중 라인 | `start_line` + `start_side` + `line` + `side` (**4개 모두**) |
| 단일 줄 | `line` + `side` (⛔ `start_line`·`start_side` **생략**) |

- `side`/`start_side`: `RIGHT`=변경 후 / `LEFT`=변경 전(삭제된 코드 지적)
- 스크립트가 `side`를 그대로 돌려주므로 `anchorable[].side`를 두 필드에 함께 넣는다 (한 구간이 side를 섞을 수는 없다)

> ⛔ **top-level `body`에는 `review-report.md` 전문을 넣는다** — 요약이 아니다. 인라인 전환 이전의 `--post`는 `gh pr comment`로 리포트 전문을 대화창에 올렸다. 인라인만 달고 `body`를 요약으로 줄이면 **Confidence Matrix(생성 경로는 `modules/peer-review-gates.md` § MergeContract § 9)·origin 보정 근거·긍정적 측면이 PR에서 사라지는 회귀**가 된다. 리뷰 body는 리뷰 헤더로 남으므로 전문을 담기에 적절하다(GitHub 상한 65,536자 — 초과 시에만 Matrix(있는 경로에 한한다)를 남기고 이슈 상세를 인라인에 위임).

### 6) 게시 실행

게시와 review id 캡처는 아래 7) 블록의 POST 한 번이다 — 따로 POST 하지 않는다(같은 POST 를 두 번 부르면 리뷰가 두 번 달린다 · 셸 변수가 Bash 호출 사이에 이어진다는 보장이 없어 POST 와 착지 검증을 한 블록에 둔다).

> ⛔ 게시 POST 는 쓰기라 `SKILL.md` frontmatter `allowed-tools` 로 사전 승인하지 않는다 — 권한 프롬프트를 거친다. gh 는 조회 꼴(`gh auth status` · `gh pr view`)만 사전 승인한다. 게시 경로는 `gh api` 하나다 — GitHub 리뷰 API 의 `comments[]` 에 `start_line`·`start_side`·`side` 를 넣어야 범위 하이라이트·LEFT 앵커가 된다. `comments[]` 를 `{path,line,body}` / `{path,position,body}` 두 형태로만 받는 MCP 리뷰 도구로는 **범위 하이라이트와 LEFT 앵커가 불가능**하다.

### 7) 착지 검증 — ⛔ **방금 만든 리뷰만** 대조한다

게시했다고 원하는 줄에 달린 것은 아니다. 재조회해서 대조하되, **PR 전체 코멘트를 조회하면 안 된다** — 기존 코멘트를 새 것으로 오인하고, 실패 시 삭제 대상도 특정할 수 없다(기존 코멘트가 많은 PR 일수록 그렇다).

```bash
# 6단계 게시 — 이 POST 한 번의 응답에서 review id 를 잡는다(따로 POST 하지 않는다)
REVIEW_ID=$(gh api repos/{owner}/{repo}/pulls/{N}/reviews -X POST \
              --input payload.json --jq '.id')

# 판정만 한다(삭제·재게시 없음) — 그 리뷰의 코멘트 id 를 모으고, id 마다 개별 조회해 payload 와 대조한다
python3 "${FZ_PLUGIN_ROOT}/skills/fz-peer-review/scripts/verify_landing.py" --payload payload.json --pr {N} --review-id "$REVIEW_ID"
```

`verify_landing.py` 는 세 호출을 나눈다. ① 리뷰 하위 컬렉션(`/pulls/{N}/reviews/{id}/comments`)에서는 **id 만** 모은다 — 이 응답은 `line`·`side`·`start_*` 를 null 로 주고 `position`·`diff_hunk` 만 채울 수 있다(F-150 · F-256 · F-282, 실측 3회). ② 필드 대조는 id 마다 개별 조회(`/pulls/comments/{id}`)한 값으로만 한다. 짝은 코멘트 본문으로 맞추고(렌더 경로는 본문에 `<!-- fz-review:ID -->` 표지가 있다), payload 항목마다 넷 중 하나로 판정한다. 개수도 함께 본다 — 짝 없는 코멘트는 `unpaired` 로 따로 나온다. ③ 리뷰 자체(`/pulls/{N}/reviews/{id}`)를 한 번 조회해 payload 의 `event` · 본문 · `commit_id` 와 대조한다 — 인라인 0건이어도 돈다(코멘트가 없으면 이 대조가 유일한 착지 확인이다).

| 판정 | 조건 | 대응 |
|------|------|------|
| `OK` | payload 에 넣은 앵커 필드(`path`·`line`·`side`, 다중 라인이면 `start_line`·`start_side` 도)가 조회 값과 모두 같다 | 끝 |
| `MISMATCH` | 그 필드가 모두 non-null 인데 하나라도 다르다 — 다른 파일·다른 줄로 **확정** | 사용자에게 보이고 **확인받은 뒤에만** 삭제(`gh api -X DELETE repos/{o}/{r}/pulls/comments/{id}`)·재게시 |
| `UNVERIFIED` | 그 필드 중 null 이 있다 · 개별 조회 실패 · 짝을 확정 못 했다 · 하위 컬렉션이 id 0건이다(측정 실패를 먼저 의심) · head 가 움직였는데 응답 `original_commit_id` 가 payload `commit_id` 와 다르다(게시 시점 위치를 확인할 수 없다) | ⛔ **삭제·재게시 금지** — 판정 그대로 사용자에게 보고한다 |
| `MISSING` | 이 리뷰의 id 를 전부 조회했는데 본문이 같은 코멘트가 없다 | 사용자 확인 뒤 그 항목만 재게시 |

- 단일 줄 코멘트는 `start_line`·`start_side` 를 보내지 않으므로 응답의 두 값이 null 이어도 `OK` 다
- ⛔ null 은 "값이 다르다" 가 아니라 "이 응답이 그 값을 주지 않았다" 일 수 있다 — null 을 불일치로 읽고 지우면 정상 게시가 사라지고 알림이 두 번 간다. 삭제는 되돌릴 수 없다
- POST 와 조회 사이 PR head 가 움직이면 두 경우다(payload 최상위 `commit_id` = 게시 시점 head 로 가른다). ① 코멘트가 outdated 가 되면 `line` 은 null 이고 `original_line` 만 남는다 → `UNVERIFIED`. ② 코멘트가 새 head 로 이월되면 `line` 이 다시 매겨지고 `commit_id` 가 전진한다 → 응답 `original_commit_id` 가 payload `commit_id` 와 같을 때만 `line`·`start_line` 을 `original_line`·`original_start_line` 과, `path`·`side`·`start_side` 는 현재 값과 대조해 `OK`/`MISMATCH`, 같지 않으면 `UNVERIFIED`. 다시 매긴 `line` 을 게시값과 바로 비교해 `MISMATCH` 로 확정하지 않는다. payload 에 `commit_id` 가 없으면 이월을 가르지 못해 현재 값으로 대조한다 [미검증: 실 GitHub 가 이월 코멘트의 `line` 을 다시 매기는지 — 실 API UNRUN]
- 리뷰 자체 대조(③)는 보고 JSON 의 `review` 에 따로 나온다(`counts` 에 넣지 않는다). state 는 `event` 이름을 바꿔 대조한다(`COMMENT`→`COMMENTED` · `APPROVE`→`APPROVED` · `REQUEST_CHANGES`→`CHANGES_REQUESTED`) · 본문은 줄 끝 공백 · CRLF 를 정규화해 대조한다. 셋 중 하나라도 다르면 `UNVERIFIED` 다 — 지우지도 다시 올리지도 않고 사용자에게 보고한다. payload 에 `event` 가 없으면 GitHub 은 제출되지 않은 `PENDING` 리뷰를 만든다 — 리뷰가 `PENDING` 이면 판정 `PENDING`(불일치가 아니라 미제출 — 다시 POST 하지 않고 사용자에게 보고)이다
- exit: 0 전건 `OK` 이고 리뷰 자체도 `OK`(event · 본문 · commit 일치 — 인라인 0건 포함) · 1 `OK` 아닌 항목이 있다 · 짝 없는 코멘트(`unpaired`)가 있다 · 리뷰 자체가 `UNVERIFIED` · `PENDING` 이다 · 2 판정 불가(gh 부재 · 리뷰 조회 실패 · 하위 컬렉션 조회 실패 · payload 읽기 실패 · review id 비정상 — ⛔ 통과 아님)

## 4. 게시 전 확인 게이트

**미리보기는 항상 출력한다** — 어느 파일 어느 줄에 몇 건이 달릴지, event 종류, 본문 인용으로 대체된 항목. 여기에는 승인 요구가 붙지 않는다.

**아래 셋 중 하나라도 해당하면 AskUserQuestion으로 승인받은 뒤 게시한다.**

| # | 조건 | 이유 |
|---|------|------|
| (a) | `event ≠ COMMENT` | `REQUEST_CHANGES`는 **머지 블로킹**, `APPROVE`는 승인 행위. `--post`가 위임한 범위를 넘는다 |
| (b) | `non_anchorable`이 있어 본문 인용으로 대체됨 | 지적이 사용자가 기대한 위치에 안 달린다 |
| (c) | 겹치는 hunk가 복수여서 Lead가 구간을 골랐음 | 선택이 논지와 다를 수 있다. 어느 구간을 왜 골랐는지 보여준다 |

원칙: `--post`는 **"COMMENT를 단다"는 승인**이다. 그 범위 안이면 확인 없이 진행하고, 넘어서는 결과만 되묻는다.

| event | 결과 |
|-------|------|
| `COMMENT` | 의견만. 머지를 막지 않음 |
| `REQUEST_CHANGES` | 변경 요청. **머지 블로킹** |
| `APPROVE` | 승인 |

## 5. 앵커 불가 항목 처리

diff 밖(변경되지 않은 줄)은 인라인이 **불가능**하다. 그 지적은 **관련 코멘트 본문에 코드블록으로 인용**하고 출처를 `file:line`으로 밝힌다.

````markdown
관련 코드가 이 PR의 diff 밖이라 인라인으로 달지 못해 인용합니다.

`CheckoutContext.swift:61-74`
```swift
// 해당 코드
```
````

**변형 — 원인 지점 앵커**: diff 밖 줄의 문제를 일으킨 원인이 diff 안에 있으면 그 원인 줄에 인라인으로 단다 — 지적이 고칠 자리 옆에 붙는다. diff 밖 줄의 코드블록 인용은 그대로 본문에 넣는다(두 규정은 배타가 아니다 · F-073).

> **파일 단위 코멘트를 쓰지 않는 이유**: `subject_type: "file"`은 `POST /pulls/{N}/comments`(개별 코멘트 생성) 전용이고, 우리가 쓰는 `POST /pulls/{N}/reviews`의 `comments[]`에는 **없다**. 별도 엔드포인트로 2차 호출하면 PR 타임라인이 "리뷰 1건 + 독립 코멘트 N건"으로 갈라지고, 부분 실패 시 절반만 게시된 상태가 남는다. 리뷰는 한 건으로 유지한다.

## 6. 다지점 결함 분할 (SSOT)

> 결함 하나가 여러 파일에 걸칠 때의 분할 규칙은 **이 절이 단일 출처**다. 서술 형태 문서는 이 절을 가리키기만 한다.

결함 하나가 N개 지점에 걸치면 `[1/N]…[N/N]`으로 나눠 **각 지점에 따로 앵커**하고, 본문에서 서로를 참조한다.

```
[1/4] CheckoutEngine.swift:172   — 자동 재결제 트리거. → [2/4]에서 취소됨
[2/4] CheckoutSession.swift:49   — 취소 지점
[3/4] CartSummaryView.swift:92   — 복구 경로 부재 ①
[4/4] PaymentController.swift:53 — 복구 경로 부재 ②
```

- 번호는 **인과 순서**를 따른다(발생 → 전파 → 결과). 파일 알파벳 순이 아니다
- 각 조각이 자기 지점의 코드만으로 읽히게 쓰되, 전체 논지는 `[1/N]`에 둔다
- 지점이 2개면 분할하지 않고 한 코멘트에 다른 지점을 인용한다 — 분할 자체가 비용이다

## 7. 실패 대응

| 증상 | 원인 | 대응 |
|------|------|------|
| HTTP 422 `line must be part of the diff` | 앵커 대상이 diff 밖 | 스크립트가 사전에 걸러야 한다. 발생 시 해당 항목을 `non_anchorable`로 되돌리고 5절 처리 |
| HTTP 422 `start_line must be part of the same hunk` | 구간이 hunk 경계를 넘음 | 2절 재수행 — 후보 중 하나를 고른다 |
| HTTP 404 | `commit_id`가 PR head와 불일치 | head SHA 재조회 후 재시도 |
| `gh: command not found` | gh CLI 미설치 | 게시 중단. 리포트 파일 경로만 안내 |

## 8. Few-shot

```
BAD: 지적 구간 92-105를 그대로 payload에 넣는다
     → 97-100이 미변경이라 hunk가 갈라져 있음 → HTTP 422 → 게시 전체 실패

GOOD: diff_anchors.py → [92-96, 101-105] 두 후보 확인
     → 논지(조기 return 3종)는 92-96 → 그 구간으로 앵커
     → 겹치는 hunk 복수였으므로 확인 게이트 (c) 발동 → 선택 근거와 함께 사용자 확인
```

```
BAD: 게시 후 "달렸습니다" 보고
     → 엉뚱한 줄에 달렸어도 모른다

GOOD: POST 응답의 review id 캡처 → verify_landing.py
     → /pulls/{N}/reviews/{id}/comments 에서는 id 만 모은다 (이 응답의 line·side 는 null 일 수 있다)
     → id 마다 /pulls/comments/{id} 조회 → payload와 필드 대조 → OK · MISMATCH · UNVERIFIED · MISSING
     → 리뷰 자체 /pulls/{N}/reviews/{id} 조회 1회 → event · 본문 · commit_id 대조 (인라인 0건이어도 돈다)
     (⛔ /pulls/{N}/comments 전체 조회 금지 — 기존 코멘트와 구분 불가)
     → UNVERIFIED 는 지우지도 다시 올리지도 않고 보고 · MISMATCH 삭제·재게시는 사용자 확인 뒤
```

```
BAD: diff 밖 지적을 인라인으로 시도 → 422 → 리뷰 전체 게시 실패
GOOD: non_anchorable로 분류 → 관련 코멘트 본문에 코드블록 인용 + 출처 명시
     → 확인 게이트 (b) 발동 → 대체 처리된 항목을 사용자에게 보여준 뒤 게시
```
