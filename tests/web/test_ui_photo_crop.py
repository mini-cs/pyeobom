"""표시창 사진을 보내기 전에 표시창을 한 번 눌러 네모를 놓는 상자(계획 Task 8 Step 2-5). chromium과 webkit. 사진은 코드로 만들고 AI는 부르지 않는다."""
import io

import pytest
from PIL import Image, ImageDraw
from playwright.sync_api import expect

pytestmark = pytest.mark.ui

SAMSUNG = "washer-samsung-ww90t"
TITLE, NOTE = "사진에서 표시창을 한 번 눌러 주세요", "누른 곳 둘레만 AI에 보내요"
SET_TITLE, SET_NOTE = "표시창이 네모 안에 있나요?", "아니면 표시창을 다시 눌러 주세요"
PANEL = (0.35, 0.4, 0.9, 0.75)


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


def around(x, y, size=(2000, 1500), scale=1.0):
    """누른 곳이 가운데인 네모. 너비 60%, 높이 40%(세로 사진은 × 너비 ÷ 높이)."""
    w, h = 0.6 * scale, 0.4 * scale * min(1, size[0] / size[1])
    return [x - w / 2, y - h / 2, x + w / 2, y + h / 2]


def tap(page, x, y):
    photo = page.locator(".crop-stage img").bounding_box()
    page.mouse.click(photo["x"] + x * photo["width"], photo["y"] + y * photo["height"])


def send(page):
    if page.locator(".crop").is_hidden():
        tap(page, 0.5, 0.5)
    button(page, "네모 안만 보내기").click()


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
    expect(box(page).locator(".photo-actions:not(.crop-sizes) button")).to_have_text(["다시 찍기", "네모 안만 보내기"])
    expect(button(page, "네모 안만 보내기")).to_be_disabled()
    expect(button(page, "네모 안만 보내기")).not_to_have_css("background-color", "rgb(17, 17, 17)")
    expect(page.locator(".crop")).to_be_hidden()
    expect(page.locator(".crop-sizes")).to_be_hidden()
    button(page, "네모 안만 보내기").click(force=True)  # 잠긴 버튼을 눌러도 나가지 않는다
    tap(page, 0.5, 0.5)
    expect(box(page).locator(".reask-title, .photo-note")).to_have_text([SET_TITLE, SET_NOTE, "네모 크기"])
    expect(box(page)).to_have_accessible_name(SET_TITLE)
    expect(box(page)).to_have_accessible_description(SET_NOTE)
    expect(box(page).locator("button:not(.crop-stage)")).to_have_text(["작게", "크게", "다시 찍기", "네모 안만 보내기"])
    expect(button(page, "네모 안만 보내기")).to_be_enabled()
    page.mouse.move(0, 0)
    expect(button(page, "네모 안만 보내기")).to_have_css("background-color", "rgb(17, 17, 17)")
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)
    assert lab.photos == [] and requests == []


def test_sends_only_the_inside_of_the_frame(framed, lab):
    page = framed()
    tap(page, 0.62, 0.58)
    button(page, "작게").click()
    near(frame(page), around(0.62, 0.58, scale=0.8))
    send(page)
    expect(button(page, "5C로 찾기")).to_be_visible()
    assert [p["path"] for p in lab.photos] == [f"/api/ask/photo?kind=display&model_id={SAMSUNG}"]
    image = sent(lab)
    assert abs(image.width / image.height - (0.48 * 2000) / (0.32 * 1500)) < 0.02
    assert all(abs(low - want) < 40 and abs(high - want) < 40 for (low, high), want in zip(image.getextrema(), (30, 160, 30)))  # 바깥의 빨강이 없다


def test_only_the_cropped_photo_stays_on_screen(framed, lab):
    page = framed()
    whole = box(page).locator("img").get_attribute("src")
    assert page.evaluate("(u) => fetch(u).then((r) => r.ok)", whole)
    send(page)
    expect(button(page, "5C로 찾기")).to_be_visible()
    shown = box(page).locator("img")
    expect(shown).to_have_count(1)
    assert shown.evaluate("(i) => i.decode().then(() => [i.naturalWidth, i.naturalHeight])") == list(sent(lab).size) == [1024, 512]
    assert page.evaluate("(u) => fetch(u).then(() => true, () => false)", whole) is False  # 자르기 전 사진의 주소는 풀렸다


@pytest.mark.parametrize("size", [(2000, 1500), (1500, 2000)])
def test_frame_is_around_the_tap(framed, size):
    page = framed(scene(*size))
    tap(page, 0.4, 0.55)
    near(frame(page), around(0.4, 0.55, size))
    tap(page, 0.6, 0.4)  # 다시 누르면 옮겨 간다
    near(frame(page), around(0.6, 0.4, size))
    assert page.locator(".crop").count() == 1


