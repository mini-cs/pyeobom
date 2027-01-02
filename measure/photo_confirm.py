"""확인용 사진(표시창 24장 · 라벨 10장)을 준비하고, 한 번만 읽히고, 미리 정한 기준과 견준다(사진으로 묻기 2 · 3단계 계획 Task 6).

사진과 읽은 글은 measure/out/photo_read/confirm/(git 밖)에만 둔다. 화면에는 숫자, 코드 글자, 사진 번호만 낸다.
세는 법은 docs/평가/photo.md의 "사진 비교 전에 정한 것"과 "확인용을 재기 전에 정한 것", 기준 숫자는 measure/photo_criteria.json이다.
CLI: python -m measure.photo_confirm prepare --kind display|label
     | read --kind display|label --estimate-usd <이번에 쓸 예상> | cases | score --kind display|label | score --verdicts <판정 파일>
read가 낸 SHA-256을 photo.md에 적고 커밋해야 cases와 score가 돈다. 답하기와 판정지는 measure/stage2.py를 쓴다. 못 찾은 답은 판정 파일에 오답으로 적는다((308)).
"""
import argparse
import base64
import csv
import hashlib
import json
import os
import re
import subprocess
from collections import Counter
from pathlib import Path

from playwright.sync_api import sync_playwright

from app.catalog.registry import load_models
from app.core.brand_guard import _CODES, brand_key
from app.photo.jpeg import jpeg_size
from app.photo.match import match_code, match_model, model_key
from ingest.__main__ import load_env
from ingest.load import ROOT, load_documents
from ingest.page_reader import CAP_USD
from measure import photo_api
from measure.a11y import PUBLIC, serve_public
from measure.budget import check_budget
from measure.emb_rollout import read_verdicts
from measure.page_api import PageApiError
from measure.photo_api import TIMEOUT_SECONDS
from measure.photo_compare import PHOTO_LIMITS, RESULTS, SMALL_TOOL, _client, final_rows, judge, picked

SOURCE = ROOT.parent / "reask-v41-files" / "photo-v42"  # 받은 폴더. 읽기만 한다
CONFIRM_SHA256 = "d3f6dee8d973706b308480d165924b836ea9cb2f9c60d8381439912eedb5a566"
LIST_SHA256 = "1ce700f1bde052de951b4b07df2dc86ab663e9a4106cdb1f3246539ee689ed80"
OUT = ROOT / "measure" / "out" / "photo_read" / "confirm"
ITEMS = ROOT / "measure" / "photo_confirm_items.json"
CRITERIA = ROOT / "measure" / "photo_criteria.json"
CASES = ROOT / "evaluation" / "photo_ask_v42.csv"
REPORT = ROOT / "docs" / "평가" / "photo.md"
RULES = ("app", "data", "ingest", "measure")  # 부르고 맞추고 세는 코드와 자료, 기준과 목록
LEDGER = "| 20 |"  # 표시창과 라벨이 함께 쓰는 줄
COUNTS = {"display": 24, "label": 10}
MAX_SIDE = 1024
CASE_COLUMNS = ["id", "model_id", "question", "expected_ref", "type", "expected_found", "note"]
MODELS = {"ww90t": ("washer-samsung-ww90t",), "삼성": ("washer-samsung-wd90h25",), "LG": ("washer-lg-fx25", "washer-lg-fx21wnc")}
GROUP_COUNTS = {"ww90t": 8, "삼성": 3, "LG": 9}  # 코드가 뜨는 사진
TIMEOUT_MS = TIMEOUT_SECONDS * 1000
WORSE = {"정답(경계)": "오답"}
BETTER = {"오답(경계)": "정답", "환각(경계)": "정답"}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pinned(name: str, sha256: str) -> list[dict]:
    data = (SOURCE / name).read_bytes()
    if _sha(data) != sha256:
        raise SystemExit(f"{name}의 해시가 적어 둔 값과 다름")
    return json.loads(data)


def _answers() -> dict[int, dict]:
    """표시창의 정답. 문장의 정답 글이 들어 있어 화면이나 저장소 파일에 내지 않는다."""
    return {r["no"]: r for r in _pinned("confirm.json", CONFIRM_SHA256)}


