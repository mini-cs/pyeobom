"""사진 읽는 도구 비교(사진으로 묻기 2 · 3단계 계획 Task 2): 연습용 50장을 도구마다 한 번씩 읽히고 센다.

사진과 읽은 글은 measure/out/photo_read/(git 밖)에만 둔다. 화면에는 숫자, 코드와 모델명 글자, 사진 번호만 낸다.
세는 법은 docs/평가/photo.md의 "사진 비교 전에 정한 것"에 고정했다. 확인용 사진은 이 명령으로 읽지 않는다.
CLI: python -m measure.photo_compare smoke --tool <도구> | run --tool <도구> [--estimate-usd <장부에 적은 예상>] | score
smoke로 읽은 사진은 본 읽기로 친다. 이미 읽은 사진은 다시 부르지 않고, 실패한 사진은 끝난 뒤 한 번만 더 읽는다.
"""
import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path
from statistics import median

import httpx
import openai

from app.catalog.registry import load_models
from app.photo.match import match_code, match_model, model_key
from ingest.__main__ import load_env
from ingest.load import ROOT
from ingest.page_reader import CAP_USD
from measure import photo_api
from measure.budget import check_budget
from measure.page_api import DAY_LIMIT, PageApiError
from measure.photo_api import OPENAI_TOOLS, TIMEOUT_SECONDS

OUT = ROOT / "measure" / "out" / "photo_read"
REPORT = ROOT / "docs" / "평가" / "photo.md"
PRACTICE_SHA256 = "e43c52f7af54bbfc53908d23d7a1aef2d654708da504a0854c1b1cdfce706f9b"
SMALL_TOOL, SMALL_SHA256 = "terra-low-1024", "7612958210ff3af596fc44bdbe18030fa74c6e9f861898099a1a5f17a7f53c01"  # 줄인 사진의 해시 목록
LOCAL_TOOLS = ("rapidocr", "tesseract")
TOOLS = (*OPENAI_TOOLS, "gemini-hydrogen", "clova", "upstage-ocr", *LOCAL_TOOLS)
# 부르기 전에 장부(REPORT)에 있어야 하는 줄의 앞부분
LEDGER = {"luna-none": ("| 8 |", "| 9 |"), "luna-low": ("| 8 |", "| 9 |"), "terra-low": ("| 19 |",),
          "terra-low-1024": ("| 21 |",),
          "clova": ("| CLOVA OCR 사진 비교",), "upstage-ocr": ("| Upstage Document OCR 사진 비교",)}
PHOTO_LIMITS = {"luna-none": 0.0010, "luna-low": 0.0010, "terra-low": 0.00495, "terra-low-1024": 0.00214}  # 첫 사진이 넘으면 멈춘다
MAX_ERRORS = 5
RESULTS = ("맞음", "틀림", "못 읽음")
HOWS = {"front": "정면", "tilt": "비스듬히", "dark": "어둡게"}


# ── 글자 읽기 전용 도구의 규칙 ──
def _height(box: list) -> float:
    return (math.dist(box[0], box[3]) + math.dist(box[1], box[2])) / 2


def group_lines(boxes: list) -> list[list]:
    """[글, 네 꼭짓점]들을 자리로 줄에 묶는다. 사진이 기운 만큼 되돌린 뒤 가운데 높이로 견준다."""
    slopes = [math.atan2(b[1][1] - b[0][1], b[1][0] - b[0][0]) for _, b in boxes if math.dist(b[0], b[1]) >= 2 * _height(b)]
    angle = median(slopes) if slopes else 0.0
    cos, sin = math.cos(-angle), math.sin(-angle)
    placed = []
    for text, b in boxes:
        x, y = sum(p[0] for p in b) / 4, sum(p[1] for p in b) / 4
        placed.append((x * sin + y * cos, x * cos - y * sin, _height(b), [text, b]))
    lines: list[list] = []
    for one in sorted(placed, key=lambda p: p[:2]):
        same = next((ln for ln in lines if any(abs(one[0] - o[0]) < min(one[2], o[2]) / 2 for o in ln)), None)
        if same is None:
            lines.append([one])
        else:
            same.append(one)
    return [[o[3] for o in sorted(ln, key=lambda o: o[1])] for ln in lines]


