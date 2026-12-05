"""v2.2 미리보기 시간 측정(계획 Task 4). 네트워크 없이 가짜 opener·client로만."""
import io
import json
import urllib.error

import pytest

from measure import stage2

URL = "https://pyeobom-git-exp-v22-large-example.vercel.app"


def _pt():  # 부를 때 가져온다: 모듈이 아직 없을 때도 테스트마다 따로 실패하게
    from measure import preview_time
    return preview_time


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_post_ask_refuses_production_url():
    with pytest.raises(ValueError):
        _pt().post_ask("https://pyeobom.help", {"model_id": "x", "question": "q"}, secret=None,
                       opener=lambda *a, **k: pytest.fail("보내면 안 됨"))


def test_post_ask_sends_bypass_header_and_debug():
    seen = {}

    def opener(req, timeout):
        seen["req"] = req
        return _Resp(json.dumps({"found": True, "latency_ms": 10}).encode())
    resp = _pt().post_ask(URL + "/", {"model_id": "x", "question": "q"}, secret="fake-bypass", opener=opener)
    req = seen["req"]
    assert req.full_url.endswith("/api/ask?debug=true") and "//api" not in req.full_url and req.get_method() == "POST"
    assert req.get_header("X-vercel-protection-bypass") == "fake-bypass"
    assert json.loads(req.data) == {"model_id": "x", "question": "q"}
    assert resp["found"] is True and isinstance(resp["client_ms"], int)


def test_post_ask_non_json_is_error():
    assert _pt().post_ask(URL, {}, secret=None, opener=lambda req, timeout: _Resp(b"<html>")) == {"error_code": "NOT_JSON"}


def test_post_ask_http_error_is_error():  # 계획 목록 밖: HTTP 오류 → "HTTP <코드>"
    def opener(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, io.BytesIO(b""))
    assert _pt().post_ask(URL, {}, secret=None, opener=opener) == {"error_code": "HTTP 401"}


CASES = [{"id": f"c{i}", "card": "", "model_id": "washer-lg-fx25", "type": "paraphrase", "question": f"가짜 질문 {i}",
          "expected_ref": "manual:1"} for i in range(2)]


def _client(calls, **extra):
    def client(method, body):
        calls.append((method, body["question"]))
        return {"found": True, "answer": f"{method} 답", "latency_ms": 100, "llm_ms": 60, "embed_ms": 3,
                "input_tokens": 100, "output_tokens": 10, "client_ms": 120} | extra
    return client


def test_run_cases_alternates_methods():
    calls = []
    _pt().run_cases(CASES, _client(calls))
    assert calls == [("m0", "가짜 질문 0"), ("emb_large", "가짜 질문 0"), ("emb_large", "가짜 질문 1"), ("m0", "가짜 질문 1")]


def test_run_cases_row_tokens_and_cost():
    rows = _pt().run_cases(CASES[:1], _client([]))
    assert rows[0]["cost_usd"] == stage2.cost_usd(100, 10) and rows[0]["client_ms"] == 120
    assert set(stage2.COLUMNS) <= set(rows[0])


FU = [{"dialog_id": "d01", "turn": t, "type": "base" if t == "1" else "pronoun", "model_id": "washer-lg-fx25",
       "question": f"가짜 {t}", "expected_ref": "manual:1", "expected_found": "true", "expected_rewrite_intent": ""}
      for t in ("1", "2")]


def test_run_dialogs_history_within_method():
    histories = {}

    def client(method, body):
        histories[(method, body["question"])] = body["history"]
        return {"found": True, "answer": f"{method}:{body['question']} 답", "question_masked": body["question"],
                "latency_ms": 100, "llm_ms": 60, "embed_ms": 3}
    _pt().run_dialogs(FU, client)
    assert histories[("emb_large", "가짜 2")] == [{"question": "가짜 1", "answer": "emb_large:가짜 1 답"}]
    assert histories[("m0", "가짜 2")] == [{"question": "가짜 1", "answer": "m0:가짜 1 답"}]


def test_make_client_records_bundle_of_ok_responses():  # 계획 목록 밖: 오류가 아닌 응답만 seen에
    seen = []
    replies = iter([{"search_bundle": "emb_large"}, {"error_code": "HTTP 500"}])
    client = _pt().make_client({"m0": "a", "emb_large": "b"}, lambda url, body: next(replies), seen)
    client("emb_large", {})
    client("emb_large", {})
    assert seen == [("emb_large", "emb_large")]


def test_check_modes_stops_on_wrong_bundle():
    _pt().check_modes([("m0", None), ("emb_large", "emb_large")])
    with pytest.raises(SystemExit):
        _pt().check_modes([("m0", None), ("emb_large", None)])
    with pytest.raises(SystemExit):
        _pt().check_modes([("m0", "emb_large")])


def test_read_preview_results_needs_six_files(tmp_path):
    names = [f"emb-rollout-preview-{s}-{r}-2026-12-07.csv" for s in ("test", "q30", "fu") for r in ("r1", "r2")]
    for n in names:
        (tmp_path / n).write_text("id,method\nx,m0\n", encoding="utf-8")
    got = _pt().read_preview_results([tmp_path / n for n in names])
    assert set(got) == {"test", "q30", "fu"} and [r["run"] for r in got["fu"]] == ["r1", "r2"]
    with pytest.raises(SystemExit):
        _pt().read_preview_results([tmp_path / n for n in names[:5]])
    with pytest.raises(SystemExit):
        _pt().read_preview_results([tmp_path / n for n in names] + [tmp_path / names[0]])


@pytest.mark.parametrize("exc", [TimeoutError("timed out"), urllib.error.URLError("refused"), ConnectionResetError(),
                                 __import__("http.client").client.RemoteDisconnected("closed")])
def test_post_ask_network_error_is_error_row(exc):  # 사용자 결정 (226) Minor 1: 끊김·시간 초과도 오류 행으로
    def opener(req, timeout):
        raise exc
    assert _pt().post_ask(URL, {}, secret=None, opener=opener) == {"error_code": f"NETWORK {type(exc).__name__}"}

    def http_error(req, timeout):  # HTTPError(URLError의 하위)는 지금처럼
        raise urllib.error.HTTPError(req.full_url, 500, "x", {}, io.BytesIO(b""))
    assert _pt().post_ask(URL, {}, secret=None, opener=http_error) == {"error_code": "HTTP 500"}


def test_check_modes_stops_when_one_method_all_errors():  # 사용자 결정 (226) Minor 2: 방법마다 정상 응답 1개 이상
    with pytest.raises(SystemExit):
        _pt().check_modes([("m0", None)])
    with pytest.raises(SystemExit):
        _pt().check_modes([])
