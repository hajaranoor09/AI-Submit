"""Choose hybrid weights on a separate DEV dataset, then report them on the TEST dataset.

The dev set is generated in memory with a different random seed than data/reports.csv, so the
weights are not tuned on the data used for the final numbers.

Usage:  python tune_weights.py [--dev-seed 7]
"""
import argparse
import itertools

import numpy as np
import pandas as pd

from generate_data import build
from matcher import Matcher, DEFAULT_WEIGHTS


def precompute(matcher, truth):
    """For each true pair: component matrix of all candidates and the index of the true one."""
    cache = []
    for t in truth.itertuples():
        qi = matcher.id_to_idx[t.lost_id]
        cand = matcher.candidates(qi)
        comp = matcher.components(qi, cand)
        ids = [matcher.rows[c]["report_id"] for c in cand]
        mat = np.vstack([comp["text"], comp["entity"], comp["attr"], comp["spatiotemporal"]]).T
        cache.append((mat, ids.index(t.found_id)))
    return cache


def mrr_hit1(cache, w):
    w = np.asarray(w, dtype=float)
    rr, h1 = [], []
    for mat, true_idx in cache:
        s = mat @ w
        rank = 1 + int((s > s[true_idx]).sum())
        rr.append(1.0 / rank)
        h1.append(rank == 1)
    return float(np.mean(rr)), float(np.mean(h1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev-seed", type=int, default=7)
    ap.add_argument("--data", default="data")
    args = ap.parse_args()

    dev_df, dev_truth = build(200, 120, args.dev_seed)
    test_df = pd.read_csv(f"{args.data}/reports.csv")
    test_truth = pd.read_csv(f"{args.data}/ground_truth.csv", keep_default_na=False)
    dev_cache = precompute(Matcher(dev_df), dev_truth)
    test_cache = precompute(Matcher(test_df), test_truth)

    grid = [0.0, 0.1, 0.2, 0.35]
    rows = []
    for t, e, a, s in itertools.product(grid, [0.2, 0.3, 0.4, 0.5], [0.0, 0.1, 0.2], [0.2, 0.3, 0.4, 0.5]):
        tot = t + e + a + s
        w = [t / tot, e / tot, a / tot, s / tot]
        d_mrr, d_h1 = mrr_hit1(dev_cache, w)
        rows.append({"text": w[0], "entity": w[1], "attr": w[2], "spatiotemporal": w[3],
                     "dev_MRR": d_mrr, "dev_Hit@1": d_h1})
    res = pd.DataFrame(rows).sort_values("dev_MRR", ascending=False).head(5).reset_index(drop=True)
    res["test_MRR"], res["test_Hit@1"] = zip(*[mrr_hit1(test_cache, r[:4]) for r in
                                               res[["text", "entity", "attr", "spatiotemporal"]].values])
    cur = [DEFAULT_WEIGHTS[k] for k in ("text", "entity", "attr", "spatiotemporal")]
    print("Current default weights  dev MRR/Hit@1: %.3f / %.3f   test: %.3f / %.3f" %
          (*mrr_hit1(dev_cache, cur), *mrr_hit1(test_cache, cur)))
    print("\nTop 5 weight sets by DEV MRR (test numbers are held out):")
    print(res.to_string(index=False, float_format=lambda v: f"{v:.3f}"))


if __name__ == "__main__":
    main()
