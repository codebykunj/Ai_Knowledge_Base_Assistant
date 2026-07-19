from fastapi import FastAPI, UploadFile, File, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import os
import shutil
import logging
from app.retriever import ask_question
from ingestion.pipeline import ingest_file, DATA_RAW_DIR

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="KnowledgeBase AI API")

class AskRequest(BaseModel):
    question: str

class Source(BaseModel):
    filename: str
    section: Optional[str] = None
    page: Optional[int] = None

class AskResponse(BaseModel):
    answer: str
    sources: List[Source]

@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest):
    try:
        logger.info(f"Received question: {request.question}")
        result = ask_question(request.question)
        logger.info(f"Successfully answered question with {len(result['sources'])} sources.")
        return AskResponse(answer=result["answer"], sources=result["sources"])
    except Exception as e:
        logger.error(f"Error answering question: {e}")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")

@app.post("/upload")
def upload_document(file: UploadFile = File(...)):
    if not file.filename:
        logger.warning("Upload attempt with no filename.")
        raise HTTPException(status_code=400, detail="No filename provided")
        
    file_path = os.path.join(DATA_RAW_DIR, file.filename)
    
    try:
        logger.info(f"Uploading file: {file.filename}")
        # Save the file
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # Trigger append-only ingestion for this specific file
        chunks_added = ingest_file(file_path)
        
        logger.info(f"Successfully ingested {file.filename}. Chunks added: {chunks_added}")
        return {"message": f"Successfully uploaded and ingested {file.filename}", "chunks_added": chunks_added}
    except Exception as e:
        logger.error(f"Error during file upload/ingestion: {e}")
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")