@pytest.mark.parametrize("at,box_", [((0.02, 0.5), [0, 0.3, 0.6, 0.7]), ((0.98, 0.5), [0.4, 0.3, 1, 0.7]),
                                     ((0.5, 0.02), [0.2, 0, 0.8, 0.4]), ((0.5, 0.98), [0.2, 0.6, 0.8, 1])])
def test_frame_keeps_its_size_at_the_edges(framed, at, box_):
    page = framed()
    tap(page, *at)
    near(frame(page), box_)


def test_smaller_and_larger_stop_at_the_ends(framed):
    page = framed()
    tap(page, 0.45, 0.55)
    small, large = button(page, "작게"), button(page, "크게")
    small.focus()
    for scale in (0.8, 0.6, 0.4):
        expect(small).to_be_enabled()
        page.keyboard.press("Enter")
        near(frame(page), around(0.45, 0.55, scale=scale))
    expect(small).to_be_disabled()
    expect(small).to_be_focused()  # 잠겨도 키보드의 자리를 잃지 않는다
    page.keyboard.press("Enter")
    near(frame(page), around(0.45, 0.55, scale=0.4))
    tap(page, 0.6, 0.5)  # 다시 눌러도 바꾼 크기는 그대로
    near(frame(page), around(0.6, 0.5, scale=0.4))
    tap(page, 0.45, 0.55)
    for _ in range(6):
        large.click()
    expect(large).to_be_disabled()
    expect(small).to_be_enabled()
    near(frame(page), [0, 0.55 - 0.32, 0.96, 0.55 + 0.32])  # 160%. 왼쪽 가장자리에서 안으로 밀렸다


def test_keyboard(framed, lab):
    page = framed()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Tab")
    photo = box(page).locator(".crop-stage")
    expect(photo).to_be_focused()
    expect(photo).to_have_accessible_name("고른 사진")
    page.keyboard.press("ArrowLeft")  # 네모가 없으면 아무 일도 없다
    expect(page.locator(".crop")).to_be_hidden()
    page.keyboard.press("Enter")
    near(frame(page), around(0.5, 0.5))
    expect(page.locator("#chat-status")).to_have_text(SET_TITLE)
    expect(photo).to_be_focused()
    page.evaluate("""() => { window.said = 0;
        new MutationObserver(() => { window.said += 1; }).observe(document.querySelector("#chat-status"), { childList: true, characterData: true, subtree: true }); }""")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowUp")
    near(frame(page), around(0.55, 0.45))
    page.keyboard.press("Space")  # 옮긴 네모를 가운데로 되돌리지 않는다
    near(frame(page), around(0.55, 0.45))
    for _ in range(9):
        page.keyboard.press("ArrowRight")
    near(frame(page), around(0.7, 0.45))
    page.keyboard.press("ArrowLeft")  # 끝에서 바로 돌아온다
    near(frame(page), around(0.65, 0.45))
    tap(page, 0.5, 0.5)
    assert page.evaluate("window.said") == 0  # 제목이 바뀔 때 한 번만 읽힌다
    assert lab.photos == []


def test_space_makes_the_frame_too(framed):
    page = framed()
    box(page).locator(".crop-stage").focus()
    page.keyboard.press("Space")
    near(frame(page), around(0.5, 0.5))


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
        tap(page, 0.5, 0.5)
        button(page, "크게").click()
        with page.expect_file_chooser() as chooser:
            button(page, "다시 찍기").click()
        chooser.value.set_files(scene(900, 1200))
        page.wait_for_function("document.querySelector('.crop-stage img')?.naturalHeight === 1024")
        expect(page.locator(".crop")).to_be_hidden()  # 새 사진에서는 처음부터
        expect(button(page, "네모 안만 보내기")).to_be_disabled()
        tap(page, 0.5, 0.5)
        near(frame(page), around(0.5, 0.5, (900, 1200)))
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)
    assert lab.photos == []


@pytest.mark.parametrize("leave", ["new", "retake"])
def test_leaving_while_cropping_sends_nothing(framed, lab, leave):
    page = framed()
    page.evaluate(HOLD)
    send(page)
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


def test_retry_sends_the_same_crop(framed, lab):
    page = framed()
    lab.reply = (503, {"error_code": "SERVICE_UNAVAILABLE", "message": "일시적인 문제(테스트)"})
    tap(page, 0.6, 0.6)
    send(page)
    expect(button(page, "다시 시도")).to_be_visible()
    lab.reply = (200, {"kind": "display", "status": "listed", "text": "5C"})
    button(page, "다시 시도").click()
    expect(button(page, "5C로 찾기")).to_be_visible()
    assert len(lab.photos) == 2 and lab.photos[0]["body"] == lab.photos[1]["body"]


