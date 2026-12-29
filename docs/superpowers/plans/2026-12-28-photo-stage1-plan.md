# 사진으로 묻기(v4.2) 1단계: 설명서 읽기 실행 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 설명서에서 글자로 읽지 못한 55쪽을 읽어, 지금 모델의 빠진 쪽을 채우고 삼성 드럼 `WW90T3000KW`를 다섯째 모델로 넣는다.

**Architecture:** 읽은 글은 git 밖 `data/read_pages/`에 두고 저장소에는 쪽마다 SHA-256만 둔다. 적재할 때 그 쪽만 읽은 글로 바꿔 끼우고, 그 뒤 흐름(쪽 표시 지우기 → 800자 조각 → 임베딩)은 지금 그대로 쓴다. 지금 모델의 조각은 이미 있는 실험 표 `bundle_chunks`의 복사본으로 먼저 재고, 통과한 뒤 같은 조각과 임베딩을 운영 `chunks`에 넣는다.

**Tech Stack:** Python(pypdfium2 5.14.0, pillow 13.0.0), OpenAI Responses API(`gpt-6-luna`), Neon pgvector, 비교용 Node 도구(kordoc 4.26.24, tesseract.js 7.0.0)

**Spec:** `docs/superpowers/specs/2026-12-28-photo-design.md`(사용자 승인 (272)). 이 계획은 5-1 · 6-1 · 6-2 · 7절을 맡는다. 라벨 · 표시창 화면(5-2 ~ 5-7)은 2 · 3단계 계획에서 다룬다

★ = 채팅 Claude가 정해 제안한 것

## Global Constraints

- 답하는 코드(`app/ask`, `app/retrieval`, `app/answer`)와 화면 코드(`public/app.js`, `public/styles.css`)는 고치지 않는다. 운영 설정(`evaluation/run_config.py` PRODUCTION)도 바꾸지 않는다
- 설명서 본문, 읽은 글, 정답 글, 답 글은 저장소 · 커밋 메시지 · PR · 보고에 넣지 않는다. 이런 자료는 `data/read_pages/`와 `measure/out/photo/`(둘 다 git 밖)에만 두고, 저장소에는 SHA-256과 숫자만 남긴다
- AI를 부르는 일은 리포트 `docs/평가/photo.md`의 "장부" 표에 줄을 먼저 적고 `check_budget(앞 줄들, 새 예상, cap_usd=0.30)`을 통과한 뒤 실행한다. 잔액은 1달러 이상 남긴다. `ingest/add_model.py`의 `--estimate-usd`에는 이 장부의 예상 값을 그대로 넣고, `evaluation/phase2/ledger.csv`에는 줄을 더하지 않는다 ★
- 첫 호출 하나의 실제 비용이 쪽당 어림(0.00105달러)의 1.5배를 넘으면 멈추고 보고한다
- 기준 숫자는 사용자가 Task 3의 수치를 본 뒤 정한다. 그 전에 코드나 문서에 기본값으로 넣지 않는다
- 결과를 보고 다시 돌리지 않는다. 오류로 멈추면 원인을 보고하고 사용자가 정한다
- 정답 글, 질문, 요청문은 받은 파일 그대로 쓰고 SHA-256을 먼저 커밋한 뒤 잰다
- `.env`의 값은 화면에 내지 않는다. 테스터 이름은 어디에도 적지 않는다
- 운영 DB에 쓰는 일은 셋뿐이다: 새 모델 적재(`add_model ingest`), 가이드 연결(`link-guide` 세 번), 빠진 쪽 조각 바꾸기(Task 7). 마지막 것은 실행 직전에 사용자 확인을 받는다. `bundle_chunks`에 복사본을 넣는 일은 운영 화면에 영향이 없다
- 커밋 규칙은 `CLAUDE.md` 그대로다(실패하는 테스트 커밋 → 구현 커밋). scope는 `ingest` · `measure` · `catalog` · `evaluation` · `docs`
- 새 의존성은 개발용 둘뿐이다: `requirements-dev.txt`의 `pillow==13.0.0`(지금 `.venv`에 이미 있는 버전을 적는 것), `measure/package.json`의 비교 도구. `requirements.txt`는 그대로 둔다

## Review Focus

