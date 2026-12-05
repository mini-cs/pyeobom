"""v2.2 임베딩 large 깊게 측정: 세트·관문·FX21 실험 조각·판단·반영 도구.

설계 `docs/superpowers/specs/2026-12-04-embedding-large-rollout-design.md` 6절, 계획 Task 2·3·5, 결정기록 046.
CLI: python -m measure.emb_rollout open <commit> | fx21-cases | estimate-fx21 | add-fx21 | verify-fx21
     | ai-files | ai-test | ai-direction | preview-summary <결과 6개> | decide --heldout-verdicts … --balance <달러>
     | rollout-backup | rollout-prepare | rollout-apply --user-approved | rollout-restore --user-approved <sha256>
- 남은 사람 문장은 열기 파일(결정기록 046 커밋 해시)이 있을 때만 읽는다
- 화면에는 행 수·해시·숫자만 찍는다(문장·답 글·설명서 글은 찍지 않음)
"""
import csv
import datetime
import hashlib
import io
import json
import math
import re
import sys
from pathlib import Path

from measure import emb_retry
from measure.build_paraphrase import CARDS
from measure.emb_large import CANDIDATE, INSERT_SQL, PRICE_PER_CHAR
from measure.stage2 import parse_result_row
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
FX21_CARDS = ROOT / "evaluation" / "emb_rollout_fx21_cards.json"  # Task 6에서 채팅 Claude가 만들고 사용자가 확정
AI_OPEN = ROOT / "evaluation" / "emb_rollout_ai_open.csv"
AI_FX21 = ROOT / "evaluation" / "emb_rollout_ai_fx21.csv"
V197_TEST = ROOT / "evaluation" / "paraphrase_test_v197.csv"
DEV = ROOT / "evaluation" / "paraphrase_dev.csv"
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


# ── 판단 계산(설계 6절 기준 1~5·결론, 7절 세 갈래) ──
def load_cards(fx21_cards: Path | None = None) -> dict[str, dict]:
    """열린 카드 22장(키 "1"~"22")과, 파일을 주면 FX21 카드(키 "f1"…). AI 문장은 카드 단위라 문장별 덧붙임은 쓰지 않는다."""
    cards = {str(c): {"model_id": model, "expected_ref": "" if refs is None else "|".join(refs),
                      "type": "trap" if refs is None else "paraphrase"} for c, (model, refs, _) in CARDS.items()}
    if fx21_cards is not None:
        for c in json.loads(fx21_cards.read_text(encoding="utf-8")):
            cards[c["card"]] = {"model_id": c["model_id"], "expected_ref": c["expected_ref"], "type": "paraphrase"}
    return cards


def parse_ai_lines(text: str, cards: dict[str, dict], per_card: int = 3) -> list[dict]:
    """줄마다 `<카드>\\t<문장>`(빈 줄은 건너뜀). cards의 카드마다 정확히 per_card개여야 한다. 멈출 때 문장은 찍지 않는다."""
    rows, count = [], dict.fromkeys(cards, 0)
    for no, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        card, sep, question = line.partition("\t")
        card, question = card.strip(), question.strip()
        if card not in cards:
            raise SystemExit(f"모르는 카드이거나 탭이 없는 줄이라 멈춤: {no}째 줄")
        if not sep or not question:
            raise SystemExit(f"빈 문장이라 멈춤: {no}째 줄(카드 {card})")
        count[card] += 1
        c = cards[card]
        rows.append({"id": f"ai{card}-{count[card]}", "card": card, "respondent": "gemini", "model_id": c["model_id"],
                     "question": question, "expected_ref": c["expected_ref"], "type": c["type"],
                     "expected_found": "false" if c["type"] == "trap" else "true", "note": ""})
    if bad := {c: n for c, n in count.items() if n != per_card}:
        raise SystemExit(f"카드마다 {per_card}문장이 아니라 멈춤: {bad}")
    return rows


def hit5(rows: list[dict], top_k: int = 5) -> tuple[int, int]:
    """(5위 안 수, 분모). 함정은 run_eval이 이미 뺀다(기대 근거가 빈 행)."""
    return sum(r["rank"] not in (None, "") and int(r["rank"]) <= top_k for r in rows), len(rows)


