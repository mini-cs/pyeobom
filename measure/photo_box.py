"""흐리게 줄인 사진에서 AI가 표시창 자리를 찾는지, 네모 안만 자른 사진을 terra가 읽는지 잰다(계획 Task 8 Step 2-2).

자료 · 세는 법 · 규칙은 docs/평가/photo.md의 "네모를 AI가 잡고 네모 안만 읽히기 전에 정한 것"에 고정했다.
사진과 읽은 글은 measure/out/photo_read/box/(git 밖)에만 둔다. 화면에는 숫자와 사진 번호만 낸다.
CLI: python -m measure.photo_box prepare | read --set practice|confirm --tool <도구> | score --set practice|confirm | sheet
     | read-crop | score-crop
read가 낸 SHA-256을 photo.md에 적고 커밋해야 score가 돈다.
"""
import argparse
import base64
import json
import os
import subprocess
import time
import zipfile
from pathlib import Path

import httpx
import openai
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

from app.photo.box import MAX_OUTPUT_TOKENS, SCHEMA, TIMEOUT_S, find_box, parse_box
from app.photo.jpeg import jpeg_size
from app.photo.read import prompt_text
from ingest.__main__ import load_env
from ingest.page_reader import CAP_USD, MODELS
from measure import photo_compare
from measure import photo_confirm as pc
from measure.a11y import serve_public
from measure.budget import check_budget
from measure.page_api import DAY_LIMIT
from measure.photo_api import _Recorder
from measure.photo_compare import RESULTS as READ_RESULTS
from measure.photo_compare import final_rows, picked
from measure.photo_compare import judge as judge_read

OUT = photo_compare.OUT / "box"
ITEMS = pc.ROOT / "measure" / "photo_find_items.json"
ITEMS_SHA256 = "8aee6acf55c144dc815fbe24bce530a63e21bd1aee5c8583a23bbaff9966cd8d"
MADE = pc.ROOT / "measure" / "photo_box_photos.json"  # 만든 사진의 해시
SCENES_SHA256 = "c6c8969560085cd5731f6276b3b54d7a20c6504d3fe2c6439f8b76f788dd2aef"
CROPS_SHA256 = "cda5a417b3b93fe798df6ba7d45d90ff8f2f420e39d69b9947f995a537a8ed0c"
SIDES = (96, 160)
LUNA, TERRA = "gpt-6-luna", "gpt-6.1-terra"
GEMINI = ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite")
TOOLS = {f"luna-{effort}-{side}": (LUNA, effort, side) for side in SIDES for effort in ("none", "low")} | {"terra-low-160": (TERRA, "low", 160)} | {
    f"{model}-{side}": (model, "minimal", side) for model in GEMINI for side in SIDES}
LEDGER = {("practice", LUNA): "| 25 |", ("confirm", LUNA): "| 26 |", ("practice", TERRA): "| 28 |", ("confirm", TERRA): "| 29 |"}
CROP_LEDGER, RULE = "| 27 |", "**규칙 A"
FIRST_USD = {LUNA: 0.0005, TERRA: 0.0025}  # 첫 사진이 넘으면 멈춘다
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
GEMINI_GAP_SECONDS = 6.5  # 부름 사이. 분당 한도에 걸리지 않게
RESULTS = ("맞음", "잘림", "넓음", "못 찾음")
RIGHT_MIN, CUT_MAX, MEAN_MS_MAX = {"practice": 27, "confirm": 20}, 2, 3000
TIMEOUT_MS = TIMEOUT_S * 1000


def load_items() -> dict[str, dict]:
    return pc_json(ITEMS, ITEMS_SHA256)


def pc_json(path: Path, sha256: str) -> dict:
    data = path.read_bytes()
    if pc._sha(data) != sha256:
        raise SystemExit(f"{path.name}의 해시가 적어 둔 값과 다름")
    return json.loads(data)


def _set(name: str) -> dict[str, dict]:
    items = load_items()
    return items["scene"] | items["practice"] if name == "practice" else items["confirm"]


