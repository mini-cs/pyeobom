"""사진 한 장을 도구에 보내 글자를 받는다(사진으로 묻기 2 · 3단계 도구 비교 전용).

설정은 docs/평가/photo.md의 "사진 비교 전에 정한 것"에 고정했다. 키는 로컬 .env에만 있다.
오류 글에는 도구 이름 · 상태 코드 · 오류 종류만 적는다(키, 머리글, 주소, 응답 본문은 적지 않음).
"""
import base64
import hashlib
import time
import uuid
from collections.abc import Callable, Mapping

import httpx
import openai

from app.core.config import Settings
from app.photo.read import PROMPT_DIR, SCHEMAS, parse_read, prompt_text, read_photo
from ingest.page_reader import MODELS
from measure.page_api import DAY_LIMIT, GEMINI_CONFIG, GEMINI_URL, RETRY_SECONDS, UPSTAGE_URL, PageApiError, _wait_seconds

OPENAI_TOOLS = {"luna-none": ("gpt-6-luna", "none"), "luna-low": ("gpt-6-luna", "low"), "terra-low": ("gpt-6.1-terra", "low"),
                "terra-low-1024": ("gpt-6.1-terra", "low")}  # 1024는 줄인 사진을 읽힌다. 나머지 설정은 terra-low와 같다
# 운영의 read_photo를 그대로 부르므로 2026-12-30부터 라벨은 요청문 v2 · detail original이다. 앞의 비교는 v1 · high였다(결정기록 053)
KEYS = {"clova": ("CLOVA_OCR_URL", "CLOVA_OCR_SECRET"), "upstage-ocr": ("UPSTAGE_API_KEY",), "gemini-hydrogen": ("GEMINI_API_KEY",)} | {
    tool: ("OPENAI_API_KEY",) for tool in OPENAI_TOOLS}
TIMEOUT_SECONDS = 15.0
MAX_OUTPUT_TOKENS = 1000
UPSTAGE_PHOTO_USD = 0.0015 * 1.1  # 부가세 10% 포함
UPSTAGE_GAP_SECONDS = 0.4  # 초당 3번까지
CLOVA_HOST = ".ntruss.com"
GEMINI_LABEL_SHA256 = "8177816297a37a7e4361cdb549458e3a5e457871efc9a75b396116d15f1f49fb"  # photo_label_v1.txt(LF)


class _Again(Exception):
    """쉬었다 다시 불러 볼 오류(연결 오류 · 429 · 5xx)."""

    def __init__(self, kind: str, response: httpx.Response | None = None):
        super().__init__(kind)
        self.kind, self.response = kind, response


class _TimedOut(Exception):
    pass


def _stop(tool: str, kind: str) -> SystemExit:
    return SystemExit(f"{tool}: {kind}(인증 · 결제 오류라 다시 하지 않음)")


def _post(tool: str, client: httpx.Client, url: str, headers: dict, **kwargs) -> dict:
    try:
        response = client.post(url, headers=headers, follow_redirects=False, timeout=TIMEOUT_SECONDS, **kwargs)
    except httpx.TimeoutException:
        raise _TimedOut from None
    except httpx.TransportError as e:
        raise _Again(type(e).__name__) from None
    try:
        body = response.json()
    except ValueError:
        body = None
    body = body if isinstance(body, dict) else {}
    status, kind = response.status_code, f"HTTP {response.status_code}"
    if response.is_success:
        return body
    if status in (401, 402, 403) or (tool == "clova" and body.get("code") == "0023"):  # 0023: 부른 횟수가 한도에 닿음(공식 문서)
        raise _stop(tool, kind)
    if status == 429 and "PerDay" in response.text:
        raise PageApiError(tool, DAY_LIMIT)
    if status == 429 or status >= 500 or (tool == "clova" and body.get("code") == "0025"):  # 0025: 호출 빈도 제한(공식 문서)
        raise _Again(kind, response)
    raise PageApiError(tool, kind)


