"""되묻기 후보 요청(v4.1 Task 1): POST /api/ask/terms와 service.suggest_terms."""
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

import app.ask.routes as routes
from app.answer.reask import ReaskResult
from app.ask.service import Deps, suggest_terms
from app.core.config import Settings, get_settings
from app.retrieval.search import Chunk
from app.web import create_app

OFF = Settings(openai_api_key="", database_url="", openai_embed_model="m", openai_chat_model="m", embed_dim=3)
ON = replace(OFF, reask_model="gpt-6-luna")
Q = "가짜 질문이에요"
CH = [Chunk(i, "manual-a", "manual", "가짜 설명서", "https://example.com/a.pdf", i, "절전 냉방", 0.1) for i in (4, 9)]
OFF_BODY = {"terms": [], "reason": "off", "latency_ms": 0}


class Fake:
    def __init__(self):
        self.chunks, self.result = list(CH), ReaskResult(["절전 냉방"], "ok", 2, {"input_tokens": 100, "output_tokens": 10})
        self.embeds, self.searches, self.reasks, self.completes = [], [], [], []
        self.deps = Deps(embed_query=lambda q: self.embeds.append(q) or [0.1], search=self.search,
                         complete=lambda m: self.completes.append(m), supported_ids={"washer-a"},
                         official_url=lambda m: "https://example.com", brand=lambda m: "LG",
                         reask=lambda q, chunks: self.reasks.append((q, chunks)) or self.result)

    def search(self, model_id, vec, question, k):
        self.searches.append((model_id, question, k))
        return self.chunks

    def calls(self):
        return self.embeds + self.searches + self.reasks + self.completes


@pytest.fixture
def fake():
    return Fake()


def client_for(fake, monkeypatch, settings):
    app = create_app()
    app.dependency_overrides[routes.get_deps] = lambda: fake.deps
    monkeypatch.setattr(routes, "get_settings", lambda: settings)
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client(fake, monkeypatch):
    return client_for(fake, monkeypatch, ON)


@pytest.fixture
def client_off(fake, monkeypatch):
    return client_for(fake, monkeypatch, OFF)


def test_terms_off_calls_nothing(fake):
    assert suggest_terms("washer-a", Q, fake.deps, OFF) == OFF_BODY
    assert fake.calls() == []


def test_deps_default_reask_is_off():
    d = Deps(embed_query=None, search=None, complete=None, supported_ids=set(), official_url=None)
    assert d.reask(Q, CH) == ReaskResult([], "off")


@pytest.mark.parametrize("body", [{"model_id": "washer-a", "question": Q}, {"model_id": "washer-a", "question": ""},
                                  {"model_id": "washer-zzz", "question": Q}, {}])
def test_terms_off_answers_off_before_any_check(client_off, fake, body):  # 꺼짐이면 질문·모델 검사도 하지 않는다
    r = client_off.post("/api/ask/terms", json=body)
    assert (r.status_code, r.json()) == (200, OFF_BODY) and fake.calls() == []