1. 읽은 글 파일이 없거나 한 글자라도 바뀐 채 적재하는 것 → 조용히 깨진 PDF 글로 넣지 않고 멈추며, 어느 문서 몇 쪽인지만 알린다 (Task 1 `test_missing_file_stops`, `test_changed_file_stops`)
2. AI가 쪽을 끝까지 옮기지 못하고 토큰 상한에서 끊기는 것 → 반쪽 글을 저장하지 않고 멈춘다 (Task 2 `test_incomplete_response_raises`)
3. 읽기를 중간에 멈췄다가 다시 실행하는 것 → 이미 읽은 쪽은 다시 부르지 않고 덮어쓰지도 않는다(비용이 두 번 나가지 않고, 대조해 고친 글이 사라지지 않는다) (Task 2 `test_existing_page_is_not_read_again`)
4. 운영 조각을 바꾸는 도중에 오류가 나거나, 백업한 뒤 운영 조각이 달라진 것 → 하나도 바뀌지 않은 채 멈춘다 (Task 5 `test_apply_rolls_back_on_count_mismatch`, `test_apply_stops_when_production_changed`)
5. 두 모델의 규격이 한 표에 있는 쪽에서 모델 이름이 떨어져 나가는 것 → 읽은 글의 규격 줄마다 모델명이 붙어 있다 (Task 4 Step 3 대조 목록, Task 6 확인 질문에 규격 1개)

## 브랜치 전략

| 브랜치 | Task | 내용 |
| --- | --- | --- |
| `docs/photo-plan` | 0 | 설계 · 계획 · 스킬 둘 · 지난 기록 |
| `feat/read-pages` | 1, 2, 3 앞부분, 5 앞부분 | 읽은 글 끼우기, 읽는 도구, 비교 도구, 복사본과 바꾸기 도구(AI 비용 0) |
| `docs/photo-stage1` | 3 ~ 5 | 비교 결과, 결정기록 050, 55쪽 해시, 복사본 측정 |
| `feat/model-washer-samsung-ww90t` | 6 | 다섯째 모델(합격한 뒤에만 병합. 병합하면 운영 화면에 나온다) |
| `docs/photo-stage1-after` | 7 | 결론, 운영 조각 바꾸기, README와 문서 |

브랜치는 한 번에 하나만 연다. 실행은 `superpowers:executing-plans`로 직접 하고, 새 눈으로 보는 검토는 두 번이다 ★(되묻기 때와 같은 방식): `feat/read-pages`의 PR을 올리기 전, Task 7 Step 2.

**하는 순서:** Task 0 → Task 1 → Task 2 → Task 3 Step 1 ~ 3 → Task 5 Step 1 → 검토와 PR → Task 3 Step 4부터 차례로.

---

### Task 0: 설계 · 계획 · 스킬 넣기 (문서만, AI 비용 0)

**Files:**
- Create: `docs/superpowers/specs/2026-12-28-photo-design.md`, `docs/superpowers/plans/2026-12-28-photo-stage1-plan.md`, `docs/개발일지/2026-12-28.md`, `.claude/skills/security-and-hardening/`, `.claude/skills/mobile-native/`
- Modify: `.gitattributes`, `skills-lock.json`, `README.md`("외부 스킬과 라이선스"), `CLAUDE.md`("스킬" 두 줄), `docs/개발일지/2026-12-26.md`, `docs/AI-실수-기록.md`

- [ ] **Step 1:** 전달받은 파일의 SHA-256을 지시 블록의 값과 대조한다. 다르면 멈춘다
- [ ] **Step 2:** 두 문서를 넣고 `.gitattributes`에 `text eol=lf` 줄을 더한다. 스테이지된 내용의 SHA-256이 Step 1과 같은지 본다
- [ ] **Step 3:** 스킬 둘을 프로젝트 범위로 설치하고 원본 커밋의 파일과 같은지 본다. README에 출처 · 커밋 · 라이선스, CLAUDE.md에 쓰는 조건을 적는다
- [ ] **Step 4:** 개발일지와 AI 실수 기록에 지시 블록의 글을 옮긴다
- [ ] **Step 5:** 커밋 → push → PR

### Task 1: 읽은 글 끼워 넣기

**Files:**
- Create: `ingest/read_pages.py`, `data/read_pages.json`(내용 `{}`)
- Modify: `ingest/load.py`, `ingest/add_model.py`, `.gitignore`(`data/read_pages/`)
- Test: `tests/ingest/test_read_pages.py`, `tests/ingest/test_load_manual.py`, `tests/ingest/test_add_model.py`

