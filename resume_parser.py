"""Bounded, in-memory text extraction for local résumé PDFs."""

import pymupdf

MAX_PDF = 5 * 1024 * 1024
MAX_PAGES = 12


def extract_text(data: bytes) -> str:
    if len(data) > MAX_PDF:
        raise ValueError("Use a PDF no larger than 5 MiB.")
    if not data.startswith(b"%PDF-"):
        raise ValueError("Select a valid PDF file.")
    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass:
                raise ValueError("Password-protected PDFs are not supported. Paste the text instead.")
            if not 1 <= doc.page_count <= MAX_PAGES:
                raise ValueError(f"Use a résumé with 1 to {MAX_PAGES} pages.")
            text = "\n".join(page.get_text(sort=True) for page in doc).strip()
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as exc:
        raise ValueError("This PDF could not be opened. Paste its text instead.") from exc
    if not text:
        raise ValueError("No selectable text was found. Paste the text from your résumé; OCR is not included.")
    return text
