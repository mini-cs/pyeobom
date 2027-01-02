"""라벨 사진으로 모델 찾기 화면(v4.2 Task 4). chromium과 webkit 둘 다로 돌린다. 사진은 코드로 만들고 AI는 부르지 않는다."""
import re

import pytest
from playwright.sync_api import expect

from app.photo.jpeg import jpeg_size

pytestmark = pytest.mark.ui

SAMSUNG = "washer-samsung-ww90t"
LOADING = "글자를 읽고 있어요"
OPEN_ERROR = "이 사진은 열 수 없어요. 다른 사진을 골라 주세요"
LIMIT_RULE = "사진은 10분에 5번까지 읽을 수 있어요"
CAN_READ = "이제 사진을 읽을 수 있어요"
HTML_429 = (429, "<html><body>Too Many Requests</body></html>")
REQUEST_NOTE = "가전 종류를 누르면 이 모델을 요청할 수 있어요"
GUIDE = "라벨을 가까이에서 찍어 주세요"
GUIDE_NOTE = "제조번호는 가리고 찍어도 돼요"
UNREADABLE = "모델명을 읽지 못했어요"
UNREADABLE_NOTE = "라벨이 작거나 흐리면 읽기 어려워요. 더 가까이에서 다시 찍어 주세요"
UNSUPPORTED = ["세탁기", "건조기", "에어컨", "다시 찍기"]


def answer(status, text=None, model_id=None):
    return 200, {"kind": "label", "status": status, "model_id": model_id, "text": text}


def go_category(page):
    page.get_by_role("link", name="시작하기").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("어떤 가전이 궁금하세요?")


def card(page):
    return page.get_by_role("button", name="라벨 사진으로 바로 찾기")


def choose(page, file):
    """[라벨 사진으로 바로 찾기] → 안내 상자의 [사진 찍기] → 파일 고르기."""
    card(page).click()
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="사진 찍기").click()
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
    assert_color_returns(page, box(page, UNREADABLE).get_by_role("button", name="다시 찍기"))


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
    b = assert_box(page, UNREADABLE, ["직접 고르기", "다시 찍기"], UNREADABLE_NOTE)
    expect(b).to_have_accessible_description(UNREADABLE_NOTE)
    image = b.locator("img")
    expect(image).to_have_attribute("alt", "고른 사진")
    page.wait_for_function("document.querySelector('#photo-label-box img').naturalWidth === 2000")  # 보낸 그 사진
    expect(b.get_by_role("button", name="직접 고르기")).to_have_css("background-color", "rgb(255, 255, 255)")
    expect(b.get_by_role("button", name="다시 찍기")).to_have_css("background-color", "rgb(17, 17, 17)")
    photo, title = image.bounding_box(), b.get_by_text(UNREADABLE).bounding_box()
    assert photo["width"] == 128 and photo["x"] + photo["width"] <= title["x"]  # 왼쪽 사진, 오른쪽 글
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


# ── 횟수 제한(계획 Task 8 Step 2-1). 시간은 가짜 시계로 넘긴다 ──
def card_says(minutes):
    return f"늦어도 {minutes}분 뒤에 다시 찍을 수 있어요. 10분에 5번까지 읽을 수 있어요"


def no_picker(page, press):
    """누르는 동안 사진 고르기가 열리지 않는다."""
    opened = []
    page.on("filechooser", lambda chooser: opened.append(chooser))
    press()
    page.wait_for_timeout(200)
    assert opened == []


@pytest.fixture
def limited(lab, make_photo):
    """라벨 사진을 골라 7분 뒤에 풀리는 횟수 제한에 걸린다."""
    lab.reply, lab.headers = HTML_429, {"Retry-After": "420"}
    page = lab.open()
    page.clock.install()
    go_category(page)
    choose(page, make_photo())
    b = assert_box(page, "늦어도 7분 뒤에 읽을 수 있어요", ["직접 고르기"], LIMIT_RULE)
    expect(b).to_have_accessible_description(LIMIT_RULE)
    expect(b.locator("img")).to_have_count(0)
    return page


def test_limit_box_then_same_photo_again(limited, lab):
    page = limited
    page.clock.fast_forward(60_000)
    expect(box(page, "늦어도 6분 뒤에 읽을 수 있어요")).to_be_visible()
    live = page.locator("#photo-label-status")
    expect(live).to_have_text("")  # 1분마다 바뀌는 숫자는 알리지 않는다
    page.clock.fast_forward(6 * 60_000)
    b = box(page, CAN_READ)
    expect(b.locator("p:visible")).to_have_text([CAN_READ])
    expect(b.get_by_role("button")).to_have_text(["직접 고르기", "다시 시도"])
    expect(b).to_have_accessible_description("")
    expect(live).to_have_text(CAN_READ)
    lab.reply = answer("choose")
    b.get_by_role("button", name="다시 시도").click()  # 사진을 다시 고르지 않아도 된다
    assert_box(page, "모델을 하나로 정하지 못했어요", ["직접 고르기"])
    assert len(lab.photos) == 2 and lab.photos[0]["body"] == lab.photos[1]["body"]


