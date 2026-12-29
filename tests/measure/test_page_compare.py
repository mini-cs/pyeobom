"""쪽 읽기 도구 비교(사진으로 묻기 1단계 Task 3). 정답 글과 출력은 모두 지어낸 짧은 글이다."""
import hashlib
import json
import random
from types import SimpleNamespace

import pytest

from ingest import page_reader
from measure import page_compare as pc
from measure.page_api import ApiPage, PageApiError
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


@pytest.mark.parametrize("answer, output, expected", [
    ("1 배수 필터", "1. 배수 필터", (1, 1)),
    ("1 분리하세요", "1. 분리하세요", (1, 1)),
    ("600 WW90T3100KW", "600\nWW90T3100KW", (2, 2)),
    ("0.5mL", "0.5m", (0, 1)),
    ("0.5mL", "0.5 ml", (1, 1)),
    ("1588-3366", "1588–3366", (1, 1)),
    ("1588-3366", "1588 - 3366", (1, 1)),
    ("1588-3366", "1588-3386", (0, 1)),
    ("7 일 이내", "7일이내", (1, 1)),
    ("3 분 후", "3 초 후", (0, 1)),
    ("5 회정도", "5회 정도", (1, 1)),
    ("10분 동안", "10 분동안", (1, 1)),
    ("10분", "10", (0, 1)),
    ("1개월", "1개", (0, 1)),
    ("3kg", "3", (0, 1)),
    ("5kg 5", "5 5kg", (2, 2)),
    ("2분 2분 2분", "2분", (1, 3)),
    ("4C", "4", (0, 1)),
    ("4", "4C", (0, 1)),
    ("UB 5kg", "Ub 5KG", (2, 2)),
    ("220V/60Hz", "220 V / 60 Hz", (2, 2)),
    ("600x850x600 mm", "600 × 850 × 600mm", (3, 3)),
    ("80~120℃", "80∼120°C", (2, 2)),
    ("1\n분리하세요", "1", (1, 1)),
    ("{OC|0C}", "0C", (1, 1)),
    ("{OC|0C}", "oc", (1, 1)),
    ("{OC|0C}", "DC", (0, 1)),
    ("{OC|0C}\nOC", "OC", (1, 2)),
    ("{OC|0C}\nOC", "0C OC", (2, 2)),
])
def test_token_rule_cases(answer, output, expected):  # 채팅 Claude가 준 29줄(token_rule.py의 CASES)
    assert token_hits(answer, output) == expected


@pytest.mark.parametrize("token, is_value", [("600mm", True), ("0.5mL", True), ("3분", True), ("1588-3366", True),
                                             ("4C", False), ("WW90T3100KW", False), ("{5C|SC}", False)])
def test_value_splits_numbers_from_codes(token, is_value):  # score의 "숫자 · 단위"와 "코드 · 모델명" 나누기
    assert bool(pc.VALUE.fullmatch(token)) is is_value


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


@pytest.fixture
def luna(places, monkeypatch):
    """문서 둘의 네 쪽을 읽는 가짜 luna. 부른 쪽마다 정한 비용(기본 0.0018달러, 처음 상한 0.001575를 넘음)이 든다."""
    state = SimpleNamespace(calls=[], cost={}, unread=set())
    monkeypatch.setattr(pc, "PAGES", [("manual-x", 1), ("manual-x", 2), ("manual-y", 1), ("manual-y", 2)])
    monkeypatch.setattr(pc, "pdf_path", lambda doc_id: doc_id)
    state.prompts = []
    monkeypatch.setattr(pc, "checked_client", lambda estimate_usd, prompt: state.prompts.append(prompt) or "client")
    monkeypatch.setattr(page_reader, "_page_count", lambda pdf: 2)
    monkeypatch.setattr(page_reader, "render_page", lambda pdf, page: (pdf, page))

    def read(key, *, effort, client, model, prompt):
        state.calls.append(key)
        state.chosen = (effort, model, prompt)
        if key in state.unread:
            raise page_reader.UnreadPage("끝까지 오지 않음", page_reader.PageRead("반쪽", 5000, 0, 1, "gpt-6-luna"))
        return page_reader.PageRead("글", round(state.cost.get(key, 0.0018) * 10_000_000), 0, 1, "gpt-6-luna")  # 비용은 늘 luna 단가로 센다
    monkeypatch.setattr(page_reader, "read_page", read)
    return state


