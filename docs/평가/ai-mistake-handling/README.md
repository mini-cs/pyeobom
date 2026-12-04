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
| `geungeo-skill.md` | 채팅 쪽 스킬 "근거 붙이기"(내부 이름 `geungeo-butigi`)의 사본. 사용자가 전달한 것을 바이트 그대로(끝 줄바꿈 없음) | `716dd1d520d740d469e1805b9586df6e18ef88c3539b1a5033f0670794d545f6` |

- 해시는 저장소에 들어간 내용 기준이다. `.md`는 `.gitattributes`로 줄 끝을 LF로 고정했고, CSV는 받은 그대로(CRLF·BOM) 두려고 `-text`로 했다
- 확인: `git show :<경로> | sha256sum`

## 효과 보기 (설계 8절)

- 기간: 시작 = PR #126 병합 시각 2026-12-04 19:35:40 +0900(그 뒤 기록만 셈), 끝 = 2026-12-18
- ① 훅·CI가 막은 횟수와 오탐
  - 훅: `measure/out/hook-log/pre_push.tsv`(git 밖)에서 기간 안 줄 중 둘째 칸이 0이 아닌 줄(1 걸림 · 2 오류로 나눠 셈). 훅 자체가 막은 경우(작업 폴더·저장소를 못 찾음, 훅 오류)는 로그에 남지 않으므로 개발일지에 적은 것을 셈
  - CI: `gh run list --workflow push-check.yml --status failure` 중 기간 안 실행
  - 오탐 = 막힌 뒤 사용자가 그대로 올려도 된다고 한 것(승인 목록에 더한 줄 + 개발일지에 적은 그 밖의 경우)
  - 판정: 오탐이 막은 횟수의 20%를 넘으면 패턴을 다시 본다
- ② 스킬 표시 줄 `근거 붙이기: 찾은 곳 N · 센 것 N`의 수(채팅 Claude가 대화 검색으로 셈, 검색이 다 보여 주지 않을 수 있음)
- ③ 같은 기간 `docs/AI-실수-기록.md`의 세 갈래(push 점검 관련 지시 · 세기 · 확인 없이 단정) 건수(기록만, 2차와 비교하지 않음)
- 무작위 30줄 사람 확인은 아직(사용자 표시 뒤)
