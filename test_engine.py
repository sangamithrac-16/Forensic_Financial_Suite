import asyncio
from engine.temporal_engine import TemporalEngine
from store.qdrant_store import QdrantStore
from engine.reranker import CohereReranker
from openai import AsyncOpenAI
import os

async def main():
    openai_client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY", ""))
    qdrant = QdrantStore(
        qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333"),
        openai_client=openai_client
    )
    reranker = CohereReranker()
    
    intent = {"intent_type": "temporal", "year_range": None, "sections": None}
    engine = TemporalEngine(qdrant, intent, reranker)
    try:
        async for item in engine.stream("compare revenue", ["apple", "microsoft"]):
            print(item)
    except Exception as e:
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