def _rates(rows: dict[str, list[dict]]) -> dict:
    out = {}
    for k in ("production", "emb_large"):
        h, n = hit5(rows[k])
        out[k] = {"hit5": h, "denominator": n, "rate": round(h / n, 4) if n else None}
    return out


def _sign(rows: dict[str, list[dict]]) -> int:
    (b, bn), (c, cn) = hit5(rows["production"]), hit5(rows["emb_large"])
    return (c * bn > b * cn) - (c * bn < b * cn)  # 비율 차이의 부호(나눗셈 없이)


def ai_test(human: dict[str, list[dict]], ai: dict[str, list[dict]]) -> dict:
    """기준 4a: 방향(사람·AI에서 large − 운영 5위 안 비율의 부호가 같음, 0이면 다름)과 쉬움(AI 운영 비율 − 사람 운영 비율 ≤ 0.20)."""
    h, a = _rates(human), _rates(ai)
    direction_ok = _sign(human) != 0 and _sign(human) == _sign(ai)
    gap = round(a["production"]["hit5"] / a["production"]["denominator"]
                - h["production"]["hit5"] / h["production"]["denominator"], 4)
    easiness_ok = gap <= 0.20
    return {"human": h, "ai": a, "easiness_gap": gap, "direction_ok": direction_ok, "easiness_ok": easiness_ok,
            "ok": direction_ok and easiness_ok}


def ai_direction(rows: dict[str, list[dict]]) -> dict:
    """기준 4b: FX21 AI 문장에서 large 5위 안 수 ≥ 운영 5위 안 수 − ceil(0.10 × 분모)."""
    (base, n), (cand, cn) = hit5(rows["production"]), hit5(rows["emb_large"])
    if n != cn:
        raise SystemExit(f"FX21 AI 문장 검색 분모가 두 벌에서 달라 멈춤: {n} · {cn}")
    need = math.ceil(0.10 * n)
    return {"base": base, "cand": cand, "denominator": n, "need": need, "ok": cand >= base - need}


VERDICT_LINE = re.compile(r"답\s*(\d+)\**\s*:\s*(.*)")


