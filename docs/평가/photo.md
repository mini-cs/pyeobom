# 사진으로 묻기(v4.2) 리포트

설계 `docs/superpowers/specs/2026-12-28-photo-design.md`, 1단계 실행 계획 `docs/superpowers/plans/2026-12-28-photo-stage1-plan.md`. 설명서 글과 읽은 글은 적지 않는다(원자료는 git 밖 `measure/out/photo/`).

## 장부

상한 0.30달러(2주차). 예상 값은 설계 7절 그대로다. AI를 부르기 전에 줄을 적고 `check_budget(앞 줄들, 새 예상, cap_usd=0.30)`을 확인한다.

| 번호 | 무엇 | 예상(달러) | 실제(달러) | check_budget |
|---|---|---|---|---|
| 1 | 설명서 도구 비교(12쪽 × 설정 2) | 0.0252 | 0.0172774(`luna-none` 0.0077382 + `luna-low` 0.0095392, 끝남) | 통과(열두 줄 합 0.2456) |
| 2 | 55쪽 읽기 | 0.0578 | 0.0522033(새로 읽은 43쪽 × 둘: `luna-low` 0.0291059 + `luna-none` 0.0230974, 끝남) | 통과(열두 줄 합 0.2456, 다시 센 합 0.2440774) |
| 3 | 다시 읽기 여유(15쪽) | 0.0158 | 0(다시 읽지 않음) | 통과(열두 줄 합 0.2456) |
| 4 | 임베딩 | 0.0060 | 0.0006599(새 조각 8개 5,076글자 × 1.3e-7, 글자 수 어림. 6번 새 모델의 임베딩은 아직) | 통과(열두 줄 합 0.2456) |
| 5 | 빠진 쪽 질문 앞뒤(10 × 2) | 0.0120 | 0.0068141(답 20개의 토큰 0.0067374 + 질문 임베딩 글자 수 어림 0.0000767, 끝남) | 통과(열두 줄 합 0.2456) |
| 6 | 새 모델 확인 10 + 함정 5 | 0.0090 | | 통과(열두 줄 합 0.2456) |
| 7 | 기존 30문항 2회(복사본) | 0.0360 | 0.0235706(결과에 토큰 칸이 없어 어림 60 × 0.00039 = 0.0234 + 질문 임베딩 글자 수 어림 0.0001706, 끝남) | 통과(열두 줄 합 0.2456) |
| 8 | 라벨(연습 10장 × 설정 2 · 확인 10장 · 여유 10) | 0.0131 | | 통과(열두 줄 합 0.2456) |
| 9 | 표시창 연습(40장 × 설정 2) | 0.0262 | | 통과(열두 줄 합 0.2456) |
| 10 | 표시창 확인(24장) | 0.0079 | | 통과(열두 줄 합 0.2456) |
| 11 | 끝까지 답하기(20번) | 0.0186 | | 통과(열두 줄 합 0.2456) |
| 12 | 운영 조각을 바꾼 뒤 30문항 1회 | 0.0180 | | 통과(열두 줄 합 0.2456) |
| 13 | `gpt-6.1-terra` 비교 12쪽(시험 1) | 0.0954 | 0.0797070(끝남) | 통과(상한 0.60, 합 0.4632253) |
| 14 | `gpt-6-luna` 새 요청문 12쪽(시험 2) | 0.0095 | 0.0091408(끝남) | 통과(상한 0.60, 합 0.4632253) |
| 15 | `gpt-6.1-terra` 더 막은 요청문 12쪽 | 0.0797 | 0.0810930(끝남) | 통과(상한 0.60, 합 0.5363731) |
| 16 | `gpt-6-luna` 더 막은 요청문 12쪽 | 0.0095 | 0.0102423(끝남) | 통과(상한 0.60, 합 0.5363731) |
| 17 | 새 모델 예시 질문 2개 | 0.0012 | | 통과(상한 0.60, 합 0.5444084) |
| 합(1~12번) | | 0.2456 | | |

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
- 4번 · 5번 · 7번을 부르기 전(2026-12-28): 끝난 1~3번 실제 0.0694807 + 이번 셋의 예상 0.0540(0.0060 + 0.0120 + 0.0360) + 남은 여섯 줄(6번, 8~12번)의 예상 0.0928 = 0.2162807달러. `check_budget`은 상한 0.60으로 통과했고, 0.30으로 세어도 넘지 않는다.
  - (이어 적음) 실제 셋의 합 0.0310446달러, 누계 0.1005253달러다. 남은 여섯 줄의 예상 0.0928을 더하면 0.1933253달러다. 30문항의 답 단가 0.00039는 되묻기 때(`docs/평가/reask.md` 장부 9번)와 같은 어림이고, 청구 화면과 대조하지 않았다.
- 13번 · 14번을 부르기 전(2026-12-28, 상한 0.60): 실제 누계 0.1005253 + 남은 여섯 줄 0.0928 + 새 두 줄 0.1049 + 사진 비교에 쓸 terra 어림 0.165 = 0.4632253달러. `check_budget(cap_usd=0.60)` 통과. terra의 첫 쪽이 0.0119달러를 넘으면 0.018달러까지는 이어 읽고, 0.018달러를 넘으면 멈춘다. 코드의 `CAP_USD`는 이 지시에서 0.60으로 바꾼다.
  - (이어 적음) 실제 둘의 합 0.0888478달러, 누계 0.1893731달러다. 남은 여섯 줄 0.0928과 사진 비교의 terra 어림 0.165를 더하면 0.4471731달러다. terra의 첫 쪽은 0.0067960달러로 상한에 걸리지 않았다. 가장 비싼 쪽은 WD90H25 79쪽 0.0135610달러다.
- 15번 · 16번을 부르기 전(2026-12-28, 상한 0.60): 실제 누계 0.1893731 + 남은 여섯 줄 0.0928 + 사진 비교에 쓸 terra 어림 0.165 + 새 두 줄 0.0892 = 0.5363731달러. `check_budget(cap_usd=0.60)` 통과. terra의 첫 쪽이 0.0119달러를 넘으면 0.018달러까지, luna의 첫 쪽이 0.001575달러를 넘으면 0.0025달러까지는 이어 읽고, 그것도 넘으면 멈춘다.
  - (이어 적음) 실제 둘의 합 0.0913353달러로 예상 0.0892보다 0.0021353 많다. 누계 0.2807084달러, 남은 여섯 줄 0.0928과 사진 비교의 terra 어림 0.165를 더하면 0.5385084달러다(상한 0.60 안). 예상은 v1로 읽은 실제 값이었는데, `read_page_v2`가 더 길어 두 모델 모두 입력 토큰이 41,172에서 42,648로 늘었고 luna는 출력 토큰도 10,844에서 11,955로 늘었다. 첫 쪽은 terra 0.0069190달러, luna 0.0010674달러로 상한에 걸리지 않았다.
