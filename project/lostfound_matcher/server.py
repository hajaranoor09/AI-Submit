"""Flask web app: AI Lost Person & Missing Item Report Matcher.

Run with:  python server.py
Opens http://127.0.0.1:8000

Ranked output is a lead queue for authorised human review — never identity confirmation.
"""
from __future__ import annotations

import csv
import io
import math
import os
import secrets
import threading
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import pandas as pd
from flask import Flask, Response, jsonify, request, send_file, send_from_directory
from flask.json.provider import DefaultJSONProvider
from pydantic import BaseModel, Field, ValidationError

from matcher import DEFAULT_METHOD, DEFAULT_WEIGHTS, METHODS, Matcher
from matcher.area_search import astar_path, bfs_nearby_rings, bfs_path, graph_payload
from matcher.areas import AREAS, distance_between
from matcher.audit import DECISIONS, log_decision, read_log
from matcher.features import extract
from matcher.logreg import (
    FEATURE_SPECS,
    extract_pair_features,
    load_or_train_logistic_model,
    train_logistic_model,
)
from matcher.preprocess import canonical_text
from matcher.privacy import mask_contact, mask_pii
from web_store import (
    LIFECYCLE_STATUSES,
    ROLES,
    UPLOADS_DIR,
    add_flagged_lead,
    add_notification,
    authenticate_user,
    create_session,
    delete_session,
    ensure_users,
    get_flagged_leads,
    get_notifications,
    get_report_statuses,
    get_session,
    get_settings,
    list_users_safe,
    mark_all_notifications_read,
    mark_notification_read,
    register_user,
    resolve_flagged_lead,
    save_settings,
    set_report_status,
    update_user_role,
)

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data", "reports.csv")
USER_DATA = os.path.join(ROOT, "data", "user_reports.csv")
METRICS = os.path.join(ROOT, "results", "metrics.csv")
PER_QUERY = os.path.join(ROOT, "results", "per_query.csv")
WEB = os.path.join(ROOT, "web")

ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

_lock = threading.Lock()
_state: dict[str, Any] = {"df": None, "matcher": None, "potential_leads": None}


def _safe(value: Any) -> Any:
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, float) and math.isnan(value):
        return None
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            return str(value)
    if isinstance(value, (pd.Timestamp, datetime)):
        return str(value)
    return value


def _load_frame() -> pd.DataFrame:
    if not os.path.exists(DATA):
        import generate_data

        os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
        df, truth = generate_data.build(200, 120, 42)
        df.to_csv(DATA, index=False)
        truth.to_csv(os.path.join(ROOT, "data", "ground_truth.csv"), index=False)
    df = pd.read_csv(DATA)
    if os.path.exists(USER_DATA):
        udf = pd.read_csv(USER_DATA)
        df = pd.concat([df, udf], ignore_index=True)
    for col in ("clothing", "color", "photo_url", "submitted_by"):
        if col not in df.columns:
            df[col] = None
    return df


def _rebuild(force_lr_model=None) -> Matcher:
    ensure_users()
    settings = get_settings()
    df = _load_frame()
    matcher = Matcher(df, weights=settings.get("weights", DEFAULT_WEIGHTS))
    lr_model = force_lr_model if force_lr_model is not None else load_or_train_logistic_model(
        matcher, os.path.join(ROOT, "data", "ground_truth.csv")
    )
    matcher.logreg_model = lr_model
    _state["df"] = df
    _state["matcher"] = matcher
    _state["potential_leads"] = None
    return matcher


def get_matcher() -> Matcher:
    m = _state.get("matcher")
    if m is None:
        with _lock:
            if _state.get("matcher") is None:
                _rebuild()
    return _state["matcher"]


class HTTPException(Exception):
    """Raised anywhere in a view to return a JSON error: {"detail": "..."}."""

    def __init__(self, status_code: int, detail: Any):
        super().__init__(str(detail))
        self.status_code = status_code
        self.detail = detail


class _Provider(DefaultJSONProvider):
    """Keep key order and make numpy / pandas / datetime values JSON-safe."""

    sort_keys = False

    @staticmethod
    def default(o):  # type: ignore[override]
        import numpy as np

        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            return None if np.isnan(o) else float(o)
        if isinstance(o, np.bool_):
            return bool(o)
        if hasattr(o, "isoformat"):
            return o.isoformat()
        return DefaultJSONProvider.default(o)


app = Flask(
    __name__,
    static_folder=os.path.join(WEB, "static"),
    static_url_path="/static",
)
app.json_provider_class = _Provider
app.json = _Provider(app)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES + 1024 * 1024  # headroom for multipart overhead


@app.errorhandler(HTTPException)
def _handle_http_exception(exc: HTTPException):
    return jsonify({"detail": exc.detail}), exc.status_code


@app.errorhandler(404)
def _handle_404(_exc):
    return jsonify({"detail": "Not Found"}), 404


@app.errorhandler(405)
def _handle_405(_exc):
    return jsonify({"detail": "Method Not Allowed"}), 405


@app.errorhandler(413)
def _handle_413(_exc):
    return jsonify({"detail": "Image exceeds 5 MB size limit."}), 400


# ------------------------------------------------------------------ Request helpers
def parse_body(model: type[BaseModel]):
    """Validate the JSON request body with a Pydantic model (422 on bad input)."""
    payload = request.get_json(silent=True)
    if payload is None:
        payload = {}
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        first = exc.errors()[0]
        loc = ".".join(str(x) for x in first.get("loc", ()))
        raise HTTPException(422, f"Invalid '{loc}': {first.get('msg', 'invalid value')}")


def qparam(name: str, cast: Callable[[str], Any] = str, default: Any = None,
           ge: Optional[float] = None, le: Optional[float] = None) -> Any:
    """Read a typed query-string parameter with optional numeric bounds."""
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        val = cast(raw)
    except (TypeError, ValueError):
        raise HTTPException(422, f"Query parameter '{name}' is invalid.")
    if ge is not None and val < ge:
        raise HTTPException(422, f"Query parameter '{name}' must be >= {ge}.")
    if le is not None and val > le:
        raise HTTPException(422, f"Query parameter '{name}' must be <= {le}.")
    return val


# ------------------------------------------------------------------ Auth Helpers
def _extract_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return authorization.strip()


def get_current_user() -> Optional[dict[str, Any]]:
    token = _extract_token(request.headers.get("Authorization"))
    return get_session(token)


def require_reviewer() -> dict[str, Any]:
    user = get_current_user()
    if not user or user.get("role") not in ("reviewer", "admin"):
        raise HTTPException(403, "Authorized Reviewer or Administrator role required.")
    return user


def require_admin() -> dict[str, Any]:
    user = get_current_user()
    if not user or user.get("role") != "admin":
        raise HTTPException(403, "Administrator role required.")
    return user


# ------------------------------------------------------------------ Schemas
class Weights(BaseModel):
    text: float = Field(0.20, ge=0, le=1)
    entity: float = Field(0.30, ge=0, le=1)
    attr: float = Field(0.20, ge=0, le=1)
    spatiotemporal: float = Field(0.30, ge=0, le=1)


