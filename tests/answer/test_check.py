import json
import time

import pytest

from app.answer.check import MAX_QUOTE, NOT_FOUND_MESSAGE, Answer, Citation, parse_and_verify, quote_to_show
from app.retrieval.search import Chunk

CH = [Chunk(7, "manual-washer-a", "manual", "A 세탁기 사용설명서", "https://example.com/a.pdf", 32, "배수 필터를 시계 반대 방향으로 돌려 빼 주세요. 이물질을 제거합니다.", 0.1),
      Chunk(8, "guide-drum-5c", "guide", "드럼 세탁기 배수 에러", "https://example.com/g", None, "배수 에러는 배수필터 막힘으로 생길 수 있습니다.", 0.2)]
VALID = '{"found": true, "answer": "배수 필터를 청소하세요.", "citations": [{"chunk_id": 7, "quote": "배수 필터를 시계 반대 방향으로 돌려 빼 주세요."}]}'


def test_valid_answer_maps_chunk_to_page():
    a = parse_and_verify(VALID, CH)
    assert a.found and a.citations[0] == Citation("manual-washer-a", "manual", "A 세탁기 사용설명서", 32, "https://example.com/a.pdf", "배수 필터를 시계 반대 방향으로 돌려 빼 주세요.")
    assert a.citations[0].ref == "manual:32"


def test_guide_citation_has_no_page():
    raw = '{"found": true, "answer": "배수필터를 확인하세요.", "citations": [{"chunk_id": 8, "quote": "배수 에러는 배수필터 막힘으로 생길 수 있습니다."}]}'
    c = parse_and_verify(raw, CH).citations[0]
    assert c.doc_type == "guide" and c.page is None and c.ref == "guide:guide-drum-5c"


def test_code_fence_is_tolerated():
    assert parse_and_verify("```json\n" + VALID + "\n```", CH) is not None


def test_quote_whitespace_is_normalized():
    raw = VALID.replace("돌려 빼 주세요.", "돌려  빼\\n주세요.")  # JSON 안의 \n(줄바꿈)과 겹친 공백
    assert parse_and_verify(raw, CH) is not None


@pytest.mark.parametrize("raw", [
    "not json",
    '{"found": true, "answer": "x", "citations": []}',                                  # 근거 없음
    '{"found": true, "answer": "x", "citations": [{"chunk_id": 99, "quote": "배수"}]}',  # 검색 안 된 조각
    '{"found": true, "answer": "x", "citations": [{"chunk_id": 7, "quote": "필터를 매일 교체하세요."}]}',  # 지어낸 인용
    '{"found": true, "answer": "x", "citations": [{"chunk_id": 7, "quote": "' + "가" * 151 + '"}]}',     # 150자 초과
    '{"found": true, "answer": "", "citations": [{"chunk_id": 7, "quote": "배수 필터를"}]}',              # 빈 답
    '["found", true]',                                                                   # 객체가 아님
])
def test_invalid_outputs_rejected(raw):
    assert parse_and_verify(raw, CH) is None


def test_not_found_answer():
    a = parse_and_verify('{"found": false, "answer": "", "citations": []}', CH)
    assert a == Answer(False, NOT_FOUND_MESSAGE, [])


# ── 떨어진 문장을 이어 붙인 인용(결정기록 054). 조각 글은 모두 지어낸 것 ──

FILTER = ("배수 필터를 청소하는 순서입니다.\n전원을 끄고 코드를 뽑으세요.\n그림 1 배수 필터의 위치\n"
          "필터를 왼쪽으로 돌려 빼세요.\n뜨거운 물은 절대로 넣지 마세요.\n이물질을 제거하고 다시 끼우세요.")
WRAPPED = ("세탁물을 넣고 문을 꼭\n닫은 다음에 물의 온도를\n40 ℃ 아래로 맞추세요.\n세탁이 끝나면 문을 여세요.\n"
           "배수가 되지 않을 때\n필터를 청소하세요.")
BULLETED = "주의하세요.\n• 세탁물을 넣으세요.\n• 세제를 정량만 넣으세요."


