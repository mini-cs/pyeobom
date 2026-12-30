"""v1.5 화면 상태 전부(계획 3 채택 조건 4)에 axe-core를 돌려 위반·확인 필요 수를 잰다(AI 비용 없음).

`/api/ask`와 `/api/ask/terms`(되묻기 후보), `/api/ask/photo`(사진 읽기)는 언제나 Playwright로 가로채 고정 응답(measure/fixtures/)을 돌려주므로 AI를 부르지 않는다.
주소를 주지 않으면 public/을 로컬 정적 서버로 띄우고 `/api/models`도 data/models.json 공개 필드로 가로챈다.
주소(미리보기)를 주면 `/api/models`는 그 주소의 실제 API를 쓴다(AI·DB 호출 없음).
사용법: .venv/Scripts/python -m measure.a11y [주소]   (먼저 measure/에서 npm install)
결과: measure/out/axe-<local|호스트>-<상태>.json(전체), axe-summary-<local|호스트>.json(요약)
"""
import contextlib
import io
import json
import os
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from measure.load_common import bypass_headers

HERE = Path(__file__).resolve().parent
PUBLIC = HERE.parent / "public"
AXE = HERE / "node_modules" / "axe-core" / "axe.min.js"
OUT = HERE / "out"
IMPACTS = ("critical", "serious", "moderate", "minor")
ERROR_BODY = {"error_code": "AI_TIMEOUT", "message": "답변이 늦어지고 있어요. 잠시 후 다시 시도해 주세요"}
QUESTION = "측정용 질문입니다"

