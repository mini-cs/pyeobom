import pytest
from fastapi.testclient import TestClient

from app.ask.routes import get_deps
from app.ask.service import Deps
from app.core.errors import make_error
from app.web import create_app

OK_BODY = {"model_id": "washer-a", "question": "통세척"}
VALID = '{"found": true, "answer": "통살균 코스로 하세요.", "citations": [{"chunk_id": 7, "quote": "통살균 코스"}]}'


def deps(search=None, embed=None):
    from app.retrieval.search import Chunk
    chunk = Chunk(7, "manual-washer-a", "manual", "A 세탁기 사용설명서", "https://example.com/a.pdf", 32, "통세척은 통살균 코스로 하세요.", 0.1)
    return Deps(embed_query=embed or (lambda q: [0.1]), search=search or (lambda m, v, q, k: [chunk]),
                complete=lambda msgs: VALID, supported_ids={"washer-a"}, official_url=lambda m: "https://example.com/support")


def client_for(d):
    app = create_app()
    app.dependency_overrides[get_deps] = lambda: d
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client_with_fake():
    return client_for(deps())


@pytest.fixture
def client_with_db_down():
    def down(*_):
        raise make_error("DB_UNAVAILABLE")
    return client_for(deps(search=down))


@pytest.fixture
def client_with_crash():
    def crash(_):
        raise RuntimeError("boom postgresql://user:secret@host/db")
    return client_for(deps(embed=crash))


def test_ask_ok(client_with_fake):
    r = client_with_fake.post("/api/ask", json=OK_BODY)
    assert r.status_code == 200 and r.json()["found"] is True and r.json()["citations"][0]["page"] == 32


def test_ask_input_error_json(client_with_fake):
    r = client_with_fake.post("/api/ask", json={"model_id": "washer-a", "question": " "})
    assert r.status_code == 400 and r.json() == {"error_code": "EMPTY_QUESTION", "message": "질문을 입력해 주세요"}


def test_missing_fields_are_input_errors_not_422(client_with_fake):
    r = client_with_fake.post("/api/ask", json={})
    assert r.status_code == 400 and r.json()["error_code"] == "INVALID_MODEL"


def test_db_failure_is_json_503(client_with_db_down):
    r = client_with_db_down.post("/api/ask", json=OK_BODY)
    assert r.status_code == 503 and r.json()["error_code"] == "DB_UNAVAILABLE"


def test_unexpected_error_hides_trace(client_with_crash):
    r = client_with_crash.post("/api/ask", json=OK_BODY)
    assert r.status_code == 500 and r.json()["error_code"] == "SERVICE_UNAVAILABLE"
    assert "Traceback" not in r.text and "secret" not in r.text


def test_debug_query_param_adds_timings(client_with_fake):
    r = client_with_fake.post("/api/ask?debug=true", json=OK_BODY).json()
    assert {"retrieved_refs", "embed_ms", "db_connect_ms", "search_ms", "llm_ms"} <= r.keys()
    assert "llm_ms" not in client_with_fake.post("/api/ask", json=OK_BODY).json()


INVALID_REQUEST = {"error_code": "INVALID_REQUEST", "message": "요청 형식이 올바르지 않아요. 새로고침한 뒤 다시 시도해 주세요"}


