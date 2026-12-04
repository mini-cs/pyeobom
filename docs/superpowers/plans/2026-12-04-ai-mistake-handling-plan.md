# AI 실수 다루는 방법 바꾸기 — 실행 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** CLAUDE.md 82줄 push 전 점검을 스크립트 하나로 옮겨 Claude Code push 직전(훅)과 GitHub PR(CI)에서 자동으로 돌리고, 세기 스크립트와 채팅 쪽 스킬 "근거 붙이기"로 세기·확인 없이 단정하는 실수를 줄인다.

**Architecture:** `scripts/push_check.py`가 82줄 패턴을 글자 그대로 세고 개수만 출력한다. 훅 입구 `scripts/hooks/pre_push.py`는 Bash의 git 명령 중 push만 골라 그 스크립트를 돌리고, CI는 같은 스크립트로 더한 줄과 PR 본문을 다시 센다. `scripts/count.py`는 세기 명령을 모은다. 채팅 쪽 스킬은 채팅 Claude가 만든다. 모두 표준 라이브러리만 쓰고 AI 비용은 0이다.

**Tech Stack:** Python 3.14(사용자 컴퓨터) · 3.12 문법까지(CI 러너 python3), pytest, git, Claude Code PreToolUse 훅, GitHub Actions

**Spec:** `docs/superpowers/specs/2026-12-03-ai-mistake-handling-design.md` (사용자 승인 2026-12-04 "승인", 계획을 쓰며 6.1에 두 군데 덧붙임, SHA-256 `e007284bf65ebc49f6ac187f383e46002953ef15becf9fec5d914c39734c28cd`). 실행하는 사람은 설계와 이 계획을 함께 읽는다.

**계획 확인:** 사용자 2026-12-04("추천대로 가자": 계획 그대로, 실행 방식 Native = executing-plans로 직접 실행하고 끝에 최종 검토 한 번, 사용자 결정 (217))

## Global Constraints

- 표준 라이브러리만(pip 설치 없음). 문법은 Python 3.12까지(CI는 `ubuntu-24.04` 러너의 `python3`), 함수도 3.12에 있는 것만
- AI 비용 0 → 장부 대상 아님. 운영 DB·운영 주소에 닿지 않는다
- push 전 점검이 세는 것(CLAUDE.md 82줄 그대로):
  - 더하거나 바뀐 파일 중 이름이 `.env` 또는 `.env.<무엇>`인 것(`.env.example` 제외)
  - 키 접두어 `sb_secret_`·`sb_publishable_`·`eyJ`·`re_` 바로 뒤에 영문·숫자: `(?<![A-Za-z0-9])(sb_secret_|sb_publishable_|eyJ|re_)[A-Za-z0-9]`
  - uuid 모양: `\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b`
  - 메일 모양: `[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})`. 빼는 것: 전체 주소 `pyeobom@gmail.com`(대소문자 무시), 도메인 `example.com`과 그 하위 도메인, 도메인 `mail.pyeobom.help`. 그 밖(가짜 `fake.test` 포함)은 센다
  - 노션·설문·시트·드라이브 주소(대소문자 무시): `notion\.(so|site|com)|docs\.google\.com/(forms|spreadsheets|document)|forms\.gle|drive\.google\.com`
  - diff에서는 더한 줄만 세고 앞의 `+` 하나를 뗀 뒤 센다(데코레이터 오탐 방지)
- 출력은 개수만. 값·줄 내용·파일 경로를 stdout·stderr·로그·커밋 메시지에 남기지 않는다. 오류 메시지에도 종류와 줄 번호만
- 스크립트 세 개는 `main()`에서 `sys.stdout`·`sys.stderr`에 `reconfigure`가 있으면 UTF-8로 다시 연다(`reconfigure(encoding="utf-8", errors="replace")`). 훅 입구는 stdin을 바이트로 읽어 UTF-8로 푼다
- 승인 목록: `scripts/push_check_allow.tsv`, UTF-8·LF. 한 줄 = `SHA-256(값, 소문자 16진수 64자)<탭>브랜치<탭>승인 날짜 YYYY-MM-DD<탭>승인 사유`. `#` 줄과 빈 줄은 건너뜀. 파일이 없으면 승인 0개로 본다. 형식이 틀린 줄이 있으면 종료 코드 2
- 종료 코드: `push_check.py` 0 통과 · 1 걸림 · 2 오류. 훅 입구 0 통과 · 2 막음(어떤 오류든 2)
- 훅: PreToolUse, matcher `Bash`, `if` `Bash(git *)`, exec form, `onFailure` `block`, `timeout` 60(초). Claude Code v2.1.295 이상이어야 함
- CI: `on: pull_request`(types opened·synchronize·reopened·edited), `pull_request_target` 쓰지 않음, `permissions: contents: read`, 비밀 값 안 씀, action은 `actions/checkout` v7.0.1 하나를 전체 커밋 해시 `3d3c42e5aac5ba805825da76410c181273ba90b1`로 고정(12/4 `git ls-remote`로 채팅 Claude 확인 — Task 3에서 다시 확인), `persist-credentials: false`, PR 본문은 `env:`로만 넘김. 실패는 표시만 하고 병합을 막는 보호 규칙은 걸지 않음
- 새 규칙 문장 세 개(설계 승인으로 정해짐, 글자 그대로):
  - CLAUDE.md 82줄 바로 아래(Task 3): `- 이 점검은 \`scripts/push_check.py\`가 센다. Claude Code가 push할 때는 훅이 자동으로 돌리고, PR에서는 CI가 다시 센다. 결과가 0이 아니면 위 규칙대로 멈추고 묻는다.`
  - CLAUDE.md "작업 규칙" 끝(Task 4): `- 수(개수·합계·시각·줄 번호)를 보고·커밋 메시지·기록에 적을 때는 명령이나 \`scripts/count.py\`로 세고, 그 명령과 출력을 보고에 붙인다.`
  - 프로젝트 지침 "스킬" 절(Task 5, 사용자가 붙여 넣음): `- 답·기록·계획·지시에 사실(없다·확인하지 못함·출처·원인·제품 동작)이나 수를 적기 직전 → 근거 붙이기`
- 테스트의 가짜 값은 누가 봐도 가짜인 값(`fake.test` 메일, 0으로만 된 uuid, `FAKE`가 든 키)을 쓰고, 소스에는 이어 붙이기로 만들어(`"sb_" + "secret_" + "FAKE0000"`) 테스트 파일 자체가 점검에 걸리지 않게 한다
- CLAUDE.md 규칙 그대로: 기능 하나 = 브랜치 하나 = PR 하나, 한 번에 브랜치 하나, 테스트 먼저 커밋(실패 확인 → 통과), 지시 블록에 적힌 범위 밖 push·PR·병합 전 확인, 병합은 병합 블록으로만. 커밋 범위(scope)는 스크립트·훅·CI는 `setup`, 문서는 `docs`(새 범위 이름을 만들지 않음)
- PR을 만들기 전에 PR 본문 파일을 `push_check.py --file`로 센다(Task 1부터). 0이 아니면 멈추고 묻는다
- 훅 설정·훅 입구를 바꾸는 PR(Task 2)은 사용자가 diff를 직접 본 뒤 병합한다
- 일정: Task 0~4는 12/4~12/5, Task 5는 Task 4 병합 뒤, Task 6은 12/6. 12/7까지 끝나지 않으면 남은 것을 적고 임베딩 large로 넘어갈지 사용자에게 묻는다

