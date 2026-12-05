import asyncio
from starlette.requests import Request

from app.providers.console import ConsoleWhatsAppProvider
from app.providers.twilio import TwilioWhatsAppProvider


def _make_request(headers: list[tuple[bytes, bytes]], body: bytes) -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/webhooks/whatsapp",
        "headers": headers,
    }

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    return Request(scope, receive)


def test_twilio_parse_incoming_text_and_media():
    body = (
        b"From=whatsapp%3A%2B15551234567"
        b"&Body=What+is+the+policy%3F"
        b"&NumMedia=1"
        b"&MediaUrl0=https%3A%2F%2Fapi.twilio.com%2Fmedia%2F123"
        b"&MediaContentType0=application%2Fpdf"
    )
    req = _make_request(
        [(b"content-type", b"application/x-www-form-urlencoded")],
        body,
    )
    provider = TwilioWhatsAppProvider()
    msg = asyncio.run(provider.parse_incoming(req))

    assert msg.from_number == "whatsapp:+15551234567"
    assert msg.body == "What is the policy?"
    assert msg.media_url == "https://api.twilio.com/media/123"
    assert msg.media_mime == "application/pdf"
    assert msg.media_filename == "whatsapp_upload.pdf"


def test_console_provider_parses_json_and_records_send():
    req = _make_request(
        [(b"content-type", b"application/json")],
        b'{"from_number": "whatsapp:+15559999999", "body": "/list"}',
    )
    provider = ConsoleWhatsAppProvider()
    msg = asyncio.run(provider.parse_incoming(req))

    assert msg.from_number == "whatsapp:+15559999999"
    assert msg.body == "/list"

    provider.send(msg.from_number, "Ready, ask me anything.")
    assert provider.sent_messages == [("whatsapp:+15559999999", "Ready, ask me anything.")]

