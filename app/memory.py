"""
app/memory.py - In-memory conversation store for multi-turn chat sessions.

Each session is identified by a UUID hex string. Messages are stored as plain
ChatMessage dicts so they can be serialised without any LangChain dependency.

For production you would replace this with a Redis or database-backed store.
"""

import uuid
from collections import defaultdict

from app.schemas.chat import ChatMessage

# session_id → ordered list of messages (user + assistant alternating)
_sessions: dict[str, list[ChatMessage]] = defaultdict(list)

def new_session_id() -> str:
    return uuid.uuid4().hex

def get_history(session_id: str) -> list[ChatMessage]:
    """
    Return a copy of all messages in the session."""
    return list(_sessions[session_id])

def save_turn(session_id: str, user_msg: ChatMessage, ai_msg: ChatMessage) -> None:
    """Append one user/assistant exchange to the session"""
    _sessions[session_id].extend([user_msg, ai_msg])

def clear_session(session_id: str) -> None:
    """Delete the session - useful for a /chat/reset endpoint."""
    _sessions.pop(session_id, None)