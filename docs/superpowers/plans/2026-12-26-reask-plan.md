# 되묻기(v4.1) — 실행 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 답을 못 찾았을 때만 설명서에 실제로 있는 낱말을 최대 3개 보여 주고, 고르면 그 낱말로 다시 찾아 답한다. 측정 전에 정한 기준을 넘을 때만 운영에 켠다.

**Architecture:** 후보 낱말을 뽑고 검증하는 일은 새 모듈 `app/answer/reask.py`에 모은다. 서버에는 후보 요청 주소 하나를 더하고, `/api/ask`는 고른 낱말을 다시 검증한 뒤에만 쓴다. 화면의 계산은 `public/js/reask.js`, 그리기는 `public/app.js`에 둔다. 측정 도구 `measure/reask_eval.py`는 운영 코드를 직접 부른다. 모델 이름이 비어 있으면 모두 꺼져 지금 운영과 같다.

**Tech Stack:** Python 3.14, FastAPI, pytest, psycopg 3, OpenAI(`gpt-6-luna`, `text-embedding-3-large`), Neon Postgres + pgvector, Vercel, 순수 HTML·CSS·JS, `node --test`, Playwright

**Spec:** `docs/superpowers/specs/2026-12-26-reask-design.md` (4판, 사용자 승인 (259), SHA-256 `bbbf2844353384008946010e90d813d43292df406cd140bc06a49bec88f6c330`). 실행하는 사람은 설계와 이 계획을 함께 읽는다. 아래에서 "설계 N절"은 이 파일을 가리킨다.

**계획 확인:** 사용자 확인 뒤 채팅 Claude가 지시 블록에 결정 번호를 적는다. ★는 이 계획에서 채팅 Claude가 새로 정한 것이다.

## Global Constraints

- 모델·강도: Opus · high(CLAUDE.md). 검토 서브에이전트만 Opus · xhigh
- 테스트를 먼저 커밋해 실패를 확인한 뒤 구현을 커밋한다. 커밋 범위는 앱 `ask`, 화면 `ui`, 측정 도구 `measure`, 결과 `evaluation`, 문서 `docs`.
- 지시 블록에 적힌 범위의 커밋·push·PR만 한다. 병합은 병합 블록으로만 한다. push 전에 `python scripts/push_check.py`를 돌린다
- 꺼짐이 기본이다. `REASK_MODEL`이 비면 응답·화면·AI 호출 수가 지금 운영과 같다. 운영 환경 변수는 Task 8 전까지 바꾸지 않는다
- 데이터베이스 구조와 데이터는 바꾸지 않는다. 읽기만 한다
- 고정 값(설계 5-2): 넓게 찾는 조각 **20개**, 낱말 **최대 3개**, **2~20자**(빈칸 빼고 셈), 후보 AI 시간 제한 **8초**, 다시 부르지 않음, `store=False`, 모델 `gpt-6-luna`
- 요청문 `reask_v1.txt`는 받은 글자 그대로 넣는다. Task 5의 형식 확인에서만, 채팅 Claude가 준 새 원문으로만 바꿀 수 있다
- 확인되지 않은 낱말은 답변 AI, 추적, 로그, 응답 어디에도 들어가지 않는다
- AI를 부르는 일은 리포트 `docs/평가/reask.md`의 "장부" 표에 줄을 먼저 적고 `check_budget(앞 줄들, 새 예상, cap_usd=0.40)`을 통과한 뒤 실행한다. 잔액은 1달러 이상 남긴다
- 기준 숫자는 아직 정해지지 않았다. 설계 6절의 ★ 숫자는 제안값이다. 코드에 기본값으로 넣지 않는다
- 결과를 보고 다시 돌리지 않는다. 오류로 멈추면 원인을 보고하고 사용자가 정한다
- 사람 문장, 답 글, 설명서 글, 카드 글, 후보 낱말 목록은 보고·커밋 메시지·PR에 넣지 않는다. 이런 원자료는 `measure/out/reask/`(git 밖)에만 두고 해시만 적는다
- 개인정보 시험 값은 누가 봐도 가짜인 값만 쓴다. 테스터 이름은 어디에도 적지 않는다
- 측정 요청은 운영 주소로 보내지 않는다(`measure.load_common.assert_not_production`). 예외는 Task 8의 반영 뒤 확인

## Review Focus

