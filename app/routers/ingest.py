"""
POST /ingest - Upload a transcript file (.srt or .txt) to add it to the RAG index.

BackgroundTasks demo: after the file is ingested and the HTTP response is sent, 
'_log_ingestion' runs in the background to append a record to 'ingest_log.jsonl'.
The client doesn't wait for the log write - ut gets its response immediately.
"""

import json
import logging
import os
import uuid
import tempfile
import re
import asyncio
import functools
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlparse
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
import requests

from app.dependencies import get_executor, get_rag, verify_api_key
from app.schemas.ingest import IngestResponse
from app.services import rag_service

logger = logging.getLogger(__name__)
router = APIRouter()

_ALLOWED_EXTENSIONS = {".srt", ".txt", ".pdf"}
LOG_FILE = Path("ingest_log.jsonl")


# --------Background Task--------------------

def _log_ingestion(source: str, chunks: int, cached: bool) -> None:
    """
    Append one ingestion record to a JSONL log file (runs after the response)."""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "chunks": chunks,
        "cached": cached
    }
    with LOG_FILE.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    logger.debug("Ingestion logged: %s (%d chunks)", source, chunks)


# ---------------Route----------------

@router.post("/ingest", response_model=IngestResponse, tags=["Ingestion"])
async def ingest(
    background_tasks: BackgroundTasks,
    file: Optional[UploadFile] = File(default=None),
    url: Optional[str] = Form(default=None),
    rag=Depends(get_rag),
    executor=Depends(get_executor),
    _=Depends(verify_api_key)
):
    """
    Ingest a podcast transcript into the RAG index.
    
    -Accepts '.srt' {SubRip subtitle} or `.txt` files.
    -Returns chunks counts and whether the source was served from cache.
    -After the response is sent, ingestion stats are written to 
        `ingest_log.jsonl` as a **background task**
        """

    if not file and not url:
        raise HTTPException(status_code=400, detail="Provide a file or a URL.")

    if file:
        _, ext = os.path.splitext(file.filename or "")
    else:
        ext = ".html"

    if ext.lower() not in _ALLOWED_EXTENSIONS and ext.lower() not in {".html", ".htm"}:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext}'. Use .srt, .txt, or .pdf."
        )

    suffix = ext.lower()

    tmp_path = os.path.join(
        tempfile.gettempdir(),
        f"{uuid.uuid4().hex}{suffix}"
    )

    try:
        if file:
            contents = await file.read()
            source_name = os.path.splitext(file.filename or "uploaded")[0]
            with open(tmp_path, "wb") as f:
                f.write(contents)
        else:
            parsed_url = urlparse(url or "")
            if parsed_url.scheme not in {"http", "https"}:
                raise HTTPException(status_code=400, detail="URL must use http or https.")
            loop = asyncio.get_running_loop()
            request_call = functools.partial(
                requests.get,
                url,
                timeout=30,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            try:
                response = await loop.run_in_executor(executor, request_call)
                response.raise_for_status()
            except requests.RequestException as exc:
                raise HTTPException(status_code=400, detail=f"Could not download URL: {exc}") from exc
            content_type = response.headers.get("content-type", "").lower()
            if "pdf" in content_type:
                suffix = ".pdf"
                tmp_path = os.path.join(tempfile.gettempdir(), f"{uuid.uuid4().hex}{suffix}")
                content = response.content
            else:
                suffix = ".html"
                tmp_path = os.path.join(tempfile.gettempdir(), f"{uuid.uuid4().hex}{suffix}")
                content = response.text.encode("utf-8")
            with open(tmp_path, "wb") as f:
                f.write(content)
            host = parsed_url.netloc or "web"
            path_name = os.path.splitext(os.path.basename(parsed_url.path))[0]
            source_name = re.sub(r"[^A-Za-z0-9_-]+", "-", path_name or host).strip("-") or "web-page"

        stats = await rag_service.ingest_file(
            rag,
            executor,
            tmp_path,
            source_name,
        )

    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    # Fire-and-forget: log the ingestion event after the response is returned
    background_tasks.add_task(
        _log_ingestion,
        stats["source"],
        stats["chunks"],
        stats.get("cached", False)
    )

    return IngestResponse(
        source=stats["source"],
        chunks=stats["chunks"],
        cached=stats.get("cached", False),
        total_chunks=stats["total_chunks"],
        total_sources=stats["total_sources"]
    )