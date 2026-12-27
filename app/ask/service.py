import time
from collections.abc import Callable
from dataclasses import dataclass, field

from app.answer.check import GUIDE_WARNING, NOT_FOUND_MESSAGE, Answer, parse_and_verify
from app.answer.prompting import build_messages
from app.answer.reask import REASK_K, ReaskResult, display_term, pick_chunks, valid_term
from app.answer.refine import RefineResult
from app.answer.rewrite import RewriteResult
from app.core.brand_guard import guard_message
from app.core.config import HISTORY_ANSWER_KEEP_LEN, Settings
from app.core.observability import get_tracer
from app.input_guard.pii import mask_history, mask_pii
from app.input_guard.validation import validate_model_id, validate_question
from app.retrieval.search import Chunk, needs_diagnostic


@dataclass
class Deps:
    embed_query: Callable[[str], list[float]]
    search: Callable[[str, list[float], str, int], list[Chunk]]  # (model_id, query_vec, question, k) — Task 14에서 hybrid로 교체
    complete: Callable[[list[dict]], str]
    supported_ids: set[str]
    official_url: Callable[[str], str]
    timings: dict[str, int] = field(default_factory=dict)  # 실제 검색이 db_connect_ms를, AI 호출이 토큰 수를 적는다
    diagnostic: Callable[[str], list[Chunk]] = lambda model_id: []  # 모델의 진단 안내 쪽 조각(결정기록 019)
    brand: Callable[[str], str] = lambda model_id: ""  # 모델의 제조사(models.json brand). 다른 브랜드 규칙에 쓴다
    rewrite: Callable[[str, list[dict]], RewriteResult] = lambda q, h: RewriteResult(q, False, "no_history")  # 질문 바꾸기(계획 2)
    # 첫 질문 다듬기(v1.96). 기본은 꺼짐(지금 운영). 두 질문 검색 함수는 연결하지 않으면 부를 수 없다
    refine: Callable[[str, str], RefineResult] = lambda q, model_id: RefineResult(q, False, "off")
    embed_queries: Callable[[list[str]], list[list[float]]] = lambda texts: _unwired("embed_queries")
    search_queries: Callable[[str, list[list[float]], int], list[Chunk]] = lambda model_id, query_vecs, k: _unwired("search_queries")
    reask: Callable[[str, list[Chunk]], ReaskResult] = lambda q, chunks: ReaskResult([], "off")  # 되묻기(v4.1) 후보 낱말. 기본은 꺼짐


def _unwired(name: str):
    raise RuntimeError(f"{name}가 연결되지 않았다")


def _ms(since: float) -> int:
    return int((time.perf_counter() - since) * 1000)


def suggest_terms(model_id: str, question: str, deps: Deps, settings: Settings, debug: bool = False) -> dict:
    """되묻기 후보 요청(설계 5-2의 1): 넓게 찾은 조각에서 확인된 낱말만 돌려준다. 답은 만들지 않는다."""
    if not settings.reask_model:  # 꺼짐: 질문·모델 검사도 임베딩도 하지 않는다
        return {"terms": [], "reason": "off", "latency_ms": 0}
    start = time.perf_counter()
    model_id = validate_model_id(model_id, deps.supported_ids)
    question = validate_question(question, settings.max_question_len)
    question, _ = mask_pii(question)
    tracer = get_tracer()
    chunks, reask_ms = [], 0
    with tracer.span("ask_terms", question_masked=question, model_id=model_id):
        if guard_message(question, deps.brand(model_id)):
            result = ReaskResult([], "blocked")
        else:
            with tracer.span("embed"):
                query_vec = deps.embed_query(question)
            with tracer.span("search"):
                chunks = deps.search(model_id, query_vec, question, REASK_K)
            result = ReaskResult([], "none")
            if chunks:
                t = time.perf_counter()
                with tracer.span("reask", model=settings.reask_model) as span:
                    result = deps.reask(question, chunks)
                    span.update(reask_reason=result.reason, **result.usage)  # 낱말은 남기지 않는다
                reask_ms = _ms(t)
    body = {"terms": result.terms, "reason": result.reason, "latency_ms": _ms(start)}
    if debug:
        body |= {"dropped": result.dropped, "reask_ms": reask_ms, "input_tokens": result.usage.get("input_tokens", 0),
                 "output_tokens": result.usage.get("output_tokens", 0), "retrieved_chunk_ids": [c.id for c in chunks],
                 "reasoning_effort": settings.reask_reasoning_effort, "reasoning_tokens": result.usage.get("reasoning_tokens", 0)}
    return body


