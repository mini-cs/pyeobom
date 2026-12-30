"""사진으로 묻기(v4.2): 표시창 · 라벨 사진 한 장에서 글자를 읽는다. 다시 부르지 않는다.

사진과 읽은 글은 로그 · 추적 · 파일 어디에도 남기지 않는다. 실패하면 못 읽음이고 까닭은 reason에만 담는다.
"""
import base64
import hashlib
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import openai

from app.core.config import Settings

log = logging.getLogger(__name__)
PROMPT_DIR = Path(__file__).parent / "prompts"
PROMPTS = {"display": ("photo_display_v1.txt", "f1dd3161b9e912758cb66c755afb131d4c4cab91291d3b22e5b9abee89d14b32"),
           "label": ("photo_label_v2.txt", "ad679d1a962a1da910a98e909f3a525ab01ee7fc20410d649d277c84ef069c7a"),
           "box": ("photo_box_v2.txt", "515a90db183cae1ed43b6b57bd433c3d99755e7bda61e8d749fabe06c9ae6599")}  # SHA-256(LF)
DETAIL = {"display": "high", "label": "original"}  # 앞 판의 문서에는 high가 큰 사진을 줄인다고 적혀 있다(이 모델은 확인하지 못함). 결정기록 053
MAX_CODE, MAX_SENTENCE, MAX_NAMES = 4, 40, 3

SCHEMAS = {
    "display": {
        "type": "object",
        "properties": {"kind": {"type": "string", "enum": ["code", "sentence", "unreadable"]}, "text": {"type": "string"}},
        "required": ["kind", "text"],
        "additionalProperties": False,
    },
    "label": {
        "type": "object",
        "properties": {"model_names": {"type": "array", "items": {"type": "string"}}},
        "required": ["model_names"],
        "additionalProperties": False,
    },
}


@dataclass(frozen=True)
class PhotoRead:
    kind: str  # code · sentence · names · unreadable
    texts: list[str]
    reason: str  # ok · unreadable · timeout · api_error · not_json
    usage: dict = field(default_factory=dict, compare=False)  # 토큰 수(입력·출력·추론)


def _prompt_bytes(what: str) -> bytes:
    return (PROMPT_DIR / PROMPTS[what][0]).read_bytes().replace(b"\r\n", b"\n")


def prompt_text(what: str) -> str:
    return _prompt_bytes(what).decode("utf-8")


def prompt_sha256(what: str) -> str:
    return hashlib.sha256(_prompt_bytes(what)).hexdigest()


def parse_read(what: str, text: str, usage: dict) -> PhotoRead:
    """AI가 낸 JSON을 검사해 옮긴다. 정한 모양이 아니면 not_json, 길이를 넘으면 못 읽음."""
    try:
        data = json.loads(text)
        kind, texts = ("names", data["model_names"]) if what == "label" else (data["kind"], [data["text"]])
    except (ValueError, KeyError, TypeError):
        kind, texts = None, None
    if kind not in ("names", "code", "sentence", "unreadable") or not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
        return PhotoRead("unreadable", [], "not_json", usage)
    if kind == "code":
        texts = ["".join(t.split()) for t in texts]
    texts = [t for t in (" ".join(t.split()) for t in texts) if t][:MAX_NAMES]
    limit = {"code": MAX_CODE, "sentence": MAX_SENTENCE}.get(kind)
    if kind == "unreadable" or not texts or (limit and len(texts[0]) > limit):
        return PhotoRead("unreadable", [], "unreadable", usage)
    return PhotoRead(kind, texts, "ok", usage)


def ask_ai(what: str, jpeg: bytes, schema: dict, detail: str, *, api_key: str, model: str, effort: str, timeout_s: float,
           max_output_tokens: int, client=None) -> tuple[str | None, str, dict]:
    """사진 한 장을 한 번 보낸다. (답 글, 까닭, 토큰 수). 답을 못 받으면 글은 None이고 까닭은 timeout · api_error."""
    try:
        client = client or openai.OpenAI(api_key=api_key, timeout=timeout_s, max_retries=0)
        resp = client.responses.create(
            model=model,
            input=[{"role": "system", "content": prompt_text(what)},
                   {"role": "user", "content": [{"type": "input_image", "detail": detail,
                                                 "image_url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}]}],
            max_output_tokens=max_output_tokens,
            reasoning={"effort": effort},
            text={"format": {"type": "json_schema", "name": f"photo_{what}", "strict": True, "schema": schema}},
            store=False,  # 개인정보 처리방침: 사용자가 보낸 것이 가는 호출은 OpenAI에 저장하지 않음
        )
    except (TimeoutError, openai.APITimeoutError):
        return None, "timeout", {}
    except Exception as e:
        log.warning("사진 읽기 실패: %s", type(e).__name__)  # 메시지에 키나 사진이 섞일 수 있어 종류만 남긴다
        return None, "api_error", {}
    u = getattr(resp, "usage", None)
    usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
             "reasoning_tokens": getattr(getattr(u, "output_tokens_details", None), "reasoning_tokens", 0) or 0} if u else {}
    return resp.output_text or "", "ok", usage


def read_photo(what: str, jpeg: bytes, settings: Settings, client=None) -> PhotoRead:
    if what not in SCHEMAS or not settings.photo_model:
        raise ValueError("읽을 것이 label · display가 아니거나 PHOTO_MODEL이 비어 있음")
    text, reason, usage = ask_ai(what, jpeg, SCHEMAS[what], DETAIL[what], api_key=settings.openai_api_key, model=settings.photo_model,
                                 effort=settings.photo_reasoning_effort, timeout_s=settings.photo_timeout_s,
                                 max_output_tokens=settings.photo_max_output_tokens, client=client)
    return PhotoRead("unreadable", [], reason) if text is None else parse_read(what, text, usage)
