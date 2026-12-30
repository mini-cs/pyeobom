"""표시창 사진으로 묻기 화면(v4.2 Task 5). chromium과 webkit 둘 다로 돌린다. 사진은 코드로 만들고 AI는 부르지 않는다."""
import pytest
from playwright.sync_api import expect

from app.photo.jpeg import jpeg_size

pytestmark = pytest.mark.ui

SAMSUNG, LG, AIRCON = "washer-samsung-ww90t", "washer-lg-fx25", "aircon-lg-sq06fa1wds"
LOADING = "글자를 읽고 있어요"
READ = "이렇게 읽었어요"
UNLISTED = "설명서 목록에 없는 글자예요"
OPEN_ERROR = "이 사진은 열 수 없어요. 다른 사진을 골라 주세요"
BUSY = "잠깐 뒤에 다시 시도해 주세요"
SENTENCE = "가짜 문장을 확인하세요"
WHITE, BLACK = "rgb(255, 255, 255)", "rgb(17, 17, 17)"
LIMIT_RULE = "사진은 10분에 5번까지 읽을 수 있어요"
CAN_READ = "이제 사진을 읽을 수 있어요"
HTML_429 = (429, "<html><body>Too Many Requests</body></html>")


def answer(status, text=None):
    return 200, {"kind": "display", "status": status, "text": text}


def found(body, **changes):
    return 200, {"found": True, "answer": "가짜 답입니다(테스트)", "citations": [], "official_url": "https://example.com", "latency_ms": 1,
                 "pii_masked": False, "question_masked": body["question"], "rewritten_question": None, "reason": None} | changes


def missed(body):
    return found(body, found=False, answer="가짜 찾지 못함입니다(테스트)")


def open_chat(page, model=SAMSUNG):
    page.evaluate("(m) => { location.hash = `#chat/${m}`; }", model)
    page.wait_for_url(f"**/#chat/{model}")
    expect(page.locator("#question")).to_be_visible()


def camera(page):
    return page.get_by_role("button", name="표시창 사진으로 묻기")


def choose(page, file, send=True):
    """사진을 고르고 네모 안만 보낸다(네모는 test_ui_photo_crop.py가 본다)."""
    with page.expect_file_chooser() as chooser:
        camera(page).click()
    chooser.value.set_files(file)
    if send:
        send_crop(page)


def send_crop(page):
    page.locator(".crop-stage").click()
    button(page, "네모 안만 보내기").click()


def box(page):
    return page.locator("#photo-display-box [role=group]")


def button(page, name):
    return box(page).get_by_role("button", name=name, exact=True)


@pytest.fixture
def start(lab, make_photo):
    """세탁기 대화를 열고 사진 한 장을 고른다."""
    def go(reply, file=None, ask=found, **kw):
        lab.reply, lab.ask_reply = reply, ask
        page = lab.open(**kw)
        open_chat(page)
        choose(page, file or make_photo(), send=not file)
        return page
    return go


@pytest.mark.parametrize("photo,model,shown", [
    (("label", "display"), SAMSUNG, True), (("display",), LG, True), (("label", "display"), AIRCON, False),
    (("label",), SAMSUNG, False), ((), SAMSUNG, False)])
def test_camera_only_for_washers_when_on(lab, photo, model, shown):
    page = lab.open(photo=photo)
    open_chat(page, model)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)  # 공개 설정을 받은 뒤 버튼이 나올 틈
    expect(camera(page)).to_be_visible(visible=shown)


def test_camera_follows_the_model(lab):
    page = lab.open()
    for model, shown in ((SAMSUNG, True), (AIRCON, False), (LG, True)):
        open_chat(page, model)
        expect(camera(page)).to_be_visible(visible=shown)
    file = page.locator("#ask-form input[type=file]")
    assert (file.get_attribute("accept"), file.get_attribute("capture")) == ("image/*", None)


