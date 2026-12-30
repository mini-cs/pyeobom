"""쪽 읽는 도구(사진으로 묻기 1단계, 설계 5-1): 설명서 쪽을 그림으로 만들어 AI에게 글자를 옮겨 적게 한다.

읽은 글은 설명서 본문이라 git 밖에만 쓰고, 화면에는 쪽 번호와 숫자만 낸다.
AI를 부른다: 리포트 docs/평가/photo.md의 장부에 줄을 적고 앞 줄들과 더해 check_budget을 통과한 뒤 실행한다.
고르지 않으면 gpt-6.1-terra와 read_page_v2로 읽는다(결정기록 051).
CLI: python -m ingest.page_reader --doc-id <id> --pdf <자리> --pages 1-52 --effort <none|low> --estimate-usd <예상>
     [--page-limit-usd <사용자가 승인한 쪽당 상한>] [--out <폴더>] [--model <모델>] [--prompt <요청문>]
"""
import argparse
import base64
import hashlib
import io
import json
import re
import time
from dataclasses import dataclass, replace
from pathlib import Path

import pypdfium2 as pdfium

from ingest.read_pages import page_path
from measure.budget import check_budget

MODEL = "gpt-6.1-terra"
LONG_SIDE = 1856
MAX_OUTPUT_TOKENS = 6000  # 추론 토큰 포함
TIMEOUT_SECONDS = 180
PROMPT = "read_page_v2"
PROMPT_DIR = Path(__file__).parent / "prompts"
PROMPTS = {"read_page_v1": "3105594048734ac857cb03aeab253a154e00300950a59e934cc32d0828f506c5",  # SHA-256(LF)
           "read_page_v2": "86acdd3f5ccf72a02b82bad2183c4043e99e9edd8609274537460e8ef10496c5"}
PRICE_IN, PRICE_OUT = 0.10, 0.50  # luna, 100만 토큰당 달러(measure/stage2.py와 같은 단가)
MODELS = {"gpt-6-luna": (PRICE_IN, PRICE_OUT), "gpt-6.1-terra": (1.00, 5.00)}
# 첫 쪽이 이 값을 넘으면 멈춘다. luna는 쪽당 어림(설계 7절) × 1.5, terra는 시험 1에서 쓴 값
PAGE_LIMITS = {"gpt-6-luna": 0.00105 * 1.5, "gpt-6.1-terra": 0.0119}
BY_MODEL = 0  # 상한 자리에 두면 그 모델의 기본 상한을 쓴다
CAP_USD = 1.00  # 2주차 장부 상한(사용자 결정 (323)). 사진 비교도 이 값을 쓴다


@dataclass(frozen=True)
class PageRead:
    text: str
    input_tokens: int
    output_tokens: int
    ms: int
    model: str
    answered_by: str | None = None  # 응답에 적힌 모델 이름

    @property
    def cost_usd(self) -> float:
        price_in, price_out = MODELS[self.model]
        return (self.input_tokens * price_in + self.output_tokens * price_out) / 1_000_000


class UnreadPage(RuntimeError):
    """끝까지 오지 않았거나 빈 응답. 값은 치렀으므로 토큰 수를 함께 담는다."""

    def __init__(self, message: str, result: PageRead):
        super().__init__(message)
        self.result = result


def prompt_text(name: str = PROMPT) -> str:
    """요청문. 적어 둔 해시와 다르면 멈춘다."""
    data = (PROMPT_DIR / f"{name}.txt").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != PROMPTS[name]:
        raise SystemExit("요청문 해시가 적어 둔 값과 다름")
    return data.decode("utf-8")


def _page_count(pdf_path: str) -> int:
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        return len(pdf)
    finally:
        pdf.close()