# 계획 3 채택 조건 4의 상태 목록 그대로. 값은 랜딩에서 시작해 차례로 할 일
STATES = {
    "landing-empty": [],
    "landing-recent": ["chat", "ask:found", "home"],
    "category": ["category"],
    "model-washer": ["model:세탁기"],
    "model-aircon": ["model:에어컨"],
    "chat-empty": ["chat"],
    "chat-loading": ["chat", "ask:hold"],
    "chat-answer": ["chat", "ask:found"],
    "chat-followup": ["chat", "ask:found", "ask:found"],   # 이어지는 답과 접힌 이전 답
    "chat-not-found": ["chat", "ask:not_found"],
    "chat-other-brand": ["chat", "ask:other_brand"],
    "chat-error": ["chat", "ask:error"],
    "chat-save-failed": ["nosave", "chat", "ask:found"],
    "drawer": ["chat", "ask:found", "drawer"],
    "delete-all-confirm": ["chat", "ask:found", "drawer", "delete-all"],
    # 2026-11-11 근거 접기 확인용(조건 4의 15개 뒤에 덧붙임): 근거 펼침, 공식 링크 표시
    "chat-evidence-open": ["chat", "ask:found", "evidence"],
    "chat-doc-links": ["chat", "ask:found", "evidence", "links"],
    # 2026-11-25 2차 Task 6: 건조기 빈 목록·로그인 시트·요청 화면. 가짜 Supabase(SUPABASE)로만 돌아 로컬에서만 잰다
    "model-dryer": ["model:건조기"],
    "login-sheet": ["model:건조기", "nomodel"],
    "login-code": ["model:건조기", "nomodel", "email"],
    "request-form": ["model:건조기", "nomodel", "email", "code"],
    "request-done": ["model:건조기", "nomodel", "email", "code", "request"],
    # 2026-11-25 Task 6 덧붙임: 로그인한 상태의 서랍(맨 아래 계정 줄)
    "drawer-account": ["model:건조기", "nomodel", "email", "code", "account-drawer"],
    # 2026-11-25 Task 6 덧붙임 2: 계정 바꾸기 확인 창
    "switch-confirm": ["model:건조기", "nomodel", "email", "code", "switch"],
    # 2026-11-25 개인정보 처리방침 페이지(정적 파일, Supabase 없음)
    "privacy": ["privacy"],
    # 2026-11-27 2차 Task 11 ① 내 요청: 로그인 뒤 첫 화면 요약 줄, #requests 목록(가짜 Supabase의 가짜 요청 MY_REQUESTS)
    "landing-my-requests": ["model:건조기", "nomodel", "email", "code", "home-requests"],
    "requests-list": ["model:건조기", "nomodel", "email", "code", "home-requests", "requests"],
    # 2026-12-27 되묻기(v4.1): 못 찾은 답 아래 상자 — 찾는 동안, 묻기, 낱말을 고른 뒤, "아니에요" 뒤
    "chat-reask-loading": ["chat", "ask:not_found", "reask-loading"],
    "chat-reask": ["chat", "ask:not_found", "reask"],
    "chat-reask-picked": ["chat", "ask:not_found", "reask", "reask-pick"],
    "chat-reask-dismissed": ["chat", "ask:not_found", "reask", "reask-no"],
    # 2026-12-29 사진으로 묻기(v4.2): 라벨 카드와 결과, 표시창 카메라 버튼과 결과
    "photo-label-card": ["category", "photo-label"],
    "photo-label-loading": ["category", "photo-label:hold"],
    "photo-label-matched": ["category", "photo-label:read"],
    "photo-label-unsupported": ["category", "photo-label:read"],
    "photo-label-choose": ["category", "photo-label:read"],
    "photo-label-unreadable": ["category", "photo-label:read"],
    "photo-label-broken": ["category", "photo-label:broken"],
    "photo-label-busy": ["category", "photo-label:read"],
    "photo-display-camera": ["chat", "photo-display"],
    "photo-display-loading": ["chat", "photo-display:hold"],
    "photo-display-listed": ["chat", "photo-display:read"],
    "photo-display-unlisted": ["chat", "photo-display:read"],
    "photo-display-sentence": ["chat", "photo-display:read"],
    "photo-display-unreadable": ["chat", "photo-display:read"],
    "photo-display-edit": ["chat", "photo-display:read", "photo-edit"],
    # 2026-12-29 라벨 찍는 안내와 횟수 제한 화면(계획 Task 8 Step 2-1, 사용자 결정 (318))
    "photo-label-guide": ["category", "photo-label", "photo-guide"],
    "photo-label-locked": ["category", "photo-label:read", "photo-pick"],
    "photo-label-unlocked": ["category", "photo-clock", "photo-label:read", "photo-unlock"],
    "photo-display-busy": ["chat", "photo-display:read"],
    "photo-display-locked": ["chat", "photo-display:read", "photo-ask"],
    "photo-display-locked-why": ["chat", "photo-display:read", "photo-ask", "photo-why"],
    "photo-display-unlocked": ["chat", "photo-clock", "photo-display:read", "photo-unlock"],
    "photo-display-crop": ["chat", "photo-display:crop"],
    "photo-display-framed": ["chat", "photo-display:framed"],
}
PHOTO_LIMITED = {"photo-label-busy", "photo-label-locked", "photo-label-unlocked",
                 "photo-display-busy", "photo-display-locked", "photo-display-locked-why", "photo-display-unlocked"}
# 사진 주소의 가짜 답(모델명과 글자는 지어낸 것). 없는 상태는 못 읽음
PHOTO_REPLIES = {
    "photo-label-matched": {"status": "matched", "model_id": "washer-lg-fx25", "text": "AB12TEST"},
    "photo-label-unsupported": {"status": "unsupported", "model_id": None, "text": "RH16TEST"},
    "photo-label-choose": {"status": "choose", "model_id": None, "text": None},
    "photo-display-listed": {"status": "listed", "text": "5C"},
    "photo-display-unlisted": {"status": "unlisted", "text": "XY"},
    "photo-display-sentence": {"status": "sentence", "text": "가짜 문장을 확인하세요"},
    "photo-display-edit": {"status": "listed", "text": "5C"},
}
REASK_STATES = {"chat-reask-loading", "chat-reask", "chat-reask-picked", "chat-reask-dismissed"}
LOCAL_ONLY = {"model-dryer", "login-sheet", "login-code", "request-form", "request-done", "drawer-account", "switch-confirm",
              "landing-my-requests", "requests-list"}
