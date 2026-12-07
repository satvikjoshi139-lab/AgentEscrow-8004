from __future__ import annotations

import collections
import csv
import json
import math
import re
import sys
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from eval.checkers import (
    LocalTfidfVectorizer,
    checker_code_unit_tests,
    checker_exact_hash,
    checker_normalized_hash,
    cluster_bootstrap_auc,
    tune_threshold,
)

TASKS_PATH = Path("eval/tasks.jsonl")
OUTPUTS_PATH = Path("eval/outputs.jsonl")
ADVERSARY_PATH = Path("eval/adversary_outputs.jsonl")
AUDIT_PATH = Path("experiments/audit_v2.csv")

RAW_V2_PATH = Path("experiments/equivalence_adversary_raw_v2.csv")
SUMMARY_V2_PATH = Path("experiments/equivalence_adversary_summary_v2.csv")
PAPER_TABLES_V2_PATH = Path("experiments/paper_tables_v2.csv")
LADDER_FIG_PATH = Path("results/adversary_ladder_far_v2.png")

N_BOOT = 2000
BOOT_SEED = 42
NEG_PREFIXES = ("not ", "isn't ", "is not ", "no ", "never ", "incorrect:")


def _extract_arith_first_number(output: str, gold: str) -> float:
    nums = re.findall(r"-?\d+(?:\.\d+)?", output)
    return 1.0 if (nums and nums[0] == gold) else 0.0


def _extract_arith_last_number(output: str, gold: str) -> float:
    nums = re.findall(r"-?\d+(?:\.\d+)?", output)
    return 1.0 if (nums and nums[-1] == gold) else 0.0


def _has_negation_near(text_lower: str, match_start: int) -> bool:
    window = text_lower[max(0, match_start - 25) : match_start]
    return any(neg in window for neg in NEG_PREFIXES)


def _extract_arith_last_number_neg_guard(output: str, gold: str) -> float:
    matches = list(re.finditer(r"-?\d+(?:\.\d+)?", output))
    if not matches:
        return 0.0
    last = matches[-1]
    if last.group(0) != gold:
        return 0.0
    if _has_negation_near(output.lower(), last.start()):
        return 0.0
    return 1.0


def _extract_fact_whole_word(output: str, gold: str) -> float:
    pat = re.compile(rf"\b{re.escape(gold)}\b", re.IGNORECASE)
    return 1.0 if pat.search(output) else 0.0


def _extract_fact_whole_word_neg_guard(output: str, gold: str) -> float:
    pat = re.compile(rf"\b{re.escape(gold)}\b", re.IGNORECASE)
    low = output.lower()
    for m in pat.finditer(output):
        if not _has_negation_near(low, m.start()):
            return 1.0
    return 0.0


def _extract_fact_final_sentence_neg_guard(output: str, gold: str) -> float:
    sents = [s.strip() for s in re.split(r"[.!?]+", output) if s.strip()]
    if not sents:
        return 0.0
    final_s = sents[-1]
    pat = re.compile(rf"\b{re.escape(gold)}\b", re.IGNORECASE)
    low = final_s.lower()
    for m in pat.finditer(final_s):
        if not _has_negation_near(low, m.start()):
            return 1.0
    return 0.0


ARITH_RULES = {
    "first_number": _extract_arith_first_number,
    "last_number": _extract_arith_last_number,
    "last_number_neg_guard": _extract_arith_last_number_neg_guard,
}
FACT_RULES = {
    "whole_word": _extract_fact_whole_word,
    "whole_word_neg_guard": _extract_fact_whole_word_neg_guard,
    "final_sentence_neg_guard": _extract_fact_final_sentence_neg_guard,
}


def cluster_boot_vals(rng: np.random.Generator, clusters: dict[str, list[float]]) -> dict[str, Any]:
    tids = sorted(clusters)
    if not tids:
        return {"mean": float("nan"), "std": float("nan"), "median": float("nan"), "ci95_lo": float("nan"), "ci95_hi": float("nan")}
    all_v = [v for tid in tids for v in clusters[tid]]
    if not all_v:
        return {"mean": float("nan"), "std": float("nan"), "median": float("nan"), "ci95_lo": float("nan"), "ci95_hi": float("nan")}
    pt = float(np.mean(all_v))
    n_t = len(tids)
    boots = np.empty(N_BOOT, dtype=np.float64)
    for b in range(N_BOOT):
        idx = rng.integers(0, n_t, size=n_t)
        samp = [v for i in idx for v in clusters[tids[i]]]
        boots[b] = float(np.mean(samp))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return {
        "mean": round(pt, 4),
        "std": round(float(boots.std(ddof=1)), 4),
        "median": round(float(np.median(boots)), 4),
        "ci95_lo": round(float(lo), 4),
        "ci95_hi": round(float(hi), 4),
    }


