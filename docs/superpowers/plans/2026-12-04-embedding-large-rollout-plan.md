# 임베딩 large 깊게 측정(v2.2) — 실행 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 임베딩 large(`text-embedding-3-large`, 1536차원)를 운영에 넣어도 안전한지 설계 6절 기준 1~5로 판단하고, 통과하면 v1.9 설계 8절 절차로 반영과 반영 뒤 확인까지 한다. 같은 측정에서 사용자 가치 지표 "질문 결과 세 갈래"를 처음 낸다.

**Architecture:** 앱에는 두 가지만 더한다. 하나는 미리보기 배포에서만 켜지는 실험 조각 읽기(`SEARCH_BUNDLE`)이고, 다른 하나는 debug 응답의 토큰 수다. 측정·판단·반영 도구는 새 모듈 두 개에 모은다. `measure/emb_rollout.py`는 세트, 관문, FX21 실험 조각, AI 문장, 세 갈래, 결론, 반영을 맡고 `measure/preview_time.py`는 미리보기 배포 두 개를 번갈아 부르는 시간 측정을 맡는다. 답 만들기는 기존 `measure.stage2`를 쓴다. 시간·비용 집계와 ⑰은 `measure.emb_retry`의 `time_summary`·`cost_summary`·`rule17`·`run_followups_same_run`을 그대로 쓴다.

**Tech Stack:** Python 3.14, pytest, psycopg 3, OpenAI(gpt-6-luna, text-embedding-3-small·large), Neon Postgres + pgvector, Vercel(sin1, 미리보기 배포), urllib(표준 라이브러리)

**Spec:** `docs/superpowers/specs/2026-12-04-embedding-large-rollout-design.md` (사용자 승인 2026-12-04 "그래도대", 사용자 결정 (224), SHA-256 `021eebecaac66a198cd93ac5ada605e300c65669df2e2dec1afbc7017e312af4`). 실행하는 사람은 설계와 이 계획을 함께 읽는다.

**계획 확인:** 사용자 2026-12-04 "추천대로하자"(계획 그대로, 실행 방식 Native = executing-plans로 직접 실행하고 Task 5·Task 8에서 검토 한 번씩, 사용자 결정 (225))

## Global Constraints

- 모델·강도: Opus · high(CLAUDE.md). 검토 서브에이전트만 Opus · xhigh
- 테스트 먼저 커밋해 실패를 확인한 뒤 구현을 커밋한다. 바로 통과하는 테스트는 돌연변이로 확인한다. 커밋 범위는 앱 `ask`, 측정 도구 `measure`, 결과 `evaluation`, 문서 `docs`(새 범위 이름을 만들지 않음)
- 브랜치는 한 번에 하나(아래 "브랜치 전략"). 지시 블록에 적힌 범위의 커밋·push·PR만 하고, 병합은 병합 블록으로만 한다. PR 본문은 만들기 전에 `python scripts/push_check.py --file <본문 파일>`로 센다
- 운영 DB는 읽기만 한다. 예외는 둘이다: (1) Task 6 A — `bundle_chunks`의 `emb_large` 한 벌에 FX21 행만 더함(설계 5-2의 4, 명시적 예외), (2) Task 7 반영 — 사용자 확인 뒤에만
- 운영 환경 변수와 운영 배포는 Task 7 전까지 바꾸지 않는다. Task 1 병합으로 생기는 운영 배포는 예외(운영 동작은 그대로, 아래 Task 1). Vercel 환경 변수는 사용자가 대시보드에서 바꾼다(값은 Claude Code가 보지 않음)
- 미리보기 실험 스위치: 환경 변수 `SEARCH_BUNDLE`, 받는 값은 `emb_large` 하나. `VERCEL_ENV`가 `"preview"`일 때만 읽는다. 그 밖(`production`, 없음)에서는 언제나 `None`
- AI 비용: 리포트 `docs/평가/embedding-large-rollout.md` "장부" 표에 행을 먼저 적고 `check_budget(앞 행들, 새 예상, cap_usd=0.5)`를 통과한 뒤 실행한다. 운영용 OpenAI 잔액은 1달러 이상 남긴다. 단가: 답당 약 0.00039달러(v1.97 4단계 실제 0.1419944 ÷ 364), 조각 임베딩 large 글자당 1.3e-7
- 판단 기준(설계 6절, 결정기록 046 — 숫자 그대로)
  - 기준 1: 미리보기, 세 세트(`evaluation/paraphrase_test_v197.csv` 30 + `evaluation/questions.csv` 30 + `evaluation/followups.csv` 31턴) × 2벌 × 2회. 응답의 `latency_ms` 평균 차이(emb_large − m0), 세 세트·두 회차 합침, 오류·규칙으로 막힌 행 제외, 행 수로 가중해 **+500ms 이하**. 질문당 비용 비율 **1.5배 이하**(오류 행이 있으면 뺀 비율도)
  - 기준 2: FX21 확인 질문 10 × 2벌 × 2회, ⑰. **large 환각 0 그리고 large 정답 ≥ m0 정답 − 1**
  - 기준 3: 남은 사람 문장 n(함정 포함) × 2벌 × 2회, ⑰. **n ≥ 10일 때만 판단에 씀**: large 환각 0 그리고 large 정답 ≥ m0 정답 − 1
  - 기준 4a: 열린 카드 22장의 AI 문장(카드마다 3)과 사람 문장 51개, 함정 행 제외, 검색 5위 안. **(large − m0) 5위 안 비율의 부호가 사람·AI에서 같음(0이면 다름) 그리고 AI m0 5위 안 비율 − 사람 m0 5위 안 비율 ≤ 0.20**
  - 기준 4b(4a 통과 때만 판단에 씀): FX21 카드 AI 문장. **large 5위 안 수 ≥ m0 5위 안 수 − ceil(0.10 × 분모)**
  - 기준 5: 장부 합 ≤ 0.5달러, 잔액 ≥ 1달러
  - 결론: 1·2·5와, 3(n ≥ 10일 때)·4b(4a 통과 때)를 모두 통과하면 "반영", 하나라도 미달이면 "반영 안 함(채택 후보 유지)"
