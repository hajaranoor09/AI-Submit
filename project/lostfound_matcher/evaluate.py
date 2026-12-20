"""Evaluate all matching methods on the synthetic ground truth.

For every lost/missing report that has a true partner, rank all candidate found reports and
measure where the true partner lands.   Metrics: Hit@1/3/5/10 and MRR (higher is better).

Usage:
    python evaluate.py                 # TF-IDF baselines, canonical TF-IDF, hybrid, ablations
    python evaluate.py --embeddings    # also add the optional neural embedding methods
"""
import argparse
import os

import pandas as pd

from matcher import Matcher, DEFAULT_WEIGHTS
from matcher.logreg import train_logistic_model

KS = (1, 3, 5, 10)


def metrics_for(ranks):
    n = len(ranks)
    out = {f"Hit@{k}": sum(r <= k for r in ranks) / n for k in KS}
    p1 = out["Hit@1"]
    p3 = out["Hit@3"] / 3.0
    r3 = out["Hit@3"]
    r5 = out["Hit@5"]
    f1_3 = (2 * p3 * r3 / (p3 + r3)) if (p3 + r3) > 0 else 0.0
    # Top-1 precision paired with top-5 lead recall gives an interpretable system F1-score
    f1_lead = (2 * p1 * r5 / (p1 + r5)) if (p1 + r5) > 0 else 0.0
    out["Precision"] = p1
    out["Recall"] = r5
    out["F1"] = f1_lead
    out["Precision@3"] = p3
    out["Recall@3"] = r3
    out["F1@3"] = f1_3
    out["MRR"] = sum(1.0 / r for r in ranks) / n
    out["MeanRank"] = sum(ranks) / n
    return out


def evaluate(matcher, truth, methods):
    """methods: {name: (method, weights_or_None)}. Returns (summary_df, per_query_df)."""
    per_query, rows = [], []
    for name, (method, weights) in methods.items():
        ranks_by_kind = {"all": [], "item": [], "person": []}
        for t in truth.itertuples():
            qi = matcher.id_to_idx[t.lost_id]
            ranking = matcher.rank_all(qi, method, weights)
            rank = ranking.index(t.found_id) + 1 if t.found_id in ranking else len(ranking) + 1
            ranks_by_kind["all"].append(rank)
            ranks_by_kind[t.kind].append(rank)
            per_query.append({"method": name, "lost_id": t.lost_id, "true_found_id": t.found_id,
                              "kind": t.kind, "tags": t.tags, "true_rank": rank,
                              "top1_id": ranking[0]})
        for kind, ranks in ranks_by_kind.items():
            rows.append({"method": name, "subset": kind, **metrics_for(ranks)})
    return pd.DataFrame(rows), pd.DataFrame(per_query)


def build_methods(include_logreg=True):
    m = {
        "1. TF-IDF raw (baseline)": ("tfidf_raw", None),
        "2. Char n-gram (typo-robust)": ("char_ngram", None),
        "3. TF-IDF + synonym normalisation": ("tfidf_canonical", None),
        "4. Hybrid (weighted sum)": ("hybrid", None),
    }
    if include_logreg:
        m["5. Logistic Regression (proposed ML)"] = ("logreg", None)
    for comp in DEFAULT_WEIGHTS:  # ablations: remove one component at a time
        w = {k: (0.0 if k == comp else v) for k, v in DEFAULT_WEIGHTS.items()}
        m[f"   ablation: hybrid without {comp}"] = ("hybrid", w)
    return m


def save_chart(summary, path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    main = summary[(summary["subset"] == "all") & (~summary["method"].str.contains("ablation"))]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    x = range(len(main))
    w = 0.25
    for off, col in zip((-w, 0, w), ("Hit@1", "Hit@5", "MRR")):
        ax.bar([i + off for i in x], main[col], width=w, label=col)
    ax.set_xticks(list(x))
    ax.set_xticklabels([m.split(". ", 1)[-1] for m in main["method"]], rotation=15, ha="right",
                       fontsize=8)
    ax.set_ylim(0, 1.05)
    ax.set_title("Match ranking quality on synthetic ground truth")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="results")
    args = ap.parse_args()

    reports = pd.read_csv(os.path.join(args.data, "reports.csv"))
    truth = pd.read_csv(os.path.join(args.data, "ground_truth.csv"), keep_default_na=False)
    matcher = Matcher(reports)
    lr_model = train_logistic_model(matcher, truth, save=True)
    matcher.logreg_model = lr_model
    summary, per_query = evaluate(matcher, truth, build_methods(include_logreg=True))

    os.makedirs(args.out, exist_ok=True)
    summary.to_csv(os.path.join(args.out, "metrics.csv"), index=False)
    per_query.to_csv(os.path.join(args.out, "per_query.csv"), index=False)
    proposed = per_query[per_query["method"] == "5. Logistic Regression (proposed ML)"]
    if proposed.empty:
        proposed = per_query[per_query["method"] == "4. Hybrid (weighted sum)"]
    proposed[proposed["true_rank"] > 1].sort_values("true_rank", ascending=False).to_csv(
        os.path.join(args.out, "errors_hybrid.csv"), index=False)
    save_chart(summary, os.path.join(args.out, "metrics.png"))

    pd.set_option("display.width", 200)
    for subset in ("all", "item", "person"):
        print(f"\n=== subset: {subset} ({(truth['kind'] == subset).sum() if subset != 'all' else len(truth)} queries) ===")
        view = summary[summary["subset"] == subset].drop(columns="subset")
        print(view.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    print("\n=== Logistic Regression held-out test set (30% queries) ===")
    tm = lr_model.meta["test_metrics"]
    tr = lr_model.meta["test_ranking"]["all"]
    print(f"Accuracy={tm['accuracy']:.3f}  Precision={tm['precision']:.3f}  Recall={tm['recall']:.3f}  "
          f"F1={tm['f1']:.3f}  ROC-AUC={tm['roc_auc']:.3f}  LogLoss={tm['log_loss']:.3f}")
    print(f"Ranking (n={tr['queries']}): Hit@1={tr['Hit@1']:.3f}  Hit@3={tr['Hit@3']:.3f}  "
          f"Hit@5={tr['Hit@5']:.3f}  MRR={tr['MRR']:.3f}")

    # error analysis: how does the Logistic Regression model do under each noise condition?
    print("\n=== Logistic Regression Hit@3 by noise tag ===")
    tag_rows = []
    for tag in ["roman_urdu", "synonym", "typo", "colour_confusion", "missing_brand", "missing_detail"]:
        sub = proposed[proposed["tags"].str.contains(tag)]
        if len(sub):
            tag_rows.append({"noise tag": tag, "queries": len(sub),
                             "Hit@3": (sub["true_rank"] <= 3).mean()})
    print(pd.DataFrame(tag_rows).to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nSaved metrics.csv, per_query.csv, errors_hybrid.csv, metrics.png to '{args.out}/' "
          f"and trained Logistic Regression model to 'models/'")


if __name__ == "__main__":
    main()