# ── 준비 ──
def _display_sources() -> list[tuple[Path, dict]]:
    folder = SOURCE / "표시창사진"  # 목록에는 쓰지 않은 여분 사진도 같은 번호로 있어, 이 폴더의 파일만 본다
    listed = {r["n"]: r["sha256"] for r in _pinned("표시창사진-목록.json", LIST_SHA256) if r["file"] == f"{folder.name}/{r['n']:02d}.jpg"}
    numbers = range(1, COUNTS["display"] + 1)
    if {p.name for p in folder.iterdir()} != {f"{n:02d}.jpg" for n in numbers} or set(listed) != set(numbers) or set(_answers()) != set(numbers):
        raise SystemExit(f"표시창 사진 · 목록 · 정답이 01 ~ {COUNTS['display']}번으로 맞지 않음")
    out = [(folder / f"{n:02d}.jpg", {}) for n in numbers]
    if bad := [p.name for n, (p, _) in enumerate(out, 1) if _sha(p.read_bytes()) != listed[n]]:
        raise SystemExit(f"목록의 해시와 다른 사진: {', '.join(bad)}")
    return out


def _label_sources() -> list[tuple[Path, dict]]:
    paths = sorted((SOURCE / "라벨사진").iterdir(), key=lambda p: p.name)
    names = [re.fullmatch(r"(.+)-\d+\.jpg", p.name) for p in paths]
    if len(paths) != COUNTS["label"] or not all(m and model_key(m[1]) for m in names):
        raise SystemExit(f"라벨 사진이 \"모델명-번호.jpg\" {COUNTS['label']}장이 아님(지금 {len(paths)}장)")
    return [(p, {"model": m[1]}) for p, m in zip(paths, names)]


def shrink(paths: list[Path], max_side: int = MAX_SIDE) -> tuple[list[bytes], str]:
    """화면의 shrinkPhoto(public/js/photo.js)를 chromium에서 그대로 불러 받은 JPEG와 브라우저의 판. max_side가 다르면 긴 변의 상수만 바꿔 준다."""
    out = []
    code, line = (PUBLIC / "js" / "photo.js").read_text(encoding="utf-8"), f"const MAX_SIDE = {MAX_SIDE};"
    if code.count(line) != 1:
        raise SystemExit(f"photo.js에서 바꿀 줄({line})이 한 곳이 아니어서 멈춤")
    with serve_public() as base, sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        if max_side != MAX_SIDE:
            changed = code.replace(line, f"const MAX_SIDE = {max_side};")
            page.route("**/js/photo.js", lambda route: route.fulfill(body=changed, content_type="text/javascript; charset=utf-8"))
        page.goto(f"{base}/js/photo.js")  # 화면 코드가 돌지 않는, 주소만 같은 쪽
        page.evaluate("document.body.innerHTML = '<input type=\"file\">'")
        for path in paths:
            page.set_input_files("input", path)
            out.append(base64.b64decode(page.evaluate("""async () => {
                const { shrinkPhoto } = await import("/js/photo.js");
                const blob = await shrinkPhoto(document.querySelector("input").files[0]);
                return btoa(Array.from(new Uint8Array(await blob.arrayBuffer()), (b) => String.fromCharCode(b)).join(""));
            }""")))
        version = f"chromium {browser.version}"
        browser.close()
    return out, version