- 시간 값(계획이 정함, 결정기록 046에 적음): 응답 본문의 `latency_ms`(서버가 잰 값, debug가 아닌 응답에도 있음). 측정 스크립트가 잰 왕복 시간은 `client_ms`로 함께 남기되 판단에 쓰지 않는다
- 결과를 보고 다시 돌리지 않는다. 오류로 멈추면 원인을 보고하고 사용자가 정한다
- 남은 사람 문장·답 글·설명서 글·카드 문구는 보고·채팅·커밋 메시지에 넣지 않는다. 남은 사람 문장은 Task 5 검토가 끝나고 열기 파일이 생긴 뒤에만 읽는다
- 미리보기 보호 우회 값은 환경 변수 `VERCEL_AUTOMATION_BYPASS_SECRET`(로컬 `.env`, e2e 테스트와 같은 이름)으로 읽는다. 측정 전용으로 만들고 측정 뒤 사용자가 지운다
- 측정 요청은 운영 주소(`pyeobom.help`·`www.pyeobom.help`·`pyeobom.vercel.app`)에 보내지 않는다(`measure.load_common.assert_not_production`). 예외: Task 7 반영 뒤 확인의 `/api/health`
- 일정(사용자 결정 (221), 유동적): Task 0~5는 12/5~12/6, Task 6은 12/6~12/8, Task 7·8은 12/8. 12/8 밤까지 결론이 안 나면 멈추고 남은 것과 되묻기·OCR 시작을 사용자에게 묻는다(설계 9절)

## Review Focus

1. 운영에서 `SEARCH_BUNDLE`이 켜지는 것 → 운영·로컬(`VERCEL_ENV` 없음)에서는 언제나 `None` (Task 1 `test_search_bundle_ignored_in_production`, `test_search_bundle_ignored_without_vercel_env`)
2. 미리보기 large 배포가 환경 변수가 빠져 실제로는 small로 답하거나, 질문은 small로 임베딩하고 조각은 large에서 찾는 것 → 응답마다 `search_bundle`을 확인해 다르면 멈추고, 실험 조각을 읽을 때는 질문도 large로 임베딩 (Task 4 `test_check_modes_stops_on_wrong_bundle`, Task 1 `test_get_deps_bundle_embeds_with_large`)
3. 남은 사람 문장 파일을 열기 파일 없이 읽는 것 → `stage2`와 `build_heldout` 모두 관문 (Task 2 `test_stage2_refuses_heldout_without_open_file`, `test_build_heldout_requires_open_file`)
4. 세 갈래에서 함정 문장의 "찾지 못함"을 "못 찾음"으로 세거나, 오류 행을 어느 갈래에 넣는 것 → 함정 + 찾지 못함은 맞는 답, 오류 행은 갈래 밖 "오류" 수 (Task 3 `test_three_way_trap_not_found_is_correct`, `test_three_way_excludes_error_rows`)
5. 반영 적용이 일부 행만 바뀐 채 끝나는 것 → 한 트랜잭션, id 집합이 다르면 DB에 손대기 전에 멈추고 바뀐 행 수가 다르면 되돌림 (Task 5 `test_apply_embeddings_ids_mismatch_stops_before_db`, `test_apply_embeddings_rolls_back_on_count_mismatch`)

## 브랜치 전략

| 브랜치 | Task | 내용 |
| --- | --- | --- |
| `docs/emb-rollout-plan` | 0 | 설계·계획·결정기록 046·12/4 기록 |
| `feat/emb-rollout-measure` | 1~5 | 앱 스위치·debug 토큰, 측정·판단·반영 도구 |
| `docs/emb-rollout-results` | 6~8 | 남은 사람 문장 세트, AI 문장 파일, 결과 CSV, 결정기록 047, 리포트, 기록(반영했으면 운영 기본값) |
| `exp/v22-small`, `exp/v22-large` | 6 E | 미리보기 배포만(빈 커밋 하나씩, PR 없음, 측정 뒤 사용자 확인 받고 지움). "한 번에 브랜치 하나"의 명시적 예외(이 계획 확인으로 승인) |

---

### Task 0: 설계·계획·결정기록 046과 12/4 기록 (문서만, AI 비용 0)

**Files:**
- Create: `docs/superpowers/specs/2026-12-04-embedding-large-rollout-design.md`, `docs/superpowers/plans/2026-12-04-embedding-large-rollout-plan.md`, `docs/결정기록/046-임베딩-large-깊게-측정-전-결정.md`
- Modify: `docs/개발일지/2026-12-04.md`, `docs/AI-실수-기록.md`

- [ ] **Step 1:** 사용자가 전달한 두 파일을 저장소 밖 빈 폴더에 두고 SHA-256을 대조한다(설계 `021eebec…af4`, 계획은 채팅 Claude가 알려 준 값). 다르면 멈추고 보고한다. 이번에 쓸 스킬: executing-plans
- [ ] **Step 2:** 두 파일을 넣고 `git check-attr eol`로 LF 규칙이 걸리는지 본다. 안 걸리면 `.gitattributes`에 한 줄 더한다. 스테이지된 내용의 SHA-256(`git show :경로 | sha256sum`)이 Step 1 값과 같은지 보고한다
- [ ] **Step 3:** 결정기록 046을 쓴다. 041처럼 설계 5절·6절·8절 글을 스크립트로 글자 그대로 옮긴다(줄이지 않음). 그다음 "계획이 정한 것"을 덧붙인다
  - 시간 값은 응답 `latency_ms`, `client_ms`는 기록만
  - 미리보기 방법은 배포 두 개(`exp/v22-small`, `exp/v22-large`)이고, large 쪽에만 미리보기 환경 변수 `SEARCH_BUNDLE=emb_large`를 둔다
  - 남은 사람 문장 파일 `evaluation/paraphrase_heldout_v22.csv`, 열기 파일 `measure/out/emb-rollout/heldout-open.json`
  - 세 갈래에서 오류 행은 빼고 "오류" 수로 따로 적는다
  - 4a를 통과하지 못해도 C는 기록용으로 돌린다
  - 명시적 예외(실험 표 쓰기, `exp/` 브랜치)
- [ ] **Step 4:** 개발일지 2026-12-04에 절 "임베딩 large 깊게 측정 설계(v2.2)"를 더한다. 한 것은 설계와 계획(채팅 Claude), 결정한 것은 아래 사용자 결정 8줄을 글자 그대로 적는다
  - (218) OCR 시작 날짜 등 일정은 임베딩 large 설계 대화에서 각 작업 크기를 본 뒤 함께 정함
  - (219) 측정 물음을 "운영에 넣어도 안전한가"로 바꾸고, 방법은 안전 확인 + AI 문장 방향 확인(열린 카드로 먼저 시험해 통과할 때만 판단에 씀). 새 사람 문장을 구하기 어려움(사용자)
  - (220) 사용자 가치 지표는 질문 결과 세 갈래(맞는 답 · 답이 있는데 못 찾음 · 틀린 내용), 사람이 판정한 사용자 말투 문장으로만
  - (221) 일정 초안대로, 유동적으로: 12/5 승인·계획, 12/6~12/8 임베딩 large, 12/9~12/13 되묻기와 OCR 측정(병렬), 12/14~12/17 여유, 12/18 AI 실수 효과 세기·3차 시작
  - (222) 노션 단계 이름 "v2.2"
  - (223) "v2.1"은 AI 실수 다루는 방법(노션 12/2·12/3·12/4 페이지, AI 실수 대화에서 반영)
  - (224) 설계 승인("그래도대", 기준 숫자·장부 상한 0.5달러·실험 표 쓰기·기록 이름 포함)
  - (225) 계획 확인, 실행 방식 Native("추천대로하자": 계획 그대로 executing-plans로 직접 실행하고 Task 5·Task 8에서 검토 한 번씩)
