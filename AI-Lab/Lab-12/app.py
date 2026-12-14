from pathlib import Path

import joblib
import pandas as pd
from flask import Flask, render_template, request

app = Flask(__name__)

# Load the saved model and accuracy (run train_model.py first).
data = joblib.load(Path(__file__).resolve().parent / "model" / "model.joblib")
model = data["model"]
accuracy = data["accuracy"]


@app.route("/", methods=["GET", "POST"])
def home():
    values = {"sweetness": "", "sourness": "", "weight_g": ""}
    prediction = None
    error = None

    if request.method == "POST":
        for name in values:
            values[name] = request.form.get(name, "").strip()

        try:
            sweetness = float(values["sweetness"])
            sourness = float(values["sourness"])
            weight = float(values["weight_g"])
        except ValueError:
            error = "Please enter a number in all three fields."
        else:
            if not 0 <= sweetness <= 10:
                error = "Sweetness must be between 0 and 10."
            elif not 0 <= sourness <= 10:
                error = "Sourness must be between 0 and 10."
            elif not 50 <= weight <= 300:
                error = "Weight must be between 50 and 300 g."
            else:
                sample = pd.DataFrame(
                    [[sweetness, sourness, weight]],
                    columns=["sweetness", "sourness", "weight_g"],
                )
                prediction = model.predict(sample)[0]

    return render_template(
        "index.html",
        values=values,
        prediction=prediction,
        error=error,
        accuracy=accuracy,
    )


if __name__ == "__main__":
    app.run(debug=True)