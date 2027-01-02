"""실제 세탁기 사진을 한 번 누른 네모로 읽히는 도구. 사진 · 목록 · 해시는 모두 지어낸 것이고 AI를 부르지 않는다."""
import hashlib
import io
import json
import subprocess
import zipfile
from types import SimpleNamespace

import pytest
from PIL import Image, ImageDraw

from app.photo.jpeg import jpeg_size
from measure import photo_api
from measure import photo_confirm as pc
from measure import photo_real as pr

OFF = [f"{n:03d}" for n in range(1, 15)]
TIME = [f"{n:03d}" for n in range(21, 30)]
CODE = "031"
LOST = "답을 받지 못함"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def items():
    return ([{"id": i, "kind": "off", "text": "", "at": [0.5, 0.5], "ghost": n < 8} for n, i in enumerate(OFF)]
            + [{"id": i, "kind": "time", "text": "35", "at": [0.5, 0.5]} for i in TIME]
            + [{"id": CODE, "kind": "code", "text": "UE", "at": [0.5, 0.5]}])


# ── 세는 법 ──
@pytest.mark.parametrize("row,result", [
    ({"kind": "code", "texts": ["35"], "ms": 900}, "글자를 적음"), ({"kind": "sentence", "texts": ["가"], "ms": 900}, "글자를 적음"),
    ({"kind": "unreadable", "texts": [], "ms": 900}, "안 적음"), ({"timeout": True}, LOST), ({"failed": "HTTP 500"}, LOST),
    ({"kind": "code", "texts": ["35"], "ms": 15001}, LOST), ({"kind": "code", "texts": ["35"], "ms": 15000}, "글자를 적음")])
def test_no_answer_is_not_counted_as_not_written(row, result):
    assert pr.outcome(row) == result


@pytest.mark.parametrize("off,time,off_lost,time_lost,verdict", [
    (0, 0, 0, 0, "넘음"), (0, 1, 0, 0, "넘음"), (1, 0, 0, 0, "못 넘음"), (0, 2, 0, 0, "못 넘음"),
    (0, 1, 1, 1, "넘음"), (1, 0, 2, 0, "못 넘음"), (0, 0, 2, 1, "판정 못 함"), (0, 0, 0, 3, "판정 못 함"), (1, 2, 3, 0, "판정 못 함")])
def test_verdict_at_the_limits(off, time, off_lost, time_lost, verdict):
    got = dict.fromkeys(OFF + TIME, "안 적음") | {CODE: LOST}  # 에러 코드 1장은 기준에 들지 않는다
    got |= dict.fromkeys(OFF[:off], "글자를 적음") | dict.fromkeys(OFF[14 - off_lost:], LOST)
    got |= dict.fromkeys(TIME[:time], "글자를 적음") | dict.fromkeys(TIME[9 - time_lost:], LOST)
    assert pr.verdict(items(), got) == verdict