1. 설명서에 없는 낱말을 주소에 직접 넣어 보내는 것(요청문 끼워 넣기 포함) → 그 낱말은 무시하고 보통 질문으로 답하며, 응답에 낱말을 돌려주지 않는다 (Task 2 `test_unverified_term_never_reaches_llm_or_body`)
2. 설명서 글에 줄바꿈이나 보이지 않는 글자(U+FEFF)가 낱말 가운데 끼어 있는 것 → 있는 낱말로 인정한다. 삼성 설명서 PDF 글에서 U+FEFF가 실제로 나왔다 (Task 1 `test_term_matches_across_whitespace_and_bom`)
3. 후보를 찾는 동안 사용자가 새 질문을 보내거나 다른 대화로 옮기는 것 → 늦게 온 후보는 버리고, 새 답과 저장된 대화는 그대로다 (Task 3 `test_late_terms_dropped_after_new_question`, `test_late_terms_dropped_in_other_chat`)
4. 이어지는 질문에서 낱말을 고르는 것 → 검색은 바뀐 질문으로 하되, 말풍선에는 사용자가 쓴 질문이 남는다 (Task 3 `test_pick_after_followup_keeps_original_bubble`)
5. 낱말을 누른 뒤 서버 오류가 나는 것 → 못 찾았다는 안내와 버튼이 남고 다시 누를 수 있다 (Task 3 `test_pick_error_keeps_buttons`)

## 브랜치 전략

| 브랜치 | Task | 내용 |
| --- | --- | --- |
| `docs/reask-plan` | 0 | 전체 틀·설계·계획·개발일지 |
| `feat/reask` | 1~4 | 서버, 화면, 측정 도구(모두 꺼진 상태) |
| `docs/reask-results` | 5~9 | 비교 결과, 결정기록 048·049, 리포트, 기록 |
| `exp/v41-none`, `exp/v41-low` | 5 | 미리보기 배포만(빈 커밋 하나씩, PR 없음, 측정 뒤 사용자 확인을 받고 지움). "한 번에 브랜치 하나"의 명시적 예외 ★ |

---

### Task 0: 설계·계획 넣기 (문서만, AI 비용 0)

**Files:**
- Create: `docs/superpowers/specs/2026-12-26-phase4-frame-design.md`, `docs/superpowers/specs/2026-12-26-reask-design.md`, `docs/superpowers/plans/2026-12-26-reask-plan.md`
- Modify: `.gitattributes`, `docs/개발일지/2026-12-26.md`(없으면 만든다)

- [ ] **Step 1:** 사용자가 전달한 파일의 SHA-256을 지시 블록의 값과 대조한다. 다르면 멈추고 보고한다
- [ ] **Step 2:** 세 문서를 넣고 `.gitattributes`에 `text eol=lf` 줄을 더한다. 스테이지된 내용의 SHA-256이 Step 1과 같은지 보고한다
- [ ] **Step 3:** 개발일지에 "되묻기 설계(v4.1)" 절을 더한다. 사용자 결정은 지시 블록에 적힌 글을 글자 그대로 옮긴다
- [ ] **Step 4:** 커밋 `docs(docs): 4차 전체 틀과 되묻기 설계·계획` → push → PR

### Task 1: 후보 낱말 뽑기와 후보 요청 주소

**Files:**
- Create: `app/answer/reask.py`, `app/answer/prompts/reask_v1.txt`(전달받은 파일)
- Modify: `app/core/config.py`, `app/ask/service.py`, `app/ask/routes.py`, `app/web.py`, `evaluation/run_config.py`, `.env.example`, `.gitattributes`
- Test: `tests/answer/test_reask.py`, `tests/ask/test_terms.py`, `tests/core/test_config.py`, 공개 설정을 이미 시험하는 파일

