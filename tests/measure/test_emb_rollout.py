"""v2.2 임베딩 large 깊게 측정: 세트·관문·판단·반영 도구(계획 Task 2·3·5). DB·AI 없이 가짜로만."""
import contextlib
import hashlib
import json
import subprocess

import pytest

from measure import emb_rollout
from measure.emb_rollout import (ADR046, FX21, HELDOUT_COLUMNS, add_model_rows, build_heldout, fx21_cases,
                                 missing_model_chunks, require_open_file, write_cases)
from measure.v17_bundle import BundleChunk


# ── 열기 파일(결정기록 046) ──
def _git(repo, *args) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(exist_ok=True)  # 한 테스트에서 여러 번 불러도 같은 저장소
    _git(repo, "init", "-q")
    return repo


def _commit(repo, msg, *, with_046=True) -> str:
    if with_046:
        (repo / ADR046).parent.mkdir(parents=True, exist_ok=True)
        (repo / ADR046).write_text(f"가짜 046 {msg}\n", encoding="utf-8")
        _git(repo, "add", ADR046)
    _git(repo, "-c", "user.name=test", "-c", "user.email=test@example.invalid", "commit", "-q", "--allow-empty", "-m", msg)
    return _git(repo, "rev-parse", "HEAD")


def _open_file(path, commit, record="046"):
    path.write_text(json.dumps({"decision_record": record, "commit": commit, "written_at": "2026-12-06T09:00:00"}),
                    encoding="utf-8")
    return path


def _opened(tmp_path):
    repo = _repo(tmp_path)
    return _open_file(tmp_path / "open.json", _commit(repo, "A")), repo


def test_open_file_requires_046_in_commit(tmp_path):
    repo = _repo(tmp_path)
    before = _commit(repo, "046 앞", with_046=False)
    after = _commit(repo, "046")
    assert require_open_file(_open_file(tmp_path / "ok.json", after), repo=repo)["commit"] == after
    with pytest.raises(SystemExit):
        require_open_file(_open_file(tmp_path / "before.json", before), repo=repo)
    with pytest.raises(SystemExit):  # 041 열기 파일로는 열지 않음
        require_open_file(_open_file(tmp_path / "041.json", after, record="041"), repo=repo)


# ── 남은 사람 문장 파일 ──
ROW = {"id": "h1-1", "card": "1", "respondent": "3", "model_id": "washer-lg-fx25", "question": "가짜 질문",
       "expected_ref": "chunk:12|chunk:300", "type": "paraphrase", "expected_found": "true", "note": ""}
BACKUP = {12: ("manual-lg-fx25", 41)}


def _build(tmp_path, rows=(ROW,), out=None, opened=None):
    open_file, repo = opened or _opened(tmp_path)
    return build_heldout(list(rows), out or tmp_path / "heldout.csv", backup=BACKUP, open_file=open_file, repo=repo)


def test_build_heldout_requires_open_file(tmp_path):
    with pytest.raises(SystemExit):
        _build(tmp_path, opened=(tmp_path / "no-open.json", _repo(tmp_path)))
    assert not (tmp_path / "heldout.csv").exists()


def test_build_heldout_converts_old_chunk_refs(tmp_path):
    from measure.search_eval import read_cases
    out = tmp_path / "heldout.csv"
    got = _build(tmp_path, out=out)
    data = out.read_bytes()
    assert data.startswith("# 남은 사람 문장(v2.2): 11/13까지 받은 새 응답자 3명의 개발용 카드 문장, 결정기록 046\n".encode())
    assert b"\r" not in data
    assert read_cases(out)[0]["expected_ref"] == "manual:41|chunk:300"
    assert got == {"rows": 1, "sha256": hashlib.sha256(data).hexdigest(), "converted_rows": 1}


def test_build_heldout_trap_ref_mismatch_stops(tmp_path):
    for i, bad in enumerate((ROW | {"type": "trap"}, ROW | {"expected_ref": ""})):  # 함정인데 근거 있음 / 함정 아닌데 근거 없음
        with pytest.raises(SystemExit):
            _build(tmp_path, rows=[bad], out=tmp_path / f"out{i}.csv")
    assert not list(tmp_path.glob("out*.csv"))


def test_build_heldout_refuses_existing_out(tmp_path):
    out = tmp_path / "heldout.csv"
    out.write_text("그대로", encoding="utf-8")
    with pytest.raises(SystemExit):
        _build(tmp_path, out=out)
    assert out.read_text(encoding="utf-8") == "그대로"


