"""확인용 사진 도구(v4.2 계획 Task 6). 사진 · 글 · 해시는 모두 지어낸 것이고 AI를 부르지 않는다. 진짜 확인용 자료는 열지 않는다."""
import csv
import hashlib
import io
import json
import subprocess
from types import SimpleNamespace

import pytest
from PIL import Image

from app.photo.jpeg import jpeg_size
from measure import photo_confirm as pc
from measure.page_api import PageApiError

CRITERIA = {"tool": "terra-low", "photo_max_side": 1024, "label_right_min": 8, "display_right_min": 20, "display_wrong_max": 2,
            "answer_wrong_max": 2, "display_mean_seconds_max": 3, "wrong_link_max": 0, "serial_max": 0, "hallucination_max": 0}
SECRET = "가짜 비밀 문장"
LABELS = [f"{name}-{n}.jpg" for name in ("AB12TEST", "FX25WNA", "RH16TEST", "WW90T3000KW", "XY99TEST") for n in (1, 2)]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def jpeg(width=64, height=48, gray=0, exif=False):
    data, info = io.BytesIO(), Image.Exif()
    info[0x0112] = 6
    Image.new("L", (width, height), gray).save(data, "JPEG", **({"exif": info} if exif else {}))
    return data.getvalue()


def answers():
    """확인용과 같은 모양의 정답 24줄. 번호의 차례와 id의 차례가 다르다. 5번만 화면에 두 가지로 읽히는 글자."""
    rows = []
    for n in range(1, 25):
        group, brand, code = ("LG", "LG", "OE") if n <= 13 else ("삼성", "삼성", "5E") if n <= 16 else ("ww90t", "삼성", "OC")
        rows.append({"id": f"c{n:02d}", "group": group, "brand": brand, "kind": "sentence" if 10 <= n <= 13 else "code",
                     "answers": [SECRET] if 10 <= n <= 13 else ["US", "U5"] if n == 5 else [code]})
    return [{"no": no} | row for no, row in enumerate(reversed(rows), 1)]


def right(row):
    return {"kind": row["kind"], "texts": [row["answers"][0]], "reason": "ok", "ms": 2000, "cost_usd": 0.001}


UNREAD = {"kind": "unreadable", "texts": [], "reason": "unreadable", "ms": 2000, "cost_usd": 0.001}


