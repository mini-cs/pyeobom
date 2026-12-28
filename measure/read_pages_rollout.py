"""빠진 쪽을 읽은 글로 바꾸기(사진으로 묻기 1단계, 설계 5-1의 6): 복사본에서 먼저 재고, 통과하면 운영 조각을 바꾼다.

새 조각 파일 하나를 복사본(bundle_chunks)과 운영(chunks)에 함께 써서, 잰 것과 내보내는 것이 같게 한다.
CLI: python -m measure.read_pages_rollout embed | copy | backup | apply --user-approved <백업 sha256> | restore --user-approved <백업 sha256>
- embed는 AI를 부른다: 리포트의 장부에 줄을 적고 check_budget을 통과한 뒤 실행한다
- apply·restore는 운영 조각을 바꾼다: 실행 직전에 사용자 확인을 받은 뒤에만 붙인다
- 화면에는 행 수·해시·시각만 찍는다. 새 조각과 백업은 설명서 본문이라 git 밖에 둔다
"""
import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from ingest import read_pages
from ingest.load import ROOT, build_chunks, load_documents
from measure.emb_rollout import _kst, _vector_text, _write_new
from measure.v17_bundle import MANUAL_ID_BASE, bundle_exists

TARGETS = {"manual-samsung-wd90h25": (79, 80), "manual-lg-sq06fa1wds": (1,)}
BUNDLE = "read_pages"
OUT = ROOT / "measure" / "out" / "photo"
NEW_FILE = OUT / "new-chunks.jsonl"
BACKUP_FILE = OUT / "backup-chunks.jsonl"
COLUMNS = ("id", "doc_id", "page", "content", "embedding")

# 대상 쪽 조건. 문서와 쪽 값은 _target_params()가 같은 순서로 준다
TARGET = " OR ".join(["(doc_id = %s AND page = ANY(%s))"] * len(TARGETS))
TARGET_ROWS_SQL = f"SELECT id, doc_id, page, content, embedding::text FROM chunks WHERE {TARGET} ORDER BY id"
# 가이드는 쪽이 NULL이라 조건이 NULL이 될 수 있다. NOT이 아니라 IS NOT TRUE로 빼야 빠지지 않는다
COPY_SQL = f"""INSERT INTO bundle_chunks (bundle, id, doc_id, page, content, embedding)
SELECT %s, id, doc_id, page, content, embedding FROM chunks WHERE ({TARGET}) IS NOT TRUE"""


@dataclass(frozen=True)
class NewChunk:
    doc_id: str
    page: int
    content: str
    embedding: str


def _target_params() -> list:
    return [v for doc_id, pages in TARGETS.items() for v in (doc_id, list(pages))]


# ── 새 조각 ──
def new_chunk_rows(targets: dict[str, tuple[int, ...]] = TARGETS) -> list[tuple[str, int, str]]:
    """대상 쪽의 (문서 id, 쪽, 조각 글). 아직 읽지 않은 쪽이 있으면 깨진 PDF 글이 새 조각이 되므로 멈춘다."""
    listed = json.loads(read_pages.MANIFEST.read_text(encoding="utf-8"))
    missing = [f"{d} {p}쪽" for d, pages in targets.items() for p in pages if str(p) not in listed.get(d, {})]
    if missing:
        raise SystemExit(f"읽은 글 목록에 없는 쪽이 있어 멈춤: {', '.join(missing)}")
    docs = {d["id"]: d for d in load_documents()}
    return [(doc_id, page, text) for doc_id, pages in targets.items()
            for page, text in build_chunks(docs[doc_id])[0] if page in pages]


def write_new_file(new: list[NewChunk], path: Path = NEW_FILE) -> str:
    return _write_rows([asdict(c) for c in new], path)


def read_new_file(path: Path = NEW_FILE) -> list[NewChunk]:
    return [NewChunk(**json.loads(line)) for line in path.read_text(encoding="utf-8").split("\n") if line]


