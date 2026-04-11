"""
ai/ollama_client.py
Stable async Ollama client with retries and connection reuse.

CONFIRMED STATE of uploaded version:
  - self.client = httpx.AsyncClient(timeout=self.timeout) where self.timeout
    is a single integer (180) — this sets ALL timeouts (connect, read, write, pool)
    to 180s. So connect failures take 180s to detect instead of 5s.

FIXES:
  - Split into httpx.Timeout(connect=5s, read=180s, write=10s, pool=5s)
    → connect=5s: Ollama-down detected in 5s, not 180s
    → read=180s:  phi3/mistral on CPU gets full time to generate 256 tokens
  - Reduced retries from 3 → 2, wait from (2,8) → (1,4) for faster fallback
  - health_check uses explicit timeout=5.0 (not the generation timeout)
"""

import time
import httpx
from loguru import logger
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log,
)
import logging

from config import settings


FALLBACK_RESPONSE = (
    "Thank you for reaching out to BookLeaf Publishing! "
    "Our team will get back to you shortly. "
    "For urgent queries, email us at info@bookleafpub.com."
)


class OllamaClient:
    def __init__(self):
        self.base_url   = settings.ollama_base_url
        self.model      = settings.ollama_model
        self.max_tokens = settings.ollama_max_tokens  # 256 — faster generation

        # Split timeouts: fast connect detection + generous read for generation
        self._timeout = httpx.Timeout(
            connect=5.0,    # fail fast if Ollama process isn't running
            read=180.0,     # phi3/mistral on CPU: 35-90s typical, 180s max
            write=10.0,
            pool=5.0,
        )
        self.client = httpx.AsyncClient(timeout=self._timeout)

    async def close(self):
        """Called from FastAPI lifespan on shutdown — prevents fd leak."""
        await self.client.aclose()
        logger.info("OllamaClient HTTP connection pool closed.")

    # ── Retryable raw HTTP call ────────────────────────────────────────────────

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def _call_ollama(self, payload: dict) -> dict:
        """
        Isolated so tenacity can observe exceptions and apply real waits.
        Previously exceptions were swallowed by generate() before tenacity saw them.
        """
        resp = await self.client.post(
            f"{self.base_url}/api/generate",
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()

    # ── Public generate ────────────────────────────────────────────────────────

    async def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.3,
    ) -> tuple[str, int]:
        """
        Returns (response_text, latency_ms).
        Always returns a string — FALLBACK_RESPONSE on any error.
        """
        payload = {
            "model":  self.model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": self.max_tokens,
            },
        }

        start = time.monotonic()

        try:
            data    = await self._call_ollama(payload)
            latency = int((time.monotonic() - start) * 1000)

            text = data.get("response", "").strip()
            if not text:
                logger.warning("Ollama returned an empty response body.")
                return FALLBACK_RESPONSE, latency

            logger.info(f"Ollama OK | model={self.model} | latency={latency}ms")
            return text, latency

        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            latency = int((time.monotonic() - start) * 1000)
            logger.warning(f"Ollama unreachable after retries: {exc}")
            return FALLBACK_RESPONSE, latency

        except httpx.HTTPStatusError as exc:
            latency = int((time.monotonic() - start) * 1000)
            logger.error(f"Ollama HTTP error {exc.response.status_code}: {exc}")
            return FALLBACK_RESPONSE, latency

        except Exception as exc:
            latency = int((time.monotonic() - start) * 1000)
            logger.error(f"Ollama unexpected error: {exc}")
            return FALLBACK_RESPONSE, latency

    # ── Health check ───────────────────────────────────────────────────────────

    async def health_check(self) -> bool:
        """
        Quick probe — own 5s timeout, not the generation timeout.
        Normalises model names: "phi3" matches "phi3:latest", "phi3:mini" etc.
        Called ONCE at startup in lifespan — never per-request.
        """
        try:
            resp = await self.client.get(
                f"{self.base_url}/api/tags",
                timeout=5.0,
            )
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]

            def _base(name: str) -> str:
                return name.split(":")[0].lower()

            configured_base = _base(self.model)
            available = any(
                _base(m) == configured_base or m == self.model
                for m in models
            )

            if not available:
                logger.warning(
                    f"Model '{self.model}' not found. "
                    f"Available: {models}. Run: ollama pull {self.model}"
                )
            else:
                logger.info(f"Ollama health OK | model={self.model} available")

            return available

        except Exception as exc:
            logger.error(f"Ollama health check failed: {exc}")
            return False


# Module-level singleton
ollama = OllamaClient()