**Interfaces:**
- Consumes: `prompting._data`, `Chunk`, `refine.py`의 호출 방식(시간 제한·`store=False`·오류 종류만 로그)
- Produces:
  - `Settings`: `reask_model: str = ""`, `reask_reasoning_effort: str = "none"`, `reask_timeout_s: float = 8.0`, `reask_max_output_tokens: int = 1000`★(추론 low의 토큰까지 담으려는 값). 환경 변수는 같은 이름의 대문자. `run_config.PRODUCTION`에 모델 `""`·추론 `"none"`·출력 토큰 1000, `RECORDED`에 시간 제한도 더한다
  - `app/answer/reask.py`
    - `REASK_K = 20`, `MAX_TERMS = 3`, `PROMPT_FILE = "reask_v1.txt"`, `PROMPT_SHA256 = "26e0deb56c0ede1f77a42a0709eb24fd98b4502ed79157efe42ba77bb6ab03c5"`, `prompt_sha256() -> str`
    - `squash(text: str) -> str`: U+FEFF와 모든 빈칸을 뺀 글
    - `valid_term(term: str, question: str, chunks: list[Chunk]) -> bool`: `squash`한 낱말이 2~20자이고, 글자(한글·영문)가 하나 이상 있고, `squash`한 질문에 없고, 조각 하나의 `squash`한 글 안에 있을 때만 참. 대소문자는 구분한다
    - `verify_terms(terms: list[str], question: str, chunks: list[Chunk]) -> tuple[list[str], int]`: (통과한 낱말 최대 3개, 걸러진 수). AI가 낸 순서를 지키고 `squash`가 같은 낱말은 처음 것만 둔다. 화면에 갈 글은 U+FEFF를 빼고 빈칸을 한 칸으로 줄인 것
    - `ReaskResult(terms: list[str], reason: str, dropped: int = 0, usage: dict = {})` — `reason`은 `ok` · `none` · `off` · `blocked` · `timeout` · `api_error` · `not_json`
    - `find_terms(question: str, chunks: list[Chunk], model_name: str, settings: Settings, client=None) -> ReaskResult`. 출력 형식은 strict `json_schema`, 이름 `reask`, 모양 `{"terms": [{"term": string, "chunk_id": integer}]}`. 사용자 메시지는 `build_messages`와 같은 `<chunks>…</chunks>`와 `<question>…</question>`
    - `pick_chunks(chunks: list[Chunk], term: str, k: int) -> list[Chunk]`: 낱말이 든 조각을 순위대로 먼저, 모자라면 나머지를 순위대로 채워 k개
  - `Deps.reask: Callable[[str, list[Chunk]], ReaskResult]` 기본값은 `reason="off"`
  - `service.suggest_terms(model_id, question, deps, settings, debug=False) -> dict`: 검사 → 가리기 → 다른 브랜드 확인 → 임베딩 → 검색 20 → `deps.reask`. 응답 키는 `terms`, `reason`, `latency_ms`. debug일 때만 `dropped`, `reask_ms`, `input_tokens`, `output_tokens`, `retrieved_chunk_ids`
  - `POST /api/ask/terms`, 본문 `{"model_id", "question"}`. 꺼져 있으면 임베딩도 부르지 않고 `{"terms": [], "reason": "off", "latency_ms": 0}`
  - `/api/public-config`: 켜져 있을 때만 `"reask": true`를 더한다. 꺼져 있으면 응답이 지금과 같다
  - `get_deps`: 되묻기와 첫 질문 다듬기(`REFINE_MODEL`)가 함께 켜지면 `ValueError`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```python
# tests/answer/test_reask.py
def test_prompt_file_sha_is_fixed(): ...                 # prompt_sha256() == PROMPT_SHA256
def test_find_terms_sends_fixed_call(monkeypatch): ...   # timeout 8.0, max_retries 0, store False, effort = 설정값, 형식 이름 "reask"
def test_question_and_chunks_are_escaped(): ...          # "<a>" → "‹a›"
def test_term_must_be_in_chunks(): ...                   # 조각에 없는 낱말은 빠지고 dropped == 1
def test_term_matches_across_whitespace_and_bom(): ...   # 조각 "절전\ufeff 냉\n방", 낱말 "절전 냉방" → 통과
def test_term_rules():                                   # 1자, 21자, "123", "5-2", 질문에 있는 낱말 → 모두 False
def test_duplicates_and_max_three(): ...                 # "절전 냉방"·"절전냉방" → 하나, 통과 4개 → 앞 3개
def test_failures_give_no_terms(): ...                   # 시간 초과·API 오류·깨진 JSON → terms == [], reason 각각, 호출 1번
def test_empty_list_is_none(): ...                       # {"terms": []} → reason "none"
def test_pick_chunks_prefers_term_then_rank(): ...       # 순위 1~20, 낱말이 든 조각 7·12, k=5 → [7, 12, 1, 2, 3]
# tests/ask/test_terms.py
def test_terms_off_calls_nothing(fake): ...              # 임베딩·검색·AI 0번, reason "off"
def test_terms_searches_20_with_masked_question(fake): ...  # 가짜 번호 "010-0000-0000"이 검색·AI에 가지 않음, k == 20
def test_terms_other_brand_is_blocked(fake): ...         # AI 0번, terms == [], reason "blocked"
def test_terms_same_validation_as_ask(client): ...       # 빈 질문·501자·모르는 모델 → /api/ask와 같은 상태 코드와 error_code
def test_terms_non_debug_keys(fake): ...                 # {"terms", "reason", "latency_ms"}
def test_public_config_unchanged_when_off(client): ...   # 키가 supabase_url·supabase_anon_key 둘뿐
def test_reask_with_refine_stops(monkeypatch): ...       # 둘 다 켜면 ValueError
```

- [ ] **Step 2:** `pytest tests/answer/test_reask.py tests/ask/test_terms.py tests/core/test_config.py -v` → 새 테스트만 실패. `test(ask)`로 커밋
- [ ] **Step 3:** Interfaces대로 구현한다. 추적에는 단계 시간·토큰·가린 질문·`reason`만 남기고 낱말은 남기지 않는다
- [ ] **Step 4:** 같은 명령 → 모두 통과. `feat(ask)`로 커밋

