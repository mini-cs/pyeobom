"""되묻기(v4.1) 측정(설계 6절, 계획 Task 4~7): 1차 답 → 후보 요청 → 고르기 → 다시 답 → 판정지 → 표·관문.

사용법: python -m measure.reask_eval <format|first|terms|pick-sheet|second|judge-sheet|table|time|freeze|gate> …
- 운영 코드(answer_question·find_terms)를 그대로 부른다. 운영 기본값과 다른 설정이면 멈춘다
- 문장·답·후보 낱말이 든 결과는 모두 measure/out/reask/(git 밖)에만 쓰고, 화면에는 숫자·파일 이름·해시만 찍는다
- 이미 있는 결과는 덮어쓰지 않는다. 돌다가 멈추면 앞줄만 남고, 다음 단계는 빠진 줄이 있으면 멈춘다
- 단계: s0 비교용 41, s1 관문 42(고정 파일이 있어야), s2 확인용 48(1단계 통과 파일도 있어야)
- AI를 부르는 명령(format·first·terms·second·time)은 장부 줄과 check_budget을 먼저 확인한 뒤 실행한다
"""
import argparse
import csv
import dataclasses
import datetime
import hashlib
import json
import math
import os
import random
import re
import time
import urllib.request
from collections.abc import Callable, Iterable
from pathlib import Path

from app.answer.reask import PROMPT_SHA256, REASK_K, ReaskResult, find_terms, prompt_sha256, squash
from app.ask.service import Deps, answer_question
from app.core.config import Settings
from app.core.errors import AppError
from app.input_guard.pii import mask_pii
from measure import emb_retry
from measure.emb_retry import _production_settings
from measure.emb_rollout import attach_verdicts, read_verdicts
from measure.load_common import assert_not_production, bypass_headers
from measure.preview_time import post_ask
from measure.search_eval import read_cases
from measure.stage2 import COLUMNS, cost_usd, method_order, parse_result_row, result_row, write_blind

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "measure" / "out" / "reask"
ADR048 = "docs/결정기록/048-되묻기-측정-전-결정.md"
MODEL = "gpt-6-luna"
EFFORTS = ("none", "low")
TIMEOUT_S = 8.0  # 설계 5-2 고정값. PRODUCTION 대조 밖이라 여기서 확인한다
EXPECTED = {"s0": 41, "s1": 42, "s2": 48}
RUNS = {"s0": ("r1",), "s1": ("r1", "r2"), "s2": ("r1", "r2")}
FORMAT_IDS = ("r01", "r06", "r11")
TIME_N = 10  # 시간 재기: 설정마다 미리 보기의 홀수 번호 문장 수
WAKE_ID = "r02"  # 시간 재기 전 깨우기 문장(재는 문장에 없음)
WIDE = "wide"  # 넓혀 바로 다시 답하기(조각 20개)
NO = "아니에요"
FIRST_COLUMNS = COLUMNS + ["run", "model_id"]
SECOND_COLUMNS = FIRST_COLUMNS + ["picked_term", "picked_used"]
TIME_COLUMNS = ["id", "effort", "reason", "latency_ms", "client_ms", "terms", "input_tokens", "output_tokens", "reasoning_tokens",
                "cost_usd", "error"]
CRITERIA_KEYS = {"s1": {"b_min", "wrong_max", "halluc_max", "h_max"},  # 오답·환각 상한을 나눔(사용자 결정 (267))
                 "s2": {"b_min", "b_ratio", "a_min", "wrong_max", "halluc_max", "h_max"},
                 "time": {"avg_ms", "timeout_rate"}, "cost": {"avg_usd"}}


# ── 파일 ──
def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_new(*paths: Path) -> None:
    if existing := [p.name for p in paths if p.exists()]:
        raise SystemExit(f"결과 파일이 이미 있어 멈춤(덮어쓰지 않음): {existing}")


def write_rows(path: Path, columns: list[str], rows: Iterable[dict]) -> int:
    """한 줄씩 바로 쓴다: 돈을 들여 받은 앞줄을 뒤의 오류로 잃지 않게."""
    n = 0
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
            f.flush()
            n += 1
    return n


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    n = 0
    with path.open("x", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            n += 1
    return n


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"앞 단계 결과가 없어 멈춤: {path.name}")
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"앞 단계 결과가 없어 멈춤: {path.name}")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ── 세트와 단계 관문 ──
def is_trap(row: dict) -> bool:
    return row["type"].startswith("trap")


def check_cases(stage: str, cases: list[dict]) -> list[dict]:
    if len(cases) != EXPECTED[stage]:
        raise SystemExit(f"{stage} 문장 수가 {EXPECTED[stage]}이 아니라 멈춤: {len(cases)}")
    if len({c["id"] for c in cases}) != len(cases):
        raise SystemExit(f"{stage}에 겹친 id가 있어 멈춤")
    return cases


