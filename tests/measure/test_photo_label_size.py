"""라벨 사진의 크기와 요청문을 견주는 도구. 사진 · 글 · 해시는 모두 지어낸 것이고 AI를 부르지 않는다."""
import base64
import hashlib
import io
import json
import subprocess
from types import SimpleNamespace

import httpx
import openai
import pytest
from PIL import Image

from app.photo.jpeg import jpeg_size
from app.photo.read import PROMPT_DIR
from measure import photo_api
from measure import photo_confirm as pc
from measure import photo_label_size as ls

LEDGER = "| 23 | 라벨 | 0.2500 | | |\n"
RULE = "- **(321)** 기준\n"
SERIAL = "0TEST0FAKE"
OLD = [f"l{n:02d}" for n in range(1, 11)]
NAMES = {n: f"AB{n:02d}TEST" for n in range(1, 16)}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def jpeg(width, height, exif=False):
    data, info = io.BytesIO(), Image.Exif()
    info[0x0112] = 1
    Image.new("L", (width, height), 90).save(data, "JPEG", **({"exif": info} if exif else {}))
    return data.getvalue()


def status_error(status):
    return openai.APIStatusError("비밀", response=httpx.Response(status, request=httpx.Request("POST", "https://example.com")), body=None)


def prompt(name):
    return (PROMPT_DIR / f"photo_label_{name}.txt").read_bytes().replace(b"\r\n", b"\n").decode()


class FakeOpenAI:
    """사진 자리에 적힌 이름과 요청문으로 답을 고른다. 고르지 않은 사진은 정답을 낸다."""

    def __init__(self):
        self.calls, self.sent, self.replies, self.responses = [], [], {}, self

    def create(self, **kwargs):
        system, user = kwargs["input"]
        name = base64.b64decode(user["content"][0]["image_url"].split(",")[1]).decode()
        version = {prompt("v1"): "v1", prompt("v2"): "v2"}[system["content"]]
        self.sent.append(kwargs)
        self.calls.append(f"{name}-{version}")
        big = name.startswith("2576")
        texts, tokens = self.replies.get(self.calls[-1], ([OLD_NAME if name in OLD else NAMES[int(name.split("-")[1])]], 6200 if big else 1300))
        texts = texts.pop(0) if texts and isinstance(texts[0], list) else texts
        if isinstance(texts, Exception):
            raise texts
        return SimpleNamespace(output_text=json.dumps({"model_names": texts}), model="answered",
                               usage=SimpleNamespace(input_tokens=tokens, output_tokens=40))

    def close(self):
        pass


OLD_NAME = "CD34TEST"


@pytest.fixture
def lab(tmp_path, monkeypatch):
    repo, out = tmp_path / "repo", tmp_path / "repo" / "out"
    for folder in (repo / "measure", out / "practice", out / "confirm", out / "compare", out / "label-size" / "1024", out / "label-size" / "2576"):
        folder.mkdir(parents=True)

    def photo(path, name):
        path.write_bytes(name.encode())
        return {"sha256": sha(name.encode()), "width": 1, "height": 1}
    photos = [{"no": n, "model": NAMES[n], "source_sha256": "0"} | {
        str(size): photo(out / "label-size" / str(size) / f"{n:02d}.jpg", f"{size}-{n:02d}") for size in (1024, 2576) if size == 2576 or n > 10}
        for n in NAMES]
    (repo / "measure" / "size.json").write_text(json.dumps({"browser": "x", "photos": photos}), encoding="utf-8")
    old = [{"id": i, "set": "label", "answers": [OLD_NAME], "model_id": None, "serial": SERIAL,
            "sha256": photo(out / "practice" / f"{i}.jpg", i)["sha256"]} for i in OLD]
    old.append({"id": "p01", "set": "display"})

    def row(id_, texts):
        return {"id": id_, "kind": "names" if texts else "unreadable", "texts": texts, "reason": "ok", "ms": 2000, "cost_usd": 0.0014}
    before = {out / "confirm" / "label.jsonl": [row(n, [NAMES[n]] if n == 6 else []) for n in range(1, 11)],
              out / "label-v2.jsonl": [row(f"{n:02d}", [NAMES[n]] if n < 3 else []) for n in range(1, 11)] + [row("m01-front", [])],
              out / "compare" / "terra-low.jsonl": [row(i, [OLD_NAME]) for i in OLD]}
    for path, rows in before.items():
        path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8", newline="\n")
    report = RULE + LEDGER + "".join(sha(p.read_bytes()) + "\n" for p in before)
    (repo / "photo.md").write_text(report, encoding="utf-8")
    client = FakeOpenAI()
    for name, value in {"ROOT": repo, "REPORT": repo / "photo.md", "load_env": lambda: None}.items():
        monkeypatch.setattr(pc, name, value)
    for name, value in {"OUT": out, "ITEMS": repo / "measure" / "size.json", "load_env": lambda: None, "_client": lambda tool: client,
                        "load_items": lambda: old, "photo_path": lambda tool, item: out / "practice" / f"{item['id']}.jpg"}.items():
        monkeypatch.setattr(ls, name, value)
    monkeypatch.setattr(photo_api, "RETRY_SECONDS", ())
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-for-test")

    def git(*args):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *args],
                       check=True, capture_output=True)

    def commit():
        git("add", "measure", "photo.md")
        git("commit", "-q", "--allow-empty", "-m", "x")
    state = SimpleNamespace(repo=repo, out=out, client=client, report=report, commit=commit, path=out / "label-size.jsonl", before=list(before))
    state.read = lambda usd="0.2500": ls.main(["read", "--estimate-usd", usd])

    def score(capsys):
        with pc.REPORT.open("a", encoding="utf-8") as f:
            f.write(sha(state.path.read_bytes()) + "\n")
        commit()
        capsys.readouterr()
        ls.main(["score"])
        return capsys.readouterr().out
    state.score = score
    git("init", "-q")
    commit()
    return state


