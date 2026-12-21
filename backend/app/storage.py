"""PDF validation and on-disk storage.

File paths are built only from server-generated IDs, never from the client's file name.
"""

import hashlib
from pathlib import Path

import pymupdf
from fastapi import HTTPException, UploadFile

from .config import get_settings
from .ingestion.pdf_lock import PDF_LOCK

CHUNK = 1024 * 1024


def document_path(user_id: str, document_id: str) -> Path:
    return get_settings().storage_dir / user_id / f"{document_id}.pdf"


def read_pdf(upload: UploadFile) -> tuple[bytes, str, int]:
    """Return (content, sha256, page_count), or raise an HTTPException explaining the rejection."""
    settings = get_settings()
    name = upload.filename or ""
    if not name.lower().endswith(".pdf"):
        raise HTTPException(415, "Only PDF files are accepted")

    limit = settings.max_upload_mb * 1024 * 1024
    data = bytearray()
    while chunk := upload.file.read(CHUNK):
        data.extend(chunk)
        if len(data) > limit:
            raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB")

    # The extension and content type are client-controlled, so check the bytes.
    if not data.startswith(b"%PDF-"):
        raise HTTPException(415, "File content is not a PDF")

    content = bytes(data)
    try:
        with PDF_LOCK, pymupdf.open(stream=content, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise HTTPException(422, "Password-protected PDFs are not supported")
            pages = pdf.page_count
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "The PDF is damaged and could not be opened") from exc

    if pages == 0:
        raise HTTPException(422, "The PDF has no pages")
    if pages > settings.max_pdf_pages:
        raise HTTPException(422, f"PDF has more than {settings.max_pdf_pages} pages")
    return content, hashlib.sha256(content).hexdigest(), pages
