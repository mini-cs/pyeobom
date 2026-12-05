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
