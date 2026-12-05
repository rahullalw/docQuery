import uuid
from pathlib import Path
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.llm import embed_texts
from app.db import SessionLocal
from app.models import Chunk, Document
from app.services.chunking import chunk_pages, extract_pages

ALLOWED_MIME = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class UploadTooLargeError(ValueError):
    """Raised when an uploaded file exceeds MAX_UPLOAD_MB."""


def create_document_record(db: Session, filename: str, data: bytes) -> Document:
    """Validate extension + size, save to UPLOAD_DIR, and insert a processing Document row."""
    settings = get_settings()
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_MIME:
        raise ValueError("Unsupported file type. Only .pdf and .docx are allowed.")
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise UploadTooLargeError(f"File exceeds {settings.max_upload_mb} MB limit.")

    storage_path = settings.upload_dir / f"{uuid.uuid4()}{ext}"
    storage_path.write_bytes(data)

    doc = Document(
        filename=Path(filename).name,
        mime=ALLOWED_MIME[ext],
        storage_path=str(storage_path),
        status="processing",
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def ingest_document(document_id: uuid.UUID) -> None:
    """Extract text, chunk, embed, and persist chunks for a Document."""
    settings = get_settings()
    with SessionLocal() as db:
        doc = db.get(Document, document_id)
        if not doc:
            return
        try:
            pages, total_pages = extract_pages(doc.storage_path, doc.mime, settings.max_pages)
            chunks = chunk_pages(pages, target_tokens=800, overlap_tokens=100)
            if not chunks:
                raise ValueError("No text chunks could be created from document.")

            embeddings = embed_texts([c.text for c in chunks], batch_size=64)

            db.bulk_save_objects(
                [
                    Chunk(
                        document_id=doc.id,
                        chunk_index=c.chunk_index,
                        page=c.page,
                        text=c.text,
                        embedding=emb,
                    )
                    for c, emb in zip(chunks, embeddings, strict=True)
                ]
            )
            doc.page_count = total_pages
            doc.status = "ready"
            doc.error = None
            db.commit()
        except Exception as exc:
            db.rollback()
            doc = db.get(Document, document_id)
            if doc:
                doc.status = "failed"
                doc.error = str(exc)[:500]
                db.commit()

