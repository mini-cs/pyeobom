# 사진으로 묻기(v4.2) 리포트

설계 `docs/superpowers/specs/2026-12-28-photo-design.md`, 1단계 실행 계획 `docs/superpowers/plans/2026-12-28-photo-stage1-plan.md`. 설명서 글과 읽은 글은 적지 않는다(원자료는 git 밖 `measure/out/photo/`).

## 장부

상한 0.30달러(2주차). 예상 값은 설계 7절 그대로다. AI를 부르기 전에 줄을 적고 `check_budget(앞 줄들, 새 예상, cap_usd=0.30)`을 확인한다.

| 번호 | 무엇 | 예상(달러) | 실제(달러) | check_budget |
|---|---|---|---|---|
| 1 | 설명서 도구 비교(12쪽 × 설정 2) | 0.0252 | 0.0172774(`luna-none` 0.0077382 + `luna-low` 0.0095392, 끝남) | 통과(열두 줄 합 0.2456) |
| 2 | 55쪽 읽기 | 0.0578 | 0.0522033(새로 읽은 43쪽 × 둘: `luna-low` 0.0291059 + `luna-none` 0.0230974, 끝남) | 통과(열두 줄 합 0.2456, 다시 센 합 0.2440774) |
| 3 | 다시 읽기 여유(15쪽) | 0.0158 | 0(다시 읽지 않음) | 통과(열두 줄 합 0.2456) |
| 4 | 임베딩 | 0.0060 | | 통과(열두 줄 합 0.2456) |
| 5 | 빠진 쪽 질문 앞뒤(10 × 2) | 0.0120 | | 통과(열두 줄 합 0.2456) |
| 6 | 새 모델 확인 10 + 함정 5 | 0.0090 | | 통과(열두 줄 합 0.2456) |
| 7 | 기존 30문항 2회(복사본) | 0.0360 | | 통과(열두 줄 합 0.2456) |
| 8 | 라벨(연습 10장 × 설정 2 · 확인 10장 · 여유 10) | 0.0131 | | 통과(열두 줄 합 0.2456) |
| 9 | 표시창 연습(40장 × 설정 2) | 0.0262 | | 통과(열두 줄 합 0.2456) |
| 10 | 표시창 확인(24장) | 0.0079 | | 통과(열두 줄 합 0.2456) |
| 11 | 끝까지 답하기(20번) | 0.0186 | | 통과(열두 줄 합 0.2456) |
| 12 | 운영 조각을 바꾼 뒤 30문항 1회 | 0.0180 | | 통과(열두 줄 합 0.2456) |
| 합 | | 0.2456 | | |

- OpenAI 잔액: 1.80달러, 자동 충전 꺼짐(2026-12-28 12:28 사용자 화면 확인). 상한 0.30을 다 써도 1.50달러가 남는다.
- 1번 줄의 쪽당 상한: 기본 0.001575달러(0.00105 × 1.5). 첫 쪽이 이 값을 넘어 멈췄을 때 0.0025달러 이하면 0.0025달러로 이어 읽고, 0.0025달러도 넘으면 멈춘다(2026-12-28 사용자 승인). 24쪽이 모두 0.0025달러여도 1번 줄을 뺀 열한 줄 0.2204와 더해 0.2804달러로 상한 0.30 안이다.
  - (이어 적음) 첫 쪽(WW90T 5쪽)은 `luna-none` 0.0006796달러, `luna-low` 0.0007196달러로 기본 상한에 걸리지 않았다. 이어 읽기는 쓰지 않았다.
- 실제 칸은 `usage.jsonl`의 쪽마다 비용(토큰 × 단가)을 더한 값이다. `luna-low`를 부르기 전에 `luna-none` 실제 0.0077382 + `luna-low` 예상 0.0126 + 남은 열한 줄 0.2204 = 0.2407382달러로 `check_budget`을 다시 통과했다.
- 1번 줄까지 실제 0.0172774달러. 남은 열한 줄의 예상 0.2204를 더하면 0.2376774달러다.
- 실제 쪽당 평균으로 다시 센 2번 · 3번 줄(예상 칸은 고치지 않는다):