# ── 준비 ──
@pytest.mark.ui
def test_prepare_makes_both_sizes_with_the_page_code(tmp_path, monkeypatch):
    first, again = tmp_path / "라벨사진", tmp_path / "라벨사진-다시"
    first.mkdir()
    again.mkdir()
    for n in range(1, 11):
        (first / f"AB{n:02d}TEST-1.jpg").write_bytes(jpeg(1512, 2016) if n == 1 else jpeg(300 + n, 200))
    new = {}
    for n in range(11, 16):
        (again / f"AB{n}TEST-3.jpg").write_bytes(jpeg(*((2576, 1932) if n == 11 else (4000, 3000) if n == 12 else (400 + n, 200)), exif=n == 11))
        new[n] = (f"AB{n}TEST-3.jpg", sha((again / f"AB{n}TEST-3.jpg").read_bytes()))
    items = {"label": {"photos": [{"no": n, "source_sha256": sha(p.read_bytes())} for n, p in enumerate(sorted(first.iterdir()), 1)]}}
    (tmp_path / "items.json").write_text(json.dumps(items), encoding="utf-8")
    monkeypatch.setattr(pc, "SOURCE", tmp_path)
    monkeypatch.setattr(pc, "ITEMS", tmp_path / "items.json")
    monkeypatch.setattr(ls, "OUT", tmp_path / "out")
    monkeypatch.setattr(ls, "ITEMS", tmp_path / "size.json")
    monkeypatch.setattr(ls, "NEW", new)
    ls.main(["prepare"])
    photos = {p["no"]: p for p in json.loads((tmp_path / "size.json").read_text(encoding="utf-8"))["photos"]}
    size = lambda n, side: (photos[n][side]["width"], photos[n][side]["height"])
    assert size(1, "2576") == (1512, 2016) and "1024" not in photos[1]  # 앞의 10장은 1024를 다시 만들지 않는다
    assert (size(11, "2576"), size(11, "1024")) == ((2576, 1932), (1024, 768))
    assert (size(12, "2576"), size(12, "1024")) == ((2576, 1932), (1024, 768))
    assert size(15, "2576") == size(15, "1024") == (415, 200)  # 키우지 않는다
    data = (tmp_path / "out" / "label-size" / "2576" / "11.jpg").read_bytes()
    assert jpeg_size(data) == (2576, 1932) and b"Exif" not in data and sha(data) == photos[11]["2576"]["sha256"]
    assert photos[11]["model"] == "AB11TEST" and photos[11]["source_sha256"] == new[11][1]
    with pytest.raises(SystemExit, match="이미"):
        ls.main(["prepare"])


