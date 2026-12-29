"""라벨 사진으로 모델 찾기 화면(v4.2 Task 4). chromium과 webkit 둘 다로 돌린다. 사진은 코드로 만들고 AI는 부르지 않는다."""
import re

import pytest
from playwright.sync_api import expect

from app.photo.jpeg import jpeg_size

pytestmark = pytest.mark.ui

SAMSUNG = "washer-samsung-ww90t"
LOADING = "글자를 읽고 있어요"
OPEN_ERROR = "이 사진은 열 수 없어요. 다른 사진을 골라 주세요"
BUSY = "잠깐 뒤에 다시 시도해 주세요"
REQUEST_NOTE = "가전 종류를 누르면 이 모델을 요청할 수 있어요"
UNSUPPORTED = ["세탁기", "건조기", "에어컨", "다시 찍기"]


def answer(status, text=None, model_id=None):
    return 200, {"kind": "label", "status": status, "model_id": model_id, "text": text}


def go_category(page):
    page.get_by_role("link", name="시작하기").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("어떤 가전이 궁금하세요?")


def card(page):
    return page.get_by_role("button", name="라벨 사진으로 바로 찾기")


def choose(page, file):
    """[라벨 사진으로 바로 찾기] → 파일 고르기."""
    with page.expect_file_chooser() as chooser:
        card(page).click()
    chooser.value.set_files(file)


def box(page, title):
    return page.get_by_role("group", name=title, exact=True)


def assert_box(page, title, buttons, note=None):
    b = box(page, title)
    expect(b).to_be_visible()
    expect(b.locator("p")).to_have_text([title, note] if note else [title])
    expect(b.get_by_role("button")).to_have_text(buttons)
    expect(b).to_be_focused()  # 카드가 사라져도 포커스가 body로 떨어지지 않고, 제목이 읽힌다
    expect(card(page)).to_be_hidden()
    return b


@pytest.fixture
def start(lab, make_photo):
    """켜진 화면을 열고 사진 한 장을 고른다."""
    def go(reply, file=None):
        lab.reply = reply
        page = lab.open()
        go_category(page)
        choose(page, file or make_photo())
        return page
    return go


@pytest.mark.parametrize("photo", [(), ("display",)])
def test_no_card_when_label_is_off(lab, photo):
    page = lab.open(photo=photo)
    with page.expect_response("**/api/public-config"):
        go_category(page)
    page.wait_for_load_state("networkidle")
    expect(card(page)).to_be_hidden()
    expect(page.get_by_text("모델명을 모른다면")).to_be_hidden()


