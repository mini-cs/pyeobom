"""되묻기(v4.1): 답을 못 찾았을 때 설명서 조각에서 사용자에게 보여 줄 낱말을 최대 3개 뽑고, 코드가 조각에 있는지 확인한다.

확인되지 않은 낱말은 화면·답변 AI·추적·로그 어디에도 보내지 않는다. 실패하면 후보 없음이고 다시 부르지 않는다.
"""
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field

import openai

from app.answer.prompting import PROMPTS, build_messages
from app.core.config import Settings
from app.retrieval.search import Chunk

log = logging.getLogger(__name__)
PROMPT_FILE = "reask_v1.txt"
PROMPT_SHA256 = "26e0deb56c0ede1f77a42a0709eb24fd98b4502ed79157efe42ba77bb6ab03c5"
REASK_K = 20  # 넓게 찾는 조각 수(설계 5-2, 고정)
MAX_TERMS = 3
MIN_LEN, MAX_LEN = 2, 20  # 빈칸을 빼고 센 글자 수

REASK_FORMAT = {
    "type": "json_schema",
    "name": "reask",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "terms": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"term": {"type": "string"}, "chunk_id": {"type": "integer"}},
                    "required": ["term", "chunk_id"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["terms"],
        "additionalProperties": False,
    },
}


@dataclass(frozen=True)
class ReaskResult:
    terms: list[str]
    reason: str  # ok · none · off · blocked · timeout · api_error · not_json
    dropped: int = 0  # AI가 냈지만 코드 검증에서 걸러진 낱말 수(겹친 낱말 포함)
    usage: dict = field(default_factory=dict, compare=False)  # 토큰 수(입력·출력·추론). 추적에는 숫자로만


def prompt_sha256() -> str:
    return hashlib.sha256((PROMPTS / PROMPT_FILE).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def squash(text: str) -> str:
    """견주기용: 모든 빈칸과 U+FEFF(설명서 PDF 글에 섞여 있음)를 뺀 글."""
    return re.sub(r"[\s\ufeff]+", "", text)


def display_term(term: str) -> str:
    return " ".join(term.replace("\ufeff", "").split())


def valid_term(term: str, question: str, chunks: list[Chunk]) -> bool:
    t = squash(term)
    return (MIN_LEN <= len(t) <= MAX_LEN and re.search(r"[가-힣A-Za-z]", t) is not None
            and t not in squash(question) and any(t in squash(c.content) for c in chunks))


def verify_terms(terms: list[str], question: str, chunks: list[Chunk]) -> tuple[list[str], int]:
    passed: dict[str, str] = {}  # squash한 글 → 화면에 갈 글. AI가 낸 순서를 지킨다
    dropped = 0
    for term in terms:
        if squash(term) in passed or not valid_term(term, question, chunks):
            dropped += 1
        else:
            passed[squash(term)] = display_term(term)
    return list(passed.values())[:MAX_TERMS], dropped


def pick_chunks(chunks: list[Chunk], term: str, k: int) -> list[Chunk]:
    """낱말이 든 조각을 순위대로 먼저, 모자라면 나머지를 순위대로 채워 k개."""
    t = squash(term)
    return sorted(chunks, key=lambda c: t not in squash(c.content))[:k]  # sorted는 같은 값의 순서를 지킨다


def build_reask_messages(question: str, chunks: list[Chunk]) -> list[dict]:
    system = (PROMPTS / PROMPT_FILE).read_text(encoding="utf-8")
    user = build_messages(question, chunks, "v1")[1]  # 답변 AI와 같은 모양의 사용자 메시지(시스템 글은 쓰지 않음)
    return [{"role": "system", "content": system}, user]


def _parse(text: str) -> list[str] | None:
    try:
        terms = [item["term"] for item in json.loads(text)["terms"]]
    except (ValueError, KeyError, TypeError):
        return None
    return terms if all(isinstance(t, str) for t in terms) else None


def find_terms(question: str, chunks: list[Chunk], model_name: str, settings: Settings, client=None) -> ReaskResult:
    try:
        client = client or openai.OpenAI(api_key=settings.openai_api_key, timeout=settings.reask_timeout_s, max_retries=0)
        resp = client.responses.create(
            model=model_name,
            input=build_reask_messages(question, chunks),
            max_output_tokens=settings.reask_max_output_tokens,
            reasoning={"effort": settings.reask_reasoning_effort},
            text={"format": REASK_FORMAT},
            store=False,  # 개인정보 처리방침: 질문이 가는 호출은 OpenAI에 저장하지 않음
        )
    except (TimeoutError, openai.APITimeoutError):
        return ReaskResult([], "timeout")
    except Exception as e:
        log.warning("되묻기 후보 실패: %s", type(e).__name__)  # 메시지에 키가 섞일 수 있어 종류만 남긴다
        return ReaskResult([], "api_error")
    u = getattr(resp, "usage", None)
    usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
             "reasoning_tokens": getattr(getattr(u, "output_tokens_details", None), "reasoning_tokens", 0) or 0} if u else {}
    raw = _parse(resp.output_text or "")
    if raw is None:
        return ReaskResult([], "not_json", usage=usage)
    terms, dropped = verify_terms(raw, question, chunks)
    return ReaskResult(terms, "ok" if terms else "none", dropped, usage)
