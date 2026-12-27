"""되묻기(v4.1) 측정 도구(계획 Task 4). AI·DB·네트워크 없이 가짜 값으로만."""
import csv
import dataclasses
import hashlib
import io
import json
import random
import subprocess

import pytest

from app.answer.reask import REASK_K, ReaskResult
from app.ask.service import Deps
from app.core.config import Settings
from app.retrieval.search import Chunk

MODEL_ID = "washer-lg-fx25"
SETTINGS = Settings("", "", "", "gpt-6-luna", 1536)
CASE = {"id": "p1", "card": "1", "model_id": MODEL_ID, "question": "가짜 질문이에요", "expected_ref": "manual:1", "type": "paraphrase"}
TRAP = CASE | {"id": "t1", "question": "가짜 함정이에요", "expected_ref": "", "type": "trap"}
CRITERIA = {"effort": "none", "s1": {"b_min": 4, "wrong_max": 2, "halluc_max": 0, "h_max": 0},
            "s2": {"b_min": 4, "b_ratio": 0.3, "a_min": 8, "wrong_max": 2, "halluc_max": 0, "h_max": 0},
            "time": {"avg_ms": 4000, "timeout_rate": 0.1}, "cost": {"avg_usd": 0.002}}


def _re():  # 부를 때 가져온다: 모듈이 아직 없을 때도 테스트마다 따로 실패하게
    from measure import reask_eval
    return reask_eval


@pytest.fixture
def out(tmp_path, monkeypatch):
    """저장 폴더와 저장소를 임시 폴더로. 저장소에는 결정기록 048이 든 커밋 하나."""
    m = _re()
    repo = tmp_path / "repo"
    adr = repo / m.ADR048
    adr.parent.mkdir(parents=True)
    adr.write_text("가짜 048", encoding="utf-8")
    git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "048"], check=True)
    monkeypatch.setattr(m, "ROOT", repo)
    monkeypatch.setattr(m, "OUT", tmp_path / "out")
    (tmp_path / "out").mkdir()
    return tmp_path / "out"


