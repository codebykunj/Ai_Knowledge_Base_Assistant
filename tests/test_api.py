from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_ask():
    response = client.post("/ask", json={"question": "What is the sick leave policy?"})
    assert response.status_code == 200
    data = response.json()
    assert "answer" in data
    assert "sources" in data

def test_upload():
    # Create a dummy markdown file in memory
    file_content = b"# Dummy SOP\n\n## Section 1\nThis is a dummy test."
    files = {"file": ("dummy.md", file_content, "text/markdown")}
    
    response = client.post("/upload", files=files)
    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "chunks_added" in data
    assert data["chunks_added"] > 0
