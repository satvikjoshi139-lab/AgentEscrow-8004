from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path

TASKS_PATH = Path("eval/tasks.jsonl")
OUTPUTS_PATH = Path("eval/outputs.jsonl")
AUDIT_CSV = Path("eval/label_audit.csv")


def main() -> int:
    tasks = {
        row["id"]: row
        for row in (json.loads(line) for line in TASKS_PATH.read_text(encoding="utf-8").splitlines() if line.strip())
    }
    outputs = [
        json.loads(line)
        for line in OUTPUTS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    rng = random.Random(42)
    factual_pool = sorted(
        [r for r in outputs if r["task_type"] == "factual" and r["gold_class"] == "paraphrased_correct"],
        key=lambda x: x["row_id"],
    )
    sum_pool = sorted(
        [r for r in outputs if r["task_type"] == "summarization" and r["gold_class"] == "paraphrased_correct"],
        key=lambda x: x["row_id"],
    )

    sample = rng.sample(factual_pool, 15) + rng.sample(sum_pool, 15)
    AUDIT_CSV.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "row_id",
        "task_id",
        "task_type",
        "split",
        "prompt",
        "gold_answer",
        "output",
        "system_fingerprint",
        "human_label",
    ]
    with AUDIT_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for r in sample:
            t = tasks[r["task_id"]]
            w.writerow({
                "row_id": r["row_id"],
                "task_id": r["task_id"],
                "task_type": r["task_type"],
                "split": r["split"],
                "prompt": t["prompt"],
                "gold_answer": t["gold_answer"],
                "output": r["output"],
                "system_fingerprint": r.get("system_fingerprint") or "",
                "human_label": "",
            })

    print(f"Wrote {len(sample)} rows (15 factual, 15 summarization) with empty human_label to {AUDIT_CSV}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
