from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.db import SessionLocal, get_db
from app.models import Conversation, Document
from app.providers import get_whatsapp_provider
from app.providers.whatsapp_base import IncomingMessage, WhatsAppProvider
from app.services.answer import answer
from app.services.ingest import create_document_record, ingest_document

router = APIRouter(prefix="/webhooks", tags=["whatsapp"])

_TWIML_EMPTY = Response(content="<Response/>", media_type="application/xml")


def _active_conversation(db: Session, from_number: str) -> Conversation | None:
    return (
        db.query(Conversation)
        .filter(Conversation.channel == "whatsapp", Conversation.external_id == from_number)
        .order_by(Conversation.created_at.desc())
        .first()
    )


def _handle_media(msg: IncomingMessage, provider: WhatsAppProvider) -> None:
    try:
        data = provider.download_media(msg)
        with SessionLocal() as db:
            doc = create_document_record(db, msg.media_filename or "whatsapp_upload.pdf", data)
        ingest_document(doc.id)

        with SessionLocal() as db:
            refreshed = db.get(Document, doc.id)
            if refreshed and refreshed.status == "ready":
                db.add(Conversation(document_id=refreshed.id, channel="whatsapp", external_id=msg.from_number))
                db.commit()
                provider.send(msg.from_number, f"Ready, ask me anything. (Loaded: {refreshed.filename})")
            else:
                err = refreshed.error if refreshed else "Unknown ingestion error"
                provider.send(msg.from_number, f"Could not process document: {err}")
    except Exception as exc:
        provider.send(msg.from_number, f"Could not process document: {exc}")


def _handle_question(msg: IncomingMessage, provider: WhatsAppProvider) -> None:
    with SessionLocal() as db:
        active = _active_conversation(db, msg.from_number)
        if not active:
            provider.send(msg.from_number, "Send a PDF or DOCX first, or use /list.")
            return

        doc = db.get(Document, active.document_id)
        if not doc:
            provider.send(msg.from_number, "Active document was deleted. Use /list or upload a new file.")
            return
        if doc.status == "processing":
            provider.send(msg.from_number, f"Still processing '{doc.filename}'. Please try again in a moment.")
            return
        if doc.status == "failed":
            provider.send(msg.from_number, f"Document '{doc.filename}' failed: {doc.error}")
            return

        res = answer(
            db,
            active.document_id,
            msg.body,
            conversation_id=active.id,
            channel="whatsapp",
            external_id=msg.from_number,
        )

    reply = res.answer
    if res.citations:
        sources = "\n".join(
            f'- p.{c.page}: "{c.quote[:120]}"' if c.page else f'- "{c.quote[:120]}"'
            for c in res.citations
        )
        reply = f"{reply}\n\nSources:\n{sources}"
    provider.send(msg.from_number, reply)


def _handle_command(cmd: str, msg: IncomingMessage, db: Session, provider: WhatsAppProvider) -> None:
    lower = cmd.lower()
    if lower == "/list":
        docs = db.query(Document).order_by(Document.created_at.desc()).limit(10).all()
        if not docs:
            provider.send(msg.from_number, "No documents uploaded yet. Send a PDF or DOCX to begin.")
            return
        lines = [f"{idx}. {d.filename} ({d.status})" for idx, d in enumerate(docs, start=1)]
        provider.send(msg.from_number, "Documents:\n" + "\n".join(lines) + "\n\nReply /use <number> to switch.")
        return

    if lower.startswith("/use "):
        arg = cmd[5:].strip()
        if not arg.isdigit() or int(arg) < 1:
            provider.send(msg.from_number, "Usage: /use <number> (see /list).")
            return
        idx = int(arg)
        docs = db.query(Document).order_by(Document.created_at.desc()).limit(10).all()
        if idx > len(docs):
            provider.send(msg.from_number, f"Document #{idx} not found. Run /list to see available documents.")
            return
        chosen = docs[idx - 1]
        if chosen.status != "ready":
            provider.send(msg.from_number, f"'{chosen.filename}' is currently {chosen.status}.")
            return
        db.add(Conversation(document_id=chosen.id, channel="whatsapp", external_id=msg.from_number))
        db.commit()
        provider.send(msg.from_number, f"Switched to: {chosen.filename}")
        return

    if lower == "/new":
        active = _active_conversation(db, msg.from_number)
        if not active:
            provider.send(msg.from_number, "No active document. Send a PDF/DOCX or run /list.")
            return
        db.add(Conversation(document_id=active.document_id, channel="whatsapp", external_id=msg.from_number))
        db.commit()
        provider.send(msg.from_number, "Started a new conversation.")
        return

    provider.send(msg.from_number, "Unknown command. Available: /list, /use <n>, /new")


@router.post("/whatsapp")
async def whatsapp_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    provider = get_whatsapp_provider()
    if not await provider.verify(request):
        raise HTTPException(status_code=403, detail="Invalid webhook signature.")

    msg = await provider.parse_incoming(request)

    if msg.media_url:
        background_tasks.add_task(_handle_media, msg, provider)
        return _TWIML_EMPTY

    if msg.body.startswith("/"):
        _handle_command(msg.body, msg, db, provider)
        return _TWIML_EMPTY

    if msg.body:
        background_tasks.add_task(_handle_question, msg, provider)

    return _TWIML_EMPTY