def pick_display(lines: list[list], brand: str) -> tuple[str, list[str]]:
    codes = {code for ln in lines for text, _ in ln for code, listed in (match_code(w, brand) for w in text.split()) if listed}
    if codes:
        return ("code", list(codes)) if len(codes) == 1 else ("unreadable", [])
    korean = [(max(heights), " ".join(text for text, _ in ln)) for ln in lines
              if (heights := [_height(b) for text, b in ln if re.search(r"[가-힣]", text)])]
    return ("sentence", [max(korean, key=lambda k: k[0])[1]]) if korean else ("unreadable", [])


def pick_label(lines: list[list]) -> tuple[str, list[str]]:
    """"모델"이 든 낱말의 오른쪽 글. 한 낱말에 붙어 있으면 마지막 한글과 쌍점 뒤도 쓴다."""
    names = []
    for ln in lines:
        words = [w for text, _ in ln for w in text.split()]
        at = next((i for i, w in enumerate(words) if "모델" in w), None)
        if at is not None:
            names += [w for w in (re.split(r"[가-힣:：]", words[at])[-1], *words[at + 1:]) if w]
    return ("names", names) if names else ("unreadable", [])


def picked(item: dict, row: dict) -> tuple[str, list[str]]:
    """저장한 한 줄 → (kind, 글). 시간 초과와 끝내 실패한 사진은 못 읽음."""
    if row.get("timeout") or "failed" in row or row["ms"] > TIMEOUT_SECONDS * 1000:
        return "unreadable", []
    if "kind" in row:
        return row["kind"], row["texts"]
    lines = row["lines"] if "lines" in row else group_lines(row["boxes"])
    return pick_label(lines) if item["set"] == "label" else pick_display(lines, item["brand"])


# ── 세는 법 ──
def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", "", text)


def _head(name: str) -> str:
    return re.split(r"[./]", "".join(name.split()))[0].upper()


def judge(item: dict, kind: str, texts: list[str]) -> dict:
    out = {"wrong_link": False, "serial": False}
    if item["set"] == "label":
        status, model_id, _ = match_model(texts, load_models())
        out["wrong_link"] = status == "matched" and model_id != item["model_id"]
        out["serial"] = any(item["serial"].upper() in "".join(t.split()).upper() for t in texts)
        readable = any(model_key(t) for t in texts)
        right = {_head(t) for t in texts} & {_head(a) for a in item["answers"]}
    elif kind == "code":
        readable, right = True, item["kind"] == "code" and match_code(texts[0], item["brand"])[0] in item["answers"]
    else:
        readable = kind == "sentence" and _plain(texts[0]) != ""
        right = readable and item["kind"] == "sentence" and any(_plain(texts[0]).startswith(_plain(a)) for a in item["answers"])
    return out | {"result": RESULTS[2] if not readable else RESULTS[0] if right else RESULTS[1]}


# ── 자료와 저장 ──
def _checked_json(path: Path, sha256: str) -> list[dict]:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise SystemExit(f"{path.name}의 해시가 적어 둔 값과 다름")
    return json.loads(data)


def load_items(tool: str = "") -> list[dict]:
    """정답과 찍은 방법. 줄인 사진을 읽는 도구는 사진의 해시만 다르다."""
    items = _checked_json(OUT / "practice" / "practice.json", PRACTICE_SHA256)
    if tool == SMALL_TOOL:
        small = {r["id"]: r["sha256"] for r in _checked_json(OUT / "practice-1024" / "practice-1024.json", SMALL_SHA256)}
        items = [i | {"sha256": small[i["id"]]} for i in items]
    return items


def photo_path(tool: str, item: dict) -> Path:
    return OUT / ("practice-1024" if tool == SMALL_TOOL else "practice") / f"{item['id']}.jpg"


def rows_path(tool: str) -> Path:
    return OUT / "compare" / f"{tool}.jsonl"


def load_rows(tool: str) -> list[dict]:
    path = rows_path(tool)
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def _save(tool: str, row: dict) -> None:
    path = rows_path(tool)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def final_rows(rows: list[dict]) -> dict[str, dict]:
    """사진마다 끝난 한 줄. 읽은 것, 또는 두 번째로 실패한 것."""
    done, fails = {}, Counter()
    for row in rows:
        fails[row["id"]] += "failed" in row
        if "failed" not in row or fails[row["id"]] == 2:
            done[row["id"]] = row
    return done


