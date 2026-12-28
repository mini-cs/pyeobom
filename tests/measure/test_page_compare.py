"""쪽 읽기 도구 비교(사진으로 묻기 1단계 Task 3). 정답 글과 출력은 모두 지어낸 짧은 글이다."""
import hashlib
import json
import random
from types import SimpleNamespace

import pytest

from measure import page_compare as pc
from measure.page_compare import char_error_rate, extra_lines, line_errors, normalize, token_hits, tokens

ANSWER = "배수 점검\n코드: {5C|SC}\n‘배수 필터’를 “2분” 동안 헹구세요 · 220V/60Hz\n크기 600x850x600 mm\n전화 1588-0000"


def _plain_count(line: str, text: str) -> int:
    """표를 채우는 단순 계산: line을 text 안 가장 비슷한 곳에 맞췄을 때의 고칠 글자 수."""
    prev = [0] * (len(text) + 1)
    for i, a in enumerate(line, 1):
        cur = [i]
        for j, b in enumerate(text, 1):
            cur.append(min(prev[j - 1] + (a != b), prev[j] + 1, cur[j - 1] + 1))
        prev = cur
    return min(prev)


def test_line_errors_matches_plain_count():
    rng = random.Random(42)
    for _ in range(2000):
        line = "".join(rng.choices("가나다5", k=rng.randint(0, 12)))
        text = "".join(rng.choices("가나다5", k=rng.randint(0, 30)))
        assert line_errors(line, text) == _plain_count(line, text), (line, text)


# ── 글자 오류 비율 ──
def test_order_does_not_matter():
    assert char_error_rate("가나다\n라마바", "라마바\n가나다") == 0.0


def test_error_rate_counts_missing_text():
    assert char_error_rate("가나다라\n마바사아", "가나다라") == pytest.approx(0.5)
    assert char_error_rate("가나다라", "") == 1.0


def test_quote_shapes_are_not_errors():
    answer = "‘가’ “나” '다' \"라\""
    for output in ("'가' \"나\" ‘다’ “라”", "가 나 다 라"):
        assert char_error_rate(answer, output) == 0.0


def test_normalize_drops_marks_only():
    assert normalize("· 가—나 |*# 3∼4\ufeff ℃") == "가나3~4°C"


def test_display_code_alternatives_have_no_error():
    for output in ("코드: 5C 확인", "코드: SC 확인"):
        assert char_error_rate("코드: {5C|SC} 확인", output) == 0.0
    assert char_error_rate("코드: {5C|SC} 확인", "코드: 4C 확인") > 0


def test_answer_as_output_is_perfect():
    hit, total = token_hits(ANSWER, ANSWER)
    assert char_error_rate(ANSWER, ANSWER) == 0.0 and hit == total > 0 and extra_lines(ANSWER, ANSWER) == []


# ── 숫자 · 코드 · 단위 ──
def test_wrong_digit_is_counted():
    assert token_hits("1588-3366", "1588-3386") == (0, 1)


def test_repeated_value_needs_every_copy():
    assert token_hits("2분 2분 2분", "2분") == (1, 3)


def test_display_code_alternatives():
    assert token_hits("{OC|0C}", "0C") == token_hits("{OC|0C}", "OC") == (1, 1)
    assert token_hits("{OC|0C}", "DC") == (0, 1)


def test_alternative_does_not_take_a_plain_copy():
    assert token_hits("{OC|0C}\nOC", "OC") == (1, 2) and token_hits("{OC|0C}\nOC", "0C OC") == (2, 2)


def test_case_is_ignored():
    assert token_hits("UB 5kg", "Ub 5KG") == (2, 2) and token_hits("OC", "oc") == (1, 1)


def test_size_with_x_splits():
    assert tokens("600x850x600 mm") == ["600", "850", "600mm"] == tokens("600×850×600mm")


def test_number_does_not_join_next_line():
    assert tokens("1\n분리하세요") == ["1"]


# ── 원문에 없는 글 ──
def test_extra_lines_finds_invented_text():
    output = "배수 점검\n코드: SC\n이 그림은 세탁기를 보여 줍니다\n네\n크기 600x850x600 mm"
    assert extra_lines(ANSWER, output) == ["이 그림은 세탁기를 보여 줍니다"]


# ── 채점(score) ──
@pytest.fixture
def places(monkeypatch, tmp_path):
    """두 쪽짜리 가짜 자료. 정답 글 해시 목록, 정답 글, 도구 하나의 출력을 만든다."""
    pages = [("manual-x", 5), ("manual-y", 79)]
    monkeypatch.setattr(pc, "PAGES", pages)
    monkeypatch.setattr(pc, "OUT", tmp_path / "photo")
    monkeypatch.setattr(pc, "ANSWERS", tmp_path / "page_answers.json")
    monkeypatch.setattr(pc, "REPORT", tmp_path / "photo.md")
    hashes = {}
    for doc_id, page in pages:
        data = f"세탁 {page}분\n코드 4C".encode("utf-8")
        path = pc.answer_path(doc_id, page)
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
        hashes[doc_id] = {str(page): hashlib.sha256(data).hexdigest()}
        out = pc.output_path("kordoc", doc_id, page)
        out.parent.mkdir(parents=True)
        out.write_text(f"세탁 {page}분\n코드 4C\n지어낸 문장입니다", encoding="utf-8")
        (out.parent / "usage.jsonl").write_text(json.dumps({"page": page, "ms": page * 100, "cost_usd": 0.001}) + "\n")
    pc.ANSWERS.write_text(json.dumps(hashes), encoding="utf-8")
    pc.REPORT.write_text("# 리포트\n", encoding="utf-8")
    return tmp_path


