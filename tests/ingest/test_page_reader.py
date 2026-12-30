"""쪽 읽는 도구(사진으로 묻기 1단계 Task 2). 가짜 client로만 시험한다(AI 호출 0, 비용 0)."""
import base64
import io
import json
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from ingest import page_reader
from ingest.page_reader import PageRead, parse_pages, read_page, read_to_files, render_page


def _pdf(tmp_path, sizes=((595, 842),)):
    images = []
    for size in sizes:
        image = Image.new("RGB", size, "white")
        ImageDraw.Draw(image).text((40, 40), "ABC 123", fill="black")
        images.append(image)
    path = tmp_path / "sample.pdf"
    images[0].save(path, save_all=True, append_images=images[1:])
    return str(path)


def _client(text="읽은 글", status="completed", input_tokens=1000, output_tokens=200, error=None):
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        if error:
            raise error
        return SimpleNamespace(status=status, output_text=text, model="answered-model",
                               incomplete_details=SimpleNamespace(reason="max_output_tokens"),
                               usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens))
    return SimpleNamespace(responses=SimpleNamespace(create=create)), calls


# ── 그림 만들기 ──
def test_render_long_side_is_1856(tmp_path):
    pdf = _pdf(tmp_path, [(595, 842), (842, 595), (419, 595), (333, 777)])  # 세로·가로·작은 쪽·어중간한 비율
    for page in (1, 2, 3, 4):
        image = Image.open(io.BytesIO(render_page(pdf, page)))
        assert image.format == "PNG" and max(image.size) == 1856, page


def test_render_refuses_page_outside_pdf(tmp_path):
    for page in (0, 2):
        with pytest.raises(ValueError):
            render_page(_pdf(tmp_path), page)


# ── 요청과 응답 ──
def test_request_shape():
    client, calls = _client()
    result = read_page(b"png-bytes", effort="low", client=client)
    assert (result.text, result.input_tokens, result.output_tokens) == ("읽은 글", 1000, 200) and result.ms >= 0
    [sent] = calls
    assert sent["model"] == "gpt-6.1-terra" and sent["store"] is False and sent["reasoning"] == {"effort": "low"}
    assert sent["max_output_tokens"] == 6000
    system, user = sent["input"]
    prompt = (page_reader.PROMPT_DIR / "read_page_v2.txt").read_text(encoding="utf-8")
    assert system == {"role": "system", "content": prompt}
    url = "data:image/png;base64," + base64.b64encode(b"png-bytes").decode()
    assert user == {"role": "user", "content": [{"type": "input_image", "image_url": url, "detail": "high"}]}


def test_cost_uses_same_price_as_stage2():
    from measure.stage2 import PRICE_IN, PRICE_OUT
    assert (page_reader.PRICE_IN, page_reader.PRICE_OUT) == (PRICE_IN, PRICE_OUT)
    assert PageRead("글", 1_000_000, 1_000_000, 1, "gpt-6-luna").cost_usd == pytest.approx(0.60)


def test_incomplete_response_raises(tmp_path):
    client, _ = _client(text="반쪽 글", status="incomplete")
    with pytest.raises(RuntimeError) as e:
        read_page(b"png", effort="none", client=client)
    assert "max_output_tokens" in str(e.value) and "반쪽" not in str(e.value)
    out = tmp_path / "out"
    with pytest.raises(SystemExit) as stop:
        read_to_files(_pdf(tmp_path), [1], out, effort="none", client=client)
    assert "1쪽" in str(stop.value) and "반쪽" not in str(stop.value) and not (out / "001.txt").exists()


def test_empty_text_raises():
    client, _ = _client(text=" \n")
    with pytest.raises(RuntimeError):
        read_page(b"png", effort="none", client=client)


def test_only_two_prompts_and_two_models():
    assert set(page_reader.PROMPTS) == {"read_page_v1", "read_page_v2"}
    for name in page_reader.PROMPTS:
        assert page_reader.prompt_text(name).startswith("너는 가전 사용설명서")
    assert page_reader.MODELS == {"gpt-6-luna": (0.10, 0.50), "gpt-6.1-terra": (1.00, 5.00)}


def test_chosen_model_and_prompt():
    client, calls = _client()
    result = read_page(b"png", effort="low", client=client, model="gpt-6-luna", prompt="read_page_v1")
    [sent] = calls
    assert sent["model"] == "gpt-6-luna" and sent["reasoning"] == {"effort": "low"} and sent["max_output_tokens"] == 6000
    assert sent["input"][0]["content"] == page_reader.prompt_text("read_page_v1") != page_reader.prompt_text("read_page_v2")
    assert result.cost_usd == pytest.approx((1000 * 0.10 + 200 * 0.50) / 1_000_000)  # 그 모델의 단가
    assert result.answered_by == "answered-model"


