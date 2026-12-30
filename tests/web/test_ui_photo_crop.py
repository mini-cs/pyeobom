"""표시창 사진을 보내기 전에 네모를 맞추는 상자(계획 Task 8 Step 2-3). chromium과 webkit. 사진은 코드로 만들고 AI는 부르지 않는다."""
import io

import pytest
from PIL import Image, ImageDraw
from playwright.sync_api import expect

pytestmark = pytest.mark.ui

SAMSUNG = "washer-samsung-ww90t"
TITLE, NOTE = "네모를 표시창에 맞춰 주세요", "네모 안만 AI에 보내요. 글자가 잘리지 않게 맞춰 주세요"
CORNERS = ["왼쪽 위 모서리", "오른쪽 위 모서리", "왼쪽 아래 모서리", "오른쪽 아래 모서리"]
FIRST = [0.1, 0.3, 0.9, 0.7]  # 가운데, 너비 80% · 높이 40%
PANEL = (0.5, 0.5, 0.8, 0.7)


def scene(width=2000, height=1500):
    """빨간 바탕에 초록 표시창(PANEL)이 있는 사진."""
    data, image = io.BytesIO(), Image.new("RGB", (width, height), (220, 30, 30))
    left, top, right, bottom = PANEL
    ImageDraw.Draw(image).rectangle((left * width, top * height, right * width, bottom * height), (30, 160, 30))
    image.save(data, "JPEG", quality=95)
    return {"name": "가짜.jpg", "mimeType": "image/jpeg", "buffer": data.getvalue()}


def box(page):
    return page.locator("#photo-display-box [role=group]")


def button(page, name):
    return box(page).get_by_role("button", name=name, exact=True)


def pick(page, file):
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="표시창 사진으로 묻기").click()
    chooser.value.set_files(file)


@pytest.fixture
def framed(lab):
    """세탁기 대화에서 사진을 골라 네모가 뜬 화면."""
    def go(file=None, width=390, height=844, **device):
        lab.reply = (200, {"kind": "display", "status": "listed", "text": "5C"})
        page = lab.open(**device)
        page.set_viewport_size({"width": width, "height": height})
        page.evaluate("(m) => { location.hash = `#chat/${m}`; }", SAMSUNG)
        pick(page, file or scene())
        expect(button(page, "네모 안만 보내기")).to_be_visible()
        return page
    return go


def frame(page):
    """화면에 그려진 네모의 자리. 사진에 대한 비율 [왼쪽, 위, 오른쪽, 아래]."""
    return page.evaluate("""() => {
        const p = document.querySelector(".crop-stage img").getBoundingClientRect();
        const c = document.querySelector(".crop").getBoundingClientRect();
        return [(c.left - p.left) / p.width, (c.top - p.top) / p.height, (c.right - p.left) / p.width, (c.bottom - p.top) / p.height];
    }""")


def near(got, wanted, by=0.004):
    assert all(abs(a - b) < by for a, b in zip(got, wanted, strict=True)), (got, wanted)


def drag(page, start, to, release=True):
    """사진에 대한 비율 자리 start에서 to까지 끈다. 1을 넘으면 사진 밖."""
    photo = page.locator(".crop-stage img").bounding_box()
    at = lambda p: (photo["x"] + p[0] * photo["width"], photo["y"] + p[1] * photo["height"])
    page.mouse.move(*at(start))
    page.mouse.down()
    page.mouse.move(*at(to), steps=5)
    if release:
        page.mouse.up()


def sent(lab):
    return Image.open(io.BytesIO(lab.photos[-1]["body"])).convert("RGB")


HOLD = """() => { const make = window.createImageBitmap; window.go = [];
    window.createImageBitmap = (...a) => new Promise((r) => { window.go.push(() => r(make(...a))); }); }"""
# 풀지 않은 사진 주소를 window.live에 모은다
COUNT = """() => { window.live = new Set(); const [make, drop] = [URL.createObjectURL, URL.revokeObjectURL];
    URL.createObjectURL = (b) => { const u = make.call(URL, b); window.live.add(u); return u; };
    URL.revokeObjectURL = (u) => { window.live.delete(u); drop.call(URL, u); }; }"""