@pytest.mark.parametrize("content,quote,shown", [
    (FILTER, "전원을 끄고 코드를 뽑으세요. 필터를 왼쪽으로 돌려 빼세요.",
     "전원을 끄고 코드를 뽑으세요. … 필터를 왼쪽으로 돌려 빼세요."),
    (FILTER, "배수 필터를 청소하는 순서입니다. 필터를 왼쪽으로 돌려 빼세요. 이물질을 제거하고 다시 끼우세요.",
     "배수 필터를 청소하는 순서입니다. … 필터를 왼쪽으로 돌려 빼세요. … 이물질을 제거하고 다시 끼우세요."),
    (WRAPPED, "닫은 다음에 물의 온도를 40 ℃ 아래로 맞추세요. 배수가 되지 않을 때 필터를 청소하세요.",
     "닫은 다음에 물의 온도를 40 ℃ 아래로 맞추세요. … 배수가 되지 않을 때 필터를 청소하세요."),
    (BULLETED, "세탁물을 넣으세요. 세제를 정량만 넣으세요.", "세탁물을 넣으세요. … 세제를 정량만 넣으세요."),
    # 인용을 줄바꿈으로 나눠 적어도 같다. 이어진 부분 사이에는 표시를 넣지 않는다
    (FILTER, "배수 필터를 청소하는 순서입니다.\n전원을 끄고 코드를 뽑으세요.\n이물질을 제거하고 다시 끼우세요.",
     "배수 필터를 청소하는 순서입니다. 전원을 끄고 코드를 뽑으세요. … 이물질을 제거하고 다시 끼우세요."),
    # 문장 끝이 없어도 빈 줄 · 글머리 · 번호로 시작하는 줄의 앞에서는 건너뛸 수 있다
    ("필터 청소 준비하는 순서\n\n전원을 먼저 끄세요.\n필터를 돌려서 빼세요.", "필터 청소 준비하는 순서\n필터를 돌려서 빼세요.",
     "필터 청소 준비하는 순서 … 필터를 돌려서 빼세요."),
    ("필터 청소 준비하는 순서\n※ 전원을 먼저 끄세요.\n필터를 돌려서 빼세요.", "필터 청소 준비하는 순서\n필터를 돌려서 빼세요.",
     "필터 청소 준비하는 순서 … 필터를 돌려서 빼세요."),
    ("필터 청소 준비하는 순서\n1) 전원을 먼저 끄세요.\n필터를 돌려서 빼세요.", "필터 청소 준비하는 순서\n필터를 돌려서 빼세요.",
     "필터 청소 준비하는 순서 … 필터를 돌려서 빼세요."),
    ("필터 청소 준비하는 순서\n1.전원을 먼저 끄세요.\n필터를 돌려서 빼세요.", "필터 청소 준비하는 순서\n필터를 돌려서 빼세요.",
     "필터 청소 준비하는 순서 … 필터를 돌려서 빼세요."),
    # 같은 글이 두 번 있으면 건너뛰는 자리가 적은 쪽
    ("전원을 먼저 끄세요.\n그림을 보세요.\n전원을 먼저 끄세요.\n필터를 돌려서 빼세요.\n그림을 보세요.\n문을 닫고 켜세요.",
     "전원을 먼저 끄세요. 필터를 돌려서 빼세요. 문을 닫고 켜세요.",
     "전원을 먼저 끄세요. 필터를 돌려서 빼세요. … 문을 닫고 켜세요."),
])
def test_joined_sentences_pass_with_a_mark_at_each_gap(content, quote, shown):
    assert quote_to_show(quote, content) == shown


