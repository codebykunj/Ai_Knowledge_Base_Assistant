import streamlit as st
import requests
import json
import os
import time

API_URL = os.environ.get("API_URL", "http://localhost:8000")


def _request_with_retry(method, url, max_retries=3, backoff=1.0, **kwargs):
    """Make an HTTP request with retry logic and exponential backoff."""
    last_exception = None
    for attempt in range(max_retries):
        try:
            response = requests.request(method, url, timeout=30, **kwargs)
            return response
        except requests.exceptions.ConnectionError as e:
            last_exception = e
            if attempt < max_retries - 1:
                wait_time = backoff * (2 ** attempt)
                time.sleep(wait_time)
    raise last_exception


# ── Page Config ────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="KnowledgeBase AI",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS — Dark theme with teal accent ──────────────────────────────

st.markdown("""
<style>
    /* ── Base Dark Theme ─────────────────────────────────────────────── */
    .stApp {
        background-color: #0f1117;
        color: #e0e0e0;
    }

    /* ── Sidebar ─────────────────────────────────────────────────────── */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #1a1d29 0%, #0f1117 100%);
        border-right: 1px solid #2d3348;
    }
    section[data-testid="stSidebar"] .stMarkdown h1,
    section[data-testid="stSidebar"] .stMarkdown h2,
    section[data-testid="stSidebar"] .stMarkdown h3 {
        color: #5eead4;
    }

    /* ── Header ──────────────────────────────────────────────────────── */
    .main-header {
        text-align: center;
        padding: 1.5rem 0 1rem 0;
    }
    .main-header h1 {
        font-size: 2rem;
        font-weight: 700;
        color: #f0f0f0;
        margin-bottom: 0.25rem;
    }
    .main-header p {
        color: #8b95a5;
        font-size: 0.95rem;
    }

    /* ── Confidence Badges ───────────────────────────────────────────── */
    .badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.5px;
        margin-left: 8px;
        vertical-align: middle;
    }
    .badge-high {
        background-color: rgba(16, 185, 129, 0.15);
        color: #34d399;
        border: 1px solid rgba(16, 185, 129, 0.3);
    }
    .badge-medium {
        background-color: rgba(245, 158, 11, 0.15);
        color: #fbbf24;
        border: 1px solid rgba(245, 158, 11, 0.3);
    }
    .badge-low {
        background-color: rgba(239, 68, 68, 0.15);
        color: #f87171;
        border: 1px solid rgba(239, 68, 68, 0.3);
    }

    /* ── Out-of-Scope Card ───────────────────────────────────────────── */
    .oos-card {
        background: rgba(239, 68, 68, 0.08);
        border: 1px solid rgba(239, 68, 68, 0.2);
        border-radius: 8px;
        padding: 1rem 1.25rem;
        margin: 0.5rem 0;
    }
    .oos-card h4 {
        color: #f87171;
        margin: 0 0 0.5rem 0;
        font-size: 0.9rem;
    }
    .oos-card ul {
        margin: 0;
        padding-left: 1.25rem;
    }
    .oos-card li {
        color: #a0aec0;
        font-size: 0.85rem;
        margin-bottom: 4px;
    }

    /* ── Stat Cards ──────────────────────────────────────────────────── */
    .stat-card {
        background: rgba(94, 234, 212, 0.06);
        border: 1px solid rgba(94, 234, 212, 0.15);
        border-radius: 8px;
        padding: 0.75rem;
        text-align: center;
        margin-bottom: 0.5rem;
    }
    .stat-card .stat-value {
        font-size: 1.5rem;
        font-weight: 700;
        color: #5eead4;
    }
    .stat-card .stat-label {
        font-size: 0.7rem;
        color: #8b95a5;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }

    /* ── SOP List Items ──────────────────────────────────────────────── */
    .sop-item {
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid #2d3348;
        border-radius: 6px;
        padding: 0.6rem 0.8rem;
        margin-bottom: 0.4rem;
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .sop-item .sop-icon {
        font-size: 1.1rem;
    }
    .sop-item .sop-name {
        color: #e0e0e0;
        font-size: 0.85rem;
        font-weight: 500;
    }
    .sop-item .sop-size {
        color: #6b7280;
        font-size: 0.7rem;
        margin-left: auto;
    }

    /* ── Feedback Buttons ────────────────────────────────────────────── */
    .feedback-row {
        display: flex;
        gap: 6px;
        margin-top: 4px;
    }

    /* ── Thinking Animation ──────────────────────────────────────────── */
    @keyframes pulse {
        0%, 100% { opacity: 0.4; }
        50% { opacity: 1; }
    }
    .thinking-dot {
        display: inline-block;
        width: 6px;
        height: 6px;
        border-radius: 50%;
        background-color: #5eead4;
        margin: 0 2px;
        animation: pulse 1.2s infinite;
    }
    .thinking-dot:nth-child(2) { animation-delay: 0.2s; }
    .thinking-dot:nth-child(3) { animation-delay: 0.4s; }

    /* ── Divider ─────────────────────────────────────────────────────── */
    .sidebar-divider {
        border: none;
        border-top: 1px solid #2d3348;
        margin: 1rem 0;
    }

    /* ── Hide default Streamlit branding ─────────────────────────────── */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
</style>
""", unsafe_allow_html=True)