def render_page(pdf_path: str, page: int, long_side: int = LONG_SIDE) -> bytes:
    """그 쪽의 PNG. 긴 변이 정확히 long_side."""
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        if not 1 <= page <= len(pdf):
            raise ValueError(f"PDF에 없는 쪽: {page}쪽")
        pdf_page = pdf[page - 1]
        # pypdfium2는 크기를 올림한다. 0.5를 빼 두면 소수 오차가 있어도 긴 변이 long_side가 된다
        image = pdf_page.render(scale=(long_side - 0.5) / max(pdf_page.get_size())).to_pil()
        out = io.BytesIO()
        image.save(out, format="PNG")
        return out.getvalue()
    finally:
        pdf.close()


def read_page(png: bytes, *, effort: str, client, model: str = MODEL, prompt: str = PROMPT) -> PageRead:
    """그림 한 장을 한 번 읽는다. 끝까지 오지 않았거나 글이 비면 UnreadPage(메시지에 글은 넣지 않는다)."""
    if model not in MODELS or prompt not in PROMPTS:
        raise ValueError(f"고를 수 없는 모델이나 요청문: {model}, {prompt}")
    start = time.perf_counter()
    resp = client.responses.create(
        model=model,
        input=[{"role": "system", "content": prompt_text(prompt)},
               {"role": "user", "content": [{"type": "input_image", "detail": "high",
                                             "image_url": "data:image/png;base64," + base64.b64encode(png).decode()}]}],
        max_output_tokens=MAX_OUTPUT_TOKENS,
        reasoning={"effort": effort},
        store=False,
    )
    ms = round((time.perf_counter() - start) * 1000)
    result = PageRead(resp.output_text, getattr(resp.usage, "input_tokens", 0), getattr(resp.usage, "output_tokens", 0), ms,
                      model, getattr(resp, "model", None))
    if resp.status != "completed" or not result.text.strip():
        reason = getattr(resp.incomplete_details, "reason", None)
        raise UnreadPage(f"읽은 글을 쓰지 않음(status {resp.status}, 이유 {reason}, 토큰 {result.input_tokens}/"
                         f"{result.output_tokens}, {result.cost_usd:.7f}달러)", result)
    return result


def read_to_files(pdf_path: str, pages: list[int], out: Path, *, effort: str, client,
                  page_limit_usd: float | None = BY_MODEL, model: str = MODEL, prompt: str = PROMPT,
                  keep_unread: bool = False) -> bool:
    """쪽마다 <쪽 세 자리>.txt와 usage.jsonl 한 줄을 쓴다. 이미 파일이 있는 쪽은 부르지도 덮어쓰지도 않는다.
    처음 부른 쪽의 비용이 page_limit_usd를 넘으면 멈춘다(BY_MODEL이면 그 모델의 기본 상한, None이면 보지 않는다). 한 쪽이라도 불렀으면 True.
    못 읽은 쪽(UnreadPage)에서는 멈춘다. keep_unread면(도구 비교) 빈 파일을 남기고 이어 가서 다시 부르지 않는다."""
    outside = sorted(set(pages) - set(range(1, _page_count(pdf_path) + 1)))
    if outside:
        raise ValueError(f"PDF에 없는 쪽: {', '.join(map(str, outside))}쪽")
    if page_limit_usd == BY_MODEL:
        page_limit_usd = PAGE_LIMITS[model]
    out.mkdir(parents=True, exist_ok=True)
    first = True
    for page in pages:
        target = out / f"{page:03d}.txt"
        if target.exists():
            print(f"{page}쪽: 이미 있음")
            continue
        try:
            result = read_page(render_page(pdf_path, page), effort=effort, client=client, model=model, prompt=prompt)
        except UnreadPage as e:
            if not keep_unread:
                raise SystemExit(f"{page}쪽에서 멈춤: {e}") from None
            print(f"{page}쪽: 못 읽음")
            result = replace(e.result, text="")
        except Exception as e:  # API 오류 메시지에는 키나 글이 섞일 수 있어 종류만
            raise SystemExit(f"{page}쪽에서 멈춤: {type(e).__name__}") from None
        text = result.text.replace("\r\n", "\n").strip()
        text += "\n" if text else ""
        target.write_text(text, encoding="utf-8", newline="\n")
        row = {"page": page, "effort": effort, "input_tokens": result.input_tokens,
               "output_tokens": result.output_tokens, "ms": result.ms, "cost_usd": round(result.cost_usd, 7),
               "model": result.answered_by}
        with (out / "usage.jsonl").open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row) + "\n")
        print(f"{page}쪽: 토큰 {result.input_tokens}/{result.output_tokens}, {result.ms}ms, {result.cost_usd:.7f}달러")
        if first and page_limit_usd is not None and result.cost_usd > page_limit_usd:
            raise SystemExit(f"첫 쪽 비용이 쪽당 상한({page_limit_usd:.7f}달러)을 넘어 멈춤. 이어 읽으려면 사용자 승인이 필요함")
        first = False
    return not first


