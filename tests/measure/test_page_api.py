"""키가 필요한 PDF 도구 셋을 부르는 곳. 네트워크 없이 httpx.MockTransport로만 본다. 키와 글은 모두 지어낸 것이다."""
import base64
import json
from types import SimpleNamespace

import httpx
import pytest

from measure import page_api
from measure.page_api import API_TOOLS, PageApiError, read_page_markdown

FAKE = "fake-key-for-test"
HOST = "https://fake-name.cognitiveservices.azure.com"
ENV = {"UPSTAGE_API_KEY": FAKE, "AZURE_DOCINTEL_ENDPOINT": HOST + "/", "AZURE_DOCINTEL_KEY": FAKE, "LLAMA_CLOUD_API_KEY": FAKE,
       "GEMINI_API_KEY": FAKE}
PNG = b"\x89PNG fake"
UPSTAGE_OK = {"model": "document-parse-000000", "content": {"markdown": "# 제목"}, "usage": {"pages": 1}}
AZURE_OK = {"status": "succeeded", "analyzeResult": {"content": "# 제목", "modelId": "prebuilt-layout", "apiVersion": "2024-11-30"}}
LLAMA_OK = {"job": {"status": "COMPLETED", "tier": "agentic", "usage": {"credits": 10.0}}, "markdown_full": "# 제목"}
GEMINI_OK = {"candidates": [{"content": {"parts": [{"text": "생각", "thought": True}, {"text": "제목\n"}, {"text": "5분"}]}, "finishReason": "STOP"}],
             "usageMetadata": {"promptTokenCount": 1900, "candidatesTokenCount": 300, "thoughtsTokenCount": 40},
             "modelVersion": "gemini-4-hydrogen"}


@pytest.fixture
def web(monkeypatch):
    """정한 응답을 차례로 돌려주는 가짜 서버. 쉰 시간만큼 시계가 간다."""
    state = SimpleNamespace(requests=[], replies=[], sleeps=[], now=0.0)

    def handle(request):
        request.read()
        state.requests.append(request)
        reply = state.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def sleep(seconds):
        state.sleeps.append(seconds)
        state.now += seconds

    def read(tool, env=ENV):
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            return read_page_markdown(tool, PNG, client=client, env=env, sleep=sleep)
    monkeypatch.setattr(page_api.time, "monotonic", lambda: state.now)
    state.read = read
    return state


def reply(status=200, body=None, **headers):
    return httpx.Response(status, json=body, headers={k.replace("_", "-"): v for k, v in headers.items()})


def accepted(location=HOST + "/documentintelligence/documentModels/prebuilt-layout/analyzeResults/1?api-version=2024-11-30", **headers):
    return reply(202, None, Operation_Location=location, **headers)


# ── 도구마다: 주소, 머리글, 보내는 값, 글을 꺼내는 자리 ──
def test_upstage_request_and_result(web):
    web.replies = [reply(200, UPSTAGE_OK)]
    page = web.read("upstage-parse")
    [r] = web.requests
    assert (r.method, str(r.url)) == ("POST", "https://api.upstage.ai/v1/document-digitization")
    assert r.headers["Authorization"] == f"Bearer {FAKE}"
    body = r.content.decode("latin-1")
    assert 'name="document"; filename=' in body and PNG in r.content
    assert 'name="model"\r\n\r\ndocument-parse\r\n' in body and "name=\"output_formats\"\r\n\r\n['markdown']\r\n" in body
    assert body.count("Content-Disposition") == 3  # 나머지는 기본값이라 보내지 않는다
    assert (page.text, page.cost_usd, page.detail) == ("# 제목", 0.005, {"model": "document-parse-000000"})