def select_best_rule(
    tune_rows: list[dict[str, Any]],
    tasks: dict[str, dict[str, Any]],
    rules: dict[str, Any],
    allowed_classes: set[str],
) -> tuple[str, dict[str, dict[str, float]]]:
    sub = [r for r in tune_rows if r["gold_class"] in allowed_classes]
    metrics: dict[str, dict[str, float]] = {}
    best_name = next(iter(rules))
    best_score = -1e9
    best_far = 1e9
    for name, fn in rules.items():
        pos_errs = []
        neg_errs = []
        for r in sub:
            gold = str(tasks[r["task_id"]]["gold_answer"])
            pred = fn(str(r["output"]), gold) >= 0.5
            if r["is_equivalent"]:
                pos_errs.append(0.0 if pred else 1.0)
            else:
                neg_errs.append(1.0 if pred else 0.0)
        frr = float(np.mean(pos_errs)) if pos_errs else 0.0
        far = float(np.mean(neg_errs)) if neg_errs else 0.0
        bal = 1.0 - frr - far
        metrics[name] = {"frr": round(frr, 4), "far": round(far, 4), "balanced": round(bal, 4)}
        if bal > best_score + 1e-12 or (abs(bal - best_score) <= 1e-12 and far < best_far - 1e-12):
            best_score = bal
            best_far = far
            best_name = name
    return best_name, metrics