SUPABASE = "https://supabase.test"   # 가짜 주소. 실제 Supabase·메일은 부르지 않는다
FAKE_SESSION = {  # 모양만 맞춘 가짜 세션(토큰은 서명 없는 가짜)
    "access_token": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIwMDAwMDAwMC0wMDAwLTQwMDAtODAwMC0wMDAwMDAwMDAwMDEiLCJleHAiOjQxMDI0NDQ4MDB9.fake",
    "token_type": "bearer", "expires_in": 3600, "expires_at": 4102444800, "refresh_token": "fake-refresh-token",
    "user": {"id": "00000000-0000-4000-8000-000000000001", "aud": "authenticated", "role": "authenticated",
             "email": "tester@example.com", "app_metadata": {}, "user_metadata": {}, "created_at": "2026-11-25T00:00:00Z"},
}
MY_REQUESTS = [  # 가짜 요청(상태 4가지). 읽기(GET /rest/v1/model_requests) 응답으로만 쓴다
    {"id": 11, "category": "washer", "brand": "LG", "model_text": "FX21WNC", "status": "추가됨",
     "model_id": "washer-lg-fx21wnc", "reason": None, "updated_at": "2026-11-27T03:00:00Z"},
    {"id": 12, "category": "dryer", "brand": "가짜브랜드", "model_text": "DV90-FAKE1", "status": "확인 중",
     "model_id": None, "reason": None, "updated_at": "2026-11-27T01:00:00Z"},
    {"id": 13, "category": "aircon", "brand": "가짜브랜드", "model_text": "AB-1234", "status": "추가 어려움",
     "model_id": None, "reason": "글자가 없는 설명서라 추가하기 어려워요(측정용)", "updated_at": "2026-11-26T03:00:00Z"},
    {"id": 14, "category": "washer", "brand": "가짜브랜드", "model_text": "CD-5678", "status": "대기",
     "model_id": None, "reason": None, "updated_at": "2026-11-25T03:00:00Z"},
]
NO_SAVE = "Storage.prototype.setItem = function () { throw new DOMException('측정용 공간 부족', 'QuotaExceededError'); };"
FIXTURES = {"found": "ask_found.json", "not_found": "ask_not_found.json", "other_brand": "ask_other_brand.json",
            "picked": "ask_picked.json"}


def summarize_violations(results: dict) -> dict:
    violations = results["violations"]
    by_impact = {impact: 0 for impact in IMPACTS}
    for v in violations:
        by_impact[v["impact"]] += 1
    return {"total": len(violations), "by_impact": by_impact, "rules": [v["id"] for v in violations]}


def summarize(results: dict) -> dict:
    incomplete = results["incomplete"]
    return {**summarize_violations(results), "incomplete": len(incomplete), "incomplete_rules": [i["id"] for i in incomplete]}


def fake_reply(kind: str, question: str) -> tuple[int, dict]:
    """가짜 /api/ask 응답. 가린 질문은 보낸 질문 그대로(측정 질문에는 개인정보가 없다)."""
    if kind == "error":
        return 504, ERROR_BODY
    body = json.loads((HERE / "fixtures" / FIXTURES[kind]).read_text(encoding="utf-8"))
    return 200, {**body, "question_masked": question}


class _Handler(SimpleHTTPRequestHandler):
    # 윈도 레지스트리의 MIME 값에 휘둘리지 않게 고정(JS 모듈은 JavaScript 형식이어야 불러와짐)
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".svg": "image/svg+xml", ".woff2": "font/woff2"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def log_message(self, *args):
        pass