def test_azure_request_polls_until_succeeded(web):
    web.replies = [accepted(), reply(200, {"status": "running"}, Retry_After="4"), reply(200, AZURE_OK)]
    page = web.read("azure-layout")
    post, *gets = web.requests
    assert (post.method, post.url.path) == ("POST", "/documentintelligence/documentModels/prebuilt-layout:analyze")
    assert str(post.url).startswith(HOST + "/documentintelligence/")  # 엔드포인트 끝의 /가 겹치지 않는다
    assert dict(post.url.params) == {"api-version": "2024-11-30", "outputContentFormat": "markdown"}  # locale을 주지 않는다
    assert json.loads(post.content) == {"base64Source": base64.b64encode(PNG).decode()}
    assert len(gets) == 2 and all(g.method == "GET" and g.url.path.endswith("/analyzeResults/1") for g in gets)
    assert all(r.headers["Ocp-Apim-Subscription-Key"] == FAKE for r in web.requests)
    assert (page.text, page.cost_usd) == ("# 제목", 0)
    assert page.detail == {"modelId": "prebuilt-layout", "apiVersion": "2024-11-30"}
    assert web.sleeps == [2, 4]  # Retry-After만큼, 없으면 2초


def test_azure_endpoint_without_slash(web):
    web.replies = [accepted(), reply(200, AZURE_OK)]
    web.read("azure-layout", {**ENV, "AZURE_DOCINTEL_ENDPOINT": HOST})
    assert web.requests[0].url.path == "/documentintelligence/documentModels/prebuilt-layout:analyze"


def test_llamaparse_request_polls_until_completed(web):
    web.replies = [reply(200, {"id": "pjb-1", "status": "PENDING"}), reply(200, {"job": {"status": "PENDING"}}), reply(200, LLAMA_OK)]
    page = web.read("llamaparse")
    post, *gets = web.requests
    assert (post.method, str(post.url)) == ("POST", "https://api.cloud.llamaindex.ai/api/v2/parse/upload")
    body = post.content.decode("latin-1")
    assert 'name="file"; filename=' in body and PNG in post.content
    sent = body.split('name="configuration"\r\n\r\n')[1].split("\r\n")[0]
    assert json.loads(sent) == {"tier": "agentic", "version": "2026-12-07", "disable_cache": True,
                                "processing_options": {"ocr_parameters": {"languages": ["ko", "en"]}}}
    assert len(gets) == 2 and all(g.method == "GET" and g.url.path == "/api/v2/parse/pjb-1" for g in gets)
    assert set(gets[0].url.params["expand"].split(",")) == {"markdown_full", "usage"}  # credits는 usage를 함께 줘야 온다
    assert all(r.headers["Authorization"] == f"Bearer {FAKE}" for r in web.requests)
    assert (page.text, page.cost_usd, page.detail) == ("# 제목", 0, {"tier": "agentic", "credits": 10.0})
    assert web.sleeps == [2, 2]


def _llama_config(request):
    return json.loads(request.content.decode("utf-8", "replace").split('name="configuration"\r\n\r\n')[1].split("\r\n")[0])


def test_llamaparse_v2_only_adds_the_prompt(web):
    for tool in ("llamaparse", "llamaparse-default", "llamaparse-v2"):
        web.replies += [reply(200, {"id": "pjb-1"}), reply(200, LLAMA_OK)]
        assert web.read(tool).text == "# 제목"
    old, default, v2 = (_llama_config(r) for r in web.requests if r.method == "POST")
    assert old == default == page_api.LLAMA_CONFIG
    prompt = page_api.LLAMA_PROMPT_PATH.read_text(encoding="utf-8")
    assert v2 == default | {"agentic_options": {"custom_prompt": prompt}} and prompt.startswith("Transcribe only")


def test_llamaparse_strict_sends_the_same_prompt_as_luna(web):
    from ingest.page_reader import prompt_text
    web.replies = [reply(200, {"id": "pjb-1"}), reply(200, LLAMA_OK)]
    assert web.read("llamaparse-strict").text == "# 제목"
    assert _llama_config(web.requests[0]) == page_api.LLAMA_CONFIG | {"agentic_options": {"custom_prompt": prompt_text("read_page_v2")}}