def _box(vertices: list[dict]) -> list[list[float]]:
    return [[v["x"], v["y"]] for v in vertices]


def _clova(what: str, jpeg: bytes, env: Mapping[str, str], client: httpx.Client) -> dict:
    url = _clova_url(env["CLOVA_OCR_URL"])
    body = _post("clova", client, url, {"X-OCR-SECRET": env["CLOVA_OCR_SECRET"]}, json={
        "version": "V2", "requestId": str(uuid.uuid4()), "timestamp": round(time.time() * 1000), "lang": "ko",
        "images": [{"format": "jpg", "name": "photo", "data": base64.b64encode(jpeg).decode()}]})

    def parse():
        image = body["images"][0]
        if image["inferResult"] == "ERROR":
            raise PageApiError("clova", "inferResult ERROR")
        lines, now = [], []
        for f in image.get("fields", []) if image["inferResult"] != "SUCCESS" else image["fields"]:
            now.append([f["inferText"], _box(f["boundingPoly"]["vertices"])])
            if f["lineBreak"]:
                lines.append(now)
                now = []
        return {"lines": lines + [now] if now else lines, "cost_usd": 0, "detail": {"infer": image["inferResult"]}}
    return _parsed("clova", body, parse)


def _clova_url(url: str) -> str:
    """키를 보내도 되는 주소인지 본다. 아니면 호스트의 끝 두 마디만 알린다."""
    try:
        parsed = httpx.URL(url)
        host, https = parsed.host, parsed.scheme == "https"
    except httpx.InvalidURL:
        host, https = "", False
    if not (https and host.endswith(CLOVA_HOST)):
        raise SystemExit(f"clova: https가 아니거나 호스트가 {CLOVA_HOST}으로 끝나지 않아 키를 보내지 않음"
                         f"(https {https}, 호스트 끝 {'.'.join(host.split('.')[-2:]) or '없음'})")
    return url if parsed.path.rstrip("/").endswith("/general") else url.rstrip("/") + "/general"


def _upstage(what: str, jpeg: bytes, env: Mapping[str, str], client: httpx.Client) -> dict:
    body = _post("upstage-ocr", client, UPSTAGE_URL, {"Authorization": f"Bearer {env['UPSTAGE_API_KEY']}"},
                 files={"document": ("photo.jpg", jpeg, "image/jpeg")}, data={"model": "ocr"})
    return _parsed("upstage-ocr", body, lambda: {
        "boxes": [[w["text"], _box(w["boundingBox"]["vertices"])] for page in body["pages"] for w in page["words"]],
        "cost_usd": body.get("numBilledPages", 1) * UPSTAGE_PHOTO_USD, "detail": {"model": body["modelVersion"]}})


def _parsed(tool: str, body: dict, parse: Callable[[], dict]) -> dict:
    """응답을 풀지 못하면 코드 잘못일 수 있어 세지 않고 멈춘다. 필드 이름만 알린다."""
    try:
        return parse()
    except (KeyError, IndexError, TypeError):
        raise SystemExit(f"{tool}: 응답 모양이 다름({', '.join(sorted(body))})") from None


def _gemini_schema(what: str) -> dict:
    return {k: v for k, v in SCHEMAS[what].items() if k != "additionalProperties"}


def _gemini_prompt(what: str) -> str:
    """라벨은 앞의 도구들이 읽은 v1에 묶는다. app/photo/read.py의 라벨 요청문은 바뀔 수 있다."""
    if what != "label":
        return prompt_text(what)
    data = (PROMPT_DIR / "photo_label_v1.txt").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != GEMINI_LABEL_SHA256:
        raise SystemExit("요청문 해시가 적어 둔 값과 다름")
    return data.decode("utf-8")


