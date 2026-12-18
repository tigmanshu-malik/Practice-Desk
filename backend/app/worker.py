"""Database-backed worker. Extraction and embedding run outside the claim transaction; results are
published in one transaction that also bumps the workspace index version (atomic visibility)."""
import json
import logging
import re
import time
from io import BytesIO

import fitz
import pdfplumber
import pytesseract
from PIL import Image, ImageOps

from app.ai import ProviderError, TransientProviderError, get_provider
from app.core.config import get_settings
from app.db import transaction
from app.identity import new_id, now
from app.originals import get
from app.structured import structured

LEASE_SECONDS = 1800
MAX_ATTEMPTS = 3
OCR_REVIEW = "OCR text may contain recognition errors; verify against the original"
VISION_REVIEW = "Transcribed by a vision model (handwriting or low-quality scan); verify against the original"


def upright(image):
    """Correct EXIF and 90/180/270 degree rotation using Tesseract orientation detection."""
    image = ImageOps.exif_transpose(image).convert("RGB")
    try:
        osd = pytesseract.image_to_osd(image, config="--psm 0 -c min_characters_to_try=5", timeout=30)
        angle = int(re.search(r"Rotate: (\d+)", osd).group(1))
        confidence = float(re.search(r"Orientation confidence: ([\d.]+)", osd).group(1))
        if angle and confidence >= 1.0:
            return image.rotate(-angle, expand=True), angle
    except Exception:
        pass
    return image, 0


def ocr(image):
    """Return (text, mean word confidence 0-100)."""
    data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT, timeout=60)
    confs = [float(c) for c, w in zip(data["conf"], data["text"]) if w.strip() and float(c) >= 0]
    text = pytesseract.image_to_string(image, timeout=60)
    return text, (sum(confs) / len(confs) if confs else 0.0)


def transcribe(image, provider, settings, warnings):
    """OCR an image, escalating to the vision model when OCR confidence is low."""
    image, angle = upright(image)
    if angle:
        warnings.append(f"Page image was rotated {angle} degrees before recognition")
    text, confidence = ocr(image)
    method = "ocr"
    if confidence < settings.vision_ocr_confidence_threshold and provider.can_see:
        buffer = BytesIO()
        image.thumbnail((2400, 2400))
        image.save(buffer, format="PNG")
        try:
            text = provider.transcribe_image(buffer.getvalue(), "image/png")
            method = "vision"
        except TransientProviderError:
            raise
        except ProviderError as exc:
            warnings.append(f"Vision transcription unavailable ({exc.__class__.__name__}); kept OCR text")
    warnings.append(VISION_REVIEW if method == "vision" else OCR_REVIEW)
    return text, method, round(confidence, 1)


def image_coverage(page):
    area = abs(page.rect.width * page.rect.height) or 1
    covered = 0.0
    for info in page.get_image_info():
        x0, y0, x1, y1 = info["bbox"]
        covered += abs((x1 - x0) * (y1 - y0))
    return covered / area


def extract(data, doc, provider=None):
    provider = provider or get_provider()
    settings = get_settings()
    pages = []

    def add(text, method, tables=None, warnings=None, confidence=None):
        pages.append(dict(page_number=len(pages) + 1, transcription=text, method=method, tables=tables or [],
                          warnings=warnings or [], ocr_confidence=confidence))

    if doc["mime_type"] == "application/pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf, pdfplumber.open(BytesIO(data)) as layout:
            for i, page in enumerate(pdf):
                native = page.get_text(sort=True)
                warnings, confidence, tables = [], None, []
                coverage = image_coverage(page)
                if len(native.strip()) < 30 or coverage > 0.4:
                    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                    image = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    scanned, method, confidence = transcribe(image, provider, settings, warnings)
                    text = scanned
                    if len(native.strip()) >= 30:
                        # Keep the digital text layer too, so typed captions stay exactly searchable.
                        text = native.strip() + "\n\n[Scanned content]\n" + scanned
                else:
                    text, method = native, "native"
                    if coverage > 0.05:
                        warnings.append("Page contains embedded images that were not transcribed")
                    tables = layout.pages[i].extract_tables()
                add(text, method, tables, warnings, confidence)
    else:
        with Image.open(BytesIO(data)) as img:
            warnings = []
            text, method, confidence = transcribe(img, provider, settings, warnings)
            add(text, method, warnings=warnings, confidence=confidence)
    return {"document_id": doc["id"], "pages": pages, "structured": structured(pages, doc["id"]),
            "warnings": [{"page_number": p["page_number"], "message": w} for p in pages for w in p["warnings"]]}


