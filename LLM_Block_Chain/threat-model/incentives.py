from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

LABEL = "SIMULATED"

DEFAULT_CSV = Path("threat-model/out/incentives_sensitivity.csv")
DEFAULT_PNG = Path("threat-model/out/incentives_sensitivity.png")

B_GRID = [0.0, 0.00005, 0.0001, 0.0002, 0.0005, 0.001, 0.002, 0.005]
P_GRID = [0.10, 0.25, 0.50, 0.75, 0.90, 0.95]
C_GRID = [0.00001, 0.00005, 0.0001, 0.0003]


def bootstrap_ci(
    rng: np.random.Generator,
    values: np.ndarray,
    n_boot: int = 1000,
) -> tuple[float, float]:
    n = len(values)
    idx = rng.integers(0, n, size=(n_boot, n))
    means = values[idx].mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def simulate_cell(
    rng: np.random.Generator,
    r_reward: float,
    b_bond: float,
    p_detect: float,
    c_challenge: float,
    alpha: float = 0.5,
    k_honest: float = 0.00001,
    k_cheat: float = 0.000001,
    n_trials: int = 200,
) -> dict[str, Any]:
    """Run n_trials Monte Carlo episodes for a single (B, p, c) parameter point (SIMULATED)."""
    # Per-episode stochastic variation in execution/gas costs (+/- 10% clipped >= 0) and noisy detection
    k_h = np.clip(rng.normal(k_honest, 0.1 * k_honest, size=n_trials), 0.0, None)
    k_c = np.clip(rng.normal(k_cheat, 0.1 * k_cheat, size=n_trials), 0.0, None)
    c_ep = np.clip(rng.normal(c_challenge, 0.1 * c_challenge, size=n_trials), 0.0, None)

    # Analytical thresholds (from THREAT_MODEL.md derivations)
    ev_cheat_vs_honest = ((1.0 - p_detect) * r_reward - p_detect * b_bond - k_cheat) < (r_reward - k_honest)
    ev_cheat_lt_zero = ((1.0 - p_detect) * r_reward - p_detect * b_bond - k_cheat) < 0.0
    ev_chal_gt_zero = (p_detect * alpha * b_bond - c_challenge) > 0.0

    # Challenger participates when expected payoff > 0; otherwise inactive
    chal_active = (p_detect * alpha * b_bond - c_ep) > 0.0
    detected = (rng.random(size=n_trials) < p_detect) & chal_active

    cheat_payoffs = np.where(detected, -b_bond - k_c, r_reward - k_c)
    honest_payoffs = r_reward - k_h
    chal_payoffs = np.where(chal_active, np.where(detected, alpha * b_bond - c_ep, -c_ep), 0.0)

    # System safety in simulated cheated episodes: caught when detected, or deterred if E[cheat] < E[honest]
    caught_rate = float(detected.mean())
    active_rate = float(chal_active.mean())
    deterred_or_caught = float(((cheat_payoffs < honest_payoffs) | detected).mean())

    cp_lo, cp_hi = bootstrap_ci(rng, cheat_payoffs)
    ch_lo, ch_hi = bootstrap_ci(rng, chal_payoffs)

    return {
        "label": LABEL,
        "n": n_trials,
        "R_eth": r_reward,
        "B_eth": b_bond,
        "p_detect": p_detect,
        "c_eth": c_challenge,
        "alpha": alpha,
        "theory_cheat_unprofitable_vs_honest": bool(ev_cheat_vs_honest),
        "theory_cheat_lt_zero": bool(ev_cheat_lt_zero),
        "theory_challenge_profitable": bool(ev_chal_gt_zero),
        "cheat_payoff_mean": round(float(cheat_payoffs.mean()), 8),
        "cheat_payoff_std": round(float(cheat_payoffs.std(ddof=1)), 8),
        "cheat_payoff_median": round(float(np.median(cheat_payoffs)), 8),
        "cheat_payoff_ci95_lo": round(cp_lo, 8),
        "cheat_payoff_ci95_hi": round(cp_hi, 8),
        "chal_payoff_mean": round(float(chal_payoffs.mean()), 8),
        "chal_payoff_std": round(float(chal_payoffs.std(ddof=1)), 8),
        "chal_payoff_median": round(float(np.median(chal_payoffs)), 8),
        "chal_payoff_ci95_lo": round(ch_lo, 8),
        "chal_payoff_ci95_hi": round(ch_hi, 8),
        "challenger_active_rate": round(active_rate, 4),
        "caught_rate": round(caught_rate, 4),
        "deterred_or_caught_rate": round(deterred_or_caught, 4),
    }


