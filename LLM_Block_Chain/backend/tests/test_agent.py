from __future__ import annotations

from backend.app import agent as agent_module
from backend.app.inference import InferenceError, canonical_hash


def test_agent_graph_end_to_end_monkeypatched(monkeypatch):
    fake_payload = {
        "model": "llama-3.3-70b-versatile",
        "prompt": "Compute 6 * 7",
        "output": "42",
        "seed": 42,
        "temperature": 0,
        "max_tokens": 512,
    }

    monkeypatch.setattr(agent_module, "run_inference", lambda prompt: fake_payload)

    result = agent_module.agent.invoke(
        {
            "request_hash": "0x" + "11" * 32,
            "prompt": "Compute 6 * 7",
        }
    )

    expected_hash = canonical_hash(fake_payload)
    assert result["request_hash"] == "0x" + "11" * 32
    assert result["output"] == "42"
    assert result["output_hash"] == expected_hash
    assert result["score"] == 100
    assert result["tag"] == "deterministic-match"
    assert result["error"] is None


def test_agent_graph_mismatch_scores_zero(monkeypatch):
    fake_payload = {
        "model": "llama-3.3-70b-versatile",
        "prompt": "Compute 6 * 7",
        "output": "43",
        "seed": 42,
        "temperature": 0,
        "max_tokens": 512,
    }
    monkeypatch.setattr(agent_module, "run_inference", lambda prompt: fake_payload)

    result = agent_module.agent.invoke(
        {
            "request_hash": "0x" + "22" * 32,
            "prompt": "Compute 6 * 7",
            "expected_output_hash": "0x" + "aa" * 32,
        }
    )

    assert result["score"] == 0
    assert result["tag"] == "deterministic-mismatch"
    assert result["error"] is None


def test_agent_graph_handles_inference_error(monkeypatch):
    def boom(prompt):
        raise InferenceError("Groq 429 retries exhausted")

    monkeypatch.setattr(agent_module, "run_inference", boom)

    result = agent_module.agent.invoke(
        {
            "request_hash": "0x" + "33" * 32,
            "prompt": "Any prompt",
        }
    )

    assert result["output"] == ""
    assert result["output_hash"] == ""
    assert result["score"] == 0
    assert result["tag"] == "inference-error"
    assert "Groq 429 retries exhausted" in result["error"]


def test_agent_graph_strict_requires_expected_output_hash(monkeypatch):
    fake_payload = {
        "model": "openai/gpt-oss-20b",
        "prompt": "Compute 6 * 7",
        "output": "42",
        "seed": 42,
        "temperature": 0,
        "max_tokens": 512,
    }
    monkeypatch.setattr(agent_module, "run_inference", lambda prompt: fake_payload)

    missing_res = agent_module.agent.invoke(
        {
            "request_hash": "0x" + "44" * 32,
            "prompt": "Compute 6 * 7",
            "strict": True,
        }
    )
    assert missing_res["score"] == 0
    assert missing_res["tag"] == "missing-expected-hash"

    expected_hash = canonical_hash(fake_payload)
    match_res = agent_module.agent.invoke(
        {
            "request_hash": "0x" + "55" * 32,
            "prompt": "Compute 6 * 7",
            "expected_output_hash": expected_hash,
            "strict": True,
        }
    )
    assert match_res["score"] == 100
    assert match_res["tag"] == "deterministic-match"
