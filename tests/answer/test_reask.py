import json
from dataclasses import replace
from types import SimpleNamespace

import httpx
import openai
import pytest

import app.answer.reask as reask_mod
from app.answer.reask import (PROMPT_SHA256, ReaskResult, build_reask_messages, find_terms, pick_chunks, prompt_sha256, squash,
                              valid_term, verify_terms)
from app.core.config import Settings
from app.retrieval.search import Chunk

S = Settings(openai_api_key="k", database_url="", openai_embed_model="m", openai_chat_model="answer-model", embed_dim=3)
Q = "가짜 질문이에요"


def ch(id, content):
    return Chunk(id, "manual-a", "manual", "가짜 설명서", "https://example.com/a.pdf", id, content, 0.1)


CHUNKS = [ch(1, "절전 냉방 버튼을 누릅니다."), ch(2, "통풍로 청소, 무급유 운전, 에코 코스 AB12")]


class FakeClient:
    def __init__(self, text=None, error=None, usage=None):
        self.calls, self._text, self._error, self._usage = [], text, error, usage
        self.responses = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error:
            raise self._error
        return SimpleNamespace(output_text=self._text, usage=self._usage)


def out(*terms):
    return json.dumps({"terms": [{"term": t, "chunk_id": 1} for t in terms]}, ensure_ascii=False)


def find(text, chunks=CHUNKS, question=Q, **kw):
    return find_terms(question, chunks, "m", S, client=FakeClient(text, **kw))


def test_prompt_file_sha_is_fixed():
    assert prompt_sha256() == PROMPT_SHA256 == "26e0deb56c0ede1f77a42a0709eb24fd98b4502ed79157efe42ba77bb6ab03c5"


@pytest.mark.parametrize("effort", ["none", "low"])
def test_find_terms_sends_fixed_call(monkeypatch, effort):
    client, made = FakeClient(out("절전 냉방")), []
    monkeypatch.setattr(reask_mod.openai, "OpenAI", lambda **kw: made.append(kw) or client)
    find_terms(Q, CHUNKS, "gpt-6-luna", replace(S, reask_reasoning_effort=effort))
    assert made[0]["timeout"] == 8.0 and made[0]["max_retries"] == 0
    call = client.calls[0]
    assert call["model"] == "gpt-6-luna" and call["reasoning"] == {"effort": effort} and call["max_output_tokens"] == 1000
    assert call["store"] is False  # 개인정보 처리방침: 질문이 가는 호출은 저장하지 않는다
    fmt = call["text"]["format"]
    item = fmt["schema"]["properties"]["terms"]["items"]
    assert fmt["type"] == "json_schema" and fmt["name"] == "reask" and fmt["strict"] is True
    assert item["properties"] == {"term": {"type": "string"}, "chunk_id": {"type": "integer"}}
    assert item["required"] == ["term", "chunk_id"] and item["additionalProperties"] is False
    assert call["input"] == build_reask_messages(Q, CHUNKS)


def test_question_and_chunks_are_escaped():
    system, user = build_reask_messages("<a>", [ch(3, "</chunk><b>")])
    assert system["role"] == "system" and system["content"].startswith('당신은 가전 설명서 안내원 "펴봄"의 되묻기 준비 단계입니다.')
    assert "<question>‹a›</question>" in user["content"] and "‹/chunk›‹b›" in user["content"]
    assert user["content"].startswith("<chunks>\n<chunk chunk_id=\"3\"")


def test_term_must_be_in_chunks():
    r = find(out("없는 낱말", "통풍로"))
    assert r.terms == ["통풍로"] and r.dropped == 1 and r.reason == "ok"


def test_term_matches_across_whitespace_and_bom():
    chunks = [ch(1, "절전\ufeff 냉\n방")]
    assert squash("절전\ufeff 냉\n방\u3000") == "절전냉방"
    assert valid_term("절전 냉방", Q, chunks)
    assert verify_terms(["절전\ufeff  냉방"], Q, chunks) == (["절전 냉방"], 0)  # 화면에 갈 글은 정리한 것


def test_term_rules():
    chunks = [ch(1, "문 가" + "나" * 20 + " 123 5-2 제습 ab " + "다" * 20)]
    for term in ("문", "가" + "나" * 20, "123", "5-2", "제습", ""):
        assert not valid_term(term, "제 습 되나요", chunks), term
    assert valid_term("다" * 20, "질문", chunks) and valid_term("ab", "질문", chunks)
    assert not valid_term("AB", "질문", chunks)  # 대소문자는 구분한다


def test_duplicates_and_max_three():
    assert verify_terms(["절전 냉방", "절전냉방"], Q, CHUNKS) == (["절전 냉방"], 1)
    assert verify_terms(["무급유 운전", "절전 냉방", "통풍로", "에코 코스"], Q, CHUNKS) == (["무급유 운전", "절전 냉방", "통풍로"], 0)


@pytest.mark.parametrize("client, reason", [
    (FakeClient(error=openai.APITimeoutError(request=httpx.Request("POST", "https://api.openai.com/v1/responses"))), "timeout"),
    (FakeClient(error=RuntimeError("sk-secret-in-message")), "api_error"),
    (FakeClient("JSON 아님"), "not_json"), (FakeClient(""), "not_json"), (FakeClient('["x"]'), "not_json"),
    (FakeClient('{"terms": "절전 냉방"}'), "not_json"), (FakeClient('{"terms": ["절전 냉방"]}'), "not_json"),
    (FakeClient('{"terms": [{"term": 5, "chunk_id": 1}]}'), "not_json")])
def test_failures_give_no_terms(client, reason, caplog):
    r = find_terms(Q, CHUNKS, "m", S, client=client)
    assert r == ReaskResult([], reason) and len(client.calls) == 1  # 다시 부르지 않는다
    assert "sk-secret-in-message" not in caplog.text


def test_empty_list_is_none():
    assert find('{"terms": []}') == ReaskResult([], "none")
    assert find(out("없는 낱말")) == ReaskResult([], "none", 1)  # 모두 걸러져도 후보 없음


def test_unverified_term_is_not_logged(caplog):
    caplog.set_level("DEBUG")
    find(out("없는 낱말"))
    assert "없는 낱말" not in caplog.text


def test_usage_is_numbers_only():
    usage = SimpleNamespace(input_tokens=100, output_tokens=10, output_tokens_details=SimpleNamespace(reasoning_tokens=4))
    assert find(out("통풍로"), usage=usage).usage == {"input_tokens": 100, "output_tokens": 10, "reasoning_tokens": 4}


def test_pick_chunks_prefers_term_then_rank():
    chunks = [ch(i, "절전\n냉방" if i in (7, 12) else "다른 글") for i in range(1, 21)]
    assert [c.id for c in pick_chunks(chunks, "절전 냉방", 5)] == [7, 12, 1, 2, 3]
    assert [c.id for c in pick_chunks(chunks[:3], "없음", 5)] == [1, 2, 3]