def load_cases(stage: str) -> list[dict]:
    if stage == "s0":
        refs = {r["id"]: r for r in read_cases(HERE / "reask_preview_refs.csv")}
        preview = read_cases(HERE / "refine_preview.csv")
        if {(c["id"], c["model_id"]) for c in preview} != {(r["id"], r["model_id"]) for r in refs.values()}:
            raise SystemExit("미리 보기 문장과 정답 쪽 파일의 id·모델이 달라 멈춤")
        cases = [c | {k: refs[c["id"]][k] for k in ("expected_ref", "type")} for c in preview]
        return check_cases(stage, cases + read_cases(ROOT / "evaluation" / "paraphrase_dev.csv"))
    if stage == "s1":
        names = ("paraphrase_test_v197.csv", "paraphrase_heldout_v22.csv")
        return check_cases(stage, [c for n in names for c in read_cases(ROOT / "evaluation" / n)])
    require_stage("s2")  # 확인용은 읽는 곳에서도 막는다
    return check_cases(stage, read_cases(ROOT / "evaluation" / "reask_confirm_v41.csv"))


def method_now(effort: str) -> dict:
    """고정할 방법(설계 6절 0단계 8). 고정 파일의 값과 지금 값을 견준다."""
    return {"prompt_sha256": prompt_sha256(), "model": MODEL, "effort": effort, "reask_k": REASK_K, "timeout_s": TIMEOUT_S}


def read_frozen() -> dict:
    return emb_retry.require_open_file(OUT / "frozen.json", repo=ROOT, record="048", adr=ADR048)


def require_stage(stage: str, efforts: list[str] | None = None) -> None:
    if stage == "s0":
        return
    method = read_frozen()["method"]
    if method["effort"] not in EFFORTS or method != method_now(method["effort"]):
        raise SystemExit("고정한 요청문·모델·추론·조각 수가 지금 값과 달라 멈춤")
    if efforts is not None and efforts != [method["effort"]]:
        raise SystemExit(f"고정한 추론 설정({method['effort']}) 하나로만 돌린다")
    if stage == "s2":
        path = OUT / "stage1-pass.json"
        passed = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if passed.get("pass") is not True or passed.get("frozen_sha256") != sha256(OUT / "frozen.json"):
            raise SystemExit("지금 고정한 방법으로 1단계를 통과한 파일이 없어 확인용을 열지 않음")


# ── 답하기와 후보 요청 ──
def reask_settings(settings: Settings, effort: str) -> Settings:
    if settings.reask_timeout_s != TIMEOUT_S or prompt_sha256() != PROMPT_SHA256:
        raise SystemExit("되묻기 시간 제한이나 요청문이 정한 값과 달라 멈춤")
    return dataclasses.replace(settings, reask_model=MODEL, reask_reasoning_effort=effort)


def wide_settings(settings: Settings) -> Settings:
    return dataclasses.replace(settings, top_k=REASK_K)


def answer(case: dict, run: str, method: str, deps: Deps, settings: Settings, picked: str | None = None) -> dict:
    try:
        resp, err = answer_question(case["model_id"], case["question"], deps, settings, debug=True, picked_term=picked), ""
    except AppError as e:
        resp, err = {}, e.code
    return result_row(case, method, resp, err, deps.timings) | {
        "run": run, "model_id": case["model_id"], "picked_term": picked or "", "picked_used": "picked_term" in resp if picked and not err else ""}


def needs_reask(row: dict) -> bool:
    r = parse_result_row(row)
    return not (r["found"] or r["rule_blocked"] or r["error"])


def suggest(case: dict, run: str, efforts: list[str], deps: Deps, settings: Settings,
            find: Callable[..., ReaskResult] = find_terms) -> list[dict]:
    """조각은 한 번만 찾고, 추론 설정마다 같은 조각으로 후보를 요청한다. 질문은 운영처럼 가린 뒤 보낸다."""
    question, _ = mask_pii(case["question"])
    chunks = deps.search(case["model_id"], deps.embed_query(question), question, REASK_K)
    rows = []
    for effort in efforts:
        start = time.perf_counter()
        r = find(question, chunks, MODEL, reask_settings(settings, effort))
        inp, outp = r.usage.get("input_tokens", 0), r.usage.get("output_tokens", 0)
        rows.append({"id": case["id"], "run": run, "effort": effort, "type": case["type"], "question": case["question"],
                     "terms": r.terms, "reason": r.reason, "dropped": r.dropped,
                     "not_in_chunks": sum(not any(squash(t) in squash(c.content) for c in chunks) for t in r.terms),
                     "reask_ms": int((time.perf_counter() - start) * 1000), "input_tokens": inp, "output_tokens": outp,
                     "reasoning_tokens": r.usage.get("reasoning_tokens", 0), "cost_usd": cost_usd(inp, outp),
                     "chunk_ids": [c.id for c in chunks]})
    return rows


# ── 고르기 ──
PICK_HEADER = f"""# 고르기 표

문장이 가리키는 것과 같은 것을 뜻하는 후보가 있으면 그 하나, 없으면 {NO}.
각 문장의 마지막 줄에서 쌍점 뒤에 후보 하나를 글자 그대로 쓰거나 {NO}라고 쓴다.
"""


