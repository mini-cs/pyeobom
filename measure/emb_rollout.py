"""v2.2 임베딩 large 깊게 측정: 세트·관문·FX21 실험 조각·판단·반영 도구.

설계 `docs/superpowers/specs/2026-12-04-embedding-large-rollout-design.md` 6절, 계획 Task 2·3·5, 결정기록 046.
CLI: python -m measure.emb_rollout open <commit> | fx21-cases | estimate-fx21 | add-fx21 | verify-fx21
- 남은 사람 문장은 열기 파일(결정기록 046 커밋 해시)이 있을 때만 읽는다
- 화면에는 행 수·해시·숫자만 찍는다(문장·답 글·설명서 글은 찍지 않음)
"""
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

from measure import emb_retry
from measure.emb_large import CANDIDATE, INSERT_SQL, PRICE_PER_CHAR
from measure.v17_bundle import BundleChunk

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "measure" / "out" / "emb-rollout"
OPEN_FILE = OUT / "heldout-open.json"
ADR046 = "docs/결정기록/046-임베딩-large-깊게-측정-전-결정.md"
HELDOUT = ROOT / "evaluation" / "paraphrase_heldout_v22.csv"
HELDOUT_COLUMNS = ["id", "card", "respondent", "model_id", "question", "expected_ref", "type", "expected_found", "note"]
HELDOUT_HEADER = "# 남은 사람 문장(v2.2): 11/13까지 받은 새 응답자 3명의 개발용 카드 문장, 결정기록 046\n"
FX21 = "washer-lg-fx21wnc"
FX21_CONFIRM = ROOT / "evaluation" / "phase2" / "washer-lg-fx21wnc-confirm.csv"
FX21_CASES = ROOT / "evaluation" / "emb_rollout_fx21_cases.csv"
BASE, CAND = "m0", "emb_large"


# ── 열기 파일(결정기록 046) ──
def write_open_file(commit: str, path: Path = OPEN_FILE) -> Path:
    return emb_retry.write_open_file(commit, path, record="046", adr=ADR046)


def require_open_file(path: Path = OPEN_FILE, *, repo: Path = ROOT) -> dict:
    return emb_retry.require_open_file(path, repo=repo, record="046", adr=ADR046)


