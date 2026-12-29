"""JPEG 머리에서 너비와 높이만 읽는다. 그림을 풀지 않으므로 큰 그림을 보내도 메모리를 쓰지 않고, 새 의존성도 없다."""

_SIZE_MARKERS = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}  # 크기가 적힌 칸(SOF). C4 · C8 · CC는 다른 칸
_OTHER_MARKERS = {0xC4, 0xCC, 0xDB, 0xDD, 0xFE, *range(0xE0, 0xF0)}  # 그림 앞에 올 수 있는, 길이가 적힌 다른 칸


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """(너비, 높이). JPEG가 아니거나 머리가 깨졌으면 None.
    길이가 없는 칸이나 둘째 크기 칸으로 진짜 크기를 숨길 수 있어, 아는 칸만 지나고 그림이 시작될 때까지 크기 칸이 하나일 때만 돌려준다."""
    if data[:2] != b"\xff\xd8":
        return None
    at, size = 2, None
    while at + 4 <= len(data) and data[at] == 0xFF:
        marker = data[at + 1]
        if marker == 0xFF:  # 칸 사이를 채우는 바이트
            at += 1
            continue
        if marker == 0xDA:  # 그림이 시작됨
            return size
        length = int.from_bytes(data[at + 2:at + 4], "big")
        if marker in _SIZE_MARKERS and size is None:
            height, width = int.from_bytes(data[at + 5:at + 7], "big"), int.from_bytes(data[at + 7:at + 9], "big")
            if not (width and height):
                return None
            size = width, height
        elif marker not in _OTHER_MARKERS:
            return None
        if length < 2:
            return None
        at += 2 + length
    return None
