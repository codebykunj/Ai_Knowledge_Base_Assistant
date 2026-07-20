import streamlit as st
import requests
import os
import time
from datetime import datetime
import dateutil.parser

API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="AI Knowledge Base",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── Custom Slate/Graphite CSS ──────────────────────────────────────────────
st.markdown("""
<style>
    /* ── Base App & Backgrounds (Slate/Graphite) ── */
    .stApp {
        background-color: #1a1b1e; /* Charcoal Main Background */
        color: #e2e8f0;
    }
    
    /* Hide top header */
    header { visibility: hidden !important; }
    #MainMenu { visibility: hidden !important; }
    footer { visibility: hidden !important; }

    /* ── Sidebar (Lighter Slate) ── */
    [data-testid="stSidebar"] {
        background-color: #25262b;
        border-right: 1px solid #373a40;
    }
    
    /* ── Chat Messages ── */
    .stChatMessage {
        background-color: transparent !important;
        border: none !important;
        padding: 1.5rem !important;
    }
    [data-testid="chatAvatarIcon-user"] {
        background-color: #3b82f6;
    }
    [data-testid="chatAvatarIcon-assistant"] {
        background-color: #10b981;
    }

    /* ── Confidence Badges (Teal Accent) ── */
    .badge {
        display: inline-flex;
        align-items: center;
        padding: 2px 8px;
        border-radius: 12px;
        font-size: 0.75rem;
        font-weight: 600;
        margin-left: 10px;
        border: 1px solid;
    }
    .badge-high {
        background-color: rgba(16, 185, 129, 0.1);
        border-color: #10b981;
        color: #10b981;
    }
    .badge-medium {
        background-color: rgba(245, 158, 11, 0.1);
        border-color: #f59e0b;
        color: #f59e0b;
    }
    .badge-low {
        background-color: rgba(239, 68, 68, 0.1);
        border-color: #ef4444;
        color: #ef4444;
    }

    /* ── Out of Scope Card ── */
    .oos-card {
        background-color: rgba(239, 68, 68, 0.05);
        border-left: 4px solid #ef4444;
        padding: 12px 16px;
        margin-top: 10px;
        border-radius: 0 4px 4px 0;
    }
    
    /* ── Sidebar Buttons & Sessions ── */
    .stButton>button {
        width: 100%;
        border-radius: 6px;
        border: 1px solid #373a40;
        background-color: #2c2e33;
        color: #e2e8f0;
        text-align: left;
        padding: 8px 12px;
        transition: all 0.2s;
    }
    .stButton>button:hover {
        background-color: #373a40;
        border-color: #4a4d55;
    }
    /* "New Chat" specific button (Indigo accent) */
    .new-chat-btn button {
        background-color: #4f46e5 !important;
        border-color: #4338ca !important;
        color: white !important;
        text-align: center !important;
        font-weight: 600 !important;
    }
    .new-chat-btn button:hover {
        background-color: #4338ca !important;
    }
    
    /* Popover (Three dots menu) */
    [data-testid="stPopover"] > button {
        background-color: transparent !important;
        border: none !important;
        text-align: center !important;
        padding: 8px 0px !important;
        color: #909296 !important;
        font-weight: bold;
    }
    [data-testid="stPopover"] > button:hover {
        background-color: #373a40 !important;
        color: #e2e8f0 !important;
    }
    
    /* ── Custom HTML Session Items ── */
    .session-group-header {
        font-size: 0.75rem;
        font-weight: 600;
        color: #909296;
        margin: 16px 0 8px 4px;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    
    .session-title-active {
        font-weight: 600 !important;
        color: #5eead4 !important; /* Teal accent for active */
    }

    /* ── Input Box (Sticky Bottom) ── */
    [data-testid="stChatInput"] {
        border: 1px solid #373a40;
        background-color: #25262b;
    }
</style>
""", unsafe_allow_html=True)


# ── API Wrappers ──────────────────────────────────────────────────────────

def get_sessions():
    try:
        r = requests.get(f"{API_URL}/sessions", timeout=5)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []

def create_session(first_msg: str):
    try:
        r = requests.post(f"{API_URL}/sessions", json={"first_message": first_msg}, timeout=5)
        if r.status_code == 200:
            return r.json()["id"]
    except Exception:
        pass
    return None

def load_session_history(session_id: int):
    try:
        r = requests.get(f"{API_URL}/sessions/{session_id}", timeout=5)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []

def send_message(session_id: int, question: str):
    r = requests.post(
        f"{API_URL}/ask",
        json={"session_id": session_id, "question": question},
        timeout=60
    )
    if r.status_code == 200:
        return r.json()
    return None

def send_feedback(question: str, answer: str, rating: str, query_id: int):
    try:
        requests.post(
            f"{API_URL}/feedback",
            json={"question": question, "answer": answer, "rating": rating, "query_id": query_id},
            timeout=5
        )
    except:
        pass

def delete_session_api(session_id: int):
    try:
        requests.delete(f"{API_URL}/sessions/{session_id}", timeout=5)
    except:
        pass

def upload_document(file_bytes, filename):
    try:
        files = {"file": (filename, file_bytes)}
        r = requests.post(f"{API_URL}/upload", files=files, timeout=60)
        if r.status_code == 200:
            return True, r.json().get("message", "Uploaded")
        return False, f"Error: {r.status_code} - {r.text}"
    except Exception as e:
        return False, str(e)

def list_documents():
    try:
        r = requests.get(f"{API_URL}/documents", timeout=5)
        return r.json() if r.status_code == 200 else []
    except Exception:
        return []


# ── State Management ──────────────────────────────────────────────────────

if "current_session_id" not in st.session_state:
    st.session_state.current_session_id = None

if "messages" not in st.session_state:
    st.session_state.messages = []


def start_new_chat():
    st.session_state.current_session_id = None
    st.session_state.messages = []
    st.rerun()

def switch_session(session_id: int):
    if st.session_state.current_session_id != session_id:
        st.session_state.current_session_id = session_id
        # Load from backend
        history = load_session_history(session_id)
        
        msgs = []
        for q in history:
            msgs.append({"role": "user", "content": q["question"]})
            if q["answer"]:
                msgs.append({
                    "role": "assistant",
                    "content": q["answer"],
                    "confidence": q.get("confidence", "LOW"),
                    "max_relevance_score": q.get("max_relevance_score", 0.0),
                    "is_out_of_scope": q.get("is_out_of_scope", False),
                    "sources": q.get("sources", []),
                    "query_id": q.get("query_id")
                })
        st.session_state.messages = msgs
    st.rerun()

def delete_session(session_id: int):
    delete_session_api(session_id)
    if st.session_state.current_session_id == session_id:
        start_new_chat()
    else:
        st.rerun()


# ── Sidebar: Chat History ─────────────────────────────────────────────────

with st.sidebar:
    st.markdown('<div class="new-chat-btn">', unsafe_allow_html=True)
    if st.button("➕ New Chat", use_container_width=True):
        start_new_chat()
    st.markdown('</div>', unsafe_allow_html=True)

    sessions = get_sessions()
    
    if sessions:
        # Group sessions by local time
        now = datetime.now()
        today = now.date()
        
        groups = {"Today": [], "Previous 7 Days": [], "Older": []}
        
        for s in sessions:
            try:
                # Parse timestamp and convert to local timezone
                dt = dateutil.parser.isoparse(s["timestamp"]).astimezone()
                diff = (today - dt.date()).days
                
                if diff == 0:
                    groups["Today"].append(s)
                elif 0 < diff <= 7:
                    groups["Previous 7 Days"].append(s)
                else:
                    groups["Older"].append(s)
            except Exception:
                groups["Older"].append(s)
                
        # Render groups
        for group_name, group_sessions in groups.items():
            if group_sessions:
                st.markdown(f'<div class="session-group-header">{group_name}</div>', unsafe_allow_html=True)
                for s in group_sessions:
                    is_active = (s["id"] == st.session_state.current_session_id)
                    btn_text = s['title']
                    if is_active:
                        btn_text = f"➤ {s['title']}"
                    
                    col1, col2 = st.columns([5, 1])
                    with col1:
                        if st.button(btn_text, key=f"sess_{s['id']}", use_container_width=True):
                            switch_session(s["id"])
                    with col2:
                        with st.popover("⋮", use_container_width=True):
                            if st.button("🗑️ Delete", key=f"del_{s['id']}", use_container_width=True):
                                delete_session(s["id"])
    else:
        st.caption("No chat history found.")
        
    st.markdown("---")
    
    with st.expander("📁 Upload Document"):
        uploaded_file = st.file_uploader("Choose a PDF, TXT, or Markdown file", type=["pdf", "md", "txt"])
        if st.button("Upload"):
            if uploaded_file is not None:
                with st.spinner("Uploading and indexing..."):
                    success, msg = upload_document(uploaded_file.getvalue(), uploaded_file.name)
                    if success:
                        st.success("Uploaded successfully!")
                    else:
                        st.error(f"Failed to upload: {msg}")
            else:
                st.warning("Please select a file first.")

    with st.expander("📄 Available SOPs"):
        docs = list_documents()
        if docs:
            for doc in docs:
                st.caption(f"• {doc['filename']}")
        else:
            st.caption("No SOPs available.")
            
    st.markdown("---")
    with st.expander("📊 Analytics & Settings"):
        st.caption("Analytics moved here to keep history clean.")
        try:
            stats = requests.get(f"{API_URL}/analytics", timeout=5).json()
            st.metric("Total Queries", stats.get("total_queries", 0))
            st.metric("Out of Scope", f"{stats.get('out_of_scope_pct', 0)}%")
        except:
            st.caption("Analytics unavailable.")


