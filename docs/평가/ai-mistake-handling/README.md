# AI 실수 다루는 방법 — 시험 자료

설계 `docs/superpowers/specs/2026-12-03-ai-mistake-handling-design.md` 2.1절의 숫자(실수 기록 세기)는 이 폴더의 `categories-231.csv`에서 나왔다. 2.2절의 시험은 기준 v1~v5에 정한 대로 채팅 Claude가 버리는 스크립트로 돌렸고, 그 스크립트와 출력은 저장소에 넣지 않았다(push 전 점검 되짚어 시험은 계획 Task 1 Step 5에서 새 스크립트로 다시 센다). 계획은 `docs/superpowers/plans/2026-12-04-ai-mistake-handling-plan.md`, 결정은 결정기록 045.

- 받은 곳: 채팅 Claude가 만든 파일을 사용자가 zip으로 전달(2026-12-04, 계획 Task 0). 파일 이름은 영문으로 바꿨고 내용은 받은 그대로다(계획 부록 B 13)
- 상태: 갈래는 채팅 Claude 혼자 붙였고, 무작위 30줄 사람 확인 전이다

## 파일

| 파일 | 무엇인가 | SHA-256 |
|---|---|---|
| `criteria-v1.md` | 세는 기준 v1. 시험 전에 고정해 사용자에게 보낸 것 | `a3891796f3aef1cc728ea7e15f86063546292515a0f9a7ed39dbc82cccf2aeb8` |
| `criteria-v2-compare.md` | 세 번째 후보 비교 시험 기준 v2. 시험 전에 고정해 사용자에게 보낸 것 | `d983f784eac18350068371b538c15395f0691f13832a5c2e259f981b42fddfac` |
| `criteria-v3-compare.md` | 2번 자리 비교 시험 기준 v3. 시험 전에 고정해 사용자에게 보낸 것 | `490537064e1502f7ab05dc2b98c5afb84dc9d1977bf0ef6f7010d81dfc265a1e` |
| `criteria-v4-compare.md` | 2번 만드는 방법 비교 시험 기준 v4. 시험 전에 고정해 사용자에게 보낸 것 | `aebde612e5045e7b65d5eccf8702af6b223403f081b8e05aa905c34e8f5b713e` |
| `criteria-v5-extra.md` | 추가 시험 기준 v5. 시험 전에 고정해 사용자에게 보낸 것 | `4c362e8bbb8e709498baca0ddec26d2d34b75fe5b2ecb72410d0d55c84048b89` |
| `categories.md` | 갈래 정의(건수를 내기 전에 고정) | `ab4643b66e36ee40ae64db0d07319452e9d664a5c51465ba0a0c6425575a45f6` |
| `categories-231.csv` | `docs/AI-실수-기록.md`(main 718629c)의 한 줄 기록 231줄에 갈래를 붙인 것 | `f73330270db36254c12fb588648d3e1cbe450f48af3ad13c6293f8ecd8ca6b85` |

- 해시는 저장소에 들어간 내용 기준이다. `.md`는 `.gitattributes`로 줄 끝을 LF로 고정했고, CSV는 받은 그대로(CRLF·BOM) 두려고 `-text`로 했다
- 확인: `git show :<경로> | sha256sum`