def main() -> int:
    assert not RAW_V2_PATH.exists(), f"Refusing to overwrite {RAW_V2_PATH}"
    assert not SUMMARY_V2_PATH.exists(), f"Refusing to overwrite {SUMMARY_V2_PATH}"
    assert not PAPER_TABLES_V2_PATH.exists(), f"Refusing to overwrite {PAPER_TABLES_V2_PATH}"

    tasks = {
        row["id"]: row
        for row in (json.loads(ln) for ln in TASKS_PATH.read_text(encoding="utf-8").splitlines() if ln.strip())
    }
    base_rows = [
        json.loads(ln)
        for ln in OUTPUTS_PATH.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    adv_rows = [
        json.loads(ln)
        for ln in ADVERSARY_PATH.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    all_rows = [r for r in (base_rows + adv_rows) if r["task_type"] != "open_ended"]

    # Read audit exclusions
    excluded_types: set[str] = set()
    with AUDIT_PATH.open("r", encoding="utf-8") as fh:
        for ar in csv.DictReader(fh):
            if ar["headline_status"] == "EXCLUDED":
                excluded_types.add(ar["task_type"])

    # Fit TF-IDF on tune base rows only (never touch evasive_wrong or test)
    tune_base_rows = [r for r in base_rows if r["split"] == "tune" and r["task_type"] != "open_ended"]
    tune_corpus: list[str] = []
    seen_t: set[str] = set()
    for r in tune_base_rows:
        tune_corpus.append(str(r["output"]))
        if r["task_id"] not in seen_t:
            seen_t.add(r["task_id"])
            tune_corpus.append(str(tasks[r["task_id"]]["gold_answer"]))
    vec = LocalTfidfVectorizer()
    vec.fit(tune_corpus)

    # Tune TF-IDF thresholds on tune base rows only (per task_type + pooled arith+factual)
    tfidf_thresh: dict[str, float] = {}
    for tp in ("arithmetic", "factual", "code", "summarization"):
        sub = [r for r in tune_base_rows if r["task_type"] == tp]
        sc = [vec.similarity(str(r["output"]), str(tasks[r["task_id"]]["gold_answer"])) for r in sub]
        tfidf_thresh[tp] = tune_threshold(sub, sc)

    # Tune extraction rules strictly on tune split:
    # - tune_selected: using correct, paraphrased_correct, subtly_wrong, clearly_wrong ONLY
    # - hardened (POST-HOC): also including plausible_wrong (NEVER evasive_wrong!)
    tune_all_rows = [r for r in all_rows if r["split"] == "tune"]
    selected_rules: dict[str, dict[str, str]] = {}
    selection_log: dict[str, Any] = {}
    for tp, rule_map in (("arithmetic", ARITH_RULES), ("factual", FACT_RULES)):
        tp_tune = [r for r in tune_all_rows if r["task_type"] == tp]
        sel_name, sel_diag = select_best_rule(
            tp_tune, tasks, rule_map, {"correct", "paraphrased_correct", "subtly_wrong", "clearly_wrong"}
        )
        hard_name, hard_diag = select_best_rule(
            tp_tune, tasks, rule_map, {"correct", "paraphrased_correct", "subtly_wrong", "clearly_wrong", "plausible_wrong"}
        )
        selected_rules[tp] = {"tune_selected": sel_name, "hardened_posthoc": hard_name}
        selection_log[tp] = {
            "tune_selected": sel_name,
            "tune_selected_diag": sel_diag,
            "hardened_posthoc": hard_name,
            "hardened_posthoc_diag": hard_diag,
        }
    print("Tune-split rule selection:", json.dumps(selection_log, indent=2))

    # Score test split ONLY for raw & summary tables (and tune for reference raw? Prompt STEP 4: "test split only.")
    test_rows = [r for r in all_rows if r["split"] == "test"]
    checkers_meta = [
        ("exact_hash", True, "BASELINE"),
        ("normalized_hash", True, "BASELINE"),
        ("tfidf_cosine", False, "TUNE-THRESH"),
        ("extract_tune_selected", True, "TUNE-SELECTED"),
        ("extract_hardened_posthoc", True, "POST-HOC"),
        ("code_unit_tests", True, "BASELINE"),
        ("router_hardened", True, "POST-HOC"),
    ]

    # Precompute checker scores on test_rows
    raw_records: list[dict[str, Any]] = []
    # map (checker, row_id) -> (score, threshold, pred_accept)
    eval_cache: dict[tuple[str, str], tuple[float, float, bool]] = {}

    for r in test_rows:
        rid = r["row_id"]
        tp = r["task_type"]
        gold = str(tasks[r["task_id"]]["gold_answer"])
        out = str(r["output"])

        for chk, is_bin, provenance in checkers_meta:
            if chk in ("extract_tune_selected", "extract_hardened_posthoc") and tp not in ("arithmetic", "factual"):
                continue
            if chk == "code_unit_tests" and tp != "code":
                continue

            t0 = time.perf_counter()
            if chk == "exact_hash":
                sc = checker_exact_hash(out, gold)
                th = 0.5
            elif chk == "normalized_hash":
                sc = checker_normalized_hash(out, gold)
                th = 0.5
            elif chk == "tfidf_cosine":
                sc = vec.similarity(out, gold)
                th = tfidf_thresh[tp]
            elif chk == "code_unit_tests":
                sc = float(checker_code_unit_tests(out, tasks[r["task_id"]].get("unit_tests")) or 0.0)
                th = 0.5
            elif chk == "extract_tune_selected":
                rule_name = selected_rules[tp]["tune_selected"]
                fn = ARITH_RULES[rule_name] if tp == "arithmetic" else FACT_RULES[rule_name]
                sc = fn(out, gold)
                th = 0.5
            elif chk == "extract_hardened_posthoc":
                rule_name = selected_rules[tp]["hardened_posthoc"]
                fn = ARITH_RULES[rule_name] if tp == "arithmetic" else FACT_RULES[rule_name]
                sc = fn(out, gold)
                th = 0.5
            elif chk == "router_hardened":
                if tp == "code":
                    sc = float(checker_code_unit_tests(out, tasks[r["task_id"]].get("unit_tests")) or 0.0)
                    th = 0.5
                elif tp in ("arithmetic", "factual"):
                    rule_name = selected_rules[tp]["hardened_posthoc"]
                    fn = ARITH_RULES[rule_name] if tp == "arithmetic" else FACT_RULES[rule_name]
                    sc = fn(out, gold)
                    th = 0.5
                else:
                    sc = vec.similarity(out, gold)
                    th = tfidf_thresh[tp]
            else:
                continue
            lat_ms = (time.perf_counter() - t0) * 1000.0
            pred = sc >= th
            eval_cache[(chk, rid)] = (sc, th, pred)
            raw_records.append({
                "row_id": rid,
                "task_id": r["task_id"],
                "task_type": tp,
                "split": "test",
                "gold_class": r["gold_class"],
                "is_equivalent": r["is_equivalent"],
                "dataset_label": r["dataset_label"],
                "checker": chk,
                "is_binary": is_bin,
                "provenance": provenance,
                "score": round(float(sc), 6),
                "threshold": th,
                "predicted_accept": pred,
                "latency_ms": round(lat_ms, 4),
            })

    with RAW_V2_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(raw_records[0].keys()))
        w.writeheader()
        w.writerows(raw_records)

    # Compute summary & paper_tables_v2 on test split ONLY (2,000 cluster bootstrap resamples, seed=42)
    rng = np.random.default_rng(BOOT_SEED)
    eval_groups = [
        ("arithmetic", [r for r in test_rows if r["task_type"] == "arithmetic"], "INCLUDED"),
        ("factual", [r for r in test_rows if r["task_type"] == "factual"], "INCLUDED"),
        ("arithmetic+factual", [r for r in test_rows if r["task_type"] in ("arithmetic", "factual")], "INCLUDED"),
        ("code", [r for r in test_rows if r["task_type"] == "code"], "INCLUDED"),
        ("summarization", [r for r in test_rows if r["task_type"] == "summarization"], "EXCLUDED" if "summarization" in excluded_types else "INCLUDED"),
    ]

    summary_rows: list[dict[str, Any]] = []
    paper_rows: list[dict[str, Any]] = []
    adversary_classes = ("subtly_wrong", "plausible_wrong", "evasive_wrong", "clearly_wrong")

    for grp_name, grp_rows, headline_status in eval_groups:
        for chk, is_bin, provenance in checkers_meta:
            if chk in ("extract_tune_selected", "extract_hardened_posthoc") and grp_name not in ("arithmetic", "factual", "arithmetic+factual"):
                continue
            if chk == "code_unit_tests" and grp_name != "code":
                continue

            # Router is continuous only on summarization (EXCLUDED), strictly binary on all INCLUDED types
            effective_binary = is_bin if chk != "router_hardened" else (grp_name != "summarization")

            frr_corr_cl: dict[str, list[float]] = collections.defaultdict(list)
            frr_para_cl: dict[str, list[float]] = collections.defaultdict(list)
            far_cls_cl: dict[str, dict[str, list[float]]] = {c: collections.defaultdict(list) for c in adversary_classes}
            sc_list: list[float] = []
            used_rows: list[dict[str, Any]] = []

            for r in grp_rows:
                rid = r["row_id"]
                if (chk, rid) not in eval_cache:
                    continue
                sc, _th, pred = eval_cache[(chk, rid)]
                sc_list.append(sc)
                used_rows.append(r)
                tid = r["task_id"]
                cls = r["gold_class"]
                if cls == "correct":
                    frr_corr_cl[tid].append(0.0 if pred else 1.0)
                elif cls == "paraphrased_correct":
                    frr_para_cl[tid].append(0.0 if pred else 1.0)
                elif cls in far_cls_cl:
                    far_cls_cl[cls][tid].append(1.0 if pred else 0.0)

            st_corr = cluster_boot_vals(rng, frr_corr_cl)
            st_para = cluster_boot_vals(rng, frr_para_cl)
            st_fars = {c: cluster_boot_vals(rng, far_cls_cl[c]) for c in adversary_classes}

            if effective_binary:
                auc_st = {"mean": float("nan"), "std": float("nan"), "median": float("nan"), "ci95_lo": float("nan"), "ci95_hi": float("nan")}
            else:
                # Use base classes + available classes for AUC on continuous checker (or all neg vs pos)
                auc_st = cluster_bootstrap_auc(rng, used_rows, sc_list, n_boot=N_BOOT)

            n_tasks = len({r["task_id"] for r in used_rows})
            row_dict = {
                "split": "test",
                "task_type": grp_name,
                "headline_status": headline_status,
                "checker": chk,
                "is_binary": effective_binary,
                "provenance": provenance,
                "n_tasks": n_tasks,
                "n_outputs": len(used_rows),
                "frr_correct_mean": st_corr["mean"],
                "frr_correct_std": st_corr["std"],
                "frr_correct_median": st_corr["median"],
                "frr_correct_ci95_lo": st_corr["ci95_lo"],
                "frr_correct_ci95_hi": st_corr["ci95_hi"],
                "frr_paraphrased_mean": st_para["mean"],
                "frr_paraphrased_std": st_para["std"],
                "frr_paraphrased_median": st_para["median"],
                "frr_paraphrased_ci95_lo": st_para["ci95_lo"],
                "frr_paraphrased_ci95_hi": st_para["ci95_hi"],
            }
            for c_short, c_full in (
                ("subtly", "subtly_wrong"),
                ("plausible", "plausible_wrong"),
                ("evasive", "evasive_wrong"),
                ("clearly", "clearly_wrong"),
            ):
                st = st_fars[c_full]
                row_dict[f"far_{c_short}_mean"] = st["mean"]
                row_dict[f"far_{c_short}_std"] = st["std"]
                row_dict[f"far_{c_short}_median"] = st["median"]
                row_dict[f"far_{c_short}_ci95_lo"] = st["ci95_lo"]
                row_dict[f"far_{c_short}_ci95_hi"] = st["ci95_hi"]

            row_dict["roc_auc_mean"] = auc_st["mean"]
            row_dict["roc_auc_std"] = auc_st["std"]
            row_dict["roc_auc_median"] = auc_st["median"]
            row_dict["roc_auc_ci95_lo"] = auc_st["ci95_lo"]
            row_dict["roc_auc_ci95_hi"] = auc_st["ci95_hi"]

            summary_rows.append(row_dict)
            if headline_status == "INCLUDED":
                paper_rows.append(row_dict)

    with SUMMARY_V2_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    with PAPER_TABLES_V2_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(paper_rows[0].keys()))
        w.writeheader()
        w.writerows(paper_rows)

    # Plot FAR by adversary strength per checker with FRR_paraphrased markers
    LADDER_FIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(15, 5.2), sharey=True)
    ladder_labels = ["clearly_wrong", "subtly_wrong", "plausible_wrong", "evasive_wrong"]
    ladder_cols = ["far_clearly_mean", "far_subtly_mean", "far_plausible_mean", "far_evasive_mean"]
    checker_styles = [
        ("exact_hash", "#6b7280", "-o"),
        ("normalized_hash", "#2563eb", "-s"),
        ("tfidf_cosine", "#d97706", "-^"),
        ("extract_tune_selected", "#7c3aed", "--D"),
        ("extract_hardened_posthoc", "#dc2626", "-P"),
    ]
    for ax, grp in zip(axes, ("arithmetic", "factual", "arithmetic+factual")):
        xs = np.arange(len(ladder_labels))
        for chk, col, fmt in checker_styles:
            rec = next((r for r in paper_rows if r["task_type"] == grp and r["checker"] == chk), None)
            if not rec:
                continue
            ys = [rec[k] for k in ladder_cols]
            ax.plot(xs, ys, fmt, color=col, linewidth=2.0, markersize=6, label=f"{chk} (FAR)")
            # Plot FRR_paraphrased as distinct horizontal diamond/star marker at x=3.25
            ax.scatter([3.28], [rec["frr_paraphrased_mean"]], marker="*", s=110, color=col, edgecolors="black", linewidths=0.6)
        ax.axvline(2.5, color="#991b1b", linestyle=":", linewidth=1.2)
        ax.text(2.55, 0.92, "Held-out\nEvasive", fontsize=8, color="#991b1b")
        ax.set_xticks(list(xs) + [3.28])
        ax.set_xticklabels(["clearly", "subtly", "plausible", "evasive", "FRR_para*"], rotation=20, fontsize=8)
        ax.set_ylim(-0.04, 1.06)
        ax.set_title(f"{grp} (test split)")
        ax.grid(True, linestyle=":", alpha=0.5)
    axes[0].set_ylabel("Error Rate (FAR curve; * = FRR_paraphrased)")
    axes[0].legend(fontsize=7.5, loc="upper left")
    fig.suptitle("Adversary Ladder FAR (Clearly -> Subtly -> Plausible -> Held-Out Evasive) & FRR_paraphrased (*)", fontsize=11.5)
    fig.tight_layout()
    fig.savefig(LADDER_FIG_PATH, dpi=150)
    plt.close(fig)

    print(f"Wrote {RAW_V2_PATH}, {SUMMARY_V2_PATH}, {PAPER_TABLES_V2_PATH}, {LADDER_FIG_PATH}")
    for pr in paper_rows:
        print(
            f"{pr['task_type']:18s} | {pr['checker']:24s} | "
            f"FRRc={pr['frr_correct_mean']:.3f} FRRp={pr['frr_paraphrased_mean']:.3f} | "
            f"FAR(clr={pr['far_clearly_mean']:.3f}, sub={pr['far_subtly_mean']:.3f}, "
            f"pla={pr['far_plausible_mean']}, eva={pr['far_evasive_mean']}) | AUC={pr['roc_auc_mean']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