## Review Focus

1. Windows에서 한글이 든 git 명령(`git commit -m "한글"`)을 훅이 stdin 해독 오류로 막음 → stdin 바이트를 UTF-8로 풀어 통과 (Task 2 `test_main_reads_utf8_stdin_bytes`)
2. diff 덩이 안에서 `++`로 시작하는 내용을 더한 줄(`+++…`)을 파일 머리말로 보고 놓침 → 덩이 안의 더한 줄로 셈 (Task 1 `test_diff_counts_added_line_starting_with_plusplus`)
3. 이름 바꾸기나 빈 파일로 들어온 `.env`, 한글 폴더 안의 `.env`를 놓치거나 `.env.example`을 셈 → 이름 목록으로 셈 (Task 1 `test_env_file_by_rename_counts`, `test_empty_env_counts_example_does_not`, `test_env_in_korean_folder_and_korean_content`)
4. 값이 출력·오류 메시지·`--print-hashes`·훅 로그에 섞임 → 개수·해시만 (Task 1 `test_output_never_contains_values`, `test_print_hashes_prints_category_and_hash_only`, Task 2 `test_log_and_message_have_counts_only`)
5. push가 아닌 git 명령이나 git 밖 명령을 막음, 겹친 명령 속 push를 놓침 → 모양 10가지 + 더 (Task 2 `test_is_git_push_shapes`, `test_is_git_push_more`)

## 파일 구조

- `scripts/push_check.py` — push 전 점검(패턴·diff 읽기·승인 목록·CLI)
- `scripts/push_check_allow.tsv` — 승인 목록(머리말 주석만으로 시작)
- `scripts/hooks/pre_push.py` — 훅 입구(push 골라내기·점검 부르기·로그)
- `scripts/count.py` — 세기 명령 모음
- `.claude/settings.json` — 훅 설정(기존 `enabledPlugins` 유지)
- `.github/workflows/push-check.yml` — CI
- Tests: `tests/scripts/conftest.py`(임시 git 저장소), `tests/scripts/test_push_check.py`, `tests/scripts/test_pre_push.py`, `tests/scripts/test_hook_settings.py`, `tests/scripts/test_push_check_workflow.py`, `tests/scripts/test_count.py`
- 문서: 설계, 이 계획, `docs/평가/ai-mistake-handling/`(시험 자료·README), `docs/결정기록/045-AI-실수-다루는-방법-설계.md`, 개발일지, `docs/AI-실수-기록.md`, CLAUDE.md, `.gitattributes`
- 훅 로그(git 밖): `measure/out/hook-log/pre_push.tsv`

## 브랜치

| 브랜치 | Task |
|---|---|
| `docs/ai-mistake-plan` | Task 0 |
| `feat/push-check-script` | Task 1 |
| `feat/push-check-hook` | Task 2 (사용자 컴퓨터 시험 포함) |
| `feat/push-check-ci` | Task 3 |
| `feat/count-script` | Task 4 |
| (채팅 Claude) | Task 5 |
| `docs/ai-mistake-records` | Task 6 |

---

### Task 0: 설계·계획·시험 자료·12/1~12/4 기록 커밋 (문서만)

**Files:**
- Create: `docs/superpowers/specs/2026-12-03-ai-mistake-handling-design.md`, `docs/superpowers/plans/2026-12-04-ai-mistake-handling-plan.md`
- Create: `docs/평가/ai-mistake-handling/` 아래 `criteria-v1.md`, `criteria-v2-compare.md`, `criteria-v3-compare.md`, `criteria-v4-compare.md`, `criteria-v5-extra.md`, `categories.md`, `categories-231.csv`, `README.md`
- Create: `docs/결정기록/045-AI-실수-다루는-방법-설계.md`, `docs/개발일지/2026-12-02.md`, `docs/개발일지/2026-12-03.md`, `docs/개발일지/2026-12-04.md`
- Modify: `docs/개발일지/2026-12-01.md`(AI 실수 절에 덧붙임), `docs/AI-실수-기록.md`(한 줄 7개), `.gitattributes`, `docs/평가/README.md`(목록이 있으면 한 줄)

- [ ] **Step 1:** 사용자가 전달한 zip을 저장소 밖 빈 임시 폴더에 파이썬 `zipfile`로 풀고, 파일마다 SHA-256을 아래 값과 대조한다. 다르면 멈추고 보고. 이번에 쓸 스킬: executing-plans
  - `2026-12-03-ai-mistake-handling-design.md` → 위 Spec 값
  - `2026-12-04-ai-mistake-handling-plan.md` → 지시 블록에 적힌 값
  - `criteria-v1.md` a3891796f3aef1cc728ea7e15f86063546292515a0f9a7ed39dbc82cccf2aeb8
  - `criteria-v2-compare.md` d983f784eac18350068371b538c15395f0691f13832a5c2e259f981b42fddfac
  - `criteria-v3-compare.md` 490537064e1502f7ab05dc2b98c5afb84dc9d1977bf0ef6f7010d81dfc265a1e
  - `criteria-v4-compare.md` aebde612e5045e7b65d5eccf8702af6b223403f081b8e05aa905c34e8f5b713e
  - `criteria-v5-extra.md` 4c362e8bbb8e709498baca0ddec26d2d34b75fe5b2ecb72410d0d55c84048b89
  - `categories.md` ab4643b66e36ee40ae64db0d07319452e9d664a5c51465ba0a0c6425575a45f6
  - `categories-231.csv` f73330270db36254c12fb588648d3e1cbe450f48af3ad13c6293f8ecd8ca6b85 (CRLF·BOM 그대로 둔다)
- [ ] **Step 2:** 파일을 `git add`하기 전에 `.gitattributes`부터 고친다(주석 한 줄과 함께): 설계·계획 `text eol=lf`, `docs/평가/ai-mistake-handling/*.md text eol=lf`, `docs/평가/ai-mistake-handling/*.csv -text`, `scripts/push_check_allow.tsv text eol=lf`. 그 뒤 파일을 넣고 `git add` → `git ls-files --eol`로 줄 끝을 보고, 스테이지된 내용의 SHA-256(`git show :경로 | sha256sum`)이 Step 1 값과 같은지 보고
- [ ] **Step 3:** `docs/평가/ai-mistake-handling/README.md`: 파일마다 무엇인지(기준 v1~v5는 시험 전에 고정해 사용자에게 보낸 것, `categories.md`는 갈래 정의, `categories-231.csv`는 231줄에 갈래를 붙인 것), SHA-256, 상태("갈래는 채팅 Claude 혼자 붙였고 무작위 30줄 사람 확인 전"), 설계 2절의 숫자는 이 자료에서 나왔다는 것. 효과 보기 절은 Task 6에서 더한다
- [ ] **Step 4:** 결정기록 045: 배경(2차 강사 평가 개선할 점, 질의응답 ②), 사용자 결정 (210)~(217)(부록 A), 근거 숫자(설계 2절 요약), 효과 보기 기준(설계 8절 그대로, 측정 전 고정), 계획에서 채팅 Claude가 정한 것(부록 B), 한계(설계 12절). 날짜와 출처 절을 단다
- [ ] **Step 5:** 개발일지 12/2·12/3·12/4를 새로 쓰고, 12/1 "AI 실수" 절에 ①을 "(12/4 덧붙임)"으로 더한다(부록 A). 각 날 "결정한 것"(사용자 결정 / Claude 판단)과 "AI 실수"(채팅 Claude / Claude Code) 절을 둔다
- [ ] **Step 6:** `docs/AI-실수-기록.md` 끝에 부록 A의 한 줄 7개를 글자 그대로 붙이고, 개발일지 링크의 절 이름이 실제 제목과 맞는지 본다. 붙인 뒤 주체별 수를 `grep '^- 2026' docs/AI-실수-기록.md | awk -F' · ' '{print $2}' | sort | uniq -c`로 세어 보고(기대: 채팅 Claude 156 · Claude Code 81 · 채팅 Claude / Claude Code 1)
- [ ] **Step 7:** push 전 점검(82줄, 아직 손으로) → 커밋 → push·PR(지시 블록 범위). 병합은 병합 블록으로만(CLAUDE.md 81줄)

