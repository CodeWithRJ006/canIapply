import io

from docx import Document
from fastapi.testclient import TestClient

from app.main import app


def test_extract_resume_txt() -> None:
    client = TestClient(app)
    content = b"Alice Chen - Software Engineer in Bengaluru. Python FastAPI PostgreSQL. " * 3
    resp = client.post(
        "/api/fit/extract-resume",
        files={"file": ("resume.txt", io.BytesIO(content), "text/plain")},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "Alice Chen" in data["text"]
    assert data["filename"] == "resume.txt"
    assert data["char_count"] == len(data["text"])


def test_extract_resume_docx() -> None:
    client = TestClient(app)
    doc = Document()
    doc.add_paragraph("Bob Smith - Backend Developer in Pune. Python, Docker, Kubernetes, SQL.")
    table = doc.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Core Skills"
    table.cell(0, 1).text = "FastAPI, PostgreSQL, Redis"
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    resp = client.post(
        "/api/fit/extract-resume",
        files={
            "file": (
                "resume.docx",
                buf,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert resp.status_code == 200
    assert "Bob Smith" in resp.json()["text"]
    assert "FastAPI, PostgreSQL, Redis" in resp.json()["text"]


def test_extract_resume_rejects_unsupported_extension() -> None:
    client = TestClient(app)
    resp = client.post(
        "/api/fit/extract-resume",
        files={"file": ("malware.exe", io.BytesIO(b"MZ..."), "application/octet-stream")},
    )
    assert resp.status_code == 422