class LoginBody(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class RegisterBody(BaseModel):
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=6)
    display_name: str = Field("", max_length=80)


class RoleUpdateBody(BaseModel):
    role: str


class NewReport(BaseModel):
    kind: str = Field(..., pattern="^(item|person)$")
    status: str = Field(..., pattern="^(lost|found)$")
    description: str = Field(..., min_length=3)
    area: str
    contact: str = ""
    category: Optional[str] = None
    brand: Optional[str] = None
    age: Optional[int] = Field(None, ge=0, le=110)
    gender: Optional[str] = Field(None, pattern="^(male|female|unknown)?$")
    clothing: Optional[str] = None
    color: Optional[str] = None
    incident_date: Optional[str] = None
    photo_url: Optional[str] = None
    rank_immediately: bool = True
    top_k: int = Field(5, ge=1, le=20)
    method: str = DEFAULT_METHOD
    weights: Optional[Weights] = None


class PreviewQuery(BaseModel):
    kind: str = Field(..., pattern="^(item|person)$")
    status: str = Field("lost", pattern="^(lost|found)$")
    description: str = Field(..., min_length=3)
    area: Optional[str] = None
    category: Optional[str] = None
    brand: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    color: Optional[str] = None
    clothing: Optional[str] = None
    max_km: Optional[float] = Field(None, ge=1, le=200)
    top_k: int = Field(5, ge=1, le=20)
    method: str = DEFAULT_METHOD
    threshold: Optional[float] = Field(None, ge=0.05, le=0.95)
    weights: Optional[Weights] = None


class ReviewBody(BaseModel):
    query_id: str
    candidate_id: str
    score: float
    decision: str
    reviewer: str = ""
    note: str = ""


class FlagLeadBody(BaseModel):
    query_id: str
    candidate_id: str
    score: float
    reason: str = ""


class ReportStatusBody(BaseModel):
    status: str
    note: str = ""


class SettingsBody(BaseModel):
    mask_pii: Optional[bool] = None
    contact_reveal_policy: Optional[str] = None
    blur_photos_for_public: Optional[bool] = None
    default_language: Optional[str] = None
    default_max_km: Optional[int] = Field(None, ge=1, le=200)
    default_top_k: Optional[int] = Field(None, ge=1, le=20)
    lr_threshold: Optional[float] = Field(None, ge=0.1, le=0.9)
    weights: Optional[Weights] = None


class AnalyzeBody(BaseModel):
    text: str = Field(..., min_length=1)


class ModelPredictBody(BaseModel):
    features: dict[str, float]
    threshold: Optional[float] = Field(None, ge=0.05, le=0.95)


class ModelRetrainBody(BaseModel):
    include_feedback: bool = True
    C: float = Field(1.0, gt=0.01, le=50.0)
    neg_per_pos: int = Field(4, ge=1, le=12)


# ------------------------------------------------------------------ Helpers
def _weights_dict(weights: Optional[Weights]) -> dict[str, float]:
    if weights is None:
        return dict(get_settings().get("weights", DEFAULT_WEIGHTS))
    w = weights.model_dump()
    if sum(w.values()) <= 0:
        raise HTTPException(400, "At least one hybrid weight must be above 0.")
    return w


def _effective_status_map(audit_entries: Optional[list[dict]] = None) -> dict[str, str]:
    saved = get_report_statuses()
    out = {rid: info.get("status", "open") for rid, info in saved.items()}
    entries = audit_entries if audit_entries is not None else read_log()
    for e in entries:
        dec = e.get("decision")
        for rid in (e.get("query_id"), e.get("candidate_id")):
            if not rid or rid in out:
                continue
            if dec == "approved_as_lead":
                out[rid] = "lead_approved"
            elif dec == "needs_more_info":
                out[rid] = "under_review"
    return out


def _serialize_row(
    row: dict,
    *,
    reveal_contact: bool = False,
    status_map: Optional[dict[str, str]] = None,
    settings: Optional[dict[str, Any]] = None,
) -> dict:
    cfg = settings or get_settings()
    do_mask = bool(cfg.get("mask_pii", True))
    raw_desc = str(row.get("clean") or row.get("description") or "")
    desc = mask_pii(raw_desc) if do_mask else raw_desc
    contact = str(row.get("contact") or "")
    rid = row["report_id"]
    lifecycle = (status_map or {}).get(rid, "open")
    photo = _safe(row.get("photo_url"))
    out = {
        "report_id": rid,
        "kind": row["kind"],
        "status": row["status"],
        "lifecycle_status": lifecycle,
        "description": desc,
        "category": _safe(row.get("category")),
        "brand": _safe(row.get("brand")),
        "age": _safe(row.get("age")),
        "gender": _safe(row.get("gender")),
        "clothing": _safe(row.get("clothing")),
        "color": _safe(row.get("color")),
        "area": _safe(row.get("area")),
        "timestamp": _safe(row.get("timestamp")),
        "photo_url": photo,
        "submitted_by": _safe(row.get("submitted_by")),
        "contact_masked": mask_contact(contact) if contact else None,
        "contact_revealed": False,
    }
    if reveal_contact and contact:
        out["contact"] = contact
        out["contact_revealed"] = True
    return out


def _features_payload(text: str) -> dict:
    feats = extract(text)
    return {
        "canonical_text": canonical_text(text),
        "colors": sorted(feats.colors),
        "items": sorted(feats.items),
        "pairs": [
            f"{(c + ' ') if c else ''}{i}"
            for c, i in sorted(feats.pairs, key=lambda p: (p[0] or "", p[1] or ""))
        ],
        "age": feats.age,
        "gender": feats.gender,
        "masked_text": mask_pii(text),
    }


def _lead_band(score: float) -> str:
    if score >= 0.70:
        return "strong_lead"
    if score >= 0.40:
        return "possible_lead"
    return "weak_lead"


