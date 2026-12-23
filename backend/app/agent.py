"""LangGraph V2 agent flow: load_prompt -> infer_patch -> apply_and_test -> build_verdict -> submit_verdict."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Any, TypedDict

from eth_abi import encode
from eth_account import Account
from eth_account.messages import encode_defunct
from eth_hash.auto import keccak
from langgraph.graph import END, StateGraph

from app import checker, db, inference


class AgentState(TypedDict, total=False):
    request_hash: str
    prompt: str
    test_suite_path: str
    base_repo: str
    output_patch: str
    output_hash: str
    self_test_passed: bool
    transcript_hash: str
    verdict_score: int
    error: str | None


def _extract_patch(raw: str) -> str:
    """Extract unified diff or fenced code block from LLM output."""
    if "```diff" in raw:
        return raw.split("```diff", 1)[1].split("```", 1)[0].strip() + "\n"
    if "```" in raw:
        return raw.split("```", 1)[1].split("```", 1)[0].strip() + "\n"
    return raw.strip() + "\n"


def load_prompt(state: AgentState) -> AgentState:
    row = db.get_bounty(state["request_hash"])
    prompt = state.get("prompt") or (f"Resolve code bounty {state['request_hash']}" if row else "")
    return {**state, "prompt": prompt}


def infer_patch(state: AgentState) -> AgentState:
    if state.get("output_patch"):
        patch = state["output_patch"]
    else:
        raw = inference.run_inference(state.get("prompt", ""))
        patch = _extract_patch(raw)
    patch_hash = "0x" + keccak(patch.encode("utf-8")).hex()
    return {**state, "output_patch": patch, "output_hash": patch_hash}


def apply_and_test(state: AgentState) -> AgentState:
    suite_path = state.get("test_suite_path", "")
    if not suite_path or not Path(suite_path).exists():
        return {
            **state,
            "self_test_passed": False,
            "transcript_hash": "0x" + ("00" * 32),
            "error": "missing_test_suite",
        }

    with tempfile.NamedTemporaryFile("w", suffix=".patch", delete=False, encoding="utf-8") as tf:
        tf.write(state.get("output_patch", ""))
        patch_file = tf.name

    try:
        res = checker.verify_patch(
            patch_file=patch_file,
            test_suite_file=suite_path,
            base_repo=state.get("base_repo"),
        )
        return {
            **state,
            "self_test_passed": bool(res["passed"]),
            "transcript_hash": res["transcript_hash"],
            "error": res.get("error"),
        }
    finally:
        Path(patch_file).unlink(missing_ok=True)


def build_verdict(state: AgentState) -> AgentState:
    score = 100 if state.get("self_test_passed") else 0
    return {**state, "verdict_score": score}


def sign_verdict(
    request_hash: str,
    output_hash: str,
    score: int,
    nonce: int,
    verifier_private_key: str,
    requester_private_key: str | None = None,
) -> bytes:
    """Sign (requestHash, outputHash, score, nonce) with verifier key; fail loudly if keys collide."""
    if not verifier_private_key:
        raise ValueError("VERIFIER_PRIVATE_KEY is required")
    if requester_private_key and verifier_private_key.lower() == requester_private_key.lower():
        raise ValueError("Key collision: VERIFIER_PRIVATE_KEY must differ from REQUESTER_PRIVATE_KEY")

    verifier_acct = Account.from_key(verifier_private_key)
    if requester_private_key:
        req_acct = Account.from_key(requester_private_key)
        if verifier_acct.address.lower() == req_acct.address.lower():
            raise ValueError("Key collision: verifier address equals requester address")

    encoded = encode(
        ["bytes32", "bytes32", "uint8", "uint256"],
        [bytes.fromhex(request_hash[2:]), bytes.fromhex(output_hash[2:]), int(score), int(nonce)],
    )
    digest = keccak(encoded)
    signed = Account.sign_message(encode_defunct(primitive=digest), private_key=verifier_private_key)
    return bytes(signed.signature)


def submit_verdict(state: AgentState) -> AgentState:
    verifier_key = os.environ.get("VERIFIER_PRIVATE_KEY", "")
    requester_key = os.environ.get("REQUESTER_PRIVATE_KEY")
    if not verifier_key:
        return {**state, "error": "missing_verifier_key"}

    sig = sign_verdict(
        request_hash=state["request_hash"],
        output_hash=state["output_hash"],
        score=int(state["verdict_score"]),
        nonce=1,
        verifier_private_key=verifier_key,
        requester_private_key=requester_key,
    )
    return {**state, "error": None if sig else "sign_failed"}


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("load_prompt", load_prompt)
    graph.add_node("infer_patch", infer_patch)
    graph.add_node("apply_and_test", apply_and_test)
    graph.add_node("build_verdict", build_verdict)
    graph.add_node("submit_verdict", submit_verdict)

    graph.set_entry_point("load_prompt")
    graph.add_edge("load_prompt", "infer_patch")
    graph.add_edge("infer_patch", "apply_and_test")
    graph.add_edge("apply_and_test", "build_verdict")
    graph.add_edge("build_verdict", "submit_verdict")
    graph.add_edge("submit_verdict", END)
    return graph.compile()


def handle_bounty(
    request_hash: str,
    prompt: str = "",
    test_suite_path: str = "",
    base_repo: str | None = None,
) -> dict[str, Any]:
    app = build_graph()
    initial: AgentState = {
        "request_hash": request_hash,
        "prompt": prompt,
        "test_suite_path": test_suite_path,
    }
    if base_repo:
        initial["base_repo"] = base_repo
    return dict(app.invoke(initial))
