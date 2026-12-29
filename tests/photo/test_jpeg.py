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


def test_other_formats_are_none():
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buffer, "PNG")
    assert jpeg_size(buffer.getvalue()) is None
    assert jpeg_size(b"") is None
