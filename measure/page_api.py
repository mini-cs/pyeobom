"""키가 필요한 도구에 쪽 그림 한 장을 보내 글을 받는다(사진으로 묻기 1단계 측정 전용).

키는 로컬 .env에만 있다. 오류 글에는 도구 이름 · 상태 코드 · 오류 종류만 적는다(키, 머리글, 주소, 응답 본문은 적지 않음).
설정은 docs/평가/photo.md의 "키가 필요한 PDF 도구: 재기 전에 정한 것"과 "도구를 더 재기 전에 정한 것"에 고정했다.
"""
import base64
import hashlib
import json
import math
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import httpx

from ingest.page_reader import prompt_text

API_TOOLS = ("upstage-parse", "azure-layout", "llamaparse", "gemini-hydrogen", "llamaparse-default", "llamaparse-v2",
             "llamaparse-strict", "gemini-hydrogen-strict")
KEYS = {"upstage-parse": ("UPSTAGE_API_KEY",), "azure-layout": ("AZURE_DOCINTEL_ENDPOINT", "AZURE_DOCINTEL_KEY"),
        "llamaparse": ("LLAMA_CLOUD_API_KEY",), "llamaparse-default": ("LLAMA_CLOUD_API_KEY",),
        "llamaparse-v2": ("LLAMA_CLOUD_API_KEY",), "llamaparse-strict": ("LLAMA_CLOUD_API_KEY",),
        "gemini-hydrogen": ("GEMINI_API_KEY",), "gemini-hydrogen-strict": ("GEMINI_API_KEY",)}
GEMINI_PROMPTS = {"gemini-hydrogen": "read_page_v1", "gemini-hydrogen-strict": "read_page_v2"}  # 요청문만 다르다
UPSTAGE_URL = "https://api.upstage.ai/v1/document-digitization"
UPSTAGE_PAGE_USD = 0.005  # 2026-11-16 ~ 2027-02-16의 값, 부가세 별도
LLAMA_URL = "https://api.cloud.llamaindex.ai/api/v2/parse"
LLAMA_CONFIG = {"tier": "agentic", "version": "2026-12-07", "disable_cache": True,
                "processing_options": {"ocr_parameters": {"languages": ["ko", "en"]}}}
LLAMA_PROMPT_PATH = Path(__file__).parent / "prompts" / "llamaparse_prompt_v2.txt"
LLAMA_PROMPT_SHA256 = "c8928c7d1e4c587d58de43a2d0a1d2924402dbf5356d10612e4391069f4d8284"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent"
GEMINI_CONFIG = {"thinkingConfig": {"thinkingLevel": "low"}, "mediaResolution": "MEDIA_RESOLUTION_HIGH", "maxOutputTokens": 12000}
DAY_LIMIT = "하루 한도(HTTP 429)"
AZURE_HOSTS = (".cognitive.microsoft.com", ".cognitiveservices.azure.com")
PAGE_SECONDS, POLL_SECONDS, MAX_SLEEP = 180, 2, 60
RETRY_SECONDS = (2, 5, 13)


@dataclass(frozen=True)
class ApiPage:
    text: str
    cost_usd: float
    detail: dict  # 모델 이름, 버전, 크레딧처럼 글이 아닌 것만


class PageApiError(Exception):
    """한 쪽을 읽지 못함. fields는 응답 모양이 달랐을 때의 필드 이름(값은 담지 않음)."""

    def __init__(self, tool: str, kind: str, fields: list[str] | None = None):
        super().__init__(f"{tool}: {kind}")
        self.kind, self.fields = kind, fields or []


def _wait_seconds(response: httpx.Response | None, default: float) -> float:
    try:
        seconds = float(response.headers["Retry-After"])
    except (AttributeError, KeyError, ValueError):  # 응답이 없음, 머리글이 없음, 날짜로 적음
        # Google은 기다릴 시간을 머리글이 아니라 429 본문의 RetryInfo에 적는다
        told = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', response.text) if response is not None and response.status_code == 429 else None
        if not told:
            return default
        seconds = float(told[1])
    return min(seconds, MAX_SLEEP) if math.isfinite(seconds) and seconds >= 0 else default


