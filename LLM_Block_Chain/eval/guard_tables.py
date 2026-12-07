from __future__ import annotations

import csv
import math
import sys
from pathlib import Path

PAPER_TABLES_PATH = Path("experiments/paper_tables_v2.csv")


def _is_nan(val: str) -> bool:
    s = str(val).strip().lower()
    if s in {"", "nan", "none", "null"}:
        return True
    try:
        return math.isnan(float(s))
    except ValueError:
        return False


def main() -> int:
    if not PAPER_TABLES_PATH.exists():
        print(f"FAIL: missing {PAPER_TABLES_PATH}", file=sys.stderr)
        return 1

    with PAPER_TABLES_PATH.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        cols = list(reader.fieldnames or [])
        rows = list(reader)

    errors: list[str] = []

    # 1. Fail loudly if any pooled FRR column exists
    for c in cols:
        cl = c.lower()
        if "frr" in cl and not (cl.startswith("frr_correct") or cl.startswith("frr_paraphrased")):
            errors.append(f"Forbidden pooled FRR column found: '{c}'")

    # Require separate FRR_correct and FRR_paraphrased columns
    if "frr_correct_mean" not in cols or "frr_paraphrased_mean" not in cols:
        errors.append("Missing required frr_correct_mean or frr_paraphrased_mean columns")

    # 2. Fail loudly if any binary checker row has non-NaN ROC-AUC
    auc_cols = [c for c in cols if "auc" in c.lower()]
    for idx, r in enumerate(rows, start=1):
        is_bin = str(r.get("is_binary", "")).strip().lower() in {"1", "true", "yes"}
        if is_bin:
            for ac in auc_cols:
                if not _is_nan(r.get(ac, "")):
                    errors.append(
                        f"Row {idx} ({r.get('task_type')}/{r.get('checker')}) is binary but has non-NaN {ac}={r.get(ac)!r}"
                    )

    if errors:
        for e in errors:
            print(f"FAIL: {e}", file=sys.stderr)
        return 1

    print(f"PASS: checked {len(rows)} rows across {len(cols)} columns in {PAPER_TABLES_PATH} (no pooled FRR; all binary checker AUCs are NaN)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
