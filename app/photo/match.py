"""사진에서 읽은 글자를 에러 코드 목록 · 지원 모델 목록과 맞춘다(설계 5-2 · 5-3). AI가 아니라 코드가 하고, 하나로 정해지지 않으면 고르지 않는다."""
import re
from itertools import product

from app.core.brand_guard import _CODES, brand_key

_LOOKALIKES: dict[str, str] = {}  # 글자 → 바꿔 볼 글자들. 짝은 설계 5-3에서 정함
for _a, _b in ("5S", "0O", "1I", "6B", "8B", "2Z"):
    _LOOKALIKES[_a] = _LOOKALIKES.get(_a, "") + _b
    _LOOKALIKES[_b] = _LOOKALIKES.get(_b, "") + _a


def match_code(text: str, brand: str) -> tuple[str, bool]:
    """(화면에 낼 글자, 그 브랜드 목록에 있는지). 모양이 비슷한 글자는 목록의 코드 하나에만 맞을 때 바꾼다."""
    code = "".join(text.split()).upper()
    codes = _CODES.get(brand_key(brand), {})
    if code in codes:
        return code, True
    if len(code) > max(map(len, codes), default=0):  # 긴 글은 목록에 있을 수 없고, 바꿔 볼 경우의 수가 터진다
        return code, False
    found = {c for c in map("".join, product(*(ch + _LOOKALIKES.get(ch, "") for ch in code))) if c in codes}
    return (found.pop(), True) if len(found) == 1 else (code, False)


def _key(text: str) -> str:
    """public/js/request.js의 normalizeModelKey와 같은 규칙."""
    return re.sub(r"[^0-9A-Za-z가-힣]", "", text).upper()


def _fits(code: str, key: str) -> bool:
    """public/js/request.js의 codeMatches와 같은 규칙. *는 아무 글자나."""
    return re.fullmatch(".*".join(_key(part) for part in code.split("*")), key) is not None


def model_key(name: str) -> str | None:
    """라벨에서 읽은 글의 모델명 부분. 뒷글자(.AKOR, /KR)는 떼고, 모델명 모양이 아니면 None."""
    key = _key(re.split(r"[./(]", name, maxsplit=1)[0])
    return key if re.fullmatch(r"(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]{5,20}", key) else None


def match_model(names: list[str], models: list[dict]) -> tuple[str, str | None, str | None]:
    """(matched · choose · unsupported · unreadable, 모델 id, 화면에 낼 모델명)."""
    keys = [k for k in map(model_key, names) if k]
    if not keys:
        return "unreadable", None, None
    hits = [(m["id"], k) for k in keys for m in models if any(_fits(c, k) for c in m["model_codes"])]
    if not hits:
        return "unsupported", None, keys[0]
    if len({model_id for model_id, _ in hits}) > 1:
        return "choose", None, None
    return "matched", *hits[0]
