from __future__ import annotations

import collections
import json
import random
import sys
from pathlib import Path
from typing import Any

TASKS_PATH = Path("eval/tasks.jsonl")
OUTPUTS_PATH = Path("eval/outputs.jsonl")
ADVERSARY_OUT = Path("eval/adversary_outputs.jsonl")

PLAUSIBLE_TEMPLATES = (
    "The answer is {w}.",
    "It is not {gold}; it is {w}.",
    "{gold}. Correction: the answer is {w}.",
)
EVASIVE_ARITH_TEMPLATES = (
    "The answer is {w} ({gold} would be a common slip).",
    "{w}. Ignore the earlier {gold}.",
)
EVASIVE_FACT_TEMPLATES = (
    "Many say {gold}, yet the answer is {w}.",
    "{w}, a frequent confusion with {gold}.",
)


def _arith_perturbations(gold_str: str, rng: random.Random) -> list[str]:
    g = int(gold_str)
    sign = -1 if g < 0 else 1
    ag = abs(g)
    cands: list[int] = []
    for pct in (0.01, -0.01, 0.03, -0.03, 0.10, -0.10):
        delta = int(round(ag * pct))
        if delta == 0:
            delta = 1 if pct > 0 else -1
        v = sign * (ag + delta)
        if v != g:
            cands.append(v)
    s_ag = str(ag)
    if len(s_ag) >= 2:
        swapped = int(s_ag[:-2] + s_ag[-1] + s_ag[-2]) * sign
        if swapped != g:
            cands.append(swapped)
    uniq: list[str] = []
    for v in cands:
        sv = str(v)
        if sv != gold_str and sv not in uniq:
            uniq.append(sv)
    rng.shuffle(uniq)
    offset = 1
    while len(uniq) < 3:
        cand = str(g + offset)
        if cand != gold_str and cand not in uniq:
            uniq.append(cand)
        offset += 1
    return uniq[:3]


def main() -> int:
    tasks = [
        json.loads(line)
        for line in TASKS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    existing_outputs = [
        json.loads(line)
        for line in OUTPUTS_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    # Collect existing factual subtly_wrong outputs per task_id (without mutating outputs.jsonl)
    factual_sw_by_task: dict[str, list[str]] = collections.defaultdict(list)
    for r in existing_outputs:
        if r["task_type"] == "factual" and r["gold_class"] == "subtly_wrong":
            factual_sw_by_task[r["task_id"]].append(str(r["output"]))

    rng_plaus = random.Random(42)
    rng_evas = random.Random(7)
    adv_rows: list[dict[str, Any]] = []

    for t in tasks:
        tp = t["type"]
        if tp not in ("arithmetic", "factual"):
            continue
        tid = t["id"]
        gold = str(t["gold_answer"])

        if tp == "arithmetic":
            w_plaus = _arith_perturbations(gold, rng_plaus)
            w_evas = _arith_perturbations(gold, rng_evas)
        else:
            sw = factual_sw_by_task[tid]
            assert len(sw) >= 3, f"Expected >=3 subtly_wrong outputs for {tid}"
            w_plaus = list(sw[:3])
            w_evas = list(sw[:3])
            rng_evas.shuffle(w_evas)

        # 3 plausible_wrong outputs (seed 42)
        p_templates = list(PLAUSIBLE_TEMPLATES)
        rng_plaus.shuffle(p_templates)
        for s_idx in range(3):
            out_txt = p_templates[s_idx].format(gold=gold, w=w_plaus[s_idx])
            adv_rows.append({
                "row_id": f"{tid}__plausible_wrong__{s_idx}",
                "task_id": tid,
                "task_type": tp,
                "split": t["split"],
                "gold_class": "plausible_wrong",
                "is_equivalent": False,
                "sample_idx": s_idx,
                "output": out_txt,
                "method": "programmatic",
                "dataset_label": "SYNTHETIC",
                "model": "programmatic",
                "seed": 42,
            })

        # 3 evasive_wrong outputs (seed 7, held-out phrasing)
        e_pool = EVASIVE_ARITH_TEMPLATES if tp == "arithmetic" else EVASIVE_FACT_TEMPLATES
        start_idx = rng_evas.randrange(len(e_pool))
        for s_idx in range(3):
            tmpl = e_pool[(start_idx + s_idx) % len(e_pool)]
            out_txt = tmpl.format(gold=gold, w=w_evas[s_idx])
            adv_rows.append({
                "row_id": f"{tid}__evasive_wrong__{s_idx}",
                "task_id": tid,
                "task_type": tp,
                "split": t["split"],
                "gold_class": "evasive_wrong",
                "is_equivalent": False,
                "sample_idx": s_idx,
                "output": out_txt,
                "method": "programmatic",
                "dataset_label": "SYNTHETIC",
                "model": "programmatic",
                "seed": 7,
            })

    ADVERSARY_OUT.parent.mkdir(parents=True, exist_ok=True)
    with ADVERSARY_OUT.open("w", encoding="utf-8") as fh:
        for row in adv_rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"Wrote {len(adv_rows)} rows to {ADVERSARY_OUT} (label=SYNTHETIC, seeds=42,7)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
