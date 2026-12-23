"""Builds scenario/gas CSVs from `forge test --json`. Label: MEASURED-LOCAL-EVM (--via-ir --optimize).
Usage: python make_bonded_csvs.py <forge_json_file>. Refuses to overwrite existing outputs."""
import csv, json, os, sys
src = sys.argv[1]
raw = open(src, "rb").read()
text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
obj, _ = json.JSONDecoder().raw_decode(text[text.index('{"'):])

PROTO = {"S1": "score-0 verification still pays agent the full reward", "S2": "arbitrary EOA verification accepted (score 100)",
 "S3": "agent self-verification accepted", "S4": "unrelated address slash refunds requester",
 "S5": "honest verifier reverts AlreadyVerified after attacker submits first", "S6": "second createBounty with same requestHash reverts",
 "S7": "slash after deadline reverts ChallengeWindowClosed; agent paid", "S8": "finalize and slash both revert; funds stranded",
 "S9": "requester slash after receiving work refunds requester"}
def gas_of(r):
    k = r.get("kind", {})
    if "Unit" in k: return k["Unit"].get("gas", "")
    if "Fuzz" in k: return k["Fuzz"].get("median_gas", "")
    return ""
rows_p, rows_b = [], []
for suite, s in obj.items():
    for name, r in s.get("test_results", {}).items():
        ok = r.get("status") == "Success"
        base = dict(test=name.split("(")[0], pass_=ok, gas=gas_of(r), observed="assertions held" if ok else str(r.get("reason")))
        if "PrototypeAttacks" in suite:
            sid = name.split("_")[1]
            rows_p.append(dict(id=sid, expected=PROTO.get(sid, ""), observed=base["observed"], **{"pass": ok}, test=base["test"], gas=base["gas"], dataset_label="MEASURED-LOCAL-EVM"))
        elif "Bonded" in suite and "Theorem" not in suite:
            sid = base["test"].replace("test_", "")
            rows_b.append(dict(id=sid, expected="preregistered outcome (see PREREGISTRATION_bonded.md)", observed=base["observed"], **{"pass": ok}, gas=base["gas"], suite=suite.split(":")[-1], dataset_label="MEASURED-LOCAL-EVM"))
GAS = [("createBounty", 138756, 320617), ("submitVerification/submitWork", 312788, 84981), ("challenge", "", 106003),
       ("attest", "", 85788), ("finalize", 41937, 60961), ("slash/reclaimUnverified", 48770, 57609), ("withdraw", "", 39863)]
def write(path, rows):
    if os.path.exists(path): sys.exit("refusing to overwrite " + path)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
write("experiments/prototype_scenarios_v1.csv", sorted(rows_p, key=lambda x: x["id"]))
write("experiments/bonded_scenarios_v1.csv", rows_b)
write("experiments/gas_compare_v1.csv", [dict(function=a, prototype_median=b, bonded_median=c, dataset_label="MEASURED-LOCAL-EVM (median, mock registry for prototype)") for a, b, c in GAS])
print("prototype:", len(rows_p), "pass", sum(r["pass"] for r in rows_p), "| bonded:", len(rows_b), "pass", sum(r["pass"] for r in rows_b))
