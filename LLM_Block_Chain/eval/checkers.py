from __future__ import annotations

import collections
import csv
import hashlib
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

TASKS_PATH = Path("eval/tasks.jsonl")
OUTPUTS_PATH = Path("eval/outputs.jsonl")
RAW_OUT_CSV = Path("experiments/equivalence_raw.csv")
SUMMARY_OUT_CSV = Path("experiments/equivalence_summary_v1.csv")
ROC_FIG_PATH = Path("results/equivalence_roc_curves.png")
FAR_FRR_FIG_PATH = Path("results/equivalence_far_frr.png")

SUPPORTED_TYPES = ("arithmetic", "factual", "code", "summarization")


def safe_out_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suf = path.stem, path.suffix
    idx = 1
    while True:
        cand = path.with_name(f"{stem}_v{idx}{suf}")
        if not cand.exists():
            return cand
        idx += 1


def normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def checker_exact_hash(output: str, gold: str) -> float:
    h_out = hashlib.sha256(output.encode("utf-8")).hexdigest()
    h_gold = hashlib.sha256(gold.encode("utf-8")).hexdigest()
    return 1.0 if h_out == h_gold else 0.0


def checker_normalized_hash(output: str, gold: str) -> float:
    h_out = hashlib.sha256(normalize_text(output).encode("utf-8")).hexdigest()
    h_gold = hashlib.sha256(normalize_text(gold).encode("utf-8")).hexdigest()
    return 1.0 if h_out == h_gold else 0.0


class LocalTfidfVectorizer:
    """Pure-NumPy word (1-2 gram) + char (3-gram) TF-IDF fitted strictly on tune split."""

    def __init__(self) -> None:
        self.vocab: dict[str, int] = {}
        self.idf: np.ndarray | None = None

    @staticmethod
    def _tokens(text: str) -> list[str]:
        norm = normalize_text(text)
        if not norm:
            return []
        words = norm.split()
        feats = [f"w:{w}" for w in words]
        feats.extend(f"b:{words[i]}_{words[i+1]}" for i in range(len(words) - 1))
        padded = f" {norm} "
        feats.extend(f"c:{padded[i:i+3]}" for i in range(max(0, len(padded) - 2)))
        return feats

    def fit(self, corpus: list[str]) -> None:
        df: collections.Counter[str] = collections.Counter()
        for doc in corpus:
            for tok in set(self._tokens(doc)):
                df[tok] += 1
        n_docs = max(1, len(corpus))
        self.vocab = {tok: idx for idx, tok in enumerate(sorted(df))}
        self.idf = np.array(
            [math.log((1.0 + n_docs) / (1.0 + df[tok])) + 1.0 for tok in sorted(df)],
            dtype=np.float64,
        )

    def similarity(self, text_a: str, text_b: str) -> float:
        assert self.idf is not None
        ta = self._tokens(text_a)
        tb = self._tokens(text_b)
        if not ta or not tb:
            return 0.0
        ca = collections.Counter(ta)
        cb = collections.Counter(tb)
        va: dict[int, float] = {}
        vb: dict[int, float] = {}
        for tok, cnt in ca.items():
            idx = self.vocab.get(tok)
            if idx is not None:
                va[idx] = (1.0 + math.log(cnt)) * float(self.idf[idx])
        for tok, cnt in cb.items():
            idx = self.vocab.get(tok)
            if idx is not None:
                vb[idx] = (1.0 + math.log(cnt)) * float(self.idf[idx])
        if not va or not vb:
            return 0.0
        na = math.sqrt(sum(v * v for v in va.values()))
        nb = math.sqrt(sum(v * v for v in vb.values()))
        if na == 0.0 or nb == 0.0:
            return 0.0
        dot = sum(val * vb.get(idx, 0.0) for idx, val in va.items())
        return max(0.0, min(1.0, dot / (na * nb)))


