from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api import chat, documents, whatsapp
from app.core.config import get_settings
from app.db import SessionLocal


@asynccontextmanager
async def lifespan(_app: FastAPI):
    get_settings().upload_dir.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="DocQuery", version="0.1.0", lifespan=lifespan)

app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(whatsapp.router)


@app.get("/health")
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok"}


WEB_DIR = Path(__file__).resolve().parent.parent / "web"
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB_DIR / "index.html")