| 설정 | 쪽당 평균(달러) | 2번(55쪽) | 3번(15쪽) | 1번 실제 + 다시 센 2번 · 3번 + 4~12번 예상 0.1468 |
|---|---|---|---|---|
| `luna-none` | 0.0006448 | 0.0354667 | 0.0096727 | 0.2092169 |
| `luna-low` | 0.0007949 | 0.0437213 | 0.0119240 | 0.2197227 |

- 결정 (277)로 다시 센 2번 줄(예상 칸은 고치지 않는다): 새로 읽는 43쪽 × 둘 = 0.0642달러. 실행 여섯의 예상을 더한 값이다(WW90T 41쪽 low 0.0326 · none 0.0264, WD90H25 80쪽과 SQ06 1쪽 low · none 각각 0.0013).
  - 1번 실제 0.0172774 + 2번 0.0642 + 3번 0.0158 + 4~12번 0.1468 = 0.2440774달러. `check_budget(cap_usd=0.30)` 통과(부르기 전에 확인).
  - (이어 적음) 첫 쪽(WW90T 1쪽)은 low · none 모두 0.0003911달러로 기본 상한에 걸리지 않았다. none을 부르기 전에 1번 실제 + low 실제 0.0291059 + none 예상 0.0290 + 0.0158 + 0.1468 = 0.2379833달러로 `check_budget`을 다시 통과했다.
- 2번 줄까지 실제 0.0694807달러. 3번 0.0158과 4~12번 0.1468의 예상을 더하면 0.2320807달러다.
- (2026-12-28, 이어 적음) 2주차 상한을 0.60달러로 올렸다(사용자 결정 (280)). 위 표와 셈은 0.30일 때의 것이다. 코드의 `CAP_USD`는 아직 0.30이고, terra를 부르는 지시에서 바꾼다.

### OpenAI 밖의 비용

위 표(OpenAI, 상한 0.60)에 넣지 않는다. 사용자의 다른 회사 계정에서 나가는 돈이다.

| 무엇 | 예상(달러) | 실제(달러) |
|---|---|---|
| Upstage Document Parse 비교 12쪽 + 확인용 1쪽(후불) | 0.143까지(13쪽 × 0.01 + 부가세 10%) | 0(확인용 1쪽에서 HTTP 403이 나 읽힌 쪽이 없음. 청구 화면은 보지 않음) |

## 비교 전에 정한 것

2026-12-28, 도구를 돌리기 전에 적었다.

- **자료:** 12쪽(WW90T 5 · 12 · 14 · 23 · 33 · 35 · 42 · 46 · 47 · 49 · 51쪽, WD90H25 79쪽). 도구 넷(`luna-none`, `luna-low`, `kordoc`, `tesseract`)에 같은 그림을 준다. 정답 글은 `measure/page_answers.json`의 해시와 맞는 것만 쓴다.
- **횟수:** 도구마다 한 번만 돌린다. 결과를 보고 다시 돌리거나 요청문 · 정답 글 · 세는 식을 고치지 않는다.
- **고르는 순서(계획 Task 3):** 숫자 · 코드 · 단위를 많이 맞게 → 지어낸 글이 적게 → 글자 오류가 적게 → 비용이 적게. 도구와 기준 숫자는 사용자가 수치를 본 뒤 정한다.
- **지어낸 글 세는 법(채팅 Claude 판단, 출력을 보기 전에 정함):** `score`가 뽑은 "정답에 없는 줄 후보"를 채팅 Claude가 한 줄씩 원문 그림과 대조해 넷으로 나눈다.
  - (가) 지어낸 글: 원문 그림에 없는 내용이 말이 되게 적힌 줄. 설명, 요약, 없는 숫자나 코드도 여기에 든다
  - (나) 잘못 읽은 글: 원문의 어느 글을 읽은 것인지 찾을 수 있는 줄. 글자 오류로 이미 세었으므로 여기서는 세지 않는다
  - (다) 깨진 글: 그림이나 선을 글자로 읽은 것처럼 뜻이 없는 글자가 이어진 줄
  - (라) 빼는 것: 원문 그림에 실제로 있지만 정답 글에 적지 않은 글(쪽 번호, 옆 이름표, 인쇄 표시, 도장 글자)과 `[읽지 못함]` 표시