def pick_sheet(rows: list[dict], rng: random.Random) -> tuple[str, list[dict]]:
    """문장과 후보만 보이는 표와 대응표. 함정(첫 후보로 침)과 후보 없는 줄은 넣지 않는다."""
    rows = [r for r in rows if r["terms"] and not is_trap(r)]
    rng.shuffle(rows)
    lines, key = [PICK_HEADER], []
    for no, r in zip(rng.sample(range(100, 1000), len(rows)), rows):
        lines += [f"- 문장: {' '.join(r['question'].split())}", *[f"  - {t}" for t in r["terms"]], f"고르기 {no}: ", ""]
        key.append({"no": no} | {k: r[k] for k in ("id", "run", "effort", "terms")})
    return "\n".join(lines), key


def read_picks(path: Path, key: list[dict]) -> dict[int, str | None]:
    terms = {k["no"]: {squash(t): t for t in k["terms"]} for k in key}
    out: dict[int, str | None] = {}
    for m in re.finditer(r"^\s*고르기[ \t]*(\d+)[ \t]*:(.*)$", path.read_text(encoding="utf-8-sig"), re.MULTILINE):
        no, word = int(m[1]), squash(m[2])
        if no in out or no not in terms:
            raise SystemExit(f"고르기 {no}이 두 번 있거나 표에 없는 번호라 멈춤")
        if word != NO and word not in terms[no]:
            raise SystemExit(f"고르기 {no}의 낱말이 비었거나 후보에 없어 멈춤")
        out[no] = None if word == NO else terms[no][word]
    if missing := sorted(terms.keys() - out.keys()):
        raise SystemExit(f"고르지 않은 번호가 있어 멈춤: {missing}")
    return out


def picked_for(row: dict, picks: dict[int, str | None]) -> str | None:
    if not row["terms"]:
        return None
    return row["terms"][0] if is_trap(row) else picks[row["no"]]  # 함정은 가장 나쁜 경우로 첫 후보


# ── 결과 읽기(빠진 줄이 있으면 멈춤) ──
def _same_keys(name: str, got: list, want: list) -> None:
    if sorted(got) != sorted(want):
        raise SystemExit(f"{name}에 빠지거나 겹친 줄이 있어 멈춤: {len(got)}줄(있어야 할 줄 {len(want)})")


def read_first(stage: str, run: str) -> list[dict]:
    path = OUT / f"first-{stage}-{run}.csv"
    rows = read_rows(path)
    _same_keys(path.name, [r["id"] for r in rows], [c["id"] for c in load_cases(stage)])
    return rows


def _experiment(path: Path) -> dict:
    """결과 옆 실행 설정. 결과가 0줄이어도 무엇을 돌리려 했는지 알 수 있다."""
    settings = path.with_suffix(".settings.json")
    if not settings.exists():
        raise SystemExit(f"실행 설정이 없어 멈춤: {settings.name}")
    return json.loads(settings.read_text(encoding="utf-8"))["experiment"]


def read_terms(stage: str) -> list[dict]:
    """모든 회차의 후보. 회차마다 되물을 답(1차 답) × 돌리려던 추론 설정(실행 설정)이 모두 있어야 한다."""
    out = []
    for run in RUNS[stage]:
        path = OUT / f"terms-{stage}-{run}.jsonl"
        rows, efforts = read_jsonl(path), [m["effort"] for m in _experiment(path)["reask"]]
        needs = [r["id"] for r in read_first(stage, run) if needs_reask(r)]
        _same_keys(path.name, [(t["id"], t["effort"]) for t in rows], [(i, e) for i in needs for e in efforts])
        out += rows
    return out


def read_second(stage: str) -> list[dict]:
    """후보가 뜬 줄은 고르지 않았어도 한 줄씩 있다. 넓혀 답하기를 돌렸으면(실행 설정) 되물을 답마다 한 줄."""
    path = OUT / f"second-{stage}.csv"
    rows, terms = read_rows(path), read_terms(stage)
    want = [(t["id"], t["run"], f"reask-{t['effort']}") for t in terms if t["terms"]]
    if _experiment(path)["wide_top_k"]:
        want += [(r["id"], run, WIDE) for run in RUNS[stage] for r in read_first(stage, run) if needs_reask(r)]
    _same_keys(path.name, [(r["id"], r["run"], r["method"]) for r in rows], want)
    return rows


def judged_second(stage: str, verdicts: Path | None) -> list[dict]:
    """찾은 답에 판정을 붙인 다시 답. 찾은 답이 있는데 판정이 빠지면 멈춘다."""
    rows = [parse_result_row(r) for r in read_second(stage)]
    found = [r for r in rows if r["found"]]
    if not found:
        return rows
    if verdicts is None:
        raise SystemExit("찾은 답이 있어 --verdicts가 필요하다")
    key, given = json.loads((OUT / f"reask-{stage}-blind-key.json").read_text(encoding="utf-8")), read_verdicts(verdicts)
    # attach_verdicts의 멈춤 문구에는 방법 이름과 회차가 있어, 판정하는 사람이 보기 전에 여기서 답 번호만 내고 멈춘다
    if missing := sorted({k["no"] for k in key} - given.keys()):
        raise SystemExit(f"판정이 빠진 답이 있어 멈춤: {missing}")
    if {(r["id"], r["method"], r["run"]) for r in found} - {(k["id"], k["method"], k["run"]) for k in key}:
        raise SystemExit("판정지에 없는 답이 있어 멈춤(판정지를 만든 뒤 결과나 대응표가 바뀜)")
    return [r for r in rows if not r["found"]] + attach_verdicts(found, key, given)


