from pydantic import BaseModel
from app.schemas.query import SourceChunk

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    query: str
    # If session_id is omitted the server creates a new session automatically.
    session_id: str | None = None
    provider: str = "groq"
    llm_api_key: str
    top_k: int = 5

class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceChunk]
    total_hits: int
    # Echo the session_id so the client can send it on the next turn
    session_id: str