import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.ask.routes import register_error_handlers, router as ask_router
from app.catalog.routes import router as catalog_router
from app.core.config import get_settings
from app.core.errors import make_error
from app.notify.routes import router as notify_router
from app.photo.routes import enabled_kinds, router as photo_router
from app.wake.routes import router as wake_router


def create_app() -> FastAPI:
    # httpx·httpcore는 INFO로 요청 주소를 남긴다. 관리 API 주소에 user_id가 들어가므로 WARNING 위만 남긴다(2차 Task 7 고침).
    # create_app은 Vercel 진입점(index.py)이 늘 부른다
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    app = FastAPI(title="펴봄")

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/api/public-config")
    def public_config():
        # 화면이 Supabase를 직접 부를 때 쓰는 공개 값 두 개만 준다(서버 전용 키는 절대 넣지 않음)
        s = get_settings()
        if not (s.supabase_url and s.supabase_anon_key):
            e = make_error("LOGIN_UNAVAILABLE")
            return JSONResponse(status_code=e.status, content={"error_code": e.code, "message": e.message})
        return ({"supabase_url": s.supabase_url, "supabase_anon_key": s.supabase_anon_key}
                | ({"reask": True} if s.reask_model else {})  # 되묻기(v4.1)가 켜졌는지만. 모델 이름은 보내지 않는다
                | ({"photo": kinds} if (kinds := enabled_kinds(s)) else {}))  # 사진으로 묻기(v4.2)에서 켜진 종류만

    app.include_router(catalog_router)
    app.include_router(ask_router)
    app.include_router(photo_router)
    app.include_router(notify_router)
    app.include_router(wake_router)
    register_error_handlers(app)
    return app
