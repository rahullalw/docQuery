from pathlib import Path
import pytest

from app.core.config import get_settings
from app.services.ingest import UploadTooLargeError, create_document_record


class _FakeDB:
    def __init__(self):
        self.added = []
        self.committed = False
        self.refreshed = False

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.committed = True

    def refresh(self, obj):
        self.refreshed = True


def test_create_document_record_rejects_bad_extension():
    db = _FakeDB()
    with pytest.raises(ValueError, match="Unsupported file type"):
        create_document_record(db, "notes.txt", b"hello")


def test_create_document_record_rejects_empty_file():
    db = _FakeDB()
    with pytest.raises(ValueError, match="empty"):
        create_document_record(db, "empty.pdf", b"")


def test_create_document_record_rejects_oversized_file(monkeypatch):
    monkeypatch.setenv("MAX_UPLOAD_MB", "1")
    get_settings.cache_clear()
    try:
        db = _FakeDB()
        with pytest.raises(UploadTooLargeError, match="1 MB"):
            create_document_record(db, "big.pdf", b"x" * (1024 * 1024 + 1))
    finally:
        get_settings.cache_clear()


def test_create_document_record_saves_file_and_sets_processing(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path))
    get_settings.cache_clear()
    try:
        db = _FakeDB()
        doc = create_document_record(db, "policy.pdf", b"%PDF-1.4 fake")

        assert doc.filename == "policy.pdf"
        assert doc.mime == "application/pdf"
        assert doc.status == "processing"
        assert Path(doc.storage_path).exists()
        assert Path(doc.storage_path).read_bytes() == b"%PDF-1.4 fake"
        assert db.committed is True
        assert db.refreshed is True
    finally:
        get_settings.cache_clear()

