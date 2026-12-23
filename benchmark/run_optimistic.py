from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, TypeVar

from web3 import Web3

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark.metrics import capital_lockup, gas_from_receipt, latency_seconds, write_csv

DEFAULT_RPC_URL = "https://sepolia.base.org"
CHALLENGE_WINDOW_SECONDS = 24 * 3600
MAX_LOG_BLOCK_CHUNK = 450
RPC_RETRY_DELAYS = (1.0, 2.0, 4.0)

T = TypeVar("T")

ESCROW_EVENTS_ABI: list[dict[str, Any]] = [
    {
        "type": "event",
        "name": "BountyCreated",
        "anonymous": False,
        "inputs": [
            {"name": "requestHash", "type": "bytes32", "indexed": True},
            {"name": "requester", "type": "address", "indexed": True},
            {"name": "agent", "type": "address", "indexed": True},
            {"name": "reward", "type": "uint256", "indexed": False},
            {"name": "challengeDeadline", "type": "uint256", "indexed": False},
        ],
    },
    {
        "type": "event",
        "name": "VerificationSubmitted",
        "anonymous": False,
        "inputs": [
            {"name": "requestHash", "type": "bytes32", "indexed": True},
            {"name": "verifier", "type": "address", "indexed": True},
            {"name": "score", "type": "uint8", "indexed": False},
            {"name": "responseURI", "type": "string", "indexed": False},
            {"name": "responseHash", "type": "bytes32", "indexed": False},
            {"name": "tag", "type": "string", "indexed": False},
        ],
    },
    {
        "type": "event",
        "name": "Finalized",
        "anonymous": False,
        "inputs": [
            {"name": "requestHash", "type": "bytes32", "indexed": True},
            {"name": "agent", "type": "address", "indexed": True},
            {"name": "reward", "type": "uint256", "indexed": False},
        ],
    },
]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Benchmark optimistic AgentEscrow lifecycle latency, gas, and capital lockup."
    )
    parser.add_argument("--request-hash", required=True, help="0x-prefixed 32-byte requestHash")
    parser.add_argument("--rpc", default=os.getenv("BASE_SEPOLIA_RPC_URL", DEFAULT_RPC_URL), help="Base Sepolia RPC URL")
    parser.add_argument(
        "--escrow-address",
        default=os.getenv("AGENT_ESCROW_ADDRESS", ""),
        help="Deployed AgentEscrow contract address",
    )
    parser.add_argument("--from-block", type=int, default=0, help="Starting block number for log query")
    parser.add_argument(
        "--to-block",
        default="latest",
        help="Ending block number or 'latest' (default: latest)",
    )
    parser.add_argument(
        "--output",
        default="benchmark/results/optimistic_benchmark.csv",
        help="Output CSV path",
    )
    return parser.parse_args(argv)


def _to_bytes32(hex_str: str) -> bytes:
    cleaned = hex_str[2:] if hex_str.startswith("0x") else hex_str
    return bytes.fromhex(cleaned.rjust(64, "0"))


def _is_payload_too_large(exc: Exception) -> bool:
    resp = getattr(exc, "response", None)
    if getattr(resp, "status_code", None) == 413:
        return True
    msg = str(exc).lower()
    return "413" in msg or "payload too large" in msg or "block range" in msg


def _with_rpc_retry(fn: Callable[[], T]) -> T:
    last_exc: Exception | None = None
    attempts = 1 + len(RPC_RETRY_DELAYS)
    for idx in range(attempts):
        try:
            return fn()
        except Exception as exc:
            if _is_payload_too_large(exc):
                raise
            last_exc = exc
            if idx < len(RPC_RETRY_DELAYS):
                time.sleep(RPC_RETRY_DELAYS[idx])
                continue
            break
    assert last_exc is not None
    raise last_exc


def _resolve_to_block(w3: Web3, to_block: int | str) -> int:
    if isinstance(to_block, int):
        return to_block
    if str(to_block).strip().lower() == "latest":
        return int(_with_rpc_retry(lambda: w3.eth.block_number))
    return int(to_block)


