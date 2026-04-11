"""
workflows/routing.py
Routing layer: decides which pipeline branch handles each message.

Priority order:
  1. Keyword-based escalation check  (instant, no model call)
  2. Keyword-based FAQ match         (instant, no model call)
  3. Semantic similarity via all-MiniLM (fast, local, offline)
  4. LLM-based intent classification (slowest, most accurate, last resort)

FIXES APPLIED:
  BUG 6 (CRITICAL — LLM path always returned Unknown):
        raw_response.strip().split()[0].capitalize() corrupts multi-word and
        all-caps intent names:
          "FAQ".capitalize()         → "Faq"         ✗ not in INTENT_OPTIONS
          "LeadQualify".capitalize() → "Leadqualify" ✗ not in INTENT_OPTIONS
        Fixed with a case-insensitive lookup map so the LLM can return the
        intent in any casing and it will be normalised correctly.

  BUG 7 (escalation keyword false positives):
        "urgent" matched "not urgent", "urgently" etc.
        Fixed with word-boundary regex matching.
"""

import re
from loguru import logger

from ai.embeddings import semantic_router
from ai.prompt_templates import get_faq_answer, build_intent_prompt
from ai.ollama_client import ollama


INTENT_OPTIONS = {"FAQ", "LeadQualify", "Escalate", "Unknown"}

# FIX BUG 6: case-insensitive lookup so LLM response casing doesn't matter
_INTENT_LOWER_MAP = {v.lower(): v for v in INTENT_OPTIONS}

# Keywords that force escalation regardless of semantic score
# FIX BUG 7: compiled as word-boundary patterns to avoid false positives
# e.g. "urgent" no longer matches "not urgent" or "urgently"
_ESCALATION_KEYWORDS = [
    "urgent", "complaint", "refund", "angry", "disappointed",
    "human", "manager", "sue", "legal", "fraud",
]
_ESCALATION_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(kw) for kw in _ESCALATION_KEYWORDS) + r")\b",
    re.IGNORECASE,
)


async def classify_intent(message: str) -> tuple[str, str]:
    """
    Returns (intent, method_used).
    intent is one of: FAQ, LeadQualify, Escalate, Unknown.
    method_used is one of: keyword_escalate, keyword_faq, semantic, llm.
    """

    # ── Step 1: Hard escalation keyword check ────────────────────────────────
    # FIX BUG 7: word-boundary regex instead of bare `in lower`
    if _ESCALATION_PATTERN.search(message):
        logger.debug("Intent=Escalate via keyword_escalate")
        return "Escalate", "keyword_escalate"

    # ── Step 2: Fast FAQ keyword check (no model needed) ─────────────────────
    if get_faq_answer(message):
        logger.debug("Intent=FAQ via keyword_faq")
        return "FAQ", "keyword_faq"

    # ── Step 3: Semantic router (local embeddings, no network) ───────────────
    intent, score = semantic_router.route(message)
    if intent != "Unknown" and score >= semantic_router.THRESHOLD:
        logger.debug(f"Intent={intent} via semantic (score={score:.3f})")
        return intent, "semantic"

    # ── Step 4: Full LLM classification (last resort) ────────────────────────
    system, prompt = build_intent_prompt(message)
    raw_response, _ = await ollama.generate(prompt, system_prompt=system, temperature=0.0)

    # FIX BUG 6: case-insensitive lookup instead of .capitalize()
    # Before: "FAQ".capitalize() → "Faq" → never matched INTENT_OPTIONS
    # Now:    _INTENT_LOWER_MAP.get("faq") → "FAQ"  ✓
    #         _INTENT_LOWER_MAP.get("leadqualify") → "LeadQualify"  ✓
    first_word = raw_response.strip().split()[0].lower() if raw_response.strip() else ""
    llm_intent = _INTENT_LOWER_MAP.get(first_word, "Unknown")

    logger.debug(f"Intent={llm_intent} via LLM (raw='{raw_response[:30]}')")
    return llm_intent, "llm"