- [ ] **Step 5:** `docs/AI-실수-기록.md`에 한 줄을 더하고 같은 줄을 개발일지 2026-12-04 "AI 실수"에도 적는다: `- 2026-12-04 · 채팅 Claude · 노션 12/4 페이지에 PR #123 병합 시각을 원본 확인 없이 17:00으로 적음(실제 16:59:53) → git 시각 대조로 발견해 16:59로 고침, 피해 없음 · [개발일지](개발일지/2026-12-04.md#ai-실수)`. 더한 뒤 `python scripts/count.py ai-mistakes` 출력을 보고한다
- [ ] **Step 6:** 커밋 `docs(docs): 임베딩 large 깊게 측정 설계·계획·결정기록 046` → push → PR. 병합은 병합 블록으로 한다

### Task 1: 앱 — 미리보기 전용 실험 조각 읽기와 debug 토큰 수

**Files:**
- Modify: `app/core/config.py`, `app/ask/routes.py`, `app/ask/service.py`, `evaluation/run_config.py`
- Test: `tests/core/test_config.py`, `tests/ask/test_routes.py`, `tests/ask/test_service.py`

**Interfaces:**
- Produces:
  - `app/core/config.py`: `BUNDLE_EMBED: dict[str, tuple[str, int]] = {"emb_large": ("text-embedding-3-large", 1536)}`. `Settings.search_bundle: str | None = None`. `get_settings`는 `VERCEL_ENV == "preview"`일 때만 `SEARCH_BUNDLE`을 읽는다. 값이 비면 `None`이고, `BUNDLE_EMBED`에 없는 값이면 `ValueError`
  - `app/ask/routes.py` `get_deps`: `settings.search_bundle`이 있으면 다음처럼 바꾼다
    - 검색: `search_vector(conn, model_id, vec, k, bundle=b)`. `search_mode`가 `"vector"`가 아니면 `ValueError`
    - 진단: `fetch_manual_pages(conn, model_id, pages, bundle=b)`
    - 질문 임베딩: `embed_query`·`embed_queries`를 `BUNDLE_EMBED[b]`의 모델·차원으로 고정(`functools.partial`)
  - `ask` 라우트: debug 응답에 `"search_bundle": get_settings().search_bundle`
  - `answer_question` debug 응답에 `input_tokens`·`output_tokens`(`deps.timings`, 없으면 0)와 `rewrite_input_tokens`·`rewrite_output_tokens`(질문 바꾸기 `r.usage`, 바꾸기를 안 했으면 0)
  - `evaluation/run_config.py` `PRODUCTION`에 `"search_bundle": None`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```python
# tests/core/test_config.py (monkeypatch.setenv/delenv 뒤 get_settings.cache_clear())
def test_search_bundle_preview_only(): ...              # VERCEL_ENV=preview, SEARCH_BUNDLE=emb_large → "emb_large"
def test_search_bundle_ignored_in_production(): ...     # VERCEL_ENV=production, SEARCH_BUNDLE=emb_large → None
def test_search_bundle_ignored_without_vercel_env(): ...  # VERCEL_ENV 없음 → None
def test_search_bundle_unknown_value_in_preview_raises(): ...  # preview + "foo" → ValueError
# tests/ask/test_routes.py
def test_get_deps_bundle_searches_bundle_table(): ...   # 가짜 conn이 받은 SQL에 "FROM bundle_chunks", 파라미터 bundle == "emb_large"; 스위치 없으면 "FROM chunks c"
def test_get_deps_bundle_embeds_with_large(): ...       # routes.embed_query를 바꿔 끼워 kwargs: model "text-embedding-3-large", dimensions 1536
def test_get_deps_bundle_requires_vector_mode(): ...    # SEARCH_MODE=hybrid + 스위치 → 검색 부를 때 ValueError
def test_debug_has_search_bundle(): ...                 # POST /api/ask?debug=true 응답에 "search_bundle" 키(테스트에서는 None)
# tests/ask/test_service.py
def test_debug_has_token_counts(fake): ...              # 가짜 complete가 timings에 input 100·output 10 → body["input_tokens"] == 100, ["output_tokens"] == 10
def test_debug_has_rewrite_token_counts(fake): ...      # history + 가짜 rewrite usage {"input_tokens": 50, "output_tokens": 5} → 50·5, history 없으면 0·0
```

- [ ] **Step 2:** `pytest tests/core/test_config.py tests/ask -v` → 새 테스트가 실패하는지 본다. 기존 `test_non_debug_body_keys_unchanged`는 통과해야 한다. `test(ask)`로 커밋
- [ ] **Step 3:** 위 Interfaces대로 구현한다
- [ ] **Step 4:** `pytest -q -m "not integration"` → 모두 통과. 통과 수를 보고
- [ ] **Step 5:** `feat(ask)`로 커밋(push는 Task 5 끝에)

### Task 2: 측정 세트와 관문 — 남은 사람 문장·FX21 확인 질문·FX21 실험 조각

**Files:**
- Create: `measure/emb_rollout.py`, `tests/measure/test_emb_rollout.py`
- Modify: `measure/emb_retry.py`(열기 파일 함수가 결정기록 번호를 받게), `measure/stage2.py`(남은 사람 문장 관문), `tests/measure/test_stage2.py`

