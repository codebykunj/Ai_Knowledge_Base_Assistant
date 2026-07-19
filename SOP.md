# Standard Operating Procedure: KnowledgeBase AI

## 1. System Overview
KnowledgeBase AI is a Retrieval-Augmented Generation (RAG) system built to answer employee queries using strictly internal documents. It uses FastAPI for the backend, Streamlit for the frontend, and ChromaDB for vector storage.

## 2. Operating the System
To run the system in production, use Docker Compose:
```bash
docker-compose up -d
```
The frontend will be available at `http://localhost:8501`.
The backend API documentation is available at `http://localhost:8000/docs`.

## 3. Maintenance Procedures

### Adding New Documents
1. **Via UI**: Administrators can use the Streamlit sidebar to upload new documents.
2. **Batch Upload**: Place supported files (`.pdf`, `.docx`, `.md`, `.txt`) in the `data/raw` folder and run the ingestion pipeline manually:
```bash
python -m ingestion.pipeline
```

### Updating the LLM Provider
The system currently uses Groq. To switch to a different model or provider, update the `app/retriever.py` and the `.env` file with the respective API keys. For Groq, ensure your key is set:
```env
GROQ_API_KEY=your_key
```

## 4. Troubleshooting
- **Missing Answers/Hallucinations**: Verify that the relevant documents are in `data/raw` and check the `/upload` API logs to ensure ingestion succeeded.
- **Connection Refused**: Ensure both the FastAPI container and Streamlit container are running (`docker ps`). Restart the services if necessary.