# ── Main Chat Area ────────────────────────────────────────────────────────

# Display chat history
for idx, msg in enumerate(st.session_state.messages):
    with st.chat_message(msg["role"]):
        if msg["role"] == "user":
            st.write(msg["content"])
        else:
            # Assistant message formatting
            confidence = msg.get("confidence", "MEDIUM")
            css_class = {"HIGH": "badge-high", "MEDIUM": "badge-medium", "LOW": "badge-low"}.get(confidence, "badge-low")
            emoji = {"HIGH": "🟢", "MEDIUM": "🟡", "LOW": "🔴"}.get(confidence, "🔴")
            
            st.markdown(
                f'{msg["content"]} <span class="badge {css_class}">{emoji} {confidence}</span>',
                unsafe_allow_html=True
            )
            
            # Out-of-scope topics
            if msg.get("is_out_of_scope") and msg.get("suggested_topics"):
                topics_html = "".join(f"<li>{t}</li>" for t in msg["suggested_topics"])
                st.markdown(
                    f'<div class="oos-card">'
                    f'  <strong style="color: #ef4444;">Try asking about:</strong>'
                    f'  <ul style="margin-top: 4px;">{topics_html}</ul>'
                    f'</div>',
                    unsafe_allow_html=True
                )
                
            # Sources
            if msg.get("sources"):
                with st.expander("📚 View Sources"):
                    for src in msg["sources"]:
                        section = src.get("section", "N/A")
                        st.caption(f"• **{src.get('filename')}** — {section}")
                        
            # Feedback
            if msg.get("query_id"):
                fb_key = f"fb_{msg['query_id']}"
                if fb_key not in st.session_state:
                    c1, c2, _ = st.columns([1, 1, 10])
                    with c1:
                        if st.button("👍", key=f"up_{msg['query_id']}"):
                            send_feedback("", msg["content"], "up", msg["query_id"])
                            st.session_state[fb_key] = True
                            st.rerun()
                    with c2:
                        if st.button("👎", key=f"down_{msg['query_id']}"):
                            send_feedback("", msg["content"], "down", msg["query_id"])
                            st.session_state[fb_key] = True
                            st.rerun()


# Empty state
if not st.session_state.messages:
    st.markdown(
        """
        <div style='text-align: center; margin-top: 100px; color: #909296;'>
            <h2>AI Knowledge Base Assistant</h2>
            <p>Ask me anything about the company SOPs and policies.</p>
        </div>
        """,
        unsafe_allow_html=True
    )


# ── Chat Input ────────────────────────────────────────────────────────────

if prompt := st.chat_input("Ask a question about SOPs..."):
    # 1. Add user message to UI
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.write(prompt)

    # 2. Check if we need to create a session
    if st.session_state.current_session_id is None:
        new_id = create_session(prompt)
        if new_id:
            st.session_state.current_session_id = new_id
        else:
            st.error("Failed to create chat session.")
            st.stop()

    # 3. Call Ask API
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            result = send_message(st.session_state.current_session_id, prompt)
            
            if result:
                # Add to session state
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": result["answer"],
                    "confidence": result["confidence"],
                    "max_relevance_score": result["max_relevance_score"],
                    "is_out_of_scope": result["is_out_of_scope"],
                    "sources": result.get("sources", []),
                    "suggested_topics": result.get("suggested_topics", []),
                    "query_id": result.get("query_id")
                })
                st.rerun()
            else:
                st.error("Error communicating with backend.")