# ── 준비: 화면의 함수로 사진을 만든다 ──
def _unzip_scenes(scenes: dict[str, dict]) -> None:
    path = pc.SOURCE / "찾기연습.zip"
    if pc._sha(path.read_bytes()) != SCENES_SHA256:
        raise SystemExit(f"{path.name}의 해시가 적어 둔 값과 다름")
    (OUT / "scene").mkdir(parents=True)
    with zipfile.ZipFile(path) as z:
        for name, item in scenes.items():
            data = z.read(f"{name}.jpg")
            if pc._sha(data) != item["sha256"]:
                raise SystemExit(f"{name}: 장면 그림의 해시가 목록과 다름")
            (OUT / "scene" / f"{name}.jpg").write_bytes(data)


def _sources() -> dict[str, Path]:
    items = load_items()
    practice = {i["id"]: i for i in photo_compare.load_items()}
    paths = {i: OUT / "scene" / f"{i}.jpg" for i in items["scene"]}
    for i in items["practice"]:
        paths[i] = photo_compare.photo_path("", practice[i])
        if pc._sha(paths[i].read_bytes()) != practice[i]["sha256"]:
            raise SystemExit(f"{i}: 연습용 사진의 해시가 목록과 다름")
    return paths | {f"{n:02d}": path for n, (path, _) in enumerate(pc._display_sources(), 1)}


def make(jobs: list[tuple[Path, str, list]]) -> tuple[list[bytes], str]:
    """public/js/photo.js의 함수를 chromium에서 그대로 불러 받은 JPEG와 브라우저의 판. jobs는 (사진, 함수 이름, 나머지 값)."""
    out = []
    with serve_public() as base, sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"{base}/js/photo.js")  # 화면 코드가 돌지 않는, 주소만 같은 쪽
        page.evaluate("document.body.innerHTML = '<input type=\"file\">'")
        for path, name, args in jobs:
            page.set_input_files("input", path)
            out.append(base64.b64decode(page.evaluate("""async ([name, args]) => {
                const photo = await import("/js/photo.js");
                const blob = await photo[name](document.querySelector("input").files[0], ...args);
                return btoa(Array.from(new Uint8Array(await blob.arrayBuffer()), (b) => String.fromCharCode(b)).join(""));
            }""", [name, args])))
        version = f"chromium {browser.version}"
        browser.close()
    return out, version


def prepare() -> None:
    if MADE.exists() or OUT.exists():
        raise SystemExit("이미 준비했으므로 덮지 않고 멈춤")
    _unzip_scenes(load_items()["scene"])
    crops = pc_json(pc.SOURCE / "photo_crop_boxes.json", CROPS_SHA256)["confirm"]
    paths = _sources()
    jobs = [(f"blur-{side}", i, (path, "blurPhoto", [side])) for side in SIDES for i, path in paths.items()]
    jobs += [("crop", i, (paths[i], "cropPhoto", [box])) for i, box in crops.items()]
    made, browser = make([job for *_, job in jobs])
    out = {"browser": browser, "photos": {i: {} for i in paths}, "crop": {}}
    for (folder, i, _), data in zip(jobs, made, strict=True):
        size = jpeg_size(data)
        if size is None or b"Exif\x00" in data or (max(size) > 1024 if folder == "crop" else max(size) != 768):
            raise SystemExit(f"{folder}/{i}: 만든 사진의 모양이 다름")
        (OUT / folder).mkdir(exist_ok=True)
        (OUT / folder / f"{i}.jpg").write_bytes(data)
        if folder == "crop":
            out["crop"][i] = {"sha256": pc._sha(data), "width": size[0], "height": size[1]}
        else:
            out["photos"][i][folder.removeprefix("blur-")] = pc._sha(data)
    MADE.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"흐린 사진 {len(paths)}장 × {len(SIDES)}, 자른 사진 {len(crops)}장, 가장 큰 흐린 파일 "
          f"{max(len(d) for (f, *_), d in zip(jobs, made) if f != 'crop')}바이트, {browser}, {MADE.name} SHA-256 {pc._sha(MADE.read_bytes())}")


# ── 부르기: 사진마다 한 번 ──
def _openai_client():
    return openai.OpenAI(api_key=os.environ.get("OPENAI_API_KEY") or "없음", timeout=TIMEOUT_S, max_retries=0)


def _gemini_client() -> httpx.Client:
    return httpx.Client()