# ── 읽기 ──
def _client(tool: str):
    if tool in OPENAI_TOOLS:
        return openai.OpenAI(api_key=os.environ.get("OPENAI_API_KEY") or "없음", timeout=TIMEOUT_SECONDS, max_retries=0)
    return httpx.Client()


def _read_api(tool: str, todo: list[dict]) -> None:
    load_env()
    client = _client(tool)
    try:
        for item in todo:
            if tool == "upstage-ocr":
                time.sleep(photo_api.UPSTAGE_GAP_SECONDS)
            try:
                row = photo_api.read(tool, item["set"], photo_path(tool, item).read_bytes(), env=os.environ, client=client)
            except PageApiError as e:
                if e.kind == DAY_LIMIT:
                    raise SystemExit(str(e)) from None
                print(f"{item['id']}: {e}")
                row = {"failed": e.kind}
            first = not load_rows(tool)
            _save(tool, {"id": item["id"]} | row)
            limit = PHOTO_LIMITS.get(tool)
            if first and limit and row.get("cost_usd", 0) > limit:
                raise SystemExit(f"{tool}: 첫 사진 {row['cost_usd']:.7f}달러가 {limit}달러를 넘어 멈춤")
    finally:
        client.close()


def _read_local(tool: str, todo: list[dict]) -> None:
    paths = {str(photo_path(tool, item)): item["id"] for item in todo}
    if tool == "tesseract":
        done = subprocess.run(["node", str(ROOT / "measure" / "page_ocr.mjs"), "tesseract-lines", *paths],
                              stdout=subprocess.PIPE, encoding="utf-8", check=True)
        lines = done.stdout.split("\n")
    else:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "rows.jsonl"
            subprocess.run([str(OUT / "venv" / "Scripts" / "python.exe"), str(ROOT / "experiments" / "photo_read" / "run_rapidocr.py"),
                            str(out), *paths], check=True)
            lines = out.read_text(encoding="utf-8").split("\n") if out.exists() else []
    got = {paths[r["file"]]: r for r in map(json.loads, filter(None, lines))}
    for item in todo:
        r = got.get(item["id"])
        _save(tool, {"id": item["id"], "failed": "글이 오지 않음"} if r is None else
              {"id": item["id"], "ms": r["ms"], "cost_usd": 0} | {k: r[k] for k in ("lines", "boxes") if k in r})


def check_ledger(tool: str, estimate_usd: float | None, needs_estimate: bool) -> None:
    lines = REPORT.read_text(encoding="utf-8").splitlines()
    found = [next((ln for ln in lines if ln.startswith(mark)), None) for mark in LEDGER.get(tool, ())]
    if None in found:
        raise SystemExit(f"{tool}: 장부({REPORT.name})에 줄이 없어 부르지 않음")
    if tool in OPENAI_TOOLS and needs_estimate:
        limit = sum(float(ln.split("|")[3]) for ln in found)
        if estimate_usd is None or not (0 < estimate_usd <= limit and check_budget([], estimate_usd, cap_usd=CAP_USD)):
            raise SystemExit(f"{tool}: --estimate-usd가 없거나 장부의 예상 {limit:.4f}달러를 넘어 부르지 않음")


def run(tool: str, items: list[dict], *, passes: tuple[int, ...] = (0, 1)) -> None:
    for item in items:
        if hashlib.sha256(photo_path(tool, item).read_bytes()).hexdigest() != item["sha256"]:
            raise SystemExit(f"{item['id']}: 그림의 해시가 적어 둔 값과 다름")
    for fails in passes:  # 두 번째는 앞에서 실패한 사진만
        rows = load_rows(tool)
        done, failed = final_rows(rows), Counter(r["id"] for r in rows if "failed" in r)
        if todo := [i for i in items if i["id"] not in done and failed[i["id"]] == fails]:
            (_read_local if tool in LOCAL_TOOLS else _read_api)(tool, todo)
    rows = load_rows(tool)
    print(f"{tool}: 끝난 사진 {len(final_rows(rows))}장, 비용 {sum(r.get('cost_usd', 0) for r in rows):.7f}달러, "
          f"글이 온 응답의 모델 {sorted({str((r.get('detail') or {}).get('model')) for r in rows if 'ms' in r})}")


