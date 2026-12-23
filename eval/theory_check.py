from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

import numpy as np

THEORY_CSV_PATH = Path("experiments/theory_check_v2.csv")
THEORY_NOTES_PATH = Path("results/theory_notes.md")


def solve_symmetric_q(m: int, alpha_b: float, c: float, cheat_prob: float) -> float:
    """Given attacker cheating prob pi, find challenger symmetric q in [0,1] where marginal payoff equals c.
    Under equal split among catching challengers: expected bounty per checking challenger when agent cheats is
    alpha_b * sum_{k=0}^{m-1} C(m-1,k) q^k (1-q)^{m-1-k} / (k+1) = alpha_b * (1 - (1-q)^m) / (m * q).
    Returns q where cheat_prob * expected_bounty(q) == c.
    """
    if cheat_prob * alpha_b <= c:
        return 0.0
    if m == 1:
        return 1.0 if cheat_prob * alpha_b > c else 0.0
    # Strictly decreasing in q on (0, 1] for m >= 2; check boundary q=1 first
    if cheat_prob * (alpha_b / m) >= c:
        return 1.0
    lo, hi = 1e-12, 1.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        exp_share = alpha_b * (1.0 - (1.0 - mid) ** m) / (m * mid)
        if cheat_prob * exp_share > c:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def verify_theorem_5(n_draws: int = 200_000, seed: int = 42) -> int:
    """Verify Theorem 5: griefer payoff r*alpha*B - (1-r)*B_c - g < 0 iff B_c > (r*alpha*B - g)/(1-r)."""
    rng = np.random.default_rng(seed)
    r = rng.uniform(0.0, 0.95, size=n_draws)
    alpha = rng.uniform(0.1, 1.0, size=n_draws)
    B = rng.uniform(0.0001, 2.0, size=n_draws)
    B_c = rng.uniform(0.0, 2.0, size=n_draws)
    g = rng.uniform(0.00001, 0.2, size=n_draws)

    u_grief = r * alpha * B - (1.0 - r) * B_c - g
    cond_lhs = u_grief < 0.0
    cond_rhs = B_c > ((r * alpha * B - g) / (1.0 - r))
    return int(np.sum(cond_lhs != cond_rhs))


