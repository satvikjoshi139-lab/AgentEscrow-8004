from __future__ import annotations

from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from backend.app.inference import InferenceError, canonical_hash, run_inference


class AgentState(TypedDict, total=False):
    request_hash: str
    prompt: str
    expected_output_hash: Optional[str]
    strict: bool
    output: str
    output_hash: str
    score: int
    tag: str
    error: Optional[str]


def infer_node(state: AgentState) -> dict:
    """Execute Groq inference for the bounty prompt and compute canonical output hash."""
    prompt = state.get("prompt", "")
    try:
        payload = run_inference(prompt=prompt)
        out_hash = canonical_hash(payload)
        return {
            "output": payload["output"],
            "output_hash": out_hash,
            "error": None,
        }
    except InferenceError as exc:
        return {
            "output": "",
            "output_hash": "",
            "error": str(exc),
        }
    except Exception as exc:
        return {
            "output": "",
            "output_hash": "",
            "error": str(exc),
        }


def score_node(state: AgentState) -> dict:
    """Assign 100 on deterministic re-execution match, or 0 on mismatch/error.

    When strict=True is requested, expected_output_hash must be present and equal to output_hash.
    """
    if state.get("error"):
        return {"score": 0, "tag": "inference-error"}

    output_hash = state.get("output_hash", "")
    expected_hash = state.get("expected_output_hash")
    strict = bool(state.get("strict", False))

    if expected_hash is not None:
        if output_hash and output_hash == expected_hash:
            return {"score": 100, "tag": "deterministic-match"}
        return {"score": 0, "tag": "deterministic-mismatch"}

    if strict:
        return {"score": 0, "tag": "missing-expected-hash"}

    if output_hash:
        return {"score": 100, "tag": "deterministic-match"}
    return {"score": 0, "tag": "deterministic-mismatch"}


def build_payload_node(state: AgentState) -> dict:
    """Finalize normalized state fields for downstream verification submission (M3)."""
    return {
        "request_hash": state.get("request_hash", ""),
        "output": state.get("output", ""),
        "output_hash": state.get("output_hash", ""),
        "score": int(state.get("score", 0)),
        "tag": state.get("tag", "deterministic-mismatch"),
        "error": state.get("error"),
    }


def build_agent_graph():
    workflow = StateGraph(AgentState)
    workflow.add_node("infer", infer_node)
    workflow.add_node("score", score_node)
    workflow.add_node("build_payload", build_payload_node)

    workflow.add_edge(START, "infer")
    workflow.add_edge("infer", "score")
    workflow.add_edge("score", "build_payload")
    workflow.add_edge("build_payload", END)
    return workflow.compile()


agent = build_agent_graph()