**Interfaces:**
- Consumes: `extract_pages(pdf_path) -> list[tuple[int, str]]`
- Produces(`ingest/read_pages.py`):
  - `READ_DIR = ROOT / "data" / "read_pages"`, `MANIFEST = ROOT / "data" / "read_pages.json"`
  - 파일 자리 `data/read_pages/<문서 id>/<쪽 세 자리>.txt`(UTF-8 · LF). 목록 모양 `{"<문서 id>": {"<쪽>": "<sha256>"}}`, 해시는 파일 바이트 그대로
  - `page_path(doc_id: str, page: int, read_dir: Path = READ_DIR) -> Path`
  - `overlay(doc_id: str, pages: list[tuple[int, str]], *, read_dir: Path = READ_DIR, manifest: Path = MANIFEST) -> list[tuple[int, str]]`: 목록에 있는 쪽만 읽은 글로 바꾼다. 쪽 수와 순서는 그대로. `[글자 없음]`만 있는 쪽은 빈 글로 바꾼다
  - `write_manifest(doc_id: str, pages: list[int], *, read_dir=READ_DIR, manifest=MANIFEST) -> dict[str, str]`: 그 문서의 쪽들 해시를 목록에 적는다. 다른 문서의 줄은 건드리지 않는다

- [ ] **Step 1: 실패하는 테스트**

```python
# tests/ingest/test_read_pages.py  (tmp_path에 가짜 글과 목록을 만든다)
def test_overlay_replaces_only_listed_pages(tmp_path): ...  # [(1,"가"),(2,"깨짐")] + 목록 2쪽 → [(1,"가"),(2,"읽은 글")]
def test_document_without_manifest_is_unchanged(tmp_path): ...  # 받은 목록과 같음
def test_missing_file_stops(tmp_path): ...    # ValueError, 메시지에 문서 id와 쪽만 있고 글은 없음
def test_changed_file_stops(tmp_path): ...    # 한 글자를 바꾸면 ValueError
def test_listed_page_outside_pdf_stops(tmp_path): ...  # PDF에 없는 쪽 번호가 목록에 있으면 ValueError
def test_no_text_page_becomes_empty(tmp_path): ...     # "[글자 없음]" → ""
# tests/ingest/test_load_manual.py
def test_manual_chunks_use_read_text(monkeypatch, tmp_path): ...  # build_chunks가 읽은 글의 조각을 냄, 다른 쪽 조각은 그대로
# tests/ingest/test_add_model.py
def test_check_counts_read_text_as_text(monkeypatch, tmp_path): ...  # 글자 없는 4쪽 중 4쪽을 읽은 글로 채우면 ok True
def test_codes_come_from_read_text(monkeypatch, tmp_path): ...       # 읽은 글의 "4E"가 후보에 나옴
```

- [ ] **Step 2:** `python -m pytest tests/ingest/test_read_pages.py -v` → 모듈이 없어 실패. 테스트만 커밋
- [ ] **Step 3: 구현.** `load.chunks_with_sources`는 `extract_pages(path)`의 결과를, `add_model.check_document` · `error_code_candidates`는 `extract(…)`의 결과를 `overlay(doc["id"], …)`에 통과시킨다. `_manual_page_count`는 쪽 수만 세므로 그대로 둔다
- [ ] **Step 4:** `python -m pytest tests/ingest -m "not integration"` 통과. 지금 있는 문서의 조각이 하나도 달라지지 않았는지 확인한다: 고치기 전과 뒤의 `build_chunks` 결과를 문서 12개 모두에서 비교해 다른 문서 수 0
- [ ] **Step 5:** 구현 커밋

### Task 2: 쪽 읽는 도구

**Files:**
- Create: `ingest/page_reader.py`, `ingest/prompts/read_page_v1.txt`(전달받은 파일, SHA-256 `3105594048734ac857cb03aeab253a154e00300950a59e934cc32d0828f506c5`)
- Modify: `requirements-dev.txt`
- Test: `tests/ingest/test_page_reader.py`

**Interfaces:**
- Consumes: Task 1의 `page_path`, `check_budget`
- Produces:
  - `MODEL = "gpt-6-luna"`, `LONG_SIDE = 1856`, `MAX_OUTPUT_TOKENS = 6000`★, `PROMPT_SHA256`(위 값), `prompt_sha256() -> str`(줄 끝을 LF로 맞춰 셈)
  - `render_page(pdf_path: str, page: int, long_side: int = LONG_SIDE) -> bytes`: PNG. 긴 변이 정확히 `long_side`
  - `PageRead(text: str, input_tokens: int, output_tokens: int, ms: int)`와 `cost_usd` 속성(입력 0.10 · 출력 0.50달러 / 100만 토큰, `measure/stage2.py`와 같은 단가)
  - `read_page(png: bytes, *, effort: str, client) -> PageRead`: Responses API. 시스템 글은 요청문, 사용자 글은 `{"type": "input_image", "image_url": "data:image/png;base64,…", "detail": "high"}` 하나. `store=False`, `reasoning={"effort": effort}`. `status`가 `completed`가 아니거나 글이 비면 `RuntimeError`
  - CLI `python -m ingest.page_reader --doc-id <id> --pdf <자리> --pages 1-52 --effort <none|low> --estimate-usd <예상> --out <폴더>`: 쪽마다 글 파일과 `usage.jsonl` 한 줄(쪽, 토큰, 시간, 비용). `--doc-id`는 저장할 자리에만 쓴다(WW90T는 Task 6 전까지 `documents.json`에 없다). `--out` 기본값은 `data/read_pages/<문서 id>/`. 첫 쪽을 읽은 뒤 비용이 0.00105 × 1.5를 넘으면 멈춘다. 화면에는 쪽 번호와 숫자만 낸다

