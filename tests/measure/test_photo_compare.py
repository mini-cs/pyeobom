"""사진 읽는 도구 비교. 네트워크 없이 가짜 응답으로만 본다. 그림 · 글 · 키는 모두 지어낸 것이다."""
import base64
import hashlib
import json
from types import SimpleNamespace

import httpx
import openai
import pytest

from app.photo.read import PROMPTS
from measure import photo_api, photo_compare
from measure.page_api import DAY_LIMIT, PageApiError
from measure.photo_compare import group_lines, judge, pick_display, pick_label

FAKE = "fake-key-for-test"
CLOVA = "https://fake-name.apigw.ntruss.com/custom/v1/1/fake/general"
ENV = {"UPSTAGE_API_KEY": FAKE, "CLOVA_OCR_URL": CLOVA, "CLOVA_OCR_SECRET": FAKE, "GEMINI_API_KEY": FAKE, "OPENAI_API_KEY": FAKE}
JPEG = b"\xff\xd8\xff fake"
SMALL = b"\xff\xd8\xff small"  # 1024로 줄인 사진 자리


def box(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def line(*texts, y=0, h=10):
    return [[t, box(i * 100, y, 90, h)] for i, t in enumerate(texts)]


CODE = {"id": "p1", "set": "display", "brand": "삼성", "kind": "code", "answers": ["OC"], "how": "front"}
SENTENCE = {"id": "p2", "set": "display", "brand": "LG", "kind": "sentence", "answers": ["가짜 문장, 이에요."], "how": "tilt"}
LABEL = {"id": "l1", "set": "label", "brand": "LG전자", "model_id": "washer-lg-fx25", "serial": "0000TEST0001",
         "answers": ["FX25WNA.AKOR"], "how": "dark"}
OTHER = LABEL | {"id": "l2", "model_id": None, "answers": ["AB12TEST"]}


# ── 세는 법 ──
@pytest.mark.parametrize("item,kind,texts,want", [
    (CODE, "code", ["0C"], "맞음"), (CODE, "code", ["5C"], "틀림"), (CODE, "sentence", ["가짜"], "틀림"),
    (CODE, "unreadable", [], "못 읽음"),
    (SENTENCE, "sentence", ["가짜문장 이에요 그리고 더"], "맞음"), (SENTENCE, "sentence", ["가짜 문장"], "틀림"),
    (SENTENCE, "code", ["OE"], "틀림"), (SENTENCE, "unreadable", [], "못 읽음"),
    (LABEL, "names", ["다른 글", "fx25wna/KR"], "맞음"), (LABEL, "names", ["FX25WNB"], "틀림"),
    (LABEL, "names", ["220V", "세탁기"], "못 읽음"), (LABEL, "unreadable", [], "못 읽음")])
def test_judge(item, kind, texts, want):
    assert judge(item, kind, texts)["result"] == want


def test_wrong_link_and_serial():
    assert judge(LABEL, "names", ["FX25WNA"])["wrong_link"] is False
    assert judge(LABEL, "names", ["WW90T3000KW"])["wrong_link"] is True
    assert judge(OTHER, "names", ["FX25WNA"])["wrong_link"] is True  # 지원하지 않는 모델은 이어지기만 해도 잘못
    assert judge(OTHER, "names", ["AB12TEST"])["wrong_link"] is False
    assert judge(LABEL, "names", ["FX25WNA", "S/N 0000 test 0001"])["serial"] is True
    assert judge(LABEL, "names", ["FX25WNA"])["serial"] is False


# ── 글자 읽기 전용 도구의 규칙 ──
def test_pick_display():
    assert pick_display([line("표시창 0C", "88"), line("OC", y=50)], "삼성") == ("code", ["OC"])  # 같은 코드는 하나로 본다
    assert pick_display([line("5C", "OC")], "삼성") == ("unreadable", [])
    assert pick_display([line("작은", "글"), line("큰", "글 12", y=50, h=30), line("BIG", y=90, h=99)], "LG") == ("sentence", ["큰 글 12"])
    assert pick_display([line("ABC", "123")], "LG") == ("unreadable", [])
    assert pick_display([], "LG") == ("unreadable", [])


def test_pick_label():
    assert pick_label([line("제조번호", "0000TEST0001"), line("모델명", "FX25WNA.AKOR", "가짜")]) == ("names", ["FX25WNA.AKOR", "가짜"])
    assert pick_label([line("모델명:FX25WNA")]) == ("names", ["FX25WNA"])
    assert pick_label([line("LG 모델 FX25WNA")]) == ("names", ["FX25WNA"])
    assert pick_label([line("FX25WNA"), line("모델명", y=50)]) == ("unreadable", [])


def test_group_lines_by_position():
    boxes = [["둘", box(100, 3, 90, 10)], ["아래", box(0, 50, 90, 10)], ["하나", box(0, 0, 90, 10)]]
    assert [[t for t, _ in ln] for ln in group_lines(boxes)] == [["하나", "둘"], ["아래"]]


def test_group_lines_undoes_tilt():
    def tilt(b):  # 100만큼 오른쪽으로 가면 20만큼 내려간다
        return [[x, y + x * 0.2] for x, y in b]
    boxes = [["왼쪽", tilt(box(0, 0, 90, 10))], ["오른쪽", tilt(box(400, 0, 90, 10))], ["아래", tilt(box(0, 40, 90, 10))]]
    assert [[t for t, _ in ln] for ln in group_lines(boxes)] == [["왼쪽", "오른쪽"], ["아래"]]


# ── 키가 필요한 도구 ──
@pytest.fixture
def web():
    state = SimpleNamespace(requests=[], replies=[], sleeps=[])

    def handle(request):
        request.read()
        state.requests.append(request)
        reply = state.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def read(tool, what="display", env=ENV):
        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            return photo_api.read(tool, what, JPEG, env=env, client=client, sleep=state.sleeps.append)
    state.read = read
    return state


CLOVA_OK = {"version": "V2", "images": [{"inferResult": "SUCCESS", "fields": [
    {"inferText": "모델명", "lineBreak": False, "boundingPoly": {"vertices": [{"x": x, "y": y} for x, y in box(0, 0, 9, 5)]}},
    {"inferText": "AB123", "lineBreak": True, "boundingPoly": {"vertices": [{"x": x, "y": y} for x, y in box(10, 0, 9, 5)]}},
    {"inferText": "끝", "lineBreak": True, "boundingPoly": {"vertices": [{"x": x, "y": y} for x, y in box(0, 9, 9, 5)]}}]}]}
UPSTAGE_OK = {"modelVersion": "ocr-000000", "numBilledPages": 1, "pages": [{"words": [
    {"text": "가짜", "boundingBox": {"vertices": [{"x": x, "y": y} for x, y in box(0, 0, 9, 5)]}}]}]}


def test_clova_request_and_lines(web):
    web.replies = [httpx.Response(200, json=CLOVA_OK)]
    row = web.read("clova")
    sent = web.requests[0]
    body = json.loads(sent.content)
    assert str(sent.url) == CLOVA and sent.headers["X-OCR-SECRET"] == FAKE
    assert body["version"] == "V2" and body["lang"] == "ko" and body["images"][0]["format"] == "jpg"
    assert base64.b64decode(body["images"][0]["data"]) == JPEG
    assert [[t for t, _ in ln] for ln in row["lines"]] == [["모델명", "AB123"], ["끝"]] and row["cost_usd"] == 0 and row["ms"] >= 0


@pytest.mark.parametrize("url", ["http://a.apigw.ntruss.com/x", "https://a.example.com/x", "https://ntruss.com.example.com/x",
                                 "https://user@example.com/.ntruss.com", ""])
def test_clova_key_goes_only_to_allowed_host(web, url):
    with pytest.raises(SystemExit) as e:
        web.read("clova", env=ENV | {"CLOVA_OCR_URL": url})
    assert web.requests == [] and FAKE not in str(e.value) and (not url or url not in str(e.value))


def test_upstage_request_and_boxes(web):
    web.replies = [httpx.Response(200, json=UPSTAGE_OK)]
    row = web.read("upstage-ocr")
    sent = web.requests[0]
    assert str(sent.url) == "https://api.upstage.ai/v1/document-digitization" and sent.headers["Authorization"] == f"Bearer {FAKE}"
    assert b'name="model"\r\n\r\nocr\r\n' in sent.content and JPEG in sent.content
    assert row["boxes"] == [["가짜", box(0, 0, 9, 5)]] and row["cost_usd"] == pytest.approx(0.00165) and row["detail"] == {"model": "ocr-000000"}


def test_gemini_request_uses_same_prompt_and_shape(web):
    web.replies = [httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": {"parts": [
        {"text": "생각", "thought": True}, {"text": '{"kind": "code", "text": "5C"}'}]}}], "modelVersion": "gemini-4-hydrogen"})]
    row = web.read("gemini-hydrogen")
    body = json.loads(web.requests[0].content)
    config = body["generationConfig"]
    assert body["systemInstruction"]["parts"][0]["text"] == photo_api.prompt_text("display")
    assert config["maxOutputTokens"] == 1000 and config["responseMimeType"] == "application/json"
    assert config["thinkingConfig"] == {"thinkingLevel": "low"} and config["mediaResolution"] == "MEDIA_RESOLUTION_HIGH"
    assert config["responseSchema"]["required"] == ["kind", "text"] and "additionalProperties" not in config["responseSchema"]
    assert (row["kind"], row["texts"], row["reason"]) == ("code", ["5C"], "ok")


