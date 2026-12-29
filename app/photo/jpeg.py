"""JPEG 머리에서 너비와 높이만 읽는다. 그림을 풀지 않으므로 큰 그림을 보내도 메모리를 쓰지 않고, 새 의존성도 없다."""

_SIZE_MARKERS = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}  # 크기가 적힌 칸(SOF). C4 · C8 · CC는 다른 칸


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """(너비, 높이). JPEG가 아니거나 머리가 깨졌으면 None."""
    if data[:2] != b"\xff\xd8":
        return None
    at = 2
    while at + 9 <= len(data) and data[at] == 0xFF:
        marker = data[at + 1]
        if marker == 0xFF:  # 칸 사이를 채우는 바이트
            at += 1
            continue
        if marker in _SIZE_MARKERS:
            height, width = int.from_bytes(data[at + 5:at + 7], "big"), int.from_bytes(data[at + 7:at + 9], "big")
            return (width, height) if width and height else None
        length = int.from_bytes(data[at + 2:at + 4], "big")
        if length < 2 or marker == 0xDA:  # 깨진 칸이거나, 크기 없이 그림이 시작됨
            return None
        at += 2 + length
    return None
