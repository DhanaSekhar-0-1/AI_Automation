"""
ai/ollama_client.py

FIXES:
  - keep_alive="10m" keeps model in RAM between requests (no reload cost)
  - warmup_model() pre-loads model at startup with a 60s timeout (not 180s)
    so it doesn't block the lifespan forever if Ollama is slow to respond
  - _parse_response() made robust: handles both JSON and NDJSON, never raises
  - generate() always returns a non-empty string — fallback guaranteed
  - Retries: 2 attempts, wait (1,4)s for timeouts and connect errors only
"""

import json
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
        self.max_tokens = settings.ollama_max_tokens   # 120
        self.num_ctx    = settings.ollama_num_ctx       # 512

        # connect=5s: fast-fail if Ollama is down
        # read=180s:  phi3 on CPU needs up to 180s worst case
        self._timeout = httpx.Timeout(connect=5.0, read=180.0, write=10.0, pool=5.0)
        self.client = httpx.AsyncClient(timeout=self._timeout)

    async def close(self):
        await self.client.aclose()
        logger.info("OllamaClient HTTP pool closed.")

    def _parse_response(self, resp: httpx.Response) -> dict:
        """
        Robustly parse Ollama response.
        Handles both single JSON and newline-delimited JSON (NDJSON).
        Never raises — always returns a dict (possibly empty).
        """
        try:
            return resp.json()
        except Exception:
            pass
        try:
            lines = [l.strip() for l in resp.text.strip().splitlines() if l.strip()]
            if lines:
                return json.loads(lines[-1])
        except Exception:
            pass
        return {}

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
    )
    async def _call_ollama(self, payload: dict) -> dict:
        resp = await self.client.post(f"{self.base_url}/api/generate", json=payload)
        resp.raise_for_status()
        return self._parse_response(resp)

    async def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.3,
    ) -> tuple[str, int]:
        payload = {
            "model":      self.model,
            "prompt":     prompt,
            "system":     system_prompt,
            "stream":     False,
            "keep_alive": "10m",  # keep model loaded in RAM for 10 min
            "options": {
                "temperature": temperature,
                "num_predict": self.max_tokens,  # 120 tokens max
                "num_ctx":     self.num_ctx,      # 512 context window
            },
        }
        start = time.monotonic()
        try:
            data    = await self._call_ollama(payload)
            latency = int((time.monotonic() - start) * 1000)
            text    = (data.get("response") or "").strip()
            if not text:
                logger.warning(f"Ollama empty response | data keys={list(data.keys())}")
                return FALLBACK_RESPONSE, latency
            logger.info(f"Ollama OK | model={self.model} | latency={latency}ms")
            return text, latency
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            latency = int((time.monotonic() - start) * 1000)
            logger.warning(f"Ollama unreachable after retries: {exc}")
            return FALLBACK_RESPONSE, latency
        except httpx.HTTPStatusError as exc:
            latency = int((time.monotonic() - start) * 1000)
            logger.error(f"Ollama HTTP {exc.response.status_code}: {exc.response.text[:200]}")
            return FALLBACK_RESPONSE, latency
        except Exception as exc:
            latency = int((time.monotonic() - start) * 1000)
            logger.error(f"Ollama unexpected error: {exc}")
            return FALLBACK_RESPONSE, latency

    async def warmup_model(self) -> bool:
        """
        Pre-load model into RAM at startup.
        Uses a separate 60s-timeout client so it never blocks lifespan > 60s.
        """
        logger.info(f"Warming up model '{self.model}' into RAM…")
        payload = {
            "model":      self.model,
            "prompt":     "Hello",
            "stream":     False,
            "keep_alive": "30m",
            "options": {
                "num_predict": 1,
                "num_ctx":     128,
            },
        }
        start = time.monotonic()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(connect=5.0, read=60.0, write=10.0, pool=5.0)
            ) as warmup_client:
                resp = await warmup_client.post(
                    f"{self.base_url}/api/generate", json=payload
                )
                resp.raise_for_status()
            elapsed = int((time.monotonic() - start) * 1000)
            logger.info(f"Model warm-up done in {elapsed}ms — requests will be fast now.")
            return True
        except Exception as exc:
            logger.warning(f"Model warm-up failed (non-fatal): {exc}")
            return False

    async def health_check(self) -> bool:
        try:
            resp = await self.client.get(f"{self.base_url}/api/tags", timeout=5.0)
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]
            def _base(n): return n.split(":")[0].lower()
            available = any(_base(m) == _base(self.model) or m == self.model for m in models)
            if available:
                logger.info(f"Ollama health OK | model={self.model}")
                await self.warmup_model()
            else:
                logger.warning(f"Model '{self.model}' not found. Available: {models}")
            return available
        except Exception as exc:
            logger.error(f"Ollama health check failed: {exc}")
            return False


ollama = OllamaClient()