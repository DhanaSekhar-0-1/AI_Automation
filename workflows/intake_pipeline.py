"""
workflows/intake_pipeline.py
FastAPI application — main entry point for all incoming lead messages.

FIXES APPLIED:
  BUG 8:  data.dict() → data.model_dump() (Pydantic v2)
  BUG 9:  Removed unused imports (hmac, hashlib)
  BUG 11: FastAPI lifespan replaces deprecated on_event handlers
  BUG 12: Conversation history now passed to build_chat_prompt()
  BUG 18: EmailStr replaced with str + field_validator (no email-validator pkg)
  BUG 22 (this session — 50s cold-start fix):
          The first request took 50 extra seconds because sentence-transformers
          all-MiniLM-L6-v2 was loaded lazily on the first message.
          Log showed: "Loading embedding model all-MiniLM-L6-v2" at 10:46:00,
          which is 50 seconds after the lead was created at 10:45:10.
          Fix: pre-warm the semantic router during lifespan startup in a
          background thread so the model is ready before the first message arrives.
          asyncio.to_thread() is used so the blocking model load doesn't
          freeze the async event loop during startup.
"""

import re
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator
from loguru import logger

from config import settings
from database.schema import Lead, Conversation
from integrations.airtable_client import airtable
from integrations.slack_client import slack
from ai.ollama_client import ollama
from ai.prompt_templates import build_chat_prompt, get_faq_answer
from workflows.routing import classify_intent


# ── Email validation ───────────────────────────────────────────────────────────

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ── Lifespan ───────────────────────────────────────────────────────────────────

def _prewarm_embeddings():
    """
    FIX BUG 22: Load the sentence-transformers model and encode FAQ embeddings
    at startup instead of on the first request.
    Runs in a thread (via asyncio.to_thread) so it doesn't block the event loop.
    The SemanticRouter._ensure_loaded() is thread-safe (uses threading.Lock).
    """
    from ai.embeddings import semantic_router
    semantic_router._ensure_loaded()   # triggers model download + FAQ encoding


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("BookLeaf pipeline starting up…")

    # 1. Pre-warm embeddings in background thread (FIX BUG 22)
    #    Run concurrently with Ollama health check to minimise total startup time.
    logger.info("Pre-warming embedding model (sentence-transformers)…")
    embed_task = asyncio.create_task(
        asyncio.to_thread(_prewarm_embeddings)
    )

    # 2. Check Ollama once at startup — NOT on every request
    ollama_ok = await ollama.health_check()
    if not ollama_ok:
        logger.warning(
            f"Ollama not ready at startup. Model '{settings.ollama_model}' may still "
            "be loading. Responses will use fallback text until it's ready. "
            f"Run: ollama pull {settings.ollama_model}"
        )
    else:
        logger.info(f"Ollama ready | model={settings.ollama_model}")

    # 3. Check Airtable once at startup
    airtable_ok = await asyncio.to_thread(airtable.health_check)
    if not airtable_ok:
        logger.warning("Airtable connection failed — check API key and Base ID.")
    else:
        logger.info("Airtable connected")

    # 4. Wait for embeddings to finish loading before accepting requests
    try:
        await embed_task
        logger.info("Embedding model ready — no cold-start delay on first request.")
    except Exception as e:
        logger.warning(f"Embedding pre-warm failed (non-fatal, will load on first request): {e}")

    yield  # ← server is live and serving requests here

    logger.info("BookLeaf pipeline shutting down…")
    await ollama.close()


# ── FastAPI app ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="BookLeaf AI Automation",
    version="2.4.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={"error": "Invalid input", "details": exc.errors()},
    )


async def run_blocking(func, *args):
    return await asyncio.to_thread(func, *args)


# ── Models ─────────────────────────────────────────────────────────────────────

class IncomingMessage(BaseModel):
    name: str
    email: str
    message: str
    phone: str = ""
    source: str = "Webhook"

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL_RE.match(v):
            raise ValueError(f"Invalid email address: '{v}'")
        return v


class PipelineResponse(BaseModel):
    status: str
    intent: str
    response: str
    lead_id: str = ""
    latency_ms: int = 0


# ── Handlers ───────────────────────────────────────────────────────────────────

async def handle_faq(message: str, name: str, history: list[dict]) -> tuple[str, int]:
    """Keyword lookup first (instant). Falls back to LLM only if no keyword match."""
    fast = get_faq_answer(message)
    if fast:
        return fast, 0
    system, prompt = build_chat_prompt(message, lead_name=name, conversation_history=history)
    response, latency = await ollama.generate(prompt, system_prompt=system)
    return response or "Temporary issue. Please try again.", latency


