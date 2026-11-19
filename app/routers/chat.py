"""
POST /chat - Full RAG + LLM pipeline with conversation memory.

What's new vs the stateless version:
1.  Conversation memory - each request carries a `session_id`. The server
    loads the priot turns for that session, passes them to the LLM, then
    saves the new exchange. Follow-up questions work naturally.
2.  BackgroundTasks   - after the response is sent, FastAPI runs `_log_chat` in the background to write the turn to a JSONL file.
    The client never waits for the log write
    """

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import StreamingResponse

from app.dependencies import get_executor, get_rag, verify_api_key
from app import memory
from app.schemas.chat import ChatMessage, ChatRequest, ChatResponse
from app.schemas.query import SourceChunk
from app.services import rag_service


logger = logging.getLogger(__name__)
router = APIRouter()

LOG_FILE = Path("chat_log.jsonl")


# ---------------------Background Task-----------------

def _log_chat(session_id: str, query: str, answer: str) -> None:
    "Write one chat turn to a JSONL log file {runs after the response}"
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "query": query,
        "answer": answer
    }
    with LOG_FILE.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    logger.debug("Chat turn logged for session %s, session_id")



# ------------------LLM call (sync runs in thread pool) -----------------------

def _call_llm_sync(
        messages: list[ChatMessage],
        context: str,
        provider: str,
        api_key: str,
        active_sources: list
) -> str:

    if not context or context.strip() == "No relevant excerpts found.":
        return "I couldn't find relevant information in the transcripts to answer this question."

    source_list = ", ".join(active_sources) if active_sources else "Unknown"
    system_prompt = f"""You are a podcast transcript assistant. Answer questions using the transcript excerpts provided below, drawn from {len(active_sources)} transcript(s): {source_list}
    
STRICT RULES:
    1. ONLY use information explicitly present in the TRANSCRIPT EXCERPTS below.
    2. If the excerpts do not contain a clear answer, say: "This topic is not convered in the available transcripts.
    3. When answering, cite which source and approximate timestamp (e.g., "In [source_name] around 12:34, ....").
    4. If multiple transcripts discuss the same topic, compare or synthesize their perspective.
    5. Do NOT guess, infer, or use outside knowledge under any circumstances.
    
 TRANSCRIPT EXCERPTS:
{context}"""

    full_messages = [{"role": "system", "content": system_prompt}]
    full_messages+= [{"role": m.role, "content": m.content} for m in messages]

    if provider == "groq":
        from groq import Groq
        with Groq(api_key=api_key) as client:
            response = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=full_messages,
                max_tokens=1024,
                temperature=0.3
            )
            return response.choices[0].message.content
    else:
        from openai import OpenAI
        with OpenAI(api_key=api_key) as client:
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=full_messages,
                max_tokens=1024,
                temperature=0.3
            )
            return response.choices[0].message.content


def _build_llm_messages(
    messages: list[ChatMessage],
    context: str,
    active_sources: list,
) -> list:
    source_list = ", ".join(active_sources) if active_sources else "Unknown"
    system_prompt = f"""You are a podcast transcript assistant. Answer questions using the transcript excerpts provided below, drawn from {len(active_sources)} transcript(s): {source_list}

STRICT RULES:
1. ONLY use information explicitly present in the TRANSCRIPT EXCERPTS below.
2. If the excerpts do not contain a clear answer, say: "This topic is not covered in the available transcripts."
3. Cite the source and approximate timestamp when answering.
4. If multiple transcripts discuss the same topic, compare or synthesize their perspective.
5. Do NOT guess, infer, or use outside knowledge.

TRANSCRIPT EXCERPTS:
{context}"""

    return [{"role": "system", "content": system_prompt}] + [
        {"role": message.role, "content": message.content}
        for message in messages
    ]


def _call_llm_stream(
    messages: list[ChatMessage],
    context: str,
    provider: str,
    api_key: str,
    active_sources: list,
):
    full_messages = _build_llm_messages(messages, context, active_sources)

    if provider == "groq":
        from groq import Groq

        with Groq(api_key=api_key) as client:
            stream = client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=full_messages,
                max_tokens=1024,
                temperature=0.3,
                stream=True,
            )
            for chunk in stream:
                if chunk.choices:
                    token = chunk.choices[0].delta.content
                    if token:
                        yield token
    else:
        from openai import OpenAI

        with OpenAI(api_key=api_key) as client:
            stream = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=full_messages,
                max_tokens=1024,
                temperature=0.3,
                stream=True,
            )
            for chunk in stream:
                if chunk.choices:
                    token = chunk.choices[0].delta.content
                    if token:
                        yield token


# ------------- Route------------------------------------

