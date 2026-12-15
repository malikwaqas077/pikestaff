"""Export the seeded forest as portable trees. No sklearn dependency at inference."""

import json
import sys

import sklearn
from sklearn.ensemble import IsolationForest, RandomForestRegressor
from sklearn.ensemble._iforest import _average_path_length
from sklearn.tree import DecisionTreeRegressor

data = json.load(sys.stdin)
keys = sorted({k for row in data for k in row["x"]})
X = [[row["x"].get(k, 0) for k in keys] for row in data]
seed = 4856
forest = RandomForestRegressor(n_estimators=41, max_depth=10, random_state=seed, bootstrap=False, max_features=0.75).fit(X, [r["price"] for r in data])
iso = IsolationForest(n_estimators=48, random_state=seed, contamination=0.02).fit(X)


def pack(t, i=0, depth=0, kind="forest"):
    n = int(t.n_node_samples[i])
    if t.children_left[i] < 0:
        if kind == "iso":
            return round(depth + float(_average_path_length([n])[0]), 6)
        value = round(float(t.value[i, 0, 0]), 3)
        return [n, value] if kind == "tree" else value
    return [keys[t.feature[i]], round(float(t.threshold[i]), 8), *[pack(t, c, depth + 1, kind) for c in (t.children_left[i], t.children_right[i])]]


model = dict(
    version="seed-1/sklearn-" + sklearn.__version__,
    seed=seed,
    n=len(X),
    max_books=max(r["x"]["spec.books"] for r in data),
    forest=[pack(m.tree_) for m in forest.estimators_],
    iso=[pack(m.tree_, kind="iso") for m in iso.estimators_],
    normal=float(_average_path_length([iso.max_samples_])[0]),
    cutoff=-float(iso.offset_),
)
for target in ("labour", "cost"):
    indices = [i for i, row in enumerate(data) if row[target] is not None]
    tree = DecisionTreeRegressor(max_depth=3, random_state=seed, min_samples_leaf=4).fit([X[i] for i in indices], [data[i][target] for i in indices])
    model[target] = pack(tree.tree_, kind="tree")
json.dump(model, sys.stdout, separators=(",", ":"))
