"""사진에서 읽은 글자를 코드 목록 · 모델 목록과 맞추기(설계 5-2 · 5-3). AI는 부르지 않는다."""
import pytest

from app.catalog.registry import load_models
from app.photo import match
from app.photo.match import match_code, match_model


@pytest.mark.parametrize("text,brand,want", [
    ("5C", "삼성", ("5C", True)), ("0C", "삼성", ("OC", True)), ("U6", "삼성", ("UB", True)),
    ("dE", "LG", ("DE", True)), ("0E", "LG", ("OE", True)), ("1E", "LG", ("1E", True)),
    ("7F", "삼성", ("7F", False)), ("1E", "삼성", ("1E", False))])
def test_match_code(text, brand, want):
    assert match_code(text, brand) == want


def test_lookalike_needs_exactly_one(monkeypatch):  # 바꿔 본 글자가 둘에 맞으면 고르지 않고 읽은 그대로 낸다
    monkeypatch.setattr(match, "_CODES", {"lg": {"5B": [], "S8": []}})
    assert match_code("58", "LG") == ("58", False)


def test_code_ignores_spaces_and_unknown_brand():
    assert match_code(" 5 c ", "삼성") == ("5C", True)
    assert match_code("5C", "없는브랜드") == ("5C", False)


def test_long_text_is_not_expanded():  # 비슷한 글자가 많은 긴 글로 경우의 수가 터지지 않게
    text = "0" * 5000
    assert match_code(text, "LG") == (text, False)


MODELS = [{"id": "a", "model_codes": ["FX25*N*"]}, {"id": "b", "model_codes": ["WW90T3000KW"]}]


def test_match_model():
    assert match_model(["FX25WNA.AKOR"], MODELS) == ("matched", "a", "FX25WNA")
    assert match_model(["ww90t3000kw/KR"], MODELS) == ("matched", "b", "WW90T3000KW")
    assert match_model(["RH16TEST"], MODELS) == ("unsupported", None, "RH16TEST")
    assert match_model(["220V", "세탁기"], MODELS) == ("unreadable", None, None)
    assert match_model(["FX25WNA", "WW90T3000KW"], MODELS)[0] == "choose"


def test_suffix_is_not_matched():  # 뒷글자 ABNKR의 N이 별표에 걸리면 안 된다
    assert match_model(["FX25KSR.ABNKR"], MODELS)[0] == "unsupported"


def test_same_model_twice_is_one_match():
    assert match_model(["FX25WNA", "FX25WNA.AKOR"], MODELS) == ("matched", "a", "FX25WNA")


def test_one_name_in_two_models_is_not_guessed():
    twins = [{"id": "a", "model_codes": ["FX25*"]}, {"id": "b", "model_codes": ["FX25W*"]}]
    assert match_model(["FX25WNA"], twins) == ("choose", None, None)


def test_supported_name_wins_over_unknown_name():
    assert match_model(["AB12TEST", "WW90T3000KW"], MODELS) == ("matched", "b", "WW90T3000KW")


@pytest.mark.parametrize("name", ["", "...", "A1B2", "ABCDEFG", "1234567", "A1" * 11, "모델FX25WNA"])
def test_not_a_model_name(name):  # 영문과 숫자가 함께 든 5~20자만 모델명으로 본다
    assert match_model([name], MODELS) == ("unreadable", None, None)


@pytest.mark.parametrize("name,model_id", [
    ("WD90H25AHW/KR", "washer-samsung-wd90h25"), ("FX25WNA", "washer-lg-fx25"), ("SQ06FA1WDS.AKOR", "aircon-lg-sq06fa1wds"),
    ("FX21VNC.AKOR", "washer-lg-fx21wnc"), ("WW90T3100KW", "washer-samsung-ww90t")])
def test_real_model_list(name, model_id):
    status, found, _ = match_model([name], load_models())
    assert (status, found) == ("matched", model_id)
