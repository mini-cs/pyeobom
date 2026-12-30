"""표시창 자리 찾기를 재는 도구. 사진 · 네모 · 해시는 모두 지어낸 것이고 AI를 부르지 않는다."""
import base64
import hashlib
import json
import subprocess
from types import SimpleNamespace

import httpx
import openai
import pytest

from measure import photo_box as pb
from measure import photo_confirm as pc

LIT = [0.4, 0.4, 0.6, 0.5]
PANEL = [0.35, 0.35, 0.65, 0.55]
SCENE = [f"s{n:02d}" for n in range(1, 17)]
PRACTICE = [f"p{n:02d}" for n in range(1, 17)]
CONFIRM = [f"{n:02d}" for n in range(1, 25)]
RIGHT, CUT = (400, 400, 600, 500), (500, 400, 600, 500)


def sha(data):
    return hashlib.sha256(data).hexdigest()


# ── 세는 법 ──
def test_grow_is_the_one_the_screen_uses():
    [box, small] = pb.grow([[0.3, 0.4, 0.7, 0.6], [0.5, 0.5, 0.6, 0.55]])
    assert box == pytest.approx([0.26, 0.38, 0.74, 0.62]) and small == pytest.approx([0.48, 0.48, 0.62, 0.57])


@pytest.mark.parametrize("box,panel,result", [
    (None, PANEL, "못 찾음"), (LIT, PANEL, "맞음"), ([0.0, 0.0, 0.1, 0.1], PANEL, "잘림"),
    ([0.409, 0.4, 0.6, 0.5], PANEL, "맞음"), ([0.411, 0.4, 0.6, 0.5], PANEL, "잘림"),  # 너비 0.2의 5%는 0.01
    ([0.4, 0.4, 0.6, 0.496], PANEL, "맞음"), ([0.4, 0.4, 0.6, 0.494], PANEL, "잘림"),  # 높이 0.1의 5%는 0.005
    ([0.1, 0.2, 0.9, 0.42 + 0.0], PANEL, "잘림"), ([0.1, 0.3, 0.9, 0.52], PANEL, "맞음"), ([0.1, 0.3, 0.9, 0.53], PANEL, "넓음"),  # panel 0.06의 3배
    ([0, 0, 1, 1], None, "맞음")])
def test_judge(box, panel, result):
    assert pb.judge({"lit": LIT} | ({"panel": panel} if panel else {}), box) == result


def tally(right, cut, ms, usd=0.0002):
    return {"맞음": ["x"] * right, "잘림": ["x"] * cut, "ms": ms, "usd": usd}


def test_rule_a_and_the_order_of_choosing():
    assert pb.passes("practice", tally(27, 2, 3000)) and pb.passes("confirm", tally(20, 2, 3000))
    for bad in (tally(26, 2, 3000), tally(27, 3, 3000), tally(27, 2, 3000.1)):
        assert not pb.passes("practice", bad)
    assert not pb.passes("confirm", tally(19, 0, 100))
    pick = pb.choose
    assert pick({"luna-none-160": tally(32, 0, 1), "luna-low-96": tally(27, 2, 1)}) == "luna-low-96"  # 흐린 쪽 먼저
    assert pick({"luna-none-96": tally(30, 2, 1), "luna-low-96": tally(28, 1, 1)}) == "luna-low-96"  # 잘림이 적은 것
    assert pick({"luna-none-96": tally(28, 1, 1), "luna-low-96": tally(29, 1, 1)}) == "luna-low-96"  # 맞음이 많은 것
    assert pick({"luna-low-96": tally(29, 1, 1, 0.0003), "luna-none-96": tally(29, 1, 1)}) == "luna-none-96"  # 싼 것
    assert pick({"luna-none-96": tally(26, 0, 1)}) is None


# ── 부르기 ──
class FakeOpenAI:
    def __init__(self):
        self.sent, self.replies, self.responses = [], {}, self

    def create(self, **kwargs):
        name = base64.b64decode(kwargs["input"][1]["content"][0]["image_url"].split(",")[1]).decode()
        self.sent.append((name, kwargs["model"], kwargs["reasoning"]["effort"]))
        box, tokens = self.replies.get(name, (RIGHT, 1000))
        if isinstance(box, Exception):
            raise box
        text = json.dumps(dict(zip(("found", "left", "top", "right", "bottom"), (True, *box) if box else (False, 0, 0, 0, 0))))
        return SimpleNamespace(output_text=text, model="answered", usage=SimpleNamespace(input_tokens=tokens, output_tokens=40))

    def close(self):
        pass