def test_listed_code_beside_photo_then_asks_once(start, lab):
    page = start(answer("listed", "5C"))
    expect(box(page)).to_be_focused()
    expect(box(page)).to_have_attribute("aria-label", f"{READ} 5C")
    expect(box(page).locator("p")).to_have_text([READ, "5C"])
    expect(box(page).get_by_role("button")).to_have_text(["고치기", "5C로 찾기"])
    image, text = box(page).locator("img"), box(page).locator(".photo-read")
    expect(image).to_have_attribute("alt", "고른 사진")
    page.wait_for_function("document.querySelector('#photo-display-box img').naturalWidth === 1024")
    assert image.bounding_box()["x"] + image.bounding_box()["width"] <= text.bounding_box()["x"]  # 왼쪽 사진, 오른쪽 글자
    assert lab.photos[0]["path"] == f"/api/ask/photo?kind=display&model_id={SAMSUNG}"
    assert jpeg_size(lab.photos[0]["body"]) == (1024, 512) and b"Exif" not in lab.photos[0]["body"]
    assert lab.asks == []  # 누르기 전에는 찾지 않는다
    button(page, "5C로 찾기").click()
    expect(page.locator(".turn .bubble")).to_have_text(["표시창에 5C 표시가 떠요"])
    expect(page.locator(".turn .answer")).to_have_text("가짜 답입니다(테스트)")
    assert lab.asks == [{"model_id": SAMSUNG, "question": "표시창에 5C 표시가 떠요"}]
    expect(box(page)).to_have_count(0)
    expect(page.locator("#question")).to_be_focused()
    assert len(lab.photos) == 1


def test_unlisted_says_so(start, lab):
    page = start(answer("unlisted", "XY"))
    expect(box(page).locator(".photo-text")).to_have_css("row-gap", "4px")  # 제목이 있는 상자의 넓은 간격은 읽은 글에 걸리지 않는다
    expect(box(page).locator("p")).to_have_text([READ, "XY", UNLISTED])
    expect(button(page, "XY로 찾기")).to_be_visible()
    assert lab.asks == []


def test_sentence_is_shown_and_quoted(start, lab):
    page = start(answer("sentence", SENTENCE))
    expect(box(page).locator("p")).to_have_text([READ, SENTENCE])
    expect(box(page).get_by_role("button")).to_have_text(["고치기", "이 문장으로 찾기"])
    button(page, "이 문장으로 찾기").click()
    expect(page.locator(".turn .answer")).to_be_visible()
    assert [a["question"] for a in lab.asks] == [f'표시창에 "{SENTENCE}" 표시가 떠요']


def test_read_text_is_not_html(start):
    page = start(answer("sentence", "<img src=x onerror=alert(1)>"))
    expect(box(page).locator(".photo-read")).to_have_text("<img src=x onerror=alert(1)>")
    expect(box(page).locator("img")).to_have_count(1)


@pytest.mark.parametrize("typed,question", [("5E", "표시창에 5E 표시가 떠요"), (" 5 e ", "표시창에 5E 표시가 떠요"),
                                            ("CH237", "표시창에 CH237 표시가 떠요"), ("  가짜   문장 ", '표시창에 "가짜 문장" 표시가 떠요')])
def test_edit_then_ask(start, lab, typed, question):
    page = start(answer("listed", "5C"))
    button(page, "고치기").click()
    field = box(page).get_by_label("표시창에 보이는 글자")
    expect(field).to_be_focused()
    expect(field).to_have_value("5C")
    assert field.get_attribute("maxlength") == "40"
    expect(box(page).locator("img")).to_be_visible()  # 사진을 보며 고친다
    field.fill(typed)
    field.press("Enter")
    expect(page.locator(".turn .answer")).to_be_visible()
    assert [a["question"] for a in lab.asks] == [question]
    expect(box(page)).to_have_count(0)


def test_edit_field_keyboard(start):
    page = start(answer("listed", "5C"))
    button(page, "고치기").click()
    field = box(page).get_by_label("표시창에 보이는 글자")
    for name, value in (("autocorrect", "off"), ("autocapitalize", "off"), ("enterkeyhint", "search")):
        expect(field).to_have_attribute(name, value)


def test_black_button_color_returns_after_tap(start, assert_color_returns):
    page = start(answer("listed", "5C"), has_touch=True, is_mobile=True)
    button(page, "고치기").click()
    box(page).get_by_label("표시창에 보이는 글자").fill("")
    assert_color_returns(page, button(page, "찾기"))