### Task 1: push 전 점검 스크립트

**Files:**
- Create: `scripts/push_check.py`, `scripts/push_check_allow.tsv`, `tests/scripts/conftest.py`, `tests/scripts/test_push_check.py`
- Modify: `CLAUDE.md` 폴더 구조 블록(`measure/` 줄 아래에 `scripts/          push 전 점검·훅 입구·세기 스크립트 (표준 라이브러리만)`)

**Interfaces:**
- Produces (`tests/scripts/conftest.py`): fixture `git_repo(tmp_path) -> GitRepo`. `GitRepo.path: Path`, `GitRepo.git(*args: str) -> str`(stdout, 실패면 예외, 커밋은 `-c user.name=test -c user.email=test@example.com`), `GitRepo.commit_file(rel: str, content: str, message: str = "c") -> str`(커밋 해시). 만들 때 `main`에 첫 커밋 하나를 두고 `refs/remotes/origin/main`을 그 커밋으로 둔다(`git update-ref`)
- Produces (`scripts/push_check.py`):
  - `ROOT = Path(__file__).resolve().parents[1]`, `ALLOW_FILE = ROOT / "scripts" / "push_check_allow.tsv"`, `CATEGORIES = ("env_files", "keys", "uuids", "mails", "urls")`
  - `class Hit(NamedTuple): category: str; value: str`
  - `class CheckError(Exception)` — 메시지는 종류·줄 번호만
  - `find_hits_in_text(text: str) -> list[Hit]` — 모든 줄
  - `find_hits_in_diff(diff_text: str) -> list[Hit]` — 덩이 안의 더한 줄만, 앞 `+` 하나를 떼고
  - `env_file_hits(paths: list[str]) -> list[Hit]`
  - `sha256_hex(value: str) -> str` — UTF-8 바이트의 SHA-256 소문자 16진수
  - `load_allow(path: Path) -> set[str]` — 없으면 빈 집합, 형식 오류면 `CheckError("승인 목록 {n}번째 줄 형식 오류")`
  - `summarize(hits: list[Hit], allow: set[str]) -> dict[str, int]` — 키는 `CATEGORIES`와 `"allowed"`
  - `format_summary(counts: dict[str, int]) -> str` — `push 전 점검: .env 파일 {env_files} · 키 {keys} · uuid {uuids} · 메일 {mails} · 노션·구글 주소 {urls} · 승인 목록으로 뺌 {allowed} → {통과|걸림}`
  - `diff_hits(base: str, head: str = "HEAD", repo: Path | None = None) -> list[Hit]` — `repo`가 None이면 지금 폴더에서 git을 돌린다(훅은 `cwd=저장소 뿌리`, CI는 받은 폴더)
  - `main(argv: list[str] | None = None) -> int`
  - CLI: `--diff BASE [--head REV]` | `--file PATH` | `--stdin` 중 하나(필수), `--allow PATH`(기본 `ALLOW_FILE`), `--print-hashes`. stdout 1줄 `format_summary`, 2줄 JSON(`CATEGORIES` + `allowed` 순서). `--print-hashes`면 그 뒤에 승인 목록에 없는 걸림마다 `{category}\t{sha256}`

- [ ] **Step 1: 실패하는 테스트**

```python
# tests/scripts/test_push_check.py — 가짜 값은 이어 붙여 만든다(이 파일이 점검에 걸리지 않게)
KEY_SB = "sb_" + "secret_" + "FAKE0000"
JWT = "ey" + "J" + "FAKEhead" + "." + "ey" + "J" + "FAKEbody" + ".sig"
UUID0 = "-".join(["0" * 8, "0" * 4, "0" * 4, "0" * 4, "0" * 12])
MAIL = "someone" + "@" + "fake.test"
NOTION = "https://www." + "notion" + ".so/fake-page"
ZERO = {"env_files": 0, "keys": 0, "uuids": 0, "mails": 0, "urls": 0, "allowed": 0}

def test_text_counts_each_kind():
    assert summarize(find_hits_in_text(f"{KEY_SB} {UUID0} {MAIL} {NOTION}"), set()) == {**ZERO, "keys": 1, "uuids": 1, "mails": 1, "urls": 1}
def test_jwt_counts_two_keys()  # 헤더·본문 모두 eyJ로 시작 → keys 2
def test_prefix_alone_or_inside_word_is_not_key()  # "sb_" + "secret_" + " 처럼" · "re" + "_`" · "are" + "_you" → keys 0
def test_allowed_mails():
    # "x" + "@example.com", "x" + "@sub.example.com", "noreply" + "@mail.pyeobom.help", "PYEOBOM" + "@gmail.com" → mails 0
    # "other" + "@gmail.com", "x" + "@example.com.fake.test" → mails 2
