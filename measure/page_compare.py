"""쪽 읽기 도구 비교(사진으로 묻기 1단계, 설계 6-1): 같은 그림 12쪽을 도구 넷에 주고 정답 글과 견준다.

정답 글과 도구의 출력은 설명서 본문이라 measure/out/photo/(git 밖)에만 둔다. 저장소에는 해시와 숫자만 남긴다.
CLI: python -m measure.page_compare render | run <도구> [--estimate-usd <예상>] | score
luna 도구는 AI를 부른다: 리포트의 장부에 줄을 적고 check_budget을 통과한 뒤, 도구마다 한 번만 실행한다.
"""
import argparse
import hashlib
import itertools
import json
import re
import subprocess
import unicodedata
from collections import Counter
from pathlib import Path

from ingest.load import ROOT, load_documents
from ingest.page_reader import checked_client, read_to_files, render_page
from ingest.plaintext import markdown_to_plain

PAGES = [("manual-samsung-ww90t", p) for p in (5, 12, 14, 23, 33, 35, 42, 46, 47, 49, 51)] + [("manual-samsung-wd90h25", 79)]
TOOLS = ("luna-none", "luna-low", "kordoc", "tesseract")
WW90T_PDF = "data/manuals/WW90T3000KW_WW90T3100KW_2026-04-09.pdf"  # 아직 documents.json에 없다
OUT = ROOT / "measure" / "out" / "photo"
ANSWERS = ROOT / "measure" / "page_answers.json"  # {"<문서 id>": {"<쪽>": "<정답 글 파일의 sha256>"}}
REPORT = ROOT / "docs" / "평가" / "photo.md"
HEADING = "## 도구 비교 결과"
EXTRA_MIN, EXTRA_RATIO = 4, 0.3

UNITS = "kg|g|mm|cm|m|mL|ml|L|kWh|kW|W|V|Hz|A|°C|dB|rpm|MPa|%|분|시간|초|년|개월|주|일|회|번|개|배"
NUMBER = rf"\d+(?:[.,:/-]\d+)*(?:{UNITS})?"
TOKEN = re.compile(rf"\{{[^}}]*\}}|(?<![A-Za-z0-9])(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{{2,}}(?![A-Za-z0-9])"
                   rf"|{NUMBER}|(?<![A-Za-z0-9])[A-Z]{{2,4}}(?![A-Za-z0-9])")
CHOICE = re.compile(r"\{([^{}\n]*\|[^{}\n]*)\}")  # 정답 글에서 둘 다 맞는 표시: {5C|SC}
DROP = re.compile(r"[\s\ufeff·•∙‧◦●■▶►\-–—―|_*#'‘’\"“”]+")


# ── 글자 오류 ──
def normalize(text: str) -> str:
    return DROP.sub("", unicodedata.normalize("NFKC", text)).replace("∼", "~")


def _first(text: str) -> str:
    """{A|B}를 앞의 것으로. normalize가 |를 지우므로 그보다 먼저 부른다."""
    return CHOICE.sub(lambda m: m[1].split("|")[0], text)


def _variants(line: str) -> list[str]:
    parts = CHOICE.split(line)  # 홀수 번째가 {} 안의 글
    return ["".join(p) for p in itertools.product(*(s.split("|") if i % 2 else [s] for i, s in enumerate(parts)))]


def line_errors(line: str, text: str) -> int:
    """line을 text 안의 가장 비슷한 곳에 맞췄을 때 고쳐야 할 글자 수(Myers 비트 계산)."""
    if not line:
        return 0
    m = len(line)
    mask, top = (1 << m) - 1, 1 << (m - 1)
    peq = {}
    for i, c in enumerate(line):
        peq[c] = peq.get(c, 0) | (1 << i)
    pv, mv, score, best = mask, 0, m, m
    for c in text:
        eq = peq.get(c, 0)
        xv = eq | mv
        xh = (((eq & pv) + pv) ^ pv) | eq
        ph, mh = (mv | ~(xh | pv)) & mask, pv & xh
        score += bool(ph & top) - bool(mh & top)
        best = min(best, score)
        ph, mh = (ph << 1) & mask, (mh << 1) & mask
        pv, mv = (mh | ~(xv | ph)) & mask, ph & xv
    return best


def _char_errors(answer: str, output: str) -> tuple[int, int]:
    """(고칠 글자 수, 정답 글자 수)."""
    text = normalize(_first(output))
    errors = sum(min(line_errors(normalize(v), text) for v in _variants(line)) for line in answer.splitlines())
    return errors, sum(len(normalize(_first(line))) for line in answer.splitlines())


