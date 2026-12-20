"""Local document extraction. Preserve physical page numbers even when a page is blank."""

from __future__ import annotations

import io
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from threading import Lock

from pypdf import PdfReader

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 350
MAX_CHARS = 1_000_000
PDF_LOCK = Lock()  # PDFium is not thread safe.


def scan(data: bytes, index: int) -> str:
    import pypdfium2 as pdfium

    if not shutil.which("tesseract"):
        raise ValueError("Install Tesseract and add it to PATH before enabling OCR.")
    with PDF_LOCK, pdfium.PdfDocument(data) as doc:
        page = doc[index]
        scale = min(2.5, 2400 / max(page.get_size()))
        bitmap = page.render(scale=scale)
        buffer = io.BytesIO()
        bitmap.to_pil().save(buffer, "PNG")
        bitmap.close()
        page.close()
    try:
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng"],
            input=buffer.getvalue(),
            capture_output=True,
            timeout=35,
            check=True,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        raise ValueError("OCR failed. Check your Tesseract English language pack.") from exc
    return result.stdout.decode("utf8", errors="replace")


def extract(name: str, data: bytes, ocr: bool = False) -> tuple[list[dict], int]:
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Choose a nonempty file up to 20 MB.")
    kind = Path(name).suffix.lower()
    raw = []
    if kind == ".pdf":
        if b"%PDF-" not in data[:1024]:
            raise ValueError("This file does not have a PDF header.")
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("Save a copy without a password and upload it again.")
        if len(reader.pages) > MAX_PAGES:
            raise ValueError(f"Split this PDF into files of at most {MAX_PAGES} pages.")
        total = 0
        for index, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if ocr and len(text.strip()) < 24:
                text = scan(data, index) or text
            total += len(text)
            if total > MAX_CHARS:
                raise ValueError("Split this PDF into files under one million characters.")
            raw.append(text)
    elif kind in {".md", ".txt"}:
        try:
            full = data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("Save text files in UTF-8 encoding.") from exc
        if len(full) > MAX_CHARS or "\x00" in full:
            raise ValueError("Use plain text under one million characters.")
        for section in full.split("\f"):
            while len(section) > 4000:
                split = max(section.rfind("\n", 2500, 4000), section.rfind(". ", 2500, 4000))
                end = split + 1 if split > 0 else 4000
                raw.append(section[:end])
                section = section[end:]
            raw.append(section)
        if len(raw) > MAX_PAGES:
            raise ValueError("This document has too many sections.")
    else:
        raise ValueError("Choose a PDF, TXT or Markdown file.")

    blocks = [[x.strip() for x in t.splitlines() if x.strip()] for t in raw]
    margins = Counter(
        s
        for lines in blocks
        if len(lines) >= 4
        for s in set(lines[:1] + lines[-2:])
        if len(s) < 110
    )
    pages = []
    for n, lines in enumerate(blocks, 1):
        cleaned = []
        for i, line in enumerate(lines):
            if i == 0 or i >= len(lines) - 2:
                if margins[line] >= max(3, len(raw) * 0.65):
                    continue
                if re.fullmatch(r"(?:page\s*)?\d+(\s*(?:/|of)\s*\d+)?", line, re.IGNORECASE):
                    continue
            if line != "WORKED EXAMPLE":
                cleaned.append(line.lstrip("#*• ").strip())
        title = ""
        if (
            len(cleaned) > 1
            and 2 < len(cleaned[0]) < 68
            and len(cleaned[0].split()) <= 8
            and not re.search(r"[.!?,]$", cleaned[0])
            and (not cleaned[1][:1].islower() or cleaned[0].endswith(":"))
        ):
            title = cleaned.pop(0)
        body = re.sub(r"\s+", " ", " ".join(cleaned)).strip()
        if re.search(r"\w{2,}", body):
            pages.append({"page": n, "title": title, "body": body})
    if not pages:
        raise ValueError("No readable text found. For a scanned PDF, enable English OCR.")
    return pages, len(raw)