- [ ] **Step 1: 실패하는 테스트** (가짜 client, 글자 몇 개만 그린 작은 PDF를 테스트 안에서 만든다)

```python
def test_render_long_side_is_1856(tmp_path): ...          # PNG 크기의 긴 변 == 1856
def test_request_shape(): ...                             # model, detail "high", store False, effort 전달, 시스템 글 == 요청문
def test_incomplete_response_raises(): ...                # status "incomplete" → RuntimeError, 파일 없음
def test_existing_page_is_not_read_again(tmp_path): ...   # 이미 파일이 있는 쪽은 client 호출 0번, 내용 그대로
def test_first_page_over_estimate_stops(tmp_path): ...    # 첫 쪽 비용 0.0016 → 멈춤, 두 번째 호출 없음
def test_prompt_hash_matches(): ...                       # prompt_sha256() == PROMPT_SHA256
```

- [ ] **Step 2:** 실패 확인 → 테스트 커밋 → 구현 → `python -m pytest tests/ingest/test_page_reader.py -v` 통과 → 구현 커밋. 이 Task에서는 실제 AI를 부르지 않는다

### Task 3: 도구 비교

**Files:**
- Create: `measure/page_compare.py`, `measure/page_ocr.mjs`, `measure/page_answers.json`(정답 글의 SHA-256), `docs/평가/photo.md`, `docs/결정기록/050-사진-설명서-읽기-도구와-기준.md`
- Modify: `measure/package.json`, `measure/package-lock.json`
- Test: `tests/measure/test_page_compare.py`

**Interfaces:**
- Consumes: `render_page`, `read_page`, `ingest.plaintext.markdown_to_plain`
- Produces:
  - `PAGES = [("manual-samsung-ww90t", p) for p in (5, 12, 14, 23, 33, 35, 42, 46, 47, 49, 51)] + [("manual-samsung-wd90h25", 79)]`. WW90T는 아직 `documents.json`에 없으므로 PDF 자리(`data/manuals/WW90T3000KW_WW90T3100KW_2026-04-09.pdf`)를 이 파일에 적는다
  - `TOOLS = ("luna-none", "luna-low", "kordoc", "tesseract")`. 네 도구에 `render_page`로 만든 같은 PNG를 준다
  - `normalize(text) -> str`: NFKC 뒤 모든 빈칸 · U+FEFF와 `· • ∙ ‧ ◦ ● ■ ▶ ► - – — ― | _ * #`를 지우고 `∼`를 `~`로 바꾼다
  - `line_errors(line: str, text: str) -> int`: 아래 코드
  - `char_error_rate(answer: str, output: str) -> float`: 정답 글의 줄마다 `line_errors(normalize(줄), normalize(출력 전체))`를 더해 정답 글자 수로 나눈다. 글의 순서가 달라도 틀린 것으로 세지 않는다. `{5C|SC}`처럼 적힌 곳은 하나로 바꿔 본 것 가운데 가장 적은 오류를 쓴다
  - `tokens(text: str) -> list[str]`, `token_hits(answer: str, output: str) -> tuple[int, int]`: (맞은 수, 정답의 수). 같은 값이 세 번 나오면 세 번 맞아야 한다. `{A|B}`는 둘 가운데 하나가 있으면 맞음. 대소문자는 가리지 않는다
  - `extra_lines(answer: str, output: str) -> list[str]`: `normalize`한 길이가 4 이상이고 `line_errors(출력 줄, 정답 전체)`가 그 길이의 30%를 넘는 출력 줄
  - CLI `render`, `run <도구>`, `score`. 정답 글은 `measure/out/photo/answers/<문서 id>/<쪽 세 자리>.txt`, 도구의 출력은 `measure/out/photo/compare/<도구>/` 아래 같은 모양이다. `score`는 `measure/page_answers.json`의 해시와 정답 글 파일이 맞는지 먼저 본다. 결과 표(도구마다 글자 오류 비율, 숫자 · 코드 · 단위 맞은 비율, 쪽당 평균 시간 · 비용, 갈래별 값)는 숫자만 `docs/평가/photo.md`에, `extra_lines`는 `measure/out/photo/compare/extra-<도구>.md`에 쓴다