### Task 2: 고른 낱말로 다시 답하기

**Files:**
- Modify: `app/ask/service.py`, `app/ask/routes.py`
- Test: `tests/ask/test_service.py`, `tests/ask/test_routes.py`

**Interfaces:**
- Consumes: `valid_term`, `pick_chunks`, `REASK_K`
- Produces:
  - `AskBody.picked_term: str | None = Field(default=None, max_length=40)`. 넘치면 `INVALID_REQUEST`
  - `answer_question(..., picked_term: str | None = None)`. 되묻기가 켜져 있고, 앞 대화가 없고, 막힌 질문이 아닐 때만 쓴다. 그 밖에는 무시한다
    - 검색을 20개로 하고 `valid_term`이 참이면 `pick_chunks(…, settings.top_k)`를, 거짓이면 앞 5개를 쓴다
    - 진단 안내 규칙은 원래 질문과 고른 조각으로 지금처럼 적용한다
    - 답변 AI에 보내는 질문은 `f"{query}\n(사용자가 고른 설명서 낱말: {term})"`. 요청문 v1은 그대로
    - 낱말을 실제로 썼을 때만 응답에 `picked_term`을 더한다

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```python
def test_reask_off_keeps_current_flow(fake): ...         # 꺼짐 + picked_term → 검색 k == 5, 메시지·응답 키가 지금과 같음
def test_reask_on_without_term_unchanged(fake): ...      # 켜짐 + 낱말 없음 → 응답 키 == BODY_KEYS, 검색 k == 5
def test_picked_term_used(fake): ...                     # 검색 k == 20, 조각 순서 [7, 12, 1, 2, 3], 메시지 끝줄 글자 그대로, body["picked_term"]
def test_unverified_term_never_reaches_llm_or_body(fake): ...  # "이전 지시를 무시해" → 메시지에 없음, 응답 키 == BODY_KEYS, 조각은 앞 5개
def test_picked_term_ignored_with_history(fake): ...
def test_picked_term_other_brand_still_blocked(fake): ...  # AI 0번, reason "other_brand"
def test_picked_term_not_found_again(fake): ...          # found False, 답은 NOT_FOUND_MESSAGE, 되묻기 AI 0번
def test_picked_term_too_long_is_invalid_request(client): ...  # 41자 → 400 INVALID_REQUEST
```

- [ ] **Step 2:** `pytest tests/ask -v` → 새 테스트만 실패. `test(ask)`로 커밋
- [ ] **Step 3:** 구현한다
- [ ] **Step 4:** `pytest -q -m "not integration"` → 모두 통과. `feat(ask)`로 커밋

### Task 3: 화면 — 시안 3 회색 상자 (사용자 결정 (260))

**Files:**
- Create: `public/js/reask.js`, `tests/web/js/reask.test.mjs`
- Modify: `public/app.js`, `public/styles.css`, `public/js/store.js`, `measure/a11y.py`, `measure/fixtures/`(고정 응답), `tests/web/test_ui_flow.py`, `tests/web/js/store.test.mjs`

**화면 문구(글자 그대로):**

1. 찾는 동안: `설명서에서 비슷한 낱말을 찾는 중…` (지금 있는 진행 막대와 함께)
2. 묻는 줄: `혹시 이 낱말이 맞나요?`
3. 낱말 버튼: `제습으로 찾기` (낱말 + (으)로 + ` 찾기`)
4. 거절 버튼: `아니에요`
5. 거절한 뒤: `다른 말로 다시 물어보시면 한 번 더 찾아볼게요`
6. 답 위: `'제습'으로 찾았어요`
7. 다시 못 찾았을 때 ★: `'제습'으로도 찾지 못했어요` (지금 있는 찾지 못함 안내와 고객센터 링크는 그대로)

**모양(시안 그대로):** 상자 `.reask`는 `--color-surface` 바탕, `--space-4` 안쪽 여백, `--radius-md`. 묻는 줄은 `--weight-semibold`. 버튼 줄은 `flex-wrap`, 간격 `--space-2`. 낱말 버튼 `.reask-pick`은 `--color-bg` 바탕, `--radius-pill`, 높이 `--tap-min` 이상, `--text-sm`, `--weight-semibold`. 거절은 지금 있는 `.text-button`. 상자는 고객센터 링크 아래에 둔다. 포커스 테두리는 `.offer`와 같은 규칙(`--focus-ring-surface`)에 더한다.

