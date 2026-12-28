"""OvisOCR3으로 쪽 그림을 마크다운으로: python run_ovisocr3.py <결과.jsonl> <png…>
읽은 쪽마다 한 줄 {"file", "text", "ms"}. 오류가 난 쪽은 줄을 쓰지 않고 넘어간다.
요청문 · 그림 크기 범위 · 그림 태그 빼기 · 되풀이 자르기는 공식 저장소 README의 예시 그대로다."""
import json
import os
import sys
import time
from pathlib import Path

MODELS = Path(__file__).resolve().parents[2] / "measure" / "out" / "photo" / "models"
os.environ.setdefault("HF_HOME", str(MODELS / "hf"))  # 모델 받는 자리. import보다 먼저 정한다
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

import torch
from huggingface_hub import snapshot_download
from PIL import Image
from transformers import AutoModelForImageTextToText, AutoProcessor

REPO, REVISION = "ATH-MaaS/OvisOCR3", "5836ee09721235682afe7229595b688e7ba750bb"
MAX_NEW_TOKENS = 16384
SIZE = {"shortest_edge": 448 * 448, "longest_edge": 2880 * 2880}  # 공식 예시의 min_pixels · max_pixels


def _clean_truncated_repeats(text: str, min_text_len: int = 8000, max_period: int = 200, min_period: int = 1,
                             min_repeat_chars: int = 100, min_repeat_times: int = 5) -> str:
    """공식 README의 함수 그대로(Apache-2.0)."""
    n = len(text)
    if n < min_text_len:
        return text

    max_period = min(max_period, n - 1)
    for unit_len in range(min_period, max_period + 1):
        if text[n - 1] != text[n - 1 - unit_len]:
            continue

        match_len = 1
        idx = n - 2
        while idx >= unit_len and text[idx] == text[idx - unit_len]:
            match_len += 1
            idx -= 1

        total_len = match_len + unit_len
        repeat_times = total_len // unit_len
        tail_len = total_len % unit_len

        if repeat_times >= min_repeat_times and total_len >= min_repeat_chars:
            return text[: n - total_len + unit_len] + text[n - tail_len:]

    return text


def clean(raw: str) -> str:
    blocks = raw.strip().split("\n\n")
    return _clean_truncated_repeats("\n\n".join(b for b in blocks if not b.strip().startswith('<img src="images/bbox_')))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # 기록을 못 찍어 쪽이 오류로 빠지지 않게
    result, pngs = sys.argv[1], sys.argv[2:]
    start = time.perf_counter()
    path = Path(snapshot_download(REPO, revision=REVISION))
    prompt = (path / "prompts" / "document_markdown.txt").read_text(encoding="utf-8")
    processor = AutoProcessor.from_pretrained(path)
    model = AutoModelForImageTextToText.from_pretrained(path, dtype=torch.bfloat16).to("cuda").eval()
    print(f"장치 {model.device}, {model.dtype}, 모델 준비 {time.perf_counter() - start:.1f}초", flush=True)
    with open(result, "w", encoding="utf-8", newline="\n") as f:
        for png in pngs:
            start = time.perf_counter()
            try:
                messages = [{"role": "user", "content": [{"type": "image", "image": Image.open(png).convert("RGB")},
                                                         {"type": "text", "text": prompt}]}]
                inputs = processor.apply_chat_template(
                    messages, add_generation_prompt=True, tokenize=True, return_dict=True, return_tensors="pt",
                    enable_thinking=False, processor_kwargs={"images_kwargs": {"size": SIZE}}).to(model.device)
                with torch.inference_mode():
                    output = model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS, do_sample=False)
                new = output[0, inputs["input_ids"].shape[1]:]
                text = clean(processor.decode(new, skip_special_tokens=True))
            except Exception as e:  # 한 쪽의 오류로 나머지를 잃지 않게. 메시지에는 글이 섞일 수 있어 종류만
                print(f"{png}: 오류 {type(e).__name__}", flush=True)
                torch.cuda.empty_cache()
                continue
            ms = round((time.perf_counter() - start) * 1000)
            f.write(json.dumps({"file": png, "text": text, "ms": ms}) + "\n")
            f.flush()
            cut = ", 토큰 상한에서 잘림" if len(new) >= MAX_NEW_TOKENS else ""
            print(f"{png}: {len(text)}자, 그림 {inputs['image_grid_thw'].tolist()}, 새 토큰 {len(new)}{cut}, {ms}ms", flush=True)


if __name__ == "__main__":
    main()
