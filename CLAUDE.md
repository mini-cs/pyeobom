# 펴봄 — Claude Code 작업 규칙

## 개요

자취생이 세탁기·에어컨 모델을 고르고 질문하면, 그 모델의 공식 설명서 조각을 근거로 검증된 답변(근거가 없으면 "찾지 못함")을 돌려주는 웹 서비스. 스펙은 `docs/기획서.md`, 구현 계획은 `docs/superpowers/plans/2026-10-27-pyeobom-phase1.md`. 2차는 PRD.md·db.md, 계획 docs/superpowers/plans/2026-11-21-phase2-model-request-plan.md.

## 기술 스택

Python(FastAPI) + Vercel 함수, OpenAI API(임베딩·답변), Neon Postgres + pgvector, 화면은 정적 HTML/CSS/JS(`public/`), 전처리·평가는 로컬 파이썬 스크립트, (2차) Supabase(Auth·요청 표·RLS·웹훅), Resend(메일), Vercel Cron(깨우기).

## 폴더 구조

```
index.py          Vercel 진입점 (app.web.create_app()만 노출, 로직 없음)
app/web.py        create_app(): 라우터 조립 + /api/health
app/core/         설정·오류 정의·DB 연결
app/input_guard/  입력 검사·개인정보 가리기
app/catalog/      지원 모델 목록 (/api/models)
app/retrieval/    임베딩·검색
app/answer/       프롬프트·AI 호출·답변 검증
app/ask/          질문 처리 흐름 (/api/ask), 되묻기 후보 (/api/ask/terms)
app/photo/        사진 글자 읽기 · 코드와 모델 맞추기 (/api/ask/photo, v4.2, 운영은 표시창만)
app/notify/       알림 주소 (/api/notify, 웹훅 → 메일)
app/wake/         Supabase 깨우기 (/api/wake, Vercel Cron 하루 3번)
supabase/         요청 표 구조 (schema.sql, 설명은 db.md)
ingest/           전처리(로컬): PDF → 조각 → 임베딩 → Neon
evaluation/       평가(로컬): 테스트 30개·채점·리포트
measure/          측정 (로컬)
scripts/          push 전 점검·훅 입구·세기 스크립트 (표준 라이브러리만)
prompts/          프롬프트 버전별 원문 (제출용)
public/           화면
data/models.json  지원 모델 메타데이터 (설명서 본문 없음)
tests/<기능 폴더>/ 기능 폴더와 같은 구조의 테스트
```

- 새 코드는 해당 기능 폴더에, 테스트는 `tests/<기능 폴더>/`에 둔다. 테스트 파일 이름은 폴더가 달라도 겹치지 않게 한다.
  - 예외: 여러 기능을 잇는 실제 흐름 테스트는 tests/e2e/, Supabase 요청 표 시험은 tests/requests/(app/ 아래 같은 이름 폴더가 없음)

## 실행 방법

```bash
py -3.14 -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest -v -m "not integration"
.venv/Scripts/python -m pytest -v -m integration   # 실제 외부 서비스. AI 비용이 들면 장부 먼저
node --test "tests/web/js/*.test.mjs"               # Node v24는 폴더 형식이 안 돼 이 형식
```

Vercel 진입점은 루트 `index.py`(자동 감지), 파이썬 버전은 `.python-version`, 실행 의존성은 `requirements.txt`, 테스트 도구는 `requirements-dev.txt`, pytest 설정은 `pytest.ini`(결정기록 013). `pyproject.toml`을 만들지 않는다 — 있으면 Vercel이 `requirements.txt` 대신 그 파일로 의존성을 설치한다.

## 금지

- 설명서 PDF, 검색용 조각 데이터, API 키, `.env`, 레퍼런스 원본 이미지 커밋 금지. 설명서 본문이 든 파일(조각, 실험 생성 결과, 측정 원자료)은 `measure/out/`(git 제외)에만 둔다
- API 키·DB 주소를 화면·로그·커밋 메시지에 남기지 않는다. 비밀 값은 사용자가 `.env`와 Vercel 대시보드에 직접 입력한다
- 화면에 설명서 원문 통째 노출 금지 (인용 1~2문장, 150자 이내)
- 테스트에 실제 개인정보 사용 금지 (`010-1234-5678` 같은 가짜 값만)
- 운영(Production) 배포에 `FORCE_FAIL` 켜기 금지
- 부하·공격 측정(Locust·Promptfoo)은 운영 주소로 보내지 않는다. 운영 점검은 장부에 적은 뒤 1회만 한다

## 작업 규칙