**Interfaces:**
- Consumes: `emb_retry.old_chunk_refs_to_pages`, `emb_retry.load_backup_pages`, `emb_large.CANDIDATE`·`INSERT_SQL`·`text_mismatches`와 같은 비교 방식, `v17_bundle.BundleChunk`
- Produces:
  - `measure/emb_retry.py`: `write_open_file(commit, path=OPEN_FILE, *, record="041", adr=ADR041)`, `require_open_file(path=OPEN_FILE, *, repo=ROOT, record="041", adr=ADR041)`. 기본값이면 지금 동작과 같다(기존 테스트 그대로 통과)
  - `measure/emb_rollout.py` 상수: `OUT = ROOT/"measure"/"out"/"emb-rollout"`, `OPEN_FILE = OUT/"heldout-open.json"`, `ADR046 = "docs/결정기록/046-임베딩-large-깊게-측정-전-결정.md"`, `HELDOUT = ROOT/"evaluation"/"paraphrase_heldout_v22.csv"`, `HELDOUT_COLUMNS = ["id", "card", "respondent", "model_id", "question", "expected_ref", "type", "expected_found", "note"]`, `FX21 = "washer-lg-fx21wnc"`, `FX21_CONFIRM = ROOT/"evaluation"/"phase2"/"washer-lg-fx21wnc-confirm.csv"`, `FX21_CASES = ROOT/"evaluation"/"emb_rollout_fx21_cases.csv"`, `BASE, CAND = "m0", "emb_large"`
  - `write_open_file(commit, path=OPEN_FILE) -> Path`, `require_open_file(path=OPEN_FILE, *, repo=ROOT) -> dict` — emb_retry 함수에 `record="046", adr=ADR046`
  - `build_heldout(new_rows: list[dict], out: Path = HELDOUT, *, backup: dict[int, tuple[str, int]], open_file: Path = OPEN_FILE, repo: Path = ROOT) -> dict`
    - 열기 파일 관문을 지나야 하고, `out`이 있거나 id가 겹치거나 열이 `HELDOUT_COLUMNS`와 다르면 멈춘다
    - 기대 근거는 `old_chunk_refs_to_pages`로 바꾼다
    - 함정과 기대 근거가 어긋나면 멈춘다(`type`이 trap인데 근거가 있음, 또는 그 반대)
    - 첫 줄 주석 `# 남은 사람 문장(v2.2): 11/13까지 받은 새 응답자 3명의 개발용 카드 문장, 결정기록 046`, UTF-8·LF
    - 돌려주는 값 `{"rows", "sha256", "converted_rows"}`
  - `fx21_cases(path: Path = FX21_CONFIRM) -> list[dict]` — 행마다 `{"id": "fx21-<qid>", "card": qid, "respondent": "", "model_id": FX21, "question", "expected_ref": "manual:<쪽>"을 "|"로, "type": "confirm", "expected_found": "true", "note": kind}`. `source`가 `manual`이 아니면 멈춤
  - `write_cases(rows: list[dict], out: Path) -> str` — `HELDOUT_COLUMNS` CSV(UTF-8·LF)를 쓰고 SHA-256을 돌려준다. `out`이 있으면 멈춤
  - `missing_model_chunks(model_chunks: list[BundleChunk], bundle_ids: set[int]) -> list[BundleChunk]` — 순수 함수, id 순
  - `add_model_rows(model_id: str, *, conn, bundle: str = CAND, spec=CANDIDATE, embed=None) -> int`
    - 그 모델 문서(`document_models`)의 운영 조각 중 한 벌에 없는 id만 임베딩한 뒤 한 트랜잭션으로 넣는다
    - 더할 것이 0개면 멈춘다. 임베딩을 다 받기 전에는 넣지 않는다
  - `model_text_mismatches(conn, model_id: str, bundle: str = CAND) -> list[int]` — 그 모델 문서 조각만 운영과 대조(id·doc_id·page·content)
  - CLI(`python -m measure.emb_rollout`): `open <commit>` | `fx21-cases` | `estimate-fx21` | `add-fx21` | `verify-fx21`
  - `measure/stage2.py`: 질문 파일 이름에 `heldout`이 있으면 `--open-test-set`과 `emb_rollout.require_open_file()`가 모두 있어야 진행

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```python
def test_open_file_requires_046_in_commit(tmp_path): ...       # 임시 git 저장소: ADR046이 든 커밋 → 통과, 없는 커밋 → SystemExit
def test_build_heldout_requires_open_file(tmp_path): ...
def test_build_heldout_converts_old_chunk_refs(tmp_path):
    # backup {12: ("manual-lg-fx25", 41)}, 행 expected_ref "chunk:12|chunk:300" → 파일 행 "manual:41|chunk:300", converted_rows == 1
def test_build_heldout_trap_ref_mismatch_stops(tmp_path): ...
def test_build_heldout_refuses_existing_out(tmp_path): ...
def test_fx21_cases_maps_pages():
    # q2 "17;21" → id "fx21-q2", expected_ref "manual:17|manual:21", model_id "washer-lg-fx21wnc", type "confirm"
def test_fx21_cases_non_manual_source_stops(tmp_path): ...
def test_missing_model_chunks_only_missing_ids(): ...          # 모델 조각 id {1,2,3}, 한 벌 {2} → [1,3]
def test_add_model_rows_inserts_after_all_embeddings(): ...     # 가짜 embed가 실패하면 executemany가 불리지 않음
def test_add_model_rows_nothing_to_add_stops(): ...
def test_stage2_refuses_heldout_without_flag(tmp_path): ...
def test_stage2_refuses_heldout_without_open_file(tmp_path): ...
```

- [ ] **Step 2:** `pytest tests/measure/test_emb_rollout.py tests/measure/test_stage2.py tests/measure/test_emb_retry.py -v` → 새 테스트만 실패. `test(measure)`로 커밋
- [ ] **Step 3:** 위 Interfaces대로 구현한다. DB를 읽는 부분(`_model_chunks(conn, model_id)`, `_bundle_ids(conn, bundle)`)은 얇게 두고 판단은 순수 함수에 둔다
- [ ] **Step 4:** 같은 pytest → 모두 통과
- [ ] **Step 5:** `feat(measure)`로 커밋

### Task 3: 판단 계산 — AI 문장·세 갈래·결론

**Files:**
- Modify: `measure/emb_rollout.py`, `tests/measure/test_emb_rollout.py`