def test_google_and_notion_urls()  # 구글 설문·시트·문서 주소, 짧은 설문 주소, 드라이브 주소, 노션 site 주소(모두 이어 붙여 만듦) → urls 6; 구글 프레젠테이션 주소 → 0
def test_diff_counts_only_added_lines()  # 지운 줄·문맥 줄의 값 → ZERO
def test_diff_decorator_is_not_mail()  # 더한 줄 "+" + "@pytest.fixture"(데코레이터) → mails 0
def test_diff_counts_added_line_starting_with_plusplus()  # "@@ -0,0 +1 @@" 다음 줄 "+++" + MAIL → mails 1
def test_env_file_names()  # [".env", "a/.env.local", "a/.env.example", "env.txt", "a/b.env"] → env_files 2
def test_output_never_contains_values(tmp_path, capsys)  # 값 다섯 종류가 든 파일 --file → 종료 1, stdout·stderr 어디에도 값 없음, 1줄 == format_summary(...)이고 "→ 걸림"으로 끝남, 2줄 json.loads == 기대 dict
def test_print_hashes_prints_category_and_hash_only(tmp_path, capsys)  # 3줄부터 re.fullmatch(r"(env_files|keys|uuids|mails|urls)\t[0-9a-f]{64}"), 값 없음
def test_allow_list_removes_hit(tmp_path)  # 목록에 sha256_hex(MAIL) → mails 0, allowed 1, 종료 0
def test_allow_value_is_whole_key_run(tmp_path)  # sha256_hex(KEY_SB) 승인 → KEY_SB는 빠지고 KEY_SB + "X"는 keys 1
def test_allow_value_is_whole_url_token(tmp_path)  # sha256_hex(NOTION) 승인 → "(" + NOTION + ")." 는 빠지고 다른 노션 주소는 urls 1
def test_allow_list_comments_blank_and_missing_file_ok(tmp_path)
def test_allow_list_malformed_is_error(tmp_path, capsys)  # 2번째 줄 "nothex\tb\t2026-12-04\t이유" → 종료 2, stderr에 "2번째 줄", 그 줄 글은 없음
# git 저장소 테스트는 monkeypatch.chdir(git_repo.path) 뒤 main([...])을 부른다
def test_diff_mode_counts_branch_commits_only(git_repo)  # main에 MAIL 커밋 → origin/main을 그 커밋으로 → 가지에서 UUID0 커밋 → --diff origin/main → uuids 1, mails 0
def test_env_file_by_rename_counts(git_repo)  # main에 notes.txt, 가지에서 git mv notes.txt .env → env_files 1
def test_empty_env_counts_example_does_not(git_repo)  # 빈 .env.local + .env.example → env_files 1
def test_env_in_korean_folder_and_korean_content(git_repo)  # "설정/.env"에 "한글 " + MAIL → env_files 1, mails 1
def test_head_option_diffs_given_range(git_repo)  # --diff A --head B == A와 B 사이에 더한 줄
def test_missing_base_is_error(git_repo, capsys)  # --diff origin/없음 → 종료 2
def test_scripts_parse_with_python_312_grammar()  # scripts/ 아래 모든 .py를 ast.parse(src, feature_version=(3, 12))
```

- [ ] **Step 2:** `.venv/Scripts/python -m pytest -q tests/scripts` → 새 테스트 FAIL 확인 → 테스트 커밋. 이번에 쓸 스킬: test-driven-development
- [ ] **Step 3:** 구현. 정해 둔 것:
  - diff 읽기: `diff --git `으로 시작하면 덩이 밖, `@@`로 시작하면 덩이 안. 덩이 안에서 `+`로 시작하는 줄만 앞 `+` 하나를 떼고 센다(덩이 안의 `+++…`도 더한 줄)
  - `diff_hits`: `git merge-base BASE HEAD`로 합류점을 구하고, 내용은 `git -c core.quotepath=false diff --no-color --no-ext-diff --no-textconv --no-renames -U0 <합류점> <HEAD>`, 파일 이름은 `git -c core.quotepath=false diff --no-renames --name-only -z --diff-filter=AM <합류점> <HEAD>`. 출력은 바이트로 받아 UTF-8(`errors="replace"`)로 푼다. git이 실패하면 `CheckError("git 명령 실패")`
  - 해시할 값: 키는 걸린 자리에서 시작하는 `[A-Za-z0-9_-]+` 한 덩어리(세는 수는 위 패턴이 걸린 수 그대로), 노션·구글 주소는 걸린 자리를 품은 공백 없는 덩어리에서 양 끝의 ``()[]<>{}"'`,.;:``를 뗀 것, 메일·uuid는 걸린 글 그대로, `.env`는 경로
  - `scripts/push_check_allow.tsv` 머리말(글자 그대로, LF, 끝 줄바꿈 하나):
    ```text
    # push 전 점검 승인 목록 (scripts/push_check.py가 읽음)
    # 한 줄에 하나: SHA-256(값, 소문자 16진수 64자) <탭> 브랜치 <탭> 승인 날짜(YYYY-MM-DD) <탭> 승인 사유
    # 값 자체는 적지 않는다. 사용자가 가짜 값으로 승인한 것만 더한다(CLAUDE.md push 전 점검).
    # 해시는 `python scripts/push_check.py --diff origin/main --print-hashes`로 구한다(값은 출력되지 않음).
    ```
  - 맨 위 docstring에 승인 순서: 걸림 → 멈추고 개수 보고 → 사용자 승인 → `--print-hashes`로 해시를 구해 같은 브랜치에서 목록에 더하는 커밋 → push
- [ ] **Step 4:** `.venv/Scripts/python -m pytest -q -m "not integration"` 전부 PASS → 구현 커밋
- [ ] **Step 5: 되짚어 시험(설계 7-2, 테스트가 아니라 한 번 확인).** 병합된 PR #94~#120(11/25 이후 27개)을 다시 센다:
  ```bash
  for n in $(seq 94 120); do m=$(git log origin/main --merges --first-parent --format=%H --grep="^Merge pull request #$n from" -1); printf '#%s ' "$n"; .venv/Scripts/python scripts/push_check.py --diff "$m^1" --head "$m" | tail -n 1; done
  ```
  기대(12/2 버리는 스크립트 결과): #94 keys 16·uuids 5, #100 urls 1, #107 mails 16, #108 keys 3, 나머지 23개 모두 0, allowed 0. 다르면 고치지 말고 PR별 개수와 다른 이유(확인했으면)를 보고하고 멈춘다(`--no-renames`·덩이 읽기는 버리는 스크립트와 다른 점)
- [ ] **Step 6:** 이 브랜치의 push 전 점검을 새 스크립트로: `--diff origin/main`과 PR 본문 `--file` 결과(두 줄)를 보고 → push·PR(지시 블록 범위)

### Task 2: Claude Code 훅

**Files:**
- Create: `scripts/hooks/pre_push.py`, `tests/scripts/test_pre_push.py`, `tests/scripts/test_hook_settings.py`
- Modify: `.claude/settings.json`

