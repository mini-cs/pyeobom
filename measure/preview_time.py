"""v2.2 미리보기 서버 시간(설계 6절 기준 1, 계획 Task 4): 미리보기 배포 두 개(small·large)를 문장마다 번갈아 부른다.

CLI: python -m measure.preview_time --small <미리보기 주소> --large <미리보기 주소> --run r1|r2
- 운영 주소에는 보내지 않는다(assert_not_production). 보호 우회 값은 환경 변수 VERCEL_AUTOMATION_BYPASS_SECRET
- 응답마다 search_bundle을 확인해(m0는 None, emb_large는 "emb_large") 다르면 결과를 쓰지 않고 멈춘다
- 시간 값은 응답의 latency_ms(서버가 잰 값). client_ms(왕복)는 기록만(결정기록 046)
- 화면에는 파일 경로와 세트별 오류 행 수만 찍는다
"""
import argparse
import csv
import datetime
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from measure.emb_retry import FU_COLUMNS, _read_csv, run_followups_same_run
from measure.load_common import assert_not_production, bypass_headers, warm_up
from measure.stage2 import COLUMNS, method_order, result_row

ROOT = Path(__file__).resolve().parent.parent
SETS = {"test": "evaluation/paraphrase_test_v197.csv", "q30": "evaluation/questions.csv"}
FU = "evaluation/followups.csv"
RESULT = re.compile(r"emb-rollout-preview-(test|q30|fu)-(r\d+)-\d{4}-\d{2}-\d{2}\.csv")
METHODS = ["m0", "emb_large"]
EXPECTED_BUNDLE = {"m0": None, "emb_large": "emb_large"}


