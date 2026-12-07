from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest

from backend.app import inference
from backend.app.inference import InferenceError, canonical_hash, run_inference


def test_canonical_hash_stable_across_key_order():
    payload_a = {
        "model": "llama-3.3-70b-versatile",
        "prompt": "2+2?",
        "output": "4",
        "seed": 42,
        "temperature": 0,
        "max_tokens": 512,
    }
    payload_b = {
        "max_tokens": 512,
        "temperature": 0,
        "seed": 42,
        "output": "4",
        "prompt": "2+2?",
        "model": "llama-3.3-70b-versatile",
    }

    hash_a = canonical_hash(payload_a)
    hash_b = canonical_hash(payload_b)

    assert hash_a == hash_b
    assert hash_a.startswith("0x")
    assert len(hash_a) == 66


def test_canonical_hash_changes_when_output_changes():
    base = {
        "model": "llama-3.3-70b-versatile",
        "prompt": "Capital of France?",
        "output": "Paris",
        "seed": 42,
        "temperature": 0,
        "max_tokens": 512,
    }
    modified = dict(base, output="Lyon")

    assert canonical_hash(base) != canonical_hash(modified)


def test_backoff_triggers_on_429_and_recovers(monkeypatch, caplog):
    sleep_calls: list[int] = []
    monkeypatch.setattr(inference.time, "sleep", lambda s: sleep_calls.append(s))

    attempts = {"count": 0}

    class FakeRateLimitError(Exception):
        status_code = 429

    class FakeCompletions:
        def create(self, **kwargs):
            attempts["count"] += 1
            if attempts["count"] <= 3:
                raise FakeRateLimitError("rate limited (429)")
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="verified-answer"))]
            )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    monkeypatch.setattr(inference, "get_client", lambda api_key=None: fake_client)

    with caplog.at_level(logging.WARNING):
        result = run_inference("Verify deterministic output", model="llama-3.3-70b-versatile", seed=42)

    assert attempts["count"] == 4
    assert sleep_calls == [1, 2, 4]
    assert result == {
        "model": "llama-3.3-70b-versatile",
        "prompt": "Verify deterministic output",
        "output": "verified-answer",
        "seed": 42,
        "temperature": 0,
        "max_tokens": 512,
    }
    assert len([r for r in caplog.records if "retrying in" in r.message]) == 3


def test_backoff_exhausted_raises_inference_error(monkeypatch):
    sleep_calls: list[int] = []
    monkeypatch.setattr(inference.time, "sleep", lambda s: sleep_calls.append(s))

    class FakeServerError(Exception):
        status_code = 503

    class AlwaysFailCompletions:
        def create(self, **kwargs):
            raise FakeServerError("upstream unavailable")

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=AlwaysFailCompletions()))
    monkeypatch.setattr(inference, "get_client", lambda api_key=None: fake_client)

    with pytest.raises(InferenceError, match="failed after 4 attempts"):
        run_inference("hello")

    assert sleep_calls == [1, 2, 4]


def test_non_retryable_error_fails_immediately(monkeypatch):
    sleep_calls: list[int] = []
    monkeypatch.setattr(inference.time, "sleep", lambda s: sleep_calls.append(s))

    class BadRequestError(Exception):
        status_code = 400

    class FailCompletions:
        def create(self, **kwargs):
            raise BadRequestError("bad request")

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FailCompletions()))
    monkeypatch.setattr(inference, "get_client", lambda api_key=None: fake_client)

    with pytest.raises(InferenceError):
        run_inference("hello")

    assert sleep_calls == []


def test_model_unavailable_falls_back_to_120b(monkeypatch):
    called_models: list[str] = []

    class ModelNotFoundError(Exception):
        status_code = 404

    class FallbackCompletions:
        def create(self, **kwargs):
            called_models.append(kwargs["model"])
            if kwargs["model"] == inference.DEFAULT_GROQ_MODEL:
                raise ModelNotFoundError("model_not_found")
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="fallback-ok"))]
            )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FallbackCompletions()))
    monkeypatch.setattr(inference, "get_client", lambda api_key=None: fake_client)

    result = run_inference("hello")
    assert called_models == [inference.DEFAULT_GROQ_MODEL, inference.FALLBACK_GROQ_MODEL]
    assert result["model"] == inference.FALLBACK_GROQ_MODEL
    assert result["output"] == "fallback-ok"
