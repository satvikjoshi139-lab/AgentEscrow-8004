"""AsyncWeb3 V2 event listener for AgentEscrowV2."""

from __future__ import annotations

import asyncio
import json
import os
import signal
from pathlib import Path
from typing import Any, Callable

from web3 import AsyncHTTPProvider, AsyncWeb3

from app import agent, db

DEFAULT_POLL_INTERVAL = 2.0
ABI_PATH = Path(__file__).resolve().parents[2] / "contracts" / "out" / "AgentEscrowV2.sol" / "AgentEscrowV2.json"

EVENT_STATUS_MAP = {
    "BountyCreated": "pending",
    "BountyClaimed": "claimed",
    "PatchDelivered": "delivered",
    "VerdictSubmitted": "verified",
    "DisputeOpened": "disputed",
    "BountyFinalized": "finalized",
    "BountyCancelled": "cancelled",
}


def load_v2_abi() -> list[dict[str, Any]]:
    if ABI_PATH.exists():
        data = json.loads(ABI_PATH.read_text(encoding="utf-8"))
        return data.get("abi", [])
    return []


async def process_block_range(
    w3: AsyncWeb3,
    contract: Any,
    from_block: int,
    to_block: int,
    on_update: Callable[[dict[str, Any]], Any] | None = None,
    db_path: str | None = None,
) -> int:
    """Process AgentEscrowV2 events in [from_block, to_block] and persist cursor."""
    if to_block < from_block:
        return from_block - 1

    for event_name, new_status in EVENT_STATUS_MAP.items():
        event_obj = getattr(contract.events, event_name, None)
        if event_obj is None:
            continue
        logs = await event_obj.get_logs(from_block=from_block, to_block=to_block)
        for log in logs:
            args = log["args"]
            req_hash = "0x" + args["requestHash"].hex() if isinstance(args["requestHash"], bytes) else str(args["requestHash"])
            tx_hash = "0x" + log["transactionHash"].hex() if isinstance(log["transactionHash"], bytes) else str(log["transactionHash"])
            existing = db.get_bounty(req_hash, db_path=db_path)

            # Idempotent: skip BountyCreated if already in DB with status != pending
            if event_name == "BountyCreated" and existing and existing["status"] != "pending":
                continue

            tx_list = list(existing["tx_hashes"]) if existing else []
            if tx_hash not in tx_list:
                tx_list.append(tx_hash)

            row: dict[str, Any] = {
                "request_hash": req_hash,
                "requester": args.get("requester", existing["requester"] if existing else ""),
                "agent": args.get("agent", existing["agent"] if existing else ""),
                "reward_wei": str(args.get("reward", existing["reward_wei"] if existing else "0")),
                "bond_a_wei": str(args.get("bondA", existing["bond_a_wei"] if existing else "0")),
                "test_suite_hash": (
                    "0x" + args["testSuiteHash"].hex()
                    if isinstance(args.get("testSuiteHash"), bytes)
                    else (existing["test_suite_hash"] if existing else "0x" + "00" * 32)
                ),
                "patch_hash": (
                    "0x" + args["patchHash"].hex()
                    if isinstance(args.get("patchHash"), bytes)
                    else (existing.get("patch_hash") if existing else None)
                ),
                "verdict_hash": (
                    "0x" + args["outputHash"].hex()
                    if isinstance(args.get("outputHash"), bytes)
                    else (existing.get("verdict_hash") if existing else None)
                ),
                "score": args.get("score", existing.get("score") if existing else None),
                "status": "slashed" if (event_name == "DisputeOpened" and args.get("upheld")) else new_status,
                "deadline_v": existing["deadline_v"] if existing else 0,
                "deadline_c": existing["deadline_c"] if existing else 0,
                "created_block": existing["created_block"] if existing else log["blockNumber"],
                "updated_block": log["blockNumber"],
                "tx_hashes": tx_list,
            }
            db.upsert_bounty(row, db_path=db_path)
            if on_update:
                on_update(row)

            if event_name == "BountyCreated" and os.environ.get("AUTO_HANDLE_BOUNTY") == "1":
                agent.handle_bounty(req_hash)

    db.set_last_processed_block(to_block, db_path=db_path)
    return to_block


async def run_listener(
    stop_event: asyncio.Event | None = None,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    on_update: Callable[[dict[str, Any]], Any] | None = None,
) -> None:
    """Poll AgentEscrowV2 events until stop_event is set."""
    rpc_url = os.environ.get("RPC_URL", "http://127.0.0.1:8545")
    escrow_addr = os.environ.get("ESCROW_V2_ADDRESS", "")
    if not escrow_addr:
        return

    abi = load_v2_abi()
    if not abi:
        return

    w3 = AsyncWeb3(AsyncHTTPProvider(rpc_url))
    contract = w3.eth.contract(address=w3.to_checksum_address(escrow_addr), abi=abi)

    if stop_event is None:
        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop_event.set)
            except NotImplementedError:
                pass

    while not stop_event.is_set():
        try:
            latest = await w3.eth.block_number
            last = db.get_last_processed_block()
            if latest > last:
                await process_block_range(w3, contract, last + 1, latest, on_update=on_update)
        except Exception:
            pass
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_interval)
        except asyncio.TimeoutError:
            continue