@pytest.fixture
def lab(tmp_path, monkeypatch):
    """가짜 저장소와 받은 폴더. replies는 사진 번호 → 도구의 답(목록이면 차례로)."""
    repo, source = tmp_path / "repo", tmp_path / "photo-v42"
    (repo / "measure").mkdir(parents=True)
    for folder in ("표시창사진", "라벨사진"):
        (source / folder).mkdir(parents=True)
    listing = []
    for n in range(1, 25):
        data = jpeg(gray=n)
        (source / "표시창사진" / f"{n:02d}.jpg").write_bytes(data)
        listing.append({"n": n, "file": f"표시창사진/{n:02d}.jpg", "sha256": sha(data)})
    listing.insert(13, {"n": 13, "file": "표시창사진-여분/IMG_0001.jpg", "sha256": sha(b"extra")})  # 쓰지 않은 사진도 같은 번호로 적혀 있다
    for n, name in enumerate(LABELS):
        (source / "라벨사진" / name).write_bytes(jpeg(gray=100 + n))
    (source / "confirm.json").write_text(json.dumps(answers()), encoding="utf-8")
    (source / "표시창사진-목록.json").write_text(json.dumps(listing), encoding="utf-8")
    (repo / "measure" / "photo_criteria.json").write_text(json.dumps(CRITERIA), encoding="utf-8")
    (repo / "photo.md").write_text("| 20 | 확인용 | 0.1122 | | 통과 |\n", encoding="utf-8")
    monkeypatch.setattr(pc, "ROOT", repo)
    monkeypatch.setattr(pc, "SOURCE", source)
    monkeypatch.setattr(pc, "OUT", repo / "out")
    monkeypatch.setattr(pc, "ITEMS", repo / "measure" / "photo_confirm_items.json")
    monkeypatch.setattr(pc, "CRITERIA", repo / "measure" / "photo_criteria.json")
    monkeypatch.setattr(pc, "CASES", repo / "photo_ask_v42.csv")
    monkeypatch.setattr(pc, "REPORT", repo / "photo.md")
    monkeypatch.setattr(pc, "CONFIRM_SHA256", sha((source / "confirm.json").read_bytes()))
    monkeypatch.setattr(pc, "LIST_SHA256", sha((source / "표시창사진-목록.json").read_bytes()))
    monkeypatch.setattr(pc, "load_env", lambda: None)
    monkeypatch.setattr(pc, "_client", lambda tool: SimpleNamespace(close=lambda: None))
    state = SimpleNamespace(repo=repo, source=source, calls=[], replies={}, small={}, monkeypatch=monkeypatch)

    def shrink(paths):
        return [jpeg(gray=200 - n) for n, _ in enumerate(paths)], "chromium 0.0"

    def read(tool, what, photo, **kw):
        assert tool == "terra-low-1024"
        no = state.small[sha(photo)]
        state.calls.append((what, no))
        reply = state.replies[no]
        reply = reply.pop(0) if isinstance(reply, list) else reply
        if isinstance(reply, BaseException):
            raise reply
        return dict(reply)

    def git(*args):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *args],
                       check=True, capture_output=True)

    def commit():
        git("add", "measure")
        git("commit", "-q", "--allow-empty", "-m", "x")

    def prepared(kind="display"):
        pc.main(["prepare", "--kind", kind])
        commit()
        photos = json.loads(pc.ITEMS.read_text(encoding="utf-8"))[kind]["photos"]
        state.small = {p["sha256"]: p["no"] for p in photos}
        state.replies = {r["no"]: right(r) for r in answers()} if kind == "display" else {
            p["no"]: {"kind": "names", "texts": [p["model"]], "reason": "ok", "ms": 2000, "cost_usd": 0.001} for p in photos}

    def record(kind="display"):
        """읽은 글의 해시를 리포트에 적고 커밋한다(진짜 순서와 같게)."""
        with pc.REPORT.open("a", encoding="utf-8") as f:
            f.write(sha((pc.OUT / f"{kind}.jsonl").read_bytes()) + "\n")
        git("add", "photo.md")
        commit()

    def read_all(kind="display"):
        pc.main(["read", "--kind", kind, "--estimate-usd", "0.04"])
        record(kind)

    git("init", "-q")
    git("add", "photo.md")
    commit()
    monkeypatch.setattr(pc, "shrink", shrink)
    monkeypatch.setattr(pc.photo_api, "read", read)
    state.commit, state.prepared, state.read_all, state.record = commit, prepared, read_all, record
    return state


def code_numbers():
    return [r["no"] for r in answers() if r["kind"] == "code"]


# ── prepare ──
def test_prepare_display_writes_numbers_hashes_and_sizes(lab, capsys):
    pc.main(["prepare", "--kind", "display"])
    entry = json.loads(pc.ITEMS.read_text(encoding="utf-8"))["display"]
    assert entry["browser"] == "chromium 0.0" and [p["no"] for p in entry["photos"]] == list(range(1, 25))
    first = entry["photos"][0]
    small = (pc.OUT / "display" / "01.jpg").read_bytes()
    assert first == {"no": 1, "source_sha256": sha((lab.source / "표시창사진" / "01.jpg").read_bytes()), "sha256": sha(small), "width": 64, "height": 48}
    assert b"\r" not in pc.ITEMS.read_bytes() and lab.calls == []  # 글자를 읽는 도구는 부르지 않는다
    assert SECRET not in pc.ITEMS.read_text(encoding="utf-8") and SECRET not in capsys.readouterr().out


def test_prepare_label_takes_the_answer_from_the_file_name(lab):
    pc.main(["prepare", "--kind", "label"])
    photos = json.loads(pc.ITEMS.read_text(encoding="utf-8"))["label"]["photos"]
    assert [(p["no"], p["model"]) for p in photos] == [(n, name.rsplit("-", 1)[0]) for n, name in enumerate(LABELS, 1)]


