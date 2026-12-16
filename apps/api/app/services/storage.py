"""Upload handling: size limit, content sniffing (not trusting the client MIME), re-encoding to
strip EXIF/metadata and any embedded payloads, and storage outside the web root."""

import hashlib
import io
import os
import uuid
from datetime import UTC, datetime

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.core.errors import AppError

Image.MAX_IMAGE_PIXELS = 40_000_000  # decompression-bomb guard

_FORMAT_MIME = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
_MIME_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


class UploadRejected(AppError):
    status_code = 422
    code = "upload_rejected"


def process_image(raw: bytes, original_name: str) -> dict:
    s = get_settings()
    if len(raw) == 0:
        raise UploadRejected("Empty file")
    if len(raw) > s.upload_max_bytes:
        raise UploadRejected(f"File too large (max {s.upload_max_bytes // (1024 * 1024)} MB)")
    try:
        img = Image.open(io.BytesIO(raw))
        fmt = img.format
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise UploadRejected("File is not a valid image")
    mime = _FORMAT_MIME.get(fmt or "")
    if not mime or mime not in s.upload_allowed_mime:
        raise UploadRejected("Only JPEG, PNG or WEBP images are allowed")

    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    img.thumbnail((2400, 2400))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85, optimize=True)  # re-encode: drops EXIF incl. GPS
    clean = out.getvalue()

    now = datetime.now(UTC)
    rel_dir = f"{now:%Y}/{now:%m}"
    os.makedirs(os.path.join(s.upload_dir, rel_dir), exist_ok=True)
    rel_path = f"{rel_dir}/{uuid.uuid4().hex}.jpg"
    with open(os.path.join(s.upload_dir, rel_path), "wb") as f:
        f.write(clean)

    safe_name = os.path.basename(original_name or "photo")[:200] or "photo"
    return {
        "stored_path": rel_path,
        "mime_type": "image/jpeg",
        "size_bytes": len(clean),
        "sha256": hashlib.sha256(clean).hexdigest(),
        "file_name": safe_name,
        "bytes": clean,
    }


def absolute_path(stored_path: str) -> str:
    base = os.path.realpath(get_settings().upload_dir)
    full = os.path.realpath(os.path.join(base, stored_path))
    if not full.startswith(base + os.sep):
        raise AppError("Invalid path", status_code=400)
    return full