def test_shows_the_photo_and_sends_nothing_before_the_press(framed, lab):
    page = framed()
    requests = []
    page.on("request", lambda r: requests.append(r.url) if not r.url.startswith("blob:") else None)
    with page.expect_file_chooser() as chooser:  # 고르는 때부터 나가는 요청을 모두 본다
        button(page, "다시 찍기").click()
    chooser.value.set_files(scene(1000, 750))
    page.wait_for_function("document.querySelector('.crop-stage img')?.naturalWidth === 1000")
    expect(box(page).locator("p")).to_have_text([TITLE, NOTE])
    expect(box(page)).to_be_focused()
    expect(box(page)).to_have_accessible_name(TITLE)
    expect(box(page)).to_have_accessible_description(NOTE)
    expect(box(page).locator("img")).to_have_attribute("alt", "고른 사진")
    expect(box(page).locator(".photo-actions button")).to_have_text(["다시 찍기", "네모 안만 보내기"])
    expect(button(page, "네모 안만 보내기")).to_have_css("background-color", "rgb(17, 17, 17)")
    near(frame(page), FIRST)
    drag(page, (0.5, 0.5), (0.55, 0.55))
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)
    assert lab.photos == [] and requests == []


def test_sends_only_the_inside_of_the_frame(framed, lab):
    page = framed()
    left, top, right, bottom = PANEL
    drag(page, (FIRST[0], FIRST[1]), (left + 0.02, top + 0.02))
    drag(page, (FIRST[2], FIRST[3]), (right - 0.02, bottom - 0.02))
    near(frame(page), [left + 0.02, top + 0.02, right - 0.02, bottom - 0.02])
    button(page, "네모 안만 보내기").click()
    expect(button(page, "5C로 찾기")).to_be_visible()
    assert [p["path"] for p in lab.photos] == [f"/api/ask/photo?kind=display&model_id={SAMSUNG}"]
    image = sent(lab)
    assert abs(image.width / image.height - (0.26 * 2000) / (0.16 * 1500)) < 0.05
    assert all(abs(low - want) < 40 and abs(high - want) < 40 for (low, high), want in zip(image.getextrema(), (30, 160, 30)))  # 바깥의 빨강이 없다


def test_only_the_cropped_photo_stays_on_screen(framed, lab):
    page = framed()
    whole = box(page).locator("img").get_attribute("src")
    assert page.evaluate("(u) => fetch(u).then((r) => r.ok)", whole)
    button(page, "네모 안만 보내기").click()
    expect(button(page, "5C로 찾기")).to_be_visible()
    shown = box(page).locator("img")
    expect(shown).to_have_count(1)
    assert shown.evaluate("(i) => i.decode().then(() => [i.naturalWidth, i.naturalHeight])") == list(sent(lab).size) == [1024, 384]
    assert page.evaluate("(u) => fetch(u).then(() => true, () => false)", whole) is False  # 자르기 전 사진의 주소는 풀렸다


def test_corners_resize_and_inside_moves(framed):
    page = framed()
    drag(page, (0.9, 0.3), (0.7, 0.4))  # 오른쪽 위
    near(frame(page), [0.1, 0.4, 0.7, 0.7])
    drag(page, (0.1, 0.7), (0.2, 0.8))  # 왼쪽 아래
    near(frame(page), [0.2, 0.4, 0.7, 0.8])
    drag(page, (0.45, 0.6), (0.55, 0.5))
    near(frame(page), [0.3, 0.3, 0.8, 0.7])


def test_frame_stays_inside_the_photo_and_not_too_small(framed):
    page = framed()
    drag(page, (0.5, 0.5), (1.4, -0.4))
    near(frame(page), [0.2, 0, 1, 0.4])
    drag(page, (0.2, 0.4), (-0.5, 1.5))
    near(frame(page), [0, 0, 1, 1])
    drag(page, (0, 0), (1.5, 1.5))
    size = page.locator(".crop").bounding_box()
    assert abs(size["width"] - 40) < 1 and abs(size["height"] - 40) < 1
    near(frame(page)[2:], [1, 1])
    x, y = frame(page)[0], frame(page)[1]
    drag(page, ((x + 1) / 2, (y + 1) / 2), (0.5, 0.5))  # 가장 작을 때도 안쪽을 잡아 옮길 수 있다
    small = frame(page)
    near([(small[0] + small[2]) / 2, (small[1] + small[3]) / 2], [0.5, 0.5], 0.01)


def test_keyboard(framed, lab):
    page = framed()
    for name in ["네모 옮기기", *CORNERS]:
        page.keyboard.press("Tab")
        expect(button(page, name)).to_be_focused()
    page.keyboard.press("ArrowLeft")  # 오른쪽 아래 모서리
    page.keyboard.press("ArrowUp")
    near(frame(page), [0.1, 0.3, 0.88, 0.68])
    button(page, "네모 옮기기").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowDown")
    near(frame(page), [0.12, 0.32, 0.9, 0.7])
    for _ in range(60):
        page.keyboard.press("ArrowRight")
    near(frame(page), [0.22, 0.32, 1, 0.7])
    expect(page.locator("#chat-status")).to_have_text("")  # 옮기는 동안에는 알리지 않는다
    expect(button(page, "네모 옮기기")).to_be_focused()
    assert lab.photos == []


