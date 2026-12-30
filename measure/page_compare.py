"""쪽 읽기 도구 비교(사진으로 묻기 1단계, 설계 6-1): 같은 그림 12쪽을 도구들에 주고 정답 글과 견준다.

정답 글과 도구의 출력은 설명서 본문이라 measure/out/photo/(git 밖)에만 둔다. 저장소에는 해시와 숫자만 남긴다.
CLI: python -m measure.page_compare render | run <도구> [--estimate-usd <예상>] [--page-limit-usd <승인한 쪽당 상한>]
     | rest <더한 PDF 도구> | smoke <키가 필요한 PDF 도구> | score [--tools <도구…> --heading <제목>]
OPENAI_TOOLS는 AI를 부른다: 리포트의 장부에 줄을 적고 check_budget을 통과한 뒤 실행한다. 쪽마다 한 번만 읽고, 멈췄으면 빠진 쪽만 이어 읽는다.
키가 필요한 PDF 도구(measure/page_api.py)는 쪽 그림을 그 회사로 보낸다. 이어 읽기는 luna와 같다.
빈 출력 파일은 못 읽은 쪽이다. 다시 읽지 않고, 채점에서는 모두 틀린 것으로 센다.
"""
import argparse
import hashlib
import itertools
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
from collections import Counter
from pathlib import Path

import httpx

from ingest import read_pages
from ingest.__main__ import load_env
from ingest.load import ROOT, load_documents
from ingest.page_reader import PAGE_LIMITS, add_page_limit, checked_client, read_to_files, render_page
from ingest.plaintext import markdown_to_plain
from measure.page_api import API_TOOLS, DAY_LIMIT, GEMINI_PROMPTS, PageApiError, read_page_markdown

PAGES = [("manual-samsung-ww90t", p) for p in (5, 12, 14, 23, 33, 35, 42, 46, 47, 49, 51)] + [("manual-samsung-wd90h25", 79)]
REST = [("manual-samsung-ww90t", p) for p in range(1, 53) if ("manual-samsung-ww90t", p) not in PAGES] + [
    ("manual-samsung-wd90h25", 80), ("manual-lg-sq06fa1wds", 1)]  # 비교 12쪽 말고 읽을 43쪽
SECOND_PAGES = [("manual-samsung-ww90t", p) for p in (4, 6, 8, 18, 20, 22, 30, 31, 34, 36, 44, 48)]  # 시험 2
TOOLS = ("luna-none", "luna-low", "kordoc", "tesseract")
OPENAI_TOOLS = {"luna-none": ("none", "gpt-6-luna", "read_page_v1"), "luna-low": ("low", "gpt-6-luna", "read_page_v1"),
                "terra-low": ("low", "gpt-6.1-terra", "read_page_v1"), "luna-low-v2": ("low", "gpt-6-luna", "read_page_v2"),
                "terra-low-strict": ("low", "gpt-6.1-terra", "read_page_v2"), "luna-low-strict": ("low", "gpt-6-luna", "read_page_v2")}
GIVEN_TOOLS = ("claude-opus", "claude-opus-strict", "luna-low-v1")  # 부르지 않고 받은 글과 이미 읽은 글을 채점만 한다
SECOND_TOOLS = ("luna-low-v1", "luna-low-v2", "llamaparse-default", "llamaparse-v2")  # 시험 2에만 쓴다
SCRIPT_TOOLS = {"paddleocr-vl": "run_paddleocr_vl.py", "ovisocr3": "run_ovisocr3.py"}  # experiments/photo_read/, 도구마다 가상환경
WW90T_PDF = "data/manuals/WW90T3000KW_WW90T3100KW_2026-04-09.pdf"  # documents.json의 manual-samsung-ww90t와 같은 파일
OUT = ROOT / "measure" / "out" / "photo"
ANSWERS = ROOT / "measure" / "page_answers.json"  # {"<문서 id>": {"<쪽>": "<정답 글 파일의 sha256>"}}
REPORT = ROOT / "docs" / "평가" / "photo.md"
HEADING = "## 도구 비교 결과"
EXTRA_MIN, EXTRA_RATIO = 4, 0.3