class _Page:
    """한 쪽을 읽는 동안의 요청. 다시 하기와 180초 제한을 함께 지킨다."""

    def __init__(self, tool: str, client: httpx.Client, headers: dict, sleep: Callable[[float], None]):
        self.tool, self.client, self.headers, self._sleep = tool, client, headers, sleep
        self.end = time.monotonic() + PAGE_SECONDS

    def sleep(self, seconds: float) -> None:
        if time.monotonic() + seconds >= self.end:
            raise PageApiError(self.tool, f"{PAGE_SECONDS}초를 넘음")
        self._sleep(seconds)

    def send(self, method: str, url: str, **kwargs) -> httpx.Response:
        for pause in (*RETRY_SECONDS, None):
            response = None
            try:
                response = self.client.request(method, url, headers=self.headers, follow_redirects=False,
                                               timeout=max(self.end - time.monotonic(), 1), **kwargs)
                kind = f"HTTP {response.status_code}"
            except httpx.TransportError as e:
                kind = type(e).__name__
            if response is not None:
                if response.is_success:
                    return response
                if response.status_code in (401, 402, 403):
                    raise SystemExit(f"{self.tool}: {kind}(인증 · 결제 오류라 다시 하지 않음)")
                if response.status_code == 429 and "PerDay" in response.text:
                    raise PageApiError(self.tool, DAY_LIMIT)
                if response.status_code != 429 and response.status_code < 500:
                    break
            if pause is None:
                break
            self.sleep(_wait_seconds(response, pause))
        raise PageApiError(self.tool, kind)

    def json(self, response: httpx.Response) -> dict:
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise PageApiError(self.tool, "응답이 JSON이 아님")
        return body

    def poll(self, url: str, status: Callable[[dict], str | None], done: str, failed: tuple[str, ...]) -> dict:
        response = None
        while True:
            self.sleep(_wait_seconds(response, POLL_SECONDS))
            response = self.send("GET", url)
            body = self.json(response)
            state = self.pick(body, status)
            if state == done:
                return body
            if state in failed:
                raise PageApiError(self.tool, f"상태 {state}")

    def pick(self, body: dict, get: Callable[[dict], object]) -> str:
        """응답에서 글 하나를 꺼낸다. 없으면 필드 이름만 담아 알린다."""
        try:
            value = get(body)
        except (KeyError, TypeError):
            value = None
        if not isinstance(value, str):
            inner = [f"{k}.{k2}" for k, v in body.items() if isinstance(v, dict) for k2 in v]
            raise PageApiError(self.tool, "응답 모양이 다름", sorted([*body, *inner]))
        return value


def _azure_url(url: str) -> str:
    """키를 보내도 되는 주소인지 본다. 보낼 때와 같은 httpx로 풀어 본다."""
    try:
        parsed = httpx.URL(url)
        allowed = parsed.scheme == "https" and parsed.host.endswith(AZURE_HOSTS)
    except httpx.InvalidURL:
        allowed = False
    if not allowed:
        raise SystemExit("azure-layout: https가 아니거나 허용하지 않은 호스트라 키를 보내지 않음")
    return url


def _upstage(page: _Page, png: bytes) -> ApiPage:
    body = page.json(page.send("POST", UPSTAGE_URL, files={"document": ("page.png", png, "image/png")},
                               data={"model": "document-parse", "output_formats": "['markdown']"}))
    text = page.pick(body, lambda b: b["content"]["markdown"])
    pages = (body.get("usage") or {}).get("pages", 1)
    return ApiPage(text, pages * UPSTAGE_PAGE_USD, {"model": body.get("model")})


def _azure(page: _Page, png: bytes, endpoint: str) -> ApiPage:
    accepted = page.send("POST", _azure_url(endpoint.rstrip("/") + "/documentintelligence/documentModels/prebuilt-layout:analyze"),
                         params={"api-version": "2024-11-30", "outputContentFormat": "markdown"},
                         json={"base64Source": base64.b64encode(png).decode()})
    result = _azure_url(accepted.headers.get("Operation-Location", ""))
    body = page.poll(result, lambda b: b["status"], "succeeded", ("failed", "canceled", "skipped"))
    text = page.pick(body, lambda b: b["analyzeResult"]["content"])
    return ApiPage(text, 0, {k: body["analyzeResult"].get(k) for k in ("modelId", "apiVersion")})