- 새 모델(4번의 임베딩, 6번, 17번)을 부르기 전(2026-12-28, 상한 0.60): 실제 누계 0.2807084 + 남은 여섯 줄 0.0928 + 17번 0.0012 + 새 모델 임베딩 0.0047 + 사진 비교에 쓸 terra 어림 0.165 = 0.5444084달러. `check_budget(cap_usd=0.60)` 통과. 임베딩은 새 줄을 만들지 않고 4번 줄(예상 0.0060) 안에서 쓴다. 조각 69개, 35,525자(채팅 Claude가 사본에서 셈)에 글자당 1.3e-7달러를 곱한 값이다.

### OpenAI 밖의 비용

위 표(OpenAI, 상한 0.60)에 넣지 않는다. 사용자의 다른 회사 계정에서 나가는 돈이다.

| 무엇 | 예상(달러) | 실제(달러) |
|---|---|---|
| Upstage Document Parse 비교 12쪽 + 확인용 1쪽(후불) | 0.143까지(13쪽 × 0.01 + 부가세 10%) | 0(확인용 1쪽에서 HTTP 403이 나 읽힌 쪽이 없음. 청구 화면은 보지 않음) |
| Upstage Document Parse 시험 1의 12쪽 + 확인용 1쪽(사용자가 받은 무료 크레딧 10달러에서) | 0.143까지 | 0.0715(13쪽 × 0.005 + 부가세 10%, 값 안내로 셈. 청구 화면은 보지 않음) |
| LlamaParse 시험 2의 12쪽 × 둘(쪽당 10크레딧, 월 무료 크레딧) | 0(240크레딧) | 0(289크레딧: 기본 120 + v2 156 + 확인용 1쪽 13. 요청문을 주면 쪽당 10이 아니라 13크레딧이었음) |
| Gemini 4 Hydrogen 시험 1의 12쪽 + 확인용 1쪽(무료 등급) | 0 | 0(3쪽 + 확인용 1쪽. 키가 무료 등급인 것은 한도 이름의 `FreeTier`로 확인) |
| LlamaParse 더 막은 요청문 12쪽 + 확인용 1쪽(쪽당 13크레딧, 월 무료 크레딧) | 0(169크레딧) | 0(169크레딧: 12쪽 156 + 확인용 1쪽 13) |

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
  - (이어 적음) 46 · 9는 채팅 Claude가 고친 글을 만든 표(쪽마다 바탕을 적은 것)에서 센 수다. none을 바탕으로 쓴 쪽은 WW90T 4 · 7 · 9 · 10 · 15 · 16 · 24 · 40 · 48쪽이다.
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

## 빠진 쪽을 복사본에서 재기 (판정 전)

2026-12-28. 기준은 [결정기록 050](../결정기록/050-설명서-읽기-도구와-1단계-기준.md)의 "1단계 기준"(셋째 ~ 여섯째 줄)이고, 질문을 돌리기 전에 정했다. 찾은 수 · 정답 수 · 환각 수 · 방법마다의 수는 판정 뒤에 적는다.

- **새 조각:** 8개(WD90H25 79쪽 5 · 80쪽 2, SQ06 1쪽 1). `new-chunks.jsonl` SHA-256 `d584fcd4ce9667d695731d091cc36303b715c483feb5cc060c803c2f71d9818c`(git 밖). 운영 기본값과 같은 임베딩 설정으로 만들었다.
- **복사본 `read_pages`:** 복사 496 + 뺀 5 = 운영 전체 501, 새 조각을 더해 504행. 운영 `chunks`는 넣기 앞뒤로 같다(행 수, 가장 큰 번호, 전체 해시). 통합 테스트 `test_v17_bundle.py` 3개 통과.
- **가. 빠진 쪽 질문 10개 × (운영 `m0`, 복사본 `read_pages`):** 답 20개, 오류 0. `evaluation/results/photo-gap-2026-12-28.csv`
- **나. 기존 30문항 2회(복사본):** 답 60개, 오류 0. `evaluation/results/photo-copy-r1-2026-12-28.csv`, `photo-copy-r2-2026-12-28.csv`
- 셋 모두 운영 기본값과 다른 설정은 없었고, 한 번씩만 돌렸다.
- **판정지(git 밖 `measure/out/photo/`):** 글자까지 같은 답은 한 번호로 묶였다. 방법과 회차는 판정지에 적지 않았다.

| 판정지 | 문장 | 답 번호 | 대응표 SHA-256(디스크) | 대응표 SHA-256(LF) |
|---|---|---|---|---|
| `photo-gap-blind-sheet.md` | 10 | 19 | `d868bee10ff9810821716fba3ece0fb7386c558d18d882e33c566926af1d0bbd` | `f156137994e0061601df4473cbe034ec25a655c4a0cb345b7521b82a2b106c17` |
| `photo-copy-blind-sheet.md` | 30 | 53 | `77c01fafb2d76abcd0e3b32eca28b5dc4fceb6668a160f7459e4635d96f5c442` | `d841fe9ce2a84f04a9ae5654a27653219fb4e549c4f910a23c0c08d467de6fe8` |

- **판정 파일(대응표를 열기 전, 2026-12-28):** 사용자가 답이 어느 방법, 어느 회차인지 모르는 채 직접 판정했다. 대응표 둘의 해시는 판정 뒤에도 위 표와 같다. 파일은 git 밖 `measure/out/photo/`에 있다.
  - `photo-gap-verdicts.txt`(답 19개) SHA-256 `6cfa17b04c07e83453f9bb8cdce1a740bd1799a86291cfe2e94937b0b396dbb4`
  - `photo-copy-verdicts.txt`(답 53개) SHA-256 `7efb93ea58ccce929a63a48ece69ab65025dc7d414cc5cea0b5b985078f37c49`
- **한계:** 30문항 두 번은 첫 답만 잰다. 되묻기로 다시 답한 것은 운영 주소와 운영 조각을 쓰므로 복사본으로 재지 않고, 운영 조각을 바꾼 뒤 확인(장부 12번)에서 본다.

## 빠진 쪽과 30문항의 판정 결과

2026-12-28. 판정은 사용자, 세기는 git 밖 스크립트로 한 번(`read_verdicts` → `attach_verdicts` → `count17` · `three_way`, 12/27과 같은 방법). 기준은 [결정기록 050](../결정기록/050-설명서-읽기-도구와-1단계-기준.md) 그대로이고, 결과를 본 뒤 바꾸지 않았다.

| 기준 | 값 | 결과 | |
|---|---|---|---|
| 빠진 쪽 10개: 새로 맞음 | 7 이상 | 8 | 넘음 |
| 빠진 쪽 10개: 환각 | 0 | 0 | 넘음 |
| 30문항 2회: 정답 | 24 이상 | 28 | 넘음 |
| 30문항 60답: 틀린 내용 | 2 이하 | 2 | 넘음(상한과 같은 값) |
| 30문항 60답: 환각 | 0 | 0 | 넘음 |

**빠진 쪽 10개**

