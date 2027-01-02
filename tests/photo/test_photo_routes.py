"""사진 주소 POST /api/ask/photo(v4.2 Task 3). 읽기 함수는 언제나 가짜라 AI를 부르지 않는다."""
import asyncio
import io
import logging
from contextlib import contextmanager
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app.photo.routes as routes
from app.core.config import Settings
from app.core.observability import Tracer
from app.photo.read import PhotoRead
from app.web import create_app

OFF = Settings(openai_api_key="", database_url="", openai_embed_model="m", openai_chat_model="m", embed_dim=3)
ON = replace(OFF, photo_model="gpt-6.1-terra", photo_kinds=("label", "display"))
WASHER, SAMSUNG, AIRCON = "washer-lg-fx25", "washer-samsung-ww90t", "aircon-lg-sq06fa1wds"
MAX_BYTES = 2 * 1024 * 1024


def image(width=1024, height=768, form="JPEG"):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, form)
    return buffer.getvalue()


JPEG = image()


class Reader:
    """가짜 읽기 함수. 불린 것을 적어 두고 정한 답을 낸다."""
    def __init__(self):
        self.calls, self.result = [], PhotoRead("unreadable", [], "unreadable")

    def __call__(self, what, jpeg, settings):
        self.calls.append((what, jpeg))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def reader(monkeypatch):
    fake = Reader()
    monkeypatch.setattr(routes, "read_photo", fake)
    return fake


@pytest.fixture
def client_for(reader, monkeypatch):
    def make(settings):
        monkeypatch.setattr(routes, "get_settings", lambda: settings)
        return TestClient(create_app(), raise_server_exceptions=False)
    return make


@pytest.fixture
def client_on(client_for):
    return client_for(ON)


@pytest.fixture
def spans(monkeypatch):
    seen = []

    class Client:
        @contextmanager
        def start_as_current_observation(self, **kwargs):
            seen.append(kwargs)
            yield type("Obs", (), {"update": lambda self, **kw: seen.append(kw)})()

    monkeypatch.setattr(routes, "get_tracer", lambda: Tracer(Client()))
    return seen


def post(client, kind, model=None, body=JPEG):
    params = {"kind": kind} | ({"model_id": model} if model else {})
    return client.post("/api/ask/photo", params=params, content=body, headers={"Content-Type": "image/jpeg"})


def error(res):
    return res.status_code, res.json()["error_code"], res.json()["message"]


OFF_ERROR = (404, "PHOTO_OFF", "사진으로 찾기는 지금 쓸 수 없어요")
INVALID = (400, "PHOTO_INVALID", "이 사진은 열 수 없어요. 다른 사진을 골라 주세요")


@pytest.mark.parametrize("settings", [OFF, replace(ON, photo_model=""), replace(ON, photo_kinds=())])
def test_off_by_default(client_for, reader, settings):
    client = client_for(settings)
    assert error(post(client, "label")) == error(post(client, "display", WASHER)) == OFF_ERROR
    assert reader.calls == []


def test_kind_not_enabled(client_for, reader):
    client = client_for(replace(ON, photo_kinds=("label",)))
    assert error(post(client, "display", WASHER)) == error(post(client, "other")) == error(post(client, "")) == OFF_ERROR
    assert post(client, "label").status_code == 200
    assert len(reader.calls) == 1


def test_label_stays_off_with_production_kinds(client_for, reader):  # 운영은 표시창만 켬(결정 (325))
    client = client_for(replace(ON, photo_kinds=("display",)))
    assert error(post(client, "label")) == error(post(client, "label", WASHER)) == OFF_ERROR
    assert reader.calls == []
    assert post(client, "display", WASHER).status_code == 200


def test_too_large_stops_reading_body(client_on, reader):
    pad = JPEG + bytes(MAX_BYTES - len(JPEG))
    assert post(client_on, "label", body=pad).status_code == 200  # 딱 2MB는 받는다
    reader.calls.clear()
    assert error(post(client_on, "label", body=pad + b"0")) == (413, "PHOTO_TOO_LARGE", "사진이 너무 커요. 다시 찍어 주세요")

    received, sent = [], []

    async def receive():  # 끝없이 오는 본문
        received.append(1)
        return {"type": "http.request", "body": bytes(1024 * 1024), "more_body": True}

    async def send(message):
        sent.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
             "path": "/api/ask/photo", "raw_path": b"/api/ask/photo", "query_string": b"kind=label", "headers": [],
             "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 80), "root_path": ""}
    asyncio.run(client_on.app(scope, receive, send))
    assert sent[0]["status"] == 413 and len(received) == 3  # 2MB를 넘은 조각에서 멈춘다
    assert reader.calls == []


@pytest.mark.parametrize("body", [image(form="PNG"), b"", b"\xff\xd8\xff", b"GIF89a"])
def test_not_jpeg(client_on, reader, body):
    assert error(post(client_on, "label", body=body)) == INVALID
    assert reader.calls == []


def test_oversized_pixels_rejected(client_on, reader):
    start = JPEG.index(b"\xff\xc0") + 5  # 높이 · 너비가 적힌 자리
    huge = JPEG[:start] + (6000).to_bytes(2, "big") * 2 + JPEG[start + 4:]
    for kind, model, side in (("display", WASHER, 1100), ("label", None, 2650)):  # 라벨만 크게 받는다
        for body in (huge, image(side + 1, 8), image(8, side + 1)):
            assert error(post(client_on, kind, model, body=body)) == INVALID
        assert reader.calls == []
        assert post(client_on, kind, model, body=image(side, 8)).status_code == 200
        reader.calls.clear()


