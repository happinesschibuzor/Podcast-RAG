# Requirements

## Runtime

- Python 3.11 or newer
- Windows, macOS, or Linux
- Internet access for LLM and model downloads
- Groq or OpenAI API key for chat answers

## Python dependencies

Install from the project requirements file:

```bash
python -m pip install -r rag_router/requirements.txt
```

Primary dependency groups:

- API: FastAPI, Uvicorn, python-multipart, Pydantic Settings
- Frontend: Streamlit, Requests
- RAG: ChromaDB, Sentence Transformers, rank-bm25, NumPy, tiktoken
- Document parsing: pypdf, BeautifulSoup4
- LLM providers: Groq, OpenAI
- Configuration: python-dotenv

## External services

- Groq API or OpenAI API for generated chat responses
- Hugging Face model access may be required for embedding and reranking models

## Supported sources

- `.srt` subtitle files
- `.txt` text transcripts
- `.pdf` PDF documents
- HTTP/HTTPS web pages
- PDF URLs and HTML URLs

## Hardware

- CPU is sufficient for development
- GPU is optional and may improve embedding and reranking speed

## Ports

- FastAPI: `127.0.0.1:8000`
- Streamlit: `127.0.0.1:8501`