def _rank_payload(
    matcher: Matcher,
    report_id: str,
    top_k: int,
    method: str,
    weights: dict,
    *,
    area_filter: Optional[str] = None,
    max_km: Optional[float] = None,
    min_score: float = 0.0,
    threshold: Optional[float] = None,
) -> dict:
    if method not in METHODS:
        raise HTTPException(400, f"Unsupported method. Use one of: {METHODS}")
    if method == "logreg" and matcher.logreg_model is None:
        method = "hybrid"
    if report_id not in matcher.id_to_idx:
        raise HTTPException(404, f"Unknown report {report_id}")

    status_map = _effective_status_map()
    settings = get_settings()
    eff_thr = float(threshold if threshold is not None else settings.get("lr_threshold", 0.50))
    q = matcher.rows[matcher.id_to_idx[report_id]]
    # Fetch extra candidates before location/score filtering
    raw_matches = matcher.rank(
        report_id, top_k=max(top_k * 5, 40), method=method, weights=weights, threshold=eff_thr
    )
    leads = []
    ref_area = area_filter or _safe(q.get("area"))

    for m in raw_matches:
        cand_row = matcher.rows[matcher.id_to_idx[m["report_id"]]]
        cand_area = _safe(m.get("area"))
        dist = distance_between(ref_area, cand_area) if (ref_area and cand_area) else m.get("distance_km")
        if area_filter and max_km is None and cand_area != area_filter:
            # When explicit area_filter is selected without max_km, restrict to that area
            continue
        if max_km is not None and dist is not None and dist > max_km:
            continue
        score = float(m["score"])
        if score < min_score:
            continue
        leads.append({
            "rank": len(leads) + 1,
            "report_id": m["report_id"],
            "kind": cand_row["kind"],
            "status": cand_row["status"],
            "lifecycle_status": status_map.get(m["report_id"], "open"),
            "score": round(score, 4),
            "lead_band": _lead_band(score),
            "identity_status": "lead_only",
            "lr_probability": round(float(m["lr_probability"]), 4) if "lr_probability" in m else None,
            "lr_logit": round(float(m["lr_logit"]), 4) if "lr_logit" in m else None,
            "lr_intercept": round(float(m["lr_intercept"]), 4) if "lr_intercept" in m else None,
            "lr_contributions": m.get("lr_contributions"),
            "prediction_label": m.get("prediction_label"),
            "description": m["description"],
            "area": cand_area,
            "distance_km": round(float(dist), 2) if dist is not None else m.get("distance_km"),
            "time_diff_hours": m.get("time_diff_hours"),
            "timestamp": _safe(m.get("timestamp")),
            "age": _safe(cand_row.get("age")),
            "gender": _safe(cand_row.get("gender")),
            "category": _safe(cand_row.get("category")),
            "brand": _safe(cand_row.get("brand")),
            "clothing": _safe(cand_row.get("clothing")),
            "color": _safe(cand_row.get("color")),
            "photo_url": _safe(cand_row.get("photo_url")),
            "contact_masked": mask_contact(str(cand_row.get("contact") or "")) if cand_row.get("contact") else None,
            "components": m.get("components"),
            "reasons": m.get("reasons") or [],
            "matching_details": m.get("matching_details") or [],
            "conflicts": m.get("conflicts") or [],
            "disclaimer": "Potential lead for authorised human verification. Not identity confirmation.",
        })
        if len(leads) >= top_k:
            break

    return {
        "query": _serialize_row(q, status_map=status_map, settings=settings),
        "nlp": _features_payload(str(q.get("clean") or q.get("description") or "")),
        "method": method,
        "threshold": eff_thr if method == "logreg" else None,
        "weights": weights if method == "hybrid" else None,
        "matches": leads,
        "disclaimer": (
            "AI-generated matches are potential leads for authorised human verification only — "
            "not confirmation of a missing person's identity."
        ),
    }


def _compute_potential_leads_sample(matcher: Matcher, limit: int = 12) -> list[dict[str, Any]]:
    """Discover top potential leads across recent/user reports + sample missing-person/lost-item cases."""
    cached = _state.get("potential_leads")
    if cached is not None:
        return cached[:limit]

    df = matcher.df
    lost_df = df[df.status == "lost"]
    user_lost = lost_df[lost_df["report_id"].astype(str).str.contains("-U")]
    sample_lost = lost_df[~lost_df["report_id"].astype(str).str.contains("-U")].head(18)
    pool = pd.concat([user_lost, sample_lost]).drop_duplicates(subset=["report_id"])

    discovered = []
    use_method = "logreg" if matcher.logreg_model is not None else "hybrid"
    for rid in pool["report_id"].tolist():
        matches = matcher.rank(rid, top_k=1, method=use_method)
        if matches and matches[0]["score"] >= 0.55:
            m = matches[0]
            q = matcher.rows[matcher.id_to_idx[rid]]
            c = matcher.rows[matcher.id_to_idx[m["report_id"]]]
            discovered.append({
                "query_id": rid,
                "candidate_id": m["report_id"],
                "kind": q["kind"],
                "score": round(float(m["score"]), 4),
                "lead_band": _lead_band(float(m["score"])),
                "query_area": _safe(q.get("area")),
                "candidate_area": _safe(c.get("area")),
                "query_desc": mask_pii(str(q.get("clean") or "")),
                "candidate_desc": mask_pii(str(c.get("clean") or "")),
                "matching_details": m.get("matching_details") or [],
                "conflicts": m.get("conflicts") or [],
            })
    discovered.sort(key=lambda x: -x["score"])
    _state["potential_leads"] = discovered
    return discovered[:limit]


# ------------------------------------------------------------------ Auth Endpoints
@app.route("/api/auth/login", methods=["POST"])
def login():
    body = parse_body(LoginBody)
    user = authenticate_user(body.username, body.password)
    if not user:
        raise HTTPException(401, "Invalid username or password.")
    token = create_session(user)
    return {"token": token, "user": user}


@app.route("/api/auth/register", methods=["POST"])
def register():
    body = parse_body(RegisterBody)
    try:
        user = register_user(body.username, body.password, body.display_name)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    token = create_session(user)
    return {"token": token, "user": user}


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    delete_session(_extract_token(request.headers.get("Authorization")))
    return {"ok": True}


@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    user = get_current_user()
    return {"authenticated": user is not None, "user": user}


@app.route("/api/users", methods=["GET"])
def list_users():
    require_admin()
    return {"users": list_users_safe(), "roles": list(ROLES)}


@app.route("/api/users/<username>/role", methods=["PATCH"])
def change_role(username: str):
    require_admin()
    body = parse_body(RoleUpdateBody)
    try:
        updated = update_user_role(username, body.role)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except KeyError:
        raise HTTPException(404, "User not found")
    return {"user": updated}


# ------------------------------------------------------------------ Core & Stats
@app.route("/api/health", methods=["GET"])
def health():
    m = get_matcher()
    return {"ok": True, "reports": len(m.rows), "disclaimer": "leads_only"}


@app.route("/api/config", methods=["GET"])
def config():
    settings = get_settings()
    return {
        "areas": list(AREAS),
        "methods": list(METHODS),
        "default_method": DEFAULT_METHOD,
        "default_weights": dict(settings.get("weights", DEFAULT_WEIGHTS)),
        "lr_threshold": float(settings.get("lr_threshold", 0.50)),
        "feature_specs": FEATURE_SPECS,
        "permitted_algorithms": {
            "machine_learning": ["Logistic Regression"],
            "pathfinding_search": ["Breadth-First Search (BFS)", "A* Search"],
        },
        "decisions": list(DECISIONS),
        "lifecycle_statuses": list(LIFECYCLE_STATUSES),
        "kinds": ["item", "person"],
        "statuses": ["lost", "found"],
        "roles": list(ROLES),
    }