def test_prepare_label_keeps_the_display_entry(lab):
    pc.main(["prepare", "--kind", "display"])
    before = json.loads(pc.ITEMS.read_text(encoding="utf-8"))["display"]
    pc.main(["prepare", "--kind", "label"])
    assert json.loads(pc.ITEMS.read_text(encoding="utf-8"))["display"] == before


def test_prepare_does_not_overwrite(lab):
    pc.main(["prepare", "--kind", "display"])
    before = pc.ITEMS.read_bytes()
    with pytest.raises(SystemExit):
        pc.main(["prepare", "--kind", "display"])
    pc.ITEMS.unlink()  # 목록만 지워도 줄인 사진이 남아 있으면 멈춘다
    with pytest.raises(SystemExit):
        pc.main(["prepare", "--kind", "display"])
    assert not pc.ITEMS.exists() and before


@pytest.mark.parametrize("break_it", ["missing", "extra", "png", "changed", "confirm", "listing"])
def test_prepare_display_stops_on_wrong_material(lab, break_it):
    folder = lab.source / "표시창사진"
    if break_it == "missing":
        (folder / "24.jpg").unlink()
    elif break_it == "extra":
        (folder / "25.jpg").write_bytes(jpeg())
    elif break_it == "png":
        Image.new("L", (9, 9)).save(folder / "03.jpg", "PNG")
    elif break_it == "changed":
        (folder / "03.jpg").write_bytes(jpeg(gray=99))
    else:
        name = {"confirm": "confirm.json", "listing": "표시창사진-목록.json"}[break_it]
        (lab.source / name).write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit):
        pc.main(["prepare", "--kind", "display"])
    assert not pc.ITEMS.exists() and not pc.OUT.exists()


@pytest.mark.parametrize("name,data", [("AB12TEST-1.jpg", b"not a jpeg"), ("이름없음.jpg", None), ("가나다-3.jpg", None), ("ZZ12TEST-1.jpg", None)])
def test_prepare_label_stops_on_wrong_material(lab, name, data):
    (lab.source / "라벨사진" / name).write_bytes(data or jpeg())  # 열한 장이 되거나 JPEG가 아니게 된다
    if name in ("이름없음.jpg", "가나다-3.jpg"):
        (lab.source / "라벨사진" / LABELS[0]).unlink()  # 열 장은 맞지만 이름에 모델명이 없다
    with pytest.raises(SystemExit):
        pc.main(["prepare", "--kind", "label"])
    assert not pc.ITEMS.exists()


@pytest.mark.parametrize("small", [jpeg(1025, 10), jpeg(exif=True), b"not a jpeg"])
def test_prepare_checks_what_the_browser_made(lab, small):
    lab.monkeypatch.setattr(pc, "shrink", lambda paths: ([small] * len(paths), "chromium 0.0"))
    with pytest.raises(SystemExit):
        pc.main(["prepare", "--kind", "display"])
    assert not pc.ITEMS.exists() and not pc.OUT.exists()


@pytest.mark.ui
def test_shrink_uses_the_page_code(tmp_path):
    """화면의 shrinkPhoto를 chromium에서 그대로 부른다."""
    paths = []
    for n, (size, exif) in enumerate([((2000, 1500), False), ((2000, 1500), True), ((300, 200), False)]):
        paths.append(tmp_path / f"{n}.jpg")
        paths[-1].write_bytes(jpeg(*size, gray=90, exif=exif))
    small, browser = pc.shrink(paths)
    assert [jpeg_size(s) for s in small] == [(1024, 768), (768, 1024), (300, 200)]  # 옆으로 누운 사진은 바로 선다
    assert not any(b"Exif" in s for s in small) and browser.startswith("chromium ")


# ── read ──
def test_read_once_then_refuses(lab, capsys):
    lab.prepared()
    lab.read_all()
    assert lab.calls == [("display", n) for n in range(1, 25)]
    path = pc.OUT / "display.jsonl"
    before = path.read_bytes()
    out = capsys.readouterr().out
    assert SECRET not in out and sha(before) in out and "0.0240000" in out
    with pytest.raises(SystemExit, match="이미"):
        lab.read_all()
    assert len(lab.calls) == 24 and path.read_bytes() == before


