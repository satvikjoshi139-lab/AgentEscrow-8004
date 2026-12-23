"""Bridge 0.1 Sepolia ETH from Ethereum Sepolia (L1) to Base Sepolia (L2) via L1StandardBridge.depositETH."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from web3 import Web3

ROOT = Path(__file__).resolve().parents[1]
L1_BRIDGE_ADDR = "0xfd0Bf71F60660E2f608ed56e1659C45211f212b1"
BRIDGE_ABI = [
    {
        "inputs": [
            {"internalType": "uint32", "name": "_minGasLimit", "type": "uint32"},
            {"internalType": "bytes", "name": "_extraData", "type": "bytes"},
        ],
        "name": "depositETH",
        "outputs": [],
        "stateMutability": "payable",
        "type": "function",
    }
]


def main() -> None:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("LIVE_DEPLOYER_KEY", "").strip()
    if not key:
        print("ERROR: LIVE_DEPLOYER_KEY not set in .env")
        sys.exit(1)

    l1_rpc = os.environ.get("SEPOLIA_RPC_URL", "https://ethereum-sepolia-rpc.publicnode.com")
    l2_rpc = os.environ.get("BASE_SEPOLIA_RPC_URL", "https://sepolia.base.org")

    w1 = Web3(Web3.HTTPProvider(l1_rpc))
    w2 = Web3(Web3.HTTPProvider(l2_rpc))
    acct = w1.eth.account.from_key(key)

    l1_bal = w1.eth.get_balance(acct.address)
    print(f"L1 Sepolia balance ({acct.address}): {Web3.from_wei(l1_bal, 'ether')} ETH")
    if l1_bal < Web3.to_wei(0.11, "ether"):
        print("ERROR: Need at least 0.11 SepETH on Ethereum Sepolia.")
        sys.exit(1)

    bridge = w1.eth.contract(address=Web3.to_checksum_address(L1_BRIDGE_ADDR), abi=BRIDGE_ABI)
    tx = bridge.functions.depositETH(100_000, b"").build_transaction(
        {
            "chainId": w1.eth.chain_id,
            "from": acct.address,
            "value": Web3.to_wei(0.1, "ether"),
            "nonce": w1.eth.get_transaction_count(acct.address),
            "gasPrice": w1.eth.gas_price,
        }
    )
    tx["gas"] = w1.eth.estimate_gas(tx)
    signed = w1.eth.account.sign_transaction(tx, key)
    txh = w1.eth.send_raw_transaction(signed.raw_transaction)
    print(f"L1 Bridge Tx: 0x{txh.hex()}")
    rcpt = w1.eth.wait_for_transaction_receipt(txh, timeout=180)
    print(f"L1 Bridge Receipt status: {rcpt['status']}")

    print("Waiting for L2 Base Sepolia balance > 0.05 ETH...")
    for _ in range(15):
        l2_bal = w2.eth.get_balance(acct.address)
        print(f"Current L2 balance: {Web3.from_wei(l2_bal, 'ether')} ETH")
        if l2_bal > Web3.to_wei(0.05, "ether"):
            return
        time.sleep(60)

    print("Timed out waiting for L2 bridge deposit.")
    sys.exit(1)


if __name__ == "__main__":
    main()
