from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import text

from ..auth.jwt import get_current_user
from ..auth.models import User
from ..auth.rbac import can_user_read
from ..services.database import get_engine

router = APIRouter(prefix="/documents", tags=["documents"])
MANUALS_DIR = Path(__file__).resolve().parents[2] / "manuals"


def find_matching_pdf(source_filename: str, manuals_dir: Path = MANUALS_DIR) -> Path:
    source = Path(source_filename)
    if (
        source.name != source_filename
        or "/" in source_filename
        or "\\" in source_filename
        or source.suffix.casefold() != ".docx"
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="PDF reference not found.")

    manuals_root = manuals_dir.resolve()
    matches = [
        path.resolve()
        for path in manuals_root.rglob("*.pdf")
        if path.is_file()
        and path.stem.casefold() == source.stem.casefold()
        and path.resolve().is_relative_to(manuals_root)
    ]
    if not matches:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="PDF reference not found.")
    if len(matches) > 1:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Multiple PDFs match this source; make the PDF filenames unique.",
        )
    return matches[0]


@router.get("/{source_filename}/pdf", response_class=FileResponse)
def download_reference_pdf(
    source_filename: str,
    user: User = Depends(get_current_user),
) -> FileResponse:
    statement = text("""
        SELECT authority_level
        FROM document_chunks
        WHERE source = :source
          AND authority_level >= :user_authority_level
    """)
    with get_engine().connect() as connection:
        levels = connection.execute(
            statement,
            {"source": source_filename, "user_authority_level": user.authority_level},
        ).scalars().all()

    if not any(can_user_read(user, {"authority_level": level}) for level in levels):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="PDF reference not found.")

    pdf_path = find_matching_pdf(source_filename)
    return FileResponse(pdf_path, media_type="application/pdf", filename=pdf_path.name)
