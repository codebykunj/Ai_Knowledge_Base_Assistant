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

st.set_page_config(page_title="KnowledgeBase AI", layout="wide")

st.title("KnowledgeBase AI")
st.markdown("Ask questions about internal SOPs and documents.")

# Initialize session state for chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Sidebar for file upload
with st.sidebar:
    st.header("Document Management")
    uploaded_file = st.file_uploader("Upload a new SOP (.pdf, .docx, .md, .txt)", type=["pdf", "docx", "md", "txt"])
    if st.button("Upload & Re-index"):
        if uploaded_file is not None:
            with st.spinner("Uploading and indexing..."):
                files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
                try:
                    response = _request_with_retry("POST", f"{API_URL}/upload", files=files)
                    if response.status_code == 200:
                        data = response.json()
                        st.success(f"Success! {data.get('chunks_added', 0)} chunks added.")
                    else:
                        st.error(f"Failed to upload: {response.text}")
                except Exception as e:
                    st.error(f"Connection error: {e}")
        else:
            st.warning("Please select a file first.")

# Display chat messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message["role"] == "assistant" and "sources" in message and message["sources"]:
            with st.expander("View Sources"):
                for source in message["sources"]:
                    st.markdown(f"- **{source.get('filename')}** (Section: {source.get('section', 'N/A')}, Page: {source.get('page', 'N/A')})")

# Chat input
if prompt := st.chat_input("Ask a question..."):
    # Add user message to chat history
    st.session_state.messages.append({"role": "user", "content": prompt})
    
    # Display user message
    with st.chat_message("user"):
        st.markdown(prompt)
        
    # Generate assistant response
    with st.chat_message("assistant"):
        message_placeholder = st.empty()
        message_placeholder.markdown("Thinking...")
        
        try:
            response = _request_with_retry("POST", f"{API_URL}/ask", json={"question": prompt})
            if response.status_code == 200:
                data = response.json()
                answer = data.get("answer", "")
                sources = data.get("sources", [])
                
                message_placeholder.markdown(answer)
                
                if sources:
                    with st.expander("View Sources"):
                        for source in sources:
                            st.markdown(f"- **{source.get('filename')}** (Section: {source.get('section', 'N/A')}, Page: {source.get('page', 'N/A')})")
                            
                # Add assistant response to chat history
                st.session_state.messages.append({
                    "role": "assistant", 
                    "content": answer,
                    "sources": sources
                })
            else:
                st.error(f"Error: {response.text}")
        except Exception as e:
            st.error(f"Failed to connect to backend: {e}")