def test_gemini_label_prompt_stays_v1(web, monkeypatch):  # 운영의 라벨 요청문이 바뀌어도 앞의 도구들과 같은 글로 읽는다
    monkeypatch.setitem(PROMPTS, "label", ("photo_label_v2.txt", "0" * 64))
    web.replies = [httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": '{"model_names": ["AB12TEST"]}'}]}}]})]
    assert web.read("gemini-hydrogen", "label")["texts"] == ["AB12TEST"]
    sent = json.loads(web.requests[0].content)["systemInstruction"]["parts"][0]["text"]
    assert hashlib.sha256(sent.encode()).hexdigest() == "8177816297a37a7e4361cdb549458e3a5e457871efc9a75b396116d15f1f49fb"
    monkeypatch.setattr(photo_api, "GEMINI_LABEL_SHA256", "0" * 64)
    with pytest.raises(SystemExit, match="해시"):
        web.read("gemini-hydrogen", "label")
    assert len(web.requests) == 1


def test_retries_then_gives_up(web):
    web.replies = [httpx.Response(429, headers={"Retry-After": "7"}), httpx.ConnectError("x"), httpx.Response(503), httpx.Response(500)]
    with pytest.raises(PageApiError) as e:
        web.read("upstage-ocr")
    assert web.sleeps == [7, 5, 13] and len(web.requests) == 4 and str(e.value) == "upstage-ocr: HTTP 500"


def test_clova_rate_limit_is_retried(web):  # CLOVA는 호출 빈도 제한을 400과 코드 0025로 알린다(공식 문서)
    web.replies = [httpx.Response(400, json={"code": "0025", "message": "x"}), httpx.Response(200, json=CLOVA_OK)]
    assert web.read("clova")["lines"] and web.sleeps == [2]


def test_timeout_is_final(web):
    web.replies = [httpx.ReadTimeout("x")]
    assert web.read("upstage-ocr") == {"timeout": True} and web.sleeps == []


@pytest.mark.parametrize("status", [401, 402, 403])
def test_auth_error_stops_without_leaking(web, status):
    web.replies = [httpx.Response(status, json={"message": f"비밀 {FAKE}"})]
    with pytest.raises(SystemExit) as e:
        web.read("clova")
    assert FAKE not in str(e.value) and "비밀" not in str(e.value) and str(status) in str(e.value)


def test_unknown_shape_stops_with_field_names_only(web):  # 코드 잘못일 수 있어 읽은 것으로도 오류로도 치지 않고 멈춘다
    web.replies = [httpx.Response(200, json={"pages": [{"secret": "비밀"}]})]
    with pytest.raises(SystemExit) as e:
        web.read("upstage-ocr")
    assert "비밀" not in str(e.value) and "pages" in str(e.value)


def test_missing_key_names_only(web):
    with pytest.raises(SystemExit) as e:
        web.read("clova", env={})
    assert "CLOVA_OCR_URL" in str(e.value) and web.requests == []


class FakeOpenAI:
    def __init__(self, *replies):
        self.replies, self.calls, self.responses = list(replies), [], self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(output_text=reply, model="answered", usage=SimpleNamespace(input_tokens=1000, output_tokens=100))


def status_error(cls, status, **body):
    return cls("비밀", response=httpx.Response(status, request=httpx.Request("POST", "https://example.com")), body=body or None)


@pytest.mark.parametrize("tool,model,effort,cost", [("luna-none", "gpt-6-luna", "none", 0.00015), ("luna-low", "gpt-6-luna", "low", 0.00015),
                                                    ("terra-low", "gpt-6.1-terra", "low", 0.0015),
                                                    ("terra-low-1024", "gpt-6.1-terra", "low", 0.0015)])
def test_openai_tools_use_service_code(tool, model, effort, cost):
    client = FakeOpenAI('{"kind": "code", "text": "5C"}')
    row = photo_api.read(tool, "display", JPEG, env=ENV, client=client, sleep=lambda s: None)
    call = client.calls[0]
    assert (call["model"], call["reasoning"], call["max_output_tokens"], call["store"]) == (model, {"effort": effort}, 1000, False)
    assert (row["kind"], row["texts"], row["detail"]) == ("code", ["5C"], {"model": "answered"}) and row["cost_usd"] == pytest.approx(cost)


def test_openai_errors():
    sleeps = []

    def read(*replies):
        return photo_api.read("luna-none", "display", JPEG, env=ENV, client=FakeOpenAI(*replies), sleep=sleeps.append)
    limited = status_error(openai.RateLimitError, 429)
    assert read(limited, '{"kind": "code", "text": "5C"}')["texts"] == ["5C"] and sleeps == [2]
    assert read(TimeoutError()) == {"timeout": True}
    with pytest.raises(PageApiError):
        read(status_error(openai.BadRequestError, 400))
    for stop in (status_error(openai.AuthenticationError, 401), status_error(openai.RateLimitError, 429, code="insufficient_quota")):
        with pytest.raises(SystemExit) as e:
            read(stop)
        assert "비밀" not in str(e.value)


# ── 읽기: 한 번만, 이어 읽기, 장부 ──
@pytest.fixture
def lab(tmp_path, monkeypatch):
    """사진 여덟 장과 장부가 있는 가짜 폴더. reader가 도구 대신 답한다."""
    items = [CODE | {"id": f"p{n}", "sha256": hashlib.sha256(JPEG).hexdigest()} for n in range(8)]
    practice = json.dumps(items).encode()
    (tmp_path / "practice").mkdir()
    (tmp_path / "practice" / "practice.json").write_bytes(practice)
    for item in items:
        (tmp_path / "practice" / f"{item['id']}.jpg").write_bytes(JPEG)
    small = json.dumps([{"id": i["id"], "sha256": hashlib.sha256(SMALL).hexdigest()} for i in items]).encode()
    (tmp_path / "practice-1024").mkdir()
    (tmp_path / "practice-1024" / "practice-1024.json").write_bytes(small)
    for item in items:
        (tmp_path / "practice-1024" / f"{item['id']}.jpg").write_bytes(SMALL)
    report = tmp_path / "photo.md"
    report.write_text("| 8 | a | 0.0131 | | 통과 |\n| 9 | b | 0.0262 | | 통과 |\n| 19 | c | 0.1650 | | 통과 |\n| 21 | d | 0.0750 | | 통과 |\n"
                      "| Upstage Document OCR 사진 비교 | | |\n| CLOVA OCR 사진 비교 | | |\n", encoding="utf-8")
    monkeypatch.setattr(photo_compare, "OUT", tmp_path)
    monkeypatch.setattr(photo_compare, "REPORT", report)
    monkeypatch.setattr(photo_compare, "PRACTICE_SHA256", hashlib.sha256(practice).hexdigest())
    monkeypatch.setattr(photo_compare, "SMALL_SHA256", hashlib.sha256(small).hexdigest())
    monkeypatch.setattr(photo_compare, "load_env", lambda: None)
    monkeypatch.setattr(photo_compare, "_client", lambda tool: SimpleNamespace(close=lambda: None))
    state = SimpleNamespace(calls=[], sent=set(), answers={}, tmp=tmp_path, report=report)
    good = {"kind": "code", "texts": ["OC"], "reason": "ok", "ms": 100, "cost_usd": 0.0001}

    def read(tool, what, jpeg, **kw):
        n = len(state.calls)
        state.calls.append(tool)
        state.sent.add(jpeg)
        answer = state.answers.get(n, good)
        if isinstance(answer, BaseException):
            raise answer
        return dict(answer)
    monkeypatch.setattr(photo_compare.photo_api, "read", read)
    return state


def test_smoke_counts_as_the_real_read(lab):
    photo_compare.main(["smoke", "--tool", "clova"])
    assert len(lab.calls) == 1
    photo_compare.main(["run", "--tool", "clova"])
    assert len(lab.calls) == 8
    photo_compare.main(["run", "--tool", "clova"])  # 다 읽었으면 부르지 않는다
    photo_compare.main(["smoke", "--tool", "clova"])
    assert len(lab.calls) == 8


def test_failed_photo_is_read_once_more_at_the_end(lab):
    lab.answers = {2: PageApiError("clova", "HTTP 500"), 5: PageApiError("clova", "HTTP 500"), 8: PageApiError("clova", "HTTP 500")}
    photo_compare.main(["run", "--tool", "clova"])
    assert len(lab.calls) == 10  # 여덟 장 + 실패한 두 장을 한 번 더
    photo_compare.main(["run", "--tool", "clova"])
    assert len(lab.calls) == 10
    s = photo_compare.summarize("clova", photo_compare.load_items())
    assert (s["errors"], s["display"]) == (1, {"맞음": 7, "틀림": 0, "못 읽음": 1})


def test_day_limit_stops_and_is_not_a_failure(lab):
    lab.answers = {3: PageApiError("gemini-hydrogen", DAY_LIMIT)}
    with pytest.raises(SystemExit):
        photo_compare.main(["run", "--tool", "gemini-hydrogen"])
    assert len(photo_compare.load_rows("gemini-hydrogen")) == 3


@pytest.mark.parametrize("tool,gone", [("luna-none", "| 9 |"), ("terra-low", "| 19 |"), ("terra-low-1024", "| 21 |"),
                                       ("clova", "| CLOVA"), ("upstage-ocr", "| Upstage")])
def test_no_ledger_line_no_call(lab, tool, gone):
    lab.report.write_text("".join(x for x in lab.report.read_text(encoding="utf-8").splitlines(True) if not x.startswith(gone)), encoding="utf-8")
    for command in (["smoke", "--tool", tool], ["run", "--tool", tool, "--estimate-usd", "0.01"]):
        with pytest.raises(SystemExit):
            photo_compare.main(command)
    assert lab.calls == []


@pytest.mark.parametrize("estimate", [[], ["--estimate-usd", "0"], ["--estimate-usd", "nan"], ["--estimate-usd", "0.2"]])
def test_openai_run_needs_estimate_within_ledger(lab, estimate):
    with pytest.raises(SystemExit):
        photo_compare.main(["run", "--tool", "terra-low", *estimate])
    assert lab.calls == []


@pytest.mark.parametrize("tool,cost", [("luna-low", 0.0011), ("terra-low", 0.005), ("terra-low-1024", 0.00215)])
def test_first_photo_over_limit_stops(lab, tool, cost):
    lab.answers = {0: {"kind": "code", "texts": ["OC"], "reason": "ok", "ms": 1, "cost_usd": cost}}
    with pytest.raises(SystemExit):
        photo_compare.main(["run", "--tool", tool, "--estimate-usd", "0.01"])
    assert len(lab.calls) == 1 and len(photo_compare.load_rows(tool)) == 1  # 읽은 것은 남긴다


@pytest.mark.parametrize("tool,photo", [("terra-low-1024", SMALL), ("terra-low", JPEG), ("luna-none", JPEG), ("clova", JPEG)])
def test_only_the_1024_tool_sends_small_photos(lab, tool, photo):
    photo_compare.main(["run", "--tool", tool, "--estimate-usd", "0.01"])
    assert lab.sent == {photo} and len(lab.calls) == 8
    assert photo_compare.summarize(tool, photo_compare.load_items())["display"] == {"맞음": 8, "틀림": 0, "못 읽음": 0}  # 정답은 같은 것을 쓴다


@pytest.mark.parametrize("name", ["p0.jpg", "practice-1024.json"])
def test_changed_small_photo_stops_only_the_1024_tool(lab, name):
    (lab.tmp / "practice-1024" / name).write_bytes(b"[]")
    with pytest.raises(SystemExit):
        photo_compare.main(["run", "--tool", "terra-low-1024", "--estimate-usd", "0.01"])
    assert lab.calls == []
    photo_compare.main(["run", "--tool", "terra-low", "--estimate-usd", "0.01"])
    assert len(lab.calls) == 8


def test_changed_answers_or_photo_stop_before_any_call(lab):
    (lab.tmp / "practice" / "p0.jpg").write_bytes(b"other")
    with pytest.raises(SystemExit):
        photo_compare.main(["run", "--tool", "clova"])
    (lab.tmp / "practice" / "practice.json").write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit):
        photo_compare.main(["run", "--tool", "clova"])
    assert lab.calls == []