def test_build_heldout_duplicate_ids_or_columns_stop(tmp_path):  # Interfaces: id가 겹치거나 열이 다르면 멈춤
    with pytest.raises(SystemExit):
        _build(tmp_path, rows=[ROW, ROW | {"question": "다른 가짜 질문"}])
    with pytest.raises(SystemExit):
        _build(tmp_path, rows=[{k: v for k, v in ROW.items() if k != "note"}])
    assert not (tmp_path / "heldout.csv").exists()


# ── FX21 확인 질문 ──
def test_fx21_cases_maps_pages():
    q2 = next(r for r in fx21_cases() if r["card"] == "q2")
    assert q2 | {"question": ""} == {"id": "fx21-q2", "card": "q2", "respondent": "", "model_id": FX21, "question": "",
                                     "expected_ref": "manual:17|manual:21", "type": "confirm", "expected_found": "true",
                                     "note": "사용법"}
    assert list(q2) == HELDOUT_COLUMNS


def test_fx21_cases_non_manual_source_stops(tmp_path):
    path = tmp_path / "confirm.csv"
    path.write_text("qid,kind,question,expected_pages,source\nq1,사용법,가짜 질문,16,guide\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        fx21_cases(path)


def test_write_cases_lf_hash_and_refuses_existing(tmp_path):  # 계획 목록 밖: write_cases 자체
    out = tmp_path / "cases.csv"
    sha = write_cases([ROW], out)
    assert sha == hashlib.sha256(out.read_bytes()).hexdigest() and b"\r" not in out.read_bytes()
    with pytest.raises(SystemExit):
        write_cases([ROW], out)


# ── FX21 실험 조각(bundle_chunks emb_large에 FX21 행만 더함) ──
def _chunk(i):
    return BundleChunk(i, "manual-lg-fx21wnc", i, f"가짜 조각 {i}")


def test_missing_model_chunks_only_missing_ids():
    assert missing_model_chunks([_chunk(3), _chunk(1), _chunk(2)], {2}) == [_chunk(1), _chunk(3)]


class _WriteConn:
    def __init__(self):
        self.log = []

    def commit(self):
        self.log.append("commit")

    def transaction(self):
        self.log.append("transaction")
        return contextlib.nullcontext()

    def cursor(self):
        return contextlib.nullcontext(self)

    def executemany(self, sql, rows):
        self.log.append(("executemany", sql, rows))


def _db(monkeypatch, chunks, bundle_ids):
    monkeypatch.setattr(emb_rollout, "_model_chunks", lambda conn, model_id: chunks)
    monkeypatch.setattr(emb_rollout, "_bundle_ids", lambda conn, bundle: bundle_ids)


def test_add_model_rows_inserts_after_all_embeddings(monkeypatch):
    _db(monkeypatch, [_chunk(1), _chunk(2), _chunk(3)], {2})
    conn = _WriteConn()

    def failing(texts, **kw):
        raise RuntimeError("임베딩 실패")
    with pytest.raises(RuntimeError):
        add_model_rows(FX21, conn=conn, embed=failing)
    assert not any(isinstance(x, tuple) for x in conn.log) and "transaction" not in conn.log

    seen = {}
    conn = _WriteConn()
    n = add_model_rows(FX21, conn=conn, embed=lambda texts, **kw: seen.update(kw, texts=texts) or [[0.1]] * len(texts))
    assert n == 2 and seen == {"model": "text-embedding-3-large", "dimensions": 1536, "texts": ["가짜 조각 1", "가짜 조각 3"]}
    rows = conn.log[-1][2]
    assert [r[:2] for r in rows] == [("emb_large", 1), ("emb_large", 3)]


def test_add_model_rows_nothing_to_add_stops(monkeypatch):
    _db(monkeypatch, [_chunk(1)], {1})
    conn = _WriteConn()
    with pytest.raises(SystemExit):
        add_model_rows(FX21, conn=conn, embed=lambda texts, **kw: pytest.fail("임베딩하면 안 됨"))
    assert conn.log == []


# ── Task 3: 판단 계산 ──
def _late(name):  # 부를 때 찾는다: 아직 없는 이름 하나가 이 파일의 다른 테스트까지 막지 않게
    return lambda *a, **kw: getattr(emb_rollout, name)(*a, **kw)


(ai_direction, ai_test, count17, decide, load_cards, parse_ai_lines, read_verdicts,
 three_way) = map(_late, ["ai_direction", "ai_test", "count17", "decide", "load_cards", "parse_ai_lines", "read_verdicts",
                          "three_way"])


def test_load_cards_trap_card_21():
    cards = load_cards()
    assert len(cards) == 22 and cards["21"]["type"] == "trap" and cards["21"]["expected_ref"] == ""
    assert "chunk:300" in cards["1"]["expected_ref"].split("|") and cards["1"]["type"] == "paraphrase"


def test_load_cards_reads_fx21_cards(tmp_path):  # 계획 목록 밖: FX21 카드 파일 읽기
    path = tmp_path / "fx21.json"
    path.write_text(json.dumps([{"card": "f1", "model_id": FX21, "expected_ref": "manual:50", "text": "가짜 카드"}]),
                    encoding="utf-8")
    assert load_cards(path)["f1"] == {"model_id": FX21, "expected_ref": "manual:50", "type": "paraphrase"}


TWO = {"1": {"model_id": "washer-lg-fx25", "expected_ref": "manual:43", "type": "paraphrase"},
       "21": {"model_id": "aircon-lg-sq06fa1wds", "expected_ref": "", "type": "trap"}}


def test_parse_ai_lines_ok():
    text = "\n".join(f"{c}\t가짜 문장 {c}-{k}" for c in ("1", "21") for k in range(3)) + "\n\n"
    rows = parse_ai_lines(text, TWO)
    assert len(rows) == 6 and [r["id"] for r in rows[:3]] == ["ai1-1", "ai1-2", "ai1-3"]
    assert list(rows[0]) == HELDOUT_COLUMNS and rows[0]["respondent"] == "gemini"
    assert rows[3]["type"] == "trap" and rows[3]["expected_ref"] == "" and rows[3]["expected_found"] == "false"


def test_parse_ai_lines_wrong_count_stops():
    text = "\n".join(f"{c}\t가짜 문장 {k}" for c in ("1", "21") for k in range(3 if c == "1" else 2))
    with pytest.raises(SystemExit):
        parse_ai_lines(text, TWO)


def test_parse_ai_lines_unknown_card_stops():
    text = "\n".join(f"{c}\t가짜 문장 {k}" for c in ("1", "21") for k in range(3)) + "\n9\t가짜 문장"
    with pytest.raises(SystemExit):
        parse_ai_lines(text, TWO)
    with pytest.raises(SystemExit):  # 빈 문장
        parse_ai_lines("\n".join(f"{c}\t{'' if (c, k) == ('1', 0) else '가짜'}" for c in ("1", "21") for k in range(3)), TWO)


def _hits(hit, n):
    return [{"rank": 1}] * hit + [{"rank": None}] * (n - hit)


def _ai(human_base, human_cand, ai_base, ai_cand):
    return ai_test({"production": _hits(*human_base), "emb_large": _hits(*human_cand)},
                   {"production": _hits(*ai_base), "emb_large": _hits(*ai_cand)})


def test_ai_test_pass():
    r = _ai((13, 26), (21, 26), (40, 63), (50, 63))
    assert r["direction_ok"] and r["easiness_ok"] and r["ok"]
    assert r["ai"]["production"]["rate"] == 0.6349 and r["human"]["production"]["rate"] == 0.5


def test_ai_test_too_easy_fails():
    r = _ai((13, 26), (21, 26), (60, 63), (62, 63))
    assert r["direction_ok"] and not r["easiness_ok"] and not r["ok"]


def test_ai_test_zero_direction_counts_as_different():
    r = _ai((13, 26), (21, 26), (40, 63), (40, 63))
    assert not r["direction_ok"] and not r["ok"]


def test_ai_direction_10pp_rounds_up():
    assert ai_direction({"production": _hits(10, 18), "emb_large": _hits(8, 18)})["ok"]
    r = ai_direction({"production": _hits(10, 18), "emb_large": _hits(7, 18)})
    assert r["need"] == 2 and not r["ok"]


def test_read_verdicts_parses_notes(tmp_path):
    path = tmp_path / "v.md"
    path.write_text("# 판정\n- **답 558**: 정답(경계) (메모)\n답 120: 환각\n", encoding="utf-8")
    assert read_verdicts(path) == {558: "정답(경계)", 120: "환각"}
    path.write_text("답 1: 모름\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        read_verdicts(path)
    path.write_text("답 1: 정답\n답 1: 오답\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        read_verdicts(path)


def _row(method="m0", found=True, type_="paraphrase", verdict="정답", error="", id_="a", run="r1"):
    return {"id": id_, "method": method, "run": run, "found": str(found), "type": type_, "human_verdict": verdict, "error": error}


def test_three_way_trap_not_found_is_correct():
    r = three_way([_row(found=False, type_="trap", verdict="")])["m0"]
    assert (r["맞는 답"], r["답이 있는데 못 찾음"], r["틀린 내용"], r["n"]) == (1, 0, 0, 1)


def test_three_way_nontrap_not_found_is_missed():
    r = three_way([_row(found=False, verdict=""), _row(id_="b")])["m0"]
    assert (r["맞는 답"], r["답이 있는데 못 찾음"], r["n"]) == (1, 1, 2) and r["per10"]["답이 있는데 못 찾음"] == 5.0


def test_three_way_found_wrong_is_wrong():
    r = three_way([_row(verdict="오답(경계)"), _row(verdict="환각", id_="b"), _row(verdict="정답(경계)", id_="c")])["m0"]
    assert (r["맞는 답"], r["틀린 내용"], r["n"]) == (1, 2, 3)


def test_three_way_excludes_error_rows():
    r = three_way([_row(error="SERVICE_UNAVAILABLE", found=False, verdict=""), _row(id_="b")])["m0"]
    assert r["오류"] == 1 and r["n"] == 1 and r["맞는 답"] == 1


def test_count17_two_runs():
    rows = [_row(verdict="정답"), _row(verdict="정답(경계)", run="r2"),
            _row(verdict="정답", id_="b"), _row(verdict="환각(경계)", id_="b", run="r2")]
    assert count17(rows)["m0"] == {"정답": 1, "오답": 0, "환각": 1, "n": 2}


def _v17(base_ok, cand_ok, cand_halluc=0, n=10):
    return {"m0": {"정답": base_ok, "오답": n - base_ok, "환각": 0, "n": n},
            "emb_large": {"정답": cand_ok, "오답": n - cand_ok - cand_halluc, "환각": cand_halluc, "n": n}}


def _decide(**kw):
    args = {"time": {"diff_ms": 100.0}, "cost": {"ratio": 1.1}, "fx21": _v17(8, 8), "heldout": _v17(10, 10, n=12),
            "heldout_n": 12, "ai_test_result": {"ok": True}, "ai_dir": {"ok": True}, "ledger_total": 0.3, "balance": 1.5} | kw
    return decide(**args)


def test_decide_all_pass_is_rollout():  # 계획 목록 밖: 기본(모두 통과)이 "반영"인지
    r = _decide()
    assert r["all_ok"] and r["conclusion"] == "반영"


def test_decide_time_line_500():
    assert _decide(time={"diff_ms": 500.0})["c1_time"]["ok"]
    r = _decide(time={"diff_ms": 500.1})
    assert not r["c1_time"]["ok"] and not r["all_ok"] and r["conclusion"] == "반영 안 함"


def test_decide_fx21_minus_one():
    assert _decide(fx21=_v17(8, 7))["c2"]["ok"]
    assert not _decide(fx21=_v17(8, 6))["c2"]["ok"]
    assert not _decide(fx21=_v17(8, 8, cand_halluc=1))["c2"]["ok"]


def test_decide_heldout_under_10_not_used():
    r = _decide(heldout=_v17(6, 3, n=9), heldout_n=9)
    assert r["c3"]["used"] is False and not r["c3"]["ok"] and r["all_ok"]
    assert _decide(heldout=_v17(6, 3, n=12))["all_ok"] is False


def test_decide_c4b_not_used_when_c4a_fails():
    r = _decide(ai_test_result={"ok": False}, ai_dir={"ok": False})
    assert r["c4b"]["used"] is False and r["all_ok"]
    assert _decide(ai_dir={"ok": False})["all_ok"] is False


def test_decide_budget_and_balance():
    assert _decide(ledger_total=0.5)["c5"]["ok"]
    assert not _decide(ledger_total=0.51)["c5"]["ok"]
    assert not _decide(balance=0.99)["c5"]["ok"]


def test_decide_cost_ratio_line():  # 계획 목록 밖: 비용 1.5배(오류 뺀 비율이 있으면 그것도)
    assert _decide(cost={"ratio": 1.5})["c1_cost"]["ok"]
    assert not _decide(cost={"ratio": 1.51})["c1_cost"]["ok"]
    assert not _decide(cost={"ratio": 1.2, "ratio_without_errors": 1.6})["c1_cost"]["ok"]


def test_attach_verdicts_by_id_method_run():  # 계획 목록 밖: 대응표 (id, method, run) → 번호 → 판정, 빠지면 멈춤
    rows = [_row(verdict=""), _row(method="emb_large", verdict="")]
    key = [{"id": "a", "method": "m0", "run": "r1", "no": 101}, {"id": "a", "method": "emb_large", "run": "r1", "no": 102}]
    got = emb_rollout.attach_verdicts(rows, key, {101: "정답", 102: "환각"})
    assert [r["human_verdict"] for r in got] == ["정답", "환각"]
    with pytest.raises(SystemExit):
        emb_rollout.attach_verdicts(rows, key, {101: "정답"})
    with pytest.raises(SystemExit):
        emb_rollout.attach_verdicts(rows + [_row(run="r2", verdict="")], key, {101: "정답", 102: "환각"})


# ── Task 5: 반영 도구(운영 chunks 임베딩 바꾸기·되돌리기) ──
def test_backup_refuses_existing(tmp_path):
    out = tmp_path / "backup.jsonl"
    sha = emb_rollout.backup_embeddings([(1, "[0.1,0.2]"), (2, "[0.3,0.4]")], out)
    assert sha == hashlib.sha256(out.read_bytes()).hexdigest()
    assert [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()] == [
        {"id": 1, "embedding": "[0.1,0.2]"}, {"id": 2, "embedding": "[0.3,0.4]"}]
    with pytest.raises(SystemExit):
        emb_rollout.backup_embeddings([(1, "[9]")], out)
    assert hashlib.sha256(out.read_bytes()).hexdigest() == sha


def test_plan_reuses_same_text_only():
    production = [BundleChunk(1, "manual-a", 3, "같은 글"), BundleChunk(2, "manual-a", 4, "운영 글"), BundleChunk(3, "guide-b", None, "새 글")]
    bundle = {1: (BundleChunk(1, "manual-a", 3, "같은 글"), "[0.1]"), 2: (BundleChunk(2, "manual-a", 4, "다른 글"), "[0.2]")}
    reuse, todo = emb_rollout.plan_new_embeddings(production, bundle)
    assert reuse == {1: "[0.1]"} and [c.id for c in todo] == [2, 3]


class _UpdateConn:
    def __init__(self, rowcount=None):
        self.log, self.rowcount = [], rowcount or {}

    def transaction(self):
        conn = self

        class Tx:
            def __enter__(self):
                conn.log.append("begin")

            def __exit__(self, exc_type, *a):
                conn.log.append("rollback" if exc_type else "commit")
                return False
        return Tx()

    def cursor(self):
        conn = self

        class Cur:
            rowcount = 0

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, params):
                conn.log.append(("update", params[1]))
                self.rowcount = conn.rowcount.get(params[1], 1)
        return Cur()


def test_apply_embeddings_ids_mismatch_stops_before_db():
    conn = _UpdateConn()
    with pytest.raises(SystemExit):
        emb_rollout.apply_embeddings(conn, {1: "[0.1]"}, {1, 2})
    assert conn.log == []


def test_apply_embeddings_rolls_back_on_count_mismatch():
    conn = _UpdateConn(rowcount={2: 0})
    with pytest.raises(Exception):
        emb_rollout.apply_embeddings(conn, {1: "[0.1]", 2: "[0.2]"}, {1, 2})
    assert conn.log[0] == "begin" and conn.log[-1] == "rollback"
    ok = _UpdateConn()
    assert emb_rollout.apply_embeddings(ok, {1: "[0.1]", 2: "[0.2]"}, {1, 2}) == 2 and ok.log[-1] == "commit"


def test_restore_hash_mismatch_stops(tmp_path):
    out = tmp_path / "backup.jsonl"
    sha = emb_rollout.backup_embeddings([(1, "[0.1]")], out)
    conn = _UpdateConn()
    with pytest.raises(SystemExit):
        emb_rollout.restore(conn, out, "0" * 64, {1})
    assert conn.log == []
    assert emb_rollout.restore(conn, out, sha, {1}) == 1 and conn.log == ["begin", ("update", 1), "commit"]


def test_restore_stops_when_current_ids_differ_from_backup(tmp_path):  # 사용자 결정 (226) Minor 3
    out = tmp_path / "backup.jsonl"
    sha = emb_rollout.backup_embeddings([(1, "[0.1]"), (2, "[0.2]")], out)
    for current in ({1, 2, 3}, {1}):  # 백업 뒤 운영에 행이 더해짐 / 빠짐
        conn = _UpdateConn()
        with pytest.raises(SystemExit):
            emb_rollout.restore(conn, out, sha, current)
        assert conn.log == []


@pytest.mark.parametrize("argv", [["rollout-apply"], ["rollout-restore", "0" * 64]])
def test_rollout_apply_requires_user_approved_flag(monkeypatch, argv):
    import ingest.__main__ as ingest_main
    monkeypatch.setattr(ingest_main, "load_env", lambda: pytest.fail("DB 설정을 읽으면 안 됨"))
    with pytest.raises(SystemExit) as e:
        emb_rollout.main(argv)
    assert str(e.value).startswith(argv[0]) and "--user-approved" in str(e.value)  # 사용법 글이 아니라 확인 플래그로 멈춤