def units(stage: str, method: str, second: list[dict]) -> list[dict]:
    """1차 답마다 한 줄: 1차 답, 후보, 고른 낱말, 다시 답(고르지 않았으면 None)."""
    second_of = {(r["id"], r["run"]): r for r in second if r["method"] == method}
    terms_of = {(t["id"], t["run"]): t for t in read_terms(stage) if f"reask-{t['effort']}" == method}
    out = []
    for run in RUNS[stage]:
        for f in read_first(stage, run):
            s = second_of.get((f["id"], run))
            picked = (s or {}).get("picked_term") or None
            t = terms_of.get((f["id"], run), {})
            out.append({"first": f, "terms": t.get("terms", []), "reason": t.get("reason", ""), "picked": picked,
                        "second": s if picked or method == WIDE else None})
    return out


# ── 세기와 관문 ──
def counts(rows: list[dict]) -> dict:
    """설계 6절 "세는 것"(답 단위). a·b·c는 답이 있는 문장, h는 함정. 오류 줄은 errors로 따로 센다.
    c는 오답(wrong)과 환각(halluc)의 합으로 기록만 하고, 관문은 둘을 따로 본다(결정 (267)).
    후보 요청의 api_error도 오류다. timeout·not_json은 서비스에서도 "후보 없음"이 되는 결과라 오류로 세지 않는다."""
    c = dict.fromkeys(("a", "b", "c", "h", "shown", "picked", "again_not_found", "trap_n", "trap_shown", "trap_not_found", "trap_other",
                       "trap_first_found", "b_border", "c_border", "h_border", "trap_good_border", "wrong", "halluc", "wrong_border",
                       "halluc_border", "errors"), 0)
    for r in rows:
        first = parse_result_row(r["first"])
        trap = is_trap(first)
        c["errors"] += bool(first["error"])
        c["trap_first_found"] += trap and first["found"]
        if not needs_reask(first):
            continue
        c["trap_n" if trap else "a"] += 1
        c["trap_shown" if trap else "shown"] += bool(r["terms"])
        c["picked"] += not trap and r["picked"] is not None
        c["errors"] += r["reason"] == "api_error"
        s = r["second"]
        if s is None:
            continue
        if s["error"]:
            c["errors"] += 1
        elif not s["found"]:
            c["trap_not_found" if trap else "again_not_found"] += 1
        else:
            kind, border = s["human_verdict"].removesuffix("(경계)"), s["human_verdict"].endswith("(경계)")
            if trap:
                c["h" if kind == "환각" else "trap_other"] += 1
                c["h_border"] += border and kind == "환각"
                c["trap_good_border"] += border and kind == "정답"
            else:
                c["b" if kind == "정답" else "c"] += 1
                c["b_border" if kind == "정답" else "c_border"] += border
                if kind != "정답":
                    name = "halluc" if kind == "환각" else "wrong"
                    c[name] += 1
                    c[f"{name}_border"] += border
    return c


def sentence_counts(rows: list[dict]) -> dict:
    """설계 6절 "문장 단위로 센 값": counts의 a·b·c·h를 문장으로. 두 회차 가운데 한 번이라도 해당하면 1. 판단에는 쓰지 않는다."""
    ids: dict[str, set] = {k: set() for k in "abch"}
    for r in rows:
        one = counts([r])
        for k in ids:
            if one[k]:
                ids[k].add(r["first"]["id"])
    return {k: len(v) for k, v in ids.items()}


def gate(counts: dict, criteria: dict) -> dict:
    """기준은 고정 파일의 값(criteria)만 쓴다. 경계 판정을 어느 쪽으로든 뒤집었을 때 결론이 바뀌는지도 낸다.
    정답(경계)은 오답으로, 오답(경계)·환각(경계)은 정답으로 뒤집는다."""
    need = max(criteria["b_min"], math.ceil(round(counts["a"] * criteria.get("b_ratio", 0), 9)))  # b_ratio·a_min은 2단계에만
    enough = counts["a"] >= criteria.get("a_min", 0)

    def ok(b: int, wrong: int, halluc: int, h: int) -> bool:
        return (enough and b >= need and wrong <= criteria["wrong_max"] and halluc <= criteria["halluc_max"]
                and h <= criteria["h_max"])

    b, wrong, halluc, h = counts["b"], counts["wrong"], counts["halluc"], counts["h"]
    passed = ok(b, wrong, halluc, h)
    good, bad_w, bad_h = counts["b_border"], counts["wrong_border"], counts["halluc_border"]
    to_bad = ok(b - good, wrong + good, halluc, h + counts["trap_good_border"])
    to_good = ok(b + bad_w + bad_h, wrong - bad_w, halluc - bad_h, h - counts["h_border"])
    return {"b_need": need, "result": "표본 부족" if not enough else "통과" if passed else "못 넘음", "pass": passed,
            "flip": {"정답(경계)을 틀림으로": to_bad, "틀림(경계)을 정답으로": to_good, "결론이 바뀜": passed != to_bad or passed != to_good}}