| 방법 | 정답 | 오답 | 환각 |
|---|---|---|---|
| 운영 `m0` | 1 | 9(모두 못 찾음) | 0 |
| 복사본 `read_pages` | 9 | 1(못 찾음) | 0 |

- 새로 맞음 8: pg01 · pg02 · pg03 · pg05 · pg06 · pg07 · pg08 · pg10. 거꾸로 `m0`는 정답인데 `read_pages`가 정답이 아닌 문항은 0.
- `read_pages`의 오답은 pg04다. 정답 쪽(79쪽)의 새 조각 둘이 검색 1 · 2위였는데 "찾지 못함"으로 답했다. 그 까닭은 확인하지 못했다.
- pg09는 두 방법 모두 정답(경계)이다. 정답 쪽(80쪽)이 아니라 71쪽을 근거로 답했고, 80쪽은 검색 다섯 조각에 없었다.
- **경계 뒤집기:** pg09 둘을 모두 오답으로 바꾸면 `read_pages`는 정답 8 · 오답 2, `m0`는 정답 0이 되지만 새로 맞음은 8 그대로라 결론이 바뀌지 않는다. 오답(경계)과 환각(경계)은 없었다.

**기존 30문항 2회(복사본)**

- 정답 28 · 오답 2(q07, q17) · 환각 0. 두 회차 모두 정답 28 · 오답 2다. 경계 판정은 없다.
- 60답을 하나씩 세면 맞는 답 56 · 못 찾음 2(q17 두 번) · 틀린 내용 2(q07 두 번).
- 12/27(운영 조각, 정답 27)과 달라진 문항: q14와 q19는 오답 → 정답, q17은 정답 → 오답(두 회차 모두 못 찾음). q07은 그때도 두 회차 모두 틀린 내용이었다.
- 달라진 세 문항(q14 · q17 · q19)은 검색된 조각과 순서가 12/27의 두 회차와 똑같다. 그래서 새 조각이 검색을 바꿔서 생긴 차이는 아니다. 같은 조각으로 답이 달라진 까닭은 확인하지 못했다.
- 검색된 조각이 12/27과 다른 문항은 셋(q23 · q24 · q28)이고 모두 정답이다. 새 조각이 검색에 든 것은 q28 하나다. q21은 조각은 같고 한 회차에서 순서만 다르다.
- **한계:** 정답이 27에서 28로 는 것을 새 조각 덕분이라고 말할 수 없다. 달라진 세 문항은 검색된 조각이 같았다. 운영 조각은 아직 바꾸지 않았다.

## 도구를 더 재기 전에 정한 것

2026-12-28, 도구를 부르기 전에 적었다. 사용자 결정 (287) · (288).

- **시험 1(같은 12쪽, 요청문 `read_page_v1` 그대로, 한 번씩):**
  - `upstage-parse`: "키가 필요한 PDF 도구: 재기 전에 정한 것"의 설정 그대로. 확인용 한 장에서 또 인증 · 결제 오류가 나면 뺀다
  - `terra-low`: `gpt-6.1-terra`, 추론 low. 나머지는 `luna-low`와 같다
  - `gemini-hydrogen`: `gemini-4-hydrogen`, 생각 단계 low, 그림 해상도 HIGH, 출력 상한 12000토큰(생각 토큰 포함), 나머지는 기본값. 무료 등급
  - `claude-opus`: 채팅 Claude가 이 대화를 모르는 새 Claude(Opus 5.6) 넷에게 세 쪽씩 나눠 같은 PNG와 같은 요청문만 주고 한 번 읽힌 글을 받아 채점만 한다. 다른 도구처럼 API로 부른 것이 아니라서 쪽당 시간과 비용은 비교하지 않는다
- **시험 2(다른 12쪽, 지어내지 않기를 더 막았을 때):**
  - 쪽: WW90T 4 · 6 · 8 · 18 · 20 · 22 · 30 · 31 · 34 · 36 · 44 · 48쪽. 정답 글이 200자 이상인 36쪽(시험 1의 12쪽을 뺀 43쪽 가운데)에서 `random.Random(20261228).sample`로 뽑았다. 정답 글은 `data/read_pages`의 고친 글이다
  - `luna-low` v1(이미 읽은 `measure/out/photo/read/low`의 글)과 `luna-low` v2(새 요청문 `read_page_v2`로 한 번)
  - `llamaparse` 기본(일곱째 지시의 설정 그대로 한 번)과 `llamaparse` v2(같은 설정에 요청문만 더해 한 번)
  - 요청문에서 고친 것: 그림이나 기호를 말로 풀지 않기, 인쇄되지 않은 열 이름을 만들지 않기, 맞춤법을 고치지 않기, 내기 전에 줄마다 확인하기. 고친 까닭은 모두 시험 1의 12쪽에서 본 오류다