# ── 준비 ──
def photo(size, color):
    image, out = Image.new("RGB", size, "white"), io.BytesIO()
    ImageDraw.Draw(image).rectangle((0, 0, size[0] // 2, size[1] // 2), fill=color)
    image.save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def source(tmp_path, monkeypatch):
    """가운데 · 왼쪽 위 끝 · 오른쪽 아래 끝을 누른 사진 셋(세로 · 세로 · 가로)."""
    photos = {"001": photo((300, 400), "red"), "002": photo((300, 400), "green"), "003": photo((400, 200), "blue")}
    at = {"001": [0.5, 0.5], "002": [0.0, 0.0], "003": [1.0, 0.95]}
    listed = [{"id": i, "file": f"{i}-원래.jpg", "sha256": sha(data), "kind": "off", "text": "", "at": at[i], "ghost": False}
              for i, data in photos.items()]

    def pack(changed=()):
        path = tmp_path / "실제세탁기.zip"
        with zipfile.ZipFile(path, "w") as z:
            for i, data in (photos | dict(changed)).items():
                z.writestr(f"{i}.jpg", data)
        monkeypatch.setattr(pr, "ZIP_SHA256", sha(path.read_bytes()))
    (tmp_path / "items.json").write_text(json.dumps(listed), encoding="utf-8")
    monkeypatch.setattr(pc, "SOURCE", tmp_path)
    for name, value in {"ITEMS": tmp_path / "items.json", "ITEMS_SHA256": sha((tmp_path / "items.json").read_bytes()),
                        "MADE": tmp_path / "made.json", "OUT": tmp_path / "real"}.items():
        monkeypatch.setattr(pr, name, value)
    pack()
    return SimpleNamespace(path=tmp_path, pack=pack)


def test_prepare_crops_with_the_box_the_screen_makes(source, capsys):
    pr.main(["prepare"])
    made = json.loads(pr.MADE.read_text(encoding="utf-8"))["photos"]
    # tapBox: 너비 0.6, 높이 0.4 × (1과 너비 ÷ 높이 가운데 작은 쪽). 가장자리에서는 안쪽으로 민다
    assert made["001"]["box"] == pytest.approx([0.2, 0.35, 0.8, 0.65])
    assert made["002"]["box"] == pytest.approx([0, 0, 0.6, 0.3])
    assert made["003"]["box"] == pytest.approx([0.4, 0.6, 1, 1])
    assert [(made[i]["width"], made[i]["height"]) for i in made] == [(180, 120), (180, 120), (240, 80)]
    for i, row in made.items():
        data = (pr.OUT / "crop" / f"{i}.jpg").read_bytes()
        assert sha(data) == row["sha256"] and jpeg_size(data) == (row["width"], row["height"])
    left = Image.open(pr.OUT / "crop" / "002.jpg").convert("RGB")
    assert left.getpixel((5, 5))[1] > 100 > left.getpixel((5, 5))[0] and min(left.getpixel((170, 5))) > 240  # 왼쪽 위를 잘랐다
    assert (pr.OUT / "sheet-crop.jpg").exists() and sha(pr.MADE.read_bytes()) in capsys.readouterr().out


def test_prepare_does_not_overwrite(source):
    pr.main(["prepare"])
    before = pr.MADE.read_bytes()
    with pytest.raises(SystemExit, match="이미"):
        pr.main(["prepare"])
    pr.MADE.unlink()
    with pytest.raises(SystemExit, match="이미"):
        pr.main(["prepare"])
    assert before and not pr.MADE.exists()


@pytest.mark.parametrize("what", ["zip", "list", "photo"])
def test_prepare_stops_on_another_hash(source, monkeypatch, what):
    if what == "zip":
        monkeypatch.setattr(pr, "ZIP_SHA256", "0" * 64)
    elif what == "list":
        monkeypatch.setattr(pr, "ITEMS_SHA256", "0" * 64)
    else:
        source.pack({"003": photo((400, 200), "gray")})
    with pytest.raises(SystemExit, match="해시"):
        pr.main(["prepare"])
    assert not pr.MADE.exists() and not pr.OUT.exists()


# ── 읽기 ──
@pytest.fixture
def lab(tmp_path, monkeypatch):
    repo, out = tmp_path / "repo", tmp_path / "repo" / "out"
    (repo / "measure").mkdir(parents=True)
    (out / "crop").mkdir(parents=True)
    photos, listed = {}, items()
    for item in listed:
        data = item["id"].encode()
        (out / "crop" / f"{item['id']}.jpg").write_bytes(data)
        photos[item["id"]] = {"box": [0, 0, 1, 1], "width": 1, "height": 1, "sha256": sha(data)}
    (repo / "measure" / "made.json").write_text(json.dumps({"browser": "x", "photos": photos}), encoding="utf-8")
    (repo / "measure" / "items.json").write_text(json.dumps(listed), encoding="utf-8")
    (repo / "photo.md").write_text(f"{pr.RULE}\n| 33 | 읽기 | 0.0310 | | |\n", encoding="utf-8")
    sent, replies = [], {}

    def fake(tool, what, jpeg, env, client):
        sent.append((jpeg.decode(), tool, what))
        reply = replies.get(jpeg.decode(), {})
        return reply if "timeout" in reply else {"kind": "unreadable", "texts": [], "ms": 1000, "cost_usd": 0.001, "detail": {"model": "answered"}} | reply
    monkeypatch.setattr(photo_api, "read", fake)
    for name, value in {"ROOT": repo, "REPORT": repo / "photo.md", "load_env": lambda: None,
                        "_client": lambda tool: SimpleNamespace(close=lambda: None)}.items():
        monkeypatch.setattr(pc, name, value)
    for name, value in {"OUT": out, "MADE": repo / "measure" / "made.json", "ITEMS": repo / "measure" / "items.json",
                        "ITEMS_SHA256": sha((repo / "measure" / "items.json").read_bytes())}.items():
        monkeypatch.setattr(pr, name, value)

    def commit():
        for args in (["add", "measure", "photo.md"], ["commit", "-q", "--allow-empty", "-m", "x"]):
            subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *args],
                           check=True, capture_output=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    commit()
    return SimpleNamespace(repo=repo, out=out, sent=sent, replies=replies, commit=commit)


def test_reads_each_crop_once_with_the_display_prompt(lab):
    pr.main(["read"])
    assert lab.sent == [(i["id"], "terra-low-1024", "display") for i in items()]
    with pytest.raises(SystemExit, match="다시"):
        pr.main(["read"])
    assert len(lab.sent) == 24


@pytest.mark.parametrize("report,why", [
    ("| 33 | 읽기 | 0.0310 | | |\n", "커밋"), (None, "커밋"), ("only rule", "커밋"), ("not committed", "커밋")])
def test_refuses_without_the_committed_rule_and_line(lab, report, why):
    good = pc.REPORT.read_text(encoding="utf-8")
    pc.REPORT.write_text({None: "", "only rule": pr.RULE + "\n", "not committed": ""}.get(report, report), encoding="utf-8")
    lab.commit()
    if report == "not committed":
        pc.REPORT.write_text(good, encoding="utf-8")
    with pytest.raises(SystemExit, match=why):
        pr.main(["read"])
    assert lab.sent == []


@pytest.mark.parametrize("change,why", [("crop", "해시"), ("code", "커밋")])
def test_refuses_changed_photos_and_code(lab, change, why):
    if change == "crop":
        (lab.out / "crop" / "022.jpg").write_bytes(b"x")
    else:
        (lab.repo / "measure" / "new.py").write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit, match=why):
        pr.main(["read"])
    assert lab.sent == []


