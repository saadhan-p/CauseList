import io
from typing import Tuple
from PIL import Image, ImageOps


def preprocess_image(image_bytes: bytes) -> Image.Image:
    """Convert image to grayscale and enhance contrast for OCR."""
    img = Image.open(io.BytesIO(image_bytes))
    gray = ImageOps.grayscale(img)
    return ImageOps.autocontrast(gray)


def extract_text_from_image(image_bytes: bytes) -> Tuple[str, str]:
    """
    Extract text from an image using RapidOCR or Tesseract if available.
    Returns (extracted_text, engine_used).
    """
    processed = preprocess_image(image_bytes)

    # Try RapidOCR first (pure Python / ONNX, recommended in requirements)
    try:
        from rapidocr_onnxruntime import RapidOCR  # type: ignore

        buf = io.BytesIO()
        processed.save(buf, format="PNG")
        engine = RapidOCR()
        result, _ = engine(buf.getvalue())
        if result:
            lines = [item[1] for item in result if len(item) > 1]
            return "\n".join(lines), "rapidocr"
        return "", "rapidocr"
    except ImportError:
        pass

    # Fallback to pytesseract if installed
    try:
        import pytesseract  # type: ignore

        text = pytesseract.image_to_string(processed)
        return text, "tesseract"
    except Exception as exc:
        raise RuntimeError(
            "OCR engine not available. Install 'rapidocr-onnxruntime' or Tesseract OCR to process scanned images."
        ) from exc

