from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os
import shutil
import logging
from app.retriever import ask_question
from app.analytics import (
    log_feedback, 
    get_analytics_summary, 
    create_session, 
    get_sessions, 
    get_session_details,
    delete_session
)
from ingestion.pipeline import ingest_file, DATA_RAW_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="KnowledgeBase AI API")

# ── Request / Response Models ──────────────────────────────────────────────

class CreateSessionRequest(BaseModel):
    first_message: str

class SessionResponse(BaseModel):
    id: int
    title: str
    timestamp: str

class AskRequest(BaseModel):
    session_id: int
    question: str

class Source(BaseModel):
    filename: str
    section: Optional[str] = None
    page: Optional[int] = None

class AskResponse(BaseModel):
    answer: str
    sources: List[Source]
    confidence: str  # "HIGH", "MEDIUM", "LOW"
    max_relevance_score: float
    is_out_of_scope: bool
    suggested_topics: List[str]
    query_id: int

class FeedbackRequest(BaseModel):
    question: str
    answer: str
    rating: str  # "up" or "down"
    comment: Optional[str] = ""
    query_id: Optional[int] = None

class DocumentInfo(BaseModel):
    filename: str
    size_bytes: int
    file_type: str

# ── Health Check ───────────────────────────────────────────────────────────

@app.get("/health")
def health_check():
    return {"status": "ok"}

# ── Sessions Endpoints ─────────────────────────────────────────────────────

@app.post("/sessions", response_model=SessionResponse)
def new_session(request: CreateSessionRequest):
    try:
        session_id = create_session(request.first_message)
        return SessionResponse(
            id=session_id, 
            title=request.first_message[:37] + ("..." if len(request.first_message) > 37 else ""),
            timestamp=""
        )
    except Exception as e:
        logger.error(f"Error creating session: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/sessions", response_model=List[SessionResponse])
def list_sessions():
    try:
        return get_sessions()
    except Exception as e:
        logger.error(f"Error getting sessions: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/sessions/{session_id}")
def load_session(session_id: int):
    try:
        return get_session_details(session_id)
    except Exception as e:
        logger.error(f"Error loading session details: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/sessions/{session_id}")
def remove_session(session_id: int):
    try:
        delete_session(session_id)
        return {"message": "Session deleted successfully"}
    except Exception as e:
        logger.error(f"Error deleting session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ── Ask Endpoint ──────────────────────────────────────────────────────────

@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest):
    try:
        logger.info(f"Received question for session {request.session_id}: {request.question}")

        result = ask_question(request.question, session_id=request.session_id)

        logger.info(
            f"Answered question — confidence={result['confidence']}, "
            f"score={result['max_relevance_score']}, "
            f"out_of_scope={result['is_out_of_scope']}, "
            f"sources={len(result['sources'])}"
        )

        return AskResponse(
            answer=result["answer"],
            sources=result["sources"],
            confidence=result["confidence"],
            max_relevance_score=result["max_relevance_score"],
            is_out_of_scope=result["is_out_of_scope"],
            suggested_topics=result.get("suggested_topics", []),
            query_id=result.get("query_id", 0),
        )
    except Exception as e:
        logger.error(f"Error answering question: {e}")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")

# ── Upload Endpoint ───────────────────────────────────────────────────────

@app.post("/upload")
def upload_document(file: UploadFile = File(...)):
    if not file.filename:
        logger.warning("Upload attempt with no filename.")
        raise HTTPException(status_code=400, detail="No filename provided")

    file_path = os.path.join(DATA_RAW_DIR, file.filename)

    try:
        logger.info(f"Uploading file: {file.filename}")
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        chunks_added = ingest_file(file_path)

        logger.info(f"Successfully ingested {file.filename}. Chunks added: {chunks_added}")
        return {"message": f"Successfully uploaded and ingested {file.filename}", "chunks_added": chunks_added}
    except Exception as e:
        logger.error(f"Error during file upload/ingestion: {e}")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")

# ── Documents List Endpoint ───────────────────────────────────────────────

@app.get("/documents", response_model=List[DocumentInfo])
def list_documents():
    """List all SOP documents currently in the knowledge base."""
    try:
        documents = []
        if os.path.exists(DATA_RAW_DIR):
            for fname in sorted(os.listdir(DATA_RAW_DIR)):
                fpath = os.path.join(DATA_RAW_DIR, fname)
                if os.path.isfile(fpath):
                    ext = os.path.splitext(fname)[1].lower()
                    if fname.startswith("."):
                        continue
                    documents.append(DocumentInfo(
                        filename=fname,
                        size_bytes=os.path.getsize(fpath),
                        file_type=ext.lstrip(".")
                    ))
        return documents
    except Exception as e:
        logger.error(f"Error listing documents: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ── Analytics Endpoint ────────────────────────────────────────────────────

@app.get("/analytics")
def analytics():
    """Return aggregate analytics for the dashboard."""
    try:
        return get_analytics_summary()
    except Exception as e:
        logger.error(f"Error fetching analytics: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ── Feedback Endpoint ─────────────────────────────────────────────────────

@app.post("/feedback")
def submit_feedback(request: FeedbackRequest):
    """Record user feedback (thumbs up/down) for an answer."""
    try:
        if request.rating not in ("up", "down"):
            raise HTTPException(status_code=400, detail="Rating must be 'up' or 'down'")

        log_feedback(
            question=request.question,
            answer=request.answer,
            rating=request.rating,
            comment=request.comment or "",
            query_id=request.query_id,
        )
        logger.info(f"Feedback recorded: {request.rating} for query_id={request.query_id}")
        return {"message": "Feedback recorded successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error recording feedback: {e}")
        raise HTTPException(status_code=500, detail=str(e))
