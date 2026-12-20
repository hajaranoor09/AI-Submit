# AI Lost Person & Missing Item Report Matcher

**Permitted core algorithms used:**
- **Machine learning:** **Logistic Regression** (`scikit-learn` `LogisticRegression` + `StandardScaler` pipeline trained on 11 interpretable pairwise similarity features with a leak-free query-grouped train/test split).
- **Pathfinding / search:** **A\* Search** (Haversine heuristic for shortest-distance routes) and **Breadth-First Search (BFS)** (fewest-hop paths & expanding search rings over the Islamabad/Rawalpindi area graph).

The system reads lost / found reports written in different words (English, Roman Urdu, Urdu script, typos,
synonyms) and ranks the most likely counterparts with probability scores and white-box feature contributions.
**Matches are leads for authorised human review, never confirmation of identity.**

## 1. How to run (5 minutes)

Requires Python 3.9+.

```bash
# 1. unzip, then open a terminal inside the lostfound_matcher folder
cd lostfound_matcher

# 2. (recommended) create a virtual environment
python -m venv venv
#   Windows:      venv\Scripts\activate
#   macOS/Linux:  source venv/bin/activate

# 3. install dependencies
pip install -r requirements.txt

# 4. (optional) regenerate the synthetic dataset – a copy is already included in data/
python generate_data.py

# 5. command-line demo: shows top matches + why they matched
python demo.py
python demo.py --text "I lost my dark blue sweatshirt and kala bag near F-7" --kind item --area F-7

# 6. run the full evaluation (baselines vs proposed system, ablations, error analysis)
python evaluate.py

# 7. launch the Flask web app (REST API + web UI at http://127.0.0.1:8000)
python server.py

# 7b. (optional) the older Streamlit demo UI
streamlit run app.py

# 8. run the unit tests
python -m pytest -q
```

If `python` is not found on Windows/macOS, use `python3` / `py` instead.

## 2. Project layout

```
server.py           Flask web app + REST API (serves web/ front end)
app.py              Streamlit web app (search, submit report, human review, audit log)
demo.py             CLI demo
generate_data.py    Synthetic data generator (no real people or cases)
evaluate.py         Metrics: Hit@k, MRR, ablations, error analysis -> results/
tune_weights.py     Picks hybrid weights on a separate dev set, reports on the test set
matcher/
  lexicon.py        Synonyms, spelling variants and Roman-Urdu words
  preprocess.py     Text normalisation to canonical concepts
  features.py       Extracts colours, items, colour+item pairs, age, gender
  scoring.py        Field similarities (entities, age/gender, brand, distance, time)
  areas.py          Approximate Islamabad/Rawalpindi coordinates + haversine distance
  core.py           Matcher: indexing, scoring methods, ranking, explanations
  privacy.py        PII masking (phone, CNIC, e-mail)
  audit.py          Append-only log of human decisions
  embeddings.py     OPTIONAL neural sentence embeddings
data/               reports.csv, ground_truth.csv (synthetic)
results/            metrics.csv, metrics.png, per_query.csv, errors_hybrid.csv
tests/              pytest unit tests
```

## 3. Method

1. **Privacy scrubbing** – phone numbers, CNIC numbers and e-mails are masked before indexing.
2. **Normalisation** – synonyms and Roman-Urdu words map to canonical concepts
   (`navy`, `dark blue`, `neela` → `blue`; `sweatshirt`, `pullover` → `hoodie`; `kala bag` → `black backpack`).
3. **Entity extraction** – colours, items, *colour+item pairs* ("blue hoodie"), age, gender.
4. **Four similarity signals**
   | Signal | What it measures |
   |---|---|
   | Text | word TF-IDF on canonical text + character n-gram TF-IDF (typos) |
   | Entities | soft match of colour+item pairs (partial credit for e.g. handbag vs backpack) |
   | Fields | category / brand for items; age and gender for persons (missing = neutral 0.5) |
   | Place & time | distance between areas and plausibility of the time gap (found-before-lost is penalised) |
5. **Hybrid score** = weighted sum (weights `text 0.20, entity 0.30, attr 0.20, place/time 0.30`),
   chosen on a *separate dev dataset* with `tune_weights.py`.
6. **Ranked top-k with an explanation** for each lead, then **human review** (approve / reject /
   need more info). Every decision is logged with the reviewer's name.

## 4. Results (synthetic data, 320 lost/missing queries, ~1,450 reports)

Produced by `python evaluate.py` (seed 42). Higher is better.

| Method | Hit@1 | Hit@3 | Hit@5 | MRR |
|---|---|---|---|---|
| TF-IDF raw (baseline) | 0.197 | 0.316 | 0.434 | 0.301 |
| Char n-gram (typo-robust) | 0.197 | 0.331 | 0.431 | 0.311 |
| TF-IDF + synonym normalisation | 0.309 | 0.509 | 0.622 | 0.455 |
| **Hybrid (weighted sum)** | 0.825 | 0.956 | 0.956 | 0.890 |
| **Logistic Regression (proposed ML)** | **0.828** | **0.969** | **0.988** | **0.902** |