@app.route("/api/stats", methods=["GET"])
def stats():
    m = get_matcher()
    df = m.df
    audit_entries = read_log()
    status_map = _effective_status_map(audit_entries)
    by_area = (
        df.groupby("area").size().sort_values(ascending=False).head(8).to_dict()
        if "area" in df.columns
        else {}
    )
    missing_persons = int(((df.kind == "person") & (df.status == "lost")).sum())
    found_persons = int(((df.kind == "person") & (df.status == "found")).sum())
    lost_items = int(((df.kind == "item") & (df.status == "lost")).sum())
    found_items = int(((df.kind == "item") & (df.status == "found")).sum())

    potential_leads = _compute_potential_leads_sample(m, limit=50)
    flagged = get_flagged_leads()
    resolved_explicit = sum(1 for v in status_map.values() if v == "resolved")
    approved_pairs = len({
        tuple(sorted((e.get("query_id", ""), e.get("candidate_id", ""))))
        for e in audit_entries
        if e.get("decision") == "approved_as_lead"
    })

    return {
        "total": int(len(df)),
        "item": int((df.kind == "item").sum()),
        "person": int((df.kind == "person").sum()),
        "lost": int((df.status == "lost").sum()),
        "found": int((df.status == "found").sum()),
        "missing_persons": missing_persons,
        "found_persons": found_persons,
        "lost_items": lost_items,
        "found_items": found_items,
        "potential_matches": max(len(potential_leads), len(flagged)),
        "resolved_cases": resolved_explicit + approved_pairs,
        "user_reports": int(df["report_id"].astype(str).str.contains("-U").sum())
        if "report_id" in df.columns
        else 0,
        "audit_decisions": len(audit_entries),
        "unread_notifications": sum(1 for n in get_notifications() if not n.get("read")),
        "by_area": {str(k): int(v) for k, v in by_area.items() if pd.notna(k)},
    }


@app.route("/api/potential-leads", methods=["GET"])
def potential_leads():
    limit = qparam("limit", int, 8)
    m = get_matcher()
    return {"leads": _compute_potential_leads_sample(m, limit=min(max(1, limit), 30))}


@app.route("/api/analyze", methods=["POST"])
def analyze():
    body = parse_body(AnalyzeBody)
    return _features_payload(body.text)


# ------------------------------------------------------------------ Uploads
@app.route("/api/upload", methods=["POST"])
def upload_photo():
    file = request.files.get("file")
    if file is None:
        raise HTTPException(422, "Missing 'file' field.")
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(400, "Unsupported image type. Allowed: JPG, PNG, WEBP, GIF.")
    data = file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, "Image exceeds 5 MB size limit.")
    os.makedirs(UPLOADS_DIR, exist_ok=True)
    fname = f"img-{secrets.token_hex(8)}{ext}"
    path = os.path.join(UPLOADS_DIR, fname)
    with open(path, "wb") as f:
        f.write(data)
    return {"photo_url": f"/api/uploads/{fname}"}


@app.route("/api/uploads/<filename>", methods=["GET"])
def serve_upload(filename: str):
    safe_name = os.path.basename(filename)
    path = os.path.join(UPLOADS_DIR, safe_name)
    if not os.path.isfile(path):
        raise HTTPException(404, "Image not found")
    return send_from_directory(UPLOADS_DIR, safe_name)


# ------------------------------------------------------------------ Reports & Export
def _filter_reports(
    df: pd.DataFrame,
    status_map: dict[str, str],
    kind: Optional[str] = None,
    status: Optional[str] = None,
    area: Optional[str] = None,
    lifecycle_status: Optional[str] = None,
    color: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    q: Optional[str] = None,
) -> pd.DataFrame:
    view = df
    if kind:
        view = view[view.kind == kind]
    if status:
        view = view[view.status == status]
    if area:
        view = view[view.area == area]
    if lifecycle_status:
        rids = {rid for rid, st in status_map.items() if st == lifecycle_status}
        if lifecycle_status == "open":
            view = view[~view["report_id"].isin(status_map.keys()) | view["report_id"].isin(rids)]
        else:
            view = view[view["report_id"].isin(rids)]
    if color and color.strip():
        needle_c = color.strip().lower()
        col_series = view["color"].fillna("").astype(str).str.lower()
        desc_series = view["description"].fillna("").astype(str).str.lower()
        view = view[col_series.str.contains(needle_c, regex=False) | desc_series.str.contains(needle_c, regex=False)]
    if date_from:
        ts = pd.to_datetime(view["timestamp"], errors="coerce")
        dt_from = pd.to_datetime(date_from, errors="coerce")
        if pd.notna(dt_from):
            view = view[ts >= dt_from]
    if date_to:
        ts = pd.to_datetime(view["timestamp"], errors="coerce")
        dt_to = pd.to_datetime(date_to, errors="coerce")
        if pd.notna(dt_to):
            view = view[ts <= dt_to + pd.Timedelta(days=1)]
    if q and q.strip():
        needle = q.strip().lower()
        canon_needle = canonical_text(needle)
        desc = view["description"].fillna("").map(lambda t: mask_pii(str(t)).lower())
        ids = view["report_id"].astype(str).str.lower()
        areas = view["area"].fillna("").astype(str).str.lower()
        cats = view["category"].fillna("").astype(str).str.lower()
        mask = (
            desc.str.contains(needle, regex=False)
            | ids.str.contains(needle, regex=False)
            | areas.str.contains(needle, regex=False)
            | cats.str.contains(needle, regex=False)
        )
        if canon_needle:
            canon_desc = view["description"].fillna("").map(lambda t: canonical_text(mask_pii(str(t))).lower())
            mask = mask | canon_desc.str.contains(canon_needle, regex=False)
        view = view[mask]
    return view


@app.route("/api/reports", methods=["GET"])
def list_reports():
    kind = qparam("kind")
    status = qparam("status")
    area = qparam("area")
    lifecycle_status = qparam("lifecycle_status")
    color = qparam("color")
    date_from = qparam("date_from")
    date_to = qparam("date_to")
    q = qparam("q")
    page = qparam("page", int, 1)
    limit = qparam("limit", int, 25)
    m = get_matcher()
    status_map = _effective_status_map()
    settings = get_settings()
    view = _filter_reports(
        m.df, status_map, kind=kind, status=status, area=area,
        lifecycle_status=lifecycle_status, color=color,
        date_from=date_from, date_to=date_to, q=q,
    )
    total = int(len(view))
    page = max(1, page)
    limit = min(max(1, limit), 100)
    start = (page - 1) * limit
    chunk = view.iloc[start : start + limit]
    rows = []
    for rec in chunk.to_dict("records"):
        rid = rec["report_id"]
        if rid in m.id_to_idx:
            rec = {**m.rows[m.id_to_idx[rid]], **rec}
        rows.append(_serialize_row(rec, status_map=status_map, settings=settings))
    return {"total": total, "page": page, "limit": limit, "reports": rows}