def make_plot(rows: list[dict[str, Any]], png_path: Path, r_reward: float) -> None:
    png_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.0))

    # Panel A: Cheating payoff mean (95% CI) vs Bond B across detection probabilities (at c = 0.00005)
    c_ref = 0.00005
    ax = axes[0]
    for p_val in [0.10, 0.25, 0.50, 0.75, 0.90]:
        sub = sorted([r for r in rows if r["c_eth"] == c_ref and r["p_detect"] == p_val], key=lambda x: x["B_eth"])
        xs = [r["B_eth"] * 1e3 for r in sub]
        ys = [r["cheat_payoff_mean"] * 1e3 for r in sub]
        yerr_lo = [max(0.0, (r["cheat_payoff_mean"] - r["cheat_payoff_ci95_lo"]) * 1e3) for r in sub]
        yerr_hi = [max(0.0, (r["cheat_payoff_ci95_hi"] - r["cheat_payoff_mean"]) * 1e3) for r in sub]
        ax.errorbar(xs, ys, yerr=[yerr_lo, yerr_hi], marker="o", capsize=3, label=f"p={p_val:.2f}")
    ax.axhline(0.0, color="#111827", linestyle="--", linewidth=1.0, label="Zero payoff")
    ax.set_xscale("symlog", linthresh=0.05)
    ax.set_xlabel("Agent/Verifier Bond B (mETH)")
    ax.set_ylabel("Mean Cheating Net Payoff (mETH)")
    ax.set_title(f"[SIMULATED] Cheating Payoff vs Bond B (R={r_reward*1e3:.2f} mETH, c=0.05 mETH)")
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend(fontsize=8)

    # Panel B: Challenger net payoff vs Bond B across challenge costs (at p = 0.75)
    p_ref = 0.75
    ax2 = axes[1]
    for c_val in C_GRID:
        sub = sorted([r for r in rows if r["p_detect"] == p_ref and r["c_eth"] == c_val], key=lambda x: x["B_eth"])
        xs = [r["B_eth"] * 1e3 for r in sub]
        ys = [r["chal_payoff_mean"] * 1e3 for r in sub]
        yerr_lo = [max(0.0, (r["chal_payoff_mean"] - r["chal_payoff_ci95_lo"]) * 1e3) for r in sub]
        yerr_hi = [max(0.0, (r["chal_payoff_ci95_hi"] - r["chal_payoff_mean"]) * 1e3) for r in sub]
        ax2.errorbar(xs, ys, yerr=[yerr_lo, yerr_hi], marker="s", capsize=3, label=f"c={c_val*1e3:.2f} mETH")
    ax2.axhline(0.0, color="#111827", linestyle="--", linewidth=1.0)
    ax2.set_xscale("symlog", linthresh=0.05)
    ax2.set_xlabel("Agent/Verifier Bond B (mETH)")
    ax2.set_ylabel("Mean Challenger Payoff (mETH)")
    ax2.set_title(f"[SIMULATED] Challenger Profitability vs Bond B (p={p_ref:.2f}, alpha=0.5)")
    ax2.grid(True, linestyle=":", alpha=0.5)
    ax2.legend(fontsize=8)

    fig.suptitle(f"ERC-8004 Optimistic Escrow Incentive Sensitivity ({LABEL}, n=200/cell, 95% Bootstrap CI)", fontsize=11)
    fig.tight_layout()
    fig.savefig(png_path, dpi=150)
    plt.close(fig)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Simulate threat/incentive equilibria and sensitivity (SIMULATED).")
    p.add_argument("--reward", type=float, default=0.0001, help="Escrow reward R in ETH (default: 0.0001)")
    p.add_argument("--trials", type=int, default=200, help="Monte Carlo trials per (B,p,c) cell (>=30)")
    p.add_argument("--seed", type=int, default=42, help="Fixed RNG seed")
    p.add_argument("--csv-out", type=Path, default=DEFAULT_CSV)
    p.add_argument("--png-out", type=Path, default=DEFAULT_PNG)
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.trials < 30:
        raise ValueError("Sample size must be >= 30 trials per condition")

    rng = np.random.default_rng(args.seed)
    rows: list[dict[str, Any]] = []
    for b_val in B_GRID:
        for p_val in P_GRID:
            for c_val in C_GRID:
                rows.append(
                    simulate_cell(
                        rng=rng,
                        r_reward=args.reward,
                        b_bond=b_val,
                        p_detect=p_val,
                        c_challenge=c_val,
                        n_trials=args.trials,
                    )
                )

    args.csv_out.parent.mkdir(parents=True, exist_ok=True)
    with args.csv_out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    make_plot(rows, args.png_out, args.reward)

    unbonded = [r for r in rows if r["B_eth"] == 0.0]
    joint_ic = [r for r in rows if r["theory_cheat_lt_zero"] and r["theory_challenge_profitable"]]
    print(
        json.dumps(
            {
                "label": LABEL,
                "cells": len(rows),
                "trials_per_cell": args.trials,
                "unbonded_cells": len(unbonded),
                "unbonded_max_caught_rate": max(r["caught_rate"] for r in unbonded),
                "joint_ic_cells": len(joint_ic),
                "joint_ic_min_caught_rate": min(r["caught_rate"] for r in joint_ic) if joint_ic else None,
                "csv_out": str(args.csv_out),
                "png_out": str(args.png_out),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
