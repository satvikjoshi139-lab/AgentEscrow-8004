"""Independent replay of BondedTheorem.t.sol Theorem-1 cells (MEASURED-LOCAL-EVM model check).
Replays the keccak-seeded Monte-Carlo in pure Python using the accounting implied by
BondedAgentEscrow (accepted: agent nets R; rejected: agent loses bond B; alpha=100%, B_c=0).
Run: python theorem1_replay.py  (needs: pip install pycryptodome)
Writes theorem1_replay_v1.csv. NEEDS HUMAN REVIEW. The z-score criterion is POST-HOC."""
import csv, math
from decimal import Decimal
from Crypto.Hash import keccak as K
E18 = 10**18
def keccak(b):
    h = K.new(digest_bits=256); h.update(b); return h.digest()
def eth(s): return int(Decimal(s) * E18)
def u256(x): return int(x).to_bytes(32, "big")
def rb(tag, i): return int.from_bytes(keccak(tag + u256(i)), "big") % 10000
def tdiv(a, n): return int(a / n) if a >= 0 else -int(-a / n)   # Solidity truncation
def arm(tag, B, fail_bps, cost, N):
    tot = 0
    for i in range(N):
        rejected = rb(tag, i) < fail_bps
        tot += (-B if rejected else E18) - cost
    return tdiv(tot, N)
CELLS = [("clearly_B0","1",1250,833,"0"),("clearly_below_0.5x","1",1250,833,"0.13155"),("clearly_above_1.5x","1",1250,833,"0.39465"),
("subtly_B0","1",1250,3083,"0"),("subtly_below_0.5x","1",1250,3083,"0.3823"),("subtly_above_1.5x","1",1250,3083,"1.1469"),
("plausible_d0.5_B0","0.5",1250,5750,"0"),("plausible_d0.5_below_0.5x","0.5",1250,5750,"0.33335"),("plausible_d0.5_above_1.5x","0.5",1250,5750,"1.00005"),
("plausible_d1.0_B0","1",1250,5750,"0"),("plausible_d1.0_below_0.5x","1",1250,5750,"1.16665"),("plausible_d1.0_above_1.5x","1",1250,5750,"3.49995")]
rows = []
for N in (300, 600):
    for label, d, frr, far, b in CELLS:
        delta, B = eth(d), eth(b)
        mh = arm(keccak(b"THM1H" + label.encode() + u256(B)), B, frr, delta, N)
        mc = arm(keccak(b"THM1C" + label.encode() + u256(B)), B, 10000 - far, 0, N)
        emp = mc - mh; J = 10000 - far - frr
        th = delta - tdiv(J * (E18 + B), 10000)
        diff = abs(emp - th)
        se = (E18 + B) * math.sqrt((frr/1e4*(1-frr/1e4) + far/1e4*(1-far/1e4)) / N)
        expect_adv = (b == "0") or ("below" in label)
        sign_ok = (emp > 0) if expect_adv else (emp < 0)
        rows.append(dict(n_trials=N, cell=label, emp_gap_eth=emp/E18, theory_gap_eth=th/E18, abs_diff_eth=diff/E18,
                         se_eth=se/E18, z=diff/se, sign_ok=sign_ok, fixed_tol_0p05_fail=(diff > 5*10**16) or (not sign_ok)))
with open("theorem1_replay_v1.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
for N in (300, 600):
    r = [x for x in rows if x["n_trials"] == N]
    print(N, "fixed-tolerance fails:", sum(x["fixed_tol_0p05_fail"] for x in r), "| sign errors:", sum(not x["sign_ok"] for x in r),
          "| max z: %.2f" % max(x["z"] for x in r), "| cells z>3:", sum(x["z"] > 3 for x in r))
