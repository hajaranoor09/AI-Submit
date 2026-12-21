"""Flask website that classifies an iris flower using the saved model."""
import math

import joblib
import pandas as pd
from flask import Flask, render_template, request

app = Flask(__name__)

# Load the saved model once at startup.
BUNDLE = joblib.load("model/model.joblib")
MODEL = BUNDLE["model"]
FEATURES = BUNDLE["features"]            # original feature order
CLASS_NAMES = BUNDLE["class_names"]
MODEL_NAME = BUNDLE["model_name"]
TEST_ACC = BUNDLE["test_accuracy"]

# Accepted ranges (cm): slightly wider than the real Iris measurements
# (sepal length 4.3-7.9, sepal width 2.0-4.4, petal length 1.0-6.9, petal width 0.1-2.5).
FIELDS = [
    {"name": "sepal length (cm)", "id": "sepal_length", "label": "Sepal length", "min": 4.0, "max": 8.5},
    {"name": "sepal width (cm)",  "id": "sepal_width",  "label": "Sepal width",  "min": 1.5, "max": 5.0},
    {"name": "petal length (cm)", "id": "petal_length", "label": "Petal length", "min": 0.5, "max": 7.5},
    {"name": "petal width (cm)",  "id": "petal_width",  "label": "Petal width",  "min": 0.0, "max": 3.0},
]
assert [f["name"] for f in FIELDS] == FEATURES, "Form order must match training order"

LIMITATION = ("The model only knows three iris species and was trained on 90 flowers; "
              "versicolor and virginica overlap, so predictions near their boundary can be wrong.")


def validate(form):
    """Return (values, errors). errors maps field id -> message."""
    values, errors = {}, {}
    for f in FIELDS:
        raw = (form.get(f["id"]) or "").strip()
        if raw == "":
            errors[f["id"]] = f"{f['label']} is required."
            continue
        try:
            num = float(raw)
        except ValueError:
            errors[f["id"]] = f"{f['label']} must be a number."
            continue
        if math.isnan(num) or math.isinf(num):
            errors[f["id"]] = f"{f['label']} must be a finite number."
            continue
        if not (f["min"] <= num <= f["max"]):
            errors[f["id"]] = f"{f['label']} must be between {f['min']} and {f['max']} cm."
            continue
        values[f["id"]] = num
    return values, errors


@app.route("/", methods=["GET", "POST"])
def index():
    ctx = dict(fields=FIELDS, model_name=MODEL_NAME, limitation=LIMITATION,
               test_acc=round(TEST_ACC * 100, 1), form={}, errors={}, result=None)
    if request.method == "POST":
        ctx["form"] = request.form
        values, errors = validate(request.form)
        ctx["errors"] = errors
        if not errors:  # prediction suppressed when input is invalid
            row = pd.DataFrame([[values[f["id"]] for f in FIELDS]], columns=FEATURES)
            code = int(MODEL.predict(row)[0])
            ctx["result"] = {
                "species": CLASS_NAMES[code],
                "submitted": [(f["label"], values[f["id"]]) for f in FIELDS],
            }
    return render_template("index.html", **ctx)


if __name__ == "__main__":
    app.run(debug=True)
