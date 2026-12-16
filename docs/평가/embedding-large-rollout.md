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
| E0: 미리보기 배포 확인(`/api/ask?debug=true` small·large 각 1번) | 약 0.00078(2답 × 0.00039) | 약 0.00091(응답 토큰 수로 `stage2.cost_usd`: small 3,181·245 → 0.0004406 · large 3,356·263 → 0.0004671, 합 0.0009077 + 질문 임베딩 글자 수 추정 0.0000023: 15글자 × (2e-8 + 1.3e-7). 예상보다 약 0.00013 많음. 청구 화면은 확인하지 못함) | 통과(`check_budget([A, B, C, D1, D2], 0.00078, cap_usd=0.5)` → True, 실행 전 2026-12-16 10:25) | 2026-12-16, `search_bundle`이 small `None`·large `"emb_large"`인지 |
| E: 미리보기 시간 측정(기준 1, 364답 = r1·r2) | 약 0.142(364답 × 0.00039 = 0.14196) | 약 0.1410654(결과 CSV 6개 `cost_usd` 합 0.1404226: test r1 0.0214669 · r2 0.0209133 · q30 r1 0.0231354 · r2 0.0226064 · fu r1 0.0258832 · r2 0.0264174, 364행 + 질문 임베딩 글자 수 추정 0.0006428: small 4,234글자 × 2e-8 · large 4,293글자 × 1.3e-7(fu는 고쳐 쓴 질문 글자 수)). 적히지 않은 것: 깨우기 8답(회차마다 방법별 2, 결과에서 뺌, 설계 단가로 어림 8 × 0.00039 = 0.00312), fu 질문 고쳐 쓰기 호출 파일마다 34번의 토큰(결과 CSV에 칸이 없음, 확인하지 못함). A~E 누적(적힌 것) 약 0.1815945, 남은 잔액 추정 약 US$2.015(2.20 − 0.1815945 − 깨우기 어림 0.00312, 고쳐 쓰기 토큰 뺌). 청구 화면은 확인하지 못함 | 통과(`check_budget([A, B, C, D1, D2, E0], 0.142, cap_usd=0.5)` → True, 실행 전 2026-12-16 10:25) | `preview_time` small `pyeobom-lsir1ppsf` · large `pyeobom-aqoqius9i`(변수 넣은 뒤 배포) |

## D 판정 대응표 해시(판정 전 커밋, 2026-12-05)

방법 이름을 가린 판정지의 대응표(답 번호 → 방법·회차)는 판정이 끝난 뒤 공개한다. 판정 전에 해시만 커밋해 판정 뒤 바꾸지 않았음을 보인다. 판정지·대응표는 git 밖(`measure/out/`), 결과 CSV·settings와 대응표는 판정이 끝난 뒤 함께 커밋한다.

| 판정지 | 만든 명령 | 대응표 | 대응표 SHA-256(저장소 내용 LF 기준) |
| --- | --- | --- | --- |
| 남은 사람 문장(12문장, 함정 2 · 답 번호 39) | `python -m measure.stage2 <heldout r1> <heldout r2> --blind --label emb-rollout-heldout` | `measure/out/emb-rollout-heldout-blind-key.json` | `897e3bfde2fdda648ed5b2e3ab42cfefeef23c50bc7e0b91c3efc9d1d2183f7a` |
| FX21 확인 질문(10문장 · 답 번호 33) | `python -m measure.stage2 <fx21 r1> <fx21 r2> --blind --label emb-rollout-fx21` | `measure/out/emb-rollout-fx21-blind-key.json` | `f5e671191e3ad96c606f89a9691adb2ad69b3476efde64c2c111380b06baaab0` |

- 대응표 파일은 Windows에서 CRLF로 쓰임(줄 끝 289개·241개가 모두 CRLF, 따로 떨어진 CR 없음). 파일 바이트 그대로의 SHA-256은 heldout `36897f9779938300ce4df2dc3ab9995451582082c38039b2df089979c11f42f7` · fx21 `51c8ddef05870bf9acbd075e4271be8fd2cf4f2662be6f88586787b4f190c56a`(2026-11-24 v1.97 대응표 해시 덧붙임과 같은 사정)
- 결과 CSV: `evaluation/results/emb-rollout-heldout-r1-2026-12-05.csv`·`r2`(각 24행), `evaluation/results/emb-rollout-fx21-r1-2026-12-05.csv`·`r2`(각 20행), 오류 행 0

## D 판정 파일(판정 끝 2026-12-16)

판정은 사용자가 모두 했다(AI 판정 0). 판정 파일은 git 밖(`docs/Claude outputs/v22-judge/`)에 두고 SHA-256만 적는다(파일 바이트 그대로).

| 판정 파일 | 판정 번호 수 | SHA-256 |
| --- | --- | --- |
| `emb-rollout-heldout-verdicts.txt` | 39 | `26e1cfc21213a7dc10b8305bbb96448578273b7ba1dd347c5085f7661bfc0c05` |
| `emb-rollout-fx21-verdicts.txt` | 33 | `f442a8e301c7c662d60da96ab719bd3462085ec487765cef20f0cc6e786d0c8c` |

- `read_verdicts` 39·33, `attach_verdicts`로 결과 CSV 네 개(heldout 48행 · fx21 40행)의 모든 행에 판정이 붙음(빠진 행 0). 판정별 수·세 갈래는 Step 13 `decide`에서 센다

## 다음 후보

- Gemini 임베딩(gemini-embedding-001 · gemini-embedding-2): v2.2에 넣지 않고 다음 후보로만 둔다(사용자 결정 (230), 3차 전 일정(되묻기·OCR)을 보고 다시 판단). 하게 되면 별도 설계·측정으로, 조건은 유료 등급만(무료 등급은 v1.96 설계 4절 E 사용자 결정으로 뺌) · AI 문장은 Gemini가 아닌 AI나 사람 문장만(같은 회사 쪽 편향, 설계 6절 기준 4a와 같은 이유) · 서버 시간 다시 측정(질문 임베딩과 답변 회사가 달라짐)