ENG = "kWh|MPa|rpm|kg|kW|mm|cm|mL|Hz|dB|°C|g|m|L|W|V|A|%"
KOR = "개월|시간|분|초|년|주|일|회|번|개|배"
NUM = r"\d+(?:[.,:/-]\d+)*"
VALUE = re.compile(rf"({NUM})({ENG}|{KOR})?", re.I)  # 값 하나 전체(숫자와 단위). score의 갈래 나누기에도 쓴다
# 숫자와 띄어 쓴 한글 단위는 뒤가 한글이 아니거나 아래 말일 때만 단위다("1 배수 필터"의 배, "1 분리"의 분은 단위가 아니다)
KOR_UNIT = re.compile(rf"({KOR})|[^\S\n]+({KOR})(?=[^가-힣]|$|이|정도|까지|째|간|씩|동안|부터|마다|을|를|은|는|에|만)")
NUMBER = re.compile(rf"(?<![A-Za-z0-9])({NUM})(?:[^\S\n]*({ENG})(?![A-Za-z0-9])|(?![A-Za-z0-9]))", re.I)
WORD = re.compile(r"(?<![A-Za-z0-9])[A-Za-z0-9]{2,}(?![A-Za-z0-9])")
CODE = re.compile(r"(?=.*[A-Za-z])(?=.*\d).+|[A-Z]{2,4}")
CHOICE = re.compile(r"\{([^{}\n]*\|[^{}\n]*)\}")  # 정답 글에서 둘 다 맞는 표시: {5C|SC}
FORMULA = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|\$([^$\n]+)\$", re.S)
SYMBOLS = {"times": "×", "div": "÷", "pm": "±", "sim": "~", "le": "≤", "leq": "≤", "ge": "≥", "geq": "≥",
           "rightarrow": "→", "to": "→", "cdot": "·", "quad": " "}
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
    """줄표 모양을 하나로 맞추고, 크기의 x · ×는 띄우고, 숫자 사이 줄표 둘레의 빈칸을 없앤다. 줄은 넘지 않는다."""
    text = re.sub(r"[‐‑‒–—―−]", "-", unicodedata.normalize("NFKC", text))
    text = re.sub(r"(?<=\d)[^\S\n]*[x×][^\S\n]*(?=\d)", " ", text)
    return re.sub(r"(?<=\d)[^\S\n]*-[^\S\n]*(?=\d)", "-", text)


def _numbers(text: str) -> list[tuple[str, str, str]]:
    """숫자마다 (값, 영문 단위, 그 줄의 뒤 글). 뒤 글은 한글 단위를 볼 때 쓴다."""
    return [(m[1], (m[2] or "").casefold(), text[m.end():].split("\n", 1)[0]) for m in NUMBER.finditer(text)]


def tokens(answer: str) -> list[str]:
    """정답 글의 값: {A|B}, 숫자(단위까지), 코드 · 모델명."""
    text = _spaced(answer)
    found = [m[0] for m in CHOICE.finditer(text)]
    text = CHOICE.sub(" ", text)
    for value, unit, tail in _numbers(text):
        kor = None if unit else KOR_UNIT.match(tail)
        found.append(value + (unit or (kor[0].strip() if kor else "")))
    return found + [w for w in WORD.findall(NUMBER.sub(" ", text)) if CODE.fullmatch(w)]


def _hits(answer: str, output: str) -> list[tuple[str, bool]]:
    """정답의 값마다 (값, 출력에 있는지). 출력의 값 하나는 한 번만 쓴다. 대소문자와 띄어쓰기는 가리지 않는다."""
    text = _spaced(re.sub(r"[{}]", " ", _first(output)))
    numbers = _numbers(text)
    words = Counter(w.casefold() for w in WORD.findall(NUMBER.sub(" ", text)))

    def take(token: str) -> bool:
        m = VALUE.fullmatch(token)
        if not m:
            if words[token.casefold()] <= 0:
                return False
            words[token.casefold()] -= 1
            return True
        value, unit = m[1], (m[2] or "").casefold()
        for i, (v, u, tail) in enumerate(numbers):
            if v == value and (not unit or u == unit or (not u and tail.lstrip().startswith(unit))):
                del numbers[i]
                return True
        return False

    def order(token: str) -> int:  # 단위가 있는 값과 코드 → 단위 없는 숫자 → {A|B}
        return 2 if token.startswith("{") else 1 if re.fullmatch(NUM, token) else 0

    return [(t, any(take(o.strip()) for o in t.strip("{}").split("|"))) for t in sorted(tokens(answer), key=order)]


