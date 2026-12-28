# 설명서 쪽 그림을 읽는 도구 실행 스크립트

사진으로 묻기(v4.2) 1단계에서 더한 PDF 도구(결정기록 050 덧붙임 (283))로 설명서 쪽 그림을 마크다운으로 읽는 스크립트다. 부르는 것과 채점은 `measure/page_compare.py`가 하고, 재기 전에 정한 것과 수치는 `docs/평가/photo.md`에 적는다.

- 서비스 코드가 아니다. 테스트하지 않고, 프로젝트 모듈(`app/`·`ingest/`·`measure/`)을 import하지 않는다. 도구는 `requirements*.txt`에 넣지 않는다.
- 도구마다 파이썬 3.12 가상환경을 `measure/out/photo/venv/<도구>`에 만든다. 모델은 `measure/out/photo/models/`에 받는다(스크립트가 `HF_HOME`과 `PADDLE_PDX_CACHE_HOME`을 정함). 둘 다 git 밖이다.
- 인자는 `<결과.jsonl> <png…>`. 읽은 쪽마다 한 줄 `{"file", "text", "ms"}`를 쓴다. 오류가 난 쪽은 줄이 없고, 표준 출력에 오류 종류만 남는다. `ms`에 모델을 준비하는 시간은 들어가지 않는다. 결과에는 설명서 본문이 들어가므로 커밋하지 않는다.

## 설치

저장소 뿌리에서 Git Bash로 돌린다. 2026-12-28, NVIDIA GeForce RTX 4070 노트북(8,188MiB), 드라이버 610.91.

```bash
V=measure/out/photo/venv
uv venv --python 3.12 $V/paddleocr-vl
uv pip install --python $V/paddleocr-vl/Scripts/python.exe paddlepaddle-gpu==3.2.1 --index https://www.paddlepaddle.org.cn/packages/stable/cu126/
uv pip install --python $V/paddleocr-vl/Scripts/python.exe "paddleocr[doc-parser]>=3.8.0,<3.9.0"

uv venv --python 3.12 $V/ovisocr3
uv pip install --python $V/ovisocr3/Scripts/python.exe torch torchvision --index-url https://download.pytorch.org/whl/cu126
uv pip install --python $V/ovisocr3/Scripts/python.exe transformers accelerate pillow
```

`paddlepaddle-gpu`를 받을 때 Paddle 저장소를 `--index-url`로, PyPI를 `--extra-index-url`로 주면 uv가 PyPI를 먼저 봐서 3.2.1을 찾지 못한다. 위처럼 `--index`로 준다.

| | PaddleOCR-VL-1.8 | OvisOCR3 |
|---|---|---|
| 스크립트 | `run_paddleocr_vl.py` | `run_ovisocr3.py` |
| 꾸러미 | paddlepaddle-gpu 3.2.1, paddleocr 3.8.0, paddlex 3.8.0 | torch 2.14.1+cu126, torchvision 0.29.1+cu126, transformers 5.27.1, accelerate 1.16.0 |
| 모델 저장소와 커밋 | `PaddlePaddle/PaddleOCR-VL-1.8` `7ce6ff8e4aac449e61f6086641912161b09216ae`, `PaddlePaddle/PP-DocLayoutV4` `d77d29861881a39d6ca2585a586c34d8e0caffb1` | `ATH-MaaS/OvisOCR3` `5836ee09721235682afe7229595b688e7ba750bb` |
| 라이선스(모델 · 주요 꾸러미) | Apache-2.0 · Apache-2.0 | Apache-2.0 · transformers Apache-2.0(torch는 꾸러미 정보 참고) |
| 장치 | 그래픽카드(`gpu:0`) | 그래픽카드(`cuda:0`, bfloat16) |
| 디스크 크기 | 가상환경 3,860MB · 모델 1,972MB | 가상환경 4,284MB · 모델 1,653MB |
| 설치 시간(꾸러미) | 105초 | 128초 |

- PaddleOCR-VL의 모델은 도구가 처음 돌 때 받는다. 도구가 커밋을 고르는 인자를 주지 않아, 받은 폴더에 남은 기록(`.cache/huggingface/download/*.metadata`)에서 커밋을 읽어 적었다.
- PaddleOCR-VL은 돌 때 CUDNN 버전이 다르다는 경고를 낸다(Paddle은 9.9로 만들어졌고 깔린 것은 9.5). 깔린 9.5.1.17은 `paddlepaddle-gpu` 3.2.1 꾸러미가 스스로 요구하는 버전이라 바꾸지 않았다. 결과에 영향이 있는지는 확인하지 못했다.

## 바꾼 옵션

- PaddleOCR-VL: `pipeline_version="v1.8"`, `use_doc_orientation_classify=False`, `use_doc_unwarping=False`. 나머지는 기본값이다. 기본값은 쪽 번호 · 머리글 · 바닥글 · 각주 · 옆 글(`markdown_ignore_labels`)을 마크다운에서 뺀다.
- OvisOCR3: 공식 저장소 README의 예시를 따랐다. 요청문 `prompts/document_markdown.txt`, `enable_thinking=False`, `do_sample=False`, 그림 크기 448x448 ~ 2880x2880, 그림 태그 빼기와 `_clean_truncated_repeats`. 예시는 vLLM용이라 Transformers로 옮기며 새 토큰 상한 16384를 `max_new_tokens`로 주었다. `trust_remote_code`는 쓰지 않는다.

## 실행

```bash
.venv/Scripts/python -m measure.page_compare run paddleocr-vl    # 비교 12쪽
.venv/Scripts/python -m measure.page_compare rest paddleocr-vl   # 나머지 43쪽
```

설치를 확인할 때는 비교에 없는 WW90T 6쪽 한 장만 읽혔다. 글이 비지 않았는지, 끝까지 왔는지, 시간만 보았다: PaddleOCR-VL 54,102ms, OvisOCR3 62,100ms(새 토큰 735, 상한에 걸리지 않음).
