"""
image_processor.py
------------------
Image Processing & Upload Security Service

Validates uploaded images strictly (magic-byte format, bounded read size,
pixel/dimension decompression-bomb limits, EXIF metadata stripping) and
returns clean in-memory PIL Images without persisting temporary files.
"""

import io
import logging
import os
from typing import BinaryIO, Optional, Tuple

from PIL import Image, UnidentifiedImageError
from werkzeug.utils import secure_filename

logger = logging.getLogger(__name__)

# Supported canonical Pillow formats
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

# Upload & decompression-bomb security limits
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_IMAGE_DIMENSION = 4096
MAX_IMAGE_PIXELS = 25_000_000

Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def sanitize_filename(filename: Optional[str]) -> str:
    """Return a safe filename stripped of path traversal characters."""
    cleaned = secure_filename(filename or "upload.png")
    if not cleaned:
        return "upload.png"
    _, ext = os.path.splitext(cleaned)
    if ext.lower() not in ALLOWED_EXTENSIONS:
        return "upload.png"
    return cleaned


def _strip_metadata_copy(image: Image.Image, target_format: str, max_edge: int = 1024) -> Image.Image:
    """
    Create a fresh in-memory copy containing only pixel data (no EXIF, ICC, GPS, or comments).
    Downscales large photos to max_edge on the longest side and encodes compactly for fast
    low-bandwidth multimodal Vision uploads.
    """
    if image.mode not in ("RGB", "RGBA", "L"):
        image = image.convert("RGBA" if "A" in image.mode else "RGB")

    clean = Image.new(image.mode, image.size)
    clean.paste(image)

    if max(clean.size) > max_edge:
        clean.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    if target_format in ("JPEG", "PNG", "WEBP") and clean.mode != "RGB":
        clean_rgb = clean.convert("RGB")
    else:
        clean_rgb = clean
    save_format = "JPEG" if target_format == "JPEG" or max(image.size) > max_edge else target_format
    save_img = clean_rgb if save_format == "JPEG" else clean
    save_kwargs = {"quality": 82, "optimize": True} if save_format == "JPEG" else {}
    save_img.save(buf, format=save_format, **save_kwargs)
    buf.seek(0)
    sanitized = Image.open(buf)
    sanitized.load()
    sanitized.format = save_format
    return sanitized


def validate_image(file: BinaryIO) -> Tuple[bool, object]:
    """
    Validate an uploaded image thoroughly and strip EXIF/metadata in memory.

    Returns:
        (True, sanitized PIL.Image) on success
        (False, safe_error_message) on failure
    """
    if file is None:
        return False, "No image uploaded."

    try:
        # Bounded read prevents memory exhaustion on oversized streams
        image_bytes = file.read(MAX_IMAGE_SIZE + 1)

        if not image_bytes:
            return False, "Uploaded image is empty."

        if len(image_bytes) > MAX_IMAGE_SIZE:
            return False, "Image exceeds the maximum allowed size of 10 MB."

        with Image.open(io.BytesIO(image_bytes)) as probe:
            probe.verify()

        with Image.open(io.BytesIO(image_bytes)) as loaded:
            image_format = (loaded.format or "").upper()
            if image_format == "JPG":
                image_format = "JPEG"

            if image_format not in ALLOWED_FORMATS:
                return (
                    False,
                    "Unsupported image format. Please upload a JPEG, PNG, or WEBP image.",
                )

            width, height = loaded.size
            if width <= 0 or height <= 0:
                return False, "Invalid image dimensions."

            if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION:
                return (
                    False,
                    f"Image dimensions exceed maximum allowed size ({MAX_IMAGE_DIMENSION}x{MAX_IMAGE_DIMENSION}px).",
                )

            if width * height > MAX_IMAGE_PIXELS:
                return False, "Image resolution exceeds safe processing limits."

            loaded.load()
            clean_image = _strip_metadata_copy(loaded, image_format)

        try:
            file.seek(0)
        except Exception:
            pass

        logger.info(
            "Validated & sanitized image (%s, %dx%d, metadata stripped)",
            image_format,
            clean_image.width,
            clean_image.height,
        )
        return True, clean_image

    except Image.DecompressionBombError:
        logger.warning("Rejected potential decompression-bomb image upload.")
        return False, "Image resolution exceeds safe processing limits."
    except UnidentifiedImageError:
        logger.warning("Uploaded file is not a valid image.")
        return False, "Invalid or corrupted image file."
    except Exception:
        logger.exception("Image validation failed.")
        return False, "Unable to process uploaded image. Ensure it is a valid JPEG, PNG, or WEBP file."


def image_to_gemini(file: BinaryIO) -> Optional[Image.Image]:
    """Validate and convert an uploaded image into a metadata-stripped PIL Image."""
    ok, result = validate_image(file)
    if not ok:
        return None
    return result  # type: ignore[return-value]
