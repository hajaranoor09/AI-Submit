import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from matcher import Matcher  # noqa: E402
from matcher.area_search import AREA_GRAPH, astar_path, bfs_nearby_rings, bfs_path  # noqa: E402
from matcher.logreg import (  # noqa: E402
    FEATURE_NAMES,
    LogisticMatchModel,
    extract_pair_features,
    train_logistic_model,
)
from server import app  # noqa: E402


def _client():
    app.config["TESTING"] = True
    return app.test_client()


def test_logreg_trains_persists_and_explains_logit(tmp_path):
    reports = pd.read_csv("data/reports.csv")
    truth = pd.read_csv("data/ground_truth.csv", keep_default_na=False)
    m = Matcher(reports)
    mp = str(tmp_path / "lr.joblib")
    jp = str(tmp_path / "lr_meta.json")
    model = train_logistic_model(m, truth, save=True, model_path=mp, meta_path=jp)
    assert model.meta["algorithm"] == "Logistic Regression"
    assert model.meta["test_metrics"]["roc_auc"] > 0.90

    loaded = LogisticMatchModel.load(mp, jp)
    assert loaded is not None

    qi = m.id_to_idx[truth.iloc[0]["lost_id"]]
    cand = m.candidates(qi)[:5]
    X = extract_pair_features(m, qi, cand)
    assert X.shape == (len(cand), len(FEATURE_NAMES))
    probs = loaded.predict_proba(X)
    exps = loaded.explain_matrix(X)
    for p, exp in zip(probs, exps):
        assert 0.0 <= p <= 1.0
        contrib_sum = sum(c["contribution"] for c in exp["contributions"])
        reconstructed_logit = exp["intercept"] + contrib_sum
        assert math.isclose(reconstructed_logit, exp["logit"], abs_tol=1e-2)
        sigmoid = 1.0 / (1.0 + math.exp(-exp["logit"]))
        assert math.isclose(sigmoid, exp["probability"], abs_tol=1e-2)

    m.logreg_model = loaded
    ranked = m.rank(truth.iloc[0]["lost_id"], top_k=3, method="logreg")
    assert ranked
    assert "lr_probability" in ranked[0]
    assert ranked[0]["lr_contributions"]


def test_bfs_and_astar_area_search():
    assert len(AREA_GRAPH) >= 20
    a = astar_path("F-7", "Bahria Town Phase 4")
    b = bfs_path("F-7", "Bahria Town Phase 4")
    assert a["path"][0] == "F-7" and a["path"][-1] == "Bahria Town Phase 4"
    assert b["path"][0] == "F-7" and b["path"][-1] == "Bahria Town Phase 4"
    assert a["total_km"] <= b["total_km"] + 1e-6
    assert b["hops"] <= a["hops"]
    assert a["total_km"] >= a["straight_line_km"] - 1e-6

    rings = bfs_nearby_rings("F-7", max_hops=2)
    assert rings[0]["hop"] == 0 and rings[0]["areas"][0]["area"] == "F-7"
    assert len(rings) >= 2


def test_model_and_search_api_endpoints():
    with _client() as client:
        cfg = client.get("/api/config").get_json()
        assert cfg["default_method"] == "logreg"
        assert "logreg" in cfg["methods"]

        info = client.get("/api/model/info")
        assert info.status_code == 200
        ib = info.get_json()
        assert ib["available"] is True
        assert ib["algorithm"] == "Logistic Regression"
        assert len(ib["coefficients"]) == len(FEATURE_NAMES)
        assert ib["roc_curve"]

        pred = client.post(
            "/api/model/predict",
            json={
                "features": {
                    "text_canon": 0.7, "text_char": 0.6, "entity_pairs": 0.9,
                    "entity_colors": 1.0, "attr_sim": 0.9, "spatial_sim": 0.95,
                    "temporal_sim": 0.85, "same_area": 1.0, "color_conflict": 0.0,
                    "gender_conflict": 0.0, "age_gap_norm": 0.0,
                },
                "threshold": 0.5,
            },
        )
        assert pred.status_code == 200
        pb = pred.get_json()
        assert pb["probability"] > 0.7
        assert pb["prediction_label"] == "likely_match"

        # Preview with default Logistic Regression
        pv = client.post(
            "/api/preview",
            json={
                "kind": "item", "status": "lost", "area": "F-7",
                "description": "I lost my dark blue sweatshirt and kala bag near F-7",
                "top_k": 3,
            },
        )
        assert pv.status_code == 200
        pvb = pv.get_json()
        assert pvb["method"] == "logreg"
        assert pvb["matches"][0]["lr_probability"] is not None
        assert pvb["matches"][0]["lr_contributions"]

        # Unauthenticated retrain must be blocked
        rt_blocked = client.post("/api/model/retrain", json={"C": 1.0})
        assert rt_blocked.status_code == 403

        # Area search endpoints
        g = client.get("/api/search/graph")
        assert g.status_code == 200 and len(g.get_json()["nodes"]) >= 20

        sp = client.get("/api/search/path?start=F-7&goal=Saddar&algo=both")
        assert sp.status_code == 200
        spb = sp.get_json()
        assert spb["astar"]["algorithm"] == "A*" and spb["bfs"]["algorithm"] == "BFS"

        nb = client.get("/api/search/nearby?area=F-7&max_hops=2")
        assert nb.status_code == 200 and nb.get_json()["rings"]

        # Side-by-side compare
        m_resp = client.get("/api/reports/MP-0027/matches?top_k=1&method=logreg").get_json()
        cid = m_resp["matches"][0]["report_id"]
        cmp_r = client.get(f"/api/compare?query_id=MP-0027&candidate_id={cid}")
        assert cmp_r.status_code == 200
        cb = cmp_r.get_json()
        assert cb["lr"] is not None and cb["route"] is not None


def test_rbac_admin_reviewer_public_boundaries():
    with _client() as client:
        # Guest cannot view my-reports or audit
        assert client.get("/api/my-reports").status_code == 401
        assert client.get("/api/audit").status_code == 403

        # Public user cannot access admin/reviewer endpoints
        pub_tok = client.post("/api/auth/login", json={"username": "citizen", "password": "public123"}).get_json()["token"]
        pub_hdr = {"Authorization": f"Bearer {pub_tok}"}
        assert client.get("/api/audit", headers=pub_hdr).status_code == 403
        assert client.get("/api/users", headers=pub_hdr).status_code == 403
        assert client.post("/api/model/retrain", json={"C": 1.0}, headers=pub_hdr).status_code == 403
        assert client.get("/api/my-reports", headers=pub_hdr).status_code == 200
        pub_notif = client.get("/api/notifications", headers=pub_hdr)
        assert pub_notif.status_code == 200

        # Reviewer can read audit, cannot retrain or manage users (admin-only)
        rev_tok = client.post("/api/auth/login", json={"username": "reviewer", "password": "review123"}).get_json()["token"]
        rev_hdr = {"Authorization": f"Bearer {rev_tok}"}
        assert client.get("/api/audit", headers=rev_hdr).status_code == 200
        assert client.get("/api/users", headers=rev_hdr).status_code == 403
        assert client.post("/api/model/retrain", json={"C": 1.0}, headers=rev_hdr).status_code == 403

        # Admin can access users & audit
        adm_tok = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).get_json()["token"]
        adm_hdr = {"Authorization": f"Bearer {adm_tok}"}
        assert client.get("/api/users", headers=adm_hdr).status_code == 200
        assert client.get("/api/audit", headers=adm_hdr).status_code == 200

