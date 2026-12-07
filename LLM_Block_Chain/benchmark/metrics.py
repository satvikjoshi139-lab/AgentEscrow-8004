from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterable

from web3 import Web3


def keccak_hex(data: str | bytes) -> str:
    """Return 0x-prefixed keccak256 hex digest for string or byte input."""
    digest = Web3.keccak(text=data) if isinstance(data, str) else Web3.keccak(data)
    return "0x" + bytes(digest).hex()


def latency_seconds(t0: float, t1: float) -> float:
    """Compute elapsed seconds between timestamps t0 and t1."""
    return round(float(t1) - float(t0), 6)


def gas_from_receipt(receipt: dict[str, Any] | Any) -> int:
    """Extract integer gasUsed from a web3 transaction receipt mapping."""
    if receipt is None:
        return 0
    return int(receipt["gasUsed"])


def capital_lockup(reward_wei: int, window_seconds: int) -> int:
    """Compute capital lockup in wei-seconds (reward_wei * window_seconds)."""
    return int(reward_wei) * int(window_seconds)


def write_csv(rows: Iterable[dict[str, Any]], path: str | Path) -> Path:
    """Write a sequence of dict rows to a CSV file, creating parent directories."""
    row_list = list(rows)
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not row_list:
        out_path.write_text("", encoding="utf-8")
        return out_path

    fieldnames = list(row_list[0].keys())
    with out_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(row_list)
    return out_path
