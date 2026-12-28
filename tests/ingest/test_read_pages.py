"""읽은 글 끼워 넣기(사진으로 묻기 1단계 Task 1). 글은 지어낸 짧은 글만 쓴다."""
import hashlib
import json

import pytest

from ingest.read_pages import overlay, page_path, write_manifest

DOC = "manual-x"


def _store(tmp_path, pages: dict[int, str], doc_id=DOC):
    """읽은 글 파일과 목록을 만들고 overlay·write_manifest에 줄 자리를 돌려준다."""
    for page, text in pages.items():
        path = page_path(doc_id, page, tmp_path / "read")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    where = {"read_dir": tmp_path / "read", "manifest": tmp_path / "read_pages.json"}
    if not where["manifest"].exists():
        where["manifest"].write_text("{}", encoding="utf-8")
    write_manifest(doc_id, list(pages), **where)
    return where


def test_page_path_is_three_digits(tmp_path):
    assert page_path(DOC, 7, tmp_path) == tmp_path / DOC / "007.txt"


def test_overlay_replaces_only_listed_pages(tmp_path):
    where = _store(tmp_path, {2: "읽은 글"})
    assert overlay(DOC, [(1, "가"), (2, "깨짐")], **where) == [(1, "가"), (2, "읽은 글")]


def test_document_without_manifest_is_unchanged(tmp_path):
    where = _store(tmp_path, {2: "읽은 글"}, doc_id="manual-other")
    pages = [(1, "가"), (2, "깨짐")]
    assert overlay(DOC, pages, **where) == pages


def test_missing_file_stops(tmp_path):
    where = _store(tmp_path, {2: "읽은 글"})
    page_path(DOC, 2, where["read_dir"]).unlink()
    with pytest.raises(ValueError) as e:
        overlay(DOC, [(1, "가"), (2, "깨짐")], **where)
    assert DOC in str(e.value) and "2쪽" in str(e.value) and "깨짐" not in str(e.value)


def test_changed_file_stops(tmp_path):
    where = _store(tmp_path, {2: "읽은 글"})
    page_path(DOC, 2, where["read_dir"]).write_bytes("읽은 굴".encode("utf-8"))
    with pytest.raises(ValueError) as e:
        overlay(DOC, [(1, "가"), (2, "깨짐")], **where)
    assert DOC in str(e.value) and "2쪽" in str(e.value)
    assert not any(t in str(e.value) for t in ("깨짐", "읽은 굴"))


def test_listed_page_outside_pdf_stops(tmp_path):
    where = _store(tmp_path, {2: "읽은 글", 9: "없는 쪽"})
    with pytest.raises(ValueError, match="9쪽"):
        overlay(DOC, [(1, "가"), (2, "깨짐")], **where)


def test_no_text_page_becomes_empty(tmp_path):
    where = _store(tmp_path, {1: "[글자 없음]\n", 2: "[글자 없음]이라는 말이 든 글"})
    assert overlay(DOC, [(1, "깨짐"), (2, "깨짐")], **where) == [(1, ""), (2, "[글자 없음]이라는 말이 든 글")]


def test_bom_is_not_part_of_the_text(tmp_path):
    where = _store(tmp_path, {1: "\ufeff[글자 없음]\n", 2: "\ufeff읽은 글"})  # 사람이 고쳐 저장할 때 붙을 수 있다
    assert overlay(DOC, [(1, "깨짐"), (2, "깨짐")], **where) == [(1, ""), (2, "읽은 글")]


def test_write_manifest_keeps_other_entries(tmp_path):
    where = _store(tmp_path, {10: "열", 2: "둘"}, doc_id="manual-other")
    _store(tmp_path, {80: "팔십"})
    page_path(DOC, 79, where["read_dir"]).write_bytes("칠십구".encode("utf-8"))
    out = write_manifest(DOC, [79], **where)  # 먼저 적은 80쪽도 남는다(빠지면 깨진 PDF 글이 조용히 돌아온다)
    sha = lambda t: hashlib.sha256(t.encode("utf-8")).hexdigest()
    saved = json.loads(where["manifest"].read_text(encoding="utf-8"))
    assert saved == {"manual-other": {"2": sha("둘"), "10": sha("열")}, DOC: {"79": sha("칠십구"), "80": sha("팔십")}}
    assert list(saved["manual-other"]) == ["2", "10"] and out == saved[DOC]


def test_write_manifest_missing_file_changes_nothing(tmp_path):
    where = _store(tmp_path, {2: "읽은 글"})
    before = where["manifest"].read_bytes()
    with pytest.raises(ValueError, match="3쪽"):
        write_manifest(DOC, [2, 3], **where)
    assert where["manifest"].read_bytes() == before


def test_defaults_are_read_when_called(monkeypatch, tmp_path):
    from ingest import read_pages
    where = _store(tmp_path, {2: "읽은 글"})
    monkeypatch.setattr(read_pages, "READ_DIR", where["read_dir"])
    monkeypatch.setattr(read_pages, "MANIFEST", where["manifest"])
    assert overlay(DOC, [(2, "깨짐")]) == [(2, "읽은 글")]
