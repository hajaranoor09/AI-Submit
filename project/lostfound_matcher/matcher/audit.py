"""Append-only audit log of every human review decision (who decided what, and when)."""
import json
import os
from datetime import datetime, timezone

DEFAULT_PATH = os.path.join("results", "audit_log.jsonl")
DECISIONS = ("approved_as_lead", "rejected", "needs_more_info")


def log_decision(query_id, candidate_id, score, decision, reviewer, note="", path=DEFAULT_PATH):
    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {DECISIONS}")
    if not reviewer or not reviewer.strip():
        raise ValueError("a named reviewer is required")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    entry = {
        "time_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reviewer": reviewer.strip(),
        "query_id": query_id,
        "candidate_id": candidate_id,
        "score": round(float(score), 4),
        "decision": decision,
        "note": note,
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def read_log(path=DEFAULT_PATH):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
