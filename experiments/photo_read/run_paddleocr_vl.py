"""PaddleOCR-VL-1.8로 쪽 그림을 마크다운으로: python run_paddleocr_vl.py <결과.jsonl> <png…>
읽은 쪽마다 한 줄 {"file", "text", "ms"}. 오류가 난 쪽은 줄을 쓰지 않고 넘어간다."""
import json
import os
import sys
import time
from pathlib import Path

MODELS = Path(__file__).resolve().parents[2] / "measure" / "out" / "photo" / "models"
os.environ.setdefault("PADDLE_PDX_CACHE_HOME", str(MODELS / "paddlex"))  # 모델 받는 자리. import보다 먼저 정한다
os.environ.setdefault("HF_HOME", str(MODELS / "hf"))
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

import paddle
from paddleocr import PaddleOCRVL


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # 기록을 못 찍어 쪽이 오류로 빠지지 않게
    result, pngs = sys.argv[1], sys.argv[2:]
    start = time.perf_counter()
    pipeline = PaddleOCRVL(pipeline_version="v1.8", use_doc_orientation_classify=False, use_doc_unwarping=False)
    print(f"장치 {paddle.device.get_device()}, 모델 준비 {time.perf_counter() - start:.1f}초", flush=True)
    with open(result, "w", encoding="utf-8", newline="\n") as f:
        for png in pngs:
            start = time.perf_counter()
            try:
                [page] = list(pipeline.predict(png))
                text = page.markdown["markdown_texts"]
            except Exception as e:  # 한 쪽의 오류로 나머지를 잃지 않게. 메시지에는 글이 섞일 수 있어 종류만
                print(f"{png}: 오류 {type(e).__name__}", flush=True)
                continue
            ms = round((time.perf_counter() - start) * 1000)
            f.write(json.dumps({"file": png, "text": text, "ms": ms}) + "\n")
            f.flush()
            print(f"{png}: {len(text)}자, {ms}ms", flush=True)


if __name__ == "__main__":
    main()
