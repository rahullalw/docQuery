import json
import uuid
from dataclasses import asdict, dataclass
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.llm import chat_completion
from app.models import Conversation, Document, Message
from app.services.rerank import rerank_chunks
from app.services.retrieval import RetrievedChunk, hybrid_search

NOT_FOUND_REPLY = "I couldn't find this in the document."

_REWRITE_SYSTEM_PROMPT = (
    "Rewrite the user's follow-up question into a standalone question using the conversation history. "
    "Return ONLY the rewritten question. If it is already standalone, return it unchanged."
)

_ANSWER_SYSTEM_PROMPT = """Answer the user's question using ONLY the provided document chunks.
Return a single JSON object with this exact schema:
{
  "answerable": true | false,
  "answer": "Concise factual answer.",
  "citations": [
    { "chunk_id": <int>, "page": <int or null>, "quote": "<exact verbatim substring from that chunk>" }
  ]
}

Rules:
1. If the chunks do not contain the answer, return {"answerable": false, "answer": "I couldn't find this in the document.", "citations": []}.
2. Every "quote" must be copied verbatim from the cited chunk's text.
3. Do not invent facts or citations outside the provided chunks."""


@dataclass(frozen=True)
class Citation:
    chunk_id: int
    page: int | None
    quote: str


@dataclass(frozen=True)
class AnswerResult:
    conversation_id: uuid.UUID
    answerable: bool
    answer: str
    citations: list[Citation]


def _normalize_ws(text: str) -> str:
    return " ".join(text.split())


def _strip_code_fence(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    return text


def verify_citations(
    raw_json: str,
    chunks_by_id: dict[int, RetrievedChunk],
) -> tuple[bool, str, list[Citation]]:
    """Parse LLM JSON output and keep only citations whose quote appears in the cited chunk."""
    try:
        payload = json.loads(_strip_code_fence(raw_json))
    except json.JSONDecodeError:
        return False, NOT_FOUND_REPLY, []

    if not isinstance(payload, dict) or not payload.get("answerable"):
        return False, NOT_FOUND_REPLY, []

    verified: list[Citation] = []
    for item in payload.get("citations") or []:
        if not isinstance(item, dict):
            continue
        cid = item.get("chunk_id")
        quote = (item.get("quote") or "").strip()
        chunk = chunks_by_id.get(cid)
        if not chunk or not quote:
            continue
        if quote in chunk.text or _normalize_ws(quote) in _normalize_ws(chunk.text):
            verified.append(Citation(chunk_id=chunk.chunk_id, page=chunk.page, quote=quote))

    if not verified:
        return False, NOT_FOUND_REPLY, []

    answer_text = (payload.get("answer") or "").strip()
    if not answer_text:
        return False, NOT_FOUND_REPLY, []

    return True, answer_text, verified


def _resolve_conversation(
    db: Session,
    document_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    channel: str,
    external_id: str | None,
) -> Conversation:
    if conversation_id is not None:
        conv = db.get(Conversation, conversation_id)
        if not conv or conv.document_id != document_id:
            raise ValueError("Conversation not found for this document.")
        return conv

    query = db.query(Conversation).filter(
        Conversation.document_id == document_id,
        Conversation.channel == channel,
    )
    if channel == "whatsapp":
        query = query.filter(Conversation.external_id == external_id)

    conv = query.order_by(Conversation.created_at.desc()).first()
    if conv:
        return conv

    conv = Conversation(document_id=document_id, channel=channel, external_id=external_id)
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def _rewrite_question(question: str, history: list[Message]) -> str:
    if not history:
        return question.strip()

    msgs: list[dict[str, str]] = [{"role": "system", "content": _REWRITE_SYSTEM_PROMPT}]
    for msg in history:
        msgs.append({"role": msg.role, "content": msg.content})
    msgs.append({"role": "user", "content": f"Follow-up question: {question.strip()}"})

    rewritten = chat_completion(msgs, temperature=0.0).strip()
    return rewritten or question.strip()


def _persist_and_return(
    db: Session,
    conversation_id: uuid.UUID,
    question: str,
    *,
    answerable: bool,
    answer_text: str,
    citations: list[Citation],
) -> AnswerResult:
    db.add(Message(conversation_id=conversation_id, role="user", content=question, citations=None))
    db.add(
        Message(
            conversation_id=conversation_id,
            role="assistant",
            content=answer_text,
            citations=[asdict(c) for c in citations],
        )
    )
    db.commit()
    return AnswerResult(
        conversation_id=conversation_id,
        answerable=answerable,
        answer=answer_text,
        citations=citations,
    )


def answer(
    db: Session,
    document_id: uuid.UUID,
    question: str,
    *,
    conversation_id: uuid.UUID | None = None,
    channel: str = "web",
    external_id: str | None = None,
) -> AnswerResult:
    """Channel-agnostic RAG Q&A with hybrid retrieval, reranking, not-found gate, and citations."""
    doc = db.get(Document, document_id)
    if not doc:
        raise ValueError("Document not found.")
    if doc.status != "ready":
        raise ValueError(f"Document is not ready (status={doc.status}).")

    conv = _resolve_conversation(db, document_id, conversation_id, channel, external_id)
    recent_desc = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.id.desc())
        .limit(6)
        .all()
    )
    history = list(reversed(recent_desc))

    standalone_query = _rewrite_question(question, history)
    candidates = hybrid_search(db, document_id, standalone_query)
    top_chunks = rerank_chunks(standalone_query, candidates)

    settings = get_settings()
    best_score = top_chunks[0].rerank_score if top_chunks else 0.0
    if best_score < settings.not_found_threshold:
        return _persist_and_return(
            db,
            conv.id,
            question,
            answerable=False,
            answer_text=NOT_FOUND_REPLY,
            citations=[],
        )

    chunks_block = "\n\n".join(
        f"[CHUNK id={c.chunk_id} page={c.page}]\n{c.text}\n[/CHUNK]"
        for c in top_chunks
    )
    raw_json = chat_completion(
        [
            {"role": "system", "content": _ANSWER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Document chunks:\n{chunks_block}\n\nQuestion: {standalone_query}",
            },
        ],
        json_mode=True,
        temperature=0.0,
    )

    chunks_by_id = {c.chunk_id: c for c in top_chunks}
    answerable, answer_text, verified = verify_citations(raw_json, chunks_by_id)

    return _persist_and_return(
        db,
        conv.id,
        question,
        answerable=answerable,
        answer_text=answer_text,
        citations=verified,
    )