@pytest.fixture
def lab(tmp_path, monkeypatch):
    repo, out = tmp_path / "repo", tmp_path / "repo" / "out"
    (repo / "measure").mkdir(parents=True)
    items = {"scene": {i: {"lit": LIT, "panel": PANEL} for i in SCENE}, "practice": {i: {"lit": LIT} for i in PRACTICE},
             "confirm": {i: {"lit": LIT} for i in CONFIRM}}
    photos = {}
    for side in ("96", "160"):
        (out / f"blur-{side}").mkdir(parents=True)
        for i in (*SCENE, *PRACTICE, *CONFIRM):
            data = f"{side}/{i}".encode()
            (out / f"blur-{side}" / f"{i}.jpg").write_bytes(data)
            photos.setdefault(i, {})[side] = sha(data)
    (repo / "measure" / "made.json").write_text(json.dumps({"browser": "x", "photos": photos, "crop": {}}), encoding="utf-8")
    report = "- **규칙 A\n" + "".join(f"| {n} | 자리 | {usd} | | |\n" for n, usd in ((25, "0.0600"), (26, "0.0050"), (28, "0.0480"), (29, "0.0360")))
    (repo / "photo.md").write_text(report, encoding="utf-8")
    client = FakeOpenAI()
    for name, value in {"ROOT": repo, "REPORT": repo / "photo.md"}.items():
        monkeypatch.setattr(pc, name, value)
    for name, value in {"OUT": out, "MADE": repo / "measure" / "made.json", "load_items": lambda: items, "load_env": lambda: None,
                        "_openai_client": lambda: client, "GEMINI_GAP_SECONDS": 0}.items():
        monkeypatch.setattr(pb, name, value)
    monkeypatch.setenv("OPENAI_API_KEY", "fake-key-for-test")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key-for-test")

    def commit():
        for args in (["add", "measure", "photo.md"], ["commit", "-q", "--allow-empty", "-m", "x"]):
            subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *args],
                           check=True, capture_output=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    commit()
    return SimpleNamespace(repo=repo, out=out, client=client, commit=commit, rows=lambda name: pc.read_rows(out / f"{name}.jsonl"))


def test_reads_each_blurred_photo_once(lab, capsys):
    pb.main(["read", "--set", "practice", "--tool", "luna-low-96"])
    assert [s[0] for s in lab.client.sent] == [f"96/{i}" for i in (*SCENE, *PRACTICE)]
    assert {s[1:] for s in lab.client.sent} == {("gpt-6-luna", "low")}
    row = lab.rows("practice-luna-low-96")[0]
    assert row["id"] == "s01" and row["box"] == [0.4, 0.4, 0.6, 0.5] and row["cost_usd"] == pytest.approx(0.00012) and row["model"] == "answered"
    assert sha((lab.out / "practice-luna-low-96.jsonl").read_bytes()) in capsys.readouterr().out
    with pytest.raises(SystemExit, match="다시"):
        pb.main(["read", "--set", "practice", "--tool", "luna-low-96"])
    assert len(lab.client.sent) == 32


def test_errors_are_not_asked_again(lab):
    request = httpx.Request("POST", "https://example.com")
    lab.client.replies |= {"96/s02": (openai.APITimeoutError(request), 0), "96/s03": (openai.APIConnectionError(request=request), 0), "96/s04": (None, 1000)}
    pb.main(["read", "--set", "practice", "--tool", "luna-none-96"])
    rows = {r["id"]: r for r in lab.rows("practice-luna-none-96")}
    assert len(lab.client.sent) == len(rows) == 32
    assert [rows[i]["reason"] for i in ("s02", "s03", "s04")] == ["timeout", "api_error", "not_found"]


def test_stops_on_payment_error(lab):
    error = openai.APIStatusError("비밀", response=httpx.Response(401, request=httpx.Request("POST", "https://example.com")), body=None)
    lab.client.replies["96/s01"] = (error, 0)
    with pytest.raises(SystemExit) as e:
        pb.main(["read", "--set", "practice", "--tool", "luna-none-96"])
    assert "비밀" not in str(e.value) and len(lab.client.sent) == 1


def test_stops_when_first_photo_is_expensive(lab):
    lab.client.replies["96/s01"] = (RIGHT, 6000)
    with pytest.raises(SystemExit, match="첫 사진"):
        pb.main(["read", "--set", "practice", "--tool", "luna-none-96"])
    assert len(lab.client.sent) == 1
    with pytest.raises(SystemExit, match="첫 사진"):
        pb.main(["read", "--set", "practice", "--tool", "luna-none-96"])
    assert len(lab.client.sent) == 1


