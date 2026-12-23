from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from eth_account import Account
from web3 import Web3

DEFAULT_RPC_URL = "https://sepolia.base.org"

# v1 AgentEscrow (MockValidationRegistry) — holds the original 10 pending bounties
DEFAULT_ESCROW_ADDRESS = "0x362A4db0D8a73843CCF1bfc4151cc8F71E119a51"
DEFAULT_PENDING_PATH = Path(r"D:\LLM_Block_Chain_EXPORT\experiments\FINALIZE_PENDING.json")
DEFAULT_OUTPUT_CSV = Path("benchmark/results/finalize_live_results.csv")
MIN_FINALIZE_UTC_ISO = "2026-12-07T04:19:10+00:00"
MIN_FINALIZE_UNIX = int(datetime.fromisoformat(MIN_FINALIZE_UTC_ISO).timestamp())

# v2 AgentEscrow (real ValidationRegistry 0x8004C269D0A5647E51E121FeB226200ECE932d55) — smoke-test bounty
V2_ESCROW_ADDRESS = "0x71777bdB1F16BF8173Ae6A32ec9915ffF830D080"
V2_SMOKE_REQUEST_HASH = "0x28e70566eaf7bab388026cc74b01d75da6c990aa02e549a50b70660c50b54fd4"
V2_MIN_FINALIZE_UTC_ISO = "2026-12-07T05:38:11+00:00"
V2_MIN_FINALIZE_IST_ISO = "2026-12-07T11:08:11+05:30"
V2_MIN_FINALIZE_UNIX = int(datetime.fromisoformat(V2_MIN_FINALIZE_UTC_ISO).timestamp())

AGENT_ESCROW_FINALIZE_ABI: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "finalize",
        "stateMutability": "nonpayable",
        "inputs": [{"name": "requestHash", "type": "bytes32"}],
        "outputs": [],
    },
    {
        "type": "function",
        "name": "getBounty",
        "stateMutability": "view",
        "inputs": [{"name": "requestHash", "type": "bytes32"}],
        "outputs": [
            {
                "name": "",
                "type": "tuple",
                "components": [
                    {"name": "requester", "type": "address"},
                    {"name": "agent", "type": "address"},
                    {"name": "reward", "type": "uint256"},
                    {"name": "requestHash", "type": "bytes32"},
                    {"name": "challengeDeadline", "type": "uint256"},
                    {"name": "settled", "type": "bool"},
                    {"name": "verified", "type": "bool"},
                ],
            }
        ],
    },
]


