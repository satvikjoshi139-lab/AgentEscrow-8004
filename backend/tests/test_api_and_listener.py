from __future__ import annotations

import asyncio
import json
import socket
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.app import db as db_module
from backend.app import listener as listener_module
from backend.app.main import app


def _socketpair_available() -> bool:
    """Detect whether local loopback socketpair works (blocked in restricted Windows sandboxes)."""
    orig_timeout = socket.getdefaulttimeout()
    try:
        socket.setdefaulttimeout(0.25)
        s1, s2 = socket.socketpair()
        s1.close()
        s2.close()
        return True
    except OSError:
        return False
    finally:
        socket.setdefaulttimeout(orig_timeout)


def _run_coro_no_loop(coro):
    """Drive a coroutine to completion without creating an OS event loop/socketpair."""
    try:
        while True:
            coro.send(None)
    except StopIteration as exc:
        return exc.value


def _asgi_request(method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    """Invoke the FastAPI ASGI app directly without starting an anyio blocking portal."""
    raw_body = json.dumps(body).encode("utf-8") if body is not None else b""
    headers = [(b"host", b"testserver")]
    if body is not None:
        headers.append((b"content-type", b"application/json"))
        headers.append((b"content-length", str(len(raw_body)).encode("ascii")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    sent_body = False

    async def receive():
        nonlocal sent_body
        if not sent_body:
            sent_body = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    messages: list[dict[str, Any]] = []

    async def send(msg):
        messages.append(msg)

    _run_coro_no_loop(app(scope, receive, send))

    status_code = next(m["status"] for m in messages if m["type"] == "http.response.start")
    resp_bytes = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return status_code, json.loads(resp_bytes.decode("utf-8"))


def test_health_and_bounties_endpoints(tmp_path, monkeypatch):
    db_file = tmp_path / "test_api.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ENABLE_LISTENER", "false")
    db_module._engine_cache.clear()
    db_module._sessionmaker_cache.clear()
    db_module.init_db(db_url)

    def _assert_endpoints(get_fn, post_fn):
        status, data = get_fn("/health")
        assert status == 200
        assert data == {"status": "ok", "chain_id": 84532}

        status, data = get_fn("/bounties")
        assert status == 200
        assert data == []

        status, body = post_fn(
            "/bounties",
            {
                "prompt": "Compute 2+2",
                "agent": "0x1111111111111111111111111111111111111111",
                "reward_wei": 1000000000000000,
                "requester": "0x2222222222222222222222222222222222222222",
            },
        )
        assert status == 200
        req_hash = body["request_hash"]
        assert req_hash.startswith("0x") and len(req_hash) == 66
        assert body["unsigned_tx"]["chainId"] == 84532
        assert body["unsigned_tx"]["value"] == "1000000000000000"
        assert body["unsigned_tx"]["data"].startswith("0x")

        status, data = get_fn(f"/bounties/{req_hash}")
        assert status == 200
        assert data["status"] == "PENDING"

        status, _ = get_fn("/bounties/0x" + "00" * 32)
        assert status == 404

    if _socketpair_available():
        with TestClient(app) as client:
            _assert_endpoints(
                lambda p: (r := client.get(p), (r.status_code, r.json()))[1],
                lambda p, payload: (r := client.post(p, json=payload), (r.status_code, r.json()))[1],
            )
    else:
        _assert_endpoints(
            lambda p: _asgi_request("GET", p),
            lambda p, payload: _asgi_request("POST", p, payload),
        )


def test_process_bounty_event_idempotent_and_cursor(tmp_path, monkeypatch):
    db_file = tmp_path / "test_listener.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    db_module._engine_cache.clear()
    db_module._sessionmaker_cache.clear()
    db_module.init_db(db_url)

    calls = {"agent": 0, "submit": 0}

    def fake_invoke(state):
        calls["agent"] += 1
        return {
            "request_hash": state["request_hash"],
            "output": "4",
            "output_hash": "0x" + "ab" * 32,
            "score": 100,
            "tag": "deterministic-match",
            "error": None,
        }

    async def fake_submit(**kwargs):
        calls["submit"] += 1
        return "0x" + "cd" * 32

    monkeypatch.setattr(listener_module.langgraph_agent, "invoke", fake_invoke)
    monkeypatch.setattr(listener_module, "submit_verification_onchain", fake_submit)

    events: list[dict] = []

    async def on_update(msg):
        events.append(msg)

    if _socketpair_available():
        run_async = asyncio.run
    else:
        async def _direct_to_thread(fn, *args, **kwargs):
            return fn(*args, **kwargs)

        monkeypatch.setattr(listener_module.asyncio, "to_thread", _direct_to_thread)
        run_async = _run_coro_no_loop

    req_hash = "0x" + "99" * 32
    result1 = run_async(
        listener_module.process_bounty_event(
            request_hash=req_hash,
            requester="0x2222222222222222222222222222222222222222",
            agent_address="0x1111111111111111111111111111111111111111",
            reward_wei=50000000000000000,
            deadline=1700086400,
            prompt="2+2?",
            w3=object(),
            escrow_address="0x3333333333333333333333333333333333333333",
            private_key="0x" + "01" * 32,
            database_url=db_url,
            on_update=on_update,
        )
    )

    assert result1 is not None
    assert result1["status"] == "VERIFIED"
    assert result1["score"] == 100
    assert result1["output_hash"] == "0x" + "ab" * 32
    assert result1["tx_hash"] == "0x" + "cd" * 32
    assert calls == {"agent": 1, "submit": 1}
    assert len(events) == 1

    # Second call for same request_hash must be skipped (idempotent)
    result2 = run_async(
        listener_module.process_bounty_event(
            request_hash=req_hash,
            requester="0x2222222222222222222222222222222222222222",
            agent_address="0x1111111111111111111111111111111111111111",
            reward_wei=50000000000000000,
            deadline=1700086400,
            database_url=db_url,
        )
    )
    assert result2 is None
    assert calls == {"agent": 1, "submit": 1}

    listener_module.set_cursor_block(123456, db_url)
    assert listener_module.get_cursor_block(db_url) == 123456
