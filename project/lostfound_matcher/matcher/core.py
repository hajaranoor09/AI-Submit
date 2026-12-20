"""The matcher: indexes reports and ranks candidate matches for a query report.

Methods (used for the baseline-vs-improved comparison):
  tfidf_raw        word TF-IDF on the raw text                       (baseline)
  char_ngram       character n-gram TF-IDF on raw text               (typo-robust baseline)
  tfidf_canonical  word TF-IDF after synonym / Roman-Urdu normalising
  hybrid           weighted sum of text + entity + attr + place/time (handcrafted)
  logreg           Logistic Regression ML probability ranker         (permitted ML model)

IMPORTANT: output is a ranked list of *leads* for authorised human review. It never confirms
that two reports concern the same person.
"""
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from .features import extract
from .lexicon import STOPWORDS
from .logreg import extract_pair_features
from .preprocess import canonical_text
from .privacy import mask_pii
from .scoring import (attribute_similarity, entity_similarity, item_sim, spatiotemporal_similarity)

# Chosen with tune_weights.py on a separate dev dataset (seed 7), not on data/reports.csv.
DEFAULT_WEIGHTS = {"text": 0.20, "entity": 0.30, "attr": 0.20, "spatiotemporal": 0.30}
METHODS = ["tfidf_raw", "char_ngram", "tfidf_canonical", "hybrid", "logreg"]
DEFAULT_METHOD = "logreg"
REQUIRED_COLUMNS = ["report_id", "kind", "status", "description"]


def _cosine_to_query(matrix, qi, cand):
    """Cosine similarity between row qi and rows `cand` (rows are L2-normalised)."""
    q = matrix[qi]
    sims = matrix[cand] @ q.T
    return np.asarray(sims.todense()).ravel() if hasattr(sims, "todense") else np.asarray(sims).ravel()