```python
UNITS = "kg|g|mm|cm|m|mL|ml|L|kWh|kW|W|V|Hz|A|°C|dB|rpm|MPa|%|분|시간|초|년|개월|주|일|회|번|개|배"
TOKEN = re.compile(rf"\{{[^}}]*\}}|(?<![A-Za-z0-9])(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{{2,}}(?![A-Za-z0-9])"
                   rf"|\d+(?:[.,:/-]\d+)*(?:{UNITS})?|(?<![A-Za-z0-9])[A-Z]{{2,4}}(?![A-Za-z0-9])")
# 먼저 NFKC, 그다음 숫자 사이의 x · ×를 빈칸으로, 숫자와 단위 사이의 빈칸을 없앤다

def line_errors(line: str, text: str) -> int:
    """line을 text 안의 가장 비슷한 곳에 맞췄을 때 고쳐야 할 글자 수(Myers 비트 계산)."""
    if not line:
        return 0
    m = len(line)
    mask, top = (1 << m) - 1, 1 << (m - 1)
    peq = {}
    for i, c in enumerate(line):
        peq[c] = peq.get(c, 0) | (1 << i)
    pv, mv, score, best = mask, 0, m, m
    for c in text:
        eq = peq.get(c, 0)
        xv = eq | mv
        xh = (((eq & pv) + pv) ^ pv) | eq
        ph, mh = (mv | ~(xh | pv)) & mask, pv & xh
        score += bool(ph & top) - bool(mh & top)
        best = min(best, score)
        ph, mh = (ph << 1) & mask, (mh << 1) & mask
        pv, mv = (mh | ~(xv | ph)) & mask, ph & xv
    return best
```

- [ ] **Step 1: 실패하는 테스트**

```python
def test_line_errors_matches_plain_count(): ...   # 임의 문자열 2,000쌍에서 표를 채우는 단순 계산과 같음(씨앗 고정)
def test_order_does_not_matter(): ...             # 정답 "가나다\n라마바", 출력 "라마바\n가나다" → 0.0
def test_wrong_digit_is_counted(): ...            # 정답 "1588-3366", 출력 "1588-3386" → token_hits (0, 1)
def test_repeated_value_needs_every_copy(): ...   # 정답 "2분 2분 2분", 출력 "2분" → (1, 3)
def test_display_code_alternatives(): ...         # 정답 "{OC|0C}", 출력 "0C"와 "OC" 모두 (1, 1), 출력 "DC"는 (0, 1)
def test_size_with_x_splits(): ...                # "600x850x600 mm" → ["600", "850", "600mm"]
def test_extra_lines_finds_invented_text(): ...   # 정답에 없는 줄만 나옴
def test_score_stops_on_changed_answer(tmp_path): ...  # 정답 글 해시가 다르면 SystemExit
```

- [ ] **Step 2:** 실패 확인 → 테스트 커밋 → 구현 → 통과 → 구현 커밋. `measure/page_ocr.mjs <kordoc|tesseract> <png…>`은 쪽마다 JSON 한 줄(`file`, `text`, `ms`)을 낸다. `measure/package.json`에는 `kordoc 4.26.24`, `tesseract.js 7.0.0`, `@tesseract.js-data/kor 1.0.0`, `@tesseract.js-data/eng 1.0.0`을 정확한 버전으로 적는다
- [ ] **Step 3: 도구가 도는지 확인(비교 12쪽 밖의 WW90T 38쪽, 로컬 도구 둘만, AI 비용 0).** kordoc은 처음 한 번 읽기 모델을 인터넷에서 받는다. 받은 뒤 `KORDOC_OFFLINE=1`로 다시 돌려 통신 없이 되는지 본다. 안 되면 시간을 더 쓰지 않고 그 사실과 오류 이름을 적고 뺀다(설계 6-1)
- [ ] **Step 4:** 리포트 `docs/평가/photo.md`를 만들고 "장부"에 설계 7절의 12줄을 예상 값 그대로 적는다. 받은 정답 글 12개의 SHA-256을 `measure/page_answers.json`에 적어 커밋한다
- [ ] **Step 5:** `run` 네 번(도구마다 한 번씩만) → `score`. 표의 숫자를 보고한다. **멈춤**: 채팅 Claude가 `extra_lines`를 읽어 지어낸 글의 수를 세고, 사용자가 도구와 기준 숫자를 정한다
  - 고르는 순서 ★: 숫자 · 코드 · 단위를 가장 많이 맞게 → 지어낸 글이 적게 → 글자 오류가 적게 → 비용이 적게
  - 모두 못 쓸 만하면 Google Cloud Vision을 넣을지 사용자가 정한다