def checker_code_unit_tests(output: str, unit_tests: list[str] | None) -> float | None:
    if not unit_tests:
        return None
    cleaned = output.strip()
    if not cleaned:
        return 0.0
    if cleaned.startswith("```"):
        lines = [ln for ln in cleaned.splitlines() if not ln.strip().startswith("```")]
        cleaned = "\n".join(lines)
    ns: dict[str, Any] = {}
    try:
        exec(compile(cleaned, "<candidate>", "exec"), ns)
        for ut in unit_tests:
            exec(compile(ut, "<unit_test>", "exec"), ns)
        return 1.0
    except Exception:
        return 0.0


def roc_points_and_auc(y_true: np.ndarray, y_score: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    if len(np.unique(y_true)) < 2:
        return np.array([0.0, 1.0]), np.array([0.0, 1.0]), float("nan")
    order = np.argsort(-y_score, kind="mergesort")
    y_sorted = y_true[order]
    s_sorted = y_score[order]
    distinct_idx = np.where(np.diff(s_sorted))[0]
    thresh_idx = np.r_[distinct_idx, y_sorted.size - 1]
    tps = np.cumsum(y_sorted)[thresh_idx]
    fps = (1 + thresh_idx) - tps
    tps = np.r_[0, tps]
    fps = np.r_[0, fps]
    pos = max(1, int(y_true.sum()))
    neg = max(1, int((1 - y_true).sum()))
    fpr = fps / neg
    tpr = tps / pos
    auc = float(np.trapezoid(tpr, fpr))
    return fpr, tpr, auc


def tune_threshold(rows: list[dict[str, Any]], scores: list[float]) -> float:
    """Select threshold on tune split maximizing balanced accuracy (1 - FRR - FAR), tie-breaking lower FAR."""
    cands = sorted(set([round(x, 4) for x in np.linspace(0.05, 0.95, 37)] + [round(s, 4) for s in scores]))
    best_t = 0.5
    best_j = -1e9
    best_far = 1e9
    for t in cands:
        pos_rej = [1.0 if s < t else 0.0 for r, s in zip(rows, scores) if r["is_equivalent"]]
        neg_acc = [1.0 if s >= t else 0.0 for r, s in zip(rows, scores) if not r["is_equivalent"]]
        frr = float(np.mean(pos_rej)) if pos_rej else 0.0
        far = float(np.mean(neg_acc)) if neg_acc else 0.0
        j = (1.0 - frr) - far
        if j > best_j + 1e-12 or (abs(j - best_j) <= 1e-12 and far < best_far):
            best_j = j
            best_far = far
            best_t = float(t)
    return best_t


def cluster_bootstrap_rate(
    rng: np.random.Generator,
    task_clusters: dict[str, list[float]],
    n_boot: int = 1000,
) -> dict[str, float]:
    tids = sorted(task_clusters)
    if not tids:
        return {"mean": float("nan"), "std": float("nan"), "median": float("nan"), "ci95_lo": float("nan"), "ci95_hi": float("nan")}
    all_vals = [v for tid in tids for v in task_clusters[tid]]
    point_mean = float(np.mean(all_vals)) if all_vals else float("nan")
    n_t = len(tids)
    boot_vals = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        picked = rng.integers(0, n_t, size=n_t)
        sample = [v for idx in picked for v in task_clusters[tids[idx]]]
        boot_vals[b] = float(np.mean(sample)) if sample else float("nan")
    lo, hi = np.nanpercentile(boot_vals, [2.5, 97.5])
    return {
        "mean": round(point_mean, 4),
        "std": round(float(np.nanstd(boot_vals, ddof=1)), 4),
        "median": round(float(np.nanmedian(boot_vals)), 4),
        "ci95_lo": round(float(lo), 4),
        "ci95_hi": round(float(hi), 4),
    }


def cluster_bootstrap_auc(
    rng: np.random.Generator,
    rows: list[dict[str, Any]],
    scores: list[float],
    n_boot: int = 1000,
) -> dict[str, float]:
    by_task: dict[str, tuple[list[int], list[float]]] = collections.defaultdict(lambda: ([], []))
    for r, sc in zip(rows, scores):
        ys, ss = by_task[r["task_id"]]
        ys.append(1 if r["is_equivalent"] else 0)
        ss.append(sc)
    tids = sorted(by_task)
    y_all = np.array([y for tid in tids for y in by_task[tid][0]], dtype=np.int64)
    s_all = np.array([s for tid in tids for s in by_task[tid][1]], dtype=np.float64)
    _, _, point_auc = roc_points_and_auc(y_all, s_all)

    boot_aucs: list[float] = []
    n_t = len(tids)
    for _ in range(n_boot):
        picked = rng.integers(0, n_t, size=n_t)
        yb = np.array([y for idx in picked for y in by_task[tids[idx]][0]], dtype=np.int64)
        sb = np.array([s for idx in picked for s in by_task[tids[idx]][1]], dtype=np.float64)
        _, _, a = roc_points_and_auc(yb, sb)
        if not math.isnan(a):
            boot_aucs.append(a)
    if not boot_aucs:
        return {"mean": float("nan"), "std": float("nan"), "median": float("nan"), "ci95_lo": float("nan"), "ci95_hi": float("nan")}
    arr = np.array(boot_aucs)
    lo, hi = np.percentile(arr, [2.5, 97.5])
    return {
        "mean": round(point_auc, 4),
        "std": round(float(arr.std(ddof=1)), 4),
        "median": round(float(np.median(arr)), 4),
        "ci95_lo": round(float(lo), 4),
        "ci95_hi": round(float(hi), 4),
    }


def main() -> int:
    tasks = {
        row["id"]: row
        for row in (json.loads(ln) for ln in TASKS_PATH.read_text(encoding="utf-8").splitlines() if ln.strip())
    }
    raw_outputs = [
        json.loads(ln)
        for ln in OUTPUTS_PATH.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    rows = [r for r in raw_outputs if r["task_type"] in SUPPORTED_TYPES]

    # Fit TF-IDF strictly on tune split
    tune_rows = [r for r in rows if r["split"] == "tune"]
    tune_corpus: list[str] = []
    seen_tune_tasks: set[str] = set()
    for r in tune_rows:
        tune_corpus.append(str(r["output"]))
        if r["task_id"] not in seen_tune_tasks:
            seen_tune_tasks.add(r["task_id"])
            tune_corpus.append(str(tasks[r["task_id"]]["gold_answer"]))
    vec = LocalTfidfVectorizer()
    vec.fit(tune_corpus)

    # Score all rows (tune + test) with each checker & measure latency
    checkers = ("exact_hash", "normalized_hash", "tfidf_cosine", "code_unit_tests")
    scores_by_checker: dict[str, dict[str, float | None]] = {c: {} for c in checkers}
    lat_ms_by_checker: dict[str, dict[str, float | None]] = {c: {} for c in checkers}

    for r in rows:
        rid = r["row_id"]
        t = tasks[r["task_id"]]
        gold = str(t["gold_answer"])
        out = str(r["output"])

        t0 = time.perf_counter()
        s_ex = checker_exact_hash(out, gold)
        lat_ms_by_checker["exact_hash"][rid] = (time.perf_counter() - t0) * 1000.0
        scores_by_checker["exact_hash"][rid] = s_ex

        t0 = time.perf_counter()
        s_nm = checker_normalized_hash(out, gold)
        lat_ms_by_checker["normalized_hash"][rid] = (time.perf_counter() - t0) * 1000.0
        scores_by_checker["normalized_hash"][rid] = s_nm

        t0 = time.perf_counter()
        s_tf = vec.similarity(out, gold)
        lat_ms_by_checker["tfidf_cosine"][rid] = (time.perf_counter() - t0) * 1000.0
        scores_by_checker["tfidf_cosine"][rid] = s_tf

        if r["task_type"] == "code":
            t0 = time.perf_counter()
            s_cd = checker_code_unit_tests(out, t.get("unit_tests"))
            lat_ms_by_checker["code_unit_tests"][rid] = (time.perf_counter() - t0) * 1000.0
            scores_by_checker["code_unit_tests"][rid] = s_cd
        else:
            lat_ms_by_checker["code_unit_tests"][rid] = None
            scores_by_checker["code_unit_tests"][rid] = None

    # Tune thresholds strictly on tune split (per task_type for tfidf_cosine; 0.5 fixed for binary checkers)
    thresholds: dict[tuple[str, str], float] = {}
    for tp in SUPPORTED_TYPES:
        thresholds[("exact_hash", tp)] = 0.5
        thresholds[("normalized_hash", tp)] = 0.5
        sub_tune = [r for r in tune_rows if r["task_type"] == tp]
        sub_scores = [float(scores_by_checker["tfidf_cosine"][r["row_id"]]) for r in sub_tune]
        thresholds[("tfidf_cosine", tp)] = tune_threshold(sub_tune, sub_scores)
        if tp == "code":
            thresholds[("code_unit_tests", tp)] = 0.5

    # Write equivalence_raw.csv (non-overwriting)
    raw_csv_path = safe_out_path(RAW_OUT_CSV)
    raw_csv_path.parent.mkdir(parents=True, exist_ok=True)
    raw_fieldnames = [
        "row_id", "task_id", "task_type", "split", "gold_class", "is_equivalent",
        "method", "dataset_label", "checker", "score", "threshold_used", "predicted_accept",
        "latency_ms", "api_calls",
    ]
    with raw_csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=raw_fieldnames)
        w.writeheader()
        for r in rows:
            rid = r["row_id"]
            tp = r["task_type"]
            for chk in checkers:
                sc = scores_by_checker[chk][rid]
                if sc is None:
                    continue
                th = thresholds[(chk, tp)]
                w.writerow({
                    "row_id": rid,
                    "task_id": r["task_id"],
                    "task_type": tp,
                    "split": r["split"],
                    "gold_class": r["gold_class"],
                    "is_equivalent": r["is_equivalent"],
                    "method": r["method"],
                    "dataset_label": r["dataset_label"],
                    "checker": chk,
                    "score": round(float(sc), 6),
                    "threshold_used": th,
                    "predicted_accept": float(sc) >= th,
                    "latency_ms": round(float(lat_ms_by_checker[chk][rid] or 0.0), 4),
                    "api_calls": 0,
                })

    # Evaluate on held-out test split with task-cluster bootstrap (1,000 resamples, seed=42)
    test_rows = [r for r in rows if r["split"] == "test"]
    rng = np.random.default_rng(42)
    summary_rows: list[dict[str, Any]] = []

    for tp in SUPPORTED_TYPES:
        tp_test = [r for r in test_rows if r["task_type"] == tp]
        for chk in checkers:
            if chk == "code_unit_tests" and tp != "code":
                continue
            th = thresholds[(chk, tp)]
            sc_list = [float(scores_by_checker[chk][r["row_id"]]) for r in tp_test]
            lat_list = np.array([float(lat_ms_by_checker[chk][r["row_id"]] or 0.0) for r in tp_test])

            frr_clusters: dict[str, list[float]] = collections.defaultdict(list)
            frr_corr_clusters: dict[str, list[float]] = collections.defaultdict(list)
            frr_para_clusters: dict[str, list[float]] = collections.defaultdict(list)
            far_all_clusters: dict[str, list[float]] = collections.defaultdict(list)
            far_sub_clusters: dict[str, list[float]] = collections.defaultdict(list)
            far_clr_clusters: dict[str, list[float]] = collections.defaultdict(list)

            for r, sc in zip(tp_test, sc_list):
                tid = r["task_id"]
                pred = sc >= th
                cls = r["gold_class"]
                if r["is_equivalent"]:
                    err = 0.0 if pred else 1.0
                    frr_clusters[tid].append(err)
                    if cls == "correct":
                        frr_corr_clusters[tid].append(err)
                    else:
                        frr_para_clusters[tid].append(err)
                else:
                    err = 1.0 if pred else 0.0
                    far_all_clusters[tid].append(err)
                    if cls == "subtly_wrong":
                        far_sub_clusters[tid].append(err)
                    else:
                        far_clr_clusters[tid].append(err)

            frr_st = cluster_bootstrap_rate(rng, frr_clusters)
            frr_c_st = cluster_bootstrap_rate(rng, frr_corr_clusters)
            frr_p_st = cluster_bootstrap_rate(rng, frr_para_clusters)
            far_st = cluster_bootstrap_rate(rng, far_all_clusters)
            fsub_st = cluster_bootstrap_rate(rng, far_sub_clusters)
            fclr_st = cluster_bootstrap_rate(rng, far_clr_clusters)
            auc_st = cluster_bootstrap_auc(rng, tp_test, sc_list)

            lat_clusters: dict[str, list[float]] = collections.defaultdict(list)
            for r in tp_test:
                lat_clusters[r["task_id"]].append(float(lat_ms_by_checker[chk][r["row_id"]] or 0.0))
            lat_st = cluster_bootstrap_rate(rng, lat_clusters)

            summary_rows.append({
                "split": "test",
                "task_type": tp,
                "checker": chk,
                "threshold_tuned_on_tune": th,
                "n_tasks": len({r["task_id"] for r in tp_test}),
                "n_outputs": len(tp_test),
                "n_pos": sum(1 for r in tp_test if r["is_equivalent"]),
                "n_neg": sum(1 for r in tp_test if not r["is_equivalent"]),
                "n_subtly_wrong": sum(1 for r in tp_test if r["gold_class"] == "subtly_wrong"),
                "n_clearly_wrong": sum(1 for r in tp_test if r["gold_class"] == "clearly_wrong"),
                "frr_mean": frr_st["mean"], "frr_std": frr_st["std"], "frr_median": frr_st["median"],
                "frr_ci95_lo": frr_st["ci95_lo"], "frr_ci95_hi": frr_st["ci95_hi"],
                "frr_correct_mean": frr_c_st["mean"],
                "frr_paraphrased_mean": frr_p_st["mean"],
                "far_all_mean": far_st["mean"], "far_all_std": far_st["std"], "far_all_median": far_st["median"],
                "far_all_ci95_lo": far_st["ci95_lo"], "far_all_ci95_hi": far_st["ci95_hi"],
                "far_subtly_mean": fsub_st["mean"], "far_subtly_std": fsub_st["std"], "far_subtly_median": fsub_st["median"],
                "far_subtly_ci95_lo": fsub_st["ci95_lo"], "far_subtly_ci95_hi": fsub_st["ci95_hi"],
                "far_clearly_mean": fclr_st["mean"], "far_clearly_std": fclr_st["std"], "far_clearly_median": fclr_st["median"],
                "far_clearly_ci95_lo": fclr_st["ci95_lo"], "far_clearly_ci95_hi": fclr_st["ci95_hi"],
                "roc_auc_mean": auc_st["mean"], "roc_auc_std": auc_st["std"], "roc_auc_median": auc_st["median"],
                "roc_auc_ci95_lo": auc_st["ci95_lo"], "roc_auc_ci95_hi": auc_st["ci95_hi"],
                "api_calls_per_check": 0,
                "latency_ms_mean": round(float(lat_list.mean()), 4),
                "latency_ms_std": round(float(lat_list.std(ddof=1)), 4),
                "latency_ms_median": round(float(np.median(lat_list)), 4),
                "latency_ms_ci95_lo": lat_st["ci95_lo"],
                "latency_ms_ci95_hi": lat_st["ci95_hi"],
            })

    sum_csv_path = safe_out_path(SUMMARY_OUT_CSV)
    with sum_csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary_rows[0].keys()))
        w.writeheader()
        w.writerows(summary_rows)

    # Plot 1: ROC Curves (2x2 across arithmetic, factual, code, summarization)
    ROC_FIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(2, 2, figsize=(11, 9))
    colors = {
        "exact_hash": "#6b7280",
        "normalized_hash": "#2563eb",
        "tfidf_cosine": "#d97706",
        "code_unit_tests": "#059669",
    }
    for ax, tp in zip(axes.flat, SUPPORTED_TYPES):
        tp_test = [r for r in test_rows if r["task_type"] == tp]
        y_true = np.array([1 if r["is_equivalent"] else 0 for r in tp_test], dtype=np.int64)
        for chk in checkers:
            if chk == "code_unit_tests" and tp != "code":
                continue
            sc = np.array([float(scores_by_checker[chk][r["row_id"]]) for r in tp_test], dtype=np.float64)
            fpr, tpr, auc = roc_points_and_auc(y_true, sc)
            ax.plot(fpr, tpr, label=f"{chk} (AUC={auc:.3f})", color=colors[chk], linewidth=2.0)
        ax.plot([0, 1], [0, 1], "--", color="#9ca3af", linewidth=1.0)
        ax.set_title(f"{tp} (held-out test, n={len(tp_test)})")
        ax.set_xlabel("False Accept Rate (FAR)")
        ax.set_ylabel("True Accept Rate (1 - FRR)")
        ax.legend(fontsize=8, loc="lower right")
        ax.grid(True, linestyle=":", alpha=0.5)
    fig.suptitle("Output-Equivalence ROC Curves on Held-Out Test Split (Local Checkers Only)", fontsize=12)
    fig.tight_layout()
    fig.savefig(ROC_FIG_PATH, dpi=150)
    plt.close(fig)

    # Plot 2: FRR vs FAR_subtly_wrong vs FAR_clearly_wrong across task types
    fig2, axes2 = plt.subplots(2, 2, figsize=(12, 9))
    for ax, tp in zip(axes2.flat, SUPPORTED_TYPES):
        sub = [sr for sr in summary_rows if sr["task_type"] == tp]
        x = np.arange(len(sub))
        w_bar = 0.25
        frr_y = [sr["frr_mean"] for sr in sub]
        fsub_y = [sr["far_subtly_mean"] for sr in sub]
        fclr_y = [sr["far_clearly_mean"] for sr in sub]
        ax.bar(x - w_bar, frr_y, width=w_bar, label="FRR (correct+para rejected)", color="#3b82f6")
        ax.bar(x, fsub_y, width=w_bar, label="FAR (subtly_wrong accepted)", color="#ef4444")
        ax.bar(x + w_bar, fclr_y, width=w_bar, label="FAR (clearly_wrong accepted)", color="#f59e0b")
        ax.set_xticks(x)
        ax.set_xticklabels([sr["checker"] for sr in sub], rotation=15, fontsize=8)
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("Error Rate")
        ax.set_title(f"{tp} (n_tasks={sub[0]['n_tasks']}, n_outputs={sub[0]['n_outputs']})")
        ax.grid(axis="y", linestyle=":", alpha=0.5)
        ax.legend(fontsize=7.5)
    fig2.suptitle("Held-Out FRR vs FAR (Subtle & Clear Errors) Across Local Checkers", fontsize=12)
    fig2.tight_layout()
    fig2.savefig(FAR_FRR_FIG_PATH, dpi=150)
    plt.close(fig2)

    print(f"Wrote raw={raw_csv_path}, summary={sum_csv_path}, figs=({ROC_FIG_PATH}, {FAR_FRR_FIG_PATH})")
    for sr in summary_rows:
        print(
            f"{sr['task_type']:13s} | {sr['checker']:15s} | th={sr['threshold_tuned_on_tune']:.3f} | "
            f"FRR={sr['frr_mean']:.3f} [{sr['frr_ci95_lo']:.3f},{sr['frr_ci95_hi']:.3f}] "
            f"(para={sr['frr_paraphrased_mean']:.3f}) | "
            f"FAR_sub={sr['far_subtly_mean']:.3f} [{sr['far_subtly_ci95_lo']:.3f},{sr['far_subtly_ci95_hi']:.3f}] | "
            f"FAR_clr={sr['far_clearly_mean']:.3f} | AUC={sr['roc_auc_mean']:.3f} [{sr['roc_auc_ci95_lo']:.3f},{sr['roc_auc_ci95_hi']:.3f}] | "
            f"lat_ms={sr['latency_ms_mean']:.3f}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
