"""Inspect uploaded bytes before opening the ingestion transaction."""
import hashlib
import unicodedata
from dataclasses import dataclass
from typing import BinaryIO

from fastapi import HTTPException
from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PyPdfError


@dataclass(frozen=True)
class Upload:
    filename: str
    mime: str
    pages: int
    sha256: str
    size: int
    file: BinaryIO


def inspect_file(part, settings):
    if part.size is None or part.size > settings.max_upload_bytes:
        raise HTTPException(413, f"Each file must fit within {settings.max_upload_bytes} bytes")
    name = (part.filename or "").replace("\\", "/").split("/")[-1]
    name = "".join(c for c in name if not unicodedata.category(c).startswith("C")).strip()
    if not name or name in (".", "..") or len(name.encode()) > 255:
        raise HTTPException(422, "Supply a filename of 1 to 255 UTF-8 bytes")
    stream = part.file
    prefix = stream.read(8)
    stream.seek(0)
    if prefix.startswith(b"%PDF-"):
        mime = "application/pdf"
        try:
            pdf = PdfReader(stream, strict=False)
            if pdf.is_encrypted:
                raise HTTPException(422, f"{name} is password protected")
            pages = len(pdf.pages)
        except (PyPdfError, ValueError, KeyError, TypeError, IndexError, RecursionError, OSError) as exc:
            raise HTTPException(422, f"{name} is not a readable PDF") from exc
        if not 1 <= pages <= settings.max_document_pages:
            raise HTTPException(422, f"{name} must have 1 to {settings.max_document_pages} pages")
    elif prefix == b"\x89PNG\r\n\x1a\n" or prefix.startswith(b"\xff\xd8\xff"):
        mime = "image/png" if prefix.startswith(b"\x89PNG") else "image/jpeg"
        try:
            with Image.open(stream) as img:
                width, height = img.size
                if max(width, height) > settings.max_image_side or width * height > settings.max_image_pixels:
                    raise HTTPException(413, f"{name} exceeds the image dimension limit")
                if getattr(img, "n_frames", 1) != 1:
                    raise HTTPException(422, f"{name} must be a single image")
                img.verify()
            # Pillow's verify() alone does not decode JPEG pixel data.
            stream.seek(0)
            with Image.open(stream) as img:
                img.load()
        except Image.DecompressionBombError as exc:
            raise HTTPException(413, f"{name} exceeds the image dimension limit") from exc
        except (OSError, ValueError, SyntaxError) as exc:
            raise HTTPException(422, f"{name} is not a readable image") from exc
        pages = 1
    else:
        raise HTTPException(415, f"{name} must contain PDF, PNG or JPEG bytes")
    stream.seek(0)
    digest = hashlib.file_digest(stream, "sha256").hexdigest()
    stream.seek(0)
    return Upload(name, mime, pages, digest, part.size, stream)