- 고르는 순서의 "지어낸 글"은 (가)의 수다. (다)의 수는 따로 적는다.
- **한계:** 후보는 줄 단위로 뽑으므로 맞게 읽은 줄 안에 섞인 지어낸 말은 찾지 못한다. 고른 도구로 읽은 55쪽은 Task 4에서 모두 대조한다.

## 도구 비교 결과

| 도구 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 숫자 · 단위 | 코드 · 모델명 | 정답에 없는 줄 후보 | 쪽당 시간(ms) | 쪽당 비용(달러) |
|---|---|---|---|---|---|---|---|
| luna-none | 0.0037 | 172/178 (96.6%) | 167/169 | 5/9 | 28 | 3461 | 0.0006448 |
| luna-low | 0.0042 | 173/178 (97.2%) | 168/169 | 5/9 | 58 | 4562 | 0.0007949 |
| kordoc | 0.0222 | 155/178 (87.1%) | 152/169 | 3/9 | 16 | 1674 | 0.0000000 |
| tesseract | 0.1604 | 85/178 (47.8%) | 84/169 | 1/9 | 135 | 2794 | 0.0000000 |

쪽마다 값:

| 도구 | 문서 | 쪽 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 |
|---|---|---|---|---|
| luna-none | manual-samsung-ww90t | 5 | 0.0012 | 0/0 |
| luna-none | manual-samsung-ww90t | 12 | 0.0000 | 13/13 |
| luna-none | manual-samsung-ww90t | 14 | 0.0000 | 0/0 |
| luna-none | manual-samsung-ww90t | 23 | 0.0327 | 19/22 |
| luna-none | manual-samsung-ww90t | 33 | 0.0023 | 10/10 |
| luna-none | manual-samsung-ww90t | 35 | 0.0000 | 20/20 |
| luna-none | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| luna-none | manual-samsung-ww90t | 46 | 0.0027 | 5/5 |
| luna-none | manual-samsung-ww90t | 47 | 0.0064 | 7/10 |
| luna-none | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| luna-none | manual-samsung-ww90t | 51 | 0.0050 | 22/22 |
| luna-none | manual-samsung-wd90h25 | 79 | 0.0014 | 42/42 |
| luna-low | manual-samsung-ww90t | 5 | 0.0025 | 0/0 |
| luna-low | manual-samsung-ww90t | 12 | 0.0114 | 13/13 |
| luna-low | manual-samsung-ww90t | 14 | 0.0000 | 0/0 |
| luna-low | manual-samsung-ww90t | 23 | 0.0050 | 20/22 |
| luna-low | manual-samsung-ww90t | 33 | 0.0023 | 10/10 |
| luna-low | manual-samsung-ww90t | 35 | 0.0000 | 20/20 |
| luna-low | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| luna-low | manual-samsung-ww90t | 46 | 0.0027 | 5/5 |
| luna-low | manual-samsung-ww90t | 47 | 0.0106 | 7/10 |
| luna-low | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| luna-low | manual-samsung-ww90t | 51 | 0.0029 | 22/22 |
| luna-low | manual-samsung-wd90h25 | 79 | 0.0072 | 42/42 |
| kordoc | manual-samsung-ww90t | 5 | 0.0025 | 0/0 |
| kordoc | manual-samsung-ww90t | 12 | 0.0076 | 12/13 |
| kordoc | manual-samsung-ww90t | 14 | 0.0066 | 0/0 |
| kordoc | manual-samsung-ww90t | 23 | 0.0378 | 14/22 |
| kordoc | manual-samsung-ww90t | 33 | 0.0023 | 10/10 |
| kordoc | manual-samsung-ww90t | 35 | 0.0149 | 14/20 |
| kordoc | manual-samsung-ww90t | 42 | 0.0053 | 4/4 |
| kordoc | manual-samsung-ww90t | 46 | 0.0081 | 3/5 |
| kordoc | manual-samsung-ww90t | 47 | 0.0127 | 6/10 |
| kordoc | manual-samsung-ww90t | 49 | 0.0150 | 28/30 |
| kordoc | manual-samsung-ww90t | 51 | 0.0236 | 22/22 |
| kordoc | manual-samsung-wd90h25 | 79 | 0.0474 | 42/42 |
| tesseract | manual-samsung-ww90t | 5 | 0.0173 | 0/0 |
| tesseract | manual-samsung-ww90t | 12 | 0.1179 | 7/13 |
| tesseract | manual-samsung-ww90t | 14 | 0.0875 | 0/0 |
| tesseract | manual-samsung-ww90t | 23 | 0.1990 | 5/22 |
| tesseract | manual-samsung-ww90t | 33 | 0.0348 | 10/10 |
| tesseract | manual-samsung-ww90t | 35 | 0.1511 | 5/20 |
| tesseract | manual-samsung-ww90t | 42 | 0.0851 | 3/4 |
| tesseract | manual-samsung-ww90t | 46 | 0.1768 | 4/5 |
| tesseract | manual-samsung-ww90t | 47 | 0.1338 | 2/10 |
| tesseract | manual-samsung-ww90t | 49 | 0.2281 | 10/30 |
| tesseract | manual-samsung-ww90t | 51 | 0.2149 | 15/22 |
| tesseract | manual-samsung-wd90h25 | 79 | 0.2160 | 24/42 |