def test_score_writes_numbers_to_report_and_text_outside_git(places):
    pc.main(["score"])
    report = pc.REPORT.read_text(encoding="utf-8")
    assert report.startswith("# 리포트\n") and "| kordoc | 0.0000 | 4/4 (100.0%) | 2/2 | 2/2 | 2 | 4200 | 0.0010000 |" in report
    assert "| kordoc | manual-y | 79 | 0.0000 | 2/2 |" in report  # 쪽마다 값: 표 · 그림 · 본문으로 나눠 볼 때 쓴다
    assert "지어낸" not in report and "세탁" not in report
    assert "tesseract: 출력 없음" in report
    extra = (pc.OUT / "compare" / "extra-kordoc.md").read_text(encoding="utf-8")
    assert extra.count("지어낸 문장입니다") == 2
    with pytest.raises(SystemExit):  # 결과가 이미 있으면 덧붙이거나 바꾸지 않는다
        pc.main(["score"])
    assert pc.REPORT.read_text(encoding="utf-8") == report


def test_score_stops_on_changed_answer(places):
    pc.answer_path("manual-x", 5).write_text("바뀐 정답", encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        pc.main(["score"])
    assert "5쪽" in str(e.value) and "바뀐" not in str(e.value)
    assert pc.REPORT.read_text(encoding="utf-8") == "# 리포트\n"


def test_score_stops_on_missing_answer_or_page(places):
    pc.output_path("kordoc", "manual-y", 79).unlink()  # 두 쪽 중 한 쪽만 있는 도구는 채점하지 않는다
    with pytest.raises(SystemExit, match="79쪽"):
        pc.main(["score"])
    pc.ANSWERS.write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="5쪽"):
        pc.main(["score"])


# ── 도구 돌리기(run) ──
def test_run_local_tool_writes_plain_text_once(places, monkeypatch):
    calls = []

    def fake_node(tool, pngs):
        calls.append((tool, [p.name for p in pngs]))
        return [{"file": str(p), "text": "# 제목\n| 코드 | 4C |\n|---|---|", "ms": 12} for p in pngs]
    monkeypatch.setattr(pc, "_node_ocr", fake_node)
    for doc_id, page in pc.PAGES:
        png = pc.png_path(doc_id, page)
        png.parent.mkdir(parents=True)
        png.write_bytes(b"png")
    with pytest.raises(SystemExit):  # 이미 출력이 있는 도구는 다시 돌리지 않는다
        pc.main(["run", "kordoc"])
    assert calls == []
    pc.main(["run", "tesseract"])
    assert calls == [("tesseract", ["005.png", "079.png"])]
    text = pc.output_path("tesseract", "manual-x", 5).read_text(encoding="utf-8")
    assert "4C" in text
    [row] = [json.loads(x) for x in (pc.output_path("tesseract", "manual-x", 5).parent / "usage.jsonl").read_text().splitlines()]
    assert row == {"page": 5, "ms": 12, "cost_usd": 0}


def test_kordoc_markdown_becomes_plain():
    assert pc.to_plain("kordoc", "# 제목\n| 코드 | 4C |\n|---|---|") == "제목\n코드 4C"
    assert pc.to_plain("tesseract", "# 그대로 | 4C") == "# 그대로 | 4C"


def test_tool_output_with_line_separator_is_one_row(monkeypatch, tmp_path):
    # JSON.stringify는 U+2028을 그대로 내므로 splitlines()로 자르면 한 줄이 둘로 갈라진다
    out = "".join(json.dumps({"file": f, "text": "가\u2028나", "ms": 1}, ensure_ascii=False) + "\n" for f in ("a", "b"))
    monkeypatch.setattr(pc.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=out))
    assert [r["text"] for r in pc._node_ocr("kordoc", [tmp_path / "a.png", tmp_path / "b.png"])] == ["가\u2028나"] * 2


def test_run_luna_needs_estimate(places):
    with pytest.raises(SystemExit, match="estimate"):
        pc.main(["run", "luna-none"])


def test_pages_and_tools_are_fixed():
    assert len(pc.PAGES) == 12 and pc.PAGES[-1] == ("manual-samsung-wd90h25", 79)
    assert pc.TOOLS == ("luna-none", "luna-low", "kordoc", "tesseract")
