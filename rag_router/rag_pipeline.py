"""
Podcast RAG Pipeline, Core Module (Multi Transcript)

Handles: SRT/TXT parsing, cleaning, chunking, embedding, BM25,
hybrid retrieval (RRF) and cross encoder reranking.
Supports multiple transcript files and session restore from the rag_store folder.
"""

import re
import os
import json
import hashlib
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple, Dict, Optional

import numpy as np
from dotenv import load_dotenv

load_dotenv()

# Env driven defaults
_DEFAULT_CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", 500))
_DEFAULT_OVERLAP = int(os.getenv("RAG_OVERLAP", 80))
_DEFAULT_TOP_K = int(os.getenv("RAG_TOP_K", 20))
_DEFAULT_TOP_N = int(os.getenv("RAG_TOP_N", 5))

# Flush a segment after this many subtitle blocks even without end punctuation
_MAX_BLOCKS_PER_SEGMENT = 12


# Data structures

@dataclass
class SRTBlock:
    index: int
    start_time: str
    end_time: str
    text: str


@dataclass
class TextChunk:
    chunk_id: int
    text: str
    start_time: str
    end_time: str
    char_start: int
    char_end: int
    source: str
    token_count: int = 0


# Phase 1: Parsers

def parse_srt(file_path: str) -> List[SRTBlock]:
    """Parse a .srt file into structured blocks."""
    content = Path(file_path).read_text(encoding="utf-8-sig", errors="replace")
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    raw_blocks = re.split(r"\n\s*\n", content.strip())
    blocks: List[SRTBlock] = []

    for raw in raw_blocks:
        lines = raw.strip().splitlines()
        if len(lines) < 3:
            continue
        try:
            idx = int(lines[0].strip())
        except ValueError:
            continue

        time_match = re.match(
            r"(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2},\d{3})",
            lines[1].strip(),
        )
        if not time_match:
            continue

        start_time = time_match.group(1).replace(",", ".")
        end_time = time_match.group(2).replace(",", ".")
        text = " ".join(lines[2:]).strip()
        blocks.append(SRTBlock(index=idx, start_time=start_time, end_time=end_time, text=text))

    return blocks


def parse_txt(file_path: str) -> List[SRTBlock]:
    """Parse a plain text transcript. Paragraphs become blocks without real timestamps."""
    content = Path(file_path).read_text(encoding="utf-8-sig", errors="replace")
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", content) if p.strip()]
    return [
        SRTBlock(
            index=i + 1,
            start_time="00:00:00.000",
            end_time="00:00:00.000",
            text=" ".join(p.split()),
        )
        for i, p in enumerate(paragraphs)
    ]