# ── 시간(미리보기 배포 두 개) ──
def time_one(case: dict, effort: str, post: Callable[[str, dict], dict]) -> dict:
    """후보 요청 한 번. 후보 낱말은 수만 남긴다. 꺼진 배포나 추론 설정이 다른 배포면 멈춘다(오류 응답에는 설정 값이 없어 보지 않음)."""
    resp = post(effort, {"model_id": case["model_id"], "question": case["question"]})
    if resp.get("reason") == "off":
        raise SystemExit(f"{effort} 배포의 되묻기가 꺼져 있어 멈춤(환경 변수 확인)")
    if "error_code" not in resp and resp.get("reasoning_effort") != effort:
        raise SystemExit(f"{effort} 배포의 추론 설정이 {resp.get('reasoning_effort')}라 멈춤(환경 변수 확인)")
    inp, outp = resp.get("input_tokens", 0), resp.get("output_tokens", 0)
    return {"id": case["id"], "effort": effort, "reason": resp.get("reason", ""), "latency_ms": resp.get("latency_ms"),
            "client_ms": resp.get("client_ms"), "terms": len(resp.get("terms", [])), "input_tokens": inp, "output_tokens": outp,
            "reasoning_tokens": resp.get("reasoning_tokens", 0), "cost_usd": cost_usd(inp, outp), "error": resp.get("error_code", "")}


def failed(row: dict) -> bool:
    return bool(row["error"]) or row["reason"] == "api_error"


def wake_up(cases: list[dict], post: Callable[[str, dict], dict]) -> None:
    """재기 전에 배포마다 한 번씩(재는 문장에 없는 WAKE_ID). 숫자만 찍고 결과에 넣지 않는다. 오류면 재기 전에 멈춘다."""
    case = next(c for c in cases if c["id"] == WAKE_ID)
    for effort in EFFORTS:
        row = time_one(case, effort, post)
        say(warm_up=effort, latency_ms=row["latency_ms"], cost_usd=row["cost_usd"])
        if failed(row):
            raise SystemExit(f"{effort} 배포를 깨우는 요청이 실패해 재기 전에 멈춤: {row['error'] or row['reason']}")


def time_rows(cases: list[dict], post: Callable[[str, dict], dict]) -> list[dict]:
    """미리 보기의 홀수 번호 문장을 두 설정에 번갈아 한 번씩."""
    odd = [c for c in cases if re.fullmatch(r"r\d*[13579]", c["id"])]
    return [time_one(case, effort, post) for i, case in enumerate(odd) for effort in method_order(list(EFFORTS), i)]


def time_summary(rows: list[dict]) -> dict:
    """시간은 서버가 잰 latency_ms(제한에 걸린 것 포함), 비용은 토큰 수를 받은 것만 평균.
    HTTP·네트워크 오류와 200으로 온 api_error는 errors로만 센다(빨리 실패한 줄이 평균을 짧게 만들지 않게)."""
    out = {}
    for effort in EFFORTS:
        mine = [r for r in rows if r["effort"] == effort]
        ok = [r for r in mine if not failed(r)]
        ms = [float(r["latency_ms"]) for r in ok]
        usd = [float(r["cost_usd"]) for r in ok if float(r["cost_usd"])]
        timeouts = sum(r["reason"] == "timeout" for r in ok)
        out[effort] = {"n": len(ok), "errors": len(mine) - len(ok), "avg_ms": round(sum(ms) / len(ms), 1) if ms else None,
                       "max_ms": max(ms, default=None), "timeouts": timeouts, "timeout_rate": timeouts / len(ok) if ok else None,
                       "avg_usd": round(sum(usd) / len(usd), 7) if usd else None}
    return out


def check_criteria(data: dict) -> dict:
    """사용자가 정한 기준 숫자. 빠지거나 남는 칸이 있으면 멈춘다(코드에 기본값을 두지 않음)."""
    number = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    if data.keys() != CRITERIA_KEYS.keys() | {"effort"} or data["effort"] not in EFFORTS or any(
            data[k].keys() != keys or not all(map(number, data[k].values())) for k, keys in CRITERIA_KEYS.items()):
        raise SystemExit(f"기준 파일의 칸이 맞지 않아 멈춤: effort와 {({k: sorted(v) for k, v in CRITERIA_KEYS.items()})}")
    return data


# ── 명령 ──
def say(**values) -> None:
    print(json.dumps(values, ensure_ascii=False), flush=True)


def _cost(rows: list[dict]) -> float:
    return round(sum(float(r["cost_usd"] or 0) for r in rows), 7)


def _avg(values: list[float], digits: int) -> float | None:
    return round(sum(values) / len(values), digits) if values else None


def _open_run(path: Path, label: str, experiment: dict) -> Settings:
    """AI를 부르기 전: 결과가 이미 있는지, 설정이 운영과 같은지 보고 실행 설정을 결과 옆에 남긴다."""
    from evaluation.run_config import write_settings
    require_new(path, path.with_suffix(".settings.json"))
    settings = _production_settings()
    path.parent.mkdir(parents=True, exist_ok=True)
    write_settings(path, settings, label, experiment=experiment)
    return settings


