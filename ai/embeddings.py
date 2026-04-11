"""
ai/embeddings.py
Local semantic similarity using all-MiniLM-L6-v2 (via sentence-transformers).
Used in the routing layer to match queries against an FAQ knowledge base
WITHOUT calling the full LLM — fast, free, offline.

FIXES APPLIED:
  BUG 17 (thread safety): _ensure_loaded() had a TOCTOU race condition — two
          concurrent async tasks (via asyncio.to_thread) could both see
          self._embeddings is None and both start loading the 80MB model.
          Fixed with threading.Lock so only one thread loads, others wait.
"""

from __future__ import annotations
import threading
import numpy as np
from loguru import logger

# Lazy-load the model (only imports when first used, saves startup time)
_model = None
_model_lock = threading.Lock()

FAQ_KNOWLEDGE_BASE: list[dict] = [
    {"question": "How much does publishing cost?",        "intent": "FAQ",         "key": "price"},
    {"question": "What are your pricing plans?",          "intent": "FAQ",         "key": "price"},
    {"question": "How long does publishing take?",        "intent": "FAQ",         "key": "timeline"},
    {"question": "What is the turnaround time?",          "intent": "FAQ",         "key": "timeline"},
    {"question": "Do you provide an ISBN?",               "intent": "FAQ",         "key": "isbn"},
    {"question": "What royalties do authors get?",        "intent": "FAQ",         "key": "royalty"},
    {"question": "I want to publish my book",             "intent": "LeadQualify", "key": ""},
    {"question": "I have a manuscript ready",             "intent": "LeadQualify", "key": ""},
    {"question": "I need urgent help with my account",    "intent": "Escalate",    "key": ""},
    {"question": "I want to speak to a human",            "intent": "Escalate",    "key": ""},
    {"question": "This is urgent",                        "intent": "Escalate",    "key": ""},
]


def _get_model():
    """
    FIX BUG 17: Thread-safe lazy model loader.
    Uses double-checked locking to avoid acquiring the lock on every call
    once the model is already loaded.
    """
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:  # re-check inside lock
                from sentence_transformers import SentenceTransformer
                logger.info("Loading embedding model all-MiniLM-L6-v2 …")
                _model = SentenceTransformer("all-MiniLM-L6-v2")
                logger.info("Embedding model loaded.")
    return _model


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


class SemanticRouter:
    """
    Pre-encodes the FAQ knowledge base at startup.
    At query time, finds the closest FAQ entry via cosine similarity.
    Falls back to "Unknown" intent when confidence is below threshold.
    """

    THRESHOLD = 0.55  # tune: lower = more sensitive, higher = stricter

    def __init__(self):
        self._embeddings: list[np.ndarray] | None = None
        self._lock = threading.Lock()  # FIX BUG 17: per-instance lock for embeddings

    def _ensure_loaded(self):
        """
        FIX BUG 17: Thread-safe embedding loader using double-checked locking.
        """
        if self._embeddings is None:
            with self._lock:
                if self._embeddings is None:  # re-check inside lock
                    model = _get_model()
                    questions = [item["question"] for item in FAQ_KNOWLEDGE_BASE]
                    self._embeddings = model.encode(questions, convert_to_numpy=True)
                    logger.info(f"Encoded {len(questions)} FAQ embeddings.")

    def route(self, user_message: str) -> tuple[str, float]:
        """
        Returns (intent, confidence_score).
        intent is one of: FAQ, LeadQualify, Escalate, Unknown.
        """
        self._ensure_loaded()
        model = _get_model()
        query_emb = model.encode([user_message], convert_to_numpy=True)[0]

        scores = [
            _cosine_similarity(query_emb, kb_emb)
            for kb_emb in self._embeddings  # type: ignore[union-attr]
        ]
        best_idx = int(np.argmax(scores))
        best_score = scores[best_idx]

        if best_score < self.THRESHOLD:
            return "Unknown", best_score

        matched = FAQ_KNOWLEDGE_BASE[best_idx]
        logger.debug(
            f"Semantic route: '{user_message[:40]}' → {matched['intent']} "
            f"(score={best_score:.3f}, matched='{matched['question']}')"
        )
        return matched["intent"], best_score


# Module-level singleton (lazy-loaded, thread-safe)
semantic_router = SemanticRouter()