def test_read_refuses_uncommitted_items(lab):
    pc.main(["prepare", "--kind", "display"])
    with pytest.raises(SystemExit, match="photo_confirm_items.json"):
        lab.read_all()
    assert lab.calls == []


@pytest.mark.parametrize("name", ["ITEMS", "CRITERIA"])
def test_read_refuses_files_changed_after_commit(lab, name):
    lab.prepared()
    path = getattr(pc, name)
    path.write_text(path.read_text(encoding="utf-8").replace("1", "2", 1), encoding="utf-8")
    with pytest.raises(SystemExit, match=path.name):
        lab.read_all()
    assert lab.calls == []


def test_read_refuses_changed_photo_and_unprepared_kind(lab):
    lab.prepared()
    with pytest.raises(SystemExit):
        lab.read_all("label")
    (pc.OUT / "display" / "07.jpg").write_bytes(jpeg(gray=7))
    with pytest.raises(SystemExit, match="7"):
        lab.read_all()
    assert lab.calls == []


def test_read_continues_and_reads_failed_photos_once_more(lab):
    lab.prepared()
    fail = PageApiError("terra-low-1024", "HTTP 500")
    lab.replies |= {2: [fail, right(answers()[1])], 3: [fail, fail], 5: SystemExit("인증 오류")}
    with pytest.raises(SystemExit, match="인증"):
        lab.read_all()
    assert [n for _, n in lab.calls] == [1, 2, 3, 4, 5]
    lab.replies[5] = right(answers()[4])
    lab.read_all()
    assert [n for _, n in lab.calls] == [1, 2, 3, 4, 5, *range(5, 25), 2, 3]
    with pytest.raises(SystemExit, match="이미"):
        lab.read_all()


@pytest.mark.parametrize("ledger,estimate", [("", "0.04"), ("| 21 | x | 0.1122 | | |\n", "0.04"), (None, "0.1123"), (None, "0"), (None, "nan"), (None, None)])
def test_read_needs_the_ledger_line(lab, ledger, estimate):
    lab.prepared()
    if ledger is not None:
        pc.REPORT.write_text(ledger, encoding="utf-8")
    with pytest.raises(SystemExit, match="장부"):
        pc.main(["read", "--kind", "display", *(["--estimate-usd", estimate] if estimate else [])])
    assert lab.calls == []


def test_ledger_limit_covers_both_kinds(lab):
    lab.prepared()
    lab.replies |= {1: right(answers()[0]) | {"cost_usd": 0.002}} | {n: right(answers()[n - 1]) | {"cost_usd": 0.004} for n in range(2, 25)}
    lab.read_all()  # 0.094달러를 씀
    lab.prepared("label")
    with pytest.raises(SystemExit, match="장부"):
        pc.main(["read", "--kind", "label", "--estimate-usd", "0.02"])
    pc.main(["read", "--kind", "label", "--estimate-usd", "0.0139"])
    assert len(lab.calls) == 34


def test_first_priced_photo_over_limit_stops_even_after_an_error(lab):
    lab.prepared()
    lab.replies |= {1: PageApiError("terra-low-1024", "HTTP 500"), 2: {"timeout": True}, 3: right(answers()[2]) | {"cost_usd": 0.01}}
    with pytest.raises(SystemExit, match="0.00214"):
        lab.read_all()
    assert len(lab.calls) == 3


def test_first_photo_over_limit_stops(lab):
    lab.prepared()
    lab.replies[1] = right(answers()[0]) | {"cost_usd": 0.00215}
    with pytest.raises(SystemExit, match="0.00214"):
        lab.read_all()
    assert len(lab.calls) == 1 and len((pc.OUT / "display.jsonl").read_text(encoding="utf-8").splitlines()) == 1  # 읽은 것은 남긴다


