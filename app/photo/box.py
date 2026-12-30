"""사진으로 묻기(v4.2): 기기에서 흐리게 줄인 사진에서 표시창 자리(네모)만 찾는다. 글자는 읽지 않고, 다시 부르지 않는다.

기준을 못 넘어 운영에서는 부르지 않는다(결정기록 053). 재는 도구 measure/photo_box.py만 쓴다.
"""
import json
from dataclasses import dataclass, field

from app.photo.read import ask_ai

SIDES = ("left", "top", "right", "bottom")
TIMEOUT_S, MAX_OUTPUT_TOKENS = 5.0, 1000  # 화면도 5초까지만 기다린다. 토큰은 추론 포함
SCHEMA = {
    "type": "object",
    "properties": {"found": {"type": "boolean"}} | {side: {"type": "integer"} for side in SIDES},
    "required": ["found", *SIDES],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class BoxRead:
    box: tuple[float, float, float, float] | None  # 왼쪽, 위, 오른쪽, 아래(0 ~ 1)
    reason: str  # ok · not_found · bad_box · timeout · api_error · not_json
    usage: dict = field(default_factory=dict, compare=False)


def parse_box(text: str, usage: dict) -> BoxRead:
    try:
        data = json.loads(text)
        found, box = data["found"], [data[side] for side in SIDES]
    except (ValueError, KeyError, TypeError):
        return BoxRead(None, "not_json", usage)
    if type(found) is not bool or any(type(v) is not int for v in box):
        return BoxRead(None, "not_json", usage)
    if not found:
        return BoxRead(None, "not_found", usage)
    left, top, right, bottom = box
    if not (0 <= left < right <= 1000 and 0 <= top < bottom <= 1000):
        return BoxRead(None, "bad_box", usage)
    return BoxRead((left / 1000, top / 1000, right / 1000, bottom / 1000), "ok", usage)


def find_box(jpeg: bytes, *, api_key: str, model: str, effort: str, client=None) -> BoxRead:
    text, reason, usage = ask_ai("box", jpeg, SCHEMA, "high", api_key=api_key, model=model, effort=effort, timeout_s=TIMEOUT_S,
                                 max_output_tokens=MAX_OUTPUT_TOKENS, client=client)
    return BoxRead(None, reason) if text is None else parse_box(text, usage)
