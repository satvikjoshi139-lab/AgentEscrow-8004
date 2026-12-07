from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from web3 import Web3

DEFAULT_RPC_URL = "https://sepolia.base.org"
MAX_LOG_BLOCK_CHUNK = 450
RPC_RETRY_DELAYS = (1.0, 2.0, 4.0)

# Base Sepolia OP-Stack L2 bridge / system addresses excluded from shared-funder Sybil clustering.
EXCLUDED_CANONICAL_FUNDERS = {
    "0x4200000000000000000000000000000000000007",
    "0x4200000000000000000000000000000000000010",
}

ESCROW_VERIFICATION_ABI: list[dict[str, Any]] = [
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
        "type": "event",
        "name": "VerificationSubmitted",
        "anonymous": False,
        "inputs": [
            {"name": "requestHash", "type": "bytes32", "indexed": True},
            {"name": "verifier", "type": "address", "indexed": True},
            {"name": "score", "type": "uint8", "indexed": False},
            {"name": "responseURI", "type": "string", "indexed": False},
            {"name": "responseHash", "type": "bytes32", "indexed": False},
            {"name": "tag", "type": "string", "indexed": False},
        ],
    },
    {
        "type": "event",
        "name": "Finalized",
        "anonymous": False,
        "inputs": [
            {"name": "requestHash", "type": "bytes32", "indexed": True},
            {"name": "agent", "type": "address", "indexed": True},
            {"name": "reward", "type": "uint256", "indexed": False},
        ],
    },
]


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _is_payload_too_large(exc: Exception) -> bool:
    resp = getattr(exc, "response", None)
    if getattr(resp, "status_code", None) == 413:
        return True
    msg = str(exc).lower()
    return "413" in msg or "payload too large" in msg or "block range" in msg


def _with_rpc_retry(fn):
    last_exc: Exception | None = None
    for idx in range(1 + len(RPC_RETRY_DELAYS)):
        try:
            return fn()
        except Exception as exc:
            if _is_payload_too_large(exc):
                raise
            last_exc = exc
            if idx < len(RPC_RETRY_DELAYS):
                time.sleep(RPC_RETRY_DELAYS[idx])
                continue
            break
    assert last_exc is not None
    raise last_exc