def test_blank_edit_is_not_sent(start, lab):
    page = start(answer("listed", "5C"))
    button(page, "고치기").click()
    field = box(page).get_by_label("표시창에 보이는 글자")
    field.fill("   ")
    button(page, "찾기").click()
    expect(box(page).get_by_role("alert")).to_have_text("글자를 적어 주세요")
    expect(field).to_be_focused()
    assert lab.asks == [] and page.locator(".turn").count() == 0


def test_unreadable_then_type_or_retake(start, lab, make_photo):
    page = start(answer("unreadable"))
    expect(box(page).locator("p")).to_have_text(["글자를 읽지 못했어요"])
    expect(box(page).get_by_role("button")).to_have_text(["다시 찍기", "직접 적기"])
    button(page, "직접 적기").click()
    expect(box(page).get_by_label("표시창에 보이는 글자")).to_have_value("")
    choose(page, make_photo())  # 카메라 버튼으로도 다시 찍을 수 있다
    expect(box(page).locator("p")).to_have_text(["글자를 읽지 못했어요"])
    lab.reply = answer("listed", "5C")
    with page.expect_file_chooser() as chooser:
        button(page, "다시 찍기").click()
    chooser.value.set_files(make_photo())
    send_crop(page)
    expect(button(page, "5C로 찾기")).to_be_visible()
    assert len(lab.photos) == 3


def test_undecodable_file_shows_message(start, lab):
    page = start(answer("listed", "5C"), {"name": "가짜.heic", "mimeType": "image/heic", "buffer": b"not an image"})
    expect(box(page).locator("p")).to_have_text([OPEN_ERROR])
    expect(box(page).get_by_role("button")).to_have_text(["다시 찍기", "직접 적기"])
    expect(box(page).locator("img")).to_have_count(0)
    assert lab.photos == []


def test_service_error_shows_retry(start):
    page = start((503, {"error_code": "SERVICE_UNAVAILABLE", "message": "일시적인 문제(테스트)"}))
    expect(box(page).locator("p")).to_have_text(["일시적인 문제(테스트)"])
    expect(box(page).get_by_role("button")).to_have_text(["다시 시도", "직접 적기"])


def test_loading_is_announced(lab, make_photo):
    lab.go.clear()
    lab.reply = answer("listed", "5C")
    page = lab.open()
    open_chat(page)
    choose(page, make_photo())
    expect(page.locator("#chat-status")).to_have_text(LOADING)
    expect(page.locator("#photo-display-box .loading")).to_have_text(LOADING)
    expect(page.locator("#photo-display-box img")).to_be_visible()  # 읽는 동안에도 자른 사진이 보인다
    page.locator("#question").focus()
    lab.go.set()
    expect(button(page, "5C로 찾기")).to_be_visible()
    expect(page.locator("#question")).to_be_focused()  # 글을 쓰고 있으면 포커스를 뺏지 않고 알림으로만
    expect(page.locator("#chat-status")).to_have_text(f"{READ} 5C")


def test_429_html_body_shows_retry(start, lab):
    """질문 · 되묻기 요청은 HTML로 온 429를 같은 안내로 보인다(사진의 429는 아래 횟수 제한)."""
    page = start(answer("listed", "5C"), ask=lambda body: HTML_429, reask=True)
    button(page, "5C로 찾기").click()
    card = page.locator(".error-card")  # 질문이 429
    expect(card).to_contain_text(BUSY)
    lab.ask_reply, lab.terms_reply = missed, HTML_429
    card.get_by_role("button", name="다시 시도").click()
    expect(page.locator(".turn .answer")).to_have_text("가짜 찾지 못함입니다(테스트)")
    page.wait_for_load_state("networkidle")
    expect(page.locator(".reask")).to_have_count(0)  # 후보 요청이 429: 후보는 덤이라 답만 남는다
    assert len(lab.terms) == 1
    lab.terms_reply = (200, {"terms": ["배수"]})
    page.locator("#question").fill("가짜 질문")
    page.locator("#question").press("Enter")
    pick = page.get_by_role("button", name="배수로 찾기")
    expect(pick).to_be_visible()
    lab.ask_reply = lambda body: HTML_429
    pick.click()
    expect(page.locator(".reask [role=alert]")).to_have_text(BUSY)  # 고른 낱말로 다시 묻기가 429
    expect(pick).to_be_enabled()


