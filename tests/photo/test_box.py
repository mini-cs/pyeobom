"""흐린 사진에서 표시창 자리를 찾는 호출. 가짜 client로만 본다(네트워크 없음)."""
import base64
import json
import logging
from types import SimpleNamespace

import httpx
import openai
import pytest

from app.photo.box import BoxRead, find_box
from app.photo.read import PROMPTS, prompt_sha256, prompt_text, read_photo

JPEG = b"\xff\xd8\xff fake"
ASK = {"api_key": "k", "model": "box-model", "effort": "none"}


class FakeClient:
    def __init__(self, text=None, error=None):
        self.calls, self._text, self._error, self.responses = [], text, error, self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return SimpleNamespace(output_text=self._text, usage=SimpleNamespace(input_tokens=900, output_tokens=30))


def reply(found, left=0, top=0, right=0, bottom=0):
    return json.dumps({"found": found, "left": left, "top": top, "right": right, "bottom": bottom})


def find(text):
    return find_box(JPEG, **ASK, client=FakeClient(text))


def test_prompt_is_the_measured_one():
    assert PROMPTS["box"] == ("photo_box_v1.txt", "8688c8e13401eb843f37df4c2dd797323b8e2edccde57d9759dda75010288994")
    assert prompt_sha256("box") == PROMPTS["box"][1]


def test_request_shape(monkeypatch):
    client, made = FakeClient(reply(True, 100, 200, 300, 400)), []
    monkeypatch.setattr(openai, "OpenAI", lambda **kw: made.append(kw) or client)
    assert find_box(JPEG, **ASK) == BoxRead((0.1, 0.2, 0.3, 0.4), "ok")
    assert made == [{"api_key": "k", "timeout": 5.0, "max_retries": 0}]
    [call] = client.calls
    assert call["model"] == "box-model" and call["reasoning"] == {"effort": "none"} and call["store"] is False
    assert call["max_output_tokens"] == 1000 and call["input"][0] == {"role": "system", "content": prompt_text("box")}
    [image] = call["input"][1]["content"]
    assert image == {"type": "input_image", "detail": "high", "image_url": "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()}
    schema = call["text"]["format"]["schema"]
    assert schema["required"] == ["found", "left", "top", "right", "bottom"] and schema["additionalProperties"] is False


def test_usage_is_kept():
    assert find(reply(False)).usage == {"input_tokens": 900, "output_tokens": 30, "reasoning_tokens": 0}


@pytest.mark.parametrize("text,reason", [
    (reply(False), "not_found"), (reply(False, 1, 2, 3, 4), "not_found"),
    (reply(True, 300, 200, 100, 400), "bad_box"), (reply(True, 100, 400, 300, 400), "bad_box"),
    (reply(True, -1, 0, 10, 10), "bad_box"), (reply(True, 0, 0, 1001, 10), "bad_box"),
    ("글", "not_json"), ("[]", "not_json"), ('{"found": true}', "not_json"), (reply("true", 1, 2, 3, 4), "not_json"),
    (reply(True, 1.5, 2, 3, 4), "not_json"), (reply(True, True, 2, 3, 4), "not_json"), (reply(True, None, 2, 3, 4), "not_json"), ("", "not_json")])
def test_no_box(text, reason):
    assert find(text) == BoxRead(None, reason)


def test_whole_photo_is_a_box():
    assert find(reply(True, 0, 0, 1000, 1000)).box == (0, 0, 1, 1)


@pytest.mark.parametrize("error,reason", [
    (openai.APITimeoutError(httpx.Request("POST", "https://example.com")), "timeout"), (TimeoutError("비밀"), "timeout"), (RuntimeError("비밀"), "api_error")])
def test_failure_leaves_only_the_kind(caplog, error, reason):
    with caplog.at_level(logging.DEBUG):
        assert find_box(JPEG, **ASK, client=FakeClient(error=error)) == BoxRead(None, reason)
    assert "비밀" not in caplog.text


def test_box_is_not_a_kind_to_read():
    with pytest.raises(ValueError):
        read_photo("box", JPEG, SimpleNamespace(photo_model="m"), client=FakeClient("{}"))