@pytest.mark.parametrize("extra", ["other.jpg", None])
def test_prepare_stops_when_the_photos_are_not_the_five(tmp_path, monkeypatch, extra):
    (tmp_path / "라벨사진-다시").mkdir()
    (tmp_path / "라벨사진-다시" / "AB11TEST-3.jpg").write_bytes(b"changed" if extra is None else b"x")
    if extra:
        (tmp_path / "라벨사진-다시" / extra).write_bytes(b"x")
    monkeypatch.setattr(pc, "SOURCE", tmp_path)
    monkeypatch.setattr(ls, "OUT", tmp_path / "out")
    monkeypatch.setattr(ls, "ITEMS", tmp_path / "size.json")
    monkeypatch.setattr(ls, "NEW", {11: ("AB11TEST-3.jpg", sha(b"x"))})
    monkeypatch.setattr(pc, "shrink", lambda *a, **k: pytest.fail("줄이면 안 됨"))
    with pytest.raises(SystemExit, match="다시 찍은"):
        ls.main(["prepare"])


@pytest.mark.parametrize("made", [jpeg(2577, 10), jpeg(20, 10, exif=True), b"not a jpeg", jpeg(20, 10) + bytes(2 * 1024 * 1024)], ids=["side", "exif", "form", "bytes"])
def test_checks_what_the_browser_made(made):
    with pytest.raises(SystemExit, match="3"):
        ls._check_made({3: made}, 2576)


# ── 부르는 값 ──
@pytest.mark.parametrize("size,version,detail", [(1024, "v1", "high"), (1024, "v2", "high"), (2576, "v1", "original"), (2576, "v2", "original")])
def test_only_prompt_and_detail_differ_from_the_service_call(monkeypatch, size, version, detail):
    env = {"OPENAI_API_KEY": "fake-key-for-test"}
    plain, swapped = FakeOpenAI(), FakeOpenAI()
    photo_api.read(ls.SMALL_TOOL, "label", b"1024-11", env=env, client=plain)
    row = photo_api.read(ls.SMALL_TOOL, "label", b"1024-11", env=env, client=ls._Swap(swapped, size, version))
    [want], [got] = plain.sent, swapped.sent
    want["input"][0]["content"], want["input"][1]["content"][0]["detail"] = prompt(version), detail
    assert got == want and got["store"] is False and row["texts"] == ["AB11TEST"]


def test_changed_prompt_file_stops(monkeypatch):
    monkeypatch.setitem(ls.PROMPTS, "v2", ("photo_label_v2.txt", "0" * 64))
    with pytest.raises(SystemExit, match="해시"):
        ls._Swap(FakeOpenAI(), 2576, "v2")


# ── 읽기 ──
def test_reads_50_in_order_once(lab, capsys):
    lab.read()
    calls = lab.client.calls
    assert calls[0] == "2576-11-v1" and len(calls) == len(set(calls)) == 50
    want = {f"2576-{n:02d}-{v}" for n in range(1, 16) for v in ("v1", "v2")} | {f"1024-{n}-{v}" for n in range(11, 16) for v in ("v1", "v2")}
    assert set(calls) == want | {f"{i}-v2" for i in OLD}  # 앞의 10장 1024와 옛 그림의 v1은 다시 읽지 않는다
    rows = pc.read_rows(lab.path)
    assert (rows[0]["size"], rows[0]["prompt"], rows[0]["no"]) == (2576, "v1", "11")
    out = capsys.readouterr().out
    assert sha(lab.path.read_bytes()) in out and "answered" in out and "TEST" not in out
    with pytest.raises(SystemExit, match="이미"):
        lab.read("0.0001")
    assert len(calls) == 50


@pytest.mark.parametrize("texts,tokens", [([status_error(400)], 0), ([TimeoutError()], 0), (["AB11TEST"], 5599), (["AB11TEST"], 9500)])
def test_stops_after_the_first_photo(lab, texts, tokens):
    if isinstance(texts[0], Exception):
        texts = texts[0]
    lab.client.replies["2576-11-v1"] = (texts, tokens)
    for _ in range(2):  # 다시 돌려도 더 부르지 않는다
        with pytest.raises(SystemExit, match="첫 장"):
            lab.read("0.2000")
    assert lab.client.calls == ["2576-11-v1"]


def test_stops_over_the_estimate(lab):
    lab.client.replies |= {f"2576-{n:02d}-v1": ([NAMES[n]], 60_000) for n in range(1, 11)}
    with pytest.raises(SystemExit, match="0.2500"):
        lab.read()
    assert len(lab.client.calls) < 10


