from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np

PAPER_TABLES_PATH = Path("experiments/paper_tables_v2.csv")
BOND_OUT_PATH = Path("experiments/bond_table_v2.csv")


def _safe_float(val: str) -> float | None:
    s = str(val).strip()
    if s.lower() in {"", "nan", "none", "null"}:
        return None
    f = float(s)
    return None if math.isnan(f) else f


def compute_b_star_over_r(delta: float, rho: float, j: float) -> str | float:
    if j <= 0.0 or rho <= 0.0:
        return "None"
    val = max(0.0, (delta / (rho * j)) - 1.0)
    return round(val, 4)


def run_200k_payoff_check(n_draws: int = 200_000, seed: int = 42) -> int:
    """Verify U_a < U_H iff rho * J * (R + B) > delta_k across 200,000 random draws."""
    rng = np.random.default_rng(seed)
    R = rng.uniform(0.0001, 1.0, size=n_draws)
    B = rng.uniform(0.0, 5.0, size=n_draws)
    rho = rng.uniform(0.05, 1.0, size=n_draws)
    far = rng.uniform(0.0, 0.9, size=n_draws)
    frr = rng.uniform(0.0, 0.9, size=n_draws)
    k_c = rng.uniform(0.0, 0.05, size=n_draws)
    delta_k = rng.uniform(-0.05, 0.5, size=n_draws)
    k_H = k_c + delta_k

    J = 1.0 - far - frr
    # Honest agent loses (R + B) with false-slash probability rho * frr
    U_H = R - rho * frr * (R + B) - k_H
    # Dishonest agent loses (R + B) with catch probability rho * (1 - far)
    U_a = R - rho * (1.0 - far) * (R + B) - k_c

    lhs = U_a < U_H
    rhs = (rho * J * (R + B)) > delta_k
    # Exclude exact floating-point equality ties within 1e-12
    non_tie = np.abs((U_H - U_a) - (rho * J * (R + B) - delta_k)) < 1e-10
    assert np.all(non_tie), "Algebraic identity mismatch!"
    mismatches = int(np.sum(lhs != rhs))
    return mismatches


def main() -> int:
    assert not BOND_OUT_PATH.exists(), f"Refusing to overwrite {BOND_OUT_PATH}"
    with PAPER_TABLES_PATH.open("r", encoding="utf-8") as fh:
        paper_rows = list(csv.DictReader(fh))

    rho = 1.0
    deltas = (0.5, 1.0)
    far_tiers = ("clearly", "subtly", "plausible", "evasive")
    out_rows: list[dict[str, Any]] = []

    for r in paper_rows:
        frr_p = _safe_float(r["frr_paraphrased_mean"])
        if frr_p is None:
            continue
        for tier in far_tiers:
            far_pt = _safe_float(r.get(f"far_{tier}_mean", ""))
            far_hi = _safe_float(r.get(f"far_{tier}_ci95_hi", ""))
            if far_pt is None or far_hi is None:
                continue
            j_pt = 1.0 - far_pt - frr_p
            j_ci_hi = 1.0 - far_hi - frr_p
            for delta in deltas:
                out_rows.append({
                    "task_type": r["task_type"],
                    "checker": r["checker"],
                    "adversary_tier": tier,
                    "rho": rho,
                    "delta": delta,
                    "frr_paraphrased": round(frr_p, 4),
                    "far_point": round(far_pt, 4),
                    "far_ci95_hi": round(far_hi, 4),
                    "J_point": round(j_pt, 4),
                    "J_upper_ci": round(j_ci_hi, 4),
                    "B_star_over_R_point": compute_b_star_over_r(delta, rho, j_pt),
                    "B_star_over_R_upper_ci": compute_b_star_over_r(delta, rho, j_ci_hi),
                })

    with BOND_OUT_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out_rows[0].keys()))
        w.writeheader()
        w.writerows(out_rows)

    mismatches = run_200k_payoff_check()
    print(f"Wrote {len(out_rows)} rows to {BOND_OUT_PATH}")
    print(f"200,000-draw payoff equivalence check: U_a < U_H iff rho*J*(R+B) > delta_k -> mismatches={mismatches}")
    return 0 if mismatches == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