**Interfaces:**
- Consumes: Task 1 `push_check.py` CLI(종료 코드 0/1/2, stdout 1줄 요약), fixture `git_repo`
- Produces (`scripts/hooks/pre_push.py`):
  - `ROOT = Path(__file__).resolve().parents[2]`, `LOG_FILE = ROOT / "measure" / "out" / "hook-log" / "pre_push.tsv"`
  - `is_git_push(command: str) -> bool` — 12/2 버리는 스크립트 방식: `&&`·`||`·`;`·`|`·줄바꿈으로 나누고, 조각마다 `shlex.split`(실패하면 True), 앞의 `이름=값` 대입을 떼고, 첫 낱말의 파일 이름(경로 구분자 `/`·`\` 뒤, `.exe` 뗌)이 `git`이면 git 전역 옵션을 건너뛴 뒤(`-C`·`-c`·`--git-dir`·`--work-tree`·`--namespace`·`--exec-path`는 `=`가 없으면 값 하나를 더 건너뜀) 다음 낱말이 `push`인지
  - `run_push_check(root: Path = ROOT) -> tuple[int, str]` — `[sys.executable, root/"scripts"/"push_check.py", "--diff", "origin/main"]`를 `cwd=root`, 50초 제한으로 돌려 (종료 코드, stdout 첫 줄)
  - `decide(payload: str, run_check: Callable[[], tuple[int, str]], log: Callable[[int, str], None] | None = None) -> tuple[int, str]` — (훅 종료 코드, stderr 글). `tool_name`이 `Bash`가 아니거나 push가 아니면 `(0, "")`이고 `run_check`·`log`를 부르지 않음. push면 `run_check()` → 0이면 `(0, "")`, 1이면 `(2, 걸림 안내)`, 그 밖이면 `(2, "push 전 점검 스크립트 오류(종료 코드 N)로 push를 막았습니다.")`, 그 뒤 `log(코드, 요약)`. 어떤 예외든 `(2, "push 전 점검 훅 오류로 막았습니다: {예외 이름}")`
  - 걸림 안내(글자 그대로): `{요약} — 값은 출력하지 않습니다. push하지 말고 사용자에게 이 개수를 보고하세요. 사용자가 가짜 값으로 승인하면 scripts/push_check_allow.tsv에 해시를 더하는 커밋을 한 뒤 push합니다(해시: --print-hashes).`
  - `append_log(log_file: Path, code: int, summary: str) -> None` — 한 줄 `{현지 시각 ISO 8601, 초까지}\t{code}\t{summary}`, 폴더를 만들고, `OSError`는 삼킨다(판단을 바꾸지 않음)
  - `main() -> int` — `sys.stdin.buffer.read().decode("utf-8")` → `decide(…, run_push_check, lambda c, s: append_log(LOG_FILE, c, s))` → stderr에 글 → 코드
- Produces (`.claude/settings.json`): 기존 `enabledPlugins`를 그대로 두고 `hooks`를 더함(아래 Step 4)

- [ ] **Step 1: 사용자 컴퓨터 확인(구현 전, 설계 7-6 앞부분).** Claude Code가 자기 터미널에서 돌려 보고: ① Claude Code 판(`claude --version`, 안 되면 사용자가 VS Code 확장 화면에서 확인 — 채팅 Claude 가이드) ② 셸 도구가 Bash(Git Bash)인지(`echo $BASH_VERSION`) ③ `where.exe python`과 `python -c "import sys; print(sys.version_info[:2])"`, `py -3 -c "import sys; print(sys.version_info[:2])"` ④ `git check-ignore -v .claude/settings.local.json`. 판이 v2.1.295보다 낮거나 셸 도구가 Bash가 아니면 멈추고 보고. 훅 `command`는 `python`이 WindowsApps가 아닌 진짜 파이썬으로 3.x를 내면 `python`, 아니면 `py`(args 앞에 `-3`)로 정해 보고
- [ ] **Step 2: 실패하는 테스트**

```python
# tests/scripts/test_pre_push.py
@pytest.mark.parametrize("command, expected", [
    ("git push", True),
    ("git push -u origin feat/x", True),
    ("cd /d/repo && git push origin HEAD", True),
    ("GIT_TRACE=1 git push", True),
    ("git -C ../pyeobom push", True),
    ("git -c http.extraHeader=x push --dry-run", True),
    ('"/c/Program Files/Git/cmd/git.exe" push', True),
    ("git status", False),
    ('git commit -m "push 전 점검"', False),
    ('echo "git push"', False),
])
def test_is_git_push_shapes(command, expected)
def test_is_git_push_more():
    # "git add .\ngit push" True · "git --git-dir=.git push" True · 'git push "끝 따옴표 없음' True(읽을 수 없으면 점검)
    # "git log --grep=push" False · 'bash -c "git push"' False(못 잡는 모양 — 설계 12절, CI·GitHub push 보호가 받침)
def test_decide_non_bash_tool_passes()  # {"tool_name": "Read"} → (0, ""), run_check 0회
def test_decide_non_push_git_passes_without_check()  # git status → (0, ""), run_check·log 0회
def test_decide_push_clean_passes()  # run_check → (0, "…→ 통과") → (0, ""), log 1회
def test_decide_push_hits_blocks()  # run_check → (1, 요약) → 코드 2, 글이 요약으로 시작하고 "push_check_allow.tsv"·"--print-hashes"가 있음
def test_decide_check_error_blocks()  # run_check → (2, "") → 2 / run_check가 예외 → 2 / 깨진 JSON → 2 / 빈 글 → 2
def test_log_and_message_have_counts_only(tmp_path)  # 가짜 값이 든 가지에서 run_push_check → 로그 줄·안내 글에 값 없음, 로그 칸 3개
def test_append_log_failure_does_not_change_decision(tmp_path)  # 로그 경로가 파일과 겹쳐 OSError → decide 결과 그대로
def test_run_push_check_in_temp_repo(git_repo)  # scripts/push_check.py를 임시 저장소에 복사, 가지 커밋에 MAIL → (1, "메일 1" 포함), 없으면 (0, …)
def test_main_subprocess_git_status_exit0()  # 실제 스크립트에 stdin JSON(git status) → returncode 0
def test_main_subprocess_broken_json_exit2()
def test_main_reads_utf8_stdin_bytes()  # input=json.dumps({"tool_name": "Bash", "tool_input": {"command": 'git commit -m "한글 메시지"'}}, ensure_ascii=False).encode("utf-8") → returncode 0

# tests/scripts/test_hook_settings.py
def test_settings_keeps_plugins_and_has_push_hook()  # enabledPlugins 그대로, PreToolUse 그룹 matcher "Bash", 처리기 == Step 4의 값(command·args는 Step 1에서 정한 것)
```

- [ ] **Step 3:** 새 테스트 FAIL 확인 → 테스트 커밋
- [ ] **Step 4:** 구현. `scripts/hooks/pre_push.py`를 먼저 만들고 `tests/scripts/test_pre_push.py`가 통과한 뒤 `.claude/settings.json`을 마지막에 쓴다(쓰는 순간 훅이 살아나므로, 입구 스크립트가 없으면 git 명령이 모두 막힘). Step 1이 `py`면 `"command": "py"`, `"args": ["-3", "${CLAUDE_PROJECT_DIR}/scripts/hooks/pre_push.py"]`:

```json
{
  "enabledPlugins": {
    "watch@claude-video": true
  },
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "if": "Bash(git *)",
            "command": "python",
            "args": ["${CLAUDE_PROJECT_DIR}/scripts/hooks/pre_push.py"],
            "onFailure": "block",
            "timeout": 60
          }
        ]
      }
    ]
  }
}
```

- [ ] **Step 5:** `pytest -q -m "not integration"` 전부 PASS → 구현 커밋
- [ ] **Step 6: 사용자 컴퓨터 시험(설계 7-6).** 설정 파일을 고치면 Claude Code가 보통 바로 다시 읽는다(공식 문서). 아래가 기대대로 안 되면 멈추고 보고(세션 다시 열기는 채팅 Claude 가이드):
  1. `git switch -c test/hook-check` → 가짜 메일 한 줄(`hook-check` + `@fake.test`, 이 시험에 한해 사용자 승인) 파일 커밋 → `git push --dry-run origin test/hook-check` → 훅이 막고 안내에 "메일 1"
  2. `git reset --hard HEAD~1` → 같은 dry-run → 통과
  3. `git status`·`echo ok` → 통과
  4. (Step 1 ④에서 `settings.local.json`이 git 무시 대상일 때만) 그 파일의 SHA-256을 적고, 같은 matcher·`if`·`onFailure`에 `"command": "python-does-not-exist"`인 처리기를 하나 더 넣음 → `git status` 막힘, `echo ok` 통과 → 원래 내용으로 되돌리고 SHA-256이 같은지 → `git status` 통과
  5. `git switch feat/push-check-hook && git branch -D test/hook-check`
  6. 결과(명령마다 통과/막힘과 안내 첫 줄)와 `measure/out/hook-log/pre_push.tsv` 줄 수를 보고. 로그 줄에 값이 없는지 확인
- [ ] **Step 7:** push(이때 훅이 이 브랜치를 점검함)·PR. 사용자가 PR diff(`.claude/settings.json`, `scripts/hooks/pre_push.py`)를 본 뒤 병합 블록. 사용자는 GitHub 개인 설정에서 push 보호(사용자용)가 켜져 있는지도 확인(채팅 Claude 가이드). 훅이 막아 급할 때 끄는 법(설계 6.2): 사용자 컴퓨터 `.claude/settings.local.json`에 `"disableAllHooks": true` — 쓸 때는 채팅 Claude 가이드, 끈 날과 이유는 개발일지

### Task 3: GitHub Actions

**Files:**
- Create: `.github/workflows/push-check.yml`, `tests/scripts/test_push_check_workflow.py`
- Modify: `CLAUDE.md`(82줄 바로 아래에 Global Constraints의 첫 문장)

**Interfaces:**
- Consumes: Task 1 CLI `--diff`·`--file`

- [ ] **Step 1:** `git ls-remote https://github.com/actions/checkout refs/tags/v7.0.1` 결과가 `3d3c42e5aac5ba805825da76410c181273ba90b1`인지(그리고 `^{}` 줄이 없는지) 보고. 다르면 멈춤
- [ ] **Step 2: 실패하는 테스트**