def test_changed_llamaparse_prompt_sends_nothing(web, monkeypatch, tmp_path):
    changed = tmp_path / "prompt.txt"
    changed.write_text("바뀐 요청문", encoding="utf-8")
    monkeypatch.setattr(page_api, "LLAMA_PROMPT_PATH", changed)
    with pytest.raises(SystemExit, match="해시"):
        web.read("llamaparse-v2")
    assert web.requests == []


# ── Gemini ──
@pytest.mark.parametrize("tool, prompt", [("gemini-hydrogen", "read_page_v1"), ("gemini-hydrogen-strict", "read_page_v2")])
def test_gemini_request_and_result(web, tool, prompt):  # 둘은 요청문만 다르다
    from ingest.page_reader import prompt_text
    web.replies = [reply(200, GEMINI_OK)]
    page = web.read(tool)
    [r] = web.requests
    assert (r.method, str(r.url)) == (
        "POST", "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent")
    assert r.headers["x-goog-api-key"] == FAKE and "Authorization" not in r.headers and FAKE not in str(r.url)
    assert json.loads(r.content) == {
        "systemInstruction": {"parts": [{"text": prompt_text(prompt)}]},
        "contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": "image/png", "data": base64.b64encode(PNG).decode()}}]}],
        "generationConfig": {"thinkingConfig": {"thinkingLevel": "low"}, "mediaResolution": "MEDIA_RESOLUTION_HIGH",
                             "maxOutputTokens": 12000}}
    assert (page.text, page.cost_usd) == ("제목\n5분", 0)  # 생각은 글에 넣지 않는다
    assert page.detail == {"model": "gemini-4-hydrogen", "finish": "STOP", "input_tokens": 1900, "output_tokens": 300, "thinking_tokens": 40}


@pytest.mark.parametrize("body, finish", [
    ({"candidates": [{"content": {"parts": [{"text": "반쪽 글"}]}, "finishReason": "MAX_TOKENS"}]}, "MAX_TOKENS"),
    ({"candidates": [{"finishReason": "RECITATION"}]}, "RECITATION"),
    ({"promptFeedback": {"blockReason": "SAFETY"}}, "SAFETY")])
def test_gemini_page_cut_short_is_empty(web, body, finish):
    web.replies = [reply(200, body)]
    page = web.read("gemini-hydrogen")
    assert page.text == "" and page.detail["finish"] == finish and len(web.requests) == 1


def test_gemini_unknown_shape(web):
    web.replies = [reply(200, {"other": "비밀 본문"})]
    with pytest.raises(PageApiError) as e:
        web.read("gemini-hydrogen")
    assert e.value.fields == ["other"] and "비밀" not in str(e.value)


