"""Screenshot OCR. Output is always routed through the review screen: OCR text is never auto-accepted."""
import io
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

MAX_IMAGE_PIXELS = 25_000_000


class OCRUnavailable(Exception):
    pass


class OCRError(Exception):
    pass


@dataclass
class OCRLine:
    text: str
    confidence: float   # 0-100, mean word confidence from Tesseract


def _configure_tesseract(pytesseract):
    configured_path = settings.TESSERACT_CMD
    if configured_path:
        executable = Path(configured_path).expanduser()
        if not executable.is_file():
            raise OCRUnavailable(f"TESSERACT_CMD does not point to an executable: {configured_path}")
        pytesseract.pytesseract.tesseract_cmd = str(executable)
        return

    if shutil.which("tesseract"):
        return

    for program_files in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if program_files:
            executable = Path(program_files) / "Tesseract-OCR" / "tesseract.exe"
            if executable.is_file():
                pytesseract.pytesseract.tesseract_cmd = str(executable)
                return


def _prepare(image_bytes: bytes):
    from PIL import Image, ImageOps, UnidentifiedImageError
    try:
        img = Image.open(io.BytesIO(image_bytes))
        if img.width * img.height > MAX_IMAGE_PIXELS:
            raise OCRError("Image dimensions are too large")
        img.verify()
        img = Image.open(io.BytesIO(image_bytes))
    except OCRError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise OCRError("File is not a valid image") from exc
    if img.format not in ("PNG", "JPEG"):
        raise OCRError("Only PNG and JPG/JPEG images are supported")
    img = ImageOps.autocontrast(img.convert("L"))
    if img.width < 1400:
        factor = 1400 / img.width
        dimensions = (int(img.width * factor), int(img.height * factor))
        if dimensions[0] * dimensions[1] > MAX_IMAGE_PIXELS:
            raise OCRError("Image dimensions are too large to prepare for OCR")
        img = img.resize(dimensions)
    return img


def ocr_lines(image_bytes: bytes) -> list:
    try:
        import pytesseract
    except ImportError as exc:
        raise OCRUnavailable("OCR engine (Tesseract) is not installed or not reachable") from exc
    try:
        _configure_tesseract(pytesseract)
        pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError as exc:
        raise OCRUnavailable("OCR engine (Tesseract) is not installed or not reachable") from exc

    img = _prepare(image_bytes)
    try:
        data = pytesseract.image_to_data(img, lang=settings.OCR_LANG, config="--psm 6",
                                         output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractError as exc:
        raise OCRError(f"OCR could not process the image: {exc}") from exc
    return group_words(data)


def group_words(data: dict) -> list:
    lines = {}
    for i, word in enumerate(data["text"]):
        word = (word or "").strip()
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1
        if not word or conf < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append((word, conf))
    out = []
    for key in sorted(lines):
        words = lines[key]
        out.append(OCRLine(" ".join(w for w, _ in words), round(sum(c for _, c in words) / len(words), 1)))
    return out
