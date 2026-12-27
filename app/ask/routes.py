import logging
import time
from functools import partial

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.answer.llm import complete_json
from app.answer.reask import find_terms
from app.answer.refine import refine_question
from app.answer.rewrite import rewrite_question
from app.ask.service import Deps, answer_question, suggest_terms
from app.catalog.registry import load_models
from app.core.config import BUNDLE_EMBED, MAX_HISTORY_ANSWER_LEN, get_settings
from app.core.db import get_conn
from app.core.errors import AppError, make_error
from app.core.observability import get_tracer
from app.retrieval.embeddings import embed_query, embed_texts
from app.retrieval.search import fetch_manual_pages, search_hybrid, search_vector, search_vectors

log = logging.getLogger(__name__)
router = APIRouter()


class HistoryTurn(BaseModel):
    question: str = Field(max_length=500)
    answer: str = Field(max_length=MAX_HISTORY_ANSWER_LEN)


class AskBody(BaseModel):
    # 빠진 값도 서버 검사(INVALID_MODEL·EMPTY_QUESTION)로 보내려고 선택 항목으로 둔다(422 대신 400)
    model_id: str | None = None
    question: str | None = None
    history: list[HistoryTurn] = Field(default_factory=list, max_length=3)  # 넘치면 INVALID_REQUEST(400)
    picked_term: str | None = Field(default=None, max_length=40)  # 되묻기에서 고른 낱말. 서버가 다시 확인한 뒤에만 쓴다


class TermsBody(BaseModel):  # 되묻기 후보 요청. question은 실제로 검색에 쓴 질문
    model_id: str | None = None
    question: str | None = None


def diagnostic_pages(model: dict) -> list[int]:
    """models.json 한 모델의 diagnostic_refs("manual:34")를 쪽 번호로."""
    return [int(ref.split(":")[1]) for ref in model.get("diagnostic_refs", [])]


def get_deps() -> Deps:
    models = {m["id"]: m for m in load_models()}
    timings: dict[str, int] = {}

    def connect():
        start = time.perf_counter()
        with get_tracer().span("db_connect"):
            conn = get_conn()  # 접속은 여기서 일어난다(with는 끝날 때 닫기만 함)
        timings["db_connect_ms"] = int((time.perf_counter() - start) * 1000)
        return conn

    bundle = get_settings().search_bundle  # 미리보기 전용 실험 조각(v2.2). 운영은 None
    if bundle is not None and get_settings().refine_model:  # 다듬기 두 질문 검색(search_queries)은 한 벌을 모름
        raise ValueError("실험 조각(SEARCH_BUNDLE)은 첫 질문 다듬기(REFINE_MODEL)와 같이 쓰지 않는다")

    def search(model_id: str, query_vec: list[float], question: str, k: int):
        if bundle is not None:
            if get_settings().search_mode != "vector":
                raise ValueError("실험 조각(SEARCH_BUNDLE)은 vector 검색에서만 쓴다")
            with connect() as conn:
                return search_vector(conn, model_id, query_vec, k, bundle=bundle)
        with connect() as conn:
            if get_settings().search_mode == "hybrid":  # v2b: 질문 단어 + 코드 키워드를 섞음
                return search_hybrid(conn, model_id, query_vec, question, k)
            return search_vector(conn, model_id, query_vec, k)

    def search_queries(model_id: str, query_vecs: list[list[float]], k: int):  # 첫 질문 다듬기(v1.96) 두 질문 검색
        with connect() as conn:
            return search_vectors(conn, model_id, query_vecs, k)

    settings = get_settings()
    extra = {}
    if settings.reask_model:  # 비면 되묻지 않는다(Deps 기본값 = 꺼짐)
        if settings.refine_model:  # 함께 켜면 어느 쪽 효과인지 나눌 수 없고, 후보 요청의 검색이 첫 답의 검색과 달라진다
            raise ValueError("되묻기(REASK_MODEL)는 첫 질문 다듬기(REFINE_MODEL)와 같이 쓰지 않는다")
        extra["reask"] = lambda q, chunks: find_terms(q, chunks, settings.reask_model, settings)
    if settings.refine_model and settings.search_mode == "vector":  # 비면 다듬지 않는다(Deps 기본값 = 꺼짐)
        extra["refine"] = lambda q, m: refine_question(q, models[m]["name"], settings.refine_model, settings)

    def diagnostic(model_id: str):
        pages = diagnostic_pages(models[model_id])
        if not pages:
            return []
        with get_conn() as conn:
            return fetch_manual_pages(conn, model_id, pages, bundle=bundle)

    embed_one, embed_many = embed_query, embed_texts
    if bundle is not None:  # 조각이 large이면 질문도 large로 임베딩한다
        model, dimensions = BUNDLE_EMBED[bundle]
        embed_one = partial(embed_query, model=model, dimensions=dimensions)
        embed_many = partial(embed_texts, model=model, dimensions=dimensions)
    return Deps(embed_query=embed_one, search=search, complete=lambda msgs: complete_json(msgs, get_settings(), usage=timings),
                supported_ids=set(models), official_url=lambda m: models[m]["official_url"], brand=lambda m: models[m]["brand"], timings=timings,
                rewrite=lambda q, h: rewrite_question(q, h, get_settings().rewrite_model, get_settings()),
                diagnostic=diagnostic, embed_queries=embed_many, search_queries=search_queries, **extra)


def _error(e: AppError) -> JSONResponse:
    return JSONResponse(status_code=e.status, content={"error_code": e.code, "message": e.message})


def _crash(name: str, e: Exception) -> JSONResponse:
    log.error("%s 실패: %s", name, type(e).__name__)  # 메시지에 접속 주소·키가 섞일 수 있어 종류만 남긴다
    return JSONResponse(status_code=500, content={"error_code": "SERVICE_UNAVAILABLE",
                                                  "message": make_error("SERVICE_UNAVAILABLE").message})


@router.post("/api/ask")
def ask(body: AskBody, debug: bool = False, deps: Deps = Depends(get_deps)):
    try:
        result = answer_question(body.model_id, body.question, deps, get_settings(), debug=debug,
                                 history=[t.model_dump() for t in body.history], picked_term=body.picked_term)
        if debug:
            result["search_bundle"] = get_settings().search_bundle
        return result
    except AppError as e:
        return _error(e)
    except Exception as e:
        return _crash("ask", e)


@router.post("/api/ask/terms")
def ask_terms(body: TermsBody, debug: bool = False, deps: Deps = Depends(get_deps)):
    try:
        return suggest_terms(body.model_id, body.question, deps, get_settings(), debug=debug)
    except AppError as e:
        return _error(e)
    except Exception as e:
        return _crash("ask_terms", e)


def register_error_handlers(app: FastAPI) -> None:
    """본문을 읽지 못하거나 형식이 틀린 요청도 화면이 error_code로 안내할 수 있게 같은 형식으로 돌려준다."""

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        return _error(make_error("INVALID_REQUEST"))

    @app.exception_handler(StarletteHTTPException)
    async def unreadable_body(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 400:  # "There was an error parsing the body" 등
            return _error(make_error("INVALID_REQUEST"))
        return await http_exception_handler(request, exc)  # 404·405 등은 기본 처리
