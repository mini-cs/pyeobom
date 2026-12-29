"""JPEG 머리에서 너비 · 높이만 읽기(v4.2 Task 3). 그림을 풀지 않는다."""
import io

import pytest
from PIL import Image

from app.photo.jpeg import jpeg_size


def jpeg(width, height, **save):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, "JPEG", **save)
    return buffer.getvalue()


@pytest.mark.parametrize("save", [{}, {"progressive": True}, {"quality": 10, "optimize": True}])
def test_size_from_header(save):
    assert jpeg_size(jpeg(301, 17, **save)) == (301, 17)


def test_thumbnail_inside_exif_is_not_the_size():  # EXIF 안의 작은 그림에도 크기 칸이 있다
    data, small = jpeg(301, 17), jpeg(8, 8)
    segment = b"Exif\0\0" + small
    assert jpeg_size(data[:2] + b"\xff\xe1" + (len(segment) + 2).to_bytes(2, "big") + segment + data[2:]) == (301, 17)


def test_broken_header_is_none():
    data = jpeg(301, 17)
    start = data.index(b"\xff\xc0")  # 크기가 적힌 칸의 자리
    assert all(jpeg_size(data[:n]) is None for n in range(start + 9))
    assert jpeg_size(data[:start + 5] + bytes(4) + data[start + 9:]) is None  # 0×0
    assert jpeg_size(b"\xff\xd8" + b"\xff\xe0\x00\x00" * 4) is None  # 칸 길이 0이어도 멈춘다


def test_marker_without_length_cannot_hide_the_size():
    """길이가 없는 칸을 길이가 있는 칸으로 보고 건너뛰면, 진짜 크기를 지나 뒤에 숨긴 작은 크기를 읽게 된다."""
    big, small = jpeg(1500, 1200, quality=10), jpeg(8, 8)
    for marker in (0x00, 0x01, 0xD0, 0xD7):
        data = big[:2] + bytes([0xFF, marker]) + big[2:]
        jump = 4 + int.from_bytes(data[4:6], "big")  # 다음 칸의 앞 두 바이트를 길이로 읽었을 때 닿는 자리
        assert len(data) < jump and jpeg_size(data.ljust(jump, b"\0") + small[small.index(b"\xff\xc0"):]) is None


def test_two_sizes_or_no_picture_is_none():
    big, small = jpeg(3000, 2000), jpeg(8, 8)
    def size_segment(data):
        at = data.index(b"\xff\xc0")
        return at, data[at:at + 2 + int.from_bytes(data[at + 2:at + 4], "big")]
    at, segment = size_segment(big)
    assert jpeg_size(big[:at] + size_segment(small)[1] + big[at:]) is None  # 크기 칸이 둘
    assert jpeg_size(big[:at + len(segment)]) is None  # 머리만 있고 그림이 없음


def test_other_formats_are_none():
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buffer, "PNG")
    assert jpeg_size(buffer.getvalue()) is None
    assert jpeg_size(b"") is None
