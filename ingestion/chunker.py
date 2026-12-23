"""
Hierarchical 4-level chunker — the heart of the ingestion pipeline.

Levels:
  L0 — Document summary  (~2 000 tokens, 1 per doc)   → broad queries
  L1 — Section-level      (~3 500 tokens)              → section-scoped queries
  L2 — Paragraph chunks   (384 words / 48 overlap)     → semantic queries
  L3 — Table chunks       (1 table = 1 chunk, NEVER split mid-row) → metric queries

FIX: Financial tables are NEVER split at token boundaries. Each extracted table
is stored as a single L3 chunk regardless of size.

Every chunk carries full metadata for grounding:
  company_id, company_name, fiscal_year, section,
  page_number, bbox, level, doc_hash, contains_table.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Optional

# ─── Section detection patterns ───────────────────────────────────────────────

SECTION_REGEXES: dict[str, str] = {
    "risk_factors": r"(?i)item\s+1a|risk\s+factors",
    "mda":          r"(?i)item\s+7|management.{0,20}discussion",
    "financials":   r"(?i)item\s+8|financial\s+statements",
    "ceo_letter":   r"(?i)letter\s+to\s+shareholders|dear\s+shareholders|message\s+from\s+(?:the\s+)?(?:ceo|chairman)",
    "esg":          r"(?i)environmental|sustainability|esg|carbon\s+emissions",
    "footnotes":    r"(?i)notes?\s+to\s+(?:consolidated\s+)?financial",
    "business":     r"(?i)item\s+1\b|description\s+of\s+business",
}

GAAP_TERMS = [
    "revenue", "net income", "total assets", "total liabilities",
    "operating income", "gross profit", "ebitda", "cash equivalents",
    "total debt", "stockholders equity", "earnings per share",
    "operating margin", "free cash flow", "capex", "depreciation",
]

ESG_TERMS = [
    "carbon", "emissions", "ghg", "scope 1", "scope 2", "scope 3",
    "renewable energy", "sustainability", "diversity", "governance",
    "net zero", "water usage", "waste",
]


# ─── Data model ───────────────────────────────────────────────────────────────

@dataclass
class Chunk:
    text:      str
    chunk_id:  str = ""
    parent_id: Optional[str] = None
    level:     int = 2
    metadata:  dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.chunk_id:
            self.chunk_id = (
                "chunk_"
                + hashlib.sha256(self.text[:200].encode()).hexdigest()[:12]
            )


# ─── Chunker ──────────────────────────────────────────────────────────────────

class HierarchicalChunker:
    def __init__(self, doc_metadata: dict) -> None:
        """
        doc_metadata keys:
          company_id, company_name, fiscal_year, doc_type, doc_hash, filename
        """
        self.meta = doc_metadata

    def chunk(self, pages: list[dict]) -> list[Chunk]:
        """
        pages: list of {text, blocks, tables, page_num, engine_used}
        Returns all chunks across all levels, ready for embedding.
        """
        all_chunks: list[Chunk] = []

        full_text = "\n\n".join(p["text"] for p in pages)
        doc_id = f"doc_{self.meta['doc_hash'][:8]}"

        # ── L0: Document summary chunk
        doc_chunk = Chunk(
            text=full_text[:3_000],
            chunk_id=doc_id,
            level=0,
            metadata={
                **self.meta,
                "level":      "document",
                "section":    "full_document",
                "page_start": 1,
                "page_end":   len(pages),
                "page_number": 1,
                "bbox":       None,
            },
        )
        all_chunks.append(doc_chunk)

        # ── L1: Section chunks + L2: paragraph chunks within each section
        sections = self._detect_sections(pages)
        for section_name, section_pages in sections.items():
            if not section_pages:
                continue

            sec_text = "\n\n".join(p["text"] for p in section_pages)
            if not sec_text.strip():
                continue

            sec_id = f"sec_{self.meta['doc_hash'][:8]}_{section_name}"
            start_page = section_pages[0]["page_num"]
            end_page   = section_pages[-1]["page_num"]

            sec_chunk = Chunk(
                text=sec_text[:3_500],
                chunk_id=sec_id,
                parent_id=doc_id,
                level=1,
                metadata={
                    **self.meta,
                    "level":       "section",
                    "section":     section_name,
                    "page_start":  start_page,
                    "page_end":    end_page,
                    "page_number": start_page,
                    "bbox":        None,
                },
            )
            all_chunks.append(sec_chunk)

            para_chunks = self._make_paragraph_chunks(
                sec_text, sec_id, section_name, section_pages
            )
            all_chunks.extend(para_chunks)

        # ── L3: Table chunks (1 table = 1 chunk, NEVER split mid-row)
        for page in pages:
            for table in page.get("tables", []):
                tc = self._make_table_chunk(table, doc_id, page["page_num"])
                if tc:
                    all_chunks.append(tc)

        return all_chunks

    # ─── Section detection ────────────────────────────────────────────────

    def _detect_sections(self, pages: list[dict]) -> dict[str, list]:
        sections: dict[str, list] = {k: [] for k in SECTION_REGEXES}
        sections["other"] = []
        current = "other"

        for page in pages:
            preview = page["text"][:600]
            for sec_name, pattern in SECTION_REGEXES.items():
                if re.search(pattern, preview):
                    current = sec_name
                    break
            sections[current].append(page)

        return sections

    # ─── Paragraph chunking (L2) ──────────────────────────────────────────

    def _make_paragraph_chunks(
        self,
        text: str,
        parent_id: str,
        section: str,
        pages: list[dict],
    ) -> list[Chunk]:
        chunks: list[Chunk] = []
        words = text.split()

        WINDOW  = 384   # ~512 tokens
        OVERLAP = 48    # ~64 token overlap
        STEP    = WINDOW - OVERLAP

        for i in range(0, max(1, len(words) - OVERLAP), STEP):
            chunk_words = words[i : i + WINDOW]
            chunk_text  = " ".join(chunk_words).strip()

            if len(chunk_text) < 60:
                continue

            # Approximate which page this paragraph falls on
            progress  = i / max(1, len(words))
            pg_idx    = int(progress * len(pages))
            page_num  = pages[min(pg_idx, len(pages) - 1)]["page_num"] if pages else 0

            chunk_id = "para_" + hashlib.sha256(chunk_text[:100].encode()).hexdigest()[:10]

            esg_flags  = [t for t in ESG_TERMS  if t in chunk_text.lower()]
            gaap_flags = [t for t in GAAP_TERMS if t in chunk_text.lower()]
            has_nums   = bool(
                re.search(r"\$[\d,.]+|\d+%|\d{1,3}(?:,\d{3})+", chunk_text)
            )

            chunks.append(
                Chunk(
                    text=chunk_text,
                    chunk_id=chunk_id,
                    parent_id=parent_id,
                    level=2,
                    metadata={
                        **self.meta,
                        "level":           "paragraph",
                        "section":         section,
                        "chunk_index":     i // STEP,
                        "page_number":     page_num,
                        "bbox":            None,
                        "contains_numbers": has_nums,
                        "esg_keywords":    esg_flags,
                        "gaap_line_items": gaap_flags,
                        "contains_table":  False,
                    },
                )
            )

        return chunks

    # ─── Table chunk (L3) ─────────────────────────────────────────────────

    def _make_table_chunk(
        self, table: dict, parent_id: str, page_num: int
    ) -> Optional[Chunk]:
        """
        FIX: each table = exactly 1 chunk.
        Never splits mid-row. page_number and bbox always present.
        """
        md = table.get("markdown", "")
        if not md or not md.strip():
            return None

        chunk_id = "tbl_" + hashlib.sha256(md[:100].encode()).hexdigest()[:10]

        return Chunk(
            text=md,
            chunk_id=chunk_id,
            parent_id=parent_id,
            level=3,
            metadata={
                **self.meta,
                "level":          "table",
                "section":        "financial_table",
                "page_number":    table.get("page_number", page_num),  # FIX: explicit page
                "bbox":           table.get("bbox"),                    # FIX: explicit bbox
                "contains_table": True,
                "math_verified":  table.get("math_verified", False),
                "table_accuracy": table.get("accuracy", 0.0),
                "table_method":   table.get("method", "unknown"),
            },
        )