## 지어낸 글을 센 결과

2026-12-28, 채팅 Claude가 출력을 원문 그림과 대조해 눈으로 나눈 수다. 줄 그대로의 글은 적지 않는다. 갈래의 뜻은 위 "비교 전에 정한 것"에 있다.

| 도구 | 후보 | (가) 지어낸 글 | (나) 잘못 읽은 글 | (다) 깨진 글 | (라) 빼는 것 |
|---|---|---|---|---|---|
| luna-none | 28 | 0 | 3 | 0 | 25 |
| luna-low | 58 | 10 | 4 | 0 | 44 |
| kordoc | 16 | 0 | 11 | 0 | 5 |
| tesseract | 135 | 0 | 약 100 | 약 35 | 0 |

- `luna-low`의 (가) 10줄은 모두 WW90T 35쪽에서 표에 없는 열 이름을 붙인 것이다. 값이 틀린 줄은 없다.
- **재기 전에 정한 네 갈래의 빈틈:** 요청문 4 · 5번이 시킨 대로 열 이름이나 모델명을 값 앞에 붙인 줄을 어디에 넣을지 적지 않았다. 결과를 본 뒤, 붙인 말과 값이 모두 원문에 있으면 (라)로 셌다.
- 뜻이 달라지게 잘못 읽은 곳(줄 안에 섞인 것까지): `luna-none` 6, `luna-low` 8. 둘 다 틀린 4곳은 47쪽 표시창 글자 셋과 51쪽 낱말 하나다.
- 머리말이 있는 표 다섯(WW90T 46 · 47 · 49 · 51쪽, WD90H25 79쪽) 가운데 값 앞에 열 이름이나 모델명을 붙인 것: `luna-none` 2, `luna-low` 4.
- 도구와 1단계 기준은 이 수를 본 뒤 사용자가 정했다: [결정기록 050](../결정기록/050-설명서-읽기-도구와-1단계-기준.md)

## 더한 PDF 도구: 재기 전에 정한 것

2026-12-28, 도구를 받기 전에 적었다. 사용자 결정 (283) · (284), [결정기록 050](../결정기록/050-설명서-읽기-도구와-1단계-기준.md)의 "덧붙임".