def char_error_rate(answer: str, output: str) -> float:
    errors, chars = _char_errors(answer, output)
    return errors / chars if chars else 0.0


# ── 숫자 · 코드 · 단위 ──
def _spaced(text: str) -> str:
    text = re.sub(r"(?<=\d)[x×](?=\d)", " ", unicodedata.normalize("NFKC", text))
    return re.sub(rf"(?<=\d)[^\S\n]+(?=(?:{UNITS}))", "", text)  # 줄을 넘어 잇지 않는다


def tokens(text: str) -> list[str]:
    return TOKEN.findall(_spaced(text))


def _hits(answer: str, output: str) -> list[tuple[str, bool]]:
    """정답의 값마다 (값, 출력에 있는지). 출력의 값 하나는 한 번만 쓴다."""
    text = _spaced(re.sub(r"[{}]", " ", _first(output)))
    # 대소문자를 가리지 않고 한 번 더 뽑아 많은 쪽을 쓴다(소문자로 읽은 표시창 글자도 값으로 세려고)
    left = Counter(t.casefold() for t in TOKEN.findall(text)) | Counter(
        t.casefold() for t in re.findall(TOKEN.pattern, text, re.I))
    found = []
    for token in sorted(tokens(answer), key=lambda t: t.startswith("{")):  # 하나로 정해진 값부터 맞춘다
        options = [o.strip().casefold() for o in token.strip("{}").split("|")]
        hit = next((o for o in options if left[o] > 0), None)
        if hit is not None:
            left[hit] -= 1
        found.append((token, hit is not None))
    return found


def token_hits(answer: str, output: str) -> tuple[int, int]:
    found = _hits(answer, output)
    return sum(ok for _, ok in found), len(found)


# ── 원문에 없는 글 ──
def extra_lines(answer: str, output: str) -> list[str]:
    text = normalize(_first(answer))
    lines = [(line.strip(), normalize(_first(line))) for line in output.splitlines()]
    return [line for line, n in lines if len(n) >= EXTRA_MIN and line_errors(n, text) > len(n) * EXTRA_RATIO]


# ── 자리 ──
def pdf_path(doc_id: str) -> str:
    if doc_id == "manual-samsung-ww90t":
        return str(ROOT / WW90T_PDF)
    return str(ROOT / next(d["file"] for d in load_documents() if d["id"] == doc_id))


def png_path(doc_id: str, page: int) -> Path:
    return OUT / "png" / doc_id / f"{page:03d}.png"


def answer_path(doc_id: str, page: int) -> Path:
    return OUT / "answers" / doc_id / f"{page:03d}.txt"


def output_path(tool: str, doc_id: str, page: int) -> Path:
    return OUT / "compare" / tool / doc_id / f"{page:03d}.txt"


# ── 명령 ──
def render() -> None:
    for doc_id, page in PAGES:
        path = png_path(doc_id, page)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(render_page(pdf_path(doc_id), page))
    print(f"그림 {len(PAGES)}쪽")


def to_plain(tool: str, text: str) -> str:
    return markdown_to_plain(text).text if tool == "kordoc" else text


def _node_ocr(tool: str, pngs: list[Path]) -> list[dict]:
    done = subprocess.run(["node", str(ROOT / "measure" / "page_ocr.mjs"), tool, *map(str, pngs)],
                          stdout=subprocess.PIPE, encoding="utf-8", check=True)
    return [json.loads(line) for line in done.stdout.split("\n") if line]


def run(tool: str, estimate_usd: float | None) -> None:
    if (OUT / "compare" / tool).exists():
        raise SystemExit(f"{tool}: 이미 출력이 있어 다시 돌리지 않음")
    if tool.startswith("luna-"):
        if estimate_usd is None:
            raise SystemExit("AI를 부르는 도구는 장부에 적은 --estimate-usd가 필요함")
        client = checked_client(estimate_usd)
        for doc_id in dict.fromkeys(d for d, _ in PAGES):
            read_to_files(pdf_path(doc_id), [p for d, p in PAGES if d == doc_id], output_path(tool, doc_id, 1).parent,
                          effort=tool.removeprefix("luna-"), client=client)
        return
    missing = [f"{d} {p}쪽" for d, p in PAGES if not png_path(d, p).exists()]
    if missing:
        raise SystemExit(f"그림이 없음(render 먼저): {', '.join(missing)}")
    rows = _node_ocr(tool, [png_path(d, p) for d, p in PAGES])
    for (doc_id, page), row in zip(PAGES, rows, strict=True):
        path = output_path(tool, doc_id, page)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(to_plain(tool, row["text"]), encoding="utf-8", newline="\n")
        with (path.parent / "usage.jsonl").open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"page": page, "ms": row["ms"], "cost_usd": 0}) + "\n")
        print(f"{doc_id} {page}쪽: {row['ms']}ms")