@app.route("/api/export/reports", methods=["GET"])
def export_reports_csv():
    kind = qparam("kind")
    status = qparam("status")
    area = qparam("area")
    lifecycle_status = qparam("lifecycle_status")
    q = qparam("q")
    m = get_matcher()
    status_map = _effective_status_map()
    settings = get_settings()
    view = _filter_reports(
        m.df, status_map, kind=kind, status=status, area=area,
        lifecycle_status=lifecycle_status, q=q,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "report_id", "kind", "status", "lifecycle_status", "area", "timestamp",
        "category", "brand", "age", "gender", "color", "clothing", "description", "contact_masked",
    ])
    for rec in view.to_dict("records"):
        s = _serialize_row(rec, status_map=status_map, settings=settings)
        writer.writerow([
            s["report_id"], s["kind"], s["status"], s["lifecycle_status"], s["area"] or "",
            s["timestamp"] or "", s["category"] or "", s["brand"] or "", s["age"] or "",
            s["gender"] or "", s["color"] or "", s["clothing"] or "", s["description"],
            s["contact_masked"] or "",
        ])
    buf.seek(0)
    return Response(
        buf.getvalue(),
        content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="lostfound_reports.csv"'},
    )


@app.route("/api/export/audit", methods=["GET"])
def export_audit_csv():
    require_reviewer()
    entries = read_log()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["time_utc", "reviewer", "query_id", "candidate_id", "score", "decision", "note"])
    for e in entries:
        writer.writerow([
            e.get("time_utc", ""), e.get("reviewer", ""), e.get("query_id", ""),
            e.get("candidate_id", ""), e.get("score", ""), e.get("decision", ""), e.get("note", ""),
        ])
    buf.seek(0)
    return Response(
        buf.getvalue(),
        content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="review_audit_history.csv"'},
    )


@app.route("/api/my-reports", methods=["GET"])
def my_reports():
    user = get_current_user()
    if not user:
        raise HTTPException(401, "Sign in to view your submitted complaints.")
    m = get_matcher()
    status_map = _effective_status_map()
    settings = get_settings()
    uname = user["username"]
    sub_col = m.df["submitted_by"].fillna("").astype(str).str.lower() if "submitted_by" in m.df.columns else pd.Series("", index=m.df.index)
    mine = m.df[sub_col == uname.lower()]
    rows = []
    for rec in mine.to_dict("records"):
        rid = rec["report_id"]
        if rid in m.id_to_idx:
            rec = {**m.rows[m.id_to_idx[rid]], **rec}
        item = _serialize_row(rec, status_map=status_map, settings=settings)
        item["status_history"] = get_report_statuses().get(rid, {}).get("history", [])
        rows.append(item)
    # Most recent first
    rows.sort(key=lambda r: r.get("timestamp") or "", reverse=True)
    return {"total": len(rows), "username": uname, "reports": rows}


@app.route("/api/reports/<report_id>", methods=["GET"])
def get_report(report_id: str):
    m = get_matcher()
    if report_id not in m.id_to_idx:
        raise HTTPException(404, f"Unknown report {report_id}")
    status_map = _effective_status_map()
    row = m.rows[m.id_to_idx[report_id]]
    payload = _serialize_row(row, status_map=status_map)
    payload["nlp"] = _features_payload(str(row.get("clean") or ""))
    payload["status_history"] = get_report_statuses().get(report_id, {}).get("history", [])
    return payload


@app.route("/api/reports/<report_id>/status", methods=["PATCH"])
def update_report_status(report_id: str):
    user = require_reviewer()
    body = parse_body(ReportStatusBody)
    m = get_matcher()
    if report_id not in m.id_to_idx:
        raise HTTPException(404, f"Unknown report {report_id}")
    try:
        updated = set_report_status(report_id, body.status, user["display_name"], body.note)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    add_notification(
        "status_updated",
        f"Report {report_id} marked as {body.status.replace('_', ' ')}",
        f"Updated by {user['display_name']}. {body.note}".strip(),
        query_id=report_id,
    )
    return {"report_id": report_id, **updated}


@app.route("/api/reports/<report_id>/matches", methods=["GET"])
def get_matches(report_id: str):
    top_k = qparam("top_k", int, 5)
    method = qparam("method", str, DEFAULT_METHOD)
    threshold = qparam("threshold", float, None, ge=0.05, le=0.95)
    text = qparam("text", float)
    entity = qparam("entity", float)
    attr = qparam("attr", float)
    spatiotemporal = qparam("spatiotemporal", float)
    area_filter = qparam("area_filter")
    max_km = qparam("max_km", float, None, ge=1, le=200)
    min_score = qparam("min_score", float, 0.0, ge=0, le=1)
    base = get_settings().get("weights", DEFAULT_WEIGHTS)
    try:
        model = Weights(
            text=base["text"] if text is None else text,
            entity=base["entity"] if entity is None else entity,
            attr=base["attr"] if attr is None else attr,
            spatiotemporal=base["spatiotemporal"] if spatiotemporal is None else spatiotemporal,
        )
    except ValidationError:
        raise HTTPException(422, "Weights must be between 0 and 1.")
    weights = _weights_dict(model)
    return _rank_payload(
        get_matcher(), report_id, top_k, method, weights,
        area_filter=area_filter or None, max_km=max_km, min_score=min_score,
        threshold=threshold,
    )


@app.route("/api/reports", methods=["POST"])
def create_report():
    body = parse_body(NewReport)
    if body.area not in AREAS:
        raise HTTPException(400, "Unknown area. Pick one from /api/config.")
    gender = body.gender if body.gender and body.gender != "unknown" else None

    # Enrich description subtly if user filled colour/clothing separately so NLP captures them
    desc_parts = [body.description.strip()]
    if body.color and body.color.strip().lower() not in body.description.lower():
        desc_parts.append(f"Colour: {body.color.strip()}")
    if body.clothing and body.clothing.strip().lower() not in body.description.lower():
        desc_parts.append(f"Clothing: {body.clothing.strip()}")
    full_desc = ". ".join(desc_parts)

    ts_str = body.incident_date.strip() if body.incident_date and body.incident_date.strip() else ""
    if ts_str:
        parsed = pd.to_datetime(ts_str, errors="coerce")
        ts_val = parsed.isoformat(timespec="minutes") if pd.notna(parsed) else datetime.now(timezone.utc).isoformat(timespec="minutes")
    else:
        ts_val = datetime.now(timezone.utc).isoformat(timespec="minutes")

    with _lock:
        df = _load_frame()
        prefix = {
            ("item", "lost"): "LI",
            ("item", "found"): "FI",
            ("person", "lost"): "MP",
            ("person", "found"): "FP",
        }[(body.kind, body.status)]
        existing = set(df["report_id"].astype(str).tolist())
        num = len(df) + 1
        rid = f"{prefix}-U{num:04d}"
        while rid in existing:
            num += 1
            rid = f"{prefix}-U{num:04d}"

        user = get_current_user()
        submitted_by = user["username"] if user else "guest"
        row = {
            "report_id": rid,
            "kind": body.kind,
            "status": body.status,
            "description": full_desc,
            "category": body.category or None,
            "brand": body.brand or None,
            "age": body.age if body.age is not None else None,
            "gender": gender,
            "clothing": body.clothing or None,
            "color": body.color or None,
            "area": body.area,
            "timestamp": ts_val,
            "contact": body.contact or "",
            "photo_url": body.photo_url or None,
            "submitted_by": submitted_by,
        }
        os.makedirs(os.path.dirname(USER_DATA), exist_ok=True)
        if os.path.exists(USER_DATA):
            existing_udf = pd.read_csv(USER_DATA)
            combined_udf = pd.concat([existing_udf, pd.DataFrame([row])], ignore_index=True)
        else:
            combined_udf = pd.DataFrame([row])
        combined_udf.to_csv(USER_DATA, index=False)
        matcher = _rebuild()

    result: dict[str, Any] = {
        "report": _serialize_row(matcher.rows[matcher.id_to_idx[rid]]),
        "nlp": _features_payload(mask_pii(full_desc)),
    }
    if body.rank_immediately:
        ranking = _rank_payload(
            matcher, rid, body.top_k, body.method, _weights_dict(body.weights)
        )
        result["ranking"] = ranking
        top_matches = ranking.get("matches") or []
        if top_matches and top_matches[0]["score"] >= 0.45:
            best = top_matches[0]
            add_notification(
                "match_found",
                f"Potential AI Lead Found for {rid}",
                f"Top candidate {best['report_id']} scored {round(best['score'] * 100)}% in {best.get('area') or 'unknown area'}. Requires authorized human verification.",
                query_id=rid,
                candidate_id=best["report_id"],
                score=best["score"],
            )
            if best["score"] >= 0.55:
                add_flagged_lead(rid, best["report_id"], best["score"], "AI Auto-Queue", "High similarity lead detected on submission")

    return result


