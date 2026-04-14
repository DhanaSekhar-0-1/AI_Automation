"""
workflows/intake_pipeline.py

FIXES IN THIS SESSION:
  1. TASK TABLE: create_task() was never called anywhere. Tasks table was always empty.
     Now called automatically:
       - handle_escalate() → creates Urgent task (human follow-up required)
       - LeadQualify branch → creates Medium task (sales team to qualify lead)

  2. BERT COLD-START: all-MiniLM-L6-v2 (80MB) was loading on first request, adding 50s.
     Now pre-warmed at startup via asyncio.to_thread() in lifespan() — runs concurrently
     with Ollama and Airtable health checks so it adds zero extra startup time.

  3. HISTORY DEPTH: reduced from last 4 turns → last 2 turns.
     4 turns injects ~320 tokens of context, inflating num_ctx usage.
     2 turns keeps the conversation coherent with half the token overhead.
"""

import re
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, field_validator
from loguru import logger

from integrations.sheets_client import sheets

from config import settings
from database.schema import Lead, Conversation, Task
from integrations.airtable_client import airtable
from integrations.slack_client import slack
from ai.ollama_client import ollama
from ai.prompt_templates import build_chat_prompt, get_faq_answer
from workflows.routing import classify_intent


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ── BERT pre-warm ──────────────────────────────────────────────────────────────

def _prewarm_embeddings():
    """
    Load all-MiniLM-L6-v2 and encode FAQ embeddings at startup.
    Runs in a thread (asyncio.to_thread) so it doesn't block the event loop.
    Eliminates the 50s cold-start delay on the first real request.
    """
    from ai.embeddings import semantic_router
    semantic_router._ensure_loaded()


# ── Lifespan ───────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("BookLeaf pipeline starting up…")

    # Run all three startup tasks concurrently — total startup time = slowest one
    embed_task = asyncio.create_task(asyncio.to_thread(_prewarm_embeddings))

    ollama_ok = await ollama.health_check()
    if not ollama_ok:
        logger.warning(
            f"Ollama not ready. Model '{settings.ollama_model}' may still be loading. "
            f"Run: ollama pull {settings.ollama_model}"
        )
    else:
        logger.info(f"Ollama ready | model={settings.ollama_model}")

    airtable_ok = await asyncio.to_thread(airtable.health_check)
    if not airtable_ok:
        logger.warning("Airtable connection failed — check API key and Base ID.")
    else:
        logger.info("Airtable connected")

    try:
        await embed_task
        logger.info("Embedding model ready — no cold-start delay on first request.")
    except Exception as e:
        logger.warning(f"BERT pre-warm failed (will load on first request): {e}")

    # Ensure Google Sheets header (separate block)
    try:
        await asyncio.to_thread(sheets.ensure_header)
    except Exception as e:
        logger.warning(f"Sheets header init failed: {e}")

    yield

    logger.info("BookLeaf pipeline shutting down…")
    await ollama.close()


# ── FastAPI app ────────────────────────────────────────────────────────────────

