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
    if rcpt["status"] != 1:
        raise RuntimeError(f"Transaction 0x{txh.hex()} reverted on-chain")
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
    if bal < Web3.to_wei(0.008, "ether"):
        print(f"FAUCET NEEDED: balance is {Web3.from_wei(bal, 'ether'):.6f} ETH, need >= 0.008 ETH")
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
        f"Initial Balance (ETH): {Web3.from_wei(bal, 'ether'):.6f}",
        "",
    ]

    min_bond = Web3.to_wei(0.0005, "ether")
    reward_wei = Web3.to_wei(0.0001, "ether")

    def gas_price() -> int:
        return max(w3.eth.gas_price, 1_000_000)

    def send_fn(fn_call, sender: str, signer_key: str, value: int = 0, fallback_gas: int = 300_000):
        nonce = w3.eth.get_transaction_count(sender, "pending")
        try:
            est = fn_call.estimate_gas({"from": sender, "value": value})
            gas_limit = int(est * 1.25)
        except Exception:
            gas_limit = fallback_gas
        tx = fn_call.build_transaction(
            {
                "from": sender,
                "value": value,
                "nonce": nonce,
                "gas": gas_limit,
                "gasPrice": gas_price(),
            }
        )
        return _send(w3, tx, signer_key)

    def deploy(artifact, *args):
        c = w3.eth.contract(abi=artifact["abi"], bytecode=artifact["bytecode"]["object"])
        ctor = c.constructor(*args)
        try:
            est = ctor.estimate_gas({"from": deployer.address})
            gas_limit = int(est * 1.2)
        except Exception:
            gas_limit = 3_500_000
        tx = ctor.build_transaction(
            {
                "from": deployer.address,
                "nonce": w3.eth.get_transaction_count(deployer.address, "pending"),
                "gas": gas_limit,
                "gasPrice": gas_price(),
            }
        )
        txh, rcpt = _send(w3, tx, key)
        return w3.eth.contract(address=rcpt["contractAddress"], abi=artifact["abi"]), txh

    verifier_c, tx_v_dep = deploy(verifier_json)
    escrow_c, tx_e_dep = deploy(escrow_json, verifier_c.address, min_bond, min_bond, min_bond, min_bond)
    lines.append(f"CodeBountyVerifier: {verifier_c.address} (https://sepolia.basescan.org/tx/{tx_v_dep})")
    lines.append(f"AgentEscrowV2: {escrow_c.address} (https://sepolia.basescan.org/tx/{tx_e_dep})")

    # Fund verifier & agent for 0.0005 ETH bonds + L2 gas
    for label, acct, amt in [("FundVerifier", verifier_acct, 0.0012), ("FundAgent", agent_acct, 0.0020)]:
        txh, _ = _send(
            w3,
            {
                "from": deployer.address,
                "to": acct.address,
                "value": Web3.to_wei(amt, "ether"),
                "nonce": w3.eth.get_transaction_count(deployer.address, "pending"),
                "gas": 21_000,
                "gasPrice": gas_price(),
            },
            key,
        )
        lines.append(f"{label}: https://sepolia.basescan.org/tx/{txh}")

    # Register verifier
    txh_reg, _ = send_fn(
        escrow_c.functions.registerVerifier(),
        verifier_acct.address,
        verifier_acct.key.hex(),
        value=min_bond,
        fallback_gas=150_000,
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

        txh_c, rcpt_c = send_fn(
            escrow_c.functions.createBounty(p_h, nonce, s_h, agent_acct.address, reward_wei),
            deployer.address,
            key,
            value=reward_wei + min_bond,
            fallback_gas=300_000,
        )
        req_h = escrow_c.events.BountyCreated().process_receipt(rcpt_c)[0]["args"]["requestHash"]
        lines.append(f"{label}_RequestHash: 0x{req_h.hex()}")
        lines.append(f"{label}_Create: https://sepolia.basescan.org/tx/{txh_c}")

        txh_cl, _ = send_fn(
            escrow_c.functions.claim(req_h),
            agent_acct.address,
            agent_acct.key.hex(),
            value=min_bond,
            fallback_gas=150_000,
        )
        lines.append(f"{label}_Claim: https://sepolia.basescan.org/tx/{txh_cl}")

        txh_d, _ = send_fn(
            escrow_c.functions.deliver(req_h, patch_h),
            agent_acct.address,
            agent_acct.key.hex(),
            fallback_gas=150_000,
        )
        lines.append(f"{label}_Deliver: https://sepolia.basescan.org/tx/{txh_d}")

        sig = sign_verdict(req_h, patch_h, score, nonce)
        txh_v, _ = send_fn(
            escrow_c.functions.submitVerdict(req_h, patch_h, score, nonce, sig),
            verifier_acct.address,
            verifier_acct.key.hex(),
            fallback_gas=250_000,
        )
        lines.append(f"{label}_Verdict(score={score}): https://sepolia.basescan.org/tx/{txh_v}")

        # Record authorized test runner result in CodeBountyVerifier and test dispute on Fraud bounty
        passed_flag = score >= 80
        txh_rec, _ = send_fn(
            verifier_c.functions.recordResult(
                req_h, s_h, patch_h, keccak(f"{label}-transcript".encode()), passed_flag
            ),
            deployer.address,
            key,
            fallback_gas=160_000,
        )
        lines.append(f"{label}_RecordResult(passed={passed_flag}): https://sepolia.basescan.org/tx/{txh_rec}")

        if not passed_flag:
            txh_disp, _ = send_fn(
                escrow_c.functions.openDispute(req_h),
                deployer.address,
                key,
                value=min_bond,
                fallback_gas=200_000,
            )
            lines.append(f"{label}_OpenDisputeSlash: https://sepolia.basescan.org/tx/{txh_disp}")

    bal_after = w3.eth.get_balance(deployer.address)
    lines.append("")
    lines.append(f"Final Deployer Balance (ETH): {Web3.from_wei(bal_after, 'ether'):.6f}")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(REPORT_PATH.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