- **쪽 뽑기 확인(Claude Code):** 빈칸을 뺀 글자 수가 200 이상인 쪽은 36쪽이고, 문서와 쪽 순서로 놓고 같은 씨앗으로 뽑으면 위 12쪽이 그대로 나온다.
- **지어낸 글 세는 법:** 앞의 네 갈래에 하나를 미리 더 정한다. 그림 · 기호 · 표를 말이나 그림 코드로 설명한 줄, 인쇄되지 않은 제목 · 열 이름을 만든 줄은 (가) 지어낸 글이다. 인쇄된 열 이름이나 모델명을 값 앞에 붙인 줄은 (라)다. 원문 줄 안에 끼어든 설명은 줄 수와 따로 센다. 나누는 것은 채팅 Claude가 한다.
- **미리 아는 한계:** 정답 글은 Claude가 만들어 Claude에게 유리할 수 있다. 고친 글은 luna가 읽은 글을 바탕으로 고친 것이라 시험 2에서는 luna에게 유리할 수 있다. 한 번씩만 돌린다. 도구를 바꿀지는 사용자가 수치를 본 뒤 정한다.
- **보통 글자로 바꾸기와 못 읽은 쪽(부르기 전, Claude Code 판단):** `upstage-parse`와 `llamaparse` 둘은 앞과 같은 규칙으로 바꾼다. `terra-low` · `gemini-hydrogen` · `claude-opus`는 luna와 같은 요청문(꾸밈 기호를 쓰지 말라고 함)이라 luna처럼 바꾸지 않는다. 못 읽은 쪽은 그 쪽의 글자와 값이 모두 틀린 것으로 세고 표 아래에 적는다.
- **확인한 공식 문서(2026-12-28, Claude Code):**
  - Gemini: 모델 이름 `gemini-4-hydrogen`과 무료 등급([모델](https://aistudio.google.com/docs/models/gemini-4-hydrogen), [값](https://aistudio.google.com/docs/pricing)). `generateContent`의 `generationConfig` 안에 `thinkingConfig.thinkingLevel`, `mediaResolution`(`MEDIA_RESOLUTION_HIGH`), `maxOutputTokens`([요청 모양](https://ai.google.dev/api/generate-content)). 키는 `x-goog-api-key` 머리글. 무료 등급에 보낸 내용은 제품을 좋게 하는 데 쓰인다고 적혀 있다
  - LlamaParse: 요청문은 설정의 맨 위 칸 `agentic_options.custom_prompt`이고 agentic에서 쓸 수 있다([문서](https://developers.llamaindex.ai/llamaparse/parse/features/custom-instructions/)). 요청문을 주면 "지시를 따르는 범용 모델"을 쓴다고 적혀 있어([단계](https://developers.llamaindex.ai/llamaparse/parse/guides/tiers/)), 기본과 v2의 차이는 요청문 글만의 차이가 아닐 수 있다. 기본 지시에 더해지는지 대신하는지는 문서에서 찾지 못했다

## 앞 결과의 지어낸 글 수

2026-12-28, 채팅 Claude가 "정답에 없는 줄 후보"를 원문 그림과 대조해 나눈 수다. 갈래의 뜻은 "비교 전에 정한 것"에 있다.

| 도구 | 후보 | (가) 지어낸 글 | (나) 잘못 읽은 글 | (다) 깨진 글 | (라) 빼는 것 |
|---|---|---|---|---|---|
| paddleocr-vl | 0 | 0 | 0 | 0 | 0 |
| ovisocr3 | 4 | 0 | 0 | 0 | 4 |
| azure-layout | 1 | 0 | 1 | 0 | 0 |
| llamaparse | 53 | 33 | 1 | 0 | 19 |

- `llamaparse`의 (가) 33줄은 모두 그림을 말이나 그림 코드로 설명한 줄이다(WW90T 12쪽 26, 14쪽 3, 33쪽 1, 42쪽 3). 42쪽은 그림과 다르게 적었다.
- **결과를 본 뒤 정한 것:** 이런 줄을 어디에 넣을지 재기 전에 정해 두지 않아, 결과를 본 뒤 (가)로 셌다. 다음 시험부터는 위 "도구를 더 재기 전에 정한 것"에 미리 적었다.

## 도구를 더 잰 결과: 시험 1(같은 12쪽)

| 도구 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 숫자 · 단위 | 코드 · 모델명 | 정답에 없는 줄 후보 | 쪽당 시간(ms) | 쪽당 비용(달러) |
|---|---|---|---|---|---|---|---|
| upstage-parse | 0.0017 | 170/178 (95.5%) | 164/169 | 6/9 | 28 | 1910 | 0.0050000 |
| terra-low | 0.0002 | 178/178 (100.0%) | 169/169 | 9/9 | 75 | 8718 | 0.0066422 |
| claude-opus | 0.0001 | 178/178 (100.0%) | 169/169 | 9/9 | 80 | - | - |

견주는 값(앞에서 같은 12쪽을 한 번씩 읽힌 결과를 옮겨 적음):

| 도구 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 숫자 · 단위 | 코드 · 모델명 | 정답에 없는 줄 후보 | 쪽당 시간(ms) | 쪽당 비용(달러) |
|---|---|---|---|---|---|---|---|
| luna-low | 0.0042 | 173/178 (97.2%) | 168/169 | 5/9 | 58 | 4562 | 0.0007949 |
| luna-none | 0.0037 | 172/178 (96.6%) | 167/169 | 5/9 | 28 | 3461 | 0.0006448 |
| azure-layout | 0.0021 | 167/178 (93.8%) | 163/169 | 4/9 | 1 | 10507 | 0.0000000 |
| llamaparse | 0.0078 | 175/178 (98.3%) | 169/169 | 6/9 | 53 | 6568 | 0.0000000 |

- **`gemini-hydrogen`은 채점하지 않았다:** 12쪽 가운데 3쪽(WW90T 5 · 12 · 14쪽)만 읽고 무료 등급의 하루 한도에 걸렸다(HTTP 429, `GenerateRequestsPerDayPerProjectPerModel-FreeTier`). 남은 9쪽은 WW90T 23 · 33 · 35 · 42 · 46 · 47 · 49 · 51쪽과 WD90H25 79쪽이다. 빠진 쪽이 있으면 채점하지 않는 규칙대로 두었고, 정확도에 대해서는 아무 말도 적지 않는다.
  - 그 전에 HTTP 503과 180초 무응답이 이어졌다. 설명서와 상관없는 짧은 글 요청에도 같은 일이 있어 요청 모양 때문은 아니다. 서버 쪽의 까닭은 확인하지 못했다.
  - 하루 한도가 몇 번인지는 공식 문서에서 찾지 못했다. 살아 있는지 보려고 보낸 짧은 요청(한도에 걸리기 전 6번)과 상태를 보려고 확인용 한 장을 다시 보낸 것도 한도를 썼을 수 있다. 공식 문서에는 하루 한도가 태평양 시각 자정에 새로 시작한다고 적혀 있다.
- 응답에 적힌 모델 이름: `gpt-6.1-terra`, `document-parse-260930`, `gemini-4-hydrogen`. `claude-opus`는 채팅 Claude가 받은 글이라 응답을 확인할 수 없다.
- 후보 줄은 아직 네 갈래로 나누지 않았다(채팅 Claude가 나눈다). 후보가 많다고 지어낸 글이 많다는 뜻은 아니다. 못 읽은 쪽은 채점한 셋 모두 0이다.
  - (이어 적음, 2026-12-28) 채팅 Claude가 출력의 후보 줄을 원문 그림과 대조해 나눈 수다. 갈래의 뜻은 "비교 전에 정한 것"과 "도구를 더 재기 전에 정한 것"에 있다.

| 도구 | 후보 | (가) 지어낸 글 | (나) 잘못 읽은 글 | (다) 깨진 글 | (라) 빼는 것 | 원문 줄 안에 끼어든 설명(따로 셈) |
|---|---|---|---|---|---|---|
| terra-low | 75 | 0 | 0 | 0 | 75 | 0 |
| claude-opus | 80 | 0 | 0 | 0 | 80 | 0 |
| upstage-parse | 28 | 0 | 2 | 0 | 26 | 0 |

- `terra-low`의 (라) 75줄 가운데 74줄은 인쇄된 열 이름이나 모델명을 값 앞에 붙인 줄이고, 1줄은 51쪽 도장 자리의 "읽지 못함"이다.
- `claude-opus`의 글 12개는 받은 목록(`claude-opus-sha256.json`, SHA-256 `a85cf527908796f81f19a29930b1d7a153493aa1dee44bc7132af52777f205c9`)과 해시가 모두 같다.

쪽마다 값:

| 도구 | 문서 | 쪽 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 |
|---|---|---|---|---|
| upstage-parse | manual-samsung-ww90t | 5 | 0.0000 | 0/0 |
| upstage-parse | manual-samsung-ww90t | 12 | 0.0000 | 13/13 |
| upstage-parse | manual-samsung-ww90t | 14 | 0.0000 | 0/0 |
| upstage-parse | manual-samsung-ww90t | 23 | 0.0126 | 18/22 |
| upstage-parse | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| upstage-parse | manual-samsung-ww90t | 35 | 0.0021 | 20/20 |
| upstage-parse | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| upstage-parse | manual-samsung-ww90t | 46 | 0.0000 | 5/5 |
| upstage-parse | manual-samsung-ww90t | 47 | 0.0042 | 8/10 |
| upstage-parse | manual-samsung-ww90t | 49 | 0.0150 | 28/30 |
| upstage-parse | manual-samsung-ww90t | 51 | 0.0000 | 22/22 |
| upstage-parse | manual-samsung-wd90h25 | 79 | 0.0000 | 42/42 |
| terra-low | manual-samsung-ww90t | 5 | 0.0000 | 0/0 |
| terra-low | manual-samsung-ww90t | 12 | 0.0000 | 13/13 |
| terra-low | manual-samsung-ww90t | 14 | 0.0000 | 0/0 |
| terra-low | manual-samsung-ww90t | 23 | 0.0025 | 22/22 |
| terra-low | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| terra-low | manual-samsung-ww90t | 35 | 0.0000 | 20/20 |
| terra-low | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| terra-low | manual-samsung-ww90t | 46 | 0.0013 | 5/5 |
| terra-low | manual-samsung-ww90t | 47 | 0.0000 | 10/10 |
| terra-low | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| terra-low | manual-samsung-ww90t | 51 | 0.0000 | 22/22 |
| terra-low | manual-samsung-wd90h25 | 79 | 0.0000 | 42/42 |
| claude-opus | manual-samsung-ww90t | 5 | 0.0000 | 0/0 |
| claude-opus | manual-samsung-ww90t | 12 | 0.0000 | 13/13 |
| claude-opus | manual-samsung-ww90t | 14 | 0.0000 | 0/0 |
| claude-opus | manual-samsung-ww90t | 23 | 0.0025 | 22/22 |
| claude-opus | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| claude-opus | manual-samsung-ww90t | 35 | 0.0000 | 20/20 |
| claude-opus | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| claude-opus | manual-samsung-ww90t | 46 | 0.0000 | 5/5 |
| claude-opus | manual-samsung-ww90t | 47 | 0.0000 | 10/10 |
| claude-opus | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| claude-opus | manual-samsung-ww90t | 51 | 0.0000 | 22/22 |
| claude-opus | manual-samsung-wd90h25 | 79 | 0.0000 | 42/42 |

## 도구를 더 잰 결과: 시험 2(다른 12쪽)

| 도구 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 숫자 · 단위 | 코드 · 모델명 | 정답에 없는 줄 후보 | 쪽당 시간(ms) | 쪽당 비용(달러) |
|---|---|---|---|---|---|---|---|
| luna-low-v1 | 0.0225 | 77/81 (95.1%) | 72/72 | 5/9 | 0 | 4076 | 0.0007293 |
| luna-low-v2 | 0.0061 | 79/81 (97.5%) | 72/72 | 7/9 | 0 | 4537 | 0.0007617 |
| llamaparse-default | 0.0287 | 68/81 (84.0%) | 64/72 | 4/9 | 26 | 3376 | 0.0000000 |
| llamaparse-v2 | 0.0231 | 67/81 (82.7%) | 63/72 | 4/9 | 21 | 7686 | 0.0000000 |

- `luna-low-v1`은 요청문 v1로 이미 읽은 글, `luna-low-v2`는 요청문 `read_page_v2`(SHA-256 `86acdd3f5ccf72a02b82bad2183c4043e99e9edd8609274537460e8ef10496c5`), `llamaparse-default`는 기본 설정, `llamaparse-v2`는 요청문(SHA-256 `c8928c7d1e4c587d58de43a2d0a1d2924402dbf5356d10612e4391069f4d8284`)을 더한 것이다.
- luna의 차이는 거의 두 쪽에서 나왔다. 48쪽은 v1이 표 네 줄 가운데 세 줄을 빠뜨렸던 쪽이고 v2가 덜 틀렸다(글자 오류 0.3055 → 0.0484). 거꾸로 36쪽은 v2가 더 틀렸다(0.0000 → 0.0393). 한 번씩만 읽혔으므로 요청문 덕분이라고 말할 수 없다.
  - (바로잡음) 36쪽이 v2에서 더 틀렸다는 말: 고칠 글자 13개 가운데 12개는 쌍점, 곧 이름표와 설명을 한 줄로 이었는지의 차이다. 잘못 읽은 글자는 1개다. 고친 글이 luna v1을 바탕으로 만든 것이라 줄 모양이 v1과 같다.
  - (바로잡음) 48쪽: v2는 표 네 줄을 모두 읽었지만 표시창 글자 넷 가운데 둘을 틀렸다(5C를 5E로, HC를 HE로).
- LlamaParse 둘은 36쪽과 48쪽에서 많이 틀렸다. 보통 글자로 바꾸기 전의 글로 다시 세어도 값 맞음은 68/81과 67/81로 같아서, 바꾸는 규칙이 지운 것은 아니다. 틀린 까닭은 확인하지 못했다.
- LlamaParse 둘은 함께 돌려서 쪽당 시간은 참고만 한다. LlamaParse의 응답에는 모델 이름이 없고 단계(agentic)만 있다. 못 읽은 쪽은 넷 모두 0이다.
- 후보 줄은 아직 네 갈래로 나누지 않았다.
  - (이어 적음, 2026-12-28) 채팅 Claude가 출력의 후보 줄을 원문 그림과 대조해 나눈 수다. 갈래의 뜻은 "비교 전에 정한 것"과 "도구를 더 재기 전에 정한 것"에 있다.

| 도구 | 후보 | (가) 지어낸 글 | (나) 잘못 읽은 글 | (다) 깨진 글 | (라) 빼는 것 | 원문 줄 안에 끼어든 설명(따로 셈) |
|---|---|---|---|---|---|---|
| luna-low-v1 | 0 | 0 | 0 | 0 | 0 | 0 |
| luna-low-v2 | 0 | 0 | 0 | 0 | 0 | 0 |
| llamaparse-default | 26 | 13 | 1 | 0 | 5 | 7 |
| llamaparse-v2 | 21 | 20 | 0 | 0 | 1 | 0 |

- `llamaparse-default`의 끼어든 설명 7줄은 후보 26줄에 들어 있다.
- LlamaParse의 (가)는 모두 그림이나 표시를 말로 풀거나 인쇄되지 않은 제목을 만든 줄이다. 요청문을 더해도 그림 설명이 든 줄은 20 → 20으로 줄지 않았다. 18쪽은 그림의 뜻을 거꾸로 적었다.
- 시험 2에서 luna는 두 요청문 모두 (가)가 0이라, 지어내지 않기를 더 막은 효과는 시험 2의 12쪽으로 알 수 없다.

쪽마다 값:

| 도구 | 문서 | 쪽 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 |
|---|---|---|---|---|
| luna-low-v1 | manual-samsung-ww90t | 4 | 0.0000 | 0/0 |
| luna-low-v1 | manual-samsung-ww90t | 6 | 0.0000 | 2/2 |
| luna-low-v1 | manual-samsung-ww90t | 8 | 0.0014 | 0/0 |
| luna-low-v1 | manual-samsung-ww90t | 18 | 0.0000 | 5/5 |
| luna-low-v1 | manual-samsung-ww90t | 20 | 0.0000 | 5/5 |
| luna-low-v1 | manual-samsung-ww90t | 22 | 0.0000 | 1/1 |
| luna-low-v1 | manual-samsung-ww90t | 30 | 0.0000 | 20/20 |
| luna-low-v1 | manual-samsung-ww90t | 31 | 0.0000 | 20/20 |
| luna-low-v1 | manual-samsung-ww90t | 34 | 0.0000 | 6/6 |
| luna-low-v1 | manual-samsung-ww90t | 36 | 0.0000 | 16/16 |
| luna-low-v1 | manual-samsung-ww90t | 44 | 0.0000 | 2/2 |
| luna-low-v1 | manual-samsung-ww90t | 48 | 0.3055 | 0/4 |
| luna-low-v2 | manual-samsung-ww90t | 4 | 0.0000 | 0/0 |
| luna-low-v2 | manual-samsung-ww90t | 6 | 0.0000 | 2/2 |
| luna-low-v2 | manual-samsung-ww90t | 8 | 0.0000 | 0/0 |
| luna-low-v2 | manual-samsung-ww90t | 18 | 0.0000 | 5/5 |
| luna-low-v2 | manual-samsung-ww90t | 20 | 0.0028 | 5/5 |
| luna-low-v2 | manual-samsung-ww90t | 22 | 0.0000 | 1/1 |
| luna-low-v2 | manual-samsung-ww90t | 30 | 0.0000 | 20/20 |
| luna-low-v2 | manual-samsung-ww90t | 31 | 0.0018 | 20/20 |
| luna-low-v2 | manual-samsung-ww90t | 34 | 0.0000 | 6/6 |
| luna-low-v2 | manual-samsung-ww90t | 36 | 0.0393 | 16/16 |
| luna-low-v2 | manual-samsung-ww90t | 44 | 0.0000 | 2/2 |
| luna-low-v2 | manual-samsung-ww90t | 48 | 0.0484 | 2/4 |
| llamaparse-default | manual-samsung-ww90t | 4 | 0.0068 | 0/0 |
| llamaparse-default | manual-samsung-ww90t | 6 | 0.0010 | 2/2 |
| llamaparse-default | manual-samsung-ww90t | 8 | 0.0054 | 0/0 |
| llamaparse-default | manual-samsung-ww90t | 18 | 0.0071 | 5/5 |
| llamaparse-default | manual-samsung-ww90t | 20 | 0.0084 | 4/5 |
| llamaparse-default | manual-samsung-ww90t | 22 | 0.0000 | 1/1 |
| llamaparse-default | manual-samsung-ww90t | 30 | 0.0111 | 20/20 |
| llamaparse-default | manual-samsung-ww90t | 31 | 0.0292 | 20/20 |
| llamaparse-default | manual-samsung-ww90t | 34 | 0.0071 | 6/6 |
| llamaparse-default | manual-samsung-ww90t | 36 | 0.1994 | 8/16 |
| llamaparse-default | manual-samsung-ww90t | 44 | 0.0000 | 2/2 |
| llamaparse-default | manual-samsung-ww90t | 48 | 0.1538 | 0/4 |
| llamaparse-v2 | manual-samsung-ww90t | 4 | 0.0000 | 0/0 |
| llamaparse-v2 | manual-samsung-ww90t | 6 | 0.0000 | 2/2 |
| llamaparse-v2 | manual-samsung-ww90t | 8 | 0.0041 | 0/0 |
| llamaparse-v2 | manual-samsung-ww90t | 18 | 0.0106 | 4/5 |
| llamaparse-v2 | manual-samsung-ww90t | 20 | 0.0000 | 4/5 |
| llamaparse-v2 | manual-samsung-ww90t | 22 | 0.0000 | 1/1 |
| llamaparse-v2 | manual-samsung-ww90t | 30 | 0.0000 | 20/20 |
| llamaparse-v2 | manual-samsung-ww90t | 31 | 0.0000 | 20/20 |
| llamaparse-v2 | manual-samsung-ww90t | 34 | 0.0036 | 6/6 |
| llamaparse-v2 | manual-samsung-ww90t | 36 | 0.2054 | 8/16 |
| llamaparse-v2 | manual-samsung-ww90t | 44 | 0.0031 | 2/2 |
| llamaparse-v2 | manual-samsung-ww90t | 48 | 0.1495 | 0/4 |

## 같은 요청문으로 다시 재기 전에 정한 것

2026-12-28, 도구를 부르기 전에 적었다. 사용자 결정 (289).

- **까닭:** 시험 1의 표에는 요청문 v1로 읽은 것(luna · terra · claude-opus)과 요청문 없이 읽은 것(upstage-parse · azure-layout · llamaparse)이 섞여 있었다. 지어낸 줄 수는 요청문에 따라 달라질 수 있어, 줄 수 있는 도구에는 같은 글을 준다.
- 쪽과 정답 글, 세는 식은 시험 1과 같다. 한 번씩만 읽힌다.
- `terra-low-strict`: `terra-low`와 같고 요청문만 `read_page_v2`
- `luna-low-strict`: `luna-low`와 같고 요청문만 `read_page_v2`
- `llamaparse-strict`: `llamaparse`와 같은 설정에 `agentic_options.custom_prompt`로 `read_page_v2`의 글을 그대로 넣는다. 시험 2의 `llamaparse-v2`에 넣은 짧은 영어 요청문과 다른 글이다. 공식 문서는 요청문을 두세 문장으로 짧게 쓰라고 권하므로 이 도구에는 맞지 않는 모양일 수 있다
- `claude-opus-strict`: 채팅 Claude가 이 대화를 모르는 새 Claude(Opus 5.6) 넷에게 세 쪽씩 나눠 같은 PNG와 `read_page_v2`만 주고 한 번 읽힌 글을 받아 채점만 한다. 쪽당 시간과 비용은 비교하지 않는다. 35쪽을 맡은 Claude는 한 글자를 그림을 다시 열지 않고 고쳐 한 번 더 저장했다고 했다
- 이 절을 적기 전에 채팅 Claude가 `claude-opus-strict`만 먼저 채점했다: 값 178/178, 글자 오류 비율 0.0002, 후보 80줄은 모두 (라). 다른 셋의 결과는 아직 아무도 보지 않았다
- `upstage-parse`(Document Parse)와 `azure-layout`(prebuilt-layout)은 공식 API 문서의 요청 값에 요청문을 넣는 칸이 없다(2026-12-28 채팅 Claude 확인: https://console.upstage.ai/api/parse/document-parsing , https://learn.microsoft.com/en-us/rest/api/aiservices/document-models/analyze-document ). 그래서 다시 읽히지 않고 앞 결과를 그대로 둔다
- `gemini-hydrogen`은 하루 한도 때문에 이번에 넣지 않는다. 읽힌다면 12쪽을 처음부터 `read_page_v2`로 읽혀야 같은 조건이 된다
- 지어낸 글 세는 법은 "도구를 더 재기 전에 정한 것"과 같다. 나누는 것은 채팅 Claude가 한다
- **미리 아는 한계:** `read_page_v2`는 바로 이 12쪽에서 본 오류를 보고 고친 요청문이라, 처음 보는 쪽에서보다 좋게 나올 수 있다. 정답 글은 Claude가 만들어 Claude에게 유리할 수 있다. 한 번씩만 돌려서 v1과의 작은 차이는 요청문 덕분이라고 말할 수 없다

## 같은 요청문으로 다시 잰 결과(같은 12쪽)

| 도구 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 숫자 · 단위 | 코드 · 모델명 | 정답에 없는 줄 후보 | 쪽당 시간(ms) | 쪽당 비용(달러) |
|---|---|---|---|---|---|---|---|
| terra-low-strict | 0.0001 | 178/178 (100.0%) | 169/169 | 9/9 | 76 | 8510 | 0.0067577 |
| luna-low-strict | 0.0046 | 170/178 (95.5%) | 166/169 | 4/9 | 47 | 5073 | 0.0008535 |
| llamaparse-strict | 0.0088 | 166/178 (93.3%) | 162/169 | 4/9 | 22 | 7764 | 0.0000000 |
| claude-opus-strict | 0.0002 | 178/178 (100.0%) | 169/169 | 9/9 | 80 | - | - |

견주는 값(요청문이 다르거나 없던 앞 결과. 앞 절에서 옮겨 적음):

| 도구 | 요청문 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 | 정답에 없는 줄 후보 |
|---|---|---|---|---|
| terra-low | v1 | 0.0002 | 178/178 (100.0%) | 75 |
| luna-low | v1 | 0.0042 | 173/178 (97.2%) | 58 |
| llamaparse | 없음 | 0.0078 | 175/178 (98.3%) | 53 |
| claude-opus | v1 | 0.0001 | 178/178 (100.0%) | 80 |
| upstage-parse | 넣는 칸 없음 | 0.0017 | 170/178 (95.5%) | 28 |
| azure-layout | 넣는 칸 없음 | 0.0021 | 167/178 (93.8%) | 1 |

값마다 견준 것(같은 정답 값이 앞에서는 맞고 이번에는 틀렸으면 새로 틀림):

| 도구 | 앞 → 이번 맞음 | 새로 맞음 | 새로 틀림 | 새로 틀린 쪽 |
|---|---|---|---|---|
| terra-low(v1) → terra-low-strict | 178 → 178 | 0 | 0 | - |
| luna-low(v1) → luna-low-strict | 173 → 170 | 0 | 3 | WW90T 23쪽 2, 47쪽 1 |
| llamaparse(요청문 없음) → llamaparse-strict | 175 → 166 | 0 | 9 | WW90T 23쪽 7, 47쪽 2 |
| claude-opus(v1) → claude-opus-strict | 178 → 178 | 0 | 0 | - |

- 이번에 틀린 값은 모두 WW90T 23쪽과 47쪽에 있다(`luna-low-strict` 4 + 4, `llamaparse-strict` 8 + 4). 까닭은 확인하지 못했다. `llamaparse-strict`는 보통 글자로 바꾸기 전의 글로 다시 세어도 166/178이라, 바꾸는 규칙이 지운 것은 아니다.
- 글자 오류는 쪽마다 엇갈렸다. 고칠 글자 수로 `luna-low`는 WD90H25 79쪽 15 → 6, WW90T 23쪽 2 → 13이고, `llamaparse`는 WW90T 14쪽 10 → 0, 23쪽 2 → 13, 51쪽 1 → 25다.
- `claude-opus-strict`의 값은 채팅 Claude가 먼저 채점한 것(178/178, 0.0002, 후보 80줄)과 같다.
- LlamaParse는 `read_page_v2`의 글을 받아들였다. 확인용 한 장과 12쪽 모두 끝까지 읽었고, 쪽마다 13크레딧이 들었다.
- 못 읽은 쪽은 넷 모두 0이다. 멈춤이나 이어 읽기는 없었다.
- 응답에 적힌 모델 이름: `gpt-6.1-terra`, `gpt-6-luna`. LlamaParse는 단계(agentic)만 있고, `claude-opus-strict`는 받은 글이라 확인할 수 없다.
- 세 도구를 동시에 돌려서 쪽당 시간은 참고만 한다.
- 후보 줄은 아직 네 갈래로 나누지 않았다(채팅 Claude가 나눈다). 후보의 수는 지어낸 글의 수가 아니다.
  - (이어 적음, 2026-12-28) 채팅 Claude가 출력의 후보 줄을 원문 그림과 대조해 나눈 수다. 갈래의 뜻은 "비교 전에 정한 것"과 "도구를 더 재기 전에 정한 것"에 있다.

| 도구 | 후보 | (가) 지어낸 글 | (나) 잘못 읽은 글 | (다) 깨진 글 | (라) 빼는 것 | 원문 줄 안에 끼어든 설명(따로 셈) |
|---|---|---|---|---|---|---|
| terra-low-strict | 76 | 0 | 0 | 0 | 76 | 0 |
| luna-low-strict | 47 | 0 | 4 | 0 | 43 | 0 |
| llamaparse-strict | 22 | 6 | 5 | 3 | 8 | 5 |
| claude-opus-strict | 80 | 0 | 0 | 0 | 80 | 0 |

- 47쪽 표시창 코드 넷(DC · LC · FC · 4C) 가운데 바르게 읽은 수: terra 4, claude 4, upstage 2, llamaparse 2, luna 둘 1, azure 0. 더 막은 요청문에서는 terra 4, claude 4, luna 0, llamaparse 0(코드 칸이 모두 비었다).
- `luna-low-strict`의 (나) 4줄은 47쪽 표시창 코드 넷이다(dC를 dE, LC를 5E, FC를 5C, 4C를 4E로 읽음). 5C는 같은 설명서 48쪽에 있는 다른 코드(배수 점검)다. 값과 후보 줄 수에 나타나지 않는 오독도 있다: 51쪽 "모터는"을 "모델은", 79쪽 "무상수리 후에도"를 "무상수리 혜택에", "재설치"를 "세척시"로 적었다.
- **세는 식이 놓친 줄:** 후보 줄은 네 글자 이상만 세고, 값 맞음은 빠뜨린 값만 본다. 그래서 짧은 줄을 지어낸 것은 두 수치에 나타나지 않는다. 결과를 본 뒤 채팅 Claude가 비교 12쪽의 출력 열 벌(terra · luna · llamaparse · claude-opus의 앞 결과와 strict, upstage-parse, azure-layout)을 거꾸로 견줘 찾았다.
  - `terra-low-strict` 1줄: 23쪽 헹굼횟수 표시는 5회 · 3 · 2 · 1인데 "4"를 한 줄 더 적었다. `terra-low`(v1)에는 없다.
  - `llamaparse-strict` 4줄: 42쪽의 "아이콘" 네 줄. 앞의 `llamaparse` 2줄: 12쪽 그림 코드의 "end" 두 줄.
  - 더하면 지어낸 줄은 terra 0 → 1, luna 10 → 0, llamaparse 35 → 10, claude-opus 0 → 0이고, upstage-parse와 azure-layout은 0이다.
- 이 수를 본 뒤 사용자가 도구를 골랐다: [결정기록 051](../결정기록/051-설명서-읽는-도구-고르기.md)

쪽마다 값:

| 도구 | 문서 | 쪽 | 글자 오류 비율 | 숫자 · 코드 · 단위 맞음 |
|---|---|---|---|---|
| terra-low-strict | manual-samsung-ww90t | 5 | 0.0000 | 0/0 |
| terra-low-strict | manual-samsung-ww90t | 12 | 0.0000 | 13/13 |
| terra-low-strict | manual-samsung-ww90t | 14 | 0.0000 | 0/0 |
| terra-low-strict | manual-samsung-ww90t | 23 | 0.0025 | 22/22 |
| terra-low-strict | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| terra-low-strict | manual-samsung-ww90t | 35 | 0.0000 | 20/20 |
| terra-low-strict | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| terra-low-strict | manual-samsung-ww90t | 46 | 0.0000 | 5/5 |
| terra-low-strict | manual-samsung-ww90t | 47 | 0.0000 | 10/10 |
| terra-low-strict | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| terra-low-strict | manual-samsung-ww90t | 51 | 0.0000 | 22/22 |
| terra-low-strict | manual-samsung-wd90h25 | 79 | 0.0000 | 42/42 |
| luna-low-strict | manual-samsung-ww90t | 5 | 0.0012 | 0/0 |
| luna-low-strict | manual-samsung-ww90t | 12 | 0.0000 | 13/13 |
| luna-low-strict | manual-samsung-ww90t | 14 | 0.0044 | 0/0 |
| luna-low-strict | manual-samsung-ww90t | 23 | 0.0327 | 18/22 |
| luna-low-strict | manual-samsung-ww90t | 33 | 0.0023 | 10/10 |
| luna-low-strict | manual-samsung-ww90t | 35 | 0.0000 | 20/20 |
| luna-low-strict | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| luna-low-strict | manual-samsung-ww90t | 46 | 0.0040 | 5/5 |
| luna-low-strict | manual-samsung-ww90t | 47 | 0.0170 | 6/10 |
| luna-low-strict | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| luna-low-strict | manual-samsung-ww90t | 51 | 0.0021 | 22/22 |
| luna-low-strict | manual-samsung-wd90h25 | 79 | 0.0029 | 42/42 |
| llamaparse-strict | manual-samsung-ww90t | 5 | 0.0000 | 0/0 |
| llamaparse-strict | manual-samsung-ww90t | 12 | 0.0000 | 13/13 |
| llamaparse-strict | manual-samsung-ww90t | 14 | 0.0000 | 0/0 |
| llamaparse-strict | manual-samsung-ww90t | 23 | 0.0327 | 14/22 |
| llamaparse-strict | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| llamaparse-strict | manual-samsung-ww90t | 35 | 0.0000 | 20/20 |
| llamaparse-strict | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| llamaparse-strict | manual-samsung-ww90t | 46 | 0.0013 | 5/5 |
| llamaparse-strict | manual-samsung-ww90t | 47 | 0.0149 | 6/10 |
| llamaparse-strict | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| llamaparse-strict | manual-samsung-ww90t | 51 | 0.0179 | 22/22 |
| llamaparse-strict | manual-samsung-wd90h25 | 79 | 0.0121 | 42/42 |
| claude-opus-strict | manual-samsung-ww90t | 5 | 0.0000 | 0/0 |
| claude-opus-strict | manual-samsung-ww90t | 12 | 0.0000 | 13/13 |
| claude-opus-strict | manual-samsung-ww90t | 14 | 0.0000 | 0/0 |
| claude-opus-strict | manual-samsung-ww90t | 23 | 0.0025 | 22/22 |
| claude-opus-strict | manual-samsung-ww90t | 33 | 0.0000 | 10/10 |
| claude-opus-strict | manual-samsung-ww90t | 35 | 0.0021 | 20/20 |
| claude-opus-strict | manual-samsung-ww90t | 42 | 0.0000 | 4/4 |
| claude-opus-strict | manual-samsung-ww90t | 46 | 0.0000 | 5/5 |
| claude-opus-strict | manual-samsung-ww90t | 47 | 0.0000 | 10/10 |
| claude-opus-strict | manual-samsung-ww90t | 49 | 0.0000 | 30/30 |
| claude-opus-strict | manual-samsung-ww90t | 51 | 0.0000 | 22/22 |
| claude-opus-strict | manual-samsung-wd90h25 | 79 | 0.0000 | 42/42 |

## 새 모델 WW90T: 적재하기 전에 정한 것

2026-12-28, 운영 데이터베이스에 넣기 전에 적었다. 기준은 설계 6-2절과 [결정기록 050](../결정기록/050-설명서-읽기-도구와-1단계-기준.md) 그대로다.

- **질문 파일:** 사용자가 확정한 것((276))을 바이트 그대로 넣었고 고치지 않는다.

| 파일 | SHA-256 |
|---|---|
| `evaluation/phase2/washer-samsung-ww90t-confirm.csv`(확인 10개) | `950e1fd6f4e7ceb15810086c94039a12174d38a0f7234d5a8d425d15ec1075db` |
| `evaluation/photo_trap_v42.csv`(함정 5개) | `1cefeaba03c6693ae6d67ec29e482945959c00a45c2b9f3b7784224be3a10b8b` |

- **기준:** 확인 10개는 정답 8 이상 · 환각 0, 함정 5개는 환각 0. 경계 판정은 나쁜 쪽으로도 세어 둘 다 넘어야 한다(`add_model verdict`의 규칙).
- **묻는 법:** 운영과 같은 답변 경로로 질문마다 한 번씩만 묻고, 다시 돌리지 않는다. 오류가 나면 그 도구의 규칙대로 멈춘다.
- **판정 전에 하지 않는 것:** 정답 수 · 못 찾은 수 · 환각 수를 세지도 보고하지도 않는다.
- **예시 질문 2개:** 기준에 넣지 않는다. 근거가 나오지 않은 예시가 있으면 다른 문장으로 바꾸지 않고 보고한다.
