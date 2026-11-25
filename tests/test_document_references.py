import pytest
from fastapi import HTTPException

from app.routers.documents_router import find_matching_pdf


def test_find_matching_pdf_uses_same_base_name(tmp_path):
    pdf = tmp_path / "purchase-guide.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")

    assert find_matching_pdf("purchase-guide.docx", tmp_path) == pdf.resolve()


def test_find_matching_pdf_rejects_path_traversal(tmp_path):
    with pytest.raises(HTTPException) as exc_info:
        find_matching_pdf("..\\outside.docx", tmp_path)

    assert exc_info.value.status_code == 404


def test_find_matching_pdf_reports_missing_and_ambiguous_references(tmp_path):
    with pytest.raises(HTTPException) as missing:
        find_matching_pdf("missing.docx", tmp_path)
    assert missing.value.status_code == 404

    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    (tmp_path / "one" / "guide.pdf").write_bytes(b"%PDF-1.4 one")
    (tmp_path / "two" / "guide.pdf").write_bytes(b"%PDF-1.4 two")
    with pytest.raises(HTTPException) as ambiguous:
        find_matching_pdf("guide.docx", tmp_path)
    assert ambiguous.value.status_code == 409
