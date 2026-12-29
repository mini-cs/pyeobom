"""화면 테스트 공용 fixture: 로컬 정적 서버(public/)와 Playwright 브라우저(계획 2차 Task 6에서 test_ui_flow.py에서 옮김)."""
import io
import json
import re
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image
from playwright.sync_api import sync_playwright

from app.catalog.routes import list_models

PUBLIC = Path(__file__).resolve().parents[2] / "public"


class _Handler(SimpleHTTPRequestHandler):
    # 윈도 레지스트리의 MIME 값에 휘둘리지 않게 고정(JS 모듈은 JavaScript 형식이어야 불러와짐)
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".svg": "image/svg+xml", ".woff2": "font/woff2"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def base_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="module")
def playwright():
    with sync_playwright() as p:   # 한 스레드에 하나만 열 수 있어 브라우저들이 함께 쓴다
        yield p


@pytest.fixture(scope="module")
def browser(playwright):
    b = playwright.chromium.launch()
    yield b
    b.close()


# ── 사진으로 묻기(v4.2): 새 사진 화면만 chromium과 webkit 둘 다로 본다(설계 5-7) ──
@pytest.fixture(scope="module", params=["chromium", "webkit"])
def each_browser(request, playwright):
    b = getattr(playwright, request.param).launch()
    yield b
    b.close()


def photo_file(width=2000, height=1500, name="가짜.jpg", exif=False):
    """코드로 만든 시험 사진. exif면 위치(0, 0)와 옆으로 누운 방향(6)을 넣는다."""
    data, image = io.BytesIO(), Image.new("RGB", (width, height), "silver")
    info = Image.Exif()
    info[0x0112] = 6
    info.get_ifd(0x8825).update({1: "N", 2: (0.0, 0.0, 0.0), 3: "E", 4: (0.0, 0.0, 0.0)})
    image.save(data, "JPEG", **({"exif": info} if exif else {}))
    return {"name": name, "mimeType": "image/jpeg", "buffer": data.getvalue()}


class PhotoLab:
    """가짜 서버 한 벌. 보낸 사진의 바이트를 그대로 보려고 /api/ask/photo는 가로채지 않고 진짜 서버로 받는다."""
    def __init__(self, browser):
        self.browser, self.contexts = browser, []
        self.photos, self.asks, self.terms = [], [], []  # 화면이 보낸 것
        self.reply = (200, {"kind": "label", "status": "unreadable", "model_id": None, "text": None})  # 글이면 HTML로 답한다
        self.ask_reply = lambda body: (504, {"error_code": "AI_TIMEOUT", "message": "가짜 오류입니다(테스트)"})
        self.terms_reply = (200, {"terms": []})
        self.headers = {}  # 사진 답에 더할 머리글(Retry-After 등)
        self.go = threading.Event()  # 지우면 사진 답을 붙잡아 둔다
        self.go.set()
        lab = self

        class Handler(_Handler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                lab.photos.append({"path": self.path, "type": self.headers["Content-Type"], "body": body})
                (status, answer), headers = lab.reply, dict(lab.headers)
                lab.go.wait(20)
                html = isinstance(answer, str)
                data = (answer if html else json.dumps(answer, ensure_ascii=False)).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "text/html" if html else "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    for name, value in headers.items():
                        self.send_header(name, value)
                    self.end_headers()
                    self.wfile.write(data)
                except ConnectionError:  # 화면이 요청을 그만둔 경우
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def open(self, photo=("label", "display"), reask=False, **device):
        context = self.browser.new_context(viewport={"width": 390, "height": 844},
                                           base_url=f"http://127.0.0.1:{self.server.server_port}", **device)
        context.set_default_timeout(8000)
        self.contexts.append(context)
        config = {"supabase_url": "https://supabase.test", "supabase_anon_key": "fake"}
        config |= ({"photo": list(photo)} if photo else {}) | ({"reask": True} if reask else {})
        context.route(re.compile(r"^(?!(http://127\.0\.0\.1|blob:))"), lambda route: route.abort())  # 외부로 나가는 요청 없음
        context.route("**/api/models", lambda route: route.fulfill(json=list_models()))
        context.route("**/api/public-config", lambda route: route.fulfill(json=config))
        context.route("**/api/ask", lambda route: self._fulfill(route, self.asks, self.ask_reply))
        context.route("**/api/ask/terms", lambda route: self._fulfill(route, self.terms, lambda body: self.terms_reply))
        page = context.new_page()
        page.goto("/")
        return page

    @staticmethod
    def _fulfill(route, seen, reply):
        body = json.loads(route.request.post_data)
        seen.append(body)
        status, answer = reply(body)
        if isinstance(answer, str):
            route.fulfill(status=status, content_type="text/html", body=answer)
        else:
            route.fulfill(status=status, json=answer)

    def close(self):
        self.go.set()
        for context in self.contexts:
            context.close()
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def lab(each_browser):
    made = PhotoLab(each_browser)
    yield made
    made.close()


@pytest.fixture
def make_photo():
    return photo_file


@pytest.fixture
def assert_color_returns():
    """손가락으로 누른 뒤 바탕색이 누르기 전으로 돌아오는지. 화면은 lab.open(has_touch=True, is_mobile=True)로 연다."""
    def check(page, button):
        assert page.evaluate("matchMedia('(hover: none)').matches")
        color = "(b) => getComputedStyle(b).backgroundColor"
        before = button.evaluate(color)
        button.tap()
        page.wait_for_timeout(400)  # 색이 바뀌는 시간(150ms)보다 길게
        assert button.evaluate(color) == before
    return check
