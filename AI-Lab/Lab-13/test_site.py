"""Three documented checks: 2 valid (different classes) + 1 invalid. Compares site vs Python model."""
import re, joblib, pandas as pd
from app import app, MODEL, FEATURES, CLASS_NAMES

c = app.test_client()
def py_pred(v):
    return CLASS_NAMES[int(MODEL.predict(pd.DataFrame([v], columns=FEATURES))[0])]

checks = [
    ("Valid 1 (known setosa)",    dict(sepal_length="5.1", sepal_width="3.5", sepal_length_=0, petal_length="1.4", petal_width="0.2"), "setosa"),
    ("Valid 2 (known virginica)", dict(sepal_length="6.3", sepal_width="3.3", petal_length="6.0", petal_width="2.5"), "virginica"),
]
checks[0][1].pop("sepal_length_")
for name, form, expected in checks:
    html = c.post("/", data=form).get_data(as_text=True)
    shown = re.search(r'class="species \w+"[^>]*>\s*(\w+)', html).group(1)
    py = py_pred([float(form[k]) for k in ["sepal_length","sepal_width","petal_length","petal_width"]])
    print(f"{name}: inputs={list(form.values())} expected={expected} site={shown} python={py} match={shown==py} correct={shown==expected}")

bad = dict(sepal_length="abc", sepal_width="3.0", petal_length="", petal_width="9")
html = c.post("/", data=bad).get_data(as_text=True)
print("Invalid:", bad)
print("  prediction shown:", "class=\"species" in html)
for m in re.findall(r'<div class="error">(.*?)</div>', html): print("  error:", m)
