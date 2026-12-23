"""Minimal live Base Sepolia deployment & 2-bounty verification (Honest + Fraud)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from eth_abi import encode
from eth_account import Account
from eth_account.messages import encode_defunct
from eth_hash.auto import keccak
from web3 import Web3

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "contracts" / "out"
VERIFIER_ARTIFACT = OUT_DIR / "CodeBountyVerifier.sol" / "CodeBountyVerifier.json"
ESCROW_ARTIFACT = OUT_DIR / "AgentEscrowV2.sol" / "AgentEscrowV2.json"
REPORT_PATH = ROOT / "report" / "figures" / "live_deployment.txt"


def _send(w3: Web3, tx: dict, key: str):
    signed = w3.eth.account.sign_transaction(tx, key)
    txh = w3.eth.send_raw_transaction(signed.raw_transaction)
    rcpt = w3.eth.wait_for_transaction_receipt(txh, timeout=180)
    return "0x" + txh.hex(), rcpt


def main() -> None:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("LIVE_DEPLOYER_KEY", "").strip()
    rpc = os.environ.get("BASE_SEPOLIA_RPC_URL", "https://sepolia.base.org").strip()

    if not key:
        print("FAUCET NEEDED (LIVE_DEPLOYER_KEY not set in .env)")
        sys.exit(1)

    w3 = Web3(Web3.HTTPProvider(rpc))
    if not w3.is_connected():
        print(f"RPC unreachable: {rpc}")
        sys.exit(1)

    deployer = w3.eth.account.from_key(key)
    bal = w3.eth.get_balance(deployer.address)
    if bal < Web3.to_wei(0.005, "ether"):
        print("FAUCET NEEDED")
        sys.exit(1)

    verifier_acct = Account.create()
    agent_acct = Account.create()

    verifier_json = json.loads(VERIFIER_ARTIFACT.read_text(encoding="utf-8"))
    escrow_json = json.loads(ESCROW_ARTIFACT.read_text(encoding="utf-8"))

    lines: list[str] = [
        f"Chain ID: {w3.eth.chain_id}",
        f"Deployer: {deployer.address}",
        f"Verifier: {verifier_acct.address}",
        f"Agent: {agent_acct.address}",
        "",
    ]

    def deploy(artifact, *args):
        c = w3.eth.contract(abi=artifact["abi"], bytecode=artifact["bytecode"]["object"])
        tx = c.constructor(*args).build_transaction(
            {
                "from": deployer.address,
                "nonce": w3.eth.get_transaction_count(deployer.address),
                "gas": 3_500_000,
                "gasPrice": w3.eth.gas_price,
            }
        )
        txh, rcpt = _send(w3, tx, key)
        return w3.eth.contract(address=rcpt["contractAddress"], abi=artifact["abi"]), txh

    verifier_c, tx_v_dep = deploy(verifier_json)
    escrow_c, tx_e_dep = deploy(escrow_json, verifier_c.address)
    lines.append(f"CodeBountyVerifier: {verifier_c.address} (https://sepolia.basescan.org/tx/{tx_v_dep})")
    lines.append(f"AgentEscrowV2: {escrow_c.address} (https://sepolia.basescan.org/tx/{tx_e_dep})")

    # Fund verifier & agent for bonds
    for label, acct, amt in [("FundVerifier", verifier_acct, 0.015), ("FundAgent", agent_acct, 0.025)]:
        txh, _ = _send(
            w3,
            {
                "from": deployer.address,
                "to": acct.address,
                "value": Web3.to_wei(amt, "ether"),
                "nonce": w3.eth.get_transaction_count(deployer.address),
                "gas": 21_000,
                "gasPrice": w3.eth.gas_price,
            },
            key,
        )
        lines.append(f"{label}: https://sepolia.basescan.org/tx/{txh}")

    # Register verifier
    txh_reg, _ = _send(
        w3,
        escrow_c.functions.registerVerifier().build_transaction(
            {
                "from": verifier_acct.address,
                "value": Web3.to_wei(0.01, "ether"),
                "nonce": w3.eth.get_transaction_count(verifier_acct.address),
                "gas": 150_000,
                "gasPrice": w3.eth.gas_price,
            }
        ),
        verifier_acct.key.hex(),
    )
    lines.append(f"RegisterVerifier: https://sepolia.basescan.org/tx/{txh_reg}")

    def sign_verdict(req_h: bytes, out_h: bytes, score: int, nonce: int) -> bytes:
        digest = keccak(encode(["bytes32", "bytes32", "uint8", "uint256"], [req_h, out_h, score, nonce]))
        return bytes(Account.sign_message(encode_defunct(primitive=digest), private_key=verifier_acct.key.hex()).signature)

    # Bounty A (Honest) & Bounty B (Fraud)
    for label, nonce, score in [("BountyA_Honest", 1, 100), ("BountyB_Fraud", 2, 0)]:
        p_h = keccak(f"{label}-prompt".encode())
        s_h = keccak(f"{label}-suite".encode())
        patch_h = keccak(f"{label}-patch".encode())
        reward = Web3.to_wei(0.001, "ether")

        txh_c, rcpt_c = _send(
            w3,
            escrow_c.functions.createBounty(p_h, nonce, s_h, agent_acct.address, reward).build_transaction(
                {
                    "from": deployer.address,
                    "value": reward + Web3.to_wei(0.005, "ether"),
                    "nonce": w3.eth.get_transaction_count(deployer.address),
                    "gas": 300_000,
                    "gasPrice": w3.eth.gas_price,
                }
            ),
            key,
        )
        req_h = escrow_c.events.BountyCreated().process_receipt(rcpt_c)[0]["args"]["requestHash"]
        lines.append(f"{label}_Create: https://sepolia.basescan.org/tx/{txh_c}")

        txh_cl, _ = _send(
            w3,
            escrow_c.functions.claim(req_h).build_transaction(
                {
                    "from": agent_acct.address,
                    "value": Web3.to_wei(0.01, "ether"),
                    "nonce": w3.eth.get_transaction_count(agent_acct.address),
                    "gas": 150_000,
                    "gasPrice": w3.eth.gas_price,
                }
            ),
            agent_acct.key.hex(),
        )
        lines.append(f"{label}_Claim: https://sepolia.basescan.org/tx/{txh_cl}")

        txh_d, _ = _send(
            w3,
            escrow_c.functions.deliver(req_h, patch_h).build_transaction(
                {
                    "from": agent_acct.address,
                    "nonce": w3.eth.get_transaction_count(agent_acct.address),
                    "gas": 150_000,
                    "gasPrice": w3.eth.gas_price,
                }
            ),
            agent_acct.key.hex(),
        )
        lines.append(f"{label}_Deliver: https://sepolia.basescan.org/tx/{txh_d}")

        sig = sign_verdict(req_h, patch_h, score, nonce)
        txh_v, _ = _send(
            w3,
            escrow_c.functions.submitVerdict(req_h, patch_h, score, nonce, sig).build_transaction(
                {
                    "from": verifier_acct.address,
                    "nonce": w3.eth.get_transaction_count(verifier_acct.address),
                    "gas": 250_000,
                    "gasPrice": w3.eth.gas_price,
                }
            ),
            verifier_acct.key.hex(),
        )
        lines.append(f"{label}_Verdict(score={score}): https://sepolia.basescan.org/tx/{txh_v}")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(REPORT_PATH.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