def prepare(kind: str) -> None:
    items = json.loads(ITEMS.read_text(encoding="utf-8")) if ITEMS.exists() else {}
    folder = OUT / kind
    if kind in items or folder.exists():
        raise SystemExit(f"{kind}: 이미 준비했으므로 덮지 않고 멈춤")
    sources = _display_sources() if kind == "display" else _label_sources()
    if bad := [p.name for p, _ in sources if jpeg_size(p.read_bytes()) is None]:
        raise SystemExit(f"JPEG가 아닌 사진: {', '.join(bad)}")
    photos, browser = shrink([p for p, _ in sources])
    sizes = [jpeg_size(data) for data in photos]
    if bad := [n for n, (data, size) in enumerate(zip(photos, sizes), 1) if size is None or max(size) > MAX_SIDE or b"Exif\x00" in data]:
        raise SystemExit(f"줄인 사진이 긴 변 {MAX_SIDE} 이하의 사진 정보 없는 JPEG가 아님: {bad}")
    folder.mkdir(parents=True)
    rows = []
    for no, ((path, extra), data, (width, height)) in enumerate(zip(sources, photos, sizes), 1):
        (folder / f"{no:02d}.jpg").write_bytes(data)
        rows.append({"no": no} | extra | {"source_sha256": _sha(path.read_bytes()), "sha256": _sha(data), "width": width, "height": height})
    items[kind] = {"browser": browser, "photos": rows}
    ITEMS.write_text(json.dumps(items, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{kind}: {len(rows)}장, 크기 {dict(Counter(f'{w}x{h}' for w, h in sizes))}, {browser}, {ITEMS.name} SHA-256 {_sha(ITEMS.read_bytes())}")


# ── 읽기: 한 번만 ──
def _git(*args: str) -> str:
    return subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, capture_output=True, encoding="utf-8", check=True).stdout


def _check_committed() -> str:
    """기준 · 목록과 맞추고 세는 코드 · 자료에 커밋하지 않은 것이 있으면 멈춘다. 쓰는 커밋을 돌려준다."""
    if changed := _git("status", "--porcelain", "--", *RULES).splitlines():
        raise SystemExit(f"커밋돼 있지 않거나 커밋한 것과 달라 멈춤: {', '.join(changed)}")
    return _git("rev-parse", "--short", "HEAD").strip()


def _photos(kind: str) -> list[dict]:
    """커밋된 기준과 목록으로만 읽고 센다."""
    print(f"커밋 {_check_committed()}")
    items = json.loads(ITEMS.read_text(encoding="utf-8")) if ITEMS.exists() else {}
    if kind not in items:
        raise SystemExit(f"{kind}: 아직 준비하지 않음(prepare)")
    return items[kind]["photos"]


def read_rows(path: Path) -> list[dict]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def _rows(kind: str) -> list[dict]:
    return read_rows(OUT / f"{kind}.jsonl")


def _spent(kind: str) -> float:
    return sum(r.get("cost_usd", 0) for r in _rows(kind))


def _check_ledger(estimate_usd: float | None) -> None:
    """장부 20번의 예상은 표시창과 라벨을 더한 것이라 이미 쓴 값도 함께 견준다."""
    line = next((ln for ln in REPORT.read_text(encoding="utf-8").splitlines() if ln.startswith(LEDGER)), None)
    limit = float(line.split("|")[3]) if line else 0
    total = sum(map(_spent, COUNTS)) + (estimate_usd or 0)
    if not (estimate_usd and estimate_usd > 0 and total <= limit and check_budget([], total, cap_usd=CAP_USD)):
        raise SystemExit(f"장부 20번 줄이 없거나, --estimate-usd가 없거나, 이미 쓴 값과 더해 예상 {limit:.4f}달러를 넘어 부르지 않음")


def read(kind: str, estimate_usd: float | None) -> None:
    photos = _photos(kind)
    paths = {p["no"]: OUT / kind / f"{p['no']:02d}.jpg" for p in photos}
    if bad := [p["no"] for p in photos if not paths[p["no"]].exists() or _sha(paths[p["no"]].read_bytes()) != p["sha256"]]:
        raise SystemExit(f"줄인 사진의 해시가 목록과 다름: {bad}")
    if set(paths) <= set(final_rows(_rows(kind))):
        raise SystemExit(f"{kind}: 이미 다 읽었으므로 다시 읽지 않음")
    _check_ledger(estimate_usd)
    read_photos(kind, paths, OUT / f"{kind}.jsonl")


def read_photos(kind: str, paths: dict, path: Path, total_usd: float = float("inf"), first_usd: float = PHOTO_LIMITS[SMALL_TOOL]) -> None:
    """사진 {번호: 자리}를 한 장에 한 번 읽어 path에 한 줄씩 덧붙인다. 첫 사진의 값이나 모두의 값(total_usd)이 넘으면 멈춘다."""
    load_env()
    client, limit = _client(SMALL_TOOL), first_usd
    try:
        for fails in (0, 1):  # 두 번째는 앞에서 실패한 사진만(비교 때와 같음)
            done, failed = final_rows(read_rows(path)), Counter(r["id"] for r in read_rows(path) if "failed" in r)
            for no in [n for n in paths if n not in done and failed[n] == fails]:
                try:
                    row = photo_api.read(SMALL_TOOL, kind, paths[no].read_bytes(), env=os.environ, client=client)
                except PageApiError as e:
                    print(f"{no}번: {e}")
                    row = {"failed": e.kind}
                first = not any("cost_usd" in r for r in read_rows(path))  # 오류 · 시간 초과에는 값이 없다
                with path.open("a", encoding="utf-8", newline="\n") as f:
                    f.write(json.dumps({"id": no} | row, ensure_ascii=False) + "\n")
                if first and row.get("cost_usd", 0) > limit:
                    raise SystemExit(f"첫 사진 {row['cost_usd']:.7f}달러가 {limit}달러를 넘어 멈춤")
                if (spent := sum(r.get("cost_usd", 0) for r in read_rows(path))) > total_usd:
                    raise SystemExit(f"지금까지 {spent:.7f}달러가 예상 {total_usd:.4f}달러를 넘어 멈춤")
    finally:
        client.close()
    rows = read_rows(path)
    models = sorted({str((r.get("detail") or {}).get("model")) for r in rows if "ms" in r})
    print(f"{kind}: 끝난 사진 {len(final_rows(rows))}장, 비용 {sum(r.get('cost_usd', 0) for r in rows):.7f}달러, 모델 {models}, 읽은 글 SHA-256 {_sha(path.read_bytes())}")


def _finished(kind: str) -> tuple[list[dict], dict[int, dict]]:
    photos, rows = _photos(kind), final_rows(_rows(kind))
    if left := [p["no"] for p in photos if p["no"] not in rows]:
        raise SystemExit(f"{kind}: 아직 읽지 않은 사진이 {len(left)}장 있어 멈춤")
    sha256 = _sha((OUT / f"{kind}.jsonl").read_bytes())
    if sha256 not in _git("show", f"HEAD:{REPORT.relative_to(ROOT).as_posix()}"):  # 지우고 다시 읽거나 고친 것이 드러나게
        raise SystemExit(f"읽은 글의 SHA-256 {sha256}이 커밋된 {REPORT.name}에 없어 멈춤")
    print(f"읽은 글 SHA-256 {sha256}")
    return photos, rows


# ── 끝까지 물을 질문 ──
def question(text: str) -> str:
    """public/js/photo.js의 displayQuestion(코드)과 같은 문장."""
    return f"표시창에 {text} 표시가 떠요"


def _refs(text: str, brand: str, model_id: str) -> str:
    """에러 코드 목록에서 그 글자의 자리 가운데 그 모델에 이어진 문서만."""
    docs, out = {d["id"]: d for d in load_documents()}, []
    for place in _CODES[brand_key(brand)].get(text, []):
        doc, _, page = place.partition(":")
        if model_id in docs[doc]["model_ids"]:
            out.append(f"manual:{page}" if page else f"guide:{doc}")
    return "|".join(out)


def cases() -> None:
    if CASES.exists():
        raise SystemExit(f"{CASES.name}이 이미 있어 덮지 않고 멈춤")
    _, rows = _finished("display")
    codes = sorted((r for r in _answers().values() if r["kind"] == "code"), key=lambda r: r["id"])
    if (counts := Counter(r["group"] for r in codes)) != GROUP_COUNTS:
        raise SystemExit(f"코드 사진의 수가 다름: {dict(counts)}")
    seen, out = Counter(), []
    for item in codes:
        kind, texts = picked(item, rows[item["no"]])
        right = judge(item | {"set": "display"}, kind, texts)["result"] == RESULTS[0]
        text = match_code(texts[0], item["brand"])[0] if right else item["answers"][0]  # 틀렸으면 [고치기]로 바로잡은 것으로 본다((295))
        models = MODELS[item["group"]]
        model_id = models[seen[item["group"]] % len(models)]
        seen[item["group"]] += 1
        if not (refs := _refs(text, item["brand"], model_id)):
            raise SystemExit(f"{item['id']}: {text}의 자리가 {model_id}에 이어진 문서에 없음")
        out.append(dict(zip(CASE_COLUMNS, (item["id"], model_id, question(text), refs, "photo", "true", ""))))
    with CASES.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CASE_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)
    print(f"{CASES.name}: 질문 {len(out)}개, SHA-256 {_sha(CASES.read_bytes())}")


