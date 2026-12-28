"""빠진 쪽 복사본과 바꾸기 도구(사진으로 묻기 1단계 Task 5). 가짜 연결로만 시험한다(DB · AI 호출 0)."""
import contextlib
import hashlib
import json

import pytest

from measure import read_pages_rollout as rr
from measure.read_pages_rollout import BUNDLE, TARGETS, NewChunk, apply_new, backup, copy_problems, restore, store_copy
from measure.v17_bundle import COPY_BUNDLES, MANUAL_ID_BASE, SAME_TEXT_BUNDLES

WD, SQ, FX = "manual-samsung-wd90h25", "manual-lg-sq06fa1wds", "manual-lg-fx25"
ROWS = [(298, "guide-x", None, "가이드", "[0.1]"), (400, FX, 79, "다른 문서 79쪽", "[0.2]"),
        (500, SQ, 1, "깨진 표지", "[0.3]"), (501, SQ, 2, "본문", "[0.4]"),
        (600, WD, 78, "78쪽", "[0.5]"), (601, WD, 79, "깨진 가", "[0.6]"), (602, WD, 79, "깨진 나", "[0.7]"),
        (603, WD, 80, "깨진 다", "[0.8]")]
OLD = [r for r in ROWS if r[0] in (500, 601, 602, 603)]
NEW = [NewChunk(SQ, 1, "읽은 표지", "[1.1]"), NewChunk(WD, 79, "읽은 보증", "[1.2]"), NewChunk(WD, 80, "읽은 안내", "[1.3]")]


class FakeConn:
    """chunks 표를 흉내 낸다. 트랜잭션이 예외로 끝나면 행을 되돌리고 log에 rollback을 남긴다."""

    def __init__(self, rows=ROWS, *, bundle_exists=False, variants=None, lose=()):
        self.chunks, self.bundle, self.log = list(rows), [], []
        self._exists, self._variants, self._lose = bundle_exists, variants, lose
        self._next, self.rowcount, self._result, self.in_block = 900, 0, [], False

    def commit(self):
        self.log.append("close-implicit")

    @contextlib.contextmanager
    def transaction(self):
        saved = (list(self.chunks), list(self.bundle))
        self.log.append("begin")
        self.in_block = True
        try:
            yield
        except BaseException:
            self.chunks, self.bundle = saved
            self.log.append("rollback")
            raise
        finally:
            self.in_block = False
        self.log.append("commit")

    def _targets(self, params):
        """조건 값 (문서, 쪽들, 문서, 쪽들 …)에 맞는 행."""
        pages = dict(zip(params[::2], map(tuple, params[1::2])))
        return [r for r in self.chunks if r[2] in pages.get(r[1], ())]

    def execute(self, sql, params=()):
        verb = " ".join(sql.split())
        if "doc_id = %s" in verb:  # 가짜 연결은 넘긴 값만 보므로 조건 글은 여기서 본다(틀리면 다른 쪽까지 지워진다)
            assert "(doc_id = %s AND page = ANY(%s)) OR (doc_id = %s AND page = ANY(%s))" in verb
        if self.in_block and verb.startswith("SELECT id, doc_id") and "FROM chunks" in verb:
            assert verb.endswith("FOR UPDATE")  # 견준 뒤 지우기 전에 다른 연결이 바꾸지 못하게
        if verb.startswith("SELECT 1 FROM bundle_chunks"):
            self._result = [(1,)] if self._exists else []
        elif verb.startswith("SELECT id, doc_id, page, content FROM bundle_chunks"):
            assert verb.endswith("WHERE bundle = %s AND id >= %s ORDER BY id")
            self._result = sorted(r[1:5] for r in self.bundle if r[0] == params[0] and r[1] >= params[1])
        elif verb.startswith("SELECT count(*) FROM bundle_chunks"):
            assert verb.endswith("WHERE bundle = %s AND id = %s AND embedding = %s::vector")
            self._result = [(sum(r[:2] == tuple(params[:2]) and json.loads(r[5]) == json.loads(params[2]) for r in self.bundle),)]
        elif verb.startswith("SELECT to_regclass"):
            self._result = [(None if self._variants is None else "chunk_variants",)]
        elif verb.startswith("SELECT count(*) FROM chunk_variants"):
            self._result = [(self._variants,)]
        elif verb.startswith("SELECT count(*) FROM chunks"):
            self._result = [(len(self._targets(params) if params else self.chunks),)]
        elif verb.startswith("SELECT id, doc_id, page, content"):
            self._result = sorted(self._targets(params))
        elif verb.startswith("INSERT INTO bundle_chunks") and "FROM chunks" in verb:
            assert "IS NOT TRUE" in verb  # 쪽이 없는(NULL) 행이 조건에서 빠지지 않게
            out = self._targets(params[1:])
            copied = [(params[0], *r) for r in self.chunks if r not in out]
            self._write("copy", len(copied), lambda: self.bundle.extend(copied))
        elif verb.startswith("INSERT INTO bundle_chunks"):
            self._write("bundle-insert", 1, lambda: self.bundle.append(tuple(params)))
        elif verb.startswith("DELETE FROM chunks"):
            gone = self._targets(params) if "doc_id" in verb else [r for r in self.chunks if r[0] in params[0]]
            self._write("delete", len(gone), lambda: [self.chunks.remove(r) for r in gone])
        elif verb.startswith("INSERT INTO chunks (id,"):
            self._write("insert", 1, lambda: self.chunks.append(tuple(params)))
        elif verb.startswith("INSERT INTO chunks"):
            self._next += 1
            self._write("insert", 1, lambda: self.chunks.append((self._next, *params)))
        else:
            raise AssertionError(verb)
        return self

    def _write(self, kind, count, do):
        assert self.in_block, "쓰기는 트랜잭션 안에서만"
        self.log.append(kind)
        do()
        self.rowcount = 0 if kind in self._lose else count

    def fetchone(self):
        return self._result[0] if self._result else None

    def fetchall(self):
        return self._result


