from dataclasses import dataclass
from typing import Protocol
from fastapi import Request


@dataclass(frozen=True)
class IncomingMessage:
    from_number: str
    body: str
    media_url: str | None = None
    media_mime: str | None = None
    media_filename: str | None = None


class WhatsAppProvider(Protocol):
    async def verify(self, request: Request) -> bool: ...
    async def parse_incoming(self, request: Request) -> IncomingMessage: ...
    def download_media(self, msg: IncomingMessage) -> bytes: ...
    def send(self, to: str, text: str) -> None: ...