def test_luna_goes_on_after_approved_page_limit(luna):
    with pytest.raises(SystemExit):
        pc.main(["run", "luna-none", "--estimate-usd", "0.01"])
    assert luna.calls == [("manual-x", 1)]
    pc.main(["run", "luna-none", "--estimate-usd", "0.01", "--page-limit-usd", "0.002"])
    assert luna.calls == pc.PAGES  # 빠진 쪽만 이어 읽고, 앞서 읽은 쪽은 다시 부르지 않는다
    with pytest.raises(SystemExit, match="이미"):  # 모두 있으면 멈춘다
        pc.main(["run", "luna-none", "--estimate-usd", "0.01", "--page-limit-usd", "0.002"])
    assert len(luna.calls) == 4


@pytest.mark.parametrize("tool", list(pc.OPENAI_TOOLS))
def test_page_reader_defaults_do_not_change_compared_tools(luna, monkeypatch, tool):
    """쪽 읽는 도구의 기본값(결정 (290))이 바뀌어도 비교 도구는 잰 때와 같은 모델 · 요청문 · 첫 쪽 상한으로 읽는다."""
    monkeypatch.setattr(pc, "SECOND_PAGES", [("manual-x", 1), ("manual-x", 2)])
    seen = []
    monkeypatch.setattr(pc, "read_to_files", lambda *a, **kw: seen.append(kw) or True)
    pc.main(["run", tool, "--estimate-usd", "0.01"])
    pc.main(["run", tool, "--estimate-usd", "0.01", "--page-limit-usd", "0.0119"])
    assert {(kw["effort"], kw["model"], kw["prompt"]) for kw in seen} == {pc.OPENAI_TOOLS[tool]}
    first = [kw["page_limit_usd"] for kw in seen if kw["page_limit_usd"] is not None]
    assert first == [pytest.approx(0.001575), 0.0119]


def test_only_first_page_of_a_run_is_checked(luna):
    luna.cost = {("manual-x", 1): 0.001, ("manual-x", 2): 0.001}  # 두 번째 문서의 쪽만 비싸다
    pc.main(["run", "luna-low", "--estimate-usd", "0.01"])
    assert luna.calls == pc.PAGES


def test_first_new_page_is_checked_when_first_document_is_done(luna):
    luna.cost = {("manual-x", 1): 0.001, ("manual-x", 2): 0.001}
    for page in (1, 2):
        path = pc.output_path("luna-low", "manual-x", page)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("글", encoding="utf-8")
    with pytest.raises(SystemExit):  # 이 실행에서 처음 부른 쪽은 두 번째 문서의 첫 쪽이다
        pc.main(["run", "luna-low", "--estimate-usd", "0.01"])
    assert luna.calls == [("manual-y", 1)]


def test_pages_and_tools_are_fixed():
    assert len(pc.PAGES) == 12 and pc.PAGES[-1] == ("manual-samsung-wd90h25", 79)
    assert pc.TOOLS == ("luna-none", "luna-low", "kordoc", "tesseract")


# ── 더한 PDF 도구(PaddleOCR-VL · OvisOCR3) ──
@pytest.mark.parametrize("text, expected", [
    (r"$40^{\circ}\mathrm{C}$ 이하", "40°C 이하"),
    (r"$0.05 \sim 0.8$ MPa", "0.05 ~ 0.8 MPa"),
    ("WD90H25AH*", "WD90H25AH*"),
    ("220 V", "220 V"),
    ("$ 표시", "$ 표시"),
    (r"\(40 ^ \circ\) 와 \[600 \times 850\]", "40 ° 와 600 × 850"),
    ("$$\n3 \\div 2 \\pm 1\n$$", "\n3 ÷ 2 ± 1\n"),
    (r"$a \le b \leq c \ge d \geq e$", "a ≤ b ≤ c ≥ d ≥ e"),
    (r"$1 \rightarrow 2 \to 3 \cdot 4 \%$", "1 → 2 → 3 · 4 %"),
    (r"$\text{최대} \; 5 \, \mathbf{kg} \quad x_{1}^{2}$", "최대   5   kg   x12"),
    (r"$\left(1\right) \top$", r"\left(1\right) \top"),  # \le와 \to가 다른 명령의 앞부분을 바꾸지 않는다
    (r"밖의 \times 와 x_1 {그대로}", r"밖의 \times 와 x_1 {그대로}"),
    ("5 $\n6 $", "5 $\n6 $"),  # 줄을 넘어 짝짓지 않는다
])
def test_formula_to_plain(text, expected):
    assert pc.formula_to_plain(text) == expected


