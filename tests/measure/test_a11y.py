import urllib.request

from measure.a11y import STATES, fake_reply, serve_public, summarize, summarize_violations


def test_summarize_violations_counts_by_impact():
    results = {"violations": [
        {"id": "color-contrast", "impact": "serious", "nodes": [{}]},
        {"id": "region", "impact": "minor", "nodes": [{}]},
    ]}
    summary = summarize_violations(results)
    assert summary["total"] == 2
    assert summary["by_impact"] == {"critical": 0, "serious": 1, "moderate": 0, "minor": 1}
    assert summary["rules"] == ["color-contrast", "region"]


def test_summarize_violations_empty():
    summary = summarize_violations({"violations": []})
    assert summary["total"] == 0
    assert summary["rules"] == []


def test_states_are_plan_condition_4_list():
    # 계획 3 채택 조건 4의 상태 목록 그대로(순서 포함): 랜딩 2, 카테고리, 모델 2, 채팅 8, 서랍, 전체 삭제 확인.
    # 그 뒤에 2026-11-11 근거 접기 확인용 2개(근거 펼침, 공식 링크 표시)를 덧붙인다(조건 4의 15개는 그대로)
    # 2026-11-25 개인정보 처리방침 페이지 1개를 맨 뒤에 덧붙인다
    # 2026-11-25 2차 Task 6: 새 화면 5개(로컬 전용, 가짜 Supabase)를 맨 뒤에 덧붙인다. 같은 날 덧붙임: 로그인한 서랍 1개, 계정 바꾸기 확인 창 1개
    # 2026-11-27 2차 Task 11 ① 내 요청: 첫 화면 요약 줄 1개, #requests 목록 1개(로컬 전용)를 맨 뒤에 덧붙인다
    # 2026-12-27 되묻기(v4.1 Task 3): 못 찾은 답 아래에 새 상자가 생겨 찾는 동안·묻기·고른 뒤·아니에요 뒤 4개를 맨 뒤에 덧붙인다
    # 2026-12-29 사진으로 묻기(v4.2 Task 5): 라벨 8개, 표시창 7개를 맨 뒤에 덧붙인다
    # 2026-12-29 라벨 찍는 안내와 횟수 제한 화면: 라벨 3개, 표시창 4개를 맨 뒤에 덧붙인다
    # 2026-12-30 네모를 맞추는 상자: 표시창 1개를 맨 뒤에 덧붙인다
    assert list(STATES) == [
        "landing-empty", "landing-recent", "category", "model-washer", "model-aircon",
        "chat-empty", "chat-loading", "chat-answer", "chat-followup", "chat-not-found", "chat-other-brand",
        "chat-error", "chat-save-failed", "drawer", "delete-all-confirm",
        "chat-evidence-open", "chat-doc-links",
        "model-dryer", "login-sheet", "login-code", "request-form", "request-done",
        "drawer-account", "switch-confirm",
        "privacy",
        "landing-my-requests", "requests-list",
        "chat-reask-loading", "chat-reask", "chat-reask-picked", "chat-reask-dismissed",
        "photo-label-card", "photo-label-loading", "photo-label-matched", "photo-label-unsupported", "photo-label-choose",
        "photo-label-unreadable", "photo-label-broken", "photo-label-busy",
        "photo-display-camera", "photo-display-loading", "photo-display-listed", "photo-display-unlisted", "photo-display-sentence",
        "photo-display-unreadable", "photo-display-edit",
        "photo-label-guide", "photo-label-locked", "photo-label-unlocked",
        "photo-display-busy", "photo-display-locked", "photo-display-locked-why", "photo-display-unlocked",
        "photo-display-crop", "photo-display-framed",
    ]


class _Route:
    def __init__(self):
        self.sent = None

    def fulfill(self, **kwargs):
        self.sent = kwargs


class _Context:
    def __init__(self):
        self.routes = {}

    def route(self, pattern, handler):
        self.routes[pattern] = handler


REASK = {"chat-reask-loading", "chat-reask", "chat-reask-picked", "chat-reask-dismissed"}


def test_ask_terms_intercepted_in_every_state():  # 후보 요청이 실제 AI로 가지 않게. 주소를 준 실행도 같은 함수를 쓴다
    from measure.a11y import route_reask
    for state in STATES:
        context, held, route = _Context(), [], _Route()
        route_reask(context, state, held)
        context.routes["**/api/ask/terms"](route)
        if state == "chat-reask-loading":
            assert held == [route] and route.sent is None
        else:
            assert bool(route.sent["json"]["terms"]) == (state in REASK), state