# ── 세기 ──
def _line(name: str, value: float, limit: float, at_least: bool = False) -> str:
    passed = value >= limit if at_least else value <= limit
    return f"- {name} {value}({limit} {'이상' if at_least else '이하'}): {'넘음' if passed else '못 넘음'}"


def _counts(results: list[str]) -> str:
    return " · ".join(f"{r} {results.count(r)}" for r in RESULTS)


def score(kind: str) -> None:
    photos, rows = _finished(kind)
    limits = json.loads(CRITERIA.read_text(encoding="utf-8"))
    if kind == "display":
        items = {no: r | {"set": kind} for no, r in _answers().items()}
    else:  # 제조번호는 여기서 세지 않는다. 빈칸을 뺀 글에 빈칸은 없으므로 judge의 serial은 언제나 거짓이다
        items = {p["no"]: {"set": kind, "answers": [p["model"]], "model_id": match_model([p["model"]], load_models())[1], "serial": " "} for p in photos}
    read_ = {no: picked(item, rows[no]) for no, item in items.items()}
    verdicts = {no: judge(item, *read_[no]) for no, item in items.items()}
    result = {no: v["result"] for no, v in verdicts.items()}

    def shown(no: int) -> str:  # 문장과 라벨은 번호만. 라벨에서 읽은 글에는 제조번호가 섞일 수 있다
        got, texts = read_[no]
        if kind == "label":
            return str(no)
        return f"{no}(문장)" if "sentence" in (items[no]["kind"], got) else f"{no} {match_code(texts[0], items[no]['brand'])[0]}"
    print(f"전체 {len(items)}장: {_counts(list(result.values()))}")
    if kind == "display":
        ww90t = {no for no, item in items.items() if item["group"] == "ww90t"}
        print(f"WW90T {len(ww90t)}장: {_counts([r for no, r in result.items() if no in ww90t])}")
        print(f"나머지 {len(items) - len(ww90t)}장: {_counts([r for no, r in result.items() if no not in ww90t])}")
    print(f"틀린 사진: {', '.join(shown(no) for no in sorted(items) if result[no] == RESULTS[1]) or '없음'}")
    print(f"못 읽은 사진: {', '.join(str(no) for no in sorted(items) if result[no] == RESULTS[2]) or '없음'}")
    right, wrong = (list(result.values()).count(r) for r in RESULTS[:2])
    print("기준")
    print(_line("맞게 읽음", right, limits[f"{kind}_right_min"], at_least=True))
    if kind == "label":
        print(_line("잘못 이어짐", sum(v["wrong_link"] for v in verdicts.values()), limits["wrong_link_max"]))
        return print("- 제조번호: 여기서 세지 않음(채팅 Claude가 읽은 글 파일에서 봄)")
    print(_line("틀리게 읽음", wrong, limits["display_wrong_max"]))
    timed = [min(r.get("ms", TIMEOUT_MS), TIMEOUT_MS) for r in rows.values() if "failed" not in r]  # 시간 초과 줄에는 ms가 없다
    late = sum(bool(r.get("timeout")) or r.get("ms", 0) > TIMEOUT_MS for r in rows.values())
    mean = sum(timed) / len(timed) if timed else float("inf")
    limit = limits["display_mean_seconds_max"] * 1000
    print(f"- 읽는 시간의 평균 {mean:,.2f}ms({limit:,.0f}ms 이하): {'넘음' if mean <= limit else '못 넘음'}"
          f" [시간 초과 {late}장(15,000ms로 넣음), 오류로 평균에서 뺀 사진 {len(rows) - len(timed)}장]")


