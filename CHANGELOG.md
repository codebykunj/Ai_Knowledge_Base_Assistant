# Changelog

## [Unreleased]
- M1 (Project Scaffold): Created folder structure, added requirements.txt, and initialized git repository.
- M2 (Document Ingestion Pipeline): Created mock SOPs, implemented chunking and embedding logic, and ingested documents into ChromaDB.
- M3 (Retrieval + Generation Core): Developed LangChain retriever chain, created MockLLM, and verified answer/fallback logic with tests.
- M4 (FastAPI Backend): Created /ask, /upload, and /health endpoints, verified with pytest suite.
- M5 (Streamlit Frontend): Built chat-style UI and file uploader sidebar.
- M6 (Hardening & Docs): Added structured logging to API, wrote SOP.md, and updated README.md.
- M7 (Containerize): Created Dockerfile and docker-compose.yml. Ready for E2E usage.