@pytest.mark.parametrize("content", ["not json", '{"model_id": "washer-a", "question": 5}'])
def test_terms_malformed_body_is_invalid_request_even_when_off(client_off, content):
    r = client_off.post("/api/ask/terms", content=content, headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and r.json()["error_code"] == "INVALID_REQUEST"


def test_terms_searches_20_with_masked_question(fake):
    r = suggest_terms("washer-a", "010-0000-0000 " + Q, fake.deps, ON)
    assert r["terms"] == ["절전 냉방"] and r["reason"] == "ok"
    assert "0000-0000" not in str(fake.calls()) and Q in fake.embeds[0]
    assert fake.searches == [("washer-a", fake.embeds[0], 20)] and fake.reasks == [(fake.embeds[0], CH)]
    assert fake.completes == []  # 낱말을 고르기 전에는 답을 만들지 않는다


def test_terms_other_brand_is_blocked(client, fake):
    r = client.post("/api/ask/terms", json={"model_id": "washer-a", "question": "삼성 세탁기 문이 안 열려요"})
    assert r.status_code == 200 and r.json()["terms"] == [] and r.json()["reason"] == "blocked" and fake.calls() == []


def test_terms_no_chunks_is_none_without_ai(fake):
    fake.chunks = []
    r = suggest_terms("washer-a", Q, fake.deps, ON)
    assert (r["terms"], r["reason"]) == ([], "none") and fake.reasks == []


@pytest.mark.parametrize("body", [{"model_id": "washer-a", "question": " "}, {"model_id": "washer-a", "question": "가" * 501},
                                  {"model_id": "washer-zzz", "question": Q}, {}])
def test_terms_same_validation_as_ask(client, fake, body):
    terms, ask = client.post("/api/ask/terms", json=body), client.post("/api/ask", json=body)
    assert terms.status_code == ask.status_code == 400 and terms.json() == ask.json() and fake.calls() == []


def test_terms_non_debug_keys(fake):
    assert set(suggest_terms("washer-a", Q, fake.deps, ON)) == {"terms", "reason", "latency_ms"}


def test_terms_debug_adds_numbers(client):
    r = client.post("/api/ask/terms?debug=true", json={"model_id": "washer-a", "question": Q}).json()
    assert set(r) == {"terms", "reason", "latency_ms", "dropped", "reask_ms", "input_tokens", "output_tokens", "retrieved_chunk_ids",
                      "reasoning_effort", "reasoning_tokens"}
    assert (r["dropped"], r["input_tokens"], r["output_tokens"], r["retrieved_chunk_ids"]) == (2, 100, 10, [4, 9])
    assert (r["reasoning_effort"], r["reasoning_tokens"]) == ("low", 0)   # 기본 추론은 low(048). AI가 추론 토큰 수를 주지 않으면 0


def test_terms_debug_reports_server_effort_and_reasoning_tokens(fake):  # 미리보기 두 배포의 추론 설정이 뒤바뀐 것을 time이 알아채게
    fake.result = replace(fake.result, usage={"input_tokens": 100, "output_tokens": 10, "reasoning_tokens": 7})
    none = replace(ON, reask_reasoning_effort="none")   # 기본값(low)과 다른 값이어야 설정을 읽는지 드러난다
    r = suggest_terms("washer-a", Q, fake.deps, none, debug=True)
    assert (r["reasoning_effort"], r["reasoning_tokens"]) == ("none", 7)
    assert suggest_terms("washer-a", Q, fake.deps, replace(none, reask_model=""), debug=True) == OFF_BODY


def test_terms_unexpected_error_hides_message(client, fake, caplog):
    def crash(*a):
        raise RuntimeError("boom postgresql://user:secret@host/db")
    fake.deps.search = crash
    r = client.post("/api/ask/terms", json={"model_id": "washer-a", "question": Q})
    assert r.status_code == 500 and r.json()["error_code"] == "SERVICE_UNAVAILABLE"
    assert "secret" not in r.text and "secret" not in caplog.text


def test_terms_trace_has_no_words(fake, monkeypatch):
    import app.ask.service as service
    seen = []

    class Span:
        def update(self, **attrs):
            seen.append(attrs)

    class Tracer:
        from contextlib import contextmanager

        @contextmanager
        def span(self, name, **attrs):
            seen.append({"name": name} | attrs)
            yield Span()

    monkeypatch.setattr(service, "get_tracer", lambda: Tracer())
    suggest_terms("washer-a", Q, fake.deps, ON)
    assert {"name": "reask", "model": "gpt-6-luna"} in seen
    assert {"reask_reason": "ok", "input_tokens": 100, "output_tokens": 10} in seen
    assert "절전" not in str(seen)


@pytest.fixture
def env(monkeypatch):
    monkeypatch.delenv("REFINE_MODEL", raising=False)
    monkeypatch.delenv("REASK_MODEL", raising=False)
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


def test_reask_with_refine_stops(env):
    env.setenv("REASK_MODEL", "gpt-6-luna")
    env.setenv("REFINE_MODEL", "gpt-6-luna")
    with pytest.raises(ValueError):
        routes.get_deps()


def test_get_deps_wires_reask_only_when_set(env):
    calls = []
    env.setattr(routes, "find_terms", lambda q, chunks, model, settings: calls.append((q, chunks, model)) or ReaskResult([], "none"))
    assert routes.get_deps().reask(Q, CH).reason == "off" and calls == []
    env.setenv("REASK_MODEL", "gpt-6-luna")
    get_settings.cache_clear()
    assert routes.get_deps().reask(Q, CH).reason == "none" and calls == [(Q, CH, "gpt-6-luna")]