def test_limited_card_stays_locked_until_time(limited, lab):
    page = limited
    page.get_by_role("button", name="직접 고르기").click()
    expect(page.get_by_role("button", name="세탁기", exact=True)).to_be_focused()
    expect(card(page)).to_have_accessible_name(f"라벨 사진으로 바로 찾기 {card_says(7)}")
    expect(card(page)).to_have_attribute("aria-disabled", "true")
    no_picker(page, lambda: card(page).click(force=True))
    expect(page.locator("#photo-label [role=group]")).to_have_count(0)
    page.clock.fast_forward(60_000)
    expect(card(page)).to_contain_text(card_says(6))
    page.evaluate("location.hash = '#model/washer'")  # 화면을 옮겼다 와도 남는다
    expect(card(page)).to_be_hidden()
    page.evaluate("location.hash = '#category'")
    expect(card(page)).to_contain_text(card_says(6))
    page.clock.fast_forward(6 * 60_000)
    expect(card(page)).to_have_accessible_name("라벨 사진으로 바로 찾기 가전 종류를 고르지 않아도 돼요")
    expect(card(page)).not_to_have_attribute("aria-disabled", "true")
    assert len(lab.photos) == 1


def test_photo_picked_before_the_lock_is_not_sent(lab, make_photo):
    """표시창 사진의 답을 기다리다 라벨 화면으로 옮겨 사진 고르기를 연 사이에 잠기면, 고른 사진을 보내지 않는다."""
    lab.go.clear()
    lab.reply, lab.headers = HTML_429, {"Retry-After": "420"}
    page = lab.open()
    page.evaluate(f"location.hash = '#chat/{SAMSUNG}'")
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="표시창 사진으로 묻기").click()
    chooser.value.set_files(make_photo())
    page.locator(".crop-stage").click()
    page.get_by_role("button", name="네모 안만 보내기").click()
    expect(page.locator("#photo-display-box .loading")).to_be_visible()
    page.evaluate("location.hash = '#category'")
    expect(card(page)).to_be_visible()
    card(page).click()
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="사진 찍기").click()
    lab.go.set()
    expect(page.locator("#photo-label-open")).to_have_attribute("aria-disabled", "true")
    no_picker(page, page.get_by_role("button", name="사진 찍기").click)  # 안내 상자가 열려 있어도 고르기는 열리지 않는다
    expect(card(page)).to_be_focused()  # 까닭이 적힌 카드로 돌아온다
    expect(card(page)).to_contain_text(card_says(7))
    chooser.value.set_files(make_photo())
    expect(box(page, "늦어도 7분 뒤에 읽을 수 있어요")).to_be_visible()
    assert len(lab.photos) == 1


# ── 찍는 안내(사용자 결정 (318)) ──
def test_guide_box(lab):
    page = lab.open()
    go_category(page)
    no_picker(page, card(page).click)  # 카드는 안내 상자만 연다
    b = assert_box(page, GUIDE, ["직접 고르기", "사진 찍기"], GUIDE_NOTE)
    expect(b).to_have_accessible_description(GUIDE_NOTE)
    expect(b.locator("figcaption")).to_have_text(["좋은 예: 꽉 차고 또렷하게", "나쁜 예: 멀거나 흐리게"])
    for hidden in b.locator("figcaption .visually-hidden").all():  # 소리로만 구분되는 글
        assert hidden.bounding_box()["width"] <= 1
    assert b.locator("svg").count() == b.locator("svg[aria-hidden=true]").count() == 4  # 그림 둘과 표시 둘은 읽지 않는다
    good, bad = (f.bounding_box() for f in b.locator("figure").all())
    assert good["y"] == bad["y"] and good["x"] + good["width"] <= bad["x"]
    b.get_by_role("button", name="직접 고르기").click()
    expect(card(page)).to_be_visible()
    expect(box(page, GUIDE)).to_have_count(0)
    expect(page.get_by_role("button", name="세탁기", exact=True)).to_be_focused()
    assert lab.photos == []


def test_guide_stays_when_picker_is_closed(lab):
    page = lab.open()
    go_category(page)
    card(page).click()
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="사진 찍기").click()
    chooser.value.set_files([])  # 고르지 않고 닫음
    expect(box(page, GUIDE)).to_be_visible()
    with page.expect_file_chooser():  # 다시 눌러도 열린다
        page.get_by_role("button", name="사진 찍기").click()
    assert lab.photos == []


def test_guide_closes_when_leaving(lab):
    page = lab.open()
    go_category(page)
    card(page).click()
    page.evaluate("location.hash = '#model/washer'")
    expect(page.get_by_role("heading", level=1)).to_have_text("세탁기 모델을 골라 주세요")
    page.go_back()
    expect(card(page)).to_be_visible()
    expect(box(page, GUIDE)).to_have_count(0)