def answer_question(model_id: str, question: str, deps: Deps, settings: Settings, debug: bool = False,
                    history: list[dict] | None = None, picked_term: str | None = None) -> dict:
    start = time.perf_counter()
    model_id = validate_model_id(model_id, deps.supported_ids)
    question = validate_question(question, settings.max_question_len)
    question, pii_masked = mask_pii(question)  # 이후 임베딩·검색·AI에는 가린 질문만 간다
    history = mask_history(history or [])  # 앞 대화도 가린 뒤에만 질문 바꾸기 AI에 보낸다
    history = [t | {"answer": t["answer"][:HISTORY_ANSWER_KEEP_LEN]} for t in history]  # 자르기는 가린 뒤(경계의 이메일이 잘려 남지 않게)
    tracer = get_tracer()  # 키가 없으면 무동작. 단계 시간·토큰·가린 질문만 기록한다

    with tracer.span("ask", question_masked=question, model_id=model_id):
        embed_ms = search_total_ms = llm_ms = 0
        chunks, diagnostic_added, result = [], False, None
        term = None  # 되묻기에서 고른 낱말. 서버가 다시 확인한 뒤에만 채운다
        rewrite_usage = {}
        rewritten, rewrite_ms = None, None  # 바꾸기를 시도하지 않으면 rewrite_ms는 null(측정 평균 왜곡 방지)
        blocked = guard_message(question, deps.brand(model_id))  # 다른 제조사 이름·코드 질문은 AI 없이 안내(결정 A)
        if history and not blocked and not settings.force_fail:  # 실패 시연은 바꾸기 호출 없이 답변 단계에서 실패시킨다
            # 앞 대화는 질문 바꾸기에만 쓰고 답변 AI에는 넘기지 않는다(바뀐 질문 + 조각만)
            t = time.perf_counter()
            with tracer.span("rewrite", model=settings.rewrite_model) as span:
                r = deps.rewrite(question, history)
                span.update(rewrite_used=r.used, rewrite_reason=r.reason, **r.usage)  # 토큰 수는 숫자만
            rewrite_ms = _ms(t)
            rewrite_usage = r.usage
            if r.used:
                rewritten = r.text
                blocked = guard_message(rewritten, deps.brand(model_id))  # 바꾼 질문에도 다시 적용
        refined, refine_ms, refine_reason, refine_usage = None, None, None, {}
        if not history and not blocked and not settings.force_fail:  # 첫 질문만(v1.96). 다듬은 문장은 검색에만 쓴다
            t = time.perf_counter()
            rr = deps.refine(question, model_id)
            if rr.used and guard_message(rr.text, deps.brand(model_id)):  # 다듬은 문장만 버리고 원래 질문으로 답한다
                rr = RefineResult(question, False, "other_brand", rr.usage)
            refine_reason, refine_usage = rr.reason, rr.usage
            if rr.reason != "off":  # 꺼짐이면 시간·추적을 남기지 않는다(꺼짐 = 지금 운영 그대로)
                refine_ms = _ms(t)
                # 최종 이유를 남기려고 호출 뒤에 기록한다(Langfuse의 이 단계 시간은 0에 가깝고, 걸린 시간은 refine_ms)
                with tracer.span("refine", model=settings.refine_model) as span:
                    span.update(refine_used=rr.used, refine_reason=rr.reason, **rr.usage)  # 토큰 수는 숫자만
            refined = rr.text if rr.used else None
        query = rewritten or question
        if blocked:
            result = Answer(False, blocked, [])
        else:
            t = time.perf_counter()
            with tracer.span("embed"):
                if refined:
                    query_vecs = deps.embed_queries([query, refined])  # 한 번의 호출로 함께
                else:
                    query_vec = deps.embed_query(query)
            embed_ms = _ms(t)
            t = time.perf_counter()
            with tracer.span("search"):
                if refined:
                    chunks = deps.search_queries(model_id, query_vecs, settings.top_k)
                elif picked_term and settings.reask_model and not history:
                    chunks = deps.search(model_id, query_vec, query, REASK_K)
                    if valid_term(picked_term, query, chunks):
                        term = display_term(picked_term)
                        chunks = pick_chunks(chunks, term, settings.top_k)
                    else:  # 조각에 없는 낱말은 버리고 보통 질문처럼 답한다
                        chunks = chunks[:settings.top_k]
                else:
                    chunks = deps.search(model_id, query_vec, query, settings.top_k)
                # 질문의 에러 코드가 검색된 조각 어디에도 없으면 진단 안내 쪽을 덧붙인다(프롬프트 규칙 4가 진단 안내를 지시)
                diagnostic_added = False
                if needs_diagnostic(query, chunks):
                    seen = {c.id for c in chunks}
                    extra = [c for c in deps.diagnostic(model_id) if c.id not in seen]
                    chunks, diagnostic_added = chunks + extra, bool(extra)
            search_total_ms = _ms(t)
            if chunks:
                asked = f"{query}\n(사용자가 고른 설명서 낱말: {term})" if term else query
                messages = build_messages(asked, chunks, settings.prompt_version)
                with tracer.span("llm", model=settings.openai_chat_model) as span:
                    for _ in range(2):  # 검증에 실패하면 한 번 더 묻고, 또 실패하면 찾지 못함
                        t = time.perf_counter()
                        raw = deps.complete(messages)
                        llm_ms += _ms(t)
                        result = parse_and_verify(raw, chunks)
                        if result:
                            break
                    span.update(input_tokens=deps.timings.get("input_tokens", 0),
                                output_tokens=deps.timings.get("output_tokens", 0))
    result = result or Answer(False, NOT_FOUND_MESSAGE, [])

    body = {
        "found": result.found,
        "answer": result.answer,
        "citations": [
            {"doc_type": c.doc_type, "title": c.title, "page": c.page, "url": c.url, "quote": c.quote}
            | ({"warning": GUIDE_WARNING} if c.doc_type == "guide" else {})
            for c in result.citations
        ],
        "official_url": deps.official_url(model_id),
        "latency_ms": int((time.perf_counter() - start) * 1000),
        "pii_masked": pii_masked,
        "question_masked": question,
        "rewritten_question": rewritten,
        "reason": "other_brand" if blocked else None,  # 화면이 다른 브랜드 안내를 구분하는 값
    }
    if term:  # 실제로 썼을 때만. 화면의 "'○○'(으)로 찾았어요" 줄이 이 값을 쓴다
        body["picked_term"] = term
    if debug:
        db_connect_ms = deps.timings.get("db_connect_ms", 0)
        body |= {"retrieved_refs": [c.ref for c in chunks], "retrieved_chunk_ids": [c.id for c in chunks],
                 "cited_refs": [c.ref for c in result.citations],
                 "diagnostic_added": diagnostic_added, "embed_ms": embed_ms, "db_connect_ms": db_connect_ms,
                 "search_ms": max(search_total_ms - db_connect_ms, 0), "llm_ms": llm_ms, "rewrite_ms": rewrite_ms,
                 "refined_question": refined, "refine_ms": refine_ms, "refine_reason": refine_reason,
                 "refine_input_tokens": refine_usage.get("input_tokens", 0),
                 "refine_output_tokens": refine_usage.get("output_tokens", 0),
                 "input_tokens": deps.timings.get("input_tokens", 0),
                 "output_tokens": deps.timings.get("output_tokens", 0),
                 "rewrite_input_tokens": rewrite_usage.get("input_tokens", 0),
                 "rewrite_output_tokens": rewrite_usage.get("output_tokens", 0)}
    return body