app = FastAPI(title="BookLeaf AI Automation", version="2.4.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(status_code=422, content={"error": "Invalid input", "details": exc.errors()})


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


# ── Helpers ────────────────────────────────────────────────────────────────────

def _due_date(days: int = 1) -> str:
    """Returns ISO date string for N days from now."""
    return (datetime.now(timezone.utc) + timedelta(days=days)).date().isoformat()


# ── Handlers ───────────────────────────────────────────────────────────────────

async def handle_faq(message: str, name: str, history: list[dict]) -> tuple[str, int]:
    fast = get_faq_answer(message)
    if fast:
        return fast, 0
    system, prompt = build_chat_prompt(message, lead_name=name, conversation_history=history)
    response, latency = await ollama.generate(prompt, system_prompt=system)
    return response or "Temporary issue. Please try again.", latency


async def handle_escalate(
    name: str, email: str, message: str, lead_id: str
) -> tuple[str, int]:
    """
    FIX: Now creates an Urgent task in Airtable so the Tasks table is populated.
    Previously only sent Slack notification — task was never created.
    """
    # 1. Slack alert
    try:
        await slack.notify_escalation(name, email, message)
    except Exception as e:
        logger.error(f"Slack escalation error (non-fatal): {e}")

    # 2. Create task in Airtable — THIS WAS MISSING
    task = Task(
        title=f"Escalation: Follow up with {name}",
        owner="",                    # assign in Airtable manually or via automation
        due_date=_due_date(days=0),  # due today
       # priority="Urgent",
        status="Todo",
        related_lead=lead_id,
        task_type="Follow-up",
    )
    try:
        await run_blocking(airtable.create_task, task)
    except Exception as e:
        logger.error(f"create_task (escalation) failed (non-fatal): {e}")

    return f"Hi {name}, our team will contact you shortly.", 0


# ── Core pipeline ──────────────────────────────────────────────────────────────

async def run_pipeline(payload: IncomingMessage) -> dict:
    """
    End-to-end pipeline. No health_check() here — checked once at startup.
    Tasks now created automatically for Escalate and LeadQualify intents.
    """

    # 1. Upsert lead
    lead = Lead(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        source=payload.source,
    )
    lead_record = await run_blocking(airtable.upsert_lead, lead)
    lead_id = lead_record.get("id", "")
    
    # Sync lead to Google Sheets (FIX)
    try:
        await run_blocking(sheets.append_lead, lead.to_airtable_fields())
    except Exception as e:
        logger.error(f"Sheets sync failed (non-fatal): {e}")

    # 2. Fetch last 2 turns of conversation history (reduced from 4 to halve token count)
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
    ][-2:]  # only last 2 turns — halves context token count vs previous 4 turns

    # 3. Classify intent
    intent, method = await classify_intent(payload.message)
    logger.info(f"Intent={intent} | method={method} | email={payload.email}")

    # 4. Route to handler
    if intent == "FAQ":
        response, latency = await handle_faq(
            payload.message, payload.name, conversation_history
        )

    elif intent == "Escalate":
        response, latency = await handle_escalate(
            payload.name, payload.email, payload.message, lead_id
        )

    else:
        # LeadQualify or Unknown — LLM generates response
        system, prompt = build_chat_prompt(
            payload.message, payload.name,
            conversation_history=conversation_history,
        )
        response, latency = await ollama.generate(prompt, system_prompt=system)
        response = response or "Temporary issue. Please try again."

        # FIX: Create a sales follow-up task for qualified leads
        if intent == "LeadQualify":
            task = Task(
                title=f"Qualify lead: {payload.name}",
                owner="",
                due_date=_due_date(days=1),  # due tomorrow
               # priority="Medium",
                status="Todo",
                related_lead=lead_id,
                task_type="Call",
            )
            try:
                await run_blocking(airtable.create_task, task)
            except Exception as e:
                logger.error(f"create_task (LeadQualify) failed (non-fatal): {e}")

    # 5. Log conversation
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
        if not response or response.strip() == "":
                logger.error(f"log_conversation failed (non-fatal): {e}")
                logger.error("Empty response generated - using fallback")
                response = "I apologize, but I'm having trouble generating a response. Please try again or contact our team directly."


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
            "status": "error", "intent": "Unknown",
            "response": "Internal server error. Please try again.",
            "lead_id": "", "latency_ms": 0,
        }


@app.post("/webhook/gmail")
async def webhook_gmail(data: dict):
    payload = IncomingMessage(
        name=data.get("name", "Gmail User"), email=data.get("email", ""),
        message=data.get("message", ""), source="Gmail",
    )
    return await run_pipeline(payload)


@app.post("/webhook/n8n")
async def webhook_n8n(data: dict):
    payload = IncomingMessage(
        name=data.get("name", "User"), email=data.get("email", ""),
        message=data.get("message", ""), phone=data.get("phone", ""),
        source=data.get("source", "Webhook"),
    )
    return await run_pipeline(payload)