"""저장된 출력에 고친 인용 검사를 돌리는 도구(결정기록 054). 조각 글은 모두 지어낸 것."""
import json
import random

import pytest

from app.answer.check import parse_and_verify
from app.retrieval.search import Chunk
from measure import quote_check as qc

FILTER = ("배수 필터를 청소하는 순서입니다.\n전원을 끄고 코드를 뽑으세요.\n그림 1 배수 필터의 위치\n"
          "필터를 왼쪽으로 2번 돌려 빼세요.\n뜨거운 물은 절대로 넣지 마세요.\n이물질을 제거하고 다시 끼우세요.")
OTHER = "세탁이 모두 끝나면 문을 활짝 열어 두세요."
CHUNKS = [Chunk(7, "manual-a", "manual", "A 설명서", "https://example.com/a.pdf", 32, FILTER, 0.0),
          Chunk(8, "manual-a", "manual", "A 설명서", "https://example.com/a.pdf", 33, OTHER, 0.0)]
EXACT = "전원을 끄고 코드를 뽑으세요."
JOINED = "전원을 끄고 코드를 뽑으세요. 필터를 왼쪽으로 2번 돌려 빼세요."


def out(quote, answer="답", chunk_id=7, found=True):
    return json.dumps({"found": found, "answer": answer, "citations": [{"chunk_id": chunk_id, "quote": quote}] if found else []}, ensure_ascii=False)


def test_old_check_is_the_one_before_the_change():
    old = qc.old_check()
    assert old(out(EXACT), CHUNKS).found and old(out(JOINED), CHUNKS) is None
    assert parse_and_verify(out(JOINED), CHUNKS) is not None


@pytest.mark.parametrize("raw,reason", [
    (out("전원을 끄고 선을 뽑으세요."), "낱말이 다름"),
    (out("전원을 끄고 뽑으세요."), "자리가 아님"),                                # 낱말은 모두 있지만 문장 가운데를 건너뜀
    (out("전원을 끄고 코드를 뽑으세요. 절대로 넣지 마세요. 이물질을 제거하고 다시 끼우세요."), "자리가 아님"),
    (out("코드를 전원을 끄고 뽑으세요."), "낱말의 차례가 다름"),                     # 낱말은 모두 있지만 차례가 바뀜
    (out("이물질을 제거하고 다시 끼우세요. 전원을 끄고 코드를 뽑으세요."), "차례가 다름"),
    (out("전원을 끄고 코드를 뽑으세요. 필터를"), "짧음"),
    (out(OTHER), "다른 조각"),
    (out(EXACT, chunk_id=99), "검색 안 된 조각 번호"),
    (out("가" * 151), "150자 초과"),
    ("JSON 아님", "그 밖"),
])
def test_reason_says_why_the_new_check_rejects(raw, reason):
    assert parse_and_verify(raw, CHUNKS) is None
    assert qc.reason(raw, CHUNKS) == reason


def test_fakes_cover_every_kind_and_are_repeatable():
    made = qc.fakes(JOINED, FILTER, [OTHER], random.Random(1))
    assert {k for k, _ in made} == set(qc.KINDS)
    assert made == qc.fakes(JOINED, FILTER, [OTHER], random.Random(1))
    by = {k: [f for kk, f in made if kk == k] for k in qc.KINDS}
    assert all("2번" not in f for f in by["숫자를 바꿈"])
    assert by["차례를 바꿈"] == ["필터를 왼쪽으로 2번 돌려 빼세요. 전원을 끄고 코드를 뽑으세요."]
    assert by["다른 조각의 문장을 붙임"] == [f"{JOINED} {OTHER}"]
    assert all(len(fs) == len(set(fs)) <= qc.DRAWS and JOINED not in fs for fs in by.values())


def test_fake_test_counts_made_left_out_and_passed():
    result = qc.try_fakes([(JOINED, FILTER, [OTHER])], qc.old_check())
    assert set(result) == set(qc.KINDS) and all(r["통과"] == [] for r in result.values())
    assert result["차례를 바꿈"]["만듦"] == 1
    # 같은 문장이 되풀이되어 바꾼 차례가 실제로도 있으면 뺀다
    twice = "전원을 먼저 끄세요.\n그림을 보세요.\n필터를 돌려서 빼세요.\n그림을 보세요.\n전원을 먼저 끄세요."
    order = qc.try_fakes([("전원을 먼저 끄세요. 필터를 돌려서 빼세요.", twice, [])], qc.old_check())["차례를 바꿈"]
    assert order == {"만듦": 0, "뺌": 1, "통과": []}