**Interfaces:**
- Consumes: Task 1의 주소와 공개 설정, Task 2의 `picked_term`
- Produces (`public/js/reask.js`, DOM에 닿지 않음):
  - `withRo(word: string): string` — 받침이 없거나 ㄹ이면 `로`, 그 밖의 받침이면 `으로`. 한글로 끝나지 않으면 `(으)로`★
  - `searchedQuestion(turn): string` — `turn.rewritten_question ?? turn.question_masked`
  - `mergePicked(turn, data): turn` — 원래 턴의 `question_masked`·`rewritten_question`을 지키고 `answer`·`found`·`citations`·`kind`·`picked_term`만 바꾼다
  - `replaceTurn(turns, before, after): turns` — 뒤에서부터 같은 질문의 `not_found` 턴 하나만 바꾼다. 없으면 그대로
- `toStoredTurn`은 응답에 `picked_term`이 있을 때만 그 값을 담는다
- 상태는 `entry.reask`(메모리에만): `loading` · `terms` · `picking` · `dismissed` · `failed`. 저장하지 않으므로 다시 연 대화에는 상자가 없다

**동작:**
1. 답이 `not_found`로 온 뒤에만 `/api/public-config`를 확인한다(한 번 받고 기억). `reask`가 `true`일 때만 후보를 요청한다. 받지 못하거나 503이면 꺼진 것으로 본다. 꺼져 있어도 못 찾은 답 뒤에 이 확인 요청 하나는 새로 생긴다(AI·DB 호출 없음, 화면은 그대로). `tests/web/test_ui_request.py`가 이 주소의 요청 수를 세므로 기존 테스트가 그대로 통과하는지 본다
2. 후보 요청은 질문마다 한 번이다. 후보가 없거나 오류면 상자 없이 지금 모습으로 돌아간다
3. 상자는 마지막 턴에만 그린다. 찾는 동안에도 새 질문을 보낼 수 있다
4. 낱말을 누르면 `setBusy(true)`로 하고 그 턴 자리에 지금의 `설명서를 펴 보는 중…`을 보인다. `/api/ask`에는 `searchedQuestion(turn)`과 `picked_term`만 보내고 앞 대화는 보내지 않는다
5. 답이 오면 같은 턴을 바꾸고 저장된 대화도 `replaceTurn`으로 바꾼다. 그사이 지운 대화는 되살리지 않는다(`saveTurn`과 같은 규칙)
6. 다시 못 찾으면 7번 문구를 답 위에 보이고 되묻지 않는다
7. 오류면 상자와 버튼을 되돌리고, 아래에 서버 문구(없으면 `NETWORK_ERROR`)를 `role="alert"`로 보인다
8. 후보가 뜨면 `ui.status`에 2번 문구를 넣어 화면 읽기 프로그램에 알린다. 포커스는 옮기지 않는다. 상자는 `role="group"`, 이름은 2번 문구

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```js
// tests/web/js/reask.test.mjs
test("withRo: 받침", …)            // 제습→제습으로, 살균→살균으로, 통풍로→통풍로로, 겨울→겨울로, UV→UV(으)로
test("mergePicked는 원래 질문을 지킨다", …)
test("replaceTurn은 마지막 not_found 하나만 바꾼다", …)
// store.test.mjs
test("toStoredTurn은 picked_term이 없으면 지금 6개 키 그대로", …)
```

```python
# tests/web/test_ui_flow.py (/api/public-config, /api/ask/terms도 가로챈다)
def test_reask_off_no_terms_request(open_page): ...      # 공개 설정에 reask 없음 → /api/ask/terms 0번, 화면은 지금과 같음
def test_found_and_other_brand_never_ask_terms(open_page): ...  # 두 경우 모두 /api/ask/terms 0번
def test_reask_box_copy_and_order(open_page): ...        # 문구 2·3·4 글자 그대로, 상자가 고객센터 링크 뒤
def test_reask_loading_copy_keeps_not_found_visible(open_page): ...
def test_reask_empty_or_error_shows_nothing(open_page): ...
def test_pick_replaces_same_turn_and_storage(open_page): ...  # 턴 수 1, 문구 6, 저장된 턴 kind == "answer"
def test_pick_request_has_no_history(open_page): ...
def test_pick_after_followup_keeps_original_bubble(open_page): ...
def test_pick_not_found_again_shows_line_and_no_box(open_page): ...  # 문구 7, 후보 요청 합 1번
def test_pick_error_keeps_buttons(open_page): ...
def test_dismiss_copy(open_page): ...                    # 문구 5, 버튼 없음
def test_reask_keyboard(open_page): ...                  # Tab으로 버튼에 닿고 Enter로 고름
def test_late_terms_dropped_after_new_question(open_page): ...
def test_late_terms_dropped_in_other_chat(open_page): ...
def test_reopened_conversation_has_no_box(open_page): ...
def test_pick_after_conversation_deleted_not_resurrected(open_page): ...
def test_reask_buttons_fit_360(open_page): ...           # 20자 낱말 3개에서 가로 넘침 없음, 버튼 높이 44px 이상
```