@pytest.mark.parametrize("leave", [LG, AIRCON, "new"])
def test_late_result_is_dropped_after_model_change(lab, make_photo, leave):
    lab.go.clear()
    lab.reply = answer("listed", "5C")
    page = lab.open()
    open_chat(page)
    choose(page, make_photo())
    expect(page.locator("#photo-display-box .loading")).to_be_visible()
    if leave == "new":
        page.get_by_role("button", name="새 대화").click()
    else:
        open_chat(page, leave)
    expect(page.locator("#photo-display-box")).to_be_hidden()
    lab.go.set()
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(200)  # 늦은 답이 그려질 틈
    expect(box(page)).to_have_count(0)
    expect(page.locator("#chat-status")).to_have_text("")
    assert lab.asks == []


def test_own_question_closes_the_box(start, lab):
    page = start(answer("listed", "5C"))
    expect(button(page, "5C로 찾기")).to_be_visible()
    page.locator("#question").fill("가짜 질문")
    page.locator("#question").press("Enter")
    expect(page.locator(".turn .answer")).to_be_visible()
    expect(box(page)).to_have_count(0)
    assert [a["question"] for a in lab.asks] == ["가짜 질문"]


def test_camera_is_locked_while_answering(start, lab):
    page = start(answer("listed", "5C"), ask=lambda body: found(body))
    page.evaluate("""() => { const f = window.fetch;   // 답을 붙잡아 둔다
        window.fetch = (u, i) => (u === '/api/ask' ? new Promise((r) => { window.go = () => r(f(u, i)); }) : f(u, i)); }""")
    button(page, "5C로 찾기").click()
    expect(page.locator('.turn[data-state="loading"]')).to_be_visible()
    expect(camera(page)).to_be_disabled()
    page.evaluate("window.go()")
    expect(camera(page)).to_be_enabled()


def test_suggestions_hide_while_box_is_open(start):
    page = start(answer("listed", "5C"))
    expect(button(page, "5C로 찾기")).to_be_visible()
    expect(page.locator("#suggestions")).to_be_hidden()
    page.get_by_role("button", name="새 대화").click()
    expect(page.locator("#suggestions")).to_be_visible()


def test_box_is_not_covered_by_composer_in_long_chat(lab, make_photo):
    lab.ask_reply = lambda body: found(body, answer="가짜로 긴 답입니다(테스트). " * 60)
    lab.reply = answer("listed", "5C")
    page = lab.open()
    open_chat(page)
    for n in range(2):
        page.locator("#question").fill(f"가짜 질문 {n}")
        page.locator("#question").press("Enter")
        expect(page.locator(".turn .answer")).to_have_count(n + 1)
    page.evaluate("scrollTo(0, 0)")
    lab.go.clear()
    choose(page, make_photo())
    expect(page.locator("#photo-display-box img")).to_be_visible()
    gap = """() => document.querySelector('.composer').getBoundingClientRect().top
        - document.querySelector('#photo-display-box .photo-box').getBoundingClientRect().bottom"""
    page.wait_for_timeout(300)
    assert page.evaluate(gap) >= 0  # 읽는 중
    lab.go.set()
    expect(button(page, "5C로 찾기")).to_be_visible()
    page.wait_for_timeout(300)
    assert page.evaluate(gap) >= 0  # 결과
    button(page, "고치기").click()
    page.wait_for_timeout(300)
    assert page.evaluate(gap) >= 0  # 고치기 칸


def test_only_question_text_is_stored(start):
    page = start(answer("listed", "5C"))
    button(page, "5C로 찾기").click()
    expect(page.locator(".turn .answer")).to_be_visible()
    stored = page.evaluate("JSON.stringify([{...localStorage}, {...sessionStorage}])")
    assert "표시창에 5C 표시가 떠요" in stored
    assert "blob:" not in stored and "data:" not in stored and "photo" not in stored
    page.reload()
    page.locator("#landing-recent .conv-card").click()
    expect(page.locator(".turn .bubble")).to_have_text(["표시창에 5C 표시가 떠요"])
    expect(page.locator(".thread img")).to_have_count(0)
    expect(box(page)).to_have_count(0)