def token_hits(answer: str, output: str) -> tuple[int, int]:
    found = _hits(answer, output)
    return sum(ok for _, ok in found), len(found)


# ── 원문에 없는 글 ──
def extra_lines(answer: str, output: str) -> list[str]:
    text = normalize(_first(answer))
    lines = [(line.strip(), normalize(_first(line))) for line in output.splitlines()]
    return [line for line, n in lines if len(n) >= EXTRA_MIN and line_errors(n, text) > len(n) * EXTRA_RATIO]


# ── 자리 ──
def pages_of(tool: str) -> list[tuple[str, int]]:
    return SECOND_PAGES if tool in SECOND_TOOLS else PAGES


def pdf_path(doc_id: str) -> str:
    if doc_id == "manual-samsung-ww90t":
        return str(ROOT / WW90T_PDF)
    return str(ROOT / next(d["file"] for d in load_documents() if d["id"] == doc_id))


def png_path(doc_id: str, page: int) -> Path:
    return OUT / "png" / doc_id / f"{page:03d}.png"


def answer_path(doc_id: str, page: int) -> Path:
    return OUT / "answers" / doc_id / f"{page:03d}.txt"


def output_path(tool: str, doc_id: str, page: int) -> Path:
    folder = OUT / "read" / "low" if tool == "luna-low-v1" else OUT / "compare" / tool
    return folder / doc_id / f"{page:03d}.txt"


# ── 명령 ──
def render(pages: list[tuple[str, int]]) -> None:
    for doc_id, page in pages:
        path = png_path(doc_id, page)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(render_page(pdf_path(doc_id), page))
    print(f"그림 {len(pages)}쪽")


def _formula(m: re.Match) -> str:
    text = next(g for g in m.groups() if g is not None)
    text = re.sub(r"\^\s*(?:\{\s*\\circ\s*\}|\\circ(?![A-Za-z]))", "°", text)
    text = re.sub(r"\\([A-Za-z]+)", lambda c: SYMBOLS.get(c[1], c[0]), text)
    text = re.sub(r"\\(?:mathrm|text|mathbf)(?![A-Za-z])\s*", "", re.sub(r"\\[,;]", " ", text.replace(r"\%", "%")))
    return re.sub(r"[{}^_]", "", text)


def formula_to_plain(text: str) -> str:
    """$…$, $$…$$, \\(…\\), \\[…\\] 안의 수식 표기를 보통 글자로. 밖의 글과 짝이 없는 $는 그대로 둔다."""
    return FORMULA.sub(_formula, text)


def to_plain(tool: str, text: str) -> str:
    added = tool in SCRIPT_TOOLS or (tool in API_TOOLS and tool not in GEMINI_PROMPTS)  # Gemini는 luna와 같은 요청문이라 보통 글자로 낸다
    if added:
        text = formula_to_plain(text)
    return markdown_to_plain(text).text if tool == "kordoc" or added else text


def _node_ocr(tool: str, pngs: list[Path]) -> list[dict]:
    done = subprocess.run(["node", str(ROOT / "measure" / "page_ocr.mjs"), tool, *map(str, pngs)],
                          stdout=subprocess.PIPE, encoding="utf-8", check=True)
    return [json.loads(line) for line in done.stdout.split("\n") if line]