def _llama_config(tool: str) -> dict:
    if tool == "llamaparse-strict":
        return LLAMA_CONFIG | {"agentic_options": {"custom_prompt": prompt_text("read_page_v2")}}
    if tool != "llamaparse-v2":
        return LLAMA_CONFIG
    data = LLAMA_PROMPT_PATH.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != LLAMA_PROMPT_SHA256:
        raise SystemExit("요청문 해시가 적어 둔 값과 다름")
    return LLAMA_CONFIG | {"agentic_options": {"custom_prompt": data.decode("utf-8")}}


def _gemini(page: _Page, png: bytes) -> ApiPage:
    """끝까지 오지 않은 응답(finishReason이 STOP이 아님)은 못 읽은 쪽이라 글을 비운다."""
    image = {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png).decode()}}
    body = page.json(page.send("POST", GEMINI_URL, json={
        "systemInstruction": {"parts": [{"text": prompt_text(GEMINI_PROMPTS[page.tool])}]},
        "contents": [{"role": "user", "parts": [image]}], "generationConfig": GEMINI_CONFIG}))
    first = (body.get("candidates") or [{}])[0]
    finish = page.pick(body, lambda b: first.get("finishReason") or b["promptFeedback"]["blockReason"])
    parts = (first.get("content") or {}).get("parts") or []
    usage = body.get("usageMetadata") or {}
    return ApiPage("".join(p.get("text", "") for p in parts if not p.get("thought")) if finish == "STOP" else "", 0,
                   {"model": body.get("modelVersion"), "finish": finish, "input_tokens": usage.get("promptTokenCount"),
                    "output_tokens": usage.get("candidatesTokenCount"), "thinking_tokens": usage.get("thoughtsTokenCount")})


def _llamaparse(page: _Page, png: bytes) -> ApiPage:
    created = page.json(page.send("POST", f"{LLAMA_URL}/upload", files={"file": ("page.png", png, "image/png")},
                                  data={"configuration": json.dumps(_llama_config(page.tool))}))
    job_id = page.pick(created, lambda b: b["id"])
    # credits는 expand에 usage가 있어야 오고, 끝난 직후에는 비어 있을 수 있다(공식 문서)
    body = page.poll(f"{LLAMA_URL}/{quote(job_id, safe='')}?expand=markdown_full,usage", lambda b: b["job"]["status"],
                     "COMPLETED", ("FAILED", "CANCELLED"))
    text = page.pick(body, lambda b: b["markdown_full"])
    return ApiPage(text, 0, {"tier": body["job"].get("tier"), "credits": (body["job"].get("usage") or {}).get("credits")})


def read_page_markdown(tool: str, png: bytes, *, client: httpx.Client, env: Mapping[str, str],
                       sleep: Callable[[float], None] = time.sleep) -> ApiPage:
    if missing := [name for name in KEYS[tool] if not env.get(name)]:
        raise SystemExit(f"{tool}: 키가 없음(.env): {', '.join(missing)}")
    key = env[KEYS[tool][-1]]
    bearer = {"Authorization": f"Bearer {key}"}
    if tool == "azure-layout":
        return _azure(_Page(tool, client, {"Ocp-Apim-Subscription-Key": key}, sleep), png, env["AZURE_DOCINTEL_ENDPOINT"])
    if tool in GEMINI_PROMPTS:
        return _gemini(_Page(tool, client, {"x-goog-api-key": key}, sleep), png)
    if tool == "upstage-parse":
        return _upstage(_Page(tool, client, bearer, sleep), png)
    if tool in ("llamaparse", "llamaparse-default", "llamaparse-v2", "llamaparse-strict"):
        return _llamaparse(_Page(tool, client, bearer, sleep), png)
    raise SystemExit(f"{tool}: 키를 보낼 곳이 정해져 있지 않아 부르지 않음")
