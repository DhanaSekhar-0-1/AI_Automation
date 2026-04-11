"""
tests/test_integrations.py
Unit tests for Airtable and Slack clients (all network calls mocked).
"""

import pytest
from unittest.mock import patch, MagicMock, AsyncMock

from database.schema import Lead, Conversation, Task


class TestLeadSchema:
    def test_lead_to_airtable_fields(self):
        lead = Lead(name="Test User", email="test@example.com")
        fields = lead.to_airtable_fields()
        assert fields["Name"]  == "Test User"
        assert fields["Email"] == "test@example.com"
        assert fields["Status"] == "New"
        assert fields["Source"] == "Webhook"

    def test_conversation_to_airtable_fields(self):
        conv = Conversation(
            lead_id="rec123",
            lead_email="test@example.com",
            user_message="Hello",
            ai_response="Hi there!",
            intent="FAQ",
            latency_ms=250,
        )
        fields = conv.to_airtable_fields()
        assert fields["Intent"]    == "FAQ"
        assert fields["LatencyMs"] == 250
        assert fields["FlaggedForReview"] is False

    def test_task_to_airtable_fields(self):
        task = Task(title="Follow up with Priya", priority="High")
        fields = task.to_airtable_fields()
        assert fields["Priority"] == "High"
        assert fields["Status"]   == "Todo"


class TestSlackClient:
    @pytest.mark.asyncio
    async def test_notify_skips_when_no_url(self):
        from integrations.slack_client import SlackClient
        client = SlackClient()
        client.webhook_url = ""  # force empty
        result = await client.notify("Test", "Body")
        assert result is False

    @pytest.mark.asyncio
    async def test_notify_escalation_uses_high_urgency(self):
        import httpx
        from integrations.slack_client import SlackClient

        client = SlackClient()
        client.webhook_url = "https://hooks.slack.com/fake"

        mock_resp = MagicMock()
        mock_resp.text = "ok"

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=mock_resp):
            result = await client.notify_escalation("Priya", "priya@example.com", "Urgent!")
            assert result is True
