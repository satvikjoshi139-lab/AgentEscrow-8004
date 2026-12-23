"""End-to-end integration tests for AgentEscrowV2 against an Anvil fork of Base Sepolia."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

import pytest
from eth_hash.auto import keccak
from web3 import AsyncHTTPProvider, AsyncWeb3, Web3

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import agent, db, listener

OUT_DIR = Path(__file__).resolve().parents[2] / "contracts" / "out"
VERIFIER_ARTIFACT = OUT_DIR / "CodeBountyVerifier.sol" / "CodeBountyVerifier.json"
ESCROW_ARTIFACT = OUT_DIR / "AgentEscrowV2.sol" / "AgentEscrowV2.json"

# Anvil default accounts (0: deployer/requester, 1: agent, 2: verifier1, 3: challenger)
ANVIL_KEYS = [
    "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80",
    "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d",
    "0x5de4111afa1a4b94908f83103eb1f1706367c2e68ca870fc3fb9a804cdab365a",
    "0x7c852118294e51e653712a81e05800f419141751be58f605c371e15141b007a6",
]


@pytest.fixture(scope="session")
def anvil_env(tmp_path_factory: pytest.TempPathFactory):
    rpc_url = os.environ.get("ANVIL_RPC", "http://127.0.0.1:8545")
    w3 = Web3(Web3.HTTPProvider(rpc_url))
    assert w3.is_connected(), f"Anvil not reachable at {rpc_url}"

    db_file = str(tmp_path_factory.mktemp("db") / "test_platform.db")
    os.environ["DB_PATH"] = db_file
    db.init_db(db_file)

    req_acct = w3.eth.account.from_key(ANVIL_KEYS[0])
    ag_acct = w3.eth.account.from_key(ANVIL_KEYS[1])
    ver_acct = w3.eth.account.from_key(ANVIL_KEYS[2])
    chal_acct = w3.eth.account.from_key(ANVIL_KEYS[3])

    assert ver_acct.address != req_acct.address

    verifier_json = json.loads(VERIFIER_ARTIFACT.read_text(encoding="utf-8"))
    escrow_json = json.loads(ESCROW_ARTIFACT.read_text(encoding="utf-8"))

    def deploy(artifact_json, *args):
        c = w3.eth.contract(abi=artifact_json["abi"], bytecode=artifact_json["bytecode"]["object"])
        tx = c.constructor(*args).build_transaction(
            {"from": req_acct.address, "nonce": w3.eth.get_transaction_count(req_acct.address), "gas": 4_000_000}
        )
        signed = w3.eth.account.sign_transaction(tx, ANVIL_KEYS[0])
        txh = w3.eth.send_raw_transaction(signed.raw_transaction)
        rcpt = w3.eth.wait_for_transaction_receipt(txh)
        return w3.eth.contract(address=rcpt["contractAddress"], abi=artifact_json["abi"])

    verifier_c = deploy(verifier_json)
    escrow_c = deploy(
        escrow_json,
        verifier_c.address,
        Web3.to_wei(0.01, "ether"),
        Web3.to_wei(0.01, "ether"),
        Web3.to_wei(0.005, "ether"),
        Web3.to_wei(0.01, "ether"),
    )

    # Register verifier
    tx = escrow_c.functions.registerVerifier().build_transaction(
        {
            "from": ver_acct.address,
            "value": Web3.to_wei(0.02, "ether"),
            "nonce": w3.eth.get_transaction_count(ver_acct.address),
            "gas": 200_000,
        }
    )
    signed = w3.eth.account.sign_transaction(tx, ANVIL_KEYS[2])
    w3.eth.wait_for_transaction_receipt(w3.eth.send_raw_transaction(signed.raw_transaction))

    return {
        "rpc_url": rpc_url,
        "w3": w3,
        "db_file": db_file,
        "verifier": verifier_c,
        "escrow": escrow_c,
        "req": req_acct,
        "ag": ag_acct,
        "ver": ver_acct,
        "chal": chal_acct,
    }


def _send_tx(w3: Web3, fn, acct, key: str, value: int = 0):
    tx = fn.build_transaction(
        {
            "from": acct.address,
            "value": value,
            "nonce": w3.eth.get_transaction_count(acct.address),
            "gas": 500_000,
        }
    )
    signed = w3.eth.account.sign_transaction(tx, key)
    txh = w3.eth.send_raw_transaction(signed.raw_transaction)
    return w3.eth.wait_for_transaction_receipt(txh)


def _sync_events(env, from_block: int, to_block: int) -> None:
    async def _run():
        aw3 = AsyncWeb3(AsyncHTTPProvider(env["rpc_url"]))
        ac = aw3.eth.contract(address=env["escrow"].address, abi=env["escrow"].abi)
        await listener.process_block_range(aw3, ac, from_block, to_block, db_path=env["db_file"])

    asyncio.run(_run())


def test_happy_path_settles(anvil_env) -> None:
    w3 = anvil_env["w3"]
    escrow = anvil_env["escrow"]
    verifier = anvil_env["verifier"]

    prompt_hash = keccak(b"happy-prompt")
    suite_hash = keccak(b"happy-suite")
    patch_hash = keccak(b"happy-patch")
    transcript_hash = keccak(b"happy-transcript")
    reward = Web3.to_wei(0.05, "ether")
    nonce = 101

    start_block = w3.eth.block_number
    rcpt = _send_tx(
        w3,
        escrow.functions.createBounty(prompt_hash, nonce, suite_hash, anvil_env["ag"].address, reward),
        anvil_env["req"],
        ANVIL_KEYS[0],
        value=reward + Web3.to_wei(0.005, "ether"),
    )
    req_hash = "0x" + escrow.events.BountyCreated().process_receipt(rcpt)[0]["args"]["requestHash"].hex()

    _send_tx(w3, escrow.functions.claim(bytes.fromhex(req_hash[2:])), anvil_env["ag"], ANVIL_KEYS[1], value=Web3.to_wei(0.01, "ether"))
    _send_tx(w3, escrow.functions.deliver(bytes.fromhex(req_hash[2:]), patch_hash), anvil_env["ag"], ANVIL_KEYS[1])
    _send_tx(w3, verifier.functions.recordResult(bytes.fromhex(req_hash[2:]), suite_hash, patch_hash, transcript_hash, True), anvil_env["req"], ANVIL_KEYS[0])

    sig = agent.sign_verdict(req_hash, "0x" + patch_hash.hex(), 100, 1, ANVIL_KEYS[2], ANVIL_KEYS[0])
    _send_tx(w3, escrow.functions.submitVerdict(bytes.fromhex(req_hash[2:]), patch_hash, 100, 1, sig), anvil_env["ver"], ANVIL_KEYS[2])

    w3.provider.make_request("evm_increaseTime", [3605])
    w3.provider.make_request("evm_mine", [])

    ag_before = w3.eth.get_balance(anvil_env["ag"].address)
    _send_tx(w3, escrow.functions.finalize(bytes.fromhex(req_hash[2:])), anvil_env["req"], ANVIL_KEYS[0])
    ag_after = w3.eth.get_balance(anvil_env["ag"].address)
    assert ag_after - ag_before == reward + Web3.to_wei(0.01, "ether")

    _sync_events(anvil_env, start_block, w3.eth.block_number)
    row = db.get_bounty(req_hash, db_path=anvil_env["db_file"])
    assert row is not None
    assert row["status"] == "finalized"


def test_fraud_is_not_paid(anvil_env) -> None:
    w3 = anvil_env["w3"]
    escrow = anvil_env["escrow"]

    prompt_hash = keccak(b"fraud-prompt")
    suite_hash = keccak(b"fraud-suite")
    patch_hash = keccak(b"fraud-patch")
    reward = Web3.to_wei(0.05, "ether")

    start_block = w3.eth.block_number
    rcpt = _send_tx(
        w3,
        escrow.functions.createBounty(prompt_hash, 102, suite_hash, anvil_env["ag"].address, reward),
        anvil_env["req"],
        ANVIL_KEYS[0],
        value=reward + Web3.to_wei(0.005, "ether"),
    )
    req_hash = "0x" + escrow.events.BountyCreated().process_receipt(rcpt)[0]["args"]["requestHash"].hex()

    _send_tx(w3, escrow.functions.claim(bytes.fromhex(req_hash[2:])), anvil_env["ag"], ANVIL_KEYS[1], value=Web3.to_wei(0.01, "ether"))
    _send_tx(w3, escrow.functions.deliver(bytes.fromhex(req_hash[2:]), patch_hash), anvil_env["ag"], ANVIL_KEYS[1])

    sig = agent.sign_verdict(req_hash, "0x" + patch_hash.hex(), 0, 2, ANVIL_KEYS[2], ANVIL_KEYS[0])
    _send_tx(w3, escrow.functions.submitVerdict(bytes.fromhex(req_hash[2:]), patch_hash, 0, 2, sig), anvil_env["ver"], ANVIL_KEYS[2])

    w3.provider.make_request("evm_increaseTime", [3605])
    w3.provider.make_request("evm_mine", [])

    rcpt_fin = _send_tx(w3, escrow.functions.finalize(bytes.fromhex(req_hash[2:])), anvil_env["req"], ANVIL_KEYS[0])
    assert rcpt_fin["status"] == 0

    _sync_events(anvil_env, start_block, w3.eth.block_number)
    row = db.get_bounty(req_hash, db_path=anvil_env["db_file"])
    assert row is not None
    assert row["status"] == "verified"
    assert row["score"] == 0


def test_dispute_slashes_agent(anvil_env) -> None:
    w3 = anvil_env["w3"]
    escrow = anvil_env["escrow"]
    verifier = anvil_env["verifier"]

    prompt_hash = keccak(b"dispute-prompt")
    suite_hash = keccak(b"dispute-suite")
    patch_hash = keccak(b"dispute-patch")
    transcript_hash = keccak(b"dispute-fail")
    reward = Web3.to_wei(0.05, "ether")

    start_block = w3.eth.block_number
    rcpt = _send_tx(
        w3,
        escrow.functions.createBounty(prompt_hash, 103, suite_hash, anvil_env["ag"].address, reward),
        anvil_env["req"],
        ANVIL_KEYS[0],
        value=reward + Web3.to_wei(0.005, "ether"),
    )
    req_hash = "0x" + escrow.events.BountyCreated().process_receipt(rcpt)[0]["args"]["requestHash"].hex()

    _send_tx(w3, escrow.functions.claim(bytes.fromhex(req_hash[2:])), anvil_env["ag"], ANVIL_KEYS[1], value=Web3.to_wei(0.01, "ether"))
    _send_tx(w3, escrow.functions.deliver(bytes.fromhex(req_hash[2:]), patch_hash), anvil_env["ag"], ANVIL_KEYS[1])
    _send_tx(w3, verifier.functions.recordResult(bytes.fromhex(req_hash[2:]), suite_hash, patch_hash, transcript_hash, False), anvil_env["req"], ANVIL_KEYS[0])

    sig = agent.sign_verdict(req_hash, "0x" + patch_hash.hex(), 100, 3, ANVIL_KEYS[2], ANVIL_KEYS[0])
    _send_tx(w3, escrow.functions.submitVerdict(bytes.fromhex(req_hash[2:]), patch_hash, 100, 3, sig), anvil_env["ver"], ANVIL_KEYS[2])

    chal_before = w3.eth.get_balance(anvil_env["chal"].address)
    _send_tx(w3, escrow.functions.openDispute(bytes.fromhex(req_hash[2:])), anvil_env["chal"], ANVIL_KEYS[3], value=Web3.to_wei(0.01, "ether"))
    chal_after = w3.eth.get_balance(anvil_env["chal"].address)
    assert chal_after > chal_before  # receives bondC + 50% of bondA

    _sync_events(anvil_env, start_block, w3.eth.block_number)
    row = db.get_bounty(req_hash, db_path=anvil_env["db_file"])
    assert row is not None
    assert row["status"] == "slashed"


def test_cancel_refunds(anvil_env) -> None:
    w3 = anvil_env["w3"]
    escrow = anvil_env["escrow"]

    prompt_hash = keccak(b"cancel-prompt")
    suite_hash = keccak(b"cancel-suite")
    reward = Web3.to_wei(0.05, "ether")

    start_block = w3.eth.block_number
    rcpt = _send_tx(
        w3,
        escrow.functions.createBounty(prompt_hash, 104, suite_hash, anvil_env["ag"].address, reward),
        anvil_env["req"],
        ANVIL_KEYS[0],
        value=reward + Web3.to_wei(0.005, "ether"),
    )
    req_hash = "0x" + escrow.events.BountyCreated().process_receipt(rcpt)[0]["args"]["requestHash"].hex()

    _send_tx(w3, escrow.functions.claim(bytes.fromhex(req_hash[2:])), anvil_env["ag"], ANVIL_KEYS[1], value=Web3.to_wei(0.01, "ether"))

    w3.provider.make_request("evm_increaseTime", [5500])  # > T_V (3600) + GRACE (1800)
    w3.provider.make_request("evm_mine", [])

    ag_before = w3.eth.get_balance(anvil_env["ag"].address)
    _send_tx(w3, escrow.functions.cancel(bytes.fromhex(req_hash[2:])), anvil_env["chal"], ANVIL_KEYS[3])
    ag_after = w3.eth.get_balance(anvil_env["ag"].address)
    assert ag_after - ag_before == Web3.to_wei(0.01, "ether")

    _sync_events(anvil_env, start_block, w3.eth.block_number)
    row = db.get_bounty(req_hash, db_path=anvil_env["db_file"])
    assert row is not None
    assert row["status"] == "cancelled"