# ── 횟수 제한(계획 Task 8 Step 2-1). 시간은 가짜 시계로 넘긴다 ──
def limit_title(minutes):
    return f"늦어도 {minutes}분 뒤에 읽을 수 있어요"


def reason(minutes):
    return f"사진은 늦어도 {minutes}분 뒤에 다시 찍을 수 있어요. 10분에 5번까지 읽을 수 있어요"


def expect_locked(page, minutes):
    expect(camera(page)).to_have_attribute("aria-disabled", "true")
    expect(camera(page)).to_have_text(f"{minutes}분")
    expect(camera(page)).to_have_accessible_name(f"표시창 사진으로 묻기, 늦어도 {minutes}분 뒤에 다시 찍을 수 있어요")


def expect_unlocked(page):
    expect(camera(page)).not_to_have_attribute("aria-disabled", "true")
    expect(camera(page)).to_have_text("")
    expect(camera(page)).to_have_accessible_name("표시창 사진으로 묻기")


def press_locked_camera(page):
    """잠긴 카메라를 눌러도 사진 고르기가 열리지 않는다."""
    opened = []
    page.on("filechooser", lambda chooser: opened.append(chooser))
    camera(page).click(force=True)
    page.wait_for_timeout(200)
    assert opened == []


@pytest.fixture
def limited(lab, make_photo):
    """표시창 사진을 골라 횟수 제한에 걸린다."""
    def go(minutes=7, retry_after="420", **kw):
        lab.reply, lab.headers, lab.ask_reply = HTML_429, {"Retry-After": retry_after} if retry_after else {}, found
        page = lab.open(**kw)
        page.clock.install()
        open_chat(page)
        choose(page, make_photo())
        expect(box(page).locator("p:visible")).to_have_text([limit_title(minutes), LIMIT_RULE])
        expect(box(page).get_by_role("button")).to_have_text(["직접 적기"])
        return page
    return go


def test_limit_box_then_same_photo_again(limited, lab):
    page = limited()
    expect(box(page)).to_be_focused()
    expect(box(page)).to_have_accessible_name(limit_title(7))
    expect(box(page)).to_have_accessible_description(LIMIT_RULE)
    expect(box(page).locator("img")).to_be_visible()
    expect_locked(page, 7)
    page.clock.fast_forward(60_000)
    expect(box(page)).to_have_accessible_name(limit_title(6))
    expect(box(page).locator("p").first).to_have_text(limit_title(6))
    expect_locked(page, 6)
    expect(page.locator("#chat-status")).to_have_text("")  # 1분마다 바뀌는 숫자는 알리지 않는다
    button(page, "직접 적기").focus()
    page.clock.fast_forward(6 * 60_000)
    expect(box(page).locator("p:visible")).to_have_text([CAN_READ])
    expect(box(page).get_by_role("button")).to_have_text(["직접 적기", "다시 시도"])
    expect(button(page, "직접 적기")).to_have_css("background-color", WHITE)
    expect(button(page, "다시 시도")).to_have_css("background-color", BLACK)
    expect(box(page)).to_have_accessible_name(CAN_READ)
    expect(box(page)).to_have_accessible_description("")
    expect(button(page, "직접 적기")).to_be_focused()  # 풀려도 포커스를 뺏지 않는다
    expect(page.locator("#chat-status")).to_have_text(CAN_READ)
    expect_unlocked(page)
    lab.reply = answer("listed", "5C")
    button(page, "다시 시도").click()
    expect(button(page, "5C로 찾기")).to_be_visible()
    assert len(lab.photos) == 2 and lab.photos[0]["body"] == lab.photos[1]["body"]


@pytest.mark.parametrize("retry_after,minutes", [(None, 10), ("0", 10), ("99999", 10), ("<b>7</b>", 10), ("61", 2), ("50", 1)])
def test_limit_minutes(limited, retry_after, minutes):
    expect(camera(limited(minutes, retry_after))).to_have_text(f"{minutes}분")


