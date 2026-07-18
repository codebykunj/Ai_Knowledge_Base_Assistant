import os
import glob
from langchain_community.document_loaders import PyPDFLoader, Docx2txtLoader, TextLoader, UnstructuredMarkdownLoader
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
import hashlib

# Configuration
DATA_RAW_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "raw")
VECTORSTORE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "vectorstore")
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
CHUNK_SIZE = 500
CHUNK_OVERLAP = 50

# Ensure directories exist
os.makedirs(DATA_RAW_DIR, exist_ok=True)
os.makedirs(VECTORSTORE_DIR, exist_ok=True)

embeddings = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)

def get_chroma_db():
    return Chroma(persist_directory=VECTORSTORE_DIR, embedding_function=embeddings)

def load_documents(file_path):
    """Loads a single document and extracts metadata like page numbers or section headers."""
    ext = os.path.splitext(file_path)[1].lower()
    
    if ext == ".pdf":
        loader = PyPDFLoader(file_path)
        docs = loader.load()
        # PyPDFLoader already adds 'page' to metadata
        return docs
    elif ext == ".docx":
        # using generic text loader for now with custom extraction logic if needed
        # python-docx can also be used directly for deeper heading extraction
        from langchain_community.document_loaders import Docx2txtLoader
        loader = Docx2txtLoader(file_path)
        return loader.load()
    elif ext == ".md":
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        # Extract headers for better markdown metadata
        headers_to_split_on = [
            ("#", "Header 1"),
            ("##", "Header 2"),
            ("###", "Header 3"),
        ]
        markdown_splitter = MarkdownHeaderTextSplitter(headers_to_split_on=headers_to_split_on)
        md_docs = markdown_splitter.split_text(content)
        # Add filename
        for doc in md_docs:
            doc.metadata['source'] = os.path.basename(file_path)
        return md_docs
    else:
        # Fallback for TXT
        loader = TextLoader(file_path, encoding='utf-8')
        return loader.load()

def chunk_documents(docs):
    """Splits documents into smaller chunks while preserving metadata."""
    # We use RecursiveCharacterTextSplitter as a standard splitter
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        length_function=len
    )
    return text_splitter.split_documents(docs)

def generate_chunk_id(doc):
    """Generate a unique ID for a chunk based on its content and metadata to avoid duplicates."""
    content_hash = hashlib.md5(doc.page_content.encode('utf-8')).hexdigest()
    source = doc.metadata.get('source', 'unknown')
    return f"{source}_{content_hash}"

def ingest_file(file_path):
    """Ingests a single file into the vector store in append-only mode."""
    print(f"Loading {file_path}...")
    try:
        docs = load_documents(file_path)
        chunks = chunk_documents(docs)
        
        # Prepare for Chroma
        db = get_chroma_db()
        
        # Identify unique chunks by generating IDs
        ids = [generate_chunk_id(chunk) for chunk in chunks]
        
        # Append-only: we only add if the ID doesn't exist (Chroma does this naturally if IDs match, 
        # but we can also just use add_documents which updates/adds)
        db.add_documents(documents=chunks, ids=ids)
        print(f"Successfully ingested {len(chunks)} chunks from {os.path.basename(file_path)}")
        return len(chunks)
    except Exception as e:
        print(f"Error ingesting {file_path}: {e}")
        return 0

def run_pipeline():
    """Runs the ingestion pipeline for all documents in the raw data directory."""
    print(f"Starting ingestion pipeline for files in {DATA_RAW_DIR}...")
    
    # Get all supported files
    supported_extensions = ['*.pdf', '*.docx', '*.md', '*.txt']
    files = []
    for ext in supported_extensions:
        files.extend(glob.glob(os.path.join(DATA_RAW_DIR, ext)))
        
    total_chunks = 0
    for file_path in files:
        total_chunks += ingest_file(file_path)
        
    print(f"\nIngestion complete! Total new chunks added: {total_chunks}")
    
    # Verify DB collection
    db = get_chroma_db()
    try:
        count = db._collection.count()
        print(f"Total chunks in Vector Database: {count}")
    except Exception as e:
        pass

if __name__ == "__main__":
    run_pipeline()