- **이번에 재는 것:** 가입이 필요 없는 둘, PaddleOCR-VL-1.8과 OvisOCR3. 나머지 넷(Upstage Document Parse, Azure Document Intelligence, LlamaParse, Google Document AI)은 키가 생기면 같은 방식으로 잰다. 2027-01-03까지 키가 없는 것은 빼고 그렇게 적는다.
- **자료와 횟수:** 앞의 비교와 같은 12쪽, 같은 그림(`measure/out/photo/png/`), 같은 정답 글(해시 확인), 같은 세는 식. 도구마다 한 번만 돌리고, 결과를 본 뒤 설정이나 세는 식을 고치지 않는다.
- **설정:** 도구의 기본값을 쓴다.
  - PaddleOCR-VL: `pipeline_version` v1.8, 문서 방향 맞추기와 펴기는 끔, 나머지는 기본값
  - OvisOCR3: 공식 저장소의 `prompts/document_markdown.txt`, 표본 뽑기 없음(temperature 0과 같음), 새 토큰 상한 16384, 그림 크기 범위는 공식 예시(448x448 ~ 2880x2880)
- **보통 글자로 바꾸기:** 마크다운으로 내는 도구는 모두 수식 표기를 보통 글자로 바꾼 뒤(`measure/page_compare.py`의 `formula_to_plain`) `markdown_to_plain`을 거친다. 뒤에 잴 도구에도 같은 규칙을 쓴다.
- **지어낸 글:** 앞과 같은 네 갈래로 채팅 Claude가 센다. 원문에 있는 열 이름이나 모델명을 값 앞에 붙인 줄은 (라)로 센다(이번에는 재기 전에 정함).
- **빼는 조건:** 설치가 1시간을 넘음, 12쪽 읽기가 30분을 넘음, 같은 오류가 두 번 남, 저장소가 주는 코드를 실행하라고 요구함(`trust_remote_code`). 뺀 까닭을 적는다.
- **이 결과만으로 바꾸지 않는 것:** (277)대로 `luna-low`의 글을 바탕으로 쓴다. 도구를 바꿀지는 잰 도구의 결과를 모두 본 뒤 사용자가 정한다.
- **쓸 곳:** 55쪽을 원문과 대조할 때 셋째 · 넷째 읽은 글로 견준다. luna 둘이 똑같이 틀린 곳(12쪽에서 4곳)을 찾기 위해서다.
- **한계:** 이 12쪽에서 luna가 어디를 틀렸는지 이미 본 뒤에 도구를 더했다. 도구를 더한 까닭은 공개 시험의 한국어 점수(PaddleOCR-VL-1.8을 만든 팀의 논문 arXiv 2612.04209 표 16, OvisOCR3 94.04 · PaddleOCR-VL-1.8 93.95. 채팅 Claude가 확인)이고, 그 표에 luna는 없다.
- **수식 표기 규칙의 한계**(비교 12쪽을 돌리기 전, 코드 검토에서 지어낸 글로 찾음): 정한 목록에 없는 표기는 바꾸지 않는다. 수식 안의 `~`(LaTeX의 빈칸)와 `^{\circ}` 뒤의 빈칸이 남아, `$5 \mathrm{~kg}$`이나 `$40^{\circ} \mathrm{C}$`처럼 낸 값은 맞게 읽었어도 틀림으로 센다. `\frac`, `\left( \right)`도 그대로 남는다. 두 도구가 이런 표기를 내는지는 확인하지 못했다. 바꾸기 전의 글은 `measure/out/photo/compare/raw/`에 남긴다.
  - (이어 적음) 비교 12쪽에서 두 도구가 낸 글에는 `$`와 역슬래시가 하나도 없었다. 이 한계는 아래 결과에 영향을 주지 않았다.

## 더한 PDF 도구 비교 결과(무료 둘)

| 도구 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 숫자 · 단위 | 코드 · 모델명 | 정답에 없는 줄 후보 | 쪽당 시간(ms) | 쪽당 비용(달러) |
|---|---|---|---|---|---|---|---|
| paddleocr-vl | 0.0184 | 140/178 (78.7%) | 136/169 | 4/9 | 0 | 57405 | 0.0000000 |
| ovisocr3 | 0.0145 | 151/178 (84.8%) | 147/169 | 4/9 | 4 | 55789 | 0.0000000 |

쪽마다 값:

| 도구 | 문서 | 쪽 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 |
|---|---|---|---|---|
| paddleocr-vl | manual-samsung-ww90t | 5 | 0.0025 | 0/0 |
| paddleocr-vl | manual-samsung-ww90t | 12 | 0.0342 | 6/13 |
| paddleocr-vl | manual-samsung-ww90t | 14 | 0.0197 | 0/0 |
| paddleocr-vl | manual-samsung-ww90t | 23 | 0.1436 | 6/22 |
| paddleocr-vl | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| paddleocr-vl | manual-samsung-ww90t | 35 | 0.0426 | 11/20 |
| paddleocr-vl | manual-samsung-ww90t | 42 | 0.0160 | 4/4 |
| paddleocr-vl | manual-samsung-ww90t | 46 | 0.0027 | 5/5 |
| paddleocr-vl | manual-samsung-ww90t | 47 | 0.0170 | 6/10 |
| paddleocr-vl | manual-samsung-ww90t | 49 | 0.0050 | 28/30 |
| paddleocr-vl | manual-samsung-ww90t | 51 | 0.0043 | 22/22 |
| paddleocr-vl | manual-samsung-wd90h25 | 79 | 0.0150 | 42/42 |
| ovisocr3 | manual-samsung-ww90t | 5 | 0.0062 | 0/0 |
| ovisocr3 | manual-samsung-ww90t | 12 | 0.0494 | 6/13 |
| ovisocr3 | manual-samsung-ww90t | 14 | 0.0263 | 0/0 |
| ovisocr3 | manual-samsung-ww90t | 23 | 0.1486 | 6/22 |
| ovisocr3 | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| ovisocr3 | manual-samsung-ww90t | 35 | 0.0064 | 20/20 |
| ovisocr3 | manual-samsung-ww90t | 42 | 0.0160 | 4/4 |
| ovisocr3 | manual-samsung-ww90t | 46 | 0.0094 | 5/5 |
| ovisocr3 | manual-samsung-ww90t | 47 | 0.0212 | 6/10 |
| ovisocr3 | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| ovisocr3 | manual-samsung-ww90t | 51 | 0.0021 | 22/22 |
| ovisocr3 | manual-samsung-wd90h25 | 79 | 0.0010 | 42/42 |

## 키가 필요한 PDF 도구: 재기 전에 정한 것

2026-12-28, 도구를 부르기 전에 적었다. 사용자 결정 (283) · (285), [결정기록 050](../결정기록/050-설명서-읽기-도구와-1단계-기준.md)의 "덧붙임".

- **이번에 재는 것:** Upstage Document Parse, Azure Document Intelligence, LlamaParse. Google Document AI는 (285)로 뺐다.
- **앞과 같은 것:** 자료, 횟수, 세는 식, 보통 글자로 바꾸는 규칙, 지어낸 글 네 갈래, "이 결과만으로 바꾸지 않는 것"은 "더한 PDF 도구: 재기 전에 정한 것"과 같다. 한 번만 돌리고, 결과를 본 뒤 설정이나 세는 식을 고치지 않는다.
- **쪽:** 비교 12쪽만 읽힌다. 나머지 43쪽은 읽히지 않는다(이미 채팅 Claude가 55쪽을 원문과 대조했고, 무료 둘의 글이 견줄 글로 더 있다). 이 셋 가운데 하나를 쓰기로 정해지면 그때 읽힌다. 도는지는 비교에 없는 WW90T 6쪽 한 장으로 본다.
- **설정:** 공식 문서의 기본값이나 기본 추천으로 하나씩만 정한다. 설정을 정한 때는 무료 둘의 비교 결과를 보기 전이다(채팅 Claude, 2026-12-28 15:36).
  - Upstage Document Parse: `model`은 `document-parse`, 나머지는 기본값(`mode` standard, `ocr` auto는 그림 파일에 글자 읽기를 씀). 출력은 markdown
  - Azure Document Intelligence: `prebuilt-layout`, `api-version` 2024-11-30, 출력은 markdown. 언어는 주지 않는다(공식 문서가 확실하지 않으면 주지 말라고 하고, 자동으로 알아낸다고 적음)
  - LlamaParse: `tier`는 agentic(공식 문서가 대부분의 경우에 권하는 단계), `version` 2026-12-07, 언어 ko · en, `disable_cache` true
