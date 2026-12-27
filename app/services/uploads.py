from __future__ import annotations

import uuid
from pathlib import Path

from flask import current_app
from PIL import Image, UnidentifiedImageError
from werkzeug.datastructures import FileStorage

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}
# Checked against the content, because a file name can claim anything.
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
MAX_DIMENSIONS = (1200, 1200)
JPEG_QUALITY = 82


class ImageValidationError(ValueError):
    pass


def save_image(file: FileStorage | None, subdir: str) -> str | None:
    """Validate, re-encode, and store an uploaded image.

    Returns a path relative to the uploads directory, or None when no file
    was supplied.
    """
    if file is None or not file.filename:
        return None

    suffix = Path(file.filename).suffix.lower().lstrip(".")
    if suffix not in ALLOWED_EXTENSIONS:
        raise ImageValidationError("Use a JPG, PNG, or WebP image.")

    try:
        file.stream.seek(0)
        probe = Image.open(file.stream, formats=ALLOWED_FORMATS)
        probe.verify()
        file.stream.seek(0)
        image = Image.open(file.stream, formats=ALLOWED_FORMATS).convert("RGB")
    except (UnidentifiedImageError, OSError) as error:
        raise ImageValidationError("The uploaded file is not a valid image.") from error

    image.thumbnail(MAX_DIMENSIONS)
    target_dir = Path(current_app.config["UPLOAD_FOLDER"]) / subdir
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.jpg"
    image.save(target_dir / filename, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return f"{subdir}/{filename}"
