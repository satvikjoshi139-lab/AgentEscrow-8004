"""FastAPI backend for AgentEscrowV2 code bounties."""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app import db, listener


class CreateBountyRequest(BaseModel):
    prompt_hash: str
    nonce: int
    test_suite_hash: str
    agent: str
    reward_wei: str


class ActionRequest(BaseModel):
    bond_wei: str | None = None


_ws_clients: set[WebSocket] = set()
_stop_event: asyncio.Event | None = None
_listener_task: asyncio.Task | None = None


async def _broadcast(row: dict[str, Any]) -> None:
    dead: list[WebSocket] = []
    for ws in list(_ws_clients):
        try:
            await ws.send_json(row)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _ws_clients.discard(ws)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _stop_event, _listener_task
    db.init_db()
    _stop_event = asyncio.Event()
    if os.environ.get("ESCROW_V2_ADDRESS"):
        _listener_task = asyncio.create_task(listener.run_listener(stop_event=_stop_event))
    try:
        yield
    finally:
        if _stop_event:
            _stop_event.set()
        if _listener_task:
            _listener_task.cancel()
            try:
                await _listener_task
            except asyncio.CancelledError:
                pass


app = FastAPI(title="AgentEscrowV2 API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": "v2"}


@app.get("/bounties-v2")
def get_bounties(status: str | None = None) -> list[dict[str, Any]]:
    return db.list_bounties(status=status)


@app.get("/bounties-v2/{request_hash}")
def get_bounty(request_hash: str) -> dict[str, Any]:
    row = db.get_bounty(request_hash)
    if not row:
        raise HTTPException(status_code=404, detail="Bounty not found")
    return row


@app.post("/bounties-v2")
def build_create_bounty_tx(req: CreateBountyRequest) -> dict[str, Any]:
    escrow_addr = os.environ.get("ESCROW_V2_ADDRESS", "0x0000000000000000000000000000000000000000")
    return {
        "to": escrow_addr,
        "function": "createBounty(bytes32,uint256,bytes32,address,uint256)",
        "args": [req.prompt_hash, req.nonce, req.test_suite_hash, req.agent, req.reward_wei],
        "value_wei": str(int(req.reward_wei) + 5_000_000_000_000_000),
        "chain_id": 84532,
    }


@app.post("/dispute/{request_hash}")
def build_dispute_tx(request_hash: str, req: ActionRequest | None = None) -> dict[str, Any]:
    escrow_addr = os.environ.get("ESCROW_V2_ADDRESS", "0x0000000000000000000000000000000000000000")
    bond = req.bond_wei if req and req.bond_wei else "10000000000000000"
    return {
        "to": escrow_addr,
        "function": "openDispute(bytes32)",
        "args": [request_hash],
        "value_wei": bond,
        "chain_id": 84532,
    }


@app.post("/cancel/{request_hash}")
def build_cancel_tx(request_hash: str) -> dict[str, Any]:
    escrow_addr = os.environ.get("ESCROW_V2_ADDRESS", "0x0000000000000000000000000000000000000000")
    return {
        "to": escrow_addr,
        "function": "cancel(bytes32)",
        "args": [request_hash],
        "value_wei": "0",
        "chain_id": 84532,
    }


@app.websocket("/ws/bounties-v2")
async def ws_bounties(ws: WebSocket) -> None:
    await ws.accept()
    _ws_clients.add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        _ws_clients.discard(ws)