@pytest.mark.parametrize("choice", [{"model": "gpt-6"}, {"prompt": "read_page_v3"}])
def test_other_model_or_prompt_is_refused_before_any_call(choice):
    client, calls = _client()
    with pytest.raises(ValueError):
        read_page(b"png", effort="low", client=client, **choice)
    assert calls == []


@pytest.mark.parametrize("option", [["--model", "gpt-6"], ["--prompt", "read_page_v3"]])
def test_main_refuses_other_model_or_prompt(monkeypatch, option):
    monkeypatch.setattr(page_reader, "_client", lambda: pytest.fail("client를 만들면 안 됨"))
    with pytest.raises(SystemExit):
        page_reader.main(["--doc-id", "manual-x", "--pdf", "x.pdf", "--pages", "1", "--effort", "low",
                          "--estimate-usd", "0.01", *option])


def test_main_passes_chosen_model_and_prompt(monkeypatch, tmp_path):
    client, calls = _client()
    monkeypatch.setattr(page_reader, "_client", lambda: client)
    page_reader.main(["--doc-id", "manual-x", "--pdf", _pdf(tmp_path), "--pages", "1", "--effort", "low", "--estimate-usd", "0.01",
                      "--page-limit-usd", "0.01", "--out", str(tmp_path / "out"), "--model", "gpt-6-luna", "--prompt", "read_page_v1"])
    [row] = [json.loads(x) for x in (tmp_path / "out" / "usage.jsonl").read_text(encoding="utf-8").splitlines()]
    assert calls[0]["model"] == "gpt-6-luna" and calls[0]["input"][0]["content"] == page_reader.prompt_text("read_page_v1")
    assert row["cost_usd"] == pytest.approx(0.0002) and row["model"] == "answered-model"


