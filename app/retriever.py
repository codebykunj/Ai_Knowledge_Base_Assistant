"""
RAG retriever with smart out-of-scope detection, confidence scoring,
and conversation memory.

Key design decisions:
- RELEVANCE_THRESHOLD is calibrated empirically (see calibrate_threshold.py).
- Confidence scoring runs on the REFORMULATED question (after chat history
  is applied), not the raw follow-up text, to avoid false out-of-scope flags.
- Question reformulation requires one extra LLM call per turn when chat history
  is present. This adds ~0.3-0.5s latency but is necessary for accurate
  multi-turn retrieval. The extra call is skipped when there's no history.
"""

import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from ingestion.pipeline import get_chroma_db

load_dotenv()

LLM_MODEL = "llama-3.1-8b-instant"  # Fast, free model on Groq

# ---------------------------------------------------------------------------
# Relevance threshold and confidence ranges — calibrated empirically.
#
# Calibration method: ran 5 test queries (3 answerable, 2 out-of-scope) against
# the existing SOP vectorstore via scripts/calibrate_threshold.py.
#
# Results:
#   Answerable queries:
#     "How many sick leave days do I get?"        → max_score = 0.5923
#     "What hardware does a new employee receive?" → max_score = 0.4357
#     "How do I submit an expense report?"         → max_score = 0.4219
#     Min answerable = 0.4219
#
#   Out-of-scope queries:
#     "What is the weather like on Mars?"          → max_score = -0.2946
#     "How do I cook pasta carbonara?"             → max_score = -0.2345
#     Max out-of-scope = -0.2345
#
#   Gap = 0.4219 - (-0.2345) = 0.6563 (clean separation)
#
# Threshold = 0.10 (conservative midpoint rounded up from 0.09; gives >0.3
# margin to the nearest answerable and >0.33 margin to nearest out-of-scope).
#
# If new SOPs are added with very different vocabulary, re-run:
#   docker exec kb_backend python -m scripts.calibrate_threshold
#
# Confidence ranges:
#   HIGH   (>= 0.44): Strong semantic match — median answerable score
#   MEDIUM (>= 0.10, < 0.44): Partial match, answer may need verification
#   LOW    (< 0.10): Out-of-scope — not covered by the knowledge base
# ---------------------------------------------------------------------------
RELEVANCE_THRESHOLD = 0.10  # Below this = out-of-scope (calibrated)
CONFIDENCE_HIGH_THRESHOLD = 0.44  # >= this = HIGH confidence (calibrated)
# MEDIUM is between RELEVANCE_THRESHOLD and CONFIDENCE_HIGH_THRESHOLD


# Available SOP topics for suggested_topics when out-of-scope
AVAILABLE_TOPICS = [
    "Employee Leave Policy (annual, sick, parental leave)",
    "Expense Reimbursement Policy (eligible expenses, submission)",
    "IT Asset Request Procedure (hardware, software requests)",
    "Client Onboarding SOP (kickoff, system access, check-ins)",
]


class MockResponse:
    """Fallback response object when no API key is configured."""
    def __init__(self, content):
        self.content = content


def mock_llm_func(prompt_value):
    prompt_text = prompt_value.to_string()
    if "moon" in prompt_text.lower() or "mars" in prompt_text.lower():
        return MockResponse("I couldn't find this in the provided documents")
    return MockResponse("This is a mock answer based on the provided context.")


def get_llm():
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key or api_key == "your_groq_api_key_here":
        print("WARNING: GROQ_API_KEY is missing or invalid. Using a Mock LLM.")
        return RunnableLambda(mock_llm_func)
    return ChatGroq(model=LLM_MODEL, temperature=0)


def get_confidence_level(score: float) -> str:
    """Map a relevance score to a human-readable confidence level.

    Ranges (calibrated against existing SOP test set — see scripts/calibrate_threshold.py):
      >= 0.44  → HIGH   (strong semantic match)
      >= 0.10  → MEDIUM (partial match, may need verification)
      <  0.10  → LOW    (out-of-scope)
    """
    if score >= CONFIDENCE_HIGH_THRESHOLD:
        return "HIGH"
    elif score >= RELEVANCE_THRESHOLD:
        return "MEDIUM"
    else:
        return "LOW"


def reformulate_question(question: str, chat_history: list, llm) -> str:
    """Reformulate a follow-up question into a standalone question using chat history.

    NOTE: This is an EXTRA LLM call per turn (adds ~0.3-0.5s latency).
    It's necessary so that:
      1. The retriever can find relevant chunks for follow-ups like "tell me more"
      2. Confidence/relevance scoring runs on the full reformulated question,
         not the ambiguous follow-up text (which would incorrectly flag as out-of-scope)

    Skipped entirely when chat_history is empty (no extra latency for first question).
    """
    if not chat_history:
        return question

    # Build history string from last 5 exchanges
    history_str = ""
    for msg in chat_history[-10:]:  # last 5 pairs = 10 messages max
        role = msg.get("role", "user")
        content = msg.get("content", "")
        history_str += f"{role.upper()}: {content}\n"

    reformulate_prompt = ChatPromptTemplate.from_messages([
        ("system",
         "Given the following conversation history and a follow-up question, "
         "reformulate the follow-up question into a standalone question that "
         "captures the full context. Return ONLY the reformulated question, "
         "nothing else."),
        ("human",
         "Conversation history:\n{history}\n\n"
         "Follow-up question: {question}\n\n"
         "Standalone question:")
    ])

    chain = reformulate_prompt | llm | (lambda x: x.content if hasattr(x, 'content') else str(x))
    reformulated = chain.invoke({"history": history_str, "question": question})
    return reformulated.strip()


