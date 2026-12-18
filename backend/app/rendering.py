"""Render original pages to PNG for previews (originals never leave the database unauthenticated)."""
from io import BytesIO

import fitz
from PIL import Image, ImageOps


def render_page(data, mime_type, page, max_side=1600):
    if mime_type == "application/pdf":
        with fitz.open(stream=data, filetype="pdf") as pdf:
            if page > pdf.page_count:
                raise ValueError("page out of range")
            p = pdf[page - 1]
            zoom = min(2.0, max_side / max(p.rect.width, p.rect.height))
            return p.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")
    if page != 1:
        raise ValueError("images have one page")
    with Image.open(BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((max_side, max_side))
        out = BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()