@app.route("/api/preview", methods=["POST"])
def preview():
    """Rank a not-yet-saved description to show how different wording still connects."""
    body = parse_body(PreviewQuery)
    matcher = get_matcher()
    df = matcher.df.copy()
    rid = "PREVIEW-0001"
    desc_parts = [body.description.strip()]
    if body.color and body.color.strip().lower() not in body.description.lower():
        desc_parts.append(f"Colour: {body.color.strip()}")
    if body.clothing and body.clothing.strip().lower() not in body.description.lower():
        desc_parts.append(f"Clothing: {body.clothing.strip()}")
    row = {
        "report_id": rid,
        "kind": body.kind,
        "status": body.status,
        "description": ". ".join(desc_parts),
        "category": body.category,
        "brand": body.brand,
        "age": body.age,
        "gender": None if body.gender in (None, "unknown") else body.gender,
        "clothing": body.clothing,
        "color": body.color,
        "area": body.area,
        "timestamp": datetime.now(timezone.utc),
        "contact": "",
        "photo_url": None,
    }
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    weights = _weights_dict(body.weights)
    temp = Matcher(df, weights=weights, logreg_model=matcher.logreg_model)
    return _rank_payload(
        temp, rid, body.top_k, body.method, weights,
        max_km=body.max_km, threshold=body.threshold,
    )


@app.route("/api/wording-demos", methods=["GET"])
def wording_demos():
    """Curated pairs that use different surface forms of the same concepts."""
    return {
        "disclaimer": "Synthetic examples. Matches remain leads, not identity confirmation.",
        "cases": [
            {
                "id": "navy-hoodie",
                "title": "Synonyms: navy sweatshirt vs dark blue hoodie",
                "why": "navy / dark blue / neela -> blue; sweatshirt / pullover -> hoodie",
                "query": {
                    "kind": "item",
                    "status": "lost",
                    "area": "F-7",
                    "description": "I lost my dark blue sweatshirt and kala bag near F-7 this evening.",
                },
            },
            {
                "id": "roman-urdu-bag",
                "title": "Roman Urdu: kala bag vs black backpack",
                "why": "kala -> black; bag -> backpack",
                "query": {
                    "kind": "item",
                    "status": "lost",
                    "area": "Blue Area",
                    "description": "Mera kala bag kho gaya hai Blue Area ke paas, laptop ke sath.",
                },
            },
            {
                "id": "urdu-script-person",
                "title": "Urdu Script: نیلی قمیض اور کالا بیگ",
                "why": "Urdu script (نیلی قمیض / کالا بیگ) -> blue shirt & black backpack",
                "query": {
                    "kind": "person",
                    "status": "lost",
                    "area": "Bahria Town Phase 4",
                    "description": "لڑکا عمر 4 سال جامنی سویٹر اور بھوری جینز پہنا تھا چشمہ لگایا ہوا",
                    "age": 4,
                    "gender": "male",
                },
            },
            {
                "id": "typo-phone",
                "title": "Typos: char n-grams still connect",
                "why": "Character n-grams recover phone / brand despite misspellings",
                "query": {
                    "kind": "item",
                    "status": "lost",
                    "area": "Faizabad",
                    "description": "Lost my greem Tecno phne with a srcatched back panel around Faizabad.",
                    "category": "phone",
                    "brand": "Tecno",
                },
            },
        ],
    }


# ------------------------------------------------------------------ Notifications & Flagged Leads
def _user_owned_report_ids(username: str) -> set[str]:
    m = get_matcher()
    if "submitted_by" not in m.df.columns:
        return set()
    sub = m.df["submitted_by"].fillna("").astype(str).str.lower()
    return set(m.df.loc[sub == username.lower(), "report_id"].astype(str).tolist())


@app.route("/api/notifications", methods=["GET"])
def list_notifications():
    items = get_notifications()
    user = get_current_user()
    if user and user.get("role") == "public":
        owned = _user_owned_report_ids(user["username"])
        items = [n for n in items if n.get("query_id") in owned]
    return {"notifications": items, "unread": sum(1 for n in items if not n.get("read"))}


@app.route("/api/notifications/<notif_id>/read", methods=["POST"])
def read_notification(notif_id: str):
    if not mark_notification_read(notif_id):
        raise HTTPException(404, "Notification not found")
    return {"ok": True}


@app.route("/api/notifications/read-all", methods=["POST"])
def read_all_notifications():
    count = mark_all_notifications_read()
    return {"ok": True, "marked": count}


@app.route("/api/leads/flag", methods=["POST"])
def flag_lead():
    body = parse_body(FlagLeadBody)
    user = get_current_user()
    m = get_matcher()
    if body.query_id not in m.id_to_idx or body.candidate_id not in m.id_to_idx:
        raise HTTPException(404, "Unknown query or candidate report id")
    actor = user["display_name"] if user else "Public Reporter"
    entry = add_flagged_lead(body.query_id, body.candidate_id, body.score, actor, body.reason)
    add_notification(
        "review_needed",
        f"Lead Flagged for Review: {body.query_id} <-> {body.candidate_id}",
        f"Flagged by {actor} ({round(body.score * 100)}% similarity). {body.reason}".strip(),
        query_id=body.query_id,
        candidate_id=body.candidate_id,
        score=body.score,
    )
    return {"lead": entry}


