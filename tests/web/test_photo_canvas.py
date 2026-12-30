"""사진을 흐리게 줄이고 네모대로 자르는 함수(public/js/photo.js). 화면 없이 chromium과 webkit에서 부른다. 사진은 코드로 만든다."""
import base64
import io

import pytest
from PIL import Image, ImageDraw, ImageOps, ImageStat

pytestmark = pytest.mark.ui

RED, GREEN, BLUE, YELLOW = (220, 30, 30), (30, 160, 30), (30, 30, 220), (220, 220, 30)


def jpeg(image, sideways=False):
    """sideways면 옆으로 누운 채 저장하고 방향 정보(6)를 넣는다. 똑바로 세우면 image와 같다."""
    data, info = io.BytesIO(), Image.Exif()
    info[0x0112] = 6
    (image.rotate(90, expand=True) if sideways else image).save(data, "JPEG", quality=95, **({"exif": info} if sideways else {}))
    return data.getvalue()


def corners(width, height):
    """사방의 색이 다른 그림: 왼쪽 위 빨강, 오른쪽 위 초록, 왼쪽 아래 파랑, 오른쪽 아래 노랑."""
    image = Image.new("RGB", (width, height), RED)
    draw = ImageDraw.Draw(image)
    draw.rectangle((width // 2, 0, width, height // 2), GREEN)
    draw.rectangle((0, height // 2, width // 2, height), BLUE)
    draw.rectangle((width // 2, height // 2, width, height), YELLOW)
    return image


def near(color, wanted):
    return all(abs(a - b) < 25 for a, b in zip(color, wanted))


@pytest.fixture
def call(lab):
    page = lab.open()

    def go(name, data, *args):
        out = page.evaluate("""async ([name, data, args]) => {
            const photo = await import("/js/photo.js");
            const file = new File([Uint8Array.from(atob(data), (c) => c.charCodeAt(0))], "가짜.jpg", { type: "image/jpeg" });
            const blob = await photo[name](file, ...args);
            return btoa(Array.from(new Uint8Array(await blob.arrayBuffer()), (b) => String.fromCharCode(b)).join(""));
        }""", [name, base64.b64encode(data).decode(), list(args)])
        made = Image.open(io.BytesIO(base64.b64decode(out)))
        assert made.format == "JPEG" and not made.getexif()
        return made.convert("RGB")
    return go


@pytest.mark.parametrize("side", [96, 160])
def test_blur_is_768_and_loses_thin_lines(call, side):
    image = Image.new("RGB", (1600, 1200), "white")
    draw = ImageDraw.Draw(image)
    for x in range(0, 1600, 8):  # 4px마다 검정과 하양
        draw.rectangle((x, 0, x + 3, 1200), "black")
    draw.rectangle((0, 0, 799, 599), "black")  # 큰 덩어리는 남는다
    made = call("blurPhoto", jpeg(image), side)
    assert made.size == (768, 576)
    lines = ImageStat.Stat(made.crop((450, 350, 740, 550)).convert("L"))
    assert lines.stddev[0] < 6 and 100 < lines.mean[0] < 155  # 줄무늬가 고른 회색이 됨
    assert ImageStat.Stat(made.crop((40, 40, 300, 200)).convert("L")).mean[0] < 15


def test_blur_keeps_only_so_many_dots(call):
    """768로 키운 그림에 N보다 자세한 것이 남지 않는다: 다시 N으로 줄였다 키워도 거의 같다."""
    noise = Image.effect_noise((1600, 1200), 120).convert("RGB")
    made = call("blurPhoto", jpeg(noise), 96)
    again = made.resize((96, 72), Image.Resampling.BOX).resize(made.size, Image.Resampling.BICUBIC)
    difference = sum(abs(a - b) for a, b in zip(made.convert("L").tobytes(), again.convert("L").tobytes())) / (768 * 576)
    assert difference < 4


def test_small_photo_is_still_768(call):
    assert call("blurPhoto", jpeg(corners(60, 80)), 96).size == (576, 768)


def test_blur_follows_the_direction_in_the_photo(call):
    made = call("blurPhoto", jpeg(corners(900, 1200), sideways=True), 160)
    assert made.size == (576, 768)
    assert [near(made.getpixel(p), c) for p, c in (((100, 100), RED), ((470, 100), GREEN), ((100, 660), BLUE), ((470, 660), YELLOW))] == [True] * 4


@pytest.mark.parametrize("sideways", [False, True])
def test_crop_takes_the_box(call, sideways):
    image = corners(1200, 1600)
    ImageDraw.Draw(image).rectangle((240, 400, 719, 639), "white")  # 네모 0.2 0.25 0.6 0.4
    data = jpeg(image, sideways)
    assert ImageOps.exif_transpose(Image.open(io.BytesIO(data))).size == (1200, 1600)
    made = call("cropPhoto", data, [0.2, 0.25, 0.6, 0.4])
    assert made.size == (480, 240)  # 작으면 키우지 않는다
    assert ImageStat.Stat(made.crop((4, 4, 476, 236)).convert("L")).extrema[0][0] > 225  # 가장자리까지 흰 네모만
    wide = call("cropPhoto", data, [0.1, 0.2, 0.7, 0.45])
    assert wide.size == (720, 400) and near(wide.getpixel((20, 20)), RED) and near(wide.getpixel((700, 20)), GREEN)


def test_crop_first_then_shrink(call):
    """원본에서 자른 뒤 줄인다: 줄인 사진에서 자르면 너비가 1024에 못 미친다."""
    made = call("cropPhoto", jpeg(corners(4000, 3000)), [0.5, 0.5, 1, 1])
    assert made.size == (1024, 768)
    assert near(made.getpixel((8, 8)), YELLOW) and near(made.getpixel((1015, 760)), YELLOW)


def test_box_never_becomes_empty(call):
    assert min(call("cropPhoto", jpeg(corners(300, 200)), [0.5, 0.5, 0.5001, 0.5001]).size) >= 1


@pytest.mark.parametrize("name,args", [("blurPhoto", [96]), ("cropPhoto", [[0, 0, 1, 1]])])
def test_not_a_photo(lab, name, args):
    reason = lab.open().evaluate("""async ([name, args]) => {
        const photo = await import("/js/photo.js");
        try { await photo[name](new File(["글"], "a.jpg"), ...args); } catch (e) { return e.reason; }
    }""", [name, args])
    assert reason == "open"


@pytest.mark.parametrize("side", [1024, 200])
@pytest.mark.parametrize("turn", [1, 3, 6, 8])
def test_crop_is_right_when_opened_by_img(lab, turn, side):
    """createImageBitmap이 못 여는 사진은 <img>로 연다. webkit은 이때 원본 네모를 세우기 전 자리로 읽어, 네모 밖이 나갈 수 있었다."""
    image = Image.new("RGB", (900, 1200), RED)
    ImageDraw.Draw(image).rectangle((180, 300, 540, 480), GREEN)  # 네모 안만 초록
    data, info = io.BytesIO(), Image.Exif()
    info[0x0112] = turn
    image.rotate({1: 0, 3: 180, 6: 90, 8: 270}[turn], expand=True).save(data, "JPEG", quality=95, exif=info)
    out = lab.open().evaluate("""async ([data, side]) => {
        window.createImageBitmap = () => Promise.reject(new Error("못 엶"));
        const { cropPhoto } = await import("/js/photo.js");
        const file = new File([Uint8Array.from(atob(data), (c) => c.charCodeAt(0))], "가짜.jpg", { type: "image/jpeg" });
        const blob = await cropPhoto(file, [0.22, 0.27, 0.58, 0.38], side);
        return btoa(Array.from(new Uint8Array(await blob.arrayBuffer()), (b) => String.fromCharCode(b)).join(""));
    }""", [base64.b64encode(data.getvalue()).decode(), side])
    made = Image.open(io.BytesIO(base64.b64decode(out))).convert("RGB")
    assert abs(made.width / made.height - 324 / 132) < 0.05 and max(made.size) == min(324, side)
    assert all(abs(v - want) < 25 for pair, want in zip(made.getextrema(), GREEN) for v in pair)
