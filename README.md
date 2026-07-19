# KnowledgeBase AI

An AI-powered RAG assistant for querying internal SOPs and documents without hallucinations.

## Architecture
- **Backend**: FastAPI
- **Frontend**: Streamlit
- **Vector Database**: ChromaDB
- **LLM Orchestration**: LangChain

## Setup Instructions

1. Clone the repository.
2. Copy `.env.example` to `.env` and add your `OPENAI_API_KEY`.
3. Start the application using Docker Compose:
   ```bash
   docker-compose up --build
   ```
4. Access the UI at `http://localhost:8501`.

## Adding Documents
Use the file uploader in the Streamlit UI to add documents dynamically, or place them in `data/raw` and run the ingestion pipeline.

See `SOP.md` for detailed operational procedures.