def test_new_tools_change_formula_then_markdown():
    text = "# $40^{\\circ}\\mathrm{C}$\n<table><tr><td>코드</td><td>$4 \\times 5$</td></tr></table>"
    for tool in ("paddleocr-vl", "ovisocr3"):
        assert pc.to_plain(tool, text).split() == ["40°C", "코드", "4", "×", "5"]
    assert "\\circ" in pc.to_plain("kordoc", text)


@pytest.fixture
def script(places, monkeypatch):
    """도구의 가상환경 대신 결과 파일을 쓰는 가짜. skip에 든 그림은 읽지 못한 쪽이다."""
    state = SimpleNamespace(calls=[], skip=set(), code=0)
    monkeypatch.setattr(pc, "REST", [("manual-x", 6), ("manual-z", 1)])
    monkeypatch.setattr(pc, "pdf_path", lambda doc_id: doc_id)
    monkeypatch.setattr(pc, "render_page", lambda pdf, page: f"{pdf} {page}".encode())
    python = pc.OUT / "venv" / "ovisocr3" / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True)
    python.write_text("")

    def run(command, **kwargs):
        state.calls.append(command)
        result, pngs = command[2], command[3:]
        rows = [{"file": p, "text": f"# 글 {i}\n$4 \\times 5$", "ms": 10 + i} for i, p in enumerate(pngs) if p not in state.skip]
        with open(result, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        return SimpleNamespace(returncode=state.code, stdout="도구의 기록 {\"file\": 1}")
    monkeypatch.setattr(pc.subprocess, "run", run)
    pc.main(["render"])
    return state


def test_run_script_tool_reads_result_file_once(script):
    pc.main(["run", "ovisocr3"])
    [command] = script.calls
    assert command[0] == str(pc.OUT / "venv" / "ovisocr3" / "Scripts" / "python.exe")
    assert command[1].replace("\\", "/").endswith("experiments/photo_read/run_ovisocr3.py")
    assert command[3:] == [str(pc.png_path(d, p)) for d, p in pc.PAGES]
    assert pc.output_path("ovisocr3", "manual-y", 79).read_text(encoding="utf-8") == "글 1\n4 × 5"
    raw = pc.OUT / "compare" / "raw" / "ovisocr3" / "manual-y" / "079.md"
    assert raw.read_text(encoding="utf-8") == "# 글 1\n$4 \\times 5$"  # 바꾸기 전의 글
    usage = (pc.output_path("ovisocr3", "manual-y", 79).parent / "usage.jsonl").read_text(encoding="utf-8")
    assert json.loads(usage) == {"page": 79, "ms": 11, "cost_usd": 0}
    with pytest.raises(SystemExit, match="이미"):
        pc.main(["run", "ovisocr3"])
    assert len(script.calls) == 1


def test_run_script_tool_names_missing_page_and_does_not_retry(script):
    script.skip, script.code = {str(pc.png_path("manual-y", 79))}, 1
    with pytest.raises(SystemExit, match="manual-y 79쪽"):
        pc.main(["run", "ovisocr3"])
    assert pc.output_path("ovisocr3", "manual-x", 5).exists() and not pc.output_path("ovisocr3", "manual-y", 79).exists()
    with pytest.raises(SystemExit, match="이미"):
        pc.main(["run", "ovisocr3"])


def test_run_script_tool_needs_its_environment(script):
    with pytest.raises(SystemExit, match="가상환경"):
        pc.main(["run", "paddleocr-vl"])
    assert script.calls == []


def test_rest_reads_other_pages_and_copies_compared_ones(script):
    with pytest.raises(SystemExit, match="79쪽"):  # 비교 출력이 다 있어야 한다
        pc.main(["rest", "ovisocr3"])
    pc.main(["run", "ovisocr3"])
    pc.main(["rest", "ovisocr3"])
    read = pc.OUT / "read" / "ovisocr3"
    assert sorted(p.relative_to(read).as_posix() for p in read.rglob("*.txt")) == [
        "manual-x/005.txt", "manual-x/006.txt", "manual-y/079.txt", "manual-z/001.txt"]
    assert script.calls[1][3:] == [str(pc.png_path("manual-x", 6)), str(pc.png_path("manual-z", 1))]
    assert pc.png_path("manual-z", 1).read_bytes() == b"manual-z 1"
    assert (read / "manual-y" / "079.txt").read_bytes() == pc.output_path("ovisocr3", "manual-y", 79).read_bytes()
    with pytest.raises(SystemExit, match="이미"):
        pc.main(["rest", "ovisocr3"])
    assert len(script.calls) == 2


def test_rest_keeps_going_without_failed_page(script, capsys):
    pc.main(["run", "ovisocr3"])
    script.skip = {str(pc.png_path("manual-x", 6))}
    pc.main(["rest", "ovisocr3"])
    assert "manual-x 6쪽" in capsys.readouterr().out
    assert (pc.OUT / "read" / "ovisocr3" / "manual-z" / "001.txt").exists()
    assert not (pc.OUT / "read" / "ovisocr3" / "manual-x" / "006.txt").exists()


def test_score_with_tools_and_heading(script):
    pc.main(["score"])
    before = pc.REPORT.read_text(encoding="utf-8")
    pc.main(["run", "ovisocr3"])
    pc.main(["score", "--tools", "ovisocr3", "--heading", "## 더한 도구"])
    report = pc.REPORT.read_text(encoding="utf-8")
    added = report.removeprefix(before)
    assert report.startswith(before) and added.lstrip().startswith("## 더한 도구\n")
    assert "| ovisocr3 | manual-y | 79 |" in added and "kordoc" not in added and "출력 없음" not in added
    assert (pc.OUT / "compare" / "extra-ovisocr3.md").exists()
    with pytest.raises(SystemExit):  # 같은 제목이 이미 있다
        pc.main(["score", "--tools", "ovisocr3", "--heading", "## 더한 도구"])
    for lone in (["--tools", "ovisocr3"], ["--heading", "## 다른 제목"]):
        with pytest.raises(SystemExit):
            pc.main(["score", *lone])
    assert pc.REPORT.read_text(encoding="utf-8") == report


# ── 키가 필요한 PDF 도구(run · smoke) ──
@pytest.fixture
def api(places, monkeypatch):
    """세 쪽을 읽는 가짜 API. errors에 든 쪽은 그 오류를 낸다. .env와 네트워크는 쓰지 않는다."""
    state = SimpleNamespace(calls=[], errors={}, text="# 제목\n\n| 코드 | $4 \\times 5$ |\n|---|---|\n\n<table><tr><td>세탁</td><td>5분</td></tr></table>")
    monkeypatch.setattr(pc, "PAGES", [("manual-x", 5), ("manual-x", 6), ("manual-y", 79)])
    monkeypatch.setattr(pc, "load_env", lambda: None)

    def read(tool, png, *, client, env):
        state.calls.append(png.decode())
        if error := state.errors.get(png.decode()):
            raise error
        return ApiPage(state.text, 0.005, {"model": "m-1"})
    monkeypatch.setattr(pc, "read_page_markdown", read)
    for doc_id, page in pc.PAGES:
        png = pc.png_path(doc_id, page)
        png.parent.mkdir(parents=True, exist_ok=True)
        png.write_bytes(f"{doc_id} {page}".encode())
    return state


def test_run_api_tool_saves_plain_and_raw_text(api):
    pc.main(["run", "upstage-parse"])
    assert api.calls == ["manual-x 5", "manual-x 6", "manual-y 79"]
    assert pc.output_path("upstage-parse", "manual-y", 79).read_text(encoding="utf-8").split() == [
        "제목", "코드", "4", "×", "5", "세탁", "5분"]  # 마크다운 표와 HTML 표
    raw = pc.OUT / "compare" / "raw" / "upstage-parse" / "manual-y" / "079.md"
    assert raw.read_text(encoding="utf-8") == api.text
    [row] = [json.loads(x) for x in (pc.output_path("upstage-parse", "manual-y", 79).parent / "usage.jsonl").read_text().splitlines()]
    assert row.pop("ms") >= 0 and row == {"page": 79, "cost_usd": 0.005, "detail": {"model": "m-1"}}
    with pytest.raises(SystemExit, match="이미"):
        pc.main(["run", "upstage-parse"])
    assert len(api.calls) == 3


def test_run_api_tool_reads_only_missing_pages(api):
    api.errors = {"manual-x 6": PageApiError("azure-layout", "HTTP 400")}
    with pytest.raises(SystemExit, match="manual-x 6쪽"):  # 한 쪽의 오류로 나머지를 잃지 않는다
        pc.main(["run", "azure-layout"])
    assert pc.output_path("azure-layout", "manual-y", 79).exists()
    api.errors = {}
    pc.main(["run", "azure-layout"])
    assert api.calls == ["manual-x 5", "manual-x 6", "manual-y 79", "manual-x 6"]


def test_run_api_tool_stops_on_same_error_twice(api):
    api.errors = {"manual-x 5": PageApiError("llamaparse", "HTTP 400"), "manual-x 6": PageApiError("llamaparse", "HTTP 400")}
    with pytest.raises(SystemExit, match="두 쪽"):
        pc.main(["run", "llamaparse"])
    assert api.calls == ["manual-x 5", "manual-x 6"]


def test_api_tools_do_not_read_rest(api):
    with pytest.raises(SystemExit):
        pc.main(["rest", "llamaparse"])
    assert api.calls == []


def test_smoke_shows_no_text(api, capsys):
    png = pc.OUT / "smoke" / "006.png"
    png.parent.mkdir()
    png.write_bytes(b"smoke")
    pc.main(["smoke", "llamaparse"])
    out = capsys.readouterr().out
    assert api.calls == ["smoke"] and (png.parent / "llamaparse.md").read_text(encoding="utf-8") == api.text
    assert "m-1" in out and "0.005" in out and "제목" not in out and "세탁" not in out
    api.errors = {"smoke": PageApiError("llamaparse", "응답 모양이 다름", ["job", "job.status"])}
    with pytest.raises(SystemExit, match="job.status"):
        pc.main(["smoke", "llamaparse"])


def test_rest_pages_are_fixed():
    assert len(pc.REST) == 43 and len(set(pc.REST) | set(pc.PAGES)) == 55
    assert pc.REST[-2:] == [("manual-samsung-wd90h25", 80), ("manual-lg-sq06fa1wds", 1)]


# ── 더 재는 도구(시험 1 · 시험 2) ──
def test_second_pages_and_tools_are_fixed():
    assert [p for _, p in pc.SECOND_PAGES] == [4, 6, 8, 18, 20, 22, 30, 31, 34, 36, 44, 48]
    assert {d for d, _ in pc.SECOND_PAGES} == {"manual-samsung-ww90t"} and not set(pc.SECOND_PAGES) & set(pc.PAGES)
    assert pc.SECOND_TOOLS == ("luna-low-v1", "luna-low-v2", "llamaparse-default", "llamaparse-v2")
    for tool in ("terra-low", "gemini-hydrogen", "gemini-hydrogen-strict", "claude-opus", "upstage-parse", "luna-low",
                 "terra-low-strict", "luna-low-strict", "llamaparse-strict", "claude-opus-strict"):
        assert pc.pages_of(tool) == pc.PAGES
    assert all(pc.pages_of(tool) == pc.SECOND_PAGES for tool in pc.SECOND_TOOLS)


@pytest.mark.parametrize("tool, chosen", [
    ("luna-none", ("none", "gpt-6-luna", "read_page_v1")), ("luna-low", ("low", "gpt-6-luna", "read_page_v1")),
    ("terra-low", ("low", "gpt-6.1-terra", "read_page_v1")), ("luna-low-v2", ("low", "gpt-6-luna", "read_page_v2")),
    ("terra-low-strict", ("low", "gpt-6.1-terra", "read_page_v2")), ("luna-low-strict", ("low", "gpt-6-luna", "read_page_v2"))])
def test_openai_tools_choose_model_and_prompt(luna, monkeypatch, tool, chosen):
    monkeypatch.setattr(pc, "SECOND_PAGES", [("manual-y", 2)])
    pc.main(["run", tool, "--estimate-usd", "0.01", "--page-limit-usd", "0.01"])
    assert luna.chosen == chosen and luna.prompts == [chosen[2]]
    assert luna.calls == ([("manual-y", 2)] if tool == "luna-low-v2" else pc.PAGES)


def test_unread_openai_page_does_not_stop_the_run(luna):
    luna.unread = {("manual-x", 2)}
    pc.main(["run", "terra-low", "--estimate-usd", "0.01", "--page-limit-usd", "0.01"])
    assert luna.calls == pc.PAGES and pc.output_path("terra-low", "manual-x", 2).read_bytes() == b""
    with pytest.raises(SystemExit, match="이미"):  # 못 읽은 쪽도 다시 부르지 않는다
        pc.main(["run", "terra-low", "--estimate-usd", "0.01"])


@pytest.mark.parametrize("tool", ["claude-opus", "claude-opus-strict", "luna-low-v1"])
def test_given_texts_are_only_scored(places, tool):
    assert tool in pc.GIVEN_TOOLS
    with pytest.raises(SystemExit):
        pc.main(["run", tool])


@pytest.mark.parametrize("tool", ["claude-opus", "claude-opus-strict"])
def test_text_without_usage_is_scored(places, tool):
    for doc_id, page in pc.PAGES:
        path = pc.output_path(tool, doc_id, page)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"세탁 {page}분\n코드 4C\n", encoding="utf-8")
    pc.output_path(tool, "manual-y", 79).write_text("", encoding="utf-8")
    pc.main(["score", "--tools", tool, "--heading", "## 더 잰 도구"])
    report = pc.REPORT.read_text(encoding="utf-8")
    assert f"| {tool} | 0.5294 | 2/4 (50.0%) | 1/2 | 1/2 | 0 | - | - |" in report  # 시간과 비용은 비교하지 않는다
    assert f"- {tool}: 못 읽은 쪽 manual-y 79쪽" in report