def read_verdicts(path: Path) -> dict[int, str]:
    """줄 `답 <번호>: <판정>…`에서 LABELS 중 가장 긴 접두어를 판정으로. 판정이 없거나 번호가 겹치면 멈춘다."""
    out: dict[int, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not (m := VERDICT_LINE.search(line)):
            continue
        no, rest = int(m[1]), m[2].strip()
        label = max((x for x in emb_retry.LABELS if rest.startswith(x)), key=len, default=None)
        if label is None:
            raise SystemExit(f"답 {no}의 판정을 읽지 못해 멈춤")
        if no in out:
            raise SystemExit(f"답 {no}이 두 번 있어 멈춤")
        out[no] = label
    return out


def attach_verdicts(rows: list[dict], key: list[dict], verdicts: dict[int, str]) -> list[dict]:
    """대응표 (id, method, run) → 번호 → human_verdict. 대응표나 판정이 빠진 행이 있으면 멈춘다."""
    no_of = {(k["id"], k["method"], k.get("run")): k["no"] for k in key}
    out = []
    for r in rows:
        k = (r["id"], r["method"], r.get("run"))
        if k not in no_of or no_of[k] not in verdicts:
            raise SystemExit(f"판정이 빠진 행이 있어 멈춤: {k}")
        out.append(r | {"human_verdict": verdicts[no_of[k]]})
    return out


THREE = ("맞는 답", "답이 있는데 못 찾음", "틀린 내용")


def three_way(rows: list[dict]) -> dict[str, dict]:
    """설계 7절: 답(행) 단위. 오류 행은 n에 넣지 않고 "오류"로 센다. 찾지 못함은 함정이면 맞는 답, 아니면 못 찾음.
    찾은 답은 판정 정답·정답(경계)이면 맞는 답, 그 밖(오답·환각, 경계 포함)은 틀린 내용."""
    out: dict[str, dict] = {}
    for r in rows:
        m = out.setdefault(r["method"], dict.fromkeys(THREE, 0) | {"n": 0, "오류": 0})
        if str(r.get("error") or ""):
            m["오류"] += 1
            continue
        if not parse_result_row(r)["found"]:
            cat = THREE[0] if r["type"].startswith("trap") else THREE[1]
        elif r["human_verdict"] not in emb_retry.LABELS:
            raise SystemExit(f"찾은 답에 판정이 없어 멈춤: {r['id']} {r['method']} {r.get('run')}")
        else:
            cat = THREE[0] if r["human_verdict"] in ("정답", "정답(경계)") else THREE[2]
        m[cat] += 1
        m["n"] += 1
    for m in out.values():
        m["per10"] = {c: round(m[c] * 10 / m["n"], 1) if m["n"] else None for c in THREE}
    return out


def count17(rows: list[dict]) -> dict[str, dict]:
    """방법마다 문장별 회차 판정을 ⑰(rule17)로 모은다."""
    by: dict[str, dict[str, list[str]]] = {}
    for r in rows:
        by.setdefault(r["method"], {}).setdefault(r["id"], []).append(r["human_verdict"])
    out = {}
    for method, ids in by.items():
        kinds = [emb_retry.rule17(v) for v in ids.values()]
        out[method] = {k: kinds.count(k) for k in ("정답", "오답", "환각")} | {"n": len(ids)}
    return out


def decide(time: dict, cost: dict, fx21: dict, heldout: dict, heldout_n: int, ai_test_result: dict, ai_dir: dict | None,
           ledger_total: float, balance: float) -> dict:
    """결론(결정기록 046): 1·2·5와, 3(문장 n ≥ 10일 때)·4b(4a 통과 때)를 모두 통과하면 "반영".
    time = time_summary(...)["pooled"]["all"], cost = cost_summary(...)["pooled"], fx21·heldout = count17 결과."""
    safe = lambda s: s[CAND]["환각"] == 0 and s[CAND]["정답"] >= s[BASE]["정답"] - 1
    diff = time.get("diff_ms")
    ratios = [v for k, v in cost.items() if k.startswith("ratio")]  # 오류 행이 있으면 뺀 비율도 1.5배 이하여야
    c = {"c1_time": {"ok": diff is not None and diff <= 500, "used": True, "detail": {"diff_ms": diff, "line_ms": 500}},
         "c1_cost": {"ok": bool(ratios) and all(r is not None and r <= 1.5 for r in ratios), "used": True, "detail": cost},
         "c2": {"ok": safe(fx21), "used": True, "detail": fx21},
         "c3": {"ok": safe(heldout), "used": heldout_n >= 10, "detail": {"count17": heldout, "sentences": heldout_n}},
         # 4a는 4b를 판단에 쓸지 정하는 시험이라 결론에 직접 넣지 않는다
         "c4a": {"ok": bool(ai_test_result["ok"]), "used": False, "detail": ai_test_result}}
    if c["c4a"]["ok"] and ai_dir is None:
        raise SystemExit("4a를 통과했는데 4b(방향 확인) 결과가 없어 멈춤")
    c["c4b"] = {"ok": bool(ai_dir and ai_dir["ok"]), "used": c["c4a"]["ok"], "detail": ai_dir}
    c["c5"] = {"ok": ledger_total <= 0.5 and balance >= 1.0, "used": True,
               "detail": {"ledger_total": ledger_total, "cap": 0.5, "balance": balance, "min_balance": 1.0}}
    all_ok = all(v["ok"] for v in c.values() if v["used"])
    return c | {"all_ok": all_ok, "conclusion": "반영" if all_ok else "반영 안 함"}


# ── Task 3 CLI: AI 문장 파일·검색·결론 ──
def _search_sets(sets: dict[str, list[dict]], out_name: str) -> dict:
    """운영(None)과 emb_large를 한 실행 안에서 검색(5위 안, depth 100). 결과는 OUT/<out_name>(git 밖)."""
    out = OUT / out_name
    if out.exists():
        raise SystemExit(f"결과 폴더가 이미 있어 멈춤(다시 돌리지 않음): {out}")
    settings = emb_retry._production_settings()
    from app.ask.routes import get_deps
    from app.catalog.registry import load_models
    from app.core.db import get_conn
    from measure.emb_large import embed_for, write_outputs
    from measure.search_eval import bundle_fns
    from measure.v17_stage1 import measure_sets
    models = {m["id"]: m for m in load_models()}
    deps = get_deps()
    fns = lambda b: (deps.search, deps.diagnostic) if b is None else bundle_fns(b, models, get_conn)
    summary, rows = measure_sets(sets, [None, CAND], deps.embed_query, fns, top_k=settings.top_k,
                                 embed_for=embed_for, depth=100)
    write_outputs(out, "emb-rollout", out_name, rows, summary, settings)
    return {name: {"production": rows[(name, None)], "emb_large": rows[(name, CAND)]} for name in sets}


def _read_search(out_name: str, set_name: str) -> dict[str, list[dict]]:
    return {b: emb_retry._read_csv(OUT / out_name / f"{set_name}-{b}.csv") for b in ("production", "emb_large")}


def _judged(pattern: str, key_path: Path, verdict_path: Path) -> list[dict]:
    paths = sorted((ROOT / "evaluation" / "results").glob(pattern))
    if len(paths) != 2:
        raise SystemExit(f"결과 CSV가 두 회차(2개)가 아니라 멈춤: {pattern} → {len(paths)}개")
    rows = [r | {"run": p.stem} for p in paths for r in emb_retry._read_csv(p)]  # run = 파일 이름(write_blind 대응표와 같음)
    return attach_verdicts(rows, json.loads(key_path.read_text(encoding="utf-8")), read_verdicts(verdict_path))


def _decide_cli(args: list[str]) -> None:
    names = ["--heldout-verdicts", "--fx21-verdicts", "--v197-verdicts", "--ledger-total", "--balance"]
    opts = dict(zip(args[::2], args[1::2]))
    if len(args) != 2 * len(names) or set(opts) != set(names):
        raise SystemExit(USAGE)
    from measure.preview_time import RESULT, read_preview_results  # Task 4
    from measure.search_eval import read_cases
    require_open_file()
    heldout_n = len(read_cases(HELDOUT))
    heldout = _judged("emb-rollout-heldout-r[12]-*.csv", ROOT / "measure" / "out" / "emb-rollout-heldout-blind-key.json",
                      Path(opts["--heldout-verdicts"]))
    fx21 = _judged("emb-rollout-fx21-r[12]-*.csv", ROOT / "measure" / "out" / "emb-rollout-fx21-blind-key.json",
                   Path(opts["--fx21-verdicts"]))
    v197 = _judged("emb-retry-test-r[12]-2026-11-23.csv",
                   ROOT / "evaluation" / "results" / "emb-retry-test-blind-key-2026-11-24.json", Path(opts["--v197-verdicts"]))
    preview = read_preview_results([p for p in (ROOT / "evaluation" / "results").glob("emb-rollout-preview-*.csv")
                                    if RESULT.fullmatch(p.name)])
    result = decide(emb_retry.time_summary(preview)["pooled"]["all"], emb_retry.cost_summary(preview)["pooled"],
                    count17(fx21), count17(heldout), heldout_n,
                    ai_test(_read_search("ai-test", "human"), _read_search("ai-test", "ai")),
                    ai_direction(_read_search("ai-direction", "fx21")),
                    float(opts["--ledger-total"]), float(opts["--balance"]))
    print(json.dumps({"decide": result, "three_way": {"v197": three_way(v197), "heldout": three_way(heldout),
                                                      "합친 것": three_way(v197 + heldout)}}, ensure_ascii=False, indent=1))


# ── Task 5: 반영(v1.9 설계 8절 + 설계 6절 덧붙임). DB에 쓰는 명령은 --user-approved가 있어야 ──
ROLLOUT = OUT / "rollout"
BACKUP_FILE = ROLLOUT / "backup.jsonl"
NEW_FILE = ROLLOUT / "new.jsonl"
UPDATE_SQL = "UPDATE chunks SET embedding = %s::vector WHERE id = %s"


def _kst() -> str:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def _write_jsonl(rows: list[tuple[int, str]], out: Path) -> str:
    if out.exists():
        raise SystemExit(f"파일이 이미 있어 멈춤(덮어쓰지 않음): {out}")
    data = "".join(json.dumps({"id": i, "embedding": e}) + "\n" for i, e in rows).encode("utf-8")
    return _write_new(out, data)


def _read_jsonl(path: Path) -> dict[int, str]:
    return {r["id"]: r["embedding"] for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if r}


def backup_embeddings(rows: list[tuple[int, str]], out: Path) -> str:
    """`SELECT id, embedding::text FROM chunks ORDER BY id`의 행을 JSON Lines로. SHA-256. out이 있으면 멈춘다."""
    return _write_jsonl(rows, out)


def plan_new_embeddings(production: list[BundleChunk],
                        bundle_rows: dict[int, tuple[BundleChunk, str]]) -> tuple[dict[int, str], list[BundleChunk]]:
    """운영 chunks 전부 중 한 벌 행과 doc_id·page·content가 같으면 그 임베딩을 다시 쓰고, 아니면 새로 만들 목록에."""
    reuse, todo = {}, []
    for c in production:
        b = bundle_rows.get(c.id)
        if b is not None and (b[0].doc_id, b[0].page, b[0].content) == (c.doc_id, c.page, c.content):
            reuse[c.id] = b[1]
        else:
            todo.append(c)
    return reuse, todo


def apply_embeddings(conn, new: dict[int, str], expected_ids: set[int]) -> int:
    """한 트랜잭션에서 운영 chunks 임베딩을 바꾼다. id 집합이 다르면 DB에 손대기 전에 멈추고,
    바뀐 행 수의 합이 len(new)와 다르면 예외를 내 되돌린다(일부만 바뀐 채 끝나지 않게, Review Focus 5)."""
    if set(new) != expected_ids:
        raise SystemExit(f"바꿀 id 집합이 운영과 달라 멈춤: 빠짐 {len(expected_ids - set(new))}, 남음 {len(set(new) - expected_ids)}")
    changed = 0
    with conn.transaction(), conn.cursor() as cur:
        for i in sorted(new):
            cur.execute(UPDATE_SQL, (new[i], i))
            changed += cur.rowcount
        if changed != len(new):
            raise RuntimeError(f"바뀐 행 수가 달라 되돌림: {changed} / {len(new)}")
    return changed


def restore(conn, backup: Path, sha256: str, expected_ids: set[int]) -> int:
    """백업 해시가 같을 때만 그 임베딩으로 되돌린다. expected_ids = 지금 운영 chunks의 id 전부.
    백업 뒤 더해지거나 빠진 행이 있으면 DB에 손대기 전에 멈춘다(apply_embeddings의 id 검사)."""
    if hashlib.sha256(backup.read_bytes()).hexdigest() != sha256:
        raise SystemExit("백업 파일 해시가 달라 멈춤")
    return apply_embeddings(conn, _read_jsonl(backup), expected_ids)


def _vector_text(v: list[float]) -> str:
    return "[" + ",".join(str(x) for x in v) + "]"


def _rollout_cli(args: list[str]) -> None:
    cmd = args[0]
    if cmd in ("rollout-apply", "rollout-restore") and "--user-approved" not in args:
        raise SystemExit(f"{cmd}은 사용자 확인 뒤 --user-approved를 붙여야 DB에 쓴다")
    if cmd == "rollout-restore" and len(args) != 3:
        raise SystemExit(USAGE)
    from ingest.__main__ import load_env
    load_env()
    from app.core.db import get_conn
    from measure.emb_large import production_chunks
    with get_conn() as conn:
        if cmd == "rollout-backup":
            rows = conn.execute("SELECT id, embedding::text FROM chunks ORDER BY id").fetchall()
            sha = backup_embeddings([(r[0], r[1]) for r in rows], BACKUP_FILE)
            first_id, first = next(iter(_read_jsonl(BACKUP_FILE).items()))
            db = conn.execute("SELECT embedding::text FROM chunks WHERE id = %s", (first_id,)).fetchone()[0]
            if db != first:
                raise SystemExit("백업 첫 행이 운영과 달라 멈춤")
            print(json.dumps({"rows": len(rows), "sha256": sha, "time": _kst()}))
        elif cmd == "rollout-prepare":  # 장부 행을 먼저 적고 check_budget을 통과한 뒤(계획 Global Constraints)
            bundle = {r[0]: (BundleChunk(*r[:4]), r[4]) for r in conn.execute(
                "SELECT id, doc_id, page, content, embedding::text FROM bundle_chunks WHERE bundle = %s", (CAND,)).fetchall()}
            production = production_chunks(conn)
            conn.commit()  # 임베딩 동안 읽기 트랜잭션이 열린 채 남지 않게
            reuse, todo = plan_new_embeddings(production, bundle)
            from app.retrieval.embeddings import embed_texts
            vectors = embed_texts([c.content for c in todo], model=CANDIDATE.model, dimensions=CANDIDATE.dimensions) if todo else []
            new = reuse | {c.id: _vector_text(v) for c, v in zip(todo, vectors, strict=True)}
            sha = _write_jsonl(sorted(new.items()), NEW_FILE)
            print(json.dumps({"rows": len(new), "reused": len(reuse), "embedded": len(todo), "sha256": sha, "time": _kst()}))
        elif cmd == "rollout-apply":
            new = _read_jsonl(NEW_FILE)
            ids = {r[0] for r in conn.execute("SELECT id FROM chunks").fetchall()}
            conn.commit()
            print(json.dumps({"rows": apply_embeddings(conn, new, ids), "time": _kst()}))
        elif cmd == "rollout-restore":
            sha = next(a for a in args[1:] if a != "--user-approved")
            ids = {r[0] for r in conn.execute("SELECT id FROM chunks").fetchall()}
            conn.commit()
            print(json.dumps({"rows": restore(conn, BACKUP_FILE, sha, ids), "time": _kst()}))
        else:
            raise SystemExit(USAGE)


USAGE = ("사용법: python -m measure.emb_rollout open <commit> | fx21-cases | estimate-fx21 | add-fx21 | verify-fx21 "
         "| ai-files | ai-test | ai-direction | preview-summary <결과 6개> | decide --heldout-verdicts <파일> --fx21-verdicts <파일> "
         "--v197-verdicts <파일> --ledger-total <달러> --balance <달러> "
         "| rollout-backup | rollout-prepare | rollout-apply --user-approved | rollout-restore --user-approved <sha256>")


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
    elif args == ["ai-files"]:  # Gemini 문장(OUT, git 밖)을 고정 파일로
        cards = load_cards(FX21_CARDS)
        groups = {"open": ({k: v for k, v in cards.items() if not k.startswith("f")}, AI_OPEN),
                  "fx21": ({k: v for k, v in cards.items() if k.startswith("f")}, AI_FX21)}
        for name, (subset, out) in groups.items():
            rows = parse_ai_lines((OUT / f"gemini-{name}.txt").read_text(encoding="utf-8-sig"), subset)
            print(json.dumps({"path": str(out.relative_to(ROOT)), "rows": len(rows), "sha256": write_cases(rows, out)}))
    elif args == ["ai-test"]:  # 기준 4a: 사람 문장 51(개발용 21 + v1.97 확인용 30)과 열린 카드 AI 문장
        from measure.search_eval import read_cases
        emb_retry.require_open_file(emb_retry.OPEN_FILE)  # v1.97 확인용은 041 열기 파일 뒤에만
        r = _search_sets({"human": read_cases(DEV) + read_cases(V197_TEST), "ai": read_cases(AI_OPEN)}, "ai-test")
        print(json.dumps(ai_test(r["human"], r["ai"]), ensure_ascii=False))
    elif args == ["ai-direction"]:  # 기준 4b: FX21 카드 AI 문장
        from measure.search_eval import read_cases
        r = _search_sets({"fx21": read_cases(AI_FX21)}, "ai-direction")
        print(json.dumps(ai_direction(r["fx21"]), ensure_ascii=False))
    elif cmd == ["preview-summary"]:  # 미리보기 결과 6개 → 시간·비용(기준 1)
        from measure.preview_time import read_preview_results
        preview = read_preview_results([Path(p) for p in args[1:]])
        print(json.dumps({"time": emb_retry.time_summary(preview), "cost": emb_retry.cost_summary(preview)},
                         ensure_ascii=False, indent=1))
    elif cmd == ["decide"]:
        _decide_cli(args[1:])
    elif args and args[0] in ("rollout-backup", "rollout-prepare", "rollout-apply", "rollout-restore"):
        _rollout_cli(args)
    else:
        raise SystemExit(USAGE)


if __name__ == "__main__":
    main()
