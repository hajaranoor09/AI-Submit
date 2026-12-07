import pandas as pd
from sklearn.neighbors import KNeighborsClassifier


df = pd.DataFrame({
    "speed": [2, 3, 4, 5, 6, 7, 8],
    "strength": [3, 4, 5, 6, 5, 5, 5],
    "level": ["Beginner", "Beginner", "Beginner", "Beginner",
              "Advanced", "Advanced", "Beginner"]
})


X = df[["speed", "strength"]]
y = df["level"]


new_player = pd.DataFrame({
    "speed": [9],
    "strength": [5]
})


model1 = KNeighborsClassifier(n_neighbors=1)
model1.fit(X, y)

prediction1 = model1.predict(new_player)
print("K = 1:", prediction1[0])


model3 = KNeighborsClassifier(n_neighbors=3)
model3.fit(X, y)

prediction3 = model3.predict(new_player)
print("K = 3:", prediction3[0])


model5 = KNeighborsClassifier(n_neighbors=5)
model5.fit(X, y)

prediction5 = model5.predict(new_player)
print("K = 5:", prediction5[0])

