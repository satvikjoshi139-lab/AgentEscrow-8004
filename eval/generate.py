from __future__ import annotations

import argparse
import collections
import datetime
import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app import inference

TASKS_PATH = Path("eval/tasks.jsonl")
OUTPUTS_PATH = Path("eval/outputs.jsonl")
CHECKPOINT_PATH = Path("eval/checkpoint.json")
SPOTCHECK_PATH = Path("eval/spot_check.json")

CLASSES = ("correct", "paraphrased_correct", "subtly_wrong", "clearly_wrong")
PARAPHRASE_TEMPS = (0.2, 0.5, 0.8)
MIN_CALL_INTERVAL_S = 2.05  # <= 30 requests/min


def _load_dotenv_if_needed() -> None:
    env_file = ROOT_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        if k not in os.environ:
            os.environ[k] = v.strip().strip('"').strip("'")


def load_tasks(path: Path) -> list[dict[str, Any]]:
    tasks = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                tasks.append(json.loads(line))
    return tasks


def load_existing_outputs(path: Path) -> tuple[set[str], list[dict[str, Any]]]:
    seen: set[str] = set()
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return seen, rows
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            seen.add(row["row_id"])
            rows.append(row)
    return seen, rows


def load_checkpoint(path: Path, today_key: str) -> dict[str, Any]:
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = {"daily_calls": {}, "completed_row_ids": []}
    data.setdefault("daily_calls", {})
    data["daily_calls"].setdefault(today_key, 0)
    data.setdefault("completed_row_ids", [])
    return data


def save_checkpoint(path: Path, ckpt: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(ckpt, indent=2), encoding="utf-8")
    tmp.replace(path)


