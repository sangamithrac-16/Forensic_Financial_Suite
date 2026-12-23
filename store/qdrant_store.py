"""
Dual Qdrant collection strategy.

  fis_text_{company_id}  — narrative chunks (MD&A, risk factors, CEO letters)
  fis_table_{company_id} — financial table chunks

HNSW tuned for financial document retrieval (high recall).
Payload indexes on fiscal_year, section, company_id, page_number,
contains_table, level — enables pre-filter BEFORE vector search.
"""

import hashlib
import logging
from typing import Optional

from openai import AsyncOpenAI  # type: ignore
from qdrant_client import AsyncQdrantClient  # type: ignore
from qdrant_client.models import (  # type: ignore
    Distance,
    FieldCondition,
    Filter,
    HnswConfigDiff,
    MatchValue,
    OptimizersConfigDiff,
    PayloadSchemaType,
    PointStruct,
    Range,
    VectorParams,
)

logger = logging.getLogger("QDRANT_STORE")

DENSE_DIM = 1536      # text-embedding-3-large
BATCH_SIZE = 50


class QdrantStore:
    def __init__(self, qdrant_url: str, openai_client: AsyncOpenAI):
        self.client = AsyncQdrantClient(url=qdrant_url)
        self.openai = openai_client

    # ─── Collection helpers ────────────────────────────────────────────────

    def _col(self, company_id: str, col_type: str = "text") -> str:
        safe = company_id.lower().replace(" ", "_").replace("-", "_")
        return f"fis_{col_type}_{safe}"

    async def ensure_collections(self, company_id: str) -> None:
        """Create text + table collections with payload indexes if absent."""
        for col_type in ("text", "table"):
            col_name = self._col(company_id, col_type)
            try:
                await self.client.get_collection(col_name)
                logger.info("Collection %s already exists", col_name)
                continue
            except Exception:
                pass  # collection does not exist yet — create it

            await self.client.create_collection(
                collection_name=col_name,
                vectors_config=VectorParams(
                    size=DENSE_DIM,
                    distance=Distance.COSINE,
                    on_disk=False,
                ),
                hnsw_config=HnswConfigDiff(
                    m=16,
                    ef_construct=200,
                    full_scan_threshold=10_000,
                ),
                optimizers_config=OptimizersConfigDiff(indexing_threshold=5_000),
            )

            index_specs = [
                ("fiscal_year",    PayloadSchemaType.INTEGER),
                ("section",        PayloadSchemaType.KEYWORD),
                ("company_id",     PayloadSchemaType.KEYWORD),
                ("page_number",    PayloadSchemaType.INTEGER),
                ("contains_table", PayloadSchemaType.BOOL),
                ("level",          PayloadSchemaType.KEYWORD),
                ("doc_hash",       PayloadSchemaType.KEYWORD),
            ]
            for field_name, schema_type in index_specs:
                await self.client.create_payload_index(col_name, field_name, schema_type)

            logger.info(
                "Created collection %s with %d payload indexes",
                col_name, len(index_specs),
            )

    # ─── Indexing ──────────────────────────────────────────────────────────

    async def index_chunks(self, chunks: list, company_id: str) -> None:
        text_chunks  = [c for c in chunks if not c.metadata.get("contains_table")]
        table_chunks = [c for c in chunks if c.metadata.get("contains_table")]

        await self._upsert_batch(text_chunks,  self._col(company_id, "text"))
        await self._upsert_batch(table_chunks, self._col(company_id, "table"))

        logger.info(
            "Indexed %d text + %d table chunks for %s",
            len(text_chunks), len(table_chunks), company_id,
        )

    async def _upsert_batch(self, chunks: list, collection: str) -> None:
        if not chunks:
            return

        for i in range(0, len(chunks), BATCH_SIZE):
            batch = chunks[i : i + BATCH_SIZE]
            texts = [c.text for c in batch]

            resp = await self.openai.embeddings.create(
                model="text-embedding-3-large",
                input=texts,
                dimensions=DENSE_DIM,
            )
            vectors = [e.embedding for e in resp.data]

            points = []
            for chunk, vec in zip(batch, vectors):
                # Deterministic integer ID from chunk_id (Qdrant requires integer or UUID)
                point_id = int(
                    hashlib.sha256(chunk.chunk_id.encode()).hexdigest()[:15], 16
                )
                points.append(
                    PointStruct(
                        id=point_id,
                        vector=vec,
                        payload={
                            "text":      chunk.text,
                            "chunk_id":  chunk.chunk_id,
                            "parent_id": chunk.parent_id,
                            **chunk.metadata,
                        },
                    )
                )

            await self.client.upsert(
                collection_name=collection,
                points=points,
                wait=True,
            )
            logger.info(
                "Upserted batch %d (%d chunks) to %s",
                i // BATCH_SIZE + 1, len(batch), collection,
            )

    # ─── Search ───────────────────────────────────────────────────────────

    async def search(
        self,
        query: str,
        company_id: str,
        col_type: str = "text",
        year_range: Optional[list[int]] = None,
        sections: Optional[list[str]] = None,
        top_k: int = 50,
    ) -> list[dict]:
        """
        Hybrid retrieval: metadata pre-filter FIRST (cheap, indexed),
        THEN semantic search (expensive). This is the key architecture decision
        that makes temporal and cross-entity queries correct and fast.
        """
        must_conditions = [
            FieldCondition(key="company_id", match=MatchValue(value=company_id.lower()))
        ]

        if year_range and len(year_range) == 2:
            must_conditions.append(
                FieldCondition(
                    key="fiscal_year",
                    range=Range(gte=year_range[0], lte=year_range[1]),
                )
            )

        if sections:
            # Use should (OR logic) to match any of the given sections
            should_conditions = [
                FieldCondition(key="section", match=MatchValue(value=s))
                for s in sections
            ]
            qdrant_filter = Filter(
                must=must_conditions,
                should=should_conditions,
            )
        else:
            qdrant_filter = Filter(must=must_conditions)

        # Embed query
        q_resp = await self.openai.embeddings.create(
            model="text-embedding-3-large",
            input=[query],
            dimensions=DENSE_DIM,
        )
        query_vector = q_resp.data[0].embedding

        collection = self._col(company_id, col_type)
        try:
            results = await self.client.search(
                collection_name=collection,
                query_vector=query_vector,
                query_filter=qdrant_filter,
                limit=top_k,
                with_payload=True,
            )
        except Exception as e:
            logger.warning("Qdrant search failed for %s: %s", collection, e)
            return []

        logger.info(
            "[QDRANT] %s | year=%s | sections=%s → %d candidates",
            collection, year_range, sections, len(results),
        )

        return [
            {
                "text":     r.payload["text"],
                "score":    r.score,
                "metadata": {k: v for k, v in r.payload.items() if k != "text"},
                "chunk_id": r.payload.get("chunk_id"),
            }
            for r in results
        ]

    # ─── Company listing ──────────────────────────────────────────────────

    async def list_companies(self) -> list[dict]:
        """Scan all collection names to derive indexed companies."""
        collections = await self.client.get_collections()
        companies: dict[str, set[int]] = {}
        for col in collections.collections:
            name = col.name  # e.g. fis_text_apple
            parts = name.split("_")
            if len(parts) >= 3 and parts[0] == "fis":
                company_id = "_".join(parts[2:])
                if company_id not in companies:
                    companies[company_id] = set()
        return [{"company_id": cid} for cid in companies]