def test_non_json_body_is_invalid_request(client_with_fake):
    r = client_with_fake.post("/api/ask", content="not json", headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and r.json() == INVALID_REQUEST


def test_broken_encoding_is_invalid_request(client_with_fake):
    # Windows 코드 페이지로 보낸 한글처럼 UTF-8이 아닌 바이트
    r = client_with_fake.post("/api/ask", content='{"model_id":"washer-a","question":"탈수"}'.encode("cp949"),
                              headers={"Content-Type": "application/json"})
    assert r.status_code == 400 and r.json() == INVALID_REQUEST


def test_wrong_field_type_is_invalid_request(client_with_fake):
    r = client_with_fake.post("/api/ask", json={"model_id": "washer-a", "question": 123})
    assert r.status_code == 400 and r.json() == INVALID_REQUEST


def test_get_deps_uses_hybrid_when_search_mode_is_hybrid(monkeypatch):
    import app.ask.routes as routes
    calls = []
    monkeypatch.setattr(routes, "get_conn", lambda: __import__("contextlib").nullcontext("conn"))
    monkeypatch.setattr(routes, "search_vector", lambda *a: calls.append("vector") or [])
    monkeypatch.setattr(routes, "search_hybrid", lambda *a: calls.append("hybrid") or [])
    for mode in ("vector", "hybrid"):
        monkeypatch.setenv("SEARCH_MODE", mode)
        routes.get_settings.cache_clear()
        routes.get_deps().search("washer-a", [0.1], "질문", 5)
    routes.get_settings.cache_clear()
    assert calls == ["vector", "hybrid"]



@pytest.mark.parametrize("env", [{}, {"REFINE_MODEL": "gpt-6-luna", "SEARCH_MODE": "hybrid"}])
def test_get_deps_refine_off_without_setting(monkeypatch, env):  # 첫 질문 다듬기(v1.96): 설정이 없거나 vector가 아니면 꺼짐
    import app.ask.routes as routes
    monkeypatch.delenv("REFINE_MODEL", raising=False)
    monkeypatch.delenv("REASK_MODEL", raising=False)  # deepeval 플러그인이 로컬 .env를 읽어 올려도(되묻기와 다듬기는 함께 켤 수 없음)
    monkeypatch.delenv("SEARCH_MODE", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    called = []
    monkeypatch.setattr(routes, "refine_question", lambda *a, **kw: called.append(a))
    routes.get_settings.cache_clear()
    assert routes.get_deps().refine("x", "washer-lg-fx25").reason == "off" and called == []
    routes.get_settings.cache_clear()


def test_get_deps_refine_on_passes_product_name(monkeypatch):
    import app.ask.routes as routes
    from app.answer.refine import RefineResult
    monkeypatch.setenv("REFINE_MODEL", "gpt-6-luna")
    monkeypatch.delenv("REASK_MODEL", raising=False)
    monkeypatch.delenv("SEARCH_MODE", raising=False)
    calls = []
    monkeypatch.setattr(routes, "refine_question",
                        lambda q, product, model_name, settings: calls.append((q, product, model_name)) or RefineResult(q, False, "same"))
    routes.get_settings.cache_clear()
    routes.get_deps().refine("문이 안 열려요", "washer-lg-fx25")
    routes.get_settings.cache_clear()
    assert calls == [("문이 안 열려요", "LG 드럼세탁기", "gpt-6-luna")]


def test_get_deps_wires_dual_search(monkeypatch):
    import app.ask.routes as routes
    calls = []
    monkeypatch.setattr(routes, "get_conn", lambda: __import__("contextlib").nullcontext("conn"))
    monkeypatch.setattr(routes, "search_vectors", lambda *a: calls.append(a) or [])
    d = routes.get_deps()
    d.search_queries("washer-a", [[0.1], [0.2]], 5)
    assert calls == [("conn", "washer-a", [[0.1], [0.2]], 5)] and "db_connect_ms" in d.timings
    assert d.embed_queries is routes.embed_texts


# v2.2 Task 1: 미리보기 전용 실험 조각 읽기(SEARCH_BUNDLE)
class _Conn:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        return self

    def fetchall(self):
        return []


def _bundle_deps(monkeypatch, bundle="emb_large", mode=None):
    import contextlib

    import app.ask.routes as routes
    conn = _Conn()
    monkeypatch.setattr(routes, "get_conn", lambda: contextlib.nullcontext(conn))
    monkeypatch.setenv("VERCEL_ENV", "preview")
    if bundle is None:
        monkeypatch.delenv("SEARCH_BUNDLE", raising=False)
    else:
        monkeypatch.setenv("SEARCH_BUNDLE", bundle)
    if mode is None:
        monkeypatch.delenv("SEARCH_MODE", raising=False)
    else:
        monkeypatch.setenv("SEARCH_MODE", mode)
    routes.get_settings.cache_clear()
    return routes.get_deps(), conn


def test_get_deps_bundle_searches_bundle_table(monkeypatch):
    import app.ask.routes as routes
    d, conn = _bundle_deps(monkeypatch)
    d.search("washer-lg-fx25", [0.1], "질문", 5)
    sql, params = conn.calls[0]
    assert "FROM bundle_chunks" in sql and params["bundle"] == "emb_large"
    d, conn = _bundle_deps(monkeypatch, bundle=None)
    d.search("washer-lg-fx25", [0.1], "질문", 5)
    assert "FROM chunks c" in conn.calls[0][0]
    routes.get_settings.cache_clear()


def test_get_deps_bundle_diagnostic_reads_bundle(monkeypatch):  # 계획 목록 밖: 진단 쪽도 한 벌에서 읽는지
    import app.ask.routes as routes
    calls = []
    monkeypatch.setattr(routes, "fetch_manual_pages", lambda *a, **kw: calls.append(kw) or [])
    d, _ = _bundle_deps(monkeypatch)
    d.diagnostic("washer-lg-fx25")
    routes.get_settings.cache_clear()
    assert calls == [{"bundle": "emb_large"}]


def test_get_deps_bundle_embeds_with_large(monkeypatch):
    import app.ask.routes as routes
    monkeypatch.setattr(routes, "embed_query", lambda text, **kw: kw)
    monkeypatch.setattr(routes, "embed_texts", lambda texts, **kw: kw)
    d, _ = _bundle_deps(monkeypatch)
    routes.get_settings.cache_clear()
    large = {"model": "text-embedding-3-large", "dimensions": 1536}
    assert d.embed_query("질문") == large and d.embed_queries(["질문"]) == large


def test_get_deps_bundle_requires_vector_mode(monkeypatch):
    import app.ask.routes as routes
    d, _ = _bundle_deps(monkeypatch, mode="hybrid")
    routes.get_settings.cache_clear()
    with pytest.raises(ValueError):
        d.search("washer-lg-fx25", [0.1], "질문", 5)


def test_debug_has_search_bundle(client_with_fake, monkeypatch):
    import app.ask.routes as routes
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    routes.get_settings.cache_clear()
    r = client_with_fake.post("/api/ask?debug=true", json=OK_BODY).json()
    assert "search_bundle" in r and r["search_bundle"] is None
    assert "search_bundle" not in client_with_fake.post("/api/ask", json=OK_BODY).json()
    routes.get_settings.cache_clear()


def test_get_deps_bundle_with_refine_raises(monkeypatch):  # 사용자 결정 (226) (가): 다듬기 두 질문 검색이 운영 조각을 large로 찾지 않게
    import contextlib

    import app.ask.routes as routes
    from app.answer.refine import RefineResult
    monkeypatch.setattr(routes, "get_conn", lambda: contextlib.nullcontext(_Conn()))
    monkeypatch.setattr(routes, "refine_question", lambda *a, **kw: RefineResult("x", False, "same"))
    monkeypatch.setenv("REFINE_MODEL", "gpt-6-luna")
    monkeypatch.delenv("REASK_MODEL", raising=False)
    monkeypatch.delenv("SEARCH_MODE", raising=False)
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setenv("SEARCH_BUNDLE", "emb_large")
    routes.get_settings.cache_clear()
    with pytest.raises(ValueError):
        routes.get_deps()
    monkeypatch.delenv("SEARCH_BUNDLE")
    routes.get_settings.cache_clear()
    assert routes.get_deps().refine("문이 안 열려요", "washer-lg-fx25").reason == "same"  # 스위치 없으면 지금처럼 다듬기 켜짐
    routes.get_settings.cache_clear()


# 되묻기(v4.1 Task 2): 고른 낱말
def test_picked_term_too_long_is_invalid_request(client_with_fake):
    r = client_with_fake.post("/api/ask", json=OK_BODY | {"picked_term": "가" * 41})
    assert r.status_code == 400 and r.json() == INVALID_REQUEST
    assert client_with_fake.post("/api/ask", json=OK_BODY | {"picked_term": "가" * 40}).status_code == 200


def test_picked_term_is_passed_to_service(client_with_fake, monkeypatch):
    import app.ask.routes as routes
    seen = []
    monkeypatch.setattr(routes, "answer_question", lambda *a, **kw: seen.append(kw["picked_term"]) or {})
    client_with_fake.post("/api/ask", json=OK_BODY | {"picked_term": "절전 냉방"})
    client_with_fake.post("/api/ask", json=OK_BODY)
    assert seen == ["절전 냉방", None]
