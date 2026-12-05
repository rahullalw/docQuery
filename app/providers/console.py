from pathlib import Path
from fastapi import Request

from app.providers.whatsapp_base import IncomingMessage


class ConsoleWhatsAppProvider:
    def __init__(self) -> None:
        self.sent_messages: list[tuple[str, str]] = []

    async def verify(self, request: Request) -> bool:
        return True

    async def parse_incoming(self, request: Request) -> IncomingMessage:
        payload = await request.json()
        return IncomingMessage(
            from_number=str(payload.get("from_number") or "whatsapp:+15550000000").strip(),
            body=str(payload.get("body") or "").strip(),
            media_url=payload.get("media_url"),
            media_mime=payload.get("media_mime"),
            media_filename=payload.get("media_filename"),
        )

    def download_media(self, msg: IncomingMessage) -> bytes:
        if not msg.media_url:
            raise ValueError("No media path provided.")
        return Path(msg.media_url).read_bytes()

    def send(self, to: str, text: str) -> None:
        self.sent_messages.append((to, text))
        print(f"[WhatsApp -> {to}]\n{text}\n")

