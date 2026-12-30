"""POST /api/ask/photo(v4.2, 설계 5-2 ~ 5-4): JPEG 한 장을 받아 읽은 글자를 모델 · 에러 코드와 맞춘 결과만 돌려준다.

사진은 메모리에서만 다룬다. 사진과 읽은 글은 로그 · 추적 · 파일 어디에도 남기지 않는다.
"""
from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool

from app.ask.routes import _crash, _error
from app.catalog.registry import load_models
from app.core.config import Settings, get_settings
from app.core.errors import AppError, make_error
from app.core.observability import get_tracer
from app.photo.jpeg import jpeg_size
from app.photo.match import match_code, match_model
from app.photo.read import PhotoRead, read_photo

router = APIRouter()
MAX_BYTES = 2 * 1024 * 1024
MAX_SIDE = {"display": 1100, "label": 2650}  # 화면은 긴 변을 표시창 1024, 라벨 2576까지로 줄여 보낸다(결정기록 052 · 053)


def enabled_kinds(settings: Settings) -> list[str]:
    return list(settings.photo_kinds) if settings.photo_model else []


async def _read_body(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BYTES:  # 끝까지 받지 않고 여기서 멈춘다
            raise make_error("PHOTO_TOO_LARGE")
    return bytes(body)


def _match(result: PhotoRead, kind: str, models: list[dict], brand: str) -> dict:
    if kind == "label":
        status, model_id, text = match_model(result.texts, models)
        return {"kind": kind, "status": status, "model_id": model_id, "text": text}
    if result.kind == "code":
        text, listed = match_code(result.texts[0], brand)
        return {"kind": kind, "status": "listed" if listed else "unlisted", "text": text}
    return {"kind": kind, "status": result.kind, "text": result.texts[0] if result.texts else None}


def _read(kind: str, jpeg: bytes, settings: Settings, models: list[dict], brand: str) -> dict:
    with get_tracer().span("photo", model=settings.photo_model, photo_kind=kind) as span:
        result = read_photo(kind, jpeg, settings)
        answer = _match(result, kind, models, brand)
        span.update(photo_status=answer["status"], photo_reason=result.reason, **result.usage)  # 읽은 글은 남기지 않는다
    if result.reason == "timeout":
        raise make_error("AI_TIMEOUT")
    if result.reason == "api_error":  # 사진 탓이 아니다. 못 읽음으로 답하면 다시 찍게 된다
        raise make_error("SERVICE_UNAVAILABLE")
    return answer


@router.post("/api/ask/photo")
async def ask_photo(request: Request, kind: str = "", model_id: str | None = None):
    try:
        settings = get_settings()
        if kind not in enabled_kinds(settings):
            raise make_error("PHOTO_OFF")
        models, brand = load_models(), ""
        if kind == "display":
            model = next((m for m in models if m["id"] == model_id), None)
            if model is None:
                raise make_error("INVALID_MODEL")
            if model["appliance"] != "washer":  # 에어컨은 표시부에 글자가 없다(설계 5-3)
                raise make_error("PHOTO_INVALID")
            brand = model["brand"]
        jpeg = await _read_body(request)
        size = jpeg_size(jpeg)
        if size is None or max(size) > MAX_SIDE[kind]:
            raise make_error("PHOTO_INVALID")
        return await run_in_threadpool(_read, kind, jpeg, settings, models, brand)
    except AppError as e:
        return _error(e)
    except Exception as e:
        return _crash("photo", e)
