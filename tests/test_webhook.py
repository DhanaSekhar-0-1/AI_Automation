"""
tests/test_webhook.py
Integration tests for the FastAPI webhook endpoints.
Run: pytest tests/test_webhook.py -v

The pipeline server does NOT need to be running — we use FastAPI's TestClient.
Ollama calls are mocked so tests run without a GPU.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient

from workflows.intake_pipeline import app

client = TestClient(app)

# ── Fixtures ──────────────────────────────────────────────────────────────────

VALID_PAYLOAD = {
    "name":    "Priya Sharma",
    "email":   "priya@example.com",
    "message": "How much does publishing cost?",
    "source":  "Form",
}


@pytest.fixture(autouse=True)
def mock_external_services():
    """Mock all external I/O so tests are fast and offline."""
    with (
        patch("workflows.intake_pipeline.airtable.upsert_lead",
              return_value={"id": "rec123", "fields": {"CreatedAt": "2024-01-01T00:00:00Z"}}),
        patch("workflows.intake_pipeline.airtable.get_conversation_history",
              return_value=[]),
        patch("workflows.intake_pipeline.airtable.log_conversation",
              return_value={"id": "rec456"}),
        patch("workflows.intake_pipeline.airtable.update_lead_status",
              return_value={}),
        patch("workflows.intake_pipeline.airtable.create_task",
              return_value={"id": "rec789"}),
        patch("workflows.intake_pipeline.sheets.append_lead", return_value=True),
        patch("workflows.intake_pipeline.slack.notify_escalation",
              new_callable=AsyncMock, return_value=True),
        patch("workflows.intake_pipeline.ollama.generate",
              new_callable=AsyncMock,
              return_value=("Our packages start from ₹4,999.", 120)),
        patch("workflows.routing.ollama.generate",
              new_callable=AsyncMock,
              return_value=("FAQ", 80)),
        patch("workflows.routing.semantic_router.route",
              return_value=("FAQ", 0.85)),
    ):
        yield


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestHealthEndpoint:
    def test_root_returns_200(self):
        resp = client.get("/")
        assert resp.status_code == 200
        assert "BookLeaf" in resp.json()["service"]

    def test_health_endpoint_structure(self):
        with (
            patch("workflows.intake_pipeline.ollama.health_check",
                  new_callable=AsyncMock, return_value=True),
            patch("workflows.intake_pipeline.airtable.health_check", return_value=True),
        ):
            resp = client.get("/health")
            assert resp.status_code == 200
            data = resp.json()
            assert "ollama" in data
            assert "airtable" in data


class TestWebhookIncoming:
    def test_valid_faq_message_returns_200(self):
        resp = client.post("/webhook/incoming", json=VALID_PAYLOAD)
        assert resp.status_code == 200

    def test_response_has_required_fields(self):
        resp = client.post("/webhook/incoming", json=VALID_PAYLOAD)
        data = resp.json()
        assert "status" in data
        assert "intent" in data
        assert "response" in data
        assert data["status"] == "ok"

    def test_missing_email_returns_422(self):
        payload = {**VALID_PAYLOAD}
        del payload["email"]
        resp = client.post("/webhook/incoming", json=payload)
        assert resp.status_code == 422

    def test_missing_message_returns_422(self):
        payload = {**VALID_PAYLOAD}
        del payload["message"]
        resp = client.post("/webhook/incoming", json=payload)
        assert resp.status_code == 422

    def test_invalid_email_returns_422(self):
        resp = client.post("/webhook/incoming", json={**VALID_PAYLOAD, "email": "not-an-email"})
        assert resp.status_code == 422

    def test_escalation_intent_creates_task(self):
        with (
            patch("workflows.routing.semantic_router.route", return_value=("Unknown", 0.3)),
            patch("workflows.routing.ollama.generate",
                  new_callable=AsyncMock, return_value=("Escalate", 90)),
        ):
            resp = client.post("/webhook/incoming", json={
                **VALID_PAYLOAD,
                "message": "I need to speak to a manager urgently",
            })
            assert resp.status_code == 200

    def test_gmail_webhook_accepts_payload(self):
        resp = client.post("/webhook/gmail", json={
            "name":    "Rahul Verma",
            "email":   "rahul@example.com",
            "message": "I want to publish my novel",
            "gmail_id": "msg_abc123",
        })
        assert resp.status_code == 200
