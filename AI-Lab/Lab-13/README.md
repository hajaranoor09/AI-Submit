# Lab 13 – Iris Species Prediction Website
CS-344L Artificial Intelligence Lab · Air University Islamabad, Kamra Campus

## 1. Problem definition
- **User:** a visitor to a campus botany-club exhibit who has measured an iris flower and wants to know its species, without writing Python.
- **Class to predict:** iris species – *setosa*, *versicolor* or *virginica*.
- **How it helps:** gives a quick, explainable answer and shows visitors how a classifier uses measurements.
- **Usefulness metric:** macro F1 (plus accuracy) on held-out data.

## 2. Dataset
Fisher's Iris dataset (1936), bundled with scikit-learn (`sklearn.datasets.load_iris`, originally from the UCI Machine Learning Repository). Public, non-sensitive, offline. No download is needed:

```python
from sklearn.datasets import load_iris
iris = load_iris(as_frame=True)
```

| Field | Meaning | Observed range (cm) |
|---|---|---|
| sepal length | length of the outer petal-like leaf | 4.3 – 7.9 |
| sepal width | width of the sepal | 2.0 – 4.4 |
| petal length | length of the petal | 1.0 – 6.9 |
| petal width | width of the petal | 0.1 – 2.5 |
| target | species code 0/1/2, mapped with `iris.target_names` | – |

Inspection: 150 rows, **0 missing values**, 50 rows per class (balanced).

**Feature choice:** all four measurements are used. They are available at prediction time and the dataset has no identifier column. The target is excluded from the inputs. Petal measurements separate the species best, but sepal measurements still help distinguish versicolor from virginica, so none are dropped.

## 3. Fair comparison
Seed **42**. Stratified split: 60% train (90) / 20% validation (30) / 20% test (30). The test set was reserved first. Both models were trained on the same 90 training rows. KNN's scaler is inside a `Pipeline`, so it is fitted on training rows only.

**Metric:** macro F1 gives every species equal weight; accuracy is shown alongside it.

| Classifier | Key settings | Validation accuracy | Validation macro F1 | Trade-off |
|---|---|---|---|---|
| A – Decision Tree | `max_depth=3`, seed 42 | 0.9000 | 0.8997 | Very easy to explain as if/else rules; a single tree can be unstable on small data |
| B – KNN | `k=5`, StandardScaler | 0.9333 | 0.9333 | Needs scaling and keeps the training data; explained as "the 5 most similar flowers voted" |

**Choice: KNN (k=5, scaled).** It scored higher on validation accuracy and macro F1 (0.933 vs 0.900). In practice it is also easy to explain to visitors: "the five most similar flowers we know of were mostly this species". The 3-point gap is on only 30 validation rows (about one flower), so it is a modest, not decisive, advantage.

**Independent test score (selected model, evaluated once on the reserved 30 rows):** accuracy **0.9667**, macro F1 **0.9666**. This is reported only as overall performance on held-out data, not a guarantee for any single flower.

The saved file `model/model.joblib` holds the pipeline (scaler + KNN), feature order and label mapping.

## 4. Accepted input ranges
Each range is slightly wider than the observed Iris minimum/maximum so that unusual but real flowers are not rejected, while typing errors (e.g. 9 cm petal width) are.

| Input | Accepted (cm) | Observed |
|---|---|---|
| Sepal length | 4.0 – 8.5 | 4.3 – 7.9 |
| Sepal width | 1.5 – 5.0 | 2.0 – 4.4 |
| Petal length | 0.5 – 7.5 | 1.0 – 6.9 |
| Petal width | 0.0 – 3.0 | 0.1 – 2.5 |

Flask validates missing, non-numeric, NaN/infinite and out-of-range values. The page names the field to fix and no prediction is made.

## 5. Setup and run
```bash
python -m pip install -r requirements.txt
python train_model.py     # creates model/model.joblib and model/metrics.json
python app.py             # open http://127.0.0.1:5000/  (Ctrl+C to stop)
```
`model/` is generated and excluded from Git (see `.gitignore`). `python test_site.py` re-runs the three checks below.

## 6. Documented checks
| # | Inputs (sepal L, sepal W, petal L, petal W, cm) | Expected | Actual website result | Python model | Match |
|---|---|---|---|---|---|
| 1 | 5.1, 3.5, 1.4, 0.2 (known setosa) | setosa | setosa | setosa | Yes |
| 2 | 6.3, 3.3, 6.0, 2.5 (known virginica) | virginica | virginica | virginica | Yes |
| 3 | `abc`, 3.0, *(blank)*, 9 | No prediction; errors on the bad fields | No prediction. "Sepal length must be a number.", "Petal length is required.", "Petal width must be between 0.0 and 3.0 cm." | – | Yes |

Screenshots (in `screenshots/`):
1. `1_valid_setosa.png`
2. `2_valid_virginica.png`
3. `3_invalid_input.png`

![valid setosa](screenshots/1_valid_setosa.png)
![valid virginica](screenshots/2_valid_virginica.png)
![invalid input](screenshots/3_invalid_input.png)

## 7. Limitation and how to respond
No wrong prediction occurred in the three checks above. The model can still fail where **versicolor and virginica overlap**. For example, a flower measuring 5.9, 3.2, 4.8, 1.8 cm is labelled versicolor in the Iris data, but this model predicts *virginica* (5 of the 150 flowers are misclassified like this when the model is run over the full dataset). The model also cannot say "none of these", so any flower, even a non-iris, gets one of three species.
**What a user should do:** treat a predicted versicolor/virginica with petal measurements near the middle of both ranges as uncertain, re-measure carefully, and confirm with a field guide or expert.

## 8. Files
`train_model.py` · `app.py` · `templates/index.html` · `requirements.txt` · `test_site.py` · `screenshots/` · `.gitignore`

Push to: `5th-Semester/AI-Lab/Lab-13`.