def chunk_page(text, tables, size=900, overlap=150):
    """Line-aware chunks of about `size` characters with overlap, plus table row groups with headers."""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    chunks, current, length, fresh = [], [], 0, False
    for line in lines:
        current.append(line)
        length += len(line) + 1
        fresh = True
        if length >= size:
            chunks.append("\n".join(current))
            fresh = False
            tail, kept = [], 0
            for prev in reversed(current[1:]):
                if kept + len(prev) > overlap:
                    break
                tail.insert(0, prev)
                kept += len(prev) + 1
            current, length = tail, kept
    if current and fresh:
        chunks.append("\n".join(current))
    for table in tables:
        if not table or len(table) < 2:
            continue
        header = " | ".join(str(x or "").strip() for x in table[0])
        for start in range(1, len(table), 8):
            rows = [" | ".join(str(x or "").strip() for x in row) for row in table[start:start + 8]]
            chunks.append(header + "\n" + "\n".join(rows))
    return chunks


def embed_chunks(provider, filename, chunks):
    """Embed (page, text) chunks. Returns (embedding JSON list, warning or None)."""
    if not chunks:
        return [], None
    try:
        vectors = provider.embed([f"{filename} page {page}\n{text}" for page, text in chunks], task="document")
    except TransientProviderError:
        raise
    except ProviderError as exc:
        return [None] * len(chunks), f"Semantic index unavailable ({exc.__class__.__name__}); keyword search only"
    return [json.dumps({"model": provider.embedding_model, "v": [round(x, 6) for x in v]}) for v in vectors], None


def claim(db, stamp):
    db.run("UPDATE documents SET status='failed' WHERE id IN (SELECT document_id FROM processing_jobs "
           "WHERE status='processing' AND lease_expires_at<? AND attempts>=?)", (stamp, MAX_ATTEMPTS))
    db.run("UPDATE processing_jobs SET status='failed',error_code='lease_expired' WHERE status='processing' "
           "AND lease_expires_at<? AND attempts>=?", (stamp, MAX_ATTEMPTS))
    return db.one("SELECT * FROM processing_jobs WHERE (status='queued' AND (lease_expires_at IS NULL OR lease_expires_at<=?)) "
                  "OR (status='processing' AND lease_expires_at<? AND attempts<?) ORDER BY created_at,id LIMIT 1" +
                  ("" if db.sqlite else " FOR UPDATE SKIP LOCKED"), (stamp, stamp, MAX_ATTEMPTS))


