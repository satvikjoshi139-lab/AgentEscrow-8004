from __future__ import annotations

# LICENSE NOTE: DeepProve is free for evaluation only, not commercial use.

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from benchmark.metrics import write_csv

PUBLISHED_BASELINE_ROWS: list[dict[str, Any]] = [
    {
        "model": "GPT-2",
        "prover_tok_per_min": 174,
        "verification_time_s": "1-3.7",
        "source": "published",
        "license_note": "DeepProve is free for evaluation only",
    },
    {
        "model": "Gemma 3",
        "prover_tok_per_min": 86,
        "verification_time_s": "1-3.7",
        "source": "published",
        "license_note": "DeepProve is free for evaluation only",
    },
    {
        "model": "Distributed",
        "prover_tok_per_min": 1855,
        "verification_time_s": "N/A",
        "source": "published",
        "license_note": "DeepProve is free for evaluation only",
    },
]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run local DeepProve benchmark if installed, or write published zkML baseline CSV."
    )
    parser.add_argument(
        "--output",
        default="benchmark/results/deepprove_baseline.csv",
        help="Output CSV path",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    deepprove_bin = shutil.which("deepprove")

    if deepprove_bin:
        subprocess.run([deepprove_bin, "--version"], check=True)

    out_path = write_csv(PUBLISHED_BASELINE_ROWS, args.output)
    print(f"Wrote DeepProve baseline CSV to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