def _suggest_all(path: Path, label: str, cases: list[dict], run: str, efforts: list[str]) -> None:
    settings = _open_run(path, label, {"reask": [method_now(e) for e in efforts]})
    from app.ask.routes import get_deps
    write_jsonl(path, (row for c in cases for row in suggest(c, run, efforts, get_deps(), settings)))
    rows = read_jsonl(path)
    for e in efforts:
        mine = [r for r in rows if r["effort"] == e]
        ms = [r["reask_ms"] for r in mine]
        say(file=path.name, effort=e, n=len(mine), shown=sum(bool(r["terms"]) for r in mine),
            reasons={k: sum(r["reason"] == k for r in mine) for k in sorted({r["reason"] for r in mine})},
            dropped=sum(r["dropped"] for r in mine), avg_ms=round(sum(ms) / len(ms)) if ms else None, max_ms=max(ms, default=None),
            input_tokens=sum(r["input_tokens"] for r in mine), output_tokens=sum(r["output_tokens"] for r in mine), cost_usd=_cost(mine))


def cmd_format(args) -> None:
    cases = [c for c in load_cases("s0") if c["id"] in FORMAT_IDS]
    name = f"format-{prompt_sha256()[:8]}"  # 요청문을 바꾸면 새 파일
    _suggest_all(OUT / f"{name}.jsonl", name, cases, "format", ["none"])


def cmd_first(args) -> None:
    path = OUT / f"first-{args.stage}-{args.run}.csv"
    require_new(path)
    cases = load_cases(args.stage)
    settings = _open_run(path, path.stem, {"stage": args.stage, "run": args.run})
    from app.ask.routes import get_deps
    write_rows(path, FIRST_COLUMNS, (answer(c, args.run, "m0", get_deps(), settings) for c in cases))
    rows = read_first(args.stage, args.run)
    say(file=path.name, n=len(rows), needs_reask=sum(map(needs_reask, rows)), errors=sum(bool(r["error"]) for r in rows), cost_usd=_cost(rows))


def cmd_terms(args) -> None:
    needs = {r["id"] for r in read_first(args.stage, args.run) if needs_reask(r)}
    cases = [c for c in load_cases(args.stage) if c["id"] in needs]
    name = f"terms-{args.stage}-{args.run}"
    _suggest_all(OUT / f"{name}.jsonl", name, cases, args.run, args.efforts)


