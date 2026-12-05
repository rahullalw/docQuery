from pathlib import Path
import pymupdf
import pytest

from app.services.chunking import PageText, chunk_pages, extract_pages


def test_chunk_pages_preserves_page_and_overlap():
    # Create >1200 tokens on page 1 across paragraphs so it splits into >=2 chunks regardless of tokenizer
    para = " ".join(["refund"] * 400)
    page1_text = "\n\n".join([para, para, para])
    pages = [
        PageText(page=1, text=page1_text),
        PageText(page=2, text="Second page short text."),
    ]

    chunks = chunk_pages(pages, target_tokens=800, overlap_tokens=100)

    assert len(chunks) >= 3
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert chunks[0].page == 1
    assert chunks[1].page == 1
    assert chunks[-1].page == 2
    assert chunks[-1].text == "Second page short text."


def test_extract_pdf_rejects_empty_scanned_pdf(tmp_path: Path):
    pdf_path = tmp_path / "blank.pdf"
    doc = pymupdf.open()
    doc.new_page()  # blank page, no text layer
    doc.save(pdf_path)
    doc.close()

    with pytest.raises(ValueError, match="Scanned PDFs"):
        extract_pages(str(pdf_path), "application/pdf", max_pages=300)


def test_extract_pdf_enforces_max_pages(tmp_path: Path):
    pdf_path = tmp_path / "many.pdf"
    doc = pymupdf.open()
    for i in range(4):
        page = doc.new_page()
        page.insert_text((72, 72), f"Page {i + 1} content")
    doc.save(pdf_path)
    doc.close()

    with pytest.raises(ValueError, match="maximum page limit"):
        extract_pages(str(pdf_path), "application/pdf", max_pages=3)


def test_extract_pdf_extracts_text_and_page_numbers(tmp_path: Path):
    pdf_path = tmp_path / "sample.pdf"
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 72), "Refunds are accepted within 30 days.")
    p2 = doc.new_page()
    p2.insert_text((72, 72), "Contact support@example.com for help.")
    doc.save(pdf_path)
    doc.close()

    pages, total_pages = extract_pages(str(pdf_path), "application/pdf", max_pages=300)

    assert total_pages == 2
    assert len(pages) == 2
    assert pages[0].page == 1
    assert "30 days" in pages[0].text
    assert pages[1].page == 2
    assert "support@example.com" in pages[1].text