def record(outputs, found, answer, ids="7|8"):
    return {"file": "f", "id": "q1", "method": "m0", "question": "질문", "model": "model-a", "raw_outputs": outputs,
            "row": {"found": found, "answer": answer, "retrieved_chunk_ids": ids, "human_verdict": "오답"}}


def test_replay_uses_only_answers_whose_chunks_reproduce_the_saved_result():
    texts = {c.id: c for c in CHUNKS}
    old = qc.old_check()
    same = qc.replay(record([out(JOINED), out(JOINED)], "False", "설명서에서 찾지 못했어요."), texts, old)
    assert same["skip"] is None and same["now"] is None and same["new"].answer == "답"
    assert qc.replay(record([out(JOINED)], "True", "답"), texts, old)["skip"] == "저장된 결과와 다름"      # 첫 답이 통과했다는데 걸림
    assert qc.replay(record([out(EXACT)], "True", "다른 답"), texts, old)["skip"] == "저장된 결과와 다름"
    assert qc.replay(record([out(EXACT)], "True", "답", ids="7|99"), texts, old)["skip"] == "조각의 글을 찾지 못함"


def test_replay_ignores_how_the_csv_ends_its_lines():
    r = qc.replay(record([out(EXACT, "하나\n둘")], "True", "하나\r\n둘"), {c.id: c for c in CHUNKS}, qc.old_check())
    assert r["skip"] is None and qc.same_answer(r["now"], r["new"])


def test_replay_shows_the_first_output_that_passes():
    texts, old = {c.id: c for c in CHUNKS}, qc.old_check()
    r = qc.replay(record([out(JOINED, "첫 답"), out(EXACT, "둘째 답")], "True", "둘째 답"), texts, old)
    assert (r["now"].answer, r["new"].answer) == ("둘째 답", "첫 답")
    r = qc.replay(record([out("없는 글입니다."), out("없는 글", found=False)], "False", "설명서에서 찾지 못했어요."), texts, old)
    assert r["now"] is None and r["new"] is None


def test_sheet_hides_where_each_answer_came_from():
    texts, old = {c.id: c for c in CHUNKS}, qc.old_check()
    dropped = record([out(JOINED, "첫 답"), out(JOINED, "둘째 답")], "False", "설명서에서 찾지 못했어요.")
    replaced = record([out(JOINED, "첫 답"), out(EXACT, "둘째 답")], "True", "둘째 답") | {"file": "g"}
    same = record([out(EXACT, "그대로")], "True", "그대로") | {"file": "h"}
    done = [qc.replay(r, texts, old) for r in (dropped, replaced, same)]
    sheet, key, sources = qc.sheet([r for r in done if qc.changed(r)], {"model-a": "A 세탁기"}, random.Random(1))
    assert sheet.count("## r01") == 1 and "r02" not in sheet and sheet.count("첫 답") == 1  # 모델 · 질문 · 답이 같으면 하나
    assert "A 세탁기" in sheet and "둘째 답" not in sheet
    assert [(k["file"], k["now"]) for k in key] == [("f", "못 찾음"), ("g", "두 번째 답")] and len({k["no"] for k in key}) == 1
    assert key[1]["now_verdict"] == "오답"
    assert [c["id"] for c in sources[0]["chunks"]] == [7] and sources[0]["chunks"][0]["content"] == FILTER
    assert "file" not in json.dumps(sources) and "now" not in sources[0]


def test_sheet_keeps_the_same_question_about_two_models_apart():
    texts, old = {c.id: c for c in CHUNKS}, qc.old_check()
    rec = record([out(JOINED), out(JOINED)], "False", "설명서에서 찾지 못했어요.")
    done = [qc.replay(rec | {"model": m}, texts, old) for m in ("model-a", "model-b")]
    text, key, sources = qc.sheet(done, {"model-a": "A 세탁기", "model-b": "B 세탁기"}, random.Random(1))
    assert "## r02" in text and len({k["no"] for k in key}) == 2 and {s["model"] for s in sources} == {"A 세탁기", "B 세탁기"}


def test_model_is_found_by_number_and_question():
    asked = [("c1", "5C가 떠요", "a"), ("c2", "5C가 떠요", "b"), ("q1", "문이 안 열려요", "a")]
    assert [qc.model_for(i, q, asked) for i, q in (("c2", "5C가 떠요"), ("다른 번호", "문이 안 열려요"))] == ["b", "a"]
    with pytest.raises(SystemExit):
        qc.model_for("다른 번호", "5C가 떠요", asked)