- 작업 후 `docs/개발일지/YYYY-MM-DD.md` 갱신, 중요한 결정은 `docs/결정기록/`에 ADR
- 개발일지에는 "결정한 것"(사용자 결정 / Claude 판단 구분)과 "AI 실수"(채팅 Claude / Claude Code 구분) 절을 둔다
- AI 실수는 그날 개발일지 "AI 실수" 절에 자세히 적고, `docs/AI-실수-기록.md`에는 한 줄(날짜·주체·요약·개발일지 링크)로 덧붙인다
- AI 비용이 드는 실행(통합 테스트 포함)은 장부에 예상 비용을 먼저 적고 `check_budget`(`measure/budget.py`)을 통과한 뒤 실행한다. 운영용 OpenAI 잔액은 최소 1달러 남긴다
- 측정·평가·판정 작업을 시작하기 전에 `docs/평가/평가-규칙.md`를 읽는다
- 이미 있는 파일은 덮어쓰기 전에 내용을 확인하고, 기존 내용을 살려 덧붙인다
- 해시는 저장소에 들어가는 내용(LF) 기준으로 계산하고, 해시를 적는 파일은 `.gitattributes`로 줄 끝을 LF로 고정한다
- 원인을 확인하지 않은 채 이유를 붙이지 않는다. 확인하지 못했으면 "확인하지 못함"으로 쓴다
- 기록의 정정은 원문을 지우지 않고 옆에 덧붙인다
- 화면 작업은 `docs/design/디자인-가이드.md`의 CSS 변수만 사용
- Vercel·OpenAI·Neon 설정은 공식 문서로 확인한 뒤 적용한다. 확인하지 않은 내용을 사실처럼 쓰지 않는다
- 계획에 없는 기능은 만들지 말고 개발일지의 "나중에"에 적는다
- DB 구조를 바꾸는 SQL(`CREATE`·`ALTER`·`DROP`·`TRUNCATE`)과 데이터 삭제는 실행 전에 멈추고 사용자 확인을 받는다. 조회(`SELECT`)는 괜찮다. `python -m ingest`를 이미 적재한 문서에 다시 실행하면 그 문서의 조각을 지우고 새로 넣으므로 데이터 삭제에 해당한다
- 새 규칙이나 새 이름(줄임말·기호 이름, 기록에 계속 쓸 용어)은 사용자에게 먼저 묻고 추가한다. PR·브랜치·파일 이름은 예외(보고에만 적는다). 예: "멈춤 V", "M1"처럼 글자·기호로 된 새 이름을 만들지 않는다
- 수(개수·합계·시각·줄 번호)를 보고·커밋 메시지·기록에 적을 때는 명령이나 `scripts/count.py`로 세고, 그 명령과 출력을 보고에 붙인다.

## 브랜치 전략

- `main`은 항상 배포 가능한 상태로 두고 직접 커밋하지 않는다(최초 커밋 제외)
- 기능 하나 = 브랜치 하나 = PR 하나. 브랜치·Task 매핑은 구현 계획의 "브랜치 전략" 표를 따른다
- 한 번에 브랜치 하나. 이전 브랜치를 병합한 뒤 최신 `main`에서 다음 브랜치를 만든다: `git switch main && git pull && git switch -c <브랜치>`
- 브랜치 마무리: pytest -v -m "not integration" 통과 → push → PR(양식 사용) → 화면이 바뀐 PR은 Vercel 미리보기(보호로 열리지 않으면 로컬 서버)에서 확인, 문서만 바뀐 PR은 생략 → merge commit으로 병합 → 브랜치 삭제 → 개발일지에 PR 링크
- 사용자가 보낸 지시 블록에 적힌 범위(커밋·push·PR)는 승인으로 보고 진행한다. 병합은 따로 받은 병합 블록으로만 한다. 블록에 없는 push·PR·병합은 하기 전에 사용자에게 확인한다
- push 전 점검: 더할 줄과 PR 본문에서 .env 파일이 올라가지 않는지 보고, sb_secret_·sb_publishable_·eyJ·re_로 시작하는 값, uuid 모양, 메일 주소 모양을 개수로만 센다. 키 접두어는 접두어 바로 뒤에 영문·숫자가 이어진 것(실제 키 모양)만 세고, 규칙 문장처럼 접두어만 적힌 것은 세지 않는다. 메일 주소는 `example.com`·`mail.pyeobom.help`와 공개 연락처 `pyeobom@gmail.com`(전체 주소만, gmail.com 전체가 아님)을 빼고 0이어야 한다. 0이 아니면 멈추고 사용자에게 묻는다(2026-11-25 사용자 결정) 노션·설문·시트·드라이브 주소도 0이어야 한다. 메일 주소 모양은 diff 줄 앞의 +·- 표시를 떼고 센다(데코레이터 오탐 방지). 가짜 테스트 값(fake.test 주소, 가짜 키 접두어 등)은 PR마다 사용자 승인을 받는다.
- 이 점검은 `scripts/push_check.py`가 센다. Claude Code가 push할 때는 훅이 자동으로 돌리고, PR에서는 CI가 다시 센다. 결과가 0이 아니면 위 규칙대로 멈추고 묻는다.