def cmd_pick_sheet(args) -> None:
    sheet, key_path = OUT / f"pick-{args.stage}-sheet.md", OUT / f"pick-{args.stage}-key.json"
    require_new(sheet, key_path)
    text, key = pick_sheet(read_terms(args.stage), random.SystemRandom())
    sheet.write_text(text, encoding="utf-8", newline="\n")
    key_path.write_text(json.dumps(key, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    say(sheet=str(sheet), n=len(key), key_sha256=sha256(key_path))


def cmd_second(args) -> None:
    if sha256(args.picks) != args.sha256.lower():
        raise SystemExit("고른 파일의 해시가 커밋한 값과 달라 멈춤")
    path = OUT / f"second-{args.stage}.csv"
    require_new(path)
    key = json.loads((OUT / f"pick-{args.stage}-key.json").read_text(encoding="utf-8"))
    picks = read_picks(args.picks, key)
    no_of = {(k["id"], k["run"], k["effort"]): k["no"] for k in key}
    terms = [t | {"no": no_of.get((t["id"], t["run"], t["effort"]))} for t in read_terms(args.stage) if t["terms"]]
    cases = {c["id"]: c for c in load_cases(args.stage)}
    wide = [(r["id"], run) for run in RUNS[args.stage] for r in read_first(args.stage, run) if needs_reask(r)] if args.wide else []
    settings = _open_run(path, path.stem, {"picks_sha256": args.sha256.lower(), "wide_top_k": REASK_K if args.wide else None,
                                           "reask": [method_now(e) for e in sorted({t["effort"] for t in terms})]})
    from app.ask.routes import get_deps

    def rows():
        for t in terms:
            case, method = cases[t["id"]], f"reask-{t['effort']}"
            if picked := picked_for(t, picks):
                yield answer(case, t["run"], method, get_deps(), reask_settings(settings, t["effort"]), picked)
            else:  # 고르지 않은 줄도 남겨 빠진 줄과 구분한다
                yield case | {"run": t["run"], "method": method, "found": False}
        for qid, run in wide:
            yield answer(cases[qid], run, WIDE, get_deps(), wide_settings(settings))

    write_rows(path, SECOND_COLUMNS, rows())
    done = [parse_result_row(r) for r in read_second(args.stage)]
    for m in dict.fromkeys(r["method"] for r in done):
        mine = [r for r in done if r["method"] == m]
        say(file=path.name, method=m, rows=len(mine), answered=sum(bool(r["picked_term"]) or m == WIDE for r in mine),
            found=sum(r["found"] for r in mine), errors=sum(bool(r["error"]) for r in mine),
            picked_not_used=sum(r["picked_used"] == "False" for r in mine), cost_usd=_cost(mine))


def cmd_judge_sheet(args) -> None:
    label = f"reask-{args.stage}"
    found_csv, sheet, key = OUT / f"judge-{args.stage}.csv", OUT / f"{label}-blind-sheet.md", OUT / f"{label}-blind-key.json"
    require_new(found_csv, sheet, key)
    found = [r for r in read_second(args.stage) if parse_result_row(r)["found"]]
    if not found:
        return say(stage=args.stage, n=0, note="찾은 답이 없어 판정지를 만들지 않음")
    random.SystemRandom().shuffle(found)  # 판정지는 처음 나온 순서로 적는다. 방법 순서대로 두면 넓혀 답하기만 찾은 문장이 끝에 모인다
    write_rows(found_csv, SECOND_COLUMNS, found)
    write_blind(found_csv, {}, label=label, out=OUT)
    say(sheet=str(sheet), n=len(found), key_sha256=sha256(key))


def cmd_table(args) -> None:
    second, terms = judged_second(args.stage, args.verdicts), read_terms(args.stage)
    times = time_summary(read_rows(OUT / "time.csv")) if (OUT / "time.csv").exists() else {}
    columns = {}
    for effort in EFFORTS + (None,):
        method = WIDE if effort is None else f"reask-{effort}"
        mine = [t for t in terms if t["effort"] == effort]
        answers = [r for r in second if r["method"] == method and (r["picked_term"] or effort is None)]
        if not mine and not answers:
            continue
        rows = units(args.stage, method, second)
        c, s, t = counts(rows), sentence_counts(rows), times.get(effort, {})
        ask_ms = [float(x["reask_ms"]) for x in mine if x["reason"] != "api_error"]  # 배포 값처럼 실패한 요청은 시간에서 뺀다
        again_ms = [float(r["latency_ms"]) for r in answers if r["latency_ms"] and not r["error"]]
        ask_usd, again_usd = ([usd for x in xs if (usd := float(x["cost_usd"] or 0))] for xs in (mine, answers))
        columns[method] = {
            "못 찾은 답(답이 있는 문장)": c["a"], "후보가 뜬 수": c["shown"], "사용자가 고른 수": c["picked"],
            "맞는 답": c["b"], "틀린 내용": c["c"], "또 못 찾음": c["again_not_found"],
            "못 찾은 답(함정)": c["trap_n"], "함정에서 후보가 뜬 수": c["trap_shown"], "함정에서 지어낸 답": c["h"],
            "함정에서 환각이 아닌 다른 답": c["trap_other"], "오류": c["errors"],
            "못 찾은 문장(답이 있는 문장)": s["a"], "맞는 답이 나온 문장": s["b"], "틀린 내용이 나온 문장": s["c"],
            "함정에서 지어낸 답이 나온 문장": s["h"],
            "후보 요청 시간 평균 ms(배포)": t.get("avg_ms"), "후보 요청 시간 가장 긴 값 ms(배포)": t.get("max_ms"),
            "8초 제한에 걸린 수(배포)": t.get("timeouts"),
            "후보 요청 시간 평균 ms(로컬)": _avg(ask_ms, 1), "후보 요청 시간 가장 긴 값 ms(로컬)": max(ask_ms, default=None),
            "8초 제한에 걸린 수(로컬)": sum(x["reason"] == "timeout" for x in mine),
            "다시 답 시간 평균 ms(로컬)": _avg(again_ms, 1), "다시 답 시간 가장 긴 값 ms(로컬)": max(again_ms, default=None),
            "후보 요청 한 번 비용 달러(로컬)": _avg(ask_usd, 7), "다시 답 한 번 비용 달러(로컬)": _avg(again_usd, 7),
            "형식 실패": sum(x["reason"] == "not_json" for x in mine), "후보 요청 오류": sum(x["reason"] == "api_error" for x in mine),
            "걸러진 낱말": sum(x["dropped"] for x in mine), "조각에 없는 낱말": sum(x["not_in_chunks"] for x in mine),
            "고른 낱말이 쓰이지 않은 답": sum(r["picked_used"] == "False" for r in answers)}
        if effort is None:  # 넓혀 답하기에는 후보가 없다
            columns[method] |= dict.fromkeys(("후보가 뜬 수", "사용자가 고른 수", "함정에서 후보가 뜬 수", "8초 제한에 걸린 수(로컬)", "형식 실패",
                                              "후보 요청 오류", "걸러진 낱말", "조각에 없는 낱말", "고른 낱말이 쓰이지 않은 답"))
    print("| 항목 | " + " | ".join(columns) + " |\n|---|" + "---|" * len(columns))
    for name in next(iter(columns.values()), {}):
        print(f"| {name} | " + " | ".join("-" if v[name] is None else str(v[name]) for v in columns.values()) + " |")


def cmd_time(args) -> None:
    urls = {"none": args.none, "low": args.low}
    for url in urls.values():
        assert_not_production(url)
    path = OUT / "time.csv"
    require_new(path)
    from ingest.__main__ import load_env
    load_env()  # 보호 우회 값은 .env에서 읽고 출력하지 않는다
    secret = os.environ.get("VERCEL_AUTOMATION_BYPASS_SECRET") or None
    for url in urls.values():  # 배포가 답하는지 먼저 본다(AI·DB 호출 없음)
        req = urllib.request.Request(url.rstrip("/") + "/api/health", headers=bypass_headers(secret))
        with urllib.request.urlopen(req, timeout=60) as resp:
            json.load(resp)  # 보호 화면(HTML)이면 여기서 멈춘다
    cases = load_cases("s0")
    post = lambda e, body: post_ask(urls[e], body, secret=secret, path="/api/ask/terms")
    wake_up(cases, post)
    rows = time_rows(cases, post)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_rows(path, TIME_COLUMNS, rows)
    say(file=path.name, cost_usd=_cost(rows), **time_summary(rows))


def cmd_freeze(args) -> None:
    """측정 전 결정(048)을 커밋한 뒤 한 번만. 시간·비용 기준(3·4)은 여기서 판정하고 못 넘으면 고정하지 않는다."""
    path = OUT / "frozen.json"
    require_new(path)
    commit = emb_retry._full_commit(args.adr_commit, ROOT)
    emb_retry._require_adr(commit, ROOT, "048", ADR048)
    if prompt_sha256() != PROMPT_SHA256:
        raise SystemExit("요청문이 정한 해시와 달라 멈춤")
    criteria = check_criteria(json.loads(args.criteria.read_text(encoding="utf-8")))
    measured = time_summary(read_rows(OUT / "time.csv"))[criteria["effort"]]
    if measured["errors"] or measured["n"] != TIME_N:
        raise SystemExit(f"시간 결과에 오류가 있거나 {TIME_N}줄이 아니라 고정하지 않음(다시 잴지는 사용자가 정한다): {measured}")
    limits = {"avg_ms": criteria["time"]["avg_ms"], "timeout_rate": criteria["time"]["timeout_rate"], "avg_usd": criteria["cost"]["avg_usd"]}
    if over := [k for k, limit in limits.items() if measured[k] is None or measured[k] > limit]:
        raise SystemExit(f"시간·비용 기준을 못 넘어 고정하지 않음: {over} {measured}")
    data = {"decision_record": "048", "commit": commit, "written_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "method": method_now(criteria["effort"]), "criteria": criteria, "measured": measured}
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    say(file=path.name, sha256=sha256(path), effort=criteria["effort"], measured=measured)


def cmd_gate(args) -> None:
    frozen = read_frozen()
    passed_file = OUT / "stage1-pass.json"
    if args.stage == "s1":
        require_new(passed_file)
    second = judged_second(args.stage, args.verdicts)
    rows = units(args.stage, f"reask-{frozen['method']['effort']}", second)
    c = counts(rows)
    criteria = frozen["criteria"][args.stage]
    result = gate(c, criteria)
    say(stage=args.stage, counts=c, sentences=sentence_counts(rows), gate=result)
    if any(r["method"] == WIDE for r in second):  # 같은 기준으로 세어 기록만 한다. 통과 파일은 되묻기 결과로만 쓴다(결정 (265))
        wide = units(args.stage, WIDE, second)
        wide_c = counts(wide)
        say(stage=args.stage, wide_counts=wide_c, wide_sentences=sentence_counts(wide), wide_gate=gate(wide_c, criteria))
    if c["errors"]:
        return say(note="오류 줄이 있어 통과 파일을 쓰지 않음(사용자가 정한다)")
    if args.stage == "s1" and result["pass"]:
        with passed_file.open("x", encoding="utf-8") as f:
            json.dump({"pass": True, "frozen_sha256": sha256(OUT / "frozen.json"),
                       "verdicts_sha256": sha256(args.verdicts), "counts": c}, f, ensure_ascii=False, indent=1)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m measure.reask_eval")
    sub = ap.add_subparsers(dest="command", required=True)

    def command(name: str, fn, *, stages=("s0", "s1", "s2")):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if stages:
            p.add_argument("stage", choices=stages)
        return p

    command("format", cmd_format, stages=None)
    command("first", cmd_first).add_argument("run", choices=["r1", "r2"])
    p = command("terms", cmd_terms)
    p.add_argument("run", choices=["r1", "r2"])
    p.add_argument("--efforts", nargs="+", choices=EFFORTS, required=True)
    command("pick-sheet", cmd_pick_sheet)
    p = command("second", cmd_second)
    p.add_argument("--picks", type=Path, required=True)
    p.add_argument("--sha256", required=True)
    p.add_argument("--wide", action="store_true")
    command("judge-sheet", cmd_judge_sheet)
    command("table", cmd_table).add_argument("--verdicts", type=Path)
    p = command("time", cmd_time, stages=None)
    p.add_argument("--none", required=True)
    p.add_argument("--low", required=True)
    p = command("freeze", cmd_freeze, stages=None)
    p.add_argument("--adr-commit", required=True)
    p.add_argument("--criteria", type=Path, required=True)
    command("gate", cmd_gate, stages=("s1", "s2")).add_argument("--verdicts", type=Path)

    args = ap.parse_args(argv)
    stage = getattr(args, "stage", None)
    if stage:
        if getattr(args, "run", "r1") not in RUNS[stage]:
            raise SystemExit(f"{stage}의 회차는 {RUNS[stage]}뿐이다")
        require_stage(stage, getattr(args, "efforts", None))
    args.fn(args)


if __name__ == "__main__":
    main()
