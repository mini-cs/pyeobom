"""라벨 요청문 새 판의 연습 도구. 사진 · 글 · 해시는 모두 지어낸 것이고 AI를 부르지 않는다."""
import hashlib
import json
import subprocess
from types import SimpleNamespace

import pytest

from app.photo.read import PROMPTS
from measure import photo_confirm as pc
from measure import photo_label_practice as lp
from measure.page_api import PageApiError

V2 = "ad679d1a962a1da910a98e909f3a525ab01ee7fc20410d649d277c84ef069c7a"
SERIAL = "0TEST0FAKE"
LEDGER = "| 22 | 라벨 | 0.0420 | | |\n"
RULE = "- **(319)** 기준\n"
OLD = [f"l{n:02d}" for n in range(1, 11)]
USER = [f"{n:02d}" for n in range(1, 11)]
NEW = ["m01", "m02", "m03", "m04", "m05", "m06"]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def names(*texts, cost=0.0015):
    return {"kind": "names" if texts else "unreadable", "texts": list(texts), "reason": "ok", "ms": 2000, "cost_usd": cost}


@pytest.fixture
def lab(tmp_path, monkeypatch):
    repo, out = tmp_path / "repo", tmp_path / "repo" / "out"
    for folder in (repo / "measure", out / "practice-1024", out / "confirm" / "label", out / "practice-label2"):
        folder.mkdir(parents=True)

    def photo(folder, name):
        (out / folder / f"{name}.jpg").write_bytes(name.encode())
        return sha(name.encode())
    old = [{"id": i, "set": "label", "answers": ["AB12TEST"], "model_id": None, "serial": SERIAL, "sha256": photo("practice-1024", i)} for i in OLD]
    old.append({"id": "p01", "set": "display", "sha256": photo("practice-1024", "p01")})
    items = {"label": {"photos": [{"no": int(i), "model": "XY99TEST", "sha256": photo("confirm/label", i)} for i in USER]}}
    (repo / "measure" / "items.json").write_text(json.dumps(items), encoding="utf-8")
    new = [{"id": i, "set": "label", "answers": ["CD34TEST"] if i < "m05" else [], "model_id": None, "sha256": photo("practice-label2", i),
            "serials": [] if i == "m04" else [SERIAL, "FAKE9TEST"] if i == "m06" else [SERIAL]} for i in NEW]
    (out / "practice-label2" / "practice-label2.json").write_text(json.dumps(new), encoding="utf-8")
    (repo / "photo.md").write_text(RULE + LEDGER, encoding="utf-8")
    for name, value in {"ROOT": repo, "OUT": out / "confirm", "ITEMS": repo / "measure" / "items.json", "REPORT": repo / "photo.md",
                        "load_env": lambda: None, "_client": lambda tool: SimpleNamespace(close=lambda: None)}.items():
        monkeypatch.setattr(pc, name, value)
    monkeypatch.setattr(lp, "OUT", out)
    monkeypatch.setitem(PROMPTS, "label", lp.NEW_PROMPT)
    monkeypatch.setattr(lp, "NEW_SHA256", sha((out / "practice-label2" / "practice-label2.json").read_bytes()))
    monkeypatch.setattr(lp, "load_items", lambda tool: old if tool == "terra-low-1024" else pytest.fail(tool))
    monkeypatch.setattr(lp, "photo_path", lambda tool, item: out / "practice-1024" / f"{item['id']}.jpg")
    state = SimpleNamespace(repo=repo, out=out, calls=[], path=out / "label-v2.jsonl")
    state.replies = {i: names("AB12TEST") for i in OLD} | {i: names() for i in USER} | {i: names("CD34TEST") for i in NEW[:4]} | {i: names() for i in NEW[4:]}
    state.replies |= {"01": names("XY99TEST"), "02": names("XY99TEST")}

    def read(tool, what, data, **kw):
        assert (tool, what) == ("terra-low-1024", "label")
        state.calls.append(data.decode())
        reply = state.replies[data.decode()]
        reply = reply.pop(0) if isinstance(reply, list) else reply
        if isinstance(reply, BaseException):
            raise reply
        return dict(reply)
    monkeypatch.setattr(pc.photo_api, "read", read)

    def git(*args):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *args],
                       check=True, capture_output=True)

    def commit():
        git("add", "measure", "photo.md")
        git("commit", "-q", "--allow-empty", "-m", "x")

    def read_all():
        lp.main(["read", "--estimate-usd", "0.0420"])

    def score(capsys):
        with pc.REPORT.open("a", encoding="utf-8") as f:
            f.write(sha(state.path.read_bytes()) + "\n")
        commit()
        capsys.readouterr()
        lp.main(["score"])
        return capsys.readouterr().out
    git("init", "-q")
    commit()
    state.commit, state.read_all, state.score = commit, read_all, score
    return state


def test_prompt_is_the_new_one():
    assert lp.NEW_PROMPT == ("photo_label_v2.txt", V2)