def test_page_scrolls_only_outside_the_frame(framed):
    page = framed()
    action = "(e) => getComputedStyle(e).touchAction"
    assert {button(page, name).evaluate(action) for name in ["네모 옮기기", *CORNERS]} == {"none"}
    assert page.locator(".crop-stage").evaluate(action) == "auto"


def test_second_finger_does_not_move_the_frame(framed):
    page = framed()
    drag(page, (0.5, 0.5), (0.52, 0.5), release=False)
    before = frame(page)
    page.evaluate("""() => { const move = document.querySelector(".crop-move");
        for (const [type, x] of [["pointerdown", 100], ["pointermove", 300], ["pointerup", 300]])
            move.dispatchEvent(new PointerEvent(type, { pointerId: 99, clientX: x, clientY: 300, bubbles: true, isPrimary: false })); }""")
    near(frame(page), before)
    photo = page.locator(".crop-stage img").bounding_box()
    page.mouse.move(photo["x"] + 0.55 * photo["width"], photo["y"] + 0.5 * photo["height"])
    near(frame(page), [0.15, 0.3, 0.95, 0.7])
    page.mouse.up()


def test_corners_are_44px_and_look_20px(framed):
    page = framed()
    for name in CORNERS:
        size = button(page, name).bounding_box()
        assert (size["width"], size["height"]) == (44, 44)
        assert button(page, name).evaluate("(b) => getComputedStyle(b, '::before').width") == "20px"


@pytest.mark.parametrize("leave", ["new", "ask", "retake"])
def test_leaving_the_box_sends_nothing(framed, lab, leave):
    page = framed()
    if leave == "new":
        page.get_by_role("button", name="새 대화").click()
        expect(box(page)).to_have_count(0)
    elif leave == "ask":
        page.locator("#question").fill("가짜 질문")
        page.locator("#question").press("Enter")
        expect(box(page)).to_have_count(0)
    else:
        with page.expect_file_chooser() as chooser:
            button(page, "다시 찍기").click()
        drag(page, (0.5, 0.5), (0.55, 0.5))
        chooser.value.set_files(scene(900, 1200))
        page.wait_for_function("document.querySelector('.crop-stage img')?.naturalHeight === 1024")
        near(frame(page), FIRST)  # 새 사진에서는 처음 자리로
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)
    assert lab.photos == []


@pytest.mark.parametrize("leave", ["new", "retake"])
def test_leaving_while_cropping_sends_nothing(framed, lab, leave):
    page = framed()
    page.evaluate(HOLD)
    button(page, "네모 안만 보내기").click()
    page.wait_for_function("window.go.length === 1")
    if leave == "new":
        page.get_by_role("button", name="새 대화").click()
    else:
        pick(page, scene(900, 1200))  # 자르는 동안 다른 사진을 고른다
        page.wait_for_function("window.go.length === 2")
        page.evaluate("window.go[1]()")
        expect(button(page, "네모 안만 보내기")).to_be_visible()
    page.evaluate("window.go[0]()")
    page.wait_for_timeout(300)
    expect(box(page)).to_have_count(0 if leave == "new" else 1)
    if leave == "retake":
        expect(button(page, "네모 안만 보내기")).to_be_visible()
    assert lab.photos == []


def test_photo_opened_late_does_not_replace_the_newer_one(framed, lab):
    page = framed()
    page.evaluate(HOLD)
    page.evaluate(COUNT)
    for n, file in enumerate([scene(1000, 750), scene(750, 1000)], 1):
        pick(page, file)
        page.wait_for_function("(n) => window.go.length === n", arg=n)
    page.evaluate("window.go[1]()")
    page.wait_for_function("document.querySelector('.crop-stage img')?.naturalHeight === 1000")
    page.evaluate("window.go[0]()")
    page.wait_for_timeout(300)
    assert page.locator(".crop-stage img").evaluate("(i) => i.naturalHeight") == 1000
    assert page.evaluate("window.live.size") == 1  # 늦게 열린 사진의 주소는 풀렸다
    page.get_by_role("button", name="새 대화").click()
    assert page.evaluate("window.live.size") == 0
    assert lab.photos == []


