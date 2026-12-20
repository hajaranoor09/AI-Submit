"""Backend persistence helpers for auth/roles, privacy settings, notifications, statuses, and flagged leads."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timezone
from typing import Any, Optional

from matcher.core import DEFAULT_WEIGHTS

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
UPLOADS_DIR = os.path.join(DATA_DIR, "uploads")

USERS_PATH = os.path.join(DATA_DIR, "users.json")
SESSIONS_PATH = os.path.join(DATA_DIR, "sessions.json")
SETTINGS_PATH = os.path.join(DATA_DIR, "settings.json")
STATUSES_PATH = os.path.join(DATA_DIR, "report_statuses.json")
NOTIFICATIONS_PATH = os.path.join(DATA_DIR, "notifications.json")
FLAGGED_PATH = os.path.join(DATA_DIR, "flagged_leads.json")

ROLES = ("public", "reviewer", "admin")
LIFECYCLE_STATUSES = ("open", "under_review", "lead_approved", "resolved", "closed")

DEFAULT_SETTINGS: dict[str, Any] = {
    "mask_pii": True,
    "contact_reveal_policy": "after_approval",  # "after_approval" | "admin_only"
    "blur_photos_for_public": True,
    "default_language": "en",  # "en" | "ur" | "roman_ur"
    "default_max_km": 25,
    "default_top_k": 5,
    "lr_threshold": 0.50,
    "weights": dict(DEFAULT_WEIGHTS),
}


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_json(path: str, default: Any) -> Any:
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# ------------------------------------------------------------------ Passwords & Users
def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_bytes = bytes.fromhex(salt) if salt else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, 100_000)
    return f"{salt_bytes.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split("$", 1)
    except ValueError:
        return False
    candidate = hash_password(password, salt_hex)
    return hmac.compare_digest(candidate, stored)


def ensure_users() -> dict[str, dict[str, Any]]:
    users = _read_json(USERS_PATH, None)
    if users and isinstance(users, dict):
        return users
    users = {
        "admin": {
            "username": "admin",
            "display_name": "System Administrator",
            "role": "admin",
            "password_hash": hash_password("admin123"),
            "created_at": _now_utc(),
        },
        "reviewer": {
            "username": "reviewer",
            "display_name": "Officer Ayesha Khan",
            "role": "reviewer",
            "password_hash": hash_password("review123"),
            "created_at": _now_utc(),
        },
        "citizen": {
            "username": "citizen",
            "display_name": "Public Reporter",
            "role": "public",
            "password_hash": hash_password("public123"),
            "created_at": _now_utc(),
        },
    }
    _write_json(USERS_PATH, users)
    return users


def list_users_safe() -> list[dict[str, Any]]:
    users = ensure_users()
    return [
        {
            "username": u["username"],
            "display_name": u["display_name"],
            "role": u["role"],
            "created_at": u.get("created_at"),
        }
        for u in users.values()
    ]


def authenticate_user(username: str, password: str) -> Optional[dict[str, Any]]:
    users = ensure_users()
    user = users.get(username.strip().lower())
    if not user or not verify_password(password, user["password_hash"]):
        return None
    return {
        "username": user["username"],
        "display_name": user["display_name"],
        "role": user["role"],
    }


def register_user(username: str, password: str, display_name: str) -> dict[str, Any]:
    uname = username.strip().lower()
    if len(uname) < 3 or not uname.replace("_", "").replace("-", "").isalnum():
        raise ValueError("Username must be at least 3 alphanumeric characters.")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")
    users = ensure_users()
    if uname in users:
        raise ValueError("Username already exists.")
    users[uname] = {
        "username": uname,
        "display_name": display_name.strip() or uname,
        "role": "public",
        "password_hash": hash_password(password),
        "created_at": _now_utc(),
    }
    _write_json(USERS_PATH, users)
    return {"username": uname, "display_name": users[uname]["display_name"], "role": "public"}


def update_user_role(username: str, new_role: str) -> dict[str, Any]:
    if new_role not in ROLES:
        raise ValueError(f"Role must be one of {ROLES}")
    users = ensure_users()
    uname = username.strip().lower()
    if uname not in users:
        raise KeyError("User not found")
    users[uname]["role"] = new_role
    _write_json(USERS_PATH, users)
    return {"username": uname, "display_name": users[uname]["display_name"], "role": new_role}


def create_session(user_info: dict[str, Any]) -> str:
    sessions = _read_json(SESSIONS_PATH, {})
    token = secrets.token_urlsafe(32)
    sessions[token] = {**user_info, "created_at": _now_utc()}
    _write_json(SESSIONS_PATH, sessions)
    return token


def get_session(token: Optional[str]) -> Optional[dict[str, Any]]:
    if not token:
        return None
    sessions = _read_json(SESSIONS_PATH, {})
    return sessions.get(token)


def delete_session(token: Optional[str]) -> None:
    if not token:
        return
    sessions = _read_json(SESSIONS_PATH, {})
    if token in sessions:
        sessions.pop(token, None)
        _write_json(SESSIONS_PATH, sessions)


# ------------------------------------------------------------------ Settings
def get_settings() -> dict[str, Any]:
    saved = _read_json(SETTINGS_PATH, {})
    merged = {**DEFAULT_SETTINGS, **(saved if isinstance(saved, dict) else {})}
    weights = {**DEFAULT_SETTINGS["weights"], **(merged.get("weights") or {})}
    merged["weights"] = weights
    return merged


def save_settings(updates: dict[str, Any]) -> dict[str, Any]:
    cur = get_settings()
    for key in ("mask_pii", "contact_reveal_policy", "blur_photos_for_public",
                "default_language", "default_max_km", "default_top_k", "lr_threshold"):
        if key in updates and updates[key] is not None:
            cur[key] = updates[key]
    if "weights" in updates and isinstance(updates["weights"], dict):
        w = {k: float(updates["weights"].get(k, cur["weights"][k])) for k in DEFAULT_WEIGHTS}
        if sum(w.values()) <= 0:
            raise ValueError("At least one hybrid weight must be above 0.")
        cur["weights"] = w
    _write_json(SETTINGS_PATH, cur)
    return cur


# ------------------------------------------------------------------ Report Statuses
def get_report_statuses() -> dict[str, dict[str, Any]]:
    data = _read_json(STATUSES_PATH, {})
    return data if isinstance(data, dict) else {}


def set_report_status(report_id: str, status: str, updated_by: str, note: str = "") -> dict[str, Any]:
    if status not in LIFECYCLE_STATUSES:
        raise ValueError(f"status must be one of {LIFECYCLE_STATUSES}")
    statuses = get_report_statuses()
    prev = statuses.get(report_id, {})
    history = list(prev.get("history") or [])
    entry = {"status": status, "updated_by": updated_by, "note": note, "time_utc": _now_utc()}
    history.append(entry)
    statuses[report_id] = {"status": status, "updated_by": updated_by, "updated_at": entry["time_utc"], "history": history}
    _write_json(STATUSES_PATH, statuses)
    return statuses[report_id]


# ------------------------------------------------------------------ Notifications
def get_notifications() -> list[dict[str, Any]]:
    items = _read_json(NOTIFICATIONS_PATH, None)
    if items is not None and isinstance(items, list):
        return items
    seeded = [
        {
            "id": "notif-seed-1",
            "type": "match_found",
            "title": "Potential Lead Detected (MP-0027)",
            "message": "AI found a strong lead for missing child report MP-0027 in Bahria Town Phase 4. Requires authorized human verification.",
            "query_id": "MP-0027",
            "candidate_id": None,
            "score": 0.84,
            "read": False,
            "time_utc": _now_utc(),
        },
        {
            "id": "notif-seed-2",
            "type": "review_needed",
            "title": "Lead Awaiting Authorized Verification",
            "message": "Item report LI-0243 matched a candidate in nearby sector G-11. Please verify details and colour.",
            "query_id": "LI-0243",
            "candidate_id": None,
            "score": 0.76,
            "read": False,
            "time_utc": _now_utc(),
        },
    ]
    _write_json(NOTIFICATIONS_PATH, seeded)
    return seeded


def add_notification(
    notif_type: str,
    title: str,
    message: str,
    query_id: Optional[str] = None,
    candidate_id: Optional[str] = None,
    score: Optional[float] = None,
) -> dict[str, Any]:
    items = get_notifications()
    entry = {
        "id": f"notif-{secrets.token_hex(6)}",
        "type": notif_type,
        "title": title,
        "message": message,
        "query_id": query_id,
        "candidate_id": candidate_id,
        "score": round(float(score), 4) if score is not None else None,
        "read": False,
        "time_utc": _now_utc(),
    }
    items.insert(0, entry)
    items = items[:150]
    _write_json(NOTIFICATIONS_PATH, items)
    return entry


def mark_notification_read(notif_id: str) -> bool:
    items = get_notifications()
    found = False
    for it in items:
        if it.get("id") == notif_id:
            it["read"] = True
            found = True
    if found:
        _write_json(NOTIFICATIONS_PATH, items)
    return found


def mark_all_notifications_read() -> int:
    items = get_notifications()
    count = 0
    for it in items:
        if not it.get("read"):
            it["read"] = True
            count += 1
    _write_json(NOTIFICATIONS_PATH, items)
    return count


# ------------------------------------------------------------------ Flagged Leads Queue
def get_flagged_leads() -> list[dict[str, Any]]:
    data = _read_json(FLAGGED_PATH, [])
    return data if isinstance(data, list) else []


def add_flagged_lead(
    query_id: str,
    candidate_id: str,
    score: float,
    flagged_by: str,
    reason: str = "",
) -> dict[str, Any]:
    leads = get_flagged_leads()
    for lead in leads:
        if lead["query_id"] == query_id and lead["candidate_id"] == candidate_id:
            lead["score"] = round(float(score), 4)
            lead["updated_at"] = _now_utc()
            _write_json(FLAGGED_PATH, leads)
            return lead
    entry = {
        "id": f"lead-{secrets.token_hex(5)}",
        "query_id": query_id,
        "candidate_id": candidate_id,
        "score": round(float(score), 4),
        "flagged_by": flagged_by,
        "reason": reason,
        "status": "pending",
        "created_at": _now_utc(),
    }
    leads.insert(0, entry)
    _write_json(FLAGGED_PATH, leads)
    return entry


def resolve_flagged_lead(query_id: str, candidate_id: str, decision: str) -> None:
    leads = get_flagged_leads()
    changed = False
    for lead in leads:
        if (lead["query_id"] == query_id and lead["candidate_id"] == candidate_id) or (
            lead["query_id"] == candidate_id and lead["candidate_id"] == query_id
        ):
            lead["status"] = decision
            lead["updated_at"] = _now_utc()
            changed = True
    if changed:
        _write_json(FLAGGED_PATH, leads)