@router.post("/chat", response_model=ChatResponse, tags=["Chat"])
async def chat(
    request: ChatRequest,
    background_task: BackgroundTasks,  # FastAPI injects this
    rag=Depends(get_rag),
    executor=Depends(get_executor),
    _=Depends(verify_api_key)
):
    """
    Full RAG + LLM pipeline with conversation memory.
    
    - If `seesion_id` is omitted a new session is created and its ID is
      returned so the client can pass it on subsequent requests.
    - Prior turns for the session are automatically included in the LLM
      context, enabling natural follow-up questions.
    - Ingestion logging is fired as a **background task** - the HTTP
      response is sent before the log write completed
    """

    # ----1. Session management------
    session_id = request.session_id or memory.new_session_id()
    history = memory.get_history(session_id)    # prior turns (may be empty)

    # ----2. RAG retrieval-----------------
    hits = await rag_service.retrieve_chunks(rag, executor, request.query)
    hits = hits[:request.top_k]

    if not hits:
        # save turn even when no sources are found so the session stay coherent
        user_msg = ChatMessage(role="user", content=request.query)
        ai_msg = ChatMessage(
            role="assistant",
            content="I couldn't find the relevant in the transcript to answer this question."
        )
        memory.save_turn(session_id, user_msg, ai_msg)
        background_task.add_task(
            _log_chat,
            session_id,
            request.query,
            ai_msg.content
        )
        return ChatResponse(answer=ai_msg.content, sources=[], total_hits=0, session_id=session_id)

    context = await rag_service.build_context(rag, executor, hits)
    active_sources = list(dict.fromkeys(
        meta.get("source", "unknown")
        for _text, meta, _score in hits
    ))


    # ----3. Build the message list: history + current user turn-------------
    message_for_llm = history + [ChatMessage(role="user", content=request.query)]

    # ----4. LLM call (runs in thread pool -never blocks the event loop)----------------
    loop = asyncio.get_event_loop()
    answer = await loop.run_in_executor(
        executor,
        _call_llm_sync,
        message_for_llm,
        context,
        request.provider,
        request.llm_api_key,
        active_sources
    )

    #----5. Persist the new turn----------------
    user_msg = ChatMessage(role="user", content=request.query)
    ai_msg = ChatMessage(role="assistant", content=answer)
    memory.save_turn(session_id, user_msg, ai_msg)


    #-----6. Background task: log without blocking the response----------
    background_task.add_task(_log_chat, session_id, request.query, answer)

    sources = [
          SourceChunk(
                    text=text,
                    source=meta.get("source", "unknown"),
                    start_time=meta.get("start_time", ""),
                    end_time=meta.get("end_time", ""),
                    score=round(score, 4)
          )
                for text, meta, score in hits
    ]
    return ChatResponse(answer=answer, sources=sources, total_hits=len(sources), session_id=session_id)


@router.post("/chat/stream", tags=["Chat"])
async def chat_stream(
    request: ChatRequest,
    background_task: BackgroundTasks,
    rag=Depends(get_rag),
    executor=Depends(get_executor),
    _=Depends(verify_api_key),
):
    session_id = request.session_id or memory.new_session_id()
    history = memory.get_history(session_id)

    hits = await rag_service.retrieve_chunks(rag, executor, request.query)
    hits = hits[:request.top_k]

    if not hits:
        answer = "I couldn't find relevant information in the transcripts to answer this question."
        user_msg = ChatMessage(role="user", content=request.query)
        ai_msg = ChatMessage(role="assistant", content=answer)
        memory.save_turn(session_id, user_msg, ai_msg)
        background_task.add_task(_log_chat, session_id, request.query, answer)

        def no_hits_stream():
            yield f"data: {json.dumps({'type': 'meta', 'session_id': session_id, 'sources': []})}\n\n"
            yield f"data: {json.dumps({'type': 'token', 'text': answer})}\n\n"
            yield "data: {\"type\": \"done\"}\n\n"

        return StreamingResponse(no_hits_stream(), media_type="text/event-stream")

    context = await rag_service.build_context(rag, executor, hits)
    active_sources = list(dict.fromkeys(
        meta.get("source", "unknown")
        for _text, meta, _score in hits
    ))
    sources = [
        SourceChunk(
            text=text,
            source=meta.get("source", "unknown"),
            start_time=meta.get("start_time", ""),
            end_time=meta.get("end_time", ""),
            score=round(score, 4),
        )
        for text, meta, score in hits
    ]
    source_payload = [source.model_dump() for source in sources]

    message_for_llm = history + [ChatMessage(role="user", content=request.query)]

    def event_stream():
        yield f"data: {json.dumps({'type': 'meta', 'session_id': session_id, 'sources': source_payload})}\n\n"

        answer_parts = []
        try:
            for token in _call_llm_stream(
                message_for_llm,
                context,
                request.provider,
                request.llm_api_key,
                active_sources,
            ):
                answer_parts.append(token)
                yield f"data: {json.dumps({'type': 'token', 'text': token}, ensure_ascii=False)}\n\n"
        except Exception as exc:
            error_message = f"LLM streaming failed: {exc}"
            yield f"data: {json.dumps({'type': 'error', 'text': error_message}, ensure_ascii=False)}\n\n"
            return

        answer = "".join(answer_parts)
        memory.save_turn(
            session_id,
            ChatMessage(role="user", content=request.query),
            ChatMessage(role="assistant", content=answer),
        )
        background_task.add_task(_log_chat, session_id, request.query, answer)
        yield "data: {\"type\": \"done\"}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.delete("/chat/{session_id}", tags=["Chat"], status_code=204)
async def clear_chat(session_id: str, _=Depends(verify_api_key)):
    """Delete all stored messages for a session"""
    memory.clear_session(session_id)