def _ask_openai(jpeg: bytes, model: str, effort: str, client) -> dict:
    recorder = _Recorder(client)
    r = find_box(jpeg, api_key="", model=model, effort=effort, client=recorder)
    if r.reason == "api_error":
        status, code = getattr(recorder.error, "status_code", None), getattr(recorder.error, "code", None)
        if status in (401, 402, 403) or code == "insufficient_quota":
            raise SystemExit(f"{model}: HTTP {status}(인증 · 결제 오류라 멈춤)")
        return {"box": None, "reason": r.reason, "error": f"HTTP {status}" if status else type(recorder.error).__name__}
    price_in, price_out = MODELS[model]
    cost = (r.usage.get("input_tokens", 0) * price_in + r.usage.get("output_tokens", 0) * price_out) / 1_000_000
    return {"box": r.box, "reason": r.reason, "usage": r.usage, "cost_usd": cost, "model": recorder.model}


def _ask_gemini(jpeg: bytes, model: str, effort: str, client: httpx.Client) -> dict:
    body = {"systemInstruction": {"parts": [{"text": prompt_text("box")}]},
            "contents": [{"role": "user", "parts": [{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(jpeg).decode()}}]}],
            "generationConfig": {"thinkingConfig": {"thinkingLevel": effort}, "mediaResolution": "MEDIA_RESOLUTION_HIGH",
                                 "maxOutputTokens": MAX_OUTPUT_TOKENS,
                                 "responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": SCHEMA}}}}
    try:
        res = client.post(GEMINI_URL.format(model), headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, json=body, timeout=TIMEOUT_S)
    except httpx.TimeoutException:
        return {"box": None, "reason": "timeout"}
    except httpx.TransportError as e:
        return {"box": None, "reason": "api_error", "error": type(e).__name__}
    if res.status_code == 429 and "PerDay" in res.text:
        raise SystemExit(f"{model}: {DAY_LIMIT}")
    if not res.is_success and (400 <= res.status_code < 429):
        raise SystemExit(f"{model}: HTTP {res.status_code}(요청이나 인증이 잘못되어 멈춤)")
    if not res.is_success:
        return {"box": None, "reason": "api_error", "error": f"HTTP {res.status_code}"}
    data = res.json()
    parts = (((data.get("candidates") or [{}])[0]).get("content") or {}).get("parts") or []
    usage = data.get("usageMetadata") or {}
    r = parse_box("".join(p.get("text", "") for p in parts if not p.get("thought")),
                  {"input_tokens": usage.get("promptTokenCount"), "output_tokens": usage.get("candidatesTokenCount")})
    return {"box": r.box, "reason": r.reason, "usage": r.usage, "cost_usd": 0, "model": data.get("modelVersion")}


def _path(set_: str, tool: str) -> Path:
    return OUT / f"{set_}-{tool}.jsonl"


def _spent(set_: str, model: str) -> float:
    return sum(r.get("cost_usd", 0) for tool, (m, *_) in TOOLS.items() if m == model for r in pc.read_rows(_path(set_, tool)))


def _committed_report() -> str:
    return pc._git("show", f"HEAD:{pc.REPORT.relative_to(pc.ROOT).as_posix()}")


def _limit(mark: str) -> float:
    """커밋된 리포트에 규칙과 장부 줄이 있을 때 그 줄의 예상 값."""
    report = _committed_report()
    line = next((ln for ln in report.splitlines() if ln.startswith(mark)), None)
    if RULE not in report or line is None:
        raise SystemExit(f"규칙이나 장부 {mark} 줄이 커밋된 {pc.REPORT.name}에 없어 부르지 않음")
    limit = float(line.split("|")[3])
    if not check_budget([], limit, cap_usd=CAP_USD):
        raise SystemExit("장부 상한을 넘어 부르지 않음")
    return limit


def _check_first(rows: list[dict], model: str) -> None:
    if rows and rows[0].get("cost_usd", 0) > FIRST_USD.get(model, 0):
        raise SystemExit(f"첫 사진 {rows[0]['cost_usd']:.7f}달러가 {FIRST_USD.get(model, 0)}달러를 넘어 멈춤")


