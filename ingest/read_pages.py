"""읽은 글 끼워 넣기(사진으로 묻기 1단계, 설계 5-1): PDF에서 글자가 나오지 않는 쪽을 따로 읽은 글로 바꾼다.

읽은 글은 설명서 본문이라 git 밖(data/read_pages/)에 두고, 저장소에는 쪽마다 SHA-256(data/read_pages.json)만 둔다.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # ingest.load가 이 파일을 쓰므로 거기서 가져오지 않는다(순환)
READ_DIR = ROOT / "data" / "read_pages"
MANIFEST = ROOT / "data" / "read_pages.json"
NO_TEXT = "[글자 없음]"  # 요청문 read_page_v1.txt 규칙 11


def page_path(doc_id: str, page: int, read_dir: Path | None = None) -> Path:
    return (read_dir or READ_DIR) / doc_id / f"{page:03d}.txt"


def _read(doc_id: str, page: int, read_dir: Path | None) -> bytes:
    try:
        return page_path(doc_id, page, read_dir).read_bytes()
    except FileNotFoundError:
        raise ValueError(f"읽은 글 파일이 없음: {doc_id} {page}쪽") from None


def overlay(doc_id: str, pages: list[tuple[int, str]], *, read_dir: Path | None = None,
            manifest: Path | None = None) -> list[tuple[int, str]]:
    """목록에 있는 쪽만 읽은 글로 바꾼다. 파일이 없거나 해시가 다르면 PDF 글로 넘어가지 않고 멈춘다."""
    listed = json.loads((manifest or MANIFEST).read_text(encoding="utf-8")).get(doc_id, {})
    outside = sorted(set(map(int, listed)) - {page for page, _ in pages})
    if outside:
        raise ValueError(f"PDF에 없는 쪽이 목록에 있음: {doc_id} {', '.join(map(str, outside))}쪽")
    result = []
    for page, text in pages:
        if str(page) in listed:
            data = _read(doc_id, page, read_dir)
            if hashlib.sha256(data).hexdigest() != listed[str(page)]:
                raise ValueError(f"읽은 글이 목록의 해시와 다름: {doc_id} {page}쪽")
            text = data.decode("utf-8-sig")
            if text.strip() == NO_TEXT:
                text = ""
        result.append((page, text))
    return result


def write_manifest(doc_id: str, pages: list[int], *, read_dir: Path | None = None,
                   manifest: Path | None = None) -> dict[str, str]:
    """그 문서의 쪽 해시를 목록에 적고 그 문서의 줄 전체를 돌려준다. 먼저 적은 다른 쪽과 다른 문서는 그대로 둔다."""
    path = manifest or MANIFEST
    saved = json.loads(path.read_text(encoding="utf-8"))
    entry = saved.get(doc_id, {}) | {str(p): hashlib.sha256(_read(doc_id, p, read_dir)).hexdigest() for p in pages}
    saved[doc_id] = dict(sorted(entry.items(), key=lambda item: int(item[0])))
    path.write_text(json.dumps(saved, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return saved[doc_id]