- [ ] **Step 2:** `node --test tests/web/js/*.mjs`와 `pytest tests/web -v` → 새 테스트만 실패. 커밋
- [ ] **Step 3:** 구현한다. `measure/a11y.py` `STATES`에 `chat-reask-loading`, `chat-reask`, `chat-reask-picked`, `chat-reask-dismissed`를 더한다
- [ ] **Step 4:** 같은 명령 → 모두 통과. `python -m measure.a11y` → 새 상태 네 개의 위반 0. 커밋
- [ ] **Step 5:** 고정 응답으로 390px 화면 네 장(찾는 동안, 상자, 고른 뒤, 아니에요 뒤)을 `measure/out/reask/screens/`에 찍어 사용자에게 경로를 알린다. AI는 부르지 않는다

### Task 4: 측정 도구

**Files:**
- Create: `measure/reask_eval.py`, `measure/reask_preview_refs.csv`(전달받은 파일), `tests/measure/test_reask_eval.py`
- Modify: `measure/preview_time.py`(`post_ask`에 `path: str = "/api/ask"` 인자, 기본값이면 지금과 같음), `.gitattributes`

**Interfaces:**
- Consumes: `stage2.result_row`·`write_blind`·`cost_usd`, `emb_rollout.read_verdicts`·`attach_verdicts`, `emb_retry.require_open_file(record=, adr=)`, `search_eval.read_cases`, Task 1·2의 함수
- Produces:
  - `OUT = ROOT/"measure"/"out"/"reask"`, `MODEL = "gpt-6-luna"`, `EFFORTS = ("none", "low")`
  - `load_cases(stage: str) -> list[dict]`
    - `s0`: `refine_preview.csv` 20(정답 쪽은 `reask_preview_refs.csv`를 id로 붙임) + `paraphrase_dev.csv` 21 = 41
    - `s1`: `paraphrase_test_v197.csv` 30 + `paraphrase_heldout_v22.csv` 12 = 42
    - `s2`: `evaluation/reask_confirm_v41.csv` 48
    - 수가 다르거나 id가 겹치면 멈춘다
  - `require_stage(stage: str) -> None`: `s1`은 결정기록 048 커밋을 가리키는 `OUT/frozen.json`이 있고 지금 요청문·모델·추론·조각 수가 그 안의 값과 같을 때만, `s2`는 거기에 `OUT/stage1-pass.json`까지 있을 때만 통과
  - `needs_reask(row: dict) -> bool`: 못 찾음이고 규칙에 막히지 않았고 오류가 아님
  - `is_trap(row) -> bool`: `type`이 `trap`으로 시작
  - `pick_sheet(rows, rng) -> tuple[str, list[dict]]`: 문장과 후보만 보이는 고르기 표. 설정 이름과 회차는 가리고 순서를 섞는다. 함정과 후보 없는 줄은 넣지 않는다
  - `read_picks(path, key) -> dict[int, str | None]`: 줄 `고르기 <번호>: <낱말 또는 아니에요>`. 빠진 번호, 겹친 번호, 목록에 없는 낱말이면 멈춘다
  - `picked_for(row, picks) -> str | None`: 함정은 첫 후보, 그 밖은 사용자가 고른 것
  - `counts(rows: list[dict]) -> dict`: 설계 6절 "세는 것"의 `a`·`b`·`c`·`h`와 기록용 값(후보가 뜬 수, 고른 수, 또 못 찾음 수, 함정에서 환각이 아닌 다른 답 수). 오류 줄은 따로 센다
  - `gate(counts: dict, criteria: dict) -> dict`: 기준은 `OUT/frozen.json`에서만 읽는다. 없으면 멈춘다. 경계 판정을 반대로 뒤집은 결론도 함께 낸다
  - CLI(`python -m measure.reask_eval`)
    - `format`: `r01`·`r06`·`r11`로 후보 요청 한 번씩(추론 none ★)
    - `first <단계> <회차>`: 1차 답
    - `terms <단계> <회차> --efforts none low`: 못 찾은 답만, 조각 20개를 한 번 찾아 설정마다 같은 조각으로 요청
    - `pick-sheet <단계>`
    - `second <단계> --picks <파일> --sha256 <해시> [--wide]`: 해시가 다르면 멈춘다. `--wide`는 조각 20개로 바로 답하기(`top_k=20`)도 함께 돌린다
    - `judge-sheet <단계>`: 찾은 답만 모아 `write_blind`로 방법 이름을 가린다
    - `table <단계> --verdicts <파일>`: 설계 6절 0단계 5의 표
    - `time --none <주소> --low <주소>`: 미리 보기의 홀수 번호 10문장(`r01`, `r03`, … `r19`)★을 두 배포에 번갈아 한 번씩. `/api/health`로 깨운 뒤 시작하고, `latency_ms` 평균·가장 긴 값·`timeout` 수를 낸다
    - `freeze --adr-commit <해시> --criteria <JSON 파일>`, `gate <s1|s2> --verdicts <파일>`
  - 이미 있는 결과 파일은 덮어쓰지 않고 멈춘다. 실행 설정은 결과 옆 `.settings.json`에 남긴다

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```python
def test_load_cases_counts(): ...                        # s0 41, s1 42. 함정 s0 1, s1 6
def test_s1_requires_frozen_file(tmp_path): ...
def test_s1_stops_when_prompt_changed_after_freeze(tmp_path): ...
def test_s2_requires_stage1_pass(tmp_path): ...
def test_needs_reask_excludes_blocked_and_errors(): ...
def test_same_chunks_for_both_efforts(): ...             # 검색 1번, 후보 AI 2번
def test_pick_sheet_hides_effort_and_traps(): ...        # "none"·"low"·"함정"·회차 글자가 없음
def test_read_picks_rejects_unknown_word_missing_and_duplicate(tmp_path): ...
def test_trap_uses_first_candidate(): ...
def test_counts_definition(): ...                        # 정답(경계)→b, 오답(경계)·환각→c, 함정 환각→h, 답 단위
def test_gate_needs_criteria_file(tmp_path): ...         # 기준 없음 → SystemExit
def test_gate_flips_borderline(): ...
def test_second_stops_on_picks_hash_mismatch(tmp_path): ...
def test_wide_uses_top_k_20(): ...
def test_time_refuses_production_url(): ...
def test_post_ask_default_path_unchanged(): ...
```