# ── 표 ──
def test_unfinished_tool_is_named_only(lab, capsys):
    photo_compare.main(["run", "--tool", "clova"])
    photo_compare.main(["smoke", "--tool", "upstage-ocr"])
    capsys.readouterr()
    photo_compare.main(["score"])
    text = capsys.readouterr().out
    assert "| `clova` | 8 · 0 · 0 |" in text and "| `upstage-ocr` |" not in text and "upstage-ocr" in text


def test_too_many_errors_leaves_the_table(lab, capsys):
    lab.answers = {n: PageApiError("clova", "HTTP 500") for n in range(14)}  # 여덟 장 모두 실패, 두 번째에 여섯 장 실패
    photo_compare.main(["run", "--tool", "clova"])
    photo_compare.main(["score"])
    assert "| `clova` |" not in capsys.readouterr().out


def test_slow_and_timed_out_reads_are_unreadable(lab):
    lab.answers = {0: {"timeout": True}, 1: {"kind": "code", "texts": ["OC"], "reason": "ok", "ms": 15001, "cost_usd": 0}}
    photo_compare.main(["run", "--tool", "clova"])
    s = photo_compare.summarize("clova", photo_compare.load_items())
    assert s["display"] == {"맞음": 6, "틀림": 0, "못 읽음": 2} and s["errors"] == 0 and s["ms"] == 100


def test_wrong_list_hides_sentences(lab, capsys):
    lab.answers = {0: {"kind": "code", "texts": ["5C"], "reason": "ok", "ms": 1, "cost_usd": 0},
                   1: {"kind": "sentence", "texts": ["비밀 문장"], "reason": "ok", "ms": 1, "cost_usd": 0}}
    photo_compare.main(["run", "--tool", "clova"])
    photo_compare.main(["score"])
    text = capsys.readouterr().out
    assert "p0 5C" in text and "p1(문장)" in text and "비밀" not in text


def test_table_order():
    def tool(wrong, right, ms, cost):
        return {"display": {"맞음": right, "틀림": wrong, "못 읽음": 0}, "label": {"맞음": 0, "틀림": 0, "못 읽음": 0}, "ms": ms, "cost_usd": cost}
    rows = {"a": tool(1, 9, 1, 0), "b": tool(0, 5, 1, 0), "c": tool(0, 6, 9, 0), "d": tool(0, 6, 2, 1), "e": tool(0, 6, 2, 0)}
    assert sorted(rows, key=lambda t: photo_compare.order(rows[t])) == ["e", "d", "c", "b", "a"]
