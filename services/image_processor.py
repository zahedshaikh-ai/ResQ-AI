"""
Image Processor
Validates uploaded images and prepares them for Gemini Vision.
"""

from PIL import Image
import io

# Allowed image formats
ALLOWED_FORMATS = {"JPEG", "JPG", "PNG", "WEBP"}

# Maximum upload size (10 MB)
MAX_IMAGE_SIZE = 10 * 1024 * 1024


def validate_image(file):
    """
    Validate uploaded image.
    Returns (success, result)
    """

    if file is None:
        return False, "No image uploaded."

    image_bytes = file.read()

    if len(image_bytes) > MAX_IMAGE_SIZE:
        return False, "Image exceeds 10 MB."

    try:
        image = Image.open(io.BytesIO(image_bytes))

        if image.format.upper() not in ALLOWED_FORMATS:
            return False, "Unsupported image format."

    except Exception:
        return False, "Invalid image."

    file.seek(0)

    return True, image


def image_to_gemini(file):
    """
    Convert uploaded image to a PIL Image for Gemini.
    """

    file.seek(0)

    return Image.open(file)