def test_photo_that_cannot_be_drawn_leaves_no_address(framed, lab):
    page = framed()
    page.evaluate(COUNT)
    page.evaluate("() => { HTMLImageElement.prototype.decode = () => Promise.reject(new DOMException('', 'EncodingError')); }")
    pick(page, scene(1000, 750))
    expect(box(page).locator("p")).to_have_text(["이 사진은 열 수 없어요. 다른 사진을 골라 주세요"])
    assert page.evaluate("window.live.size") == 0 and lab.photos == []


def test_interrupted_drag_can_start_again(framed):
    page = framed()
    drag(page, (0.5, 0.5), (0.52, 0.5), release=False)
    page.evaluate("""() => { const move = document.querySelector(".crop-move");  // 전화가 오는 것처럼 끊긴다
        for (let id = 0; id < 50; id++) if (move.hasPointerCapture(id)) move.releasePointerCapture(id); }""")
    page.mouse.move(5, 5)
    held = frame(page)
    page.mouse.move(100, 100)
    near(frame(page), held)
    page.mouse.up()
    drag(page, (0.5, 0.5), (0.45, 0.5))
    near(frame(page), [held[0] - 0.05, *held[1:2], held[2] - 0.05, held[3]])


def test_retry_sends_the_same_crop(framed, lab):
    page = framed()
    lab.reply = (503, {"error_code": "SERVICE_UNAVAILABLE", "message": "일시적인 문제(테스트)"})
    drag(page, (0.9, 0.7), (0.7, 0.6))
    button(page, "네모 안만 보내기").click()
    expect(button(page, "다시 시도")).to_be_visible()
    lab.reply = (200, {"kind": "display", "status": "listed", "text": "5C"})
    button(page, "다시 시도").click()
    expect(button(page, "5C로 찾기")).to_be_visible()
    assert len(lab.photos) == 2 and lab.photos[0]["body"] == lab.photos[1]["body"]


@pytest.mark.parametrize("size", [(2000, 1500), (1500, 2000), (300, 200), (1000, 4000)])
def test_fits_a_small_phone(framed, size):
    page = framed(scene(*size), width=360, height=640)
    page.wait_for_timeout(200)
    photo, group = page.locator(".crop-stage img").bounding_box(), box(page).bounding_box()
    tallest = 0.46 * 640
    assert abs(photo["width"] / photo["height"] - size[0] / size[1]) < 0.02 * size[0] / size[1]
    assert abs(photo["width"] - (group["width"] - 32)) < 1 or abs(photo["height"] - tallest) < 1  # 상자 너비나 가장 큰 높이에 맞는다
    assert photo["height"] <= tallest + 1 and photo["width"] <= group["width"] - 31
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    composer = page.locator(".composer").bounding_box()["y"]
    for name in ["다시 찍기", "네모 안만 보내기"]:
        at = button(page, name).bounding_box()
        assert at["y"] + at["height"] <= composer


def test_label_photo_has_no_frame(lab):
    page = lab.open()
    page.evaluate("location.hash = '#category'")
    page.locator("#photo-label-open").click()
    with page.expect_file_chooser() as chooser:
        page.get_by_role("button", name="사진 찍기").click()
    chooser.value.set_files(scene())
    expect(page.locator("#photo-label-box .reask-title")).to_be_visible()
    expect(page.locator(".crop-stage")).to_have_count(0)
    assert [p["path"] for p in lab.photos] == ["/api/ask/photo?kind=label"]


def test_finger_drags_the_frame_and_scrolls_outside(framed, each_browser):
    """진짜 손가락 움직임(chromium의 CDP). 네모 안에서는 네모만, 네모 밖에서는 화면만 움직인다."""
    if each_browser.browser_type.name != "chromium":
        pytest.skip("webkit은 손가락 움직임을 흉내 낼 수 없어 touch-action 값만 본다")
    page = framed(scene(1500, 2000), width=360, height=480, has_touch=True, is_mobile=True)
    page.evaluate("scrollTo(0, 0)")
    page.wait_for_timeout(200)
    cdp = page.context.new_cdp_session(page)

    def swipe(at, by):
        photo = page.locator(".crop-stage img").bounding_box()
        x, y = photo["x"] + at[0] * photo["width"], photo["y"] + at[1] * photo["height"]
        cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        for n in range(1, 9):
            cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y + by * n / 8}]})
        cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        page.wait_for_timeout(300)

    swipe((0.5, 0.5), -40)
    moved = frame(page)
    assert page.evaluate("scrollY") == 0 and moved[1] < FIRST[1] - 0.05
    swipe((0.5, 0.9), -60)
    assert page.evaluate("scrollY") > 20
    near(frame(page), moved)