def read(set_: str, tool: str) -> None:
    print(f"커밋 {pc._check_committed()}")
    model, effort, side = TOOLS[tool]
    limit = float("inf") if model in GEMINI else _limit(LEDGER[set_, model])
    made, ids, path = json.loads(MADE.read_text(encoding="utf-8"))["photos"], list(_set(set_)), _path(set_, tool)
    photos = {i: (OUT / f"blur-{side}" / f"{i}.jpg").read_bytes() for i in ids}
    if bad := [i for i in ids if pc._sha(photos[i]) != made[i][str(side)]]:
        raise SystemExit(f"흐린 사진의 해시가 목록과 다름: {', '.join(bad)}")
    done = {r["id"] for r in pc.read_rows(path)}
    if done >= set(ids):
        raise SystemExit(f"{tool}: 이미 다 불렀으므로 다시 부르지 않음")
    _check_first(pc.read_rows(path), model)
    load_env()
    client, ask = (_gemini_client(), _ask_gemini) if model in GEMINI else (_openai_client(), _ask_openai)
    try:
        for i in [i for i in ids if i not in done]:
            start = time.perf_counter()
            row = ask(photos[i], model, effort, client)
            ms = round((time.perf_counter() - start) * 1000)
            with path.open("a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps({"id": i} | row | {"ms": ms}, ensure_ascii=False) + "\n")
            _check_first(pc.read_rows(path), model)
            if model not in GEMINI and _spent(set_, model) > limit:
                raise SystemExit(f"지금까지 {_spent(set_, model):.7f}달러가 장부의 예상 {limit:.4f}달러를 넘어 멈춤")
            if model in GEMINI:
                time.sleep(max(0, GEMINI_GAP_SECONDS - ms / 1000))
    finally:
        client.close()
    rows = pc.read_rows(path)
    print(f"{set_}-{tool}: {len(rows)}장, 오류 {sum(r['reason'] == 'api_error' for r in rows)}, 비용 {sum(r.get('cost_usd', 0) for r in rows):.7f}달러, "
          f"모델 {sorted({str(r['model']) for r in rows if 'model' in r})}, SHA-256 {pc._sha(path.read_bytes())}")


# ── 세기 ──
def grow(boxes: list) -> list[list[float]]:
    """화면이 쓰는 growBox(public/js/photo.js)를 node에서 그대로 부른다."""
    code = 'import { growBox } from "./public/js/photo.js"; let s = ""; for await (const c of process.stdin) s += c; console.log(JSON.stringify(JSON.parse(s).map(growBox)));'
    done = subprocess.run(["node", "--input-type=module", "-e", code], cwd=Path(__file__).parents[1], input=json.dumps(boxes),
                          capture_output=True, encoding="utf-8", check=True)
    return json.loads(done.stdout)


def judge(item: dict, box: list | None) -> str:
    """box는 넓힌 뒤의 네모."""
    if box is None:
        return "못 찾음"
    left, top, right, bottom = item["lit"]
    x, y = (right - left) * 0.05 + 1e-9, (bottom - top) * 0.05 + 1e-9  # 1e-9: 소수 오차로 꼭 5%가 넘은 것이 되지 않게
    if box[0] > left + x or box[1] > top + y or box[2] < right - x or box[3] < bottom - y:
        return "잘림"
    area = lambda b: (b[2] - b[0]) * (b[3] - b[1])
    return "넓음" if "panel" in item and area(box) > 3 * area(item["panel"]) + 1e-9 else "맞음"


def _boxes(rows: dict[str, dict]) -> dict[str, list | None]:
    """5초를 넘겨 온 답은 화면이 버리므로 못 찾음."""
    ok = {i: r["box"] for i, r in rows.items() if r["box"] and r["ms"] <= TIMEOUT_MS}
    return dict.fromkeys(rows) | dict(zip(ok, grow(list(ok.values()))))


def tally(items: dict[str, dict], rows: dict[str, dict]) -> dict:
    boxes = _boxes(rows)
    verdicts = {i: judge(item, boxes[i]) for i, item in items.items()}
    timed = [min(r["ms"], TIMEOUT_MS) for r in rows.values() if r["reason"] != "api_error"]
    return {name: [i for i in items if verdicts[i] == name] for name in RESULTS} | {
        "ms": sum(timed) / len(timed) if timed else float("inf"), "usd": sum(r.get("cost_usd", 0) for r in rows.values()) / len(rows),
        "errors": len(rows) - len(timed), "timeouts": sum(r["reason"] == "timeout" or r["ms"] > TIMEOUT_MS for r in rows.values()),
        "verdicts": verdicts, "boxes": boxes}


def passes(set_: str, t: dict) -> bool:
    return len(t["맞음"]) >= RIGHT_MIN[set_] and len(t["잘림"]) <= CUT_MAX and t["ms"] <= MEAN_MS_MAX


def choose(tallies: dict[str, dict]) -> str | None:
    """규칙 A: 넘은 luna 가운데 흐린 쪽 먼저, 잘림이 적은 것, 맞음이 많은 것, 싼 것."""
    ok = [tool for tool, t in tallies.items() if tool.startswith("luna") and passes("practice", t)]
    return min(ok, key=lambda tool: (TOOLS[tool][2], len(tallies[tool]["잘림"]), -len(tallies[tool]["맞음"]), tallies[tool]["usd"]), default=None)


def _finished(set_: str) -> dict[str, dict]:
    """다 부른 도구의 센 것. 결과 파일의 해시가 커밋된 리포트에 있어야 한다."""
    items, report, out = _set(set_), _committed_report(), {}
    for tool in TOOLS:
        rows = {r["id"]: r for r in pc.read_rows(_path(set_, tool))}
        if set(rows) != set(items):
            continue
        if (sha256 := pc._sha(_path(set_, tool).read_bytes())) not in report:
            raise SystemExit(f"{set_}-{tool}: SHA-256 {sha256}이 커밋된 {pc.REPORT.name}에 없어 멈춤")
        out[tool] = tally(items, rows)
    return out


def score(set_: str) -> None:
    print(f"커밋 {pc._check_committed()}")
    tallies = _finished(set_)
    parts = [("s", "장면 16장"), ("p", "practice 16장")] if set_ == "practice" else []
    head = ["도구", " · ".join(RESULTS), *(name for _, name in parts), "잘린 사진", "평균 시간", "한 장의 값(달러)", "시간 초과 · 오류", "규칙"]
    print("| " + " | ".join(head) + " |\n" + "|---" * len(head) + "|")
    for tool, t in tallies.items():
        counts = [" · ".join(str(sum(i.startswith(mark) for i in t[r])) for r in RESULTS) for mark in ("", *(m for m, _ in parts))]
        print(f"| `{tool}` | {' | '.join(counts)} | {', '.join(t['잘림']) or '없음'} | {t['ms']:,.0f}ms | {t['usd']:.7f} | {t['timeouts']} · {t['errors']} "
              f"| {'넘음' if passes(set_, t) else '못 넘음'} |")
    for tool, t in tallies.items():
        print(f"- `{tool}` 못 찾음: {', '.join(t['못 찾음']) or '없음'} / 넓음: {', '.join(t['넓음']) or '없음'}")
    if set_ == "practice":
        print(f"고른 것: {choose(tallies) or '없음(규칙 D로 간다)'}")


def _sheet(cells: list[tuple[Path, str, list | None, str]], path: Path, columns: int = 8, size: int = 230) -> None:
    rows = -(-len(cells) // columns)
    sheet = Image.new("RGB", (columns * size, rows * (size + 18)), "white")
    draw = ImageDraw.Draw(sheet)
    for n, (photo, text, box, color) in enumerate(cells):
        image = Image.open(photo).convert("RGB")
        image.thumbnail((size - 6, size - 6))
        x, y = n % columns * size, n // columns * (size + 18)
        sheet.paste(image, (x, y + 18))
        draw.text((x + 2, y + 3), text, fill=color)
        if box:
            w, h = image.size
            draw.rectangle((x + box[0] * w, y + 18 + box[1] * h, x + box[2] * w, y + 18 + box[3] * h), outline=color, width=2)
    sheet.save(path, quality=90)
    print(f"{path} SHA-256 {pc._sha(path.read_bytes())}")


def sheet() -> None:
    """네모를 그린 흐린 사진을 도구마다 한 장으로. 자른 사진도 한 장으로. 저장소에 넣지 않는다."""
    crops = json.loads(MADE.read_text(encoding="utf-8"))["crop"]
    _sheet([(OUT / "crop" / f"{i}.jpg", i, None, "black") for i in crops], OUT / "sheet-crop.jpg", columns=6, size=300)
    colors = dict(zip(RESULTS, ("lime", "red", "orange", "red")))
    english = dict(zip(RESULTS, ("ok", "cut", "wide", "none")))  # 기본 글꼴에 한글이 없다
    for set_ in ("practice", "confirm"):
        for tool, t in _finished(set_).items():
            _sheet([(OUT / f"blur-{TOOLS[tool][2]}" / f"{i}.jpg", f"{i} {english[v]}", t["boxes"][i], colors[v].replace("lime", "green"))
                    for i, v in t["verdicts"].items()], OUT / f"sheet-{set_}-{tool}.jpg")


# ── 규칙 C: 네모 안만 읽기 ──
def read_crop() -> None:
    print(f"커밋 {pc._check_committed()}")
    limit, crops = _limit(CROP_LEDGER), json.loads(MADE.read_text(encoding="utf-8"))["crop"]
    paths, path = {int(i): OUT / "crop" / f"{i}.jpg" for i in crops}, OUT / "crop.jsonl"
    if bad := [i for i, c in crops.items() if pc._sha(paths[int(i)].read_bytes()) != c["sha256"]]:
        raise SystemExit(f"자른 사진의 해시가 목록과 다름: {', '.join(bad)}")
    if set(paths) <= set(final_rows(pc.read_rows(path))):
        raise SystemExit("이미 다 읽었으므로 다시 읽지 않음")
    pc.read_photos("display", paths, path, limit, FIRST_USD[TERRA])


def score_crop() -> None:
    print(f"커밋 {pc._check_committed()}")
    path = OUT / "crop.jsonl"
    items, rows = {no: r | {"set": "display"} for no, r in pc._answers().items()}, final_rows(pc.read_rows(path))
    if (sha256 := pc._sha(path.read_bytes())) not in _committed_report() or set(rows) != set(items):
        raise SystemExit(f"다 읽지 않았거나 SHA-256 {sha256}이 커밋된 {pc.REPORT.name}에 없어 멈춤")
    got = {no: judge_read(item, *picked(item, rows[no]))["result"] for no, item in items.items()}
    timed = [min(r.get("ms", pc.TIMEOUT_MS), pc.TIMEOUT_MS) for r in rows.values() if "failed" not in r]
    limits = json.loads(pc.CRITERIA.read_text(encoding="utf-8"))
    for name in READ_RESULTS:
        print(f"{name} {list(got.values()).count(name)}: {', '.join(str(no) for no in sorted(got) if got[no] == name) or '없음'}")
    mean, right, wrong = sum(timed) / len(timed), *(list(got.values()).count(r) for r in READ_RESULTS[:2])
    print(f"평균 {mean:,.2f}ms, 시간 초과 {sum(bool(r.get('timeout')) for r in rows.values())}, 오류 {len(rows) - len(timed)}, "
          f"한 장 {sum(r.get('cost_usd', 0) for r in rows.values()) / len(rows):.7f}달러")
    ok = right >= limits["display_right_min"] and wrong <= limits["display_wrong_max"] and mean <= limits["display_mean_seconds_max"] * 1000
    print(f"규칙 C: {'넘음' if ok else '못 넘음'}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m measure.photo_box")
    sub = p.add_subparsers(dest="command", required=True)
    alone = {"prepare": prepare, "sheet": sheet, "read-crop": read_crop, "score-crop": score_crop}
    for name in alone:
        sub.add_parser(name)
    for name in ("read", "score"):
        sub.add_parser(name).add_argument("--set", choices=("practice", "confirm"), required=True)
    sub.choices["read"].add_argument("--tool", choices=tuple(TOOLS), required=True)
    a = p.parse_args(argv)
    if a.command == "read":
        read(a.set, a.tool)
    elif a.command == "score":
        score(a.set)
    else:
        alone[a.command]()


if __name__ == "__main__":
    main()