# ------------------------------------------------------------------ Reviewer Dashboard & Audit
@app.route("/api/review/queue", methods=["GET"])
def review_queue():
    require_reviewer()
    m = get_matcher()
    audit_entries = read_log()
    decided_pairs = {
        tuple(sorted((e["query_id"], e["candidate_id"])))
        for e in audit_entries
        if e.get("decision") in ("approved_as_lead", "rejected")
    }
    needs_info_pairs = [
        e for e in audit_entries if e.get("decision") == "needs_more_info"
    ]

    status_map = _effective_status_map(audit_entries)
    queue: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()

    def _enrich_pair(qid: str, cid: str, score: float, source: str, note: str = "") -> Optional[dict[str, Any]]:
        pair = tuple(sorted((qid, cid)))
        if pair in seen_pairs or qid not in m.id_to_idx or cid not in m.id_to_idx:
            return None
        seen_pairs.add(pair)
        qi = m.id_to_idx[qid]
        ci = m.id_to_idx[cid]
        q_row = m.rows[qi]
        c_row = m.rows[ci]
        comp = m.components(qi, [ci])
        reasons, matching_details, conflicts = m.explain_structured(qi, ci, comp["dist_km"][0], comp["dt_hours"][0])
        return {
            "query_id": qid,
            "candidate_id": cid,
            "score": round(float(score), 4),
            "lead_band": _lead_band(float(score)),
            "source": source,
            "note": note,
            "query": _serialize_row(q_row, status_map=status_map),
            "candidate": _serialize_row(c_row, status_map=status_map),
            "matching_details": matching_details,
            "conflicts": conflicts,
            "reasons": reasons,
        }

    # 1. User/auto flagged pending leads
    for lead in get_flagged_leads():
        if lead.get("status") in ("approved_as_lead", "rejected"):
            continue
        pair = tuple(sorted((lead["query_id"], lead["candidate_id"])))
        if pair in decided_pairs:
            continue
        item = _enrich_pair(
            lead["query_id"], lead["candidate_id"], lead["score"],
            f"Flagged by {lead.get('flagged_by', 'system')}", lead.get("reason", ""),
        )
        if item:
            queue.append(item)

    # 2. Needs-more-info follow-ups
    for e in reversed(needs_info_pairs):
        pair = tuple(sorted((e["query_id"], e["candidate_id"])))
        if pair in decided_pairs:
            continue
        item = _enrich_pair(
            e["query_id"], e["candidate_id"], e["score"],
            "Needs more info", e.get("note", ""),
        )
        if item:
            queue.append(item)

    # 3. High-confidence AI leads
    for lead in _compute_potential_leads_sample(m, limit=15):
        pair = tuple(sorted((lead["query_id"], lead["candidate_id"])))
        if pair in decided_pairs:
            continue
        item = _enrich_pair(lead["query_id"], lead["candidate_id"], lead["score"], "AI High-Priority Lead")
        if item:
            queue.append(item)

    queue.sort(key=lambda x: -x["score"])
    return {"queue": queue[:25]}


@app.route("/api/review", methods=["POST"])
def review():
    user = require_reviewer()
    body = parse_body(ReviewBody)
    if body.decision not in DECISIONS:
        raise HTTPException(400, f"decision must be one of {DECISIONS}")
    matcher = get_matcher()
    if body.query_id not in matcher.id_to_idx or body.candidate_id not in matcher.id_to_idx:
        raise HTTPException(404, "Unknown query or candidate report id")

    reviewer_name = body.reviewer.strip() or user["display_name"]
    entry = log_decision(
        body.query_id,
        body.candidate_id,
        body.score,
        body.decision,
        reviewer_name,
        body.note,
    )
    resolve_flagged_lead(body.query_id, body.candidate_id, body.decision)

    if body.decision == "approved_as_lead":
        set_report_status(body.query_id, "lead_approved", reviewer_name, body.note)
        set_report_status(body.candidate_id, "lead_approved", reviewer_name, body.note)
    elif body.decision == "needs_more_info":
        set_report_status(body.query_id, "under_review", reviewer_name, body.note)

    add_notification(
        "review_decision",
        f"Review Recorded: {body.decision.replace('_', ' ').title()}",
        f"{reviewer_name} reviewed {body.query_id} <-> {body.candidate_id} ({round(body.score * 100)}%). {body.note}".strip(),
        query_id=body.query_id,
        candidate_id=body.candidate_id,
        score=body.score,
    )

    contact = None
    settings = get_settings()
    policy = settings.get("contact_reveal_policy", "after_approval")
    can_reveal = body.decision == "approved_as_lead" and (
        policy == "after_approval" or (policy == "admin_only" and user.get("role") == "admin")
    )
    if can_reveal:
        cand = matcher.rows[matcher.id_to_idx[body.candidate_id]]
        qrow = matcher.rows[matcher.id_to_idx[body.query_id]]
        raw_c = str(cand.get("contact") or "")
        raw_q = str(qrow.get("contact") or "")
        contact = {
            "value": raw_c or None,
            "masked": mask_contact(raw_c) if raw_c else None,
            "query_contact": raw_q or None,
            "query_masked": mask_contact(raw_q) if raw_q else None,
            "note": "Visible to authorised reviewer only after approving this lead.",
        }
    return {
        "entry": entry,
        "contact": contact,
        "reminder": "Approval means this pair is a potential lead for follow-up, never a confirmed identity match.",
    }


@app.route("/api/audit", methods=["GET"])
def audit():
    require_reviewer()
    return {"entries": read_log()}


# ------------------------------------------------------------------ Logistic Regression Model Lab
@app.route("/api/model/info", methods=["GET"])
def model_info():
    m = get_matcher()
    if m.logreg_model is None:
        return {"available": False, "detail": "Logistic Regression model has not been trained yet."}
    return {"available": True, **m.logreg_model.meta}


@app.route("/api/model/predict", methods=["POST"])
def model_predict():
    m = get_matcher()
    if m.logreg_model is None:
        raise HTTPException(503, "Logistic Regression model is not available.")
    body = parse_body(ModelPredictBody)
    settings = get_settings()
    thr = body.threshold if body.threshold is not None else float(settings.get("lr_threshold", 0.50))
    return m.logreg_model.predict_single(body.features, threshold=thr)


@app.route("/api/model/retrain", methods=["POST"])
def model_retrain():
    user = require_admin()
    body = parse_body(ModelRetrainBody)
    truth_path = os.path.join(ROOT, "data", "ground_truth.csv")
    if not os.path.exists(truth_path):
        raise HTTPException(400, "Ground truth dataset missing: data/ground_truth.csv")
    truth = pd.read_csv(truth_path, keep_default_na=False)
    audit_entries = read_log() if body.include_feedback else None
    with _lock:
        base_matcher = Matcher(_load_frame(), weights=get_settings().get("weights", DEFAULT_WEIGHTS))
        lr_model = train_logistic_model(
            base_matcher,
            truth,
            audit_entries=audit_entries,
            C=body.C,
            neg_per_pos=body.neg_per_pos,
            save=True,
        )
        _rebuild(force_lr_model=lr_model)
    add_notification(
        "model_retrained",
        "Logistic Regression Model Retrained",
        f"Retrained by {user['display_name']} (C={body.C}, feedback={'on' if body.include_feedback else 'off'}). "
        f"Test ROC-AUC: {lr_model.meta['test_metrics']['roc_auc']:.3f}, F1: {lr_model.meta['test_metrics']['f1']:.3f}.",
    )
    return {"available": True, **lr_model.meta}