- [ ] **Step 6:** 결정기록 050에 후보 → 수치 → 고른 이유 → 사용자가 정한 기준 숫자 → "수치를 본 뒤, 질문을 돌리기 전에 정했다"를 적고 커밋한다

### Task 4: 55쪽 읽고 대조하기

**Files:**
- Modify: `data/read_pages.json`, `docs/평가/photo.md`

- [ ] **Step 1:** 장부 줄을 확인하고 고른 도구로 WW90T 1 ~ 52쪽, WD90H25 79 · 80쪽, SQ06 1쪽을 읽는다. 비교에서 이미 읽은 12쪽은 그 파일을 옮겨 쓰고 나머지 43쪽만 새로 읽는다 ★. 고른 도구가 luna가 아니면 `measure/page_ocr.mjs`의 출력을 같은 자리에 쓴다. 오류가 난 쪽 번호만 보고한다
- [ ] **Step 2: 멈춤.** 채팅 Claude가 55쪽 모두를 원문 그림과 대조해 고친 글 파일과 고친 글자 수 · 까닭을 준다. 사용자는 WW90T 47 · 48 · 49 · 51쪽과 WD90H25 79쪽을 본다
- [ ] **Step 3: 대조 목록** (채팅 Claude가 쪽마다 확인하는 것)
  - 숫자 · 단위 · 전화번호가 원문과 같음
  - 점검문자는 DC · LC · FC · 4C(47쪽), 5C · HC · UB · OC(48쪽)로 적음
  - 규격과 보증 표의 값마다 모델명이나 품목 이름이 붙어 있음
  - 지어낸 문장, 요약, 남은 쪽 번호가 없음
- [ ] **Step 4:** 받은 글을 `data/read_pages/`에 넣고 `write_manifest`로 해시를 적는다. `[읽지 못함]`이 남은 곳이 있으면 쪽과 수를 리포트에 적는다. 커밋(목록 파일과 숫자만)

### Task 5: 빠진 쪽 — 복사본에서 재기

**Files:**
- Create: `measure/read_pages_rollout.py`, `evaluation/photo_gap_v42.csv`(받은 파일, 질문 10개. 열은 `measure/stage2.py`가 읽는 7열)
- Test: `tests/measure/test_read_pages_rollout.py`
- Modify: `.gitattributes`, `docs/평가/photo.md`

**Interfaces:**
- Consumes: `ingest.load.build_chunks`, `measure.v17_bundle.MANUAL_ID_BASE` · `bundle_exists`, `measure.emb_rollout._vector_text`
- Produces:
  - `TARGETS = {"manual-samsung-wd90h25": (79, 80), "manual-lg-sq06fa1wds": (1,)}`, `BUNDLE = "read_pages"`
  - `NewChunk(doc_id: str, page: int, content: str, embedding: str)`, 새 조각 파일 `measure/out/photo/new-chunks.jsonl`. **복사본과 운영에 이 파일의 같은 조각과 임베딩을 넣는다**(잰 것과 내보내는 것이 같게)
  - `new_chunk_rows(targets=TARGETS) -> list[tuple[str, int, str]]`: `build_chunks` 결과에서 대상 쪽만
  - `store_copy(conn, new: list[NewChunk], *, bundle: str = BUNDLE) -> dict`: 운영 `chunks`를 번호 · 글 · 임베딩 그대로 복사하되 대상 쪽은 빼고, 새 조각을 1,000,000번부터 넣는다. 한 트랜잭션. 같은 이름의 벌이 있으면 멈춘다. `{"copied", "left_out", "new"}` 수를 돌려준다
  - `backup(conn, out: Path) -> dict`: 대상 쪽의 운영 행(id, doc_id, page, content, embedding)을 JSON Lines로. `{"rows", "sha256", "chunk_variants"}` — 마지막은 그 행을 지울 때 함께 지워질 옛 실험 색인의 행 수(`ON DELETE CASCADE`)
  - `apply_new(conn, new: list[NewChunk], backup_path: Path, sha256: str) -> dict`: 한 트랜잭션에서 대상 쪽의 지금 행이 백업과 같은지(id · content) 보고 → 지우고 → 새 조각을 넣는다. 지운 수나 넣은 수가 다르면 되돌린다
  - `restore(conn, backup_path: Path, sha256: str) -> dict`: 대상 쪽의 행을 지우고 백업 행을 원래 번호로 되넣는다
  - CLI `embed`, `copy`, `backup`, `apply --user-approved <sha256>`, `restore --user-approved <sha256>`. 뒤의 둘은 `--user-approved`가 없으면 DB를 열기 전에 멈춘다. 끝난 시각은 한국 시각으로 낸다