def parse_pdf(file_path: str) -> List[SRTBlock]:
    """Extract PDF pages as text blocks with page-level timestamps."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF support requires the 'pypdf' package.") from exc

    reader = PdfReader(file_path)
    blocks: List[SRTBlock] = []
    for page_number, page in enumerate(reader.pages, 1):
        text = " ".join((page.extract_text() or "").split())
        if len(text) >= 3:
            blocks.append(SRTBlock(
                index=page_number,
                start_time=f"page-{page_number}",
                end_time=f"page-{page_number}",
                text=text,
            ))
    return blocks


def parse_url(file_path: str) -> List[SRTBlock]:
    """Extract readable text from downloaded HTML and split it into blocks."""
    try:
        from bs4 import BeautifulSoup
    except ImportError as exc:
        raise RuntimeError("URL support requires the 'beautifulsoup4' package.") from exc

    html = Path(file_path).read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    paragraphs = [
        " ".join(p.split())
        for p in soup.stripped_strings
        if len(" ".join(p.split())) >= 3
    ]
    return [
        SRTBlock(
            index=i + 1,
            start_time="00:00:00.000",
            end_time="00:00:00.000",
            text=text,
        )
        for i, text in enumerate(paragraphs)
    ]


# Phase 2: Cleaning and reconstruction

def clean_srt_blocks(blocks: List[SRTBlock]) -> List[SRTBlock]:
    """Clean noise from auto generated transcripts."""
    noise_patterns = [
        r"\(Transcribed by.*?\)",
        r"\[.*?\]",
        r"♪.*?♪",
        r"<[^>]+>",
    ]
    cleaned: List[SRTBlock] = []
    for block in blocks:
        text = block.text
        for pattern in noise_patterns:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) < 3:
            continue
        cleaned.append(
            SRTBlock(
                index=block.index,
                start_time=block.start_time,
                end_time=block.end_time,
                text=text,
            )
        )
    return cleaned


def reconstruct_full_text(blocks: List[SRTBlock]) -> list:
    """Merge SRT blocks into continuous sentence segments with timestamps."""
    if not blocks:
        return []

    segments = []
    buffer: List[str] = []
    buffer_start: Optional[str] = None
    buffer_end: Optional[str] = None

    for block in blocks:
        text = block.text
        if buffer_start is None:
            buffer_start = block.start_time
        buffer.append(text)
        buffer_end = block.end_time

        stripped = text.rstrip("\"'”’)")
        sentence_end = bool(stripped) and stripped[-1] in ".!?"
        if sentence_end or len(buffer) >= _MAX_BLOCKS_PER_SEGMENT:
            segments.append(
                {
                    "text": " ".join(buffer),
                    "start_time": buffer_start,
                    "end_time": buffer_end,
                }
            )
            buffer, buffer_start, buffer_end = [], None, None

    if buffer:
        segments.append(
            {
                "text": " ".join(buffer),
                "start_time": buffer_start or blocks[0].start_time,
                "end_time": buffer_end or blocks[-1].end_time,
            }
        )
    return segments


# Phase 3: Chunking

def chunk_segments(
    segments: list,
    chunk_size: int = 500,
    overlap: int = 80,
    source_name: str = "podcast",
) -> List[TextChunk]:
    """Sliding window chunking over reconstructed segments."""
    if not segments:
        return []

    try:
        import tiktoken

        enc = tiktoken.get_encoding("cl100k_base")

        def count_tokens(t: str) -> int:
            return len(enc.encode(t))

    except Exception:

        def count_tokens(t: str) -> int:
            return max(1, len(t.split()))

    # Flatten to words, remembering which segment each word came from
    words: List[str] = []
    word_seg: List[int] = []
    for i, seg in enumerate(segments):
        for w in seg["text"].split():
            words.append(w)
            word_seg.append(i)

    if not words:
        return []

    # Character offset of every word in the full text
    offsets: List[int] = []
    pos = 0
    for w in words:
        offsets.append(pos)
        pos += len(w) + 1

    # Per word token cost, computed once (fast and close to the true count)
    tok = [count_tokens(" " + w) for w in words]
    n = len(words)

    chunks: List[TextChunk] = []
    chunk_id = 0
    i = 0

    while i < n:
        j = i
        total = 0
        while j < n:
            candidate = " ".join(words[i : j + 1])
            if count_tokens(candidate) > chunk_size and j > i:
                break
            total += tok[j]
            j += 1

        chunk_text = " ".join(words[i:j])
        chunks.append(
            TextChunk(
                chunk_id=chunk_id,
                text=chunk_text,
                start_time=segments[word_seg[i]]["start_time"],
                end_time=segments[word_seg[j - 1]]["end_time"],
                char_start=offsets[i],
                char_end=offsets[j - 1] + len(words[j - 1]),
                source=source_name,
                token_count=total,
            )
        )
        chunk_id += 1

        if j >= n:
            break

        # Step back from the end of this window to build the overlap
        back = j
        acc = 0
        while back > i + 1:
            candidate_tokens = tok[back - 1]
            if acc + candidate_tokens > overlap:
                break
            acc += candidate_tokens
            back -= 1
        i = back  # always greater than the previous i, so the loop always advances

    return chunks


# Phase 4: Vector store (ChromaDB)

class VectorStore:
    # BGE models expect this instruction on queries only, not on documents
    QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

    def __init__(self, persist_dir: str = "./chroma_db", collection_name: str = "podcast_rag"):
        import chromadb

        self.client = chromadb.PersistentClient(path=persist_dir)
        self.collection_name = collection_name
        self._embedder = None

    def _get_embedder(self):
        if self._embedder is None:
            from sentence_transformers import SentenceTransformer

            print("Loading embedding model (BAAI/bge-small-en-v1.5)....")
            self._embedder = SentenceTransformer("BAAI/bge-small-en-v1.5")
        return self._embedder

    def _get_collection(self):
        return self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        model = self._get_embedder()
        return model.encode(
            texts,
            batch_size=32,
            show_progress_bar=True,
            normalize_embeddings=True,
        ).tolist()

    def embed_query(self, query: str) -> List[float]:
        model = self._get_embedder()
        return model.encode(self.QUERY_PREFIX + query, normalize_embeddings=True).tolist()

    def is_indexed(self, source_name: str) -> bool:
        collection = self._get_collection()
        found = collection.get(where={"source": source_name}, limit=1)
        return bool(found["ids"])

    def index_chunks(self, chunks: List[TextChunk], source_id: str):
        """Embed and upsert chunks into ChromaDB. Skips if the source is already indexed."""
        if not chunks:
            print(f"No chunks to index for source '{source_id}'.")
            return None

        collection = self._get_collection()

        if self.is_indexed(chunks[0].source):
            print(f"Source '{chunks[0].source}' already indexed. Skipping embedding.")
            return collection

        ids = [f"{source_id}_{c.chunk_id}" for c in chunks]
        texts = [c.text for c in chunks]
        embeddings = self.embed_texts(texts)
        metadatas = [
            {
                "source": c.source,
                "chunk_id": c.chunk_id,
                "start_time": c.start_time,
                "end_time": c.end_time,
                "token_count": c.token_count,
            }
            for c in chunks
        ]

        for i in range(0, len(chunks), 100):
            collection.upsert(
                ids=ids[i : i + 100],
                embeddings=embeddings[i : i + 100],
                documents=texts[i : i + 100],
                metadatas=metadatas[i : i + 100],
            )

        print(f"✅ Indexed {len(chunks)} chunks into ChromaDB")
        return collection

    def dense_search(self, query: str, top_k: int = 20) -> List[Tuple[str, dict, float]]:
        """Dense vector search. Returns (text, metadata, score) tuples."""
        try:
            collection = self.client.get_collection(self.collection_name)
        except Exception:
            return []

        count = collection.count()
        if count == 0:
            return []

        query_emb = self.embed_query(query)
        results = collection.query(
            query_embeddings=[query_emb],
            n_results=min(top_k, count),
            include=["documents", "metadatas", "distances"],
        )

        return [
            (doc, meta, 1.0 - dist)
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            )
        ]


# Phase 5: BM25 sparse retrieval

class BM25Index:
    def __init__(self):
        self.bm25 = None
        self.chunks: List[TextChunk] = []

    def build(self, chunks: List[TextChunk]):
        if not chunks:
            return
        from rank_bm25 import BM25Okapi

        self.chunks = list(chunks)
        tokenized = [self._tok(c.text) for c in self.chunks]
        self.bm25 = BM25Okapi(tokenized)
        print(f"✅ BM25 index built over {len(self.chunks)} chunks")

    def _tok(self, text: str) -> List[str]:
        return re.sub(r"[^\w\s]", "", text.lower()).split()

    def search(self, query: str, top_k: int = 20) -> List[Tuple[str, dict, float]]:
        if self.bm25 is None or not self.chunks:
            return []
        scores = self.bm25.get_scores(self._tok(query))
        top_idx = np.argsort(scores)[::-1][:top_k]
        return [
            (
                self.chunks[i].text,
                {
                    "source": self.chunks[i].source,
                    "chunk_id": self.chunks[i].chunk_id,
                    "start_time": self.chunks[i].start_time,
                    "end_time": self.chunks[i].end_time,
                    "token_count": self.chunks[i].token_count,
                },
                float(scores[i]),
            )
            for i in top_idx
            if scores[i] > 0
        ]


# Phase 6: Hybrid retrieval with RRF

def reciprocal_rank_fusion(
    dense_hits: List[Tuple[str, dict, float]],
    sparse_hits: List[Tuple[str, dict, float]],
    k: int = 60,
    dense_weight: float = 0.6,
    sparse_weight: float = 0.4,
) -> List[Tuple[str, dict, float]]:
    """
    Reciprocal Rank Fusion over dense and sparse results.
    Uses a composite key (source + chunk_id) to avoid cross transcript collisions.
    """
    scores: Dict[str, float] = {}
    docs: Dict[str, Tuple] = {}

    for rank, (text, meta, _) in enumerate(dense_hits):
        cid = f"{meta.get('source', '')}_{meta.get('chunk_id', rank)}"
        scores[cid] = scores.get(cid, 0.0) + dense_weight / (k + rank + 1)
        docs[cid] = (text, meta)

    for rank, (text, meta, _) in enumerate(sparse_hits):
        cid = f"{meta.get('source', '')}_{meta.get('chunk_id', rank)}"
        scores[cid] = scores.get(cid, 0.0) + sparse_weight / (k + rank + 1)
        docs[cid] = (text, meta)

    return [
        (docs[cid][0], docs[cid][1], scores[cid])
        for cid in sorted(scores, key=lambda x: scores[x], reverse=True)
    ]


# Phase 7: Cross encoder reranking

class Reranker:
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self._model = None
        self.model_name = model_name

    def _load(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder

            print("Loading reranker model........")
            self._model = CrossEncoder(self.model_name)

    def rerank(
        self,
        query: str,
        candidates: List[Tuple[str, dict, float]],
        top_n: int = 5,
    ) -> List[Tuple[str, dict, float]]:
        if not candidates:
            return []
        self._load()
        scores = self._model.predict([(query, text) for text, _, _ in candidates])
        ranked = sorted(zip(scores, candidates), key=lambda x: x[0], reverse=True)
        return [(text, meta, float(score)) for score, (text, meta, _) in ranked[:top_n]]


# Full pipeline orchestrator (multi transcript)

class PodcastRAG:
    def __init__(
        self,
        persist_dir: str = "./rag_store",
        chunk_size: int = _DEFAULT_CHUNK_SIZE,
        overlap: int = _DEFAULT_OVERLAP,
        top_k_retrieve: int = _DEFAULT_TOP_K,
        top_n_rerank: int = _DEFAULT_TOP_N,
    ):
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)

        self.chunk_size = chunk_size
        self.overlap = overlap
        self.top_k_retrieve = top_k_retrieve
        self.top_n_rerank = top_n_rerank

        print(
            f"RAG Config: chunk_size={chunk_size}, overlap={overlap}, "
            f"top_k={top_k_retrieve}, top_n={top_n_rerank}"
        )

        self.vector_store = VectorStore(persist_dir=str(self.persist_dir / "chroma"))
        self.bm25_index = BM25Index()
        self.reranker = Reranker()

        self._all_chunks: List[TextChunk] = []
        self._ingested_sources: Dict[str, dict] = {}

    @property
    def has_data(self) -> bool:
        return bool(self._all_chunks)

    def list_sources(self) -> List[dict]:
        return list(self._ingested_sources.values())

    # Ingestion

    def ingest(self, file_path: str, source_name: str | None = None) -> dict:
        """
        Ingest one SRT, TXT, PDF, or downloaded web page.
        Returns a stats dict. Skips re-ingestion within the same session.
        """
        path = Path(file_path)
        source_name = source_name or path.stem

        if source_name in self._ingested_sources:
            print(f"⏩ '{source_name}' already loaded this session.")
            return {**self._ingested_sources[source_name], "already_loaded": True}

        chunks_path = self.persist_dir / f"{self._hash(source_name)}_chunks.json"
        stats: dict = {"source": source_name}

        if chunks_path.exists():
            print(f"📦 Loading cached chunks for: {source_name}")
            source_chunks = self._load_source_chunks(chunks_path)
            stats["cached"] = True
        else:
            print(f"Processing: {source_name}")
            extension = path.suffix.lower()
            if extension == ".txt":
                blocks = parse_txt(file_path)
            elif extension == ".srt":
                blocks = parse_srt(file_path)
            elif extension == ".pdf":
                blocks = parse_pdf(file_path)
            elif extension in {".html", ".htm"}:
                blocks = parse_url(file_path)
            else:
                raise ValueError(f"Unsupported file format: {extension}")
            stats["raw_blocks"] = len(blocks)
            blocks = clean_srt_blocks(blocks)
            stats["clean_blocks"] = len(blocks)
            segments = reconstruct_full_text(blocks)
            stats["segments"] = len(segments)
            source_chunks = chunk_segments(
                segments, self.chunk_size, self.overlap, source_name
            )
            if not source_chunks:
                raise ValueError(f"No usable text found in '{path.name}'.")
            stats["cached"] = False
            self._save_source_chunks(source_chunks, chunks_path)

        # Always safe to call: it skips embedding when the source is already in ChromaDB
        self.vector_store.index_chunks(source_chunks, self._hash(source_name))

        stats["chunks"] = len(source_chunks)
        self._all_chunks.extend(source_chunks)
        self._ingested_sources[source_name] = stats

        print(
            f"Rebuilding BM25 over {len(self._all_chunks)} total chunks "
            f"({len(self._ingested_sources)} source(s))......"
        )
        self.bm25_index.build(self._all_chunks)

        stats["total_chunks"] = len(self._all_chunks)
        stats["total_sources"] = len(self._ingested_sources)

        self._save_state()
        return stats

    # Retrieval

    def retrieve(self, query: str) -> List[Tuple[str, dict, float]]:
        """Hybrid retrieval and reranking across ALL ingested transcripts."""
        dense_hits = self.vector_store.dense_search(query, top_k=self.top_k_retrieve)
        sparse_hits = self.bm25_index.search(query, top_k=self.top_k_retrieve)
        fused = reciprocal_rank_fusion(dense_hits, sparse_hits)

        if not fused:
            return []

        return self.reranker.rerank(query, fused, top_n=self.top_n_rerank)

    def format_context(self, hits: List[Tuple[str, dict, float]]) -> str:
        """Format retrieved hits into a single context string for the LLM prompt."""
        if not hits:
            return "No relevant excerpts found."
        parts = []
        for i, (text, meta, _score) in enumerate(hits, 1):
            source = meta.get("source", "unknown")
            timestamp = f"{meta.get('start_time', '?')} to {meta.get('end_time', '?')}"
            parts.append(f"[Excerpt {i} | Source: {source} | Time: {timestamp}]\n{text}")
        return "\n\n".join(parts)

    # State persistence (survives page refresh and restarts)

    def _save_state(self):
        """Save the list of ingested source names so the next session can restore them."""
        state = {"ingested_sources": list(self._ingested_sources.keys())}
        (self.persist_dir / "rag_state.json").write_text(json.dumps(state))

    def load_state(self) -> bool:
        """
        Restore previously ingested sources from the rag_store folder.
        Returns True if any sources were restored.
        """
        state_path = self.persist_dir / "rag_state.json"
        if not state_path.exists():
            return False
        try:
            state = json.loads(state_path.read_text())
            for name in state.get("ingested_sources", []):
                if name in self._ingested_sources:
                    continue
                chunks_path = self.persist_dir / f"{self._hash(name)}_chunks.json"
                if not chunks_path.exists():
                    continue
                source_chunks = self._load_source_chunks(chunks_path)
                # Heals the vector index if the chroma folder was deleted
                self.vector_store.index_chunks(source_chunks, self._hash(name))
                self._all_chunks.extend(source_chunks)
                self._ingested_sources[name] = {
                    "source": name,
                    "chunks": len(source_chunks),
                    "cached": True,
                }

            if self._all_chunks:
                self.bm25_index.build(self._all_chunks)
                for v in self._ingested_sources.values():
                    v["total_chunks"] = len(self._all_chunks)
                    v["total_sources"] = len(self._ingested_sources)

            print(f"✅ Restored {len(self._ingested_sources)} ingested source(s) from disk cache.")
            return bool(self._ingested_sources)

        except Exception as e:
            print(f"Could not restore RAG state from disk: {e}")
            return False

    # Helpers

    def _hash(self, name: str) -> str:
        """Generate a short hash for a source name."""
        return hashlib.md5(name.encode()).hexdigest()[:10]

    def _save_source_chunks(self, chunks: List[TextChunk], path: Path):
        data = [
            {
                "chunk_id": c.chunk_id,
                "text": c.text,
                "start_time": c.start_time,
                "end_time": c.end_time,
                "char_start": c.char_start,
                "char_end": c.char_end,
                "source": c.source,
                "token_count": c.token_count,
            }
            for c in chunks
        ]
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2))

    def _load_source_chunks(self, path: Path) -> List[TextChunk]:
        return [TextChunk(**d) for d in json.loads(path.read_text())]