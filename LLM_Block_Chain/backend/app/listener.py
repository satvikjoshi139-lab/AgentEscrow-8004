from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from eth_account import Account
from web3 import AsyncHTTPProvider, AsyncWeb3, Web3

from backend.app.agent import agent as langgraph_agent
from backend.app.db import Bounty, CursorState, get_session, init_db

logger = logging.getLogger(__name__)

CHAIN_ID = 84532
DEFAULT_RPC_URL = "https://sepolia.base.org"
POLL_INTERVAL_SECONDS = 2.0
MIN_RPC_INTERVAL_SECONDS = 0.02  # respects <= 50 req/s ceiling
RPC_BACKOFF_BASE_SECONDS = 1.0
RPC_BACKOFF_MAX_SECONDS = 32.0
CURSOR_KEY = "bounty_created"

FALLBACK_AGENT_ESCROW_ABI: list[dict[str, Any]] = [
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
        "type": "function",
        "name": "createBounty",
        "stateMutability": "payable",
        "inputs": [
            {"name": "requestHash", "type": "bytes32"},
            {"name": "agent", "type": "address"},
        ],
        "outputs": [],
    },
    {
        "type": "function",
        "name": "submitVerification",
        "stateMutability": "nonpayable",
        "inputs": [
            {"name": "requestHash", "type": "bytes32"},
            {"name": "score", "type": "uint8"},
            {"name": "responseURI", "type": "string"},
            {"name": "responseHash", "type": "bytes32"},
            {"name": "tag", "type": "string"},
        ],
        "outputs": [],
    },
]


def load_escrow_abi() -> list[dict[str, Any]]:
    """Load compiled AgentEscrow ABI if present; otherwise return minimal fallback ABI."""
    artifact = Path(__file__).resolve().parents[2] / "contracts" / "out" / "AgentEscrow.sol" / "AgentEscrow.json"
    if artifact.exists():
        try:
            data = json.loads(artifact.read_text(encoding="utf-8"))
            if isinstance(data.get("abi"), list):
                return data["abi"]
        except Exception as exc:
            logger.warning("Failed to load compiled AgentEscrow ABI, using fallback: %s", exc)
    return FALLBACK_AGENT_ESCROW_ABI


def _normalize_hex32(value: Any) -> str:
    if isinstance(value, (bytes, bytearray)):
        return "0x" + bytes(value).hex().rjust(64, "0")
    raw = str(value)
    if not raw.startswith("0x"):
        raw = "0x" + raw
    return raw.lower()


def _to_bytes32(hex_str: str) -> bytes:
    cleaned = hex_str[2:] if hex_str.startswith("0x") else hex_str
    return bytes.fromhex(cleaned.rjust(64, "0"))


class RpcRateLimiter:
    """Simple async rate limiter enforcing ~50 req/s ceiling against public Base Sepolia RPC."""

    def __init__(self, min_interval: float = MIN_RPC_INTERVAL_SECONDS) -> None:
        self._min_interval = min_interval
        self._last_ts = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            delta = now - self._last_ts
            if delta < self._min_interval:
                await asyncio.sleep(self._min_interval - delta)
            self._last_ts = time.monotonic()


def build_create_bounty_tx_payload(
    request_hash: str,
    agent_address: str,
    reward_wei: int,
    escrow_address: str | None = None,
) -> dict[str, Any]:
    """Build an unsigned transaction payload for AgentEscrow.createBounty(requestHash, agent)."""
    contract_addr = escrow_address or os.getenv("AGENT_ESCROW_ADDRESS") or "0x0000000000000000000000000000000000000000"
    w3 = Web3()
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(contract_addr),
        abi=load_escrow_abi(),
    )
    req_bytes = _to_bytes32(request_hash)
    agent_cs = Web3.to_checksum_address(agent_address)
    call_data = contract.encode_abi("createBounty", args=[req_bytes, agent_cs])
    return {
        "to": Web3.to_checksum_address(contract_addr),
        "data": call_data,
        "value": str(int(reward_wei)),
        "chainId": CHAIN_ID,
    }


