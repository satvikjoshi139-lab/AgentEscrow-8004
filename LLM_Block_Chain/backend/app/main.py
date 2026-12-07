from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select
from web3 import Web3

from backend.app.db import Bounty, get_session, init_db
from backend.app.listener import (
    CHAIN_ID,
    ChainListener,
    build_create_bounty_tx_payload,
    install_signal_handlers,
)

logger = logging.getLogger(__name__)


class BountyCreateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4000)
    agent: str = Field(..., pattern=r"^0x[a-fA-F0-9]{40}$")
    reward_wei: int = Field(..., gt=0)
    requester: str | None = Field(default=None, pattern=r"^0x[a-fA-F0-9]{40}$")
    request_hash: str | None = Field(default=None, pattern=r"^0x[a-fA-F0-9]{64}$")


class ConnectionManager:
    """Manages active /ws/bounties WebSocket subscribers."""

    def __init__(self) -> None:
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for ws in list(self.active_connections):
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws)


ws_manager = ConnectionManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    listener_task: asyncio.Task[None] | None = None
    listener: ChainListener | None = None

    if os.getenv("ENABLE_LISTENER", "true").lower() != "false":
        listener = ChainListener(on_update=ws_manager.broadcast)
        install_signal_handlers(listener)
        listener_task = asyncio.create_task(listener.run())

    try:
        yield
    finally:
        if listener is not None:
            listener.request_shutdown()
        if listener_task is not None:
            listener_task.cancel()
            try:
                await listener_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="ERC-8004 Optimistic Verification Platform API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "chain_id": CHAIN_ID}


@app.get("/bounties")
async def list_bounties() -> list[dict[str, Any]]:
    with get_session() as session:
        rows = session.execute(select(Bounty).order_by(Bounty.created_at.desc())).scalars().all()
        return [row.to_dict() for row in rows]


@app.get("/bounties/{request_hash}")
async def get_bounty(request_hash: str) -> dict[str, Any]:
    normalized = request_hash.lower()
    with get_session() as session:
        bounty = session.get(Bounty, normalized)
        if bounty is None:
            raise HTTPException(status_code=404, detail="Bounty not found")
        return bounty.to_dict()


@app.post("/bounties")
async def create_bounty_tx(payload: BountyCreateRequest) -> dict[str, Any]:
    """Validate input, optionally record pending prompt intent, and return an unsigned tx payload."""
    req_hash = (
        payload.request_hash.lower()
        if payload.request_hash
        else "0x" + bytes(Web3.keccak(text=payload.prompt)).hex()
    )
    unsigned_tx = build_create_bounty_tx_payload(
        request_hash=req_hash,
        agent_address=payload.agent,
        reward_wei=payload.reward_wei,
    )

    if payload.requester:
        with get_session() as session:
            if session.get(Bounty, req_hash) is None:
                bounty = Bounty(
                    request_hash=req_hash,
                    requester=payload.requester,
                    agent=payload.agent,
                    reward_wei=str(payload.reward_wei),
                    deadline=0,
                    status="PENDING",
                    prompt=payload.prompt,
                )
                session.add(bounty)

    return {
        "request_hash": req_hash,
        "unsigned_tx": unsigned_tx,
    }


@app.websocket("/ws/bounties")
async def bounties_websocket(websocket: WebSocket) -> None:
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
