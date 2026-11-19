import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(test_app):
    return TestClient(test_app)


def test_ask_returns_ranked_source(client):
    response = client.post(
        "/ask",
        headers={"X-API-Key": "dev-key-123"},
        json={"query": "What did the guest say about AI?", "top_k": 5},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "What did the guest say about AI?"
    assert body["total_hits"] == 1
    assert body["sources"][0]["source"] == "sample"
    assert body["sources"][0]["score"] == 0.91
    assert "AI systems" in body["context"]


def test_ask_with_no_results(client, rag):
    rag.retrieve = lambda question: []

    response = client.post(
        "/ask",
        headers={"X-API-Key": "dev-key-123"},
        json={"query": "No matching topic", "top_k": 5},
    )

    assert response.status_code == 200
    assert response.json()["sources"] == []
    assert response.json()["total_hits"] == 0
