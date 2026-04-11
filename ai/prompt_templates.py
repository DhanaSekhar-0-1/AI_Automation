"""
ai/prompt_templates.py
All prompt templates in one place.
Swap or tune these without touching pipeline logic.
"""

SYSTEM_BASE = """You are a helpful assistant for BookLeaf Publishing, one of India's leading
self-publishing platforms. Be concise, professional, and warm. Always stay on topic.
If you don't know something, say so honestly and offer to connect the user with a human."""


def build_chat_prompt(
    user_message: str,
    lead_name: str = "",
    conversation_history: list[dict] | None = None,
) -> tuple[str, str]:
    """
    Returns (system_prompt, user_prompt) ready to pass to OllamaClient.generate().
    """
    name_ctx = f" The user's name is {lead_name}." if lead_name else ""
    system = SYSTEM_BASE + name_ctx

    history_block = ""
    if conversation_history:
        lines = []
        for turn in conversation_history[-4:]:   # keep last 4 turns for context
            lines.append(f"User: {turn['user']}")
            lines.append(f"Assistant: {turn['assistant']}")
        history_block = "\n".join(lines) + "\n"

    prompt = f"{history_block}User: {user_message}\nAssistant:"
    return system, prompt


def build_intent_prompt(user_message: str) -> tuple[str, str]:
    """
    Asks the model to classify the user's intent.
    Returns (system_prompt, user_prompt).
    """
    system = (
        "You are an intent classifier. Reply with ONLY one word from this list: "
        "FAQ, LeadQualify, Escalate, Unknown. No explanation."
    )
    prompt = f"Classify this message: \"{user_message}\""
    return system, prompt


def build_lead_qualify_prompt(
    user_message: str,
    lead_name: str,
) -> tuple[str, str]:
    """
    Prompt for the lead qualification path.
    """
    system = (
        SYSTEM_BASE
        + " Your goal is to understand the user's publishing needs. "
        "Ask ONE clarifying question about: manuscript type, word count, or timeline. "
        "Be conversational, not robotic."
    )
    prompt = f"{lead_name} says: \"{user_message}\"\nAssistant:"
    return system, prompt


FAQ_RESPONSES: dict[str, str] = {
    "price":    "Our self-publishing packages start from ₹4,999. Visit bookleafpub.com/pricing for the full breakdown.",
    "timeline": "Standard publishing takes 30–45 days after manuscript submission. Rush options are available.",
    "isbn":     "Yes — we provide a free ISBN with every publishing package.",
    "royalty":  "Authors keep 100% of their royalties on all platforms we distribute to.",
    "format":   "We accept manuscripts in .docx, .doc, and .pdf formats.",
}


def get_faq_answer(message: str) -> str | None:
    """
    Fast keyword-based FAQ lookup before calling the LLM.
    Returns an answer string if matched, None otherwise.
    """
    lower = message.lower()
    for keyword, answer in FAQ_RESPONSES.items():
        if keyword in lower:
            return answer
    return None