class Matcher:
    def __init__(self, reports: pd.DataFrame, weights=None, embedder=None, logreg_model=None):
        missing = [c for c in REQUIRED_COLUMNS if c not in reports.columns]
        if missing:
            raise ValueError(f"reports is missing columns: {missing}")
        self.df = reports.reset_index(drop=True).copy()
        for col in ("category", "brand", "age", "gender", "area", "timestamp"):
            if col not in self.df.columns:
                self.df[col] = None
        self.df["timestamp"] = pd.to_datetime(self.df["timestamp"], errors="coerce")
        # Privacy: scrub phone / CNIC / e-mail BEFORE anything is indexed or displayed.
        self.df["clean"] = self.df["description"].map(mask_pii)
        self.df["canon"] = self.df["clean"].map(canonical_text)
        self.weights = dict(DEFAULT_WEIGHTS if weights is None else weights)
        self.id_to_idx = {rid: i for i, rid in enumerate(self.df["report_id"])}
        self.feats = [extract(t) for t in self.df["clean"]]
        self.rows = self.df.to_dict("records")

        self._raw = TfidfVectorizer(stop_words="english", sublinear_tf=True)
        self.X_raw = self._raw.fit_transform(self.df["clean"])
        self._char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True,
                                     lowercase=True)
        self.X_char = self._char.fit_transform(self.df["clean"])
        self._canon = TfidfVectorizer(sublinear_tf=True, stop_words=sorted(STOPWORDS))
        self.X_canon = self._canon.fit_transform(self.df["canon"])
        self.embedder = embedder
        self.E = embedder.encode(self.df["clean"]) if embedder is not None else None
        self.logreg_model = logreg_model

    # ------------------------------------------------------------------ candidates
    def candidates(self, qi):
        """Opposite status (lost <-> found), same kind (item <-> item, person <-> person)."""
        q = self.rows[qi]
        mask = (self.df["kind"] == q["kind"]) & (self.df["status"] != q["status"])
        return np.flatnonzero(mask.values)

    # ------------------------------------------------------------------ scoring
    def components(self, qi, cand):
        """Component scores (text/entity/attr/spatiotemporal) for each candidate + evidence."""
        q, fq = self.rows[qi], self.feats[qi]
        text_canon = _cosine_to_query(self.X_canon, qi, cand)
        text_char = _cosine_to_query(self.X_char, qi, cand)
        text = 0.5 * text_canon + 0.5 * text_char
        if self.E is not None:
            text = 0.5 * text + 0.5 * np.clip(self.E[cand] @ self.E[qi], 0, 1)
        ent, attr, st, dist, dt = [], [], [], [], []
        for ci in cand:
            c, fc = self.rows[ci], self.feats[ci]
            ent.append(entity_similarity(fq, fc))
            attr.append(attribute_similarity(q["kind"], q, c, fq, fc))
            lost, found = (q, c) if q["status"] == "lost" else (c, q)
            s, d, t = spatiotemporal_similarity(q["area"], c["area"], lost["timestamp"],
                                                found["timestamp"])
            st.append(s)
            dist.append(d)
            dt.append(t)
        return {"text": text, "entity": np.array(ent), "attr": np.array(attr),
                "spatiotemporal": np.array(st), "dist_km": dist, "dt_hours": dt,
                "text_canon": text_canon, "text_char": text_char}

    def score(self, qi, cand, method="hybrid", weights=None):
        if method == "tfidf_raw":
            return _cosine_to_query(self.X_raw, qi, cand)
        if method == "char_ngram":
            return _cosine_to_query(self.X_char, qi, cand)
        if method == "tfidf_canonical":
            return _cosine_to_query(self.X_canon, qi, cand)
        if method == "embedding":
            if self.E is None:
                raise RuntimeError("no embedder was supplied to Matcher")
            return self.E[cand] @ self.E[qi]
        if method == "hybrid":
            w = weights or self.weights
            comp = self.components(qi, cand)
            total = sum(w.values()) or 1.0
            return sum(w[k] * comp[k] for k in w) / total
        if method == "logreg":
            if self.logreg_model is None:
                raise RuntimeError("no Logistic Regression model was supplied to Matcher")
            X_pair = extract_pair_features(self, qi, cand)
            return self.logreg_model.predict_proba(X_pair)
        raise ValueError(f"unknown method {method!r}")

    # ------------------------------------------------------------------ ranking API
    def rank(self, report_id, top_k=10, method="hybrid", weights=None, threshold=None):
        qi = self.id_to_idx[report_id]
        cand = self.candidates(qi)
        if len(cand) == 0:
            return []
        if method == "logreg":
            if self.logreg_model is None:
                raise RuntimeError("no Logistic Regression model was supplied to Matcher")
            X_pair, dists, dts = extract_pair_features(self, qi, cand, return_meta=True)
            scores = self.logreg_model.predict_proba(X_pair)
            order = np.argsort(-scores, kind="stable")[:top_k]
            top_X = X_pair[order]
            lr_explanations = self.logreg_model.explain_matrix(top_X)
            out = []
            for rank, (j, lr_exp) in enumerate(zip(order, lr_explanations), start=1):
                ci = cand[j]
                dist_km = dists[j]
                dt_hours = dts[j]
                reasons, matching_details, conflicts = self.explain_structured(qi, ci, dist_km, dt_hours)
                fx = X_pair[j]
                components = {
                    "text": float(0.5 * fx[0] + 0.5 * fx[1]),
                    "entity": float(0.75 * fx[2] + 0.25 * fx[3]),
                    "attr": float(fx[4]),
                    "spatiotemporal": float(0.5 * fx[5] + 0.5 * fx[6]),
                }
                prob = float(scores[j])
                out.append({
                    "rank": rank,
                    "report_id": self.rows[ci]["report_id"],
                    "score": prob,
                    "lr_probability": prob,
                    "lr_logit": lr_exp["logit"],
                    "lr_intercept": lr_exp["intercept"],
                    "lr_contributions": lr_exp["contributions"],
                    "prediction_label": self.logreg_model.label_for(prob, threshold),
                    "description": self.rows[ci]["clean"],
                    "area": self.rows[ci]["area"],
                    "timestamp": self.rows[ci]["timestamp"],
                    "components": components,
                    "reasons": reasons,
                    "matching_details": matching_details,
                    "conflicts": conflicts,
                    "distance_km": round(float(dist_km), 2) if dist_km is not None else None,
                    "time_diff_hours": round(float(dt_hours), 1) if dt_hours is not None else None,
                })
            return out

        scores = self.score(qi, cand, method, weights)
        order = np.argsort(-scores, kind="stable")[:top_k]
        comp = self.components(qi, cand) if method == "hybrid" else None
        out = []
        for rank, j in enumerate(order, start=1):
            ci = cand[j]
            item = {"rank": rank, "report_id": self.rows[ci]["report_id"],
                    "score": float(scores[j]), "description": self.rows[ci]["clean"],
                    "area": self.rows[ci]["area"], "timestamp": self.rows[ci]["timestamp"]}
            if comp is not None:
                dist_km = comp["dist_km"][j]
                dt_hours = comp["dt_hours"][j]
                reasons, matching_details, conflicts = self.explain_structured(qi, ci, dist_km, dt_hours)
                item["components"] = {k: float(comp[k][j]) for k in
                                      ("text", "entity", "attr", "spatiotemporal")}
                item["reasons"] = reasons
                item["matching_details"] = matching_details
                item["conflicts"] = conflicts
                item["distance_km"] = round(float(dist_km), 2) if dist_km is not None else None
                item["time_diff_hours"] = round(float(dt_hours), 1) if dt_hours is not None else None
            out.append(item)
        return out

    def rank_all(self, qi, method="hybrid", weights=None):
        """Full ranking of candidate report_ids (best first). Used for evaluation."""
        cand = self.candidates(qi)
        scores = self.score(qi, cand, method, weights)
        order = np.argsort(-scores, kind="stable")
        return [self.rows[cand[j]]["report_id"] for j in order]

    # ------------------------------------------------------------------ explanations
    def explain(self, qi, ci, dist_km, dt_hours):
        reasons, _, _ = self.explain_structured(qi, ci, dist_km, dt_hours)
        return reasons

    def explain_structured(self, qi, ci, dist_km, dt_hours):
        fq, fc = self.feats[qi], self.feats[ci]
        reasons = []
        matching_details = []
        conflicts = []

        shared_pairs = sorted(f"{c + ' ' if c else ''}{i}" for c, i in fq.pairs & fc.pairs)
        if shared_pairs:
            msg = "Both describe: " + ", ".join(shared_pairs)
            reasons.append(msg)
            matching_details.append(msg)
        else:
            shared_items = sorted(fq.items & fc.items)
            if shared_items:
                msg = "Both mention: " + ", ".join(shared_items)
                reasons.append(msg)
                matching_details.append(msg)
        shared_colors = sorted(fq.colors & fc.colors)
        if shared_colors and not shared_pairs:
            msg = "Shared colours: " + ", ".join(shared_colors)
            reasons.append(msg)
            matching_details.append(msg)

        q, c = self.rows[qi], self.rows[ci]
        if dist_km is not None:
            msg = f"{q['area']} and {c['area']} are about {dist_km:.1f} km apart"
            reasons.append(msg)
            if dist_km <= 5.0:
                matching_details.append(f"Close location ({dist_km:.1f} km apart)")
            elif dist_km > 15.0:
                conflicts.append(f"Locations are far apart ({dist_km:.1f} km: {q['area']} vs {c['area']})")
        if dt_hours is not None:
            if dt_hours < 0:
                msg = f"Reports are {abs(dt_hours):.0f} h apart (found before lost: unlikely)"
                reasons.append(msg)
                conflicts.append(f"Timeline conflict: found {abs(dt_hours):.0f} h before lost report")
            else:
                msg = f"Reports are {abs(dt_hours):.0f} h apart"
                reasons.append(msg)
                if dt_hours <= 48:
                    matching_details.append(f"Plausible timeline ({dt_hours:.0f} h after lost)")

        if q["kind"] == "person":
            a1 = q["age"] if pd.notna(q["age"]) else fq.age
            a2 = c["age"] if pd.notna(c["age"]) else fc.age
            if a1 is not None and a2 is not None and pd.notna(a1) and pd.notna(a2):
                gap = abs(float(a1) - float(a2))
                if gap <= 3:
                    msg = f"Reported ages are close ({float(a1):.0f} vs {float(a2):.0f})"
                    reasons.append(msg)
                    matching_details.append(msg)
                else:
                    msg = f"Age difference needs review ({float(a1):.0f} vs {float(a2):.0f})"
                    reasons.append(msg)
                    conflicts.append(msg)
            g1 = q.get("gender") if pd.notna(q.get("gender")) else fq.gender
            g2 = c.get("gender") if pd.notna(c.get("gender")) else fc.gender
            if g1 and g2:
                if g1 == g2:
                    matching_details.append(f"Matching gender: {g1}")
                else:
                    msg = f"Gender descriptions conflict ({g1} vs {g2}); verify this carefully"
                    reasons.append(msg)
                    conflicts.append(msg)
        else:
            if q.get("category") and c.get("category"):
                if q["category"] == c["category"]:
                    msg = f"Same category: {q['category']}"
                    reasons.append(msg)
                    matching_details.append(msg)
                elif item_sim(q["category"], c["category"]) == 0:
                    msg = f"Different item categories: {q['category']} vs {c['category']}"
                    reasons.append(msg)
                    conflicts.append(msg)
            b1 = q.get("brand") if pd.notna(q.get("brand")) else None
            b2 = c.get("brand") if pd.notna(c.get("brand")) else None
            if b1 and b2:
                if str(b1).strip().lower() == str(b2).strip().lower():
                    matching_details.append(f"Same brand: {b1}")
                else:
                    conflicts.append(f"Brand mismatch: {b1} vs {b2}")

        if fq.colors and fc.colors and not (fq.colors & fc.colors):
            msg = f"Reported colours differ ({', '.join(sorted(fq.colors))} vs {', '.join(sorted(fc.colors))}); check original descriptions"
            reasons.append(msg)
            conflicts.append(msg)

        return reasons, matching_details, conflicts