**Interfaces:**
- Consumes: `measure.build_paraphrase.CARDS`, `emb_retry.LABELS`·`rule17`, `search_eval.run_eval`가 돌려주는 행(`rank`)
- Produces:
  - `FX21_CARDS = ROOT/"evaluation"/"emb_rollout_fx21_cards.json"` — 목록 `[{"card": "f1", "model_id": FX21, "expected_ref": "manual:…|…", "text": "<카드 글>"}]`(Task 6에서 채팅 Claude가 만들고 사용자가 확정)
  - `load_cards(fx21_cards: Path | None = None) -> dict[str, dict]` — `CARDS` 22장(키 `"1"`~`"22"`)과 FX21 카드(키 `"f1"`…)를 `{"model_id", "expected_ref", "type"}`로 돌려준다. `CARDS`의 기대 근거가 `None`이면 `type` `"trap"`·`expected_ref` `""`, 아니면 `"paraphrase"`·`"|"`로 이은 근거. 문장별 `EXTRA_REFS`·`EXTRA_TRAPS`는 쓰지 않는다(AI 문장은 카드 단위)
  - `parse_ai_lines(text: str, cards: dict[str, dict], per_card: int = 3) -> list[dict]` — 줄마다 `<카드>\t<문장>`, 빈 줄은 건너뛴다. 카드마다 정확히 `per_card`개가 아니거나, 모르는 카드·빈 문장이 있으면 멈춘다. id `ai<카드>-<k>`, respondent `"gemini"`, 열은 `HELDOUT_COLUMNS`
  - `hit5(rows: list[dict], top_k: int = 5) -> tuple[int, int]` — (5위 안 수, 분모)
  - `ai_test(human: dict[str, list[dict]], ai: dict[str, list[dict]]) -> dict` — 키 `"production"`·`"emb_large"`의 `run_eval` 행. 돌려주는 값 `{"human": {...}, "ai": {...}, "direction_ok", "easiness_ok", "ok"}`(비율은 소수 4자리)
  - `ai_direction(rows: dict[str, list[dict]]) -> dict` — `need = ceil(0.10 * 분모)`, `ok = cand >= base - need`
  - `read_verdicts(path: Path) -> dict[int, str]` — 줄 `답 <번호>: <판정>…`에서 `LABELS` 중 가장 긴 접두어를 판정으로 본다. 판정이 없거나 번호가 겹치면 멈춤
  - `attach_verdicts(rows: list[dict], key: list[dict], verdicts: dict[int, str]) -> list[dict]` — 대응표 `(id, method, run)` → 번호 → `human_verdict`. 빠진 행이 있으면 멈춤
  - `three_way(rows: list[dict]) -> dict[str, dict]` — 방법마다 `{"맞는 답", "답이 있는데 못 찾음", "틀린 내용", "n", "오류", "per10": {세 갈래: 소수 1자리}}`
    - 오류 행(`error` 값 있음)은 `n`에 넣지 않고 "오류"로 센다
    - `found`가 거짓이면 함정은 맞는 답, 함정이 아니면 못 찾음
    - `found`가 참이면 판정 정답·정답(경계)은 맞는 답, 그 밖은 틀린 내용
  - `count17(rows: list[dict]) -> dict[str, dict]` — 방법마다 문장별 회차 판정을 `rule17`로 모아 `{"정답", "오답", "환각", "n"}`
  - `decide(time: dict, cost: dict, fx21: dict, heldout: dict, heldout_n: int, ai_test_result: dict, ai_dir: dict | None, ledger_total: float, balance: float) -> dict`
    - 키 `"c1_time"`·`"c1_cost"`·`"c2"`·`"c3"`·`"c4a"`·`"c4b"`·`"c5"`는 각 `{"ok", "used", "detail"}`
    - `"all_ok"`, `"conclusion"`("반영" 또는 "반영 안 함")
    - `time`은 `time_summary(...)["pooled"]["all"]`, `cost`는 `cost_summary(...)["pooled"]`
  - CLI(`python -m measure.emb_rollout`)
    - `ai-files`: `OUT/gemini-open.txt`·`OUT/gemini-fx21.txt`를 `parse_ai_lines`로 읽어 `evaluation/emb_rollout_ai_open.csv`·`evaluation/emb_rollout_ai_fx21.csv`를 쓰고(`write_cases`) 행 수·SHA-256을 찍는다
    - `ai-test`: `measure_sets({"human": dev 21 + v1.97 확인용 30, "ai": ai_open}, [None, "emb_large"], …, depth=100)`. 결과는 `OUT/ai-test/`(git 밖)에 쓰고 `ai_test` 결과를 찍는다. 행 dict의 `(세트, None)`은 `"production"`, `(세트, "emb_large")`는 `"emb_large"`로 넘긴다
    - `ai-direction`: 같은 방법으로 `ai_fx21`를 검색해 `OUT/ai-direction/`에 쓰고 `ai_direction` 결과를 찍는다
    - `decide --heldout-verdicts <파일> --fx21-verdicts <파일> --v197-verdicts <파일> --ledger-total <달러> --balance <달러>`
      - 읽는 파일: `evaluation/results/emb-rollout-heldout-r{1,2}-*.csv`, `emb-rollout-fx21-r{1,2}-*.csv`, 대응표 `measure/out/emb-rollout-heldout-blind-key.json`·`emb-rollout-fx21-blind-key.json`, 미리보기 결과 6개, `OUT/ai-test/`·`OUT/ai-direction/` 결과, v1.97 `evaluation/results/emb-retry-test-r{1,2}-2026-11-23.csv`와 대응표 `evaluation/results/emb-retry-test-blind-key-2026-11-24.json`
      - 행의 `run`은 파일 이름(stem)이다(`stage2.write_blind` 대응표와 같음). `heldout_n`은 남은 사람 문장 파일의 문장 수(함정 포함)
      - `decide` 결과와 `three_way`(v1.97 확인용 · 남은 사람 문장 · 합친 것)를 JSON으로 찍는다

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```python
def test_load_cards_trap_card_21(): ...                 # cards["21"]["type"] == "trap", expected_ref == ""; cards["1"]에 "chunk:300" 포함
def test_parse_ai_lines_ok(): ...                       # 카드 2장 × 3줄 → 6행, id "ai1-1"…"ai1-3"
def test_parse_ai_lines_wrong_count_stops(): ...
def test_parse_ai_lines_unknown_card_stops(): ...
def test_ai_test_pass():
    # 사람 m0 13/26·large 21/26, AI m0 40/63·large 50/63 → easiness 0.6349 − 0.5 ≤ 0.20, 방향 같음 → ok
def test_ai_test_too_easy_fails(): ...                  # AI m0 60/63 → easiness_ok False
def test_ai_test_zero_direction_counts_as_different(): ...  # AI large == m0 → direction_ok False
def test_ai_direction_10pp_rounds_up(): ...             # 분모 18 → need 2: m0 10·large 8 통과, large 7 실패
def test_read_verdicts_parses_notes(): ...              # "답 558: 정답(경계) (메모)" → "정답(경계)"; "답 1: 모름" → SystemExit; 같은 번호 두 번 → SystemExit
def test_three_way_trap_not_found_is_correct(): ...
def test_three_way_nontrap_not_found_is_missed(): ...
def test_three_way_found_wrong_is_wrong(): ...          # 오답(경계)·환각 → 틀린 내용
def test_three_way_excludes_error_rows(): ...           # 오류 1행 → "오류" 1, n에 없음
def test_count17_two_runs(): ...                        # 정답+정답(경계) → 정답, 정답+환각(경계) → 환각
def test_decide_time_line_500(): ...                    # diff 500.0 통과, 500.1 실패
def test_decide_fx21_minus_one(): ...                   # m0 8: large 7 통과, 6 실패, 환각 1 실패
def test_decide_heldout_under_10_not_used(): ...        # n 9, large가 3 적어도 c3 used False이고 all_ok는 나머지로 결정
def test_decide_c4b_not_used_when_c4a_fails(): ...
def test_decide_budget_and_balance(): ...               # 0.5 통과·0.51 실패, 잔액 0.99 실패
```

- [ ] **Step 2:** 해당 테스트 실패 확인 → `test(measure)` 커밋
- [ ] **Step 3:** 구현
- [ ] **Step 4:** 통과 확인
- [ ] **Step 5:** `feat(measure)` 커밋

### Task 4: 미리보기 시간 측정