def test_picker_opens_inside_the_tap(lab):
    """아이폰은 누른 처리 안에서 바로 연 고르기만 받아 준다: 누른 일이 끝나기 전에 input.click()이 불린다."""
    page = lab.open()
    go_category(page)
    card(page).click()
    page.evaluate("""() => {
        const input = document.querySelector('#photo-label-file');
        input.click = () => { window.opened = true; };
        const press = [...document.querySelectorAll('#photo-label-box button')].find((b) => b.textContent === '사진 찍기');
        press.click();
        window.inTap = window.opened === true;
    }""")
    assert page.evaluate("window.inTap")


@pytest.mark.parametrize("leave", ["pick", "move", "again", "limit"])
def test_photo_address_is_released(lab, make_photo, leave):
    lab.reply = answer("unreadable")
    page = lab.open()
    page.evaluate("""() => {
        const [make, drop] = [URL.createObjectURL, URL.revokeObjectURL];
        window.live = new Set();
        URL.createObjectURL = (b) => { const u = make.call(URL, b); window.live.add(u); return u; };
        URL.revokeObjectURL = (u) => { window.live.delete(u); drop.call(URL, u); };
    }""")
    go_category(page)
    choose(page, make_photo())
    b = box(page, UNREADABLE)
    expect(b.locator("img")).to_be_visible()
    assert page.evaluate("[...window.live]") == [b.locator("img").get_attribute("src")]
    if leave == "pick":
        b.get_by_role("button", name="직접 고르기").click()
    elif leave == "move":
        page.evaluate("location.hash = '#model/washer'")
        expect(page.locator("#model-title")).to_be_visible()
    else:
        lab.reply = answer("choose") if leave == "again" else HTML_429
        with page.expect_file_chooser() as chooser:
            b.get_by_role("button", name="다시 찍기").click()
        chooser.value.set_files(make_photo())
        expect(page.locator("#photo-label-box [role=group][aria-label*='" + ("하나로" if leave == "again" else "늦어도") + "']")).to_be_visible()
    expect(page.locator("#photo-label-box img")).to_have_count(0)
    assert page.evaluate("window.live.size") == 0
    assert page.evaluate("[localStorage.length, sessionStorage.length]") == [0, 0]


def test_narrow_screen_does_not_overflow(lab, make_photo):
    page = lab.open()
    page.set_viewport_size({"width": 320, "height": 700})
    go_category(page)

    def fits(area):
        page.wait_for_timeout(100)
        assert page.evaluate("document.documentElement.scrollWidth") <= 320
        assert area.evaluate("(b) => [b, ...b.querySelectorAll('*')].every((e) => e.scrollWidth <= e.clientWidth + 1 || !e.clientWidth"
                             " || e.matches('.visually-hidden'))")
    card(page).click()
    fits(box(page, GUIDE))
    lab.reply = answer("unreadable")
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="사진 찍기").click()
    chooser.value.set_files(make_photo(1500, 2000))
    expect(box(page, UNREADABLE).locator("img")).to_be_visible()
    fits(box(page, UNREADABLE))
    lab.reply = HTML_429
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="다시 찍기").click()
    chooser.value.set_files(make_photo())
    limit = box(page, "늦어도 10분 뒤에 읽을 수 있어요")
    expect(limit).to_be_visible()
    fits(limit)
    limit.get_by_role("button", name="직접 고르기").click()
    fits(card(page))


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
    assert_box(page, UNREADABLE, ["직접 고르기", "다시 찍기"], UNREADABLE_NOTE)
    expect(live).to_have_text("")


@pytest.mark.parametrize("size,exif,sent", [((4032, 3024), False, (2576, 1932)), ((4032, 3024), True, (1932, 2576)),
                                            ((600, 400), True, (400, 600)), ((2576, 10), False, (2576, 10))])
def test_sent_photo_is_small_jpeg_without_exif(start, lab, make_photo, size, exif, sent):
    file = make_photo(*size, exif=exif)
    assert (b"Exif" in file["buffer"]) == exif
    page = start(answer("choose"), file)
    assert_box(page, "모델을 하나로 정하지 못했어요", ["직접 고르기"])
    body = lab.photos[0]["body"]
    assert body[:3] == b"\xff\xd8\xff" and jpeg_size(body) == sent  # 긴 변 2576 이하, 작은 사진은 키우지 않음, 바로 선 방향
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


def test_unread_label_photo_keeps_its_height(lab, make_photo):  # 세로로 긴 사진의 높이를 줄이는 것은 표시창에서만
    page = lab.open()
    page.evaluate("location.hash = '#category'")
    card(page).click()
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="사진 찍기").click()
    chooser.value.set_files(make_photo(900, 1800))
    image = page.locator("#photo-label-box img")
    expect(image).to_be_visible()
    page.wait_for_function("document.querySelector('#photo-label-box img').complete")
    assert abs(image.bounding_box()["height"] - 256) < 1