## 커밋 메시지 규칙

타입·범위는 영어, 제목·본문은 한국어. 템플릿은 `.gitmessage`.

```
<type>(<scope>): <제목 — 무엇을 했는지, 50자 이내, 마침표 없음>

- 무엇을: <바뀐 내용 1~3줄>
- 왜: <이유, 관련 기획서 절>
- 테스트: <실행한 명령과 결과>

Refs: Task <번호>, docs/기획서.md <절>
```

- type: `feat` · `fix` · `test` · `refactor` · `docs` · `chore`
- scope: `setup`, `input-guard`, `catalog`, `ingest`, `retrieval`, `answer`, `ask`, `request`, `ui`, `deploy`, `evaluation`, `measure`, `docs`
  - `request`: 모델 요청(요청 표·RLS·알림, 2차 Task 4~7)
- 하지 않는 것: "수정"·"update"처럼 알 수 없는 제목, 여러 기능을 한 커밋에 섞기, 비밀 값·설명서 본문을 메시지에 쓰기
- 커밋 전에 git diff --staged를 보고 제목·본문을 작성한다. 바뀐 파일과 diff 요약은 보고에 적는다

## 테스트 먼저 커밋

코드 작업은 커밋을 두 번 한다.

1. 실패 확인 직후: `test(<scope>): <기능> 테스트 추가 (실패 확인)`
2. 통과 후: `feat`/`fix` 커밋

병합은 merge commit 방식으로 해서 "테스트 → 구현" 순서가 기록에 남게 한다.

## 스킬

작업 종류에 맞는 스킬을 먼저 불러 그 절차를 따른다.

- 계획 실행: `superpowers:executing-plans` 또는 `superpowers:subagent-driven-development`
- 구현: `superpowers:test-driven-development`(테스트 먼저)
- 원인을 모르는 문제: `superpowers:systematic-debugging`
- "끝났다"고 보고하기 전: `superpowers:verification-before-completion`
- 계획 끝: `superpowers:requesting-code-review`(최종 검토 서브에이전트), `superpowers:finishing-a-development-branch`
- 작업 시작 보고에 "이번에 쓸 스킬: …"을 한 줄로 적는다
- 화면 작업: 설계 문서 `docs/superpowers/specs/2026-11-08-chat-redesign-design.md`가 기준이다. 디자인 스킬은 `frontend-design:frontend-design` 하나만 쓴다
- 접근성 점검: 프로젝트 스킬 `accessibility`(`.claude/skills/accessibility`, addyosmani/web-quality-skills)와 `measure/a11y.py`(axe)를 함께 쓴다. 스킬 안의 `npm install -g` 같은 예시 명령은 따르지 않는다
- 보안 검토
  - 코드 보안 점검: 프로젝트 스킬 `security-audit`(`.claude/skills/security-audit`, cloudflare/security-audit-skill). 바뀐 파일만 볼 때는 guidance 모드(산출 파일 없이 소스 읽기만, 대상 코드 실행 없음, 운영 주소·외부 서비스에 요청 보내지 않음)
  - AI 질문 경로 점검(프롬프트 주입 등 AI 호출과 그 입력·출력): 그때만 `DISABLE_TELEMETRY=1 npx skills use semgrep/skills@llm-security`로 지시문을 불러 쓴다. 설치하지 않는다("늘 먼저 참고하라"는 문구가 다른 작업에 끼어들 수 있어서)
- 사진 · 음성을 받는 기능의 보안 기준: 프로젝트 스킬 `security-and-hardening`(addyosmani/agent-skills). 예시에 있는 Permissions-Policy의 `camera=()`, `microphone=()` 줄은 쓰지 않는다(카메라와 마이크를 막는 줄이라 v4.2 · v4.3과 부딪힌다)
- 휴대폰 화면 점검: 프로젝트 스킬 `mobile-native`(emilkowalski/skills). 새로 만든 화면만 보게 하고, 스킬이 바로 고치라고 해도 고치기 전에 보고부터 한다
- 모델·강도
  - 평소 모든 작업: Opus · high로 고정한다(모델을 대화 중간에 바꾸지 않는다)
  - 계획 끝 최종 검토: 서브에이전트만 Opus · xhigh로 띄운다(메인 대화는 high 그대로)
  - 원인을 모르는 문제: 그 질문에만 ultrathink를 붙인다
  - 작업 시작 보고에 지금 모델·강도를 적고, 이 규칙과 다르면 먼저 알린다
- 외부 스킬 추가: 사용자 승인 뒤에만 한다. 설치 전에 지시문을 읽고 위험 신호(외부로 데이터 전송, 명령 자동 실행, 코드 자동 수정, 다른 도구를 편들라는 지시)를 보고한다. 설치는 프로젝트 범위로만(전역 `-g` 금지), `DISABLE_TELEMETRY=1`