def test_unread_page_is_kept_empty_and_not_read_again(tmp_path):
    client, calls = _client(text="반쪽 글", status="incomplete")
    out, pdf = tmp_path / "out", _pdf(tmp_path, [(300, 400)] * 2)
    read_to_files(pdf, [1, 2], out, effort="low", client=client, keep_unread=True)
    read_to_files(pdf, [1, 2], out, effort="low", client=client, keep_unread=True)
    assert len(calls) == 2 and (out / "001.txt").read_bytes() == (out / "002.txt").read_bytes() == b""
    rows = [json.loads(line) for line in (out / "usage.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["page"] for r in rows] == [1, 2] and all(r["cost_usd"] > 0 for r in rows)  # 값은 치렀다


# ── 여러 쪽 읽기 ──
def test_pages_are_written_with_usage(tmp_path, capsys):
    client, calls = _client(text="첫 줄\r\n둘째 줄")
    out = tmp_path / "out"
    read_to_files(_pdf(tmp_path, [(300, 400)] * 3), [1, 3], out, effort="none", client=client)
    assert (out / "001.txt").read_bytes() == (out / "003.txt").read_bytes() == "첫 줄\n둘째 줄\n".encode("utf-8")
    rows = [json.loads(line) for line in (out / "usage.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["page"] for r in rows] == [1, 3] and len(calls) == 2
    assert {"input_tokens", "output_tokens", "ms", "cost_usd"} <= rows[0].keys()
    assert "줄" not in capsys.readouterr().out  # 화면에는 쪽 번호와 숫자만


def test_existing_page_is_not_read_again(tmp_path):
    client, calls = _client()
    out = tmp_path / "out"
    out.mkdir()
    (out / "001.txt").write_bytes("대조해 고친 글\n".encode("utf-8"))
    read_to_files(_pdf(tmp_path), [1], out, effort="none", client=client)
    assert calls == [] and (out / "001.txt").read_bytes() == "대조해 고친 글\n".encode("utf-8")


@pytest.mark.parametrize("choice, stops, passes", [
    ({}, 11901, 11900), ({"model": "gpt-6.1-terra"}, 11901, 11900),  # 0.0119달러
    ({"model": "gpt-6-luna"}, 15751, 15750)])  # 0.00105 × 1.5 = 0.001575달러
def test_first_page_over_estimate_stops(tmp_path, choice, stops, passes):
    pdf = _pdf(tmp_path, [(300, 400)] * 2)
    client, calls = _client(input_tokens=stops, output_tokens=0)
    with pytest.raises(SystemExit):
        read_to_files(pdf, [1, 2], tmp_path / "out", effort="none", client=client, **choice)
    assert len(calls) == 1 and (tmp_path / "out" / "001.txt").exists()  # 값을 치른 첫 쪽은 남긴다
    client, calls = _client(input_tokens=passes, output_tokens=0)
    read_to_files(pdf, [1, 2], tmp_path / "under", effort="none", client=client, **choice)
    assert len(calls) == 2


def test_no_page_limit_reads_on(tmp_path):  # 비교 도구는 한 번의 실행에서 첫 쪽 하나만 본다
    client, calls = _client(input_tokens=1_000_000)
    read_to_files(_pdf(tmp_path, [(300, 400)] * 2), [1, 2], tmp_path / "out", effort="none", client=client, page_limit_usd=None)
    assert len(calls) == 2


@pytest.mark.parametrize("option, tokens", [([], 11901), (["--model", "gpt-6-luna"], 15751)])
def test_main_uses_the_page_limit_of_the_model(monkeypatch, tmp_path, option, tokens):
    client, calls = _client(input_tokens=tokens, output_tokens=0)
    monkeypatch.setattr(page_reader, "_client", lambda: client)
    with pytest.raises(SystemExit, match="상한"):
        page_reader.main(["--doc-id", "manual-x", "--pdf", _pdf(tmp_path, [(300, 400)] * 2), "--pages", "1-2", "--effort", "low",
                          "--estimate-usd", "0.03", "--out", str(tmp_path / "out"), *option])
    assert len(calls) == 1


def test_raised_page_limit_reads_on_without_reading_again(monkeypatch, tmp_path):
    client, calls = _client(input_tokens=6000, output_tokens=2000)
    monkeypatch.setattr(page_reader, "_client", lambda: client)
    argv = ["--doc-id", "manual-x", "--pdf", _pdf(tmp_path, [(300, 400)] * 3), "--pages", "1-3", "--effort", "none",
            "--estimate-usd", "0.01", "--out", str(tmp_path / "out")]
    with pytest.raises(SystemExit):
        page_reader.main(argv)
    page_reader.main([*argv, "--page-limit-usd", "0.018"])
    assert len(calls) == 3 and len(list((tmp_path / "out").glob("*.txt"))) == 3


@pytest.mark.parametrize("limit", ["0", "-1", "nan", "inf", "1.01", "x"])
def test_page_limit_outside_budget_is_refused(monkeypatch, limit):
    monkeypatch.setattr(page_reader, "_client", lambda: pytest.fail("client를 만들면 안 됨"))
    with pytest.raises(SystemExit):
        page_reader.main(["--doc-id", "manual-x", "--pdf", "x.pdf", "--pages", "1", "--effort", "none",
                          "--estimate-usd", "0.01", "--page-limit-usd", limit])


def test_api_error_stops_with_name_only(tmp_path):
    client, calls = _client(error=ConnectionError("비밀 글"))
    with pytest.raises(SystemExit) as e:
        read_to_files(_pdf(tmp_path, [(300, 400)] * 2), [1, 2], tmp_path / "out", effort="none", client=client)
    assert len(calls) == 1 and "ConnectionError" in str(e.value) and "비밀" not in str(e.value)


def test_page_outside_pdf_stops_before_any_call(tmp_path):
    client, calls = _client()
    with pytest.raises(ValueError):
        read_to_files(_pdf(tmp_path), [1, 2], tmp_path / "out", effort="none", client=client)
    assert calls == []


# ── 명령 ──
def test_parse_pages():
    assert parse_pages("1-3") == [1, 2, 3] and parse_pages("79,80") == [79, 80] and parse_pages("5") == [5]
    for bad in ("", "0-2", "3-1", "a", "1-"):
        with pytest.raises(ValueError):
            parse_pages(bad)


@pytest.mark.parametrize("estimate", ["0", "-1", "nan", "1.01"])
def test_main_refuses_estimate_outside_budget(monkeypatch, estimate):
    monkeypatch.setattr(page_reader, "_client", lambda: pytest.fail("client를 만들면 안 됨"))
    with pytest.raises(SystemExit):
        page_reader.main(["--doc-id", "manual-x", "--pdf", "x.pdf", "--pages", "1", "--effort", "none",
                          "--estimate-usd", estimate])


def test_changed_prompt_stops_before_any_call(monkeypatch, tmp_path):
    (tmp_path / "read_page_v2.txt").write_text("바뀐 요청문", encoding="utf-8")
    monkeypatch.setattr(page_reader, "PROMPT_DIR", tmp_path)
    monkeypatch.setattr(page_reader, "_client", lambda: pytest.fail("client를 만들면 안 됨"))
    with pytest.raises(SystemExit, match="해시"):
        page_reader.checked_client(0.001, "read_page_v2")


def test_main_default_out_is_read_pages_folder(monkeypatch, tmp_path):
    from ingest import read_pages
    client, _ = _client()
    monkeypatch.setattr(page_reader, "_client", lambda: client)
    monkeypatch.setattr(read_pages, "READ_DIR", tmp_path / "read")
    page_reader.main(["--doc-id", "manual-x", "--pdf", _pdf(tmp_path), "--pages", "1", "--effort", "none",
                      "--estimate-usd", "0.002"])
    assert read_pages.page_path("manual-x", 1).read_bytes() == "읽은 글\n".encode("utf-8")