```python
# tests/scripts/test_push_check_workflow.py (YAML 라이브러리 없이 글로 확인)
def test_triggers_pull_request_only()  # "pull_request:"와 types 네 개, "pull_request_target" 없음
def test_permissions_read_only_and_no_secrets()  # "contents: read", "write" 없음, "secrets." 없음
def test_single_pinned_checkout()  # uses: 줄이 정확히 하나 == "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1", "fetch-depth: 0", "persist-credentials: false"
def test_expressions_only_in_env()  # "${{"가 든 줄은 모두 "BASE_REF:" 또는 "PR_BODY:"로 시작(앞 공백 무시)
def test_runs_diff_and_body_checks()  # "scripts/push_check.py --diff" 와 "scripts/push_check.py --file", runs-on "ubuntu-24.04"
def test_claude_md_has_push_check_line()  # 82줄 문장 바로 다음 줄 == 새 규칙 문장
```

- [ ] **Step 3:** FAIL 확인 → 테스트 커밋
- [ ] **Step 4:** 구현. `.github/workflows/push-check.yml`(글자 그대로):

```yaml
name: push 전 점검
on:
  pull_request:
    types: [opened, synchronize, reopened, edited]
permissions:
  contents: read
jobs:
  push-check:
    runs-on: ubuntu-24.04
    timeout-minutes: 5
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
          persist-credentials: false
      - name: 더한 줄 점검
        env:
          BASE_REF: ${{ github.base_ref }}
        run: python3 scripts/push_check.py --diff "origin/$BASE_REF"
      - name: PR 본문 점검
        if: always()
        env:
          PR_BODY: ${{ github.event.pull_request.body }}
        run: |
          printf '%s' "$PR_BODY" > "$RUNNER_TEMP/pr_body.txt"
          python3 scripts/push_check.py --file "$RUNNER_TEMP/pr_body.txt"
```

  CLAUDE.md 82줄 바로 아래에 새 규칙 문장 한 줄(82줄은 고치지 않음)
- [ ] **Step 5:** PASS → 구현 커밋 → push·PR
- [ ] **Step 6: CI 시험(설계 7-5).** ① 이 PR의 점검이 성공인지(`gh run list --workflow push-check.yml --branch feat/push-check-ci`) ② PR 본문 끝에 가짜 메일 한 줄(`ci-check` + `@fake.test`, 이 시험에 한해 사용자 승인)을 더해 `gh pr edit --body-file`(gh가 안 되면 사용자가 GitHub 화면에서 — 채팅 Claude 가이드) → 실행이 실패이고 로그(`gh run view <id> --log`)에 그 메일 글이 0번, "메일 1"이 있음 ③ 본문을 원래대로 → 성공. 결과를 보고 → 병합 블록

### Task 4: 세기 스크립트

**Files:**
- Create: `scripts/count.py`, `tests/scripts/test_count.py`
- Modify: `CLAUDE.md` "작업 규칙" 끝에 Global Constraints의 둘째 문장

**Interfaces:**
- Consumes: fixture `git_repo`
- Produces (`scripts/count.py`, 출력은 수만, 오류는 종료 코드 2와 종류만):
  - `ROOT = Path(__file__).resolve().parents[1]`
  - `count_files(paths: list[str], glob: str | None = None) -> int` — 아래 모든 파일(`.git` 폴더 안 제외), 한글 경로 그대로
  - `total(nums: list[str]) -> Decimal`
  - `count_rows(path: str, col: str | None = None, eq: str = "", empty: str | None = None, nonempty: str | None = None) -> int` — `utf-8-sig`, `newline=""`
  - `count_commits(base: str, head: str, repo: Path | None = None) -> int` — `git rev-list --count base..head`, `repo`가 None이면 지금 폴더
  - `mean(path: str, col: str) -> Decimal | None` — 빈 칸 제외, 값이 없으면 None(출력 `NA`)
  - `count_tests(paths: list[str]) -> int` — `.py`는 `^\s*(async\s+)?def test_\w*\s*\(` 줄, `.js`·`.mjs`·`.ts`는 `^\s*test\(` 줄(매개변수로 늘어나는 수는 세지 않음), 그 밖의 확장자는 오류
  - `count_ai_mistakes(path: Path = ROOT / "docs" / "AI-실수-기록.md") -> dict[str, int]` — `## 한 줄 기록` 제목 아래에서 `- `로 시작하고 ` · `가 든 줄을 ` · `로 나눈 둘째 칸(앞뒤 공백 뗌)으로 셈(날짜 칸 모양에 기대지 않음)
  - `main(argv: list[str] | None = None) -> int` — 하위 명령 `files <폴더…> [--glob 패턴]` · `sum <숫자…>` · `rows <csv> [--col 이름 --eq 값 | --empty 이름 | --nonempty 이름]` · `commits <기준> <머리>` · `mean <csv> <칸>` · `tests <파일…>` · `ai-mistakes [경로]`. `ai-mistakes` 출력은 `{주체}\t{수}`(수가 큰 순, 같으면 이름 순) 뒤에 `합계\t{합}`

- [ ] **Step 1: 실패하는 테스트**

```python
def test_files_counts_korean_paths_and_skips_git(tmp_path)  # "평가/가.md", "평가/하위/나.csv", ".git/x" → 2, --glob "*.md" → 1
def test_sum_uses_decimal():  assert total(["0.1", "0.2"]) == Decimal("0.3")
def test_rows_filters_with_bom_and_crlf(tmp_path)  # BOM·CRLF CSV 4행 → 4, --col 판정 --eq 정답 → 2, --empty 메모 → 1, --nonempty 메모 → 3
def test_mean_skips_empty_and_na(tmp_path)  # "1","2","" → Decimal("1.5"), 값 없음 → None, CLI 출력 "NA"
def test_commits_counts_range(git_repo)  # 첫 커밋 뒤 2개 → commits 첫커밋 HEAD == 2
def test_tests_counts_py_and_js(tmp_path)  # def test_a / async def test_b / def helper / "    def test_c(self)" → 3, .mjs의 test( 두 줄 → 2, .txt → 종료 2
def test_tests_real_case_156():  # git show 55c9530:tests/web/js/request.test.mjs → 18
def test_tests_real_case_158():  # git show 3255920:tests/notify/test_notify_routes.py → 13
def test_ai_mistakes_real_case_231():  # git show 718629c:docs/AI-실수-기록.md → {"채팅 Claude": 149, "Claude Code": 81, "채팅 Claude / Claude Code": 1}, 합 231
def test_ai_mistakes_ignores_lines_before_heading(tmp_path)  # 제목 위 "- 2026 · 채팅 Claude · …" 줄은 세지 않음
def test_cli_prints_numbers_only(tmp_path, capsys)  # files·rows 출력에 경로·값이 없음
def test_claude_md_has_count_line()  # "## 작업 규칙" 절 마지막 항목 == 새 규칙 문장
```

  실제 사례 세 개는 `ROOT`에서 `git show`로 그 때의 파일을 임시 파일에 꺼내 센다. 저장소 기록에 기대므로 그 커밋이 없는 저장소에서는 실패한다(사용자 컴퓨터 저장소에는 있음)