# ── 표 ──
def summarize(tool: str, items: list[dict]) -> dict | None:
    """다 읽지 않은 도구는 None."""
    rows = final_rows(load_rows(tool))
    if any(i["id"] not in rows for i in items):
        return None
    out = {"display": dict.fromkeys(RESULTS, 0), "label": dict.fromkeys(RESULTS, 0), "how": dict.fromkeys(HOWS, 0), "wrong": [],
           "wrong_link": [], "serial": [], "errors": sum("failed" in r for r in rows.values()),
           "timeouts": sum(bool(r.get("timeout")) or r.get("ms", 0) > TIMEOUT_SECONDS * 1000 for r in rows.values()),
           "ms": median([r["ms"] for r in rows.values() if "ms" in r] or [0]), "cost_usd": sum(r.get("cost_usd", 0) for r in rows.values()) / len(items)}
    for item in items:
        kind, texts = picked(item, rows[item["id"]])
        verdict = judge(item, kind, texts)
        out[item["set"]][verdict["result"]] += 1
        out["how"][item["how"]] += verdict["result"] == "맞음"
        for key in ("wrong_link", "serial"):
            if verdict[key]:
                out[key].append(item["id"])
        if verdict["result"] == "틀림":  # 문장은 글을 적지 않는다
            hidden = item.get("kind") == "sentence" or kind == "sentence"
            shown = [k for k in map(model_key, texts) if k] if kind == "names" else [match_code(t, item["brand"])[0] for t in texts]
            out["wrong"].append(f"{item['id']}(문장)" if hidden else f"{item['id']} {' · '.join(shown)}")
    return out


def order(s: dict) -> tuple:
    return (s["display"]["틀림"] + s["label"]["틀림"], -s["display"]["맞음"] - s["label"]["맞음"], s["ms"], s["cost_usd"])


def score() -> None:
    items = load_items()
    all_ = {tool: summarize(tool, items) for tool in TOOLS}
    table = {t: s for t, s in all_.items() if s and s["errors"] <= MAX_ERRORS}
    ranked = sorted(table, key=lambda t: order(table[t]))
    totals = Counter(i["how"] for i in items)
    print("| 도구 | 표시창 맞음 · 틀림 · 못 읽음 | 라벨 맞음 · 틀림 · 못 읽음 | 장당 시간(중앙값) | 장당 비용(달러) |\n|---|---|---|---|---|")
    for t in ranked:
        s = table[t]
        cells = [" · ".join(str(s[part][r]) for r in RESULTS) for part in ("display", "label")]
        print(f"| `{t}` | {cells[0]} | {cells[1]} | {s['ms']:.0f}ms | {s['cost_usd']:.7f} |")
    print("\n| 도구 | " + " | ".join(f"{name} {totals[h]}장" for h, name in HOWS.items()) + " |\n|---|---|---|---|")
    for t in ranked:
        print(f"| `{t}` | " + " | ".join(str(table[t]["how"][h]) for h in HOWS) + " |")
    print("\n| 도구 | 잘못 이어짐 | 제조번호 | 오류 | 시간 초과 |\n|---|---|---|---|---|")
    for t in ranked:
        s = table[t]
        cells = [f"{len(s[k])}" + (f"({', '.join(s[k])})" if s[k] else "") for k in ("wrong_link", "serial")]
        print(f"| `{t}` | {cells[0]} | {cells[1]} | {s['errors']} | {s['timeouts']} |")
    print("\n틀린 것")
    for t in ranked:
        print(f"- `{t}`: {', '.join(table[t]['wrong']) or '없음'}")
    if left := [t for t in TOOLS if all_[t] is None]:
        print(f"\n아직 다 읽지 않아 표에 넣지 않음: {', '.join(left)}")
    if broken := [f"{t}({all_[t]['errors']}장)" for t in TOOLS if all_[t] and t not in table]:
        print(f"\n오류가 {MAX_ERRORS}장을 넘어 표에 넣지 않음: {', '.join(broken)}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m measure.photo_compare")
    p.add_argument("command", choices=("smoke", "run", "score"))
    p.add_argument("--tool", choices=TOOLS)
    p.add_argument("--estimate-usd", type=float)
    a = p.parse_args(argv)
    if a.command == "score":
        return score()
    if not a.tool:
        p.error("--tool이 필요함")
    check_ledger(a.tool, a.estimate_usd, needs_estimate=a.command == "run")
    items = load_items(a.tool)
    if a.command == "smoke":
        run(a.tool, items[:1], passes=(0,))
    else:
        run(a.tool, items)


if __name__ == "__main__":
    main()
