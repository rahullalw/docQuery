import json

from app.services.answer import NOT_FOUND_REPLY, verify_citations
from app.services.retrieval import RetrievedChunk


def _chunks() -> dict[int, RetrievedChunk]:
    return {
        12: RetrievedChunk(
            chunk_id=12,
            chunk_index=0,
            page=4,
            text="Customer refunds are accepted within\n30 days of purchase with a receipt.",
        )
    }


def test_verify_citations_keeps_valid_quote_and_uses_db_page():
    raw = json.dumps(
        {
            "answerable": True,
            "answer": "The refund window is 30 days.",
            "citations": [
                {"chunk_id": 12, "page": 999, "quote": "refunds are accepted within 30 days"}
            ],
        }
    )

    answerable, answer_text, citations = verify_citations(raw, _chunks())

    assert answerable is True
    assert answer_text == "The refund window is 30 days."
    assert len(citations) == 1
    assert citations[0].chunk_id == 12
    assert citations[0].page == 4


def test_verify_citations_strips_code_fence():
    raw = """```json
    {
      "answerable": true,
      "answer": "30 days.",
      "citations": [{"chunk_id": 12, "page": 4, "quote": "30 days of purchase"}]
    }
    ```"""

    answerable, answer_text, citations = verify_citations(raw, _chunks())

    assert answerable is True
    assert answer_text == "30 days."
    assert len(citations) == 1


def test_verify_citations_drops_hallucinated_quote_and_falls_back():
    raw = json.dumps(
        {
            "answerable": True,
            "answer": "The refund window is 60 days.",
            "citations": [
                {"chunk_id": 12, "page": 4, "quote": "refunds are accepted within 60 days"}
            ],
        }
    )

    answerable, answer_text, citations = verify_citations(raw, _chunks())

    assert answerable is False
    assert answer_text == NOT_FOUND_REPLY
    assert citations == []


def test_verify_citations_handles_malformed_json():
    answerable, answer_text, citations = verify_citations("not-json{", _chunks())

    assert answerable is False
    assert answer_text == NOT_FOUND_REPLY
    assert citations == []

