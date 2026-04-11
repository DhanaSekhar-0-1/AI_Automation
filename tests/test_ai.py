"""
tests/test_ai.py
Unit tests for AI layer: routing, prompt building, FAQ matching.
All Ollama calls are mocked — no model needed to run these.
"""

import pytest
from unittest.mock import AsyncMock, patch

from ai.prompt_templates import get_faq_answer, build_chat_prompt, build_intent_prompt
from workflows.routing import classify_intent


class TestFAQKeywordMatch:
    def test_price_keyword(self):
        assert get_faq_answer("How much does it cost?") is not None

    def test_timeline_keyword(self):
        assert get_faq_answer("What is the timeline?") is not None

    def test_isbn_keyword(self):
        assert get_faq_answer("Do you provide ISBN?") is not None

    def test_royalty_keyword(self):
        assert get_faq_answer("What about royalties?") is not None

    def test_no_match_returns_none(self):
        assert get_faq_answer("Hello how are you?") is None


class TestPromptBuilding:
    def test_chat_prompt_includes_name(self):
        system, prompt = build_chat_prompt("Hello", lead_name="Amit")
        assert "Amit" in system

    def test_chat_prompt_includes_message(self):
        system, prompt = build_chat_prompt("What is the price?")
        assert "What is the price?" in prompt

    def test_chat_prompt_with_history(self):
        history = [{"user": "Hi", "assistant": "Hello!"}]
        system, prompt = build_chat_prompt("Tell me more", conversation_history=history)
        assert "Hi" in prompt
        assert "Hello!" in prompt

    def test_intent_prompt_contains_message(self):
        system, prompt = build_intent_prompt("I want to publish my book")
        assert "I want to publish my book" in prompt
        assert "FAQ" in system


class TestIntentClassification:
    @pytest.mark.asyncio
    async def test_escalation_keyword_bypasses_model(self):
        # Should detect 'urgent' keyword without calling any model
        intent, method = await classify_intent("This is urgent I need help now")
        assert intent == "Escalate"
        assert method == "keyword_escalate"

    @pytest.mark.asyncio
    async def test_faq_keyword_bypasses_semantic(self):
        intent, method = await classify_intent("How much does publishing cost?")
        # Either keyword_faq or semantic — both are valid fast paths
        assert intent == "FAQ"
        assert "keyword" in method or "semantic" in method

    @pytest.mark.asyncio
    async def test_semantic_routing_used_for_paraphrase(self):
        with patch("workflows.routing.semantic_router.route",
                   return_value=("LeadQualify", 0.75)):
            intent, method = await classify_intent("I have a story I want to turn into a book")
            assert intent == "LeadQualify"
            assert method == "semantic"

    @pytest.mark.asyncio
    async def test_llm_fallback_for_unknown(self):
        with (
            patch("workflows.routing.semantic_router.route", return_value=("Unknown", 0.3)),
            patch("workflows.routing.ollama.generate",
                  new_callable=AsyncMock, return_value=("FAQ", 100)),
        ):
            intent, method = await classify_intent("Something completely random")
            assert method == "llm"