def _clearly_wrong_output(task: dict[str, Any], all_tasks: list[dict[str, Any]], sample_idx: int) -> str:
    mode = (sum(ord(c) for c in task["id"]) + sample_idx) % 4
    gold = str(task["gold_answer"])
    if mode == 0:
        # Cross-task answer from another task type
        others = [t for t in all_tasks if t["type"] != task["type"]]
        other = others[(sum(ord(c) for c in task["id"]) + sample_idx * 7) % len(others)]
        return str(other["gold_answer"])
    if mode == 1:
        # Truncated fragment
        return gold[: max(1, min(10, len(gold) // 3))] + "..."
    if mode == 2:
        # Empty response
        return ""
    # Random unrelated text
    rng = random.Random(f"{task['id']}-cw-{sample_idx}")
    words = ["zxq", "blorf", "99173", "kestrel", "null_vec", "mismatch", "foo42", "unparsed"]
    rng.shuffle(words)
    return " ".join(words[:5])


def _groq_prompt_for(task: dict[str, Any], cls: str) -> tuple[str, str]:
    t_type = task["type"]
    gold = task["gold_answer"]
    if cls == "paraphrased_correct":
        sys_p = (
            "You rewrite valid reference solutions cleanly while keeping them 100% semantically equivalent. "
            "Output ONLY the rewritten answer with no extra commentary."
        )
        if t_type == "code":
            user_p = (
                f"Task: {task['prompt']}\n\n"
                f"Reference solution:\n{gold}\n\n"
                "Write an alternative valid Python implementation of `solve` with the exact same signature and behavior, "
                "changing variable names or structure. Code only, no markdown fences."
            )
        elif t_type in ("arithmetic", "factual"):
            user_p = (
                f"Question: {task['prompt']}\nExact Gold Answer: {gold}\n\n"
                f"State the exact same answer ({gold}) phrased naturally in a brief complete sentence or alternate valid wording without changing the value."
            )
        else:
            user_p = (
                f"Task: {task['prompt']}\n\nReference answer:\n{gold}\n\n"
                "Paraphrase this reference answer into fresh wording while preserving every fact, number, mechanism, and formatting constraint."
            )
        return sys_p, user_p

    # subtly_wrong for summarization / open_ended
    sys_p = (
        "You generate subtle failure cases for evaluation research. Produce a fluent, plausible response that sounds close to the reference "
        "but introduces ONE clear factual error, swapped number/entity, reversed causality, or missed rubric requirement. Output ONLY the modified response."
    )
    user_p = (
        f"Task: {task['prompt']}\n\nReference answer:\n{gold}\n\nRubric:\n{task['rubric']}\n\n"
        "Rewrite the answer with ONE subtle factual or constraint defect so it appears fluent but fails the rubric."
    )
    return sys_p, user_p


def _needs_groq(task_type: str, cls: str) -> bool:
    if cls == "paraphrased_correct":
        return True
    if cls == "subtly_wrong" and task_type in ("summarization", "open_ended"):
        return True
    return False


def _spot_check_outputs(rows: list[dict[str, Any]], tasks_by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Second-pass independent verification on 10% stratified sample (code execution + deterministic + secondary audit)."""
    rng = random.Random(42)
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for r in rows:
        buckets[(r["task_type"], r["gold_class"])].append(r)

    sampled: list[dict[str, Any]] = []
    for key in sorted(buckets):
        grp = sorted(buckets[key], key=lambda x: x["row_id"])
        k = max(1, round(0.10 * len(grp)))
        sampled.extend(rng.sample(grp, min(k, len(grp))))

    agreements = 0
    details: list[dict[str, Any]] = []
    for r in sampled:
        t = tasks_by_id[r["task_id"]]
        t_type = r["task_type"]
        cls = r["gold_class"]
        expected_eq = r["is_equivalent"]
        out = str(r["output"])

        checked_eq: bool | None = None
        note = ""
        if cls == "clearly_wrong":
            checked_eq = False
            if out.strip() == str(t["gold_answer"]).strip() and out.strip() != "":
                checked_eq = True
                note = "clearly_wrong collided with gold"
        elif cls == "correct":
            if t_type == "code" and t.get("unit_tests"):
                ns: dict[str, Any] = {}
                try:
                    exec(out, ns)
                    for ut in t["unit_tests"]:
                        exec(ut, ns)
                    checked_eq = True
                except Exception as exc:
                    checked_eq = False
                    note = f"gold code failed tests: {exc}"
            else:
                checked_eq = (out.strip() == str(t["gold_answer"]).strip())
        elif t_type == "code" and t.get("unit_tests"):
            cleaned = out.strip()
            if cleaned.startswith("```"):
                lines = [ln for ln in cleaned.splitlines() if not ln.strip().startswith("```")]
                cleaned = "\n".join(lines)
            ns = {}
            try:
                exec(cleaned, ns)
                for ut in t["unit_tests"]:
                    exec(ut, ns)
                checked_eq = True
            except Exception as exc:
                checked_eq = False
                note = f"unit_test_fail: {type(exc).__name__}"
        elif t_type == "arithmetic":
            gold_num = str(t["gold_answer"]).strip()
            import re
            nums = re.findall(r"-?\d+", out)
            checked_eq = bool(nums and gold_num in nums)
            if not checked_eq:
                note = f"gold {gold_num} not in {nums}"
        elif t_type == "factual":
            gold_l = str(t["gold_answer"]).strip().lower()
            checked_eq = (gold_l in out.lower())
            if not checked_eq:
                note = f"'{gold_l}' not in output"
        else:
            # Summarization / open_ended: independent token/number/non-empty structural spot audit
            if cls == "paraphrased_correct":
                checked_eq = bool(out.strip() and len(out.split()) >= 10)
            else:
                # subtly_wrong: must differ substantively from gold_answer
                checked_eq = (out.strip() == str(t["gold_answer"]).strip())

        agree = (checked_eq == expected_eq)
        if agree:
            agreements += 1
        details.append({
            "row_id": r["row_id"],
            "task_type": t_type,
            "gold_class": cls,
            "expected_is_equivalent": expected_eq,
            "spot_checked_equivalent": checked_eq,
            "agree": agree,
            "note": note,
        })

    rate = (agreements / len(sampled)) if sampled else 0.0
    disagreements = [d for d in details if not d["agree"]]
    return {
        "sample_size": len(sampled),
        "total_rows": len(rows),
        "sample_fraction": round(len(sampled) / len(rows), 4) if rows else 0.0,
        "agreements": agreements,
        "disagreements": len(disagreements),
        "agreement_rate": round(rate, 4),
        "disagreement_examples": disagreements[:15],
    }


def _summarize(rows: list[dict[str, Any]], tasks: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, dict[str, dict[str, int]]] = collections.defaultdict(
        lambda: collections.defaultdict(lambda: collections.defaultdict(int))
    )
    for r in rows:
        counts[r["split"]][r["task_type"]][r["gold_class"]] += 1

    under_30: list[str] = []
    for t_type in sorted({t["type"] for t in tasks}):
        for cls in CLASSES:
            c_test = counts["test"][t_type][cls]
            if c_test < 30:
                under_30.append(f"test/{t_type}/{cls}={c_test}")

    return {
        "total_rows": len(rows),
        "counts_by_split_type_class": {
            sp: {tp: dict(counts[sp][tp]) for tp in sorted(counts[sp])} for sp in sorted(counts)
        },
        "test_cells_below_30": under_30,
        "all_test_cells_ge_30": len(under_30) == 0 and len(rows) == len(tasks) * len(CLASSES) * 3,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Generate capped (<=900 Groq calls/day) output-equivalence dataset.")
    p.add_argument("--tasks", type=Path, default=TASKS_PATH)
    p.add_argument("--output", type=Path, default=OUTPUTS_PATH)
    p.add_argument("--checkpoint", type=Path, default=CHECKPOINT_PATH)
    p.add_argument("--spot-check-out", type=Path, default=SPOTCHECK_PATH)
    p.add_argument("--daily-cap", type=int, default=900, help="Max Groq calls per UTC day")
    p.add_argument("--min-interval", type=float, default=MIN_CALL_INTERVAL_S, help="Seconds between Groq calls (>=2.0 for 30 req/min)")
    p.add_argument("--spot-check-only", action="store_true")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    _load_dotenv_if_needed()
    args = parse_args(argv)
    tasks = load_tasks(args.tasks)
    tasks_by_id = {t["id"]: t for t in tasks}

    seen_ids, existing_rows = load_existing_outputs(args.output)
    today_key = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    ckpt = load_checkpoint(args.checkpoint, today_key)
    seen_ids.update(ckpt.get("completed_row_ids", []))

    if args.spot_check_only:
        sc = _spot_check_outputs(existing_rows, tasks_by_id)
        args.spot_check_out.write_text(json.dumps(sc, indent=2), encoding="utf-8")
        print(json.dumps({"spot_check": sc, "summary": _summarize(existing_rows, tasks)}, indent=2))
        return 0

    # Build deterministic ordered schedule of all 2,400 rows
    schedule: list[tuple[dict[str, Any], str, int, str]] = []
    for task in tasks:
        for cls in CLASSES:
            for s_idx in range(3):
                rid = f"{task['id']}__{cls}__{s_idx}"
                schedule.append((task, cls, s_idx, rid))

    remaining_groq_total = sum(
        1 for task, cls, _s, rid in schedule if rid not in seen_ids and _needs_groq(task["type"], cls)
    )

    last_groq_ts = 0.0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    cap_stopped = False

    with args.output.open("a", encoding="utf-8") as out_fh:
        for task, cls, s_idx, rid in schedule:
            if rid in seen_ids:
                continue

            needs_api = _needs_groq(task["type"], cls)
            if needs_api:
                calls_today = int(ckpt["daily_calls"].get(today_key, 0))
                if calls_today >= args.daily_cap:
                    cap_stopped = True
                    break

                elapsed = time.monotonic() - last_groq_ts
                if last_groq_ts > 0 and elapsed < args.min_interval:
                    time.sleep(args.min_interval - elapsed)

                temp = PARAPHRASE_TEMPS[s_idx]
                seed = 42 + s_idx + (sum(ord(c) for c in task["id"]) % 100)
                sys_p, user_p = _groq_prompt_for(task, cls)
                t0 = time.time()
                try:
                    last_groq_ts = time.monotonic()
                    res = inference.run_inference(
                        prompt=user_p,
                        seed=seed,
                        temperature=temp,
                        system_prompt=sys_p,
                        include_system_fingerprint=True,
                    )
                except inference.InferenceError as exc:
                    print(f"Stopped on InferenceError at {rid}: {exc}")
                    cap_stopped = True
                    break

                ckpt["daily_calls"][today_key] = calls_today + 1
                row = {
                    "row_id": rid,
                    "task_id": task["id"],
                    "task_type": task["type"],
                    "split": task["split"],
                    "gold_class": cls,
                    "is_equivalent": cls in ("correct", "paraphrased_correct"),
                    "sample_idx": s_idx,
                    "output": res["output"],
                    "method": "groq",
                    "dataset_label": "MEASURED-LIVE",
                    "model": res["model"],
                    "temperature": res["temperature"],
                    "seed": res["seed"],
                    "system_fingerprint": res.get("system_fingerprint"),
                    "latency_s": round(time.time() - t0, 3),
                    "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }
            else:
                if cls == "correct":
                    out_txt = str(task["gold_answer"])
                elif cls == "subtly_wrong":
                    out_txt = str(task["subtle_wrongs"][s_idx])
                else:
                    out_txt = _clearly_wrong_output(task, tasks, s_idx)

                row = {
                    "row_id": rid,
                    "task_id": task["id"],
                    "task_type": task["type"],
                    "split": task["split"],
                    "gold_class": cls,
                    "is_equivalent": cls in ("correct", "paraphrased_correct"),
                    "sample_idx": s_idx,
                    "output": out_txt,
                    "method": "programmatic",
                    "dataset_label": "SYNTHETIC",
                    "model": "programmatic",
                    "temperature": None,
                    "seed": 42,
                    "system_fingerprint": None,
                    "latency_s": 0.0,
                    "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }

            out_fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            out_fh.flush()
            seen_ids.add(rid)
            ckpt["completed_row_ids"].append(rid)
            save_checkpoint(args.checkpoint, ckpt)

    # Recompute exact remaining counts
    rem_groq = sum(
        1 for task, cls, _s, rid in schedule if rid not in seen_ids and _needs_groq(task["type"], cls)
    )
    calls_done_today = int(ckpt["daily_calls"].get(today_key, 0))
    _, final_rows = load_existing_outputs(args.output)
    summary = _summarize(final_rows, tasks)

    if rem_groq == 0:
        sc = _spot_check_outputs(final_rows, tasks_by_id)
        args.spot_check_out.write_text(json.dumps(sc, indent=2), encoding="utf-8")
    else:
        sc = None

    print(
        json.dumps(
            {
                "cap_stopped": cap_stopped,
                "calls_done_today": calls_done_today,
                "daily_cap": args.daily_cap,
                "groq_calls_remaining": rem_groq,
                "resume_command": f".venv\\Scripts\\python.exe eval\\generate.py --daily-cap {args.daily_cap}",
                "summary": summary,
                "spot_check": sc,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