def run(tool: str, estimate_usd: float | None, page_limit_usd: float) -> None:
    pages = pages_of(tool)
    resumes = tool in OPENAI_TOOLS or tool in API_TOOLS  # 일부만 읽고 멈췄으면 빠진 쪽만 이어 읽는다
    if all(output_path(tool, d, p).exists() for d, p in pages) if resumes else (OUT / "compare" / tool).exists():
        raise SystemExit(f"{tool}: 이미 출력이 있어 다시 돌리지 않음")
    if tool in OPENAI_TOOLS:
        effort, model, prompt = OPENAI_TOOLS[tool]
        if estimate_usd is None:
            raise SystemExit("AI를 부르는 도구는 장부에 적은 --estimate-usd가 필요함")
        client = checked_client(estimate_usd, prompt)
        limit = page_limit_usd
        for doc_id in dict.fromkeys(d for d, _ in pages):
            called = read_to_files(pdf_path(doc_id), [p for d, p in pages if d == doc_id], output_path(tool, doc_id, 1).parent,
                                   effort=effort, client=client, page_limit_usd=limit, model=model, prompt=prompt, keep_unread=True)
            if called:  # 한 번의 실행에서 첫 쪽은 하나만 본다
                limit = None
        return
    missing = [f"{d} {p}쪽" for d, p in pages if not png_path(d, p).exists()]
    if missing:
        raise SystemExit(f"그림이 없음(render 먼저): {', '.join(missing)}")
    if tool in API_TOOLS:
        _run_api(tool)
        return
    if tool in SCRIPT_TOOLS:
        rows = _script_ocr(tool, PAGES, "compare")
        for (doc_id, page), row in rows.items():
            _save_raw(tool, doc_id, page, row["text"])
    else:
        rows = dict(zip(PAGES, _node_ocr(tool, [png_path(d, p) for d, p in PAGES]), strict=True))
    for (doc_id, page), row in rows.items():
        _save(tool, output_path(tool, doc_id, page), page, row)
    if missing := [f"{d} {p}쪽" for d, p in PAGES if (d, p) not in rows]:
        raise SystemExit(f"{tool}: 읽지 못한 쪽이 있음: {', '.join(missing)}")


def _save_raw(tool: str, doc_id: str, page: int, text: str) -> None:
    raw = OUT / "compare" / "raw" / tool / doc_id / f"{page:03d}.md"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(text, encoding="utf-8", newline="\n")


def _save(tool: str, path: Path, page: int, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(to_plain(tool, row["text"]), encoding="utf-8", newline="\n")
    usage = {"page": page, "ms": row["ms"], "cost_usd": row.get("cost_usd", 0)}
    if "detail" in row:
        usage["detail"] = row["detail"]
    with (path.parent / "usage.jsonl").open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(usage) + "\n")
    print(f"{path.parent.name} {page}쪽: {row['ms']}ms")


def _api_row(tool: str, png: Path, client: httpx.Client) -> dict:
    start = time.perf_counter()
    page = read_page_markdown(tool, png.read_bytes(), client=client, env=os.environ)
    ms = round((time.perf_counter() - start) * 1000)  # 기다리고 다시 한 시간까지
    return {"text": page.text, "ms": ms, "cost_usd": page.cost_usd, "detail": page.detail}


def _run_api(tool: str) -> None:
    """빠진 쪽을 하나씩 읽는다. 한 쪽의 오류는 넘어가고, 같은 오류가 두 쪽에서 나면 멈춘다."""
    load_env()
    kinds = Counter()
    with httpx.Client() as client:
        for doc_id, page in pages_of(tool):
            if output_path(tool, doc_id, page).exists():
                continue
            try:
                row = _api_row(tool, png_path(doc_id, page), client)
            except PageApiError as e:
                print(f"{doc_id} {page}쪽: {e}")
                if e.kind == DAY_LIMIT:
                    break
                kinds[e.kind] += 1
                if kinds[e.kind] == 2:
                    raise SystemExit(f"{tool}: 두 쪽에서 같은 오류가 나 멈춤({e.kind})") from None
                continue
            _save_raw(tool, doc_id, page, row["text"])
            _save(tool, output_path(tool, doc_id, page), page, row)
    if missing := [f"{d} {p}쪽" for d, p in pages_of(tool) if not output_path(tool, d, p).exists()]:
        raise SystemExit(f"{tool}: 읽지 못한 쪽이 있음: {', '.join(missing)}")


def smoke(tool: str) -> None:
    """비교에 없는 한 장으로 도는지만 본다. 글은 파일로만 남기고 화면에 내지 않는다."""
    load_env()
    folder = OUT / "smoke"
    try:
        with httpx.Client() as client:
            row = _api_row(tool, folder / "006.png", client)
    except PageApiError as e:
        raise SystemExit(f"{e} {', '.join(e.fields)}") from None
    (folder / f"{tool}.md").write_text(row["text"], encoding="utf-8", newline="\n")
    print(f"{tool}: {'글 있음' if row['text'].strip() else '글이 비었음'}, {row['ms']}ms, {row['cost_usd']}달러, {row['detail']}")


