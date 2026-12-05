import httpx
from fastapi import Request
from twilio.rest import Client

from app.core.config import get_settings
from app.providers.whatsapp_base import IncomingMessage

_MIME_TO_FILENAME = {
    "application/pdf": "whatsapp_upload.pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "whatsapp_upload.docx",
}


class TwilioWhatsAppProvider:
    async def verify(self, request: Request) -> bool:
        return True

    async def parse_incoming(self, request: Request) -> IncomingMessage:
        form = await request.form()
        from_number = str(form.get("From") or "").strip()
        body = str(form.get("Body") or "").strip()
        num_media = int(form.get("NumMedia") or 0)

        media_url = None
        media_mime = None
        media_filename = None
        if num_media > 0:
            media_url = str(form.get("MediaUrl0") or "").strip() or None
            media_mime = str(form.get("MediaContentType0") or "").strip() or None
            media_filename = _MIME_TO_FILENAME.get(media_mime or "", "whatsapp_upload.pdf")

        return IncomingMessage(
            from_number=from_number,
            body=body,
            media_url=media_url,
            media_mime=media_mime,
            media_filename=media_filename,
        )

    def download_media(self, msg: IncomingMessage) -> bytes:
        if not msg.media_url:
            raise ValueError("No media URL in message.")
        settings = get_settings()
        resp = httpx.get(
            msg.media_url,
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            follow_redirects=True,
            timeout=30.0,
        )
        resp.raise_for_status()
        return resp.content

    def send(self, to: str, text: str) -> None:
        settings = get_settings()
        client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
        # Split long replies safely under WhatsApp's 1600-character limit
        for i in range(0, max(1, len(text)), 1500):
            chunk = text[i : i + 1500]
            client.messages.create(
                from_=settings.twilio_whatsapp_from,
                to=to,
                body=chunk,
            )