def _writes(conn):
    return [x for x in conn.log if x in ("copy", "bundle-insert", "delete", "insert")]


def _copied(rows=ROWS, *, new=NEW, **kw):
    """복사본에 새 조각이 이미 저장된 연결."""
    conn = FakeConn(rows, **kw)
    conn.bundle = [(BUNDLE, MANUAL_ID_BASE + i, c.doc_id, c.page, c.content, c.embedding) for i, c in enumerate(new)]
    return conn


def _backup(tmp_path, conn=None):
    path = tmp_path / "backup.jsonl"
    return path, backup(conn or FakeConn(), path)["sha256"]


# ── 새 조각 ──
def _read_list(monkeypatch, tmp_path, listed):
    from ingest import read_pages
    monkeypatch.setattr(read_pages, "MANIFEST", tmp_path / "read_pages.json")
    (tmp_path / "read_pages.json").write_text(json.dumps(listed), encoding="utf-8")


def test_new_rows_only_target_pages(monkeypatch, tmp_path):
    _read_list(monkeypatch, tmp_path, {WD: {"79": "x", "80": "x"}, SQ: {"1": "x"}})
    chunks = {WD: [(78, "78쪽"), (79, "가"), (79, "나"), (80, "다")], SQ: [(1, "표지"), (2, "본문")]}
    monkeypatch.setattr(rr, "build_chunks", lambda doc: (chunks[doc["id"]], 0))
    assert rr.new_chunk_rows() == [(WD, 79, "가"), (WD, 79, "나"), (WD, 80, "다"), (SQ, 1, "표지")]


def test_new_rows_stop_when_page_is_not_read_yet(monkeypatch, tmp_path):
    _read_list(monkeypatch, tmp_path, {WD: {"79": "x"}, SQ: {"1": "x"}})  # 80쪽을 아직 읽지 않음: 깨진 PDF 글이 새 조각이 된다
    monkeypatch.setattr(rr, "build_chunks", lambda doc: pytest.fail("조각을 만들면 안 됨"))
    with pytest.raises(SystemExit, match="80쪽"):
        rr.new_chunk_rows()


def test_new_file_round_trip(tmp_path):
    path = tmp_path / "new.jsonl"
    sha = rr.write_new_file(NEW, path)
    assert rr.read_new_file(path) == NEW and hashlib.sha256(path.read_bytes()).hexdigest() == sha
    with pytest.raises(SystemExit):
        rr.write_new_file(NEW, path)


def test_embed_stops_when_settings_differ_from_production(monkeypatch, tmp_path):
    import app.retrieval.embeddings as embeddings
    import evaluation.run_config as run_config
    monkeypatch.setattr(rr, "NEW_FILE", tmp_path / "new.jsonl")
    monkeypatch.setattr(run_config, "differences", lambda settings: ["openai_embed_model=다른 모델"])
    monkeypatch.setattr(rr, "new_chunk_rows", lambda: [(c.doc_id, c.page, c.content) for c in NEW])
    monkeypatch.setattr(embeddings, "embed_texts", lambda texts: pytest.fail("임베딩하면 안 됨"))
    with pytest.raises(SystemExit, match="openai_embed_model"):
        rr._embed()
    assert not (tmp_path / "new.jsonl").exists()