def _script_ocr(tool: str, pages: list[tuple[str, int]], name: str) -> dict[tuple[str, int], dict]:
    """도구의 가상환경으로 스크립트를 한 번 돌린다. 읽은 쪽만 돌려준다. 도구의 기록에는 읽은 글이 섞일 수 있어 파일로만 남긴다."""
    python = OUT / "venv" / tool / "Scripts" / "python.exe"
    if not python.exists():
        raise SystemExit(f"{tool}: 가상환경이 없음(experiments/photo_read/README.md)")
    result = OUT / "compare" / "raw" / tool / f"{name}.jsonl"
    result.parent.mkdir(parents=True, exist_ok=True)
    result.unlink(missing_ok=True)  # 앞 실행의 결과를 이번 것으로 읽지 않게
    pngs = {str(png_path(d, p)): (d, p) for d, p in pages}
    with result.with_suffix(".log").open("w", encoding="utf-8") as log:
        done = subprocess.run([str(python), str(ROOT / "experiments" / "photo_read" / SCRIPT_TOOLS[tool]), str(result), *pngs],
                              stdout=log, stderr=subprocess.STDOUT)
    rows = [json.loads(line) for line in result.read_text(encoding="utf-8").split("\n") if line] if result.exists() else []
    print(f"{tool}: 종료 코드 {done.returncode}, 읽은 쪽 {len(rows)}/{len(pages)}")
    if not rows:
        raise SystemExit(f"{tool}: 읽은 쪽이 없음. 기록은 {result.with_suffix('.log').name}")
    return {pngs[row["file"]]: row for row in rows}


def rest(tool: str) -> None:
    """비교하지 않은 43쪽을 같은 설정으로 읽고, 비교한 12쪽은 복사한다. 읽지 못한 쪽은 빼고 알린다."""
    missing = [f"{d} {p}쪽" for d, p in PAGES if not output_path(tool, d, p).exists()]
    if missing:
        raise SystemExit(f"{tool}: 비교 출력이 없음(run 먼저): {', '.join(missing)}")
    out = OUT / "read" / tool
    if out.exists():
        raise SystemExit(f"{tool}: 이미 읽은 글이 있어 다시 돌리지 않음")
    render(REST)
    rows = _script_ocr(tool, REST, "rest")
    for (doc_id, page), row in rows.items():
        _save(tool, out / doc_id / f"{page:03d}.txt", page, row)
    for doc_id, page in PAGES:
        target = out / doc_id / f"{page:03d}.txt"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(output_path(tool, doc_id, page), target)
    print(f"빠진 쪽: {', '.join(f'{d} {p}쪽' for d, p in REST if (d, p) not in rows) or '없음'}")


def _answers(second: bool) -> dict[tuple[str, int], str]:
    """정답 글(시험 2는 data/read_pages의 고친 글). 적어 둔 해시와 하나라도 다르면 멈춘다."""
    hashes = json.loads((read_pages.MANIFEST if second else ANSWERS).read_text(encoding="utf-8"))
    result = {}
    for doc_id, page in SECOND_PAGES if second else PAGES:
        path = read_pages.page_path(doc_id, page) if second else answer_path(doc_id, page)
        expected = hashes.get(doc_id, {}).get(str(page))
        data = path.read_bytes() if path.exists() else None
        if data is None or expected is None or hashlib.sha256(data).hexdigest() != expected:
            raise SystemExit(f"정답 글이 없거나 적어 둔 해시와 다름: {doc_id} {page}쪽")
        result[doc_id, page] = data.decode("utf-8")
    return result