Held-out test split (30% unseen queries, n = 96): Accuracy **0.981**, Precision **0.914**,
Recall **1.000**, F1 **0.955**, ROC-AUC **0.997**, Log-Loss **0.067**; ranking Hit@1 **0.812**,
Hit@3 **0.979**, Hit@5 **0.990**, MRR **0.900**.

## 4b. New Features Added

- **Logistic Regression Model Lab (`#/model`)** — inspect standardized feature weights, odds ratios,
  intercept, ROC curve, leak-free confusion matrix, interactive probability threshold slider,
  live **"What-If" probability simulator**, and one-click retraining incorporating authorized
  reviewer decisions (approved = positive, rejected = negative).
- **Area Search Explorer (`#/areas`)** — interactive SVG map of all 22 Islamabad/Rawalpindi sectors
  comparing **A\* Search** (shortest km with Haversine heuristic) vs **BFS** (fewest hops) and
  expanding BFS hop rings annotated with active report counts.
- **White-box Match Explanations** — every Logistic Regression lead card shows `P(match)`, logit
  `z`, intercept, and per-feature positive/negative contribution bars.
- **Side-by-Side Comparison & Printable Case Sheet** — compare query vs candidate attributes,
  extracted NLP pairs, LR feature contributions, and A\*/BFS routes, with print-ready formatting.
- **Inline Route Lookup** — run A\* vs BFS directly from any match card.

Ablation (remove one signal, MRR): without place/time 0.612, without entities 0.691,
without fields 0.880, without text 0.890.

**Honest observations for your report**
- Biggest jump comes from synonym/Roman-Urdu normalisation (MRR 0.30 → 0.46), then from
  adding structured signals (→ 0.89). Place/time and entity features matter most.
- On this dataset the plain *text* signal adds almost nothing once entities are extracted
  (ablation shows no drop). The synthetic text is template-based, so entities already capture
  most of what the text says; real free-text reports would likely benefit more from text/embeddings.
- Weakest case: **colour confusion** (observer reports a different colour), Hit@3 ≈ 0.67.
  Typos are Hit@3 ≈ 0.91.
- Because data is synthetic and generated from templates, absolute numbers are **optimistic**.
  They show the relative value of each component, not real-world accuracy.
- The optional embedding method (`python evaluate.py --embeddings`, needs
  `pip install sentence-transformers` and internet on first run) was **not run** in the build
  environment, so no results for it are included.

## 5. Responsible-AI design (important for missing-person cases)

- Output is a **lead**, shown with its score and *why* it was suggested – never "this is the person".
- A **named human reviewer** must approve/reject; decisions are audit-logged (`results/audit_log.jsonl`).
- **Privacy by default**: PII masked before indexing and display; contact details are only shown
  after a reviewer approves a lead.
- **No face recognition, no biometric identification, no scraping of real data.**
- **Data**: only synthetic reports are used. A real deployment would need legal basis, consent,
  retention limits, access control and coordination with the authorities.
- **Risks to discuss**: false positives can mislead a search, false negatives can miss a real
  lead (so reviewers should also scan beyond the top-k), bias against under-described or
  non-English reports, misuse for stalking (restrict who can search), and data leakage.

## 6. Limitations and future work

- Lexicon is hand-built and small; extend it or learn synonyms from data.
- Area names are matched by a small gazetteer of approximate coordinates; use real geocoding.
- Add a multilingual embedding model (Urdu script is not handled by the current lexicon).
- Add image-free structured fields such as height, and learn weights with a ranking model
  (e.g. logistic regression / LambdaMART) once labelled real data is legally available.
- Active learning from reviewer decisions in the audit log.

## 7. Suggested report / viva structure

Problem & motivation → data (synthetic, why) → method (4 signals) → baselines vs hybrid →
ablation → error analysis (`results/errors_hybrid.csv`) → ethics & safeguards → limitations.

## 8. Updated web-app experience

The Streamlit interface now includes:
- A clean FindLink overview dashboard with report statistics.
- Bidirectional matching: search from either a lost/missing report or a found report.
- New-report form with person/item fields, optional contact, and a submission declaration.
- Report management with category/status filters, text search, and CSV export.
- AI evaluation results and human-review history with CSV export.
- Clearer match explanations that flag age, gender, item-category and colour conflicts for human attention.
- Cache invalidation when new reports are submitted, so new records become available to the matcher.

Run the app with `streamlit run app.py`. The included dataset is synthetic. The reviewer name is a display name, not authentication; do not deploy this demonstration with real personal data without adding proper identity verification, role-based access controls, encrypted storage, retention rules, and a legally approved process.