def _fetch_logs_chunked(event_obj: Any, from_block: int, to_block: int, chunk_size: int = MAX_LOG_BLOCK_CHUNK) -> list[Any]:
    logs: list[Any] = []
    start = from_block
    cur_chunk = max(1, chunk_size)
    while start <= to_block:
        end = min(start + cur_chunk - 1, to_block)
        try:
            chunk = _with_rpc_retry(lambda s=start, e=end: event_obj.get_logs(from_block=s, to_block=e))
            logs.extend(chunk)
            start = end + 1
        except Exception as exc:
            if _is_payload_too_large(exc) and cur_chunk > 1:
                cur_chunk = min(max(1, cur_chunk // 2), 200)
                continue
            raise
    return logs


def load_reviews_csv(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with Path(path).open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            item: dict[str, Any] = {
                "reviewer": row["reviewer"].strip(),
                "score": float(row["score"]),
                "tx_hash": (row.get("tx_hash") or "").strip(),
                "block": int(row["block"]) if row.get("block") else None,
                "first_funder": (row.get("first_funder") or "").strip(),
            }
            if "verified" in row and row["verified"] != "":
                item["csv_verified_crosscheck"] = parse_bool(row["verified"])
            rows.append(item)
    return rows


def collect_escrow_verified_evidence(
    w3: Web3,
    escrow_address: str,
    from_block: int,
    to_block: int,
    require_finalized: bool = False,
) -> dict[str, Any]:
    """Query AgentEscrow VerificationSubmitted and Finalized events on-chain."""
    contract = w3.eth.contract(
        address=Web3.to_checksum_address(escrow_address),
        abi=ESCROW_VERIFICATION_ABI,
    )
    created_logs = _fetch_logs_chunked(contract.events.BountyCreated(), from_block, to_block)
    verify_logs = _fetch_logs_chunked(contract.events.VerificationSubmitted(), from_block, to_block)
    finalized_logs = _fetch_logs_chunked(contract.events.Finalized(), from_block, to_block)

    created_by_req: dict[bytes, dict[str, str]] = {}
    for ev in created_logs:
        rh = bytes(ev["args"]["requestHash"])
        created_by_req[rh] = {
            "requester": str(ev["args"]["requester"]).lower(),
            "agent": str(ev["args"]["agent"]).lower(),
        }

    verified_req_hashes = {bytes(ev["args"]["requestHash"]) for ev in verify_logs}
    finalized_req_hashes = {bytes(ev["args"]["requestHash"]) for ev in finalized_logs}

    eligible_reqs = finalized_req_hashes if require_finalized else (verified_req_hashes | finalized_req_hashes)

    verified_addresses: set[str] = set()
    verified_tx_hashes: set[str] = set()

    for ev in verify_logs:
        rh = bytes(ev["args"]["requestHash"])
        if rh in eligible_reqs and int(ev["args"]["score"]) > 0:
            verified_addresses.add(str(ev["args"]["verifier"]).lower())
            verified_tx_hashes.add(("0x" + bytes(ev["transactionHash"]).hex()).lower())
            if rh in created_by_req:
                verified_addresses.add(created_by_req[rh]["requester"])
                verified_addresses.add(created_by_req[rh]["agent"])

    for ev in finalized_logs:
        rh = bytes(ev["args"]["requestHash"])
        verified_addresses.add(str(ev["args"]["agent"]).lower())
        verified_tx_hashes.add(("0x" + bytes(ev["transactionHash"]).hex()).lower())
        if rh in created_by_req:
            verified_addresses.add(created_by_req[rh]["requester"])

    return {
        "verified_addresses": verified_addresses,
        "verified_tx_hashes": verified_tx_hashes,
        "verification_submitted_count": len(verify_logs),
        "finalized_count": len(finalized_logs),
    }


def detect_shared_first_funders(
    rows: list[dict[str, Any]],
    w3: Web3 | None = None,
    funder_from_block: int | None = None,
    funder_to_block: int | None = None,
    sybil_trace_path: str | Path | None = None,
    shared_threshold: int = 2,
) -> dict[str, Any]:
    """Identify shared first funders via on-chain block scan, tx inspection, or optional sybil trace."""
    reviewer_addrs = {r["reviewer"].lower() for r in rows}
    first_funder_map: dict[str, str] = {}

    for r in rows:
        addr = r["reviewer"].lower()
        if r.get("first_funder"):
            first_funder_map[addr] = r["first_funder"].lower()

    if sybil_trace_path:
        trace_file = Path(sybil_trace_path)
        if trace_file.exists():
            trace = json.loads(trace_file.read_text(encoding="utf-8"))
            entries = trace if isinstance(trace, list) else trace.get("sybil_receipts", [])
            for item in entries:
                addr = str(item.get("address", "")).lower()
                ff = str(item.get("first_funder", "")).lower()
                if addr in reviewer_addrs and ff:
                    first_funder_map.setdefault(addr, ff)

    if w3 is not None and funder_from_block is not None and funder_to_block is not None:
        # Scan native ETH funding transfers in [funder_from_block, funder_to_block]
        for blk_num in range(funder_from_block, funder_to_block + 1):
            blk = _with_rpc_retry(lambda n=blk_num: w3.eth.get_block(n, full_transactions=True))
            for tx in blk["transactions"]:
                to_addr = (tx.get("to") or "").lower()
                if to_addr in reviewer_addrs and int(tx.get("value", 0)) > 0:
                    first_funder_map.setdefault(to_addr, str(tx["from"]).lower())

    funder_to_reviewers: dict[str, set[str]] = defaultdict(set)
    for addr, funder in first_funder_map.items():
        if funder and funder not in EXCLUDED_CANONICAL_FUNDERS:
            funder_to_reviewers[funder].add(addr)

    sybil_funders = {
        funder for funder, funded in funder_to_reviewers.items() if len(funded) >= shared_threshold
    }
    flagged_reviewers = {
        addr for addr, funder in first_funder_map.items() if funder in sybil_funders
    }

    return {
        "first_funder_map": first_funder_map,
        "shared_sybil_funders": sorted(sybil_funders),
        "flagged_sybil_reviewers": sorted(flagged_reviewers),
    }


def derive_onchain_verified_labels(
    rows: list[dict[str, Any]],
    w3: Web3 | None,
    escrow_address: str | None,
    from_block: int,
    to_block: int,
    funder_from_block: int | None = None,
    funder_to_block: int | None = None,
    sybil_trace_path: str | Path | None = None,
    require_finalized: bool = False,
    shared_threshold: int = 2,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Derive verified booleans from AgentEscrow events + shared-first-funder Sybil analysis."""
    escrow_ev: dict[str, Any] = {
        "verified_addresses": set(),
        "verified_tx_hashes": set(),
        "verification_submitted_count": 0,
        "finalized_count": 0,
    }
    if w3 is not None and escrow_address:
        escrow_ev = collect_escrow_verified_evidence(
            w3=w3,
            escrow_address=escrow_address,
            from_block=from_block,
            to_block=to_block,
            require_finalized=require_finalized,
        )

    funder_info = detect_shared_first_funders(
        rows=rows,
        w3=w3,
        funder_from_block=funder_from_block,
        funder_to_block=funder_to_block,
        sybil_trace_path=sybil_trace_path,
        shared_threshold=shared_threshold,
    )
    flagged_set = set(funder_info["flagged_sybil_reviewers"])

    derived_rows: list[dict[str, Any]] = []
    crosscheck_matches = 0
    crosscheck_mismatches = 0
    crosscheck_total = 0

    for r in rows:
        addr_l = r["reviewer"].lower()
        tx_l = (r.get("tx_hash") or "").lower()
        has_escrow_proof = (
            addr_l in escrow_ev["verified_addresses"]
            or (tx_l != "" and tx_l in escrow_ev["verified_tx_hashes"])
        )
        is_sybil_funder = addr_l in flagged_set
        is_verified = bool(has_escrow_proof and not is_sybil_funder)

        updated = dict(r)
        updated["verified"] = is_verified
        updated["escrow_proof"] = has_escrow_proof
        updated["shared_funder_sybil"] = is_sybil_funder
        if "csv_verified_crosscheck" in r:
            crosscheck_total += 1
            if r["csv_verified_crosscheck"] == is_verified:
                crosscheck_matches += 1
            else:
                crosscheck_mismatches += 1
        derived_rows.append(updated)

    diagnostics = {
        "derivation_mode": "onchain_escrow_and_shared_funder",
        "escrow_address": escrow_address or "",
        "from_block": from_block,
        "to_block": to_block,
        "require_finalized": require_finalized,
        "verification_submitted_events": escrow_ev["verification_submitted_count"],
        "finalized_events": escrow_ev["finalized_count"],
        "shared_sybil_funders": funder_info["shared_sybil_funders"],
        "flagged_sybil_reviewers": funder_info["flagged_sybil_reviewers"],
        "csv_crosscheck": {
            "rows_with_csv_column": crosscheck_total,
            "matches": crosscheck_matches,
            "mismatches": crosscheck_mismatches,
        },
    }
    return derived_rows, diagnostics


def generate_demo_reviews(seed: int = 42, n_reviews: int = 200) -> list[dict[str, Any]]:
    """Generate synthetic reviews calibrated to empirical Sybil share (73.5-90.6%)."""
    rng = random.Random(seed)
    sybil_share = 0.82
    n_sybil = int(round(n_reviews * sybil_share))
    n_verified = n_reviews - n_sybil

    rows: list[dict[str, Any]] = []
    for i in range(n_sybil):
        rows.append({"reviewer": f"0xsybil{i:04d}", "score": float(rng.choice([95, 98, 100])), "verified": False})
    for i in range(n_verified):
        rows.append({"reviewer": f"0xverified{i:04d}", "score": float(rng.randint(60, 95)), "verified": True})
    rng.shuffle(rows)
    return rows


def compute_survival_metrics(rows: list[dict[str, Any]], diagnostics: dict[str, Any] | None = None) -> dict[str, Any]:
    naive_total = sum(float(r["score"]) for r in rows)
    verified_total = sum(float(r["score"]) for r in rows if r["verified"])
    survival_rate = (verified_total / naive_total) if naive_total > 0 else 0.0

    total_reviews = len(rows)
    verified_count = sum(1 for r in rows if r["verified"])
    sybil_count = total_reviews - verified_count
    sybil_share = (sybil_count / total_reviews) if total_reviews > 0 else 0.0

    result: dict[str, Any] = {
        "total_reviews": total_reviews,
        "verified_reviews": verified_count,
        "unverified_reviews": sybil_count,
        "sybil_share": round(sybil_share, 4),
        "naive_total": round(naive_total, 2),
        "verified_total": round(verified_total, 2),
        "survival_rate": round(survival_rate, 6),
        "scenarios": {
            "all_reviews": {"count": total_reviews, "total_score": round(naive_total, 2), "retained_fraction": 1.0 if naive_total > 0 else 0.0},
            "verified_only": {"count": verified_count, "total_score": round(verified_total, 2), "retained_fraction": round(survival_rate, 6)},
        },
        "empirical_reference_ranges": {
            "sybil_share_pct": [73.5, 90.6],
            "no_valid_feedback_pct": [15.8, 86.8],
        },
    }
    if diagnostics is not None:
        result["onchain_verification_diagnostics"] = diagnostics
    return result


def write_comparison_plot(metrics: dict[str, Any], png_path: Path) -> None:
    png_path.parent.mkdir(parents=True, exist_ok=True)
    labels = ["All Reviews (Naive)", "Verified Only (ERC-8004)"]
    totals = [
        metrics["scenarios"]["all_reviews"]["total_score"],
        metrics["scenarios"]["verified_only"]["total_score"],
    ]

    fig, ax = plt.subplots(figsize=(7, 4.5))
    bars = ax.bar(labels, totals, color=["#ef4444", "#10b981"], width=0.5)
    ax.set_title(
        f"Reputation Score Survival Rate: {metrics['survival_rate'] * 100:.2f}% "
        f"(Sybil share: {metrics['sybil_share'] * 100:.1f}%)"
    )
    ax.set_ylabel("Total Aggregated Reputation Score")
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    for bar, val in zip(bars, totals):
        ax.text(bar.get_x() + bar.get_width() / 2, val, f"{val:,.0f}", ha="center", va="bottom", fontsize=10)

    fig.tight_layout()
    fig.savefig(png_path, dpi=150)
    plt.close(fig)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compute reputation survival rate by deriving verified status from AgentEscrow events and shared-first-funder checks."
    )
    parser.add_argument("--input", type=str, help="Input CSV with columns: reviewer,score[,verified,tx_hash,first_funder]")
    parser.add_argument("--demo", action="store_true", help="Generate synthetic data matching empirical ranges")
    parser.add_argument("--seed", type=int, default=42, help="RNG seed for --demo synthetic dataset")
    parser.add_argument("--out-dir", type=str, default="threat-model/out", help="Output directory for PNG & JSON")
    parser.add_argument("--rpc", default=os.getenv("BASE_SEPOLIA_RPC_URL", DEFAULT_RPC_URL), help="RPC URL for on-chain checks")
    parser.add_argument("--escrow-address", default=os.getenv("AGENT_ESCROW_ADDRESS", ""), help="AgentEscrow contract address")
    parser.add_argument("--from-block", type=int, default=0, help="Start block for AgentEscrow event scan")
    parser.add_argument("--to-block", default="latest", help="End block (int or 'latest') for AgentEscrow event scan")
    parser.add_argument("--funder-from-block", type=int, default=None, help="Optional start block for on-chain native ETH funding scan")
    parser.add_argument("--funder-to-block", type=int, default=None, help="Optional end block for on-chain native ETH funding scan")
    parser.add_argument("--sybil-trace", type=str, default=None, help="Optional sybil-wallets.json / sybil_receipts.json trace for offline funder lookup")
    parser.add_argument("--require-finalized", action="store_true", help="Require Finalized (not just VerificationSubmitted) for escrow verification")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    diagnostics: dict[str, Any] | None = None
    if args.demo:
        rows = generate_demo_reviews(seed=args.seed)
    elif args.input:
        raw_rows = load_reviews_csv(args.input)
        w3: Web3 | None = None
        escrow_addr = args.escrow_address.strip()
        if escrow_addr and escrow_addr != "0x0000000000000000000000000000000000000000":
            w3 = Web3(Web3.HTTPProvider(args.rpc))
            resolved_to = int(w3.eth.block_number) if str(args.to_block).lower() == "latest" else int(args.to_block)
        else:
            resolved_to = 0 if str(args.to_block).lower() == "latest" else int(args.to_block)
        rows, diagnostics = derive_onchain_verified_labels(
            rows=raw_rows,
            w3=w3,
            escrow_address=escrow_addr or None,
            from_block=args.from_block,
            to_block=resolved_to,
            funder_from_block=args.funder_from_block,
            funder_to_block=args.funder_to_block,
            sybil_trace_path=args.sybil_trace,
            require_finalized=args.require_finalized,
        )
    else:
        raise ValueError("Provide either --input <csv> or --demo")

    metrics = compute_survival_metrics(rows, diagnostics=diagnostics)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    png_path = out_dir / "survival.png"
    json_path = out_dir / "survival.json"
    write_comparison_plot(metrics, png_path)
    json_path.write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    print(json.dumps(metrics, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