# ── cases ──
def cases():
    with open(pc.CASES, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_cases_models_and_questions(lab):
    lab.prepared()
    lab.read_all()
    pc.main(["cases"])
    rows = cases()
    assert list(rows[0]) == ["id", "model_id", "question", "expected_ref", "type", "expected_found", "note"]
    assert [r["id"] for r in rows] == [f"c{n:02d}" for n in (*range(1, 10), *range(14, 25))]  # 문장 넷은 넣지 않는다
    lg = [r["model_id"] for r in rows if "lg" in r["model_id"]]
    assert lg == ["washer-lg-fx25", "washer-lg-fx21wnc"] * 4 + ["washer-lg-fx25"]
    assert [sum(r["model_id"] == m for r in rows) for m in ("washer-samsung-ww90t", "washer-samsung-wd90h25")] == [8, 3]
    assert {r["expected_found"] for r in rows} == {"true"} and SECRET not in pc.CASES.read_text(encoding="utf-8")
    before = pc.CASES.read_bytes()
    with pytest.raises(SystemExit):
        pc.main(["cases"])
    assert pc.CASES.read_bytes() == before and b"\r" not in before


def test_cases_expected_ref_is_only_from_that_model(lab):
    lab.prepared()
    lab.read_all()
    pc.main(["cases"])
    refs = {r["id"]: r["expected_ref"] for r in cases()}
    assert refs["c01"] == "manual:41|guide:guide-lg-drum-errors"  # FX25
    assert refs["c02"] == "guide:guide-lg-drum-errors|manual:37"  # FX21
    assert refs["c14"] == "guide:guide-samsung-drum-5c"  # WD90H25에 5E는 가이드에만
    assert refs["c17"] == "manual:48"  # WW90T에는 oC 가이드가 이어져 있지 않다


@pytest.mark.parametrize("reply,asked", [
    ({"kind": "code", "texts": ["u5"]}, "U5"),  # 맞게 읽었으면 화면에 나올 글자
    ({"kind": "code", "texts": ["LE"]}, "US"), ({"kind": "sentence", "texts": ["가짜"]}, "US"),  # 틀리면 정답의 첫째
    ({"kind": "unreadable", "texts": []}, "US"), ({"timeout": True}, "US")])
def test_cases_asked_letters(lab, reply, asked):
    lab.prepared()
    no = next(r["no"] for r in answers() if r["id"] == "c05")
    lab.replies[no] = reply if "timeout" in reply else UNREAD | reply
    lab.monkeypatch.setattr(pc, "_refs", lambda text, brand, model_id: "manual:1")
    lab.read_all()
    pc.main(["cases"])
    assert next(r["question"] for r in cases() if r["id"] == "c05") == f"표시창에 {asked} 표시가 떠요"


def test_cases_stop_when_unread_or_without_source(lab):
    lab.prepared()
    with pytest.raises(SystemExit):
        pc.main(["cases"])
    lab.read_all()
    lab.monkeypatch.setattr(pc, "_CODES", {"samsung": {"OC": ["guide-samsung-drum-oc"], "5E": ["guide-samsung-drum-5c"]}, "lg": {}})
    with pytest.raises(SystemExit, match="c01"):
        pc.main(["cases"])
    assert not pc.CASES.exists()


def test_question_is_what_the_page_asks():
    """화면의 displayQuestion을 node로 불러 견준다."""
    texts = ["5C", "OPN", "DE1", "U5", "10"]
    script = (f"import {{ displayQuestion }} from {json.dumps((pc.PUBLIC / 'js' / 'photo.js').as_uri())};"
              f"console.log(JSON.stringify({json.dumps(texts)}.map((t) => displayQuestion(t, 'code'))));")
    done = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, encoding="utf-8", check=True)
    assert json.loads(done.stdout) == [pc.question(t) for t in texts]


# ── score ──
def scored(lab, capsys, kind="display"):
    lab.read_all(kind)
    capsys.readouterr()
    pc.main(["score", "--kind", kind])
    return capsys.readouterr().out


def test_score_splits_ww90t_and_rest(lab, capsys):
    lab.prepared()
    by_id = {r["id"]: r["no"] for r in answers()}
    lab.replies |= {by_id["c17"]: UNREAD, by_id["c01"]: UNREAD | {"kind": "code", "texts": ["LE"]},
                    by_id["c10"]: UNREAD | {"kind": "sentence", "texts": ["몰래 읽은 글"]}}
    out = scored(lab, capsys)
    assert "전체 24장: 맞음 21 · 틀림 2 · 못 읽음 1" in out
    assert "WW90T 8장: 맞음 7 · 틀림 0 · 못 읽음 1" in out and "나머지 16장: 맞음 14 · 틀림 2 · 못 읽음 0" in out
    assert f"틀린 사진: {by_id['c10']}(문장), {by_id['c01']} LE" in out and f"못 읽은 사진: {by_id['c17']}" in out
    assert SECRET not in out and "몰래" not in out