- [ ] **Step 1: 실패하는 테스트 → 구현**(가짜 연결, `tests/measure/test_emb_rollout.py`의 모양을 따른다)

```python
def test_new_rows_only_target_pages(monkeypatch): ...            # 79·80쪽 조각만, 78쪽은 없음
def test_copy_leaves_out_old_target_rows(): ...                  # 복사 SQL 조건에 두 문서의 쪽이 들어가고 새 번호는 1,000,000부터
def test_copy_stops_when_bundle_exists(): ...                    # 넣은 행 0
def test_apply_needs_user_approved(): ...                        # SystemExit, 연결을 열지 않음
def test_apply_stops_on_backup_hash_mismatch(tmp_path): ...      # DB에 손대기 전에 멈춤
def test_apply_stops_when_production_changed(tmp_path): ...      # 지금 행이 백업과 다르면 지우기 전에 멈춤
def test_apply_rolls_back_on_count_mismatch(tmp_path): ...       # 마지막 기록이 "rollback"
def test_restore_puts_back_original_ids(tmp_path): ...           # 백업의 id · 임베딩 그대로
```

- [ ] **Step 2:** 받은 질문 10개의 SHA-256을 커밋한다(정답 쪽 포함, 사용자 확정)
- [ ] **Step 3:** 장부 줄 확인 → `embed` → `copy`. 운영에서 대상 쪽의 조각이 몇 개인지(PDF로는 WD90H25가 4개), 복사한 수 + 뺀 수 = 운영 전체 수인지 보고한다
- [ ] **Step 4:** `python -m measure.stage2 evaluation/photo_gap_v42.csv --methods m0 read_pages --label photo-gap` → `--blind`로 판정지. 대응표 해시를 커밋한다. **멈춤**: 사용자가 판정한다
- [ ] **Step 5:** `python -m evaluation --label photo-copy-r1 --bundle read_pages`, 이어서 `-r2`. 자동 채점 리포트는 `measure/out/photo/`로 옮긴다. 판정지는 되묻기 때 쓴 `measure/out/reask/make_after_sheet.py`와 같은 방법으로 만들고 대응표 해시를 커밋한다. **멈춤**: 사용자가 판정한다. 판정 전에는 자동 채점의 정답 수와 환각 수를 보고하지 않는다
- [ ] **Step 6:** 기준(설계 6-2 셋째 · 넷째 줄)마다 넘음 / 못 넘음을 숫자로 적는다. 못 넘으면 `data/read_pages.json`에서 두 문서를 빼고 Task 6으로 간다

### Task 6: 다섯째 모델 WW90T3000KW

**Files:**
- Modify: `data/documents.json`, `data/models.json`, `data/error_codes.json`, `public/js/examples.js`, `docs/결정기록/025-제품-그림.md`, `docs/결정기록/014-근거-문서-선정.md`(덧붙임), `.gitattributes`
- Create: `public/images/models/washer-samsung-ww90t.svg`(사용자가 고른 그림), `evaluation/phase2/washer-samsung-ww90t-confirm.csv`(받은 파일), `evaluation/photo_trap_v42.csv`(받은 파일, 함정 5개)
- Test: `tests/catalog/test_registry.py`, `tests/ingest/test_documents.py`, `tests/ingest/test_add_model.py`, `tests/core/`의 다른 브랜드 코드 테스트

**정한 값 ★**

| 칸 | 값 |
| --- | --- |
| 문서 id / 모델 id | `manual-samsung-ww90t` / `washer-samsung-ww90t` |
| name / model_codes | `삼성 드럼세탁기` / `WW90T3000KW`, `WW90T3100KW` |
| title | `삼성 세탁기 사용설명서` |
| source_url / fetched_at | `https://www.samsungsvc.co.kr/download` / `2026-10-28` |
| diagnostic_refs | `["manual:47", "manual:48"]`(점검문자 표 두 쪽. 목록에 없는 글자나 `0C`로 물어도 이 쪽이 붙게) (바로잡음) 결정 (297)로 비움 |
| 이어 줄 가이드 | `guide-samsung-drum-4c`, `-5c`, `-lc` 셋만 |

