"""
ai/prompt_templates.py

SPEED FIXES:
  - SYSTEM_BASE shortened from 47 words → 25 words. Every token in the system
    prompt is processed on every request. Shorter = faster first token.
  - Added "Reply in 2-3 sentences." — prevents phi3 from generating verbose
    responses that push past num_predict and cause truncation or retries.
  - History: reduced from last 4 turns to last 2 turns in build_chat_prompt().
  - Expanded FAQ_RESPONSES from 5 → 22 keywords. Each FAQ hit saves ~40s
    by bypassing the LLM entirely.
"""

# SHORT system prompt — every word costs inference time on every request
SYSTEM_BASE = (
    "You are a helpful assistant for BookLeaf Publishing, India's self-publishing platform. "
    "Be warm, concise. Reply in 2-3 sentences only. "
    "If unsure, offer to connect the user with a human."
)


def build_chat_prompt(
    user_message: str,
    lead_name: str = "",
    conversation_history: list[dict] | None = None,
) -> tuple[str, str]:
    """Returns (system_prompt, user_prompt) for OllamaClient.generate()."""
    name_ctx = f" The user's name is {lead_name}." if lead_name else ""
    system   = SYSTEM_BASE + name_ctx

    history_block = ""
    if conversation_history:
        lines = []
        for turn in conversation_history[-2:]:   # last 2 turns only (was 4)
            lines.append(f"User: {turn['user']}")
            lines.append(f"Assistant: {turn['assistant']}")
        history_block = "\n".join(lines) + "\n"

    prompt = f"{history_block}User: {user_message}\nAssistant:"
    return system, prompt


def build_intent_prompt(user_message: str) -> tuple[str, str]:
    system = "Classify the message. Reply with ONE word only: FAQ, LeadQualify, Escalate, or Unknown."
    prompt = f'Message: "{user_message}"'
    return system, prompt


def build_lead_qualify_prompt(user_message: str, lead_name: str) -> tuple[str, str]:
    system = SYSTEM_BASE + " Ask ONE short question about: manuscript type, word count, or timeline."
    prompt = f'{lead_name}: "{user_message}"\nAssistant:'
    return system, prompt


# ── Expanded FAQ keyword map ───────────────────────────────────────────────────
# Matched BEFORE BERT and LLM — each hit saves ~40s of inference time.
# Sorted by length descending so longer/more specific keys match first.

FAQ_RESPONSES: dict[str, str] = {
    # pricing (5 keywords)
    "how much":      "Our self-publishing packages start from ₹4,999. Visit bookleafpub.com/pricing for the full breakdown.",
    "price":         "Our self-publishing packages start from ₹4,999. Visit bookleafpub.com/pricing for the full breakdown.",
    "cost":          "Our self-publishing packages start from ₹4,999. Visit bookleafpub.com/pricing for the full breakdown.",
    "fee":           "Our self-publishing packages start from ₹4,999. Visit bookleafpub.com/pricing for the full breakdown.",
    "plan":          "Our self-publishing packages start from ₹4,999. Visit bookleafpub.com/pricing for the full breakdown.",
    "package":       "Our self-publishing packages start from ₹4,999. Visit bookleafpub.com/pricing for the full breakdown.",

    # timeline (5 keywords)
    "turnaround":    "Standard publishing takes 30–45 days after manuscript submission. Rush options are available.",
    "how long":      "Standard publishing takes 30–45 days after manuscript submission. Rush options are available.",
    "timeline":      "Standard publishing takes 30–45 days after manuscript submission. Rush options are available.",
    "how many days": "Standard publishing takes 30–45 days after manuscript submission. Rush options are available.",
    "duration":      "Standard publishing takes 30–45 days after manuscript submission. Rush options are available.",

    # isbn
    "isbn":          "Yes — we provide a free ISBN with every publishing package.",

    # royalties (4 keywords)
    "royalt":        "Authors keep 100% of their royalties on all platforms we distribute to.",
    "earning":       "Authors keep 100% of their royalties on all platforms we distribute to.",
    "profit":        "Authors keep 100% of their royalties on all platforms we distribute to.",
    "how much do i": "Authors keep 100% of their royalties on all platforms we distribute to.",

    # format (4 keywords)
    "file type":     "We accept manuscripts in .docx, .doc, and .pdf formats.",
    "format":        "We accept manuscripts in .docx, .doc, and .pdf formats.",
    "submit":        "We accept manuscripts in .docx, .doc, and .pdf formats.",
    "upload":        "We accept manuscripts in .docx, .doc, and .pdf formats.",

    # distribution (3 keywords)
    "distribut":     "We distribute to Amazon, Flipkart, Google Play Books, and 150+ platforms worldwide.",
    "amazon":        "Yes — we distribute to Amazon Kindle and Amazon print-on-demand globally.",
    "platform":      "We distribute to Amazon, Flipkart, Google Play Books, and 150+ platforms worldwide.",

    # cover design
    "cover":         "Yes — we offer professional book cover design as part of our publishing packages.",
    "design":        "Yes — we offer professional book cover design as part of our publishing packages.",

    # editing
    "edit":          "Yes — we offer proofreading and editing services. Contact us for details.",
    "proofread":     "Yes — we offer proofreading and editing services. Contact us for details.",
}


def get_faq_answer(message: str) -> str | None:
    """
    Fast keyword match — runs BEFORE BERT and Ollama.
    Checks longer/more-specific keywords first to avoid partial matches.
    """
    lower = message.lower()
    for keyword in sorted(FAQ_RESPONSES, key=len, reverse=True):
        if keyword in lower:
            return FAQ_RESPONSES[keyword]
    return None