import os, csv, time, datetime, collections
from backend.app.inference import run_inference, canonical_hash
P = {
 "arith": "Compute 17*29+11, answer with the number only",
 "fact": "What is the capital of Australia? One word.",
 "code": "Write a Python function that reverses a string. Code only.",
 "summary": "Summarize in about 150 words how an optimistic rollup works.",
 "creative": "Write a four-line poem about the sea.",
}
N = int(os.getenv("N", "20"))
model = os.getenv("GROQ_MODEL", "")
rows = []
for pid, p in P.items():
    for i in range(N):
        t = time.time(); out = h = err = ""
        try:
            r = run_inference(p); out = r["output"]; h = canonical_hash(r)
        except Exception as e:
            err = str(e)[:200]
        rows.append([pid, i, datetime.datetime.utcnow().isoformat(), round(time.time()-t, 3), model, len(out), h, err, out.replace("\n", "\\n")])
        print(pid, i, "len", len(out), "err" if err else "ok", flush=True)
        time.sleep(2.5)
with open("experiments/determinism_raw.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["prompt","run","utc","latency_s","model","out_len","hash","error","output"]); w.writerows(rows)
with open("experiments/determinism_summary.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["prompt","model","calls_ok","errors","distinct_hashes","mismatch_rate"])
    for pid in P:
        hs = [r[6] for r in rows if r[0] == pid and r[6]]
        c = collections.Counter(hs)
        w.writerow([pid, model, len(hs), sum(1 for r in rows if r[0]==pid and r[7]), len(c), round(1-max(c.values())/len(hs), 3) if hs else ""])
print(open("experiments/determinism_summary.csv").read())