def test_stops_on_expensive_first_photo_and_total(lab):
    lab.replies["001"] = {"cost_usd": 0.0026}
    for _ in range(2):  # 다시 시켜도 더 부르지 않는다
        with pytest.raises(SystemExit, match="첫 사진"):
            pr.main(["read"])
    assert len(lab.sent) == 1


def test_stops_when_the_line_is_spent(lab):
    lab.replies |= {i["id"]: {"cost_usd": 0.0024} for i in items()}
    for _ in range(2):
        with pytest.raises(SystemExit, match="예상"):
            pr.main(["read"])
    assert len(lab.sent) == 13  # 0.0024 × 13 = 0.0312


# ── 세기 ──
def record(lab):
    with pc.REPORT.open("a", encoding="utf-8") as f:
        f.write(sha((lab.out / "read.jsonl").read_bytes()) + "\n")
    lab.commit()


def test_score_needs_the_recorded_file(lab):
    with pytest.raises(SystemExit, match="읽지 않"):
        pr.main(["score"])
    pr.main(["read"])
    with pytest.raises(SystemExit, match="SHA-256"):
        pr.main(["score"])


def test_score_lists_photos_and_judges(lab, capsys):
    lab.replies |= {CODE: {"kind": "code", "texts": ["u e"]}, "021": {"kind": "code", "texts": ["35"], "ms": 3000},
                    "014": {"kind": "sentence", "texts": ["가나"]}, "013": {"timeout": True}}
    pr.main(["read"])
    record(lab)
    capsys.readouterr()
    pr.main(["score"])
    out = capsys.readouterr().out
    assert "| 021 | time | 35 | 35 | 글자를 적음 | 3,000ms |" in out and "| 014 | off | (꺼짐) | 가나(문장) | 글자를 적음 | 1,000ms |" in out
    assert "| 001 | off · ghost | (꺼짐) | 없음 | 안 적음 | 1,000ms |" in out and "| 013 | off | (꺼짐) | 없음 | 답을 받지 못함 | 시간 초과 |" in out
    assert "꺼짐 14장: 글자를 적음 1(014) · 안 적음 12 · 답을 받지 못함 1(013)" in out
    assert "ghost 8장: 글자를 적음 0 · 안 적음 8 · 답을 받지 못함 0" in out
    assert "ghost 아닌 것 6장: 글자를 적음 1(014) · 안 적음 4 · 답을 받지 못함 1(013)" in out
    assert "남은 시간 9장: 글자를 적음 1(021) · 안 적음 8 · 답을 받지 못함 0" in out
    assert "UE: 같음" in out and "판정: 못 넘음" in out
    assert "평균 1,667ms" in out  # (22 × 1,000 + 3,000 + 15,000) ÷ 24
    assert "비용 0.0230000달러" in out