async def submit_verification_onchain(
    w3: AsyncWeb3,
    escrow_address: str,
    private_key: str,
    request_hash: str,
    score: int,
    response_uri: str,
    response_hash: str,
    tag: str,
    limiter: RpcRateLimiter | None = None,
) -> str:
    """Sign and send AgentEscrow.submitVerification(...) using the agent's testnet key."""
    account = Account.from_key(private_key)
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(escrow_address),
        abi=load_escrow_abi(),
    )

    if limiter:
        await limiter.wait()
    nonce = await w3.eth.get_transaction_count(account.address)

    if limiter:
        await limiter.wait()
    gas_price = await w3.eth.gas_price

    req_b32 = _to_bytes32(request_hash)
    resp_b32 = _to_bytes32(response_hash) if response_hash else b"\x00" * 32

    tx = await contract.functions.submitVerification(
        req_b32,
        int(score),
        response_uri,
        resp_b32,
        tag,
    ).build_transaction(
        {
            "from": account.address,
            "nonce": nonce,
            "chainId": CHAIN_ID,
            "gasPrice": gas_price,
        }
    )

    signed = Account.sign_transaction(tx, private_key)
    if limiter:
        await limiter.wait()
    tx_hash = await w3.eth.send_raw_transaction(signed.raw_transaction)
    return _normalize_hex32(tx_hash)


async def process_bounty_event(
    request_hash: str,
    requester: str,
    agent_address: str,
    reward_wei: int,
    deadline: int,
    prompt: str | None = None,
    w3: AsyncWeb3 | None = None,
    escrow_address: str | None = None,
    private_key: str | None = None,
    database_url: str | None = None,
    on_update: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    limiter: RpcRateLimiter | None = None,
) -> dict[str, Any] | None:
    """Idempotently persist a BountyCreated event, run LangGraph agent, and submit verification."""
    req_hash = _normalize_hex32(request_hash)
    resolved_prompt = prompt

    with get_session(database_url) as session:
        existing = session.get(Bounty, req_hash)
        if existing is not None:
            if existing.status != "PENDING":
                logger.info("Skipping already processed bounty %s (status=%s)", req_hash, existing.status)
                return None
            if not resolved_prompt:
                resolved_prompt = existing.prompt
        else:
            existing = Bounty(
                request_hash=req_hash,
                requester=requester,
                agent=agent_address,
                reward_wei=str(int(reward_wei)),
                deadline=int(deadline),
                status="PENDING",
                prompt=resolved_prompt,
            )
            session.add(existing)

    effective_prompt = resolved_prompt or f"Verify deterministic request {req_hash}"
    agent_result = await asyncio.to_thread(
        langgraph_agent.invoke,
        {"request_hash": req_hash, "prompt": effective_prompt},
    )

    score = int(agent_result.get("score", 0))
    output_hash = str(agent_result.get("output_hash") or "")
    tag = str(agent_result.get("tag") or "deterministic-mismatch")
    error = agent_result.get("error")

    tx_hash: str | None = None
    new_status = "FAILED" if error else "VERIFIED"

    resolved_escrow = escrow_address or os.getenv("AGENT_ESCROW_ADDRESS")
    resolved_pk = private_key or os.getenv("PRIVATE_KEY")

    if (
        not error
        and w3 is not None
        and resolved_escrow
        and resolved_pk
        and resolved_pk != "your_testnet_private_key"
    ):
        tx_hash = await submit_verification_onchain(
            w3=w3,
            escrow_address=resolved_escrow,
            private_key=resolved_pk,
            request_hash=req_hash,
            score=score,
            response_uri=f"groq://sha256-keccak/{output_hash}",
            response_hash=output_hash,
            tag=tag,
            limiter=limiter,
        )

    with get_session(database_url) as session:
        bounty = session.get(Bounty, req_hash)
        if bounty is not None:
            bounty.status = new_status
            bounty.output_hash = output_hash or None
            bounty.score = score
            bounty.tx_hash = tx_hash
            bounty_dict = bounty.to_dict()
        else:
            bounty_dict = {}

    if on_update and bounty_dict:
        await on_update({"type": "bounty_updated", "bounty": bounty_dict})

    return bounty_dict


