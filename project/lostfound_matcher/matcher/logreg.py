"""Logistic Regression match classifier & ranker (permitted ML algorithm).

Trains a calibrated scikit-learn LogisticRegression pipeline on pairwise similarity
features extracted from lost/found report pairs, using a leak-free query-level
train/test split and hard-negative sampling.

All predictions are probabilities representing *potential leads* for authorised
human verification — never identity confirmation.
"""
from __future__ import annotations

import json
import math
import os
from datetime import datetime, timezone
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .scoring import (
    NEUTRAL,
    _is_missing,
    attribute_similarity,
    jaccard,
    pairs_similarity,
    spatial_similarity,
    temporal_similarity,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MODEL_DIR = os.path.join(ROOT, "models")
DEFAULT_MODEL_PATH = os.path.join(DEFAULT_MODEL_DIR, "logreg_matcher.joblib")
DEFAULT_META_PATH = os.path.join(DEFAULT_MODEL_DIR, "logreg_meta.json")

FEATURE_SPECS: list[dict[str, str]] = [
    {"name": "text_canon", "label": "Normalized Text (TF-IDF)", "desc": "Word similarity after synonym / Roman-Urdu / Urdu normalization."},
    {"name": "text_char", "label": "Typo-Tolerant Text (Char n-gram)", "desc": "Character 3-5 gram cosine similarity for spelling variations."},
    {"name": "entity_pairs", "label": "Colour + Item Pairs", "desc": "Soft match of extracted (colour, item/clothing) pairs."},
    {"name": "entity_colors", "label": "Colour Overlap (Jaccard)", "desc": "Fraction of shared colours mentioned in both reports."},
    {"name": "attr_sim", "label": "Structured Attributes", "desc": "Age & gender (persons) or category & brand (items)."},
    {"name": "spatial_sim", "label": "Location Proximity", "desc": "Exponential decay over Haversine km distance between areas."},
    {"name": "temporal_sim", "label": "Timeline Plausibility", "desc": "Penalizes found-before-lost timestamps and very large gaps."},
    {"name": "same_area", "label": "Exact Same Area", "desc": "1 if both reports occurred in the exact same area/sector."},
    {"name": "color_conflict", "label": "Colour Conflict", "desc": "1 if both reports name colours with zero overlap."},
    {"name": "gender_conflict", "label": "Gender Conflict", "desc": "1 if both person reports specify conflicting genders."},
    {"name": "age_gap_norm", "label": "Normalized Age Gap", "desc": "Absolute age difference divided by 20 (capped at 1.0)."},
]

FEATURE_NAMES = [f["name"] for f in FEATURE_SPECS]
FEATURE_LABEL = {f["name"]: f["label"] for f in FEATURE_SPECS}


def _cosine_to_query(matrix, qi: int, cand) -> np.ndarray:
    q = matrix[qi]
    sims = matrix[cand] @ q.T
    return np.asarray(sims.todense()).ravel() if hasattr(sims, "todense") else np.asarray(sims).ravel()


def extract_pair_features(
    matcher,
    qi: int,
    cand,
    *,
    return_meta: bool = False,
):
    """Compute the 11-element Logistic Regression feature matrix for query qi vs candidates."""
    cand_arr = np.asarray(cand, dtype=int)
    if len(cand_arr) == 0:
        empty = np.zeros((0, len(FEATURE_NAMES)), dtype=np.float64)
        return (empty, [], []) if return_meta else empty

    q = matcher.rows[qi]
    fq = matcher.feats[qi]
    text_canon = _cosine_to_query(matcher.X_canon, qi, cand_arr)
    text_char = _cosine_to_query(matcher.X_char, qi, cand_arr)

    rows = np.zeros((len(cand_arr), len(FEATURE_NAMES)), dtype=np.float64)
    dists: list[Optional[float]] = []
    dts: list[Optional[float]] = []

    q_area = q.get("area")
    q_kind = q["kind"]
    q_status = q["status"]
    q_gender = q.get("gender") if not _is_missing(q.get("gender")) else fq.gender
    q_age = q.get("age") if not _is_missing(q.get("age")) else fq.age

    for idx, ci in enumerate(cand_arr):
        c = matcher.rows[ci]
        fc = matcher.feats[ci]

        ep = pairs_similarity(fq.pairs, fc.pairs)
        ec = jaccard(fq.colors, fc.colors)
        attr = attribute_similarity(q_kind, q, c, fq, fc)

        sp, d = spatial_similarity(q_area, c.get("area"))
        lost, found = (q, c) if q_status == "lost" else (c, q)
        tm, dt = temporal_similarity(lost.get("timestamp"), found.get("timestamp"))

        same_area = 1.0 if (q_area and c.get("area") and str(q_area) == str(c.get("area"))) else 0.0
        color_conflict = 1.0 if (fq.colors and fc.colors and not (fq.colors & fc.colors)) else 0.0

        gender_conflict = 0.0
        age_gap_norm = 0.0
        if q_kind == "person":
            c_gender = c.get("gender") if not _is_missing(c.get("gender")) else fc.gender
            if q_gender and c_gender and str(q_gender) != str(c_gender):
                gender_conflict = 1.0
            c_age = c.get("age") if not _is_missing(c.get("age")) else fc.age
            if not _is_missing(q_age) and not _is_missing(c_age):
                age_gap_norm = min(1.0, abs(float(q_age) - float(c_age)) / 20.0)

        rows[idx, 0] = float(text_canon[idx])
        rows[idx, 1] = float(text_char[idx])
        rows[idx, 2] = float(ep)
        rows[idx, 3] = float(ec)
        rows[idx, 4] = float(attr)
        rows[idx, 5] = float(sp)
        rows[idx, 6] = float(tm)
        rows[idx, 7] = same_area
        rows[idx, 8] = color_conflict
        rows[idx, 9] = gender_conflict
        rows[idx, 10] = age_gap_norm

        if return_meta:
            dists.append(d)
            dts.append(dt)

    if return_meta:
        return rows, dists, dts
    return rows


def _build_pairs_dataset(
    matcher,
    truth: pd.DataFrame,
    audit_entries: Optional[list[dict[str, Any]]] = None,
    neg_per_pos: int = 4,
    seed: int = 42,
):
    """Build labeled (X, y, groups, query_rows, source_counts) with hard + random negatives."""
    rng = np.random.default_rng(seed)
    X_parts: list[np.ndarray] = []
    y_parts: list[int] = []
    groups: list[str] = []
    pos_count = 0
    neg_count = 0
    feedback_pos = 0
    feedback_neg = 0

    for t in truth.itertuples():
        lost_id = getattr(t, "lost_id", None)
        found_id = getattr(t, "found_id", None)
        if lost_id not in matcher.id_to_idx or found_id not in matcher.id_to_idx:
            continue
        qi = matcher.id_to_idx[lost_id]
        pos_ci = matcher.id_to_idx[found_id]
        cand = matcher.candidates(qi)
        wrong = cand[cand != pos_ci]

        # Positive pair
        pos_x = extract_pair_features(matcher, qi, [pos_ci])
        X_parts.append(pos_x)
        y_parts.append(1)
        groups.append(str(lost_id))
        pos_count += 1

        # Negative pairs: mix of hard negatives (high text similarity) and random negatives
        if len(wrong) > 0 and neg_per_pos > 0:
            n_neg = min(neg_per_pos, len(wrong))
            n_hard = n_neg // 2
            n_rand = n_neg - n_hard
            chosen: list[int] = []
            if n_hard > 0:
                tc = _cosine_to_query(matcher.X_canon, qi, wrong)
                top_pool = np.argsort(-tc)[: max(10, n_hard * 4)]
                hard_picks = rng.choice(wrong[top_pool], size=min(n_hard, len(top_pool)), replace=False)
                chosen.extend(int(x) for x in hard_picks)
            remaining = [int(x) for x in wrong if int(x) not in chosen]
            if n_rand > 0 and remaining:
                rand_picks = rng.choice(remaining, size=min(n_rand, len(remaining)), replace=False)
                chosen.extend(int(x) for x in rand_picks)
            if chosen:
                neg_x = extract_pair_features(matcher, qi, chosen)
                X_parts.append(neg_x)
                y_parts.extend([0] * len(chosen))
                groups.extend([str(lost_id)] * len(chosen))
                neg_count += len(chosen)

    # Optionally incorporate authorized human-reviewer feedback from the audit log
    if audit_entries:
        seen_fb: set[tuple[str, str]] = set()
        for entry in audit_entries:
            dec = entry.get("decision")
            if dec not in ("approved_as_lead", "rejected"):
                continue
            qid = entry.get("query_id")
            cid = entry.get("candidate_id")
            if not qid or not cid:
                continue
            if qid not in matcher.id_to_idx or cid not in matcher.id_to_idx:
                continue
            pair_key = tuple(sorted((str(qid), str(cid))))
            if pair_key in seen_fb:
                continue
            seen_fb.add(pair_key)
            qi = matcher.id_to_idx[qid]
            ci = matcher.id_to_idx[cid]
            # Avoid conflicting same-kind/same-status records
            if matcher.rows[qi]["kind"] != matcher.rows[ci]["kind"]:
                continue
            if matcher.rows[qi]["status"] == matcher.rows[ci]["status"]:
                continue
            fx = extract_pair_features(matcher, qi, [ci])
            X_parts.append(fx)
            lbl = 1 if dec == "approved_as_lead" else 0
            y_parts.append(lbl)
            groups.append(f"FB-{qid}")
            if lbl == 1:
                feedback_pos += 1
            else:
                feedback_neg += 1

    if not X_parts:
        raise ValueError("No valid training pairs found for Logistic Regression.")

    X = np.vstack(X_parts)
    y = np.asarray(y_parts, dtype=np.int64)
    g = np.asarray(groups)
    counts = {
        "synthetic_positives": pos_count,
        "synthetic_negatives": neg_count,
        "feedback_positives": feedback_pos,
        "feedback_negatives": feedback_neg,
        "total_pairs": int(len(y)),
    }
    return X, y, g, counts


def _threshold_sweep(y_true: np.ndarray, probs: np.ndarray) -> list[dict[str, Any]]:
    sweep = []
    for t in np.arange(0.20, 0.86, 0.05):
        thr = round(float(t), 2)
        pred = (probs >= thr).astype(int)
        tn, fp, fn, tp = confusion_matrix(y_true, pred, labels=[0, 1]).ravel()
        sweep.append({
            "threshold": thr,
            "accuracy": round(float(accuracy_score(y_true, pred)), 4),
            "precision": round(float(precision_score(y_true, pred, zero_division=0)), 4),
            "recall": round(float(recall_score(y_true, pred, zero_division=0)), 4),
            "f1": round(float(f1_score(y_true, pred, zero_division=0)), 4),
            "tp": int(tp),
            "fp": int(fp),
            "fn": int(fn),
            "tn": int(tn),
        })
    return sweep


def _subsample_roc(y_true: np.ndarray, probs: np.ndarray, max_points: int = 40) -> list[dict[str, float]]:
    fpr, tpr, thresholds = roc_curve(y_true, probs)
    if len(fpr) > max_points:
        idxs = np.linspace(0, len(fpr) - 1, max_points, dtype=int)
        fpr, tpr, thresholds = fpr[idxs], tpr[idxs], thresholds[idxs]
    out = []
    for f, t, th in zip(fpr, tpr, thresholds):
        th_val = 1.0 if math.isinf(float(th)) else max(0.0, min(1.0, float(th)))
        out.append({"fpr": round(float(f), 4), "tpr": round(float(t), 4), "threshold": round(th_val, 3)})
    return out


class LogisticMatchModel:
    """Wrapper around scikit-learn LogisticRegression pipeline + white-box explanation."""

    def __init__(self, pipeline: Pipeline, meta: dict[str, Any]):
        self.pipeline = pipeline
        self.meta = meta
        self.scaler: StandardScaler = pipeline.named_steps["scaler"]
        self.clf: LogisticRegression = pipeline.named_steps["clf"]
        self.feature_names = list(FEATURE_NAMES)
        self.default_threshold = float(meta.get("default_threshold", 0.50))

    # ------------------------------------------------------------------ Prediction
    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        if len(X) == 0:
            return np.zeros(0, dtype=np.float64)
        return self.pipeline.predict_proba(X)[:, 1]

    def explain_matrix(self, X: np.ndarray) -> list[dict[str, Any]]:
        """Return exact white-box probability, logit, and per-feature contributions."""
        if len(X) == 0:
            return []
        Z = self.scaler.transform(X)
        coef = self.clf.coef_[0]
        intercept = float(self.clf.intercept_[0])
        logits = Z @ coef + intercept
        probs = 1.0 / (1.0 + np.exp(-np.clip(logits, -30, 30)))
        results = []
        for row_idx in range(len(X)):
            contribs = []
            for fi, name in enumerate(self.feature_names):
                contribs.append({
                    "feature": name,
                    "label": FEATURE_LABEL[name],
                    "value": round(float(X[row_idx, fi]), 4),
                    "coef": round(float(coef[fi]), 4),
                    "contribution": round(float(Z[row_idx, fi] * coef[fi]), 4),
                })
            # Largest absolute drivers first
            contribs.sort(key=lambda item: -abs(item["contribution"]))
            prob = float(probs[row_idx])
            results.append({
                "probability": round(prob, 4),
                "logit": round(float(logits[row_idx]), 4),
                "intercept": round(intercept, 4),
                "contributions": contribs,
            })
        return results

    def predict_single(self, feature_values: dict[str, float], threshold: Optional[float] = None) -> dict[str, Any]:
        thr = self.default_threshold if threshold is None else float(threshold)
        vec = np.zeros((1, len(self.feature_names)), dtype=np.float64)
        for i, name in enumerate(self.feature_names):
            default_val = NEUTRAL if name in ("entity_pairs", "entity_colors", "attr_sim", "spatial_sim", "temporal_sim") else 0.0
            vec[0, i] = float(feature_values.get(name, default_val))
        exp = self.explain_matrix(vec)[0]
        prob = exp["probability"]
        label = "likely_match" if prob >= thr else ("possible_lead" if prob >= thr * 0.65 else "unlikely")
        exp["threshold"] = thr
        exp["prediction_label"] = label
        exp["equation"] = "P(match) = 1 / (1 + exp(-z)),  z = b + sum(w_i * z_scaled_i)"
        return exp

    def label_for(self, probability: float, threshold: Optional[float] = None) -> str:
        thr = self.default_threshold if threshold is None else float(threshold)
        if probability >= thr:
            return "likely_match"
        if probability >= thr * 0.65:
            return "possible_lead"
        return "unlikely"

    # ------------------------------------------------------------------ Persistence
    def save(self, model_path: str = DEFAULT_MODEL_PATH, meta_path: str = DEFAULT_META_PATH) -> None:
        os.makedirs(os.path.dirname(model_path) or ".", exist_ok=True)
        joblib.dump(self.pipeline, model_path)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(self.meta, f, indent=2)

    @classmethod
    def load(
        cls,
        model_path: str = DEFAULT_MODEL_PATH,
        meta_path: str = DEFAULT_META_PATH,
    ) -> Optional["LogisticMatchModel"]:
        if not (os.path.exists(model_path) and os.path.exists(meta_path)):
            return None
        try:
            pipeline = joblib.load(model_path)
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            return cls(pipeline, meta)
        except Exception:
            return None


def train_logistic_model(
    matcher,
    truth: pd.DataFrame,
    *,
    audit_entries: Optional[list[dict[str, Any]]] = None,
    C: float = 1.0,
    neg_per_pos: int = 4,
    test_size: float = 0.30,
    seed: int = 42,
    save: bool = True,
    model_path: str = DEFAULT_MODEL_PATH,
    meta_path: str = DEFAULT_META_PATH,
) -> LogisticMatchModel:
    """Train LogisticRegression using a leak-free query-grouped train/test split."""
    X, y, groups, counts = _build_pairs_dataset(
        matcher, truth, audit_entries=audit_entries, neg_per_pos=neg_per_pos, seed=seed
    )

    gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
    train_idx, test_idx = next(gss.split(X, y, groups))
    X_train, y_train = X[train_idx], y[train_idx]
    X_test, y_test = X[test_idx], y[test_idx]

    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", LogisticRegression(
            C=float(C),
            max_iter=1000,
            class_weight="balanced",
            random_state=seed,
        )),
    ])
    pipeline.fit(X_train, y_train)

    test_probs = pipeline.predict_proba(X_test)[:, 1]
    test_preds = (test_probs >= 0.50).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_test, test_preds, labels=[0, 1]).ravel()

    # Compute ranking metrics on the held-out test queries (zero leakage)
    test_query_ids = sorted({str(g) for g in groups[test_idx] if not str(g).startswith("FB-")})
    test_truth = truth[truth["lost_id"].astype(str).isin(test_query_ids)]
    ranks_all: list[int] = []
    ranks_item: list[int] = []
    ranks_person: list[int] = []
    for t in test_truth.itertuples():
        if t.lost_id not in matcher.id_to_idx:
            continue
        qi = matcher.id_to_idx[t.lost_id]
        cand = matcher.candidates(qi)
        if len(cand) == 0:
            continue
        Xc = extract_pair_features(matcher, qi, cand)
        sc = pipeline.predict_proba(Xc)[:, 1]
        order = np.argsort(-sc, kind="stable")
        ranked_ids = [matcher.rows[cand[j]]["report_id"] for j in order]
        r = ranked_ids.index(t.found_id) + 1 if t.found_id in ranked_ids else len(ranked_ids) + 1
        ranks_all.append(r)
        if t.kind == "item":
            ranks_item.append(r)
        else:
            ranks_person.append(r)

    def _rank_summary(rs: list[int]) -> dict[str, float]:
        if not rs:
            return {"queries": 0, "Hit@1": 0.0, "Hit@3": 0.0, "Hit@5": 0.0, "Hit@10": 0.0, "MRR": 0.0, "MeanRank": 0.0}
        n = len(rs)
        return {
            "queries": n,
            "Hit@1": round(sum(r <= 1 for r in rs) / n, 4),
            "Hit@3": round(sum(r <= 3 for r in rs) / n, 4),
            "Hit@5": round(sum(r <= 5 for r in rs) / n, 4),
            "Hit@10": round(sum(r <= 10 for r in rs) / n, 4),
            "MRR": round(sum(1.0 / r for r in rs) / n, 4),
            "MeanRank": round(sum(rs) / n, 2),
        }

    scaler: StandardScaler = pipeline.named_steps["scaler"]
    clf: LogisticRegression = pipeline.named_steps["clf"]
    coef_info = []
    for i, spec in enumerate(FEATURE_SPECS):
        w = float(clf.coef_[0][i])
        coef_info.append({
            **spec,
            "coef": round(w, 4),
            "odds_ratio": round(float(math.exp(max(-20.0, min(20.0, w)))), 4),
            "mean": round(float(scaler.mean_[i]), 4),
            "scale": round(float(scaler.scale_[i]), 4),
        })
    coef_info.sort(key=lambda item: -abs(item["coef"]))

    meta: dict[str, Any] = {
        "algorithm": "Logistic Regression",
        "library": "scikit-learn LogisticRegression + StandardScaler",
        "permitted_category": "Machine learning",
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "C": float(C),
        "neg_per_pos": int(neg_per_pos),
        "test_size": float(test_size),
        "seed": int(seed),
        "default_threshold": 0.50,
        "intercept": round(float(clf.intercept_[0]), 4),
        "feature_names": list(FEATURE_NAMES),
        "coefficients": coef_info,
        "dataset": {
            **counts,
            "train_pairs": int(len(train_idx)),
            "test_pairs": int(len(test_idx)),
            "train_queries": int(len({str(g) for g in groups[train_idx]})),
            "test_queries": int(len(test_query_ids)),
            "include_feedback": bool(audit_entries),
        },
        "test_metrics": {
            "accuracy": round(float(accuracy_score(y_test, test_preds)), 4),
            "precision": round(float(precision_score(y_test, test_preds, zero_division=0)), 4),
            "recall": round(float(recall_score(y_test, test_preds, zero_division=0)), 4),
            "f1": round(float(f1_score(y_test, test_preds, zero_division=0)), 4),
            "roc_auc": round(float(roc_auc_score(y_test, test_probs)), 4),
            "log_loss": round(float(log_loss(y_test, np.clip(test_probs, 1e-6, 1 - 1e-6))), 4),
            "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        },
        "test_ranking": {
            "all": _rank_summary(ranks_all),
            "item": _rank_summary(ranks_item),
            "person": _rank_summary(ranks_person),
        },
        "roc_curve": _subsample_roc(y_test, test_probs),
        "threshold_sweep": _threshold_sweep(y_test, test_probs),
    }

    model = LogisticMatchModel(pipeline, meta)
    if save:
        model.save(model_path, meta_path)
    return model


def load_or_train_logistic_model(
    matcher,
    truth_path: Optional[str] = None,
    *,
    model_path: str = DEFAULT_MODEL_PATH,
    meta_path: str = DEFAULT_META_PATH,
) -> Optional[LogisticMatchModel]:
    """Load saved LogisticRegression artifact, or train once from ground_truth.csv if missing."""
    loaded = LogisticMatchModel.load(model_path, meta_path)
    if loaded is not None:
        return loaded
    path = truth_path or os.path.join(ROOT, "data", "ground_truth.csv")
    if not os.path.exists(path):
        return None
    truth = pd.read_csv(path, keep_default_na=False)
    return train_logistic_model(matcher, truth, save=True, model_path=model_path, meta_path=meta_path)
