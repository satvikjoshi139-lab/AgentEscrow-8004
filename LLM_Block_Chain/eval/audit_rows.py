from __future__ import annotations

import collections
import csv
import json
import sys
from pathlib import Path
from typing import Any

OUTPUTS_PATH = Path("eval/outputs.jsonl")
AUDIT_OUT = Path("experiments/audit_v2.csv")


def main() -> int:
    rows = [
        json.loads(line)
        for line in OUTPUTS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    counts: dict[tuple[str, str, str], dict[str, int]] = collections.defaultdict(
        lambda: {"total": 0, "empty": 0, "non_empty": 0}
    )
    overall_counts: dict[tuple[str, str], dict[str, int]] = collections.defaultdict(
        lambda: {"total": 0, "empty": 0, "non_empty": 0}
    )

    for r in rows:
        sp = r["split"]
        tp = r["task_type"]
        cls = r["gold_class"]
        is_empty = str(r["output"]).strip() == ""
        for bucket in (counts[(sp, tp, cls)], overall_counts[(tp, cls)]):
            bucket["total"] += 1
            if is_empty:
                bucket["empty"] += 1
            else:
                bucket["non_empty"] += 1

    # Check non-empty test count threshold (<30 => EXCLUDED) per task_type
    min_test_non_empty: dict[str, int] = {}
    for (sp, tp, _cls), vals in counts.items():
        if sp != "test":
            continue
        cur = min_test_non_empty.get(tp)
        min_test_non_empty[tp] = vals["non_empty"] if cur is None else min(cur, vals["non_empty"])

    excluded_types = {tp for tp, m in min_test_non_empty.items() if m < 30}
    # Also exclude task types completely absent in test
    all_types = ("arithmetic", "factual", "code", "summarization", "open_ended")
    for tp in all_types:
        if tp not in min_test_non_empty:
            excluded_types.add(tp)

    AUDIT_OUT.parent.mkdir(parents=True, exist_ok=True)
    audit_rows: list[dict[str, Any]] = []
    for tp in all_types:
        for cls in ("correct", "paraphrased_correct", "subtly_wrong", "clearly_wrong"):
            ov = overall_counts[(tp, cls)]
            te = counts[("test", tp, cls)]
            tu = counts[("tune", tp, cls)]
            audit_rows.append({
                "task_type": tp,
                "gold_class": cls,
                "total_rows": ov["total"],
                "empty_rows": ov["empty"],
                "non_empty_rows": ov["non_empty"],
                "tune_total": tu["total"],
                "tune_empty": tu["empty"],
                "tune_non_empty": tu["non_empty"],
                "test_total": te["total"],
                "test_empty": te["empty"],
                "test_non_empty": te["non_empty"],
                "headline_status": "EXCLUDED" if tp in excluded_types else "INCLUDED",
            })

    with AUDIT_OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(audit_rows[0].keys()))
        w.writeheader()
        w.writerows(audit_rows)

    print(f"Wrote {len(audit_rows)} audit rows to {AUDIT_OUT}")
    print("Headline excluded task types (<30 non-empty test rows in >=1 class):", sorted(excluded_types))
    for ar in audit_rows:
        if ar["empty_rows"] > 0 or ar["task_type"] == "summarization":
            print(
                f"{ar['task_type']:13s} | {ar['gold_class']:19s} | total={ar['total_rows']:3d} "
                f"empty={ar['empty_rows']:2d} non_empty={ar['non_empty_rows']:3d} | "
                f"test_non_empty={ar['test_non_empty']:2d} | {ar['headline_status']}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
