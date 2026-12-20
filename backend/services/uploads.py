"""Save uploaded photos only when their contents are a real image type.

The browser-supplied filename and Content-Type can be anything, so the file's
own signature decides the type and the server picks the extension. This stops
uploads such as .html or .svg being served back from our own domain.

Each upload also gets a small WebP preview in ``thumbs/`` so lists load fast;
the original is kept untouched for viewing full size.
"""

import io
import logging
import os
import uuid

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps

logger = logging.getLogger("uvicorn.error")

MAX_IMAGE_BYTES = 15 * 1024 * 1024
THUMB_DIR = "thumbs"
THUMB_SIZE = 600  # longest edge in pixels: sharp on a phone-width card
MAX_PIXELS = 60_000_000  # above any phone camera; stops small files that decode huge

# Leading bytes that identify each allowed format.
_SIGNATURES = [
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"GIF87a", ".gif"),
    (b"GIF89a", ".gif"),
]


def image_extension(header: bytes) -> str | None:
    for signature, ext in _SIGNATURES:
        if header.startswith(signature):
            return ext
    # WebP is a RIFF container: "RIFF" <size> "WEBP".
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return ".webp"
    return None


def thumbnail_path(upload_dir: str, filename: str) -> str:
    """Where the preview of an uploaded image lives (frontend: uploadImg in api.js)."""
    return os.path.join(upload_dir, THUMB_DIR, f"{os.path.splitext(filename)[0]}.webp")


def make_thumbnail(data: bytes) -> bytes:
    """Shrink an image to a WebP preview. Raises if Pillow can't decode it."""
    with Image.open(io.BytesIO(data)) as image:
        # Opening only reads the header; refuse huge images before decoding them.
        if image.width * image.height > MAX_PIXELS:
            raise ValueError("image too large to decode")
        image.thumbnail((THUMB_SIZE, THUMB_SIZE))  # JPEGs decode straight at reduced size
        image = ImageOps.exif_transpose(image)  # phone photos store rotation in EXIF
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "transparency" in image.info or image.mode in ("LA", "PA") else "RGB")
        out = io.BytesIO()
        image.save(out, "WEBP", quality=80)
        return out.getvalue()


def save_image(upload: UploadFile, upload_dir: str, prefix: str = "") -> str:
    """Validate and store an uploaded image and its preview, returning the new filename."""
    data = upload.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Photo is too large (max 15 MB)")
    ext = image_extension(data[:12])
    if not ext:
        raise HTTPException(status_code=400, detail="Upload a JPEG, PNG, WebP or GIF photo")
    # Decoding the whole image also catches files that only start like an image.
    try:
        thumbnail = make_thumbnail(data)
    except Exception:
        raise HTTPException(status_code=400, detail="That photo couldn't be read. Try another one.")

    filename = f"{prefix}{uuid.uuid4()}{ext}"
    os.makedirs(os.path.join(upload_dir, THUMB_DIR), exist_ok=True)
    with open(os.path.join(upload_dir, filename), "wb") as destination:
        destination.write(data)
    with open(thumbnail_path(upload_dir, filename), "wb") as destination:
        destination.write(thumbnail)
    return filename


def delete_image(upload_dir: str, filename: str):
    for path in (os.path.join(upload_dir, filename), thumbnail_path(upload_dir, filename)):
        if os.path.exists(path):
            os.remove(path)


def backfill_thumbnails(upload_dir: str) -> int:
    """Make previews for images uploaded before thumbnails existed. Returns how many."""
    made = 0
    os.makedirs(os.path.join(upload_dir, THUMB_DIR), exist_ok=True)
    for entry in os.scandir(upload_dir):
        if not entry.is_file() or os.path.exists(thumbnail_path(upload_dir, entry.name)):
            continue
        try:
            with open(entry.path, "rb") as source:
                thumbnail = make_thumbnail(source.read())
        except Exception:
            logger.warning("No thumbnail for %s: not a readable image", entry.name)
            continue
        with open(thumbnail_path(upload_dir, entry.name), "wb") as destination:
            destination.write(thumbnail)
        made += 1
    return made
