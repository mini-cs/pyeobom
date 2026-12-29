"""RapidOCR로 사진의 글과 자리를 읽는다: python run_rapidocr.py <결과.jsonl> <jpg…>
읽은 사진마다 한 줄 {"file", "boxes": [[글, 네 꼭짓점], …], "ms"}. 오류가 난 사진은 줄을 쓰지 않고 넘어간다.
글자 모델만 정하고 나머지는 기본값이다(docs/평가/photo.md "사진 비교 전에 정한 것")."""
import json
import sys
import time

from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

PARAMS = {"Rec.lang_type": LangRec.KOREAN, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": ModelType.MOBILE}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    result, photos = sys.argv[1], sys.argv[2:]
    engine = RapidOCR(params=PARAMS)
    # 3.10부터 모델을 처음 쓸 때 연다. ms에 준비 시간이 들어가지 않게 먼저 연다
    for load in (engine._load_det_model, engine._load_cls_model, engine._load_rec_model):
        load()
    with open(result, "a", encoding="utf-8", newline="\n") as out:
        for photo in photos:
            start = time.perf_counter()
            try:
                r = engine(photo)
                boxes = [] if r.boxes is None else [[t, b.tolist()] for t, b in zip(r.txts, r.boxes, strict=True)]
            except Exception as e:
                print(f"오류: {type(e).__name__}")
                continue
            ms = round((time.perf_counter() - start) * 1000)
            out.write(json.dumps({"file": photo, "boxes": boxes, "ms": ms}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
