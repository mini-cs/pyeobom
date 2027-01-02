# 사진으로 묻기(v4.2) 2 · 3단계: 라벨과 표시창 사진 실행 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 라벨 사진으로 모델을 찾고, 세탁기 표시창 사진에서 읽은 글자를 확인받아 질문으로 보내게 한다.

**Architecture:** 화면이 사진을 1600px(바로잡음, 2026-12-29) 결정 (306)으로 1024 JPEG로 줄여 `POST /api/ask/photo` 하나로 보낸다. 서버는 AI에게 글자만 읽게 하고, 모델과 에러 코드를 맞추는 일은 코드가 한다. 읽은 글자는 사용자가 확인한 뒤에만 지금의 `/api/ask`로 간다. `PHOTO_MODEL`이 비면 모두 꺼진다.

**Tech Stack:** FastAPI, OpenAI Responses API, 순수 JS 모듈, Playwright(chromium · webkit), 비교용 httpx · RapidOCR · tesseract

**Spec:** `docs/superpowers/specs/2026-12-28-photo-design.md`(사용자 승인 (272)). 이 계획은 5-2 ~ 5-7 · 6-1(사진) · 6-3 ~ 6-5 · 9절을 맡는다. 1단계 계획이 끝난 뒤(운영 모델 5개) 시작한다

