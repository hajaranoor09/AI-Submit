
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error
data = {
    "units": [50, 100, 150, 200, 250, 300, 350, 400, 450, 500],
    "bill": [1200, 2200, 3250, 4200, 5200, 6200,
             7250, 8200, 9200, 10200]
}

df = pd.DataFrame(data)
X = df[["units"]]
y = df["bill"]

print(df.head(3))
print("X shape:", X.shape)
print("y shape:", y.shape)

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

print("train:", X_train.shape, "test:", X_test.shape)

model = LinearRegression()
model.fit(X_train, y_train)


y_pred = model.predict(X_test)
for actual, predicted in zip(y_test, y_pred):
    print(f"Actual: {actual}, Predicted: {predicted:.2f}")

mae = mean_absolute_error(y_test, y_pred)
print(f"MAE: {mae:.2f}")

new_customer = pd.DataFrame({"units": [275]})
predicted_bill = model.predict(new_customer)

print(f"Predicted bill: Rs. {predicted_bill[0]:.2f}")