def test_display_only_for_washers(client_on, reader):
    assert error(post(client_on, "display", AIRCON)) == INVALID
    assert reader.calls == []


@pytest.mark.parametrize("model", [None, "없는-모델"])
def test_unknown_model(client_on, reader, model):
    res = post(client_on, "display", model)
    assert (res.status_code, res.json()["error_code"]) == (400, "INVALID_MODEL")
    assert reader.calls == []


@pytest.mark.parametrize("names,status,model_id,text", [
    (["WW90T3000KW/KR"], "matched", SAMSUNG, "WW90T3000KW"), (["RH16TEST"], "unsupported", None, "RH16TEST"),
    (["WW90T3000KW", "FX21WNC"], "choose", None, None), (["가전"], "unreadable", None, None), ([], "unreadable", None, None)])
def test_label_response(client_on, reader, names, status, model_id, text):
    reader.result = PhotoRead("names", names, "ok") if names else PhotoRead("unreadable", [], "unreadable")
    res = post(client_on, "label")
    assert res.status_code == 200
    assert res.json() == {"kind": "label", "status": status, "model_id": model_id, "text": text}
    assert reader.calls == [("label", JPEG)]


@pytest.mark.parametrize("read,model,status,text", [
    (("code", ["5C"]), SAMSUNG, "listed", "5C"), (("code", ["sc"]), SAMSUNG, "listed", "SC"),
    (("code", ["de1"]), WASHER, "listed", "DE1"), (("code", ["XY"]), WASHER, "unlisted", "XY"),
    (("sentence", ["가짜 문장을 확인하세요"]), WASHER, "sentence", "가짜 문장을 확인하세요"), (("unreadable", []), WASHER, "unreadable", None)])
def test_display_response(client_on, reader, read, model, status, text):
    reader.result = PhotoRead(*read, "ok")
    res = post(client_on, "display", model)
    assert res.status_code == 200
    assert res.json() == {"kind": "display", "status": status, "text": text}


def test_serial_never_leaves(client_on, reader):
    serial = "S/N 0123-가짜-4567"
    reader.result = PhotoRead("names", [serial, "FAKE-9999", "WW90T3000KW"], "ok")
    res = post(client_on, "label")
    assert res.json() == {"kind": "label", "status": "matched", "model_id": SAMSUNG, "text": "WW90T3000KW"}
    assert "0123" not in res.text and "FAKE" not in res.text


def test_nothing_is_logged(client_on, reader, caplog, spans):
    caplog.set_level(logging.DEBUG)
    usage = {"input_tokens": 1247, "output_tokens": 45, "reasoning_tokens": 26}
    for kind, read in (("label", PhotoRead("names", ["RH16TEST"], "ok", usage)), ("display", PhotoRead("code", ["XY"], "ok", usage))):
        reader.result = read
        assert post(client_on, kind, WASHER).status_code == 200
    # 설계 5-4: 추적에는 시간 · 토큰 · 코드가 정한 결과 종류만
    assert spans == [
        {"name": "photo", "as_type": "generation", "model": "gpt-6.1-terra", "metadata": {"photo_kind": "label"}},
        {"usage_details": usage, "metadata": {"photo_status": "unsupported", "photo_reason": "ok"}},
        {"name": "photo", "as_type": "generation", "model": "gpt-6.1-terra", "metadata": {"photo_kind": "display"}},
        {"usage_details": usage, "metadata": {"photo_status": "unlisted", "photo_reason": "ok"}}]
    assert "RH16TEST" not in caplog.text and "XY" not in caplog.text


def test_timeout_is_ai_timeout(client_on, reader, spans):
    reader.result = PhotoRead("unreadable", [], "timeout")
    res = post(client_on, "label")
    assert (res.status_code, res.json()["error_code"]) == (504, "AI_TIMEOUT")
    assert spans[-1] == {"metadata": {"photo_status": "unreadable", "photo_reason": "timeout"}}


@pytest.mark.parametrize("kind", ["label", "display"])
def test_api_error_is_not_blamed_on_photo(client_on, reader, spans, kind):
    reader.result = PhotoRead("unreadable", [], "api_error")
    assert error(post(client_on, kind, WASHER)) == (503, "SERVICE_UNAVAILABLE", "일시적인 문제가 생겼어요. 잠시 후 다시 시도해 주세요")
    assert spans[-1] == {"metadata": {"photo_status": "unreadable", "photo_reason": "api_error"}}


@pytest.mark.parametrize("reason", ["not_json", "unreadable"])
def test_bad_answer_is_unreadable(client_on, reader, reason):
    reader.result = PhotoRead("unreadable", [], reason)
    res = post(client_on, "label")
    assert (res.status_code, res.json()["status"]) == (200, "unreadable")


def test_photo_error_returns_json(client_on, reader, caplog):
    reader.result = RuntimeError("boom secret")
    res = post(client_on, "label")
    assert (res.status_code, res.json()["error_code"]) == (500, "SERVICE_UNAVAILABLE")
    assert "secret" not in res.text and "secret" not in caplog.text
