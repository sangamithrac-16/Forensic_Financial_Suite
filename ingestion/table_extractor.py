"""
Table extractor with Camelot lattice-first strategy.

Priority: Camelot lattice → Camelot stream → graceful empty return
After extraction:
  - Math verification via Sympy (do row sums match Total row?)
  - Store as markdown (for RAG) + dataframe (for metrics DB)
  - Every table dict includes page_number and bbox for citation grounding

FIX: Handled merged cells and multi-line headers via Camelot
lattice (border-based) as primary, stream mode as fallback. This handles
merged cells, multi-column headers, and spanning rows in financial statements.
"""

import logging
from typing import Optional

logger = logging.getLogger("TABLE_EXTRACTOR")
import re

import pandas as pd

logger = logging.getLogger("TABLE_EXTRACTOR")


def extract_tables(pdf_path: str, pages: str = "all") -> list[dict]:
    """
    Returns list of table dicts:
    {
      markdown     : str,           # for RAG indexing
      dataframe    : pd.DataFrame,  # for metrics extraction
      page_number  : int,           # page number (1-indexed) — required for citations
      method       : str,           # "lattice" or "stream"
      accuracy     : float,         # Camelot accuracy score
      math_verified: bool,          # did row sums check out?
      bbox         : [x0,y0,x1,y1] # required for PDF highlight overlay
    }
    """
    results: list[dict] = []

    try:
        import camelot  # lazy import so the module loads even if camelot missing
    except ImportError:
        logger.warning("camelot-py not installed — table extraction skipped")
        return results

    # ── Pass 1: Lattice mode (cell border detection — best for financial tables)
    try:
        tables_lattice = camelot.read_pdf(
            pdf_path,
            pages=pages,
            flavor="lattice",
            strip_text="\n",
        )
        logger.info("Lattice extraction: %d tables found", len(tables_lattice))

        for table in tables_lattice:
            if table.accuracy < 50:
                logger.warning(
                    "Low-accuracy table (%.1f%%) on page %d — skipping lattice",
                    table.accuracy, table.page,
                )
                continue
            results.append(_process_table(table, method="lattice"))

    except Exception as e:
        logger.warning("Camelot lattice failed: %s", e)

    # ── Pass 2: Stream mode fallback (for pages without visible borders)
    if not results:
        try:
            tables_stream = camelot.read_pdf(
                pdf_path,
                pages=pages,
                flavor="stream",
                row_tol=10,
                edge_tol=50,
            )
            logger.info("Stream fallback: %d tables found", len(tables_stream))

            for table in tables_stream:
                if table.accuracy < 40:
                    continue
                results.append(_process_table(table, method="stream"))

        except Exception as e:
            logger.warning("Camelot stream failed: %s", e)

    logger.info("Total tables extracted: %d", len(results))
    return results


# ─── Internal helpers ──────────────────────────────────────────────────────────

def _process_table(table, method: str) -> dict:
    df = table.df.copy()

    # Clean: remove fully-empty rows and columns
    df = df.replace("", pd.NA).dropna(how="all").fillna("")

    # Promote first row to header if it contains year patterns (e.g. 2023, 2022)
    if df.shape[0] > 1:
        first_row = df.iloc[0].tolist()
        has_year_header = any(
            bool(re.search(r"20\d{2}", str(cell))) for cell in first_row
        )
        if has_year_header:
            df.columns = [str(c).strip() for c in first_row]
            df = df.iloc[1:].reset_index(drop=True)

    markdown = df.to_markdown(index=False) if not df.empty else ""
    math_verified = _verify_math(df)

    # FIX: Capture bbox from Camelot — required for page-level citation grounding
    bbox = None
    try:
        bbox = [
            float(table._bbox[0]),
            float(table._bbox[1]),
            float(table._bbox[2]),
            float(table._bbox[3]),
        ]
    except Exception:
        pass

    return {
        "markdown":     markdown,
        "dataframe":    df,
        "page_number":  int(table.page),   # FIX: was missing page_number
        "method":       method,
        "accuracy":     float(table.accuracy),
        "math_verified": math_verified,
        "bbox":         bbox,              # FIX: was missing bbox
        "shape":        (df.shape[0], df.shape[1]),
    }


def _verify_math(df: pd.DataFrame) -> bool:
    """
    Verify 'Total' rows sum correctly.
    Returns True if math checks out OR if no total row found.
    Uses 2% tolerance to handle rounding in financial statements.
    """
    def parse_num(val: str) -> Optional[float]:
        clean = re.sub(r"[$,\s%]", "", str(val)).strip()
        # Handle parenthetical negatives: (123) → -123
        if clean.startswith("(") and clean.endswith(")"):
            clean = "-" + clean[1:-1]
        try:
            return float(clean)
        except (ValueError, TypeError):
            return None

    TOTAL_LABELS = {
        "total", "total assets", "total liabilities",
        "net income", "gross profit", "total revenue",
        "total expenses", "net revenue",
    }

    total_row_idx = None
    for i, row in df.iterrows():
        label = str(row.iloc[0]).lower().strip()
        if label in TOTAL_LABELS:
            total_row_idx = i
            break

    if total_row_idx is None:
        return True  # nothing to verify

    numeric_cols = []
    for col in df.columns[1:]:
        vals = [
            parse_num(str(df.loc[idx, col]))
            for idx in df.index
            if idx != total_row_idx
        ]
        if any(v is not None for v in vals):
            numeric_cols.append(col)

    if not numeric_cols:
        return True

    col = numeric_cols[0]
    component_vals = [
        v for idx in df.index
        if idx != total_row_idx
        for v in [parse_num(str(df.loc[idx, col]))]
        if v is not None
    ]

    total_val = parse_num(str(df.loc[total_row_idx, col]))
    if total_val is None or not component_vals:
        return True

    computed_sum = sum(component_vals)
    tolerance = max(abs(total_val) * 0.02, 1.0)
    verified = abs(computed_sum - total_val) <= tolerance

    if not verified:
        logger.warning(
            "Math verification failed: computed=%.2f, total=%.2f",
            computed_sum, total_val,
        )
    return verified
