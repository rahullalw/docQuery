import argparse
import os
from pathlib import Path

os.environ.setdefault("WHATSAPP_PROVIDER", "console")

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline WhatsApp simulator for DocQuery")
    parser.add_argument("--file", type=Path, help="Path to a local PDF or DOCX to upload")
    parser.add_argument("--ask", type=str, help="Question or command (/list, /use 1, /new) to send")
    parser.add_argument("--from", dest="from_number", default="whatsapp:+15550000000", help="Sender phone")
    args = parser.parse_args()

    client = TestClient(app)

    if args.file:
        ext = args.file.suffix.lower()
        mime = (
            "application/pdf"
            if ext == ".pdf"
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        resp = client.post(
            "/webhooks/whatsapp",
            json={
                "from_number": args.from_number,
                "body": "",
                "media_url": str(args.file.resolve()),
                "media_mime": mime,
                "media_filename": args.file.name,
            },
        )
        resp.raise_for_status()

    if args.ask:
        resp = client.post(
            "/webhooks/whatsapp",
            json={
                "from_number": args.from_number,
                "body": args.ask,
            },
        )
        resp.raise_for_status()


if __name__ == "__main__":
    main()

