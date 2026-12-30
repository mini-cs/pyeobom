"""사진 한 장에서 글자를 읽는 호출. 가짜 client로만 본다(네트워크 없음). 그림과 글은 모두 지어낸 것이다."""
import base64
import json
import logging
from dataclasses import replace
from types import SimpleNamespace

import httpx
import openai
import pytest

import app.photo.read as read_mod
from app.core.config import Settings
from app.photo.read import PROMPTS, PhotoRead, prompt_sha256, prompt_text, read_photo

S = Settings(openai_api_key="k", database_url="", openai_embed_model="m", openai_chat_model="answer-model", embed_dim=3,
             photo_model="photo-model")
JPEG = b"\xff\xd8\xff fake"


class FakeClient:
    def __init__(self, text=None, error=None, usage=None):
        self.calls, self._text, self._error, self._usage = [], text, error, usage
        self.responses = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return SimpleNamespace(output_text=self._text, usage=self._usage)


def display(kind, text):
    return read_photo("display", JPEG, S, client=FakeClient(json.dumps({"kind": kind, "text": text}, ensure_ascii=False)))


def label(*names):
    return read_photo("label", JPEG, S, client=FakeClient(json.dumps({"model_names": list(names)}, ensure_ascii=False)))


@pytest.mark.parametrize("what", ["display", "label"])
def test_prompt_files_are_fixed(what):
    assert prompt_sha256(what) == PROMPTS[what][1]


def test_prompt_versions():  # 라벨은 크게(긴 변 2576) 보내기와 함께 연습에서 v2가 골라졌다(결정기록 053)
    assert {k: PROMPTS[k] for k in ("display", "label")} == {"display": ("photo_display_v1.txt", "f1dd3161b9e912758cb66c755afb131d4c4cab91291d3b22e5b9abee89d14b32"),
                       "label": ("photo_label_v2.txt", "ad679d1a962a1da910a98e909f3a525ab01ee7fc20410d649d277c84ef069c7a")}


@pytest.mark.parametrize("what,effort,detail", [("display", "none", "high"), ("label", "low", "original")])  # 라벨만 크게 보낸 그대로 읽힌다
def test_request_shape(monkeypatch, what, effort, detail):
    client, made = FakeClient("{}"), []
    monkeypatch.setattr(read_mod.openai, "OpenAI", lambda **kw: made.append(kw) or client)
    read_photo(what, JPEG, replace(S, photo_reasoning_effort=effort))
    assert made[0]["timeout"] == 15.0 and made[0]["max_retries"] == 0
    call = client.calls[0]
    assert call["store"] is False and call["model"] == "photo-model" and call["reasoning"] == {"effort": effort}
    assert call["max_output_tokens"] == 1000
    assert call["input"][0] == {"role": "system", "content": prompt_text(what)}
    image, = call["input"][1]["content"]
    assert image["type"] == "input_image" and image["detail"] == detail
    assert image["image_url"] == "data:image/jpeg;base64," + base64.b64encode(JPEG).decode()
    schema = call["text"]["format"]
    assert schema["type"] == "json_schema" and schema["strict"] is True and schema["schema"]["additionalProperties"] is False


def test_display_code_and_sentence():
    assert display("code", " 5 C ") == PhotoRead("code", ["5C"], "ok")
    assert display("sentence", " 가짜  문장이에요 ") == PhotoRead("sentence", ["가짜 문장이에요"], "ok")


@pytest.mark.parametrize("kind,text", [("unreadable", ""), ("unreadable", "5C"), ("code", ""), ("code", "12345"), ("sentence", " "),
                                       ("sentence", "가" * 41)])
def test_display_unreadable(kind, text):
    assert display(kind, text) == PhotoRead("unreadable", [], "unreadable")


def test_sentence_of_40_is_kept():
    assert display("sentence", "가" * 40).kind == "sentence"


def test_label_names():
    assert label(" FX25WNA.AKOR ", "") == PhotoRead("names", ["FX25WNA.AKOR"], "ok")
    assert label("A1", "A2", "A3", "A4").texts == ["A1", "A2", "A3"]  # 세 개까지
    assert label() == label(" ") == PhotoRead("unreadable", [], "unreadable")


@pytest.mark.parametrize("what,text", [
    ("display", "글자"), ("display", "[]"), ("display", '{"kind": "other", "text": "5C"}'), ("display", '{"kind": "code", "text": 5}'),
    ("display", '{"kind": "code"}'), ("label", '{"model_names": "FX25WNA"}'), ("label", '{"model_names": [1]}'), ("label", None)])
def test_not_json(what, text):
    assert read_photo(what, JPEG, S, client=FakeClient(text)) == PhotoRead("unreadable", [], "not_json")


@pytest.mark.parametrize("error", [TimeoutError(), openai.APITimeoutError(request=httpx.Request("POST", "https://example.com"))])
def test_timeout(error):
    assert read_photo("display", JPEG, S, client=FakeClient(error=error)) == PhotoRead("unreadable", [], "timeout")


def test_nothing_read_is_logged(caplog):
    caplog.set_level(logging.DEBUG)
    display("code", "ZZ9")
    label("ZZ99TEST")
    result = read_photo("display", JPEG, S, client=FakeClient(error=RuntimeError("비밀 ZZ9")))
    assert result == PhotoRead("unreadable", [], "api_error")
    assert "ZZ9" not in caplog.text and "비밀" not in caplog.text and "RuntimeError" in caplog.text


def test_usage_is_numbers_only():
    usage = SimpleNamespace(input_tokens=10, output_tokens=5, output_tokens_details=SimpleNamespace(reasoning_tokens=2))
    r = read_photo("label", JPEG, S, client=FakeClient('{"model_names": ["AB123"]}', usage=usage))
    assert r.usage == {"input_tokens": 10, "output_tokens": 5, "reasoning_tokens": 2}


def test_empty_model_means_off():  # PHOTO_MODEL이 비면 꺼진 것이라 부르지 않는다
    client = FakeClient("{}")
    with pytest.raises(ValueError):
        read_photo("display", JPEG, replace(S, photo_model=""), client=client)
    with pytest.raises(ValueError):
        read_photo("other", JPEG, S, client=client)
    assert client.calls == []
