"""Train and compare two classifiers on the Iris dataset, then save the chosen one.

Run:  python train_model.py
Creates: model/model.joblib  and  model/metrics.json
"""
import json
import os

import joblib
import pandas as pd
from sklearn.datasets import load_iris
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

SEED = 42

# ---------------------------------------------------------------- 1. Data
iris = load_iris(as_frame=True)
X = iris.data.copy()
y = iris.target.copy()
FEATURES = list(X.columns)          # original feature order
CLASS_NAMES = list(iris.target_names)  # index = numeric code

print("Rows:", len(X))
print("Missing values:", int(X.isna().sum().sum()))
print("Class counts:\n", y.map(dict(enumerate(CLASS_NAMES))).value_counts())

# ---------------------------------------------------------------- 2. Split
# 60% train / 20% validation / 20% test, stratified, fixed seed.
X_rest, X_test, y_rest, y_test = train_test_split(
    X, y, test_size=0.20, stratify=y, random_state=SEED)
X_train, X_val, y_train, y_val = train_test_split(
    X_rest, y_rest, test_size=0.25, stratify=y_rest, random_state=SEED)  # 0.25*0.8 = 0.2
print(f"Train={len(X_train)}  Validation={len(X_val)}  Test={len(X_test)}")

# ---------------------------------------------------------------- 3. Models
candidates = {
    "Decision Tree (max_depth=3)": Pipeline([
        ("clf", DecisionTreeClassifier(max_depth=3, random_state=SEED))]),
    "KNN (k=5, scaled)": Pipeline([
        ("scaler", StandardScaler()),          # fitted on training rows only
        ("clf", KNeighborsClassifier(n_neighbors=5))]),
}

# ---------------------------------------------------------------- 4. Compare
results = {}
for name, pipe in candidates.items():
    pipe.fit(X_train, y_train)
    pred = pipe.predict(X_val)
    results[name] = {
        "val_accuracy": accuracy_score(y_val, pred),
        "val_macro_f1": f1_score(y_val, pred, average="macro"),
    }
    print(f"{name:30s} acc={results[name]['val_accuracy']:.4f} "
          f"macroF1={results[name]['val_macro_f1']:.4f}")

# Choose by validation macro F1; ties go to the model that is easier to explain
# (the decision tree), since the list order puts it first and max() keeps the first.
best_name = max(results, key=lambda n: results[n]["val_macro_f1"])
best_model = candidates[best_name]
print("Selected:", best_name)

# ---------------------------------------------------------------- 5. Test once
test_pred = best_model.predict(X_test)
test_acc = accuracy_score(y_test, test_pred)
test_f1 = f1_score(y_test, test_pred, average="macro")
print(f"Held-out TEST accuracy={test_acc:.4f}  macroF1={test_f1:.4f}")

# ---------------------------------------------------------------- 6. Save
os.makedirs("model", exist_ok=True)
joblib.dump({
    "model": best_model,            # pipeline = preprocessing + classifier
    "model_name": best_name,
    "features": FEATURES,
    "class_names": CLASS_NAMES,
    "test_accuracy": test_acc,
    "test_macro_f1": test_f1,
    # data-driven accepted ranges are defined in app.py; stored here for reference
    "train_min": X_train.min().to_dict(),
    "train_max": X_train.max().to_dict(),
}, os.path.join("model", "model.joblib"))

with open(os.path.join("model", "metrics.json"), "w") as f:
    json.dump({"seed": SEED, "validation": results, "selected": best_name,
               "test_accuracy": test_acc, "test_macro_f1": test_f1}, f, indent=2)

print("Saved model/model.joblib")
