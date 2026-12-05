import re
from dataclasses import dataclass
from functools import lru_cache

import docx
import pymupdf
import tiktoken

_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@lru_cache(maxsize=1)
def _get_encoding():
    try:
        return tiktoken.get_encoding("cl100k_base")
    except Exception:
        return None


@dataclass(frozen=True)
class PageText:
    page: int
    text: str


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    page: int
    text: str


def _clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_pdf(path: str, max_pages: int) -> tuple[list[PageText], int]:
    with pymupdf.open(path) as doc:
        total_pages = len(doc)
        if total_pages > max_pages:
            raise ValueError(f"Document exceeds maximum page limit ({max_pages} pages).")

        pages: list[PageText] = []
        for idx, page in enumerate(doc, start=1):
            cleaned = _clean_text(page.get_text("text"))
            if cleaned:
                pages.append(PageText(page=idx, text=cleaned))

    if not pages:
        raise ValueError("No extractable text found. Scanned PDFs are not supported.")
    return pages, total_pages


def _has_docx_page_break(element) -> bool:
    for br in element.iter(f"{_W_NS}br"):
        if br.get(f"{_W_NS}type") == "page":
            return True
    return any(True for _ in element.iter(f"{_W_NS}lastRenderedPageBreak"))


def _extract_docx(path: str, max_pages: int) -> tuple[list[PageText], int]:
    document = docx.Document(path)
    para_map = {p._element: p for p in document.paragraphs}
    table_map = {t._element: t for t in document.tables}

    pages_buf: dict[int, list[str]] = {}
    current_page = 1
    words_on_page = 0
    saw_explicit_break = False

    for child in document.element.body:
        block_text = ""
        has_break = False

        if child in para_map:
            para = para_map[child]
            has_break = _has_docx_page_break(child)
            block_text = para.text.strip()
        elif child in table_map:
            table = table_map[child]
            rows = [
                " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                for row in table.rows
            ]
            block_text = "\n".join(r for r in rows if r)

        if has_break:
            saw_explicit_break = True
            if pages_buf.get(current_page):
                current_page += 1
                words_on_page = 0

        if not block_text:
            continue

        if current_page > max_pages:
            raise ValueError(f"Document exceeds maximum page limit ({max_pages} pages).")

        pages_buf.setdefault(current_page, []).append(block_text)
        words_on_page += len(block_text.split())

        if not saw_explicit_break and words_on_page >= 450:
            current_page += 1
            words_on_page = 0

    pages = [
        PageText(page=p, text=_clean_text("\n\n".join(parts)))
        for p, parts in sorted(pages_buf.items())
        if _clean_text("\n\n".join(parts))
    ]
    if not pages:
        raise ValueError("Document contains no extractable text.")

    total_pages = max(p.page for p in pages)
    return pages, total_pages


def extract_pages(path: str, mime: str, max_pages: int) -> tuple[list[PageText], int]:
    if mime == "application/pdf":
        return _extract_pdf(path, max_pages)
    if mime == _DOCX_MIME:
        return _extract_docx(path, max_pages)
    raise ValueError(f"Unsupported MIME type: {mime}")


def _token_len(text: str) -> int:
    enc = _get_encoding()
    if enc is not None:
        return len(enc.encode(text))
    return max(1, len(text) // 4)


def _overlap_tail(text: str, overlap_tokens: int) -> str:
    if overlap_tokens <= 0:
        return ""
    enc = _get_encoding()
    if enc is not None:
        tokens = enc.encode(text)
        if len(tokens) <= overlap_tokens:
            return text
        tail = enc.decode(tokens[-overlap_tokens:])
    else:
        char_count = overlap_tokens * 4
        if len(text) <= char_count:
            return text
        tail = text[-char_count:]
    # Trim partial leading word so quotes never start mid-word
    space_idx = tail.find(" ")
    if space_idx != -1 and space_idx < len(tail) - 1:
        tail = tail[space_idx + 1 :]
    return tail.strip()


def _split_long_paragraph(paragraph: str, target_tokens: int, overlap_tokens: int) -> list[str]:
    enc = _get_encoding()
    if enc is not None:
        tokens = enc.encode(paragraph)
        if len(tokens) <= target_tokens:
            return [paragraph]
        step = max(1, target_tokens - overlap_tokens)
        pieces: list[str] = []
        for start in range(0, len(tokens), step):
            piece = enc.decode(tokens[start : start + target_tokens]).strip()
            if piece:
                pieces.append(piece)
            if start + target_tokens >= len(tokens):
                break
        return pieces

    char_target = target_tokens * 4
    char_step = max(1, (target_tokens - overlap_tokens) * 4)
    if len(paragraph) <= char_target:
        return [paragraph]
    return [
        paragraph[start : start + char_target].strip()
        for start in range(0, len(paragraph), char_step)
        if paragraph[start : start + char_target].strip()
    ]


def chunk_pages(
    pages: list[PageText],
    target_tokens: int = 800,
    overlap_tokens: int = 100,
) -> list[TextChunk]:
    chunks: list[TextChunk] = []
    chunk_index = 0

    for page_item in pages:
        paragraphs = [p.strip() for p in re.split(r"\n\n+", page_item.text) if p.strip()]
        expanded: list[str] = []
        for para in paragraphs:
            if _token_len(para) > target_tokens:
                expanded.extend(_split_long_paragraph(para, target_tokens, overlap_tokens))
            else:
                expanded.append(para)

        current = ""
        for para in expanded:
            candidate = f"{current}\n\n{para}" if current else para
            if _token_len(candidate) <= target_tokens:
                current = candidate
                continue

            if current:
                chunks.append(TextChunk(chunk_index=chunk_index, page=page_item.page, text=current))
                chunk_index += 1
                overlap = _overlap_tail(current, overlap_tokens)
                current = f"{overlap}\n\n{para}".strip() if overlap else para
                # If overlap + para slightly exceeds target_tokens, emit para cleanly without overlap
                if _token_len(current) > target_tokens:
                    current = para
            else:
                current = para

        if current:
            chunks.append(TextChunk(chunk_index=chunk_index, page=page_item.page, text=current))
            chunk_index += 1

    return chunks