def run_once(provider=None):
    provider = provider or get_provider()
    with transaction() as db:
        stamp = now()
        job = claim(db, stamp)
        if not job:
            return False
        attempt = job["attempts"] + 1
        did, gen = job["document_id"], job["generation"]
        db.run("UPDATE processing_jobs SET status='processing',stage='extraction',attempts=?,lease_expires_at=?,"
               "updated_at=? WHERE id=?", (attempt, stamp + LEASE_SECONDS, stamp, job["id"]))
        db.run("UPDATE documents SET status='processing' WHERE id=?", (did,))
        doc = db.one("SELECT * FROM documents WHERE id=?", (did,))
    stage = "extraction"
    try:
        with transaction() as db:
            data = get(db, did)
        result = extract(data, doc, provider)
        stage = "indexing"
        _stage(job["id"], attempt, "indexing")
        chunks = [(p["page_number"], c) for p in result["pages"] for c in chunk_page(p["transcription"], p["tables"])]
        embeddings, warning = embed_chunks(provider, doc["filename"], chunks)
        if warning:
            result["warnings"].append({"page_number": None, "message": warning})
        result["index"] = {"chunks": len(chunks), "embedding_model": None if warning else provider.embedding_model}
        with transaction() as db:
            current = db.one("SELECT * FROM processing_jobs WHERE id=?" + ("" if db.sqlite else " FOR UPDATE"), (job["id"],))
            if current["attempts"] != attempt or current["status"] != "processing":
                return True  # lease was taken over by another worker; discard this result
            db.run("DELETE FROM document_chunks WHERE document_id=? AND generation=?", (did, gen))
            db.run("DELETE FROM document_pages WHERE document_id=? AND generation=?", (did, gen))
            for p in result["pages"]:
                db.run("INSERT INTO document_pages VALUES (?,?,?,?,?,?)",
                       (did, gen, p["page_number"], p["transcription"], p["method"], json.dumps(p)))
            for (page, text), embedding in zip(chunks, embeddings):
                db.run("INSERT INTO document_chunks(id,firm_id,workspace_id,document_id,generation,page_number,chunk_text,"
                       "evidence_json,embedding_json) VALUES (?,?,?,?,?,?,?,?,?)",
                       (new_id(), doc["firm_id"], doc["workspace_id"], did, gen, page, text,
                        json.dumps({"text": text}), embedding))
            db.run("INSERT INTO extraction_snapshots VALUES (?,?,?) ON CONFLICT(document_id,generation) "
                   "DO UPDATE SET payload=excluded.payload", (did, gen, json.dumps(result)))
            db.run("UPDATE documents SET status='ready',published_generation=?,page_count=? WHERE id=?",
                   (gen, len(result["pages"]), did))
            db.run("UPDATE workspaces SET index_version=index_version+1 WHERE id=?", (doc["workspace_id"],))
            db.run("UPDATE processing_jobs SET status='ready',stage='published',lease_expires_at=NULL,"
                   "error_code=NULL,error_message=NULL,updated_at=? WHERE id=?", (now(), job["id"]))
    except TransientProviderError as exc:
        logging.warning("Transient failure for %s at %s: %s", did, stage, exc)
        with transaction() as db:
            if attempt < MAX_ATTEMPTS:
                # Back off and requeue automatically; lease_expires_at doubles as "not before".
                db.run("UPDATE processing_jobs SET status='queued',stage=?,error_code='transient_retry',error_message=?,"
                       "lease_expires_at=?,updated_at=? WHERE id=? AND attempts=?",
                       (stage, str(exc)[:300], now() + 20 * attempt, now(), job["id"], attempt))
                db.run("UPDATE documents SET status='queued' WHERE id=?", (did,))
            else:
                _fail(db, job["id"], attempt, did, stage, str(exc))
    except Exception as exc:
        logging.exception("Processing failed for %s", did)
        with transaction() as db:
            _fail(db, job["id"], attempt, did, stage, f"{type(exc).__name__}: {exc}")
    return True


def _stage(job_id, attempt, stage):
    with transaction() as db:
        db.run("UPDATE processing_jobs SET stage=?,updated_at=? WHERE id=? AND attempts=?", (stage, now(), job_id, attempt))


def _fail(db, job_id, attempt, did, stage, message):
    result = db.run("UPDATE processing_jobs SET status='failed',stage=?,error_code=?,error_message=?,lease_expires_at=NULL,"
                    "updated_at=? WHERE id=? AND attempts=? AND status='processing'",
                    (stage, stage + "_failed", message[:300], now(), job_id, attempt))
    if result.rowcount:
        db.run("UPDATE documents SET status='failed' WHERE id=?", (did,))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            if not run_once():
                time.sleep(1)
        except Exception:
            logging.exception("Worker polling failed")
            time.sleep(3)