def test_card_copy_and_place(lab):
    page = lab.open()
    go_category(page)
    expect(card(page)).to_be_visible()
    area = page.locator("#photo-label")
    expect(area).to_have_text(re.compile(r"\s*모델명을 모른다면\s*라벨 사진으로 바로 찾기\s*가전 종류를 고르지 않아도 돼요\s*제조번호는 가리고 찍어도 돼요\s*"))
    tiles, find = page.locator(".tile-area").bounding_box(), area.bounding_box()
    assert find["y"] >= tiles["y"] + tiles["height"]  # 가전 네 칸 아래
    file = area.locator("input[type=file]")
    assert (file.get_attribute("accept"), file.get_attribute("capture")) == ("image/*", None)  # 사진첩에서도 고르게
    page.get_by_role("button", name="세탁기", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("세탁기 모델을 골라 주세요")
    expect(card(page)).to_be_hidden()  # 모델 고르는 화면에는 두지 않는다


def test_matched_starts_that_model(start, lab):
    page = start(answer("matched", "WW90T3000KW", SAMSUNG))
    b = assert_box(page, "WW90T3000KW 맞나요?", ["네, 이 모델로 시작", "다시 찍기", "직접 고르기"])
    assert lab.photos[0]["path"] == "/api/ask/photo?kind=label" and lab.photos[0]["type"] == "image/jpeg"
    b.get_by_role("button", name="네, 이 모델로 시작").click()
    page.wait_for_url(f"**/#chat/{SAMSUNG}")
    expect(page.get_by_role("heading", level=1)).to_have_text("삼성 드럼세탁기")
    assert len(lab.photos) == 1 and lab.asks == []


@pytest.mark.parametrize("name,appliance", [("세탁기", "washer"), ("건조기", "dryer"), ("에어컨", "aircon")])
def test_unsupported_opens_request_filled(start, name, appliance):
    page = start(answer("unsupported", "RH16TEST"))
    sent = []
    page.on("request", lambda r: sent.append(r.url))
    b = assert_box(page, "RH16TEST는 아직 없어요", UNSUPPORTED, REQUEST_NOTE)
    b.get_by_role("button", name=name).click()
    page.wait_for_url(f"**/#request/{appliance}")  # 주소에 모델명이 없음
    expect(page.locator("#request-kind")).to_have_text(name)
    expect(page.locator("#request-model")).to_have_value("RH16TEST")
    expect(page.locator("#login-email")).to_be_visible()  # 로그인 전이면 지금처럼 로그인 창이 열린다
    page.keyboard.press("Escape")
    expect(page.locator("#request-model")).to_have_value("RH16TEST")
    assert not [u for u in sent if "model_requests" in u or "RH16TEST" in u]  # 보내는 것은 사용자가 한다


def test_unsupported_box_says_what_buttons_do(start):
    page = start(answer("unsupported", "RH16TEST"))
    b = assert_box(page, "RH16TEST는 아직 없어요", UNSUPPORTED, REQUEST_NOTE)
    expect(b).to_have_accessible_description(REQUEST_NOTE)  # 상자에 포커스가 가면 안내 글도 읽힌다
    note, *kinds, retake = [e.bounding_box() for e in [b.get_by_text(REQUEST_NOTE), *b.get_by_role("button").all()]]
    assert len({k["y"] for k in kinds}) == 1 and note["y"] + note["height"] <= kinds[0]["y"]  # 글 아래 한 줄에 셋
    assert retake["y"] >= kinds[0]["y"] + kinds[0]["height"]  # 그 아래 줄에 너비를 채운 [다시 찍기]
    assert retake["x"] == pytest.approx(kinds[0]["x"], abs=1)
    assert retake["width"] == pytest.approx(kinds[-1]["x"] + kinds[-1]["width"] - kinds[0]["x"], abs=1)


def test_unsupported_then_retake(start, lab, make_photo):
    page = start(answer("unsupported", "RH16TEST"))
    b = assert_box(page, "RH16TEST는 아직 없어요", UNSUPPORTED, REQUEST_NOTE)
    lab.reply = answer("matched", "WW90T3000KW", SAMSUNG)
    with page.expect_file_chooser() as chooser:
        b.get_by_role("button", name="다시 찍기").click()
    chooser.value.set_files(make_photo())
    b = assert_box(page, "WW90T3000KW 맞나요?", ["네, 이 모델로 시작", "다시 찍기", "직접 고르기"])
    expect(b).to_have_accessible_description("")
    page.evaluate("location.hash = '#request/washer'")
    expect(page.locator("#request-kind")).to_have_text("세탁기")
    expect(page.locator("#request-model")).to_have_value("")  # 잘못 읽은 모델명은 남지 않는다


def test_button_color_returns_after_tap(lab, make_photo, assert_color_returns):
    lab.reply = answer("unreadable")
    page = lab.open(has_touch=True, is_mobile=True)
    go_category(page)
    choose(page, make_photo())
    assert_color_returns(page, box(page, "모델명을 읽지 못했어요").get_by_role("button", name="다시 찍기"))


def test_unsupported_name_is_used_once(start):
    page = start(answer("unsupported", "RH16TEST"))
    box(page, "RH16TEST는 아직 없어요").get_by_role("button", name="건조기").click()
    expect(page.locator("#request-model")).to_have_value("RH16TEST")
    page.evaluate("location.hash = '#request/washer'")
    expect(page.locator("#request-kind")).to_have_text("세탁기")
    expect(page.locator("#request-model")).to_have_value("")


def test_unsupported_name_clears_the_brand_typed_before(lab, make_photo):  # 앞서 적은 다른 회사 이름과 섞이지 않는다
    lab.reply = answer("unsupported", "RH16TEST")
    page = lab.open()
    page.evaluate("location.hash = '#request/washer'")
    expect(page.locator("#login-email")).to_be_visible()
    page.keyboard.press("Escape")  # 로그인 창 뒤의 칸에는 적을 수 없다
    expect(page.locator("#login-sheet")).to_be_hidden()
    page.locator("#request-brand").fill("엘지")
    page.locator("#request-model").fill("AAA111")
    expect(page.locator("#request-brand")).to_have_value("엘지")
    page.evaluate("location.hash = '#category'")
    choose(page, make_photo())
    box(page, "RH16TEST는 아직 없어요").get_by_role("button", name="세탁기").click()
    expect(page.locator("#request-model")).to_have_value("RH16TEST")
    expect(page.locator("#request-brand")).to_have_value("")


def test_choose(start):
    page = start(answer("choose"))
    assert_box(page, "모델을 하나로 정하지 못했어요", ["직접 고르기"]).get_by_role("button").click()
    expect(card(page)).to_be_visible()
    expect(page.locator("#photo-label [role=group]")).to_have_count(0)
    expect(page.get_by_role("button", name="세탁기", exact=True)).to_be_focused()  # 가전 고르기로 돌아감


def test_unreadable_then_retake(start, lab, make_photo):
    page = start(answer("unreadable"))
    b = assert_box(page, "모델명을 읽지 못했어요", ["다시 찍기", "직접 고르기"])
    lab.reply = answer("matched", "WW90T3000KW", SAMSUNG)
    with page.expect_file_chooser() as chooser:
        b.get_by_role("button", name="다시 찍기").click()
    chooser.value.set_files(make_photo())  # 같은 이름의 사진을 다시 골라도 읽는다
    assert_box(page, "WW90T3000KW 맞나요?", ["네, 이 모델로 시작", "다시 찍기", "직접 고르기"])
    assert len(lab.photos) == 2


def test_undecodable_file_shows_message(start, lab):
    page = start(answer("matched"), {"name": "가짜.heic", "mimeType": "image/heic", "buffer": b"not an image"})
    assert_box(page, OPEN_ERROR, ["다시 찍기", "직접 고르기"])
    assert lab.photos == []  # 서버로 가는 요청 0


def test_429_html_body_shows_retry(start, lab):
    page = start((429, "<html><body>Too Many Requests</body></html>"))
    b = assert_box(page, BUSY, ["다시 시도", "직접 고르기"])
    lab.reply = answer("choose")
    b.get_by_role("button", name="다시 시도").click()  # 사진을 다시 고르지 않아도 된다
    assert_box(page, "모델을 하나로 정하지 못했어요", ["직접 고르기"])
    assert len(lab.photos) == 2 and lab.photos[0]["body"] == lab.photos[1]["body"]


@pytest.mark.parametrize("reply,title,first", [
    ((504, {"error_code": "AI_TIMEOUT", "message": "답변이 늦어지고 있어요(테스트)"}), "답변이 늦어지고 있어요(테스트)", "다시 시도"),
    ((503, {"error_code": "SERVICE_UNAVAILABLE", "message": "일시적인 문제(테스트)"}), "일시적인 문제(테스트)", "다시 시도"),
    ((502, "<html>"), "일시적인 문제가 생겼어요. 잠시 후 다시 시도해 주세요", "다시 시도"),
    ((400, {"error_code": "PHOTO_INVALID", "message": OPEN_ERROR}), OPEN_ERROR, "다시 찍기")])
def test_server_errors(start, reply, title, first):
    assert_box(start(reply), title, [first, "직접 고르기"])


def test_loading_is_announced(lab, make_photo):
    lab.go.clear()
    lab.reply = answer("unreadable")
    page = lab.open()
    go_category(page)
    live = page.locator("#photo-label [aria-live=polite]")
    expect(live).to_have_text("")  # 알림 칸은 미리 있어야 읽힌다
    choose(page, make_photo())
    expect(live).to_have_text(LOADING)
    expect(page.locator("#photo-label .photo-box .loading")).to_have_text(LOADING)  # 결과와 같은 상자 안
    expect(page.locator("#photo-label .progress")).to_be_visible()
    expect(card(page)).to_be_hidden()
    lab.go.set()
    assert_box(page, "모델명을 읽지 못했어요", ["다시 찍기", "직접 고르기"])
    expect(live).to_have_text("")


@pytest.mark.parametrize("size,exif,sent", [((2000, 1500), False, (1024, 768)), ((2000, 1500), True, (768, 1024)),
                                            ((600, 400), True, (400, 600)), ((1024, 10), False, (1024, 10))])
def test_sent_photo_is_small_jpeg_without_exif(start, lab, make_photo, size, exif, sent):
    file = make_photo(*size, exif=exif)
    assert (b"Exif" in file["buffer"]) == exif
    page = start(answer("choose"), file)
    assert_box(page, "모델을 하나로 정하지 못했어요", ["직접 고르기"])
    body = lab.photos[0]["body"]
    assert body[:3] == b"\xff\xd8\xff" and jpeg_size(body) == sent  # 긴 변 1024 이하, 작은 사진은 키우지 않음, 바로 선 방향
    assert b"Exif" not in body


def test_late_result_is_dropped_after_leaving(lab, make_photo):
    lab.go.clear()
    lab.reply = answer("matched", "WW90T3000KW", SAMSUNG)
    page = lab.open()
    go_category(page)
    choose(page, make_photo())
    expect(page.locator("#photo-label .loading")).to_be_visible()
    page.get_by_role("button", name="세탁기", exact=True).click()
    expect(page.get_by_role("heading", level=1)).to_have_text("세탁기 모델을 골라 주세요")
    lab.go.set()
    page.go_back()
    expect(card(page)).to_be_visible()
    page.wait_for_load_state("networkidle")
    expect(page.locator("#photo-label [role=group], #photo-label .loading")).to_have_count(0)


def test_nothing_is_stored(start):
    page = start(answer("matched", "WW90T3000KW", SAMSUNG))
    box(page, "WW90T3000KW 맞나요?").wait_for()
    assert page.evaluate("[localStorage.length, sessionStorage.length]") == [0, 0]