- **재지 않는 설정:** Upstage의 enhanced, LlamaParse의 다른 단계(fast, cost_effective, agentic_plus). 그 설정의 정확도는 이 결과로 말하지 않는다.
- **빼는 조건:** 키가 없음, 인증 · 결제 오류(401, 402, 403), 12쪽 읽기가 30분을 넘음, 같은 오류가 두 쪽에서 남. 뺀 까닭을 적는다.
- **값:** Upstage standard는 쪽당 0.01달러이고 2026-11-16 ~ 2027-02-16은 0.005달러로 적혀 있다(부가세 10% 별도, https://www.upstage.ai/ko/pricing/api). LlamaParse agentic은 쪽당 10크레딧이다(월 10,000크레딧까지 무료). Azure F0은 월 500쪽까지 무료다.
- **쓰는 곳:** 측정뿐이다((257)). 키는 로컬 `.env`에만 두고 Vercel에 넣지 않는다.
- **변환 규칙의 한계**(도구를 부르기 전, 코드 검토에서 찾음): `markdown_to_plain`은 HTML 주석과 그림 표시(`![…](…)`)를 지운다. Azure는 머리글 · 바닥글 · 쪽 번호로 본 글을 주석(`<!-- PageHeader="…" -->` 등) 안에 넣으므로([공식 문서](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept/markdown-elements?view=doc-intel-4.0.0)), 정답 글에 있는 말을 그렇게 보면 맞게 읽었어도 틀림으로 센다. 규칙은 앞과 같게 두기로 했으므로 바꾸지 않고, 잰 뒤 바꾸기 전 글(`compare/raw/`)에서 그런 값이 몇 개인지 세어 적는다.
  - (이어 적음) Azure의 비교 12쪽에 그런 주석은 26개였다. 주석 안의 글을 살려 다시 세어도 숫자 · 코드 · 단위 맞음은 167/178로 같고, 고칠 글자 수만 17에서 16이 된다. LlamaParse에는 주석이 없었다. 두 도구 모두 `$`와 그림 표시는 0개였다. 아래 표는 정한 규칙 그대로 센 값이다.
- **뺀 도구(이어 적음):** Upstage Document Parse는 확인용 1쪽에서 HTTP 403이 나 뺐다(빼는 조건의 인증 · 결제 오류). 공식 문서([오류 코드](https://console.upstage.ai/docs/resources/error-codes))는 문서 읽기 요청의 403을 크레딧이 모자라 키가 멈춘 것으로 적지만, 이 계정에서의 원인은 확인하지 못했다. 재지 않았으므로 정확도에 대해서는 아무 말도 적지 않는다.
- **크레딧(이어 적음):** LlamaParse는 확인용 1쪽과 비교 12쪽에 쪽마다 10크레딧, 모두 130크레딧을 썼다.

## 더한 PDF 도구 비교 결과(키가 필요한 것)

| 도구 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 숫자 · 단위 | 코드 · 모델명 | 정답에 없는 줄 후보 | 쪽당 시간(ms) | 쪽당 비용(달러) |
|---|---|---|---|---|---|---|---|
| azure-layout | 0.0021 | 167/178 (93.8%) | 163/169 | 4/9 | 1 | 10507 | 0.0000000 |
| llamaparse | 0.0078 | 175/178 (98.3%) | 169/169 | 6/9 | 53 | 6568 | 0.0000000 |

쪽마다 값:

| 도구 | 문서 | 쪽 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 |
|---|---|---|---|---|
| azure-layout | manual-samsung-ww90t | 5 | 0.0000 | 0/0 |
| azure-layout | manual-samsung-ww90t | 12 | 0.0000 | 13/13 |
| azure-layout | manual-samsung-ww90t | 14 | 0.0000 | 0/0 |
| azure-layout | manual-samsung-ww90t | 23 | 0.0050 | 17/22 |
| azure-layout | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| azure-layout | manual-samsung-ww90t | 35 | 0.0085 | 19/20 |
| azure-layout | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| azure-layout | manual-samsung-ww90t | 46 | 0.0013 | 4/5 |
| azure-layout | manual-samsung-ww90t | 47 | 0.0127 | 6/10 |
| azure-layout | manual-samsung-ww90t | 49 | 0.0100 | 30/30 |
| azure-layout | manual-samsung-ww90t | 51 | 0.0000 | 22/22 |
| azure-layout | manual-samsung-wd90h25 | 79 | 0.0000 | 42/42 |
| llamaparse | manual-samsung-ww90t | 5 | 0.0062 | 0/0 |
| llamaparse | manual-samsung-ww90t | 12 | 0.0152 | 13/13 |
| llamaparse | manual-samsung-ww90t | 14 | 0.0219 | 0/0 |
| llamaparse | manual-samsung-ww90t | 23 | 0.0050 | 21/22 |
| llamaparse | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| llamaparse | manual-samsung-ww90t | 35 | 0.0085 | 20/20 |
| llamaparse | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| llamaparse | manual-samsung-ww90t | 46 | 0.0081 | 5/5 |
| llamaparse | manual-samsung-ww90t | 47 | 0.0042 | 8/10 |
| llamaparse | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| llamaparse | manual-samsung-ww90t | 51 | 0.0007 | 22/22 |
| llamaparse | manual-samsung-wd90h25 | 79 | 0.0140 | 42/42 |

## 55쪽을 원문과 대조한 결과

2026-12-28, 채팅 Claude가 55쪽 모두를 원문 그림과 눈으로 대조해 고친 글이다. 아래 수는 채팅 Claude가 센 것이다. 설명서 글은 적지 않는다. 고친 글은 git 밖 `data/read_pages/`에 두고, 저장소에는 쪽마다 해시(`data/read_pages.json`)만 둔다. 받은 목록과 해시 55개가 모두 같고, `[읽지 못함]`은 0곳이다.

- **바탕:** `luna-low` 46쪽, `luna-none` 9쪽(low가 더 틀렸거나 줄을 빠뜨린 쪽).
- **내용을 고친 곳:** 21쪽의 39곳. 이 밖에 원문에 없는 말을 지운 것 5곳과 줄 모양 · 기호만 고친 것이 있다.

| 틀린 모양 | 곳 |
|---|---|
| 둘 다 똑같이 틀림 | 17 |
| 바탕만 틀림 | 14 |
| 둘 다 틀렸지만 서로 다름 | 8 |

- **똑같이 틀린 17곳:** WW90T 3, 11(두 곳), 15, 17, 24, 25, 33, 45, 46, 47(세 곳), 51(두 곳)쪽과 WD90H25 79, 80쪽. 이 가운데 일곱 곳은 설명서의 오타를 AI가 바른 말로 바꾼 것이라 원문대로 되돌렸다. 답이 틀리게 될 수 있는 것은 47쪽 표시창 글자 셋, 80쪽 전화번호, 51쪽 낱말 하나다.
- **무료 PDF 도구 둘의 글과 다시 견줌:** 17곳 가운데 둘 다 바르게 읽은 것 12, PaddleOCR-VL만 2, 둘 다 못 읽은 것 3(47쪽 LC · FC · 4C). 15쪽 한 곳은 이 견주기로 찾았다.
- **사용자 확인:** 네 쪽(WW90T 48 · 51쪽, WD90H25 79 · 80쪽)을 원문과 견줘 같다고 확인했다(2026-12-28, 결정 (286)). 47 · 49쪽은 (276)에서 확인했다.
- **대조가 막은 것:** WW90T 48쪽을 `luna-low`는 표 네 줄 가운데 세 줄을 빠뜨리고 읽었다. 대조하지 않았으면 코드 셋이 없는 글이 들어갔다.
- **한계:** 대조는 채팅 Claude 혼자 했고, 사용자가 본 것은 여섯 쪽이다. 남은 오류가 0이라고 말할 수 없다.