def fetch_logs_chunked(
    event_obj: Any,
    from_block: int,
    to_block: int,
    argument_filters: dict[str, Any],
    chunk_size: int = MAX_LOG_BLOCK_CHUNK,
) -> list[Any]:
    """Query contract event logs in 450-block windows, halving automatically if RPC returns 413."""
    if to_block < from_block:
        return []
    logs: list[Any] = []
    start = from_block
    cur_chunk = max(1, chunk_size)
    while start <= to_block:
        end = min(start + cur_chunk - 1, to_block)
        try:
            chunk = _with_rpc_retry(
                lambda s=start, e=end: event_obj.get_logs(
                    from_block=s,
                    to_block=e,
                    argument_filters=argument_filters,
                )
            )
            logs.extend(chunk)
            start = end + 1
        except Exception as exc:
            if _is_payload_too_large(exc) and cur_chunk > 1:
                cur_chunk = min(max(1, cur_chunk // 2), 200)
                continue
            raise
    return logs


def collect_optimistic_row(
    w3: Web3,
    escrow_address: str,
    request_hash: str,
    from_block: int = 0,
    to_block: int | str = "latest",
) -> dict[str, Any]:
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(escrow_address),
        abi=ESCROW_EVENTS_ABI,
    )
    req_b32 = _to_bytes32(request_hash)
    resolved_to = _resolve_to_block(w3, to_block)
    flt = {"requestHash": req_b32}

    created_logs = fetch_logs_chunked(contract.events.BountyCreated(), from_block, resolved_to, flt)
    if not created_logs:
        raise LookupError(f"No BountyCreated event found for request_hash={request_hash}")

    created = created_logs[0]
    created_block = int(created["blockNumber"])
    verify_logs = fetch_logs_chunked(contract.events.VerificationSubmitted(), created_block, resolved_to, flt)
    finalize_logs = fetch_logs_chunked(contract.events.Finalized(), created_block, resolved_to, flt)
    reward_wei = int(created["args"]["reward"])
    t_event = int(_with_rpc_retry(lambda: w3.eth.get_block(created["blockNumber"])["timestamp"]))

    if verify_logs:
        v_ev = verify_logs[0]
        t_verify = int(_with_rpc_retry(lambda: w3.eth.get_block(v_ev["blockNumber"])["timestamp"]))
        v_rcpt = _with_rpc_retry(lambda: w3.eth.get_transaction_receipt(v_ev["transactionHash"]))
        gas_submit = gas_from_receipt(v_rcpt)
        latency_ev_verify = latency_seconds(t_event, t_verify)
    else:
        t_verify = ""
        gas_submit = 0
        latency_ev_verify = ""

    if finalize_logs:
        f_ev = finalize_logs[0]
        t_finalize = int(_with_rpc_retry(lambda: w3.eth.get_block(f_ev["blockNumber"])["timestamp"]))
        f_rcpt = _with_rpc_retry(lambda: w3.eth.get_transaction_receipt(f_ev["transactionHash"]))
        gas_finalize = gas_from_receipt(f_rcpt)
        lockup_window = max(0, t_finalize - t_event)
    else:
        t_finalize = ""
        gas_finalize = 0
        lockup_window = CHALLENGE_WINDOW_SECONDS

    return {
        "request_hash": request_hash.lower(),
        "t_event": t_event,
        "t_verify": t_verify,
        "t_finalize": t_finalize,
        "latency_event_to_verify_s": latency_ev_verify,
        "gas_submit": gas_submit,
        "gas_finalize": gas_finalize,
        "reward_wei": reward_wei,
        "lockup_wei_seconds": capital_lockup(reward_wei, lockup_window),
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.escrow_address:
        raise ValueError("--escrow-address (or AGENT_ESCROW_ADDRESS env) is required")
    w3 = Web3(Web3.HTTPProvider(args.rpc))
    row = collect_optimistic_row(
        w3=w3,
        escrow_address=args.escrow_address,
        request_hash=args.request_hash,
        from_block=args.from_block,
        to_block=args.to_block,
    )
    out = write_csv([row], args.output)
    print(f"Wrote optimistic benchmark row to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
