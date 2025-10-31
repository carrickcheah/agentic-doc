"""OCR utilities for extracting text from PDF and image files.

Provides text extraction from PDFs (native + OCR fallback) and images.
"""

import io
from pathlib import Path
from typing import Optional, Dict, Any

import pytesseract
from PIL import Image
from PyPDF2 import PdfReader
from pdf2image import convert_from_path


def extract_text_from_pdf(file_path: str) -> Optional[str]:
    """Extract text from PDF file using native PDF text extraction.

    Args:
        file_path: Path to PDF file

    Returns:
        Extracted text or None if extraction fails

    Note:
        This works best for PDFs with selectable text (not scanned images).
        For scanned PDFs, use ocr_pdf_with_tesseract() instead.
    """
    try:
        reader = PdfReader(file_path)
        text_parts = []

        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)

        full_text = "\n".join(text_parts)

        # Validate extracted text
        if len(full_text.strip()) > 50:
            return full_text
        else:
            return None

    except Exception as e:
        print(f"[OCR] Failed to extract native PDF text: {e}")
        return None


def ocr_pdf_with_tesseract(file_path: str, dpi: int = 300) -> str:
    """Extract text from PDF using OCR (Tesseract).

    Args:
        file_path: Path to PDF file
        dpi: Resolution for PDF-to-image conversion (default 300)

    Returns:
        OCR extracted text

    Raises:
        RuntimeError: If Tesseract is not installed
        Exception: If OCR fails
    """
    try:
        # Convert PDF pages to images
        images = convert_from_path(file_path, dpi=dpi)

        if not images:
            raise ValueError(f"No pages found in PDF: {file_path}")

        # OCR each page
        text_parts = []
        for page_num, image in enumerate(images, start=1):
            print(f"[OCR] Processing page {page_num}/{len(images)}")
            page_text = pytesseract.image_to_string(image, lang='eng')
            text_parts.append(page_text)

        full_text = "\n\n".join(text_parts)
        print(f"[OCR] Extracted {len(full_text)} characters from {len(images)} pages")

        return full_text

    except pytesseract.TesseractNotFoundError:
        raise RuntimeError(
            "Tesseract is not installed. Install with: brew install tesseract"
        )
    except Exception as e:
        raise Exception(f"OCR failed: {str(e)}")


def ocr_image_with_tesseract(file_path: str) -> str:
    """Extract text from image file using OCR (Tesseract).

    Args:
        file_path: Path to image file (PNG, JPG, JPEG)

    Returns:
        OCR extracted text

    Raises:
        RuntimeError: If Tesseract is not installed
        Exception: If OCR fails
    """
    try:
        image = Image.open(file_path)

        # Convert to RGB if needed
        if image.mode not in ('RGB', 'L'):
            image = image.convert('RGB')

        # OCR
        text = pytesseract.image_to_string(image, lang='eng')

        print(f"[OCR] Extracted {len(text)} characters from image")
        return text

    except pytesseract.TesseractNotFoundError:
        raise RuntimeError(
            "Tesseract is not installed. Install with: brew install tesseract"
        )
    except Exception as e:
        raise Exception(f"OCR failed: {str(e)}")


def extract_text_from_document(file_path: str) -> Dict[str, Any]:
    """Extract text from document file (PDF or image) with automatic method selection.

    Tries multiple extraction methods in order:
    1. Native PDF text extraction (fast, for typed PDFs)
    2. Tesseract OCR (slower, for scanned documents)

    Args:
        file_path: Path to document file

    Returns:
        {
            "text": "Extracted text content",
            "method": "native_pdf | ocr_pdf | ocr_image",
            "char_count": 1234,
            "extraction_time_ms": 150
        }

    Raises:
        ValueError: If file format is unsupported
        RuntimeError: If all extraction methods fail
    """
    import time

    file_ext = Path(file_path).suffix.lower()
    start_time = time.time()

    # PDF handling
    if file_ext == '.pdf':
        # Try 1: Native PDF text extraction
        print("[OCR] Attempting native PDF text extraction...")
        text = extract_text_from_pdf(file_path)

        if text and len(text.strip()) > 50:
            extraction_time_ms = int((time.time() - start_time) * 1000)
            print(f"[OCR] Native extraction successful ({extraction_time_ms}ms)")
            return {
                "text": text,
                "method": "native_pdf",
                "char_count": len(text),
                "extraction_time_ms": extraction_time_ms
            }

        # Try 2: OCR fallback for scanned PDFs
        print("[OCR] Native extraction insufficient, using OCR...")
        text = ocr_pdf_with_tesseract(file_path)

        extraction_time_ms = int((time.time() - start_time) * 1000)
        print(f"[OCR] OCR extraction complete ({extraction_time_ms}ms)")
        return {
            "text": text,
            "method": "ocr_pdf",
            "char_count": len(text),
            "extraction_time_ms": extraction_time_ms
        }

    # Image handling
    elif file_ext in ['.png', '.jpg', '.jpeg', '.gif', '.bmp']:
        print(f"[OCR] Extracting text from image: {Path(file_path).name}")
        text = ocr_image_with_tesseract(file_path)

        extraction_time_ms = int((time.time() - start_time) * 1000)
        return {
            "text": text,
            "method": "ocr_image",
            "char_count": len(text),
            "extraction_time_ms": extraction_time_ms
        }

    else:
        raise ValueError(f"Unsupported file format: {file_ext}")


# Module exports
__all__ = [
    "extract_text_from_pdf",
    "ocr_pdf_with_tesseract",
    "ocr_image_with_tesseract",
    "extract_text_from_document",
]