**Files:**
- Create: `measure/preview_time.py`, `tests/measure/test_preview_time.py`
- Modify: `measure/emb_rollout.py`(CLI `preview-summary`)

**Interfaces:**
- Consumes: `load_common.assert_not_production`·`bypass_headers`·`warm_up`, `stage2.result_row`·`method_order`·`COLUMNS`, `emb_retry.run_followups_same_run`·`FU_COLUMNS`·`time_summary`·`cost_summary`, `evaluation.followups.load_followups`, `search_eval.read_cases`
- Produces (`measure/preview_time.py`):
  - `SETS = {"test": "evaluation/paraphrase_test_v197.csv", "q30": "evaluation/questions.csv"}`, `FU = "evaluation/followups.csv"`, `RESULT = re.compile(r"emb-rollout-preview-(test|q30|fu)-(r\d+)-\d{4}-\d{2}-\d{2}\.csv")`
  - `post_ask(url: str, body: dict, *, secret: str | None, opener=urllib.request.urlopen, timeout: float = 60) -> dict`
    - 먼저 `assert_not_production(url)`를 부른다
    - `POST {url}/api/ask?debug=true`(JSON, 보호 우회 머리글)를 보낸다
    - HTTP 오류는 `{"error_code": "HTTP <코드>"}`, JSON이 아니면 `{"error_code": "NOT_JSON"}`
    - 성공하면 응답 dict에 `client_ms`를 더한다
  - `make_client(urls: dict[str, str], post, seen: list) -> Callable[[str, dict], dict]` — `client(method, body)`. 오류가 아닌 응답마다 `(method, resp.get("search_bundle"))`을 `seen`에 더한다
  - `check_modes(seen: list[tuple[str, str | None]]) -> None` — m0는 모두 `None`, emb_large는 모두 `"emb_large"`가 아니면 멈춤
  - `run_cases(cases: list[dict], client) -> list[dict]`
    - 문장 i마다 `method_order(["m0", "emb_large"], i)` 순서로 부른다
    - 행은 `stage2.result_row(case, m, resp, err, {"input_tokens": resp.get("input_tokens", 0), "output_tokens": resp.get("output_tokens", 0)})`에 `client_ms`를 더한 것
  - `run_dialogs(turns: list[dict], client) -> list[dict]` — `run_followups_same_run(["m0", "emb_large"], "", client_for=…, rows=turns)`
  - `main(argv)`: `python -m measure.preview_time --small <url> --large <url> --run r1|r2`
    - 두 주소에 질문 2개씩 깨우기(결과에서 뺌)를 한 뒤 test·q30·fu를 돈다
    - `check_modes`를 거쳐 `evaluation/results/emb-rollout-preview-<세트>-<run>-<날짜>.csv`에 쓴다. test·q30은 `COLUMNS + ["client_ms"]`, fu는 `FU_COLUMNS`이고, 파일이 이미 있으면 멈춘다
    - 화면에는 파일 경로와 세트별 오류 행 수만 찍는다
  - `read_preview_results(paths: list[Path]) -> dict[str, list[dict]]` — 정확히 세 세트 × r1·r2(6개)여야 하고, 행에 `run`을 붙인다
  - `emb_rollout` CLI `preview-summary <6개>` → `{"time": time_summary(...), "cost": cost_summary(...)}`를 JSON으로 찍는다

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```python
def test_post_ask_refuses_production_url(): ...         # "https://pyeobom.help" → ValueError
def test_post_ask_sends_bypass_header_and_debug(): ...  # 가짜 opener가 받은 Request: 머리글 x-vercel-protection-bypass, 주소 끝 "/api/ask?debug=true"
def test_post_ask_non_json_is_error(): ...              # 본문 "<html>" → {"error_code": "NOT_JSON"}
def test_run_cases_alternates_methods(): ...            # 문장 0: m0 → emb_large, 문장 1: emb_large → m0
def test_run_cases_row_tokens_and_cost(): ...           # 응답 input 100·output 10 → cost_usd == stage2.cost_usd(100, 10)
def test_run_dialogs_history_within_method(): ...       # emb_large 2턴의 history 답 = emb_large 1턴 답
def test_check_modes_stops_on_wrong_bundle(): ...       # ("emb_large", None) 하나 → SystemExit
def test_read_preview_results_needs_six_files(): ...
```

- [ ] **Step 2:** 실패 확인 → `test(measure)` 커밋
- [ ] **Step 3:** 구현
- [ ] **Step 4:** 통과 확인
- [ ] **Step 5:** `feat(measure)` 커밋

### Task 5: 반영 도구와 코드 검토 관문

**Files:**
- Modify: `measure/emb_rollout.py`, `tests/measure/test_emb_rollout.py`

**Interfaces:**
- Produces:
  - `ROLLOUT = OUT/"rollout"`(git 밖)
  - `backup_embeddings(rows: list[tuple[int, str]], out: Path) -> str` — `SELECT id, embedding::text FROM chunks ORDER BY id`의 행을 JSON Lines로 쓰고 SHA-256을 돌려준다. `out`이 있으면 멈춤
  - `plan_new_embeddings(production: list[BundleChunk], bundle_rows: dict[int, tuple[BundleChunk, str]]) -> tuple[dict[int, str], list[BundleChunk]]` — `production`은 운영 `chunks` 전부(3모델 + FX21 + SEW 행, `emb_large.production_chunks`). 한 벌 행과 doc_id·page·content가 같으면 그 임베딩을 다시 쓰고(설계 6절 반영 덧붙임), 아니면 새로 만들 목록에 넣는다
  - `apply_embeddings(conn, new: dict[int, str], expected_ids: set[int]) -> int`
    - `set(new) != expected_ids`이면 DB에 손대기 전에 멈춘다
    - 한 트랜잭션에서 `UPDATE chunks SET embedding = %s::vector WHERE id = %s`를 돌린다. 바뀐 행 수의 합이 `len(new)`와 다르면 예외를 내 되돌린다
  - `restore(conn, backup: Path, sha256: str) -> int` — 해시가 다르면 멈추고, 같으면 `apply_embeddings`
  - CLI: `rollout-backup`(백업 + 한 행을 읽어 운영과 대조) | `rollout-prepare`(새 임베딩을 `ROLLOUT/new.jsonl`에, 장부 행 먼저) | `rollout-apply --user-approved` | `rollout-restore --user-approved <sha256>`
    - 화면에는 행 수, SHA-256, 시각(KST ISO)만 찍는다
    - `--user-approved`가 없으면 DB에 쓰지 않고 멈춘다

- [ ] **Step 1: 실패하는 테스트를 쓴다**