def _limit(quota, delay="37s"):
    return reply(429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "비밀 본문", "details": [
        {"@type": "type.googleapis.com/google.rpc.QuotaFailure", "violations": [{"quotaId": quota}]},
        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": delay}]}})


def test_gemini_minute_limit_waits_as_told(web):
    web.replies = [_limit("GenerateRequestsPerMinutePerProjectPerModel-FreeTier"), reply(200, GEMINI_OK)]
    assert web.read("gemini-hydrogen").text and web.sleeps == [37]


def test_gemini_day_limit_is_not_retried(web):
    web.replies = [_limit("GenerateRequestsPerDayPerProjectPerModel-FreeTier")]
    with pytest.raises(PageApiError) as e:
        web.read("gemini-hydrogen")
    assert e.value.kind == page_api.DAY_LIMIT and web.sleeps == [] and "비밀" not in str(e.value)


def test_llamaparse_without_credits(web):
    web.replies = [reply(200, {"id": "pjb-1"}), reply(200, {"job": {"status": "COMPLETED", "usage": None}, "markdown_full": "글"})]
    assert web.read("llamaparse").detail == {"tier": None, "credits": None}


# ── 오류 ──
@pytest.mark.parametrize("tool, replies", [
    ("azure-layout", [accepted(), reply(200, {"status": "failed", "error": {"message": "비밀 본문"}})]),
    ("llamaparse", [reply(200, {"id": "pjb-1"}), reply(200, {"job": {"status": "FAILED", "error_message": "비밀 본문"}})]),
    ("llamaparse", [reply(200, {"id": "pjb-1"}), reply(200, {"job": {"status": "CANCELLED"}})]),
])
def test_failed_job_is_an_error(web, tool, replies):
    web.replies = replies
    with pytest.raises(PageApiError) as e:
        web.read(tool)
    assert tool in str(e.value) and "비밀" not in str(e.value) and web.replies == []


def test_retry_after_is_used_for_429(web):
    web.replies = [reply(429, {}, Retry_After="3"), reply(200, UPSTAGE_OK)]
    assert web.read("upstage-parse").text == "# 제목"
    assert web.sleeps == [3] and len(web.requests) == 2


def test_retries_three_times_then_stops(web):
    web.replies = [reply(503, {}), httpx.ConnectError(f"{FAKE} 비밀 본문"), reply(500, {}), reply(502, {"m": "비밀 본문"})]
    with pytest.raises(PageApiError) as e:
        web.read("upstage-parse")
    assert web.sleeps == [2, 5, 13] and web.replies == []
    assert "502" in str(e.value) and FAKE not in str(e.value) and "비밀" not in str(e.value)


def test_poll_is_retried_too(web):
    web.replies = [accepted(), reply(503, {}), reply(200, AZURE_OK)]
    assert web.read("azure-layout").text == "# 제목"
    assert [r.method for r in web.requests] == ["POST", "GET", "GET"]  # 다시 올리지 않고 다시 묻기만 한다


@pytest.mark.parametrize("header, expected", [("600", 60), ("Wed, 21 Oct 2026 07:28:00 GMT", 2), ("-5", 2), ("nan", 2)])
def test_one_sleep_is_never_long_or_broken(web, header, expected):
    web.replies = [reply(429, {}, Retry_After=header), reply(200, UPSTAGE_OK)]
    web.read("upstage-parse")
    assert web.sleeps == [expected]


@pytest.mark.parametrize("status", [401, 402, 403])
def test_auth_and_payment_errors_stop_at_once(web, status):
    web.replies = [reply(status, {"error": f"{FAKE} 비밀 본문"})]
    with pytest.raises(SystemExit) as e:
        web.read("upstage-parse")
    assert len(web.requests) == 1 and web.sleeps == []
    assert "upstage-parse" in str(e.value) and str(status) in str(e.value)
    assert FAKE not in str(e.value) and "비밀" not in str(e.value)


def test_bad_request_is_not_retried(web):
    web.replies = [reply(400, {"error": "비밀 본문"})]
    with pytest.raises(PageApiError, match="400") as e:
        web.read("llamaparse")
    assert len(web.requests) == 1 and "비밀" not in str(e.value)


def test_page_stops_after_180_seconds(web):
    web.replies = [accepted()] + [reply(200, {"status": "running"}, Retry_After="50") for _ in range(10)]
    with pytest.raises(PageApiError):
        web.read("azure-layout")
    assert web.now <= 180


def test_unknown_shape_names_fields_only(web):
    web.replies = [reply(200, {"model": "m", "content": {"html": "비밀 본문"}})]
    with pytest.raises(PageApiError) as e:
        web.read("upstage-parse")
    assert "비밀" not in str(e.value) and e.value.fields == ["content", "content.html", "model"]


def test_body_that_is_not_json(web):
    web.replies = [httpx.Response(200, text="비밀 본문")]
    with pytest.raises(PageApiError) as e:
        web.read("upstage-parse")
    assert "비밀" not in str(e.value)


# ── 키를 보내는 곳 ──
@pytest.mark.parametrize("location", [
    "https://evil.example.com/result", "http://fake-name.cognitiveservices.azure.com/result",
    "https://cognitiveservices.azure.com.example.com/result", "https://evilcognitiveservices.azure.com/result", "", "/result"])
def test_key_is_not_sent_to_other_hosts(web, location):
    web.replies = [accepted(location)]
    with pytest.raises(SystemExit) as e:
        web.read("azure-layout")
    assert len(web.requests) == 1 and "example.com" not in str(e.value)
    with pytest.raises(SystemExit):
        web.read("azure-layout", {**ENV, "AZURE_DOCINTEL_ENDPOINT": location or "글"})
    assert len(web.requests) == 1


def test_both_azure_hosts_are_allowed(web):
    web.replies = [accepted("https://koreacentral.api.cognitive.microsoft.com/result"), reply(200, AZURE_OK)]
    assert web.read("azure-layout").text == "# 제목"


def test_redirect_is_not_followed(web):
    web.replies = [reply(307, {}, Location="https://evil.example.com/")]
    with pytest.raises(PageApiError, match="307"):
        web.read("upstage-parse")
    assert len(web.requests) == 1


@pytest.mark.parametrize("tool, name", [("upstage-parse", "UPSTAGE_API_KEY"), ("azure-layout", "AZURE_DOCINTEL_ENDPOINT"),
                                        ("azure-layout", "AZURE_DOCINTEL_KEY"), ("llamaparse", "LLAMA_CLOUD_API_KEY"),
                                        ("llamaparse-v2", "LLAMA_CLOUD_API_KEY"), ("llamaparse-strict", "LLAMA_CLOUD_API_KEY"), ("gemini-hydrogen", "GEMINI_API_KEY"),
                                        ("gemini-hydrogen-strict", "GEMINI_API_KEY")])
def test_missing_key_sends_nothing(web, tool, name):
    with pytest.raises(SystemExit, match=name) as e:
        web.read(tool, {**ENV, name: ""})
    assert web.requests == [] and FAKE not in str(e.value)


def test_tools_are_fixed():
    assert API_TOOLS == ("upstage-parse", "azure-layout", "llamaparse", "gemini-hydrogen", "llamaparse-default", "llamaparse-v2",
                         "llamaparse-strict", "gemini-hydrogen-strict")
    assert set(page_api.KEYS) == set(API_TOOLS)


WHERE = {"upstage-parse": ("api.upstage.ai", "Authorization"), "azure-layout": ("fake-name.cognitiveservices.azure.com", "Ocp-Apim-Subscription-Key"),
         "gemini": ("generativelanguage.googleapis.com", "x-goog-api-key"), "llamaparse": ("api.cloud.llamaindex.ai", "Authorization")}


@pytest.mark.parametrize("tool", API_TOOLS)
def test_each_key_goes_only_to_its_own_service(web, tool):
    host, header = WHERE.get(tool) or WHERE[tool.split("-")[0]]
    keys = {name: HOST if name.endswith("ENDPOINT") else f"key-{name}" for name in ENV}
    web.replies = [reply(400, {})]
    with pytest.raises(PageApiError):
        web.read(tool, keys)
    [r] = web.requests
    sent = [h for h in ("Authorization", "Ocp-Apim-Subscription-Key", "x-goog-api-key") if h in r.headers]
    assert r.url.host == host and sent == [header] and r.headers[header].removeprefix("Bearer ") == keys[page_api.KEYS[tool][-1]]


def test_tool_without_its_own_place_sends_nothing(web, monkeypatch):  # 새 이름이 다른 도구의 머리글이나 함수로 넘어가지 않는다
    monkeypatch.setitem(page_api.KEYS, "gemini-new", ("GEMINI_API_KEY",))
    with pytest.raises(SystemExit, match="gemini-new"):
        web.read("gemini-new")
    assert web.requests == []