def test_public_config_faked_with_reask_only_in_new_states():
    from measure.a11y import LOCAL_ONLY, route_reask
    for state in STATES:
        context, route = _Context(), _Route()
        route_reask(context, state, [])
        assert ("**/api/public-config" in context.routes) == (state in REASK), state
        if state in REASK:
            context.routes["**/api/public-config"](route)
            assert route.sent["json"]["reask"] is True
    assert not REASK & LOCAL_ONLY  # Supabase를 쓰지 않아 주소를 준 실행에서도 잰다


def test_photo_intercepted_in_every_state():  # 사진이 실제 AI로 가지 않게. 주소를 준 실행도 같은 함수를 쓴다
    from measure.a11y import LOCAL_ONLY, route_photo
    for state in STATES:
        context, held, route = _Context(), [], _Route()
        route_photo(context, state, held)
        context.routes["**/api/ask/photo?*"](route)
        assert bool(held) == (state in ("photo-label-loading", "photo-display-loading")), state
        assert (route.sent is None) == bool(held)
        photo = state.startswith("photo-")
        assert ("**/api/public-config" in context.routes) == photo, state
        if photo:
            assert state not in LOCAL_ONLY
            context.routes["**/api/public-config"](route)
            assert route.sent["json"]["photo"] == ["label", "display"]


def test_photo_limit_states_get_429_with_time():
    from measure.a11y import route_photo
    limited = {"photo-label-busy", "photo-label-locked", "photo-label-unlocked",
               "photo-display-busy", "photo-display-locked", "photo-display-locked-why", "photo-display-unlocked"}
    for state in STATES:
        context, route = _Context(), _Route()
        route_photo(context, state, [])
        context.routes["**/api/ask/photo?*"](route)
        assert (bool(route.sent) and route.sent.get("status") == 429) == (state in limited), state
        if state in limited:
            assert route.sent["headers"] == {"Retry-After": "420"}


def test_summarize_adds_incomplete_count_and_rules():
    results = {"violations": [{"id": "region", "impact": "minor"}],
               "incomplete": [{"id": "color-contrast", "impact": "serious"}, {"id": "aria-hidden-focus", "impact": None}]}
    summary = summarize(results)
    assert summary["total"] == 1 and summary["rules"] == ["region"]
    assert summary["incomplete"] == 2
    assert summary["incomplete_rules"] == ["color-contrast", "aria-hidden-focus"]


def test_fake_replies_have_screen_answer_shape():
    # 화면(app.js isAnswer)이 답으로 받는 모양: answer·question_masked가 글자이고 error_code가 없다
    for kind in ("found", "not_found", "other_brand", "picked"):
        status, body = fake_reply(kind, "측정용 질문입니다")
        assert status == 200 and "error_code" not in body, kind
        assert isinstance(body["answer"], str) and body["question_masked"] == "측정용 질문입니다", kind
    assert fake_reply("found", "q")[1]["found"] is True and fake_reply("found", "q")[1]["citations"]
    assert fake_reply("not_found", "q")[1]["found"] is False
    assert fake_reply("other_brand", "q")[1]["reason"] == "other_brand"
    status, body = fake_reply("error", "q")
    assert status == 504 and body["error_code"] == "AI_TIMEOUT"


def test_local_server_serves_public_with_module_mime():
    with serve_public() as base:
        with urllib.request.urlopen(f"{base}/app.js") as res:
            assert res.headers["Content-Type"].startswith("text/javascript")   # JS 모듈은 JavaScript 형식이어야 불러와짐
        with urllib.request.urlopen(f"{base}/") as res:
            assert "펴봄" in res.read().decode("utf-8")


def test_context_headers_send_bypass_only_to_remote_url():
    # 미리보기는 배포 보호가 있어 우회 헤더가 필요하고, 로컬 정적 서버에는 보내지 않는다(Task 8)
    from measure.a11y import context_headers
    assert context_headers(None, "가짜값") == {}
    assert context_headers("https://preview.example.vercel.app", "가짜값") == {"x-vercel-protection-bypass": "가짜값"}
    assert context_headers("https://preview.example.vercel.app", None) == {}
