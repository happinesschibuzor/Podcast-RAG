
import os
import json
from textwrap import dedent

import requests
import streamlit as st


# =========================================================
# CONFIGURATION
# =========================================================

API_URL = os.getenv(
    "RAG_API_URL",
    "http://127.0.0.1:8000"
).rstrip("/")

DEFAULT_API_KEY = os.getenv(
    "RAG_API_KEY",
    "dev-key-123"
)

st.set_page_config(
    page_title="Podcast RAG",
    page_icon="🎙️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# =========================================================
# CUSTOM CSS
# =========================================================

st.markdown("""
<style>

/* ---------------- GLOBAL ---------------- */

@import url(
    'https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap'
);

:root {
    --primary: #7062c9;
    --primary-dark: #594bb3;
    --background: #f5f5f7;
    --white: #ffffff;
    --border: #e8e8ed;
    --text: #25252b;
    --muted: #777781;
}

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
    color: var(--text);
}

[data-testid="stAppViewContainer"] {
    background: var(--background);
}

[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    padding-top: 1.2rem;
    padding-bottom: 6rem;
    max-width: 100%;
}


/* ---------------- SIDEBAR ---------------- */

[data-testid="stSidebar"] {
    background: #ffffff;
    border-right: 1px solid var(--border);
    min-width: 285px;
    max-width: 285px;
}

[data-testid="stSidebar"] > div:first-child {
    padding-top: 1rem;
}

[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
    gap: 0.65rem;
}


/* ---------------- BRAND ---------------- */

.brand-container {
    padding: 0.2rem 0 1rem 0;
    border-bottom: 1px solid var(--border);
    margin-bottom: 0.7rem;
}

.brand-title {
    font-size: 1.35rem;
    font-weight: 800;
    color: var(--primary);
    letter-spacing: -0.7px;
}

.brand-subtitle {
    color: var(--muted);
    font-size: 0.72rem;
    margin-top: 3px;
}


/* ---------------- SECTION HEADINGS ---------------- */

.section-heading {
    font-size: 0.72rem;
    font-weight: 800;
    letter-spacing: 1px;
    color: #777781;
    text-transform: uppercase;
    margin-top: 0.6rem;
    margin-bottom: 0.2rem;
}


/* ---------------- SIDEBAR INPUTS ---------------- */

[data-testid="stSidebar"] input,
[data-testid="stSidebar"] textarea {
    border-radius: 8px !important;
    border: 1px solid var(--border) !important;
    background: #ffffff !important;
    font-size: 0.82rem !important;
}

[data-testid="stSidebar"] [data-baseweb="select"] {
    border-radius: 8px;
}

[data-testid="stSidebar"] label {
    font-size: 0.78rem !important;
    color: #555560 !important;
}


/* ---------------- UPLOAD AREA ---------------- */

[data-testid="stFileUploader"] {
    border: 1px dashed #d5d5df;
    border-radius: 12px;
    padding: 0.4rem;
    background: #fafaff;
}

[data-testid="stFileUploader"]:hover {
    border-color: var(--primary);
}


/* ---------------- BUTTONS ---------------- */

.stButton > button {
    border-radius: 9px;
    border: 1px solid var(--border);
    background: #ffffff;
    color: var(--text);
    font-weight: 600;
    font-size: 0.82rem;
    transition: all 0.2s ease;
}

.stButton > button:hover {
    border-color: var(--primary);
    color: var(--primary);
    background: #f7f5ff;
}

.stButton > button[kind="primary"] {
    background: var(--primary);
    color: white;
    border: none;
}

.stButton > button[kind="primary"]:hover {
    background: var(--primary-dark);
    color: white;
}


/* ---------------- MAIN HEADER ---------------- */

.main-header {
    background: #ffffff;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 0.85rem 1.2rem;
    margin-bottom: 1rem;
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.main-header-title {
    font-size: 1.05rem;
    font-weight: 750;
    color: #25252b;
}

.main-header-subtitle {
    font-size: 0.76rem;
    color: var(--muted);
    margin-top: 3px;
}

.online-dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    background: #35b779;
    border-radius: 50%;
    margin-right: 5px;
}


/* =========================================
   ANIMATED PODCAST WELCOME SCREEN
========================================= */

.welcome-container {
    min-height: 55vh;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    text-align: center;
    padding: 2rem 1rem;
}

.podcast-orb-wrapper {
    width: 190px;
    height: 190px;
    display: flex;
    justify-content: center;
    align-items: center;
    margin-bottom: 1.5rem;
    position: relative;
}

.podcast-orb {
    width: 125px;
    height: 125px;
    border-radius: 50%;
    background: radial-gradient(
        circle at 35% 30%,
        #c1b5ff,
        #7062c9 48%,
        #40338e 100%
    );

    display: flex;
    justify-content: center;
    align-items: center;

    color: white;
    font-size: 3.2rem;

    position: relative;
    z-index: 2;

    box-shadow:
        0 0 25px rgba(112, 98, 201, 0.45),
        0 0 55px rgba(112, 98, 201, 0.2);

    animation:
        floatOrb 3s ease-in-out infinite,
        pulseOrb 2.5s ease-in-out infinite;
}

.podcast-orb::before,
.podcast-orb::after {
    content: "";
    position: absolute;
    width: 145px;
    height: 145px;
    border: 2px solid rgba(112, 98, 201, 0.45);
    border-radius: 50%;
    animation: ripple 3s ease-out infinite;
}

.podcast-orb::after {
    animation-delay: 1.5s;
}

@keyframes floatOrb {
    0%, 100% {
        transform: translateY(0);
    }

    50% {
        transform: translateY(-14px);
    }
}

@keyframes pulseOrb {
    0%, 100% {
        box-shadow: 0 0 25px rgba(112, 98, 201, 0.4);
    }

    50% {
        box-shadow: 0 0 50px rgba(112, 98, 201, 0.75);
    }
}

@keyframes ripple {
    0% {
        transform: scale(0.8);
        opacity: 0.8;
    }

    100% {
        transform: scale(1.6);
        opacity: 0;
    }
}


/* ---------------- WELCOME TEXT ---------------- */

.welcome-badge {
    display: inline-block;
    background: #eeebff;
    color: #6656bd;
    padding: 7px 15px;
    border-radius: 30px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.5px;
    margin-bottom: 1rem;
}

.welcome-title {
    font-size: 1.8rem;
    font-weight: 800;
    color: #353344;
    margin-bottom: 0.6rem;
}

.welcome-description {
    max-width: 570px;
    font-size: 0.9rem;
    line-height: 1.8;
    color: var(--muted);
}

.welcome-features {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 10px;
    margin-top: 1.5rem;
}

.welcome-feature {
    display: inline-block;
    background: white;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 11px 15px;
    font-size: 0.78rem;
    color: #555560;
    transition: all 0.2s ease;
}

.welcome-feature:hover {
    border-color: var(--primary);
    transform: translateY(-3px);
}


/* ---------------- SUGGESTIONS ---------------- */

.suggestion-label {
    text-align: center;
    font-size: 0.78rem;
    font-weight: 600;
    color: var(--muted);
    margin: 1.2rem 0 0.6rem 0;
    letter-spacing: 0.5px;
}


/* ---------------- CHAT MESSAGES ---------------- */

[data-testid="stChatMessage"] {
    background: #ffffff;
    border: 1px solid var(--border);
    border-radius: 13px;
    padding: 1rem;
    margin-bottom: 0.8rem;
}

[data-testid="stChatMessage"]:nth-child(odd) {
    border-color: #e8e5fa;
}


/* ---------------- CHAT INPUT ---------------- */

[data-testid="stChatInput"] {
    background: white;
    border: 1px solid #dedee8;
    border-radius: 12px;
    box-shadow: 0 3px 12px rgba(0,0,0,0.04);
}

[data-testid="stChatInput"]:focus-within {
    border-color: var(--primary);
}


/* ---------------- SOURCE CARDS ---------------- */

.source-card {
    background: white;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 0.85rem;
    margin-bottom: 0.7rem;
}

.source-name {
    font-weight: 700;
    font-size: 0.85rem;
}

.source-time {
    font-size: 0.73rem;
    color: var(--muted);
    margin-top: 4px;
}

.source-text {
    font-size: 0.82rem;
    line-height: 1.6;
    margin-top: 0.6rem;
}

.source-score {
    font-size: 0.72rem;
    color: var(--primary);
}


/* ---------------- DIVIDERS ---------------- */

hr {
    border-color: var(--border);
}


/* ---------------- RESPONSIVENESS ---------------- */

@media (max-width: 768px) {

    .block-container {
        padding-left: 0.8rem;
        padding-right: 0.8rem;
    }

    .main-header-title {
        font-size: 0.9rem;
    }

    .welcome-title {
        font-size: 1.35rem;
    }

    .podcast-orb-wrapper {
        width: 155px;
        height: 155px;
    }

    .podcast-orb {
        width: 105px;
        height: 105px;
        font-size: 2.7rem;
    }

    .podcast-orb::before,
    .podcast-orb::after {
        width: 125px;
        height: 125px;
    }
}

@media (prefers-reduced-motion: reduce) {
    .podcast-orb,
    .podcast-orb::before,
    .podcast-orb::after {
        animation: none;
    }
}

</style>
""", unsafe_allow_html=True)


# =========================================================
# SESSION STATE
# =========================================================

defaults = {
    "session_id": None,
    "messages": [],
    "sources": [],
    "pending_prompt": None,
    "search_results": [],
}

for key, value in defaults.items():

    if key not in st.session_state:
        st.session_state[key] = value


# =========================================================
# API FUNCTIONS
# =========================================================

def api_get(path, headers):

    try:

        response = requests.get(
            f"{API_URL}{path}",
            headers=headers,
            timeout=10
        )

        response.raise_for_status()

        return response.json(), None

    except requests.RequestException as exc:

        return None, str(exc)


def api_post(path, headers, payload=None, files=None, data=None):

    try:

        response = requests.post(
            f"{API_URL}{path}",
            headers=headers,
            json=payload,
            files=files,
            data=data,
            timeout=180
        )

        response.raise_for_status()

        return response.json(), None

    except requests.RequestException as exc:

        detail = (
            exc.response.text
            if exc.response is not None
            else str(exc)
        )

        return None, detail


def api_post_stream(path, headers, payload):

    return requests.post(
        f"{API_URL}{path}",
        headers=headers,
        json=payload,
        stream=True,
        timeout=(10, 180),
    )


# =========================================================
# SIDEBAR
# =========================================================

with st.sidebar:

    # BRAND

    st.markdown("### 🎙️ Podcast RAG")
    st.caption("Multi-transcript · Hybrid Retrieval · Reranking")


    # CONFIGURATION

    st.markdown("**⚙ CONFIGURATION**")

    provider = st.selectbox(
        "LLM Provider",
        options=["openai", "groq"],
        format_func=lambda x: {
            "openai": "OpenAI (gpt-4o-mini)",
            "groq": "Groq"
        }[x]
    )

    provider_key = st.text_input(
        f"{provider.title()} API Key",
        type="password",
        placeholder="Enter your API key..."
    )

    api_key = st.text_input(
        "FastAPI Key",
        value=DEFAULT_API_KEY,
        type="password"
    )

    headers = {
        "X-API-Key": api_key
    }


    st.divider()


    # TRANSCRIPT UPLOAD

    st.markdown("**📁 UPLOAD TRANSCRIPTS**")

    uploads = st.file_uploader(
        "Drop .srt / .txt files here or click to browse",
        type=["srt", "txt", "pdf"],
        accept_multiple_files=True,
        label_visibility="collapsed"
    )

    if uploads:

        st.caption(
            f"{len(uploads)} file(s) selected"
        )

        if st.button(
            "Upload Transcripts",
            type="primary",
            use_container_width=True
        ):

            progress = st.progress(
                0,
                text="Uploading transcripts..."
            )

            errors = []

            for index, upload in enumerate(uploads):

                files = {
                    "file": (
                        upload.name,
                        upload.getvalue(),
                        upload.type or "text/plain"
                    )
                }

                result, error = api_post(
                    "/ingest",
                    headers,
                    files=files
                )

                if error:

                    errors.append(
                        f"{upload.name}: {error}"
                    )

                else:

                    st.success(
                        f"{result.get('source', upload.name)} "
                        f"· {result.get('chunks', 0)} chunks"
                    )

                progress.progress(
                    (index + 1) / len(uploads)
                )

            if errors:

                for error in errors:
                    st.error(error)

            else:

                st.success("All transcripts processed.")

            st.rerun()


    # WEB URL INGESTION

    web_url = st.text_input(
        "Or ingest a web URL",
        placeholder="https://example.com/article"
    )

    if st.button(
        "Ingest URL",
        use_container_width=True,
        disabled=not web_url.strip()
    ):

        result, error = api_post(
            "/ingest",
            headers,
            data={"url": web_url.strip()}
        )

        if error:

            st.error(error)

        else:

            st.success(
                f"{result.get('source', 'web page')} · "
                f"{result.get('chunks', 0)} chunks"
            )

            st.rerun()


    st.divider()


    # SEARCH

    with st.expander("🔎 Search Transcripts"):

        search_query = st.text_input(
            "Search query",
            placeholder="Search people, topics, quotes..."
        )

        search_top_k = st.slider(
            "Maximum results",
            min_value=1,
            max_value=20,
            value=8
        )

        if st.button(
            "Search",
            use_container_width=True
        ):

            if search_query.strip():

                result, error = api_post(
                    "/ask",
                    headers,
                    payload={
                        "query": search_query.strip(),
                        "top_k": search_top_k
                    }
                )

                if error:

                    st.error(error)

                else:

                    st.session_state.search_results = (
                        result.get("sources", [])
                    )

                    st.rerun()


        for source in st.session_state.search_results:

            st.markdown(
                f"**{source.get('source', 'Unknown')}**"
            )

            st.caption(
                source.get("text", "")[:300]
            )

            st.divider()


    # RESET

    st.divider()

    if st.button(
        "🗑️ Reset All",
        use_container_width=True
    ):

        if st.session_state.session_id:

            try:

                requests.delete(
                    f"{API_URL}/chat/"
                    f"{st.session_state.session_id}",
                    headers=headers,
                    timeout=10
                )

            except requests.RequestException:
                pass

        st.session_state.session_id = None
        st.session_state.messages = []
        st.session_state.sources = []
        st.session_state.pending_prompt = None
        st.session_state.search_results = []

        st.rerun()


# =========================================================
# API HEALTH
# =========================================================

health, health_error = api_get(
    "/health",
    headers
)

is_online = health is not None


# =========================================================
# MAIN HEADER
# =========================================================

col1, col2 = st.columns([5, 1])

with col1:

    st.markdown("## Chat with your Transcripts")
    st.caption("Upload transcripts to get started")

    if is_online:
        st.caption("🟢 Backend connected")
    else:
        st.caption("🔴 Backend disconnected")

with col2:

    if st.button(
        "Clear chat",
        use_container_width=True
    ):

        if st.session_state.session_id:

            try:

                requests.delete(
                    f"{API_URL}/chat/"
                    f"{st.session_state.session_id}",
                    headers=headers,
                    timeout=10
                )

            except requests.RequestException:
                pass

        st.session_state.session_id = None
        st.session_state.messages = []
        st.session_state.sources = []
        st.session_state.pending_prompt = None

        st.rerun()


if not is_online:

    st.error(
        "FastAPI backend is unavailable. "
        "Please start your API server."
    )


# =========================================================
# WELCOME SCREEN
# =========================================================

if not st.session_state.messages:

    st.html(dedent("""
    <div class="welcome-container">

        <div class="podcast-orb-wrapper">

            <div class="podcast-orb">
                🎙️
            </div>

        </div>

        <div class="welcome-badge">
            ✨ YOUR AI PODCAST ASSISTANT
        </div>

        <div class="welcome-title">
            Welcome to Podcast RAG
        </div>

        <div class="welcome-description">
            Your conversations, made searchable and intelligent.
            Ask questions, discover hidden insights, and explore
            information across all your podcast transcripts.
        </div>

        <div class="welcome-features">

            <span class="welcome-feature">
                🎧 Podcast Intelligence
            </span>

            <span class="welcome-feature">
                🔎 Smart Search
            </span>

            <span class="welcome-feature">
                🤖 AI-Powered Answers
            </span>

        </div>

    </div>
    """))


    st.markdown(
        "<div class='suggestion-label'>"
        "GET STARTED — TRY ASKING"
        "</div>",
        unsafe_allow_html=True
    )

    suggestions = [
        "What are the main themes discussed?",
        "How do guests' views on AI compare?",
        "What was said about autonomous vehicles?",
        "Key insights about the future of AI?"
    ]

    col1, col2 = st.columns(2)

    for index, question in enumerate(suggestions):

        target = col1 if index % 2 == 0 else col2

        with target:

            if st.button(
                question,
                use_container_width=True,
                key=f"suggestion_{index}"
            ):

                st.session_state.pending_prompt = question

                st.rerun()


# =========================================================
# CHAT HISTORY
# =========================================================

for message in st.session_state.messages:

    avatar = (
        "🧑‍💻"
        if message["role"] == "user"
        else "🎙️"
    )

    with st.chat_message(
        message["role"],
        avatar=avatar
    ):

        st.markdown(message["content"])


# =========================================================
# CHAT INPUT
# =========================================================

prompt = st.chat_input(
    "Ask anything across all transcripts..."
)

if st.session_state.pending_prompt:

    prompt = st.session_state.pending_prompt

    st.session_state.pending_prompt = None


# =========================================================
# PROCESS USER QUERY
# =========================================================

if prompt:

    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    with st.chat_message(
        "user",
        avatar="🧑‍💻"
    ):

        st.markdown(prompt)


    if not provider_key:

        with st.chat_message(
            "assistant",
            avatar="🎙️"
        ):

            st.warning(
                "Please enter your LLM API key "
                "in the sidebar."
            )


    elif not is_online:

        with st.chat_message(
            "assistant",
            avatar="🎙️"
        ):

            st.error(
                "Cannot connect to the FastAPI backend."
            )


    else:

        payload = {

            "query": prompt,

            "session_id": st.session_state.session_id,

            "provider": provider,

            "llm_api_key": provider_key,

            "top_k": 5
        }

        with st.chat_message(
            "assistant",
            avatar="🎙️"
        ):

            answer_placeholder = st.empty()
            streamed_answer = ""

            try:

                response = api_post_stream(
                    "/chat/stream",
                    headers,
                    payload,
                )

                response.raise_for_status()

                for raw_line in response.iter_lines(
                    decode_unicode=True
                ):

                    if (
                        not raw_line
                        or not raw_line.startswith("data:")
                    ):
                        continue

                    event = json.loads(
                        raw_line.removeprefix("data:").strip()
                    )

                    event_type = event.get("type")


                    if event_type == "meta":

                        st.session_state.session_id = (
                            event.get("session_id")
                        )

                        st.session_state.sources = (
                            event.get("sources", [])
                        )


                    elif event_type == "token":

                        streamed_answer += event.get("text", "")

                        answer_placeholder.markdown(
                            streamed_answer + "▌"
                        )


                    elif event_type == "error":

                        st.error(
                            event.get(
                                "text",
                                "Streaming failed."
                            )
                        )


                    elif event_type == "done":

                        break


                answer_placeholder.markdown(
                    streamed_answer
                )

                if streamed_answer:

                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": streamed_answer,
                    })


            except requests.RequestException as exc:

                detail = (
                    exc.response.text
                    if exc.response is not None
                    else str(exc)
                )

                st.error(detail)

            except (ValueError, KeyError) as exc:

                st.error(
                    f"Invalid response received from the API: {exc}"
                )


# =========================================================
# ANSWER SOURCES
# =========================================================

if st.session_state.sources:

    st.divider()

    st.markdown("### 📚 Retrieved Sources")

    st.caption(
        "Transcript excerpts used to generate the answer."
    )

    for index, source in enumerate(
        st.session_state.sources,
        start=1
    ):

        with st.container(border=True):

            st.markdown(
                f"**{index}. {source.get('source', 'Unknown')}**"
            )

            st.caption(
                f"{source.get('start_time', '')} "
                f"— {source.get('end_time', '')}"
            )

            st.write(
                source.get("text", "")
            )