async def handle_escalate(name: str, email: str, message: str) -> tuple[str, int]:
    """Send Slack alert and return holding message immediately."""
    try:
        await slack.notify_escalation(name, email, message)
    except Exception as e:
        logger.error(f"Slack escalation error (non-fatal): {e}")
    return f"Hi {name}, our team will contact you shortly.", 0


# ── Core pipeline ──────────────────────────────────────────────────────────────

async def run_pipeline(payload: IncomingMessage) -> dict:
    """
    Process one message end-to-end.
    No health_check() here — that caused the 83s hang in the previous session.
    ollama.generate() returns FALLBACK_RESPONSE gracefully if Ollama is down.
    """

    # 1. Upsert lead in Airtable
    lead = Lead(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        source=payload.source,
    )
    lead_record = await run_blocking(airtable.upsert_lead, lead)
    lead_id = lead_record.get("id", "")

    # 2. Fetch conversation history for context
    raw_history: list = []
    try:
        raw_history = await run_blocking(airtable.get_conversation_history, payload.email)
    except Exception as e:
        logger.warning(f"History fetch failed (non-fatal): {e}")

    conversation_history = [
        {
            "user":      r["fields"].get("UserMessage", ""),
            "assistant": r["fields"].get("AIResponse", ""),
        }
        for r in raw_history
        if r.get("fields")
    ]

    # 3. Classify intent (embeddings now pre-warmed — no cold-start delay)
    intent, method = await classify_intent(payload.message)
    logger.info(f"Intent={intent} | method={method} | email={payload.email}")

    # 4. Route to handler
    if intent == "FAQ":
        response, latency = await handle_faq(
            payload.message, payload.name, conversation_history
        )
    elif intent == "Escalate":
        response, latency = await handle_escalate(
            payload.name, payload.email, payload.message
        )
    else:
        # LeadQualify or Unknown — LLM generates a conversational response
        system, prompt = build_chat_prompt(
            payload.message, payload.name,
            conversation_history=conversation_history,
        )
        response, latency = await ollama.generate(prompt, system_prompt=system)
        response = response or "Temporary issue. Please try again."

    # 5. Log conversation to Airtable
    conv = Conversation(
        lead_id=lead_id,
        lead_email=payload.email,
        user_message=payload.message,
        ai_response=response,
        intent=intent,
        model_used=settings.ollama_model,
        latency_ms=latency,
    )
    try:
        await run_blocking(airtable.log_conversation, conv)
    except Exception as e:
        logger.error(f"Airtable log_conversation failed (non-fatal): {e}")

    return {
        "status":     "ok",
        "intent":     intent,
        "response":   response,
        "lead_id":    lead_id,
        "latency_ms": latency,
    }


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.get("/")
def root():
    return {"status": "running", "version": "2.4.0"}


@app.get("/health")
async def health():
    airtable_ok = await run_blocking(airtable.health_check)
    ollama_ok   = await ollama.health_check()
    return {
        "status":   "ok" if (airtable_ok and ollama_ok) else "degraded",
        "airtable": airtable_ok,
        "ollama":   ollama_ok,
    }


@app.post("/webhook/incoming", response_model=PipelineResponse)
async def webhook_incoming(data: IncomingMessage):
    logger.info(f"Incoming | name={data.name} | email={data.email}")
    try:
        return await run_pipeline(data)
    except Exception as e:
        logger.error(f"Pipeline unhandled error: {e}")
        return {
            "status":     "error",
            "intent":     "Unknown",
            "response":   "Internal server error. Please try again.",
            "lead_id":    "",
            "latency_ms": 0,
        }


@app.post("/webhook/gmail")
async def webhook_gmail(data: dict):
    payload = IncomingMessage(
        name=data.get("name", "Gmail User"),
        email=data.get("email", ""),
        message=data.get("message", ""),
        source="Gmail",
    )
    return await run_pipeline(payload)


@app.post("/webhook/n8n")
async def webhook_n8n(data: dict):
    payload = IncomingMessage(
        name=data.get("name", "User"),
        email=data.get("email", ""),
        message=data.get("message", ""),
        phone=data.get("phone", ""),
        source=data.get("source", "Webhook"),
    )
    return await run_pipeline(payload)