@contextlib.contextmanager
def serve_public():
    """public/을 127.0.0.1의 빈 포트로 띄운다. /api/*는 없다(가로채서 씀)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


def _ask_handler(replies, held):
    def on_ask(route):  # 실제 /api/ask에는 가지 않는다. replies의 다음 종류로 답하고, hold면 붙잡아 둔다
        kind = replies.pop(0)
        if kind == "hold":
            held.append(route)
            return
        question = json.loads(route.request.post_data or "{}").get("question", "")
        status, body = fake_reply(kind, question)
        route.fulfill(status=status, content_type="application/json", body=json.dumps(body, ensure_ascii=False))
    return on_ask


def route_reask(context, state: str, held: list) -> None:
    """후보 요청은 모든 상태에서 가로챈다(주소를 준 실행도 실제 AI로 가지 않게). 새 상태만 켜진 설정과 고정 후보를 받는다."""
    if state == "chat-reask-loading":
        context.route("**/api/ask/terms", lambda route: held.append(route))   # 붙잡아 둔다(내장 함수는 처리기로 못 씀)
    else:
        name = "ask_terms.json" if state in REASK_STATES else "ask_terms_none.json"
        body = json.loads((HERE / "fixtures" / name).read_text(encoding="utf-8"))
        context.route("**/api/ask/terms", lambda route: route.fulfill(json=body))
    if state in REASK_STATES:
        context.route("**/api/public-config", lambda route: route.fulfill(
            json={"supabase_url": SUPABASE, "supabase_anon_key": "fake", "reask": True}))


def route_photo(context, state: str, held: list) -> None:
    """사진 읽기도 모든 상태에서 가로챈다. 사진 상태만 켜진 설정을 받는다."""
    if state in ("photo-label-loading", "photo-display-loading"):
        context.route("**/api/ask/photo?*", lambda route: held.append(route))
    elif state in PHOTO_LIMITED:  # 방화벽의 횟수 제한은 JSON이 아니다
        context.route("**/api/ask/photo?*", lambda route: route.fulfill(
            status=429, headers={"Retry-After": "420"}, content_type="text/html", body="<html></html>"))
    else:
        reply = PHOTO_REPLIES.get(state, {"status": "unreadable", "text": None})
        context.route("**/api/ask/photo?*", lambda route: route.fulfill(json=reply))
    if state.startswith("photo-"):
        context.route("**/api/public-config", lambda route: route.fulfill(
            json={"supabase_url": SUPABASE, "supabase_anon_key": "fake", "photo": ["label", "display"]}))


def _photo() -> dict:
    """코드로 만든 사진(회색 판에 검은 표시창)."""
    from PIL import Image, ImageDraw
    image, data = Image.new("RGB", (1600, 1200), "silver"), io.BytesIO()
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((280, 280, 1320, 920), 60, fill="#14181c")
    draw.text((800, 600), "5C", fill="#dfe8ff", font_size=420, anchor="mm")
    image.save(data, "JPEG")
    return {"name": "photo.jpg", "mimeType": "image/jpeg", "buffer": data.getvalue()}


def _settle(page):
    # 글꼴을 받고, 끝나는 움직임(서랍 슬라이드 등)이 끝난 뒤 잰다. 무한 반복(진행 막대)은 기다리지 않는다
    page.evaluate("async () => { await document.fonts.ready; }")
    page.wait_for_function("""() => document.getAnimations().every((a) =>
        a.playState !== 'running' || a.effect.getTiming().iterations === Infinity)""")


def _prepare(page, base, steps, replies):
    asked = 0
    for step in steps:
        action, _, arg = step.partition(":")
        if action == "home":
            page.goto(base)
            page.locator("#landing-recent .conv-card").first.wait_for()
        elif action in ("category", "model", "chat"):
            page.get_by_role("link", name="시작하기").click()
            page.locator("#tiles").wait_for()
            if action != "category":
                page.get_by_role("button", name=arg or "세탁기").click()
                page.locator("#model-cards li").first.wait_for()   # 모델 카드 또는 "아직 등록된 … 없어요"
            if action == "chat":
                page.locator(".model-card").first.click()
                page.locator(".suggestion").first.wait_for()
        elif action == "ask":
            replies.append(arg)
            asked += 1
            page.fill("#question", QUESTION)
            page.click("#send")
            if arg == "hold":
                page.locator('.turn[data-state="loading"]').wait_for()
            else:
                page.wait_for_function("""(n) => document.querySelectorAll('.turn').length === n
                    && !document.querySelector('.turn[data-state="loading"]')""", arg=asked)
        elif action == "drawer":
            page.get_by_role("button", name="지난 대화").click()
            page.locator("#drawer .conv-card").first.wait_for()
        elif action == "evidence":
            page.locator(".turn .fold").last.click()
            page.locator(".turn .evidence").first.wait_for()
        elif action == "links":
            page.locator(".turn .offer").last.click()
            page.locator(".turn .doc-links a").first.wait_for()
        elif action == "reask-loading":
            page.locator(".reask .progress").wait_for()
        elif action == "reask":
            page.locator(".reask-pick").first.wait_for()
        elif action == "reask-pick":
            replies.append("picked")
            page.locator(".reask-pick").first.click()
            page.locator(".turn .rewritten").wait_for()
        elif action == "reask-no":
            page.get_by_role("button", name="아니에요").click()
            page.locator(".reask button").first.wait_for(state="detached")
        elif action in ("photo-label", "photo-display"):
            page.locator(f"#{action}-open").wait_for()
            if arg:
                page.set_input_files(f"#{action}-file", {**_photo(), "buffer": b"broken"} if arg == "broken" else _photo())
                if action == "photo-display" and arg != "crop":
                    page.locator(".crop-stage").click()
                    if arg != "framed":
                        page.get_by_role("button", name="네모 안만 보내기").click()
                page.locator(f"#{action}-box " + ({"hold": ".loading", "crop": ".crop-stage", "framed": ".crop"}.get(arg, ".photo-actions"))).wait_for()
            if arg == "hold" and action == "photo-display":
                page.locator("#photo-display-box img").wait_for()
        elif action == "photo-edit":
            page.get_by_role("button", name="고치기").click()
            page.locator("#photo-display-text").wait_for()
        elif action == "photo-guide":
            page.locator("#photo-label-open").click()
            page.locator("#photo-label-box .photo-example").wait_for()
        elif action == "photo-pick":
            page.get_by_role("button", name="직접 고르기").click()
            page.locator('#photo-label-open[aria-disabled="true"]').wait_for()
        elif action == "photo-ask":   # 직접 적어 물은 뒤: 상자는 없고 카메라만 잠겨 있다
            replies.append("found")
            page.get_by_role("button", name="직접 적기").click()
            page.fill("#photo-display-text", "5C")
            page.get_by_role("button", name="찾기", exact=True).click()
            page.locator(".turn .answer").wait_for()
        elif action == "photo-why":
            page.locator("#photo-display-open").click(force=True)   # 잠긴 버튼
            page.locator("#photo-limit-note").wait_for()
        elif action == "photo-clock":
            page.clock.install()
        elif action == "photo-unlock":
            page.clock.fast_forward(7 * 60_000)
            page.get_by_role("button", name="다시 시도").wait_for()
        elif action == "nomodel":
            page.get_by_role("button", name="내 모델이 없어요").click()
            page.locator("#login-email").wait_for()
        elif action == "email":
            page.fill("#login-email", "tester@example.com")
            page.get_by_role("button", name="코드 보내기").click()
            page.locator("#login-code").wait_for()
        elif action == "code":
            page.fill("#login-code", "123456")
            page.get_by_role("button", name="확인").click()
            page.locator("#request-brand").wait_for()
        elif action == "request":
            page.fill("#request-brand", "가짜브랜드")
            page.fill("#request-model", "DV90-FAKE1")
            page.get_by_role("button", name="요청하기").click()
            page.locator("#request-done").wait_for()
        elif action == "switch":
            page.get_by_role("button", name="계정 바꾸기").click()
            page.locator("#switch-confirm").wait_for()
        elif action == "account-drawer":
            page.get_by_role("button", name="지난 대화").click()
            page.locator("#drawer-email").wait_for()
        elif action == "home-requests":   # 로그인 기록이 남은 채 첫 화면(새로 불러오기)
            page.goto(base)
            page.locator("#landing-requests").wait_for()
        elif action == "requests":
            page.locator("#landing-requests").click()
            page.locator('[data-screen="requests"] .conv-list li').first.wait_for()
        elif action == "privacy":
            page.goto(base.rstrip("/") + "/privacy.html")
            page.get_by_role("heading", level=1).wait_for()
        elif action == "delete-all":
            page.get_by_role("button", name="전체 삭제").click()
            page.locator("#delete-confirm").wait_for()
    if "nosave" in steps:
        page.locator("#save-note").wait_for()


def _fake_supabase(route):
    req = route.request
    cors = {"access-control-allow-origin": "*", "access-control-allow-methods": "GET,POST,OPTIONS",
            "access-control-allow-headers": req.headers.get("access-control-request-headers", "*")}
    if req.method == "OPTIONS":
        return route.fulfill(status=204, headers=cors)
    path = req.url.split("supabase.test", 1)[1]
    rest_body = MY_REQUESTS if req.method == "GET" else []   # 읽기는 가짜 요청, 넣기는 빈 응답
    body = FAKE_SESSION if path.startswith("/auth/v1/verify") else (rest_body if path.startswith("/rest/") else {})
    status = 201 if path.startswith("/rest/") and req.method == "POST" else 200
    route.fulfill(status=status, headers=cors, json=body)


def context_headers(url: str | None, secret: str | None) -> dict:
    # 미리보기는 배포 보호가 있어 우회 값을 헤더로만 보낸다(Locust·Promptfoo와 같음). 로컬에는 보내지 않는다
    return bypass_headers(secret) if url else {}


def run(url: str | None = None) -> dict:
    from playwright.sync_api import sync_playwright  # 측정할 때만 필요(단위 테스트는 요약 함수만 씀)

    OUT.mkdir(exist_ok=True)
    tag = "local" if url is None else urlparse(url).hostname
    summaries = {}
    with contextlib.ExitStack() as stack:
        base = url.rstrip("/") if url else stack.enter_context(serve_public())
        models = None
        if url is None:
            from app.catalog.routes import list_models  # 실제 /api/models와 같은 공개 필드
            models = list_models()
        p = stack.enter_context(sync_playwright())
        browser = p.chromium.launch(channel="chrome")  # 설치된 크롬 사용(브라우저 내려받기 없음)
        if url:
            from ingest.__main__ import load_env  # 우회 값은 .env에서 읽고 출력하지 않는다
            load_env()
        headers = context_headers(url, os.environ.get("VERCEL_AUTOMATION_BYPASS_SECRET"))
        for state, steps in STATES.items():
            if url and state in LOCAL_ONLY:
                continue
            context = browser.new_context(viewport={"width": 360, "height": 740}, extra_http_headers=headers)
            if state in LOCAL_ONLY:
                context.route("**/api/public-config", lambda route: route.fulfill(
                    json={"supabase_url": SUPABASE, "supabase_anon_key": "sb_publishable_fake-public-key"}))
                context.route(f"{SUPABASE}/**", _fake_supabase)
            replies, held = [], []
            context.route("**/api/ask", _ask_handler(replies, held))
            route_reask(context, state, held)
            route_photo(context, state, held)
            if models is not None:
                context.route("**/api/models", lambda route: route.fulfill(json=models))
            if "nosave" in steps:
                context.add_init_script(NO_SAVE)
            page = context.new_page()
            page.goto(base)
            _prepare(page, base, steps, replies)
            _settle(page)
            page.add_script_tag(path=str(AXE))
            results = page.evaluate("axe.run()")
            (OUT / f"axe-{tag}-{state}.json").write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
            summaries[state] = summarize(results)
            for route in held:
                route.fulfill(status=504, json=ERROR_BODY)
            context.close()
        browser.close()
    summary = {"axe": results["testEngine"]["version"], "url": url or "local(public/)", "states": summaries}
    (OUT / f"axe-summary-{tag}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=1))