def _answers() -> dict[tuple[str, int], str]:
    """정답 글. 적어 둔 해시와 하나라도 다르면 멈춘다."""
    hashes = json.loads(ANSWERS.read_text(encoding="utf-8"))
    result = {}
    for doc_id, page in PAGES:
        path, expected = answer_path(doc_id, page), hashes.get(doc_id, {}).get(str(page))
        data = path.read_bytes() if path.exists() else None
        if data is None or expected is None or hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"정답 글이 없거나 적어 둔 해시와 다름: {doc_id} {page}쪽")
        result[doc_id, page] = data.decode("utf-8")
    return result


def _usage(tool: str) -> list[dict]:
    rows = {}
    for doc_id in dict.fromkeys(d for d, _ in PAGES):
        for line in (output_path(tool, doc_id, 1).parent / "usage.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            rows[doc_id, row["page"]] = row
    return [rows[key] for key in PAGES]


def score() -> None:
    answers = _answers()
    if not REPORT.exists() or HEADING in REPORT.read_text(encoding="utf-8"):
        raise SystemExit("리포트가 없거나 비교 결과가 이미 적혀 있어 쓰지 않음")
    summary, by_page, absent, extras = [], [], [], {}
    for tool in TOOLS:
        if not (OUT / "compare" / tool).exists():
            absent.append(f"- {tool}: 출력 없음")
            continue
        missing = [f"{d} {p}쪽" for d, p in PAGES if not output_path(tool, d, p).exists()]
        if missing:
            raise SystemExit(f"{tool}: 출력이 빠진 쪽이 있어 채점하지 않음: {', '.join(missing)}")
        errors = chars = 0
        found, extra = [], []
        for key, answer in answers.items():
            output = output_path(tool, *key).read_text(encoding="utf-8")
            e, c = _char_errors(answer, output)
            errors, chars = errors + e, chars + c
            hits = _hits(answer, output)
            found += hits
            by_page.append(f"| {tool} | {key[0]} | {key[1]} | {e / c if c else 0:.4f} | {_ratio(hits)} |")
            extra += [(key, line) for line in extra_lines(answer, output)]
        numbers = [f for f in found if re.fullmatch(NUMBER, f[0])]
        codes = [f for f in found if not re.fullmatch(NUMBER, f[0])]
        usage = _usage(tool)
        ms, cost = (sum(u[k] for u in usage) / len(usage) for k in ("ms", "cost_usd"))
        hit = sum(ok for _, ok in found)
        summary.append(f"| {tool} | {errors / chars:.4f} | {_ratio(found)} ({hit / max(len(found), 1):.1%}) | {_ratio(numbers)} | "
                       f"{_ratio(codes)} | {len(extra)} | {ms:.0f} | {cost:.7f} |")
        extras[tool] = extra
    for tool, extra in extras.items():
        text = "\n".join(f"- {doc_id} {page}쪽: {line}" for (doc_id, page), line in extra)
        (OUT / "compare" / f"extra-{tool}.md").write_text(f"# {tool}: 정답 글에 없는 줄 후보\n\n{text}\n", encoding="utf-8", newline="\n")
    table = "\n".join([
        HEADING, "",
        "| 도구 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 숫자 · 단위 | 코드 · 모델명 | 정답에 없는 줄 후보 | 쪽당 시간(ms) | 쪽당 비용(달러) |",
        "|---|---|---|---|---|---|---|---|", *summary, *([""] + absent if absent else []), "",
        "쪽마다 값:", "", "| 도구 | 문서 | 쪽 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 |", "|---|---|---|---|---|", *by_page, ""])
    with REPORT.open("a", encoding="utf-8") as f:
        f.write("\n" + table)
    print(table)


def _ratio(found: list[tuple[str, bool]]) -> str:
    return f"{sum(ok for _, ok in found)}/{len(found)}"


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m measure.page_compare")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("render")
    r = sub.add_parser("run")
    r.add_argument("tool", choices=TOOLS)
    r.add_argument("--estimate-usd", type=float, help="장부에 적은 예상 비용(luna 도구에만)")
    sub.add_parser("score")
    a = p.parse_args(argv)
    if a.cmd == "render":
        render()
    elif a.cmd == "run":
        run(a.tool, a.estimate_usd)
    else:
        score()


if __name__ == "__main__":
    main()
