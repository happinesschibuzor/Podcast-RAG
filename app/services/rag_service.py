"""
All blocking calls must go through run_in_executor - never call rag.* directly
from a route handles
"""

import asyncio

async def ingest_file(rag, executor, tmp_path: str, source_name: str | None = None) -> dict:
    """
    Run rag.ingest() in the thread pool.
    Return the stats dict produced by PodcastRAG.ingest().
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        executor,
        rag.ingest,
        tmp_path,
        source_name,
    )

async def retrieve_chunks(rag, executor, query: str) -> list:
    """
    Run rag.retrieve() in the thread pool.
    Returbs List[Tuple[str, dict, float]].
    """
    loop =asyncio.get_event_loop()
    return await loop.run_in_executor(executor, rag.retrieve, query)

async def build_context(rag, executor, hits: list) -> str:
    """
    Run rag.format_context() in the thread pool.
    Returns the formatted context string.
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(executor, rag.format_context, hits)