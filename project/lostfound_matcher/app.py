"""Streamlit interface for the AI Lost Person & Missing Item Report Matcher.

Run with: streamlit run app.py
All AI results are potential leads for authorised human review, never identity confirmation.
"""
from __future__ import annotations

import hashlib
import os
from datetime import datetime

import pandas as pd
import streamlit as st

from matcher import Matcher, DEFAULT_WEIGHTS, DEFAULT_METHOD, METHODS
from matcher.areas import AREAS
from matcher.audit import DECISIONS, log_decision, read_log
from matcher.logreg import load_or_train_logistic_model
from matcher.privacy import mask_contact

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
DATA_PATH = os.path.join(DATA_DIR, "reports.csv")
USER_DATA_PATH = os.path.join(DATA_DIR, "user_reports.csv")

st.set_page_config(page_title="FindLink | Report Matcher", page_icon="🔎", layout="wide",
                   initial_sidebar_state="expanded")

st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
  html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
  .stApp { background: #f5f7fb; }
  .block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1440px; }
  h1, h2, h3 { font-family: 'Manrope', sans-serif; color: #17233c; }
  .hero { padding: 1.45rem 1.7rem; border-radius: 18px; color: white;
          background: linear-gradient(115deg,#14213d 0%,#244a73 60%,#287c83 100%); margin-bottom: 1.2rem; }
  .hero h1 { color: white; margin: 0 0 .25rem 0; font-size: 2rem; }
  .hero p { color: #dce8f5; margin: 0; font-size: .98rem; }
  div[data-testid="stMetric"] { background: white; padding: 15px 17px; border: 1px solid #e7ebf2; border-radius: 14px; }
  div[data-testid="stTabs"] button { font-weight: 600; }
  div[data-testid="stExpander"] { background: white; border: 1px solid #e7ebf2; border-radius: 12px; }
  div.stButton > button[kind="primary"] { border-radius: 9px; }
  .small-muted { color: #64748b; font-size: .86rem; }
  .section-note { color: #64748b; margin-top: -.5rem; }
</style>
""", unsafe_allow_html=True)


def data_signature() -> str:
    """Cache key changes when either report CSV changes."""
    bits = []
    for path in (DATA_PATH, USER_DATA_PATH):
        if os.path.exists(path):
            stat = os.stat(path)
            bits.append(f"{path}:{stat.st_mtime_ns}:{stat.st_size}")
    return hashlib.md5("|".join(bits).encode()).hexdigest()


@st.cache_data(show_spinner=False)
def load_reports(signature: str) -> pd.DataFrame:
    del signature  # used as a cache invalidation key
    if not os.path.exists(DATA_PATH):
        st.error("The sample report dataset is missing: data/reports.csv")
        st.stop()
    frames = [pd.read_csv(DATA_PATH)]
    if os.path.exists(USER_DATA_PATH):
        frames.append(pd.read_csv(USER_DATA_PATH))
    df = pd.concat(frames, ignore_index=True)
    if "contact" not in df.columns:
        df["contact"] = ""
    return df


@st.cache_resource(show_spinner="Preparing AI matching engine…")
def build_matcher(signature: str, weights_key: tuple) -> Matcher:
    df = load_reports(signature)
    matcher = Matcher(df, weights=dict(weights_key))
    matcher.logreg_model = load_or_train_logistic_model(
        matcher, os.path.join(DATA_DIR, "ground_truth.csv")
    )
    return matcher


def fmt_date(value) -> str:
    if pd.isna(value) or value is None or str(value).strip() == "":
        return "Date not provided"
    try:
        return pd.to_datetime(value).strftime("%d %b %Y, %I:%M %p")
    except (ValueError, TypeError):
        return str(value)


def make_report_id(df: pd.DataFrame, kind: str, status: str) -> str:
    prefix = {("item", "lost"): "LI", ("item", "found"): "FI",
              ("person", "lost"): "MP", ("person", "found"): "FP"}[(kind, status)]
    existing = df["report_id"].astype(str).tolist()
    number = len(existing) + 1
    candidate = f"{prefix}-U{number:04d}"
    while candidate in existing:
        number += 1
        candidate = f"{prefix}-U{number:04d}"
    return candidate


def report_label(row) -> str:
    kind = "Person" if row["kind"] == "person" else "Item"
    status = "Missing" if row["status"] == "lost" and row["kind"] == "person" else row["status"].title()
    if row["kind"] == "item" and row["status"] == "lost":
        status = "Lost"
    return f"{row['report_id']} · {status} {kind} · {str(row['description'])[:72]}"


def show_match_results(matcher: Matcher, report_id: str, top_k: int, method: str,
                       weights: dict, reviewer: str) -> None:
    q = matcher.rows[matcher.id_to_idx[report_id]]
    st.markdown(f"#### Searching from report `{report_id}`")
    st.info(q["clean"])
    st.caption(f"{q['kind'].title()} · {q['status'].title()} · {q.get('area') or 'Area unknown'} · {fmt_date(q.get('timestamp'))}")
    matches = matcher.rank(report_id, top_k=top_k, method=method, weights=weights)
    if not matches:
        st.warning("No opposite-status reports of this category are available yet.")
        return
    for match in matches:
        candidate = matcher.rows[matcher.id_to_idx[match["report_id"]]]
        score_label = (f"{match['score'] * 100:.1f}% Logistic Regression P(match)"
                       if method == "logreg" else f"{match['score'] * 100:.1f}% text/matching score")
        with st.expander(f"#{match['rank']}  {match['report_id']}  ·  {score_label}",
                         expanded=match["rank"] == 1):
            st.write(match["description"])
            st.caption(f"{candidate['kind'].title()} · {candidate['status'].title()} · "
                       f"{candidate.get('area') or 'Area unknown'} · {fmt_date(candidate.get('timestamp'))}")
            if "components" in match:
                cols = st.columns(4)
                labels = {"text": "Text", "entity": "Details", "attr": "Attributes",
                          "spatiotemporal": "Place & time"}
                for col, (key, value) in zip(cols, match["components"].items()):
                    col.metric(labels[key], f"{value * 100:.0f}/100")
                if match.get("reasons"):
                    st.markdown("**Why this lead was suggested**")
                    for reason in match["reasons"]:
                        st.write(f"• {reason}")
            if method == "logreg" and match.get("lr_contributions"):
                st.markdown(f"**Logistic Regression explanation** (`z = {match['lr_logit']:.2f}`, "
                            f"`intercept = {match['lr_intercept']:.2f}`)")
                contrib_df = pd.DataFrame(match["lr_contributions"][:6])[["label", "value", "coef", "contribution"]]
                st.dataframe(contrib_df, use_container_width=True, hide_index=True)
            st.caption("This score is a lead-ranking aid for human review, never identity confirmation.")
            note = st.text_input("Reviewer note", key=f"note-{report_id}-{match['report_id']}")
            c1, c2, c3 = st.columns(3)
            labels = ("Approve as lead", "Reject lead", "Need more information")
            for col, decision, label in zip((c1, c2, c3), DECISIONS, labels):
                if col.button(label, key=f"{decision}-{report_id}-{match['report_id']}",
                              use_container_width=True):
                    if not reviewer.strip():
                        st.error("Enter a reviewer name in the sidebar before recording a decision.")
                    else:
                        log_decision(report_id, match["report_id"], match["score"],
                                     decision, reviewer, note)
                        st.success("Review decision saved to the audit log.")
                        if decision == "approved_as_lead":
                            contact = str(candidate.get("contact", "") or "")
                            st.info("Contact on file: " + (mask_contact(contact) if contact else "Not provided")
                                    + ". Full contact details are not displayed in this demo.")


# Sidebar settings
st.sidebar.markdown("## FindLink settings")
reviewer = st.sidebar.text_input("Reviewer display name", placeholder="Enter reviewer name")
use_logreg = st.sidebar.toggle("Use Logistic Regression model", value=True,
                             help="ON uses the trained Logistic Regression ML model over 11 pairwise features.")
if use_logreg:
    method = DEFAULT_METHOD
    st.sidebar.caption("Active method: `logreg` (Logistic Regression)")
else:
    alt_methods = [m for m in METHODS if m != "logreg"]
    method = st.sidebar.selectbox("Fallback / baseline method", alt_methods,
                                  index=alt_methods.index("hybrid") if "hybrid" in alt_methods else 0)
top_k = st.sidebar.slider("Potential matches to display", 3, 15, 5)
with st.sidebar.expander("Advanced hybrid weights"):
    weights = {key: st.slider(key.title(), 0.0, 1.0, float(value), 0.05, key=f"weight-{key}")
               for key, value in DEFAULT_WEIGHTS.items()}
    if sum(weights.values()) == 0:
        st.error("At least one matching weight must be above zero.")
        st.stop()

st.markdown("""
<div class="hero">
  <h1>FindLink</h1>
  <p>AI-powered lost-person and missing-item report matching · Search smarter, review responsibly.</p>
</div>
""", unsafe_allow_html=True)
st.warning("AI results are potential leads only. They do not confirm identity. Reports use synthetic sample data; "
           "this demonstration is not an operational emergency or law-enforcement service.")

signature = data_signature()
df = load_reports(signature)
matcher = build_matcher(signature, tuple(sorted(weights.items())))

# Summary metrics
people = int((df.kind == "person").sum())
items = int((df.kind == "item").sum())
lost_count = int((df.status == "lost").sum())
found_count = int((df.status == "found").sum())
review_count = len(read_log())
if st.session_state.get("saved_report_id"):
    st.success(f"Report saved successfully. Your report ID is **{st.session_state.pop('saved_report_id')}**. It is ready for matching.")
m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Total reports", f"{len(df):,}")
m2.metric("Person reports", f"{people:,}")
m3.metric("Item reports", f"{items:,}")
m4.metric("Lost / missing", f"{lost_count:,}")
m5.metric("Review decisions", f"{review_count:,}")

home, match_tab, submit_tab, reports_tab, eval_tab, audit_tab = st.tabs(
    ["Overview", "Find matches", "Submit report", "Reports", "AI evaluation", "Review history"])

with home:
    st.subheader("Your report matching workspace")
    st.markdown('<p class="section-note">Use AI to discover relevant reports, then send potential leads for human review.</p>',
                unsafe_allow_html=True)
    left, right = st.columns([1.15, 1])
    with left:
        st.markdown("#### How FindLink works")
        st.markdown("""
        1. **Submit a report** — describe a missing person, found person, lost item or found item.
        2. **AI analyses the description** — normalises English/Roman Urdu terms and extracts useful details.
        3. **Matching engine ranks candidates** — compares wording, attributes, area and time.
        4. **Human review** — an authorised reviewer records a decision and note.
        """)
    with right:
        st.markdown("#### Report distribution")
        summary = pd.DataFrame({"Report type": ["People", "Items"], "Reports": [people, items]})
        st.bar_chart(summary.set_index("Report type"))
    st.info("Tip: Include approximate age, clothing or item colour, category, location and date when known. "
            "Do not include CNIC numbers or other unnecessary sensitive information in descriptions.")

with match_tab:
    st.subheader("Find potential matches")
    st.markdown('<p class="section-note">Search from either a lost/missing report or a found report.</p>',
                unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    selected_kind = c1.radio("Report category", ["person", "item"], horizontal=True,
                             format_func=lambda x: "Missing / found person" if x == "person" else "Lost / found item")
    selected_status = c2.radio("Search from", ["lost", "found"], horizontal=True,
                               format_func=lambda x: "Lost / missing" if x == "lost" else "Found")
    available = df[(df.kind == selected_kind) & (df.status == selected_status)].copy()
    if available.empty:
        st.info("No reports are available for this selection. Submit a report to get started.")
    else:
        options = available.report_id.tolist()
        selected_id = st.selectbox("Select a report", options,
                                   format_func=lambda rid: report_label(matcher.rows[matcher.id_to_idx[rid]]))
        if st.button("Find potential matches", type="primary", use_container_width=True):
            st.session_state["active_match_report"] = selected_id
        active_id = st.session_state.get("active_match_report")
        if active_id in matcher.id_to_idx:
            show_match_results(matcher, active_id, top_k, method, weights, reviewer)

with submit_tab:
    st.subheader("Submit a new report")
    st.markdown('<p class="section-note">Provide only information that is necessary to help identify a possible counterpart.</p>',
                unsafe_allow_html=True)
    with st.form("new_report_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        new_kind = c1.selectbox("Report category", ["person", "item"],
                                format_func=lambda x: "Person" if x == "person" else "Item")
        new_status = c2.selectbox("Report status", ["lost", "found"],
                                  format_func=lambda x: "Missing / lost" if x == "lost" else "Found")
        new_area = c3.selectbox("Area", ["Not provided"] + list(AREAS))
        description = st.text_area("Description *", height=120,
                                   placeholder="Example: A 10-year-old boy wearing a navy hoodie was last seen near F-7.")
        category = st.text_input("Item category (items only)", placeholder="e.g. wallet, phone, backpack")
        brand = st.text_input("Brand (optional)", placeholder="e.g. Samsung, Nike")
        p1, p2 = st.columns(2)
        age = p1.number_input("Age (persons only; 0 if unknown)", min_value=0, max_value=110, value=0)
        gender = p2.selectbox("Gender (persons only)", ["unknown", "male", "female"])
        contact = st.text_input("Contact information (optional)", help="Stored in a local CSV without encryption in this demo. Use synthetic contact details only.")
        consent = st.checkbox("I confirm this report is submitted in good faith and may be reviewed by an authorised reviewer.")
        save = st.form_submit_button("Save report", type="primary", use_container_width=True)
    if save:
        if not description.strip():
            st.error("Please enter a description.")
        elif not consent:
            st.error("Please confirm the report declaration before submitting.")
        elif new_kind == "item" and not (category.strip() or description.strip()):
            st.error("Please provide an item category or description.")
        else:
            row = {
                "report_id": make_report_id(df, new_kind, new_status),
                "kind": new_kind, "status": new_status, "description": description.strip(),
                "category": category.strip() or None, "brand": brand.strip() or None,
                "age": age if new_kind == "person" and age else None,
                "gender": gender if new_kind == "person" and gender != "unknown" else None,
                "area": None if new_area == "Not provided" else new_area,
                "timestamp": datetime.now().isoformat(timespec="minutes"),
                "contact": contact.strip(),
            }
            os.makedirs(DATA_DIR, exist_ok=True)
            pd.DataFrame([row]).to_csv(USER_DATA_PATH, mode="a", header=not os.path.exists(USER_DATA_PATH),
                                       index=False, encoding="utf-8")
            load_reports.clear()
            build_matcher.clear()
            st.session_state.pop("active_match_report", None)
            st.session_state["saved_report_id"] = row["report_id"]
            st.rerun()

with reports_tab:
    st.subheader("Report management")
    c1, c2, c3 = st.columns(3)
    kind_filter = c1.selectbox("Category filter", ["all", "person", "item"],
                               format_func=lambda x: {"all": "All categories", "person": "People", "item": "Items"}[x])
    status_filter = c2.selectbox("Status filter", ["all", "lost", "found"],
                                 format_func=lambda x: {"all": "All statuses", "lost": "Lost / missing", "found": "Found"}[x])
    search_text = c3.text_input("Search reports", placeholder="Search description or report ID")
    view = df.copy()
    if kind_filter != "all":
        view = view[view.kind == kind_filter]
    if status_filter != "all":
        view = view[view.status == status_filter]
    if search_text.strip():
        term = search_text.strip().lower()
        view = view[view.report_id.astype(str).str.lower().str.contains(term, na=False) |
                    view.description.astype(str).str.lower().str.contains(term, na=False)]
    display = view[["report_id", "kind", "status", "description", "area", "timestamp"]].copy()
    display["description"] = display["description"].astype(str).str.slice(0, 110)
    display["timestamp"] = display["timestamp"].map(fmt_date)
    st.caption(f"Showing {len(view):,} report(s). Contact details are not shown in this table.")
    st.dataframe(display, use_container_width=True, hide_index=True)
    csv = display.to_csv(index=False).encode("utf-8")
    st.download_button("Export filtered reports (CSV)", csv, "findlink_reports.csv", "text/csv")

with eval_tab:
    st.subheader("AI matching evaluation")
    metrics_path = os.path.join(RESULTS_DIR, "metrics.csv")
    image_path = os.path.join(RESULTS_DIR, "metrics.png")
    if os.path.exists(metrics_path):
        metrics = pd.read_csv(metrics_path)
        subset = st.radio("Evaluation dataset", ["all", "item", "person"], horizontal=True)
        filtered_metrics = metrics[metrics.subset == subset] if "subset" in metrics.columns else metrics
        st.dataframe(filtered_metrics.drop(columns="subset", errors="ignore"),
                     use_container_width=True, hide_index=True)
        if os.path.exists(image_path):
            st.image(image_path, use_container_width=True)
        st.caption("The included evaluation uses synthetic reports. Its scores are not real-world accuracy guarantees.")
    else:
        st.info("Run `python evaluate.py` from the project folder to generate evaluation results.")

with audit_tab:
    st.subheader("Human review history")
    entries = read_log()
    if entries:
        history = pd.DataFrame(entries)
        st.dataframe(history.sort_values("time_utc", ascending=False), use_container_width=True,
                     hide_index=True)
        st.download_button("Export review history (CSV)", history.to_csv(index=False).encode("utf-8"),
                           "findlink_review_history.csv", "text/csv")
    else:
        st.info("No review decisions have been recorded yet. Review a potential match to create an audit entry.")

st.divider()
st.caption("FindLink · Academic demonstration · Synthetic sample data · AI suggestions require independent human review")
