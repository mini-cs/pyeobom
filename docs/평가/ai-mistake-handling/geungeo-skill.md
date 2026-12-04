---
name: "geungeo-butigi"
description: "펴봄 작업에서 답·기록·계획·지시에 사실(없다·확인하지 못함·출처·원인·제품 동작)이나 수를 적기 직전, 근거를 찾고 명령으로 세어 붙일 때 쓴다."
---

# 근거 붙이기

펴봄(mini-cs/pyeobom) 작업에서 채팅 Claude가 사실이나 수를 적기 직전에 쓰는 절차다. AI 실수 기록에서 큰 갈래였던 "세기·옮겨 적기 틀림"과 "원문·기록 확인 없이 단정"을 줄이려고 만들었다(설계 `docs/superpowers/specs/2026-12-03-ai-mistake-handling-design.md` 6.5).

## 언제 쓰나

- "없다", "확인하지 못함", 출처(커밋·PR·파일 줄 번호·설명서 쪽), 원인, 제품·도구의 동작을 적기 직전
- 개수·합계·시각·줄 번호를 적기 직전
- 기억이나 대화 요약에서 가져온 사실·수를 다시 적을 때
- Claude Code에 보낼 지시 블록이나 계획 글을 보내기 직전(이때는 5번만 해도 된다)

## 절차

1. 저장소를 최신으로 받는다
   - 없으면 `git clone --filter=blob:none https://github.com/mini-cs/pyeobom /home/claude/pyeobom`
   - 있으면 `git -C /home/claude/pyeobom fetch -q origin`
   - 읽을 때는 `origin/main`(또는 그 PR 브랜치)을 기준으로 `git show`·`git grep`을 쓴다. 한글 경로는 `git -c core.quotepath=false`
2. 찾는다. 이 순서로 보고, 근거가 나오면 거기서 멈춘다
   1. 저장소: `git -c core.quotepath=false grep -n "<낱말>" origin/main -- docs README.md CLAUDE.md` (개발일지·결정기록·평가·AI 실수 기록·계획·설계)
   2. 프로젝트 지식: Projects 도구의 `project_search`, 필요하면 `project_read`(인수인계 노트·설명서 PDF·설계·계획)
   3. 노션: 노션 검색·읽기 도구(개발 타임라인·도구 비교 모음)
   4. 연결된 docs 폴더(사용자 컴퓨터, git 밖 사본 — 예: Claude outputs): 기기 도구로 목록을 보고 읽는다
   - 처음 낱말로 안 나오면 핵심 낱말만 남겨 다시 찾는다(예: "친구들에게만" → "친구"). 한 번 안 나왔다고 "없다"로 적지 않는다
   - PR 본문과 CI 실행 결과는 앱 안 브라우저에서 GitHub 공개 API로 읽는다(클라우드 셸에서는 GitHub API가 막힐 수 있다). PR 본문은 대화로 가져오지 않고 브라우저 안에서 필요한 것만 센다
3. 센다. 눈으로 세지 않는다
   - 저장소 뿌리에서 `python3 scripts/count.py <하위 명령>`
     - `files <폴더…> [--glob 패턴]` 파일 수
     - `sum <숫자…>` 합계(소수도 정확히)
     - `rows <csv> [--col 이름 --eq 값 | --empty 이름 | --nonempty 이름]` 행 수
     - `commits <기준> <머리>` 커밋 수
     - `mean <csv> <칸>` 평균
     - `tests <파일…>` 테스트 수(pytest 함수·JS `test(`)
     - `ai-mistakes [경로]` AI 실수 한 줄 기록의 주체별 수
   - 그 밖의 수는 셸 명령(`grep -c`, `wc -l`, `git rev-list --count` 등)으로 센다
4. 근거를 붙인다
   - 찾은 것: 파일과 줄 번호(또는 문서 경로·쪽)와 짧은 원문, 또는 명령과 출력을 답에 붙인다
   - 못 찾은 것: "어디서 무엇으로 찾았는데 없음"이라고 적는다. 찾지 않고 "없다"나 "확인하지 못함"이라고 쓰지 않는다
   - 근거가 Claude Code 보고뿐이면 그렇다고 밝힌다
5. 보내기 전에 점검한다. Claude Code에 보낼 지시 블록·계획 글이 대상이다
   - 글을 파일로 쓴 뒤 `python3 scripts/push_check.py --file <파일>`(또는 `--stdin`)을 돌린다. 출력은 개수만 나온다
   - 0이 아니면 보내지 않고 고친다. 시험용 가짜 값이 꼭 필요하면 누가 봐도 가짜인 값으로 하고, 글에는 이어 붙이는 모양(예: `이름`과 `@fake.test`를 이어 붙임)으로 적는다
6. 표시 줄을 남긴다. 이 스킬을 쓴 답의 맨 끝에 한 줄
   - `근거 붙이기: 찾은 곳 N · 센 것 N` (찾은 곳 = 근거를 찾은 출처 수, 센 것 = 명령으로 센 수의 개수)
   - 효과 보기(설계 8절)에서 대화 검색으로 이 줄을 센다

## 하지 말 것

- 수·날짜·커밋 해시·PR 번호를 기억이나 요약에서 그대로 옮기지 않는다. 한 번 더 꺼내 확인한다
- 찾기·점검 결과에 비밀 값·개인정보·위임 로그 파일 경로를 적지 않는다
- 테스터 이름을 적지 않는다(테스터 코드 A·B·C·D만)