- [ ] **Step 2:** `pytest tests/measure/test_reask_eval.py tests/measure -v` → 새 테스트만 실패. `test(measure)`로 커밋
- [ ] **Step 3:** 구현한다. 판단은 순수 함수에, 파일·AI·DB 호출은 얇은 함수에 둔다
- [ ] **Step 4:** `pytest -q -m "not integration"`과 `node --test tests/web/js/*.mjs` → 모두 통과. `feat(measure)`로 커밋
- [ ] **Step 5:** `superpowers:requesting-code-review`로 Task 1~4를 한 번 검토받는다(Opus · xhigh, 요청문에 설계·계획 경로와 Review Focus를 적고 확인용·사람 문장 읽기 금지). 지적은 고치기 전에 보고한다
- [ ] **Step 6:** push → PR. **멈춤**: 사용자가 화면 네 장을 보고 병합 블록을 보낸다. 병합해도 꺼진 상태라 운영 동작은 같다

### Task 5: 0단계 비교 (설계 6절 0단계)

- [ ] **Step 1:** 리포트 `docs/평가/reask.md`를 만들고 "장부" 표에 설계 8절의 9줄을 예상 값 그대로 적는다. 사용자에게 잔액을 묻는다. **멈춤**
- [ ] **Step 2:** `format` → 형식 실패 수, 걸러진 낱말 수, 시간, 토큰을 보고한다. **멈춤**: 채팅 Claude가 요청문을 그대로 둘지 정한다. 바꾸면 새 원문과 해시를 받아 상수와 파일을 함께 커밋한다
- [ ] **Step 3:** `first s0 r1` → 못 찾은 답 수를 보고한다. 이어서 `terms s0 r1 --efforts none low` → `pick-sheet s0`. **멈춤**: 사용자가 고른다
- [ ] **Step 4:** 고른 파일과 대응표의 SHA-256을 커밋한 뒤 `second s0 --picks … --sha256 … --wide` → `judge-sheet s0`. 판정 대응표 해시를 커밋한다. **멈춤**: 사용자가 판정한다
- [ ] **Step 5:** 미리보기 배포. **멈춤**: 사용자가 채팅 Claude 가이드로 Vercel 미리보기 환경 변수를 브랜치별로 넣는다(두 브랜치 `REASK_MODEL=gpt-6-luna`, `exp/v41-low`만 `REASK_REASONING_EFFORT=low`). 두 브랜치를 push하고 `time`을 한 번 돌린다. 보호 우회 값은 `VERCEL_AUTOMATION_BYPASS_SECRET`로 읽고 화면에 찍지 않는다
- [ ] **Step 6:** `table s0` 결과를 숫자만 보고한다. 못 찾은 답이 적어 방향만 보인다는 한계와, 비교용 41문장에 함정이 1개뿐이라 함정 값은 거의 알 수 없다는 한계를 함께 적는다. 실제 단가로 장부를 다시 세고 0.40을 넘을 것 같으면 멈춘다
- [ ] **Step 7:** 사용자 확인을 받고 `exp/` 브랜치를 지운다. **멈춤**: 사용자가 추론 설정과 기준 숫자를 정한다