def _head(out):
    return subprocess.run(["git", "-C", str(out.parent / "repo"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()


def _freeze(out, **method):
    m = _re()
    data = {"decision_record": "048", "commit": _head(out), "method": m.method_now("none") | method, "criteria": CRITERIA}
    (out / "frozen.json").write_text(json.dumps(data), encoding="utf-8")


def _chunk(i, content="가짜 글"):
    return Chunk(i, "d", "manual", "t", "u", i, content, 0.0)


def _first(case=CASE, run="r1", **kw):
    return {"id": case["id"], "run": run, "type": case["type"], "question": case["question"], "model_id": MODEL_ID,
            "found": False, "rule_blocked": False, "error": "", "expected_ref": case["expected_ref"]} | kw


# ── 세트와 단계 관문 ──
def test_load_cases_counts():
    m = _re()
    s0, s1 = m.load_cases("s0"), m.load_cases("s1")
    assert (len(s0), len(s1)) == (41, 42)
    assert (sum(map(m.is_trap, s0)), sum(map(m.is_trap, s1))) == (1, 6)
    assert all(c["expected_ref"] and c["question"] for c in s0 if not m.is_trap(c))


def test_load_cases_stops_on_wrong_count_or_duplicate_id():
    m = _re()
    with pytest.raises(SystemExit):
        m.check_cases("s0", [CASE])
    with pytest.raises(SystemExit):
        m.check_cases("s1", [CASE] * 42)


def test_s1_requires_frozen_file(out):
    m = _re()
    m.require_stage("s0")   # 비교 단계는 고정 전에 돈다
    with pytest.raises(SystemExit):
        m.require_stage("s1")
    _freeze(out)
    m.require_stage("s1")


def test_s1_stops_when_prompt_changed_after_freeze(out):
    m = _re()
    for changed in ({"prompt_sha256": "0" * 64}, {"model": "다른 모델"}, {"reask_k": 10}, {"effort": "medium"}):
        _freeze(out, **changed)
        with pytest.raises(SystemExit):
            m.require_stage("s1")


def test_s1_terms_only_with_frozen_effort(out):
    _freeze(out)
    with pytest.raises(SystemExit):
        _re().require_stage("s1", efforts=["low"])
    _re().require_stage("s1", efforts=["none"])


def test_s2_requires_stage1_pass(out):
    m = _re()
    _freeze(out)
    with pytest.raises(SystemExit):
        m.require_stage("s2")
    with pytest.raises(SystemExit):   # 확인용 파일은 읽는 함수에서도 막는다
        m.load_cases("s2")
    passed = {"pass": True, "frozen_sha256": m.sha256(out / "frozen.json")}
    (out / "stage1-pass.json").write_text(json.dumps(passed), encoding="utf-8")
    m.require_stage("s2")
    _freeze(out, note="1단계 뒤에 다시 고정함")
    with pytest.raises(SystemExit):
        m.require_stage("s2")


# ── 후보 요청 ──
def test_needs_reask_excludes_blocked_and_errors():
    m = _re()
    assert m.needs_reask(_first())
    assert m.needs_reask(_first(found="False", rule_blocked="False"))   # CSV에서 읽은 글자
    for kw in ({"found": True}, {"found": "True"}, {"rule_blocked": "True"}, {"error": "AI_TIMEOUT"}):
        assert not m.needs_reask(_first(**kw))


def test_same_chunks_for_both_efforts():
    m = _re()
    searches, finds, chunks = [], [], [_chunk(1, "가짜제습 기능"), _chunk(2)]

    def search(model_id, vec, question, k):
        searches.append((question, k))
        return chunks

    def find(question, got, model, settings):
        finds.append((got, model, settings.reask_reasoning_effort))
        return ReaskResult(["가짜제습"], "ok", 1, {"input_tokens": 1000, "output_tokens": 100, "reasoning_tokens": 5})

    deps = Deps(embed_query=lambda q: [0.0], search=search, complete=None, supported_ids={MODEL_ID}, official_url=lambda x: "")
    rows = m.suggest(CASE | {"question": "010-1234-5678 가짜 질문"}, "r1", ["none", "low"], deps, SETTINGS, find=find)
    assert len(searches) == 1 and searches[0][1] == REASK_K and "010-1234-5678" not in searches[0][0]   # 운영처럼 가린 질문
    assert [f[2] for f in finds] == ["none", "low"] and all(f[0] is chunks and f[1] == "gpt-6-luna" for f in finds)
    assert [(r["id"], r["run"], r["effort"], r["terms"], r["dropped"], r["not_in_chunks"]) for r in rows] == [
        ("p1", "r1", e, ["가짜제습"], 1, 0) for e in ("none", "low")]
    assert rows[0]["cost_usd"] == pytest.approx(0.00015)


def test_reask_settings_stops_on_other_timeout():
    m = _re()
    with pytest.raises(SystemExit):
        m.reask_settings(dataclasses.replace(SETTINGS, reask_timeout_s=30.0), "none")
    s = m.reask_settings(SETTINGS, "low")
    assert (s.reask_model, s.reask_reasoning_effort, s.top_k) == ("gpt-6-luna", "low", SETTINGS.top_k)


# ── 고르기 ──
def _terms(case=CASE, run="r1", effort="none", terms=("가짜제습", "가짜송풍"), **kw):
    return {"id": case["id"], "run": run, "effort": effort, "type": case["type"], "question": case["question"],
            "terms": list(terms), "reason": "ok" if terms else "none", "dropped": 0, "not_in_chunks": 0, "cost_usd": 0.001,
            "reask_ms": 100} | kw


def test_pick_sheet_hides_effort_and_traps():
    m = _re()
    rows = [_terms(), _terms(effort="low"), _terms(run="r2"), _terms(CASE | {"id": "p2"}, terms=()), _terms(TRAP)]
    text, key = m.pick_sheet(rows, random.Random(1))
    assert text.count("가짜 질문이에요") == 3 == len(key)
    assert "가짜 함정이에요" not in text
    for hidden in ("none", "low", "함정", "회차", "r1", "r2", "p1", "추론"):
        assert hidden not in text
    assert {(k["id"], k["run"], k["effort"]) for k in key} == {("p1", "r1", "none"), ("p1", "r1", "low"), ("p1", "r2", "none")}
    assert len({k["no"] for k in key}) == 3 and all(f"고르기 {k['no']}:" in text for k in key)
    orders = {tuple(k["effort"] + k["run"] for k in m.pick_sheet(rows, random.Random(i))[1]) for i in range(20)}
    assert len(orders) > 1   # 순서를 섞는다


KEY = [{"no": 101, "id": "p1", "run": "r1", "effort": "none", "terms": ["가짜 제습", "가짜송풍"]},
       {"no": 102, "id": "p1", "run": "r1", "effort": "low", "terms": ["가짜송풍"]}]


def _picks(tmp_path, text):
    p = tmp_path / "picks.md"
    p.write_text(text, encoding="utf-8")
    return p


def test_read_picks(tmp_path):
    got = _re().read_picks(_picks(tmp_path, "# 표\n- 문장: x\n고르기 101:  가짜  제습 \n고르기 102: 아니에요\n"), KEY)
    assert got == {101: "가짜 제습", 102: None}


@pytest.mark.parametrize("text", ["고르기 101: 없는낱말\n고르기 102: 아니에요", "고르기 101: 가짜송풍", "고르기 101: \n고르기 102: 아니에요",
                                  "고르기 101: 가짜송풍\n고르기 101: 아니에요\n고르기 102: 아니에요",
                                  "고르기 101: 가짜송풍\n고르기 102: 아니에요\n고르기 103: 아니에요"],
                         ids=["unknown", "missing", "blank", "duplicate", "extra"])
def test_read_picks_rejects_unknown_word_missing_and_duplicate(tmp_path, text):
    with pytest.raises(SystemExit):
        _re().read_picks(_picks(tmp_path, text), KEY)


def test_trap_uses_first_candidate():
    m = _re()
    assert m.picked_for(_terms(TRAP), {}) == "가짜제습"
    assert m.picked_for(_terms(TRAP, terms=()), {}) is None
    assert m.picked_for(_terms(no=101), {101: "가짜송풍"}) == "가짜송풍"
    assert m.picked_for(_terms(no=101), {101: None}) is None
    assert m.picked_for(_terms(terms=()), {}) is None


# ── 다시 답하기 ──
def _deps(chunks, seen):
    def search(model_id, vec, question, k):
        seen["k"] = k
        return chunks[:k]

    def complete(messages):
        seen["sent"] = messages[1]["content"]
        return json.dumps({"found": False, "answer": "", "citations": []})
    return Deps(embed_query=lambda q: [0.0], search=search, complete=complete, supported_ids={MODEL_ID}, official_url=lambda x: "")


def test_wide_uses_top_k_20():
    m = _re()
    seen = {}
    chunks = [_chunk(i, f"가짜글{i:02d}") for i in range(1, 31)]
    row = m.answer(CASE, "r1", "wide", _deps(chunks, seen), m.wide_settings(SETTINGS))
    assert seen["k"] == 20 and "가짜글20" in seen["sent"] and "가짜글21" not in seen["sent"] and "사용자가 고른" not in seen["sent"]
    assert (row["id"], row["run"], row["method"], row["found"]) == ("p1", "r1", "wide", False)


def test_second_answer_uses_picked_term():
    m = _re()
    seen = {}
    chunks = [_chunk(i, "가짜제습 글" if i == 15 else f"가짜글{i:02d}") for i in range(1, 21)]
    row = m.answer(CASE, "r1", "reask-none", _deps(chunks, seen), m.reask_settings(SETTINGS, "none"), picked="가짜제습")
    assert "사용자가 고른 설명서 낱말: 가짜제습" in seen["sent"] and row["retrieved_refs"].startswith("manual:15|")
    assert row["picked_term"] == "가짜제습" and row["picked_used"] is True


def test_second_stops_on_picks_hash_mismatch(out, tmp_path):
    p = _picks(tmp_path, "고르기 101: 아니에요")
    with pytest.raises(SystemExit, match="해시"):
        _re().main(["second", "s0", "--picks", str(p), "--sha256", "0" * 64])
    assert not list(out.iterdir())


# ── 세기와 관문 ──
def _unit(verdict=None, *, case=CASE, found=True, first=None, error="", terms=("가짜제습",), reason="ok"):
    second = None if verdict is None and found and not error else {"found": found, "error": error, "human_verdict": verdict or ""}
    return {"first": _first(case, **(first or {})), "terms": list(terms), "reason": reason,
            "picked": terms[0] if second and terms else None, "second": second}


def test_counts_api_error_of_terms_request_is_error():
    # 후보 요청이 실패해 후보가 없는 것을 "환각 없음"으로 세면 관문을 잘못 통과한다. timeout·not_json은 서비스에서도 "후보 없음"이다
    m = _re()
    c = m.counts([_unit(terms=(), reason="api_error"), _unit(case=TRAP, terms=(), reason="api_error"),
                  _unit(terms=(), reason="timeout"), _unit(terms=(), reason="not_json"), _unit(terms=(), reason="none")])
    assert (c["errors"], c["a"], c["trap_n"], c["shown"]) == (2, 4, 1, 0)


def test_counts_definition():
    m = _re()
    rows = [_unit("정답"), _unit("정답(경계)"), _unit("오답(경계)"), _unit("환각"), _unit(found=False), _unit(),
            _unit(error="AI_TIMEOUT"), _unit(terms=()), _unit(first={"found": True}), _unit(first={"error": "AI_TIMEOUT"}),
            _unit(first={"rule_blocked": True}),
            _unit("환각", case=TRAP), _unit("환각(경계)", case=TRAP), _unit("오답", case=TRAP), _unit("정답", case=TRAP),
            _unit(case=TRAP, found=False), _unit(case=TRAP, first={"found": True})]
    c = m.counts(rows)
    assert (c["a"], c["b"], c["c"], c["h"]) == (8, 2, 2, 2)
    assert (c["shown"], c["picked"], c["again_not_found"], c["trap_other"]) == (7, 6, 1, 2)
    assert (c["errors"], c["trap_first_found"]) == (2, 1)
    assert (c["b_border"], c["c_border"], c["h_border"]) == (1, 1, 1)


def test_counts_split_wrong_and_hallucination():   # 사용자 결정 (267): 오답과 환각의 상한이 다르다. 합계 c는 기록용
    c = _re().counts([_unit("오답"), _unit("오답(경계)"), _unit("환각"), _unit("환각(경계)"), _unit("환각(경계)"), _unit("정답(경계)"),
                      _unit("오답", case=TRAP), _unit("환각", case=TRAP)])
    assert (c["wrong"], c["halluc"], c["c"], c["b"]) == (2, 3, 5, 1)
    assert (c["wrong_border"], c["halluc_border"], c["c_border"], c["b_border"]) == (1, 2, 3, 1)
    assert (c["h"], c["trap_other"]) == (1, 1)   # 함정은 따로


def _counts(**kw):
    return dict.fromkeys(("a", "b", "wrong", "halluc", "h", "b_border", "wrong_border", "halluc_border", "h_border", "trap_good_border",
                          "errors"), 0) | {"a": 14} | kw


def test_gate_lines():
    m = _re()
    s1, s2 = CRITERIA["s1"], CRITERIA["s2"]
    for good in ({"b": 4}, {"b": 4, "wrong": 2}):
        assert m.gate(_counts(**good), s1)["pass"] is True
    for bad in ({"b": 3}, {"b": 4, "wrong": 3}, {"b": 4, "halluc": 1}, {"b": 4, "h": 1}):
        assert m.gate(_counts(**bad), s1)["pass"] is False
        assert m.gate(_counts(a=8, **bad), s2)["pass"] is False
    assert m.gate(_counts(b=5), s2) | {"flip": 0} == {"b_need": 5, "result": "통과", "pass": True, "flip": 0}   # 14의 30% 올림
    assert m.gate(_counts(b=4), s2)["pass"] is False
    assert m.gate(_counts(a=10, b=4), s2)["b_need"] == 4   # max(4, 3)
    short = m.gate(_counts(a=7, b=7), s2)
    assert short["result"] == "표본 부족" and short["pass"] is False


def test_gate_flips_borderline():
    m = _re()
    s1 = CRITERIA["s1"]
    assert m.gate(_counts(b=4), s1)["flip"] == {"정답(경계)을 틀림으로": True, "틀림(경계)을 정답으로": True, "결론이 바뀜": False}
    good = m.gate(_counts(b=4, b_border=1), s1)
    assert good["pass"] is True and good["flip"]["정답(경계)을 틀림으로"] is False and good["flip"]["결론이 바뀜"] is True
    for kind in ("wrong", "halluc"):
        bad = m.gate(_counts(b=3, **{kind: 1, f"{kind}_border": 1}), s1)
        assert bad["pass"] is False and bad["flip"]["틀림(경계)을 정답으로"] is True and bad["flip"]["결론이 바뀜"] is True
    over = m.gate(_counts(b=5, b_border=1, wrong=2), s1)   # 뒤집은 정답은 오답으로 센다
    assert over["pass"] is True and over["flip"]["정답(경계)을 틀림으로"] is False
    room = m.gate(_counts(b=5, b_border=1, wrong=1), s1)
    assert room["flip"]["정답(경계)을 틀림으로"] is True and room["flip"]["결론이 바뀜"] is False
    trap = m.gate(_counts(b=4, h=1, h_border=1), s1)
    assert trap["pass"] is False and trap["flip"]["틀림(경계)을 정답으로"] is True
    trap_good = m.gate(_counts(b=4, trap_good_border=1), s1)
    assert trap_good["pass"] is True and trap_good["flip"]["정답(경계)을 틀림으로"] is False


def test_gate_needs_criteria_file(out):
    with pytest.raises(SystemExit):
        _re().main(["gate", "s1"])


def _settings_file(path, **experiment):
    path.with_suffix(".settings.json").write_text(json.dumps({"experiment": experiment}), encoding="utf-8")


def _write_flow(out, first, terms, second, *, stage="s1", runs=("r1", "r2"), efforts=("none",), wide=False):
    """이미 돌린 것처럼 결과 파일과 실행 설정을 만든다(모두 가짜)."""
    m = _re()
    for run in runs:
        m.write_rows(out / f"first-{stage}-{run}.csv", m.FIRST_COLUMNS, [r for r in first if r["run"] == run])
        m.write_jsonl(out / f"terms-{stage}-{run}.jsonl", [t for t in terms if t["run"] == run])
        _settings_file(out / f"terms-{stage}-{run}.jsonl", reask=[m.method_now(e) for e in efforts])
    m.write_rows(out / f"second-{stage}.csv", m.SECOND_COLUMNS, second)
    _settings_file(out / f"second-{stage}.csv", wide_top_k=REASK_K if wide else None)


def _second(case=CASE, run="r1", method="reask-none", answer="가짜 답", **kw):
    return {"id": case["id"], "run": run, "method": method, "type": case["type"], "question": case["question"],
            "expected_ref": case["expected_ref"], "found": True, "answer": answer, "error": "", "picked_term": "가짜제습",
            "picked_used": True, "cost_usd": 0.0004} | kw


def _stub_cases(monkeypatch, cases):
    monkeypatch.setattr(_re(), "load_cases", lambda stage: cases)


def _judge(out, stage, verdict):
    """판정지에 모두 같은 판정을 적은 파일."""
    key = json.loads((out / f"reask-{stage}-blind-key.json").read_text(encoding="utf-8"))
    p = out / "verdicts.md"
    p.write_text("\n".join(f"답 {n}: {verdict}" for n in sorted({k["no"] for k in key})), encoding="utf-8")
    return p


def _s1_flow(out, monkeypatch, n=4, **second):
    cases = [CASE | {"id": f"p{i}"} for i in range(n)]
    _stub_cases(monkeypatch, cases)
    _freeze(out)
    runs = ("r1", "r2")
    _write_flow(out, [_first(c, r) for c in cases for r in runs], [_terms(c, r) for c in cases for r in runs],
                [_second(c, r, answer=f"답 {c['id']} {r}", **second) for c in cases for r in runs])


def test_gate_s1_pass_opens_s2(out, monkeypatch, capsys):
    m = _re()
    _s1_flow(out, monkeypatch)
    m.main(["judge-sheet", "s1"])
    sheet = (out / "reask-s1-blind-sheet.md").read_text(encoding="utf-8")
    assert sheet.count("**답 ") == 8 and "reask-none" not in sheet
    m.main(["gate", "s1", "--verdicts", str(_judge(out, "s1", "정답"))])
    m.require_stage("s2")
    printed = capsys.readouterr().out
    assert "가짜 답" not in printed and "가짜제습" not in printed and "가짜 질문" not in printed   # 화면에는 숫자·경로·해시만


def test_gate_prints_wide_result_but_only_reask_opens_s2(out, monkeypatch, capsys):
    m = _re()
    cases, runs = [CASE | {"id": f"p{i}"} for i in range(4)], ("r1", "r2")
    _stub_cases(monkeypatch, cases)
    _freeze(out)
    pairs = [(c, r) for c in cases for r in runs]
    _write_flow(out, [_first(c, r) for c, r in pairs], [_terms(c, r) for c, r in pairs],
                [_second(c, r, answer=f"답 {c['id']} {r}", found=c["id"] == "p0") for c, r in pairs]   # 되묻기는 맞는 답 2개뿐
                + [_second(c, r, method="wide", answer=f"넓힌 답 {c['id']} {r}", picked_term="", picked_used="") for c, r in pairs], wide=True)
    m.main(["judge-sheet", "s1"])
    verdicts = _judge(out, "s1", "정답")
    capsys.readouterr()
    m.main(["gate", "s1", "--verdicts", str(verdicts)])
    reask, wide = map(json.loads, capsys.readouterr().out.splitlines()[:2])
    assert (reask["counts"]["b"], reask["gate"]["pass"]) == (2, False)
    assert (wide["wide_counts"]["b"], wide["wide_gate"]["pass"]) == (8, True)
    assert not (out / "stage1-pass.json").exists()


def test_gate_s1_fail_or_error_does_not_open_s2(out, monkeypatch):
    m = _re()
    _s1_flow(out, monkeypatch)
    m.main(["judge-sheet", "s1"])
    m.main(["gate", "s1", "--verdicts", str(_judge(out, "s1", "환각"))])
    assert not (out / "stage1-pass.json").exists()


def test_gate_with_error_rows_leaves_decision_to_user(out, monkeypatch):
    m = _re()
    _s1_flow(out, monkeypatch, n=5)
    rows = m.read_rows(out / "second-s1.csv")
    rows[0] |= {"found": "", "answer": "AI_TIMEOUT", "error": "AI_TIMEOUT"}
    (out / "second-s1.csv").unlink()
    m.write_rows(out / "second-s1.csv", m.SECOND_COLUMNS, rows)
    m.main(["judge-sheet", "s1"])
    m.main(["gate", "s1", "--verdicts", str(_judge(out, "s1", "정답"))])
    assert not (out / "stage1-pass.json").exists()


def test_gate_with_terms_api_error_leaves_decision_to_user(out, monkeypatch):
    m = _re()
    _s1_flow(out, monkeypatch, n=5)
    path = out / "terms-s1-r1.jsonl"
    rows = m.read_jsonl(path)
    rows[0] |= {"terms": [], "reason": "api_error"}
    path.unlink()
    m.write_jsonl(path, rows)
    second = m.read_rows(out / "second-s1.csv")
    (out / "second-s1.csv").unlink()
    m.write_rows(out / "second-s1.csv", m.SECOND_COLUMNS, [r for r in second if (r["id"], r["run"]) != (rows[0]["id"], "r1")])
    m.main(["judge-sheet", "s1"])
    m.main(["gate", "s1", "--verdicts", str(_judge(out, "s1", "정답"))])
    assert not (out / "stage1-pass.json").exists()


@pytest.mark.parametrize("lost", ["first-s1-r2.csv", "terms-s1-r1.jsonl", "second-s1.csv"])
def test_gate_stops_on_half_written_results(out, monkeypatch, lost):
    # 돌다가 멈춘 실행은 앞줄만 남는다. 적은 줄 수로 세면 a가 작아지고 틀린 답이 빠진다
    m = _re()
    _s1_flow(out, monkeypatch)
    m.main(["judge-sheet", "s1"])
    verdicts = _judge(out, "s1", "정답")
    path = out / lost
    path.write_text("\n".join(path.read_text(encoding="utf-8").splitlines()[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        m.main(["gate", "s1", "--verdicts", str(verdicts)])


def test_terms_stopped_before_first_row_is_not_empty_result(out, monkeypatch):
    # 첫 호출에서 멈추면 0줄 파일이 남는다. 있어야 할 줄은 그 파일이 아니라 실행 설정과 1차 답으로 정한다
    m = _re()
    _stub_cases(monkeypatch, [CASE])
    _write_flow(out, [_first()], [], [], stage="s0", runs=("r1",), efforts=("none", "low"))
    for argv in (["pick-sheet", "s0"], ["judge-sheet", "s0"]):
        with pytest.raises(SystemExit):
            m.main(argv)
    assert not (out / "pick-s0-sheet.md").exists()


def test_terms_with_nothing_to_reask_may_be_empty(out, monkeypatch):
    m = _re()
    _stub_cases(monkeypatch, [CASE])
    _write_flow(out, [_first(found=True)], [], [], stage="s0", runs=("r1",))
    assert m.read_terms("s0") == [] and m.read_second("s0") == []


def test_second_wide_stopped_before_first_wide_row(out, monkeypatch):
    m = _re()
    _stub_cases(monkeypatch, [CASE])
    _write_flow(out, [_first()], [_terms()], [_second()], stage="s0", runs=("r1",), wide=True)
    with pytest.raises(SystemExit):
        m.main(["judge-sheet", "s0"])


@pytest.mark.parametrize("name", ["terms-s0-r1.settings.json", "second-s0.settings.json"])
def test_missing_run_settings_stops(out, monkeypatch, name):
    m = _re()
    _stub_cases(monkeypatch, [CASE])
    _write_flow(out, [_first()], [_terms()], [_second()], stage="s0", runs=("r1",))
    m.read_second("s0")
    (out / name).unlink()
    with pytest.raises(SystemExit):
        m.read_second("s0")


def test_judge_sheet_mixes_sentence_order(out, monkeypatch):
    # 다시 답 파일은 되묻기 줄이 먼저, 넓혀 답하기 줄이 나중이다. 그 순서로 적으면 넓혀 답하기만 찾은 문장이 끝에 모인다
    import re
    m = _re()
    cases = [CASE | {"id": f"p{i:02d}"} for i in range(12)]
    wide_only = {c["id"] for c in cases[::2]}
    _stub_cases(monkeypatch, cases)
    _write_flow(out, [_first(c) for c in cases], [_terms(c) for c in cases],
                [_second(c, found=c["id"] not in wide_only) for c in cases]
                + [_second(c, method="wide", picked_term="", picked_used="", found=c["id"] in wide_only) for c in cases],
                stage="s0", runs=("r1",), wide=True)
    monkeypatch.setattr(random, "SystemRandom", lambda: random.Random(7))
    m.main(["judge-sheet", "s0"])
    order = re.findall(r"^## (p\d+)", (out / "reask-s0-blind-sheet.md").read_text(encoding="utf-8"), re.MULTILINE)
    assert sorted(order) == [c["id"] for c in cases]
    assert set(order[-6:]) != wide_only and set(order[:6]) != wide_only


def test_table_has_numbers_only(out, monkeypatch, capsys):
    m = _re()
    _stub_cases(monkeypatch, [CASE, TRAP])
    efforts = ("none", "low")
    _write_flow(out, [_first(), _first(TRAP)], [_terms(c, effort=e) for c in (CASE, TRAP) for e in efforts],
                [_second(c, method=f"reask-{e}") for c in (CASE, TRAP) for e in efforts]
                + [_second(c, method="wide", picked_term="", picked_used="") for c in (CASE, TRAP)], stage="s0", runs=("r1",), efforts=efforts, wide=True)
    m.main(["judge-sheet", "s0"])
    capsys.readouterr()
    m.main(["table", "s0", "--verdicts", str(_judge(out, "s0", "정답"))])
    text = capsys.readouterr().out
    assert all(x in text for x in ("reask-none", "reask-low", "wide", "후보가 뜬 수", "조각에 없는 낱말", "함정에서 지어낸 답"))
    assert "가짜" not in text


def test_table_keeps_deploy_and_local_numbers_apart(out, monkeypatch, capsys):
    m = _re()
    other = CASE | {"id": "p2"}
    _stub_cases(monkeypatch, [CASE, other])
    _write_flow(out, [_first(), _first(other)],
                [_terms(reask_ms=100), _terms(other, reask_ms=300), _terms(effort="low"), _terms(other, effort="low", terms=(), reason="api_error", reask_ms=1, cost_usd=0)],
                [_second(latency_ms=1000), _second(other, latency_ms=4000), _second(method="reask-low", latency_ms=500)]
                + [_second(c, method="wide", picked_term="", picked_used="", latency_ms=6000, cost_usd=0.0009) for c in (CASE, other)],
                stage="s0", runs=("r1",), efforts=("none", "low"), wide=True)
    _time_file(out)
    m.main(["judge-sheet", "s0"])
    verdicts = _judge(out, "s0", "정답")
    capsys.readouterr()
    m.main(["table", "s0", "--verdicts", str(verdicts)])
    cells = [[x.strip() for x in line.strip("|").split("|")] for line in capsys.readouterr().out.splitlines()]
    assert cells[0] == ["항목", "reask-none", "reask-low", "wide"]
    table = {row[0]: row[1:] for row in cells[2:]}
    assert table["후보 요청 시간 평균 ms(배포)"] == ["2000.0", "2000.0", "-"]
    assert table["후보 요청 시간 가장 긴 값 ms(배포)"] == ["2000.0", "2000.0", "-"]
    assert table["후보 요청 시간 평균 ms(로컬)"] == ["200.0", "100.0", "-"]   # 실패한 요청은 시간에 넣지 않는다
    assert table["후보 요청 시간 가장 긴 값 ms(로컬)"] == ["300.0", "100.0", "-"]
    assert table["다시 답 시간 평균 ms(로컬)"] == ["2500.0", "500.0", "6000.0"]
    assert table["다시 답 시간 가장 긴 값 ms(로컬)"] == ["4000.0", "500.0", "6000.0"]
    assert table["후보 요청 한 번 비용 달러(로컬)"] == ["0.001", "0.001", "-"]
    assert table["다시 답 한 번 비용 달러(로컬)"] == ["0.0004", "0.0004", "0.0009"]
    assert table["후보가 뜬 수"] == ["2", "1", "-"] and table["고른 낱말이 쓰이지 않은 답"] == ["0", "0", "-"]
    assert table["맞는 답이 나온 문장"] == ["2", "1", "2"]


def test_error_answer_is_not_picked_not_used():   # 답을 못 받은 줄은 낱말이 쓰였는지 알 수 없다
    from app.core.errors import make_error
    m = _re()

    def complete(messages):
        raise make_error("AI_TIMEOUT")
    deps = dataclasses.replace(_deps([_chunk(1, "가짜제습 글")], {}), complete=complete)
    row = m.answer(CASE, "r1", "reask-none", deps, SETTINGS, picked="가짜제습")
    assert row["error"] == "AI_TIMEOUT" and row["picked_used"] == ""


def test_sentence_counts_either_run():
    # 두 회차 가운데 한 번이라도 해당하면 1. 한 문장이 맞는 답과 틀린 내용에 함께 들 수 있다
    other, third = CASE | {"id": "p2"}, CASE | {"id": "p3"}
    rows = [_unit("정답"), _unit("오답(경계)"), _unit("정답(경계)", case=other), _unit("정답", case=other),
            _unit(case=third, first={"found": True}), _unit(case=third, found=False),
            _unit("환각(경계)", case=TRAP), _unit("환각", case=TRAP), _unit("정답", case=TRAP | {"id": "t2"})]
    assert _re().sentence_counts(rows) == {"a": 3, "b": 2, "c": 1, "h": 1}


def test_gate_prints_sentence_counts_without_using_them(out, monkeypatch, capsys):
    m = _re()
    _s1_flow(out, monkeypatch, n=2)   # 답 4개, 문장 2개: 답 단위로는 b_min 4를 채운다
    m.main(["judge-sheet", "s1"])
    verdicts = _judge(out, "s1", "정답")
    capsys.readouterr()
    m.main(["gate", "s1", "--verdicts", str(verdicts)])
    line = json.loads(capsys.readouterr().out.splitlines()[0])
    assert line["counts"]["b"] == 4 and line["sentences"] == {"a": 2, "b": 2, "c": 0, "h": 0} and line["gate"]["pass"] is True


@pytest.mark.parametrize("lost", ["verdict", "key"])
def test_missing_verdict_message_hides_method_and_run(out, monkeypatch, lost):
    m = _re()
    _s1_flow(out, monkeypatch)
    m.main(["judge-sheet", "s1"])
    verdicts, key_path = _judge(out, "s1", "정답"), out / "reask-s1-blind-key.json"
    key = json.loads(key_path.read_text(encoding="utf-8"))
    no = key[0]["no"]
    if lost == "verdict":
        kept = [x for x in verdicts.read_text(encoding="utf-8").splitlines() if not x.startswith(f"답 {no}:")]
        verdicts.write_text("\n".join(kept), encoding="utf-8")
    else:
        key_path.write_text(json.dumps(key[1:]), encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        m.main(["gate", "s1", "--verdicts", str(verdicts)])
    message = str(stop.value)
    assert not any(x in message for x in ("reask", "none", "wide", "r1", "r2"))
    assert lost == "key" or str(no) in message


# ── 덮어쓰지 않기 ──
@pytest.mark.parametrize("name", ["reask-s1-blind-sheet.md", "reask-s1-blind-key.json"])
def test_judge_sheet_never_overwrites_sheet_or_key(out, monkeypatch, name):
    _s1_flow(out, monkeypatch)
    (out / name).write_text("먼저 있던 것", encoding="utf-8")
    before = sorted(p.name for p in out.iterdir())
    with pytest.raises(SystemExit):
        _re().main(["judge-sheet", "s1"])
    assert (out / name).read_text(encoding="utf-8") == "먼저 있던 것" and sorted(p.name for p in out.iterdir()) == before


def test_existing_result_stops_before_settings_and_ai(out, monkeypatch):
    m = _re()
    monkeypatch.setattr(m, "_production_settings", lambda: pytest.fail("AI를 부르기 전에 멈춰야 함"))
    (out / "first-s0-r1.csv").write_text("먼저 있던 것", encoding="utf-8")
    with pytest.raises(SystemExit):
        m.main(["first", "s0", "r1"])


def test_first_rejects_unknown_run_of_stage(out):
    with pytest.raises(SystemExit):   # 0단계는 1회차만
        _re().main(["first", "s0", "r2"])


# ── 시간 재기 ──
def test_time_refuses_production_url(out):
    for argv in (["--none", "https://pyeobom.help", "--low", "https://x.vercel.app"], ["--none", "https://x.vercel.app", "--low", "https://www.pyeobom.help"]):
        with pytest.raises((SystemExit, ValueError)):
            _re().main(["time", *argv])


def _reply(effort, **kw):
    return {"terms": ["가짜제습"], "reason": "ok", "latency_ms": 2000, "input_tokens": 1000, "output_tokens": 100,
            "reasoning_effort": effort, "reasoning_tokens": 7} | kw


@pytest.mark.parametrize("wrong", [{"reasoning_effort": "low"}, {"reasoning_effort": None}], ids=["swapped", "missing"])
def test_time_rows_stop_on_other_effort(wrong):
    cases = [CASE | {"id": f"r{i:02d}"} for i in range(1, 21)]
    with pytest.raises(SystemExit):
        _re().time_rows(cases, lambda effort, body: _reply(effort) | (wrong if effort == "none" else {}))


def test_time_rows_keep_http_errors_as_error_rows():   # 오류 응답에는 추론 설정이 없다: 멈추지 않고 오류 줄로 남긴다
    m = _re()
    rows = m.time_rows([CASE | {"id": "r01"}], lambda effort, body: {"error_code": "HTTP 504"} if effort == "low" else _reply(effort))
    assert [(r["effort"], r["error"], r["reasoning_tokens"]) for r in rows] == [("none", "", 7), ("low", "HTTP 504", 0)]


@pytest.fixture
def run_time(out, monkeypatch):
    """time 명령을 네트워크 없이 끝까지: health와 post_ask만 가짜. reply(몇 번째 요청, 설정) → 응답."""
    m = _re()
    import ingest.__main__
    monkeypatch.setattr(ingest.__main__, "load_env", lambda: None)
    monkeypatch.setattr(m.urllib.request, "urlopen", lambda req, timeout: io.StringIO('{"status": "ok"}'))
    _stub_cases(monkeypatch, [CASE | {"id": f"r{i:02d}", "question": f"가짜 질문 {i:02d}"} for i in range(1, 21)])
    sent = []

    def run(reply):
        def post(url, body, *, secret, path):
            effort = "none" if "none" in url else "low"
            sent.append((effort, body["question"], path))
            return reply(len(sent), effort)
        monkeypatch.setattr(m, "post_ask", post)
        m.main(["time", "--none", "https://none.vercel.app", "--low", "https://low.vercel.app"])
    run.sent = sent
    return run


def test_time_wakes_each_deploy_once_and_leaves_it_out(run_time, out, capsys):
    run_time(lambda n, effort: _reply(effort, latency_ms=11500 if n <= 2 else 9000 if n == 3 else 2000))
    assert run_time.sent[:2] == [("none", "가짜 질문 02", "/api/ask/terms"), ("low", "가짜 질문 02", "/api/ask/terms")]
    assert len(run_time.sent) == 22 and all(q != "가짜 질문 02" for _, q, _ in run_time.sent[2:])
    rows = _re().read_rows(out / "time.csv")
    assert len(rows) == 20 and {r["reasoning_tokens"] for r in rows} == {"7"}
    text = capsys.readouterr().out
    lines = [json.loads(line) for line in text.splitlines()]
    assert [(x["warm_up"], x["latency_ms"], x["cost_usd"]) for x in lines[:2]] == [(e, 11500, pytest.approx(0.00015)) for e in ("none", "low")]
    assert lines[2]["none"]["max_ms"] == 9000 and lines[2]["none"]["avg_ms"] == 2700   # 깨운 뒤 느린 줄은 빼지 않는다
    assert "가짜" not in text


@pytest.mark.parametrize("bad", [{"error_code": "HTTP 504"}, {"reason": "api_error"}, {"reason": "off"}, {"reasoning_effort": "none"}],
                         ids=["http", "api_error", "off", "effort"])
def test_time_stops_after_bad_wake_up(run_time, out, bad):
    with pytest.raises(SystemExit):
        run_time(lambda n, effort: ({} if "error_code" in bad else _reply(effort)) | bad if effort == "low" else _reply(effort))
    assert len(run_time.sent) == 2 and not list(out.iterdir())


def test_time_rows_alternate_and_stop_when_off():
    m = _re()
    cases = [CASE | {"id": f"r{i:02d}"} for i in range(1, 21)]
    calls = []

    def post(effort, body):
        calls.append((effort, body))
        return _reply(effort, reason="timeout" if effort == "low" else "ok")

    rows = m.time_rows(cases, post)
    assert [c[0] for c in calls[:4]] == ["none", "low", "low", "none"] and len(calls) == 20
    assert {r["id"] for r in rows} == {f"r{i:02d}" for i in range(1, 20, 2)} and "가짜" not in json.dumps(rows, ensure_ascii=False)
    s = m.time_summary(rows)
    assert s["low"]["timeout_rate"] == 1.0 and s["none"] == {"n": 10, "errors": 0, "avg_ms": 2000, "max_ms": 2000, "timeouts": 0,
                                                             "timeout_rate": 0.0, "avg_usd": pytest.approx(0.00015)}
    with pytest.raises(SystemExit):   # REASK_MODEL이 빠진 배포
        m.time_rows(cases, lambda effort, body: {"terms": [], "reason": "off", "latency_ms": 0})


def _time_row(i, effort, **kw):
    return {"id": f"r{i:02d}", "effort": effort, "reason": "ok", "latency_ms": 2000, "terms": 1, "input_tokens": 1000, "output_tokens": 100,
            "cost_usd": 0.00015, "error": ""} | kw


def _time_file(out, ms=2000, bad=None, bad_effort="none", drop=0):
    """bad: bad_effort 배포의 첫 줄을 바꿀 값. drop: 두 설정에서 뺄 끝 문장 수."""
    m = _re()
    rows = [_time_row(i, e, latency_ms=ms) for i in list(range(1, 20, 2))[:10 - drop] for e in ("none", "low")]
    if bad:
        rows[("none", "low").index(bad_effort)] |= bad
    m.write_rows(out / "time.csv", m.TIME_COLUMNS, rows)


FAILED = {"http": {"error": "HTTP 504", "latency_ms": "", "reason": "", "cost_usd": 0},
          "api_error": {"reason": "api_error", "latency_ms": 100, "cost_usd": 0}}


@pytest.mark.parametrize("kind", FAILED)
def test_time_summary_counts_failures_apart(kind):  # 빨리 실패한 줄이 평균을 짧게 만들지 않게
    s = _re().time_summary([_time_row(1, "none"), _time_row(3, "none", reason="timeout", latency_ms=8000), _time_row(5, "none", **FAILED[kind])])
    assert (s["none"]["n"], s["none"]["errors"], s["none"]["avg_ms"], s["none"]["timeout_rate"]) == (2, 1, 5000, 0.5)


@pytest.mark.parametrize("kw", [{"bad": FAILED["http"]}, {"bad": FAILED["api_error"]}, {"drop": 1}], ids=["http", "api_error", "nine-rows"])
def test_freeze_stops_when_chosen_effort_has_errors_or_missing_rows(out, kw):
    _time_file(out, **kw)
    with pytest.raises(SystemExit):
        _re().main(["freeze", "--adr-commit", _head(out), "--criteria", str(_criteria(out))])
    assert not (out / "frozen.json").exists()


def test_freeze_ignores_errors_of_other_effort(out):
    _time_file(out, bad=FAILED["http"], bad_effort="low")
    _re().main(["freeze", "--adr-commit", _head(out), "--criteria", str(_criteria(out))])
    assert (out / "frozen.json").exists()


def _criteria(out, data=CRITERIA):
    p = out.parent / "criteria.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def test_freeze_writes_method_and_criteria_once(out):
    m = _re()
    _time_file(out)
    argv = ["freeze", "--adr-commit", _head(out), "--criteria", str(_criteria(out))]
    m.main(argv)
    m.require_stage("s1", efforts=["none"])
    assert json.loads((out / "frozen.json").read_text(encoding="utf-8"))["criteria"] == CRITERIA
    with pytest.raises(SystemExit):
        m.main(argv)


@pytest.mark.parametrize("stage", ["s1", "s2"])
def test_criteria_with_old_c_max_stops(stage):   # 오답과 환각을 합쳐 세던 옛 칸
    m = _re()
    assert m.check_criteria(CRITERIA) == CRITERIA
    new = CRITERIA[stage]
    old = {k: v for k, v in new.items() if k not in ("wrong_max", "halluc_max")} | {"c_max": 0}
    for limits in (old, new | {"c_max": 0}):
        with pytest.raises(SystemExit):
            m.check_criteria(CRITERIA | {stage: limits})


@pytest.mark.parametrize("broken", ["time", "missing-key", "effort"])
def test_freeze_stops_without_file(out, broken):
    m = _re()
    _time_file(out, ms=5000 if broken == "time" else 2000)   # 시간 기준을 못 넘으면 고정하지 않는다
    data = {"time": CRITERIA, "missing-key": CRITERIA | {"s2": {"b_min": 4}}, "effort": CRITERIA | {"effort": "medium"}}[broken]
    with pytest.raises(SystemExit):
        m.main(["freeze", "--adr-commit", _head(out), "--criteria", str(_criteria(out, data))])
    assert not (out / "frozen.json").exists()


def test_post_ask_default_path_unchanged():
    from measure.preview_time import post_ask
    seen = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout):
        seen.append(req.full_url)
        return Resp(b"{}")
    post_ask("https://x.vercel.app/", {}, secret=None, opener=opener)
    post_ask("https://x.vercel.app", {}, secret=None, opener=opener, path="/api/ask/terms")
    assert seen == ["https://x.vercel.app/api/ask?debug=true", "https://x.vercel.app/api/ask/terms?debug=true"]


def test_preview_refs_file_hash():
    raw = (_re().HERE / "reask_preview_refs.csv").read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(raw).hexdigest() == "99f179258ec66290b45d956e6e0cd8c66381ec5e4edfa66fdaa215902bfe84b8"
    assert len(list(csv.DictReader(io.StringIO(raw.decode("utf-8"))))) == 20