@pytest.mark.parametrize("content,quote", [
    (FILTER, "전원을 끄고 코드를 뽑으세요. 필터를 오른쪽으로 돌려 빼세요."),            # 바뀐 낱말
    (FILTER, "전원을 끄고 코드를 뽑으세요. 필터를 매일 새것으로 바꾸세요."),            # 없는 문장
    (FILTER, "필터를 왼쪽으로 돌려 빼세요. 전원을 끄고 코드를 뽑으세요."),              # 바뀐 차례
    (FILTER, "뜨거운 물은 절대로 이물질을 제거하고 다시 끼우세요."),                    # 문장 가운데를 건너뜀
    (FILTER, "전원을 끄고 이물질을 제거하고 다시 끼우세요."),
    (FILTER, "뜨거운 물은 절대로\n이물질을 제거하고 다시 끼우세요."),                  # 인용의 줄바꿈으로도 안 됨
    (FILTER, "전원을 끄고 코드를 뽑으세요. 넣지 마세요."),                              # 문장 가운데에서 시작
    (FILTER, "전원을 끄고 코드를 뽑으세요. 빼세요."),
    (FILTER, "전원을 끄고 코드를 뽑으세요. 왼쪽으로 돌려 빼세요."),                      # 10자가 넘어도 줄의 처음이 아님
    (WRAPPED, "세탁물을 넣고 문을 꼭\n40 ℃ 아래로 맞추세요."),                         # 줄이 넘어간 자리
    (WRAPPED, "닫은 다음에 물의 온도를\n세탁이 끝나면 문을 여세요."),                  # 숫자로 시작하는 줄은 번호가 아님
    (WRAPPED, "닫은 다음에 물의 온도를 60 ℃ 아래로 맞추세요. 배수가 되지 않을 때 필터를 청소하세요."),
    (BULLETED, "주의하세요. 세제를 정량만 넣으세요."),                                   # 10자가 안 되는 묶음
    ("1. 전원을 먼저 끄세요.\n2. 필터를 돌려서 빼세요.\n3. 이물질을 제거하세요.",
     "1. 전원을 먼저 끄세요. 2. 이물질을 제거하세요."),                                  # 번호의 내용을 건너뜀
    ("1. 전원을 먼저 끄세요. 2. 필터를 돌려서 빼세요.\n이물질을 제거하세요.",
     "1. 전원을 먼저 끄세요. 2. 이물질을 제거하세요."),                                  # 한 줄에 이어 적힌 번호도 같다
])
def test_joined_quotes_that_hide_or_change_something_are_rejected(content, quote):
    assert quote_to_show(quote, content) is None


def test_quote_in_chunk_is_shown_as_the_ai_wrote_it():
    quote = "전원을  끄고 코드를\n뽑으세요. 그림 1"
    assert quote_to_show(quote, FILTER) == quote


def test_quote_over_the_limit_after_marking_is_rejected():
    first, second = "가" * 73 + ".", "나" * 74 + "."
    content = f"{first}\n그림을 보세요.\n{second}"
    assert len(f"{first} {second}") == MAX_QUOTE and quote_to_show(f"{first} {second}", content) is None
    assert quote_to_show(f"{first} {second[2:]}", content.replace(second, second[2:])) == f"{first} … {second[2:]}"


def test_parse_and_verify_shows_the_marked_quote():
    chunks = [Chunk(7, "manual-washer-a", "manual", "A 세탁기 사용설명서", "https://example.com/a.pdf", 32, FILTER, 0.1),
              Chunk(9, "manual-washer-a", "manual", "A 세탁기 사용설명서", "https://example.com/a.pdf", 33, WRAPPED, 0.2)]

    def raw(quote):
        return json.dumps({"found": True, "answer": "답", "citations": [{"chunk_id": 7, "quote": quote}]}, ensure_ascii=False)

    joined = "전원을 끄고 코드를 뽑으세요. 필터를 왼쪽으로 돌려 빼세요."
    assert parse_and_verify(raw(joined), chunks).citations[0].quote == "전원을 끄고 코드를 뽑으세요. … 필터를 왼쪽으로 돌려 빼세요."
    assert parse_and_verify(raw("전원을 끄고 코드를 뽑으세요. 배수가 되지 않을 때 필터를 청소하세요."), chunks) is None  # 다른 조각의 문장


@pytest.mark.parametrize("quote,content", [
    ("가. " * 50, "가. " * 270),
    ("가.\n" * 50, "가.\n나 " * 200),
    (". " * 75, ". " * 400),
    ("전원을 끄고 켜세요. " * 12 + "없는 문장", "전원을 끄고 켜세요.\n나\n" * 60),
    (" " * 150, " \n" * 400),
])
def test_repeated_text_does_not_take_long(quote, content):
    started = time.perf_counter()
    quote_to_show(quote[:MAX_QUOTE], content[:800])
    assert time.perf_counter() - started < 0.5
