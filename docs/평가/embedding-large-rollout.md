# 임베딩 large 깊게 측정(v2.2)

## 정리

측정이 끝나면 채움

## 측정 전 결정

- [결정기록 046](../결정기록/046-임베딩-large-깊게-측정-전-결정.md)

## 장부 (상한 0.5달러)

운영용 OpenAI 잔액 US$2.20(사용자 화면 2026-12-04, 자동 충전 꺼짐). 실행 전에 행을 적고 `check_budget(rows, new, cap_usd=0.5)`을 통과한 뒤 실행한다.

| 단계 | 예상(달러) | 실제(달러) | check_budget | 비고 |
| --- | --- | --- | --- | --- |
| A: FX21 실험 조각 large 임베딩(106조각) | 약 0.0077(`estimate-fx21`: 58,882글자 × 1.3e-7 = 0.007655) | 약 0.007655(글자 수 추정: `add-fx21` 106행, 임베딩 응답의 토큰 수는 남기지 않음. 청구 화면은 확인하지 못함) | 통과(`check_budget([], 0.0077, cap_usd=0.5)` → True, 실행 전 2026-12-05 12:17) | `bundle_chunks`의 `emb_large`에 FX21 행만 더함(결정기록 046 명시적 예외 1), 운영 chunks는 건드리지 않음. 실행 뒤 `verify-fx21` 대조 0, `estimate-fx21` 남은 조각 0, `emb_large` 실행 뒤 438행(읽기 조회, 실행 전은 따로 세지 않음 — 438 − 106 = 332로 11/23 기록과 같음) |
| B: AI 문장 시험(기준 4a) 질문 임베딩(small·large) | 약 0.00053(개발용 21 · v1.97 확인용 30 · AI 열린 66의 질문 3,511글자 × (1.3e-7 + 2e-8) = 0.00052665, 함정까지 셈) | 약 0.00052665 이하(글자 수 추정은 함정까지 117문장으로 셈, 결과 CSV는 함정을 뺀 사람 46·AI 63행 × 2벌. 임베딩 응답의 토큰 수는 남기지 않음. 청구 화면은 확인하지 못함) | 통과(`check_budget([A], 0.00053, cap_usd=0.5)` → True, 실행 전 2026-12-05 22:16) | `ai-test`, 결과는 `measure/out/emb-rollout/ai-test/`(git 밖) |
| C: 방향 확인(기준 4b) 질문 임베딩(small·large) | 약 0.000079(AI FX21 18의 질문 526글자 × (1.3e-7 + 2e-8) = 0.0000789) | 약 0.0000789(글자 수 추정: 질문 18개를 두 벌에서 검색, 결과 CSV 18행 × 2벌. 임베딩 응답의 토큰 수는 남기지 않음. 청구 화면은 확인하지 못함) | 통과(`check_budget([A, B], 0.000079, cap_usd=0.5)` → True, 실행 전 2026-12-05 22:16) | `ai-direction`, 결과는 `measure/out/emb-rollout/ai-direction/`(git 밖) |
| D1: 남은 사람 문장 로컬 답변(12문장 × 2벌 × 2회) | 약 0.019(48답 × 0.00039(설계 8절 답당 단가, 질문 임베딩 포함) = 0.01872) | 약 0.0171982(결과 CSV 2개 `cost_usd` 합 0.0170824: 운영 0.0081077 · large 0.0089747 + 질문 임베딩 글자 수 추정 0.0001158: small 772글자 × 2e-8 · large 772글자 × 1.3e-7, 규칙으로 막힌 행 0. 청구 화면은 확인하지 못함) | 통과(`check_budget([A, B, C], 0.019, cap_usd=0.5)` → True, 실행 전 2026-12-05 22:35) | `stage2` `emb-rollout-heldout-r1`·`r2` |
| D2: FX21 확인 질문 로컬 답변(10문장 × 2벌 × 2회) | 약 0.016(40답 × 0.00039 = 0.0156) | 약 0.0141603(결과 CSV 2개 `cost_usd` 합 0.0140991: 운영 0.0067071 · large 0.0073920 + 질문 임베딩 글자 수 추정 0.0000612: small 408글자 × 2e-8 · large 408글자 × 1.3e-7, 규칙으로 막힌 행 0). A~D2 누적 약 0.0396191, 남은 잔액 추정 약 US$2.16(2.20 − 0.0396). 청구 화면은 확인하지 못함 | 통과(`check_budget([A, B, C, D1], 0.016, cap_usd=0.5)` → True, 실행 전 2026-12-05 22:35) | `stage2` `emb-rollout-fx21-r1`·`r2` |

## D 판정 대응표 해시(판정 전 커밋, 2026-12-05)

방법 이름을 가린 판정지의 대응표(답 번호 → 방법·회차)는 판정이 끝난 뒤 공개한다. 판정 전에 해시만 커밋해 판정 뒤 바꾸지 않았음을 보인다. 판정지·대응표는 git 밖(`measure/out/`), 결과 CSV·settings와 대응표는 판정이 끝난 뒤 함께 커밋한다.

| 판정지 | 만든 명령 | 대응표 | 대응표 SHA-256(저장소 내용 LF 기준) |
| --- | --- | --- | --- |
| 남은 사람 문장(12문장, 함정 2 · 답 번호 39) | `python -m measure.stage2 <heldout r1> <heldout r2> --blind --label emb-rollout-heldout` | `measure/out/emb-rollout-heldout-blind-key.json` | `897e3bfde2fdda648ed5b2e3ab42cfefeef23c50bc7e0b91c3efc9d1d2183f7a` |
| FX21 확인 질문(10문장 · 답 번호 33) | `python -m measure.stage2 <fx21 r1> <fx21 r2> --blind --label emb-rollout-fx21` | `measure/out/emb-rollout-fx21-blind-key.json` | `f5e671191e3ad96c606f89a9691adb2ad69b3476efde64c2c111380b06baaab0` |

- 대응표 파일은 Windows에서 CRLF로 쓰임(줄 끝 289개·241개가 모두 CRLF, 따로 떨어진 CR 없음). 파일 바이트 그대로의 SHA-256은 heldout `36897f9779938300ce4df2dc3ab9995451582082c38039b2df089979c11f42f7` · fx21 `51c8ddef05870bf9acbd075e4271be8fd2cf4f2662be6f88586787b4f190c56a`(2026-11-24 v1.97 대응표 해시 덧붙임과 같은 사정)
- 결과 CSV: `evaluation/results/emb-rollout-heldout-r1-2026-12-05.csv`·`r2`(각 24행), `evaluation/results/emb-rollout-fx21-r1-2026-12-05.csv`·`r2`(각 20행), 오류 행 0

## 다음 후보

- Gemini 임베딩(gemini-embedding-001 · gemini-embedding-2): v2.2에 넣지 않고 다음 후보로만 둔다(사용자 결정 (230), 3차 전 일정(되묻기·OCR)을 보고 다시 판단). 하게 되면 별도 설계·측정으로, 조건은 유료 등급만(무료 등급은 v1.96 설계 4절 E 사용자 결정으로 뺌) · AI 문장은 Gemini가 아닌 AI나 사람 문장만(같은 회사 쪽 편향, 설계 6절 기준 4a와 같은 이유) · 서버 시간 다시 측정(질문 임베딩과 답변 회사가 달라짐)