def test_second_tools_are_scored_with_corrected_texts(places, monkeypatch):
    from ingest import read_pages
    data = "세탁 20분\n코드 5C\n".encode()
    monkeypatch.setattr(pc, "SECOND_PAGES", [("manual-x", 6)])
    monkeypatch.setattr(read_pages, "READ_DIR", places / "read_pages")
    monkeypatch.setattr(read_pages, "MANIFEST", places / "read_pages.json")
    read_pages.page_path("manual-x", 6).parent.mkdir(parents=True)
    read_pages.page_path("manual-x", 6).write_bytes(data)
    read_pages.MANIFEST.write_text(json.dumps({"manual-x": {"6": hashlib.sha256(data).hexdigest()}}), encoding="utf-8")
    old = pc.OUT / "read" / "low" / "manual-x"  # luna-low v1은 이미 읽은 글을 그대로 쓴다
    old.mkdir(parents=True)
    (old / "006.txt").write_text("세탁 20분\n코드 SC\n", encoding="utf-8")
    (old / "usage.jsonl").write_text(json.dumps({"page": 6, "ms": 70, "cost_usd": 0.002}) + "\n")
    with pytest.raises(SystemExit, match="쪽이 다른"):
        pc.main(["score", "--tools", "luna-low-v1", "kordoc", "--heading", "## 시험 2"])
    pc.main(["score", "--tools", "luna-low-v1", "--heading", "## 시험 2"])
    assert "| 1/2 (50.0%) | 1/1 | 0/1 | 0 | 70 | 0.0020000 |" in pc.REPORT.read_text(encoding="utf-8")
    read_pages.page_path("manual-x", 6).write_text("바뀐 글", encoding="utf-8")
    with pytest.raises(SystemExit, match="6쪽"):
        pc.main(["score", "--tools", "luna-low-v1", "--heading", "## 다시"])


@pytest.mark.parametrize("tool", ["gemini-hydrogen", "gemini-hydrogen-strict"])
def test_gemini_text_is_kept_as_it_is(api, tool):
    api.text = "제목 | 5분\n- 4C\n"
    pc.main(["run", tool])
    assert pc.output_path(tool, "manual-y", 79).read_text(encoding="utf-8") == api.text  # luna와 같은 요청문이라 바꾸지 않는다


def test_day_limit_stops_and_names_pages_left(api):
    from measure.page_api import DAY_LIMIT
    api.errors = {"manual-x 6": PageApiError("gemini-hydrogen", DAY_LIMIT)}
    with pytest.raises(SystemExit, match="manual-x 6쪽, manual-y 79쪽"):
        pc.main(["run", "gemini-hydrogen"])
    assert api.calls == ["manual-x 5", "manual-x 6"]


def test_second_api_tool_reads_second_pages(api, monkeypatch):
    monkeypatch.setattr(pc, "SECOND_PAGES", [("manual-x", 6)])
    pc.main(["run", "llamaparse-v2"])
    assert api.calls == ["manual-x 6"]