def test_stops_when_the_line_is_spent(lab):
    lab.client.replies |= {f"96/{i}": (RIGHT, 4000) for i in CONFIRM}
    with pytest.raises(SystemExit, match="장부"):
        pb.main(["read", "--set", "confirm", "--tool", "luna-none-96"])
    assert len(lab.client.sent) < 24


@pytest.mark.parametrize("change,why", [("report", "커밋"), ("photo", "해시"), ("code", "커밋")])
def test_refuses_before_calling(lab, change, why):
    if change == "report":
        pc.REPORT.write_text("| 26 | 자리 | 0.0050 | | |\n", encoding="utf-8")
        lab.commit()
    elif change == "photo":
        (lab.out / "blur-96" / "p03.jpg").write_bytes(b"x")
    else:
        (lab.repo / "measure" / "new.py").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit, match=why):
        pb.main(["read", "--set", "practice", "--tool", "luna-none-96"])
    assert lab.client.sent == []


def read_and_record(lab, set_, tool):
    pb.main(["read", "--set", set_, "--tool", tool])
    with pc.REPORT.open("a", encoding="utf-8") as f:
        f.write(sha((lab.out / f"{set_}-{tool}.jsonl").read_bytes()) + "\n")
    lab.commit()


def test_score_counts_and_chooses(lab, capsys):
    lab.client.replies |= {"96/s01": (CUT, 1000), "96/p01": (CUT, 1000), "96/p02": (CUT, 1000), "96/s05": ((0, 0, 1000, 1000), 1000),
                           "160/s02": (None, 1000), "160/p05": (openai.APITimeoutError(httpx.Request("POST", "https://example.com")), 0)}
    for tool in ("luna-none-96", "luna-low-160"):
        read_and_record(lab, "practice", tool)
    capsys.readouterr()
    pb.main(["score", "--set", "practice"])
    out = capsys.readouterr().out
    assert "| `luna-none-96` | 28 · 3 · 1 · 0 | 14 · 1 · 1 · 0 | 14 · 2 · 0 · 0 | s01, p01, p02 |" in out
    assert "| `luna-low-160` | 30 · 0 · 0 · 2 | 15 · 0 · 0 · 1 | 15 · 0 · 0 · 1 | 없음 |" in out
    assert "고른 것: luna-low-160" in out


def test_score_needs_the_recorded_file(lab):
    pb.main(["read", "--set", "practice", "--tool", "luna-none-96"])
    with pytest.raises(SystemExit, match="SHA-256"):
        pb.main(["score", "--set", "practice"])


def test_confirm_only_after_the_chosen_one(lab, capsys):
    read_and_record(lab, "confirm", "luna-none-96")
    capsys.readouterr()
    pb.main(["score", "--set", "confirm"])
    assert "| `luna-none-96` | 24 · 0 · 0 · 0 |" in capsys.readouterr().out


# ── Gemini ──
def gemini(lab, monkeypatch, reply):
    seen = []

    def handler(request):
        seen.append(request)
        return reply(len(seen))
    monkeypatch.setattr(pb, "_gemini_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    return seen


def test_gemini_same_photo_prompt_and_schema(lab, monkeypatch):
    body = {"candidates": [{"content": {"parts": [{"text": json.dumps(dict(found=True, left=400, top=400, right=600, bottom=500))}]}}],
            "modelVersion": "gemini-x", "usageMetadata": {"promptTokenCount": 5}}
    seen = gemini(lab, monkeypatch, lambda n: httpx.Response(200, json=body))
    pb.main(["read", "--set", "practice", "--tool", "gemini-3.5-flash-lite-160"])
    assert len(seen) == 32 and seen[0].url.path.endswith("/models/gemini-3.5-flash-lite:generateContent")
    sent = json.loads(seen[0].content)
    assert base64.b64decode(sent["contents"][0]["parts"][0]["inlineData"]["data"]) == b"160/s01"
    assert sent["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "minimal"}
    assert "fake-key" not in str(seen[0].url)
    assert lab.rows("practice-gemini-3.5-flash-lite-160")[0]["box"] == [0.4, 0.4, 0.6, 0.5]


def test_gemini_day_limit_stops_and_is_not_scored(lab, monkeypatch, capsys):
    seen = gemini(lab, monkeypatch, lambda n: httpx.Response(429, text="비밀 GenerateRequestsPerDayPerProject"))
    with pytest.raises(SystemExit) as e:
        pb.main(["read", "--set", "practice", "--tool", "gemini-3.1-flash-lite-96"])
    assert "하루 한도" in str(e.value) and "비밀" not in str(e.value) and len(seen) == 1
    read_and_record(lab, "practice", "luna-none-96")
    capsys.readouterr()
    pb.main(["score", "--set", "practice"])
    assert "| `gemini" not in capsys.readouterr().out