# ── 복사본 ──
def test_copy_leaves_out_old_target_rows():
    conn = FakeConn()
    assert store_copy(conn, NEW) == {"copied": 4, "left_out": 4, "new": 3}
    assert [r[:4] for r in conn.bundle] == [(BUNDLE, 298, "guide-x", None), (BUNDLE, 400, FX, 79), (BUNDLE, 501, SQ, 2),
                                            (BUNDLE, 600, WD, 78), (BUNDLE, MANUAL_ID_BASE, SQ, 1),
                                            (BUNDLE, MANUAL_ID_BASE + 1, WD, 79), (BUNDLE, MANUAL_ID_BASE + 2, WD, 80)]
    assert [r[4:] for r in conn.bundle[-3:]] == [(c.content, c.embedding) for c in NEW]
    assert conn.chunks == ROWS and conn.log[-1] == "commit" and "close-implicit" in conn.log[:conn.log.index("begin")]


def test_copy_stops_when_bundle_exists():
    conn = FakeConn(bundle_exists=True)
    with pytest.raises(SystemExit):
        store_copy(conn, NEW)
    assert _writes(conn) == []


def test_copy_rolls_back_on_count_mismatch():
    conn = FakeConn(lose=("copy",))
    with pytest.raises(RuntimeError):
        store_copy(conn, NEW)
    assert conn.log[-1] == "rollback" and conn.bundle == []


@pytest.mark.parametrize("new", [NEW[:2], [*NEW, NewChunk(WD, 78, "78쪽", "[1]")], [*NEW[:2], NewChunk(WD, 80, " ", "[1]")]])
def test_new_chunks_must_cover_exactly_the_targets(tmp_path, new):
    path, sha = _backup(tmp_path)
    for act in (lambda c: store_copy(c, new), lambda c: apply_new(c, new, path, sha)):
        conn = FakeConn()
        with pytest.raises(SystemExit):
            act(conn)
        assert _writes(conn) == []


# ── 백업 ──
def test_backup_writes_target_rows(tmp_path):
    path = tmp_path / "backup.jsonl"
    out = backup(FakeConn(variants=7), path)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [tuple(r.values()) for r in rows] == OLD and list(rows[0]) == ["id", "doc_id", "page", "content", "embedding"]
    assert out == {"rows": 4, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "chunk_variants": 7}
    assert backup(FakeConn(), tmp_path / "other.jsonl")["chunk_variants"] == 0  # 옛 실험 색인 표가 없을 때
    with pytest.raises(SystemExit):
        backup(FakeConn(), path)


# ── 운영 조각 바꾸기 ──
@pytest.mark.parametrize("cmd", ["apply", "restore"])
def test_apply_needs_user_approved(monkeypatch, cmd):
    import ingest.__main__ as ingest_main
    monkeypatch.setattr(ingest_main, "load_env", lambda: pytest.fail("DB 설정을 읽으면 안 됨"))
    with pytest.raises(SystemExit) as e:
        rr.main([cmd])
    assert "--user-approved" in str(e.value)


def test_apply_replaces_only_target_rows(tmp_path):
    path, sha = _backup(tmp_path)
    conn = _copied()
    assert apply_new(conn, NEW, path, sha) == {"deleted": 4, "inserted": 3}
    kept = [r for r in ROWS if r not in OLD]
    assert conn.chunks[:4] == kept and [r[1:] for r in conn.chunks[4:]] == [(c.doc_id, c.page, c.content, c.embedding) for c in NEW]
    assert conn.log[-1] == "commit" and "close-implicit" in conn.log[:conn.log.index("begin")]


def test_apply_stops_on_backup_hash_mismatch(tmp_path):
    path, _ = _backup(tmp_path)
    for act in (lambda c: apply_new(c, NEW, path, "0" * 64), lambda c: restore(c, path, "0" * 64)):
        conn = FakeConn()
        with pytest.raises(SystemExit):
            act(conn)
        assert conn.log == []


@pytest.mark.parametrize("measured", [
    [], [*NEW[:2], NewChunk(WD, 80, "다른 글", "[1.3]")], [*NEW[:2], NewChunk(WD, 80, "읽은 안내", "[9]")],
    NEW[:2], [*NEW, NEW[2]], [NEW[0], NEW[2], NEW[1]], [*NEW[:2], NewChunk(WD, 79, "읽은 안내", "[1.3]")],
], ids=["none", "content", "embedding", "less", "more", "order", "page"])
def test_apply_stops_when_copy_differs_from_new_chunks(tmp_path, measured):  # 잰 조각과 내보내는 조각이 같아야 한다
    path, sha = _backup(tmp_path)
    conn = _copied(new=measured)
    with pytest.raises(SystemExit, match="복사본"):
        apply_new(conn, NEW, path, sha)
    assert _writes(conn) == [] and conn.chunks == ROWS


