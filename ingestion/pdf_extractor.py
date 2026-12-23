"""
PDF extractor — orchestrates OCR router + table extractor per document.

Returns a list of page dicts:
  {text, blocks, tables, page_num, engine_used, ocr_confidence}

tables in each page dict are the extracted table objects from table_extractor.
"""

from __future__ import annotations

import logging
from pathlib import Path

import fitz  # PyMuPDF

from ingestion.ocr_router import OCRRouter
from ingestion.table_extractor import extract_tables

logger = logging.getLogger("PDF_EXTRACTOR")


def extract_pdf(pdf_path: str) -> list[dict]:
    """
    Full extraction pipeline for one PDF file.
    Returns list of page dicts ordered by page number.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    router = OCRRouter()
    doc    = fitz.open(str(path))

    pages: list[dict] = []
    engine_counts: dict[str, int] = {}

    for page in doc:
        page_data = router.extract_page(page)
        engine_counts[page_data["engine_used"]] = (
            engine_counts.get(page_data["engine_used"], 0) + 1
        )
        page_data["tables"] = []   # tables added below
        pages.append(page_data)

    doc.close()

    # Extract tables from the full PDF (Camelot needs the file path, not page objects)
    try:
        tables = extract_tables(str(path))
        # Distribute tables to their correct page dict
        for table in tables:
            pg = table.get("page_number", 1)
            # page_num is 1-indexed; our pages list is 0-indexed
            if 1 <= pg <= len(pages):
                pages[pg - 1]["tables"].append(table)
    except Exception as e:
        logger.warning("Table extraction failed for %s: %s", path.name, e)

    logger.info(
        "Extracted %s: %d pages, engines=%s, tables=%d",
        path.name, len(pages), engine_counts,
        sum(len(p["tables"]) for p in pages),
    )
    return pages
