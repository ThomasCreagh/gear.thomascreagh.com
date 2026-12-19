"""Save uploaded photos only when their contents are a real image type.

The browser-supplied filename and Content-Type can be anything, so the file's
own signature decides the type and the server picks the extension. This stops
uploads such as .html or .svg being served back from our own domain.
"""

import os
import uuid

from fastapi import HTTPException, UploadFile

MAX_IMAGE_BYTES = 15 * 1024 * 1024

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


def save_image(upload: UploadFile, upload_dir: str, prefix: str = "") -> str:
    """Validate and store an uploaded image, returning its new filename."""
    data = upload.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="Photo is too large (max 15 MB)")
    ext = image_extension(data[:12])
    if not ext:
        raise HTTPException(status_code=400, detail="Upload a JPEG, PNG, WebP or GIF photo")

    os.makedirs(upload_dir, exist_ok=True)
    filename = f"{prefix}{uuid.uuid4()}{ext}"
    with open(os.path.join(upload_dir, filename), "wb") as destination:
        destination.write(data)
    return filename
