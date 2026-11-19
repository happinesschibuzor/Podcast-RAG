import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import UploadFile


@pytest.fixture
def client(test_app):
    return TestClient(test_app)


@pytest.fixture(autouse=True)
def add_upload_file_read_support(monkeypatch):
    async def load(self):
        return await self.read()

    monkeypatch.setattr(UploadFile, "load", load, raising=False)


def test_ingest_srt(client):
    response = client.post(
        "/ingest",
        headers={"X-API-Key": "dev-key-123"},
        files={"file": ("sample.srt", b"1\n00:00:00,000 --> 00:00:01,000\nHello.", "text/plain")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "sample"
    assert body["chunks"] == 3
    assert body["cached"] is False
    assert body["total_chunks"] == 3
    assert body["total_sources"] == 1


def test_ingest_pdf(client):
    response = client.post(
        "/ingest",
        headers={"X-API-Key": "dev-key-123"},
        files={"file": ("sample.pdf", b"not a real PDF", "application/pdf")},
    )

    assert response.status_code == 200


def test_ingest_rejects_unsupported_extension(client):
    response = client.post(
        "/ingest",
        headers={"X-API-Key": "dev-key-123"},
        files={"file": ("sample.docx", b"not a transcript", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )

    assert response.status_code == 400