- [ ] **Step 2:** FAIL 확인 → 테스트 커밋
- [ ] **Step 3:** 구현 + CLAUDE.md 한 줄 → PASS → 구현 커밋 → push·PR(지시 블록 범위), 병합은 병합 블록
- [ ] **Step 4:** 병합 뒤 `scripts/count.py ai-mistakes`(Task 0 뒤 새 줄이 없으면 기대 156·81·1, 합 238)와 `scripts/count.py tests tests/scripts/test_count.py`를 돌려 명령과 출력을 보고

### Task 5: 스킬 "근거 붙이기" (채팅 Claude)

- [ ] **Step 1:** 채팅 Claude가 클라우드 저장소를 받아(git fetch) Task 1·4 스크립트가 클라우드 Linux에서도 도는지 확인(`python3 scripts/push_check.py --stdin < 글`, `python3 scripts/count.py ai-mistakes`)
- [ ] **Step 2:** SKILL.md를 쓴다(설계 6.5): 언제 쓰나 · 찾기 순서(저장소 `git grep` → 프로젝트 지식 → 노션 → 연결된 docs 폴더 사본) · 세기(`count.py`, 그 밖은 명령) · 찾은 줄(파일·줄 번호)이나 명령과 출력을 답에 붙임, 못 찾으면 "어디서 무엇으로 찾았는데 없음" · Claude Code에 보낼 지시 블록·계획 글은 보내기 전에 `push_check.py --stdin` · 답 끝 표시 줄 `근거 붙이기: 찾은 곳 N · 센 것 N`. 스킬 카드로 제안 → 사용자가 저장
- [ ] **Step 3:** 사용자가 프로젝트 지침 "스킬" 절에 새 규칙 문장(Global Constraints 셋째)을 붙여 넣고, 채팅 Claude가 `project_info`로 원문을 다시 읽어 확인
- [ ] **Step 4: 스킬 시험(설계 7-7).** 시험한 줄 204·214·203을 다시 물어 스킬 절차로 근거가 나오는지 보고, 결과를 Task 6 기록 재료로 남김
- [ ] **Step 5:** 효과 보기 시작일 = 훅·CI·스킬이 모두 갖춰진 날(이 Task를 마친 날). 끝나는 날 = 시작일 + 14일과 12/18 중 이른 날

### Task 6: 결론 기록과 최종 검토

**Files:**
- Modify: `docs/결정기록/045-AI-실수-다루는-방법-설계.md`("결과" 절 덧붙임), `docs/평가/ai-mistake-handling/README.md`(효과 보기 절), 개발일지, `docs/AI-실수-기록.md`
- Create: `docs/평가/ai-mistake-handling/geungeo-skill.md`(사용자가 전달한 SKILL.md 사본)

- [ ] **Step 1:** 최종 검토 서브에이전트(requesting-code-review, Opus · xhigh, 범위 Task 1~4 코드와 설정) → 지적 목록을 고치기 전에 보고(고칠지는 사용자)
- [ ] **Step 2:** 결정기록 045 "결과": PR 번호·병합 해시, 사용자 컴퓨터 시험 결과(판, 파이썬 이름, 막힘·통과), CI 시험 결과, 되짚어 시험 결과, 스킬 시험 결과, 효과 보기 시작·끝 날짜
- [ ] **Step 3:** README "효과 보기"(설계 8절 그대로) — 세는 법: ① 훅이 막은 횟수 = `measure/out/hook-log/pre_push.tsv`에서 코드 2인 줄, CI가 막은 횟수 = `gh run list --workflow push-check.yml --status failure`, 오탐 = 막힌 뒤 사용자가 그대로 올려도 된다고 한 것(승인 목록에 더한 줄 + 개발일지에 적은 그 밖의 경우) ② 스킬 표시 줄 수(채팅 Claude가 대화 검색으로 셈, 검색이 다 보여 주지 않을 수 있음) ③ 같은 기간 AI-실수-기록의 세 갈래 건수(기록만, 2차와 비교하지 않음)
- [ ] **Step 4:** 개발일지(작업한 날마다), AI-실수-기록(이 계획을 실행하며 생긴 실수, 누가 했는지 구분)
- [ ] **Step 5:** verification-before-completion → 커밋 → push·PR(지시 블록 범위), 병합은 병합 블록. 노션 하루 페이지·인수인계 노트는 채팅 Claude

### (사용자가 표시를 끝내면) 무작위 30줄 확인

- 사용자가 `확인용-무작위30줄.csv`에 맞음/다름을 표시하면 Claude Code가 `docs/평가/ai-mistake-handling/check-30.csv`로 넣고(`-text` 대상), 채팅 Claude가 맞은 비율을 세어 README와 결정기록 045에 덧붙인다. 갈래는 그때 확정된다

---

## 부록 A. 기록 재료 (12/1~12/4, 채팅 Claude가 인수인계 노트에서 옮김)

사용자 결정
- (202) 12/1: 인수인계 노트(저장소 밖, 프로젝트 지식)를 본 노트와 끝난 기간의 지난 기록 파일로 나눔
- (207) 12/2: 프로젝트 지침 "기록"에 두 줄(새 대화는 인수인계 노트부터 읽고 지난 기록 파일은 필요할 때 연다 / 지난 기록 파일은 끝난 기간마다 하나씩 만들고 고치지 않으며 새 기간은 새 파일)
- (208) 12/2: 인수인계 노트 줄이기 기준(끝났거나 대체된 줄 중 사실이 저장소 main에 모두 있는 줄만 "(끝) 이름 → 저장소 위치" 한 줄로, 나머지는 남김)
- (209) 12/2: 저장소에 없는 끝난 2차 줄은 고치지 않는 작은 보충 파일로 옮김(지침 "끝난 기간마다 하나씩"의 명시적 예외)
- (210) 12/2: 2차 이후 순서를 강사 평가를 반영해 바꿈 → 1 AI 실수 다루는 방법 2 임베딩 large 3 되묻기 4 OCR 도구 측정(사용자 메시지에는 (207)로 적혔으나 노트의 (207)과 겹쳐 (210)으로 매김)
- (211)~(215): 설계 10절 그대로
- (216) 12/4: 설계 승인("승인")
- (217) 12/4: 계획 확인, 실행 방식 Native("추천대로 가자")