@pytest.mark.parametrize("size", [(2000, 1500), (1500, 2000), (300, 200), (1000, 4000)])
def test_fits_a_small_phone(framed, size):
    page = framed(scene(*size), width=360, height=640)
    tap(page, 0.5, 0.5)
    page.wait_for_timeout(200)
    photo, group = page.locator(".crop-stage img").bounding_box(), box(page).bounding_box()
    tallest = 0.46 * 640
    assert abs(photo["width"] / photo["height"] - size[0] / size[1]) < 0.02 * size[0] / size[1]
    assert abs(photo["width"] - (group["width"] - 32)) < 1 or abs(photo["height"] - tallest) < 1  # 상자 너비나 가장 큰 높이에 맞는다
    assert photo["height"] <= tallest + 1 and photo["width"] <= group["width"] - 31
    assert page.evaluate("document.documentElement.scrollWidth") <= 360
    composer = page.locator(".composer").bounding_box()["y"]
    for name in ["작게", "크게", "다시 찍기", "네모 안만 보내기"]:
        at = button(page, name).bounding_box()
        assert at["y"] + at["height"] <= composer and at["height"] >= 44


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


def test_finger_swipe_scrolls_and_makes_no_frame(framed, each_browser):
    """진짜 손가락 움직임(chromium의 CDP). 밀면 화면이 움직이고 네모가 없다. 톡 누르면 네모가 생긴다."""
    if each_browser.browser_type.name != "chromium":
        pytest.skip("webkit은 손가락 움직임을 흉내 낼 수 없어 test_touch_is_left_to_the_page가 값만 본다")
    page = framed(scene(1500, 2000), width=360, height=480, has_touch=True, is_mobile=True)
    page.evaluate("scrollTo(0, 0)")
    page.wait_for_timeout(200)
    cdp = page.context.new_cdp_session(page)

    photo = page.locator(".crop-stage").bounding_box()
    x, y = photo["x"] + 0.5 * photo["width"], photo["y"] + 0.7 * photo["height"]
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    for n in range(1, 9):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y - 60 * n / 8}]})
        page.wait_for_timeout(50)
    page.wait_for_timeout(300)  # 멈춘 뒤 뗀다. 밀다가 바로 떼면 chromium에서 다음 톡 하나에 click이 오지 않았다(까닭은 확인하지 못함)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    page.wait_for_timeout(300)
    assert page.evaluate("scrollY") > 20
    expect(page.locator(".crop")).to_be_hidden()
    page.locator(".crop-stage").tap(position={"x": 0.6 * photo["width"], "y": 0.4 * photo["height"]})  # 가운데는 키보드의 자리와 같다
    near(frame(page), around(0.6, 0.4, (1500, 2000)), 0.01)


def test_touch_is_left_to_the_page(framed):
    page = framed()
    style = page.locator(".crop-stage").evaluate("(e) => { const s = getComputedStyle(e); return [s.touchAction, s.userSelect || s.webkitUserSelect]; }")
    assert style == ["manipulation", "none"]  # 길게 눌러도 선택되지 않는다
    assert page.evaluate("[...document.querySelectorAll('.crop-stage *')].every((e) => getComputedStyle(e).pointerEvents === 'none')")


def test_outside_is_dark_and_focus_and_ends_are_visible(framed):
    page = framed()
    photo = box(page).locator(".crop-stage")
    page.keyboard.press("Tab")
    expect(photo).to_be_focused()
    ring = photo.evaluate("(e) => getComputedStyle(e).boxShadow")

    def grey():  # 네모 밖(10%)과 안(25%)의 밝기
        shot = Image.open(io.BytesIO(photo.screenshot())).convert("L")
        return [shot.getpixel((round(x * shot.width), shot.height // 2)) for x in (0.1, 0.25)]

    outside, inside = grey()
    page.keyboard.press("Enter")
    dark, same = grey()
    assert dark < outside * 0.7 and abs(same - inside) < 5, (outside, dark, inside, same)  # 보내지 않는 곳만 어둡다
    small = button(page, "작게")
    page.keyboard.press("Tab")
    expect(small).to_have_css("box-shadow", ring)  # 회색 상자 위의 다른 버튼과 같은 포커스 링
    for _ in range(3):
        page.keyboard.press("Enter")
    expect(small).to_be_disabled()
    expect(small).to_have_css("background-color", "rgba(0, 0, 0, 0)")
    expect(button(page, "크게")).to_have_css("background-color", "rgb(255, 255, 255)")