def page_limit(text: str) -> float:
    """--page-limit-usd의 값. nan이면 비용을 견줄 수 없어 상한이 없어지므로 여기서 막는다."""
    value = float(text)
    if not 0 < value <= CAP_USD:
        raise ValueError(text)
    return value


def add_page_limit(parser: argparse.ArgumentParser, default: float = BY_MODEL) -> None:
    parser.add_argument("--page-limit-usd", type=page_limit, default=default,
                        help="첫 쪽 비용이 이 값을 넘으면 멈춘다. 사용자가 승인한 값만 넣는다")


def parse_pages(text: str) -> list[int]:
    """"1-52", "79,80" → 쪽 번호 목록."""
    pages = []
    for part in text.split(","):
        m = re.fullmatch(r"([1-9]\d*)(?:-([1-9]\d*))?", part.strip())
        if not m or int(m[2] or m[1]) < int(m[1]):
            raise ValueError(f"쪽 번호를 읽을 수 없음: {text!r}")
        pages += range(int(m[1]), int(m[2] or m[1]) + 1)
    return pages


def _client():
    import openai

    from app.core.config import get_settings
    from ingest.__main__ import load_env
    load_env()
    return openai.OpenAI(api_key=get_settings().openai_api_key, timeout=TIMEOUT_SECONDS, max_retries=0)


def checked_client(estimate_usd: float, prompt: str = PROMPT):
    """예상 비용과 요청문 해시를 본 뒤에만 client를 만든다."""
    # 장부의 앞 줄들과 더하는 검사는 실행하기 전에 사람이 한다. 여기서는 이 실행 하나가 상한 안인지만 본다
    if not (estimate_usd > 0 and check_budget([], estimate_usd, cap_usd=CAP_USD)):
        raise SystemExit(f"예상 비용이 없거나 장부 상한 {CAP_USD}달러를 넘어 부르지 않음")
    prompt_text(prompt)
    return _client()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m ingest.page_reader")
    p.add_argument("--doc-id", required=True, help="저장할 자리에만 쓴다(documents.json에 없어도 됨)")
    p.add_argument("--pdf", required=True)
    p.add_argument("--pages", required=True)
    p.add_argument("--effort", required=True, choices=("none", "low"))
    p.add_argument("--estimate-usd", type=float, required=True, help="장부(docs/평가/photo.md)에 적은 예상 비용")
    p.add_argument("--out", type=Path)
    p.add_argument("--model", choices=tuple(MODELS), default=MODEL)
    p.add_argument("--prompt", choices=tuple(PROMPTS), default=PROMPT)
    add_page_limit(p)
    a = p.parse_args(argv)
    client = checked_client(a.estimate_usd, a.prompt)
    try:
        read_to_files(a.pdf, parse_pages(a.pages), a.out or page_path(a.doc_id, 1).parent, effort=a.effort, client=client,
                      page_limit_usd=a.page_limit_usd, model=a.model, prompt=a.prompt)
    except ValueError as e:
        raise SystemExit(str(e)) from None


if __name__ == "__main__":
    main()