- [ ] **Step 1: 실패하는 테스트 커밋.** 모델 수 5, 문서 수 13(설명서 5 + 가이드 8), `diagnostic_refs`와 `short_name` 없음, 로컬 PDF 검사의 설명서 수 5. 코드 테스트 둘: LG 모델에 `UB 에러가 떠요` · `DC 에러가 떠요`라고 물으면 `other_brand_code`가 각각 `"UB"` · `"DC"`를 내고, 삼성 모델이면 `None`
- [ ] **Step 2:** `codes`로 읽은 글의 코드 후보를 보고, `error_codes.json` 삼성에 `DC`(`manual-samsung-ww90t:47`) · `UB`(`:48`)를 더하고 `LC` · `FC` · `4C`에 `:47`, `5C` · `HC` · `OC`에 `:48`을 덧붙인다
- [ ] **Step 3:** `draft … --write` → `check`(ok True) → 그림 · 예시 질문 2개(받은 글) → `python -m pytest -m "not integration"` 통과 → 구현 커밋. 그림을 어떻게 만들었는지 결정기록 025에 한 줄 덧붙인다
- [ ] **Step 4:** 확인 질문 10개와 함정 5개의 SHA-256을 커밋한다. **적재 전에** 한다
- [ ] **Step 5:** 장부 줄 확인 → `ingest` → `link-guide` 세 번 → 새 조각 수와 연결 수 보고 → `python -m pytest tests/retrieval/test_error_codes_source.py -m integration` 통과. 모델 목록이 배포되기 전이라 운영 화면에서는 아직 고를 수 없다
- [ ] **Step 6:** `confirm --label after`(10개)와 함정 5개(`python -m measure.stage2 evaluation/photo_trap_v42.csv --methods m0 --label photo-trap`, 이어서 `--blind`로 판정지). **멈춤**: 사용자가 판정한다
- [ ] **Step 7:** `verdict`로 정답 8 이상 · 환각 0, 함정 환각 0인지 본다. 넘으면 로컬 화면에서 새 모델의 카드 · 예시 질문을 390px로 찍어 주고 `python -m measure.a11y`가 위반 0인지 본다. 못 넘으면 이 브랜치를 병합하지 않고 멈춘다(DB 되돌리기는 사용자 확인 뒤 `remove --yes`)

### Task 7: 내보내기와 기록

- [ ] **Step 1:** 결정기록 050에 결론을 덧붙인다. 빠진 쪽과 새 모델을 따로 적고, 하나만 넘었으면 그것만 내보낸다
- [ ] **Step 2:** `superpowers:requesting-code-review`로 마지막 검토를 받는다(Opus · xhigh). 지적은 고치기 전에 보고한다
- [ ] **Step 3:** 새 모델 PR 병합(병합 블록) → 운영 화면에 세탁기 모델이 네 개 보이는지, `/api/health` 200인지 확인
- [ ] **Step 4:** `backup` → 행 수 · 해시 · 함께 지워질 옛 실험 색인 수를 보고한다. **멈춤**: 사용자가 운영 조각 바꾸기를 확인한다 → `apply --user-approved <sha256>`
- [ ] **Step 5:** 장부 줄 확인 → `python -m evaluation --label photo-after`(30문항 1회, 운영 조각) → 판정지. **멈춤**: 사용자가 판정한다. 환각이나 오류가 하나라도 있으면 `restore`로 되돌린다
- [ ] **Step 6: 문서.** README 9 · 10줄(지원 모델)과 237 · 238줄(그림 속 글자 · 글자가 거의 없는 PDF)을 실제에 맞게 고친다. 기획서 749 · 750줄과 `PRD.md` 92줄은 지우지 않고 날짜와 함께 덧붙인다. 리포트의 장부 실제 값과 한계(설계 11절 가운데 1단계 것), 개발일지, AI 실수를 적는다
- [ ] **Step 7:** 커밋 → push → PR → 병합 블록
- 채팅 Claude가 할 일: 노션 하루 페이지, 인수인계 노트, 2 · 3단계 계획

## 측정 전에 채팅 Claude가 줄 것

| 무엇 | 언제까지 |
| --- | --- |
| 비교 12쪽 정답 글(사용자가 2쪽 확인) | Task 3 Step 4 |
| 대조해 고친 55쪽 | Task 4 Step 2 |
| 빠진 쪽 질문 10개와 정답 쪽 | Task 5 Step 2 |
| 확인 질문 10개 · 함정 5개 · 예시 질문 2개 | Task 6 Step 3 · 4 |