# ------------------------------------------------------------------ BFS & A* Area Search
@app.route("/api/search/graph", methods=["GET"])
def search_graph():
    m = get_matcher()
    df = m.df
    counts: dict[str, dict[str, int]] = {}
    for area, grp in df.groupby("area"):
        if pd.isna(area):
            continue
        counts[str(area)] = {
            "total": int(len(grp)),
            "lost": int((grp.status == "lost").sum()),
            "found": int((grp.status == "found").sum()),
        }
    g = graph_payload()
    for node in g["nodes"]:
        node["counts"] = counts.get(node["id"], {"total": 0, "lost": 0, "found": 0})
    return {
        "algorithms": ["A* Search (Haversine heuristic)", "Breadth-First Search (BFS)"],
        **g,
    }


@app.route("/api/search/path", methods=["GET"])
def search_path():
    start = qparam("start", str)
    goal = qparam("goal", str)
    algo = qparam("algo", str, "both").lower()
    if not start or not goal:
        raise HTTPException(422, "Both 'start' and 'goal' area parameters are required.")
    if start not in AREAS or goal not in AREAS:
        raise HTTPException(400, "Unknown start or goal area.")
    out: dict[str, Any] = {"start": start, "goal": goal}
    if algo in ("astar", "both"):
        out["astar"] = astar_path(start, goal)
    if algo in ("bfs", "both"):
        out["bfs"] = bfs_path(start, goal)
    if algo not in ("astar", "bfs", "both"):
        raise HTTPException(400, "algo must be 'astar', 'bfs', or 'both'.")
    return out


@app.route("/api/search/nearby", methods=["GET"])
def search_nearby():
    area = qparam("area", str)
    max_hops = qparam("max_hops", int, 2, ge=0, le=5)
    kind = qparam("kind")
    status = qparam("status")
    if not area or area not in AREAS:
        raise HTTPException(400, "Valid 'area' parameter is required.")
    m = get_matcher()
    df = m.df
    if kind:
        df = df[df.kind == kind]
    if status:
        df = df[df.status == status]
    area_counts = df.groupby("area").size().to_dict()
    rings = bfs_nearby_rings(area, max_hops=max_hops)
    for ring in rings:
        ring_total = 0
        for item in ring["areas"]:
            cnt = int(area_counts.get(item["area"], 0))
            item["report_count"] = cnt
            ring_total += cnt
        ring["total_reports"] = ring_total
    return {"algorithm": "BFS", "origin": area, "max_hops": max_hops, "rings": rings}


# ------------------------------------------------------------------ Side-by-Side Comparison
@app.route("/api/compare", methods=["GET"])
def compare_pair():
    qid = qparam("query_id", str)
    cid = qparam("candidate_id", str)
    if not qid or not cid:
        raise HTTPException(422, "Both 'query_id' and 'candidate_id' are required.")
    m = get_matcher()
    if qid not in m.id_to_idx or cid not in m.id_to_idx:
        raise HTTPException(404, "Unknown query or candidate report id.")
    qi = m.id_to_idx[qid]
    ci = m.id_to_idx[cid]
    status_map = _effective_status_map()
    settings = get_settings()
    qrow = m.rows[qi]
    crow = m.rows[ci]
    X_pair, dists, dts = extract_pair_features(m, qi, [ci], return_meta=True)
    reasons, matching_details, conflicts = m.explain_structured(qi, ci, dists[0], dts[0])
    lr_exp = m.logreg_model.explain_matrix(X_pair)[0] if m.logreg_model is not None else None
    if lr_exp is not None:
        lr_exp["prediction_label"] = m.logreg_model.label_for(
            lr_exp["probability"], float(settings.get("lr_threshold", 0.50))
        )
    qa, ca = _safe(qrow.get("area")), _safe(crow.get("area"))
    route = None
    if qa in AREAS and ca in AREAS:
        route = {"astar": astar_path(qa, ca), "bfs": bfs_path(qa, ca)}
    return {
        "query": _serialize_row(qrow, status_map=status_map, settings=settings),
        "candidate": _serialize_row(crow, status_map=status_map, settings=settings),
        "query_nlp": _features_payload(str(qrow.get("clean") or "")),
        "candidate_nlp": _features_payload(str(crow.get("clean") or "")),
        "distance_km": round(float(dists[0]), 2) if dists[0] is not None else None,
        "time_diff_hours": round(float(dts[0]), 1) if dts[0] is not None else None,
        "lr": lr_exp,
        "reasons": reasons,
        "matching_details": matching_details,
        "conflicts": conflicts,
        "route": route,
        "disclaimer": "Potential lead comparison for authorised human verification only.",
    }


# ------------------------------------------------------------------ Metrics & Settings
@app.route("/api/metrics", methods=["GET"])
def metrics():
    if not os.path.exists(METRICS):
        return {"available": False, "rows": [], "noise_breakdown": [], "logreg": None}
    df = pd.read_csv(METRICS)
    noise_breakdown = []
    if os.path.exists(PER_QUERY):
        pq = pd.read_csv(PER_QUERY)
        focus = pq[pq["method"] == "5. Logistic Regression (proposed ML)"]
        if focus.empty:
            focus = pq[pq["method"] == "4. Hybrid (weighted sum)"]
        if focus.empty:
            focus = pq[pq["method"] == "4. Hybrid (proposed)"]
        for tag in ["roman_urdu", "synonym", "typo", "colour_confusion", "missing_brand", "missing_detail"]:
            sub = focus[focus["tags"].fillna("").str.contains(tag)]
            if len(sub):
                noise_breakdown.append({
                    "tag": tag,
                    "queries": int(len(sub)),
                    "hit1": round(float((sub["true_rank"] <= 1).mean()), 4),
                    "hit3": round(float((sub["true_rank"] <= 3).mean()), 4),
                    "mrr": round(float((1.0 / sub["true_rank"]).mean()), 4),
                })
    m = get_matcher()
    lr_summary = None
    if m.logreg_model is not None:
        lr_summary = {
            "algorithm": m.logreg_model.meta.get("algorithm"),
            "test_metrics": m.logreg_model.meta.get("test_metrics"),
            "test_ranking": m.logreg_model.meta.get("test_ranking"),
            "dataset": m.logreg_model.meta.get("dataset"),
        }
    return {
        "available": True,
        "rows": df.to_dict("records"),
        "noise_breakdown": noise_breakdown,
        "logreg": lr_summary,
    }


@app.route("/api/settings", methods=["GET"])
def read_settings():
    return get_settings()


@app.route("/api/settings", methods=["PUT"])
def update_settings():
    require_admin()
    body = parse_body(SettingsBody)
    payload = body.model_dump(exclude_none=True)
    if "weights" in payload and body.weights is not None:
        payload["weights"] = body.weights.model_dump()
    try:
        updated = save_settings(payload)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    with _lock:
        _rebuild()
    return updated


@app.route("/", methods=["GET"])
def index():
    return send_file(os.path.join(WEB, "index.html"))


if __name__ == "__main__":
    with _lock:
        _rebuild()
    app.run(host="127.0.0.1", port=8000, debug=False, threaded=True)
