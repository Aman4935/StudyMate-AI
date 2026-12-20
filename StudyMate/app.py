"""StudyMate desktop web app. Start with python app.py after installing requirements."""

from __future__ import annotations

import json
import os
import shutil
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from studymate import models, practice, storage
from studymate.documents import MAX_BYTES
from studymate.search import get_index
from studymate.storage import DEMO, ROOT, connect


@asynccontextmanager
async def lifespan(app):
    storage.initialize()
    yield


app = FastAPI(title="StudyMate", version="2.0", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=[
    "localhost",
    "127.0.0.1",
    "studymate-ai-t68t.onrender.com"
])


@app.middleware("http")
async def local_only(request, call_next):
    if request.method not in {"GET", "HEAD"} and (
        request.headers.get("x-studymate") != "local"
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({"detail": "Open StudyMate in its own browser tab."}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store"
    if request.url.path == "/":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; object-src 'none'; style-src 'self' 'unsafe-inline'"
        )
    return response


@app.exception_handler(ValueError)
async def bad_input(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=400)


class Scope(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=100)

    @property
    def key(self):
        return tuple(sorted(set(self.ids)))

    @property
    def scope(self):
        return ",".join(self.key)


class Question(Scope):
    question: str = Field(min_length=1, max_length=800)
    semantic: bool = False
    generate: bool = False


class Summary(Scope):
    limit: int = Field(default=8, ge=1, le=30)


class Session(Scope):
    mode: Literal["quiz", "flash"]
    limit: int = Field(default=5, ge=1, le=20)
    focus: tuple[str, str] | None = None
    due: bool = False


class Attempt(BaseModel):
    token: str
    answer: str = Field(default="", max_length=500)
    rating: bool | None = None
    seconds: float = Field(default=0, ge=0, le=86400)


@app.get("/")
def home():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/api/sources")
def sources():
    with connect() as db:
        docs = [
            dict(row)
            for row in db.execute(
                "SELECT id,name,total,readable,demo FROM documents ORDER BY created DESC"
            )
        ]
    return {"docs": docs, "ocr": bool(shutil.which("tesseract"))}


@app.get("/api/models")
def list_models():
    return models.available()


@app.get("/api/sample")
def sample():
    return FileResponse(DEMO, filename=DEMO.name)


@app.post("/api/sample")
def restore():
    with connect() as db:
        return storage.add_document(db, DEMO.name, DEMO.read_bytes(), demo=True)


@app.post("/api/upload")
def upload(file: Annotated[UploadFile, File()], ocr: Annotated[bool, Form()] = False):
    name = Path((file.filename or "").replace("\\", "/")).name[:200]
    try:
        with connect() as db:
            return storage.add_document(db, name, file.file.read(MAX_BYTES + 1), ocr)
    except ValueError:
        raise
    except Exception as exc:
        raise HTTPException(
            400, "Unable to read that file. Check its format or export a fresh copy."
        ) from exc


@app.delete("/api/sources/{key}")
def remove(key: str):
    with connect() as db:
        if not db.execute("DELETE FROM documents WHERE id=?", (key,)).rowcount:
            raise HTTPException(404, "Source already removed.")
        db.execute("DELETE FROM history WHERE instr(','||scope||',', ','||?||',') > 0", (key,))
    get_index.cache_clear()
    return {"removed": True}


@app.get("/api/sources/{key}/{number}")
def read_page(key: str, number: int):
    with connect() as db:
        pages = storage.load_pages(db, [key])
    p = next((i for i, page in enumerate(pages) if page["page"] == number), 0)
    return dict(
        pages[p],
        previous=pages[p - 1]["page"] if p else None,
        next=pages[p + 1]["page"] if p + 1 < len(pages) else None,
    )


@app.post("/api/workspace")
def workspace(body: Scope):
    index = get_index(body.key)
    with connect() as db:
        history = [
            {"id": r["id"], "question": r["question"], "response": json.loads(r["response"])}
            for r in db.execute(
                "SELECT * FROM history WHERE scope=? ORDER BY id DESC LIMIT 12", (body.scope,)
            )
        ]
        stats = practice.overview(db, body.key)
    return {"prompts": index.prompts(), "stats": stats, "history": history}


@app.post("/api/ask")
def ask(body: Question):
    prompt = body.question.strip()
    if not prompt:
        raise ValueError("Type a question first.")
    result = get_index(body.key).answer(prompt, body.semantic, body.generate)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for doc in body.key:
            if not db.execute("SELECT 1 FROM documents WHERE id=?", (doc,)).fetchone():
                raise ValueError("A source changed. Reload the workspace.")
        key = db.execute(
            "INSERT INTO history(scope,question,response,stamp) VALUES(?,?,?,?)",
            (body.scope, prompt, json.dumps(result), time.time()),
        ).lastrowid
        db.execute(
            "DELETE FROM history WHERE id NOT IN (SELECT id FROM history ORDER BY id DESC LIMIT 100)"
        )
    return {"id": key, "question": prompt, "response": result}


@app.post("/api/clear")
def clear(body: Scope):
    with connect() as db:
        db.execute("DELETE FROM history WHERE scope=?", (body.scope,))
    return {"cleared": True}


@app.post("/api/guide")
def guide(body: Summary):
    return get_index(body.key).guide(body.limit)


@app.post("/api/practice")
def start_practice(body: Session):
    index = get_index(body.key)
    with connect() as db:
        return practice.deal(db, body.key, index, body.mode, body.limit, body.focus, body.due)


@app.post("/api/grade")
def grade(body: Attempt):
    with connect() as db:
        return practice.grade(db, body.token, body.answer, body.rating, body.seconds)


app.mount("/web", StaticFiles(directory=ROOT / "web"), name="web")


if __name__ == "__main__":
    import threading
    import webbrowser

    import uvicorn

    port = int(os.getenv("STUDYMATE_PORT", "8765"))
    print(f"Open http://127.0.0.1:{port} in your browser.", flush=True)
    if os.getenv("STUDYMATE_BROWSER", "1") != "0":
        threading.Timer(1.8, webbrowser.open, args=[f"http://127.0.0.1:{port}"]).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
