"""SQLite persistence for AgentEscrowV2 bounties and block cursor."""

from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = str(Path(__file__).resolve().parents[1] / "platform.db")


def _get_db_path(db_path: str | None = None) -> str:
    return db_path or os.environ.get("DB_PATH", DEFAULT_DB_PATH)


def _connect(db_path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(_get_db_path(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | None = None) -> None:
    """Create bounties_v2 and block_cursor tables idempotently."""
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bounties_v2 (
                request_hash TEXT PRIMARY KEY,
                requester TEXT NOT NULL,
                agent TEXT NOT NULL,
                reward_wei TEXT NOT NULL,
                bond_a_wei TEXT NOT NULL,
                test_suite_hash TEXT NOT NULL,
                patch_hash TEXT,
                verdict_hash TEXT,
                score INTEGER,
                status TEXT NOT NULL,
                deadline_v INTEGER NOT NULL,
                deadline_c INTEGER NOT NULL,
                created_block INTEGER NOT NULL,
                updated_block INTEGER NOT NULL,
                tx_hashes TEXT,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS block_cursor (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                last_block INTEGER NOT NULL
            )
            """
        )
        conn.execute("INSERT OR IGNORE INTO block_cursor (id, last_block) VALUES (1, 0)")
        conn.commit()


def upsert_bounty(row: dict[str, Any], db_path: str | None = None) -> None:
    """Insert or update a bounty_v2 row."""
    init_db(db_path)
    tx_hashes = row.get("tx_hashes", [])
    if isinstance(tx_hashes, list):
        tx_hashes_json = json.dumps(tx_hashes)
    else:
        tx_hashes_json = str(tx_hashes)

    now = int(time.time())
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO bounties_v2 (
                request_hash, requester, agent, reward_wei, bond_a_wei,
                test_suite_hash, patch_hash, verdict_hash, score, status,
                deadline_v, deadline_c, created_block, updated_block, tx_hashes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(request_hash) DO UPDATE SET
                bond_a_wei = COALESCE(excluded.bond_a_wei, bounties_v2.bond_a_wei),
                patch_hash = COALESCE(excluded.patch_hash, bounties_v2.patch_hash),
                verdict_hash = COALESCE(excluded.verdict_hash, bounties_v2.verdict_hash),
                score = COALESCE(excluded.score, bounties_v2.score),
                status = excluded.status,
                deadline_c = CASE WHEN excluded.deadline_c > 0 THEN excluded.deadline_c ELSE bounties_v2.deadline_c END,
                updated_block = excluded.updated_block,
                tx_hashes = excluded.tx_hashes
            """,
            (
                row["request_hash"],
                row["requester"],
                row["agent"],
                str(row["reward_wei"]),
                str(row.get("bond_a_wei", "0")),
                row["test_suite_hash"],
                row.get("patch_hash"),
                row.get("verdict_hash"),
                row.get("score"),
                row["status"],
                int(row.get("deadline_v", 0)),
                int(row.get("deadline_c", 0)),
                int(row.get("created_block", 0)),
                int(row.get("updated_block", 0)),
                tx_hashes_json,
                int(row.get("created_at", now)),
            ),
        )
        conn.commit()


def get_bounty(request_hash: str, db_path: str | None = None) -> dict[str, Any] | None:
    """Fetch a single bounty_v2 row by request_hash."""
    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute("SELECT * FROM bounties_v2 WHERE request_hash = ?", (request_hash,))
        r = cur.fetchone()
        if r is None:
            return None
        d = dict(r)
        d["tx_hashes"] = json.loads(d["tx_hashes"]) if d.get("tx_hashes") else []
        return d


def list_bounties(status: str | None = None, db_path: str | None = None) -> list[dict[str, Any]]:
    """List bounty_v2 rows, optionally filtered by status."""
    init_db(db_path)
    with _connect(db_path) as conn:
        if status:
            cur = conn.execute(
                "SELECT * FROM bounties_v2 WHERE status = ? ORDER BY created_at DESC",
                (status,),
            )
        else:
            cur = conn.execute("SELECT * FROM bounties_v2 ORDER BY created_at DESC")
        rows = []
        for r in cur.fetchall():
            d = dict(r)
            d["tx_hashes"] = json.loads(d["tx_hashes"]) if d.get("tx_hashes") else []
            rows.append(d)
        return rows


def get_last_processed_block(db_path: str | None = None) -> int:
    """Return the last processed block number from block_cursor."""
    init_db(db_path)
    with _connect(db_path) as conn:
        cur = conn.execute("SELECT last_block FROM block_cursor WHERE id = 1")
        row = cur.fetchone()
        return int(row["last_block"]) if row else 0


def set_last_processed_block(block: int, db_path: str | None = None) -> None:
    """Persist the last processed block number in block_cursor."""
    init_db(db_path)
    with _connect(db_path) as conn:
        conn.execute("UPDATE block_cursor SET last_block = ? WHERE id = 1", (int(block),))
        conn.commit()