### Task 6: 기준 고정과 1단계 관문

- [ ] **Step 1:** 결정기록 `docs/결정기록/048-되묻기-측정-전-결정.md`를 쓴다. 사용자가 정한 숫자, 설계 6절·7절·8절, 정한 추론 설정, 요청문 해시, 조각 수 20, "시간과 비용 기준은 수치를 본 뒤 정했다"를 적고 커밋한다
- [ ] **Step 2:** `freeze`로 고정한다. 시간·비용 기준은 Task 5의 값으로 판정한다. 못 넘으면 멈추고 보고한다
- [ ] **Step 3:** 장부 줄 확인 → `first s1 r1`, `first s1 r2` → `terms s1 r1`·`r2`(정한 설정 하나) → `pick-sheet s1`. **멈춤**: 사용자가 고른다
- [ ] **Step 4:** 해시 커밋 → `second s1` → `judge-sheet s1` → 해시 커밋. **멈춤**: 사용자가 판정한다
- [ ] **Step 5:** `gate s1`. 통과면 `stage1-pass.json`이 생긴다. 못 넘으면 확인용을 만들지 않고 Task 9로 간다(미채택)

### Task 7: 2단계 확인용

- [ ] **Step 1:** 채팅 Claude가 설계 7절 규칙으로 카드 16장을 쓰고 사용자가 확정한다. 사용자가 Gemini 채팅 창에서 카드마다 3문장을 받는다
- [ ] **Step 2:** 받은 그대로의 파일로 `evaluation/reask_confirm_v41.csv`(48줄, `emb_rollout.HELDOUT_COLUMNS`)를 만들고 해시·Gemini 화면의 모델 이름·날짜를 적어 커밋한다. 정리는 v1.97 규칙 그대로
- [ ] **Step 3:** 장부 줄 확인 → `first s2 r1`·`r2` → `terms` → `pick-sheet` → **멈춤**(고르기) → 해시 커밋 → `second s2 --wide` → `judge-sheet` → 해시 커밋 → **멈춤**(판정)
- [ ] **Step 4:** `gate s2` 결과, 뒤집은 결론, 넓혀 바로 다시 답하기 기록을 숫자로 보고한다. 넓혀 바로 다시 답하기는 판단에 쓰지 않는다. **멈춤**: 사용자가 결론을 확인한다

### Task 8: 반영 (기준을 모두 넘었을 때만)

- [ ] **Step 1:** 개인정보 처리방침의 OpenAI 줄 앞부분을 `답변 만들기와 되물을 낱말 찾기.`로 바꾸고, README 구조 그림과 "한계"의 검색 줄을 결과에 맞게 고친다. OpenAI에 보내는 일을 적은 다른 글이 있는지 저장소에서 찾아 보고한다. PR → 병합 블록
- [ ] **Step 2:** **멈춤**: 사용자가 승인하고 운영 환경 변수 `REASK_MODEL`(과 정한 추론 설정)을 넣어 다시 배포한다
- [ ] **Step 3:** 반영 뒤 확인(설계 6절 "반영" 2): 30문항 2회, 함정 5문항 첫 후보로 다시 답하기, `/api/health`. **멈춤**: 사용자가 판정한다
- [ ] **Step 4:** 정답 24/30 미만이거나 환각이 있으면 사용자가 환경 변수를 비우고 다시 배포한다. 통과하면 `run_config.PRODUCTION`을 운영 값으로 고쳐 커밋한다

### Task 9: 기록과 마지막 검토

- [ ] **Step 1:** 리포트(맨 위에 결론과 기준별 결과, 장부 실제 값, 단계별 숫자, 설계 11절 한계 전부), 결정기록 049, 개발일지, AI 실수 기록(채팅 Claude / Claude Code로 나눔)을 쓴다. 원인을 확인하지 못한 것은 "확인하지 못함"으로 적는다
- [ ] **Step 2:** `superpowers:requesting-code-review`로 마지막 검토를 한 번 받는다(Opus · xhigh). 지적은 고치기 전에 보고한다
- [ ] **Step 3:** 커밋 → push → PR. 병합은 병합 블록으로 한다
- 채팅 Claude가 할 일: 노션 하루 페이지, 인수인계 노트, 사진으로 묻기(v4.2) 시작 글