def _gemini(what: str, jpeg: bytes, env: Mapping[str, str], client: httpx.Client) -> dict:
    body = _post("gemini-hydrogen", client, GEMINI_URL, {"x-goog-api-key": env["GEMINI_API_KEY"]}, json={
        "systemInstruction": {"parts": [{"text": _gemini_prompt(what)}]},
        "contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(jpeg).decode()}}]}],
        "generationConfig": GEMINI_CONFIG | {"maxOutputTokens": MAX_OUTPUT_TOKENS, "responseMimeType": "application/json",
                                             "responseSchema": _gemini_schema(what)}})
    first = (body.get("candidates") or [{}])[0]
    parts = (first.get("content") or {}).get("parts") or []
    usage = body.get("usageMetadata") or {}
    r = parse_read(what, "".join(p.get("text", "") for p in parts if not p.get("thought")), {
        "input_tokens": usage.get("promptTokenCount"), "output_tokens": usage.get("candidatesTokenCount"),
        "reasoning_tokens": usage.get("thoughtsTokenCount")})
    return {"kind": r.kind, "texts": r.texts, "reason": r.reason, "usage": r.usage, "cost_usd": 0,
            "detail": {"model": body.get("modelVersion"), "finish": first.get("finishReason")}}


class _Recorder:
    """read_photo는 오류를 api_error 하나로 바꾸므로, 다시 부를지 정하려고 오류와 답한 모델을 잡아 둔다."""

    def __init__(self, client):
        self._create, self.responses, self.error, self.model = client.responses.create, self, None, None

    def create(self, **kwargs):
        try:
            response = self._create(**kwargs)
        except Exception as e:
            self.error = e
            raise
        self.model = getattr(response, "model", None)
        return response


def _openai(tool: str, what: str, jpeg: bytes, env: Mapping[str, str], client) -> dict:
    model, effort = OPENAI_TOOLS[tool]
    settings = Settings(openai_api_key=env["OPENAI_API_KEY"], database_url="", openai_embed_model="", openai_chat_model="", embed_dim=0,
                        photo_model=model, photo_reasoning_effort=effort, photo_timeout_s=TIMEOUT_SECONDS,
                        photo_max_output_tokens=MAX_OUTPUT_TOKENS)
    recorder = _Recorder(client)
    r = read_photo(what, jpeg, settings, client=recorder)
    if r.reason == "timeout":
        raise _TimedOut
    if r.reason == "api_error":
        e = recorder.error
        status = getattr(e, "status_code", None)
        kind = f"HTTP {status}" if status else type(e).__name__
        if status in (401, 402, 403) or getattr(e, "code", None) == "insufficient_quota":
            raise _stop(tool, kind)
        if isinstance(e, openai.APIConnectionError) or status == 429 or (status or 0) >= 500:
            raise _Again(kind, getattr(e, "response", None))
        raise PageApiError(tool, kind)
    price_in, price_out = MODELS[model]
    cost = (r.usage["input_tokens"] * price_in + r.usage["output_tokens"] * price_out) / 1_000_000
    return {"kind": r.kind, "texts": r.texts, "reason": r.reason, "usage": r.usage, "cost_usd": cost, "detail": {"model": recorder.model}}


def read(tool: str, what: str, jpeg: bytes, *, env: Mapping[str, str], client, sleep: Callable[[float], None] = time.sleep) -> dict:
    """한 장을 읽는다. ms는 글을 받은 그 부름 하나의 시간. 시간 초과는 {"timeout": True}이고 다시 부르지 않는다."""
    if missing := [name for name in KEYS[tool] if not env.get(name)]:
        raise SystemExit(f"{tool}: 키가 없음(.env): {', '.join(missing)}")
    if tool in OPENAI_TOOLS:
        def once():
            return _openai(tool, what, jpeg, env, client)
    else:
        def once():
            return {"clova": _clova, "upstage-ocr": _upstage, "gemini-hydrogen": _gemini}[tool](what, jpeg, env, client)
    for pause in (*RETRY_SECONDS, None):
        start = time.perf_counter()
        try:
            return once() | {"ms": round((time.perf_counter() - start) * 1000)}
        except _TimedOut:
            return {"timeout": True}
        except _Again as e:
            if pause is None:
                raise PageApiError(tool, e.kind) from None
            sleep(_wait_seconds(e.response, pause))