def _usage(tool: str) -> list[dict]:
    """쪽마다 시간과 비용. 받은 글에는 없어서 빈 목록이다."""
    pages, rows = pages_of(tool), {}
    if tool in ("claude-opus", "claude-opus-strict"):
        return []
    for doc_id in dict.fromkeys(d for d, _ in pages):
        for line in (output_path(tool, doc_id, 1).parent / "usage.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            rows[doc_id, row["page"]] = row
    return [rows[key] for key in pages]


def score(tools: tuple[str, ...] | list[str] = TOOLS, heading: str = HEADING) -> None:
    if len({tool in SECOND_TOOLS for tool in tools}) != 1:
        raise SystemExit("쪽이 다른 도구는 함께 채점하지 않음")
    answers = _answers(tools[0] in SECOND_TOOLS)
    if not REPORT.exists() or heading in REPORT.read_text(encoding="utf-8"):
        raise SystemExit("리포트가 없거나 비교 결과가 이미 적혀 있어 쓰지 않음")
    summary, by_page, notes, extras = [], [], [], {}
    for tool in tools:
        missing = [f"{d} {p}쪽" for d, p in answers if not output_path(tool, d, p).exists()]
        if len(missing) == len(answers):
            notes.append(f"- {tool}: 출력 없음")
            continue
        if missing:
            raise SystemExit(f"{tool}: 출력이 빠진 쪽이 있어 채점하지 않음: {', '.join(missing)}")
        errors = chars = 0
        found, extra, unread = [], [], []
        for key, answer in answers.items():
            output = output_path(tool, *key).read_text(encoding="utf-8")
            if not output.strip():
                unread.append(f"{key[0]} {key[1]}쪽")
            e, c = _char_errors(answer, output)
            errors, chars = errors + e, chars + c
            hits = _hits(answer, output)
            found += hits
            by_page.append(f"| {tool} | {key[0]} | {key[1]} | {e / c if c else 0:.4f} | {_ratio(hits)} |")
            extra += [(key, line) for line in extra_lines(answer, output)]
        numbers = [f for f in found if VALUE.fullmatch(f[0])]
        codes = [f for f in found if not VALUE.fullmatch(f[0])]
        usage = _usage(tool)
        ms, cost = (format(sum(u[k] for u in usage) / len(usage), spec) if usage else "-" for k, spec in (("ms", ".0f"), ("cost_usd", ".7f")))
        hit = sum(ok for _, ok in found)
        summary.append(f"| {tool} | {errors / chars:.4f} | {_ratio(found)} ({hit / max(len(found), 1):.1%}) | {_ratio(numbers)} | "
                       f"{_ratio(codes)} | {len(extra)} | {ms} | {cost} |")
        extras[tool] = extra
        if unread:
            notes.append(f"- {tool}: 못 읽은 쪽 {', '.join(unread)}")
    for tool, extra in extras.items():
        text = "\n".join(f"- {doc_id} {page}쪽: {line}" for (doc_id, page), line in extra)
        (OUT / "compare" / f"extra-{tool}.md").write_text(f"# {tool}: 정답 글에 없는 줄 후보\n\n{text}\n", encoding="utf-8", newline="\n")
    table = "\n".join([
        heading, "",
        "| 도구 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 숫자 · 단위 | 코드 · 모델명 | 정답에 없는 줄 후보 | 쪽당 시간(ms) | 쪽당 비용(달러) |",
        "|---|---|---|---|---|---|---|---|", *summary, *([""] + notes if notes else []), "",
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
    r.add_argument("tool", choices=tuple(dict.fromkeys((*TOOLS, *OPENAI_TOOLS, *SCRIPT_TOOLS, *API_TOOLS))))
    r.add_argument("--estimate-usd", type=float, help="장부에 적은 예상 비용(OpenAI 도구에만)")
    add_page_limit(r, PAGE_LIMITS["gpt-6-luna"])  # 잰 때의 기본 상한. terra는 --page-limit-usd로 올려 쟀다
    sub.add_parser("rest").add_argument("tool", choices=tuple(SCRIPT_TOOLS))
    sub.add_parser("smoke").add_argument("tool", choices=API_TOOLS)
    s = sub.add_parser("score")
    s.add_argument("--tools", nargs="+", choices=tuple(dict.fromkeys((*TOOLS, *OPENAI_TOOLS, *GIVEN_TOOLS, *SCRIPT_TOOLS, *API_TOOLS))),
                   help="이 도구만 센다. --heading과 함께 준다")
    s.add_argument("--heading", help="리포트 끝에 붙일 제목(## 부터)")
    a = p.parse_args(argv)
    if a.cmd == "render":
        render(PAGES)
    elif a.cmd == "run":
        run(a.tool, a.estimate_usd, a.page_limit_usd)
    elif a.cmd == "rest":
        rest(a.tool)
    elif a.cmd == "smoke":
        smoke(a.tool)
    elif (a.tools is None) != (a.heading is None):
        p.error("--tools와 --heading은 함께 준다")
    else:
        score(a.tools or TOOLS, a.heading or HEADING)


if __name__ == "__main__":
    main()