def format_docs(docs_with_scores):
    """Format retrieved documents with their metadata for the LLM context."""
    formatted = []
    for doc, score in docs_with_scores:
        source = doc.metadata.get('source', 'Unknown')
        header = doc.metadata.get('Header 2', doc.metadata.get('Header 1', ''))
        formatted.append(
            f"Document: {source}\nSection: {header}\n"
            f"Relevance: {score:.2f}\nContent: {doc.page_content}"
        )
    return "\n\n".join(formatted)


def ask_question(question: str, session_id: int, k: int = 4) -> dict:
    """
    Main entry point for answering a question.
    Handles memory, scoring, out-of-scope detection, and logging.
    """
    llm = get_llm()
    db = get_chroma_db()
    
    # Step 1: Reformulate question if there's chat history
    from app.analytics import get_session_history
    raw_history = get_session_history(session_id)
    chat_history = []
    
    # Format history as (user_content, assistant_content) tuples
    if raw_history and len(raw_history) >= 2:
        for i in range(0, len(raw_history), 2):
            if i + 1 < len(raw_history):
                chat_history.append((raw_history[i]["content"], raw_history[i+1]["content"]))
    
    search_question = reformulate_question(question, chat_history, llm)

    # Step 2: Retrieve with relevance scores (NOT plain retriever)
    # similarity_search_with_relevance_scores returns (Document, score) tuples
    # where score is normalized to [0, 1] with higher = more relevant
    docs_with_scores = db.similarity_search_with_relevance_scores(
        search_question, k=k
    )

    # Step 3: Compute confidence from the best match
    max_score = max((score for _, score in docs_with_scores), default=0.0)
    confidence = get_confidence_level(max_score)
    is_out_of_scope = max_score < RELEVANCE_THRESHOLD

    # Step 4: Generate answer
    if is_out_of_scope:
        # Don't waste an LLM call on irrelevant context — give a clear fallback
        answer = (
            "I couldn't find relevant information in the knowledge base for this question. "
            "This topic doesn't appear to be covered by our current SOPs and documents."
        )
        sources = []
        suggested_topics = AVAILABLE_TOPICS
    else:
        # Build context from retrieved docs
        context_text = format_docs(docs_with_scores)

        system_prompt = (
            "You are a strict internal company assistant. "
            "Answer the user's question ONLY using the provided context below. "
            "If the context does not contain sufficient information to answer the question, "
            "you MUST respond exactly with: 'I couldn't find this in the provided documents'.\n\n"
            "Context:\n{context}"
        )

        prompt = ChatPromptTemplate.from_messages([
            ("system", system_prompt),
            ("human", "{question}")
        ])

        chain = prompt | llm | (lambda x: x.content if hasattr(x, 'content') else str(x))
        answer = chain.invoke({"context": context_text, "question": search_question})
        suggested_topics = []

        # Format sources for return
        sources = []
        for doc, score in docs_with_scores:
            source = doc.metadata.get('source', 'Unknown')
            section = doc.metadata.get('Header 2', doc.metadata.get('Header 1', 'N/A'))
            page = doc.metadata.get('page')

            source_entry = {"filename": source}
            if section != 'N/A':
                source_entry["section"] = section
            if page is not None:
                source_entry["page"] = page

            if source_entry not in sources:  # deduplicate
                sources.append(source_entry)

    # Step 5: Log to analytics
    from app.analytics import log_query
    query_id = log_query(
        session_id=session_id,
        question=question,
        answer=answer,
        confidence=confidence,
        max_relevance_score=round(max_score, 4),
        is_out_of_scope=is_out_of_scope,
        sources=sources
    )

    return {
        "answer": answer,
        "sources": sources,
        "confidence": confidence,
        "max_relevance_score": round(max_score, 4),
        "is_out_of_scope": is_out_of_scope,
        "suggested_topics": suggested_topics,
        "query_id": query_id,
    }


if __name__ == "__main__":
    # Quick sanity check
    from app.analytics import create_session
    sid = create_session("How many sick days do I get?")
    res = ask_question("How many sick days do I get?", session_id=sid)
    print(f"Answer: {res['answer']}")
    print(f"Confidence: {res['confidence']} (score: {res['max_relevance_score']})")
    print(f"Out of scope: {res['is_out_of_scope']}")
    print(f"Sources: {res['sources']}")