# ── Helper Functions ───────────────────────────────────────────────────────

def get_confidence_badge(confidence: str) -> str:
    """Return an HTML badge for the confidence level."""
    css_class = {
        "HIGH": "badge-high",
        "MEDIUM": "badge-medium",
        "LOW": "badge-low",
    }.get(confidence, "badge-low")
    emoji = {"HIGH": "🟢", "MEDIUM": "🟡", "LOW": "🔴"}.get(confidence, "🔴")
    return f'<span class="badge {css_class}">{emoji} {confidence}</span>'


def get_file_icon(file_type: str) -> str:
    """Return an emoji icon based on file type."""
    icons = {"md": "📝", "pdf": "📄", "docx": "📋", "txt": "📃"}
    return icons.get(file_type, "📁")


def format_bytes(size: int) -> str:
    """Human-readable file size."""
    if size < 1024:
        return f"{size} B"
    elif size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def send_feedback(question: str, answer: str, rating: str, query_id: int):
    """Send feedback to the backend."""
    try:
        _request_with_retry(
            "POST", f"{API_URL}/feedback",
            json={
                "question": question,
                "answer": answer,
                "rating": rating,
                "query_id": query_id,
            }
        )
    except Exception:
        pass  # Non-critical; don't break UX for feedback failures


# ── Main Header ────────────────────────────────────────────────────────────

st.markdown("""
<div class="main-header">
    <h1>🧠 KnowledgeBase AI</h1>
    <p>Ask questions about internal SOPs and documents — powered by AI with confidence scoring</p>
</div>
""", unsafe_allow_html=True)


# ── Sidebar ────────────────────────────────────────────────────────────────