def _write_rows(rows: list[dict], path: Path) -> str:
    if path.exists():
        raise SystemExit(f"파일이 이미 있어 멈춤(덮어쓰지 않음): {path}")
    return _write_new(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8"))


def _check_new(new: list[NewChunk]) -> None:
    if {(c.doc_id, c.page) for c in new} != {(d, p) for d, pages in TARGETS.items() for p in pages}:
        raise SystemExit("새 조각의 쪽이 대상 쪽과 달라 멈춤")
    if any(not c.content.strip() for c in new):
        raise SystemExit("빈 새 조각이 있어 멈춤")


# ── 복사본 ──
def store_copy(conn, new: list[NewChunk], *, bundle: str = BUNDLE) -> dict:
    """운영 조각을 번호 · 글 · 임베딩 그대로 복사하되 대상 쪽은 빼고, 새 조각을 MANUAL_ID_BASE번부터 넣는다."""
    _check_new(new)
    exists = bundle_exists(conn, bundle)
    conn.commit()  # 위 SELECT가 연 암묵 트랜잭션을 닫는다. 두면 아래 transaction()이 SAVEPOINT가 된다
    if exists:
        raise SystemExit(f"이미 저장된 벌이라 멈춤: {bundle} (지우기는 사용자 확인 뒤)")
    with conn.transaction():
        total = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
        left_out = conn.execute(f"SELECT count(*) FROM chunks WHERE {TARGET}", _target_params()).fetchone()[0]
        copied = conn.execute(COPY_SQL, [bundle, *_target_params()]).rowcount
        if copied + left_out != total:
            raise RuntimeError(f"복사한 수가 달라 되돌림: 복사 {copied} + 뺀 {left_out} / 운영 {total}")
        for i, c in enumerate(new):
            conn.execute("""INSERT INTO bundle_chunks (bundle, id, doc_id, page, content, embedding)
                            VALUES (%s, %s, %s, %s, %s, %s::vector)""",
                         (bundle, MANUAL_ID_BASE + i, c.doc_id, c.page, c.content, c.embedding))
    return {"copied": copied, "left_out": left_out, "new": len(new)}


def copy_problems(bundle_rows: list[tuple], production_rows: list[tuple]) -> list[str]:
    """저장된 복사본이 지켜야 할 것 셋. 행은 (id, doc_id, page, content, 임베딩). 어긋난 것이 없으면 [].
    운영 조각을 바꾸거나 새 모델을 넣은 뒤에도 성립한다."""
    def on_target(row) -> bool:
        return row[2] in TARGETS.get(row[1], ())
    production = {r[0]: tuple(r) for r in production_rows}
    ids, docs = {r[0] for r in bundle_rows}, {r[1] for r in bundle_rows}
    return ([f"(가) 운영과 다른 행: {r[0]}" for r in bundle_rows if r[0] < MANUAL_ID_BASE and production.get(r[0]) != tuple(r)]
            + [f"(나) 대상 쪽이 아닌데 빠진 행: {r[0]}" for r in production_rows
               if r[1] in docs and r[0] not in ids and not on_target(r)]
            + [f"(다) 대상 쪽이 아닌 새 행: {r[0]}" for r in bundle_rows if r[0] >= MANUAL_ID_BASE and not on_target(r)])


# ── 운영 조각 백업 · 바꾸기 · 되돌리기 ──
def backup(conn, out: Path) -> dict:
    """대상 쪽의 운영 행을 JSON Lines로. chunk_variants는 그 행을 지울 때 함께 지워질 옛 실험 색인 행 수(ON DELETE CASCADE)."""
    rows = conn.execute(TARGET_ROWS_SQL, _target_params()).fetchall()
    variants = 0
    if conn.execute("SELECT to_regclass('chunk_variants')").fetchone()[0] is not None:
        variants = conn.execute("SELECT count(*) FROM chunk_variants WHERE chunk_id = ANY(%s)",
                                ([r[0] for r in rows],)).fetchone()[0]
    sha = _write_rows([dict(zip(COLUMNS, r, strict=True)) for r in rows], out)
    return {"rows": len(rows), "sha256": sha, "chunk_variants": variants}


def _read_backup(path: Path, sha256: str) -> list[tuple]:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise SystemExit("백업 파일 해시가 달라 멈춤")
    return [tuple(json.loads(line)[c] for c in COLUMNS) for line in data.decode("utf-8").split("\n") if line]


def _check_measured(conn, new: list[NewChunk]) -> None:
    """복사본에서 잰 새 조각이 지금 넣을 새 조각과 같은지. 임베딩은 글자 모양이 다를 수 있어 DB에서 벡터로 견준다."""
    rows = conn.execute("SELECT id, doc_id, page, content FROM bundle_chunks WHERE bundle = %s AND id >= %s ORDER BY id",
                        (BUNDLE, MANUAL_ID_BASE)).fetchall()
    same = [tuple(r[1:]) for r in rows] == [(c.doc_id, c.page, c.content) for c in new]
    if not same or any(conn.execute("SELECT count(*) FROM bundle_chunks WHERE bundle = %s AND id = %s AND embedding = %s::vector",
                                    (BUNDLE, r[0], c.embedding)).fetchone()[0] != 1 for r, c in zip(rows, new)):
        raise SystemExit("복사본에서 잰 조각이 없거나 새 조각과 달라 멈춤")


def apply_new(conn, new: list[NewChunk], backup_path: Path, sha256: str) -> dict:
    """새 조각이 복사본에서 잰 것과 같고 대상 쪽의 지금 행이 백업과 같을 때만 지우고 넣는다. 어디서든 어긋나면 하나도 바뀌지 않는다."""
    _check_new(new)
    old = _read_backup(backup_path, sha256)
    conn.commit()
    with conn.transaction():
        _check_measured(conn, new)
        now = conn.execute(TARGET_ROWS_SQL + " FOR UPDATE", _target_params()).fetchall()
        if [tuple(r) for r in now] != old:
            raise SystemExit("대상 쪽의 운영 조각이 백업과 달라 멈춤")
        deleted = conn.execute("DELETE FROM chunks WHERE id = ANY(%s)", ([r[0] for r in old],)).rowcount
        inserted = 0
        for c in new:
            inserted += conn.execute("INSERT INTO chunks (doc_id, page, content, embedding) VALUES (%s, %s, %s, %s::vector)",
                                     (c.doc_id, c.page, c.content, c.embedding)).rowcount
        if (deleted, inserted) != (len(old), len(new)):
            raise RuntimeError(f"행 수가 달라 되돌림: 지움 {deleted}/{len(old)}, 넣음 {inserted}/{len(new)}")
    return {"deleted": deleted, "inserted": inserted}


def restore(conn, backup_path: Path, sha256: str) -> dict:
    """대상 쪽의 지금 행을 지우고 백업 행을 원래 번호로 되넣는다."""
    old = _read_backup(backup_path, sha256)
    conn.commit()
    with conn.transaction():
        deleted = conn.execute(f"DELETE FROM chunks WHERE {TARGET}", _target_params()).rowcount
        restored = 0
        for row in old:
            restored += conn.execute("""INSERT INTO chunks (id, doc_id, page, content, embedding)
                                        VALUES (%s, %s, %s, %s, %s::vector)""", row).rowcount
        if restored != len(old):
            raise RuntimeError(f"행 수가 달라 되돌림: 넣음 {restored}/{len(old)}")
    return {"deleted": deleted, "restored": restored}


# ── 명령 ──
def _embed() -> dict:
    from app.core.config import get_settings
    from app.retrieval.embeddings import embed_texts
    from evaluation.run_config import differences
    if NEW_FILE.exists():
        raise SystemExit("새 조각 파일이 이미 있어 다시 임베딩하지 않음")
    if diffs := differences(get_settings()):  # 운영과 다른 임베딩 모델로 만든 조각이 섞이지 않게
        raise SystemExit(f"운영 기본값과 다른 설정이 있어 멈춤: {', '.join(diffs)}")
    rows = new_chunk_rows()
    vectors = embed_texts([text for _, _, text in rows])
    new = [NewChunk(*row, _vector_text(v)) for row, v in zip(rows, vectors, strict=True)]
    _check_new(new)
    return {"rows": len(new), "chars": sum(len(c.content) for c in new), "sha256": write_new_file(new)}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m measure.read_pages_rollout")
    sub = p.add_subparsers(dest="cmd", required=True)
    for cmd in ("embed", "copy", "backup"):
        sub.add_parser(cmd)
    for cmd in ("apply", "restore"):
        sub.add_parser(cmd).add_argument("--user-approved", metavar="백업 sha256")
    a = p.parse_args(argv)
    if a.cmd in ("apply", "restore") and not a.user_approved:
        raise SystemExit(f"{a.cmd}은 사용자 확인 뒤 --user-approved <백업 sha256>을 붙여야 DB에 쓴다")
    from ingest.__main__ import load_env
    load_env()
    if a.cmd == "embed":
        out = _embed()
    else:
        from app.core.db import get_conn
        with get_conn() as conn:
            if a.cmd == "copy":
                out = store_copy(conn, read_new_file())
            elif a.cmd == "backup":
                out = backup(conn, BACKUP_FILE)
            elif a.cmd == "apply":
                out = apply_new(conn, read_new_file(), BACKUP_FILE, a.user_approved)
            else:
                out = restore(conn, BACKUP_FILE, a.user_approved)
    print(json.dumps(out | {"time": _kst()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
