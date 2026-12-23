from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Any

from eth_account import Account
from web3 import Web3

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("sybil-harness")

DEFAULT_RPC_URL = "https://sepolia.base.org"
DEFAULT_REPUTATION_REGISTRY = "0x8004B663056A597Dffe9eCcC1965A193B7388713"
ALLOWED_CHAIN_IDS = {84532, 31337}  # Base Sepolia (84532) or local Anvil fork (31337)
DEFAULT_FUND_WEI = 100_000_000_000_000  # 0.0001 ETH testnet dust
RATE_LIMIT_SLEEP_S = 0.05  # <= 20 req/s (well below 50 req/s public RPC ceiling)

# TODO-VERIFY: Confirm exact ReputationRegistry ABI on Base Sepolia (0x8004B663056A597Dffe9eCcC1965A193B7388713)
REPUTATION_REGISTRY_ABI: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "giveFeedback",
        "stateMutability": "nonpayable",
        "inputs": [
            {"name": "agentId", "type": "uint256"},
            {"name": "value", "type": "int128"},
            {"name": "valueDecimals", "type": "uint8"},
            {"name": "tag1", "type": "string"},
            {"name": "tag2", "type": "string"},
            {"name": "endpoint", "type": "string"},
            {"name": "feedbackURI", "type": "string"},
            {"name": "feedbackHash", "type": "bytes32"},
        ],
        "outputs": [],
    }
]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate Sybil wallets funded by one EOA (shared-first-funder) and submit ERC-8004 feedback."
    )
    parser.add_argument("--count", type=int, default=5, help="Number of Sybil wallets to generate")
    parser.add_argument("--agent-id", type=int, default=1, help="Target ERC-8004 agent ID")
    parser.add_argument("--rpc", type=str, default=DEFAULT_RPC_URL, help="Base Sepolia RPC URL")
    parser.add_argument(
        "--funder-key",
        type=str,
        default=os.getenv("PRIVATE_KEY", ""),
        help="Single funder EOA private key (testnet only)",
    )
    parser.add_argument(
        "--reputation-registry",
        type=str,
        default=os.getenv("REPUTATION_REGISTRY_ADDRESS", DEFAULT_REPUTATION_REGISTRY),
        help="ERC-8004 ReputationRegistry address",
    )
    parser.add_argument(
        "--fund-wei",
        type=int,
        default=DEFAULT_FUND_WEI,
        help="Wei to transfer from funder EOA to each Sybil wallet",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="sybil-harness/sybil-wallets.json",
        help="Output JSON path for generated Sybil wallet trace",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print planned funding and newFeedback transactions without broadcasting",
    )
    return parser.parse_args(argv)


def run_injection(args: argparse.Namespace) -> list[dict[str, Any]]:
    if args.count <= 0:
        raise ValueError("--count must be positive")

    wallets = [Account.create() for _ in range(args.count)]
    registry_addr = Web3.to_checksum_address(args.reputation_registry)

    if args.dry_run:
        funder_addr = (
            Account.from_key(args.funder_key).address
            if args.funder_key and args.funder_key != "your_testnet_private_key"
            else "0x000000000000000000000000000000000000F00D"
        )
        w3 = Web3()
        registry = w3.eth.contract(address=registry_addr, abi=REPUTATION_REGISTRY_ABI)
        calldata = registry.encode_abi("giveFeedback", args=[args.agent_id, 100, 0, "sybil-test", "", "", "", b"\x00" * 32])

        planned: list[dict[str, Any]] = []
        print(f"[DRY-RUN] Funder EOA (shared-first-funder): {funder_addr}")
        print(f"[DRY-RUN] Target ReputationRegistry: {registry_addr} | agentId={args.agent_id}")
        for idx, acct in enumerate(wallets, start=1):
            print(
                f"  [{idx}/{args.count}] PLAN fund tx: {funder_addr} -> {acct.address} "
                f"value={args.fund_wei} wei"
            )
            print(
                f"  [{idx}/{args.count}] PLAN feedback tx: {acct.address} -> {registry_addr} "
                f"newFeedback({args.agent_id}, 100, 'sybil-test') data={calldata[:18]}..."
            )
            planned.append(
                {
                    "address": acct.address,
                    "first_funder": funder_addr,
                    "review_tx_hash": None,
                    "block": None,
                    "dry_run": True,
                }
            )
        return planned

    if not args.funder_key or args.funder_key == "your_testnet_private_key":
        raise ValueError("--funder-key (or PRIVATE_KEY env) is required when not using --dry-run")

    w3 = Web3(Web3.HTTPProvider(args.rpc))
    chain_id = w3.eth.chain_id
    if chain_id not in ALLOWED_CHAIN_IDS:
        raise RuntimeError(f"Refusing to broadcast on unsupported chain_id={chain_id}; expected {ALLOWED_CHAIN_IDS}")

    funder = Account.from_key(args.funder_key)
    registry = w3.eth.contract(address=registry_addr, abi=REPUTATION_REGISTRY_ABI)
    funder_nonce = w3.eth.get_transaction_count(funder.address)
    records: list[dict[str, Any]] = []

    for idx, acct in enumerate(wallets, start=1):
        gas_price = w3.eth.gas_price
        fund_tx = {
            "to": acct.address,
            "value": args.fund_wei,
            "gas": 21000,
            "gasPrice": gas_price,
            "nonce": funder_nonce,
            "chainId": chain_id,
        }
        funder_nonce += 1
        signed_fund = Account.sign_transaction(fund_tx, args.funder_key)
        fund_hash = w3.eth.send_raw_transaction(signed_fund.raw_transaction)
        fund_hex = "0x" + bytes(fund_hash).hex()
        logger.info("[%d/%d] Sent funding tx %s -> %s", idx, args.count, fund_hex, acct.address)
        fund_receipt = w3.eth.wait_for_transaction_receipt(fund_hash, timeout=120)
        if fund_receipt["status"] != 1:
            raise RuntimeError(f"Funding tx reverted: {fund_hex}")

        time.sleep(RATE_LIMIT_SLEEP_S)

        sybil_nonce = w3.eth.get_transaction_count(acct.address)
        feedback_tx = registry.functions.giveFeedback(args.agent_id, 100, 0, "sybil-test", "", "", "", b"\x00" * 32).build_transaction(
            {
                "from": acct.address,
                "nonce": sybil_nonce,
                "chainId": chain_id,
                "gasPrice": w3.eth.gas_price,
            }
        )
        signed_feedback = Account.sign_transaction(feedback_tx, acct.key)
        fb_hash = w3.eth.send_raw_transaction(signed_feedback.raw_transaction)
        fb_hex = "0x" + bytes(fb_hash).hex()
        logger.info("[%d/%d] Sent newFeedback tx %s from %s", idx, args.count, fb_hex, acct.address)
        fb_receipt = w3.eth.wait_for_transaction_receipt(fb_hash, timeout=120)
        if fb_receipt["status"] != 1:
            raise RuntimeError(f"newFeedback tx reverted: {fb_hex}")

        records.append(
            {
                "address": acct.address,
                "first_funder": funder.address,
                "review_tx_hash": fb_hex,
                "block": int(fb_receipt["blockNumber"]),
            }
        )
        time.sleep(RATE_LIMIT_SLEEP_S)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(records, indent=2), encoding="utf-8")
    logger.info("Wrote %d Sybil wallet records to %s", len(records), out_path)
    return records


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    run_injection(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
