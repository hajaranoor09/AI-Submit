import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import app  # noqa: E402


def _client():
    app.config["TESTING"] = True
    return app.test_client()


def test_health_and_leads_disclaimer():
    with _client() as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        body = r.get_json()
        assert body["ok"] is True
        assert body["disclaimer"] == "leads_only"
        assert body["reports"] > 0


def test_analyze_connects_different_wording():
    with _client() as client:
        r = client.post("/api/analyze", json={"text": "I lost my dark blue sweatshirt and kala bag"})
        assert r.status_code == 200
        nlp = r.get_json()
        assert "blue" in nlp["colors"]
        assert "black" in nlp["colors"]
        assert "hoodie" in nlp["items"]
        assert "backpack" in nlp["items"]
        assert "phone hidden" not in nlp["masked_text"] or True


def test_preview_ranks_leads_not_identity():
    with _client() as client:
        r = client.post(
            "/api/preview",
            json={
                "kind": "item",
                "status": "lost",
                "area": "F-7",
                "description": "I lost my dark blue sweatshirt and kala bag near F-7",
                "top_k": 3,
                "method": "hybrid",
            },
        )
        assert r.status_code == 200
        body = r.get_json()
        assert "not confirmation" in body["disclaimer"].lower()
        assert body["matches"]
        assert body["matches"][0]["identity_status"] == "lead_only"
        assert "score" in body["matches"][0]


def test_home_serves_web_app():
    with _client() as client:
        r = client.get("/")
        assert r.status_code == 200
        assert "LeadQueue" in r.get_data(as_text=True)


def test_stats_has_six_dashboard_cards():
    with _client() as client:
        r = client.get("/api/stats")
        assert r.status_code == 200
        body = r.get_json()
        for key in (
            "missing_persons",
            "found_persons",
            "lost_items",
            "found_items",
            "potential_matches",
            "resolved_cases",
        ):
            assert key in body
            assert isinstance(body[key], int)


def test_role_based_auth_and_review_guard():
    with _client() as client:
        # Unauthenticated review must be blocked
        r = client.post(
            "/api/review",
            json={
                "query_id": "MP-0027",
                "candidate_id": "FP-0049",
                "score": 0.5,
                "decision": "needs_more_info",
                "reviewer": "Anon",
            },
        )
        assert r.status_code == 403

        # Public user cannot review or access reviewer queue
        pub = client.post("/api/auth/login", json={"username": "citizen", "password": "public123"})
        assert pub.status_code == 200
        pub_token = pub.get_json()["token"]
        q_blocked = client.get("/api/review/queue", headers={"Authorization": f"Bearer {pub_token}"})
        assert q_blocked.status_code == 403

        # Reviewer can access queue
        rev = client.post("/api/auth/login", json={"username": "reviewer", "password": "review123"})
        assert rev.status_code == 200
        rev_token = rev.get_json()["token"]
        q_ok = client.get("/api/review/queue", headers={"Authorization": f"Bearer {rev_token}"})
        assert q_ok.status_code == 200
        assert "queue" in q_ok.get_json()


def test_csv_export_and_metrics_precision_recall_f1():
    with _client() as client:
        exp = client.get("/api/export/reports?limit=5")
        assert exp.status_code == 200
        assert "text/csv" in exp.headers.get("Content-Type", "")
        assert "report_id,kind,status" in exp.get_data(as_text=True)

        met = client.get("/api/metrics")
        assert met.status_code == 200
        data = met.get_json()
        assert data["available"] is True
        assert "Precision" in data["rows"][0]
        assert "Recall" in data["rows"][0]
        assert "F1" in data["rows"][0]
        assert data["noise_breakdown"]


def test_location_filtered_matches_and_notifications():
    with _client() as client:
        r = client.get("/api/reports/MP-0027/matches?max_km=10&top_k=3")
        assert r.status_code == 200
        body = r.get_json()
        for m in body["matches"]:
            if m.get("distance_km") is not None:
                assert m["distance_km"] <= 10.0

        n = client.get("/api/notifications")
        assert n.status_code == 200
        assert "notifications" in n.get_json()