def main() -> int:
    assert not THEORY_CSV_PATH.exists(), f"Refusing to overwrite {THEORY_CSV_PATH}"

    R = 0.0001
    delta_k = 0.000009
    alpha = 0.5

    rows: list[dict[str, Any]] = []
    # Sweep bond B and challenge cost c across m = 1, 2, 5 challengers
    for B in (0.0002, 0.0005, 0.001, 0.002):
        alpha_b = alpha * B
        for c in (0.00002, 0.00005, 0.0001):
            # Single-challenger reference equilibrium:
            # Agent indifferent when rho* * (R + B) = delta_k => rho_star_m1 = delta_k / (R + B)
            # Single challenger indifferent when pi * alpha_b = c => pi_star_m1 = c / alpha_b
            rho_star_single = min(1.0, delta_k / (R + B))
            pi_star_m1 = min(1.0, c / alpha_b)

            for m in (1, 2, 5):
                # Under symmetric m-challenger equilibrium where aggregate detection rho == rho_star_single:
                # 1 - (1 - q*)^m = rho_star_single => q* = 1 - (1 - rho_star_single)^(1/m)
                if rho_star_single >= 1.0:
                    q_star = 1.0
                else:
                    q_star = 1.0 - (1.0 - rho_star_single) ** (1.0 / m)
                rho_from_q = 1.0 - (1.0 - q_star) ** m

                # Expected split share factor E[1/(1+K)] = (1 - (1-q*)^m) / (m * q*)
                if q_star > 0:
                    split_factor = rho_from_q / (m * q_star)
                else:
                    split_factor = 1.0
                # Cheating rate pi*_m making each symmetric challenger indifferent: pi*_m * alpha_b * split_factor = c
                pi_star_m = min(1.0, c / (alpha_b * split_factor))

                # Monte Carlo confirmation (n=10,000 episodes per row at equilibrium (pi*_m, q*))
                rng = np.random.default_rng(42 + m * 100 + int(B * 1e5))
                n_sim = 10_000
                checks = rng.random(size=(n_sim, m)) < q_star
                n_checkers = checks.sum(axis=1)
                emp_rho = float(np.mean(n_checkers >= 1))
                # Expected bounty earned by challenger #0 given it checks & agent cheats with prob pi*_m
                k_others = checks[:, 1:].sum(axis=1)
                cond_pay = pi_star_m * (alpha_b / (1.0 + k_others)) - c
                emp_chal_ev_when_checking = float(np.mean(cond_pay))

                rows.append({
                    "label": "SIMULATED / NEEDS HUMAN REVIEW",
                    "m_challengers": m,
                    "R_eth": R,
                    "B_eth": B,
                    "alpha": alpha,
                    "c_eth": c,
                    "delta_k_eth": delta_k,
                    "single_pi_star": round(pi_star_m1, 6),
                    "single_rho_star": round(rho_star_single, 6),
                    "eq_q_per_challenger": round(q_star, 6),
                    "eq_rho_aggregate": round(rho_from_q, 6),
                    "eq_split_factor": round(split_factor, 6),
                    "eq_pi_star_m": round(pi_star_m, 6),
                    "pi_ratio_m_over_1": round(pi_star_m / pi_star_m1, 4) if pi_star_m1 > 0 else float("nan"),
                    "mc_emp_rho": round(emp_rho, 4),
                    "mc_chal_ev_diff_eth": round(emp_chal_ev_when_checking, 9),
                })

    with THEORY_CSV_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    thm5_mismatches = verify_theorem_5()

    notes = f"""# Multi-Challenger & Griefing Theory Check (`NEEDS HUMAN REVIEW`)

> **Status:** `NEEDS HUMAN REVIEW` — Analytical checks and Monte Carlo simulations (`experiments/theory_check_v2.csv`) generated by `eval/theory_check.py`.

## 1. Theorem 3 Extension: $m \\in \\{{1, 2, 5\\}}$ Challengers Splitting $\\alpha B$
Suppose $m$ symmetric challengers independently audit with probability $q$, giving aggregate detection probability:
$$\\rho = 1 - (1 - q)^m$$
When all catching challengers split the bounty $\\alpha B$ equally, a challenger who audits when the agent cheats receives expected bounty $\\alpha B \\cdot \\frac{{1 - (1 - q)^m}}{{m q}} = \\alpha B \\cdot \\frac{{\\rho}}{{m q}}$ (`split_factor` $< 1$ whenever $m > 1$ and $q > 0$).

- **What Still Holds from Single-Challenger ($m=1$):**
  - The aggregate detection indifference threshold for the agent, $\\rho^* = \\frac{{\\Delta k}}{{R + B}}$, **still holds** unchanged because the agent only cares whether *at least one* challenger catches the fraud ($\\rho = 1 - (1-q)^m$).
- **What Changes for $m > 1$:**
  - Single-challenger $\\pi^*_1 = \\frac{{c}}{{\\alpha B}}$ **does NOT hold** once $m > 1$! Because winners split $\\alpha B$, each individual challenger earns less expected reward when others also audit (`split_factor` $= \\frac{{\\rho^*}}{{m q^*}} < 1$). To keep challengers willing to pay cost $c$, the equilibrium cheating probability must rise to:
    $$\\pi^*_m = \\frac{{c}}{{\\alpha B \\cdot \\text{{split\\_factor}}}} = \\pi^*_1 \\cdot \\frac{{m q^*}}{{1 - (1 - q^*)^m}} > \\pi^*_1$$
  - Equivalently, dividing the slash bounty among multiple simultaneous challengers introduces free-riding and **strictly worsens equilibrium agent cheating rate $\\pi^*_m$** unless the full bounty goes to the first valid challenger or $\\alpha B$ scales with expected contention.

## 2. Theorem 5 Numerical Verification (`200,000` Draws)
Verified across `200,000` random draws $(r, \\alpha, B, B_c, g)$ with $r \\in [0, 0.95)$:
$$U_{{\\text{{grief}}}} = r \\alpha B - (1 - r) B_c - g < 0 \\iff B_c > \\frac{{r \\alpha B - g}}{{1 - r}}$$
- **Observed Mismatches:** **`{thm5_mismatches}` / `200,000`**
"""
    THEORY_NOTES_PATH.parent.mkdir(parents=True, exist_ok=True)
    THEORY_NOTES_PATH.write_text(notes, encoding="utf-8")

    print(f"Wrote {len(rows)} rows to {THEORY_CSV_PATH} and notes to {THEORY_NOTES_PATH}")
    print(f"Theorem 5 (200,000 draws) mismatches = {thm5_mismatches}")
    return 0 if thm5_mismatches == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