def score_answers(path: Path) -> None:
    print(f"커밋 {_check_committed()}")
    limits = json.loads(CRITERIA.read_text(encoding="utf-8"))
    verdicts = list(read_verdicts(path).values())
    if len(verdicts) != sum(GROUP_COUNTS.values()):
        raise SystemExit(f"판정이 {sum(GROUP_COUNTS.values())}개가 아님(지금 {len(verdicts)}개)")

    def count(flip: dict) -> dict:
        kinds = Counter(flip.get(v, v).removesuffix("(경계)") for v in verdicts)
        return {k: kinds[k] for k in ("정답", "오답", "환각")}

    def text(flip: dict) -> str:
        return " · ".join(f"{k} {n}" for k, n in count(flip).items())
    print(f"끝까지 물어본 답 {len(verdicts)}개: {text({})}, 판정 파일 SHA-256 {_sha(path.read_bytes())}")
    print(f"경계 {sum(v.endswith('(경계)') for v in verdicts)}개. 나쁘게 뒤집으면 {text(WORSE)}, 좋게 뒤집으면 {text(BETTER)}")
    print("기준(적은 판정으로)")
    print(_line("오답", count({})["오답"], limits["answer_wrong_max"]))
    print(_line("지어낸 답", count({})["환각"], limits["hallucination_max"]))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m measure.photo_confirm")
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("prepare", "read"):
        sub.add_parser(name).add_argument("--kind", choices=tuple(COUNTS), required=True)
    sub.choices["read"].add_argument("--estimate-usd", type=float)
    sub.add_parser("cases")
    what = sub.add_parser("score").add_mutually_exclusive_group(required=True)
    what.add_argument("--kind", choices=tuple(COUNTS))
    what.add_argument("--verdicts", type=Path)
    a = p.parse_args(argv)
    if a.command == "prepare":
        prepare(a.kind)
    elif a.command == "read":
        read(a.kind, a.estimate_usd)
    elif a.command == "cases":
        cases()
    elif a.kind:
        score(a.kind)
    else:
        score_answers(a.verdicts)


if __name__ == "__main__":
    main()