@pytest.mark.parametrize("break_it,says", [("rule", "321"), ("ledger", "장부"), ("code", "measure"), ("photo", "2576-03"), ("old", "l04"), ("estimate", "장부")])
def test_read_stops_before_calling(lab, break_it, says):
    usd = "0.2500"
    if break_it in ("rule", "ledger"):  # 적었어도 커밋하지 않았으면 없는 것이다
        pc.REPORT.write_text(lab.report.replace(RULE if break_it == "rule" else LEDGER, ""), encoding="utf-8")
        lab.commit()
        pc.REPORT.write_text(lab.report, encoding="utf-8")
    elif break_it == "code":
        (lab.repo / "measure" / "new.py").write_text("", encoding="utf-8")
    elif break_it == "photo":
        (lab.out / "label-size" / "2576" / "03.jpg").write_bytes(b"x")
    elif break_it == "old":
        (lab.out / "practice" / "l04.jpg").write_bytes(b"x")
    else:
        usd = "0.2501"
    with pytest.raises(SystemExit, match=says):
        lab.read(usd)
    assert lab.client.calls == []


def test_failed_photo_is_read_once_more(lab, capsys):
    first = lab.client.create

    def flaky(**kwargs):
        reply = first(**kwargs)
        if lab.client.calls[-1] == "1024-12-v2":
            raise status_error(500)
        return reply
    lab.client.create = flaky
    lab.read()
    assert lab.client.calls.count("1024-12-v2") == 2 and lab.client.calls[-1] == "1024-12-v2"
    with pytest.raises(SystemExit, match="1024-v2-12"):
        lab.score(capsys)


# ── 세기 ──
def test_score_needs_every_recorded_sha(lab, capsys):
    lab.read()
    with pytest.raises(SystemExit, match="label-size.jsonl"):
        ls.main(["score"])
    lab.before[0].write_text(lab.before[0].read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="label.jsonl"):
        lab.score(capsys)


def line(out, name):
    return next(ln for ln in out.splitlines() if ln.startswith(f"| {name} |"))


def test_score_table_and_choice(lab, capsys):
    lab.client.replies |= {"2576-01-v1": ([], 6200), "1024-12-v1": ([], 1300), "2576-14-v2": (["AB14TEST", "ZZ99TEST"], 6300)}
    lab.read()
    out = lab.score(capsys)
    assert line(out, "1024 · v1").startswith("| 1024 · v1 | 4/5 | 못 읽음 | 5 · 0 · 10 | 0 | 덮은 사진 | 0 |")  # 앞의 10장에서 6번 하나
    assert line(out, "1024 · v2").startswith("| 1024 · v2 | 5/5 | 맞음 | 7 · 0 · 8 | 0 | 덮은 사진 | 0 |")
    assert line(out, "2576 · v1").startswith("| 2576 · v1 | 5/5 | 맞음 | 14 · 0 · 1 | 0 | 덮은 사진 | 0 |")
    assert line(out, "2576 · v2").startswith("| 2576 · v2 | 5/5 | 맞음 | 15 · 0 · 0 | 0 | 덮은 사진 | 1 |")
    assert "고른 것: 2576 · v2" in out and "TEST" not in out
    assert "| v1(앞에서 잰 것) | 10 · 0 · 0 | 0 | 0 |" in out and "| v2 | 10 · 0 · 0 | 0 | 0 |" in out


@pytest.mark.parametrize("replies,chosen", [
    ({}, "2576 · v1"),                                                                   # 15장이 같으면 싼 v1
    ({"2576-01-v1": ([], 6200)}, "2576 · v2"),
    ({f"{i}-v2": ([], 2700) for i in OLD[:3]} | {"2576-01-v1": ([], 6200)}, "2576 · v1"),   # 옛 그림 7장이면 v2 · 2576은 못 쓴다
    ({"l01-v2": ([OLD_NAME, f"S/N {SERIAL}"], 2700), "2576-01-v1": ([], 6200)}, "2576 · v1"),  # 제조번호
    ({"2576-03-v1": (["ZZ99TEST"], 6200), "2576-03-v2": (["ZZ99TEST"], 6300)}, "1024 · v2"),  # 틀림이 하나라도 있으면 못 쓴다
    ({f"{s}-{n}-{v}": ([], 6200) for s in (1024, 2576) for n in (11, 12) for v in ("v1", "v2")}, "없음")])
def test_choice_follows_the_rule(lab, capsys, replies, chosen):
    lab.client.replies |= replies
    lab.read()
    assert f"고른 것: {chosen}" in lab.score(capsys)