def _to_bytes32(hex_str: str) -> bytes:
    cleaned = hex_str[2:] if hex_str.startswith("0x") else hex_str
    return bytes.fromhex(cleaned.rjust(64, "0"))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Finalize pending Base Sepolia AgentEscrow bounties after CHALLENGE_WINDOW expires. "
            f"v1 ({DEFAULT_ESCROW_ADDRESS}) earliest UTC: {MIN_FINALIZE_UTC_ISO}; "
            f"v2 ({V2_ESCROW_ADDRESS}) earliest UTC: {V2_MIN_FINALIZE_UTC_ISO} ({V2_MIN_FINALIZE_IST_ISO})."
        )
    )
    parser.add_argument(
        "--pending-file",
        type=Path,
        default=DEFAULT_PENDING_PATH,
        help="Path to FINALIZE_PENDING.json listing v1 request hashes and deadlines",
    )
    parser.add_argument(
        "--rpc",
        default=os.getenv("BASE_SEPOLIA_RPC_URL", DEFAULT_RPC_URL),
        help="Base Sepolia RPC URL",
    )
    parser.add_argument(
        "--escrow-address",
        default=DEFAULT_ESCROW_ADDRESS,
        help=f"Target AgentEscrow address (default v1: {DEFAULT_ESCROW_ADDRESS}; v2: {V2_ESCROW_ADDRESS})",
    )
    parser.add_argument(
        "--v2",
        action="store_true",
        help=f"Target the v2 smoke-test bounty on {V2_ESCROW_ADDRESS} (earliest {V2_MIN_FINALIZE_UTC_ISO})",
    )
    parser.add_argument(
        "--request-hash",
        action="append",
        default=None,
        help="Explicit 0x-prefixed requestHash to finalize (repeatable); overrides --pending-file",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_CSV,
        help="Output CSV path for finalize receipts",
    )
    parser.add_argument(
        "--sleep-seconds",
        type=float,
        default=2.0,
        help="Pause between finalize transactions",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect on-chain deadlines and print eligibility without broadcasting transactions",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    now_utc = datetime.now(timezone.utc)
    now_ts = int(now_utc.timestamp())

    use_v2 = args.v2 or (Web3.to_checksum_address(args.escrow_address) == Web3.to_checksum_address(V2_ESCROW_ADDRESS))
    if use_v2:
        escrow_addr = Web3.to_checksum_address(V2_ESCROW_ADDRESS if args.escrow_address == DEFAULT_ESCROW_ADDRESS else args.escrow_address)
        min_ts = V2_MIN_FINALIZE_UNIX
        min_iso = V2_MIN_FINALIZE_UTC_ISO
        if args.request_hash:
            entries = [{"request_hash": h} for h in args.request_hash]
        else:
            entries = [{"request_hash": V2_SMOKE_REQUEST_HASH}]
    else:
        min_ts = MIN_FINALIZE_UNIX
        min_iso = MIN_FINALIZE_UTC_ISO
        if args.request_hash:
            escrow_addr = Web3.to_checksum_address(args.escrow_address)
            entries = [{"request_hash": h} for h in args.request_hash]
        else:
            pending_data = json.loads(args.pending_file.read_text(encoding="utf-8"))
            entries = pending_data.get("pending", [])
            resolved_pending_addr = pending_data.get("escrow_address") if args.escrow_address == DEFAULT_ESCROW_ADDRESS else args.escrow_address
            escrow_addr = Web3.to_checksum_address(resolved_pending_addr or args.escrow_address)

    if not args.dry_run and now_ts < min_ts:
        raise RuntimeError(
            f"Refusing to run before {min_iso} (current UTC: {now_utc.isoformat()}). "
            "CHALLENGE_WINDOW (86400s) is active; no bypass allowed."
        )

    w3 = Web3(Web3.HTTPProvider(args.rpc))
    chain_id = int(w3.eth.chain_id)
    if chain_id != 84532:
        raise RuntimeError(f"Expected Base Sepolia chain_id=84532, got {chain_id}")

    escrow = w3.eth.contract(address=escrow_addr, abi=AGENT_ESCROW_FINALIZE_ABI)
    latest_block_ts = int(w3.eth.get_block("latest")["timestamp"])

    if args.dry_run:
        print(f"escrow={escrow_addr} earliest_finalize_utc={min_iso} latest_block_ts={latest_block_ts}")
        for item in entries:
            rh = item["request_hash"]
            b = escrow.functions.getBounty(_to_bytes32(rh)).call()
            deadline = int(b[4])
            settled = bool(b[5])
            verified = bool(b[6])
            eligible = (not settled) and verified and (latest_block_ts > deadline)
            print(f"{rh} deadline={deadline} settled={settled} verified={verified} eligible={eligible}")
        return 0

    private_key = os.getenv("PRIVATE_KEY", "")
    if not private_key or private_key == "your_testnet_private_key":
        raise RuntimeError("PRIVATE_KEY environment variable is required to broadcast finalize transactions")

    sender = Account.from_key(private_key)
    nonce = w3.eth.get_transaction_count(sender.address)
    rows: list[dict[str, Any]] = []

    for item in entries:
        rh = item["request_hash"]
        req_b32 = _to_bytes32(rh)
        b = escrow.functions.getBounty(req_b32).call()
        deadline = int(b[4])
        settled = bool(b[5])
        verified = bool(b[6])

        latest_ts = int(w3.eth.get_block("latest")["timestamp"])
        if settled:
            rows.append({"request_hash": rh, "status": "ALREADY_SETTLED", "finalize_tx": "", "block": "", "gas_used": ""})
            continue
        if not verified or latest_ts <= deadline:
            rows.append({"request_hash": rh, "status": f"SKIPPED_NOT_ELIGIBLE(latest_ts={latest_ts},deadline={deadline})", "finalize_tx": "", "block": "", "gas_used": ""})
            continue

        tx = escrow.functions.finalize(req_b32).build_transaction({
            "from": sender.address,
            "nonce": nonce,
            "chainId": chain_id,
            "gasPrice": w3.eth.gas_price,
        })
        nonce += 1
        signed = Account.sign_transaction(tx, private_key)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        rcpt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
        rows.append({
            "request_hash": rh,
            "status": "FINALIZED" if rcpt["status"] == 1 else "REVERTED",
            "finalize_tx": "0x" + bytes(tx_hash).hex(),
            "block": int(rcpt["blockNumber"]),
            "gas_used": int(rcpt["gasUsed"]),
        })
        time.sleep(args.sleep_seconds)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["request_hash", "status", "finalize_tx", "block", "gas_used"])
        w.writeheader()
        w.writerows(rows)

    print(f"Processed {len(rows)} bounties -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