```python
def test_backup_refuses_existing(tmp_path): ...
def test_plan_reuses_same_text_only(): ...              # 같은 글 1개는 다시 씀, content가 다른 1개는 새로 만들 목록
def test_apply_embeddings_ids_mismatch_stops_before_db(): ...   # 가짜 conn의 transaction()이 열리지 않음
def test_apply_embeddings_rolls_back_on_count_mismatch(): ...   # 한 행의 rowcount 0 → 예외, 가짜 conn에 되돌림 기록
def test_restore_hash_mismatch_stops(tmp_path): ...
def test_rollout_apply_requires_user_approved_flag(): ...
```

- [ ] **Step 2:** 실패 확인 → `test(measure)` 커밋
- [ ] **Step 3:** 구현
- [ ] **Step 4:** `pytest -q -m "not integration"` → 모두 통과, 통과 수를 보고 → `feat(measure)` 커밋
- [ ] **Step 5: 코드 검토 관문.** `superpowers:requesting-code-review`로 새 검토자를 한 번 띄운다(Opus · xhigh). 요청문에는 다음을 적는다
  - 폼 응답 파일과 `evaluation/paraphrase_heldout_v22.csv`(아직 없음)를 읽지 말 것
  - Review Focus 5줄을 볼 것
  - 지적은 고치기 전에 보고한다. 측정·판정·운영에 닿는 지적은 사용자가 정한다
- [ ] **Step 6:** push → PR. 병합은 병합 블록으로 한다. 병합 뒤 운영 배포가 Ready인지와 운영 `/api/health` 200을 확인해 보고한다(운영 동작은 그대로, debug 응답에 키만 더해짐)

### Task 6: 측정 (설계 6절 0·A~E, `docs/emb-rollout-results`)

멈춤 표시(**멈춤**)가 있는 곳은 사용자나 채팅 Claude의 일이 끝날 때까지 기다린다.

- [ ] **Step 1: 0 준비 — 열기 파일.** 결정기록 046이 든 main 커밋으로 `python -m measure.emb_rollout open <커밋>`를 돌린다
- [ ] **Step 2: 0 준비 — 남은 사람 문장.**
  - git 밖 스크립트 `measure/out/emb-rollout/prep_heldout.py`로 v1.97 Task 2와 같은 규칙을 적용한다. 숫자만 출력하고, 대상은 폼 3·4·5행의 개발용 카드 12장, 기대 근거는 카드 그대로, id는 `h<카드>-<응답자>`
  - 카드와 다른 것을 묻는 문장 후보는 `docs/Claude outputs/v22-heldout-review.md`에 적는다 → **멈춤**: 채팅 Claude가 설명서 원문으로 대조하고 사용자가 확정한다
  - `build_heldout` → 행 수·SHA-256·바꾼 행 수를 보고 → 커밋
- [ ] **Step 3: A — FX21 실험 조각.** 장부 행을 적고 `check_budget`을 통과시킨 뒤 `estimate-fx21` → `add-fx21` → `verify-fx21`(대조 0)를 돌린다. 행 수와 글자 수를 보고한다
- [ ] **Step 4: 카드 글과 Gemini 문장.**
  - 응답 CSV 머리줄에서 카드 22장의 번호와 글만 `docs/Claude outputs/v22-card-texts.md`에 쓴다(응답은 넣지 않음). 설문 맨 위 안내 글이 응답 CSV에 없으면 사용자가 폼 편집 화면에서 복사해 준다
  - **멈춤**: 채팅 Claude가 FX21 카드 초안(6장 안팎, 원문 대조)을 쓰고 사용자가 확정한다 → `evaluation/emb_rollout_fx21_cards.json`으로 커밋
  - **멈춤**: 채팅 Claude가 Gemini 입력문 두 개(열린 카드 22장, FX21 카드)를 만든다. 사용자가 Gemini 채팅 창에 붙여 넣고 결과를 `measure/out/emb-rollout/gemini-open.txt`·`gemini-fx21.txt`로 저장한 뒤, Gemini 화면의 모델 이름과 날짜를 알려 준다
  - `python -m measure.emb_rollout ai-files` → SHA-256과 행 수를 보고한다. 두 파일은 B를 돌리기 전에 커밋한다
- [ ] **Step 5: B — AI 문장 시험(기준 4a).** 장부 행을 적은 뒤 `python -m measure.emb_rollout ai-test` → 결과를 보고한다
- [ ] **Step 6: C — 방향 확인(기준 4b).** `python -m measure.emb_rollout ai-direction` → 결과를 보고한다. 4a를 통과하지 못했어도 기록용으로 돌린다
- [ ] **Step 7: D — 로컬 측정.** 장부 행을 적고 아래 네 명령을 차례로 돌린다. 화면에는 결과 파일 경로와 오류 행 수만 보고한다
  - `python -m measure.stage2 evaluation/paraphrase_heldout_v22.csv --methods m0 emb_large --label emb-rollout-heldout-r1 --open-test-set`
  - 같은 명령을 `-r2`로
  - `python -m measure.stage2 evaluation/emb_rollout_fx21_cases.csv --methods m0 emb_large --label emb-rollout-fx21-r1`
  - 같은 명령을 `-r2`로
- [ ] **Step 8: 판정지.**
  - `python -m measure.stage2 <heldout r1> <heldout r2> --blind --label emb-rollout-heldout`, FX21도 같은 방법으로 만든다 → 대응표 SHA-256 두 개를 판정 전에 커밋한다
  - 판정지 사본을 `docs/Claude outputs/v22-judge/`에 둔다 → **멈춤**: 채팅 Claude가 판정 화면을 만들고 사용자가 모두 판정한다. 판정 파일은 `docs/Claude outputs/v22-judge/<라벨>-verdicts.txt`이고 줄 모양은 `답 <번호>: <판정>`
- [ ] **Step 9: E — 미리보기 준비.** **멈춤**: 사용자가 채팅 Claude의 단계별 가이드로 두 가지를 한다
  - 미리보기 환경 변수 `SEARCH_BUNDLE=emb_large`를 브랜치 `exp/v22-large`에만 둔다. 브랜치별 미리보기 변수를 둘 수 없으면 멈추고 사용자가 정한다
  - 측정 전용 보호 우회 값을 만들어 로컬 `.env`의 `VERCEL_AUTOMATION_BYPASS_SECRET`에 넣는다
  - 그 뒤 `vercel env ls`(이름과 적용 환경만)로 미리보기에 `DATABASE_URL`·`OPENAI_API_KEY`·`OPENAI_EMBED_MODEL`·`OPENAI_CHAT_MODEL`과 `exp/v22-large`의 `SEARCH_BUNDLE`이 있는지 보고한다
- [ ] **Step 10: E — 미리보기 배포.**
  - main 커밋 위에 빈 커밋을 하나씩 만들어 push한다(`git commit-tree main^{tree} -p main -m "chore(measure): 미리보기 시간 측정용 배포(small)"` → `git push origin <커밋>:refs/heads/exp/v22-small`, large도 같게)
  - 두 배포가 Ready가 되면 주소를 보고한다
  - 각 주소에 `/api/ask?debug=true` 한 번(장부 행 먼저)으로 `search_bundle`이 small `None`·large `"emb_large"`인지 확인한다