def get_cursor_block(database_url: str | None = None) -> int:
    with get_session(database_url) as session:
        cursor = session.get(CursorState, CURSOR_KEY)
        return cursor.last_block if cursor else 0


def set_cursor_block(block_number: int, database_url: str | None = None) -> None:
    with get_session(database_url) as session:
        cursor = session.get(CursorState, CURSOR_KEY)
        if cursor is None:
            cursor = CursorState(id=CURSOR_KEY, last_block=int(block_number))
            session.add(cursor)
        else:
            cursor.last_block = int(block_number)
            cursor.updated_at = datetime.now(timezone.utc)


class ChainListener:
    """Async Base Sepolia BountyCreated event listener with DB cursor and exponential backoff."""

    def __init__(
        self,
        rpc_url: str | None = None,
        escrow_address: str | None = None,
        database_url: str | None = None,
        poll_interval: float = POLL_INTERVAL_SECONDS,
        on_update: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    ) -> None:
        self.rpc_url = rpc_url or os.getenv("BASE_SEPOLIA_RPC_URL", DEFAULT_RPC_URL)
        self.escrow_address = escrow_address or os.getenv("AGENT_ESCROW_ADDRESS", "")
        self.database_url = database_url
        self.poll_interval = poll_interval
        self.on_update = on_update
        self.stop_event = asyncio.Event()
        self.limiter = RpcRateLimiter()

    def request_shutdown(self) -> None:
        self.stop_event.set()

    async def poll_once(self, w3: AsyncWeb3) -> int:
        if not self.escrow_address:
            return 0

        contract = w3.eth.contract(
            address=Web3.to_checksum_address(self.escrow_address),
            abi=load_escrow_abi(),
        )
        await self.limiter.wait()
        latest_block = await w3.eth.block_number
        last_block = get_cursor_block(self.database_url)

        if last_block == 0:
            from_block = max(0, latest_block - 10)
        else:
            from_block = last_block + 1

        if from_block > latest_block:
            return 0

        await self.limiter.wait()
        events = await contract.events.BountyCreated().get_logs(
            from_block=from_block,
            to_block=latest_block,
        )

        processed = 0
        for ev in events:
            args = ev["args"]
            await process_bounty_event(
                request_hash=_normalize_hex32(args["requestHash"]),
                requester=args["requester"],
                agent_address=args["agent"],
                reward_wei=int(args["reward"]),
                deadline=int(args["challengeDeadline"]),
                w3=w3,
                escrow_address=self.escrow_address,
                database_url=self.database_url,
                on_update=self.on_update,
                limiter=self.limiter,
            )
            processed += 1

        set_cursor_block(latest_block, self.database_url)
        return processed

    async def run(self) -> None:
        init_db(self.database_url)
        if not self.escrow_address:
            logger.info("AGENT_ESCROW_ADDRESS not set; chain listener idling until configured")
            await self.stop_event.wait()
            return

        w3 = AsyncWeb3(AsyncHTTPProvider(self.rpc_url))
        backoff = RPC_BACKOFF_BASE_SECONDS

        while not self.stop_event.is_set():
            try:
                await self.poll_once(w3)
                backoff = RPC_BACKOFF_BASE_SECONDS
                try:
                    await asyncio.wait_for(self.stop_event.wait(), timeout=self.poll_interval)
                except asyncio.TimeoutError:
                    pass
            except asyncio.CancelledError:
                logger.info("Chain listener cancelled; shutting down cleanly")
                raise
            except Exception as exc:
                logger.warning("Listener RPC error (%s); backing off for %.1fs", exc, backoff)
                try:
                    await asyncio.wait_for(self.stop_event.wait(), timeout=backoff)
                except asyncio.TimeoutError:
                    pass
                backoff = min(backoff * 2, RPC_BACKOFF_MAX_SECONDS)


def install_signal_handlers(listener: ChainListener) -> None:
    """Register SIGTERM/SIGINT graceful shutdown handlers when running in main thread."""
    try:
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, listener.request_shutdown)
            except (NotImplementedError, RuntimeError):
                signal.signal(sig, lambda *_: listener.request_shutdown())
    except RuntimeError:
        pass
