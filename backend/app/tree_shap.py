"""Exact tree-path-dependent SHAP for the two fitted scalar regressors."""
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from xgboost import DMatrix, XGBRegressor


def forest_shap(model: RandomForestRegressor, rows: np.ndarray):
    """Sum exact leaf contributions, integrating over feature inclusion probability.

    An unknown split follows training sample weights. A known split follows the
    observation. Repeated tests on one feature must switch together. For a leaf
    with d unique features each marginal is a polynomial of degree at most d-1,
    so ceil(d/2) Gauss-Legendre points integrate it exactly.
    """
    trees = model.estimators_
    depth = max(t.tree_.max_depth for t in trees)
    points, weights = np.polynomial.legendre.leggauss(max(1, (depth + 1) // 2))
    t = (points + 1)[:, None, None] / 2
    weights = weights[:, None, None] / 2
    impacts = np.zeros(rows.shape, dtype=float)
    base = 0.0
    # Match sklearn's float32 inputs, with comparisons to float64 thresholds.
    x = rows.astype(np.float32).astype(float)

    def visit(tree, node, path):
        left, right = tree.children_left[node], tree.children_right[node]
        if left == -1:
            if not path:  # A constant tree contributes only to the expected value.
                return
            cols = list(path)
            unknown = np.array([path[i][0] for i in cols])
            known = np.column_stack([path[i][1] for i in cols])
            # Factors are strictly positive at the interior quadrature points.
            factors = (1 - t) * unknown + t * known
            others = factors.prod(axis=2, keepdims=True) / factors
            marginal = (known - unknown) * (weights * others).sum(axis=0)
            impacts[:, cols] += tree.value[node, 0, 0] * marginal
            return

        col = tree.feature[node]
        cover = tree.weighted_n_node_samples
        prob, matches = path.get(col, (1.0, True))
        go_left = x[:, col] <= tree.threshold[node]
        for child, take in ((left, go_left), (right, ~go_left)):
            branch = (prob * cover[child] / cover[node], matches & take)
            visit(tree, child, {**path, col: branch})

    for estimator in trees:
        base += estimator.tree_.value[0, 0, 0]
        visit(estimator.tree_, 0, {})
    return float(base / len(trees)), impacts / len(trees)


def tree_shap(model, rows):
    if isinstance(model, XGBRegressor):
        # Native TreeSHAP returns the bias in the last column.
        values = model.get_booster().predict(DMatrix(rows, nthread=1), pred_contribs=True)
        return float(values[0, -1]), values[:, :-1].astype(float)
    if isinstance(model, RandomForestRegressor):
        return forest_shap(model, rows)
    raise ValueError("Tree SHAP requires a supported tree model.")