- [ ] **Step 11: E — 측정(기준 1).** 장부 행(364답, 약 0.142)을 적은 뒤 `python -m measure.preview_time --small <주소> --large <주소> --run r1`, 이어서 `--run r2`를 돌린다. 그다음 `python -m measure.emb_rollout preview-summary <6개>`의 시간·비용 숫자를 보고한다(로컬 +53.0ms와 나란히)
- [ ] **Step 12: E — 정리.** **멈춤**: 사용자가 보호 우회 값과 `SEARCH_BUNDLE` 미리보기 변수를 지운다. Claude Code는 사용자 확인을 받은 뒤 `exp/v22-small`·`exp/v22-large` 원격 브랜치를 지운다
- [ ] **Step 13: 판단.** `python -m measure.emb_rollout decide`를 돌린다
  - 인자는 `--heldout-verdicts`, `--fx21-verdicts`, `--v197-verdicts "docs/Claude outputs/v197-judge/v197-test-verdicts-final.txt"`, `--ledger-total <장부 실제 칸 합, count.py sum으로 셈>`, `--balance <사용자 화면 US$>`
  - v197 판정 파일은 SHA-256 `6464e30c4b2be8e70f6132716911f879b8f33ae0610e9232f4ceb621143f9f97`(결정기록 042)이 맞는지 먼저 확인한다
  - 결과를 보고한다: `decide` JSON 전부, `three_way`(v1.97 확인용 30문장 · 남은 사람 문장 · 합친 것), 경계 판정을 large에 불리하게·유리하게 뒤집었을 때 결론이 바뀌는지, 결정기록 032 "다시 볼 조건"에 맞는 환각이 있었는지
  - **멈춤**: 사용자가 결과를 확인한다. "반영"이면 Task 7, "반영 안 함"이면 Task 8로 간다

### Task 7: 반영 (결론이 "반영"일 때만, v1.9 설계 8절 + 설계 6절 덧붙임)

- [ ] **Step 1:** **멈춤**: DB 작업 전에 사용자 확인을 받는다
- [ ] **Step 2:** `rollout-backup` → 행 수, SHA-256, 한 행 대조 결과를 보고한다
- [ ] **Step 3:** 장부 행을 적은 뒤 `rollout-prepare` → 다시 쓴 수와 새로 만든 수를 보고한다
- [ ] **Step 4:** **멈춤**: 사용자가 채팅 Claude 가이드로 운영(Production) 환경 변수 `OPENAI_EMBED_MODEL=text-embedding-3-large`, `OPENAI_EMBED_DIMENSIONS=1536`을 바꾸고 다시 배포한다. 배포가 운영에 올라간 시각을 알려 준다. 로컬 `.env`의 같은 두 값도 사용자가 바꾼다
- [ ] **Step 5:** 알림을 받으면 바로 `rollout-apply --user-approved`를 돌린다 → 트랜잭션이 끝난 시각과 섞인 시간(배포가 운영에 올라간 시각 ~ 트랜잭션 끝)을 보고한다. 15분을 넘으면 Step 8로 간다
- [ ] **Step 6:** `evaluation/run_config.py` `PRODUCTION`의 `openai_embed_model`을 `"text-embedding-3-large"`로, `openai_embed_dimensions`를 `1536`으로 고치고 주석을 바꾼다(반영 날짜, 결정기록 047) → 테스트 통과 → 커밋
- [ ] **Step 7: 반영 뒤 확인.** 장부 행을 적고 아래를 차례로 한다
  - 운영 `/api/health`
  - 5C 1회: `measure/out/emb-large/5c.csv`(해시 확인)로 `python -m measure.stage2 … --methods m0 --label emb-rollout-after-5c`
  - 운영 30문항 2회: `python -m evaluation --label emb-rollout-after-r1`, 이어서 `-r2`
  - FX21 확인 질문 1회: `python -m measure.stage2 evaluation/emb_rollout_fx21_cases.csv --methods m0 --label emb-rollout-after-fx21`
  - 결과 CSV를 판정 전에 커밋한다 → **멈춤**: 사용자가 판정한다(30문항 ⑰ 정답 24/30 이상·환각 0, FX21 환각 0)
- [ ] **Step 8: 되돌리기 조건.** 다음 중 하나라도 있으면 되돌린다
  - 조건: 30문항 합격선 미달, 환각, FX21 환각, 오류, 섞인 시간 15분 넘김
  - 절차: **멈춤**(사용자 확인) → `rollout-restore --user-approved <백업 SHA-256>` → 사용자가 운영 환경 변수를 되돌리고 다시 배포 → `run_config` 되돌림 커밋
  - 되돌렸으면 결론은 "되돌림"으로 기록한다

### Task 8: 기록과 PR

**Files:**
- Create: `docs/결정기록/047-임베딩-large-깊게-측정-결론.md`, `docs/평가/embedding-large-rollout.md`
- Modify: `docs/개발일지/<작업 날짜>.md`, `docs/AI-실수-기록.md`, `README.md`(지원 구조 그림의 임베딩 이름 — 반영했을 때만), `evaluation/results/`(결과 CSV·settings·대응표)

- [ ] **Step 1:** 리포트를 쓴다. 맨 위에 "정리"(결론, 기준별 결과, 사용자 가치 지표 "10번 물으면 맞는 답 ○ · 못 찾음 ○ · 틀린 내용 ○"와 분모)를 두고, 이어서 장부, 측정 전 결정(046 링크), 단계별 결과, 한계(설계 11절 전부와 실행 중 생긴 것)를 적는다. 답 글·설명서 글·사람 문장은 넣지 않는다
- [ ] **Step 2:** 결정기록 047을 쓴다(반영 / 반영 안 함 / 되돌림과 근거, 명시적 예외, 계획과 다른 것)
- [ ] **Step 3:** 개발일지와 AI-실수-기록에 이 작업에서 생긴 AI 실수(채팅 Claude / Claude Code로 나눔)를 적고, `python scripts/count.py ai-mistakes` 출력을 보고한다
- [ ] **Step 4:** `superpowers:requesting-code-review`로 최종 검토를 한 번 받는다(Opus · xhigh, 남은 사람 문장·판정 원문 읽기 금지를 요청문에). 지적은 고치기 전에 보고한다
- [ ] **Step 5:** 커밋 → push → PR. 병합은 병합 블록으로 하고, 병합 해시를 보고한다
- 채팅 Claude가 할 일: 노션 하루 페이지(단계 "v2.2" — 데이터 소스 "단계" 선택지에 기존 13개를 모두 그대로 나열한 채 "v2.2"를 먼저 더함), 노션 펴봄 페이지 상태 줄, 인수인계 노트