@pytest.mark.parametrize("unread,line", [(4, "맞게 읽음 20(20 이상): 넘음"), (5, "맞게 읽음 19(20 이상): 못 넘음")])
def test_display_right_boundary(lab, capsys, unread, line):
    lab.prepared()
    lab.replies |= dict.fromkeys(code_numbers()[:unread], UNREAD)
    assert line in scored(lab, capsys)


@pytest.mark.parametrize("wrong,line", [(2, "틀리게 읽음 2(2 이하): 넘음"), (3, "틀리게 읽음 3(2 이하): 못 넘음")])
def test_display_wrong_boundary(lab, capsys, wrong, line):
    lab.prepared()
    lab.replies |= dict.fromkeys(code_numbers()[:wrong], UNREAD | {"kind": "code", "texts": ["ZZ"]})
    assert line in scored(lab, capsys)


@pytest.mark.parametrize("last,line", [(3000, "평균 3,000.00ms(3,000ms 이하): 넘음"), (3024, "평균 3,001.00ms(3,000ms 이하): 못 넘음"),
                                       (3001, "평균 3,000.04ms(3,000ms 이하): 못 넘음")])
def test_mean_time_boundary(lab, capsys, last, line):
    lab.prepared()
    lab.replies = {r["no"]: right(r) | {"ms": last if r["no"] == 24 else 3000} for r in answers()}
    assert line in scored(lab, capsys)


def test_timeout_counts_as_15_seconds_in_the_mean(lab, capsys):
    lab.prepared()
    lab.replies |= {1: {"timeout": True}, 2: right(answers()[1]) | {"ms": 15200}}  # 제한을 조금 넘겨 온 답도 시간 초과와 같다
    out = scored(lab, capsys)
    assert f"평균 {(15000 * 2 + 2000 * 22) / 24:,.2f}ms" in out and "시간 초과 2장" in out and "못 읽음 2" in out


def test_failed_photo_is_unreadable_but_not_in_the_mean(lab, capsys):
    lab.prepared()
    lab.replies[1] = PageApiError("terra-low-1024", "HTTP 500")
    out = scored(lab, capsys)
    assert "평균 2,000.00ms" in out and "오류로 평균에서 뺀 사진 1장" in out and "맞음 23 · 틀림 0 · 못 읽음 1" in out


@pytest.mark.parametrize("unread,line", [(2, "맞게 읽음 8(8 이상): 넘음"), (3, "맞게 읽음 7(8 이상): 못 넘음")])
def test_label_right_boundary(lab, capsys, unread, line):
    lab.prepared("label")
    lab.replies |= {n: UNREAD for n in range(1, unread + 1)}
    out = scored(lab, capsys, "label")
    assert line in out and "잘못 이어짐 0(0 이하): 넘음" in out and "제조번호" in out


def test_label_wrong_link_and_no_read_text_on_screen(lab, capsys):
    lab.prepared("label")
    lab.replies[1] = UNREAD | {"kind": "names", "texts": ["FX25WNA"]}  # 없는 모델의 라벨이 있는 모델로 이어짐
    lab.replies[2] = UNREAD | {"kind": "names", "texts": ["SERIAL0TEST0001"]}
    out = scored(lab, capsys, "label")
    assert "잘못 이어짐 1(0 이하): 못 넘음" in out and "틀린 사진: 1, 2" in out
    assert "SERIAL0" not in out and "FX25WNA" not in out  # 제조번호도 모델명 모양일 수 있어 번호만 낸다


def test_score_stops_before_everything_is_read_or_when_criteria_change(lab):
    lab.prepared()
    with pytest.raises(SystemExit):
        pc.main(["score", "--kind", "display"])
    lab.read_all()
    pc.CRITERIA.write_text(json.dumps(CRITERIA | {"display_right_min": 1}), encoding="utf-8")
    with pytest.raises(SystemExit, match="photo_criteria.json"):
        pc.main(["score", "--kind", "display"])