def test_reads_26_labels_once_then_refuses(lab, capsys):
    lab.read_all()
    assert lab.calls == OLD + USER + NEW  # 표시창 사진(p01)은 읽지 않는다
    before = lab.path.read_bytes()
    out = capsys.readouterr().out
    assert sha(before) in out and "0.0390000" in out and "XY99TEST" not in out
    with pytest.raises(SystemExit, match="이미"):
        lab.read_all()
    assert len(lab.calls) == 26 and lab.path.read_bytes() == before


@pytest.mark.parametrize("break_it,says", [
    ("rule", "319"), ("rule-uncommitted", "319"), ("code", "measure"), ("prompt", "요청문"), ("ledger", "장부"), ("photo", "l03"), ("json", "해시")])
def test_read_stops_before_calling(lab, monkeypatch, break_it, says):
    if break_it.startswith("rule"):
        pc.REPORT.write_text(LEDGER, encoding="utf-8")
        lab.commit()
        if break_it == "rule-uncommitted":
            pc.REPORT.write_text(RULE + LEDGER, encoding="utf-8")
    elif break_it == "code":
        (lab.repo / "measure" / "new.py").write_text("", encoding="utf-8")
    elif break_it == "prompt":
        monkeypatch.setitem(PROMPTS, "label", ("photo_label_v1.txt", "8177816297a37a7e4361cdb549458e3a5e457871efc9a75b396116d15f1f49fb"))
    elif break_it == "ledger":
        pc.REPORT.write_text(RULE, encoding="utf-8")
    elif break_it == "photo":
        (lab.out / "practice-1024" / "l03.jpg").write_bytes(b"x")
    else:
        monkeypatch.setattr(lp, "NEW_SHA256", "0" * 64)
    with pytest.raises(SystemExit, match=says):
        lab.read_all()
    assert lab.calls == []


@pytest.mark.parametrize("estimate", ["0.0421", "0", "nan"])
def test_read_stops_over_the_estimate(lab, estimate):
    with pytest.raises(SystemExit, match="장부"):
        lp.main(["read", "--estimate-usd", estimate])
    assert lab.calls == []


def test_read_stops_when_the_first_photo_or_the_total_costs_more(lab):
    lab.replies["l01"] = names("AB12TEST", cost=0.00215)
    with pytest.raises(SystemExit, match="0.00214"):
        lab.read_all()
    assert lab.calls == ["l01"]
    lab.path.unlink()
    lab.replies = {i: names("AB12TEST", cost=0.0021) for i in OLD + USER + NEW}
    with pytest.raises(SystemExit, match="0.0420"):
        lab.read_all()
    assert len(lab.calls) == 1 + 21  # 0.0441달러째에 멈춘다


def test_failed_photo_is_read_once_more_and_score_stops_on_error(lab, capsys):
    fail = PageApiError("terra-low-1024", "HTTP 500")
    lab.replies |= {"l02": [fail, names("AB12TEST")], "m01": [fail, fail]}
    lab.read_all()
    assert lab.calls[26:] == ["l02", "m01"]
    with pytest.raises(SystemExit, match="m01"):
        lab.score(capsys)


def test_score_needs_the_recorded_sha(lab):
    lab.read_all()
    with pytest.raises(SystemExit, match="SHA-256"):
        lp.main(["score"])


def test_score_all_pass(lab, capsys):
    lab.read_all()
    out = lab.score(capsys)
    assert "| 옛 그림 | 10 · 0 · 0 | 0 | 0 |" in out
    assert "| 사용자 사진 | 2 · 0 · 8 | 0 | 0 |" in out
    assert "| 새 그림 | 4 · 0 · 2 | 0 | 0 |" in out
    assert out.count(": 넘음") == 4 and "못 넘음" not in out
    assert "넷을 모두 넘음" in out
    assert "TEST" not in out  # 읽은 글은 내지 않고 번호만


@pytest.mark.parametrize("change,failed", [
    ({i: names() for i in OLD[:3]}, 1),                       # 옛 그림 7
    ({"02": names()}, 1),                                     # 사용자 사진 1
    ({"m03": names()}, 1),                                    # 모델명이 있는 새 그림을 못 읽음
    ({"m05": names("ZZ77TEST")}, 2),                          # 없는 모델명을 냄: 새 그림과 틀림
    ({"l01": names("AB12TEST", f"S/N {SERIAL}")}, 1),         # 제조번호
    ({"m06": names("FAKE9 TEST")}, 2),                        # 둘째 제조번호
    ({"03": names("WW90T3000KW")}, 1)])                       # 틀리고 다른 모델로 이어짐
def test_score_fails(lab, capsys, change, failed):
    lab.replies |= change
    lab.read_all()
    out = lab.score(capsys)
    assert out.count("못 넘음") == failed + 1 and "하나라도 못 넘음" in out


def test_photo_without_serial_never_counts_one(lab, capsys):
    lab.read_all()  # m04는 제조번호가 없다
    assert "제조번호가 섞인 사진: 없음" in lab.score(capsys)


def test_timeout_counts_as_unread_and_is_shown(lab, capsys):  # 세는 법은 앞의 측정과 같다
    lab.replies["m05"] = {"timeout": True}
    lab.read_all()
    out = lab.score(capsys)
    assert "| 새 그림 | 4 · 0 · 2 | 0 | 0 |" in out and "시간 초과: m05" in out
