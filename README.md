# Podcast RAG

Podcast RAG is a local retrieval-augmented generation application for searching and discussing podcast transcripts and web documents. It supports SRT, TXT, PDF, and URL content, combines dense vector retrieval with BM25, reranks results, and generates grounded answers through Groq or OpenAI.

## Features

- Upload multiple `.srt`, `.txt`, or `.pdf` sources
- Ingest public HTTP/HTTPS URLs
- Search across every loaded source
- Hybrid dense and sparse retrieval
- Cross-encoder reranking
- Timestamp and source metadata
- Multi-turn chat sessions
- Streamlit frontend for uploads, search, and chat
- FastAPI backend with API-key authentication
- Disk caching for ingested chunks and RAG state

## Project structure

```text
FastAPI/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── dependencies.py
│   ├── memory.py
│   ├── routers/
│   ├── schemas/
│   ├── services/
│   └── tests/
├── rag_router/
│   ├── app.py
│   ├── rag_pipeline.py
│   ├── requirements.txt
│   └── .env
├── export_project.py
├── requirement.md
├── README.md
└── .env.example
```

The application package is located at `app/`, so it is included in Git and imports normally.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Backend health and loaded source count |
| POST | `/ingest` | Upload a transcript or PDF, or submit a URL |
| POST | `/ask` | Retrieve and rerank relevant excerpts |
| POST | `/chat` | Generate a sourced answer with conversation memory |
| DELETE | `/chat/{session_id}` | Clear a chat session |

## Run with Docker Compose

Copy `.env.example` to `.env` in the project root and set `API_KEY` to a
private value. Add `GROQ_API_KEY` or `OPENAI_API_KEY` if you want to use those
providers. Then build and start both services:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Open the Streamlit app at `http://localhost:8501` or the API docs at
`http://localhost:8000/docs`. Compose keeps the RAG data and downloaded model
cache in named volumes. Stop the services with `docker compose down`; the
volumes remain available for the next start.

## Setup

### 1. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
python -m pip install -r rag_router/requirements.txt
```

### 3. Configure the environment

Copy the example environment file and update the values:

```powershell
Copy-Item .env.example rag_router/.env
```

Set a secure `API_KEY` and add provider keys only when required:

```dotenv
API_KEY=change-this-api-key
RAG_API_URL=http://127.0.0.1:8000
RAG_API_KEY=change-this-api-key
GROQ_API_KEY=your-groq-key
OPENAI_API_KEY=your-openai-key
```

### 4. Start FastAPI

```powershell
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open the API documentation at:

```text
http://127.0.0.1:8000/docs
```

### 5. Start Streamlit

In a second terminal:

```powershell
python -m streamlit run rag_router/app.py --server.address 127.0.0.1 --server.port 8501
```

Open:

```text
http://127.0.0.1:8501
```

## API authentication

Protected endpoints expect:

```text
X-API-Key: change-this-api-key
```

Enter the same key in the Streamlit sidebar.

## Running tests

```powershell
python -m pytest -q app/tests
```

## Git setup

```powershell
git init
git add .
git status
git commit -m "Initial commit"
```

Create a repository on GitHub, then connect it:

```powershell
git branch -M main
git remote add origin https://github.com/<username>/<repository>.git
git push -u origin main
```

## Security

- Never commit real API keys or `.env` files.
- Use `.env.example` to document variable names only.
- Rotate keys if they have been exposed.
- Validate and restrict URLs before production deployment.