def post_ask(url: str, body: dict, *, secret: str | None, opener=urllib.request.urlopen, timeout: float = 60,
             path: str = "/api/ask") -> dict:
    assert_not_production(url)
    req = urllib.request.Request(url.rstrip("/") + path + "?debug=true", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"} | bypass_headers(secret), method="POST")
    start = time.perf_counter()
    try:
        with opener(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:  # URLError의 하위라 먼저
        return {"error_code": f"HTTP {e.code}"}
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
        return {"error_code": f"NETWORK {type(e).__name__}"}  # 오류 행으로 남겨 회차 결과를 잃지 않게
    client_ms = int((time.perf_counter() - start) * 1000)
    try:
        data = json.loads(raw)
    except ValueError:
        return {"error_code": "NOT_JSON"}  # 보호 화면(HTML) 같은 응답
    if not isinstance(data, dict):
        return {"error_code": "NOT_JSON"}
    return data | {"client_ms": client_ms}


def make_client(urls: dict[str, str], post, seen: list) -> Callable[[str, dict], dict]:
    def client(method: str, body: dict) -> dict:
        resp = post(urls[method], body)
        if "error_code" not in resp:
            seen.append((method, resp.get("search_bundle")))
        return resp
    return client


def check_modes(seen: list[tuple[str, str | None]]) -> None:
    """미리보기 large 배포가 환경 변수가 빠져 small로 답하는 것 등을 막는다(Review Focus 2)."""
    if missing := [m for m in METHODS if m not in {s[0] for s in seen}]:  # 한 배포가 모두 오류(예: 매번 500)면 확인할 응답이 없음
        raise SystemExit(f"정상 응답이 하나도 없는 방법이 있어 멈춤: {missing}")
    if bad := sorted({(m, b) for m, b in seen if EXPECTED_BUNDLE.get(m, "?") != b}, key=str):
        raise SystemExit(f"응답의 search_bundle이 방법과 맞지 않아 멈춤: {bad}")


def run_cases(cases: list[dict], client) -> list[dict]:
    rows = []
    for i, case in enumerate(cases):
        for m in method_order(METHODS, i):
            resp = client(m, {"model_id": case["model_id"], "question": case["question"]})
            err = resp.get("error_code", "")
            ok = {} if err else resp
            row = result_row(case, m, ok, err, {"input_tokens": ok.get("input_tokens", 0),
                                                "output_tokens": ok.get("output_tokens", 0)})
            rows.append(row | {"client_ms": ok.get("client_ms")})
    return rows


def run_dialogs(turns: list[dict], client) -> list[dict]:
    def client_for(method):
        return lambda model_id, question, history: client(method, {"model_id": model_id, "question": question,
                                                                   "history": history})
    return run_followups_same_run(METHODS, "", client_for=client_for, rows=turns)


def read_preview_results(paths: list[Path]) -> dict[str, list[dict]]:
    """세 세트 × r1·r2(6개)를 세트별로, 행에 run(r<n>)을 붙여."""
    want = {(s, r) for s in ("test", "q30", "fu") for r in ("r1", "r2")}
    out: dict[str, list[dict]] = {}
    seen: set[tuple[str, str]] = set()
    for p in paths:
        m = RESULT.fullmatch(p.name)
        if not m:
            raise SystemExit(f"미리보기 결과 파일 이름이 아니라 멈춤: {p.name}")
        if (m[1], m[2]) in seen:
            raise SystemExit(f"같은 세트·회차 파일이 두 번 들어와 멈춤: {m[1]} {m[2]}")
        seen.add((m[1], m[2]))
        out.setdefault(m[1], []).extend(r | {"run": m[2]} for r in _read_csv(p))
    if seen != want:
        raise SystemExit(f"세 세트 × 두 회차(6개)가 정확히 있어야 함: 빠짐 {sorted(want - seen)}, 남음 {sorted(seen - want)}")
    return out


def _write(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m measure.preview_time")
    ap.add_argument("--small", required=True)
    ap.add_argument("--large", required=True)
    ap.add_argument("--run", required=True, choices=["r1", "r2"])
    args = ap.parse_args(argv)
    urls = {"m0": args.small, "emb_large": args.large}
    for u in urls.values():
        assert_not_production(u)
    today = datetime.date.today().isoformat()
    out = {s: ROOT / "evaluation" / "results" / f"emb-rollout-preview-{s}-{args.run}-{today}.csv" for s in ("test", "q30", "fu")}
    if existing := [p.name for p in out.values() if p.exists()]:
        raise SystemExit(f"결과 파일이 이미 있어 멈춤(다시 돌리지 않음): {existing}")
    from evaluation.followups import load_followups
    from ingest.__main__ import load_env
    from measure.search_eval import read_cases
    load_env()
    from measure import emb_retry
    emb_retry.require_open_file(emb_retry.OPEN_FILE)  # v1.97 확인용 세트는 041 열기 파일 뒤에만(이미 열림·판정함)
    secret = os.environ.get("VERCEL_AUTOMATION_BYPASS_SECRET") or None
    seen: list = []
    client = make_client(urls, lambda url, body: post_ask(url, body, secret=secret), seen)
    cases = {s: read_cases(ROOT / p) for s, p in SETS.items()}
    warm = [{"model_id": c["model_id"], "question": c["question"]} for c in cases["q30"]]
    for m in METHODS:  # 깨우기 2개씩(결과에서 뺌)
        warm_up(lambda body, m=m: client(m, body), warm, n=2)
    check_modes(seen)  # AI를 더 부르기 전에 배포가 맞는지 먼저 본다
    rows = {s: run_cases(cs, client) for s, cs in cases.items()}
    rows["fu"] = run_dialogs(load_followups(ROOT / FU), client)
    check_modes(seen)
    for s in ("test", "q30"):
        _write(out[s], COLUMNS + ["client_ms"], rows[s])
    _write(out["fu"], FU_COLUMNS, rows["fu"])
    for s, p in out.items():
        print(json.dumps({"path": str(p.relative_to(ROOT)), "errors": sum(bool(r["error"]) for r in rows[s])}))


if __name__ == "__main__":
    main()