2차 강사 평가(12/2 전달, 노션 펴봄 페이지 "2차 강사 평가" 줄 요약)
- 좋은 점: 설문으로 문제를 보이고, 측정 전에 합격 기준을 정해 미채택까지 기록한 평가 태도(강사: 이번 기수 최고 수준), 인용 검증과 개인정보 가리기로 RAG의 신뢰를 지킨 점
- 개선할 점: 2차 수치가 운영 효율 중심이라 사용자 가치를 보여 줄 지표가 필요(임베딩 large 설계 때 정함), 문장으로 쌓인 규칙 중 자주 어기는 것을 훅과 CI로 옮기기
- 발표: 구성이 좋았고 1차와 무엇이 달라졌는지 자세히 보여 준 점이 좋았음, 1·2차 모두 스크립트를 보고 읽어 다음에는 보지 않고 말하는 연습

날짜별로 한 일
- 12/2: 인수인계 노트 줄이기((207)~(209)), 강사 평가 전달·순서 변경((210)), AI 실수 설계 시작 — 세는 기준 v1 → 231줄에 갈래 19개, 비교 시험 v2·v3 → (211)·(212)
- 12/3: 시험 v4·v5 → (213), 안전성 검토 → (214), (215), 설계 문서 작성(프로젝트 지식)
- 12/4: 설계 승인, 계획 작성(부록 B), Task 0

AI-실수-기록에 붙일 한 줄 7개(글자 그대로)

```text
- 2026-12-01 · 채팅 Claude · 인수인계 지난 기록 2 파일을 Write 한 번과 Edit 네 번으로 만들어 프로젝트 지식 올리기(local_path)가 거절됨 → Write 한 번으로 다시 써서 약 7.3만 자를 한 번 더 씀(올린 파일은 스크립트로 만든 판과 바이트까지 같음), 피해 없음 · [개발일지](개발일지/2026-12-01.md#ai-실수)
- 2026-12-02 · 채팅 Claude · 인수인계 노트 줄이기에서 "고치지 않는 작은 파일로 따로 두기"를 제안하며, 바로 전에 지침에 넣은 "지난 기록 파일은 끝난 기간마다 하나씩"과 부딪히는지 확인하지 않음 → 사용자가 고를 때 알리고 명시적 예외로 정함(사용자 결정 (209)), 피해 없음 · [개발일지](개발일지/2026-12-02.md#ai-실수)
- 2026-12-02 · 채팅 Claude · AI 실수 다루는 방법 설계의 첫 세는 기준(v1) D-1에 "되풀이된 실수만 후보"를 적어, 2차 발표 질의응답 ②에서 답한 방향(꼭 지킬 것은 자동 점검으로)과 어긋남 → 다음 답에서 철회하고 두 갈래(되풀이된 것·꼭 지킬 것)로 고침, 피해 없음 · [개발일지](개발일지/2026-12-02.md#ai-실수)
- 2026-12-02 · 채팅 Claude · "확인 없이 단정" 검색 시험 보고에서 다른 갈래 줄(24·224)을 섞고 조건부인 96을 확정처럼 세어 "근거 위치가 적힌 8건 모두·22건 중 16건"이라 함 → 다음 답에서 철회·정정(실제로 찾은 것 10건 + 조건부 2건, 뒤에 저장소 밖 4건을 더해 13건), 결론은 같음, 피해 없음 · [개발일지](개발일지/2026-12-02.md#ai-실수)
- 2026-12-02 · 채팅 Claude · 200번 기록(첫 정기 실행 시각)을 다시 계산하는 스크립트가 cron 세 줄 중 첫 줄만 읽음 → 보고 전에 바로잡음(다음 실행 UTC 09:23, 한국 시각 18:23), 피해 없음 · [개발일지](개발일지/2026-12-02.md#ai-실수)
- 2026-12-03 · 채팅 Claude · 훅 범위를 "모든 Bash 호출"로 정하며 좁은 모양 `Bash(git push *)`만으로 판정하고 훅이 고장 났을 때 막히는 범위를 따지지 않음 → 사용자의 "가장 안전한가" 질문에 공식 문서를 확인하고 `Bash(git *)`로 바로잡음(사용자 결정 (214)), 피해 없음 · [개발일지](개발일지/2026-12-03.md#ai-실수)
- 2026-12-04 · 채팅 Claude · AI 실수 다루는 방법 계획 Task 0·4·6에 "push·PR·병합(지시 블록 범위)"을 적어 CLAUDE.md 81줄(병합은 따로 받은 병합 블록으로만)과 어긋남 → Claude Code 지시 블록을 만들기 전에 계획을 다시 읽다 발견해 "병합은 병합 블록"으로 고침, 보내기 전이라 피해 없음 · [개발일지](개발일지/2026-12-04.md#ai-실수)
```

## 부록 B. 계획에서 채팅 Claude가 정한 것 (설계 13절 "빌더에게 남긴 것" 포함)

1. 브랜치 7개와 순서(위 표). 사용자 컴퓨터 시험은 훅 Task 안에서 함(훅이 설정 파일을 쓰는 순간부터 살아 있으므로)
2. 승인 목록 둘째 칸은 PR 번호 대신 브랜치 이름(승인은 push 전이라 PR 번호가 없음 — 설계 6.1 덧붙임)
3. `.env`는 `+++` 줄 대신 더하거나 바뀐 파일 이름 목록으로 셈(이름 바꾸기·빈 파일 — 설계 6.1 덧붙임), diff는 `--no-renames`
4. 해시를 구하는 `--print-hashes`(값 대신 해시만, 사용자 컴퓨터에서만 쓰고 CI는 쓰지 않음), 승인 목록이 없으면 승인 0개
5. 해시할 값의 범위(키는 이어진 덩어리, 주소는 공백 없는 덩어리에서 양 끝 문장 부호를 뗀 것)
6. 훅 로그 `measure/out/hook-log/pre_push.tsv`(설계 8절 ①을 세려고, git 밖, 개수만)
7. diff 기준은 `origin/main` 합류점(훅), `origin/<기준 브랜치>`(CI). 훅은 HEAD 기준이라 다른 브랜치 이름을 적은 push(`git push origin 다른브랜치`)는 HEAD를 센다 — CI가 받침
8. CI는 `ubuntu-24.04`, `actions/checkout` v7.0.1 해시 고정, `persist-credentials: false`, 본문 단계는 `if: always()`, 작업 이름 `push-check`
9. 스크립트 출력은 UTF-8, 훅 stdin은 바이트를 UTF-8로, 문법은 3.12까지(테스트로 확인)
10. 테스트의 가짜 값은 이어 붙여 만듦(테스트 파일이 점검에 걸리지 않게)
11. 되짚어 시험은 테스트가 아니라 Task 1의 한 번 확인(저장소 기록에 기대므로)
12. `count.py tests`는 함수·`test(` 줄 수(매개변수로 늘어나는 수는 안 셈), 실제 사례 156·158·231은 `git show`로 테스트
13. 시험 자료는 `docs/평가/ai-mistake-handling/`에 넣음(파일 이름은 영문, 내용·해시는 그대로, CSV는 CRLF·BOM 그대로 `-text`). 무작위 30줄은 사용자 표시 뒤에
14. 커밋 범위는 `setup`·`docs`(새 범위 이름 없음)
15. 효과 보기 시작일 = 훅·CI·스킬이 모두 갖춰진 날