# ── 세트 파일 ──
def _csv_bytes(rows: list[dict], header: str = "") -> bytes:
    buf = io.StringIO()
    buf.write(header)
    w = csv.DictWriter(buf, fieldnames=HELDOUT_COLUMNS, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _write_new(out: Path, data: bytes) -> str:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("xb") as f:  # 이미 있으면 FileExistsError(호출하는 쪽이 먼저 멈춤)
        f.write(data)
    return hashlib.sha256(data).hexdigest()


def build_heldout(new_rows: list[dict], out: Path = HELDOUT, *, backup: dict[int, tuple[str, int]],
                  open_file: Path = OPEN_FILE, repo: Path = ROOT) -> dict:
    """남은 사람 문장을 out에 쓴다(설계 6절 0). 기대 근거의 옛 조각 번호는 쪽으로 바꾼다.
    열기 파일이 있어야 하고, out이 있거나 id가 겹치거나 열이 다르거나 함정·기대 근거가 어긋나면 멈춘다."""
    require_open_file(open_file, repo=repo)
    if out.exists():
        raise SystemExit(f"남은 사람 문장 파일이 이미 있어 멈춤: {out}")
    if bad := [r.get("id") for r in new_rows if list(r) != HELDOUT_COLUMNS]:
        raise SystemExit(f"열이 정해진 열과 달라 멈춤: {bad}")
    ids = [r["id"] for r in new_rows]
    if dup := sorted({i for i in ids if ids.count(i) > 1}):
        raise SystemExit(f"id가 겹쳐 멈춤: {dup}")
    rows, converted_rows = [], 0
    for r in new_rows:
        ref, n = emb_retry.old_chunk_refs_to_pages(r["expected_ref"], backup)
        rows.append(r | {"expected_ref": ref})
        converted_rows += n > 0
    # 검색은 기대 근거가 빈 행만 함정으로 빼므로(run_eval), 함정 여부와 근거 유무가 어긋나면 5위 안 분모가 틀어진다
    if bad := [r["id"] for r in rows if r["type"].startswith("trap") == bool(r["expected_ref"])]:
        raise SystemExit(f"함정인데 기대 근거가 있거나, 함정이 아닌데 기대 근거가 없어 멈춤: {bad}")
    sha = _write_new(out, _csv_bytes(rows, HELDOUT_HEADER))
    return {"rows": len(rows), "sha256": sha, "converted_rows": converted_rows}


def fx21_cases(path: Path = FX21_CONFIRM) -> list[dict]:
    """FX21 확인 질문(2차 확인 세트)을 측정 세트 열로. 근거가 설명서가 아닌 행이 있으면 멈춘다."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        src = list(csv.DictReader(f))
    if bad := [r["qid"] for r in src if r["source"] != "manual"]:
        raise SystemExit(f"근거가 설명서(manual)가 아닌 확인 질문이 있어 멈춤: {bad}")
    return [{"id": f"fx21-{r['qid']}", "card": r["qid"], "respondent": "", "model_id": FX21, "question": r["question"],
             "expected_ref": "|".join(f"manual:{p.strip()}" for p in r["expected_pages"].split(";")),
             "type": "confirm", "expected_found": "true", "note": r["kind"]} for r in src]


def write_cases(rows: list[dict], out: Path) -> str:
    """HELDOUT_COLUMNS CSV(UTF-8·LF)를 쓰고 SHA-256. out이 있으면 멈춘다."""
    if out.exists():
        raise SystemExit(f"세트 파일이 이미 있어 멈춤: {out}")
    return _write_new(out, _csv_bytes(rows))


# ── FX21 실험 조각: bundle_chunks의 emb_large 한 벌에 FX21 행만 더한다(결정기록 046 명시적 예외 1) ──
def missing_model_chunks(model_chunks: list[BundleChunk], bundle_ids: set[int]) -> list[BundleChunk]:
    return sorted((c for c in model_chunks if c.id not in bundle_ids), key=lambda c: c.id)


def _model_chunks(conn, model_id: str) -> list[BundleChunk]:
    rows = conn.execute("""SELECT c.id, c.doc_id, c.page, c.content FROM chunks c
                           JOIN document_models dm ON dm.doc_id = c.doc_id WHERE dm.model_id = %s ORDER BY c.id""",
                        (model_id,)).fetchall()
    return [BundleChunk(*r) for r in rows]


def _bundle_ids(conn, bundle: str) -> set[int]:
    return {r[0] for r in conn.execute("SELECT id FROM bundle_chunks WHERE bundle = %s", (bundle,)).fetchall()}


def add_model_rows(model_id: str, *, conn, bundle: str = CAND, spec=CANDIDATE, embed=None) -> int:
    """그 모델 문서의 운영 조각 중 한 벌에 없는 id만 임베딩한 뒤 한 트랜잭션으로 넣는다. 더할 것이 없으면 멈춘다."""
    chunks = missing_model_chunks(_model_chunks(conn, model_id), _bundle_ids(conn, bundle))
    if not chunks:
        raise SystemExit(f"한 벌 {bundle}에 더할 {model_id} 조각이 없어 멈춤")
    conn.commit()  # 위 SELECT가 연 암묵 트랜잭션을 닫아, 임베딩 동안 트랜잭션이 열린 채 남지 않게
    if embed is None:
        from app.retrieval.embeddings import embed_texts as embed
    vectors = embed([c.content for c in chunks], model=spec.model, dimensions=spec.dimensions)
    rows = [(bundle, c.id, c.doc_id, c.page, c.content, v) for c, v in zip(chunks, vectors, strict=True)]
    with conn.transaction(), conn.cursor() as cur:  # 임베딩을 다 받은 뒤에만 넣는다(일부만 들어간 한 벌 방지)
        cur.executemany(INSERT_SQL, rows)
    return len(rows)


def model_text_mismatches(conn, model_id: str, bundle: str = CAND) -> list[int]:
    """그 모델 문서 조각만 운영 chunks와 한 벌의 id 집합·doc_id·page·content를 대조. 같으면 []."""
    rows = conn.execute(
        """WITH docs AS (SELECT doc_id FROM document_models WHERE model_id = %(m)s),
                c AS (SELECT id, doc_id, page, content FROM chunks WHERE doc_id IN (SELECT doc_id FROM docs)),
                b AS (SELECT id, doc_id, page, content FROM bundle_chunks
                      WHERE bundle = %(b)s AND doc_id IN (SELECT doc_id FROM docs))
           SELECT COALESCE(c.id, b.id) FROM c FULL OUTER JOIN b ON b.id = c.id
           WHERE c.id IS NULL OR b.id IS NULL OR b.doc_id IS DISTINCT FROM c.doc_id
             OR b.page IS DISTINCT FROM c.page OR b.content IS DISTINCT FROM c.content
           ORDER BY 1""", {"m": model_id, "b": bundle}).fetchall()
    return [r[0] for r in rows]


USAGE = "사용법: python -m measure.emb_rollout open <commit> | fx21-cases | estimate-fx21 | add-fx21 | verify-fx21"


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    cmd = args[:1]
    if cmd == ["open"] and len(args) == 2:
        print(write_open_file(args[1]))
    elif args == ["fx21-cases"]:
        rows = fx21_cases()
        print(json.dumps({"path": str(FX21_CASES.relative_to(ROOT)), "rows": len(rows),
                          "sha256": write_cases(rows, FX21_CASES)}, ensure_ascii=False))
    elif args in (["estimate-fx21"], ["add-fx21"], ["verify-fx21"]):
        from ingest.__main__ import load_env
        load_env()
        from app.core.db import get_conn
        with get_conn() as conn:
            if args == ["estimate-fx21"]:
                chunks = missing_model_chunks(_model_chunks(conn, FX21), _bundle_ids(conn, CAND))
                chars = sum(len(c.content) for c in chunks)
                print({"chunks": len(chunks), "chars": chars, "cost_usd": round(chars * PRICE_PER_CHAR, 6)})
            elif args == ["add-fx21"]:  # 장부 행을 먼저 적고 check_budget을 통과한 뒤(계획 Global Constraints)
                print({"bundle": CAND, "model_id": FX21, "rows": add_model_rows(FX21, conn=conn)})
            else:
                bad = model_text_mismatches(conn, FX21)
                if bad:
                    raise SystemExit(f"운영과 글·쪽·문서·번호가 다른 id가 있어 멈춤: {bad[:20]} (모두 {len(bad)}개)")
                print({"bundle": CAND, "model_id": FX21, "mismatches": 0})
    else:
        raise SystemExit(USAGE)


if __name__ == "__main__":
    main()