**고침 (2026-12-29, 재기 전):** 1단계가 끝난 상태(PR #141, 누계 0.3067965달러)에 맞춰 장부를 다시 셌다. 도구마다 설정을 적었다(Task 2의 표). Gemini는 하루 한도 때문에 설명서 12쪽((291))을 먼저 읽고 그 뒤에 사진을 읽게 나눴다. 문장 표시창의 정답 글은 저장소에 넣지 않는다. 오류가 난 사진을 세는 법과 첫 사진 비용의 멈춤 값을 정했다

★ = 채팅 Claude가 정해 제안한 것. 사용자가 이 계획을 확인할 때 함께 정해진다

## 사용자가 정한 것 (2026-12-28)

1. **(292) 확인용 표시창 24장은 설계 6-5 그대로다.** WW90T3000KW 점검문자 8 · LG 코드 9 · 삼성 가이드 코드 3 · 문장 4. 8개가 있는 47 · 48쪽은 1단계 도구 비교에서 여러 도구가 설명서 쪽 그림으로 먼저 읽었다(채팅 Claude 실수). 바꾸자는 제안을 사용자가 고르지 않았다. 합격은 24장 전체로 판단하고, 8장과 나머지 16장의 수를 나눠 함께 적는다
2. **(293) 질문 문장은 "표시창에 5C 표시가 떠요"다.** 설계의 "표시창에 5C가 떠요"는 글자마다 조사(이 · 가)가 달라져 바꾼다
3. **(294) 아직 없는 모델이면 가전 종류를 누르게 한다**(설계 13절 1). 세탁기 · 건조기 · 에어컨 가운데 하나를 누르면 모델명이 채워진 요청 화면이 열린다
4. **(295) 재는 방법 둘.** 끝까지 답하기 20장은 맞게 읽었으면 읽은 글자로, 틀리거나 못 읽었으면 사용자가 [고치기]로 바로잡은 것으로 보고 정답 글자로 묻는다. 읽기의 틀림은 24장에서 따로 센다. Gemini 4 Hydrogen이 무료 등급의 하루 한도 때문에 50장을 이틀 안에 다 읽지 못하면 채점하지 않고 그 사실만 적는다
5. **(296) 2주차 장부 상한은 0.70달러다**(앞은 0.60, (280)). 사진 읽기로 terra를 고르면 합이 0.6355965달러, luna를 고르면 0.5345965달러다(2026-12-29에 1단계 실제 누계로 다시 셈. 정할 때 보여 준 값은 0.6424084 · 0.5414084) (이어 적음, 2026-12-30) (323)으로 1.00달러로 올렸다

## Global Constraints

- 사진, 읽은 글, 답 글, 가이드와 설명서 그림은 저장소 · 커밋 메시지 · PR · 보고에 넣지 않는다. `measure/out/photo_read/`(git 밖)에만 두고 저장소에는 SHA-256과 숫자, 코드 글자(4C 같은 것)만 남긴다
- 서버는 사진을 메모리에서만 다룬다. 파일 · DB · 실행 기록 · Langfuse에 사진도 읽은 글도 남기지 않는다. 추적에는 시간 · 토큰 · 코드가 정한 값만 넣는다
- OpenAI에는 `store=False`로 보내고, 답은 정해진 JSON 모양만 받는다
- 사진: 긴 변 1600px(바로잡음, 2026-12-29) 결정 (306)으로 1024, JPEG, 2MB(2,097,152바이트)까지. 넘거나 JPEG가 아니면 AI를 부르지 않는다 (이어 적음, 2026-12-30) 라벨만 2576까지다(결정기록 053)
- AI를 부르는 일은 `docs/평가/photo.md` 장부에 먼저 적고 `check_budget(cap_usd=0.70)`을 통과한 뒤 한다. OpenAI 잔액은 1달러 이상 남긴다. OpenAI 밖의 비용은 따로 적는다 (이어 적음, 2026-12-30) (323)으로 상한은 1.00이다
- 첫 사진 한 장의 실제 비용이 luna는 0.0010달러, terra는 0.00495달러(어림 0.0033의 1.5배)를 넘으면 멈추고 보고한다. luna의 어림은 0.00033달러다. 연습용이 모두 이 값이어도 확인용을 luna로 읽는 셈까지 0.6840965달러로 상한 안이다
- 결과를 보고 다시 돌리거나 요청문 · 정답 · 세는 식을 고치지 않는다. 오류로 멈추면 원인을 보고하고 사용자가 정한다
- 확인용 사진(라벨 10장, 표시창 24장)은 기준 숫자가 커밋되기 전에 아무 도구에도 읽히지 않고, 열어 보지도 않는다. 표시창 사진은 사용자가 대화로 보내 채팅 Claude가 번호를 맞추느라 먼저 보았다. 요청문 · 정답 · 찍기 쪽은 그 전에 SHA-256으로 고정했다(`sha256.txt`)
- 보낸 자료를 다른 용도로 쓰는 등급은 측정에만 쓴다 (257)
- 키는 이름이 있는지만 본다. 값은 출력하지 않는다. 새 키는 Vercel에 넣지 않는다(고른 도구의 키만 Task 8에서 사용자가 넣는다)
- 운영 설정과 처리방침은 Task 8에서만 바꾼다. 그 전에 병합한 코드는 꺼진 채로 나간다
- 새 실행 의존성을 `requirements.txt`에 넣지 않는다. 비교 도구의 것은 `experiments/photo_read/`의 따로 만든 가상환경에 둔다
- 화면은 시안 라벨 ③ · 표시창 ②를 따른다 (273). 새 화면을 만든 뒤 `mobile-native` 스킬로 새 화면만 보고, 고치기 전에 보고부터 한다 (263)
- `security-and-hardening` 스킬을 쓰되 `Permissions-Policy`의 `camera=()` · `microphone=()` 줄은 쓰지 않는다 (263)

## Review Focus

1. 긴 변이 1600px(바로잡음, 2026-12-29) 결정 (306)으로 1024보다 훨씬 큰 그림을 2MB 안에 담아 주소로 바로 보내는 것 → AI를 부르지 않고 거절한다(비용이 튀지 않는다) (Task 3 `test_oversized_pixels_rejected`)
2. 라벨 뒷글자(`.AKOR`, `/KR`)에 든 글자가 별표에 걸려 다른 모델로 이어지는 것 → 첫 점 · 빗금 앞부분만 견준다 (Task 1 `test_suffix_is_not_matched`)
3. 사진을 읽는 동안 사용자가 다른 모델로 바꾸거나 새 대화를 여는 것 → 늦게 온 결과를 버린다 (Task 5 `test_late_result_is_dropped_after_model_change`)
4. Vercel 횟수 제한이 JSON이 아닌 429를 돌려주는 것 → 질문 · 되묻기 · 사진 화면이 모두 "잠깐 뒤에 다시 시도해 주세요"를 보여 준다 (Task 4 · 5 `test_429_html_body_shows_retry`)
   - (이어 적음, 2026-12-29) 결정 (314)로 질문과 되묻기에는 제한이 없어졌지만, 429 화면과 테스트는 그대로 둔다. 사진의 429 화면은 (315)로 Task 8 Step 2-1에서 고치므로, 같은 테스트 안의 사진 부분도 그때 함께 고친다
5. 브라우저가 풀지 못하는 그림(깨진 파일, HEIC를 못 여는 브라우저)을 고르는 것 → 서버로 보내지 않고 "이 사진은 열 수 없어요"와 다시 고르기를 보여 준다 (Task 4 `test_undecodable_file_shows_message`)

## 자료 (채팅 Claude가 만들어 넣어 둔 것)

`D:\my-ai-work\project\reask-v41-files\photo-v42\` 아래. SHA-256은 지시 블록에 적는다.

| 무엇 | 자리 | 내용 |
|---|---|---|
| 연습용 50장 | `practice.zip`(그림 50장과 `practice.json`) | 표시창 40(그림 16개), 라벨 10(모두 지어낸 모양 · 제조번호는 0과 TEST) |
| 확인용 표시창의 정답 | `confirm.json` | 24줄: 순서, 묶음(`ww90t` · `LG` · `삼성` · `sentence`), 브랜드, 종류, 정답(둘 이상이면 모두 맞음), 찍는 방법, 화면에 띄운 그림의 SHA-256 |
| 찍기 쪽 | `표시창-찍기.html`, `표시창-다시찍기.html` | 사용자가 모니터에 띄워 순서대로 찍음(정면 12, 비스듬히 6, 어둡게 6). 뒤의 것은 16 · 22번만 있다. 16 · 22번 그림은 흰색이 비치는 PNG라 어두운 바탕에서 흰 글자의 속이 비어 보였다(채팅 Claude 실수). 비치지 않게 고쳤다 |
| 요청문 | `photo_display_v1.txt`, `photo_label_v1.txt` | 측정 전에 고정 |
| 확인용 사진 | `표시창사진\`(24장, `01.jpg` ~ `24.jpg`), `라벨사진\`(10장) | 표시창은 사용자가 대화로 보낸 것을 채팅 Claude가 바이트 그대로 넣음. 번호는 `confirm.json`의 순서다. 라벨은 사용자가 대화로 보내면 채팅 Claude가 제조번호와 그 번호가 든 바코드 · QR을 단색 네모로 덮은 사본만 넣는다. 덮기 전 사진은 이 폴더에 두지 않고 어느 도구에도 보내지 않는다. 라벨 파일 이름은 `모델명-1.jpg`이고, 모델명은 채팅 Claude가 옮겨 적은 것을 사용자가 실제 라벨과 맞는지 확인한다 |
| 받은 사진의 목록 | `표시창사진-목록.json`, `표시창사진-여분\` | 번호 · 원래 이름 · SHA-256. 한 그림을 여러 번 찍었으면 먼저 찍은 것을 쓰고 나머지는 여분에 둔다. 16 · 22번의 첫 사진은 그림이 잘못 뜬 것이라 여분에 두고 다시 찍은 것을 쓴다 |

**표시창 그림을 나눈 방법 ★:** 한 그림은 한쪽에만 쓴다. WW90T3000KW 점검문자 8개는 모두 확인용이다. 공식 가이드의 표시창 그림은 모양별 네 묶음(LG 초록 10, LG 흰 화면과 dHE 5, LG 검은 화면 4, 삼성 가이드 6)으로 나누고 씨앗 20261228로 두 단계로 뽑았다. 첫 단계는 (292) 전에 한 것이고, 둘째 단계는 (292) 뒤에 첫 단계의 확인용에서 다시 뽑은 것이다. 두 단계 모두 어느 도구에도 읽히기 전에 한 번씩만 뽑았다.

- 확인용 24개: WW90T3000KW DC · LC · FC · 4C · 5C · HC · Ub · OC, LG LE · dE · tE · uS · FE · CF · CL · Ed5 · OPn, 삼성 가이드 4C · 5C · HC, 문장 4(LG 3 · 삼성 1)
- 연습용 16개: LG PE · tCL · dHE · Ed1 · IE · OE · FF · UE · Cd · Ed3, 삼성 가이드 OF · HE · OC, LG 문장 3. 앞의 8개(PE · tCL · dHE · Ed1 · 앞 문장 둘 · OF · HE)는 세 가지 방법, 나머지 8개는 두 가지 방법(비스듬히 · 어둡게)으로 만들어 40장이다
- 찍는 방법은 네 묶음(WW90T · LG 코드 · 삼성 가이드 · 문장)이 한쪽에 몰리지 않게 나눴다(정면 4 · 4 · 2 · 2, 비스듬히 2 · 2 · 1 · 1, 어둡게 2 · 3 · 0 · 1)
- Ed1과 Ed3은 원본이 두 표시를 위아래로 겹쳐 놓은 그림이라, 아래 표시를 같은 판의 다른 그림으로 덮었다
- WW90T 8개는 설명서에 검은 글자로 인쇄된 표시창 모양이다. 옅은 회색 바탕과 테두리를 더해 화면에 띄운다

## 브랜치 전략

| 브랜치 | Task | 내용 |
|---|---|---|
| `feat/photo-read` | 0 ~ 2 | 자료 고정, 읽기와 맞추기, 도구 비교 결과 |
| `feat/photo-ask` | 3 ~ 6 | 서버 주소, 라벨 · 표시창 화면(꺼진 채), 확인용 도구 |
| `docs/photo-confirm` | 7 | 확인용 측정과 결론 |
| `feat/photo-on` | 8, 9 | 켜기(처리방침 · 운영 설정 · 문서) |

브랜치는 한 번에 하나만 연다. 새 눈으로 보는 검토는 두 번이다 ★: `feat/photo-ask`의 PR 전(보안 포함), `feat/photo-on`의 PR 전.

---

### Task 0: 자료와 요청문 고정 (AI 비용 0)

**Files:**
- Create: `app/photo/__init__.py`, `app/photo/prompts/photo_display_v1.txt`, `app/photo/prompts/photo_label_v1.txt`, `measure/photo_items.json`
- Modify: `docs/평가/photo.md`("## 사진 비교 전에 정한 것"), `docs/AI-실수-기록.md`

**Interfaces:**
- Produces: `measure/photo_items.json` = `{"practice": [...], "confirm": [...]}`(문장의 `answers`는 `null`). 항목마다 `id` · `set`(`display`|`label`) · `brand` · `kind` · `answers` · `how` · `sha256`. 라벨은 `model_id`(없으면 null) · `serial`도 있다

- [x] **Step 1:** 받은 파일의 SHA-256을 지시 블록의 값과 견준다. 다르면 멈춘다. `practice.zip`은 `measure/out/photo_read/practice/`에 풀고, 푼 그림 50장의 SHA-256이 `practice.json`과 같은지도 본다
- [x] **Step 2:** `practice.json`과 `confirm.json`을 `measure/photo_items.json` 하나로 합친다. `confirm.json`의 `sha256`은 화면에 띄운 그림의 값이라 `source_sha256`으로 이름을 바꿔 두고, 찍은 사진의 `sha256`은 Task 7에서 채우므로 `null`로 둔다. 종류가 문장인 것의 정답 글은 저장소에 넣지 않으려고 `null`로 둔다. 세는 코드는 git 밖의 `practice.json` · `confirm.json`을 읽고, 두 파일의 SHA-256을 리포트에 적은 값과 견준다
  - (이어 적음, 2026-12-29) 찍은 사진의 해시는 `measure/photo_items.json`이 아니라 `measure/photo_confirm_items.json`에 적었다
- [x] **Step 3:** 리포트에 사용자 결정 (292) ~ (296), 후보, 세는 법(아래), 고르는 순서, 한계를 적는다. 설계 문서의 바뀐 곳(5-3의 질문 문장, 13절 1)에 "(바로잡음, 날짜)"로 이어 적는다. AI 실수 기록의 "확인용을 다시 나누기로 함"은 이미 바로잡았으니 고치지 않는다. AI 실수(채팅 Claude) 한 줄을 더한다: 찍기 쪽의 16 · 22번 그림이 흰색이 비치는 PNG인 것을 살피지 않아 두 장을 다시 찍게 함
  - **맞음:** 코드는 브랜드 목록과 맞춘 뒤의 글자가 `answers`에 있음. 문장은 빈칸과 문장 부호를 뺀 글이 `answers`의 글로 시작함. 라벨은 읽은 모델명 가운데 하나의 첫 점 · 빗금 앞부분이 정답과 같음
  - **틀림:** 글자를 냈는데 맞음이 아님. **못 읽음:** 읽지 못했다고 답했거나 낼 글자가 없음
  - **잘못 이어짐:** 라벨에서 정답이 아닌 모델로 이어짐. **제조번호:** 돌려준 값에 `serial`이 들어 있음
  - **오류:** 시간 초과(15초)는 못 읽음으로 세고 다시 부르지 않는다. 연결 오류 · 429 · 5xx는 `measure/page_api.py`의 방식으로 다시 부르고, 그래도 안 되면 비워 두었다가 끝난 뒤 한 번만 이어 읽는다. 또 안 되면 못 읽음으로 세고 오류 수를 따로 적는다. 오류가 5장을 넘는 도구는 표에 넣지 않고 까닭만 적는다
  - **표를 늘어놓는 순서 ★:** 표시창과 라벨을 더한 수로 틀림이 적게 → 맞음이 많게 → 시간이 짧게 → 비용이 적게. 잘못 이어짐이나 제조번호가 1 이상인 도구는 고를 수 없다고 적는다. 고르는 것은 사용자다
  - **글자 읽기 전용 도구의 규칙 ★:** 읽은 낱말 가운데 브랜드 목록과 맞는 코드가 딱 하나면 그것, 없으면 글자 키가 가장 큰 한글 줄을 문장으로, 둘 다 아니거나 맞는 코드가 둘 이상이면 못 읽음. 낱말은 도구가 준 글을 빈칸에서 나눈 것이다. 라벨은 "모델"이 든 칸과 같은 줄의 오른쪽 글
- [x] **Step 4:** `ingest/page_reader.py`의 `CAP_USD`를 0.70으로 바꾸고 주석을 (296)으로 고친다. 사진 비교와 확인용 도구도 이 값을 가져다 쓴다(상한을 두 곳에 적지 않는다)
- [x] **Step 5:** 커밋 `docs(evaluation): 사진 비교 자료와 세는 법을 측정 전에 고정`

### Task 1: 읽기와 맞추기

**Files:**
- Create: `app/photo/match.py`, `app/photo/read.py`
- Modify: `app/core/config.py`, `.env.example`, `CLAUDE.md`(폴더 구조 한 줄)
- Test: `tests/photo/test_match.py`, `tests/photo/test_read.py`

**Interfaces:**
- Consumes: `data/error_codes.json`, `load_models()`, `Settings`
- Produces:
  - `match_code(text: str, brand: str) -> tuple[str, bool]` — (화면에 낼 글자, 목록에 있는지)
  - `match_model(names: list[str], models: list[dict]) -> tuple[str, str | None, str | None]` — (`matched`|`choose`|`unsupported`|`unreadable`, 모델 id, 화면에 낼 모델명)
  - `PhotoRead(kind: str, texts: list[str], reason: str, usage: dict)` — kind는 `code`|`sentence`|`names`|`unreadable`, reason은 `ok`|`unreadable`|`timeout`|`api_error`|`not_json`
  - `read_photo(what: str, jpeg: bytes, settings: Settings, client=None) -> PhotoRead` — what은 `display`|`label`
  - Settings: `photo_model=""`, `photo_kinds=()`, `photo_reasoning_effort="low"`, `photo_timeout_s=15.0`, `photo_max_output_tokens=1000`(env는 대문자 이름, `PHOTO_KINDS`는 쉼표로 나눔. `label` · `display` 밖의 값이면 `ValueError`)

- [x] **Step 1: 실패하는 테스트를 쓴다**

```python
@pytest.mark.parametrize("text,brand,want", [
    ("5C", "삼성", ("5C", True)), ("0C", "삼성", ("OC", True)), ("U6", "삼성", ("UB", True)),
    ("dE", "LG", ("DE", True)), ("0E", "LG", ("OE", True)), ("1E", "LG", ("1E", True)),
    ("7F", "삼성", ("7F", False)), ("1E", "삼성", ("1E", False))])
def test_match_code(text, brand, want):
    assert match_code(text, brand) == want

def test_lookalike_needs_exactly_one(monkeypatch):   # 바꿔 본 글자가 둘에 맞으면 고르지 않고 읽은 그대로 낸다
    monkeypatch.setattr(match, "_CODES", {"lg": {"5B": [], "S8": []}})
    assert match_code("58", "LG") == ("58", False)

MODELS = [{"id": "a", "model_codes": ["FX25*N*"]}, {"id": "b", "model_codes": ["WW90T3000KW"]}]
def test_match_model():
    assert match_model(["FX25WNA.AKOR"], MODELS) == ("matched", "a", "FX25WNA")
    assert match_model(["ww90t3000kw/KR"], MODELS) == ("matched", "b", "WW90T3000KW")
    assert match_model(["RH16TEST"], MODELS) == ("unsupported", None, "RH16TEST")
    assert match_model(["220V", "세탁기"], MODELS) == ("unreadable", None, None)
    assert match_model(["FX25WNA", "WW90T3000KW"], MODELS)[0] == "choose"

def test_suffix_is_not_matched():   # 뒷글자 ABNKR의 N이 별표에 걸리면 안 된다
    assert match_model(["FX25KSR.ABNKR"], MODELS)[0] == "unsupported"
```

`test_read.py`는 되묻기의 가짜 client 방식을 따른다: 요청에 `store is False`와 요청문 파일 글이 들어감, `image_url`이 `data:image/jpeg;base64,`로 시작함, 요청문 SHA-256이 코드의 값과 같음, 40자 넘는 문장은 `unreadable`, 네 글자 넘는 code는 `unreadable`, JSON이 아니면 `not_json`, 시간 초과는 `timeout`, `caplog`에 읽은 글이 없음.

- [x] **Step 2:** `pytest tests/photo -v` → 모듈이 없어 실패
- [x] **Step 3: 구현한다**
  - 비슷한 글자 쌍은 `5S 0O 1I 6B 8B 2Z`(설계 5-3). 목록에 그대로 있으면 바꿔 보지 않는다
  - 모델명 정리는 `public/js/request.js`의 `normalizeModelKey` · `codeMatches`와 같은 규칙이다. 견주기 전에 첫 `.` `/` `(` 앞부분만 남긴다. 영문과 숫자가 함께 들고 5 ~ 20자인 것만 모델명으로 본다
  - JSON 모양: 표시창 `{"kind": "code"|"sentence"|"unreadable", "text": str}`, 라벨 `{"model_names": [str]}`. 그림은 `detail: "high"`
- [x] **Step 4:** `pytest tests/photo tests/core -v` → 통과
- [x] **Step 5:** 커밋(실패 테스트 → 구현)

### Task 2: 도구 비교 (연습용 50장)

**Files:**
- Create: `measure/photo_compare.py`, `measure/photo_api.py`, `experiments/photo_read/run_rapidocr.py`(설치와 모델은 같은 폴더의 README에 적는다)
- Modify: `measure/page_ocr.mjs`(tesseract가 낱말과 줄의 자리까지 내게. 지금 출력 모양은 그대로 둔다), `.env.example`(이름만), `docs/평가/photo.md`
- Test: `tests/measure/test_photo_compare.py`

**Interfaces:**
- Consumes: Task 1의 `read_photo` · `match_code` · `match_model`, `measure/page_api.py`의 다시 부르기 방식
- Produces: `python -m measure.photo_compare smoke --tool <이름>`, `run --tool <이름> [--estimate-usd N]`, `score`. 도구 이름: `luna-none` · `luna-low` · `terra-low` · `gemini-hydrogen` · `clova` · `upstage-ocr` · `rapidocr` · `tesseract`

**도구마다의 설정(재기 전에 고정) ★** 적지 않은 것은 도구의 기본값이다

| 도구 | 설정 |
|---|---|
| `luna-none` · `luna-low` · `terra-low` | Task 1의 `read_photo`. 모델 `gpt-6-luna` · `gpt-6.1-terra`, 추론 none · low, 그림 `detail: high`, 출력 상한 1,000토큰, `max_retries=0`, 요청문은 고정한 두 파일 |
| `gemini-hydrogen` | `measure/page_api.py`의 설정(`gemini-4-hydrogen`, 생각 단계 low, 그림 해상도 HIGH)에 출력 상한 1,000토큰, 같은 요청문과 같은 JSON 모양(`responseMimeType` · `responseSchema`) |
| `clova` | General OCR, `version` V2, `lang` ko, `format` jpg, 그림은 `data`(base64), 머리글 `X-OCR-SECRET`. 낱말은 `fields[].inferText`, 자리는 `boundingPoly.vertices`, 줄 끝은 `lineBreak` |
| `upstage-ocr` | 주소는 Document Parse와 같고 `model`은 `ocr`. 낱말은 `pages[].words[]`의 `text` · `boundingBox.vertices`. 초당 3번까지라 사이를 둔다. 응답의 `modelVersion`을 적는다 |
| `rapidocr` | rapidocr 3.10.1과 onnxruntime(CPU), 글자 모델 `Rec.lang_type` KOREAN · `Rec.ocr_version` PPOCRV5 · `Rec.model_type` MOBILE. 줄마다 글과 자리가 온다 |
| `tesseract` | tesseract.js 7.0.0, 지금 쓰는 kor + eng 자료, `recognize(그림, {}, {text: true, blocks: true})`의 줄과 낱말 |

- [x] **Step 1: 실패하는 테스트:** 세는 법(맞음 · 틀림 · 못 읽음 · 잘못 이어짐 · 제조번호), 글자 읽기 전용 도구의 규칙, 이미 읽은 사진은 다시 부르지 않음, 아직 읽지 않은 사진이 남은 도구는 `score`가 표에 넣지 않고 이름만 적음, 오류를 세는 법(Task 0 Step 3), 장부에 줄이 없으면 부르지 않음
- [x] **Step 2:** 구현하고 `pytest tests/measure -v` 통과. 커밋
- [x] **Step 3: 키와 도구가 되는지 본다.** 키는 이름이 있는지만 본다(`GEMINI_API_KEY` · `CLOVA_OCR_URL` · `CLOVA_OCR_SECRET` · `UPSTAGE_API_KEY`). 도구마다 `smoke`로 `p01-front` 한 장만 읽는다. 글이 온 `smoke`는 그 사진의 본 읽기로 치고 다시 부르지 않는다. 코드 잘못으로 응답을 풀지 못한 것은 고친 뒤 다시 부르고 그 수를 적는다. 없는 키나 안 되는 도구는 빼고 까닭을 적는다. **Gemini는 이 지시에서 부르지 않는다**(코드와 테스트만 만든다)
- [x] **Step 4: 장부에 적고 돌린다.** 도구마다 한 번. 예상은 luna 둘 0.0330달러(50장 × 2 × 0.00033), terra 0.165달러(50장 × 0.0033), Upstage 0.0825달러까지(50장 × 0.0015에 부가세 10%, 사용자 크레딧에서), CLOVA는 월 100건 무료 안(50건), 나머지는 0. 장부의 8번 · 9번 줄(luna 둘)을 그대로 쓰고 terra 비교와 terra 확인용 예비 두 줄을 더한다. 부르기 전 셈은 0.3067965 + 8 ~ 11번 0.0658 + 0.1650 + 0.1122 = 0.6497965달러다
- [x] **Step 5:** `score` → 리포트 표(도구 / 표시창 맞음 · 틀림 · 못 읽음 / 라벨 맞음 · 틀림 · 못 읽음 / 장당 시간 중앙값 / 장당 비용)와 찍은 방법별 표. 커밋
- [x] **Step 6: 멈추고 보고한다.** 채팅 Claude가 파일로 확인하고, 사용자가 도구와 기준 숫자를 정한다
- [ ] **Step 7: Gemini(따로 받는 지시).** 설명서 12쪽((291))을 다 읽은 뒤에 사진 50장을 한 번씩 읽는다. 첫 장을 부른 날부터 두 번의 하루치(한국 시각 17:00에 새로 시작) 안에 다 읽지 못하면 채점하지 않고 그 사실만 적는다((295)). 무료 등급이라 운영에 쓸 수 없으므로((257)), 도구를 정하는 일은 이것을 기다리지 않는다

**사용자가 정할 것(확인용을 돌리기 전):** 도구 / 라벨 10장 중 맞음 / 표시창 24장 중 맞음 · 틀림 / 끝까지 20장 중 오답 / 사진 읽기 평균 시간. 이미 정해진 것은 잘못 이어짐 0 · 제조번호 0 · 환각 0이다. 정한 값은 결정기록 052와 리포트에 커밋한다.

- 고른 도구가 OpenAI가 아니면 Task 3 전에 `read_photo`를 그 도구로 바꾸고, 처리방침 문장(Task 8)과 키 이름을 고쳐 사용자에게 다시 보인다
- `rapidocr`나 `tesseract`가 앞서면 Vercel에서 돌릴 수 있는지 먼저 확인한다(확인하지 못함). 안 되면 다음 도구를 고른다

### Task 3: 서버 주소 `POST /api/ask/photo`

**Files:**
- Create: `app/photo/routes.py`, `app/photo/jpeg.py`
- Modify: `app/web.py`, `app/core/errors.py`, `app/core/observability.py`
- Test: `tests/photo/test_photo_routes.py`, `tests/photo/test_jpeg.py`, `tests/web/test_public_config.py`

**Interfaces:**
- Produces:
  - `jpeg_size(data: bytes) -> tuple[int, int] | None` — JPEG 머리에서 너비와 높이만 읽는다(새 의존성 없이)
  - `POST /api/ask/photo?kind=label` → `{"kind": "label", "status": "matched"|"choose"|"unsupported"|"unreadable", "model_id": str|null, "text": str|null}`
  - `POST /api/ask/photo?kind=display&model_id=<id>` → `{"kind": "display", "status": "listed"|"unlisted"|"sentence"|"unreadable", "text": str|null}`
  - `/api/public-config`에 `"photo": ["label", "display"]`(켜진 것만. 하나도 없으면 칸이 없음)
  - 오류: `PHOTO_OFF`(404, "사진으로 찾기는 지금 쓸 수 없어요"), `PHOTO_INVALID`(400, "이 사진은 열 수 없어요. 다른 사진을 골라 주세요"), `PHOTO_TOO_LARGE`(413, "사진이 너무 커요. 다시 찍어 주세요"), 시간 초과는 지금의 `AI_TIMEOUT`

- [x] **Step 1: 실패하는 테스트**

```python
def test_off_by_default(client): assert post(client, "label").status_code == 404
def test_kind_not_enabled(client_label_only): assert post(client_label_only, "display", model="washer-lg-fx25").json()["error_code"] == "PHOTO_OFF"
def test_too_large_stops_reading_body(client_on, reader): ...   # 2,097,153바이트 → 413, 읽기 함수가 불리지 않음
def test_not_jpeg(client_on, reader): ...                       # PNG 바이트 → 400, 불리지 않음
def test_oversized_pixels_rejected(client_on, reader): ...      # 머리에 6000×6000이라고 적힌 JPEG → 400, 불리지 않음(긴 변 1700까지 받음) (바로잡음, 2026-12-29) 결정 (306)으로 1100까지
def test_display_only_for_washers(client_on): ...               # 에어컨 모델 → 400 PHOTO_INVALID
def test_unknown_model(client_on): ...                          # 400 INVALID_MODEL
def test_serial_never_leaves(client_on): ...                    # 읽기가 이름 셋(하나는 모델명 모양이 아님)을 내도 응답에는 고른 하나만
def test_nothing_is_logged(client_on, caplog, spans): ...       # 기록과 추적에 읽은 글이 없음. 추적의 값은 kind · status · reason뿐
def test_photo_error_returns_json(client_on): ...               # 읽기가 예외를 내면 500 JSON, 메시지에 예외 글이 없음
```

- [x] **Step 2:** 실패 확인 → 구현 → `pytest tests/photo tests/web -v` 통과
  - 본문은 `request.stream()`으로 받으며 상한을 넘는 순간 멈춘다. AI 호출은 `run_in_threadpool`로 옮긴다
  - 추적 span 이름은 `photo`(generation), `ALLOWED_ATTRS`에 `photo_kind` · `photo_status` · `photo_reason`을 더한다
- [x] **Step 3:** 커밋(실패 테스트 → 구현)

### Task 4: 라벨 화면

**Files:**
- Create: `public/js/photo.js`, `public/icons/camera.svg`
- Modify: `public/index.html`(`data-screen="category"`의 가전 칸 아래), `public/app.js`, `public/styles.css`
- Test: `tests/web/js/photo.test.js`, `tests/web/test_ui_photo_label.py`, `tests/web/conftest.py`(webkit 브라우저 fixture)

**Interfaces:**
- Consumes: Task 3의 응답, `/api/public-config`의 `photo`
- Produces(`public/js/photo.js`):
  - `fitSize(width, height, max = 1600) -> {width, height}`(작은 사진은 키우지 않음) (바로잡음, 2026-12-29) 결정 (306)으로 1024
  - `shrinkPhoto(file) -> Promise<Blob>`(`createImageBitmap(file, {imageOrientation: "from-image"})`, 안 되면 `<img>`. JPEG 품질 0.85. 2MB를 넘으면 0.7로 한 번 더. 풀지 못하면 `PhotoError("open")`)
  - `sendPhoto(blob, {kind, modelId, signal}) -> Promise<object>`(JSON이 아닌 429도 `PhotoError("busy")`로)
  - `displayQuestion(text, kind) -> string` — 코드 `표시창에 5C 표시가 떠요`, 문장 `표시창에 "필터를 확인하세요" 표시가 떠요`(문장은 지어낸 보기)

- [x] **Step 1: 실패하는 테스트.** chromium과 webkit 둘 다로 돌린다. 라벨 상태마다 하나씩:
  - `photo`에 `label`이 없으면 카드가 없음
  - matched: "WW90T3000KW 맞나요?"와 [네, 이 모델로 시작] [다시 찍기] [직접 고르기]. 첫 버튼은 그 모델의 채팅으로 감
  - unsupported: "RH16TEST는 아직 없어요"와 [세탁기] [건조기] [에어컨]. 누르면 `#request/<종류>`가 열리고 모델명 칸이 채워지며, 보내지는 않음. 주소에 모델명이 없음
  - choose: "모델을 하나로 정하지 못했어요"와 [직접 고르기]
  - unreadable: "모델명을 읽지 못했어요"와 [다시 찍기] [직접 고르기]
  - `test_undecodable_file_shows_message`(서버로 가는 요청 0), `test_429_html_body_shows_retry`, 읽는 동안 "글자를 읽고 있어요"가 `aria-live`로 읽힘, 보낸 본문이 JPEG이고 긴 변 1600(바로잡음, 2026-12-29) 결정 (306)으로 1024 이하이며 EXIF가 없음(위치가 든 시험 사진으로)
- [x] **Step 2:** 구현한다. 카드 글은 시안 그대로: 구분 줄 "모델명을 모른다면", 제목 "라벨 사진으로 바로 찾기", 설명 "가전 종류를 고르지 않아도 돼요". 카드 아래 한 줄 "제조번호는 가리고 찍어도 돼요". `<input type="file" accept="image/*">`에 `capture`는 넣지 않는다(사진첩에서도 고르게)
- [x] **Step 3:** 테스트 통과 → 커밋

### Task 5: 표시창 화면

**Files:**
- Modify: `public/index.html`(`ask-form`), `public/app.js`, `public/styles.css`
- Test: `tests/web/test_ui_photo_display.py`

**Interfaces:**
- Consumes: Task 4의 `photo.js`, 지금의 `ask()` · `isLatest` · 되묻기 상자 모양

- [x] **Step 1: 실패하는 테스트**(chromium · webkit)
  - 카메라 버튼은 `photo`에 `display`가 있고 모델의 가전이 세탁기일 때만 보임. 이름은 "표시창 사진으로 묻기"
  - 상자: 왼쪽 사진, 오른쪽 "이렇게 읽었어요"와 크게 적은 `5C`, 아래 [고치기] [5C로 찾기]
  - unlisted면 "설명서 목록에 없는 글자예요"가 함께 나옴. 문장도 같은 상자에 그대로 나옴
  - [5C로 찾기]를 누르기 전에는 `/api/ask` 요청이 0. 누르면 `표시창에 5C 표시가 떠요` 하나가 가고 상자는 사라짐
  - [고치기]는 글자를 적는 칸(40자까지)을 열고, 고친 글자로 질문을 만듦. 빈칸이면 보내지 않음
  - unreadable: "글자를 읽지 못했어요"와 [다시 찍기] [직접 적기]
  - `localStorage`에 사진이나 `blob:`이 없음. 다시 연 대화에는 질문 글만 있음
  - `test_late_result_is_dropped_after_model_change`, `test_429_html_body_shows_retry`(질문과 되묻기 요청도 함께)
- [x] **Step 2:** 구현 → 통과 → 화면 테스트 전체와 node 테스트 한 번 → 커밋
- [x] **Step 3:** 390px에서 새 상태마다 axe 문제 0과 캡처. `mobile-native`로 새 화면만 보고 고칠 것을 **보고만** 한다

### Task 6: 확인용 도구와 PR

**Files:**
- Create: `measure/photo_confirm.py`
- Test: `tests/measure/test_photo_confirm.py`

**Interfaces:**
- Produces: `python -m measure.photo_confirm prepare`(사진 확인과 대조 쪽), `read`(한 번만), `ask`(20번), `sheet`(판정지), `score`

- [x] **Step 1: 실패하는 테스트와 구현**
  - `prepare`: 표시창 24장을 파일 이름의 번호로 `confirm.json`의 순서와 짝짓고(대화로 받은 사진에는 찍은 시각이 없다), `표시창사진-목록.json`의 SHA-256과 같은지 보고, 라벨 10장은 파일 이름에서 정답을 얻는다. 수가 다르거나 JPEG가 아니면 멈춘다. 화면과 같은 규칙(긴 변 1600(바로잡음, 2026-12-29) 결정 (306)으로 1024, 품질 85)으로 줄이고 SHA-256을 적는다. 원본 그림과 찍은 사진을 나란히 둔 쪽을 git 밖에 만든다. **글자를 읽는 도구는 부르지 않는다**
  - `read`: 기준 숫자와 `prepare`의 해시가 커밋돼 있지 않으면 멈춘다. 두 번째 실행은 거절한다. 시간은 `read_photo` 호출만 잰다
  - `ask`: 확인용의 코드 20장 모두(WW90T 8장은 WW90T, LG 9장은 FX25와 FX21을 번갈아, 삼성 가이드 3장은 WD90H25). 질문 문장이 `photo.js`의 `displayQuestion`과 같은지 보는 테스트를 둔다
  - (이어 적음, 2026-12-29) 위와 달라진 곳 셋
    1. 라벨 사진이 아직 없어, 표시창과 라벨을 따로 준비하고 따로 한 번씩 읽는다: `prepare` · `read` · `score`에 `--kind display | label`을 준다
    2. 원본과 찍은 사진을 나란히 보는 대조 쪽은 채팅 Claude가 만들어 사용자에게 보였으므로 만들지 않는다
    3. `ask`와 `sheet`는 만들지 않는다. 답하기와 판정지는 `measure/stage2.py`를 그대로 쓰고, 이 도구는 그 질문 파일을 만드는 `cases`만 둔다
  - (이어 적음, 2026-12-29, 새 눈 검토 뒤) `read`가 끝나며 낸 읽은 글의 SHA-256을 `docs/평가/photo.md`에 적고 커밋해야 `cases`와 `score`가 돈다. `app` · `data` · `ingest` · `measure`에 커밋하지 않은 것이 있으면 `read` · `cases` · `score`가 모두 멈춘다
- [x] **Step 2:** 전체 테스트 한 번 → 새 눈 검토(보안: 본문 상한, 읽은 글이 새는 곳, 사진 속 명령) → push 전 점검 → PR. 꺼진 채로 병합한다

### Task 7: 확인용 측정

- [x] **Step 1:** 사용자가 사진 34장을 넣은 뒤 `prepare` → 사용자가 대조 쪽에서 짝 24개가 맞는지만 본다 → 해시 커밋
  - (이어 적음, 2026-12-29) 표시창은 준비까지 끝남. 라벨은 사진이 없어 남음
  - (이어 적음, 2026-12-29) 라벨 10장도 준비까지 끝남. 짝을 보는 대조 쪽은 표시창에만 있고, 라벨은 모델명 다섯을 사용자에게 물어 확인함
- [x] **Step 2:** 장부에 적는다. luna를 고르면 읽기 34장 0.0112달러, terra면 0.1122달러, 답 20번 0.0186달러
- [x] **Step 3:** `read` → `ask` → `sheet`. 읽은 결과는 커밋하고, 답은 사용자가 판정하기 전에 자동 채점 결과를 보이지 않는다
  - (이어 적음, 2026-12-29) 표시창은 읽기와 묻기까지 끝남. 라벨은 사진이 없어 남음
  - (이어 적음, 2026-12-29) 라벨도 한 번 읽음. 라벨은 끝까지 묻기가 없음
  - (이어 적음, 2026-12-29, 읽기 전) 표시창의 읽기 기준 셋(맞음 20 이상, 틀림 2 이하, 평균 3초 이하) 가운데 하나라도 못 넘으면 20번을 묻지 않고 멈춘다. 오류로 끝내 답을 못 받은 사진과 질문은 세기 전에 한 번만 더 한다((310), 리포트 "읽기 전에 이어 적은 것")
- [x] **Step 4:** 채팅 Claude가 원문과 대조한 판정 화면을 만들고 사용자가 판정한다(질문마다 버튼, 추천 표시 없이)
  - (이어 적음, 2026-12-29) 표시창은 판정까지 끝남. 라벨은 사진이 없어 남음
  - (이어 적음, 2026-12-29) 라벨은 사용자 판정이 없음
- [ ] **Step 5:** `score` → 라벨과 표시창을 따로 판단한다. 넘은 것만 켠다. 못 넘은 것은 자료나 기준을 고치지 않고 사이트 출시 예정 쪽에 그대로 적는다. 결정기록 053
  - (이어 적음, 2026-12-29) 표시창은 세기와 결정기록 053까지 끝남. 라벨은 사진이 없어 남음
  - (이어 적음, 2026-12-29) 라벨도 세기와 결정기록 053까지 끝남. 맞음 1 · 틀림 0 · 못 읽음 9로 기준(8 이상)을 못 넘어 켜지 않음. 사이트 출시 예정 쪽에 적는 일이 남아 이 칸은 비워 둠

### Task 8: 켜기

(이어 적음, 2026-12-29) 라벨이 기준을 못 넘어 (311)대로 표시창만 켠다(결정기록 053). 아래에는 라벨까지 켤 때의 글이 섞여 있으므로, 시작할 때 라벨에 해당하는 줄을 어떻게 할지 먼저 정한다.

(이어 적음, 2026-12-29) 정한 것: 라벨은 확인용을 넘은 뒤에 켠다((317)). 그래서 이번에 켤 때는 처리방침(Step 1), 운영 설정과 README(Step 2), 미리보기(Step 3), 운영 확인(Step 5)에서 표시창에 해당하는 것만 하고, `PHOTO_KINDS`는 `display`만 넣는다. 화면 코드(Step 2-1)는 라벨까지 만들어 두고 꺼 둔다. 라벨 찍는 안내 화면((318), 설계 5-2)도 함께 만든다.

(이어 적음, 2026-12-30) 라벨은 크기(1024 · 2576)와 요청문(v1 · v2)을 연습으로 견줘 쓸 것을 고른다((320) ~ (322)). 쓸 수 있는 것이 하나도 없으면 라벨은 여기서 멈추고 표시창만 켠다((321)). 골라져도 켜는 것은 캠프 사진으로 확인한 뒤다.

(이어 적음, 2026-12-30) 긴 변 2576 · 요청문 v2가 골라져 라벨만 바꿨다(결정기록 053). 라벨은 꺼진 채다. 켜기 전에 캠프 사진을 이 크기로 줄여 재야 한다(`measure/photo_confirm.py`의 라벨 준비는 아직 1024로 줄인다).

**Files:**
- Modify: `evaluation/run_config.py`(PRODUCTION · RECORDED에 `photo_model` · `photo_kinds` · `photo_reasoning_effort`), `tests/evaluation/test_run_config.py`, 테스트 격리(로컬 `.env` 값이 섞이지 않게), `.env.example`, `README.md`(설정 예시, 기능 소개, 켠 뒤 달라지는 한계 문장), `public/privacy.html`, `tests/web/privacy_v3.txt`

- [x] **Step 1: 처리방침.** 시행일은 켜는 날. 켜는 종류만 적는다. 아래는 둘 다 OpenAI로 켤 때의 글이다 ★
  - 1절에 더함: "사진(고를 때만): 라벨이나 표시창 사진에서 글자를 읽는 데만 써요. 기기에서 크기를 줄이고 위치 정보를 지운 뒤 보내고, 펴봄은 사진과 읽은 글자를 저장하지 않아요. 라벨에 찍힌 제조번호는 쓰지 않고 버려요. 사람 얼굴이나 다른 물건이 함께 찍히지 않게 해 주세요. 읽은 글자로 질문하면 그 질문은 대화 기록에 남아요."
  - 3절 OpenAI를 고침: "답변 만들기, 되물을 낱말 찾기, 사진 속 글자 읽기. 가린 질문, 앞 대화 일부, 설명서 조각, 고른 사진을 보내요. OpenAI는 API로 받은 데이터를 학습에 쓰지 않는다고 밝히고 있고, 남용 감시를 위해 최대 30일 보관할 수 있어요. 사진은 아동 성착취물인지 검사하고, 의심되면 검토하려고 따로 보관할 수 있다고 밝히고 있어요."
  - 4절에 더함: "사진: 펴봄은 보관하지 않아요. 글자를 읽고 나면 바로 버려요."
  - 6절에 더함: "<켜는 날>: 사진에서 글자를 읽는 일도 OpenAI에 맡겨요. 사진은 저장하지 않아요."
  - 이 문장들이 그날의 OpenAI 공식 문서와 맞는지 채팅 Claude가 다시 확인한다
  - (끝남, 2026-12-30) 브랜치 `feat/photo-display-on`. 사용자 결정 (325)로 시행일은 2027-01-02이고 표시창만 적었다. 문장은 위 초안에서 고쳤다(라벨과 제조번호를 빼고, OpenAI가 더 오래 보관할 수 있는 경우를 더함). 채팅 Claude가 2026-12-30에 OpenAI 공식 문서를 다시 보았다
- [x] **Step 2:** 운영 설정과 그 테스트, README, `.env.example`. 새 눈 검토 → PR
  - (이어 적음, 2026-12-29) 아래 Step 2-1을 이 검토와 PR보다 먼저 끝낸다
  - (끝남, 2026-12-30) 같은 브랜치. 새 눈 검토를 마치고 [PR #149](https://github.com/mini-cs/pyeobom/pull/149)를 만들었다. 2027-01-02에 켤 때 병합한다
- [x] **Step 2-1: 횟수 제한 화면.** (이어 적음, 2026-12-29) 사용자 결정 (315)
  - (끝남, 2026-12-29) 브랜치 `feat/photo-limit-label`. 라벨 찍는 안내 화면((318))도 함께 만들었다. 사진 기능은 꺼진 채다
  - (이어 적음, 2026-12-29) 적힌 것에 더한 것: 잠기기 전에 연 사진 고르기에서 잠긴 뒤에 사진을 고르면 보내지 않고 바로 횟수 제한 상자를 보인다. 기기 시계를 뒤로 돌려도 남은 시간은 10분을 넘지 않는다
  - **고칠 파일:** `public/js/photo.js`, `public/app.js`, `public/index.html`, `public/styles.css`. 테스트: `tests/web/js/photo.test.mjs`, `tests/web/test_ui_photo_label.py`, `tests/web/test_ui_photo_display.py`(chromium과 webkit)
  - **잠그는 때:** 사진 요청이 429를 받은 뒤에만 잠근다. 이 브라우저의 기록만 보고 미리 막지 않는다. 라벨과 표시창은 같은 주소라 횟수를 함께 세므로 잠금도 함께 한다
  - **남은 시간:** 429에 `Retry-After`가 있고 1초 이상 600초 이하의 정수면 그 값이다. 없거나 다르면 사진 요청에 429가 아닌 답을 받은 시각 가운데 최근 10분 것을 본다. 다섯 개 이상이면 뒤에서 다섯 번째 시각에 10분을 더한 때, 다섯 개보다 적으면 429를 받은 때에 10분을 더한 때다. 분으로 올림하고 가장 작은 값은 1분이다. 시각은 메모리에만 두고 기기에 저장하거나 서버에 보내지 않는다
  - **표시창 상자:** 사진은 그대로 두고 제목 "늦어도 7분 뒤에 읽을 수 있어요", 설명 "사진은 10분에 5번까지 읽을 수 있어요", 버튼 [직접 적기] 하나(검은 버튼). 시간이 되면 제목 "이제 사진을 읽을 수 있어요", 버튼 [직접 적기] [다시 시도](검은 버튼)
  - **카메라 버튼:** 흐려지고 옆에 "7분"이 나온다. 누르면 사진 고르기를 열지 않고 입력창 위에 "사진은 늦어도 7분 뒤에 다시 찍을 수 있어요. 10분에 5번까지 읽을 수 있어요"를 보인다. 상자가 사라진 뒤에도 잠금과 숫자는 남는다. 화면 낭독기에서도 잠긴 것과 남은 시간이 읽힌다
  - **라벨 상자:** 같은 제목과 설명, 버튼 [직접 고르기] 하나. 누르면 상자가 닫히고 카드가 흐려진 채 설명 줄에 "늦어도 7분 뒤에 다시 찍을 수 있어요. 10분에 5번까지 읽을 수 있어요"가 나온다. 시간이 되면 카드는 원래 모양으로, 열려 있는 상자는 [다시 시도]가 있는 모양으로 바뀐다
  - **숫자:** 1분마다 바꾼다. 화면 낭독기에는 걸렸을 때와 풀렸을 때만 알린다
  - **글 질문과 되묻기:** 입력은 막지 않는다. 글 질문이 429를 받을 때의 화면은 지금 그대로다
  - **테스트:** `Retry-After`가 있을 때와 없을 때와 이상한 값일 때, 기록 다섯 개와 네 개일 때, 잠긴 카메라를 누르면 요청 0, [직접 적기]로 물은 뒤에도 잠금이 남음, 모델을 바꾸고 라벨 화면으로 가도 잠금이 남음, 시간이 지나면 풀리고 같은 사진으로 다시 시도됨, 풀린 뒤 또 429면 새로 계산함, 잠긴 동안 글 질문이 나감, `localStorage`에 시각이 없음
  - **한계:** 새로고침하면 기록이 사라져 다시 걸렸을 때 "늦어도 10분"으로 나온다. 같은 인터넷을 쓰는 다른 사람과 횟수를 함께 세므로, 드물게 알려 준 시간보다 더 걸릴 수 있다. 그때는 다시 걸린 때부터 새로 알린다
- [x] **Step 2-2: 네모를 재기.** (이어 적음, 2026-12-30) 사용자 결정 (327) ~ (330). 흐리게 줄인 사진에서 luna가 표시창 자리를 찾는지, 네모 안만 자른 사진을 terra가 읽는지 잰다. 도구 · 세는 법 · 규칙 A ~ D · 한계 · 장부 25 ~ 29번은 리포트 "네모를 AI가 잡고 네모 안만 읽히기 전에 정한 것"에 먼저 적고 커밋한 뒤에 부른다. 새 파일 `measure/photo_box.py`, 사진을 다루는 함수는 `public/js/photo.js`
  - (이어 적음, 2026-12-30) 결과: 자리 찾기는 luna-low 96이 연습을 넘고 확인에서 맞음 5, terra-low 160이 연습을 넘고 확인에서 맞음 0이라 규칙 B · D를 못 넘었다. 네모 안만 읽기는 맞음 22 · 틀림 0 · 못 읽음 2로 규칙 C를 넘었다. 장부 25 ~ 29번 실제 0.1135734달러
- [x] **Step 2-3: 네모 화면.** (이어 적음, 2026-12-30) 규칙 C를 넘었을 때만 만든다. 자동 네모(`POST /api/photo-box`, `PHOTO_BOX_MODEL`)는 규칙 B나 D를 넘었을 때만 넣는다. 처리방침 1 · 3절과 첫 화면 문구를 함께 고친다. 라벨 화면은 바꾸지 않는다((329))
  - (이어 적음, 2026-12-30) 손으로 맞추는 네모만 넣었다. `POST /api/photo-box`와 `PHOTO_BOX_MODEL`은 만들지 않았으므로 켜는 날 넣을 운영 변수는 그대로 둘이다
- [x] **Step 2-4: 고친 요청문으로 다시 재기.** (이어 적음, 2026-12-30) 사용자 결정 (331) · (332). 요청문 v2를 luna-low 흐림 96과 160으로 연습 32장과 옛 확인 24장에 한 번씩 부른다. 자료 · 기준 · 한계 · 장부 30 ~ 32번은 리포트 "고친 요청문으로 표시창 자리를 다시 찾기 전에 정한 것"에 먼저 적고 커밋한 뒤에 부른다. 넘으면 새 확인 사진 24장을 잴 준비까지 하고 재지 않는다
  - (이어 적음, 2026-12-30) 결과: 연습 32장에서 흐림 96은 잘림 3, 160은 잘림 4라 기준(잘림 2장 이하)을 못 넘었다. 옛 확인 24장은 둘 다 맞음 23이었다. 새 확인 사진을 잴 준비는 하지 않았다. 장부 30번 실제 0.0178729달러, 31 · 32번은 쓰지 않음
- [x] **Step 2-5: 한 번 누르기와 자동 찾기 화면.** (이어 적음, 2026-12-30) 모서리를 끄는 네모를 없애고 사진을 한 번 누르는 화면으로 바꾼다. 자동 찾기(`POST /api/photo-box`, `PHOTO_BOX_MODEL`)는 Step 2-4를 넘었을 때만 꺼진 채로 넣는다. 처리방침은 바꾸지 않는다. 라벨 화면은 바꾸지 않는다
  - 자동 찾기를 켜는 지시에서 처리방침 1 · 3절을 스물아홉째 지시 5번의 "자동 네모를 넣으면" 문장으로 함께 바꾼다
  - (이어 적음, 2026-12-30) 한 번 누르기만 넣었다. 자동 찾기는 만들지 않았으므로 켜는 날 넣을 운영 변수는 그대로 둘이고 처리방침도 그대로다
  - (이어 적음, 2027-01-02) 사용자 결정 (334): 자동 찾기는 4차에서 더 하지 않는다
- [x] **Step 2-6: 실제 세탁기 사진으로 재기.** (이어 적음, 2027-01-02) 사용자 결정 (336). 공개 사진 24장(에러 코드 1 · 남은 시간 9 · 꺼짐 14)을 화면의 `tapBox` · `cropPhoto`로 잘라 terra에 한 번씩 읽힌다. 자료 · 기준 · 한계 · 장부 33번은 리포트 "실제 세탁기 사진을 한 번 누른 네모로 읽히기 전에 정한 것"에 먼저 적고 커밋한 뒤에 부른다. 새 파일 `measure/photo_real.py`. 요청문 · 화면 · 서버 코드는 바꾸지 않는다
  - (이어 적음, 2027-01-02) 결과: 넘음. 글자를 적은 것이 꺼짐 0장, 남은 시간 0장이고 UE 1장은 맞게 읽었다. 장부 33번 실제 0.0198760달러
  - (이어 적음, 2027-01-02) 사용자 결정 (335): 켜는 날은 2027-01-04(월)이다. 처리방침의 시행일과 그 밖의 날짜는 켜는 지시에서 고친다
- [ ] **Step 3: 미리보기에서 본다.** 먼저 운영과 미리보기의 환경 변수 **이름**을 견준다. 미리보기에 `PHOTO_MODEL` · `PHOTO_KINDS`를 넣고(사용자), 사용자의 아이폰으로 셋을 본다: 라벨을 바로 찍기, 표시창을 바로 찍기, 사진첩의 HEIC 사진 고르기
  - (이어 적음, 2026-12-30) 준비는 끝났다: 변수 이름을 견줬고(운영에만 있는 것은 `REASK_MODEL` · `REASK_REASONING_EFFORT`), 이 브랜치의 미리보기에 표시창만 켰다. 사용자가 휴대폰으로 보는 것(표시창 둘)이 남았다
- [ ] **Step 4: 횟수 제한.** 사용자가 Vercel 방화벽에 규칙 하나를 만든다: 주소가 `/api/ask`로 시작, 같은 IP에서 10분에 60번을 넘으면 429(단계별 안내는 채팅 Claude가 준다). 로컬이 아닌 곳을 재는 측정은 간격을 둔다
  - (바로잡음, 2026-12-29) 결정 (314)로 규칙은 이렇다: 주소가 `/api/ask/photo`와 같음, 같은 IP에서 600초에 5번을 넘으면 429. 글 질문과 되묻기는 제한하지 않는다. 간격을 두는 것은 사진 읽기를 배포된 주소로 잴 때만이다
  - (이어 적음, 2026-12-29) 규칙을 켠 뒤 여섯 번째 요청의 응답에 `Retry-After` 머리글이 있는지 보고 적는다. 채팅 Claude가 본 Vercel 공식 문서에는 이 머리글 이야기가 없었다
  - (바로잡음, 2026-12-29) 규칙의 주소는 `/api/ask/photo`와 "같음"이 아니라 `/api/ask/photo`로 "시작"으로 한다. 라벨과 표시창은 주소 뒤에 `?kind=`가 붙는데, 물음표 뒤가 경로에 드는지를 Vercel 공식 문서에서 찾지 못했기 때문이다. 규칙을 켠 뒤 `?kind=display`로도 걸리는지 본다
- [ ] **Step 5:** 사용자가 운영에 변수를 넣고 병합한다 → 배포 커밋 확인 → 운영에서 라벨 1장 · 표시창 1장 확인, `/api/public-config`의 `photo` 확인, 처리방침 시행일 확인. 문제가 있으면 `PHOTO_MODEL`을 비워 끈다
  - (이어 적음, 2026-12-29) `PHOTO_KINDS`에 `label` · `display` 말고 다른 글을 넣으면 `/api/ask`와 `/api/public-config`가 500이 된다. `/api/health`는 200이라 알 수 없으므로, 미리보기와 운영 모두 값을 넣은 뒤 `/api/public-config`를 꼭 본다

### Task 9: 마무리

- [ ] 리포트 결론, 결정기록 053, 개발일지, 장부 실제 값, README 표
- [ ] `measure/out/photo_read/`의 사진과 `photo-v42\표시창사진` · `표시창사진-여분` · `표시창사진.zip` · `라벨사진`, 프로젝트 폴더와 채팅 Claude 컨테이너의 사본을 지운다. **지우기 직전에 사용자 확인을 받는다**
- [ ] 비교에만 쓴 키(Gemini · CLOVA · Upstage 등)를 지울지 사용자에게 묻는다
- [ ] 노션 하루 페이지, 인수인계 노트, v4.3 시작 글은 채팅 Claude가 한다

## 장부 (2주차 상한 0.70달러)

(이어 적음, 2026-12-30) 상한은 (323)으로 1.00달러다. 아래 표는 0.70일 때의 셈이고, 그 뒤에 더한 줄은 `docs/평가/photo.md` 장부에 있다.

| 무엇 | 예상(달러) |
|---|---|
| 1단계 실제 누계(끝남) | 0.3067965 |
| 사진 비교 luna 둘(50장씩) | 0.0330 |
| 사진 비교 terra(50장) | 0.1650 |
| 확인용 읽기 34장(luna 0.0112 · terra 0.1122 가운데 큰 값) | 0.1122 |
| 끝까지 답하기 20번 | 0.0186 |
| 합 | 0.6355965 |

## 한계

- 확인용 표시창 24장 가운데 8장(WW90T)은 도구들이 설명서 쪽 그림으로 이미 읽어 본 글자다. 그 결과를 알고 도구와 기준을 고르게 되므로, 처음 보는 자료의 결과로 볼 수 있는 것은 나머지 16장이다
- 표시창 확인용은 실제 가전이 아니라 모니터에 띄운 공식 가이드와 설명서의 그림이다. 실제 표시창의 번짐 · 깜빡임 · 반사는 재지 못한다
- 사진에 브라우저 탭 · 주소 줄 · 작업 표시줄 · 키보드가 함께 찍혔다. 도구가 표시창이 아닌 글자를 읽을 수 있다. 실제 가전 사진에는 없는 것이다
- 사진은 대화로 올리며 2576×1932로 줄었다. 재는 규칙(긴 변 1600(바로잡음, 2026-12-29) 결정 (306)으로 1024)보다 크다
- 채팅 Claude는 재기 전에 사진을 보았다. 사진을 본 뒤 요청문 · 정답 · 세는 법을 바꾸지 않는다
- 삼성 가이드 그림은 작아서(112×51 등) 키워 띄우면 흐리다. 실제보다 어려울 수 있다
- LG 그림은 돋보기 모양의 빨간 테두리 안에 있다. 실제 사진에는 없는 것이다
- 연습용과 확인용에 같은 판(LG 초록 화면)이 모두 있어, 처음 보는 표시창에서는 더 낮을 수 있다
- 라벨은 다섯 대를 두 번씩 찍어 모델명은 다섯 종류뿐이다. 펴봄이 지원하는 모델의 실제 라벨이 없으면 모델로 이어지는 일은 연습용 라벨 모양으로만 본 것이다
- 확인용 라벨은 제조번호를 덮은 사진이다. 그래서 확인용의 "제조번호 0"은 가린 라벨에서의 결과이고, 가리지 않은 라벨은 연습용의 지어낸 번호로만 본 것이다
- 표본이 작아 한두 장 차이로 결론이 갈릴 수 있다
