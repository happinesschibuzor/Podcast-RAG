import sys
from pathlib import Path

import pytest
from fastapi import FastAPI


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from app.dependencies import get_executor, get_rag, verify_api_key
from app.routers import ingest, query


@pytest.fixture
def rag():
    class FakeRAG:
        def ingest(self, file_path, source_name=None):
            return {
                "source": "sample",
                "chunks": 3,
                "cached": False,
                "total_chunks": 3,
                "total_sources": 1,
            }

        def retrieve(self, question):
            return [
                (
                    "The guest discussed practical AI systems.",
                    {
                        "source": "sample",
                        "start_time": "00:01:00.000",
                        "end_time": "00:01:12.000",
                    },
                    0.91,
                )
            ]

        def format_context(self, hits):
            return "[Excerpt 1 | Source: sample | Time: 00:01:00.000 to 00:01:12.000]\nThe guest discussed practical AI systems."

    return FakeRAG()


@pytest.fixture
def executor():
    from concurrent.futures import ThreadPoolExecutor

    pool = ThreadPoolExecutor(max_workers=1)
    yield pool
    pool.shutdown(wait=True)


@pytest.fixture
def test_app(rag, executor):
    app = FastAPI()
    app.include_router(ingest.router)
    app.include_router(query.router)

    app.dependency_overrides[get_rag] = lambda: rag
    app.dependency_overrides[get_executor] = lambda: executor
    app.dependency_overrides[verify_api_key] = lambda: None

    return app