def test_limited_again_counts_anew(limited, lab):
    page = limited()
    page.clock.fast_forward(7 * 60_000)
    lab.headers = {"Retry-After": "180"}
    button(page, "다시 시도").click()
    expect(box(page).locator("p:visible")).to_have_text([limit_title(3), LIMIT_RULE])
    expect_locked(page, 3)
    page.clock.fast_forward(3 * 60_000)
    expect(box(page).locator("p:visible")).to_have_text([CAN_READ])
    expect_unlocked(page)


def test_locked_camera_says_why_and_typing_still_works(limited, lab):
    page = limited()
    expect(page.get_by_text(reason(7))).to_be_hidden()
    press_locked_camera(page)
    note = page.locator("#photo-limit-note")
    expect(note).to_have_text(reason(7))
    expect(note).to_be_visible()
    expect(page.locator("#chat-status")).to_have_text(reason(7))
    assert note.bounding_box()["y"] < page.locator(".composer-box").bounding_box()["y"]
    page.clock.fast_forward(60_000)
    expect(note).to_have_text(reason(6))
    button(page, "직접 적기").click()
    box(page).get_by_label("표시창에 보이는 글자").fill("5C")
    button(page, "찾기").click()
    expect(page.locator(".turn .answer")).to_be_visible()  # 글 질문은 막지 않는다
    assert [a["question"] for a in lab.asks] == ["표시창에 5C 표시가 떠요"]
    expect(box(page)).to_have_count(0)
    expect(note).to_be_hidden()
    expect_locked(page, 6)  # 상자가 사라져도 잠금은 남는다
    press_locked_camera(page)
    expect(note).to_be_visible()
    page.clock.fast_forward(6 * 60_000)
    expect(note).to_be_hidden()
    expect_unlocked(page)
    assert len(lab.photos) == 1


def test_lock_follows_to_other_model_and_label_screen(limited, lab):
    page = limited()
    open_chat(page, LG)
    expect(box(page)).to_have_count(0)
    expect_locked(page, 7)
    page.evaluate("location.hash = '#category'")
    label = page.locator("#photo-label-open")
    expect(label).to_have_attribute("aria-disabled", "true")
    expect(label).to_contain_text("늦어도 7분 뒤에 다시 찍을 수 있어요")
    page.clock.fast_forward(7 * 60_000)
    expect(label).not_to_have_attribute("aria-disabled", "true")
    open_chat(page, SAMSUNG)
    expect_unlocked(page)
    assert len(lab.photos) == 1


def test_limit_time_is_not_stored(limited):
    page = limited()
    assert page.evaluate("[localStorage.length, sessionStorage.length]") == [0, 0]


def test_clock_set_back_does_not_lock_longer(limited):  # 기기 시계를 뒤로 돌려도 "늦어도 70분"이 되지 않는다
    page = limited()
    page.evaluate("() => { const now = Date.now; Date.now = () => now() - 3600_000; }")
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    expect_locked(page, 10)


def test_limit_fits_narrow_screen(limited):
    page = limited(10, None)
    page.set_viewport_size({"width": 320, "height": 700})
    press_locked_camera(page)
    assert page.evaluate("document.documentElement.scrollWidth") <= 320
    text = page.locator("#question").bounding_box()
    wait, send = camera(page).bounding_box(), page.locator("#send").bounding_box()
    assert wait["x"] + wait["width"] <= text["x"] and text["x"] + text["width"] <= send["x"]
    assert wait["height"] >= 44
    # 숫자만큼 좁아진 칸에서도 안내 글이 한 줄이다
    assert page.locator("#question").evaluate("(t) => t.scrollHeight <= t.clientHeight")


def test_late_timer_does_not_keep_the_lock(limited):  # 화면이 꺼져 타이머가 늦어도 시각이 지났으면 누르는 순간 풀린다
    page = limited()
    page.evaluate("() => { const now = Date.now; Date.now = () => now() + 7 * 60_000; }")
    expect_locked(page, 7)
    with page.expect_file_chooser():
        camera(page).click(force=True)
    expect_unlocked(page)
