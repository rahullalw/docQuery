import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Conversation, Document, Message
from app.services.answer import answer

router = APIRouter(prefix="/documents", tags=["chat"])


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    conversation_id: uuid.UUID | None = None


class CitationOut(BaseModel):
    chunk_id: int
    page: int | None
    quote: str


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    answerable: bool
    answer: str
    citations: list[CitationOut]


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    citations: list[CitationOut] | None
    created_at: datetime

    model_config = {"from_attributes": True}


class MessagesResponse(BaseModel):
    conversation_id: uuid.UUID | None
    messages: list[MessageOut]


@router.post("/{document_id}/chat", response_model=ChatResponse)
def chat_with_document(
    document_id: uuid.UUID,
    body: ChatRequest,
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if doc.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Document is not ready (status={doc.status}).",
        )

    try:
        res = answer(
            db,
            document_id=document_id,
            question=body.question,
            conversation_id=body.conversation_id,
            channel="web",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return ChatResponse(
        conversation_id=res.conversation_id,
        answerable=res.answerable,
        answer=res.answer,
        citations=[CitationOut(chunk_id=c.chunk_id, page=c.page, quote=c.quote) for c in res.citations],
    )


@router.get("/{document_id}/messages", response_model=MessagesResponse)
def get_messages(
    document_id: uuid.UUID,
    conversation_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    if conversation_id is not None:
        conv = db.get(Conversation, conversation_id)
        if not conv or conv.document_id != document_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    else:
        conv = (
            db.query(Conversation)
            .filter(Conversation.document_id == document_id, Conversation.channel == "web")
            .order_by(Conversation.created_at.desc())
            .first()
        )

    if not conv:
        return MessagesResponse(conversation_id=None, messages=[])

    rows = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.id.asc())
        .all()
    )
    return MessagesResponse(conversation_id=conv.id, messages=rows)