def test_apply_compares_embedding_as_vector(tmp_path):
    path, sha = _backup(tmp_path)
    conn = _copied(new=[NewChunk(c.doc_id, c.page, c.content, c.embedding.replace("]", "0]")) for c in NEW])  # [1.1]과 [1.10]
    assert apply_new(conn, NEW, path, sha) == {"deleted": 4, "inserted": 3}


@pytest.mark.parametrize("change", ["content", "id", "more", "less"])
def test_apply_stops_when_production_changed(tmp_path, change):
    path, sha = _backup(tmp_path)
    rows = {"content": [(*r[:3], "바뀐 글", r[4]) if r[0] == 601 else r for r in ROWS],
            "id": [(700, *r[1:]) if r[0] == 601 else r for r in ROWS],
            "more": [*ROWS, (604, WD, 80, "더해진 조각", "[0.9]")], "less": [r for r in ROWS if r[0] != 603]}[change]
    conn = _copied(rows)
    with pytest.raises(SystemExit, match="백업") as e:
        apply_new(conn, NEW, path, sha)
    assert _writes(conn) == [] and conn.chunks == rows and conn.log[-1] == "rollback" and "바뀐" not in str(e.value)


@pytest.mark.parametrize("lose", ["delete", "insert"])
def test_apply_rolls_back_on_count_mismatch(tmp_path, lose):
    path, sha = _backup(tmp_path)
    conn = _copied(lose=(lose,))
    with pytest.raises(RuntimeError):
        apply_new(conn, NEW, path, sha)
    assert conn.log[-1] == "rollback" and conn.chunks == ROWS


def test_restore_rolls_back_on_count_mismatch(tmp_path):
    path, sha = _backup(tmp_path)
    conn = FakeConn(lose=("insert",))
    with pytest.raises(RuntimeError):
        restore(conn, path, sha)
    assert conn.log[-1] == "rollback" and conn.chunks == ROWS


def test_restore_puts_back_original_ids(tmp_path):
    path, sha = _backup(tmp_path)
    conn = _copied()
    apply_new(conn, NEW, path, sha)
    assert restore(conn, path, sha) == {"deleted": 3, "restored": 4}
    assert sorted(conn.chunks, key=lambda r: r[0]) == ROWS  # 번호 · 글 · 임베딩 그대로


# ── 저장된 복사본과 운영 견주기(통합 테스트가 쓰는 판단) ──
def _copy_rows():
    conn = FakeConn()
    store_copy(conn, NEW)
    return [r[1:] for r in conn.bundle]


def test_copy_rules_hold_before_and_after_apply(tmp_path):
    assert copy_problems(_copy_rows(), ROWS) == []
    path, sha = _backup(tmp_path)
    conn = _copied()
    apply_new(conn, NEW, path, sha)
    assert copy_problems(_copy_rows(), conn.chunks) == []  # 운영 조각을 바꾼 뒤(Task 7)
    new_model = [*conn.chunks, (950, "manual-samsung-ww90t", 5, "새 모델", "[2]")]
    assert copy_problems(_copy_rows(), new_model) == []  # 새 모델을 넣은 뒤


@pytest.mark.parametrize("changed", [
    (400, "manual-lg-fx21wnc", 79, "다른 문서 79쪽", "[0.2]"), (400, FX, 78, "다른 문서 79쪽", "[0.2]"),
    (400, FX, 79, "다른 글", "[0.2]"), (400, FX, 79, "다른 문서 79쪽", "[9]")])
def test_copy_rule_a_same_row_as_production(changed):
    rows = [changed if r[0] == 400 else r for r in _copy_rows()]
    assert any("400" in p for p in copy_problems(rows, ROWS))


def test_copy_rule_a_row_must_exist_in_production():
    assert any("400" in p for p in copy_problems(_copy_rows(), [r for r in ROWS if r[0] != 400]))


def test_copy_rule_b_only_targets_are_missing():
    rows = [r for r in _copy_rows() if r[0] != 501]
    assert any("501" in p for p in copy_problems(rows, ROWS))


def test_copy_rule_c_new_rows_only_on_targets():
    rows = [*_copy_rows(), (MANUAL_ID_BASE + 9, WD, 78, "다른 쪽", "[1]")]
    assert any(str(MANUAL_ID_BASE + 9) in p for p in copy_problems(rows, ROWS))


def test_copy_bundle_registry():
    assert COPY_BUNDLES == {BUNDLE} and not COPY_BUNDLES & SAME_TEXT_BUNDLES
    assert TARGETS == {WD: (79, 80), SQ: (1,)}