with st.sidebar:
    # ── Document Upload ──────────────────────────────────────────────────
    st.markdown("### 📤 Upload Document")
    uploaded_file = st.file_uploader(
        "Upload a new SOP (.pdf, .docx, .md, .txt)",
        type=["pdf", "docx", "md", "txt"],
        label_visibility="collapsed",
    )
    if st.button("Upload & Index", use_container_width=True):
        if uploaded_file is not None:
            with st.spinner("Uploading and indexing..."):
                files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
                try:
                    response = _request_with_retry("POST", f"{API_URL}/upload", files=files)
                    if response.status_code == 200:
                        data = response.json()
                        st.success(f"✅ {data.get('chunks_added', 0)} chunks indexed from {uploaded_file.name}")
                    else:
                        st.error(f"Upload failed: {response.text}")
                except Exception as e:
                    st.error(f"Connection error: {e}")
        else:
            st.warning("Select a file first.")

    st.markdown('<hr class="sidebar-divider">', unsafe_allow_html=True)

    # ── SOP Explorer ─────────────────────────────────────────────────────
    st.markdown("### 📋 Available SOPs")
    try:
        doc_response = _request_with_retry("GET", f"{API_URL}/documents")
        if doc_response.status_code == 200:
            documents = doc_response.json()
            if documents:
                for doc in documents:
                    icon = get_file_icon(doc["file_type"])
                    size = format_bytes(doc["size_bytes"])
                    st.markdown(
                        f'<div class="sop-item">'
                        f'  <span class="sop-icon">{icon}</span>'
                        f'  <span class="sop-name">{doc["filename"]}</span>'
                        f'  <span class="sop-size">{size}</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
            else:
                st.info("No documents indexed yet.")
    except Exception:
        st.caption("⚠️ Could not load document list.")

    st.markdown('<hr class="sidebar-divider">', unsafe_allow_html=True)

    # ── Analytics Dashboard ──────────────────────────────────────────────
    st.markdown("### 📊 Analytics")
    try:
        analytics_resp = _request_with_retry("GET", f"{API_URL}/analytics")
        if analytics_resp.status_code == 200:
            stats = analytics_resp.json()

            # Stat cards row
            col1, col2 = st.columns(2)
            with col1:
                st.markdown(
                    f'<div class="stat-card">'
                    f'  <div class="stat-value">{stats["total_queries"]}</div>'
                    f'  <div class="stat-label">Total Queries</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with col2:
                st.markdown(
                    f'<div class="stat-card">'
                    f'  <div class="stat-value">{stats["out_of_scope_pct"]}%</div>'
                    f'  <div class="stat-label">Out of Scope</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            col3, col4 = st.columns(2)
            with col3:
                st.markdown(
                    f'<div class="stat-card">'
                    f'  <div class="stat-value">👍 {stats["feedback_up"]}</div>'
                    f'  <div class="stat-label">Helpful</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with col4:
                st.markdown(
                    f'<div class="stat-card">'
                    f'  <div class="stat-value">👎 {stats["feedback_down"]}</div>'
                    f'  <div class="stat-label">Not Helpful</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            # Top referenced SOPs
            if stats.get("top_sops"):
                st.markdown("**Most Referenced SOPs**")
                for sop_name, count in stats["top_sops"][:5]:
                    pct = int(count / max(stats["total_queries"], 1) * 100)
                    st.progress(pct / 100, text=f"{sop_name} ({count})")

            # Confidence distribution
            conf_dist = stats.get("confidence_distribution", {})
            if conf_dist:
                st.markdown("**Confidence Distribution**")
                for level in ["HIGH", "MEDIUM", "LOW"]:
                    cnt = conf_dist.get(level, 0)
                    emoji = {"HIGH": "🟢", "MEDIUM": "🟡", "LOW": "🔴"}[level]
                    st.caption(f"{emoji} {level}: {cnt}")

            # Recent Searches
            recent_queries = stats.get("recent_queries", [])
            if recent_queries:
                st.markdown('<hr class="sidebar-divider">', unsafe_allow_html=True)
                st.markdown("**🕒 Recent Searches**")
                for rq in recent_queries:
                    emoji = {"HIGH": "🟢", "MEDIUM": "🟡", "LOW": "🔴"}.get(rq.get("confidence", "MEDIUM"), "⚪")
                    q_text = rq.get("question", "")
                    st.caption(f"{emoji} {q_text}")

        else:
            st.caption("Analytics unavailable.")
    except Exception:
        st.caption("No analytics data yet.")


# ── Session State ──────────────────────────────────────────────────────────

if "messages" not in st.session_state:
    st.session_state.messages = []

if "message_metadata" not in st.session_state:
    # Parallel list storing confidence, query_id, etc. for each assistant message
    st.session_state.message_metadata = []


# ── Display Chat History ───────────────────────────────────────────────────

for i, message in enumerate(st.session_state.messages):
    with st.chat_message(message["role"]):
        if message["role"] == "assistant":
            # Find metadata for this assistant message
            meta = None
            meta_idx = 0
            for j in range(i + 1):
                if st.session_state.messages[j]["role"] == "assistant":
                    if meta_idx < len(st.session_state.message_metadata):
                        meta = st.session_state.message_metadata[meta_idx]
                    meta_idx += 1

            # Answer text with confidence badge
            confidence = meta.get("confidence", "MEDIUM") if meta else "MEDIUM"
            badge_html = get_confidence_badge(confidence)
            st.markdown(
                f'{message["content"]} {badge_html}',
                unsafe_allow_html=True,
            )

            # Out-of-scope card with suggested topics
            if meta and meta.get("is_out_of_scope") and meta.get("suggested_topics"):
                topics_html = "".join(f"<li>{t}</li>" for t in meta["suggested_topics"])
                st.markdown(
                    f'<div class="oos-card">'
                    f'  <h4>💡 Try asking about these topics instead:</h4>'
                    f'  <ul>{topics_html}</ul>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            # Sources expander
            if meta and meta.get("sources"):
                with st.expander("📚 View Sources"):
                    for source in meta["sources"]:
                        section = source.get("section", "N/A")
                        page = source.get("page", "N/A")
                        st.caption(f"• **{source.get('filename')}** — Section: {section}, Page: {page}")

            # Feedback buttons
            if meta and meta.get("query_id"):
                fb_key = f"fb_{meta['query_id']}"
                if fb_key not in st.session_state:
                    col_a, col_b, _ = st.columns([1, 1, 8])
                    with col_a:
                        if st.button("👍", key=f"up_{meta['query_id']}"):
                            send_feedback(
                                meta.get("question", ""),
                                message["content"],
                                "up",
                                meta["query_id"],
                            )
                            st.session_state[fb_key] = "up"
                            st.rerun()
                    with col_b:
                        if st.button("👎", key=f"down_{meta['query_id']}"):
                            send_feedback(
                                meta.get("question", ""),
                                message["content"],
                                "down",
                                meta["query_id"],
                            )
                            st.session_state[fb_key] = "down"
                            st.rerun()
                else:
                    voted = st.session_state[fb_key]
                    icon = "👍" if voted == "up" else "👎"
                    st.caption(f"{icon} Feedback recorded — thank you!")
        else:
            st.markdown(message["content"])


# ── Chat Input ─────────────────────────────────────────────────────────────

if prompt := st.chat_input("Ask a question about company SOPs..."):
    # Add user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # Generate assistant response
    with st.chat_message("assistant"):
        # Animated thinking indicator
        thinking_placeholder = st.empty()
        thinking_placeholder.markdown(
            '<span class="thinking-dot"></span>'
            '<span class="thinking-dot"></span>'
            '<span class="thinking-dot"></span>'
            ' Thinking...',
            unsafe_allow_html=True,
        )

        try:
            # Build chat history for conversation memory (last 5 exchanges)
            history_for_api = []
            for msg in st.session_state.messages[:-1]:  # exclude current question
                history_for_api.append({"role": msg["role"], "content": msg["content"]})
            history_for_api = history_for_api[-10:]  # last 5 pairs

            response = _request_with_retry(
                "POST",
                f"{API_URL}/ask",
                json={"question": prompt, "chat_history": history_for_api},
            )

            if response.status_code == 200:
                data = response.json()
                answer = data.get("answer", "")
                sources = data.get("sources", [])
                confidence = data.get("confidence", "MEDIUM")
                is_oos = data.get("is_out_of_scope", False)
                suggested = data.get("suggested_topics", [])
                query_id = data.get("query_id", 0)
                score = data.get("max_relevance_score", 0)

                # Replace thinking with answer + badge
                badge_html = get_confidence_badge(confidence)
                thinking_placeholder.markdown(
                    f"{answer} {badge_html}",
                    unsafe_allow_html=True,
                )

                # Out-of-scope card
                if is_oos and suggested:
                    topics_html = "".join(f"<li>{t}</li>" for t in suggested)
                    st.markdown(
                        f'<div class="oos-card">'
                        f'  <h4>💡 Try asking about these topics instead:</h4>'
                        f'  <ul>{topics_html}</ul>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )

                # Sources
                if sources:
                    with st.expander("📚 View Sources"):
                        for source in sources:
                            section = source.get("section", "N/A")
                            page = source.get("page", "N/A")
                            st.caption(f"• **{source.get('filename')}** — Section: {section}, Page: {page}")

                # Feedback buttons
                if query_id:
                    fb_key = f"fb_{query_id}"
                    col_a, col_b, _ = st.columns([1, 1, 8])
                    with col_a:
                        if st.button("👍", key=f"up_{query_id}"):
                            send_feedback(prompt, answer, "up", query_id)
                            st.session_state[fb_key] = "up"
                            st.rerun()
                    with col_b:
                        if st.button("👎", key=f"down_{query_id}"):
                            send_feedback(prompt, answer, "down", query_id)
                            st.session_state[fb_key] = "down"
                            st.rerun()

                # Store message + metadata
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                })
                st.session_state.message_metadata.append({
                    "confidence": confidence,
                    "is_out_of_scope": is_oos,
                    "suggested_topics": suggested,
                    "sources": sources,
                    "query_id": query_id,
                    "max_relevance_score": score,
                    "question": prompt,
                })
            else:
                thinking_placeholder.empty()
                st.error(f"Error: {response.text}")
        except Exception as e:
            thinking_placeholder.empty()
            st.error(f"Failed to connect to backend: {e}")