@pytest.mark.parametrize("command", [["score", "--kind", "display"], ["cases"]])
def test_counting_needs_the_committed_hash_of_what_was_read(lab, command):
    """지우고 다시 읽거나 읽은 글을 고치면, 커밋해 둔 해시와 달라 세지 못한다."""
    lab.prepared()
    pc.main(["read", "--kind", "display", "--estimate-usd", "0.04"])
    with pytest.raises(SystemExit, match="photo.md"):  # 아직 적지 않음
        pc.main(command)
    lab.record()
    path = pc.OUT / "display.jsonl"
    path.write_text(path.read_text(encoding="utf-8").replace("2000", "1000", 1), encoding="utf-8", newline="\n")
    pc.REPORT.write_text(pc.REPORT.read_text(encoding="utf-8") + sha(path.read_bytes()), encoding="utf-8")  # 적기만 하고 커밋하지 않음
    with pytest.raises(SystemExit, match="photo.md"):
        pc.main(command)
    assert not pc.CASES.exists()


@pytest.mark.parametrize("name", ["app/photo/match.py", "data/error_codes.json", "measure/photo_compare.py"])
def test_uncommitted_rules_stop_reading_and_counting(lab, name):
    lab.prepared()
    lab.read_all()
    path = lab.repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")
    for command in (["read", "--kind", "display", "--estimate-usd", "0.01"], ["score", "--kind", "display"], ["cases"]):
        with pytest.raises(SystemExit, match=path.name if name.startswith("measure") else name.split("/")[0]):
            pc.main(command)


def test_score_prints_what_it_was_counted_with(lab, capsys):
    lab.prepared()
    out = scored(lab, capsys)
    head = subprocess.run(["git", "-C", str(lab.repo), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    assert head in out and sha((pc.OUT / "display.jsonl").read_bytes()) in out


@pytest.mark.parametrize("wrong,line", [(2, "오답 2(2 이하): 넘음"), (3, "오답 3(2 이하): 못 넘음")])
def test_answer_wrong_boundary(lab, capsys, tmp_path, wrong, line):
    verdicts = ["오답"] * wrong + ["정답"] * (20 - wrong)
    path = tmp_path / "verdicts.txt"
    path.write_text("".join(f"답 {100 + n}: {v}\n" for n, v in enumerate(verdicts)), encoding="utf-8")
    pc.main(["score", "--verdicts", str(path)])
    out = capsys.readouterr().out
    assert line in out and "지어낸 답 0(0 이하): 넘음" in out


def test_borderline_is_judged_as_written_and_flipped_counts_are_shown(lab, capsys, tmp_path):
    verdicts = ["정답(경계)", "오답(경계)", "환각"] + ["정답"] * 17
    path = tmp_path / "verdicts.txt"
    path.write_text("".join(f"답 {100 + n}: {v}\n" for n, v in enumerate(verdicts)), encoding="utf-8")
    pc.main(["score", "--verdicts", str(path)])
    out = capsys.readouterr().out
    assert "정답 18 · 오답 1 · 환각 1" in out and "지어낸 답 1(0 이하): 못 넘음" in out and "오답 1(2 이하): 넘음" in out
    assert "나쁘게 뒤집으면 정답 17 · 오답 2 · 환각 1" in out and "좋게 뒤집으면 정답 19 · 오답 0 · 환각 1" in out


def test_verdicts_must_be_twenty(lab, tmp_path):
    path = tmp_path / "verdicts.txt"
    path.write_text("".join(f"답 {100 + n}: 정답\n" for n in range(19)), encoding="utf-8")
    with pytest.raises(SystemExit, match="19"):
        pc.main(["score", "--verdicts", str(path)])


@pytest.mark.parametrize("argv", [["score"], ["prepare"], ["read"], ["prepare", "--kind", "other"], ["score", "--kind", "display", "--verdicts", "x"]])
def test_arguments_are_checked(lab, argv):
    with pytest.raises(SystemExit):
        pc.main(argv)
    assert lab.calls == [] and not pc.ITEMS.exists()
