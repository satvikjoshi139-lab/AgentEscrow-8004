from __future__ import annotations

import json
import logging
import os
import time
from typing import Any

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, RateLimitError
from web3 import Web3

logger = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
FALLBACK_GROQ_MODEL = "openai/gpt-oss-120b"
RETRY_DELAYS = (1, 2, 4)
DEFAULT_MAX_TOKENS = 512
DEFAULT_TEMPERATURE = 0
LAST_SYSTEM_FINGERPRINT: str | None = None


def get_last_system_fingerprint() -> str | None:
    """Return the most recent Groq response system_fingerprint observed in this process."""
    return LAST_SYSTEM_FINGERPRINT


class InferenceError(Exception):
    """Raised when Groq inference fails after retries or due to invalid configuration."""


def get_client(api_key: str | None = None) -> OpenAI:
    """Create an OpenAI SDK client pointed at Groq Cloud without making network calls."""
    resolved_key = api_key if api_key is not None else os.getenv("GROQ_API_KEY", "")
    if not resolved_key or resolved_key == "your_key_here":
        raise InferenceError("GROQ_API_KEY environment variable is not configured")
    return OpenAI(base_url=GROQ_BASE_URL, api_key=resolved_key)


def canonical_hash(payload: dict[str, Any]) -> str:
    """Compute canonical keccak256 hex digest of a JSON payload with sorted keys."""
    serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    digest = bytes(Web3.keccak(text=serialized))
    return f"0x{digest.hex()}"


def _is_retryable_error(exc: Exception) -> bool:
    if isinstance(exc, (RateLimitError, APIConnectionError, APITimeoutError)):
        return True
    if isinstance(exc, APIStatusError):
        return exc.status_code == 429 or exc.status_code >= 500
    status_code = getattr(exc, "status_code", None)
    if isinstance(status_code, int):
        return status_code == 429 or status_code >= 500
    return False


def _is_model_unavailable_error(exc: Exception) -> bool:
    status_code = getattr(exc, "status_code", None)
    msg = str(exc).lower()
    if status_code in (400, 404) and ("model" in msg or "not found" in msg or "does not exist" in msg):
        return True
    return "model_not_found" in msg or "model_decommissioned" in msg


def _call_model_with_backoff(
    client: OpenAI,
    prompt: str,
    resolved_model: str,
    seed: int,
    temperature: float = DEFAULT_TEMPERATURE,
    system_prompt: str | None = None,
    include_system_fingerprint: bool = False,
) -> dict[str, Any]:
    global LAST_SYSTEM_FINGERPRINT
    last_error: Exception | None = None
    max_attempts = 1 + len(RETRY_DELAYS)
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    for attempt in range(max_attempts):
        try:
            response = client.chat.completions.create(
                model=resolved_model,
                messages=messages,
                temperature=temperature,
                seed=seed,
                max_tokens=DEFAULT_MAX_TOKENS,
            )
            fingerprint = getattr(response, "system_fingerprint", None)
            LAST_SYSTEM_FINGERPRINT = fingerprint
            output_text = (response.choices[0].message.content or "") if response.choices else ""
            payload: dict[str, Any] = {
                "model": resolved_model,
                "prompt": prompt,
                "output": output_text,
                "seed": seed,
                "temperature": temperature,
                "max_tokens": DEFAULT_MAX_TOKENS,
            }
            if include_system_fingerprint:
                payload["system_fingerprint"] = fingerprint
            return payload
        except Exception as exc:
            last_error = exc
            if attempt < len(RETRY_DELAYS) and _is_retryable_error(exc):
                delay = RETRY_DELAYS[attempt]
                logger.warning(
                    "Groq inference attempt %d/%d failed (%s); retrying in %ds",
                    attempt + 1,
                    max_attempts,
                    exc,
                    delay,
                )
                time.sleep(delay)
                continue
            break

    raise InferenceError(f"Groq inference failed after {max_attempts} attempts: {last_error}") from last_error


def run_inference(
    prompt: str,
    model: str | None = None,
    seed: int = 42,
    temperature: float = DEFAULT_TEMPERATURE,
    system_prompt: str | None = None,
    include_system_fingerprint: bool = False,
) -> dict[str, Any]:
    """Run deterministic-settings Groq inference with 1s/2s/4s backoff and fallback to FALLBACK_GROQ_MODEL."""
    resolved_model = model or os.getenv("GROQ_MODEL") or DEFAULT_GROQ_MODEL
    client = get_client()

    try:
        return _call_model_with_backoff(
            client,
            prompt,
            resolved_model,
            seed,
            temperature=temperature,
            system_prompt=system_prompt,
            include_system_fingerprint=include_system_fingerprint,
        )
    except InferenceError as exc:
        cause = exc.__cause__
        if (
            model is None
            and resolved_model != FALLBACK_GROQ_MODEL
            and cause is not None
            and _is_model_unavailable_error(cause)
        ):
            logger.warning(
                "Primary Groq model %s unavailable (%s); falling back to %s",
                resolved_model,
                cause,
                FALLBACK_GROQ_MODEL,
            )
            return _call_model_with_backoff(
                client,
                prompt,
                FALLBACK_GROQ_MODEL,
                seed,
                temperature=temperature,
                system_prompt=system_prompt,
                include_system_fingerprint=include_system_fingerprint,
            )
        raise
